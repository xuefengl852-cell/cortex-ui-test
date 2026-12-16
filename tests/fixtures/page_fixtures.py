from __future__ import annotations

from collections.abc import Generator

import pytest
from appium.webdriver.webdriver import WebDriver

from mobile_ui.components import SystemAlert
from mobile_ui.config import LOONA_BUNDLE_IDS, TestSettings
from mobile_ui.pages.loona import (
    AccountSettingsPage,
    AppManagementPage,
    AuthorizationBrowserPage,
    AvatarEditorPage,
    DeviceSettingsPage,
    EmailLoginPage,
    GoogleAuthorizationPage,
    LoonaHomePage,
    PasswordResetPage,
    PersonalProfilePage,
    RegistrationPage,
    ScreenMirroringPage,
    SettingsMenuPage,
    SystemSettingsPage,
)
from mobile_ui.pages.system import IOSSettingsPage


@pytest.fixture()
def account_settings_page(driver: WebDriver) -> AccountSettingsPage:
    """为登录后账号设置与测试账号注销流程提供页面对象。"""

    return AccountSettingsPage(driver)


@pytest.fixture()
def avatar_editor_page(driver: WebDriver) -> AvatarEditorPage:
    """为账号头像来源菜单、相机和相册流程提供页面对象。"""

    return AvatarEditorPage(driver)


@pytest.fixture()
def personal_profile_page(driver: WebDriver) -> PersonalProfilePage:
    """为登录后的个人档案和头像流程提供页面对象。"""

    return PersonalProfilePage(driver)


@pytest.fixture()
def settings_menu_page(driver: WebDriver) -> SettingsMenuPage:
    """为登录后五个正式设置模块入口提供页面对象。"""

    return SettingsMenuPage(driver)


@pytest.fixture()
def screen_mirroring_page(driver: WebDriver) -> ScreenMirroringPage:
    """为电脑同屏引导与二维码扫描流程提供页面对象。"""

    return ScreenMirroringPage(driver)


@pytest.fixture()
def app_management_page(driver: WebDriver) -> AppManagementPage:
    """为应用管理与第三方服务列表流程提供页面对象。"""

    return AppManagementPage(driver)


@pytest.fixture()
def authorization_browser_page(driver: WebDriver) -> AuthorizationBrowserPage:
    """为第三方服务 OAuth 弹层提供公共页面对象。"""

    return AuthorizationBrowserPage(driver)


@pytest.fixture()
def google_authorization_page(driver: WebDriver) -> GoogleAuthorizationPage:
    """为 Google 账号选择、登录和人机验证检测提供页面对象。"""

    return GoogleAuthorizationPage(driver)


@pytest.fixture()
def device_settings_page(driver: WebDriver) -> DeviceSettingsPage:
    """为设备设置和新版自动唤醒说明 UI 提供页面对象，无需实体硬件。"""

    return DeviceSettingsPage(driver)


@pytest.fixture()
def system_settings_page(driver: WebDriver) -> SystemSettingsPage:
    """为系统设置的版本、语言、协议和反馈流程提供页面对象。"""

    return SystemSettingsPage(driver)


@pytest.fixture()
def loona_home_page(driver: WebDriver, settings: TestSettings) -> LoonaHomePage:
    """为用例提供匹配当前国内版或国外版的 Loona 首页对象。"""

    return LoonaHomePage(driver, settings.ios.bundle_id)


@pytest.fixture()
def global_auth_home_page(
    loona_home_page: LoonaHomePage,
    settings: TestSettings,
) -> Generator[LoonaHomePage, None, None]:
    """认证用例前后都恢复国际版未登录欢迎页。"""

    if settings.ios.bundle_id != LOONA_BUNDLE_IDS["global"]:
        pytest.skip("该用例仅适用于 Loona 国际版")
    loona_home_page.return_to_welcome()
    try:
        yield loona_home_page
    finally:
        loona_home_page.return_to_welcome()


@pytest.fixture()
def email_login_page(driver: WebDriver) -> EmailLoginPage:
    """为认证用例提供国际版邮箱登录页面对象。"""

    return EmailLoginPage(driver)


@pytest.fixture()
def registration_page(driver: WebDriver) -> RegistrationPage:
    """为认证用例提供国际版账户注册页面对象。"""

    return RegistrationPage(driver)


@pytest.fixture()
def password_reset_page(driver: WebDriver) -> PasswordResetPage:
    """为认证用例提供国际版重置密码页面对象。"""

    return PasswordResetPage(driver)


@pytest.fixture()
def settings_page(driver: WebDriver) -> IOSSettingsPage:
    """为用例提供 iOS 系统设置页面对象。"""

    return IOSSettingsPage(driver)


@pytest.fixture()
def system_alert(driver: WebDriver) -> SystemAlert:
    """为用例提供可复用的 iOS 系统弹窗组件。"""

    return SystemAlert(driver)
