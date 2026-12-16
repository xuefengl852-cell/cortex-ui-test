from unittest.mock import MagicMock, patch

import pytest

from mobile_ui.workflows.password_reset import (
    PasswordResetRecoveryError,
    PasswordResetWorkflow,
    PasswordSubmissionRejected,
)


@pytest.mark.parametrize("restore_fails", (False, True))
def test_password_reset_restores_original_after_login_failure(restore_fails: bool) -> None:
    """验证临时密码登录失败时仍恢复原密码，恢复失败则保留钥匙串凭据。"""

    workflow = object.__new__(PasswordResetWorkflow)
    workflow.home = MagicMock()
    workflow.code_reader = MagicMock()
    workflow.code_reader.settings.address = "test@example.invalid"
    calls: list[str] = []

    def reset(email: str, password: str, before_submit=None) -> None:
        """模拟一次改密，并在恢复阶段按参数注入失败。"""

        calls.append(password)
        if before_submit:
            before_submit()
        elif restore_fails:
            raise TimeoutError("模拟恢复失败")

    workflow.reset_password = MagicMock(side_effect=reset)
    workflow.verify_password_rejected = MagicMock()
    workflow.verify_password_login = MagicMock(
        side_effect=[
            "synthetic-user",
            AssertionError("登录失败"),
            "synthetic-user",
            "synthetic-user",
        ]
    )
    with (
        patch(
            "mobile_ui.workflows.password_reset.read_keychain_secret",
            side_effect=["original", ""],
        ),
        patch("mobile_ui.workflows.password_reset.write_keychain_secret") as store,
        patch("mobile_ui.workflows.password_reset.delete_keychain_secret") as remove,
    ):
        with pytest.raises(RuntimeError if restore_fails else AssertionError):
            workflow.run_round_trip("test@example.invalid", "test-original")
        assert len(calls) == 2
        assert calls[-1] == "original"
        assert store.call_count == 1
        if restore_fails:
            remove.assert_not_called()
        else:
            remove.assert_called_once_with("test-original-pending-reset", "test@example.invalid")


def test_explicit_password_rejection_verifies_original_before_clearing_pending() -> None:
    """验证新密码被前端明确拒绝时仍核验原密码及同一身份，不无谓再次重置原密码。"""

    workflow = object.__new__(PasswordResetWorkflow)
    workflow.home = MagicMock()
    workflow.code_reader = MagicMock()
    workflow.code_reader.settings.address = "test@example.invalid"

    def rejected(email, password, before_submit=None):
        """模拟已登记提交义务后收到明确长度校验拒绝。"""

        before_submit()
        raise PasswordSubmissionRejected("synthetic rejection")

    workflow.reset_password = MagicMock(side_effect=rejected)
    workflow.verify_password_login = MagicMock(return_value="synthetic-user")
    with (
        patch(
            "mobile_ui.workflows.password_reset.read_keychain_secret", side_effect=["original", ""]
        ),
        patch("mobile_ui.workflows.password_reset.write_keychain_secret"),
        patch("mobile_ui.workflows.password_reset.delete_keychain_secret") as remove,
    ):
        with pytest.raises(PasswordSubmissionRejected):
            workflow.run_round_trip("test@example.invalid", "test-original", 6)
        assert workflow.reset_password.call_count == 1
        assert workflow.verify_password_login.call_count == 2
        remove.assert_called_once()


def test_password_reset_verifies_both_superseded_passwords_and_same_identity() -> None:
    """验证完整成功链路分别拒绝旧密码和临时密码，并在清除恢复义务前核验原身份。"""

    workflow = object.__new__(PasswordResetWorkflow)
    workflow.home = MagicMock()
    workflow.code_reader = MagicMock()
    workflow.code_reader.settings.address = "test@example.invalid"

    def reset(email, password, before_submit=None):
        """模拟密码提交，只在变更前调用持久恢复义务标记。"""

        if before_submit:
            before_submit()

    workflow.reset_password = MagicMock(side_effect=reset)
    workflow.verify_password_login = MagicMock(return_value="synthetic-user")
    workflow.verify_password_rejected = MagicMock()
    with (
        patch(
            "mobile_ui.workflows.password_reset.read_keychain_secret", side_effect=["original", ""]
        ),
        patch("mobile_ui.workflows.password_reset.write_keychain_secret") as store,
        patch("mobile_ui.workflows.password_reset.delete_keychain_secret") as remove,
    ):
        workflow.run_round_trip("test@example.invalid", "test-original", 12)
        temporary = store.call_args.args[2]
        assert len(temporary) == 12
        assert [call.args[1] for call in workflow.verify_password_login.call_args_list] == [
            "original",
            temporary,
            temporary,
            "original",
            "original",
        ]
        assert [call.args[1] for call in workflow.verify_password_rejected.call_args_list] == [
            "original",
            temporary,
        ]
        assert workflow.reset_password.call_args_list[-1].args[1] == "original"
        remove.assert_called_once_with("test-original-pending-reset", "test@example.invalid")


def test_pending_reset_recovery_failure_keeps_the_recovery_obligation() -> None:
    """验证重跑前恢复失败会抛出专用停测异常，不能删除未完成的恢复记录。"""

    workflow = object.__new__(PasswordResetWorkflow)
    workflow.reset_password = MagicMock(side_effect=TimeoutError("synthetic timeout"))
    workflow.verify_password_login = MagicMock()
    with (
        patch(
            "mobile_ui.workflows.password_reset.read_keychain_secret",
            side_effect=["pending", "original"],
        ),
        patch("mobile_ui.workflows.password_reset.delete_keychain_secret") as remove,
    ):
        with pytest.raises(PasswordResetRecoveryError):
            workflow.recover_pending("test@example.invalid", "test-original")
        workflow.verify_password_login.assert_not_called()
        remove.assert_not_called()
