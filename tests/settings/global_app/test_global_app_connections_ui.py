from __future__ import annotations

import allure
import pytest

from mobile_ui.data.oauth_catalog import OAUTH_SERVICE_BY_NAME, OAUTH_SERVICES
from mobile_ui.pages.loona import (
    AppManagementPage,
    AuthorizationBrowserPage,
    SettingsMenuPage,
)

pytestmark = [
    pytest.mark.ios,
    pytest.mark.settings,
    pytest.mark.global_app,
    pytest.mark.sensitive,
]


@pytest.mark.parametrize("service_name", tuple(OAUTH_SERVICE_BY_NAME))
@allure.epic("Loona iOS 国际版")
@allure.feature("应用管理")
@allure.title("{service_name} 授权入口域名正确，取消后连接状态不变")
def test_global_app_connection_entry(
    service_name: str,
    global_settings_menu_page: SettingsMenuPage,
    app_management_page: AppManagementPage,
    authorization_browser_page: AuthorizationBrowserPage,
) -> None:
    """验证十三项 OAuth 入口和取消返回，不要求账号且不把打开网页算作绑定成功。"""

    global_settings_menu_page.open_app_management()
    app_management_page.wait_until_loaded()
    before = app_management_page.connection_snapshot()
    if not app_management_page.is_disconnected(service_name):
        pytest.skip("该服务已有连接；入口取消测试不会断开已有绑定")
    try:
        app_management_page.open_connection(service_name)
        authorization_browser_page.wait_until_loaded()
        domains = OAUTH_SERVICE_BY_NAME[service_name].domains
        assert authorization_browser_page.wait_until_provider_host(domains)
    finally:
        if authorization_browser_page.is_open():
            authorization_browser_page.close()
    app_management_page.wait_until_loaded()
    assert not authorization_browser_page.is_open()
    assert app_management_page.is_disconnected(service_name)
    assert app_management_page.connection_snapshot() == before


@pytest.mark.parametrize("service_name", tuple(service.name for service in OAUTH_SERVICES))
@allure.epic("Loona iOS 国际版")
@allure.feature("应用管理")
@allure.title("{service_name} 连续打开取消两次，不新增绑定或破坏其他服务")
def test_global_app_authorization_can_be_reopened(
    service_name: str,
    global_settings_menu_page: SettingsMenuPage,
    app_management_page: AppManagementPage,
    authorization_browser_page: AuthorizationBrowserPage,
) -> None:
    """每次取消后确认原卡片状态，再重新发起授权，避免残留网页造成假通过。"""

    global_settings_menu_page.open_app_management()
    app_management_page.wait_until_loaded()
    before = app_management_page.connection_snapshot()
    if not app_management_page.is_disconnected(service_name):
        pytest.skip("该服务已有连接；重复取消测试不会断开已有绑定")
    try:
        for _ in range(2):
            app_management_page.open_connection(service_name)
            authorization_browser_page.wait_until_loaded()
            assert authorization_browser_page.wait_until_provider_host(
                OAUTH_SERVICE_BY_NAME[service_name].domains
            )
            authorization_browser_page.close()
            app_management_page.wait_until_loaded()
            assert app_management_page.is_disconnected(service_name)
            assert app_management_page.connection_snapshot() == before
    finally:
        if authorization_browser_page.is_open():
            authorization_browser_page.close()
