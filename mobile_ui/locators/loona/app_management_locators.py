from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.data.oauth_catalog import APPLICATION_CARD_TITLES, APPLICATION_SERVICE_NAMES
from mobile_ui.locators import Locator


class AppManagementLocators:
    """应用管理页标题、应用卡片和公共操作定位器。"""

    BACK_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "返回")
    PAGE_TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "应用管理")
    CATALOG_ERROR: Locator = (AppiumBy.ACCESSIBILITY_ID, "请求超时，请重试！")
    CATALOG_RETRY: Locator = (AppiumBy.ACCESSIBILITY_ID, "立即重试")
    PAGE_SUBTITLE: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "连接应用，让Loona Deskmate做得更多",
    )
    CONNECT_BUTTONS: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == '连接'",
    )
    DONE_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "完成")
    ACCOUNT_CANCEL: Locator = (AppiumBy.ACCESSIBILITY_ID, "取消")
    DISCONNECT: Locator = (AppiumBy.ACCESSIBILITY_ID, "断开")
    OTHER_ACCOUNT: Locator = (AppiumBy.ACCESSIBILITY_ID, "配置其他账号")
    ADD_OTHER_MAIL: Locator = (AppiumBy.ACCESSIBILITY_ID, "添加新的其他邮箱账户")

    SERVICE_NAMES = APPLICATION_SERVICE_NAMES

    @staticmethod
    def enabled_switch(name: str) -> Locator:
        """限定指定服务卡片的启停开关，不能匹配相邻应用。"""
        if name not in AppManagementLocators.SERVICE_NAMES:
            raise ValueError("不支持的应用名称")
        return AppiumBy.IOS_PREDICATE, f"type == 'XCUIElementTypeSwitch' AND name == '{name}'"

    @staticmethod
    def service(name: str) -> Locator:
        """根据应用名称生成对应卡片的定位器。"""

        return AppiumBy.ACCESSIBILITY_ID, name

    @staticmethod
    def account_button(name: str) -> Locator:
        """定位已连接服务的账户按钮，避免点击启停开关或其他服务。"""

        if name not in AppManagementLocators.SERVICE_NAMES:
            raise ValueError("不支持的应用名称")
        return AppiumBy.IOS_PREDICATE, f"type == 'XCUIElementTypeButton' AND name == '{name} 账户'"

    @staticmethod
    def account_title(name: str) -> Locator:
        """定位账户面板的静态标题，与背景同名按钮区分。"""

        if name not in AppManagementLocators.SERVICE_NAMES:
            raise ValueError("不支持的应用名称")
        return (
            AppiumBy.IOS_PREDICATE,
            f"type == 'XCUIElementTypeStaticText' AND name == '{name} 账户'",
        )

    @staticmethod
    def connect_button_for(name: str) -> Locator:
        """根据应用名称定位同一行的连接按钮，避免误点其他服务。"""

        strategy, selector = AppManagementLocators.state_button_for(name)
        return strategy, selector + "[@name='连接']"

    @staticmethod
    def state_button_for(name: str) -> Locator:
        """限定卡片所属按钮供连接筛选使用；完整已连接状态由快照解析，不读取此定位器。"""

        if name not in AppManagementLocators.SERVICE_NAMES:
            raise ValueError(f"不支持的应用名称：{name}")
        services = " or ".join(f"@name='{title}'" for title in APPLICATION_CARD_TITLES)
        # 真机列表的多张卡片可能是同一父节点的扁平兄弟，不能直接取后面的首个连接按钮。
        return (
            AppiumBy.XPATH,
            "//XCUIElementTypeButton[preceding-sibling::XCUIElementTypeStaticText["
            + services
            + f"][1][@name='{name}']]",
        )
