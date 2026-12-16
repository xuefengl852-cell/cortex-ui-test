from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class GoogleAuthorizationLocators:
    """Google 系统网页授权页的账号选择、登录和验证元素。"""

    ACCOUNT_PICKER: Locator = (AppiumBy.ACCESSIBILITY_ID, "选择账号")
    OTHER_ACCOUNT: Locator = (AppiumBy.ACCESSIBILITY_ID, "使用其他账号")
    EMAIL_FIELD: Locator = (AppiumBy.ACCESSIBILITY_ID, "邮箱或电话号码")
    PASSWORD_FIELD: Locator = (AppiumBy.CLASS_NAME, "XCUIElementTypeSecureTextField")
    NEXT_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "下一步")
    KEYBOARD: Locator = (AppiumBy.CLASS_NAME, "XCUIElementTypeKeyboard")
    KEYBOARD_DONE: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND (name == '完成' OR name == 'Done') "
        "AND visible == true",
    )
    SIGN_IN_HEADING: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeStaticText' AND (name == '登录' OR name == 'Sign in')",
    )
    IOS_FILL_USERNAME: Locator = (AppiumBy.ACCESSIBILITY_ID, "FillPasswordButton")
    CAPTCHA: Locator = (AppiumBy.ACCESSIBILITY_ID, "reCAPTCHA")
    ROBOT_PROOF: Locator = (AppiumBy.ACCESSIBILITY_ID, "证明您不是自动程序")
    VERIFICATION_ERROR: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeStaticText' AND "
        "(name == '出了点问题，请重试。' OR name == '抱歉，出了点问题。请重试。')",
    )
    RELOAD: Locator = (AppiumBy.ACCESSIBILITY_ID, "ReloadButton")
    IDENTITY_REJECTED: Locator = (AppiumBy.ACCESSIBILITY_ID, "Google 无法验证此账号归您所有。")
    HUMAN_VERIFICATION: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeStaticText' AND "
        "(name == '验证身份' OR name == '证明您不是自动程序' "
        "OR name == 'Verify it’s you' OR name == 'Verify your identity' "
        "OR name == 'Verify you’re not a robot')",
    )
    LOONA_CONSENT_TITLE: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeStaticText' AND "
        "(name == '“Loona Deskmate”想要访问您的 Google 账号' "
        "OR name == 'Loona Deskmate wants access to your Google Account' "
        "OR name == '登录Loona Deskmate')",
    )
    CONSENT_CONTINUE: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND (name == '继续' OR name == 'Continue')",
    )
    CLOSE_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "关闭")

    @staticmethod
    def account(email: str) -> Locator:
        """使用账号邮箱定位 Google 的已保存账号选项。"""

        return AppiumBy.ACCESSIBILITY_ID, email
