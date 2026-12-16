from unittest.mock import Mock

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.workflows.email_registration import EmailRegistrationWorkflow
from mobile_ui.workflows.email_session import EmailSessionWorkflow


def test_registration_journey_proves_explicit_login_before_testing_that_session_relaunch():
    """核心链路必须真实重登同一身份，再验证该登录态；首次会话由独立用例断言。"""
    flow = object.__new__(EmailRegistrationWorkflow)
    flow.session = Mock(spec=EmailSessionWorkflow)
    events = []
    flow.create_test_account = Mock(side_effect=lambda *_: events.append("registered") or "same-id")
    flow.session.sign_in.side_effect = lambda *_: events.append("relogged") or "same-id"
    flow.session.assert_relaunch_preserves.side_effect = lambda *_: events.append("relaunched")
    flow.run_round_trip("synthetic@example.test", "Synthetic123", Mock())
    assert events == ["registered", "relogged", "relaunched"]


@pytest.mark.parametrize("welcome", (True, False))
def test_relaunch_welcome_has_a_clear_failure_without_hiding_other_navigation_errors(welcome):
    """真实欢迎页应明确报登录态未保持，其他未知页面仍保留原导航超时。"""
    flow = EmailSessionWorkflow(Mock(), "com.keyirobot.loona-dm")
    flow.home = Mock()
    flow.home.active_bundle_id.return_value = flow.bundle_id
    flow.home.is_welcome_screen_visible.return_value = welcome
    flow.identity = Mock(side_effect=TimeoutException())
    expected = AssertionError if welcome else TimeoutException
    with pytest.raises(expected):
        flow.assert_relaunch_preserves("same-id")
