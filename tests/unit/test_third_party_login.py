from __future__ import annotations

from unittest.mock import Mock

import pytest

from mobile_ui.config import LOONA_BUNDLE_IDS
from mobile_ui.pages.loona.account_settings_page import AccountSettingsPage
from mobile_ui.workflows.third_party_login import ThirdPartyLoginWorkflow


@pytest.mark.parametrize("value", ("", "用户 ID", "设备 ID", "123", "１２３４５６７８９", "x" * 19))
def test_user_identity_rejects_missing_or_adjacent_field_values(value) -> None:
    """验证缺失ID、旁边的标题、短数字及全角数字均不能当作有效身份。"""

    page = AccountSettingsPage(Mock())
    page.find_visible = Mock()
    element = Mock()
    element.get_attribute.return_value = value
    element.text = value
    page.find_all = Mock(return_value=[element])
    with pytest.raises(AssertionError, match="身份格式"):
        page.user_id()


@pytest.mark.parametrize("count", (0, 2))
def test_user_identity_rejects_missing_or_duplicate_elements(count) -> None:
    """验证用户ID元素缺失或重复时失败，不随意选择第一个。"""

    page = AccountSettingsPage(Mock())
    page.find_visible = Mock()
    page.find_all = Mock(return_value=[Mock()] * count)
    with pytest.raises(AssertionError, match="缺失或重复"):
        page.user_id()


def test_user_identity_accepts_current_numeric_id_format() -> None:
    """验证当前十九位数字用户ID可读取，但不会通过普通步骤参数输出。"""

    page = AccountSettingsPage(Mock())
    page.find_visible = Mock()
    element = Mock()
    element.get_attribute.return_value = "1234567890123456789"
    page.find_all = Mock(return_value=[element])
    assert page.user_id() == "1234567890123456789"


def make_workflow() -> ThirdPartyLoginWorkflow:
    """构造不接触手机的登录闭环页面替身。"""

    home = Mock()
    home.active_bundle_id.return_value = LOONA_BUNDLE_IDS["global"]
    home.is_welcome_screen_visible.return_value = False
    account = Mock()
    account.is_logged_in.return_value = True
    account.user_id.return_value = "1234567890123456789"
    return ThirdPartyLoginWorkflow(home, account, Mock())


@pytest.mark.parametrize("failure", ("foreign-app", "logged-out", "welcome", "wrong-user"))
def test_login_identity_cannot_pass_with_weak_or_wrong_evidence(failure) -> None:
    """验证授权网页消失不足以通过，前台、登录态及预期用户身份必须全部正确。"""

    workflow = make_workflow()
    if failure == "foreign-app":
        workflow.home.active_bundle_id.return_value = "com.example.unrelated"
    elif failure == "logged-out":
        workflow.account.is_logged_in.return_value = False
    elif failure == "welcome":
        workflow.home.is_welcome_screen_visible.return_value = True
    else:
        workflow.account.user_id.return_value = "9999999999999999999"
    with pytest.raises(AssertionError):
        workflow.assert_expected_identity("1234567890123456789")


def test_relaunch_assertion_really_restarts_and_checks_identity() -> None:
    """验证持久化断言实际重启被测 App，并再次读取真实用户身份。"""

    workflow = make_workflow()
    workflow.assert_expected_identity = Mock()
    workflow.assert_relaunch_persists("1234567890123456789")
    workflow.home.terminate_app.assert_called_once_with(LOONA_BUNDLE_IDS["global"])
    workflow.home.activate_app.assert_called_once_with(LOONA_BUNDLE_IDS["global"])
    workflow.account.wait_until_logged_in.assert_called_once()
    workflow.assert_expected_identity.assert_called_once_with("1234567890123456789")


def test_repeat_login_runs_logout_provider_and_identity_in_order() -> None:
    """验证重复登录不是只读旧会话，而是依次退出、重新认证、再核验用户。"""

    workflow = make_workflow()
    events = []
    workflow.logout_to_welcome = Mock(side_effect=lambda: events.append("logout"))
    workflow.assert_expected_identity = Mock(side_effect=lambda _: events.append("identity"))
    workflow.assert_repeat_login(lambda: events.append("provider"), "1234567890123456789")
    assert events == ["logout", "provider", "identity"]
