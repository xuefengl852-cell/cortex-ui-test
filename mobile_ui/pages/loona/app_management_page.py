from __future__ import annotations

import re
from xml.etree import ElementTree as ET

import allure
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException

from mobile_ui.core.reporting import private_step
from mobile_ui.core.ui_prerequisites import IntegrationCatalogUnavailable
from mobile_ui.data.connection_state import account_panel_labels, connection_states
from mobile_ui.locators.loona.app_management_locators import AppManagementLocators
from mobile_ui.pages.base_page import BasePage


class AppManagementPage(BasePage):
    """登录后应用管理与第三方服务连接列表页面对象。"""

    def wait_until_loaded(self, timeout: float = 20) -> AppManagementPage:
        """等待应用管理标题、说明和首个应用卡片显示。"""

        self.find_visible(AppManagementLocators.PAGE_TITLE, timeout)
        self.find_visible(AppManagementLocators.PAGE_SUBTITLE, timeout)
        try:
            # 页面重进或点击重试后，旧错误可保留到异步请求结束；先等真实卡片。
            self.wait_until(
                lambda _: self.is_present(AppManagementLocators.service("Gmail")), timeout
            )
        except TimeoutException:
            if self.is_displayed(AppManagementLocators.CATALOG_ERROR, timeout=0.2):
                raise IntegrationCatalogUnavailable(
                    "App应用目录加载失败：请求超时，请重试！"
                ) from None
            raise
        self.find(AppManagementLocators.service("Gmail"), timeout)
        return self

    def retry_catalog_once(self) -> AppManagementPage:
        """仅在国际版目录错误页点击一次重试，仍以真实卡片加载判定，不重登或更改绑定。"""
        caps = self.driver.capabilities
        target = caps.get("appium:bundleId") or caps.get("bundleId")
        if target != "com.keyirobot.loona-dm" or self.active_bundle_id() != target:
            raise RuntimeError("目录重试不在国际版前台，停止点击")
        self.find_visible(AppManagementLocators.PAGE_TITLE)
        self.find_visible(AppManagementLocators.PAGE_SUBTITLE)
        if not self.is_displayed(AppManagementLocators.CATALOG_ERROR, timeout=0.5):
            return self.wait_until_loaded()
        controls = [
            element
            for element in self.find_all(AppManagementLocators.CATALOG_RETRY)
            if element.is_displayed() and element.is_enabled()
        ]
        if len(controls) != 1:
            raise AssertionError("目录重试按钮不唯一或不可用，停止点击")
        # 当前按钮的可访问矩形含下方空白；按实际元素上沿可见部分命中胶囊按钮。
        self.tap_visible_area(AppManagementLocators.CATALOG_RETRY)
        return self.wait_until_loaded(timeout=30)

    def is_loaded(self) -> bool:
        """通过页面标题和 Gmail 卡片判断应用管理是否已加载。"""

        return self.is_displayed(AppManagementLocators.PAGE_TITLE) and self.is_present(
            AppManagementLocators.service("Gmail")
        )

    def available_services(self) -> list[str]:
        """返回当前页面结构中已存在的第三方服务名称。"""

        return [
            name
            for name in AppManagementLocators.SERVICE_NAMES
            if self.is_present(AppManagementLocators.service(name))
        ]

    def connect_button_count(self) -> int:
        """统计页面结构中可用的连接按钮数量。"""

        return len(self.find_all(AppManagementLocators.CONNECT_BUTTONS))

    def connection_snapshot(self) -> dict[str, str]:
        """同时读取卡片连接按钮、标记、开关和账户入口，仅比较状态，不输出身份。"""

        try:
            return self.wait_until(lambda _: connection_states(self.driver.page_source), timeout=30)
        except TimeoutException:
            raise AssertionError("应用卡片连接证据缺失或重复，不能确认授权前后状态") from None

    def wait_until_connected(self, service_name: str, timeout: float = 60) -> None:
        """等待同一卡片同时具有已连接标记、账户入口和启停开关，不以网页关闭判成功。"""

        self.wait_until(
            lambda _: (
                (connection_states(self.driver.page_source) or {})
                .get(service_name, "")
                .startswith("已连接/")
            ),
            timeout,
        )

    def set_service_enabled(self, service_name: str, enabled: bool) -> None:
        """幂等切换已连接服务，实际等待卡片变化，保留多账户数量信息。"""
        current = self.connection_snapshot()[service_name]
        if not current.startswith("已连接/"):
            raise AssertionError("服务尚未连接，不能用开关代替授权")
        pieces = current.split("/")
        pieces[1] = "启用" if enabled else "停用"
        expected = "/".join(pieces)
        if current == expected:
            return
        locator = AppManagementLocators.enabled_switch(service_name)
        self.scroll_to_element(locator)
        self.find_visible(locator).click()
        self.wait_until(lambda _: self.connection_snapshot()[service_name] == expected, timeout=30)

    def open_account_panel(self, service_name: str) -> None:
        """滚动打开指定服务的已连接账户面板，不修改启停开关。"""

        locator = AppManagementLocators.account_button(service_name)
        self.scroll_to_element(locator)
        self.tap_visible_area(locator)
        self.find_visible(AppManagementLocators.account_title(service_name))

    @private_step("核验已连接服务的预期测试身份")
    def assert_account_identity(
        self, service_name: str, expected_email: str, *, expected_account_label: str = ""
    ) -> None:
        """邮箱服务核验邮箱；Slack只核验用户已确认的面板标识，不从邮箱前缀推断。"""

        if service_name == "Slack" and not expected_account_label:
            raise ValueError("Slack需要配置已确认的expected_account_label，不能从邮箱猜测")

        self.find_visible(AppManagementLocators.account_title(service_name))
        self.find_visible(AppManagementLocators.DISCONNECT)
        self.find_visible(
            AppManagementLocators.ADD_OTHER_MAIL
            if service_name == "其他邮箱"
            else AppManagementLocators.OTHER_ACCOUNT
        )
        if service_name == "Slack":
            if account_panel_labels(self.driver.page_source, service_name) != [
                expected_account_label
            ]:
                raise AssertionError("Slack账户面板未唯一匹配已确认的测试身份，停止后续操作")
            return
        emails = [
            e.get("name", "").casefold()
            for e in ET.fromstring(self.driver.page_source).iter("XCUIElementTypeStaticText")
            if e.get("visible") == "true" and re.fullmatch(r"[^@\s]+@[^@\s]+", e.get("name", ""))
        ]
        if len(emails) != 1 or emails[0] != expected_email.casefold():
            raise AssertionError("账户面板未唯一匹配预期测试身份，已停止后续绑定操作")

    def close_account_panel(self, service_name: str) -> None:
        """安全关闭账户面板，兼容断开完成后面板已自行关闭的竞态，不盲点背景。"""

        title = AppManagementLocators.account_title(service_name)
        if not self.is_displayed(title, timeout=0.5):
            return
        try:
            # 使用原生元素点击：若面板自行消失，旧元素会失效，不会点到背景同一坐标。
            self.find_visible(AppManagementLocators.ACCOUNT_CANCEL, timeout=2).click()
        except (TimeoutException, StaleElementReferenceException):
            if not self.is_displayed(title, timeout=0.5):
                return
            raise
        self.wait_until_gone(title, timeout=15)

    @private_step("仅断开本轮创建且身份已核验的测试绑定")
    def disconnect_owned_account(
        self, service_name: str, expected_email: str, *, expected_account_label: str = ""
    ) -> None:
        """在调用者确认绑定属于本轮后核对身份再断开，等待实际回到连接按钮。"""

        self.assert_account_identity(
            service_name, expected_email, expected_account_label=expected_account_label
        )
        self.find_hittable(AppManagementLocators.DISCONNECT).click()
        self.wait_until_disconnected(service_name, timeout=60)

    def is_disconnected(self, service_name: str) -> bool:
        """仅以指定服务明确展示连接按钮判断未连接，不以浏览器消失代替成功。"""

        return self.is_present(AppManagementLocators.connect_button_for(service_name))

    def wait_until_disconnected(self, service_name: str, timeout: float = 30) -> None:
        """等待指定服务回到未连接状态，其他卡片的连接按钮不作为证据。"""

        self.wait_until(lambda _: self.is_disconnected(service_name), timeout)

    def is_service_card_visible(self, service_name: str) -> bool:
        """判断指定服务名称及同一行连接按钮均可见，不发起实际授权。"""

        return self.is_displayed(AppManagementLocators.service(service_name)) and self.is_displayed(
            AppManagementLocators.connect_button_for(service_name)
        )

    @allure.step("滑动查看应用：{service_name}")
    def scroll_to_service(self, service_name: str) -> None:
        """滑动应用列表，直到指定第三方服务卡片可见。"""

        if service_name not in AppManagementLocators.SERVICE_NAMES:
            raise ValueError(f"不支持的应用名称：{service_name}")
        self.scroll_to_element(AppManagementLocators.service(service_name))

    @allure.step("打开 {service_name} 连接流程")
    def open_connection(self, service_name: str) -> None:
        """滚动到指定应用并点击其独立的连接按钮。"""

        self.scroll_to_service(service_name)
        self.tap(AppManagementLocators.connect_button_for(service_name))

    @allure.step("退出应用管理模块")
    def go_back(self) -> None:
        """点击返回按钮离开应用管理，不发起第三方授权。"""

        self.tap(AppManagementLocators.BACK_BUTTON)
