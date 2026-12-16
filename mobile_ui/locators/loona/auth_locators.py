from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class AuthCommonLocators:
    """登录、注册和重置密码页面共用的元素定位器。"""

    BACK_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "返回")
    EMAIL_INPUT: Locator = (
        AppiumBy.XPATH,
        "(//XCUIElementTypeTextField[@visible='true'])[1]",
    )
    AGREEMENT_SWITCH: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeSwitch' AND name CONTAINS '用户协议'",
    )
    TERMS_LINK: Locator = (AppiumBy.ACCESSIBILITY_ID, "rb-agreement://terms")
    PRIVACY_LINK: Locator = (AppiumBy.ACCESSIBILITY_ID, "rb-agreement://privacy")
    TERMS_PAGE_TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "用户协议")
    PRIVACY_PAGE_TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "隐私政策")
    AGREEMENT_REQUIRED_MESSAGE: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "请阅读并同意 用户协议 和 隐私政策",
    )


class EmailLoginLocators:
    """国际版邮箱登录页面的元素定位器。"""

    TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "邮箱登录")
    DESCRIPTION: Locator = (AppiumBy.ACCESSIBILITY_ID, "请输入邮箱和密码")
    PASSWORD_INPUT: Locator = (
        AppiumBy.XPATH,
        "//XCUIElementTypeSecureTextField[@visible='true']",
    )
    SHOW_PASSWORD_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "显示密码")
    HIDE_PASSWORD_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "隐藏密码")
    VISIBLE_PASSWORD_INPUT: Locator = (
        AppiumBy.XPATH,
        "(//XCUIElementTypeTextField[@visible='true'])[2]",
    )
    FORGOT_PASSWORD_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "忘记密码？")
    GO_TO_REGISTER_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "去注册")
    LOGIN_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "登录")


class RegistrationLocators:
    """国际版邮箱注册页面的元素定位器。"""

    TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "账户注册")
    DESCRIPTION: Locator = (AppiumBy.ACCESSIBILITY_ID, "请输入一个新的邮箱")
    GO_TO_LOGIN_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "已有账号？去登录")
    NEXT_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "下一步")


class RegistrationVerificationLocators:
    """国际版邮箱注册验证码页面的元素定位器。"""

    TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "账户验证")
    CODE_INPUT: Locator = (
        AppiumBy.XPATH,
        "//XCUIElementTypeTextField[@visible='true']",
    )
    VERIFY_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "验证")
    RESEND_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "重新发送")


class RegistrationPasswordLocators:
    """国际版邮箱注册密码设置页面的元素定位器。"""

    TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "密码设置")
    PASSWORD_INPUT: Locator = (
        AppiumBy.XPATH,
        "(//XCUIElementTypeSecureTextField[@visible='true'])[1]",
    )
    CONFIRM_PASSWORD_INPUT: Locator = (
        AppiumBy.XPATH,
        "(//XCUIElementTypeSecureTextField[@visible='true'])[2]",
    )
    CONFIRM_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "确认")


class PasswordResetLocators:
    """国际版重置密码页面的元素定位器。"""

    TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "重置密码")
    DESCRIPTION: Locator = (AppiumBy.ACCESSIBILITY_ID, "请输入你账号的注册邮箱")
    NEXT_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "下一步")
    VERIFICATION_DESCRIPTION: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeStaticText' AND "
        "name BEGINSWITH '已向 ' AND name CONTAINS '发送验证码'",
    )
    CODE_INPUT: Locator = (
        AppiumBy.XPATH,
        "//XCUIElementTypeTextField[@visible='true']",
    )
    VERIFY_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "验证")
    RESEND_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "重新发送")
    PASSWORD_TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "密码设置")
    PASSWORD_INPUT: Locator = (
        AppiumBy.XPATH,
        "(//XCUIElementTypeSecureTextField[@visible='true'])[1]",
    )
    CONFIRM_PASSWORD_INPUT: Locator = (
        AppiumBy.XPATH,
        "(//XCUIElementTypeSecureTextField[@visible='true'])[2]",
    )
    CONFIRM_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "确认")
