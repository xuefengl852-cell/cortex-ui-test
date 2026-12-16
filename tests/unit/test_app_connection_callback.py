from unittest.mock import Mock

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.workflows import app_connection as module


@pytest.mark.parametrize(
    "bound,foreground,browser_open,accepted",
    (
        (True, "test.bundle", False, True),
        (False, "test.bundle", False, False),
        (True, "unrelated.app", False, False),
        (True, "test.bundle", True, False),
    ),
)
def test_late_callback_requires_real_foreground_and_bound_card(
    monkeypatch, bound, foreground, browser_open, accepted
):
    """网页识别异常后只接受真实业务终态，缺少卡片或前台不符都保留原始异常。"""
    app = Mock()
    app.assert_account_identity = Mock()
    app.is_disconnected.return_value = True
    app.active_bundle_id.return_value = foreground
    app.driver.capabilities = {"bundleId": "test.bundle"}
    browser = Mock()
    browser.is_open.return_value = browser_open
    monkeypatch.setattr(module, "AuthorizationBrowserPage", lambda driver: browser)
    provider = Mock()
    provider.login_once.side_effect = AssertionError("official browser already closed")
    monkeypatch.setattr(module, "MicrosoftAuthorizationPage", lambda driver: provider)
    monkeypatch.setattr(
        module,
        "connection_states",
        lambda source: {"Microsoft Teams": "已连接/启用"} if bound else None,
    )
    calls = 0

    def wait(predicate, timeout):
        """先模拟已进入网页，随后按真实回调条件判定，不返回固定假成功。"""
        nonlocal calls
        calls += 1
        if calls == 1:
            return "browser"
        if predicate(None):
            return True
        raise TimeoutException()

    app.wait_until.side_effect = wait
    account = AgentAccount("Microsoft Teams", "test@example.invalid", "unused")
    flow = module.AppConnectionWorkflow(app)
    if accepted:
        flow.connect(account)
        app.wait_until_connected.assert_called_once_with(account.service)
        app.assert_account_identity.assert_called_once()
    else:
        with pytest.raises(AssertionError, match="official browser already closed"):
            flow.connect(account)
        app.wait_until_connected.assert_not_called()
        app.assert_account_identity.assert_not_called()
    provider.login_once.assert_called_once_with(account)
