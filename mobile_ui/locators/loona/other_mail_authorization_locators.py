from appium.webdriver.common.appiumby import AppiumBy


class OtherMailAuthorizationLocators:
    """其他邮箱自动识别表单及系统密码建议的定位器。"""

    TITLE = (AppiumBy.ACCESSIBILITY_ID, "添加其他邮箱")
    EMAIL = (AppiumBy.CLASS_NAME, "XCUIElementTypeTextField")
    CLIENT_CODE = (AppiumBy.CLASS_NAME, "XCUIElementTypeSecureTextField")
    AUTO_MODE = (AppiumBy.ACCESSIBILITY_ID, "自动识别 IMAP / SMTP 配置")
    CONNECT = (AppiumBy.ACCESSIBILITY_ID, "连接")
    RETRY = (AppiumBy.ACCESSIBILITY_ID, "重试")
    AUTH_ERROR = (
        AppiumBy.ACCESSIBILITY_ID,
        "授权码或密码不正确。请到邮箱设置中重新获取授权码/应用专用密码后重试",
    )
    STRONG_PASSWORD_TITLE = (AppiumBy.ACCESSIBILITY_ID, "使用强密码？")
    STRONG_PASSWORD_CLOSE = (AppiumBy.ACCESSIBILITY_ID, "xmark")
    KEYBOARD_DONE = (AppiumBy.ACCESSIBILITY_ID, "完成")
    KEYBOARD = (AppiumBy.CLASS_NAME, "XCUIElementTypeKeyboard")
    SAVE_PASSWORD_TITLE = (AppiumBy.ACCESSIBILITY_ID, "保存密码？")
    SAVE_PASSWORD_LATER = (AppiumBy.ACCESSIBILITY_ID, "以后")
