from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class NotionAuthorizationLocators:
    """已走查的 Notion 登录入口和客户端标题定位器。"""

    LOGIN_TITLE = (AppiumBy.ACCESSIBILITY_ID, "登录你的 Notion 帐号")
    GOOGLE = (AppiumBy.ACCESSIBILITY_ID, "Google")
    CLIENT_TITLE = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeStaticText' AND (name == 'Loona Deskmate' OR "
        "name == 'loonadm 已拥有以下权限')",
    )
    SELECT_PAGES = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == '选择页面' AND visible == true",
    )
    PICKER_TITLE = (AppiumBy.ACCESSIBILITY_ID, "允许“loonadm”访问这些页面")
    ALLOW_ACCESS = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == '允许访问' AND visible == true",
    )

    @staticmethod
    def workspace(label: str) -> Locator:
        """匹配用户已批准的完整工作区标签，包括页面显示的图标。"""

        return AppiumBy.ACCESSIBILITY_ID, label
