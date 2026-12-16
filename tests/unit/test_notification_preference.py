from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from mobile_ui.locators.loona import AccountSettingsLocators
from mobile_ui.pages.loona.account_settings_page import AccountSettingsPage
from mobile_ui.workflows import notification_preference as preferences
from mobile_ui.workflows.notification_preference import (
    NotificationPreferenceWorkflow,
    NotificationRestorationError,
)
from tests.hooks.allure_hooks import stop_on_auth_recovery_error

EMAIL = "notification-test@example.test"
USER_ID = "100000001"


@pytest.fixture()
def preference_rig(monkeypatch):
    """构造已获系统授权的专用账号和可核验的关闭指引。"""

    session = Mock()
    session.assert_relaunch_preserves = Mock()
    session.sign_in.return_value = USER_ID
    session.identity.return_value = USER_ID
    session.account.notification_enabled.return_value = True
    pending = Mock(return_value="")
    monkeypatch.setattr(preferences, "read_keychain_secret", pending)
    return NotificationPreferenceWorkflow(session), session, pending


def test_system_notification_guidance_and_relaunch_are_verified(preference_rig):
    """核验授权状态、关闭指引、重新进入、重启保持和最后退出。"""

    flow, session, pending = preference_rig
    flow.run(EMAIL, "synthetic-password")
    pending.assert_called_once_with(
        preferences.NOTIFICATION_PENDING_SERVICE, EMAIL, missing_ok=True
    )
    assert session.account.mock_calls == [
        call.notification_enabled(),
        call.open_notification_disable_guidance(),
        call.dismiss_notification_disable_guidance(),
        call.notification_enabled(),
        call.reopen_account_settings(),
        call.notification_enabled(),
        call.notification_enabled(),
        call.dismiss_notification_disable_guidance(),
    ]
    session.assert_relaunch_preserves.assert_called_once_with(USER_ID)
    session.home.wait_until_welcome_loaded.assert_called_once()


def test_disabled_permission_does_not_trigger_native_request(preference_rig):
    """初态未授权时只报告准入条件，避免自动发起系统授权。"""

    flow, session, _ = preference_rig
    session.account.notification_enabled.return_value = False
    with pytest.raises(AssertionError, match="系统授权"):
        flow.run(EMAIL, "synthetic-password")
    session.account.open_notification_disable_guidance.assert_not_called()
    session.home.wait_until_welcome_loaded.assert_called_once()


def test_existing_record_stops_before_login_or_permission_actions(preference_rig):
    """旧恢复记录须单独核验，不能被当前已授权测试覆盖。"""

    flow, session, pending = preference_rig
    pending.return_value = '{"user_id":"100000001","original":false}'
    with pytest.raises(NotificationRestorationError) as error:
        flow.run(EMAIL, "synthetic-password")
    session.sign_in.assert_not_called()
    session.account.open_notification_disable_guidance.assert_not_called()
    item = SimpleNamespace(session=SimpleNamespace(shouldstop=None))
    assert stop_on_auth_recovery_error(item, error.value)
    assert item.session.shouldstop


def test_permission_loss_after_relaunch_fails_and_exits(preference_rig):
    """重启后的开关异常记为失败，并执行返回欢迎页。"""

    flow, session, _ = preference_rig
    session.account.notification_enabled.side_effect = [True, True, True, False]
    with pytest.raises(AssertionError, match="系统授权"):
        flow.run(EMAIL, "synthetic-password")
    session.home.wait_until_welcome_loaded.assert_called_once()


@pytest.mark.parametrize("relaunch_fails", [False, True])
def test_system_permission_restores_original_after_change(
    preference_rig, monkeypatch, relaunch_fails
):
    """应用重启验证失败时也必须先恢复系统权限，再清除恢复记录。"""

    flow, session, _ = preference_rig
    session.bundle_id = "com.keyirobot.loona-dm"
    ios = Mock()
    ios.notification_permission_enabled.return_value = True
    write_record = Mock()
    delete_record = Mock()
    monkeypatch.setattr(preferences, "IOSSettingsPage", Mock(return_value=ios))
    monkeypatch.setattr(preferences, "write_keychain_secret", write_record)
    monkeypatch.setattr(preferences, "delete_keychain_secret", delete_record)
    if relaunch_fails:
        session.assert_relaunch_preserves.side_effect = [RuntimeError("test interruption"), None]
        with pytest.raises(RuntimeError, match="test interruption"):
            flow.run_system_permission_round_trip(EMAIL, "synthetic-password", "test-device")
    else:
        flow.run_system_permission_round_trip(EMAIL, "synthetic-password", "test-device")

    key = "com.keyirobot.loona-dm:test-device"
    write_record.assert_called_once_with(preferences.SYSTEM_PERMISSION_PENDING_SERVICE, key, "1")
    assert ios.set_notification_permission.call_args_list == [call(False), call(True)]
    delete_record.assert_called_once_with(preferences.SYSTEM_PERMISSION_PENDING_SERVICE, key)
    session.home.wait_until_welcome_loaded.assert_called_once()


@pytest.mark.parametrize("guidance_visible", [True, False])
def test_dismiss_only_acknowledges_the_identified_guidance(guidance_visible):
    """只对已匹配的关闭指引点知道了，保留其他弹窗。"""

    page = AccountSettingsPage(Mock())
    page.is_displayed = Mock(return_value=guidance_visible)
    page.wait_until_gone = Mock()

    page.dismiss_notification_disable_guidance()

    locator = AccountSettingsLocators.NOTIFICATION_DISABLE_ALERT
    page.is_displayed.assert_called_once_with(locator, timeout=2)
    if guidance_visible:
        page.driver.execute_script.assert_called_once_with(
            "mobile: alert", {"action": "accept", "buttonLabel": "知道了"}
        )
        page.wait_until_gone.assert_called_once_with(locator, timeout=8)
    else:
        page.driver.execute_script.assert_not_called()


@pytest.mark.parametrize("value,expected", [("0", False), ("1", True)])
def test_visible_notification_switch_reports_exact_native_values(value, expected):
    """只认可可见系统开关的确定0／1状态。"""

    page = AccountSettingsPage(Mock())
    page.find_visible = Mock()
    visible, hidden = Mock(), Mock()
    visible.is_displayed.return_value = True
    visible.get_attribute.return_value = value
    hidden.is_displayed.return_value = False
    page.find_all = Mock(return_value=[visible, hidden])
    assert page.notification_enabled() is expected


@pytest.mark.parametrize("value", [None, "", "unknown", "2"])
def test_unknown_native_values_are_not_treated_as_disabled(value):
    """读不到可验证状态时不推测开关原值，不进入写入流程。"""

    page = AccountSettingsPage(Mock())
    page.find_visible = Mock()
    element = Mock()
    element.is_displayed.return_value = True
    element.get_attribute.return_value = value
    page.find_all = Mock(return_value=[element])
    with pytest.raises(AssertionError, match="可核验"):
        page.notification_enabled()
