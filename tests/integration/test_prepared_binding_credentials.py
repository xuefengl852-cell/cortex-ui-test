import allure
import pytest

from mobile_ui.config.binding_api import GOOGLE_BINDING_SERVICES

pytestmark = [pytest.mark.binding_api, pytest.mark.sensitive]


@pytest.mark.parametrize("binding_service", GOOGLE_BINDING_SERVICES)
@pytest.mark.parametrize(
    "fault,expected",
    (
        ("access_token_expired", "connected"),
        ("grant_revoked", "revoked"),
        ("insufficient_scope", "insufficient_scope"),
    ),
)
@allure.epic("测试后端：凭据状态集成验证")
@allure.feature("受控 provider 故障；不作为 Google 网页授权或真机 UI 通过证据")
def test_prepared_credential_fault_recovery(binding_service, fault, expected, binding_api_lease):
    """验证过期后仅成功刷新一次，撤销与缺权限保持拒绝，最后恢复本轮资源。"""
    lease = binding_api_lease
    if lease.api.settings.provider_mode != "mock":
        pytest.skip("故障专项仅使用隔离 mock provider，不撤销真实共享授权")
    allure.dynamic.title(f"{binding_service} {fault} 凭据故障及清理")
    with allure.step("准备隔离绑定并记录刷新计数"):
        initial = lease.prepare()
        assert initial.state == "connected"
    with allure.step("注入明确故障并通过后端只读探测验证结果"):
        lease.api.inject_fault(lease.run_id, binding_service, fault)
        first = lease.api.probe(lease.run_id, binding_service)
        assert first.state == expected
        assert first.identity == initial.identity
        assert first.refresh_count == initial.refresh_count + (fault == "access_token_expired")
    with allure.step("重复探测不重复刷新或自动扩大权限"):
        second = lease.api.probe(lease.run_id, binding_service)
        assert second.state == first.state
        assert second.refresh_count == first.refresh_count
