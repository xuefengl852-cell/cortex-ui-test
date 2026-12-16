from __future__ import annotations

import allure

from mobile_ui.locators.loona.device_settings_locators import DeviceSettingsLocators
from mobile_ui.pages.base_page import BasePage


class DeviceSettingsPage(BasePage):
    """仅验证设备设置和自动唤醒说明 UI，不连接、配对或读取实体硬件。"""

    def wait_until_loaded(self, timeout: float = 20) -> DeviceSettingsPage:
        """等待设备设置页标题与自动唤醒入口显示，不要求硬件在线。"""

        self.find_visible(DeviceSettingsLocators.PAGE_TITLE, timeout)
        self.find_visible(DeviceSettingsLocators.AUTO_WAKE_BUTTON, timeout)
        return self

    def is_loaded(self) -> bool:
        """通过设备设置页标题和自动唤醒入口判断页面是否已加载。"""

        return self.is_displayed(DeviceSettingsLocators.PAGE_TITLE) and self.is_displayed(
            DeviceSettingsLocators.AUTO_WAKE_BUTTON
        )

    @allure.step("打开设备自动唤醒说明")
    def open_auto_wake(self) -> DeviceSettingsPage:
        """打开新版自动唤醒说明并等待当前页面全部关键控件出现。"""

        self.tap(DeviceSettingsLocators.AUTO_WAKE_BUTTON)
        self.wait_until(lambda _: self.is_auto_wake_loaded(), timeout=20)
        return self

    def is_auto_wake_loaded(self) -> bool:
        """判断新版标题、说明、视频、开始设置及返回按钮是否全部可见。"""

        required = (
            DeviceSettingsLocators.AUTO_WAKE_TITLE,
            DeviceSettingsLocators.AUTO_WAKE_DESCRIPTION,
            DeviceSettingsLocators.AUTO_WAKE_VIDEO,
            DeviceSettingsLocators.AUTO_WAKE_START_BUTTON,
            DeviceSettingsLocators.BACK_BUTTON,
        )
        return all(self.is_displayed(locator) for locator in required)

    @allure.step("从自动唤醒说明返回设备设置")
    def return_from_auto_wake(self) -> DeviceSettingsPage:
        """使用新版返回按钮退出说明，不点击开始设置或修改 iOS 快捷指令。"""

        self.tap_visible_area(DeviceSettingsLocators.BACK_BUTTON)
        self.wait_until_gone(DeviceSettingsLocators.AUTO_WAKE_START_BUTTON)
        return self.wait_until_loaded()

    @allure.step("退出设备设置模块")
    def go_back(self) -> None:
        """点击返回按钮离开设备设置模块，不发起任何实体设备操作。"""

        self.tap(DeviceSettingsLocators.BACK_BUTTON)
