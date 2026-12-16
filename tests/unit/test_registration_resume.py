import json
from unittest.mock import Mock, patch

import pytest

from mobile_ui.workflows.email_registration import (
    EmailRegistrationWorkflow,
    RegistrationRecoveryError,
)
from mobile_ui.workflows.registration_cleanup import RegistrationCleanupGuard


def make_flow():
    """构造合成独占邮箱及无设备依赖的原注册记录。"""
    flow = object.__new__(EmailRegistrationWorkflow)
    flow.session, flow.reader, flow.registration = Mock(), Mock(), Mock()
    flow.reader.settings.address = "synthetic@example.test"
    flow.session.identity.return_value = "synthetic-id"
    flow.session.sign_in.return_value = "synthetic-id"
    state = {"password": "Synthetic123", "run_token": "original-run"}
    return flow, state, RegistrationCleanupGuard("synthetic@example.test")


@pytest.mark.parametrize("stage", ("authenticated", "login_required"))
def test_resume_uses_original_password_and_retains_original_run_owner(stage):
    """续接只提交原密码；返回登录页必须真实登录，不能把跳转本身当成成功。"""
    flow, state, guard = make_flow()
    flow.registration.wait_until.return_value = stage
    with (
        patch(
            "mobile_ui.workflows.email_registration.read_keychain_secret",
            return_value=json.dumps(state),
        ),
        patch("mobile_ui.workflows.email_registration.write_keychain_secret") as store,
    ):
        assert flow.resume_pending_registration(guard.email, guard) == "synthetic-id"
    flow.registration.submit_password.assert_called_once_with(state["password"])
    stored = json.loads(store.call_args.args[2])
    assert stored == {**state, "user_id": "synthetic-id"}
    assert guard.needs_cleanup()
    assert flow.session.sign_in.called is (stage == "login_required")


def test_changed_original_record_prevents_a_resumed_password_submission():
    """邮箱验证期间原记录变化时停止，不提交密码，也不覆盖或删除任一记录。"""
    flow, state, guard = make_flow()
    with (
        patch(
            "mobile_ui.workflows.email_registration.read_keychain_secret",
            side_effect=[json.dumps(state), "changed"],
        ),
        patch("mobile_ui.workflows.email_registration.write_keychain_secret") as store,
        pytest.raises(RegistrationRecoveryError, match="变化"),
    ):
        flow.resume_pending_registration(guard.email, guard)
    flow.registration.submit_password.assert_not_called()
    store.assert_not_called()
    assert not guard.needs_cleanup()


@pytest.mark.parametrize("extra", ({"user_id": "known-user"}, {"phase": "deleted"}))
def test_known_identity_or_deleted_account_is_never_reregistered(extra):
    """已知账号或已删除阶段沿用恢复清理，不允许走结果未知的续接注册。"""
    flow, state, guard = make_flow()
    with (
        patch(
            "mobile_ui.workflows.email_registration.read_keychain_secret",
            return_value=json.dumps({**state, **extra}),
        ),
        pytest.raises(RegistrationRecoveryError),
    ):
        flow.resume_pending_registration(guard.email, guard)
    flow.registration.submit_password.assert_not_called()
    flow.session.home.return_to_welcome.assert_not_called()
