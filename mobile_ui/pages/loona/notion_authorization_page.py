from __future__ import annotations

from selenium.common.exceptions import TimeoutException

from mobile_ui.core.reporting import private_step
from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.data.oauth_catalog import provider_host_allowed
from mobile_ui.locators.loona.google_authorization_locators import (
    GoogleAuthorizationLocators as Google,
)
from mobile_ui.locators.loona.notion_authorization_locators import (
    NotionAuthorizationLocators as L,
)
from mobile_ui.pages.base_page import BasePage
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage
from mobile_ui.pages.loona.google_authorization_page import GoogleAuthorizationPage


class NotionAuthorizationPage(BasePage):
    """从 Notion 官方入口使用专用 Google 测试身份登录，工作区授权另行核验。"""

    DOMAINS = ("notion.so", "notion.com")

    @private_step("从 Notion 官方入口使用已配置的 Google 测试身份")
    def login_once(self, account: AgentAccount) -> str:
        """只提交明确配置的 SSO 身份，未知工作区或页面权限不自动批准。"""

        if account.service != "Notion" or account.account_type != "google":
            raise ValueError("Notion 需要显式配置 account_type 为 google")
        browser = AuthorizationBrowserPage(self.driver)
        with browser.native_surface(self.DOMAINS):

            def notion_stage(_: object) -> str | None:
                """等待初始页面正文或权限页，地址栏出现时仍继续等待。"""
                if not provider_host_allowed(browser.current_host(), self.DOMAINS):
                    return None
                if self.is_displayed(L.CLIENT_TITLE, timeout=0.2):
                    return "consent"
                if self.is_displayed(L.GOOGLE, timeout=0.2):
                    return "login"
                return None

            try:
                current = self.wait_until(notion_stage, timeout=60)
            except TimeoutException:
                return "unhandled_provider_stage" if browser.is_open() else "callback"
            if current == "login":
                browser.assert_foreground(springboard_timeout=10)
                browser.wait_until_provider_host(self.DOMAINS, timeout=5)
                self.find_hittable(L.GOOGLE).click()

                def transitioned(_: object) -> str | None:
                    """等待真实 Google 控件或 Notion 权限页，过滤仅地址栏变化的跳转。"""
                    if not browser.is_open():
                        return "callback"
                    host = browser.current_host()
                    if provider_host_allowed(host, ("google.com",)) and any(
                        self.is_present(locator, timeout=0)
                        for locator in (
                            Google.ACCOUNT_PICKER,
                            Google.EMAIL_FIELD,
                            Google.PASSWORD_FIELD,
                            Google.IDENTITY_REJECTED,
                            Google.VERIFICATION_ERROR,
                            Google.CAPTCHA,
                            Google.HUMAN_VERIFICATION,
                        )
                    ):
                        return "google"
                    if provider_host_allowed(host, self.DOMAINS) and self.is_displayed(
                        L.CLIENT_TITLE, timeout=0.2
                    ):
                        return "consent"
                    return None

                try:
                    next_stage = self.wait_until(transitioned, timeout=60)
                except TimeoutException:
                    if provider_host_allowed(
                        browser.current_host(), self.DOMAINS
                    ) and self.is_displayed(L.LOGIN_TITLE, timeout=1):
                        return "google_sign_in_not_reached"
                    raise
                if next_stage == "callback":
                    return "callback"
                if next_stage == "google":
                    result = GoogleAuthorizationPage(self.driver).sign_in(
                        account.username, account.password, return_domains=self.DOMAINS
                    )
                    if result != "returned":
                        return result
            if not browser.is_open():
                return "callback"
            browser.wait_until_provider_host(self.DOMAINS)
            if not self.is_displayed(L.CLIENT_TITLE, timeout=30):
                if self.is_displayed(L.LOGIN_TITLE, timeout=1):
                    return "google_sign_in_not_reached"
                return "unhandled_provider_stage"
            if account.page_scope == "all" and self.is_displayed(L.SELECT_PAGES, timeout=1):
                self._open_page_picker(browser)
                if self.approve_workspace_selection(account):
                    return "callback"
            return "workspace_selection_required"

    @private_step("打开 Notion 页面选择器")
    def _open_page_picker(self, browser: AuthorizationBrowserPage) -> None:
        """再次核对客户端和官方域名后打开选择器，保留现有授权。"""
        browser.assert_foreground()
        browser.wait_until_provider_host(self.DOMAINS, timeout=5)
        self.find_visible(L.CLIENT_TITLE)
        self.find_hittable(L.SELECT_PAGES).click()

    @private_step("提交已批准的 Notion 测试工作区页面选择")
    def approve_workspace_selection(self, account: AgentAccount) -> bool:
        """只提交明确授权的工作区当前勾选项，保持页面选择原值。"""

        if account.service != "Notion" or account.page_scope != "all" or not account.workspace:
            return False
        browser = AuthorizationBrowserPage(self.driver)
        with browser.native_surface(self.DOMAINS):
            if not self.is_displayed(L.PICKER_TITLE, timeout=12) or not self.is_displayed(
                L.workspace(account.workspace), timeout=3
            ):
                return False
            allow = self.find_hittable(L.ALLOW_ACCESS)
            browser.assert_foreground(springboard_timeout=10)
            browser.wait_until_provider_host(self.DOMAINS, timeout=4)
            self.find_visible(L.PICKER_TITLE, timeout=4)
            self.find_visible(L.workspace(account.workspace), timeout=4)
            allow.click()
            return True
