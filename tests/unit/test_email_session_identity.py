from unittest.mock import Mock, patch

import pytest

from mobile_ui.workflows.email_session import EmailSessionWorkflow


@pytest.mark.parametrize(
    "details_states,waits,opens",
    (
        ([True], False, False),
        ([False, False], True, True),
        ([False, True], True, False),
    ),
    ids=("already-account-details", "login-home", "details-loaded-during-wait"),
)
def test_identity_reads_real_details_without_waiting_for_inapplicable_home_markers(
    details_states, waits, opens
) -> None:
    """账号详情页本身没有首页登录标记；重复读取仍须核验唯一用户ID，不能错误等待首页。"""

    workflow = object.__new__(EmailSessionWorkflow)
    workflow.account = Mock()
    workflow.account.is_account_settings_loaded.side_effect = details_states
    workflow.account.user_id.return_value = "synthetic-verified-id"
    assert workflow.identity() == "synthetic-verified-id"
    workflow.account.user_id.assert_called_once_with()
    if waits:
        workflow.account.wait_until_logged_in.assert_called_once_with(timeout=60)
    else:
        workflow.account.wait_until_logged_in.assert_not_called()
    if opens:
        workflow.account.open_settings.assert_called_once_with()
        workflow.account.open_account_settings.assert_called_once_with()
    else:
        workflow.account.open_settings.assert_not_called()
        workflow.account.open_account_settings.assert_not_called()


@pytest.mark.parametrize(
    "rejected,details,home,expected",
    (
        ("locked", False, False, "denied"),
        (None, True, False, "authenticated"),
        (None, False, True, "authenticated"),
        (None, False, False, None),
    ),
)
def test_login_outcome_distinguishes_real_pages_and_keeps_unknown_unaccepted(
    rejected, details, home, expected
) -> None:
    """验证详情页不能漏判已登录，未知页面不能假通过锁定断言，明确拒绝不依赖页面跳走。"""

    workflow = object.__new__(EmailSessionWorkflow)
    workflow.driver = Mock()
    workflow.bundle_id = "synthetic.app"
    workflow.home = Mock()
    workflow.home.active_bundle_id.return_value = workflow.bundle_id
    workflow.account = Mock()
    workflow.account.is_account_settings_loaded.return_value = details
    workflow.account.is_logged_in.return_value = home
    workflow.account.user_id.return_value = "synthetic-id"
    page_kind = "account_details" if details else "home" if home else None
    with (
        patch("mobile_ui.workflows.email_session.classify_login_rejection", return_value=rejected),
        patch("mobile_ui.workflows.email_session.authenticated_page_kind", return_value=page_kind),
    ):
        assert workflow.login_outcome("synthetic-error", "synthetic-id") == expected
    workflow.account.is_logged_in.assert_not_called()
    workflow.account.is_account_settings_loaded.assert_not_called()
    if details and not rejected:
        workflow.account.user_id.assert_called_once_with()


def test_login_outcome_cannot_accept_another_accounts_details() -> None:
    """详情页出现也必须是已知临时账号，其他身份不能被当成正确凭据登录。"""

    workflow = object.__new__(EmailSessionWorkflow)
    workflow.driver = Mock()
    workflow.bundle_id = "synthetic.app"
    workflow.home = Mock()
    workflow.home.active_bundle_id.return_value = workflow.bundle_id
    workflow.account = Mock()
    workflow.account.is_account_settings_loaded.return_value = True
    workflow.account.user_id.return_value = "other-synthetic-id"
    with (
        patch("mobile_ui.workflows.email_session.classify_login_rejection", return_value=None),
        patch(
            "mobile_ui.workflows.email_session.authenticated_page_kind",
            return_value="account_details",
        ),
    ):
        with pytest.raises(AssertionError, match="身份"):
            workflow.login_outcome("synthetic-error", "expected-synthetic-id")


def test_springboard_settings_icon_is_not_a_login_result() -> None:
    """系统主屏幕即使显示同名设置按钮，也不能被识别为 Loona 已登录。"""

    workflow = object.__new__(EmailSessionWorkflow)
    workflow.driver = Mock()
    workflow.driver.page_source = '<r><XCUIElementTypeButton name="设置" visible="true"/></r>'
    workflow.home = Mock()
    workflow.home.active_bundle_id.return_value = "com.apple.springboard"
    workflow.bundle_id = "synthetic.app"

    with pytest.raises(RuntimeError, match="Loona 不在前台"):
        workflow.login_outcome("synthetic-error", "synthetic-id")
