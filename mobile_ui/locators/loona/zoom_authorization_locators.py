from appium.webdriver.common.appiumby import AppiumBy


class ZoomAuthorizationLocators:
    """Zoom 登录及 Loona 授权确认页的真机控件，Cookie 关闭限定在网页内。"""

    EMAIL = (AppiumBy.ACCESSIBILITY_ID, "电子邮件地址")
    PASSWORD = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeSecureTextField' AND name == '密码'",
    )
    LOGIN = (AppiumBy.ACCESSIBILITY_ID, "登录")
    EMAIL_CODE_PROMPT = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeStaticText' AND name CONTAINS '查收电子邮件' "
        "AND name CONTAINS '输入验证码' AND visible == true",
    )
    VERIFY_EMAIL_CODE = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == '验证' AND visible == true",
    )
    SAVE_PASSWORD_LATER = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == '以后' AND visible == true",
    )
    GOOGLE_LOGIN = (
        AppiumBy.IOS_PREDICATE,
        "(type == 'XCUIElementTypeButton' OR type == 'XCUIElementTypeLink') AND "
        "(name == 'Google' OR name == '使用 Google 登录' OR name == '使用Google登录' "
        "OR name == '使用 Google 账号登录' OR name == '使用 Google 帐号登录' "
        "OR name == 'Sign in with Google' OR name == 'Continue with Google')",
    )
    COOKIE_CLOSE = (
        AppiumBy.XPATH,
        "//XCUIElementTypeWebView//XCUIElementTypeButton[@name='关闭']",
    )
    CONSENT_TITLE = (
        AppiumBy.ACCESSIBILITY_ID,
        "Loona Deskmate would like permission to:",
    )
    CONSENT_ALLOW = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == 'Allow'",
    )
    CONSENT_DECLINE = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == 'Decline'",
    )
    SWITCH_ACCOUNT = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == 'Switch account'",
    )

    @staticmethod
    def code_digit(position: int) -> tuple[str, str]:
        """精确定位邮箱验证页中的单个验证码数字输入框。"""

        return (
            AppiumBy.IOS_PREDICATE,
            "type == 'XCUIElementTypeTextField' "
            f"AND name == '字符{position}/6' AND visible == true",
        )
