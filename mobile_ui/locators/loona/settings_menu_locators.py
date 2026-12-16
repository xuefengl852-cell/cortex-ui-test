from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator
from mobile_ui.locators.loona.onboarding_locators import OnboardingLocators


class SettingsMenuLocators:
    """国际版登录后正式设置模块的定位器，包含重构后的产品使用引导。"""

    BACK_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "返回")
    LOGOUT_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "退出登录")
    PRODUCT_GUIDE_BUTTON: Locator = OnboardingLocators.ENTRY
    SCREEN_MIRRORING_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == '电脑同屏'",
    )
    APP_MANAGEMENT_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == '应用管理'",
    )
    PERSONAL_PROFILE_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == '个人档案'",
    )
    DEVICE_SETTINGS_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == '设备设置'",
    )
    SYSTEM_SETTINGS_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND (name == 'settings.system' OR label == '系统设置')",
    )
