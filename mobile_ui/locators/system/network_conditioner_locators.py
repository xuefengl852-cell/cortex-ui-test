from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class IOSNetworkConditionerLocators:
    """真机已走查的开发者网络调节器控件，不操作UI自动化授权开关。"""

    DEVELOPER_ENTRY: Locator = (
        AppiumBy.IOS_PREDICATE,
        "visible == true AND type == 'XCUIElementTypeButton' AND label == '开发者'",
    )
    DEVELOPER_TITLE: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeNavigationBar' AND name == '开发者'",
    )
    ENTRY: Locator = (AppiumBy.ACCESSIBILITY_ID, "网络链接调节器")
    TITLE: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeNavigationBar' AND name == '网络链接调节器'",
    )
    ENABLE_VALUE: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeSwitch' AND name == '启用' AND visible == true",
    )
    ENABLE_CONTROL: Locator = (
        AppiumBy.XPATH,
        "//XCUIElementTypeCell[@name='启用']"
        "//XCUIElementTypeSwitch[not(@name) and @visible='true']",
    )
    SELECTED_PROFILE: Locator = (
        AppiumBy.XPATH,
        "//XCUIElementTypeCell[.//XCUIElementTypeImage[@name='BlueCheck.png']]",
    )
    LOSS_PROFILE: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeCell' AND name == '100% Loss' AND visible == true",
    )
