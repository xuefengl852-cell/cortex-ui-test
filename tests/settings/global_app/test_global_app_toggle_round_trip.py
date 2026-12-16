from __future__ import annotations

import allure
import pytest

from mobile_ui.workflows.app_connection import AuthorizationBlocked
from tests.fixtures.app_connection_fixtures import (
    block_shared_google_identity,
    google_identity_is_blocked,
)

SERVICES = (
    "Microsoft Teams",
    "Microsoft To Do",
    "ClickUp",
    "Zoom",
    "Outlook Mail",
    "Outlook Calendar",
    "Outlook People",
    "Slack",
    "其他邮箱",
    "Gmail",
    "Google Calendar",
    "Google Drive",
    "Google Contacts",
    "Notion",
)
pytestmark = [pytest.mark.ios, pytest.mark.settings, pytest.mark.global_app, pytest.mark.sensitive]


@pytest.mark.parametrize(
    "service", [pytest.param(s, id="Other Mail" if s == "其他邮箱" else s) for s in SERVICES]
)
@allure.epic("Loona iOS 国际版")
@allure.feature("应用管理启停闭环")
def test_global_app_toggle_round_trip(service, toggle_workflow, agent_service_accounts, request):
    """各服务独立验证启停、幂等、双态重进与重启保持、账号隔离及原状态恢复。"""
    allure.dynamic.title(f"{service} 启停、双态持久化及原状态恢复")
    print(f"TOGGLE_CASE_START {service}", flush=True)
    account = agent_service_accounts.get(service)
    if account is None:
        pytest.skip("缺少该服务预期测试身份，未操作任何绑定")
    flow = toggle_workflow
    # begin统一核验Loona身份和全量卡片；共享Google阻塞仅禁止创建新的绑定。
    blocked = google_identity_is_blocked(request.config, account)
    wait = request.config.getoption("--provider-verification-wait-seconds")
    flow.app.driver.provider_verification_wait_seconds = wait
    try:
        with allure.step("核验既有测试绑定，必要时显式创建本轮专用绑定"):
            if not flow.begin(
                account,
                prepare_binding=(
                    service in request.config.getoption("--authorize-service") and not blocked
                ),
            ):
                if blocked:
                    pytest.skip("同一Google身份的官方验证已受阻，没有启停所需绑定，未重复授权")
                pytest.skip("服务尚未连接；须显式准备真实测试绑定后才能验收启停")
        if (
            request.config.getoption("--toggle-reconnect-owned")
            and not flow.record["owned_binding"]
        ):
            pytest.skip("断开重连仅允许本轮创建的绑定，未修改运行前已有授权")
        flow.exercise()
        if request.config.getoption("--toggle-reconnect-owned"):
            flow.reconnect_owned_binding()
        print(f"TOGGLE_CALL_COMPLETED {service}", flush=True)
    except AuthorizationBlocked as blocked:
        if str(blocked) in {
            "human_verification",
            "identity_verification_rejected",
            "credentials_rejected",
        }:
            block_shared_google_identity(request.config, account)
        pytest.skip(f"缺少可验证绑定，提供商授权受阻：{blocked}")
