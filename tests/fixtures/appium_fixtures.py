from __future__ import annotations

from collections.abc import Generator

import pytest
from appium.webdriver.webdriver import WebDriver
from selenium.common.exceptions import WebDriverException

from mobile_ui.config import TestSettings, load_settings
from mobile_ui.core.appium_server import AppiumServerManager
from mobile_ui.core.device_admission import physical_ios_lock_state
from mobile_ui.core.driver_factory import create_ios_driver


@pytest.fixture(scope="session")
def settings() -> TestSettings:
    """在测试会话内加载并共享一次完整配置。"""

    return load_settings()


@pytest.fixture(scope="session", autouse=True)
def appium_server(
    settings: TestSettings, request: pytest.FixtureRequest
) -> Generator[None, None, None]:
    """仅在会话包含 iOS 用例时启动服务，纯单元测试不接触手机或 Appium。"""

    if not any(item.get_closest_marker("ios") for item in request.session.items):
        yield
        return

    manager = AppiumServerManager(settings.appium)
    try:
        manager.start()
        yield
    except RuntimeError as error:
        pytest.fail(str(error))
    finally:
        manager.stop()


@pytest.fixture()
def driver(
    settings: TestSettings, appium_server: None, request: pytest.FixtureRequest
) -> Generator[WebDriver, None, None]:
    """为每条用例创建独立驱动，并在用例结束后关闭会话。"""

    if getattr(
        getattr(request, "config", None), "_loona_registration_unavailable", False
    ) is True and "registration_cleanup_guard" in getattr(request.node, "fixturenames", ()):
        pytest.skip("本批次注册邮箱前置未通过，后续新账号创建受阻；原恢复记录保持不变")
    if getattr(
        getattr(request, "config", None), "_loona_settings_baseline_unavailable", False
    ) is True and "global_settings_menu_page" in getattr(request.node, "fixturenames", ()):
        pytest.skip("本批次设置登录基线未通过，停止重复提交相同凭据；原始失败保留")
    if getattr(
        getattr(request, "config", None), "_loona_catalog_unavailable", False
    ) is True and "app_management_page" in getattr(request.node, "fixturenames", ()):
        pytest.skip("本批次应用目录前置已明确失败，后续授权用例受阻；原始错误和截图保留")

    state = physical_ios_lock_state(settings.ios.udid)
    if state in {"locked", "unavailable"}:
        reason = (
            "iPhone系统要求解锁，已停止新UI会话"
            if state == "locked"
            else "无法确认iPhone已解锁，已停止新UI会话；请检查连接"
        )
        request.session.shouldstop = reason
        pytest.fail(reason, pytrace=False)
    fresh_auth = request.node.get_closest_marker("auth") is not None
    if request.node.get_closest_marker("manual_auth") is not None:
        fresh_auth = fresh_auth and not request.config.getoption("--resume-third-party-auth")
    try:
        mobile_driver = create_ios_driver(settings, force_app_launch=fresh_auth)
    except WebDriverException:
        request.session.shouldstop = "WDA 真机会话创建失败，停止后续 UI 会话；请先恢复调试链路"
        raise
    try:
        yield mobile_driver
    finally:
        mobile_driver.quit()
