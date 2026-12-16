from __future__ import annotations

import secrets
import string
from collections.abc import Callable

import allure
from appium.webdriver.webdriver import WebDriver

from mobile_ui.core.reporting import private_step
from mobile_ui.data.auth_state import has_visible_validation
from mobile_ui.integrations import ImapVerificationCodeReader
from mobile_ui.integrations.keychain import (
    delete_keychain_secret,
    read_keychain_secret,
    write_keychain_secret,
)
from mobile_ui.pages.loona import (
    AccountSettingsPage,
    EmailLoginPage,
    LoonaHomePage,
    PasswordResetPage,
)
from mobile_ui.pages.loona.auth_base_page import UnregisteredEmailAccount
from mobile_ui.workflows.email_session import EmailSessionWorkflow


class PasswordSubmissionRejected(AssertionError):
    """密码提交被明确校验拒绝，调用方仍须验证原密码后才能解除恢复义务。"""


class PasswordResetRecoveryError(RuntimeError):
    """原密码恢复未完成，必须保留恢复记录并停止整批后续用例。"""


class PasswordResetWorkflow:
    """组合验证码、改密和登录校验，并在结束时恢复专用账号原密码。"""

    def __init__(
        self, driver: WebDriver, bundle_id: str, code_reader: ImapVerificationCodeReader
    ) -> None:
        """初始化密码重置闭环需要的页面对象与独立邮箱读取器。"""

        self.home = LoonaHomePage(driver, bundle_id)
        self.login = EmailLoginPage(driver)
        self.reset = PasswordResetPage(driver)
        self.account = AccountSettingsPage(driver)
        self.code_reader = code_reader

    @private_step("完成邮箱验证并设置账号密码")
    def reset_password(
        self, email: str, password: str, before_submit: Callable[[], None] | None = None
    ) -> None:
        """从欢迎页完成一次密码重置，提交前允许登记必须恢复密码的状态。"""

        self.home.return_to_welcome(max_back_steps=10)
        self.home.tap_email_login()
        self.login.wait_until_loaded().open_password_reset()
        self.reset.wait_until_loaded()
        checkpoint = self.code_reader.checkpoint()
        self.reset.submit_email(email)
        self.reset.wait_until_verification_loaded(timeout=45)
        code = self.code_reader.wait_for_request_code(checkpoint)
        self.reset.submit_verification_code(code)
        self.reset.wait_until_password_loaded(timeout=45)
        if before_submit is not None:
            before_submit()
        self.reset.submit_new_password(password)

        def outcome(_: object) -> str | None:
            """明确区分前端拒绝与成功返回，不把密码表单校验失败当成未知改密状态。"""

            source = self.home.driver.page_source
            for message in (
                "请输入密码",
                "建议密码长度在8-16个字符",
                "请确保两次输入的密码一致，且建议长度在8-16个字符",
            ):
                if has_visible_validation(source, message):
                    return "rejected"
            if not self.reset.is_password_loaded() and (
                self.login.is_loaded()
                or self.home.is_welcome_screen_visible()
                or self.account.is_logged_in()
            ):
                return "completed"
            return None

        if self.reset.wait_until(outcome, timeout=60) == "rejected":
            raise PasswordSubmissionRejected("符合验收长度的新密码被当前App拒绝")

    @private_step("使用重置后的密码验证真实登录")
    def verify_password_login(self, email: str, password: str) -> str:
        """实际提交凭据并读取Loona用户ID，不能只以页面跳转或设置入口作为成功条件。"""

        return EmailSessionWorkflow(self.home.driver, self.home.bundle_id).sign_in(email, password)

    @private_step("仅提交一次已失效密码并核验明确拒绝")
    def verify_password_rejected(self, email: str, password: str) -> None:
        """改密后验证旧密码、恢复后验证临时密码失效；不连续猜测或复用旧登录态。"""

        self.home.return_to_welcome(max_back_steps=10)
        self.home.tap_email_login()
        self.login.wait_until_loaded().login(
            email, password, expected_validation="密码错误，请重试"
        )
        self.login.wait_until_loaded()
        if self.account.is_logged_in():
            raise AssertionError("已失效密码意外建立了登录态")

    @private_step("仅恢复遗留的改密测试义务并核验原密码")
    def recover_pending(self, email: str, original_service: str) -> None:
        """存在待恢复记录才执行恢复；恢复失败保留钥匙串，不能开始下一轮改密。"""

        pending_service = f"{original_service}-pending-reset"
        if not read_keychain_secret(pending_service, email, missing_ok=True):
            return
        try:
            original = read_keychain_secret(original_service, email)
            self.reset_password(email, original)
            self.verify_password_login(email, original)
            delete_keychain_secret(pending_service, email)
        except UnregisteredEmailAccount:
            raise PasswordResetRecoveryError(
                "当前环境的专用改密邮箱尚未注册；恢复记录保留，须先确认测试环境或新账号基线"
            ) from None
        except Exception:
            raise PasswordResetRecoveryError(
                "遗留改密恢复未通过，保留钥匙串并停止后续用例"
            ) from None
        print("AUTH_RESET_PENDING_RECOVERY_VERIFIED", flush=True)

    @private_step("仅在清理阶段独立核验原密码及同一身份，不改写正文失败")
    def verify_original_for_cleanup(
        self, email: str, original_service: str, expected_identity: str, expected_record: str
    ) -> None:
        """恢复页超时后只尝试已知原密码；真实同身份登录及记录未变才解除清理义务。"""
        pending_service = f"{original_service}-pending-reset"
        if (
            not expected_identity
            or not expected_record
            or read_keychain_secret(pending_service, email, missing_ok=True) != expected_record
        ):
            raise PasswordResetRecoveryError("清理身份或原恢复记录不明确，未解除恢复义务")
        try:
            original = read_keychain_secret(original_service, email)
            self.home.driver.terminate_app(self.home.bundle_id)
            self.home.driver.activate_app(self.home.bundle_id)
            if self.verify_password_login(email, original) != expected_identity:
                raise RuntimeError("identity differs")
            if read_keychain_secret(pending_service, email) != expected_record:
                raise RuntimeError("pending record changed")
            delete_keychain_secret(pending_service, email)
        except Exception:
            raise PasswordResetRecoveryError(
                "独立原密码同身份登录未通过，恢复记录保留并停止后续UI"
            ) from None
        allure.attach(
            "原密码实际登录、先前用户身份一致、原恢复记录未变；仅解除清理义务，不更改正文结果",
            name="收尾独立恢复证据（不计网络用例通过）",
        )
        print("AUTH_RESET_CLEANUP_ORIGINAL_SAME_ID_VERIFIED_BODY_RESULT_UNCHANGED", flush=True)

    @private_step("重置临时密码、验证登录并恢复原密码")
    def run_round_trip(self, email: str, original_service: str, password_length: int = 16) -> None:
        """临时密码先保存到钥匙串，所有改密尝试均在 finally 中恢复原密码。"""

        if email.casefold() != self.code_reader.settings.address.casefold():
            raise ValueError("重置账号必须与独立验证码邮箱一致")
        original = read_keychain_secret(original_service, email)
        if not original:
            raise ValueError("原密码钥匙串条目不能为空")
        pending_service = f"{original_service}-pending-reset"
        self.recover_pending(email, original_service)

        baseline = self.verify_password_login(email, original)
        print("AUTH_RESET_BASELINE_VERIFIED", flush=True)
        alphabet = string.ascii_letters + string.digits
        if password_length < 3:
            raise ValueError("闭环临时密码长度不能少于固定复杂度前缀")
        temporary = "Aa1" + "".join(secrets.choice(alphabet) for _ in range(password_length - 3))
        write_keychain_secret(pending_service, email, temporary)
        submitted = False

        def mark_submitted() -> None:
            """在可能改变服务端密码之前登记恢复义务。"""

            nonlocal submitted
            submitted = True

        try:
            self.reset_password(email, temporary, before_submit=mark_submitted)
            if self.verify_password_login(email, temporary) != baseline:
                raise AssertionError("改密后用户身份发生变化")
            print("AUTH_RESET_TEMPORARY_LOGIN_VERIFIED", flush=True)
            self.verify_password_rejected(email, original)
            if self.verify_password_login(email, temporary) != baseline:
                raise AssertionError("拒绝旧密码后新密码登录身份异常")
            print("AUTH_RESET_OLD_PASSWORD_REJECTED_NEW_RELOGIN_VERIFIED", flush=True)
        except PasswordSubmissionRejected:
            if self.verify_password_login(email, original) != baseline:
                raise AssertionError("明确拒绝新密码后原密码或用户身份异常") from None
            submitted = False
            raise
        finally:
            if submitted:
                try:
                    self.reset_password(email, original)
                    if self.verify_password_login(email, original) != baseline:
                        raise AssertionError("恢复原密码后用户身份发生变化")
                    self.verify_password_rejected(email, temporary)
                    if self.verify_password_login(email, original) != baseline:
                        raise AssertionError("拒绝临时密码后原密码登录身份异常")
                    print("AUTH_RESET_ORIGINAL_RESTORED_TEMPORARY_REJECTED", flush=True)
                except Exception:
                    raise PasswordResetRecoveryError(
                        "原密码恢复未通过；原密码和临时密码仍保存在钥匙串中，"
                        f"下次重跑会先执行恢复。临时条目：{pending_service}"
                    ) from None
            delete_keychain_secret(pending_service, email)
            self.home.return_to_welcome(max_back_steps=10)
