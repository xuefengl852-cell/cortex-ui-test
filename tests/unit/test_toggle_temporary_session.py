from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from mobile_ui.workflows.app_toggle import ToggleRestorationError
from tests.fixtures.app_toggle_fixtures import (
    registration_email_for_toggle,
    restore_toggle_then_cleanup,
    toggle_workflow,
)


@pytest.mark.parametrize("role", ("login", "password_reset"))
def test_temporary_toggle_never_registers_a_long_lived_account(role):
    """注册邮箱与长期身份相同时，在任何注册或注销操作前拒绝。"""
    email = "only-test@example.invalid"
    reader = SimpleNamespace(settings=SimpleNamespace(address=email))
    with pytest.raises(ValueError, match="不能复用"):
        registration_email_for_toggle(
            {"registration": {"email": email}, role: {"email": email}}, reader
        )


@pytest.mark.parametrize("address", ("", "other@example.invalid"))
def test_temporary_toggle_requires_the_exact_independent_mailbox(address):
    """缺少邮箱或收件邮箱不一致时不允许为其他邮箱创建临时用户。"""
    reader = SimpleNamespace(settings=SimpleNamespace(address="only-test@example.invalid"))
    with pytest.raises(ValueError, match="匹配"):
        registration_email_for_toggle({"registration": {"email": address}}, reader)


def test_temporary_toggle_cannot_disable_account_deletion():
    """关闭最终注销的配置不允许用于临时用户模式。"""
    email = "only-test@example.invalid"
    reader = SimpleNamespace(settings=SimpleNamespace(address=email))
    with pytest.raises(ValueError, match="最终注销"):
        registration_email_for_toggle(
            {"registration": {"email": email, "cleanup": {"delete_account_after_test": False}}},
            reader,
        )


def test_account_deletion_runs_only_after_verified_binding_restore():
    """绑定恢复完成且记录无遗留后，才执行临时账号注销。"""
    order = []
    flow = Mock()
    flow.restore.side_effect = lambda: order.append("binding_restored")
    guard = Mock()
    guard.needs_cleanup.return_value = True
    guard.cleanup.side_effect = lambda: order.append("account_deleted")
    probe = Mock()
    probe.has_pending_recovery.return_value = False
    restore_toggle_then_cleanup(flow, guard, probe)
    assert order == ["binding_restored", "account_deleted"]


def test_failed_binding_restore_preserves_the_temporary_account():
    """绑定恢复失败时不以删除账号替代恢复，也不覆盖原异常。"""
    flow = Mock()
    flow.restore.side_effect = ToggleRestorationError("pending")
    guard, probe = Mock(), Mock()
    with pytest.raises(ToggleRestorationError):
        restore_toggle_then_cleanup(flow, guard, probe)
    guard.cleanup.assert_not_called()


def test_pending_record_prevents_deletion_even_without_a_ready_flow():
    """用户准备途中存在绑定义务时，也保留临时账号和钥匙串恢复凭据。"""
    guard, probe = Mock(), Mock()
    guard.needs_cleanup.return_value = True
    probe.has_pending_recovery.return_value = True
    with pytest.raises(ToggleRestorationError):
        restore_toggle_then_cleanup(None, guard, probe)
    guard.cleanup.assert_not_called()


def test_old_binding_obligation_blocks_registration_before_reading_mail(monkeypatch):
    """旧绑定未恢复时，临时用户模式不收码、不注册、不注销。"""
    module = "tests.fixtures.app_toggle_fixtures"
    monkeypatch.setattr(f"{module}.AppToggleWorkflow.has_pending_recovery", lambda _: True)
    create = Mock()
    monkeypatch.setattr(f"{module}.EmailRegistrationWorkflow", create)
    request = SimpleNamespace(
        config=Mock(), session=SimpleNamespace(shouldstop=False), getfixturevalue=Mock()
    )
    request.config.getoption.return_value = "registration"
    driver = Mock()
    driver.get_settings.return_value = {"waitForIdleTimeout": 10}
    settings = SimpleNamespace(ios=SimpleNamespace(bundle_id="com.keyirobot.loona-dm", udid="test"))
    generator = toggle_workflow.__wrapped__(request, driver, settings, {}, {}, Mock())
    with pytest.raises(ToggleRestorationError):
        next(generator)
    request.getfixturevalue.assert_not_called()
    create.assert_not_called()
