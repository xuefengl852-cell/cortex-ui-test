from contextlib import contextmanager
from unittest.mock import Mock

import pytest

from tests.auth.global_app.test_global_email_resilience_ui import fault_body_evidence
from tests.hooks import network_evidence_hooks


def test_capture_happens_before_radio_restore_and_keeps_original_failure(monkeypatch):
    """故障现场必须在切回系统设置之前保存，原业务异常仍向外传递。"""
    events = []
    capture = Mock(side_effect=lambda *_: events.append("captured_current_app"))
    monkeypatch.setattr(network_evidence_hooks, "capture_network_failure", capture)

    @contextmanager
    def fault():
        """模拟故障后必定恢复网络的外层管理器。"""
        try:
            yield
        finally:
            events.append("network_restored")

    with pytest.raises(ValueError, match="original failure"), fault(), fault_body_evidence("node"):
        raise ValueError("original failure")
    assert events == ["captured_current_app", "network_restored"]
    capture.assert_called_once_with("node", "fault_body_before_restoration")


def test_capture_error_does_not_mask_business_error(monkeypatch):
    """截图采集自身异常不能替换正文异常或阻止外层恢复。"""
    monkeypatch.setattr(
        network_evidence_hooks, "capture_network_failure", Mock(side_effect=RuntimeError)
    )
    with pytest.raises(ValueError, match="business error"), fault_body_evidence("node"):
        raise ValueError("business error")


def test_successful_fault_body_is_not_a_failure_capture(monkeypatch):
    """成功步骤不保存认证截图，也不伪造失败证据。"""
    capture = Mock()
    monkeypatch.setattr(network_evidence_hooks, "capture_network_failure", capture)
    with fault_body_evidence("node"):
        pass
    capture.assert_not_called()
