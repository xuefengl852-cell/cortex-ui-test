from __future__ import annotations

from mobile_ui.core.reporting import private_step
from mobile_ui.integrations.keychain import (
    delete_keychain_secret,
    read_keychain_secret,
    write_keychain_secret,
)
from mobile_ui.pages.system import IOSSettingsPage
from mobile_ui.workflows.email_session import EmailSessionWorkflow

NOTIFICATION_PENDING_SERVICE = "loona-ui-test-notification-restore"
SYSTEM_PERMISSION_PENDING_SERVICE = "loona-ui-test-ios-notification-restore"


class NotificationRestorationError(RuntimeError):
    """通知基线未恢复，须保留恢复记录并停止后续真机用例。"""


class NotificationPreferenceWorkflow:
    """验证 0.9.3 的通知权限展示、关闭指引、重进及重启保持。"""

    def __init__(self, session: EmailSessionWorkflow) -> None:
        """复用已经具备账号身份核验的邮箱会话，不接管系统通知权限。"""

        self.session = session
        self.account = session.account

    def _assert_enabled(self, expected_id: str) -> None:
        """重新核验同一账号的已授权状态，区分权限关闭与身份错位。"""

        if self.session.identity() != expected_id:
            raise AssertionError("通知闭环账号身份不一致")
        if not self.account.notification_enabled():
            raise AssertionError("账号设置未显示 iOS 通知已开启，请核对系统授权")

    @private_step("验证系统通知已授权、关闭指引及重启保持")
    def run(self, email: str, password: str) -> None:
        """保留用户已选权限，验证关闭指引和已授权状态在重进与重启后保持。"""

        if read_keychain_secret(NOTIFICATION_PENDING_SERVICE, email, missing_ok=True):
            raise NotificationRestorationError("存在旧通知恢复记录，请先核验并处理该记录")
        user_id = self.session.sign_in(email, password)
        try:
            self._assert_enabled(user_id)
            self.account.open_notification_disable_guidance()
            self.account.dismiss_notification_disable_guidance()
            self._assert_enabled(user_id)
            self.account.reopen_account_settings()
            self._assert_enabled(user_id)
            self.session.assert_relaunch_preserves(user_id)
            self._assert_enabled(user_id)
        finally:
            self.account.dismiss_notification_disable_guidance()
            self.session.home.return_to_welcome(max_back_steps=10)
            self.session.home.wait_until_welcome_loaded()

    @private_step("切换 Loona 的 iOS 通知权限，验证应用同步并恢复原值")
    def run_system_permission_round_trip(self, email: str, password: str, udid: str) -> None:
        """用系统设置改变本 App 的通知权限，重启验证两端状态并还原。"""

        ios = IOSSettingsPage(self.session.driver)
        bundle_id = self.session.bundle_id
        record_key = f"{bundle_id}:{udid}"
        user_id = self.session.sign_in(email, password)

        def restore(value: bool) -> None:
            """先还原系统开关，再核验重启后原账号看到同一状态。"""

            try:
                ios.open_loona_notifications(bundle_id)
                ios.set_notification_permission(value)
                self.session.assert_relaunch_preserves(user_id)
                self.account.wait_until(lambda _: self.account.notification_enabled() == value)
                delete_keychain_secret(SYSTEM_PERMISSION_PENDING_SERVICE, record_key)
            except Exception as error:
                raise NotificationRestorationError(
                    "iOS 通知权限恢复未核验，已保留恢复记录"
                ) from error

        pending = read_keychain_secret(
            SYSTEM_PERMISSION_PENDING_SERVICE, record_key, missing_ok=True
        )
        if pending:
            if pending not in {"0", "1"}:
                raise NotificationRestorationError("iOS 通知权限恢复记录无效")
            restore(pending == "1")

        ios.open_loona_notifications(bundle_id)
        baseline = ios.notification_permission_enabled()
        write_keychain_secret(SYSTEM_PERMISSION_PENDING_SERVICE, record_key, str(int(baseline)))
        try:
            ios.set_notification_permission(not baseline)
            self.session.assert_relaunch_preserves(user_id)
            self.account.wait_until(lambda _: self.account.notification_enabled() != baseline)
        finally:
            restore(baseline)
            self.session.home.return_to_welcome(max_back_steps=10)
            self.session.home.wait_until_welcome_loaded()
