from __future__ import annotations

from dataclasses import dataclass, field

from mobile_ui.config.settings import TestSettings
from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.integrations.binding_http import BindingProtocolError
from mobile_ui.integrations.deskmate_binding_api import DeskMateBindingApi
from mobile_ui.pages.loona.app_management_page import AppManagementPage
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage
from mobile_ui.pages.loona.settings_menu_page import SettingsMenuPage
from mobile_ui.workflows.test_binding_lease import TestBindingLease


@dataclass(repr=False)
class UnattendedBindingCase:
    """测试接口准备数据、BFF 独立查证、真机 UI 断言三者分开，不模拟 Google 网站成功。"""

    lease: TestBindingLease
    bff: DeskMateBindingApi
    account: AgentAccount = field(repr=False)
    app: AppManagementPage
    menu: SettingsMenuPage
    settings: TestSettings
    before: dict[str, str]

    @property
    def expected_identity(self) -> str:
        """使用单独核验的后端标识；Notion 工作区标识不从 SSO 邮箱猜测。"""
        return self.lease.api.settings.expected_identities[self.account.service]

    def prepare(self) -> None:
        """通过后端凭据引用准备绑定，再从正常 BFF 目录核对实际身份。"""
        receipt = self.lease.prepare()
        if (
            receipt.identity != self.expected_identity
            or receipt.state != "connected"
            or not receipt.enabled
        ):
            raise BindingProtocolError("prepared_binding_identity_or_state_mismatch")
        probe = self.lease.api.probe(self.lease.run_id, self.account.service)
        if probe.identity != self.expected_identity or probe.state != "connected":
            raise BindingProtocolError("prepared_binding_provider_probe_failed")
        self.bff.assert_identity(self.account.service, self.expected_identity)

    def reopen(self) -> None:
        """实际返回设置并重进列表，不用当前页面旧控件作为刷新证据。"""
        if AuthorizationBrowserPage(self.app.driver).is_open():
            raise AssertionError("无人值守接口准备流程意外打开了外部授权页")
        self.menu.ensure_loaded().open_app_management()
        self.app.wait_until_loaded()

    def assert_bound(self, *, enabled: bool = True) -> None:
        """同时核对 UI、正常接口身份和其他卡片保持基线。"""
        self.app.wait_until_connected(self.account.service)
        current = self.app.connection_snapshot()
        prefix = "已连接/启用" if enabled else "已连接/停用"
        if not current[self.account.service].startswith(prefix):
            raise AssertionError("UI 连接或启停状态不符合预期")
        assert {k: v for k, v in current.items() if k != self.account.service} == {
            k: v for k, v in self.before.items() if k != self.account.service
        }
        self.app.open_account_panel(self.account.service)
        self.app.assert_account_identity(
            self.account.service,
            self.account.username,
            expected_account_label=self.account.expected_account_label,
        )
        self.app.close_account_panel(self.account.service)
        self.bff.assert_identity(self.account.service, self.expected_identity, enabled=enabled)

    def assert_backend_disconnected(self) -> None:
        """UI 解绑后核对测试记录和正常目录都已移除当前账户。"""
        receipt = self.lease.api.query(self.lease.run_id, self.account.service)
        item = self.bff.integration(self.account.service)
        if receipt.state != "disconnected" or any(
            a.identity == self.expected_identity for a in item.accounts
        ):
            raise AssertionError("UI 已解绑但后端绑定仍存在")
