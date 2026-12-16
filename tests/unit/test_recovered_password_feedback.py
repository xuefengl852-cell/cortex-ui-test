from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from mobile_ui.core import auth_banner
from mobile_ui.workflows import email_resilience


@pytest.mark.parametrize("kind", ("registration", "password_reset"))
@pytest.mark.parametrize("feedback", ("request_failed", "network", "timeout"))
def test_restored_network_submission_error_stays_failed_and_journal_is_not_cleared(
    monkeypatch, kind, feedback
):
    """恢复后的正常提交若实际报错仍失败，及时采样也不能跳过成功断言或清除义务。"""
    context = SimpleNamespace(kind=kind, page=Mock(), reset_workflow=Mock())
    flow = email_resilience.EmailResilienceWorkflow(context)
    flow.stage = Mock(return_value="password")
    flow.record_password_submission = Mock()
    flow.submit_current = Mock()
    monkeypatch.setattr(email_resilience, "sample_network_feedback", Mock(return_value=feedback))
    with pytest.raises(auth_banner.AuthRequestFailed, match=feedback):
        flow.finish(password="SyntheticCandidate123")
    flow.record_password_submission.assert_called_once_with("SyntheticCandidate123")
    flow.submit_current.assert_called_once_with("password", double=False)
    context.page.wait_until.assert_not_called()
    context.reset_workflow.recover_pending.assert_not_called()


def test_network_feedback_sampler_does_not_read_foreign_app(monkeypatch):
    """非目标App既不截图也不等待，避免辅助采样捕获其他应用内容。"""
    driver = Mock(capabilities={"bundleId": "com.example.foreign"})
    observe = Mock()
    monkeypatch.setattr(auth_banner, "network_feedback_visible", observe)
    assert auth_banner.sample_network_feedback(driver) is None
    observe.assert_not_called()
