from __future__ import annotations

import json

import allure
import pytest

from mobile_ui.integrations.keychain import read_keychain_secret
from mobile_ui.workflows.email_registration import (
    REGISTRATION_PENDING_SERVICE,
    EmailRegistrationWorkflow,
)
from mobile_ui.workflows.email_session import EmailSessionWorkflow

pytestmark = [pytest.mark.ios, pytest.mark.auth, pytest.mark.global_app, pytest.mark.sensitive]


@allure.feature("邮箱注册恢复")
@allure.title("恢复遗留注册、验证同一身份并注销，邮箱可以再次注册")
def test_global_pending_registration_recovery_ui(
    settings,
    global_auth_home_page,
    global_auth_data,
    global_verification_code_reader,
    registration_cleanup_guard,
):
    """只恢复原专用邮箱及原候选密码，已知账号走清理，不使用新密码覆盖旧义务。"""
    email = global_auth_data["registration"]["email"]
    if any(
        email.casefold() == global_auth_data[role]["email"].casefold()
        for role in ("login", "password_reset")
    ):
        pytest.fail("注册恢复不得使用长期登录或改密账号", pytrace=False)
    pending = read_keychain_secret(REGISTRATION_PENDING_SERVICE, email, missing_ok=True)
    if not pending:
        pytest.skip("当前没有遗留注册恢复义务")
    state = json.loads(pending)
    session = EmailSessionWorkflow(global_auth_home_page.driver, settings.ios.bundle_id)
    flow = EmailRegistrationWorkflow(session, global_verification_code_reader)
    if state.get("user_id") or state.get("phase"):
        flow.cleanup_pending(email)
        assert not read_keychain_secret(REGISTRATION_PENDING_SERVICE, email, missing_ok=True)
        return
    expected = flow.resume_pending_registration(email, registration_cleanup_guard)
    session.assert_relaunch_preserves(expected)
    assert session.sign_in(email, state["password"]) == expected, "续接账号重登身份不一致"
