from __future__ import annotations

import allure
from selenium.common.exceptions import TimeoutException

from mobile_ui.components import SystemAlert
from mobile_ui.core.reporting import private_step
from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.data.connection_state import connection_states
from mobile_ui.data.oauth_catalog import OAUTH_SERVICE_BY_NAME
from mobile_ui.pages.loona.app_management_page import AppManagementPage
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage
from mobile_ui.pages.loona.clickup_authorization_page import ClickUpAuthorizationPage
from mobile_ui.pages.loona.google_authorization_page import GoogleAuthorizationPage
from mobile_ui.pages.loona.microsoft_authorization_page import MicrosoftAuthorizationPage
from mobile_ui.pages.loona.notion_authorization_page import NotionAuthorizationPage
from mobile_ui.pages.loona.other_mail_authorization_page import OtherMailAuthorizationPage
from mobile_ui.pages.loona.slack_authorization_page import SlackAuthorizationPage
from mobile_ui.pages.loona.zoom_authorization_page import ZoomAuthorizationPage


class AuthorizationBlocked(RuntimeError):
    """只携带固定阻塞类型，不包含提供商页面、身份或凭据。"""


class AppConnectionWorkflow:
    """组合连接页与服务商页面，授权成功必须核验 Loona 卡片和预期身份。"""

    def __init__(self, app: AppManagementPage) -> None:
        """共享已有驱动，不重置设备、浏览器或提供商授权。"""

        self.app = app
        self.browser = AuthorizationBrowserPage(app.driver)

    def _completed_callback(self, service: str) -> bool:
        """只接受真实Loona前台、浏览器已关闭及完整已绑定卡片，身份仍由后续面板校验。"""
        target = self.app.driver.capabilities.get(
            "appium:bundleId"
        ) or self.app.driver.capabilities.get("bundleId")
        if not target or self.browser.is_open() or self.app.active_bundle_id() != target:
            return False
        states = connection_states(self.app.driver.page_source)
        return bool(states and states.get(service, "").startswith("已连接/"))

    @private_step("从正式应用入口授权本地专用测试身份")
    def connect(self, account: AgentAccount) -> None:
        """只连接指定服务；人工验证、账号拒绝或未知审批均停止，不当作成功。"""

        if account.service not in {
            "Gmail",
            "Google Calendar",
            "Google Drive",
            "Google Contacts",
            "其他邮箱",
            "Notion",
            "Microsoft Teams",
            "Microsoft To Do",
            "ClickUp",
            "Zoom",
            "Outlook Mail",
            "Outlook Calendar",
            "Outlook People",
            "Slack",
        }:
            raise ValueError("该服务尚未完成当前登录表单走查")
        if account.service == "Slack" and not account.expected_account_label:
            raise ValueError("Slack需要配置用户已确认的expected_account_label")
        if not self.app.is_disconnected(account.service):
            raise AssertionError("本轮连接前服务并非未连接，停止修改已有绑定")
        self.app.open_connection(account.service)
        alert = SystemAlert(self.app.driver)

        def entry(_: object) -> str | None:
            """兼容复用已验证网页会话的快速回调，不误等已经关闭的浏览器。"""

            states = connection_states(self.app.driver.page_source)
            if states and states.get(account.service, "").startswith("已连接/"):
                return "callback"
            if self.browser.is_open():
                return "browser"
            if any(label in alert.button_labels() for label in ("继续", "Continue")):
                alert.tap_first_available(("继续", "Continue"))
            return None

        stage = self.app.wait_until(entry, timeout=60)
        if stage == "browser":
            domains = (
                OtherMailAuthorizationPage.DOMAINS
                if account.service == "其他邮箱"
                else OAUTH_SERVICE_BY_NAME[account.service].domains
            )
            self.browser.wait_until_provider_host(domains)
            page_class = {
                "Gmail": GoogleAuthorizationPage,
                "Google Calendar": GoogleAuthorizationPage,
                "Google Drive": GoogleAuthorizationPage,
                "Google Contacts": GoogleAuthorizationPage,
                "其他邮箱": OtherMailAuthorizationPage,
                "Notion": NotionAuthorizationPage,
                "ClickUp": ClickUpAuthorizationPage,
                "Zoom": ZoomAuthorizationPage,
                "Slack": SlackAuthorizationPage,
                "Microsoft Teams": MicrosoftAuthorizationPage,
                "Microsoft To Do": MicrosoftAuthorizationPage,
                "Outlook Mail": MicrosoftAuthorizationPage,
                "Outlook Calendar": MicrosoftAuthorizationPage,
                "Outlook People": MicrosoftAuthorizationPage,
            }[account.service]
            page = page_class(self.app.driver)
            try:
                stage = page.login_once(account)
            except (AssertionError, TimeoutException) as original:
                # 页面识别过程中若已发生异步回调，重新核对业务终态；不重复提交任何凭据。
                try:
                    self.app.wait_until(
                        lambda _: self._completed_callback(account.service), timeout=8
                    )
                except TimeoutException:
                    raise original from None
                print(f"AUTHORIZATION_LATE_CALLBACK_ACCEPTED {account.service}", flush=True)
                stage = "callback"
            if stage != "callback":
                allowed = {
                    "human_verification",
                    "credentials_rejected",
                    "admin_approval",
                    "email_confirmation",
                    "email_reader_unavailable",
                    "email_confirmation_timeout",
                    "verification_unavailable",
                    "identity_verification_rejected",
                    "google_sign_in_not_reached",
                    "workspace_selection_required",
                }
                safe_stage = (
                    stage
                    if stage
                    in allowed
                    | {
                        "unknown",
                        "login",
                        "workspace",
                        "consent",
                        "browser_closed",
                        "password_manager",
                        "cookie_notice",
                        "password_autofill",
                    }
                    else "unhandled"
                )
                print(f"AUTHORIZATION_BLOCKED_STAGE {account.service} {safe_stage}", flush=True)
                allure.attach(safe_stage, "提供商返回阶段", allure.attachment_type.TEXT)
                raise AuthorizationBlocked(
                    stage if stage in allowed else "unhandled_provider_stage"
                )
        self.app.wait_until_connected(account.service)
        self.app.open_account_panel(account.service)
        try:
            self.app.assert_account_identity(
                account.service,
                account.username,
                expected_account_label=account.expected_account_label,
            )
        finally:
            self.app.close_account_panel(account.service)
