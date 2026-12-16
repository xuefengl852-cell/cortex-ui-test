import json
from unittest.mock import Mock, patch

import pytest

from mobile_ui.workflows.email_registration import EmailRegistrationWorkflow
from mobile_ui.workflows.registration_cleanup import RegistrationCleanupGuard


def registration_workflow() -> EmailRegistrationWorkflow:
    """创建不连接设备的注册工作流，合成恢复记录不包含真实账号。"""

    workflow = object.__new__(EmailRegistrationWorkflow)
    workflow.session = Mock()
    workflow.registration = Mock()
    workflow.run_token = "current-test-run"
    return workflow


def test_registration_cleanup_cannot_delete_a_different_identity() -> None:
    """验证持久化恢复必须核验预期ID，其他账号当前登录也不能被直接注销。"""

    workflow = registration_workflow()
    workflow.session.sign_in.return_value = "other-user"
    pending = json.dumps(
        {"password": "synthetic-password", "user_id": "expected-user", "run_token": "older-run"}
    )
    with (
        patch("mobile_ui.workflows.email_registration.read_keychain_secret", return_value=pending),
        patch("mobile_ui.workflows.email_registration.delete_keychain_secret") as remove,
    ):
        with pytest.raises(RuntimeError, match="身份不匹配"):
            workflow.cleanup_pending("synthetic@example.test")
        workflow.session.account.open_deactivation.assert_not_called()
        remove.assert_not_called()


def test_deleted_phase_never_relogs_or_deletes_a_second_time() -> None:
    """验证注销后重入注册失败的恢复阶段不会再登录已删除账号或重复删除。"""

    workflow = registration_workflow()
    pending = json.dumps({"password": "synthetic-password", "phase": "deleted"})
    with (
        patch("mobile_ui.workflows.email_registration.read_keychain_secret", return_value=pending),
        patch("mobile_ui.workflows.email_registration.delete_keychain_secret") as remove,
    ):
        workflow.cleanup_pending("synthetic@example.test")
        workflow.session.sign_in.assert_not_called()
        workflow.session.account.confirm_deactivation.assert_not_called()
        workflow.registration.wait_until_verification_loaded.assert_called_once()
        workflow.session.driver.terminate_app.assert_called_once_with(workflow.session.bundle_id)
        workflow.session.driver.activate_app.assert_called_once_with(workflow.session.bundle_id)
        remove.assert_called_once()


def test_current_run_owned_session_can_clean_an_unexpected_registration() -> None:
    """验证本轮提交前已登记的新建会话可清理异常注册，但旧运行不得借用当前登录态。"""

    workflow = registration_workflow()
    workflow.session.identity.return_value = "new-user"
    pending = json.dumps({"password": "", "run_token": "current-test-run"})
    with (
        patch("mobile_ui.workflows.email_registration.read_keychain_secret", return_value=pending),
        patch("mobile_ui.workflows.email_registration.write_keychain_secret") as store,
        patch("mobile_ui.workflows.email_registration.delete_keychain_secret"),
    ):
        workflow.cleanup_pending("synthetic@example.test")
        workflow.session.sign_in.assert_not_called()
        workflow.session.account.confirm_deactivation.assert_called_once()
        assert json.loads(store.call_args.args[2])["phase"] == "deleted"


def test_registration_rejection_clears_only_a_proven_uncreated_submission() -> None:
    """验证明确拒绝并保留密码表单时解除清理，未出现拒绝或意外登录则必须保留义务。"""

    workflow = registration_workflow()
    workflow.session.account.is_logged_in.return_value = False
    guard = RegistrationCleanupGuard("synthetic@example.test")
    delete = Mock()
    guard.mark_account_created(delete)
    with patch("mobile_ui.workflows.email_registration.delete_keychain_secret") as remove:
        workflow.assert_submission_rejected(guard.email, "请输入密码", guard)
        assert not guard.needs_cleanup()
        remove.assert_called_once()
        delete.assert_not_called()


def test_registration_inflight_record_is_stored_before_any_password_submit() -> None:
    """验证恢复记录先写入钥匙串，页面点击不会先于持久化记录发生。"""

    workflow = registration_workflow()
    workflow.session.account.is_logged_in.return_value = False
    guard = RegistrationCleanupGuard("synthetic@example.test")
    with (
        patch("mobile_ui.workflows.email_registration.read_keychain_secret", return_value=None),
        patch("mobile_ui.workflows.email_registration.write_keychain_secret") as store,
    ):
        workflow.register_submission(guard.email, "synthetic-only", guard)
        store.assert_called_once()
        assert guard.needs_cleanup()
        workflow.registration.submit_password.assert_not_called()
        assert "synthetic@example.test" not in repr(guard)


def test_unknown_registration_record_cannot_be_overwritten_by_another_case() -> None:
    """真实遇到结果不明时，后续用例不能覆盖密码和运行归属；恢复义务必须保留。"""
    workflow = registration_workflow()
    guard = RegistrationCleanupGuard("synthetic@example.test")
    with (
        patch(
            "mobile_ui.workflows.email_registration.read_keychain_secret",
            return_value='{"password":"synthetic-old","run_token":"older-run"}',
        ),
        patch("mobile_ui.workflows.email_registration.write_keychain_secret") as store,
    ):
        with pytest.raises(RuntimeError, match="禁止覆盖"):
            workflow.register_submission(guard.email, "synthetic-new", guard)
        store.assert_not_called()
        workflow.registration.submit_password.assert_not_called()
        assert not guard.needs_cleanup()


def test_accepted_length_rejected_by_app_is_a_product_failure_not_cleanup_failure() -> None:
    """验证长度规格不一致时先核验拒绝并解除创建义务，再报告注册验收失败。"""

    workflow = registration_workflow()
    workflow.reader = Mock()
    workflow.reader.settings.address = "synthetic@example.test"
    workflow.cleanup_pending = Mock()
    workflow.register_submission = Mock()
    workflow.assert_submission_rejected = Mock()
    workflow.registration.wait_until.return_value = "建议密码长度在8-16个字符"
    guard = RegistrationCleanupGuard("synthetic@example.test")
    with pytest.raises(AssertionError, match="当前App拒绝"):
        workflow.run_round_trip(guard.email, "Aa1234", guard)
    workflow.assert_submission_rejected.assert_called_once_with(
        guard.email, "建议密码长度在8-16个字符", guard
    )
    workflow.session.identity.assert_not_called()


def test_password_input_failure_before_confirm_creates_no_registration_obligation() -> None:
    """密码尚未提交就输入失败时不创建清理义务，不会尝试登录不存在的账号。"""
    workflow = registration_workflow()
    workflow.reader = Mock()
    workflow.reader.settings.address = "synthetic@example.test"
    workflow.cleanup_pending = Mock()
    workflow.register_submission = Mock()
    workflow.registration.enter_password.side_effect = AssertionError("输入未就绪")
    guard = RegistrationCleanupGuard("synthetic@example.test")
    with pytest.raises(AssertionError, match="输入未就绪"):
        workflow.create_test_account(guard.email, "Aa123456", guard)
    workflow.register_submission.assert_not_called()
    workflow.registration.confirm_password_form.assert_not_called()
    assert not guard.needs_cleanup()


def test_registration_journal_is_persisted_after_input_and_before_confirm() -> None:
    """输入成功后、实际提交前必须落盘，提交应答丢失时仍有原密码可恢复。"""
    workflow = registration_workflow()
    workflow.reader = Mock()
    workflow.reader.settings.address = "synthetic@example.test"
    workflow.cleanup_pending = Mock()
    workflow.session.account.is_logged_in.return_value = False
    workflow.registration.wait_until.return_value = "created"
    workflow.session.identity.return_value = "same-user"
    events = []
    workflow.registration.enter_password.side_effect = lambda _: events.append("input")
    workflow.registration.confirm_password_form.side_effect = lambda: events.append("confirm")
    guard = RegistrationCleanupGuard("synthetic@example.test")
    with (
        patch("mobile_ui.workflows.email_registration.read_keychain_secret", return_value=None),
        patch(
            "mobile_ui.workflows.email_registration.write_keychain_secret",
            side_effect=lambda *_: events.append("journal"),
        ),
    ):
        assert workflow.create_test_account(guard.email, "Aa123456", guard) == "same-user"
    assert events[:3] == ["input", "journal", "confirm"]
    assert guard.needs_cleanup()
