from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class LoonaHomeLocators:
    """All elements owned by the Loona home page.

    Prefer ACCESSIBILITY_ID for product elements. Predicate and class chain are
    useful fallbacks on iOS. XPath should be the last choice.
    """

    APPLICATION_ROOT: Locator = (
        AppiumBy.CLASS_NAME,
        "XCUIElementTypeApplication",
    )
    NAVIGATION_BAR: Locator = (
        AppiumBy.CLASS_NAME,
        "XCUIElementTypeNavigationBar",
    )
    VISIBLE_BUTTONS: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND visible == true",
    )
    VISIBLE_TEXTS: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeStaticText' AND visible == true",
    )

    # Real elements captured from the global Loona welcome screen on 2026-10-27.
    # These names are localized labels exposed by the app. A dedicated,
    # language-independent accessibilityIdentifier would be even more stable.
    APP_TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "Loona Deskmate")
    WELCOME_TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "欢迎")
    APPLE_LOGIN_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "通过Apple登录")
    GOOGLE_LOGIN_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "使用Google账户登录")
    EMAIL_LOGIN_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "使用电子邮箱登录")
    INTERACTIVE_SETTINGS_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "home.settings")

    # 2026-12-08 真机抓取：登录/注册成功后先弹出“登录成功！开启以下权限”确认页，点击“完成”进入主页。
    LOGIN_PERMISSIONS_TITLE: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeStaticText' AND visible == true "
        "AND name IN {'登录成功！', '登录成功', 'Login Successful!', 'Login Successful'}",
    )
    LOGIN_PERMISSIONS_COMPLETE_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND visible == true "
        "AND name IN {'完成', 'Done', 'Complete'}",
    )
