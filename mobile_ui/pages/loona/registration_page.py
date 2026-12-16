from __future__ import annotations

import allure

from mobile_ui.core.auth_banner import (
    RegistrationEmailUnavailable,
    request_failure_visible,
    sample_request_failure,
)
from mobile_ui.core.auth_faults import auth_form_stage
from mobile_ui.core.reporting import private_step
from mobile_ui.data.auth_state import has_visible_validation
from mobile_ui.locators.loona import (
    AuthCommonLocators,
    RegistrationLocators,
    RegistrationPasswordLocators,
    RegistrationVerificationLocators,
)
from mobile_ui.pages.loona.auth_base_page import AuthBasePage


class RegistrationPage(AuthBasePage):
    """国际版 Loona 邮箱账户注册页面对象。"""

    def wait_until_loaded(self) -> RegistrationPage:
        """等待账户注册页面加载完成并返回当前页面对象。"""

        self.wait_for_auth_page(lambda _: self.is_loaded())
        return self

    def is_loaded(self) -> bool:
        """判断注册标题、邮箱输入框和下一步按钮是否均已显示。"""

        return (
            self.is_displayed(RegistrationLocators.TITLE)
            and self.is_displayed(AuthCommonLocators.EMAIL_INPUT)
            and self.is_displayed(RegistrationLocators.NEXT_BUTTON)
        )

    def wait_until_email_step_completed(self, timeout: float = 30) -> bool:
        """要求实际进入验证码步骤，错误条或未知页不能仅凭旧标题消失被判成功。"""

        self.wait_until_verification_loaded(timeout)
        return True

    def wait_until_verification_loaded(self, timeout: float = 30) -> RegistrationPage:
        """等待真实验证码页，顶部请求失败提示即使未进入AX树也明确报告。"""

        if getattr(self, "_email_failure_probe_pending", False):
            self._email_failure_probe_pending = False
            if sample_request_failure(self.driver):
                raise RegistrationEmailUnavailable(
                    "App注册发码显示请求失败，请重试；未进入验证码页，后续创建受阻"
                )

        def outcome(_: object) -> bool:
            """同一快照核验阶段和标题，视觉错误条不作为成功导航证据。"""
            source = self.driver.page_source
            if auth_form_stage(source) == "verification" and has_visible_validation(
                source, "账户验证"
            ):
                return True
            if request_failure_visible(self.driver):
                raise RegistrationEmailUnavailable(
                    "App注册发码显示请求失败，请重试；未进入验证码页，后续创建受阻"
                )
            return False

        self.wait_until(outcome, timeout)
        self.find_visible(RegistrationVerificationLocators.TITLE, timeout)
        self.find_visible(RegistrationVerificationLocators.CODE_INPUT, timeout)
        return self

    def is_verification_loaded(self) -> bool:
        """判断验证码标题、输入框和验证按钮是否均已显示。"""

        return (
            self.is_displayed(RegistrationVerificationLocators.TITLE)
            and self.is_displayed(RegistrationVerificationLocators.CODE_INPUT)
            and self.is_displayed(RegistrationVerificationLocators.VERIFY_BUTTON)
        )

    def wait_until_verification_completed(self, timeout: float = 30) -> bool:
        """等待账户验证页面消失，用于判断验证码提交是否成功。"""

        return self.wait_until_gone(RegistrationVerificationLocators.TITLE, timeout)

    def wait_until_password_loaded(self, timeout: float = 30) -> RegistrationPage:
        """等待密码设置页面及两个密码输入框加载完成。"""

        self.find_visible(RegistrationPasswordLocators.TITLE, timeout)
        self.find_visible(RegistrationPasswordLocators.PASSWORD_INPUT, timeout)
        self.find_visible(RegistrationPasswordLocators.CONFIRM_PASSWORD_INPUT, timeout)
        return self

    def is_password_loaded(self) -> bool:
        """判断密码设置标题、输入框和确认按钮是否均已显示。"""

        return (
            self.is_displayed(RegistrationPasswordLocators.TITLE)
            and self.is_displayed(RegistrationPasswordLocators.PASSWORD_INPUT)
            and self.is_displayed(RegistrationPasswordLocators.CONFIRM_PASSWORD_INPUT)
            and self.is_displayed(RegistrationPasswordLocators.CONFIRM_BUTTON)
        )

    def wait_until_password_completed(self, timeout: float = 30) -> bool:
        """等待密码设置页面消失，用于判断注册提交是否完成。"""

        return self.wait_until_gone(RegistrationPasswordLocators.TITLE, timeout)

    def wait_until_resend_available(self, timeout: float = 45) -> None:
        """等待本页重发按钮真实可用，不绕过倒计时或连续请求验证码。"""

        self.wait_until_verification_loaded()
        self.wait_until(
            lambda _: self.is_enabled(RegistrationVerificationLocators.RESEND_BUTTON), timeout
        )

    def request_resend(self) -> None:
        """只在按钮已可用时点击重发；调用者须在点击前建立新的邮箱游标。"""

        if not self.is_enabled(RegistrationVerificationLocators.RESEND_BUTTON):
            raise RuntimeError("注册验证码仍在冷却，禁止重发")
        self.find_visible(RegistrationVerificationLocators.RESEND_BUTTON).click()

    @private_step("输入注册邮箱")
    def enter_email(self, email: str) -> None:
        """清空邮箱输入框并输入待注册邮箱。"""

        self.enter_text(AuthCommonLocators.EMAIL_INPUT, email)

    @allure.step("返回邮箱登录页面")
    def open_login(self) -> None:
        """点击已有账号入口并返回邮箱登录页。"""

        self.tap_auth_navigation(RegistrationLocators.GO_TO_LOGIN_BUTTON)

    @private_step("提交注册邮箱")
    def submit_email(self, email: str | None = None, accept_agreement: bool = True) -> None:
        """按需填写邮箱和勾选协议，然后提交注册第一步。"""

        if email is not None:
            self.enter_email(email)
            self.hide_keyboard()
        if accept_agreement:
            self.set_agreement(True)
        self.submit_auth_form(RegistrationLocators.NEXT_BUTTON)
        self._email_failure_probe_pending = True

    def prepare_email(self, email: str) -> None:
        """仅准备邮箱和协议，不发请求，供故障注入及准确的发码计时使用。"""

        self.enter_email(email)
        self.hide_keyboard()
        self.set_agreement(True)

    def verification_input_locator(self):
        """提供当前验证码框定位器，测试编排不硬编码页面元素。"""

        return RegistrationVerificationLocators.CODE_INPUT

    def submit_locator(self, stage: str):
        """按明确流程阶段返回提交按钮，未知阶段拒绝，避免点击到其他页面。"""

        return {
            "email": RegistrationLocators.NEXT_BUTTON,
            "verification": RegistrationVerificationLocators.VERIFY_BUTTON,
            "password": RegistrationPasswordLocators.CONFIRM_BUTTON,
        }[stage]

    @private_step("输入注册验证码")
    def enter_verification_code(self, verification_code: str) -> None:
        """清空验证码输入框并输入通过邮箱自动获取的验证码。"""

        self.enter_auth_verification_code(
            RegistrationVerificationLocators.CODE_INPUT, verification_code
        )

    @private_step("提交注册验证码")
    def submit_verification_code(self, verification_code: str) -> None:
        """输入验证码并点击验证按钮。"""

        self.enter_verification_code(verification_code)
        self.submit_auth_form(RegistrationVerificationLocators.VERIFY_BUTTON)

    @private_step("设置注册密码")
    def enter_password(self, password: str) -> None:
        """在密码和确认密码输入框中输入同一个 Loona 账号密码。"""

        self.enter_password_pair(password, password)

    @private_step("分别填写注册密码及确认密码")
    def enter_password_pair(self, password: str, confirmation: str) -> None:
        """独立填写两个密码框以覆盖空值、边界和不一致，不向报告传递密码。"""

        self.enter_auth_password_pair(
            RegistrationPasswordLocators.PASSWORD_INPUT,
            RegistrationPasswordLocators.CONFIRM_PASSWORD_INPUT,
            password,
            confirmation,
        )

    @private_step("确认当前注册密码表单")
    def confirm_password_form(self) -> None:
        """只点击确认按钮，供独立设置密码与确认密码的校验场景使用。"""

        self.submit_auth_form(RegistrationPasswordLocators.CONFIRM_BUTTON)

    @private_step("提交注册密码")
    def submit_password(self, password: str) -> None:
        """填写两次注册密码并点击确认按钮。"""

        self.enter_password(password)
        self.confirm_password_form()
