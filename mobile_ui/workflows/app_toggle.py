"""应用管理独立启停闭环及跨进程可恢复的基线保护。"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

import allure

from mobile_ui.core.ui_prerequisites import IntegrationCatalogUnavailable
from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.data.oauth_catalog import APPLICATION_SERVICE_NAMES, OAUTH_SERVICES
from mobile_ui.locators.loona.app_management_locators import AppManagementLocators
from mobile_ui.locators.loona.authorization_browser_locators import AuthorizationBrowserLocators
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage
from mobile_ui.workflows.app_connection import AppConnectionWorkflow


class ToggleRestorationError(RuntimeError):
    """原应用状态尚未恢复，保留恢复记录并停止后续写入。"""


def digest(value: str) -> str:
    """只保存身份摘要，不把邮箱、用户ID或设备标识写入恢复记录。"""
    return hashlib.sha256(value.encode()).hexdigest()


def account_fingerprint(account: AgentAccount) -> str:
    """将服务、预期身份和工作区绑定，防止更换配置后误认旧绑定。"""
    return digest(
        json.dumps(
            [
                account.service,
                account.username.casefold(),
                account.expected_account_label,
                account.workspace,
                account.account_type,
            ],
            ensure_ascii=False,
        )
    )


def enabled_snapshot(states: dict[str, str], service: str, enabled: bool) -> dict[str, str]:
    """仅改变目标服务的启停分量，保留账户数和所有非目标服务。"""
    result = states.copy()
    pieces = result[service].split("/")
    if len(pieces) < 2 or pieces[0] != "已连接" or pieces[1] not in {"启用", "停用"}:
        raise AssertionError("目标应用没有完整绑定证据，不能执行启停")
    pieces[1] = "启用" if enabled else "停用"
    result[service] = "/".join(pieces)
    return result


class AppToggleWorkflow:
    """核验身份后启停；已有绑定不解除，新建绑定仅在本轮拥有时清理。"""

    def __init__(self, app, menu, session, device_hash: str, user_hash: str, journal: Path):
        """复用POM页面和已核验专用登录基线，固定恢复文件跨运行保留。"""
        self.app, self.menu, self.session = app, menu, session
        self.device_hash, self.user_hash, self.journal = device_hash, user_hash, journal
        self.record = None
        self.account = None
        self.connected = None
        self._catalog_retry_remaining = 0

    def _read(self) -> dict | None:
        """拒绝损坏或结构不完整的恢复记录，不用新文件绕过旧义务。"""
        if not self.journal.exists():
            return None
        try:
            data = json.loads(self.journal.read_text())
            before = data["before"]
            if (
                data["version"] != 1
                or data["phase"] not in {"armed", "restored"}
                or data["service"] not in APPLICATION_SERVICE_NAMES
                or set(before) != set(APPLICATION_SERVICE_NAMES)
                or any(not isinstance(v, str) for v in before.values())
                or type(data["owned_binding"]) is not bool
                or data["owned_binding"] != (before[data["service"]] == "连接")
                or any(
                    not isinstance(data[key], str) or len(data[key]) != 64
                    for key in ("device_hash", "user_hash", "account_hash")
                )
            ):
                raise ValueError
            for service, value in before.items():
                if value != "连接":
                    enabled_snapshot(before, service, True)
            return data
        except (OSError, ValueError, KeyError, TypeError, AssertionError):
            raise ToggleRestorationError("启停恢复记录无效，停止修改任何服务") from None

    def _write(self, record: dict) -> None:
        """在首个业务写入前原子落盘并同步，仅当前用户可读。"""
        self.journal.parent.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(prefix=".app-toggle-", dir=self.journal.parent)
        try:
            with os.fdopen(descriptor, "w") as stream:
                json.dump(record, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.journal)
            parent = os.open(self.journal.parent, os.O_RDONLY)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def has_pending_recovery(self) -> bool:
        """创建临时用户前核对原绑定义务，损坏记录同样阻止切换账号。"""
        record = self._read()
        return record is not None and record["phase"] != "restored"

    def _assert_user(self) -> None:
        """从Loona账号页重读用户ID，防止对切换后的其他账号执行恢复。"""
        self.menu.ensure_loaded()
        if digest(self.session.identity()) != self.user_hash:
            raise ToggleRestorationError("Loona身份与启停基线不一致，停止修改绑定")
        self.menu.ensure_loaded()

    def _open_apps(self, *, recovery: bool = False) -> None:
        """通过正式设置入口重新读取应用列表，不借用残留账户面板。"""
        self.menu.ensure_loaded().open_app_management()
        try:
            self.app.wait_until_loaded()
        except IntegrationCatalogUnavailable:
            if not recovery or self._catalog_retry_remaining != 1:
                raise
            self._catalog_retry_remaining = 0
            print("TOGGLE_CATALOG_RETRY_IN_RECOVERY", flush=True)
            self.app.retry_catalog_once()

    def _recover_launcher(self) -> None:
        """仅从系统主屏启动本次Loona，不抢占其他用户应用或确认系统认证。"""
        foreground = self.app.active_bundle_id()
        if foreground == "com.apple.springboard":
            print("TOGGLE_RECOVER_LOONA_FROM_LAUNCHER", flush=True)
            self.app.driver.activate_app(self.session.bundle_id)
            self.app.wait_until(
                lambda _: self.app.active_bundle_id() == self.session.bundle_id, timeout=20
            )
        elif foreground not in {
            self.session.bundle_id,
            "com.apple.SafariViewService",
            "com.apple.AuthenticationServicesUI",
        }:
            raise ToggleRestorationError("恢复时前台为其他应用，未接管或点击")

    def _assert_provider(self, account: AgentAccount) -> None:
        """核对唯一预期提供商身份后关闭面板，不在报告输出身份文本。"""
        self.app.open_account_panel(account.service)
        try:
            self.app.assert_account_identity(
                account.service,
                account.username,
                expected_account_label=account.expected_account_label,
            )
        finally:
            self.app.close_account_panel(account.service)

    def recover_pending(self, accounts: dict[str, AgentAccount]) -> None:
        """旧运行有恢复义务时先核验同机同用户同配置，再恢复原始基线。"""
        record = self._read()
        if record is None or record["phase"] == "restored":
            return
        account = accounts.get(record["service"])
        if (
            record["device_hash"] != self.device_hash
            or record["user_hash"] != self.user_hash
            or account is None
            or record["account_hash"] != account_fingerprint(account)
        ):
            raise ToggleRestorationError("存在其他设备、身份或配置的启停恢复义务，未接管")
        self.record, self.account = record, account
        self.restore()

    def begin(self, account: AgentAccount, *, prepare_binding: bool) -> bool:
        """保存全量基线后采用已核验绑定，或显式创建本轮专用绑定；未绑定不假通过。"""
        previous = self._read()
        if previous and previous["phase"] != "restored":
            raise ToggleRestorationError("存在待恢复的启停记录，未开始新用例")
        self._assert_user()
        self._open_apps()
        before = self.app.connection_snapshot()
        owned = before[account.service] == "连接"
        if owned and not prepare_binding:
            return False
        if not owned:
            self._assert_provider(account)
        self.record = {
            "version": 1,
            "phase": "armed",
            "service": account.service,
            "device_hash": self.device_hash,
            "user_hash": self.user_hash,
            "account_hash": account_fingerprint(account),
            "owned_binding": owned,
            "before": before,
        }
        self.account = account
        self._write(self.record)
        if owned:
            print(f"TOGGLE_PREPARING_BINDING {account.service}", flush=True)
            AppConnectionWorkflow(self.app).connect(account)
            self._assert_user()
            self._open_apps()
        self.connected = self.app.connection_snapshot()
        enabled_snapshot(self.connected, account.service, True)
        self._assert_provider(account)
        if {k: v for k, v in self.connected.items() if k != account.service} != {
            k: v for k, v in before.items() if k != account.service
        }:
            raise AssertionError("准备目标绑定时其他应用状态改变")
        return True

    def assert_state(self, enabled: bool) -> None:
        """比较完整14项状态、目标账户数量和唯一身份，不只检查开关外观。"""
        if self.connected is None or self.account is None:
            raise AssertionError("启停用例尚未准备可核验的绑定")
        expected = enabled_snapshot(self.connected, self.account.service, enabled)
        if self.app.connection_snapshot() != expected:
            raise AssertionError("启停、账户数量或其他应用隔离断言失败")
        self._assert_provider(self.account)

    def reenter(self) -> None:
        """返回设置再进入应用管理，验证重新进入后的可见状态。"""
        self.app.go_back()
        self._open_apps()

    def relaunch(self, *, recovery: bool = False) -> None:
        """真实杀进程并启动Loona，重读同一用户和应用列表。"""
        self.app.driver.terminate_app(self.session.bundle_id)
        self.app.driver.activate_app(self.session.bundle_id)

        def resumed(_: object) -> bool:
            """仅等待启动时的系统主屏过渡，其他前台立即停止，不追加激活或点击。"""
            foreground = self.app.active_bundle_id()
            if foreground == self.session.bundle_id:
                return True
            if foreground == "com.apple.springboard":
                return False
            raise RuntimeError("重启后前台为其他应用或未知，已停止设置与绑定操作")

        if not resumed(None):
            print("TOGGLE_RELAUNCH_WAIT_FOREGROUND", flush=True)
            self.app.wait_until(resumed, timeout=10)
        self._assert_user()
        self._open_apps(recovery=recovery)

    def exercise(self) -> None:
        """验证关闭、重复关闭、重进、重启、开启、重复开启及双态持久化。"""
        if self.connected[self.account.service].split("/")[1] == "停用":
            with allure.step("原绑定停用时先启用，确保后续实际执行启用到停用的转换"):
                self.app.set_service_enabled(self.account.service, True)
                self.assert_state(True)
        for enabled, label in ((False, "停用"), (True, "启用")):
            print(f"TOGGLE_STATE_PHASE {self.account.service} {label}", flush=True)
            with allure.step(f"{label}目标应用，重复设置幂等，身份、账户数量及其余13项保持"):
                self.app.set_service_enabled(self.account.service, enabled)
                self.assert_state(enabled)
                self.app.set_service_enabled(self.account.service, enabled)
                self.assert_state(enabled)
            with allure.step(f"{label}后返回重进，状态及账号保持"):
                self.reenter()
                self.assert_state(enabled)
            with allure.step(f"{label}后终止并重启App，同一Loona用户、绑定及状态保持"):
                self.relaunch()
                self.assert_state(enabled)

    def reconnect_owned_binding(self) -> None:
        """只断开重连本轮新建的绑定，全程保留原恢复记录并重验身份、数量与隔离。"""
        record, account = self.record, self.account
        if (
            record is None
            or account is None
            or record["phase"] != "armed"
            or not record["owned_binding"]
            or record["device_hash"] != self.device_hash
            or record["user_hash"] != self.user_hash
            or record["account_hash"] != account_fingerprint(account)
        ):
            raise ToggleRestorationError("重连只允许本轮拥有且身份匹配的新绑定")
        self._assert_user()
        self._open_apps()
        self.assert_state(True)
        print(f"TOGGLE_RECONNECT_START {account.service}", flush=True)
        with allure.step("断开本轮绑定，全部应用回到原状态，再重新授权同一提供商身份"):
            self.app.open_account_panel(account.service)
            self.app.disconnect_owned_account(
                account.service,
                account.username,
                expected_account_label=account.expected_account_label,
            )
            self.app.close_account_panel(account.service)
            self._open_apps()
            if self.app.connection_snapshot() != record["before"]:
                raise ToggleRestorationError("断开后全量状态不匹配，停止重新授权")
            AppConnectionWorkflow(self.app).connect(account)
            self._assert_user()
            self._open_apps()
            if self.app.connection_snapshot() != self.connected:
                raise AssertionError("重新授权后的状态、账户数量或其他应用不匹配")
            self._assert_provider(account)
        for action, label in ((self.reenter, "返回重进"), (self.relaunch, "实际重启")):
            with allure.step(f"重新授权后{label}，同一身份、账户数量及其他应用保持"):
                action()
                if self.app.connection_snapshot() != self.connected:
                    raise AssertionError("重新授权后的持久化、账户数量或其他应用不匹配")
                self._assert_provider(account)
        print(f"TOGGLE_RECONNECT_COMPLETED {account.service}", flush=True)

    def restore(self) -> None:
        """只恢复目标原值或删除本轮创建的绑定，完整基线重启验证后才解除恢复义务。"""
        if self.record is None or self.record["phase"] == "restored":
            try:
                self.menu.ensure_loaded()
            except Exception as error:
                raise ToggleRestorationError("跳过用例后未恢复设置菜单，停止后续用例") from error
            return
        print(f"TOGGLE_RESTORE_START {self.account.service}", flush=True)
        self._catalog_retry_remaining = 1
        try:
            record, account = self.record, self.account
            if (
                record["device_hash"] != self.device_hash
                or record["user_hash"] != self.user_hash
                or record["account_hash"] != account_fingerprint(account)
            ):
                raise ToggleRestorationError("恢复身份摘要不匹配")
            browser = AuthorizationBrowserPage(self.app.driver)
            self._recover_launcher()
            if browser.is_open():
                # 授权失败收尾先走系统取消；原基线仍在后面实际重启核验。
                domains = tuple(sorted({d for item in OAUTH_SERVICES for d in item.domains})) + (
                    "api.loonadm.com",
                )
                with browser.native_surface(domains):
                    closes = [
                        button
                        for button in browser.find_all(AuthorizationBrowserLocators.CLOSE_BUTTON)
                        if button.is_displayed()
                    ]
                    if len(closes) != 1:
                        raise ToggleRestorationError("系统授权取消按钮不唯一，未执行取消")
                    browser.assert_foreground()
                    browser.find_hittable(AuthorizationBrowserLocators.CLOSE_BUTTON).click()
                self.app.wait_until(
                    lambda _: (
                        not browser.is_open()
                        and self.app.active_bundle_id() == self.session.bundle_id
                    ),
                    timeout=20,
                )
            if self.app.is_displayed(
                AppManagementLocators.account_title(account.service), timeout=0.5
            ):
                self.app.close_account_panel(account.service)
            self._assert_user()
            self._open_apps(recovery=True)
            current = self.app.connection_snapshot()
            if any(current[k] != v for k, v in record["before"].items() if k != account.service):
                raise ToggleRestorationError("非目标应用状态改变，未擅自还原其他绑定")
            if current[account.service].startswith("已连接/"):
                self._assert_provider(account)
                if record["owned_binding"]:
                    self.app.open_account_panel(account.service)
                    self.app.disconnect_owned_account(
                        account.service,
                        account.username,
                        expected_account_label=account.expected_account_label,
                    )
                    self.app.close_account_panel(account.service)
                    self._open_apps(recovery=True)
                else:
                    self.app.set_service_enabled(
                        account.service, record["before"][account.service].split("/")[1] == "启用"
                    )
            elif not record["owned_binding"]:
                raise ToggleRestorationError("原有绑定丢失，不能以重新授权替代原状态恢复")
            if self.app.connection_snapshot() != record["before"]:
                raise ToggleRestorationError("应用启停基线未完全恢复")
            self.relaunch(recovery=True)
            if self.app.connection_snapshot() != record["before"]:
                raise ToggleRestorationError("重启后原始应用状态未保持")
            if not record["owned_binding"]:
                self._assert_provider(account)
            self.app.go_back()
            self.menu.ensure_loaded()
            restored = {**record, "phase": "restored"}
            self._write(restored)
            self.record = restored
            print(f"TOGGLE_RESTORE_COMPLETED {account.service}", flush=True)
        except Exception as error:
            raise ToggleRestorationError(
                "应用启停恢复未核验，已保留原始恢复记录并停止后续用例"
            ) from error
