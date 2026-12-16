from __future__ import annotations

import secrets
from collections.abc import Generator
from typing import Any

import pytest
from appium.webdriver.webdriver import WebDriver

from mobile_ui.components import SystemAlert
from mobile_ui.config import LOONA_BUNDLE_IDS, TestSettings
from mobile_ui.pages.loona import (
    AccountSettingsPage,
    AvatarEditorPage,
    EmailLoginPage,
    LoonaHomePage,
    PersonalProfilePage,
    SettingsMenuPage,
)
from mobile_ui.workflows.email_registration import EmailRegistrationWorkflow
from mobile_ui.workflows.email_session import EmailSessionWorkflow


def pytest_addoption(parser: pytest.Parser) -> None:
    """提供账号设置写入开关及两个专用相册测试图片标签。"""

    parser.addoption("--account-settings-write", action="store_true", default=False)
    parser.addoption(
        "--avatar-fixture-photo",
        action="append",
        default=[],
        help="两次指定系统相册中两张专用测试图片的精确无障碍标签",
    )


@pytest.fixture()
def avatar_fixture_photos(request: pytest.FixtureRequest) -> tuple[str, str]:
    """校验两张独立测试图片已明确配置，避免选择相册中其他照片。"""

    photos = request.config.getoption("--avatar-fixture-photo")
    if len(photos) != 2 or not all(photos) or photos[0] == photos[1]:
        pytest.skip("头像写入需要两张可见且标签不同的专用测试图片")
    return photos[0], photos[1]


@pytest.fixture()
def disposable_profile_session(
    request: pytest.FixtureRequest, settings: TestSettings, global_auth_data: dict[str, Any]
) -> Generator[EmailSessionWorkflow, None, None]:
    """注册独占的临时账号供资料写入，沿用原有钥匙串登记和注销夹具。"""

    if not request.config.getoption("--account-settings-write"):
        pytest.skip("账号资料写入需要 --account-settings-write")
    if settings.ios.bundle_id != LOONA_BUNDLE_IDS["global"]:
        pytest.skip("该用例仅适用于 Loona 国际版")
    registration = global_auth_data.get("registration", {})
    email = str(registration.get("email") or "").strip()
    if not email:
        pytest.skip("缺少专用注册测试邮箱")
    if any(
        email.casefold() == str(global_auth_data.get(role, {}).get("email") or "").casefold()
        for role in ("login", "password_reset")
    ):
        pytest.fail("临时账号必须与日常登录和改密账号隔离", pytrace=False)
    reader = request.getfixturevalue("global_verification_code_reader")
    guard = request.getfixturevalue("registration_cleanup_guard")
    driver = request.getfixturevalue("driver")
    session = EmailSessionWorkflow(driver, settings.ios.bundle_id)
    try:
        EmailRegistrationWorkflow(session, reader).create_test_account(
            email, "Aa1" + secrets.token_hex(6), guard
        )
        yield session
    finally:
        if guard.needs_cleanup():
            driver.terminate_app(settings.ios.bundle_id)
            driver.activate_app(settings.ios.bundle_id)


@pytest.fixture()
def notification_test_credentials(request, settings, global_auth_data) -> tuple[str, str]:
    """在创建驱动前核验国际版、用例开关及独立登录凭据。"""

    if not request.config.getoption("--account-settings-write"):
        pytest.skip("系统通知授权状态用例需要 --account-settings-write")
    if settings.ios.bundle_id != LOONA_BUNDLE_IDS["global"]:
        pytest.skip("该用例仅适用于 Loona 国际版")
    login = global_auth_data.get("login", {})
    email = str(login.get("email") or "").strip()
    password = login.get("password")
    if not email or not isinstance(password, str) or not password:
        pytest.skip("缺少专用登录测试账号")
    for role in ("registration", "password_reset"):
        other = str(global_auth_data.get(role, {}).get("email", "")).strip()
        if other.casefold() == email.casefold():
            pytest.fail("通知验证不得复用注册或改密恢复账号", pytrace=False)
    return email, password


def _required_login_value(data: dict[str, Any], key: str) -> str:
    """读取国际版登录数据，未配置时跳过需要登录态的个人信息用例。"""

    value = str(data.get("login", {}).get(key, "")).strip()
    if not value:
        pytest.skip(f"请在 test_data/loona/global/auth.local.yaml 中填写 login.{key}")
    return value


def _close_avatar_overlays(
    avatar_page: AvatarEditorPage,
    system_alert: SystemAlert,
) -> None:
    """关闭残留的权限弹窗、相册、拍照确认、相机或头像来源菜单。"""

    system_alert.allow_if_present()
    if avatar_page.is_photo_picker_loaded():
        avatar_page.cancel_photo_picker()
    if avatar_page.is_photo_confirmation_loaded():
        avatar_page.retake_photo()
    if avatar_page.is_camera_loaded():
        avatar_page.close_camera()
    if avatar_page.is_menu_loaded():
        avatar_page.dismiss_menu()


@pytest.fixture()
def global_account_settings_page(
    driver: WebDriver,
    settings: TestSettings,
    global_auth_data: dict[str, Any],
) -> Generator[AccountSettingsPage, None, None]:
    """保证国际版账号已登录并停留在账号设置页，结束时恢复干净页面。"""

    if settings.ios.bundle_id != LOONA_BUNDLE_IDS["global"]:
        pytest.skip("该用例仅适用于 Loona 国际版")

    account_page = AccountSettingsPage(driver)
    avatar_page = AvatarEditorPage(driver)
    profile_page = PersonalProfilePage(driver)
    home_page = LoonaHomePage(driver, settings.ios.bundle_id)
    login_page = EmailLoginPage(driver)
    system_alert = SystemAlert(driver)

    _close_avatar_overlays(avatar_page, system_alert)
    if profile_page.is_loaded():
        profile_page.go_back()

    if not account_page.is_account_settings_loaded():
        if home_page.is_welcome_screen_visible():
            email = _required_login_value(global_auth_data, "email")
            password = _required_login_value(global_auth_data, "password")
            home_page.tap_email_login()
            login_page.wait_until_loaded().login(email, password)
            login_page.wait_until_closed()
        account_page.wait_until_logged_in()
        account_page.open_settings()
        account_page.open_account_settings()

    try:
        yield account_page
    finally:
        _close_avatar_overlays(avatar_page, system_alert)
        SettingsMenuPage(driver).ensure_loaded()
