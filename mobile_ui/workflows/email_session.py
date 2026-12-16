from __future__ import annotations

from appium.webdriver.webdriver import WebDriver
from selenium.common.exceptions import TimeoutException

from mobile_ui.core.auth_banner import AuthRequestFailed, request_failure_visible
from mobile_ui.core.reporting import private_step
from mobile_ui.data.auth_state import (
    auth_account_unregistered,
    authenticated_page_kind,
    classify_login_rejection,
    has_visible_validation,
)
from mobile_ui.pages.loona import AccountSettingsPage, EmailLoginPage, LoonaHomePage
from mobile_ui.pages.loona.auth_base_page import UnregisteredEmailAccount


class EmailSessionWorkflow:
    """验证邮箱真实登录、同一用户身份、重启保持及退出，不把页面消失当成登录成功。"""

    def __init__(self, driver: WebDriver, bundle_id: str) -> None:
        """复用当前驱动，不修改账号密码或其他提供商授权。"""

        self.driver, self.bundle_id = driver, bundle_id
        self.home = LoonaHomePage(driver, bundle_id)
        self.login = EmailLoginPage(driver)
        self.account = AccountSettingsPage(driver)

    @private_step("读取邮箱登录后的Loona身份，不记录具体ID")
    def identity(self) -> str:
        """从真实登录态打开详情并读取唯一用户ID，不能借用欢迎页或旧网页。"""

        if not self.account.is_account_settings_loaded():
            self.account.wait_until_logged_in(timeout=60)
            if not self.account.is_account_settings_loaded():
                self.account.open_settings()
                self.account.open_account_settings()
        return self.account.user_id()

    def _authenticated_page_kind(self, source: str) -> str | None:
        """只认可 Loona 前台的登录后控件，避免误读 iOS 主屏幕上的设置图标。"""

        page_kind = authenticated_page_kind(source)
        if page_kind and self.home.active_bundle_id() != self.bundle_id:
            raise RuntimeError("Loona 不在前台，停止核验邮箱登录身份")
        return page_kind

    @private_step("从未登录状态使用指定邮箱和密码验证身份")
    def sign_in(self, email: str, password: str) -> str:
        """先安全退出，再实际提交本次凭据并读取身份，不复用未确认来源的旧登录态。"""

        self.home.return_to_welcome(max_back_steps=10)
        self.home.tap_email_login()
        self.login.wait_until_loaded().login(email, password)

        def outcome(_: object) -> str | None:
            """明确未注册即停止，不把未知页、锁定或错密认成已认证。"""

            source = self.driver.page_source
            # 提交前已经确认邮箱登录页，错误提示出现时页标题可能暂时不可见。
            if has_visible_validation(source, "该邮箱尚未注册"):
                raise UnregisteredEmailAccount("当前环境提示测试邮箱尚未注册，未自动重建账号")
            if classify_login_rejection(source, "") == "locked" or has_visible_validation(
                source, "该账号已锁定，请稍后重试"
            ):
                raise AuthRequestFailed("当前测试邮箱账号已锁定，请等待锁定窗口结束后重试")
            page_kind = self._authenticated_page_kind(source)
            if not page_kind and request_failure_visible(self.driver):
                raise AuthRequestFailed("App登录显示请求失败，请重试；用户身份未验证")
            return page_kind

        self.login.wait_until(outcome, timeout=60)
        return self.identity()

    def login_outcome(self, credential_message: str, expected_id: str) -> str | None:
        """只读识别拒绝或登录；详情页仍须核验已知身份，未知页面不能猜成锁定成功。"""

        source = self.driver.page_source
        if auth_account_unregistered(source):
            raise UnregisteredEmailAccount("测试邮箱未注册，不能作为密码锁定或恢复成功的证据")
        if classify_login_rejection(source, credential_message):
            return "denied"
        page_kind = self._authenticated_page_kind(source)
        if page_kind == "account_details":
            if self.account.user_id() != expected_id:
                raise AssertionError("本次登录结果的账号身份与临时账号不一致")
        return "authenticated" if page_kind else None

    @private_step("实际重启App并核验同一邮箱用户身份")
    def assert_relaunch_preserves(self, expected_id: str) -> None:
        """终止和重新启动Loona后重新读取用户ID，防止仅检查登录入口造成假通过。"""

        self.driver.terminate_app(self.bundle_id)
        self.driver.activate_app(self.bundle_id)
        try:
            actual = self.identity()
        except TimeoutException:
            if (
                self.home.active_bundle_id() == self.bundle_id
                and self.home.is_welcome_screen_visible()
            ):
                raise AssertionError("App重启后的登录态核验回到欢迎页，未保持可用登录态") from None
            raise
        if actual != expected_id:
            raise AssertionError("重启后邮箱用户身份不一致")

    @private_step("邮箱登录、重启、退出再登录及最终退出闭环")
    def run_round_trip(self, email: str, password: str) -> None:
        """以第一次实际凭据登录形成身份基线，后续重启和重新登录均必须是同一用户。"""

        try:
            expected = self.sign_in(email, password)
            self.assert_relaunch_preserves(expected)
            if self.sign_in(email, password) != expected:
                raise AssertionError("退出后重新邮箱登录的用户身份不一致")
        finally:
            self.home.return_to_welcome(max_back_steps=10)
