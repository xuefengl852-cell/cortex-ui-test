from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

import allure
from selenium.common.exceptions import (
    NoSuchElementException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.remote.webelement import WebElement

from mobile_ui.core.reporting import private_step
from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.data.connection_state import connection_states
from mobile_ui.integrations.slack_verification_email import SlackConfirmationCodeReader
from mobile_ui.locators.loona.slack_authorization_locators import (
    SlackAuthorizationLocators as L,
)
from mobile_ui.pages.base_page import BasePage
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage
from mobile_ui.pages.loona.microsoft_authorization_page import MicrosoftAuthorizationPage


def slack_workspace_host(workspace: str) -> str:
    """只接受明确的HTTPS单工作区地址，不接受用户信息、端口、路径或相似域名。"""

    parsed = urlsplit(workspace)
    if (
        parsed.scheme != "https"
        or not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.slack\.com", parsed.netloc)
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Slack workspace必须是明确的HTTPS工作区地址")
    return parsed.netloc


class SlackAuthorizationPage(BasePage):
    """只登录指定Slack工作区；邮箱确认码可显式启用，CAPTCHA及未知权限页仍停止。"""

    @contextmanager
    def native_surface(self) -> Iterator[None]:
        """临时读取真实Safari授权页，退出必恢复自动识别，不启动或操作普通Safari。"""

        browser = AuthorizationBrowserPage(self.driver)
        if not browser.is_open():
            raise AssertionError("Slack授权浏览器未打开，停止输入")
        browser.wait_until_provider_host(("slack.com",), timeout=10)
        try:
            # iOS26下宿主App树可保留旧网页坐标；真机验证SafariViewService树与画面一致。
            self.driver.update_settings(
                {
                    "defaultActiveApplication": "com.apple.SafariViewService",
                    "boundElementsByIndex": True,
                }
            )
            browser.wait_until_provider_host(("slack.com",), timeout=10)
            yield
        finally:
            self.driver.update_settings(
                {"defaultActiveApplication": "auto", "boundElementsByIndex": False}
            )

    def stage(self) -> str:
        """只返回固定阶段，不把网页消失或验证码页面当成连接成功。"""

        # 系统保存密码弹窗会遮挡整个授权树；必须先识别，不能误判网页已关闭。
        native_root = ET.fromstring(self.driver.page_source)
        native_names = {e.get("name", "") for e in native_root.iter() if e.get("visible") == "true"}
        if {"保存密码？", "以后", "保存"} <= native_names:
            return "password_manager"
        if not AuthorizationBrowserPage(self.driver).is_open():
            return "browser_closed"
        with self.native_surface():
            root = ET.fromstring(self.driver.page_source)
        nodes = [e for e in root.iter() if e.get("visible") == "true"]
        names = {e.get("name", "") for e in nodes}
        all_names = {e.get("name", "") for e in root.iter()}
        text = "\n".join(names).casefold()
        if "保存密码？" in names:
            return "password_manager"
        if "允许 Loona Deskmate 访问 Slack" in names and "允许" in all_names:
            return "consent"
        expected_digits = {f"6 个中的第 {index} 位数字" for index in range(1, 7)}
        fields = {e.get("name", "") for e in nodes if e.tag == "XCUIElementTypeTextField"}
        if "我们无法识别此浏览器" in all_names and expected_digits <= fields:
            return "email_confirmation"
        if any(
            v in text for v in ("我们无法识别此浏览器", "6 位数字确认码", "人机验证", "验证身份")
        ):
            return "human_verification"
        if any(
            v in text for v in ("密码不正确", "密码错误", "incorrect password", "invalid password")
        ):
            return "credentials_rejected"
        if any(v in text for v in ("管理员批准", "admin approval", "approval required")):
            return "admin_approval"
        if {"xmark", "FillPasswordButton"} <= names:
            return "password_autofill"
        if "保存设定" in names and "Cookies 同意管理" in names:
            return "cookie_preferences"
        if names & {
            "Cookie 设置, 打开首选项中心对话框",
            "Cookie同意管理, 打开首选项中心对话框",
            "拒绝所有",
        }:
            return "cookie_notice"
        if any(
            e.tag == "XCUIElementTypeTextField" and e.get("name") == "输入工作区的 Slack 网址"
            for e in nodes
        ):
            return "workspace"
        if any(
            e.tag == "XCUIElementTypeSecureTextField" and e.get("name") == "密码" for e in nodes
        ):
            return "login"
        return "unknown"

    @private_step("输入本轮Slack邮箱确认码，不处理人机验证")
    def enter_email_confirmation(self, account: AgentAccount, code: str) -> None:
        """只向精确工作区及当前测试邮箱的新浏览器确认页填写6位码，不记录其内容。"""

        if not re.fullmatch(r"[0-9]{6}", code):
            raise ValueError("Slack邮箱确认码必须是6位数字")
        with self.native_surface():
            browser = AuthorizationBrowserPage(self.driver)
            if browser.current_host() != slack_workspace_host(account.workspace):
                raise AssertionError("Slack确认码页面工作区不匹配，停止输入")
            root = ET.fromstring(self.driver.page_source)
            visible = [e for e in root.iter() if e.get("visible") == "true"]
            names = {e.get("name", "") for e in visible}
            all_names = {e.get("name", "") for e in root.iter()}
            text = "\n".join(names).casefold()
            if "我们无法识别此浏览器" not in all_names or account.username.casefold() not in text:
                raise AssertionError("Slack确认码页面未匹配测试收件人，停止输入")
            for index, digit in enumerate(code, start=1):
                locator = L.confirmation_digit(index)
                field = self.find_visible(locator)
                field.click()
                field.send_keys(digit)
                # 最后一位可立即触发提交；前五位必须回读一致，不能默默漏掉首位。
                if index < 6:
                    self.wait_until(
                        lambda _, expected=digit, target=locator: (
                            self.find(target).get_attribute("value") == expected
                        ),
                        timeout=5,
                    )

    @private_step("仅允许Loona Deskmate访问配置的Slack测试工作区")
    def allow_configured_workspace(self, account: AgentAccount) -> None:
        """核验客户端标题、工作区域名和唯一允许按钮，不切换工作区或发送任何消息。"""

        with self.native_surface():
            if AuthorizationBrowserPage(self.driver).current_host() != slack_workspace_host(
                account.workspace
            ):
                raise AssertionError("Slack同意授权页面工作区不匹配，停止授权")
            self.find_visible(L.CONSENT_TITLE)
            buttons = self.find_all(L.ALLOW)
            if len(buttons) != 1 or not buttons[0].is_enabled():
                raise AssertionError("Slack允许按钮缺失、重复或不可用，停止授权")
            self.scroll_to_element(L.ALLOW)
            self.find_visible(L.ALLOW).click()

        def connected(_: object) -> bool:
            """回调后必须在被测前台读取完整卡片证据，不以授权网页关闭代替成功。"""

            capabilities = self.driver.capabilities
            target = capabilities.get("appium:bundleId") or capabilities.get("bundleId")
            if not isinstance(target, str) or self.active_bundle_id() != target:
                return False
            states = connection_states(self.driver.page_source)
            return bool(states and states.get("Slack", "").startswith("已连接/"))

        self.wait_until(connected, timeout=60)

    def prepare_form(self) -> str:
        """等待动态表单并关闭已知遮挡；不重复提交密码或操作未知页面。"""

        for _ in range(5):
            stage = self.stage()
            if stage == "unknown":

                def ready(_: object) -> str | None:
                    """域名先于正文加载时仅等待已知阶段，不猜测按钮或读取凭据。"""

                    current = self.stage()
                    return current if current != "unknown" else None

                try:
                    stage = self.wait_until(ready, timeout=30)
                except TimeoutException:
                    return "unknown"
            if stage not in {
                "password_autofill",
                "password_manager",
                "cookie_notice",
                "cookie_preferences",
            }:
                return stage
            if stage == "password_manager":
                capabilities = self.driver.capabilities
                target = capabilities.get("appium:bundleId") or capabilities.get("bundleId")
                if not isinstance(target, str) or self.active_bundle_id() != target:
                    raise AssertionError("保存密码弹窗不属于被测前台，停止点击")
                self.find_visible(L.LATER).click()
                self.wait_until(lambda _: self.stage() != "password_manager", timeout=15)
                continue
            with self.native_surface():
                if stage == "password_autofill":
                    self.find_visible(L.AUTOFILL_CLOSE).click()
                elif stage == "cookie_notice":
                    if self.is_displayed(L.COOKIE_REJECT_ALL, timeout=0.5):
                        control = L.COOKIE_REJECT_ALL
                    elif self._login_form_is_hittable():
                        return "login"
                    else:
                        control = L.COOKIE_SETTINGS
                    MicrosoftAuthorizationPage(self.driver).submit_button(control)
                else:
                    switches = list(
                        ET.fromstring(self.driver.page_source).iter("XCUIElementTypeSwitch")
                    )
                    if not switches or any(e.get("value") != "0" for e in switches):
                        return "unknown"
                    self.find_visible(L.COOKIE_SAVE).click()
        return "unknown"

    def _login_form_is_hittable(self) -> bool:
        """判定底部 Cookie 横幅是否仍允许安全操作上方的唯一登录表单。"""

        try:
            for locator in (L.EMAIL, L.PASSWORD, L.LOGIN):
                self.find_hittable(locator, timeout=0.5)
        except TimeoutException:
            return False
        return True

    def enter_login_password(self, account: AgentAccount) -> None:
        """验证密码框取得键盘焦点，输入后核对邮箱和密码掩码。"""

        self.hide_keyboard()
        self.scroll_until_visible(L.PASSWORD, max_swipes=3)
        password_field = self.find_hittable(L.PASSWORD)
        password_field.click()

        def active_field(element_type: str, name: str) -> WebElement | None:
            """从 iOS 的活动元素核对当前字段的类型和标签。"""

            try:
                active = self.driver.switch_to.active_element
                if active.tag_name == element_type and active.get_attribute("name") == name:
                    return active
            except (NoSuchElementException, StaleElementReferenceException):
                pass
            return None

        def focused_password(_: object) -> WebElement | None:
            """返回当前活动的安全密码框，给原生输入使用。"""

            return active_field("XCUIElementTypeSecureTextField", "密码")

        try:
            password_field = self.wait_until(focused_password, timeout=3)
        except TimeoutException:
            email = active_field("XCUIElementTypeTextField", "电子邮件地址")
            if email is None:
                raise AssertionError("Slack 密码框未取得键盘焦点，已停止输入") from None
            # Safari 网页点击可能保留邮箱焦点。按 Tab 后再次确认焦点，再输入密码。
            self.driver.execute_script(
                "mobile: keys", {"elementId": email.id, "keys": ["XCUIKeyboardKeyTab"]}
            )
            try:
                password_field = self.wait_until(focused_password, timeout=5)
            except TimeoutException:
                raise AssertionError("Slack 密码框未取得键盘焦点，已停止输入") from None

        existing = password_field.get_attribute("value") or ""
        if existing and existing != "密码":
            password_field.clear()
            try:
                password_field = self.wait_until(focused_password, timeout=5)
            except TimeoutException:
                raise AssertionError("Slack 清空密码后焦点改变，已停止输入") from None

        def validate_email() -> None:
            """邮箱在输入密码后须仍为原测试账号。"""

            email = self.find_visible(L.EMAIL)
            if (email.get_attribute("value") or "").casefold() != account.username.casefold():
                email.clear()
                raise AssertionError("Slack 邮箱框在密码输入期间发生变化，已清空并停止提交")

        mask = "•●*·∙⬤◦"
        observed = ""

        def password_input_matches(_: object) -> bool:
            """校验长度，兼容 iOS 在掩码旁短暂显示同一位置的真实字符。"""

            nonlocal observed
            observed = self.value_of(L.PASSWORD, timeout=1) or ""
            return len(observed) == len(account.password) and all(
                actual in mask or actual == expected
                for actual, expected in zip(observed, account.password, strict=True)
            )

        password_field.send_keys(account.password)
        validate_email()

        try:
            self.wait_until(password_input_matches, timeout=4)
        except TimeoutException:
            # 首次输入还未提交，清空安全字段后只重试一次。
            password_field = self.wait_until(focused_password, timeout=3)
            if observed and observed != "密码":
                password_field.clear()
                password_field = self.wait_until(focused_password, timeout=3)
            self.driver.execute_script(
                "mobile: keys", {"elementId": password_field.id, "keys": list(account.password)}
            )
            validate_email()
            try:
                self.wait_until(password_input_matches, timeout=5)
            except TimeoutException:
                allure.attach(
                    f"预期长度 {len(account.password)}，读取长度 {len(observed)}，"
                    f"掩码字符数 {sum(c in mask for c in observed)}",
                    name="Slack 密码输入校验",
                )
                raise AssertionError("Slack 密码框输入未通过校验，已停止提交") from None

    @private_step("输入 Slack 测试邮箱并回读完整地址")
    def _enter_login_email(self, account: AgentAccount) -> None:
        """重取重绘后的字段，确认邮箱完整后才能继续写入密码。"""

        for use_native_keys in (False, True):
            if AuthorizationBrowserPage(self.driver).current_host() != slack_workspace_host(
                account.workspace
            ):
                raise AssertionError("Slack 工作区与配置不一致，停止输入邮箱")
            self.find_hittable(L.EMAIL).click()
            self.find_visible(L.EMAIL).clear()
            field = self.find_visible(L.EMAIL)
            if use_native_keys:
                self.driver.execute_script(
                    "mobile: keys", {"elementId": field.id, "keys": list(account.username)}
                )
            else:
                field.send_keys(account.username)
            try:
                self.wait_until(
                    lambda _: (
                        (self.find_visible(L.EMAIL, timeout=1).get_attribute("value") or "")
                        .casefold()
                        == account.username.casefold()
                    ),
                    timeout=4,
                )
                return
            except TimeoutException:
                continue
        raise AssertionError("Slack 测试邮箱输入未完整保留，停止提交")

    @private_step("登录指定Slack测试工作区，按本地配置读取本轮邮箱确认码")
    def login_once(self, account: AgentAccount) -> str:
        """单次提交密码、收取本轮确认码并授权精确工作区；不处理CAPTCHA或使用旧码。"""

        if account.service != "Slack":
            raise ValueError("Slack页面不能接收其他服务账号")
        expected_host = slack_workspace_host(account.workspace)
        stage = self.prepare_form()
        if stage == "workspace":
            workspace = expected_host.split(".")[0]
            for attempt in range(2):
                with self.native_surface():
                    field = self.find_hittable(L.WORKSPACE)
                    field.click()
                    field.clear()
                    field.send_keys(workspace)
                    try:
                        self.wait_until(
                            lambda _: (
                                self.find_visible(L.WORKSPACE).get_attribute("value") == workspace
                            ),
                            timeout=5,
                        )
                        break
                    except TimeoutException:
                        if attempt:
                            raise AssertionError("Slack工作区输入未保留，停止提交") from None
                # Cookie可在表单出现后异步遮挡；仅重新准备公开工作区字段，不提交凭据。
                if self.prepare_form() != "workspace":
                    raise AssertionError("Slack工作区表单状态改变，停止提交")
            with self.native_surface():
                if self.find_visible(L.WORKSPACE).get_attribute("value") != workspace:
                    raise AssertionError("Slack工作区输入未保留，停止提交")
                MicrosoftAuthorizationPage(self.driver).submit_button(L.CONTINUE, native_click=True)
            self.wait_until(
                lambda _: AuthorizationBrowserPage(self.driver).current_host() == expected_host,
                timeout=60,
            )
            stage = self.prepare_form()
        if stage == "consent":
            self.allow_configured_workspace(account)
            return "callback"
        if stage != "login":
            return stage
        reader = None
        checkpoint = None
        if account.verification_email is not None:
            reader = SlackConfirmationCodeReader(account.verification_email)
            try:
                checkpoint = reader.checkpoint()
            except RuntimeError:
                return "email_reader_unavailable"
        with self.native_surface():
            if AuthorizationBrowserPage(self.driver).current_host() != expected_host:
                raise AssertionError("Slack工作区与配置不一致，停止输入凭据")
            self._enter_login_email(account)
            self.enter_login_password(account)
            MicrosoftAuthorizationPage(self.driver).submit_button(L.LOGIN, native_click=True)

        def left_login(_: object) -> bool:
            """登录刚提交时，仍可见的底部横幅不能表示表单已结束。"""

            stage = self.stage()
            if stage == "cookie_notice":
                with self.native_surface():
                    return not self._login_form_is_hittable()
            return stage not in {"unknown", "login"}

        self.wait_until(left_login, timeout=60)
        stage = self.prepare_form()
        if stage == "email_confirmation" and reader is not None and checkpoint is not None:
            try:
                code = reader.wait_for_code(checkpoint)
            except TimeoutError:
                return "email_confirmation_timeout"
            except RuntimeError:
                return "email_reader_unavailable"
            self.enter_email_confirmation(account, code)
            self.wait_until(
                lambda _: self.stage() not in {"unknown", "email_confirmation"}, timeout=60
            )
            stage = self.prepare_form()
        if stage == "consent":
            self.allow_configured_workspace(account)
            return "callback"
        if stage == "browser_closed":
            states = connection_states(self.driver.page_source)
            if states and states.get("Slack", "").startswith("已连接/"):
                return "callback"
        return stage
