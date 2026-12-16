from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class AccountSettingsLocators:
    """国际版登录后设置页、账号设置页和注销确认页定位器。"""

    OPEN_SETTINGS_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "设置")
    ACCOUNT_CARD: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name BEGINSWITH 'Loona-'",
    )
    ACCOUNT_PROFILE_HEADER: Locator = (
        AppiumBy.XPATH,
        "//XCUIElementTypeButton[.//XCUIElementTypeImage[@name='vg_gear']]",
    )
    LOGOUT_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "退出登录")
    PERSONAL_PROFILE_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "个人档案")
    BACK_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "返回")
    ACCOUNT_SETTINGS_TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "账号设置")
    AVATAR_CAMERA_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "拍照")
    USERNAME_LABEL: Locator = (AppiumBy.ACCESSIBILITY_ID, "用户名")
    USER_ID_LABEL: Locator = (AppiumBy.ACCESSIBILITY_ID, "用户 ID")
    USER_ID_VALUE: Locator = (
        AppiumBy.XPATH,
        "//XCUIElementTypeStaticText[@name='用户 ID']"
        "/following-sibling::XCUIElementTypeStaticText[1]",
    )
    DEVICE_ID_LABEL: Locator = (AppiumBy.ACCESSIBILITY_ID, "设备 ID")
    NOTIFICATION_SWITCH: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeSwitch' AND name == '打开通知'",
    )
    _NOTIFICATION_DISABLE_ALERT = (
        "//XCUIElementTypeAlert[.//XCUIElementTypeStaticText[@name='关闭【系统通知】']]"
    )
    NOTIFICATION_DISABLE_ALERT: Locator = (AppiumBy.XPATH, _NOTIFICATION_DISABLE_ALERT)
    NOTIFICATION_DISABLE_MESSAGE: Locator = (
        AppiumBy.XPATH,
        _NOTIFICATION_DISABLE_ALERT
        + "//XCUIElementTypeStaticText[@name='前往手机系统设置，可关闭该项授权。']",
    )
    DEACTIVATE_ACCOUNT_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "注销账号")
    DEACTIVATION_TITLE: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeStaticText' AND name == '注销账号' AND visible == true",
    )
    CANCEL_DEACTIVATION_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND label == '取消' AND visible == true",
    )
    CONFIRM_DEACTIVATION_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "确认注销")
    WELCOME_TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "欢迎")
