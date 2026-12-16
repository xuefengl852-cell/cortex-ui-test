from __future__ import annotations

from contextlib import suppress
from io import BytesIO

import allure
from PIL import Image
from selenium.common.exceptions import TimeoutException

from mobile_ui.components import SystemAlert
from mobile_ui.core.reporting import private_step
from mobile_ui.data.auth_state import authenticated_page_kind
from mobile_ui.locators.loona import AccountSettingsLocators, LoonaHomeLocators
from mobile_ui.pages.base_page import BasePage


class AccountSettingsPage(BasePage):
    """国际版登录后设置、账号设置和注销账号流程页面对象。"""

    def is_login_permissions_visible(self) -> bool:
        """判断登录后新增的权限确认引导页是否完整显示（标题与完成按钮同时可见）。"""

        return self.is_displayed(
            LoonaHomeLocators.LOGIN_PERMISSIONS_TITLE, timeout=0.5
        ) and self.is_displayed(LoonaHomeLocators.LOGIN_PERMISSIONS_COMPLETE_BUTTON, timeout=0.5)

    @allure.step("完成登录后的权限确认引导页")
    def dismiss_login_permissions_if_present(self) -> bool:
        """若当前停留在“登录成功！”权限确认页，点击“完成”进入正式主页。"""

        if not self.is_login_permissions_visible():
            return False
        self.tap(LoonaHomeLocators.LOGIN_PERMISSIONS_COMPLETE_BUTTON)
        with suppress(TimeoutException):
            self.wait_until_gone(LoonaHomeLocators.LOGIN_PERMISSIONS_TITLE, timeout=10)
        return True

    def _has_settings_entry_landmark(self) -> bool:
        """判断互动主页设置入口、旧设置入口或已打开的正式设置菜单是否可见。"""

        return any(
            self.is_displayed(locator, timeout=0.5)
            for locator in (
                LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON,
                AccountSettingsLocators.OPEN_SETTINGS_BUTTON,
                AccountSettingsLocators.LOGOUT_BUTTON,
            )
        )

    def wait_until_logged_in(self, timeout: float = 45) -> AccountSettingsPage:
        """等待注册或登录后的设置入口出现；遇登录成功权限确认页时自动点击完成。"""

        def ready(_: object) -> bool:
            if self.dismiss_login_permissions_if_present():
                return self._has_settings_entry_landmark()
            return self._has_settings_entry_landmark()

        self.wait_until(ready, timeout)
        return self

    def is_logged_in(self) -> bool:
        """兼容新版互动主页设置入口、旧设置入口、正式设置菜单及登录成功权限确认页。"""

        return self._has_settings_entry_landmark() or self.is_login_permissions_visible()

    def is_account_settings_loaded(self) -> bool:
        """通过账号设置标题判断当前是否位于账号设置页。"""

        return self.is_displayed(AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE, timeout=1)

    def ensure_account_settings_loaded(self, timeout: float = 45) -> AccountSettingsPage:
        """页面因系统相机返回而重载时，自动重新进入账号设置页。"""

        if self.is_account_settings_loaded():
            return self
        self.wait_until_logged_in(timeout)
        self.open_settings()
        self.open_account_settings()
        return self

    def are_account_details_visible(self) -> bool:
        """判断头像、用户名、用户ID、设备ID、通知和注销入口是否全部存在。"""

        return all(
            (
                self.is_displayed(AccountSettingsLocators.AVATAR_CAMERA_BUTTON),
                self.is_displayed(AccountSettingsLocators.USERNAME_LABEL),
                self.is_displayed(AccountSettingsLocators.USER_ID_LABEL),
                self.is_displayed(AccountSettingsLocators.DEVICE_ID_LABEL),
                self.is_displayed(AccountSettingsLocators.NOTIFICATION_SWITCH),
                self.is_displayed(AccountSettingsLocators.DEACTIVATE_ACCOUNT_BUTTON),
            )
        )

    def notification_enabled(self) -> bool:
        """读取唯一可见通知开关的确定状态，不把缺失或未知值当成关闭。"""

        self.find_visible(AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE)
        switches = [
            element
            for element in self.find_all(AccountSettingsLocators.NOTIFICATION_SWITCH)
            if element.is_displayed()
        ]
        if len(switches) != 1:
            raise AssertionError("账号详情中没有唯一可见通知开关")
        value = str(switches[0].get_attribute("value"))
        if value not in {"0", "1"}:
            raise AssertionError("通知开关未提供可核验的开关状态")
        return value == "1"

    @allure.step("点击打开通知并校验关闭系统通知指引")
    def open_notification_disable_guidance(self) -> None:
        """在已授权状态点击开关，核验提示明确指向手机系统设置。"""

        self.tap(AccountSettingsLocators.NOTIFICATION_SWITCH)
        self.find_visible(AccountSettingsLocators.NOTIFICATION_DISABLE_MESSAGE)

    @allure.step("关闭系统通知指引")
    def dismiss_notification_disable_guidance(self) -> None:
        """只关闭已识别的指引弹窗，保留 iOS 系统通知权限。"""

        locator = AccountSettingsLocators.NOTIFICATION_DISABLE_ALERT
        if self.is_displayed(locator, timeout=2):
            SystemAlert(self.driver).tap_button("知道了")
            self.wait_until_gone(locator, timeout=8)

    def reopen_account_settings(self) -> None:
        """实际退出账号详情到设置菜单并重新进入，避免复用当前页控件作为持久化证据。"""

        self.find_visible(AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE)
        self.tap(AccountSettingsLocators.BACK_BUTTON)
        self.find_visible(AccountSettingsLocators.LOGOUT_BUTTON)
        self.open_account_settings()

    @private_step("读取当前 Loona 用户身份用于闭环核验，不记录具体 ID")
    def user_id(self) -> str:
        """读取账号详情的数字用户ID，拒绝把相邻字段标题或缺失值当成身份。"""

        self.find_visible(AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE)
        elements = self.find_all(AccountSettingsLocators.USER_ID_VALUE)
        if len(elements) != 1:
            raise AssertionError("账号详情用户身份字段缺失或重复")
        value = str(elements[0].get_attribute("label") or elements[0].text or "").strip()
        if not value.isascii() or not value.isdigit() or not 8 <= len(value) <= 32:
            raise AssertionError("账号详情用户身份格式不符合预期")
        return value

    @allure.step("打开登录后设置页")
    def open_settings(self) -> None:
        """点击右上角设置入口并等待账号卡片显示。"""

        capabilities = self.driver.capabilities
        target = capabilities.get("appium:bundleId") or capabilities.get("bundleId")
        if isinstance(target, str) and self.active_bundle_id() != target:
            raise RuntimeError("Loona 不在前台，停止打开账号设置")
        if self.is_displayed(AccountSettingsLocators.LOGOUT_BUTTON, timeout=1):
            return
        interactive = LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON
        if self.is_displayed(interactive, timeout=0.5):
            locator = interactive
        else:
            locator = AccountSettingsLocators.OPEN_SETTINGS_BUTTON

        def tap_ready_entry() -> None:
            """等待唯一入口可原生命中，点击前再次确认前台仍为Loona。"""

            entry = self.find_hittable(locator)
            if isinstance(target, str) and self.active_bundle_id() != target:
                raise RuntimeError("等待设置入口期间Loona离开前台，未继续点击")
            entry.click()

        tap_ready_entry()
        if not self.is_displayed(
            AccountSettingsLocators.LOGOUT_BUTTON, timeout=6
        ) and self.is_displayed(locator, timeout=0.5):
            tap_ready_entry()
        try:
            self.find_visible(AccountSettingsLocators.LOGOUT_BUTTON)
            self.find_visible(AccountSettingsLocators.PERSONAL_PROFILE_BUTTON)
        except TimeoutException:
            with suppress(Exception):
                state = authenticated_page_kind(self.driver.page_source) or "unknown"
                allure.attach(state, name="设置入口超时后的页面类型")
            raise

    @allure.step("打开个人档案页")
    def open_personal_profile(self) -> None:
        """点击设置页个人档案入口并等待个人档案标题出现。"""

        self.open_settings()
        self.tap(AccountSettingsLocators.PERSONAL_PROFILE_BUTTON)

    @allure.step("打开账号设置页")
    def open_account_settings(self) -> None:
        """点击用户名与头像账号卡片并等待账号设置页加载。"""

        if not self.is_displayed(AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE, timeout=1):
            if not self.tap_if_present(
                AccountSettingsLocators.ACCOUNT_PROFILE_HEADER,
                timeout=2,
            ):
                self.tap(AccountSettingsLocators.ACCOUNT_CARD)
        self.find_visible(AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE)
        self.find_visible(AccountSettingsLocators.AVATAR_CAMERA_BUTTON)
        self.find_visible(AccountSettingsLocators.DEACTIVATE_ACCOUNT_BUTTON)

    @allure.step("打开账号头像来源菜单")
    def open_avatar_menu(self) -> None:
        """点击账号设置页头像上的相机按钮，打开头像来源菜单。"""

        self.ensure_account_settings_loaded()
        self.tap(AccountSettingsLocators.AVATAR_CAMERA_BUTTON)

    @allure.step("点击账号头像编辑入口")
    def tap_avatar(self) -> None:
        """兼容旧用法：点击账号头像上的相机按钮。"""

        self.open_avatar_menu()

    def avatar_image(self) -> bytes:
        """以内嵌相机按钮为锚点，返回头像内部的小块 RGB 像素。"""

        camera = self.find_visible(AccountSettingsLocators.AVATAR_CAMERA_BUTTON).rect
        width, height = self.get_window_size()
        sample = camera["width"] / 3
        # 相机按钮叠在头像右下部，向左上取样以避开按钮和头像圆角。
        with Image.open(BytesIO(self.screenshot())) as screenshot:
            sx, sy = screenshot.width / width, screenshot.height / height
            bounds = (
                round((camera["x"] - 2 * sample) * sx),
                round((camera["y"] - 2 * sample) * sy),
                round((camera["x"] - sample) * sx),
                round((camera["y"] - sample) * sy),
            )
            if not (
                0 <= bounds[0] < bounds[2] <= screenshot.width
                and 0 <= bounds[1] < bounds[3] <= screenshot.height
            ):
                raise AssertionError("头像取样区域超出当前屏幕")
            return screenshot.crop(bounds).convert("RGB").tobytes()

    @allure.step("打开注销账号确认页")
    def open_deactivation(self) -> None:
        """点击注销账号并等待不可撤销操作确认按钮显示。"""

        self.tap(AccountSettingsLocators.DEACTIVATE_ACCOUNT_BUTTON)
        self.find_visible(AccountSettingsLocators.CANCEL_DEACTIVATION_BUTTON)
        self.find_visible(AccountSettingsLocators.CONFIRM_DEACTIVATION_BUTTON)

    def is_deactivation_loaded(self) -> bool:
        """判断新版注销确认页的标题、取消及确认注销按钮是否完整显示。"""

        return all(
            self.is_displayed(locator)
            for locator in (
                AccountSettingsLocators.DEACTIVATION_TITLE,
                AccountSettingsLocators.CANCEL_DEACTIVATION_BUTTON,
                AccountSettingsLocators.CONFIRM_DEACTIVATION_BUTTON,
            )
        )

    @allure.step("取消注销当前 Loona 账号")
    def cancel_deactivation(self) -> None:
        """从新版注销确认页选择取消，并确认账号设置页仍可使用。"""

        self.tap_visible_area(AccountSettingsLocators.CANCEL_DEACTIVATION_BUTTON)
        self.find_visible(AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE)

    @allure.step("确认注销当前测试账号")
    def confirm_deactivation(self) -> None:
        """确认永久删除当前 Loona 测试账号并等待欢迎页返回。"""

        self.tap_visible_area(AccountSettingsLocators.CONFIRM_DEACTIVATION_BUTTON)
        self.find_visible(AccountSettingsLocators.WELCOME_TITLE, timeout=45)

    @allure.step("删除当前 Loona 测试账号")
    def delete_current_account(self) -> None:
        """依次进入设置、账号设置和注销确认页并永久删除测试账号。"""

        self.wait_until_logged_in()
        self.open_settings()
        self.open_account_settings()
        self.open_deactivation()
        self.confirm_deactivation()

    def is_account_deleted(self) -> bool:
        """通过重新显示欢迎页判断当前测试账号已注销并退出。"""

        return self.is_displayed(AccountSettingsLocators.WELCOME_TITLE)

    @allure.step("退出当前 Loona 登录状态")
    def logout_current_user(self) -> None:
        """只执行退出登录，不触碰永久注销账号入口。"""

        self.open_settings()
        self.tap(AccountSettingsLocators.LOGOUT_BUTTON)
        SystemAlert(self.driver).tap_first_available(
            ("退出登录", "确认退出", "确定", "Log Out", "Sign Out")
        )
        self.find_visible(AccountSettingsLocators.WELCOME_TITLE, timeout=30)
