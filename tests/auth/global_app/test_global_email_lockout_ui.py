from __future__ import annotations

import json
import secrets
import string
from time import monotonic, sleep

import allure
import pytest

from mobile_ui.data.auth_state import classify_login_rejection, safe_login_diagnostic
from mobile_ui.workflows.email_registration import EmailRegistrationWorkflow
from mobile_ui.workflows.email_session import EmailSessionWorkflow

pytestmark = [pytest.mark.ios, pytest.mark.auth, pytest.mark.global_app, pytest.mark.sensitive]


@pytest.fixture()
def auth_lockout_admission(request):
    """未显式启用时在创建账号前跳过，防止普通回归意外触发锁定。"""

    if not request.config.getoption("--auth-lockout"):
        pytest.skip("锁定专项需显式 --auth-lockout；默认不制造账号锁定")


def wait_for_natural_unlock(session, deadline: float) -> None:
    """仅等待服务端自然解锁并保持驱动活跃，不改时钟、绕过锁定或反复尝试密码。"""

    progress_at = monotonic() + 60
    while monotonic() < deadline:
        sleep(min(30, max(0, deadline - monotonic())))
        if session.home.active_bundle_id() != session.bundle_id:
            raise RuntimeError("等待解锁期间Loona离开前台，停止后续点击")
        if monotonic() >= progress_at:
            print(
                f"AUTH_LOCK_NATURAL_WAIT_REMAINING:{max(0, round(deadline - monotonic()))}s",
                flush=True,
            )
            progress_at = monotonic() + 60


@allure.feature("邮箱登录锁定与恢复")
@allure.title("独占临时账号五次错密后拒绝正确密码，十分钟自然解锁并注销恢复")
def test_global_email_lockout_and_natural_recovery(
    auth_lockout_admission,
    request,
    global_auth_data,
    global_email_auth_cases,
    global_auth_home_page,
    global_verification_code_reader,
    registration_cleanup_guard,
    settings,
):
    """只使用本轮临时账号，先四次错密恢复成功，再连续五次错密验锁；结束时注销恢复。"""

    policy = global_email_auth_cases["policy"]
    attempts, lock_seconds = (
        policy["max_incorrect_password_attempts"],
        policy["password_lock_seconds"],
    )
    if attempts != 5 or lock_seconds != 600:
        pytest.skip("此专项只验收已确认的五次／十分钟规则，其他策略需重新审查")
    email = global_auth_data["registration"]["email"]
    if any(
        email.casefold() == global_auth_data[part]["email"].casefold()
        for part in ("login", "password_reset")
    ):
        pytest.fail("锁定专项禁止使用长期登录或改密账号", pytrace=False)
    password = "Aa1" + "".join(
        secrets.choice(string.ascii_letters + string.digits) for _ in range(9)
    )
    wrong = password[:-1] + ("x" if password[-1] != "x" else "y")
    session = EmailSessionWorkflow(global_auth_home_page.driver, settings.ios.bundle_id)
    registration = EmailRegistrationWorkflow(session, global_verification_code_reader)
    registration.run_round_trip(email, password, registration_cleanup_guard)
    expected_id = session.identity()
    message = global_email_auth_cases["messages"]["credentials_rejected"]
    potential_unlock = 0.0
    locked = False

    def open_clean_login() -> None:
        """每次请求使用无旧错误的新表单，不能用上一次错密提示证明本次请求已被拒绝。"""

        session.home.return_to_welcome(max_back_steps=10)
        session.home.tap_email_login()
        session.login.wait_until_loaded()
        session.login.wait_until(
            lambda _: classify_login_rejection(session.driver.page_source, message) is None,
            timeout=10,
        )

    try:
        for attempt in range(1, attempts):
            with allure.step(f"阈值前验证：第{attempt}次错误密码提交"):
                open_clean_login()
                potential_unlock = monotonic() + lock_seconds + 2
                session.login.login(email, wrong)
                outcome = session.login.wait_until(
                    lambda _: classify_login_rejection(session.driver.page_source, message),
                    timeout=30,
                )
                if outcome == "locked":
                    raise AssertionError("尚未达到五次连续错密就出现锁定提示")
                session.login.wait_until_loaded()
                print(f"AUTH_LOCK_PRE_THRESHOLD_REJECTION_VERIFIED:{attempt}", flush=True)
        if session.sign_in(email, password) != expected_id:
            raise AssertionError("四次错密后正确登录的账号身份不一致")
        print("AUTH_LOCK_FOUR_REJECTIONS_THEN_CORRECT_LOGIN_VERIFIED", flush=True)
        potential_unlock = 0
        for attempt in range(1, attempts + 1):
            with allure.step(f"第{attempt}次错误密码提交，仅一次请求"):
                open_clean_login()
                potential_unlock = monotonic() + lock_seconds + 2
                session.login.login(email, wrong)
                outcome = session.login.wait_until(
                    lambda _: classify_login_rejection(session.driver.page_source, message),
                    timeout=30,
                )
                if outcome == "locked" and attempt < attempts:
                    raise AssertionError("尚未达到五次连续错密就出现锁定提示")
                session.login.wait_until_loaded()
                print(f"AUTH_LOCK_TRIGGER_REJECTION_VERIFIED:{attempt}:{outcome}", flush=True)
        open_clean_login()
        session.login.login(email, password)

        if (
            session.login.wait_until(
                lambda _: session.login_outcome(message, expected_id), timeout=60
            )
            != "denied"
        ):
            potential_unlock = 0
            raise AssertionError("五次错密后正确密码仍可立即登录，锁定规则未生效")
        locked = True
        potential_unlock = monotonic() + lock_seconds + 2
        print("AUTH_LOCK_NATURAL_WAIT_STARTED:600s", flush=True)
        with allure.step("不发起登录请求，等待十分钟自然解锁"):
            wait_for_natural_unlock(session, potential_unlock)
        if session.sign_in(email, password) != expected_id:
            raise AssertionError("自然解锁后的账号身份不一致")
        print("AUTH_LOCK_NATURAL_RECOVERY_SAME_IDENTITY_VERIFIED", flush=True)
        potential_unlock = 0
    except Exception:
        try:
            evidence = safe_login_diagnostic(session.driver.page_source)
            allure.attach(
                json.dumps(evidence, ensure_ascii=False),
                name="锁定专项中断前的脱敏页面状态",
                attachment_type=allure.attachment_type.TEXT,
            )
        except Exception:
            allure.attach("无法读取脱敏登录状态", name="锁定专项状态读取失败")
        print("AUTH_LOCK_FAILURE_EVIDENCE_SAVED_BEFORE_RECOVERY", flush=True)
        raise
    finally:
        if potential_unlock:
            if session.home.active_bundle_id() != session.bundle_id:
                session.driver.activate_app(session.bundle_id)
            if not session.account.is_logged_in():
                print("AUTH_LOCK_CLEANUP_WAITING_FOR_NATURAL_UNLOCK", flush=True)
                wait_for_natural_unlock(session, potential_unlock)
        allure.attach(
            "仅使用本轮新建临时账号；未清除锁定、修改设备时间或通过改密绕过锁定。"
            + ("已观测正确凭据在锁定期被拒绝。" if locked else "锁定断言未完成或未通过。"),
            name="锁定测试范围",
            attachment_type=allure.attachment_type.TEXT,
        )
