from __future__ import annotations

from collections.abc import Generator
from typing import Any

import pytest
from appium.webdriver.webdriver import WebDriver

from mobile_ui.config import LOONA_BUNDLE_IDS, TestSettings
from mobile_ui.core.ui_prerequisites import SettingsBaselineUnavailable
from mobile_ui.pages.loona import (
    LoonaHomePage,
    SettingsMenuPage,
)
from mobile_ui.workflows.email_session import EmailSessionWorkflow


def pytest_addoption(parser: pytest.Parser) -> None:
    """为会向服务端上传诊断日志的反馈用例提供独立执行开关。"""

    parser.addoption("--submit-test-feedback", action="store_true", default=False)


@pytest.fixture()
def test_feedback_submission_enabled(request: pytest.FixtureRequest) -> None:
    """只在指定反馈提交专项时执行服务端写入。"""

    if not request.config.getoption("--submit-test-feedback"):
        pytest.skip("实际发送反馈和诊断日志需启用 --submit-test-feedback")


def _required_login_value(data: dict[str, Any], key: str) -> str:
    """读取国际版登录数据，未配置时跳过需要登录态的设置用例。"""

    value = str(data.get("login", {}).get(key, "")).strip()
    if not value:
        pytest.skip(f"请在 test_data/loona/global/auth.local.yaml 中填写 login.{key}")
    return value


@pytest.fixture()
def global_settings_menu_page(
    driver: WebDriver,
    settings: TestSettings,
    global_auth_data: dict[str, Any],
    request: pytest.FixtureRequest,
) -> Generator[SettingsMenuPage, None, None]:
    """保证国际版已登录并停留在六模块设置菜单，结束时恢复此页。"""

    if settings.ios.bundle_id != LOONA_BUNDLE_IDS["global"]:
        pytest.skip("该用例仅适用于 Loona 国际版")

    settings_menu = SettingsMenuPage(driver)
    home_page = LoonaHomePage(driver, settings.ios.bundle_id)
    original_idle = driver.get_settings().get("waitForIdleTimeout", 10)
    phase = "恢复已有设置页"
    try:
        driver.update_settings({"waitForIdleTimeout": 0})
        if home_page.is_welcome_screen_visible():
            phase = "专用邮箱登录及身份核验"
            email = _required_login_value(global_auth_data, "email")
            password = _required_login_value(global_auth_data, "password")
            EmailSessionWorkflow(driver, settings.ios.bundle_id).sign_in(email, password)
        settings_menu.ensure_loaded()
    except Exception as error:
        request.config._loona_settings_baseline_unavailable = True
        raise SettingsBaselineUnavailable(
            f"{phase}失败（{type(error).__name__}），后续共享前置用例停止重复登录；不输出凭据"
        ) from None
    finally:
        driver.update_settings({"waitForIdleTimeout": original_idle})

    try:
        yield settings_menu
    finally:
        settings_menu.ensure_loaded()
