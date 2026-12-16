import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from mobile_ui.workflows import email_resilience
from mobile_ui.workflows.email_registration import REGISTRATION_PENDING_SERVICE
from mobile_ui.workflows.email_resilience import EmailResilienceWorkflow


@pytest.fixture(params=("registration", "password_reset"))
def journal_flow(request, monkeypatch):
    """用隔离内存钥匙串验证真实恢复编排约束，不访问系统或真实账号。"""
    state = {}
    writes = []
    kind = request.param
    service = (
        REGISTRATION_PENDING_SERVICE
        if kind == "registration"
        else "synthetic-original-pending-reset"
    )
    context = SimpleNamespace(
        kind=kind,
        email="synthetic@example.invalid",
        original_service="synthetic-original",
        registration_flow=Mock(),
        guard=Mock(),
    )

    def read(service, email, missing_ok=False):
        """只读取当前合成键，区分未登记与已存在的恢复记录。"""
        return state.get((service, email), "")

    def write(service, email, value):
        """保存原始序列化字节，供重用和未被覆盖的断言核对。"""
        writes.append(value)
        state[service, email] = value

    def register(email, password, guard):
        """模拟注册提交守卫第一次登记运行归属与原候选密码。"""
        write(service, email, json.dumps({"password": password, "run_token": "owned-test-run"}))

    monkeypatch.setattr(email_resilience, "read_keychain_secret", read)
    monkeypatch.setattr(email_resilience, "write_keychain_secret", write)
    context.registration_flow.register_submission.side_effect = register
    return EmailResilienceWorkflow(context), state, writes, service


def test_same_candidate_reuses_exact_durable_record_after_network_error(journal_flow):
    """密码阶段故障前后重用同一记录，只登记一次，避免把正常恢复误报为覆盖旧记录。"""
    flow, state, writes, service = journal_flow
    flow.record_password_submission("Synthetic123")
    original = state[service, flow.context.email]
    flow.record_password_submission("Synthetic123")
    assert state[service, flow.context.email] == original
    assert len(writes) == 1


def test_foreign_pending_record_is_never_overwritten(journal_flow):
    """用例开始时已有恢复义务必须停止，不能用本轮新密码覆盖。"""
    flow, state, writes, service = journal_flow
    original = '{"candidate":"synthetic-existing"}'
    state[service, flow.context.email] = original
    with pytest.raises(RuntimeError, match="其他未完成"):
        flow.record_password_submission("Synthetic123")
    assert state[service, flow.context.email] == original
    assert not writes
    flow.context.registration_flow.register_submission.assert_not_called()


def test_changed_candidate_is_rejected_without_rewriting_original(journal_flow):
    """应答丢失后不得生成另一候选；必须保留首次登记的密码完成恢复。"""
    flow, state, writes, service = journal_flow
    flow.record_password_submission("Synthetic123")
    original = state[service, flow.context.email]
    with pytest.raises(RuntimeError, match="发生变化"):
        flow.record_password_submission("Different456")
    assert state[service, flow.context.email] == original
    assert len(writes) == 1


def test_changed_durable_record_blocks_another_submission(journal_flow):
    """故障期间落盘记录被其他动作改变时，停止提交且不覆盖变化后的记录。"""
    flow, state, writes, service = journal_flow
    flow.record_password_submission("Synthetic123")
    changed = '{"phase":"changed-by-another-owner"}'
    state[service, flow.context.email] = changed
    with pytest.raises(RuntimeError, match="发生变化"):
        flow.record_password_submission("Synthetic123")
    assert state[service, flow.context.email] == changed
    assert len(writes) == 1
