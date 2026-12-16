from __future__ import annotations

import allure
import pytest

from mobile_ui.config import TestSettings as Settings
from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.data.connection_state import connection_states
from mobile_ui.locators.loona.app_management_locators import AppManagementLocators
from mobile_ui.pages.loona import AppManagementPage, AuthorizationBrowserPage, SettingsMenuPage
from mobile_ui.workflows.app_connection import AppConnectionWorkflow, AuthorizationBlocked
from tests.fixtures.app_connection_fixtures import block_shared_google_identity

pytestmark = [pytest.mark.ios, pytest.mark.settings, pytest.mark.global_app, pytest.mark.sensitive]


@pytest.mark.parametrize(
    "connection_account",
    (
        "Gmail",
        "Google Calendar",
        "Google Drive",
        "Google Contacts",
        pytest.param("其他邮箱", id="Other Mail"),
        "Notion",
        "Microsoft Teams",
        "Microsoft To Do",
        "ClickUp",
        "Zoom",
        "Outlook Mail",
        "Outlook Calendar",
        "Outlook People",
        "Slack",
    ),
    indirect=True,
)
@allure.epic("Loona iOS 国际版")
@allure.feature("应用管理真实授权")
def test_global_app_binding_round_trip(
    connection_account: AgentAccount,
    global_settings_menu_page: SettingsMenuPage,
    app_management_page: AppManagementPage,
    settings: Settings,
    request: pytest.FixtureRequest,
) -> None:
    """验证新建绑定、预期身份、取消管理、重进、重启、断开及重连，最终恢复初始状态。"""

    account = connection_account
    identity_options = {"expected_account_label": account.expected_account_label}
    allure.dynamic.title(f"{account.service} 专用账号绑定、保持、断开、重连及最终清理")
    menu, app = global_settings_menu_page, app_management_page
    menu.open_app_management()
    app.wait_until_loaded()
    before = app.connection_snapshot()
    if before[account.service] != "连接":
        pytest.skip("该服务已有绑定；不采用或断开运行前已有授权")
    flow = AppConnectionWorkflow(app)
    try:
        with allure.step("创建真实绑定并核验预期身份，其他服务不变"):
            try:
                flow.connect(account)
            except AuthorizationBlocked as blocked:
                if str(blocked) in {
                    "human_verification",
                    "identity_verification_rejected",
                    "credentials_rejected",
                }:
                    block_shared_google_identity(request.config, account)
                pytest.skip(f"提供商阻塞，未完成授权：{blocked}")
            connected = app.connection_snapshot()
            assert connected[account.service].startswith("已连接/")
            assert {k: v for k, v in connected.items() if k != account.service} == {
                k: v for k, v in before.items() if k != account.service
            }
        with allure.step("打开账户面板并取消，绑定和其他服务状态保持"):
            app.open_account_panel(account.service)
            app.assert_account_identity(account.service, account.username, **identity_options)
            app.close_account_panel(account.service)
            assert app.connection_snapshot() == connected
        with allure.step("关闭和重新开启本轮应用，账号不丢失且其他服务不变"):
            app.set_service_enabled(account.service, False)
            disabled = app.connection_snapshot()
            assert disabled[account.service].startswith("已连接/停用")
            assert {k: v for k, v in disabled.items() if k != account.service} == {
                k: v for k, v in connected.items() if k != account.service
            }
            app.open_account_panel(account.service)
            app.assert_account_identity(account.service, account.username, **identity_options)
            app.close_account_panel(account.service)
            app.set_service_enabled(account.service, True)
            assert app.connection_snapshot() == connected
        with allure.step("返回设置再进入应用管理，连接及身份保持"):
            app.go_back()
            menu.wait_until_loaded().open_app_management()
            app.wait_until_loaded()
            assert app.connection_snapshot() == connected
            app.open_account_panel(account.service)
            app.assert_account_identity(account.service, account.username, **identity_options)
            app.close_account_panel(account.service)
        with allure.step("终止并重启 Loona，连接及身份保持"):
            app.driver.terminate_app(settings.ios.bundle_id)
            app.driver.activate_app(settings.ios.bundle_id)
            menu.ensure_loaded().open_app_management()
            app.wait_until_loaded()
            assert app.connection_snapshot() == connected
            app.open_account_panel(account.service)
            app.assert_account_identity(account.service, account.username, **identity_options)
        with allure.step("断开本轮创建的目标绑定，全部状态恢复初始值"):
            app.disconnect_owned_account(account.service, account.username, **identity_options)
            app.wait_until_loaded()
            assert app.connection_snapshot() == before
        with allure.step("重新授权同一专用账号，并核对同一身份及其他服务"):
            flow.connect(account)
            assert app.connection_snapshot() == connected
    finally:
        browser = AuthorizationBrowserPage(app.driver)
        if browser.is_open():
            browser.close()
        if app.is_displayed(AppManagementLocators.account_title(account.service), timeout=0.5):
            app.close_account_panel(account.service)
        # 清理使用重新加载后的真实列表，不能对已断开但面板残留的旧账户重复提交删除。
        menu.ensure_loaded().open_app_management()
        app.wait_until_loaded()
        # 只针对运行前未连接、当前有完整连接证据的目标清理；不改其他服务。
        states = connection_states(app.driver.page_source)
        if states and states[account.service].startswith("已连接/"):
            app.open_account_panel(account.service)
            app.disconnect_owned_account(account.service, account.username, **identity_options)
            if app.is_displayed(AppManagementLocators.account_title(account.service), timeout=0.5):
                app.close_account_panel(account.service)
            menu.ensure_loaded().open_app_management()
        app.wait_until_loaded()
        with allure.step("最终全部服务回到本轮开始状态"):
            assert app.connection_snapshot() == before
