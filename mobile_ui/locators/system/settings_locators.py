from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class IOSSettingsLocators:
    APPLICATION_ROOT: Locator = (
        AppiumBy.CLASS_NAME,
        "XCUIElementTypeApplication",
    )
    NAVIGATION_BAR: Locator = (
        AppiumBy.CLASS_NAME,
        "XCUIElementTypeNavigationBar",
    )
    APP_NOTIFICATIONS_ROW: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == 'NOTIFICATIONS'",
    )
    NAVIGATION_BACK: Locator = (AppiumBy.ACCESSIBILITY_ID, "BackButton")
    ALLOW_NOTIFICATIONS_SWITCH: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeSwitch' AND name == 'ALLOW_NOTIFICATIONS_ID'",
    )
    ALLOW_NOTIFICATIONS_CONTROL: Locator = (
        AppiumBy.XPATH,
        "//XCUIElementTypeCell[@name='ALLOW_NOTIFICATIONS_ID']"
        "//XCUIElementTypeSwitch[not(@name) and @visible='true']",
    )
