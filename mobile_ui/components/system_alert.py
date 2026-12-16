from __future__ import annotations

import allure
from selenium.common.exceptions import WebDriverException

from mobile_ui.locators.system.alert_locators import SystemAlertLocators
from mobile_ui.pages.base_page import BasePage


class SystemAlert(BasePage):
    """供多个页面复用的 iOS 系统弹窗组件。"""

    def is_visible(self) -> bool:
        """判断当前页面是否显示 iOS 系统弹窗。"""

        return self.is_displayed(SystemAlertLocators.ALERT, timeout=1) or bool(self.button_labels())

    def button_labels(self) -> list[str]:
        """读取当前 iOS 系统弹窗按钮文本；没有弹窗时返回空列表。"""

        try:
            labels = self.driver.execute_script(
                "mobile: alert",
                {"action": "getButtons"},
            )
        except WebDriverException:
            return []
        if not isinstance(labels, list):
            return []
        return [str(label) for label in labels]

    @allure.step("点击 iOS 系统弹窗按钮：{button_label}")
    def tap_button(self, button_label: str) -> None:
        """使用 WDA 原生弹窗命令按指定文本点击系统弹窗按钮。"""

        self.driver.execute_script(
            "mobile: alert",
            {"action": "accept", "buttonLabel": button_label},
        )

    def tap_first_available(self, button_labels: tuple[str, ...]) -> bool:
        """按优先级点击首个存在的系统弹窗按钮，并返回是否成功处理。"""

        available = self.button_labels()
        selected = next((label for label in button_labels if label in available), None)
        if selected is None:
            return False
        self.tap_button(selected)
        return True

    @allure.step("允许当前 iOS 系统弹窗")
    def allow_if_present(self) -> bool:
        """存在系统弹窗时点击允许，并返回是否执行了操作。"""

        if self.tap_first_available(
            (
                "允许完全访问",
                "使用App时允许",
                "允许一次",
                "允许",
                "Allow Full Access",
                "Allow While Using App",
                "Allow Once",
                "Allow",
            )
        ):
            return True
        if not self.is_visible():
            return False
        self.tap(SystemAlertLocators.ALLOW_BUTTON)
        return True

    @allure.step("拒绝当前 iOS 系统弹窗")
    def deny_if_present(self) -> bool:
        """存在系统弹窗时点击不允许，并返回是否执行了操作。"""

        if self.tap_first_available(("不允许", "Don’t Allow", "Don't Allow")):
            return True
        if not self.is_visible():
            return False
        self.tap(SystemAlertLocators.DENY_BUTTON)
        return True
