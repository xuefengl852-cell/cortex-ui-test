import allure
import pytest

from mobile_ui.config import TestSettings as Settings
from mobile_ui.pages.system import IOSSettingsPage


@allure.epic("Mobile UI Automation")
@allure.feature("Environment")
@allure.story("iOS smoke test")
@allure.title("The iOS Settings app can be opened")
@pytest.mark.ios
@pytest.mark.smoke
def test_ios_settings_app_opens(
    settings: Settings,
    settings_page: IOSSettingsPage,
) -> None:
    """验证配置目标为系统设置时能够成功打开并识别设置应用。"""

    if settings.ios.bundle_id != IOSSettingsPage.BUNDLE_ID:
        pytest.skip("This example only runs when iOS Settings is the configured app")

    settings_page.open()
    assert settings_page.is_loaded()
