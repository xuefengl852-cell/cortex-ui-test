from __future__ import annotations

from time import sleep

import allure
from appium.webdriver.webdriver import WebDriver

from mobile_ui.components import SystemAlert
from mobile_ui.locators.loona import AccountSettingsLocators, AuthCommonLocators, LoonaHomeLocators
from mobile_ui.locators.loona.auth_locators import EmailLoginLocators
from mobile_ui.pages.base_page import BasePage
from mobile_ui.pages.loona.account_settings_page import AccountSettingsPage
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage


class LoonaHomePage(BasePage):
    """Loona 启动后首个原生页面的页面对象。"""

    def __init__(self, driver: WebDriver, bundle_id: str) -> None:
        """初始化首页对象并保存当前版本对应的 Bundle ID。"""

        super().__init__(driver)
        self.bundle_id = bundle_id

    @allure.step("等待 Loona 首页加载完成")
    def wait_until_loaded(self) -> LoonaHomePage:
        """等待 Loona 首页满足加载完成条件并返回当前页面对象。"""

        self.wait_until(lambda _: self.is_loaded())
        return self

    def is_loaded(self) -> bool:
        """检查原生上下文、前台应用、根元素和页面结构是否均正常。"""

        return (
            self.is_native_context()
            and self.active_bundle_id() == self.bundle_id
            and self.is_displayed(LoonaHomeLocators.APPLICATION_ROOT)
            and self.has_page_source()
        )

    def is_welcome_screen_visible(self) -> bool:
        """判断 Loona 欢迎页标题是否可见。"""

        return self.is_displayed(LoonaHomeLocators.WELCOME_TITLE)

    def are_auth_entries_visible(self) -> bool:
        """判断 Apple、Google 和电子邮箱三个正式认证入口是否全部可见。"""

        return all(
            (
                self.is_displayed(LoonaHomeLocators.APPLE_LOGIN_BUTTON),
                self.is_displayed(LoonaHomeLocators.GOOGLE_LOGIN_BUTTON),
                self.is_displayed(LoonaHomeLocators.EMAIL_LOGIN_BUTTON),
            )
        )

    def wait_until_welcome_loaded(self) -> LoonaHomePage:
        """等待欢迎标题和三个正式认证入口全部加载完成。"""

        self.wait_until(
            lambda _: self.is_welcome_screen_visible() and self.are_auth_entries_visible()
        )
        return self

    @allure.step("返回 Loona 欢迎页")
    def return_to_welcome(self, max_back_steps: int = 6) -> LoonaHomePage:
        """关闭授权弹层、退出登录并从认证子页返回未登录欢迎页。"""

        browser = AuthorizationBrowserPage(self.driver)
        alert = SystemAlert(self.driver)
        if getattr(self, "_apple_sign_in_pending", False):
            self.cancel_apple_login()
        for _ in range(max_back_steps):
            labels = alert.button_labels()
            cancel = next((label for label in ("取消", "Cancel") if label in labels), None)
            if cancel and ("继续" in labels or "Continue" in labels):
                alert.tap_button(cancel)
                continue
            if browser.is_open():
                browser.close()
                continue
            if self.is_welcome_screen_visible():
                return self.wait_until_welcome_loaded()
            if AccountSettingsPage(self.driver).dismiss_login_permissions_if_present():
                continue
            if self.is_displayed(LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON, timeout=0.5):
                self.tap(LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON)
                self.find_visible(AccountSettingsLocators.LOGOUT_BUTTON, timeout=30)
                continue
            if self.is_displayed(AccountSettingsLocators.OPEN_SETTINGS_BUTTON, timeout=0.5):
                AccountSettingsPage(self.driver).open_settings()
                continue
            if self.is_displayed(AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE, timeout=1):
                self.tap(AccountSettingsLocators.BACK_BUTTON)
                continue
            if self.is_displayed(AccountSettingsLocators.LOGOUT_BUTTON, timeout=1):
                AccountSettingsPage(self.driver).logout_current_user()
                continue
            if self.is_displayed(AuthCommonLocators.BACK_BUTTON, timeout=1):
                self.tap(AuthCommonLocators.BACK_BUTTON)
                continue
            self.terminate_app(self.bundle_id)
            self.activate_app(self.bundle_id)
        return self.wait_until_welcome_loaded()

    @allure.step("点击 Apple 登录")
    def tap_apple_login(self) -> None:
        """点击“通过 Apple 登录”按钮。"""

        self._apple_sign_in_pending = True
        self.tap(LoonaHomeLocators.APPLE_LOGIN_BUTTON)

    def apple_login_pending(self) -> bool:
        """返回当前对象是否发起过尚未确认完成的 Apple 系统验证。"""

        return bool(getattr(self, "_apple_sign_in_pending", False))

    def mark_apple_login_completed(self) -> None:
        """仅在真实登录态出现后清除等待标记，避免退出时误点系统关闭坐标。"""

        if not AccountSettingsPage(self.driver).is_logged_in():
            raise AssertionError("未检测到有效 Loona 登录态，不能确认 Apple 认证完成")
        self._apple_sign_in_pending = False

    @allure.step("取消 Apple 系统登录弹层")
    def cancel_apple_login(self) -> None:
        """等待系统弹层出现后点击关闭位置，避免底层欢迎页造成误判。"""

        if not getattr(self, "_apple_sign_in_pending", False):
            return
        # 当前 iOS 系统弹层未出现在被测 App 的 WDA 元素树中，只能点击按窗口比例计算的关闭位置。
        sleep(2)
        width, height = self.get_window_size()
        self.tap_coordinates(round(width * 0.89), round(height * 0.655))
        self._apple_sign_in_pending = False

    @allure.step("点击 Google 登录")
    def tap_google_login(self) -> None:
        """点击“使用 Google 账户登录”按钮。"""

        self.tap_visible_area(LoonaHomeLocators.GOOGLE_LOGIN_BUTTON)

    @allure.step("点击电子邮箱登录")
    def tap_email_login(self) -> None:
        """打开邮箱登录页，首次点击后仍在欢迎页时只补一次导航点击。"""

        locator = LoonaHomeLocators.EMAIL_LOGIN_BUTTON
        self.tap_visible_area(locator)
        if self.is_displayed(EmailLoginLocators.TITLE, timeout=3):
            return
        if self.active_bundle_id() == self.bundle_id and self.is_welcome_screen_visible():
            self.find_hittable(locator).click()

    @allure.step("截取 Loona 首页")
    def capture_screen(self) -> bytes:
        """截取当前 Loona 首页并返回 PNG 字节。"""

        return self.screenshot()
