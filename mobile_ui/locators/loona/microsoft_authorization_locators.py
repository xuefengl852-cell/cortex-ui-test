from appium.webdriver.common.appiumby import AppiumBy


class MicrosoftAuthorizationLocators:
    """真机采集的 Microsoft 工作账号和个人账号网页控件。"""

    EMAIL_NAMES = (
        "请输入电子邮件、电话或 Skype。",
        "电子邮件、电话或 Skype",
        "输入电子邮件、电话或 Skype",
        "Email, phone, or Skype",
        "Enter email, phone, or Skype",
        "Email address",
        "电子邮件或电话号码",
        "someone@example.com",
    )
    EMAIL = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeTextField' AND visible == true AND name IN {"
        + ",".join(repr(name) for name in EMAIL_NAMES)
        + "}",
    )
    NEXT = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name IN {'下一步', 'Next'} AND visible == true",
    )
    LOGIN = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name IN {'登录', 'Sign in'} AND visible == true",
    )
    STAY_NO = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name IN {'否', 'No'} AND visible == true",
    )
    ACCEPT = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name IN {'接受', 'Accept'} AND visible == true",
    )
    ACCOUNT_PICKER = (AppiumBy.ACCESSIBILITY_ID, "选择帐户")
    OTHER_ACCOUNT = (AppiumBy.ACCESSIBILITY_ID, "使用另一个帐户")
    SAVED_ACCOUNTS = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name BEGINSWITH '使用 ' AND name ENDSWITH '登录。'",
    )
    PASSWORD = (AppiumBy.CLASS_NAME, "XCUIElementTypeSecureTextField")
    KEYBOARD = (AppiumBy.CLASS_NAME, "XCUIElementTypeKeyboard")
    DONE = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND (name == '完成' OR name == 'Done') "
        "AND visible == true",
    )
