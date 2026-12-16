from __future__ import annotations

from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators.system.network_conditioner_locators import (
    IOSNetworkConditionerLocators as L,
)
from mobile_ui.pages.system.network_settings_page import IOSNetworkSettingsPage


class IOSNetworkConditionerPage(IOSNetworkSettingsPage):
    """以已走查的系统预置100%丢包配置控制故障，不依赖Mac管理员隧道。"""

    PRESETS = frozenset(
        {
            "100% Loss",
            "3G",
            "DSL",
            "Edge",
            "High Latency DNS",
            "LTE",
            "Very Bad Network",
            "Wi-Fi",
            "Wi-Fi 802.11ac",
        }
    )

    def open(self) -> None:
        """进入开发者网络调节器，已在目标页则不重复导航。"""
        self.dismiss_cellular_off_notice()
        self.driver.execute_script(
            "mobile: launchApp", {"bundleId": self.BUNDLE, "asAppUnderTest": True}
        )
        if self.is_displayed(L.TITLE, timeout=1):
            return
        if not self.is_displayed(L.DEVELOPER_TITLE, timeout=0.3):
            self.open_root()
            for _ in range(12):
                if self.is_displayed(L.DEVELOPER_ENTRY, timeout=0.3):
                    self.tap_visible_area(L.DEVELOPER_ENTRY)
                    break
                self.driver.execute_script("mobile: scroll", {"direction": "down"})
            else:
                raise AssertionError("设置中未找到已走查的开发者入口")
        self.find_visible(L.DEVELOPER_TITLE)
        self.tap_visible_area(L.ENTRY)
        self.find_visible(L.TITLE)

    def enabled(self) -> bool:
        """读取明确启用值，不把不存在或未知值当成关闭。"""
        self.find_visible(L.TITLE)
        value = str(self.find_visible(L.ENABLE_VALUE).get_attribute("value"))
        if value not in {"0", "1"}:
            raise AssertionError("网络调节器启用状态不明确")
        return value == "1"

    def selected_profile(self) -> str:
        """只接受一个蓝色选中标记及已走查的系统预置名称。"""
        cells = self.find_all(L.SELECTED_PROFILE)
        if len(cells) != 1:
            raise AssertionError("网络调节器未返回唯一选中配置")
        name = str(cells[0].get_attribute("name") or "")
        if name not in self.PRESETS:
            raise AssertionError("当前选中未知自定义配置，未修改其设置")
        return name

    def assert_loss_preset(self) -> None:
        """要求100% Loss确为系统预置，拒绝同名的未知自定义配置。"""
        if self.find_visible(L.LOSS_PROFILE).get_attribute("value") != "预置":
            raise AssertionError("100% Loss不是已核验的系统预置")

    def select_profile(self, name: str) -> None:
        """仅在调节器关闭时选择预置，并核验蓝色选中标记。"""
        if name not in self.PRESETS or self.enabled():
            raise AssertionError("禁止在启用中切配置或选择未知配置")
        if self.selected_profile() != name:
            self.tap_visible_area(
                (
                    AppiumBy.IOS_PREDICATE,
                    f"type == 'XCUIElementTypeCell' AND name == '{name}' AND visible == true",
                )
            )
        self.wait_until(lambda _: self.selected_profile() == name, timeout=10)

    def set_enabled(self, enabled: bool) -> None:
        """只在状态不同时切换真实内层开关，并等待目标值。"""
        if self.enabled() != enabled:
            self.tap_visible_area(L.ENABLE_CONTROL)
        self.wait_until(lambda _: self.enabled() == enabled, timeout=10)
