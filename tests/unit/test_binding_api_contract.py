from __future__ import annotations

import json
import stat
from dataclasses import replace
from uuid import uuid4

import pytest

from mobile_ui.config.binding_api import (
    AUTOMATED_BINDING_SERVICES,
    BffApiSettings,
    BindingApiSettings,
)
from mobile_ui.integrations.binding_http import BindingApiError, BindingProtocolError
from mobile_ui.integrations.binding_test_api import BindingTestApi
from mobile_ui.integrations.deskmate_binding_api import DeskMateBindingApi
from mobile_ui.workflows.test_binding_lease import TestBindingLease, recover_bindings
from tests.support.binding_contract_server import BindingContractServer


@pytest.fixture()
def contract_server():
    """创建本机真实 HTTP 边界；此替身不作为 App 真机通过证据。"""
    server = BindingContractServer().start()
    try:
        yield server
    finally:
        server.close()


def make_api(server, services=AUTOMATED_BINDING_SERVICES):
    """使用虚构测试凭据创建协议客户端。"""
    settings = BindingApiSettings(
        server.url,
        "local-contract",
        "123456789",
        "fake-support-token",
        {name: "synthetic-grant-reference" for name in services},
        {name: "test@example.test" for name in services},
    )
    api = BindingTestApi(settings)
    api.admit(tuple(services), faults=True)
    return api


def make_bff(server):
    """通过协议定义的正常登录获取测试会话及区域头。"""
    bff = DeskMateBindingApi(BffApiSettings(server.url, "123456789", "test-build"))
    bff.login("test@example.test", "fake-login")
    bff.verify_user()
    return bff


@pytest.mark.parametrize("service", AUTOMATED_BINDING_SERVICES)
def test_binding_prepare_query_restore_and_bff_identity_over_real_http(
    contract_server, tmp_path, service
):
    """验证六项服务的协议、身份、启停、精准解绑、重连和恢复义务完整闭环。"""
    server = contract_server
    api, bff = make_api(server), make_bff(server)
    foreign_before = dict(server.foreign_binding)
    lease = TestBindingLease(api, service, tmp_path)
    try:
        lease.start()
        receipt = lease.prepare()
        assert receipt.state == "connected"
        assert receipt.identity == "test@example.test"
        assert api.query(lease.run_id, service).binding_id == receipt.binding_id
        bff.assert_identity(service, "test@example.test")
        bff.set_enabled(service, "test@example.test", False)
        bff.assert_identity(service, "test@example.test", enabled=False)
        bff.set_enabled(service, "test@example.test", True)
        bff.disconnect_owned(service, "test@example.test")
        assert api.query(lease.run_id, service).state == "disconnected"
        lease.prepare()
        bff.assert_identity(service, "test@example.test")
        assert stat.S_IMODE(lease.path.stat().st_mode) == 0o600
    finally:
        lease.cleanup()
    assert not lease.path.exists()
    assert not server.runs
    assert server.foreign_binding == foreign_before
    deletes = [
        path for method, path, _ in server.events if method == "DELETE" and "/permissions?" in path
    ]
    assert len(deletes) == 1 and "account=test%40example.test" in deletes[0]


@pytest.mark.parametrize("service", AUTOMATED_BINDING_SERVICES)
@pytest.mark.parametrize(
    "fault,expected",
    (
        ("access_token_expired", "connected"),
        ("grant_revoked", "revoked"),
        ("insufficient_scope", "insufficient_scope"),
    ),
)
def test_faults_refresh_once_or_preserve_rejected_grants(
    contract_server, tmp_path, service, fault, expected
):
    """在明确的 mock provider 下验证刷新只发生一次，撤销和缺权限不会自动升级授权。"""
    api = make_api(contract_server)
    lease = TestBindingLease(api, service, tmp_path)
    try:
        lease.start()
        initial = lease.prepare()
        api.inject_fault(lease.run_id, service, fault)
        first = api.probe(lease.run_id, service)
        second = api.probe(lease.run_id, service)
        assert first.state == second.state == expected
        assert first.refresh_count == initial.refresh_count + (fault == "access_token_expired")
        assert first.refresh_count == second.refresh_count
    finally:
        lease.cleanup()


def test_unknown_write_result_still_cleans_recorded_lease(contract_server, tmp_path):
    """实际提交写入后丢失 HTTP 应答，仍能通过预登记 UUID 清理而不重复准备。"""
    api = make_api(contract_server)
    lease = TestBindingLease(api, "Gmail", tmp_path)
    try:
        lease.start()
        contract_server.lose_write_response = True
        with pytest.raises(BindingApiError, match="transport"):
            lease.prepare()
        assert len(contract_server.runs) == 1
    finally:
        lease.cleanup()
    assert not lease.path.exists() and not contract_server.runs
    writes = [e for e in contract_server.events if e[0] == "PUT" and "/binding" in e[1]]
    assert len(writes) == 1


@pytest.mark.parametrize("failure", ("before_write", "after_write"))
def test_unknown_create_result_cleans_and_blocks_late_create(contract_server, tmp_path, failure):
    """创建失败前后均可清理；清理墓碑阻止延迟到达的创建重新产生资源。"""
    api = make_api(contract_server)
    lease = TestBindingLease(api, "Gmail", tmp_path)
    contract_server.create_failure = failure
    with pytest.raises(BindingApiError):
        lease.start()
    assert lease.path.exists()
    lease.cleanup()
    api.cleanup(lease.run_id, "Gmail")
    assert not lease.path.exists() and not contract_server.runs
    contract_server.create_failure = ""
    with pytest.raises(BindingApiError, match="409"):
        api.create_run(lease.run_id, "Gmail")


def test_cleanup_rejects_wrong_claim_and_preserves_original_run(contract_server, tmp_path):
    """清理请求的用户与服务必须和服务端归属相同，错误声明不得删资源。"""
    api = make_api(contract_server)
    lease = TestBindingLease(api, "Gmail", tmp_path).start()
    lease.prepare()
    with pytest.raises(BindingApiError, match="409"):
        api.cleanup(lease.run_id, "Notion")
    assert lease.run_id in contract_server.runs
    lease.cleanup()


def test_corrupt_recovery_journal_does_not_contact_backend(contract_server, tmp_path):
    """损坏的恢复文件保留供核对，不把正文或错误资源发送给接口。"""
    api = make_api(contract_server)
    journal = tmp_path / f"{uuid4()}.json"
    journal.write_text("not-json-secret-content")
    count = len(contract_server.events)
    with pytest.raises(BindingProtocolError, match="invalid_recovery_journal") as error:
        recover_bindings(api, tmp_path)
    assert "secret" not in str(error.value)
    assert journal.exists() and len(contract_server.events) == count


def test_cleanup_failure_retains_obligation_and_recovery_rechecks_environment(
    contract_server, tmp_path
):
    """清理失败保留恢复义务，恢复成功才移除，不能操作其他环境的记录。"""
    api = make_api(contract_server)
    lease = TestBindingLease(api, "Gmail", tmp_path)
    lease.start()
    lease.prepare()
    contract_server.cleanup_fails = True
    with pytest.raises(BindingApiError, match="503") as error:
        lease.cleanup()
    assert "secret-body" not in str(error.value)
    assert lease.path.exists()
    journal = json.loads(lease.path.read_text())
    assert "token" not in journal
    wrong_api = BindingTestApi(replace(api.settings, environment_id="another-test"))
    with pytest.raises(BindingProtocolError, match="environment_mismatch"):
        recover_bindings(wrong_api, tmp_path)
    contract_server.cleanup_fails = False
    assert recover_bindings(api, tmp_path) == 1
    assert not lease.path.exists()


@pytest.mark.parametrize("mode", ("wrong_owner", "expose_secret"))
def test_invalid_receipts_cannot_be_accepted_or_expose_tokens(contract_server, tmp_path, mode):
    """拒绝错误归属和原始令牌响应，异常不回显响应内容。"""
    api = make_api(contract_server)
    lease = TestBindingLease(api, "Gmail", tmp_path)
    lease.start()
    setattr(contract_server, mode, True)
    with pytest.raises(BindingProtocolError) as error:
        lease.prepare()
    assert "secret-body" not in str(error.value)
    setattr(contract_server, mode, False)
    lease.cleanup()


def test_production_environment_is_rejected_before_any_write(contract_server):
    """准入只读检查不能把生产服务认作测试服务。"""
    contract_server.environment = "production"
    with pytest.raises(BindingProtocolError, match="admission"):
        make_api(contract_server)
    assert all(method == "GET" for method, _, _ in contract_server.events)


def test_mutations_require_admission_and_canonical_resource_ids(contract_server):
    """未经准入或使用路径注入资源名时，没有网络写入。"""
    good = make_api(contract_server)
    api = BindingTestApi(good.settings)
    count = len(contract_server.events)
    with pytest.raises(BindingProtocolError, match="not_admitted"):
        api.prepare(str(uuid4()), "Gmail")
    with pytest.raises(BindingProtocolError, match="invalid_run_id"):
        good.cleanup("../../another-user", "Gmail")
    assert len(contract_server.events) == count


def test_preexisting_owned_binding_is_not_overwritten(contract_server, tmp_path):
    """同一个运行重复准备已连接记录时返回冲突，不能掩盖已有写入。"""
    api = make_api(contract_server)
    lease = TestBindingLease(api, "Gmail", tmp_path)
    try:
        lease.start()
        first = lease.prepare()
        with pytest.raises(BindingApiError, match="409"):
            lease.prepare()
        assert api.query(lease.run_id, "Gmail").binding_id == first.binding_id
    finally:
        lease.cleanup()


def test_bff_degraded_account_details_do_not_prove_identity(contract_server, tmp_path):
    """BFF 目录概要已授权但明细降级为空时，身份断言仍须失败。"""
    api, bff = make_api(contract_server), make_bff(contract_server)
    lease = TestBindingLease(api, "Gmail", tmp_path)
    try:
        lease.start()
        lease.prepare()
        contract_server.degraded_accounts = True
        with pytest.raises(BindingProtocolError, match="identity_or_status"):
            bff.assert_identity("Gmail", "test@example.test")
    finally:
        lease.cleanup()


def test_bff_does_not_change_wrong_identity_or_forward_server_error_body(contract_server, tmp_path):
    """错误账户不能被启停或解绑，错误登录响应不进入异常。"""
    api, bff = make_api(contract_server), make_bff(contract_server)
    lease = TestBindingLease(api, "Gmail", tmp_path)
    try:
        lease.start()
        lease.prepare()
        before = len(contract_server.events)
        with pytest.raises(BindingProtocolError, match="identity_mismatch"):
            bff.set_enabled("Gmail", "wrong@example.test", False)
        assert all(method == "GET" for method, _, _ in contract_server.events[before:])
        with pytest.raises(BindingApiError, match="401") as error:
            bff.login("test@example.test", "wrong-secret")
        assert "secret-body" not in str(error.value)
    finally:
        lease.cleanup()


@pytest.mark.parametrize(
    "base",
    ("http://example.test", "https://user:password@example.test", "https://example.test/?token=x"),
)
def test_binding_settings_reject_unsafe_transport_or_url_credentials(base):
    """拒绝非本机明文及 URL 凭据，避免凭据进入访问日志。"""
    with pytest.raises(ValueError):
        BindingApiSettings(base, "test", "123456789", "fake-token", {})
