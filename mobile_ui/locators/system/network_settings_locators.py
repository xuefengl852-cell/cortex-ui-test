from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class IOSNetworkSettingsLocators:
    """当前中文iOS网络页已走查的定位器，蜂窝入口只用于读取原值。"""

    ROOT: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeNavigationBar' AND name == '设置'",
    )
    WIFI_ROW: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND label BEGINSWITH '无线局域网' AND visible == true",
    )
    CELLULAR_ROW: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND label BEGINSWITH '蜂窝网络' AND visible == true",
    )
    WIFI_SWITCH: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeSwitch' AND label == '无线局域网' AND visible == true",
    )
