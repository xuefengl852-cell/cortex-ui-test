from __future__ import annotations

from mobile_ui.core.auth_banner import AuthRequestFailed, request_failure_visible
from mobile_ui.core.auth_faults import auth_form_stage
from mobile_ui.core.reporting import private_step
from mobile_ui.data.auth_state import auth_account_unregistered, has_visible_validation
from mobile_ui.locators.loona import AuthCommonLocators, PasswordResetLocators
from mobile_ui.pages.loona.auth_base_page import AuthBasePage, UnregisteredEmailAccount


class PasswordResetPage(AuthBasePage):
    """国际版 Loona 重置密码页面对象。"""

    def wait_until_loaded(self) -> PasswordResetPage:
        """等待重置密码页面加载完成并返回当前页面对象。"""

        self.wait_for_auth_page(lambda _: self.is_loaded())
        return self

    def is_loaded(self) -> bool:
        """判断重置密码标题、邮箱输入框和下一步按钮是否均已显示。"""

        return (
            self.is_displayed(PasswordResetLocators.TITLE)
            and self.is_displayed(AuthCommonLocators.EMAIL_INPUT)
            and self.is_displayed(PasswordResetLocators.NEXT_BUTTON)
        )

    def wait_until_email_step_completed(self, timeout: float = 30) -> bool:
        """要求真实验证码阶段，不能把邮箱页上的同类输入框当作步骤完成。"""

        self.wait_until_verification_loaded(timeout)
        return True

    def wait_until_verification_loaded(self, timeout: float = 30) -> PasswordResetPage:
        """等待重置密码的验证码输入框和验证按钮均出现。"""

        def outcome(_: object) -> bool:
            """用单次快照同时识别验证码页和明确拒绝，避免把未注册误报为导航超时。"""

            source = self.driver.page_source
            if auth_account_unregistered(source):
                raise UnregisteredEmailAccount(
                    "当前环境提示专用改密邮箱尚未注册，未提交密码；请先确认账号与测试环境"
                )
            verified = auth_form_stage(source) == "verification" and has_visible_validation(
                source, "重置密码"
            )
            if not verified and request_failure_visible(self.driver):
                raise AuthRequestFailed("App重置发码显示请求失败，请重试；未进入验证码页")
            return verified

        self.wait_until(outcome, timeout)
        self.find_visible(PasswordResetLocators.VERIFICATION_DESCRIPTION, timeout)
        self.find_visible(PasswordResetLocators.CODE_INPUT, timeout)
        self.find_visible(PasswordResetLocators.VERIFY_BUTTON, timeout)
        return self

    def is_verification_loaded(self) -> bool:
        """判断当前是否处于重置密码验证码步骤。"""

        return self.is_displayed(PasswordResetLocators.CODE_INPUT) and self.is_displayed(
            PasswordResetLocators.VERIFY_BUTTON
        )

    def wait_until_password_loaded(self, timeout: float = 30) -> PasswordResetPage:
        """等待重置密码的密码设置页及两个密码输入框出现。"""

        self.find_visible(PasswordResetLocators.PASSWORD_TITLE, timeout)
        self.find_visible(PasswordResetLocators.PASSWORD_INPUT, timeout)
        self.find_visible(PasswordResetLocators.CONFIRM_PASSWORD_INPUT, timeout)
        return self

    def is_password_loaded(self) -> bool:
        """判断当前是否处于新密码设置步骤。"""

        return self.is_displayed(PasswordResetLocators.PASSWORD_TITLE) and self.is_displayed(
            PasswordResetLocators.CONFIRM_BUTTON
        )

    def wait_until_resend_available(self, timeout: float = 45) -> None:
        """只等待当前重置验证码页的重发按钮变为可用，不跳过冷却。"""

        self.wait_until_verification_loaded()
        self.wait_until(lambda _: self.is_enabled(PasswordResetLocators.RESEND_BUTTON), timeout)

    def request_resend(self) -> None:
        """在调用方记录新游标后重发一次验证码，不自动重复提交。"""

        if not self.is_enabled(PasswordResetLocators.RESEND_BUTTON):
            raise RuntimeError("重置验证码仍在冷却，禁止重发")
        self.find_visible(PasswordResetLocators.RESEND_BUTTON).click()

    @private_step("输入需要重置密码的邮箱")
    def enter_email(self, email: str) -> None:
        """清空邮箱输入框并输入已注册邮箱。"""

        self.enter_text(AuthCommonLocators.EMAIL_INPUT, email)

    @private_step("提交重置密码邮箱")
    def submit_email(self, email: str | None = None, accept_agreement: bool = True) -> None:
        """按需填写邮箱和勾选协议，然后提交重置密码第一步。"""

        if email is not None:
            self.enter_email(email)
            self.hide_keyboard()
        if accept_agreement:
            self.set_agreement(True)
        self.submit_auth_form(PasswordResetLocators.NEXT_BUTTON)

    def prepare_email(self, email: str) -> None:
        """仅准备邮箱和协议，不触发发码，供异常注入与请求区间计时使用。"""

        self.enter_email(email)
        self.hide_keyboard()
        self.set_agreement(True)

    def verification_input_locator(self):
        """返回验证码输入定位器，供计时测试在等待前预填，不泄漏验证码。"""

        return PasswordResetLocators.CODE_INPUT

    def submit_locator(self, stage: str):
        """按流程阶段提供提交按钮，不在测试层散落页面定位值。"""

        return {
            "email": PasswordResetLocators.NEXT_BUTTON,
            "verification": PasswordResetLocators.VERIFY_BUTTON,
            "password": PasswordResetLocators.CONFIRM_BUTTON,
        }[stage]

    @private_step("提交重置密码验证码")
    def submit_verification_code(self, verification_code: str) -> None:
        """输入邮箱收到的验证码，收起键盘并点击验证按钮可见区域。"""

        self.enter_auth_verification_code(PasswordResetLocators.CODE_INPUT, verification_code)
        self.submit_auth_form(PasswordResetLocators.VERIFY_BUTTON)

    @private_step("提交重置后的新密码")
    def submit_new_password(self, password: str) -> None:
        """在两次密码输入框中填写相同的新密码并确认。"""

        self.enter_password_pair(password, password)
        self.confirm_password_form()

    @private_step("分别填写重置密码及确认密码")
    def enter_password_pair(self, password: str, confirmation: str) -> None:
        """独立填写新密码和确认值，支持校验不一致且不把密码记录到报告。"""

        self.enter_auth_password_pair(
            PasswordResetLocators.PASSWORD_INPUT,
            PasswordResetLocators.CONFIRM_PASSWORD_INPUT,
            password,
            confirmation,
        )

    @private_step("确认当前重置密码表单")
    def confirm_password_form(self) -> None:
        """只提交已填写的密码表单，不自行重试或改写测试密码。"""

        self.submit_auth_form(PasswordResetLocators.CONFIRM_BUTTON)
