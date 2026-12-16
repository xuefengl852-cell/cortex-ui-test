from __future__ import annotations

import allure
from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.components import SystemAlert
from mobile_ui.core.ui_prerequisites import DeviceConnectionRequired
from mobile_ui.locators.loona.account_locators import AccountSettingsLocators
from mobile_ui.locators.loona.home_locators import LoonaHomeLocators
from mobile_ui.locators.loona.settings_menu_locators import SettingsMenuLocators
from mobile_ui.locators.loona.system_settings_locators import SystemSettingsLocators
from mobile_ui.pages.base_page import BasePage
from mobile_ui.pages.loona.account_settings_page import AccountSettingsPage
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage
from mobile_ui.pages.loona.onboarding_page import OnboardingPage


class SettingsMenuPage(BasePage):
    """国际版登录后正式设置菜单，产品引导从此入口回看。"""

    def is_loaded(self) -> bool:
        """判断六个正式设置模块入口是否全部显示，不依赖Debug按钮。"""

        module_buttons = (
            SettingsMenuLocators.SCREEN_MIRRORING_BUTTON,
            SettingsMenuLocators.APP_MANAGEMENT_BUTTON,
            SettingsMenuLocators.PERSONAL_PROFILE_BUTTON,
            SettingsMenuLocators.DEVICE_SETTINGS_BUTTON,
            SettingsMenuLocators.SYSTEM_SETTINGS_BUTTON,
            SettingsMenuLocators.PRODUCT_GUIDE_BUTTON,
        )
        return all(self.is_displayed(locator, timeout=0.5) for locator in module_buttons)

    def wait_until_loaded(self, timeout: float = 20) -> SettingsMenuPage:
        """等待六个正式设置模块入口全部加载完成。"""

        self.wait_until(lambda _: self.is_loaded(), timeout)
        return self

    def _click_hittable_navigation(self, locator) -> None:
        """只点击原生可命中的唯一导航控件，点击前再次确认Loona仍在前台。"""
        entry = self.find_hittable(locator)
        capabilities = self.driver.capabilities
        target = capabilities.get("appium:bundleId") or capabilities.get("bundleId")
        if isinstance(target, str) and self.active_bundle_id() != target:
            raise RuntimeError("等待导航入口期间Loona离开前台，已停止点击")
        entry.click()

    def ensure_loaded(self, timeout: float = 45) -> SettingsMenuPage:
        """从子模块或设备页自动返回并保证停留在设置菜单。"""

        browser = AuthorizationBrowserPage(self.driver)
        alert = SystemAlert(self.driver)
        for _ in range(8):
            if browser.is_open():
                browser.close()
                continue
            capabilities = self.driver.capabilities
            target_bundle = capabilities.get("appium:bundleId") or capabilities.get("bundleId")
            if isinstance(target_bundle, str) and self.active_bundle_id() != target_bundle:
                raise RuntimeError(
                    "恢复设置菜单时被测 App 不在前台，已停止点击以避免操作第三方应用"
                )
            labels = alert.button_labels()
            cancel = next((label for label in ("取消", "Cancel") if label in labels), None)
            if cancel and ("继续" in labels or "Continue" in labels):
                alert.tap_button(cancel)
                continue
            if self.is_loaded():
                return self
            if AccountSettingsPage(self.driver).dismiss_login_permissions_if_present():
                continue
            if self.is_displayed(LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON, timeout=0.5):
                self._click_hittable_navigation(LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON)
                return self.wait_until_loaded(timeout)
            if self.is_displayed(
                AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE,
                timeout=0.5,
            ):
                self._click_hittable_navigation(AccountSettingsLocators.BACK_BUTTON)
                self.wait_until_gone(AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE, timeout=10)
                continue
            if self.is_displayed(
                SystemSettingsLocators.FEEDBACK_INPUT, timeout=0.5
            ) and self.is_displayed(SystemSettingsLocators.FEEDBACK_SEND_BUTTON, timeout=0.5):
                self.hide_keyboard()
                self.tap(SystemSettingsLocators.CANCEL_BUTTON)
                continue
            if self.is_displayed(SystemSettingsLocators.LANGUAGE_PICKER_TITLE, timeout=0.5):
                self.tap(SystemSettingsLocators.CANCEL_BUTTON)
                continue
            if self.is_displayed(SettingsMenuLocators.BACK_BUTTON, timeout=1):
                previous_source = self.page_source()
                self._click_hittable_navigation(SettingsMenuLocators.BACK_BUTTON)
                self.wait_until(
                    lambda _, source=previous_source: self.page_source() != source,
                    timeout=10,
                )
                continue
            break

        account_page = AccountSettingsPage(self.driver)
        account_page.wait_until_logged_in(timeout)
        account_page.open_settings()
        return self.wait_until_loaded(timeout)

    def _open_module(self, locator: tuple[str, str]) -> None:
        """点击指定设置模块并等待设置菜单入口消失。"""

        self.ensure_loaded()
        control = self.find_visible(locator)
        labels = [
            element
            for element in control.find_elements(AppiumBy.CLASS_NAME, "XCUIElementTypeStaticText")
            if element.is_displayed()
        ]
        # 当前大卡片中心是空白区域，点击唯一可见文案才触发实际导航。
        target = labels[0] if len(labels) == 1 else control
        gate = (AppiumBy.ACCESSIBILITY_ID, "设备未连接，请先连接设备！")
        original_idle = self.driver.get_settings().get("waitForIdleTimeout", 10)

        def departed(_: object) -> bool:
            """在首次看到短暂前置提示时立即保留结果，避免第二次查询时提示已消失。"""
            if self.is_displayed(gate, timeout=0.2):
                raise DeviceConnectionRequired("App要求先连接设备；实体硬件不在本轮测试范围")
            return not self.is_displayed(locator, timeout=0.2)

        try:
            # 点击后的系统空闲等待可能跨过短暂Toast；仍由实际页面条件判断导航成功。
            self.driver.update_settings({"waitForIdleTimeout": 0})
            self.tap_coordinates(*self.visible_tap_point(target))
            self.wait_until(departed, timeout=30)
        finally:
            self.driver.update_settings({"waitForIdleTimeout": original_idle})

    @allure.step("打开电脑同屏")
    def open_screen_mirroring(self) -> None:
        """从设置菜单进入电脑同屏模块。"""

        self._open_module(SettingsMenuLocators.SCREEN_MIRRORING_BUTTON)

    @allure.step("打开应用管理")
    def open_app_management(self) -> None:
        """从设置菜单进入应用管理模块。"""

        self._open_module(SettingsMenuLocators.APP_MANAGEMENT_BUTTON)

    @allure.step("打开个人档案")
    def open_personal_profile(self) -> None:
        """从设置菜单进入个人档案模块。"""

        self._open_module(SettingsMenuLocators.PERSONAL_PROFILE_BUTTON)

    @allure.step("打开设备设置")
    def open_device_settings(self) -> None:
        """从设置菜单进入设备设置模块。"""

        self._open_module(SettingsMenuLocators.DEVICE_SETTINGS_BUTTON)

    @allure.step("打开系统设置")
    def open_system_settings(self) -> None:
        """从设置菜单进入系统设置模块。"""

        self._open_module(SettingsMenuLocators.SYSTEM_SETTINGS_BUTTON)

    @allure.step("打开产品使用引导")
    def open_product_guide(self) -> OnboardingPage:
        """通过正式设置入口打开五页引导，始终从介绍首屏开始。"""

        self._open_module(SettingsMenuLocators.PRODUCT_GUIDE_BUTTON)
        return OnboardingPage(self.driver).wait_until_loaded(0)

    @allure.step("返回设置菜单")
    def return_from_module(self) -> SettingsMenuPage:
        """从当前设置子模块返回六模块设置菜单。"""

        self.tap(SettingsMenuLocators.BACK_BUTTON)
        return self.wait_until_loaded()
