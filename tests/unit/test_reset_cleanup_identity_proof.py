from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from mobile_ui.workflows import password_reset as module


def workflow():
    """创建无真机的恢复对象，只模拟清理所需的原密码和用户身份。"""
    flow = object.__new__(module.PasswordResetWorkflow)
    flow.home = SimpleNamespace(driver=Mock(), bundle_id="com.keyirobot.loona-dm")
    flow.verify_password_login = Mock(return_value="synthetic-user")
    return flow


def test_cleanup_requires_new_process_actual_original_login_same_id_and_unchanged_record(
    monkeypatch,
):
    """清理必须先重启，再实际提交原凭据；同身份和原记录都满足才删除义务。"""
    flow = workflow()
    read = Mock(side_effect=["owned-record", "SyntheticOriginal123", "owned-record"])
    delete = Mock()
    monkeypatch.setattr(module, "read_keychain_secret", read)
    monkeypatch.setattr(module, "delete_keychain_secret", delete)
    events = []
    flow.home.driver.terminate_app.side_effect = lambda _: events.append("terminate")
    flow.home.driver.activate_app.side_effect = lambda _: events.append("activate")
    flow.verify_password_login.side_effect = lambda *_: (
        events.append("credential_login") or "synthetic-user"
    )
    flow.verify_original_for_cleanup(
        "synthetic@example.test", "original", "synthetic-user", "owned-record"
    )
    assert events == ["terminate", "activate", "credential_login"]
    delete.assert_called_once_with("original-pending-reset", "synthetic@example.test")


@pytest.mark.parametrize("identity,record", (("", "owned-record"), ("synthetic-user", "")))
def test_missing_recovery_ownership_cannot_probe_or_clear(monkeypatch, identity, record):
    """缺少原身份或记录时不登录探测，更不能清除任意恢复义务。"""
    flow = workflow()
    delete = Mock()
    monkeypatch.setattr(module, "read_keychain_secret", Mock(return_value="owned-record"))
    monkeypatch.setattr(module, "delete_keychain_secret", delete)
    with pytest.raises(module.PasswordResetRecoveryError):
        flow.verify_original_for_cleanup("synthetic@example.test", "original", identity, record)
    flow.verify_password_login.assert_not_called()
    delete.assert_not_called()


@pytest.mark.parametrize(
    "actual_id,last_record",
    (
        ("different-user", "owned-record"),
        ("synthetic-user", "changed-record"),
    ),
)
def test_wrong_user_or_changed_journal_preserves_obligation(monkeypatch, actual_id, last_record):
    """即使凭据登录成功，身份不同或记录已改写仍必须保留恢复义务。"""
    flow = workflow()
    flow.verify_password_login.return_value = actual_id
    monkeypatch.setattr(
        module,
        "read_keychain_secret",
        Mock(side_effect=["owned-record", "SyntheticOriginal123", last_record]),
    )
    delete = Mock()
    monkeypatch.setattr(module, "delete_keychain_secret", delete)
    with pytest.raises(module.PasswordResetRecoveryError):
        flow.verify_original_for_cleanup(
            "synthetic@example.test", "original", "synthetic-user", "owned-record"
        )
    delete.assert_not_called()


def test_invalid_original_credential_preserves_obligation(monkeypatch):
    """原密码登录未证明成功时不试其他猜测密码，也不清理恢复记录。"""
    flow = workflow()
    flow.verify_password_login.side_effect = RuntimeError("synthetic login failure")
    monkeypatch.setattr(
        module, "read_keychain_secret", Mock(side_effect=["owned-record", "SyntheticOriginal123"])
    )
    delete = Mock()
    monkeypatch.setattr(module, "delete_keychain_secret", delete)
    with pytest.raises(module.PasswordResetRecoveryError):
        flow.verify_original_for_cleanup(
            "synthetic@example.test", "original", "synthetic-user", "owned-record"
        )
    flow.verify_password_login.assert_called_once()
    delete.assert_not_called()
