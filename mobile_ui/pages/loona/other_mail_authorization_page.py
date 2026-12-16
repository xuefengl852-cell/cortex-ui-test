from __future__ import annotations

import json
from xml.etree import ElementTree as ET

import allure
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.actions.pointer_input import PointerInput

from mobile_ui.core.input_verification import masked_input_matches
from mobile_ui.core.reporting import private_step
from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.locators.loona.other_mail_authorization_locators import (
    OtherMailAuthorizationLocators as L,
)
from mobile_ui.pages.base_page import BasePage
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage


class OtherMailAuthorizationPage(BasePage):
    """在 Loona 官方表单通过客户端授权码绑定其他邮箱。"""

    DOMAINS = ("api.loonadm.com",)

    def verify_origin(self) -> None:
        """输入前核验真实浏览器、官方域名和专用邮箱表单。"""

        browser = AuthorizationBrowserPage(self.driver)
        if not browser.is_open():
            raise AssertionError("邮箱授权浏览器未打开，停止输入")
        browser.assert_foreground()
        browser.wait_until_provider_host(self.DOMAINS, timeout=15)
        if browser.current_host() != "api.loonadm.com":
            raise AssertionError("邮箱表单主机未精确匹配，停止输入")
        self.find_visible(L.TITLE)

    def ensure_auto_detection(self) -> None:
        """保持自动识别模式，以手动服务器字段未展开作为结构证据。"""

        control = self.find_visible(L.AUTO_MODE)
        # 该 HTML switch 没有原生 value；关闭时会展开额外的服务器文本框。
        if len(self.find_all(L.EMAIL)) > 1:
            control.click()
        self.wait_until(lambda _: len(self.find_all(L.EMAIL)) == 1, timeout=10)
        if len(self.find_all(L.CLIENT_CODE)) != 1:
            raise AssertionError("邮箱自动识别表单结构异常，停止输入授权码")

    def dismiss_password_suggestion(self, timeout: float = 0.5) -> None:
        """仅关闭已识别的系统强密码建议，不生成或替换测试邮箱授权码。"""

        if self.is_displayed(L.STRONG_PASSWORD_TITLE, timeout=timeout):
            self.find_visible(L.STRONG_PASSWORD_CLOSE).click()
            self.wait_until_gone(L.STRONG_PASSWORD_TITLE, timeout=10)

    @staticmethod
    def client_code_matches(actual: str, expected: str) -> bool:
        """核对完整长度及可见字符，兼容 iOS 对密码逐字掩码，返回值不含凭据。"""

        return masked_input_matches(actual, expected)

    @private_step("重新聚焦授权码字段并逐字输入，回读完整后才继续")
    def fill_client_code(self, account: AgentAccount) -> None:
        """只在提交前重试填写一次，避免强密码弹层截断输入，不重复发起认证。"""

        if not account.password:
            raise ValueError("邮箱客户端授权码未配置")
        for _ in range(2):
            self.verify_origin()
            self.find_visible(L.CLIENT_CODE).click()
            self.dismiss_password_suggestion(timeout=2)
            code = self.find_visible(L.CLIENT_CODE)
            code.click()
            code.clear()

            def code_value() -> str:
                """复用当前字段回读确认，网页重建字段时重新定位，不额外点击改变光标。"""

                nonlocal code
                try:
                    return code.get_attribute("value") or ""
                except StaleElementReferenceException:
                    code = self.find_visible(L.CLIENT_CODE)
                    return code.get_attribute("value") or ""

            complete = True
            for index, char in enumerate(account.password):
                prefix = account.password[: index + 1]
                accepted = False
                for _ in range(2):
                    AuthorizationBrowserPage(self.driver).assert_foreground()
                    # 连续输入时保持光标，逐字重新点击会把光标移入现有掩码文本。
                    try:
                        code.send_keys(char)
                    except StaleElementReferenceException:
                        code = self.find_visible(L.CLIENT_CODE)
                        # 写入结果不明时只读确认，不能直接重发同一个字符。
                    if index == 0:
                        self.dismiss_password_suggestion(timeout=2)
                    try:
                        self.wait_until(
                            lambda _, expected_prefix=prefix: self.client_code_matches(
                                code_value(),
                                expected_prefix,
                            ),
                            timeout=4,
                        )
                    except TimeoutException:
                        actual = code_value()
                        # 仅在当前按键确实未写入时补该字符，避免重复字符形成错误授权码。
                        if not self.client_code_matches(actual, account.password[:index]):
                            break
                    else:
                        accepted = True
                        break
                if not accepted:
                    complete = False
                    break
            if complete:
                return
        raise AssertionError("邮箱客户端授权码输入不完整，已停止且未提交连接表单")

    def stage(self) -> str | None:
        """只返回真实回调或明确连接拒绝，不将加载、空白及表单当作成功。"""

        if not AuthorizationBrowserPage(self.driver).is_open():
            return "callback"
        labels = [
            node.get("name", "")
            for node in ET.fromstring(self.driver.page_source).iter("XCUIElementTypeStaticText")
            if node.get("visible") == "true"
        ]
        if any(
            label.startswith(("连接失败", "邮箱连接失败", "认证失败"))
            or "授权码或密码不正确" in label
            for label in labels
        ):
            return "connection_rejected"
        return None

    def dismiss_save_password(self) -> None:
        """在恢复 App 控件树后选择本次不保存，不改系统密码库设置。"""

        if self.is_displayed(L.SAVE_PASSWORD_TITLE, timeout=3):
            self.find_visible(L.SAVE_PASSWORD_LATER).click()
            self.wait_until_gone(L.SAVE_PASSWORD_TITLE, timeout=15)

    def keyboard_visible(self) -> bool:
        """读取当前控件树中的可见键盘，避免网页字段焦点导致遮挡。"""

        return any(
            node.get("visible") == "true"
            for node in ET.fromstring(self.driver.page_source).iter("XCUIElementTypeKeyboard")
        )

    def submit_form(self, *, retry: bool = False) -> None:
        """收起键盘并等待连接按钮位置稳定，按真实可点击区域提交一次。"""

        control = L.RETRY if retry else L.CONNECT
        if retry:
            self.find_visible(L.AUTH_ERROR)
        if self.keyboard_visible():
            if self.is_displayed(L.KEYBOARD_DONE, timeout=0.5):
                self.find_visible(L.KEYBOARD_DONE).click()
            if self.keyboard_visible():
                self.tap_visible_area(L.TITLE)
            if self.keyboard_visible():
                self.hide_keyboard()
            self.wait_until_not(lambda _: self.keyboard_visible(), timeout=8)
        width, height = self.get_window_size()
        self.driver.swipe(
            round(width * 0.46),
            round(height * 0.65),
            round(width * 0.46),
            round(height * 0.34),
            550,
        )
        previous = None

        def settled_point(_):
            """连续两次读取同一按钮位置，排除收键盘和滚动后的旧视口。"""
            nonlocal previous
            point = self.visible_tap_point(self.find_hittable(control))
            stable = point == previous
            previous = point
            return point if stable else None

        x, y = self.wait_until(settled_point, timeout=10)
        self.verify_origin()
        if self.keyboard_visible():
            raise AssertionError("邮箱连接按钮被键盘遮挡，停止提交")
        actions = ActionBuilder(self.driver, mouse=PointerInput("touch", "mail-connect"))
        actions.pointer_action.move_to_location(x, y)
        actions.pointer_action.pointer_down()
        actions.pointer_action.pause(0.12)
        actions.pointer_action.pointer_up()
        actions.perform()

    def attach_form_diagnostics(self, account: AgentAccount) -> None:
        """仅记录超时页面的固定状态和身份匹配布尔值，不保存字段内容或截图。"""

        diagnostic = {
            "keyboard_visible": self.keyboard_visible(),
            "browser_open": AuthorizationBrowserPage(self.driver).is_open(),
            "connect_button_visible": self.is_displayed(L.CONNECT, timeout=0.5),
            "strong_password_suggestion": self.is_displayed(L.STRONG_PASSWORD_TITLE, timeout=0.5),
        }
        fields = self.find_all(L.EMAIL)
        diagnostic["email_matches"] = (
            len(fields) == 1 and fields[0].get_attribute("value") == account.username
        )
        allure.attach(
            json.dumps(diagnostic), "其他邮箱提交状态（布尔值）", allure.attachment_type.JSON
        )

    @private_step("使用专用测试邮箱及钥匙串授权码自动识别并连接")
    def login_once(self, account: AgentAccount) -> str:
        """提交自动识别表单，业务工作流仍须核验 Loona 卡片和完整邮箱。"""

        if account.service != "其他邮箱" or account.account_type != "auto":
            raise ValueError("其他邮箱需要显式配置 account_type 为 auto")
        browser = AuthorizationBrowserPage(self.driver)
        with browser.native_surface(self.DOMAINS):
            self.verify_origin()
            self.ensure_auto_detection()
            email = self.find_visible(L.EMAIL)
            email.click()
            email.clear()
            email.send_keys(account.username)
            self.verify_origin()
            self.fill_client_code(account)
            if self.find_visible(L.EMAIL).get_attribute("value") != account.username:
                raise AssertionError("邮箱表单未保留预期测试身份，停止提交")
            self.submit_form()
            try:
                result = self.wait_until(lambda _: self.stage(), timeout=90)
            except TimeoutException:
                try:
                    self.attach_form_diagnostics(account)
                except Exception:
                    pass
                raise
            if result == "connection_rejected":
                raise AssertionError("其他邮箱自动识别连接被服务端拒绝，未完成绑定")
        self.dismiss_save_password()
        return result
