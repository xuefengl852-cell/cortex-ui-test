from __future__ import annotations

from collections.abc import Generator
from typing import Any

import pytest
from appium.webdriver.webdriver import WebDriver

from mobile_ui.data import load_loona_variant_data
from mobile_ui.pages.loona import OnboardingPage, SettingsMenuPage


@pytest.fixture(scope="session")
def global_onboarding_data() -> dict[str, Any]:
    """读取国际版引导正文和卡片预期，与国内版数据分开维护。"""

    return load_loona_variant_data("global", "onboarding.yaml")


@pytest.fixture()
def global_product_guide_page(
    driver: WebDriver,
    global_settings_menu_page: SettingsMenuPage,
) -> Generator[OnboardingPage, None, None]:
    """每条用例从正式设置入口首屏开始，结束时完成回看并验证回到设置菜单。"""

    page = OnboardingPage(driver)
    original_idle = driver.get_settings().get("waitForIdleTimeout", 10)
    try:
        # 视频持续播放时不会进入系统空闲；页面仍以标题、页序和真实控件显式等待。
        driver.update_settings({"waitForIdleTimeout": 0})
        global_settings_menu_page.open_product_guide()
        yield page
    finally:
        try:
            page.finish_review_if_open()
            global_settings_menu_page.wait_until_loaded()
        finally:
            driver.update_settings({"waitForIdleTimeout": original_idle})
