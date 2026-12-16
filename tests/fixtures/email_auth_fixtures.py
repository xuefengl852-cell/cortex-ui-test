from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
from time import monotonic
from typing import Any

import pytest

from mobile_ui.core.auth_faults import TimeWindow
from mobile_ui.data.email_auth_policy import password_length_for_case
from mobile_ui.integrations import ImapVerificationCodeReader, ImapVerificationSettings
from mobile_ui.integrations.keychain import delete_keychain_secret, read_keychain_secret
from mobile_ui.pages.loona import PasswordResetPage, RegistrationPage
from mobile_ui.workflows.email_registration import EmailRegistrationWorkflow
from mobile_ui.workflows.email_session import EmailSessionWorkflow
from mobile_ui.workflows.password_reset import PasswordResetWorkflow
from mobile_ui.workflows.registration_cleanup import RegistrationCleanupGuard


@pytest.fixture(
    params=("minimum", "typical", "maximum"),
    ids=("min-length", "normal-length", "max-length"),
)
def password_length(request, global_email_auth_cases) -> int:
    """分别提供当前规则的最短、典型和最长密码长度，不在测试函数硬编码旧边界。"""

    return password_length_for_case(global_email_auth_cases["policy"], request.param)


@dataclass(repr=False)
class EmailVerificationContext:
    """在内存中传递当前独占账号及新验证码，不向参数ID或失败表示暴露私有值。"""

    kind: str
    email: str
    code: str
    page: RegistrationPage | PasswordResetPage
    reader: ImapVerificationCodeReader
    session: EmailSessionWorkflow
    registration_flow: EmailRegistrationWorkflow
    guard: RegistrationCleanupGuard
    reset_workflow: PasswordResetWorkflow
    original_service: str
    baseline_id: str
    cooldown_observed: bool = False
    password_rejections_proven: bool = False
    original_restore_attempted: bool = False
    request_started: float = 0
    verification_loaded_at: float = 0
    checkpoint: Any = None

    @property
    def issued_window(self) -> TimeWindow:
        """发码生效只能定位在发送操作与验证码页可见之间，不伪造服务端时间。"""

        return TimeWindow(self.request_started, self.verification_loaded_at)

    def issue_code(self, read: bool = True, double: bool = False) -> None:
        """输入完成后记录本轮只读游标和实际提交区间，双击也只匹配本轮新邮件。"""

        self.page.prepare_email(self.email)
        locator = self.page.submit_locator("email")
        self.page.reveal_auth_submit_button(locator)
        button = self.page.find_visible(locator)
        x, y = self.page.visible_tap_point(button)
        self.checkpoint = self.reader.checkpoint()
        self.request_started = monotonic()
        gesture = "mobile: doubleTap" if double else "mobile: tap"
        self.page.driver.execute_script(gesture, {"x": x, "y": y})
        self.page.wait_until_verification_loaded()
        self.verification_loaded_at = monotonic()
        if read:
            self.code = self.reader.wait_for_request_code(self.checkpoint)


@pytest.fixture()
def defer_email_verification() -> bool:
    """默认保持旧用例行为；异常矩阵可覆盖此夹具，在首次发码前注入异常。"""

    return False


@pytest.fixture()
def email_verification_context(
    flow_kind: str,
    request: pytest.FixtureRequest,
    global_auth_home_page,
    global_auth_data: dict[str, Any],
    settings,
    defer_email_verification,
) -> Generator[EmailVerificationContext, None, None]:
    """每次独立发码；提交密码的异常先恢复账号，再由外层夹具返回未登录欢迎页。"""

    data = global_auth_data.get(flow_kind, {})
    email = str(data.get("email", "")).strip()
    if not email:
        pytest.skip("本地文件缺少该认证流程的独占邮箱")
    if flow_kind == "registration" and any(
        email.casefold() == str(global_auth_data.get(section, {}).get("email", "")).casefold()
        for section in ("login", "password_reset")
    ):
        pytest.fail("注册专用邮箱必须与长期账号分离", pytrace=False)
    mail_data = (
        global_auth_data.get("verification_email", {})
        if flow_kind == "registration"
        else data.get("verification_email", {})
    )
    reader = ImapVerificationCodeReader(ImapVerificationSettings.from_mapping(mail_data))
    if reader.settings.address.casefold() != email.casefold():
        pytest.fail("当前流程邮箱与验证码收件人不一致", pytrace=False)
    driver = global_auth_home_page.driver
    session = EmailSessionWorkflow(driver, settings.ios.bundle_id)
    registration_flow = EmailRegistrationWorkflow(session, reader)
    reset_flow = PasswordResetWorkflow(driver, settings.ios.bundle_id, reader)
    original_service = str(data.get("original_password_keychain_service", ""))
    baseline = ""
    if flow_kind == "registration":
        registration_flow.cleanup_pending(email)
    else:
        if not original_service:
            pytest.skip("改密账号缺少原密码钥匙串服务名")
        reset_flow.recover_pending(email, original_service)
        baseline = reset_flow.verify_password_login(
            email, read_keychain_secret(original_service, email)
        )
    session.home.return_to_welcome(max_back_steps=10)
    session.home.tap_email_login()
    session.login.wait_until_loaded()
    if flow_kind == "registration":
        session.login.open_registration()
        page = registration_flow.registration
    else:
        session.login.open_password_reset()
        page = reset_flow.reset
    page.wait_until_loaded()
    context = EmailVerificationContext(
        flow_kind,
        email,
        "",
        page,
        reader,
        session,
        registration_flow,
        RegistrationCleanupGuard(email),
        reset_flow,
        original_service,
        baseline,
    )
    try:
        if defer_email_verification:
            yield context
            return
        read = (
            getattr(request.node, "originalname", "")
            != "test_global_verification_resend_and_accept"
        )
        context.issue_code(read=read)
        from mobile_ui.locators.loona.auth_locators import (
            PasswordResetLocators,
            RegistrationVerificationLocators,
        )

        resend = (
            RegistrationVerificationLocators.RESEND_BUTTON
            if flow_kind == "registration"
            else PasswordResetLocators.RESEND_BUTTON
        )
        context.cooldown_observed = not page.is_enabled(resend)
        yield context
    finally:
        try:
            context.guard.cleanup()
            if flow_kind == "password_reset" and read_keychain_secret(
                f"{original_service}-pending-reset", email, missing_ok=True
            ):
                if context.password_rejections_proven:
                    # 清除密码表单残留的导航状态，再用原密码实际重登核验同一用户。
                    driver.terminate_app(settings.ios.bundle_id)
                    driver.activate_app(settings.ios.bundle_id)
                    actual = reset_flow.verify_password_login(
                        email, read_keychain_secret(original_service, email)
                    )
                    if actual != baseline:
                        raise RuntimeError("密码表单校验后账号身份变化")
                    delete_keychain_secret(f"{original_service}-pending-reset", email)
                else:
                    record = read_keychain_secret(f"{original_service}-pending-reset", email)
                    if context.original_restore_attempted:
                        # 正文的恢复页面断言仍失败；这里只核验原密码是否已实际生效。
                        reset_flow.verify_original_for_cleanup(
                            email, original_service, baseline, record
                        )
                    else:
                        from mobile_ui.workflows.password_reset import PasswordResetRecoveryError

                        try:
                            reset_flow.recover_pending(email, original_service)
                        except PasswordResetRecoveryError:
                            reset_flow.verify_original_for_cleanup(
                                email, original_service, baseline, record
                            )
        except Exception:
            request.session.shouldstop = "认证账号恢复失败；保留本机恢复记录并停止后续UI"
            pytest.fail("认证测试账号恢复失败，后续UI已停止；未输出凭据", pytrace=False)
