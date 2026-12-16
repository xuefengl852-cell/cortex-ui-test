from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class SystemAlertLocators:
    ALERT: Locator = (AppiumBy.CLASS_NAME, "XCUIElementTypeAlert")
    ALLOW_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND "
        "(label == 'Allow' OR label == '允许' OR label == '允许一次' "
        "OR label == '使用App时允许' OR label == '允许完全访问')",
    )
    DENY_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND (label == \"Don't Allow\" OR label == '不允许')",
    )
