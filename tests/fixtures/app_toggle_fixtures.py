from __future__ import annotations

import secrets
from pathlib import Path

import allure
import pytest

from mobile_ui.config import LOONA_BUNDLE_IDS, PROJECT_ROOT
from mobile_ui.pages.loona import SettingsMenuPage
from mobile_ui.workflows.app_toggle import AppToggleWorkflow, ToggleRestorationError, digest
from mobile_ui.workflows.email_registration import EmailRegistrationWorkflow
from mobile_ui.workflows.email_session import EmailSessionWorkflow
from mobile_ui.workflows.registration_cleanup import RegistrationCleanupGuard


def registration_email_for_toggle(data: dict, reader) -> str:
    """只接受启用自动注销且与登录、改密隔离的专用注册及收码邮箱。"""
    registration = data.get("registration", {})
    email = str(registration.get("email") or "").strip()
    if not email or email.casefold() != reader.settings.address.casefold():
        raise ValueError("临时启停账号必须使用匹配的独立注册收码邮箱")
    if any(
        email.casefold() == str(data.get(role, {}).get("email") or "").strip().casefold()
        for role in ("login", "password_reset")
    ):
        raise ValueError("临时启停账号不能复用长期登录或改密邮箱")
    if not registration.get("cleanup", {}).get("delete_account_after_test", True):
        raise ValueError("临时启停账号必须启用最终注销")
    return email


def restore_toggle_then_cleanup(flow, guard, pending_probe) -> None:
    """先核验全部绑定恢复，再注销临时账号；绑定义务未解除时保留账号及钥匙串。"""
    if flow is not None:
        with allure.step("最终恢复运行前全部应用状态，并实际重启核验"):
            flow.restore()
    if guard is not None and guard.needs_cleanup():
        if pending_probe.has_pending_recovery():
            raise ToggleRestorationError("绑定义务尚未解除，保留临时账号及原恢复记录")
        with allure.step("注销本轮临时Loona账号，重启核验邮箱可再次注册"):
            guard.cleanup()
        print("TOGGLE_TEMP_ACCOUNT_CLEANUP_COMPLETED", flush=True)


@pytest.fixture()
def toggle_workflow(
    request,
    driver,
    settings,
    global_auth_data,
    agent_service_accounts,
    app_management_page,
):
    """核验专用用户后启停，支持独立临时注册账号，严格先恢复绑定再注销账号。"""
    if settings.ios.bundle_id != LOONA_BUNDLE_IDS["global"]:
        pytest.skip("应用管理启停专项仅使用国际版账号和应用")
    original_idle = driver.get_settings().get("waitForIdleTimeout", 10)
    driver.update_settings({"waitForIdleTimeout": 0})
    session = EmailSessionWorkflow(driver, settings.ios.bundle_id)
    journal = Path(PROJECT_ROOT / "artifacts/app-toggle-recovery.json")
    device_hash = digest(settings.ios.udid)
    menu = SettingsMenuPage(driver)
    probe = AppToggleWorkflow(app_management_page, menu, session, device_hash, "", journal)
    flow, guard = None, None
    try:
        if request.config.getoption("--toggle-account-source") == "registration":
            if probe.has_pending_recovery():
                raise ToggleRestorationError("有旧绑定恢复义务，未创建新的临时用户")
            reader = request.getfixturevalue("global_verification_code_reader")
            email = registration_email_for_toggle(global_auth_data, reader)
            guard = RegistrationCleanupGuard(email=email)
            print("TOGGLE_TEMP_ACCOUNT_PREPARING", flush=True)
            user = EmailRegistrationWorkflow(session, reader).create_test_account(
                email, "Aa1" + secrets.token_hex(6), guard
            )
            user_hash = digest(user)
            print("TOGGLE_TEMP_ACCOUNT_IDENTITY_VERIFIED", flush=True)
        else:
            user_hash = getattr(request.config, "_loona_toggle_user_hash", None)
            if user_hash is None:
                login = global_auth_data["login"]
                driver.terminate_app(settings.ios.bundle_id)
                driver.activate_app(settings.ios.bundle_id)
                user_hash = digest(session.sign_in(login["email"], login["password"]))
                request.config._loona_toggle_user_hash = user_hash
        flow = AppToggleWorkflow(
            app_management_page, menu, session, device_hash, user_hash, journal
        )
        flow.recover_pending(agent_service_accounts)
        yield flow
    except Exception:
        request.session.shouldstop = "启停前置或业务未通过，保留真实结果并停止后续用例"
        raise
    finally:
        try:
            restore_toggle_then_cleanup(flow, guard, probe)
        except Exception:
            request.session.shouldstop = "启停绑定或临时账号未恢复，保留恢复记录并停止后续用例"
            raise
        finally:
            driver.update_settings({"waitForIdleTimeout": original_idle})
