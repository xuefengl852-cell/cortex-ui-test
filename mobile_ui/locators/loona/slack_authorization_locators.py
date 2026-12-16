from appium.webdriver.common.appiumby import AppiumBy


class SlackAuthorizationLocators:
    """Slack 国际版授权网页的真机定位器，XPath避免复用宿主App内的旧元素快照。"""

    WORKSPACE = (
        AppiumBy.XPATH,
        "//XCUIElementTypeTextField[@name='输入工作区的 Slack 网址']",
    )
    CONTINUE = (AppiumBy.XPATH, "//XCUIElementTypeButton[@name='继续']")
    EMAIL = (AppiumBy.XPATH, "//XCUIElementTypeTextField[@name='电子邮件地址']")
    PASSWORD = (AppiumBy.XPATH, "//XCUIElementTypeSecureTextField[@name='密码']")
    LOGIN = (AppiumBy.XPATH, "//XCUIElementTypeButton[@name='登录']")
    AUTOFILL_CLOSE = (AppiumBy.XPATH, "//XCUIElementTypeButton[@name='xmark']")
    LATER = (AppiumBy.XPATH, "//XCUIElementTypeButton[@name='以后']")
    COOKIE_SETTINGS = (
        AppiumBy.XPATH,
        "//XCUIElementTypeButton[@name='Cookie 设置, 打开首选项中心对话框' "
        "or @name='Cookie同意管理, 打开首选项中心对话框']",
    )
    COOKIE_REJECT_ALL = (AppiumBy.XPATH, "//XCUIElementTypeButton[@name='拒绝所有']")
    COOKIE_SAVE = (AppiumBy.XPATH, "//XCUIElementTypeButton[@name='保存设定']")
    CONSENT_TITLE = (
        AppiumBy.XPATH,
        "//XCUIElementTypeStaticText[@name='允许 Loona Deskmate 访问 Slack']",
    )
    ALLOW = (AppiumBy.XPATH, "//XCUIElementTypeButton[@name='允许']")

    @staticmethod
    def confirmation_digit(index: int) -> tuple[str, str]:
        """按已走查的6个输入框定位单个数字，不把实际确认码写入定位器或报告。"""

        if index not in range(1, 7):
            raise ValueError("Slack确认码输入框索引必须为1至6")
        return (
            AppiumBy.XPATH,
            f"//XCUIElementTypeTextField[@name='6 个中的第 {index} 位数字']",
        )
