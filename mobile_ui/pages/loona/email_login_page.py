from __future__ import annotations

import allure

from mobile_ui.core.auth_banner import prepare_auth_recognition
from mobile_ui.core.reporting import private_step
from mobile_ui.locators.loona import AuthCommonLocators, EmailLoginLocators
from mobile_ui.pages.loona.auth_base_page import AuthBasePage


class EmailLoginPage(AuthBasePage):
    """国际版 Loona 邮箱登录页面对象。"""

    def wait_until_loaded(self) -> EmailLoginPage:
        """等待邮箱登录页面加载完成并返回当前页面对象。"""

        self.wait_for_auth_page(lambda _: self.is_loaded())
        return self

    def is_loaded(self) -> bool:
        """判断登录标题、邮箱框、密码框和登录按钮是否均已显示。"""

        return (
            self.is_displayed(EmailLoginLocators.TITLE)
            and self.is_displayed(AuthCommonLocators.EMAIL_INPUT)
            and self.is_displayed(EmailLoginLocators.PASSWORD_INPUT)
            and self.is_displayed(EmailLoginLocators.LOGIN_BUTTON)
        )

    def wait_until_closed(self, timeout: float = 30) -> bool:
        """等待邮箱登录页消失，用于判断登录请求是否进入下一页面。"""

        return self.wait_until_gone(EmailLoginLocators.TITLE, timeout)

    @private_step("输入登录邮箱")
    def enter_email(self, email: str) -> None:
        """清空邮箱输入框并输入登录邮箱。"""

        self.enter_text(AuthCommonLocators.EMAIL_INPUT, email)

    @private_step("输入登录密码")
    def enter_password(self, password: str) -> None:
        """清空密码输入框并输入登录密码。"""

        locator = (
            EmailLoginLocators.PASSWORD_INPUT
            if self.is_password_masked()
            else EmailLoginLocators.VISIBLE_PASSWORD_INPUT
        )
        self.enter_text(locator, password)

    @allure.step("切换密码显示状态")
    def toggle_password_visibility(self) -> None:
        """点击密码输入框右侧的显示或隐藏按钮。"""

        if self.is_password_masked():
            self.tap(EmailLoginLocators.SHOW_PASSWORD_BUTTON)
        else:
            self.tap(EmailLoginLocators.HIDE_PASSWORD_BUTTON)

    def is_password_masked(self) -> bool:
        """根据 iOS 安全输入框判断登录密码当前是否被遮挡。"""

        return self.is_present(EmailLoginLocators.PASSWORD_INPUT)

    @allure.step("进入账户注册页面")
    def open_registration(self) -> None:
        """从邮箱登录页跳转到账户注册页。"""

        self.tap_auth_navigation(EmailLoginLocators.GO_TO_REGISTER_BUTTON)

    @allure.step("进入重置密码页面")
    def open_password_reset(self) -> None:
        """从邮箱登录页跳转到重置密码页。"""

        self.tap_auth_navigation(EmailLoginLocators.FORGOT_PASSWORD_BUTTON)

    @allure.step("提交邮箱登录表单")
    def submit(self, immediate_feedback: bool = False) -> None:
        """收起键盘并将被表单滚动遮住的登录按钮带回可见区，仅提交一次。"""

        if not immediate_feedback:
            self.submit_auth_form(EmailLoginLocators.LOGIN_BUTTON)
            return
        previous = self.driver.get_settings()
        self.driver.update_settings({"animationCoolOffTimeout": 0})
        try:
            self.submit_auth_form(EmailLoginLocators.LOGIN_BUTTON)
        finally:
            self.driver.update_settings(
                {
                    "animationCoolOffTimeout": previous.get("animationCoolOffTimeout", 2),
                }
            )

    @private_step("使用邮箱和密码登录")
    def login(
        self,
        email: str,
        password: str,
        accept_agreement: bool = True,
        *,
        expected_validation: str = "",
    ) -> None:
        """在键盘弹出前按需勾选协议，再填写凭据并提交。"""

        if expected_validation:
            prepare_auth_recognition()
        if accept_agreement:
            self.set_agreement(True)
        self.enter_email(email)
        self.enter_password(password)
        if expected_validation:
            self.submit(immediate_feedback=True)
            self.wait_for_validation(expected_validation)
        else:
            self.submit()
