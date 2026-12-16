from appium.webdriver.common.appiumby import AppiumBy


class ClickUpAuthorizationLocators:
    """ClickUp 原生邮箱登录和 LoonaDeskmate 工作区授权页的真机定位器。"""

    TITLE = (AppiumBy.ACCESSIBILITY_ID, "Connect ClickUp")
    CLIENT = (AppiumBy.ACCESSIBILITY_ID, "LoonaDeskmate")
    EMAIL = (AppiumBy.CLASS_NAME, "XCUIElementTypeTextField")
    PASSWORD = (AppiumBy.CLASS_NAME, "XCUIElementTypeSecureTextField")
    LOGIN = (AppiumBy.ACCESSIBILITY_ID, "Log In")
    CONNECT = (AppiumBy.ACCESSIBILITY_ID, "Connect Workspace")
    CANCEL = (AppiumBy.ACCESSIBILITY_ID, "Cancel")
