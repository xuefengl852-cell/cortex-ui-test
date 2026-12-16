from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class AuthorizationBrowserLocators:
    """iOS 系统网页登录弹层的公共地址栏与关闭按钮。"""

    URL: Locator = (AppiumBy.ACCESSIBILITY_ID, "URL")
    CLOSE_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND (name == '关闭' OR name == 'Close') "
        "AND visible == true",
    )
