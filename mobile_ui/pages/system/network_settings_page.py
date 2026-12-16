from __future__ import annotations

from selenium.common.exceptions import StaleElementReferenceException, TimeoutException

from mobile_ui.core.auth_banner import cellular_notice_tap_point
from mobile_ui.locators.system.network_settings_locators import IOSNetworkSettingsLocators as L
from mobile_ui.pages.base_page import BasePage


class IOSNetworkSettingsPage(BasePage):
    """当前中文iOS设置的网络页面，只控制Wi-Fi，不修改蜂窝或蓝牙。"""

    BUNDLE = "com.apple.Preferences"
    ROOT = L.ROOT
    WIFI_ROW = L.WIFI_ROW
    CELLULAR_ROW = L.CELLULAR_ROW
    WIFI_SWITCH = L.WIFI_SWITCH

    def open_root(self) -> None:
        """进入设置并逐级返回真实根页，不能误点账户或其他网络设置。"""
        self.dismiss_cellular_off_notice()
        self.driver.execute_script(
            "mobile: launchApp", {"bundleId": self.BUNDLE, "asAppUnderTest": True}
        )
        self.dismiss_cellular_off_notice()
        for _ in range(8):
            if self.is_displayed(self.ROOT, timeout=0.3):
                break
            self.driver.back()
        else:
            raise AssertionError("未找到iOS设置根页")
        for _ in range(4):
            try:
                self.find_hittable(self.WIFI_ROW, timeout=0.5)
                self.find_hittable(self.CELLULAR_ROW, timeout=0.5)
                return
            except TimeoutException:
                self.driver.execute_script("mobile: scroll", {"direction": "up"})
        raise AssertionError("设置根页没有唯一可命中的网络入口")

    def cellular_is_disabled(self) -> bool:
        """只在根页读取蜂窝网络行的明确关闭状态，不操作SIM或数据开关。"""
        self.find_visible(self.ROOT)
        return "关闭" in str(self.find_hittable(self.CELLULAR_ROW).get_attribute("label"))

    def wifi_connection_label(self) -> str:
        """在内存读取当前Wi-Fi连接标签用于恢复原连接，不输出SSID。"""
        self.find_visible(self.ROOT)
        return str(self.find_hittable(self.WIFI_ROW).get_attribute("label") or "")

    def open_wifi(self) -> None:
        """从已识别根页打开无线局域网页，要求真实主开关出现。"""
        if not self.is_displayed(self.WIFI_SWITCH, timeout=0.3):
            self.open_root()
            self.tap_visible_area(self.WIFI_ROW)
        self.find_visible(self.WIFI_SWITCH)

    def wifi_enabled(self) -> bool:
        """只接受系统明确的0或1，不把未知控件值当成关闭。"""

        def read(_):
            """系统扫描附近网络时会重建开关节点，只重新读取，不重复切换。"""
            try:
                value = str(self.find_visible(self.WIFI_SWITCH).get_attribute("value"))
            except StaleElementReferenceException:
                return None
            if value not in {"0", "1"}:
                raise AssertionError("Wi-Fi开关未返回确定状态")
            return value

        return self.wait_until(read, timeout=10) == "1"

    def set_wifi(self, enabled: bool) -> None:
        """只在状态不同时切换已核验的Wi-Fi主开关，并等待目标状态。"""
        self.open_wifi()
        if self.wifi_enabled() != enabled:
            self.tap_visible_area(self.WIFI_SWITCH)
        self.wait_until(lambda _: self.wifi_enabled() == enabled, timeout=10)

    def return_to_app(self, bundle: str) -> None:
        """恢复被测App为XCTest目标，避免后续认证操作落到系统设置。"""
        self.driver.execute_script(
            "mobile: launchApp", {"bundleId": bundle, "asAppUnderTest": True}
        )
        self.dismiss_cellular_off_notice()
        self.wait_until(lambda _: self.active_bundle_id() == bundle, timeout=10)

    def dismiss_cellular_off_notice(self) -> bool:
        """仅点击完整系统网络提示中的“好”，布局不符则不点击或修改蜂窝数据。"""
        point = cellular_notice_tap_point(self.driver)
        if point is None:
            return False
        width, height = self.get_window_size()
        self.driver.execute_script(
            "mobile: tap", {"x": round(point[0] * width), "y": round(point[1] * height)}
        )
        self.wait_until(lambda _: cellular_notice_tap_point(self.driver) is None, timeout=10)
        return True
