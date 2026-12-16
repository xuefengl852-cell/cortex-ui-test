from __future__ import annotations

import json
import secrets
from time import monotonic, sleep

import allure
from selenium.common.exceptions import TimeoutException

from mobile_ui.core.auth_banner import request_failure_visible
from mobile_ui.core.reporting import private_step
from mobile_ui.data.auth_state import (
    authenticated_page_kind,
    has_visible_validation,
    safe_auth_page_summary,
)
from mobile_ui.integrations import ImapVerificationCodeReader
from mobile_ui.integrations.keychain import (
    delete_keychain_secret,
    read_keychain_secret,
    write_keychain_secret,
)
from mobile_ui.locators.loona.auth_locators import AuthCommonLocators
from mobile_ui.pages.loona import RegistrationPage
from mobile_ui.workflows.email_session import EmailSessionWorkflow
from mobile_ui.workflows.registration_cleanup import RegistrationCleanupGuard

REGISTRATION_PENDING_SERVICE = "loona-ui-test-registration-pending"


class RegistrationRecoveryError(RuntimeError):
    """旧注册恢复失败时停止整批，避免后续长度用例反复提交同一遗留凭据。"""


class EmailRegistrationWorkflow:
    """只创建并清理独占注册测试邮箱；持久登记待清理凭据以应对进程中断。"""

    def __init__(self, session: EmailSessionWorkflow, reader: ImapVerificationCodeReader) -> None:
        """复用会话和独立注册收码器，不使用改密账号创建或注销账号。"""

        self.session, self.reader = session, reader
        self.registration = RegistrationPage(session.driver)
        self.run_token = secrets.token_hex(16)

    @private_step("仅恢复本轮登记的注册测试账号并核验可再次注册")
    def cleanup_pending(self, email: str) -> None:
        """只用已登记密码登录指定邮箱，核对已知ID后注销，不能删除任意当前登录账号。"""

        pending = read_keychain_secret(REGISTRATION_PENDING_SERVICE, email, missing_ok=True)
        if not pending:
            return
        try:
            state = json.loads(pending)
            password = state["password"]
            expected = state.get("user_id", "")
        except (ValueError, KeyError, TypeError):
            raise RuntimeError("注册恢复记录无效，停止且保留钥匙串记录") from None
        if state.get("phase") != "deleted":
            if state.get("run_token") == self.run_token and self.session.account.is_logged_in():
                actual = self.session.identity()
            else:
                actual = self.session.sign_in(email, password)
            if expected and actual != expected:
                raise RuntimeError("待清理注册账号身份不匹配，禁止注销")
            self.session.account.open_deactivation()
            self.session.account.confirm_deactivation()
            state["phase"] = "deleted"
            write_keychain_secret(REGISTRATION_PENDING_SERVICE, email, json.dumps(state))
        self._verify_reusable_email(email)
        self.session.home.return_to_welcome(max_back_steps=10)
        delete_keychain_secret(REGISTRATION_PENDING_SERVICE, email)

    def _verify_reusable_email(self, email: str) -> None:
        """用新进程验证注销结果；仅邮箱发码应答超时允许一次间隔后的复验，不重复注销。"""
        for attempt in range(2):
            self.session.driver.terminate_app(self.session.bundle_id)
            self.session.driver.activate_app(self.session.bundle_id)
            self.session.home.wait_until_welcome_loaded()
            self.session.home.tap_email_login()
            self.session.login.wait_until_loaded().open_registration()
            self.registration.wait_until_loaded()
            submitted = monotonic()
            self.registration.submit_email(email)
            try:
                self.registration.wait_until_verification_loaded()
                return
            except TimeoutException:
                source = self.session.driver.page_source
                same_form = self.registration.is_loaded() and (
                    self.registration.value_of(AuthCommonLocators.EMAIL_INPUT) == email
                )
                if (
                    attempt
                    or not same_form
                    or any(
                        has_visible_validation(source, message)
                        for message in ("该邮箱已注册", "该账号已存在", "该邮箱尚未注册")
                    )
                    or self.session.home.active_bundle_id() != self.session.bundle_id
                ):
                    raise
                allure.attach(
                    json.dumps(safe_auth_page_summary(source), ensure_ascii=False),
                    name="注销后邮箱复用首次应答超时（保留恢复义务）",
                    attachment_type=allure.attachment_type.JSON,
                )
                self._wait_for_reuse_retry(submitted)

    def _wait_for_reuse_retry(self, submitted: float) -> None:
        """至少间隔60秒再请求同一测试邮箱，期间只保活，不重建账号或反复发码。"""
        deadline = submitted + 60
        while monotonic() < deadline:
            sleep(max(0, min(5, deadline - monotonic())))
            if self.session.home.active_bundle_id() != self.session.bundle_id:
                raise RuntimeError("邮箱复用等待时Loona离开前台，保留恢复记录并停止")

    @private_step("使用原密码续接结果未知的专用注册，不覆盖原恢复记录")
    def resume_pending_registration(self, email: str, guard: RegistrationCleanupGuard) -> str:
        """重新验证同一邮箱后仅提交原候选密码，真实登录证明身份后才更新恢复进度。"""
        original = read_keychain_secret(REGISTRATION_PENDING_SERVICE, email)
        try:
            state = json.loads(original)
            password = state["password"]
        except (ValueError, KeyError, TypeError):
            raise RegistrationRecoveryError("原注册恢复记录无效，未提交任何密码") from None
        if (
            not isinstance(password, str)
            or not password
            or not state.get("run_token")
            or state.get("user_id")
            or state.get("phase")
        ):
            raise RegistrationRecoveryError("只允许续接无已知身份和删除阶段的原始注册记录")
        if email.casefold() != self.reader.settings.address.casefold() or guard.email != email:
            raise RegistrationRecoveryError("原注册邮箱、收码器与清理守卫不一致，停止续接")
        if not guard.delete_account_after_test:
            raise RegistrationRecoveryError("续接注册必须启用最终注销")
        self.session.home.return_to_welcome(max_back_steps=10)
        self.session.home.tap_email_login()
        self.session.login.wait_until_loaded().open_registration()
        self.registration.wait_until_loaded()
        checkpoint = self.reader.checkpoint()
        self.registration.submit_email(email)
        self.registration.wait_until_verification_loaded()
        code = self.reader.wait_for_request_code(checkpoint)
        self.registration.submit_verification_code(code)
        self.registration.wait_until_password_loaded()
        if read_keychain_secret(REGISTRATION_PENDING_SERVICE, email) != original:
            raise RegistrationRecoveryError("原记录在续接期间变化，未提交密码")
        guard.mark_account_created(lambda: self.cleanup_pending(email))
        self.registration.submit_password(password)

        def outcome(_: object) -> str | None:
            """允许新版注册返回登录页，但只有后续真实登录读取身份才证明账号可用。"""
            source = self.session.driver.page_source
            if authenticated_page_kind(source):
                return "authenticated"
            if has_visible_validation(source, "欢迎") or has_visible_validation(source, "邮箱登录"):
                return "login_required"
            if request_failure_visible(self.session.driver):
                raise RegistrationRecoveryError("续接注册显示请求失败，原记录仍保留")
            return None

        status = self.registration.wait_until(outcome, timeout=60)
        actual = (
            self.session.identity()
            if status == "authenticated"
            else self.session.sign_in(email, password)
        )
        write_keychain_secret(
            REGISTRATION_PENDING_SERVICE,
            email,
            json.dumps({**state, "user_id": actual}),
        )
        return actual

    @private_step("在注册密码提交前登记本轮专用账号清理义务")
    def register_submission(
        self, email: str, password: str, guard: RegistrationCleanupGuard
    ) -> None:
        """先写钥匙串恢复记录再允许提交；同一运行的异常自动登录可核验后直接清理。"""

        if read_keychain_secret(REGISTRATION_PENDING_SERVICE, email, missing_ok=True):
            raise RuntimeError("存在未完成的注册恢复记录，禁止覆盖或提交新的注册密码")
        if self.session.account.is_logged_in():
            raise RuntimeError("注册提交前存在登录态，禁止登记为本轮新建账号")
        write_keychain_secret(
            REGISTRATION_PENDING_SERVICE,
            email,
            json.dumps({"password": password, "run_token": self.run_token}),
        )
        guard.mark_account_created(lambda: self.cleanup_pending(email))

    @private_step("核验注册密码被明确拒绝后解除本次清理义务")
    def assert_submission_rejected(
        self, email: str, expected: str, guard: RegistrationCleanupGuard
    ) -> None:
        """同时要求明确拒绝提示、密码表单及未登录证据，不能仅凭未跳转取消恢复记录。"""

        self.registration.wait_for_validation(expected)
        self.registration.wait_until_password_loaded()
        if self.session.account.is_logged_in():
            raise AssertionError("无效注册密码意外建立了登录态")
        delete_keychain_secret(REGISTRATION_PENDING_SERVICE, email)
        guard.mark_creation_rejected()

    @private_step("注册专用测试账号并登记自动注销")
    def create_test_account(
        self, email: str, password: str, guard: RegistrationCleanupGuard
    ) -> str:
        """读取本轮新码、创建临时账号并记录其身份，供资料用例复用。"""

        if email.casefold() != self.reader.settings.address.casefold():
            raise ValueError("注册邮箱必须与独立注册收码邮箱一致")
        if not guard.delete_account_after_test:
            raise ValueError("完整注册闭环必须启用测试账号清理")
        try:
            self.cleanup_pending(email)
        except Exception as error:
            raise RegistrationRecoveryError(
                f"旧注册恢复未完成（{type(error).__name__}），原记录保留，后续注册停止"
            ) from None
        self.session.home.return_to_welcome(max_back_steps=10)
        self.session.home.tap_email_login()
        self.session.login.wait_until_loaded().open_registration()
        self.registration.wait_until_loaded()
        checkpoint = self.reader.checkpoint()
        self.registration.submit_email(email)
        self.registration.wait_until_verification_loaded()
        code = self.reader.wait_for_request_code(checkpoint)
        self.registration.submit_verification_code(code)
        self.registration.wait_until_password_loaded()
        # 仅填写不创建账号；输入失败时不登记无法登录的虚假清理义务。
        self.registration.enter_password(password)
        self.register_submission(email, password, guard)
        self.registration.confirm_password_form()

        def outcome(_: object) -> str | None:
            """同时等待明确拒绝和真实成功，避免已拒绝的边界用例被误当成清理异常。"""

            source = self.session.driver.page_source
            for message in (
                "请输入密码",
                "建议密码长度在8-16个字符",
                "请确保两次输入的密码一致，且建议长度在8-16个字符",
            ):
                if has_visible_validation(source, message):
                    return message
            return "created" if self.session.account.is_logged_in() else None

        result = self.registration.wait_until(outcome, timeout=60)
        if result != "created":
            self.assert_submission_rejected(email, result, guard)
            raise AssertionError("符合验收长度的注册密码被当前App拒绝，注册成功验收未通过")
        expected = self.session.identity()
        write_keychain_secret(
            REGISTRATION_PENDING_SERVICE,
            email,
            json.dumps({"password": password, "user_id": expected, "run_token": self.run_token}),
        )
        return expected

    @private_step("完整注册、退出重登、重启保持及登记自动注销")
    def run_round_trip(self, email: str, password: str, guard: RegistrationCleanupGuard) -> None:
        """按注册到重登的用户链路验证，再检查显式登录会话重启保持；首次会话另测。"""

        expected = self.create_test_account(email, password, guard)
        if self.session.sign_in(email, password) != expected:
            raise AssertionError("新注册账号退出重登后身份不一致")
        self.session.assert_relaunch_preserves(expected)
