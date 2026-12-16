from __future__ import annotations

import allure

from mobile_ui.locators.system import IOSSettingsLocators
from mobile_ui.pages.base_page import BasePage


class IOSSettingsPage(BasePage):
    """iOS 系统设置应用的页面对象。"""

    BUNDLE_ID = "com.apple.Preferences"

    @allure.step("打开 iOS 设置应用")
    def open(self) -> IOSSettingsPage:
        """激活 iOS 设置应用，等待页面加载并返回当前页面对象。"""

        self.activate_app(self.BUNDLE_ID)
        self.wait_until(lambda _: self.is_loaded())
        return self

    def is_loaded(self) -> bool:
        """根据前台 Bundle ID 和应用根元素判断设置页是否加载完成。"""

        return self.active_bundle_id() == self.BUNDLE_ID and self.is_displayed(
            IOSSettingsLocators.APPLICATION_ROOT
        )

    @allure.step("打开 Loona Deskmate 的 iOS 通知权限")
    def open_loona_notifications(self, bundle_id: str) -> None:
        """打开指定 App 的系统设置并确认通知子页属于 Loona Deskmate。"""

        self.open()
        self.driver.execute_script(
            "mobile: deepLink", {"url": f"App-prefs:{bundle_id}", "bundleId": self.BUNDLE_ID}
        )
        self.wait_until(
            lambda _: (
                self.attribute_of(IOSSettingsLocators.NAVIGATION_BAR, "name", timeout=1)
                == "Loona Deskmate"
            )
        )
        self.tap(IOSSettingsLocators.APP_NOTIFICATIONS_ROW)
        self.find_visible(IOSSettingsLocators.ALLOW_NOTIFICATIONS_SWITCH)
        self._assert_loona_notifications()

    def _assert_loona_notifications(self) -> None:
        """用前台 Bundle ID 和返回入口的名称防止误改其他 App 的设置。"""

        if (
            self.active_bundle_id() != self.BUNDLE_ID
            or self.attribute_of(IOSSettingsLocators.NAVIGATION_BACK, "label") != "Loona Deskmate"
        ):
            raise AssertionError("当前页不是 Loona Deskmate 的 iOS 通知设置")

    def notification_permission_enabled(self) -> bool:
        """读取 iOS 主通知开关的当前值，拒绝未知值。"""

        self._assert_loona_notifications()
        value = self.value_of(IOSSettingsLocators.ALLOW_NOTIFICATIONS_SWITCH)
        if value not in {"0", "1"}:
            raise AssertionError("iOS 通知权限开关未返回明确状态")
        return value == "1"

    @allure.step("将 Loona 的 iOS 通知权限设为 {enabled}")
    def set_notification_permission(self, enabled: bool) -> None:
        """只在状态不同时点击主开关，并核验系统已应用目标值。"""

        if self.notification_permission_enabled() != enabled:
            self.tap_visible_area(IOSSettingsLocators.ALLOW_NOTIFICATIONS_CONTROL)
            self.wait_until(lambda _: self.notification_permission_enabled() == enabled)
