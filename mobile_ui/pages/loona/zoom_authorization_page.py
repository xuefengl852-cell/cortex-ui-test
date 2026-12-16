from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from xml.etree import ElementTree as ET

from selenium.common.exceptions import StaleElementReferenceException, TimeoutException

from mobile_ui.core.input_verification import masked_input_matches
from mobile_ui.core.reporting import private_step
from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.data.oauth_catalog import provider_host_allowed
from mobile_ui.integrations.verification_email import VerificationCheckpoint
from mobile_ui.integrations.zoom_verification_email import ZoomVerificationCodeReader
from mobile_ui.locators.loona.zoom_authorization_locators import ZoomAuthorizationLocators as L
from mobile_ui.pages.base_page import BasePage
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage
from mobile_ui.pages.loona.google_authorization_page import GoogleAuthorizationPage
from mobile_ui.pages.loona.microsoft_authorization_page import MicrosoftAuthorizationPage


class ZoomAuthorizationPage(BasePage):
    """按专用账号配置使用 Zoom 邮箱登录或 Google 授权。"""

    def verify_origin(self) -> None:
        """提交凭据前确认 Zoom 官方域名，禁止向普通网页或系统密码框输入。"""

        browser = AuthorizationBrowserPage(self.driver)
        if not browser.is_open():
            raise AssertionError("Zoom 授权浏览器未打开，停止输入")
        browser.assert_foreground(springboard_timeout=10)
        browser.wait_until_provider_host(("zoom.us",), timeout=10)

    @contextmanager
    def native_surface(self) -> Iterator[None]:
        """读取 Zoom 的真实 Safari 授权页面，结束后恢复原会话查询与等待设置。"""

        self.verify_origin()
        current = self.driver.get_settings()
        original = {
            "defaultActiveApplication": current.get("defaultActiveApplication", "auto"),
            "boundElementsByIndex": current.get("boundElementsByIndex", False),
            "waitForIdleTimeout": current.get("waitForIdleTimeout", 10),
        }
        try:
            self.driver.update_settings(
                {
                    "defaultActiveApplication": "com.apple.SafariViewService",
                    "boundElementsByIndex": True,
                    "waitForIdleTimeout": 1,
                }
            )
            self.verify_origin()
            yield
        finally:
            self.driver.update_settings(original)

    def stage(self) -> str:
        """区分登录、回调、凭据拒绝与人工验证，不把页脚验证码说明当作挑战。"""

        root = ET.fromstring(self.driver.page_source)
        nodes = [e for e in root.iter() if e.get("visible") == "true"]
        names = {e.get("name", "") for e in nodes}
        text = "\n".join(names).casefold()
        if {"保存密码？", "安全储存密码，以便下次需要时自动填充。", "以后", "保存"} <= names:
            return "password_manager"
        if {"Cookie 设置", "接受所有 COOKIE"} <= names:
            return "cookie_notice"
        if "Loona Deskmate would like permission to:" in names and {"Allow", "Decline"} <= names:
            return "consent"
        if any(
            v in text
            for v in (
                "密码不正确",
                "密码错误",
                "incorrect password",
                "invalid password",
                "invalid email or password",
            )
        ):
            return "credentials_rejected"
        if any(
            v in names
            for v in (
                "证明您不是自动程序",
                "我不是机器人",
                "验证身份",
                "Verify your identity",
                "I'm not a robot",
            )
        ):
            return "human_verification"
        if any(v in text for v in ("输入验证码", "enter verification code", "验证您的身份")):
            return "human_verification"
        if "连接应用，让Loona Deskmate做得更多" in names:
            return "callback"
        if any(
            e.tag == "XCUIElementTypeSecureTextField" and e.get("name") == "密码" for e in nodes
        ):
            return "login"
        return "unknown"

    def observed_stage(self) -> str:
        """仅输出发生变化的授权阶段枚举，便于定位阻塞，不输出账号或网页内容。"""
        stage = self.stage()
        if stage != getattr(self, "_last_observed_stage", None):
            print(f"ZOOM_PROVIDER_STAGE {stage}", flush=True)
        self._last_observed_stage = stage
        return stage

    @private_step("使用本地专用账号单次登录 Zoom")
    def login_once(self, account: AgentAccount) -> str:
        """按已配置的登录方式提交一次，保留真实提供商阻塞状态。"""

        if account.service != "Zoom":
            raise ValueError("Zoom 页面不能接收其他服务账号")
        if account.account_type not in {"", "email", "google"}:
            raise ValueError("Zoom account_type 必须为 email 或 google")
        self.verify_origin()
        self.wait_until(lambda _: self.observed_stage() != "unknown", 60)
        if self.is_displayed(L.COOKIE_CLOSE, timeout=0.5):
            closes = self.find_all(L.COOKIE_CLOSE)
            if len(closes) != 1:
                raise AssertionError("Zoom 网页关闭按钮不唯一，停止操作")
            closes[0].click()
            self.wait_until(lambda _: self.observed_stage() not in {"unknown", "cookie_notice"}, 30)
        current = self.observed_stage()
        if current == "login":
            self.verify_origin()
            if account.account_type == "google":
                current = self._login_with_google(account)
            else:
                reader = (
                    ZoomVerificationCodeReader(account.verification_email)
                    if account.verification_email
                    else None
                )
                checkpoint = None
                if reader:
                    try:
                        checkpoint = reader.checkpoint()
                    except (RuntimeError, OSError):
                        print("ZOOM_EMAIL_READER_UNAVAILABLE", flush=True)
                self._submit_email_credentials(account)
                current = self._wait_after_email_submit()
                if current == "human_verification" and reader and checkpoint:
                    current = self._complete_configured_email_verification(
                        account, reader, checkpoint
                    )
        if current == "human_verification" and account.account_type != "google":
            current = self._wait_for_manual_verification()
        if current == "consent":
            return self._allow_consent(account)
        return current

    @private_step("在 Zoom 官方邮箱表单核验账号和密码后提交")
    def _submit_email_credentials(self, account: AgentAccount) -> None:
        """聚焦后重取字段，完整回读两个输入后才提交一次登录。"""

        with self.native_surface():
            self.find_hittable(L.EMAIL).click()
            self.find_visible(L.EMAIL).clear()
            self.find_visible(L.EMAIL).send_keys(account.username)
            if self.find_visible(L.EMAIL).get_attribute("value") != account.username:
                raise AssertionError("Zoom 配置账号未保留，停止提交")
            self.verify_origin()
            self.find_hittable(L.PASSWORD).click()
            self.find_visible(L.PASSWORD).clear()
            self.find_visible(L.PASSWORD).send_keys(account.password)
            try:
                self.wait_until(
                    lambda _: masked_input_matches(
                        self.find_visible(L.PASSWORD, timeout=1).get_attribute("value") or "",
                        account.password,
                    ),
                    timeout=4,
                )
            except TimeoutException:
                raise AssertionError("Zoom 密码输入未回读完整，尚未提交登录") from None
            self.verify_origin()
            if self.find_visible(L.EMAIL).get_attribute("value") != account.username:
                raise AssertionError("Zoom 登录账号在提交前发生变化")
            MicrosoftAuthorizationPage(self.driver).submit_button(L.LOGIN, native_click=True)

    def _wait_for_manual_verification(self) -> str:
        """只在显式启用时等待测试人员完成当前 Zoom 验证。"""

        wait_seconds = getattr(self.driver, "provider_verification_wait_seconds", 0)
        if type(wait_seconds) is not int or wait_seconds <= 0:
            return "human_verification"
        self.verify_origin()
        print("ZOOM_WAITING_FOR_MANUAL_VERIFICATION", flush=True)
        return self._wait_for_verification_result(wait_seconds)

    def _wait_for_verification_result(self, timeout: int) -> str:
        """识别验证码提交后的真实授权结果，到期时保留验证页状态。"""

        def completed(_: object) -> str | None:
            """只接受可验证的后续阶段，保留原有验证等待。"""

            stage = self.observed_stage()
            return stage if stage in {"consent", "callback", "credentials_rejected"} else None

        try:
            return self.wait_until(completed, timeout=timeout)
        except TimeoutException:
            return "human_verification"

    def _assert_email_code_recipient(self, account: AgentAccount) -> None:
        """核对 Zoom 邮件验证码页面显示的唯一完整收件地址。"""

        self.verify_origin()
        prompt = self.find_visible(L.EMAIL_CODE_PROMPT, timeout=5).get_attribute("name") or ""
        addresses = re.findall(r"[^()（）\s]+@[^()（）\s]+", prompt.casefold())
        if addresses != [account.username.casefold()]:
            raise AssertionError("Zoom 验证码收件地址与测试账号不一致")

    def _complete_configured_email_verification(
        self,
        account: AgentAccount,
        reader: ZoomVerificationCodeReader,
        checkpoint: VerificationCheckpoint,
    ) -> str:
        """用登录前游标读取官方邮件，页面和邮箱都匹配时续跑。"""

        with self.native_surface():
            if not self.is_displayed(L.EMAIL_CODE_PROMPT, timeout=3):
                return "human_verification"
            self._assert_email_code_recipient(account)
        try:
            code = reader.wait_for_request_code(checkpoint)
        except (RuntimeError, OSError):
            print("ZOOM_EMAIL_CODE_UNAVAILABLE", flush=True)
            return "human_verification"
        self._submit_email_code(account, code)
        print("ZOOM_EMAIL_CODE_SUBMITTED", flush=True)
        return self._wait_for_verification_result(60)

    @private_step("在 Zoom 官方邮箱验证页提交本次六位验证码")
    def _submit_email_code(self, account: AgentAccount, code: str) -> None:
        """逐框回读验证码，确保字段无冲突后只提交一次。"""

        if re.fullmatch(r"[0-9]{6}", code) is None:
            raise ValueError("Zoom 验证码须为六位数字")
        with self.native_surface():
            self._assert_email_code_recipient(account)
            for position, digit in enumerate(code, start=1):
                locator = L.code_digit(position)
                value = self.find_visible(locator).get_attribute("value") or ""
                if value and value != digit:
                    raise AssertionError("Zoom 验证码字段已有不同输入，停止提交")
                if not value:
                    self.find_hittable(locator).click()
                    self.find_visible(locator).send_keys(digit)
                if self.find_visible(locator).get_attribute("value") != digit:
                    raise AssertionError("Zoom 验证码未完整回读，停止提交")
            self._assert_email_code_recipient(account)
            if [
                self.find_visible(L.code_digit(position)).get_attribute("value")
                for position in range(1, 7)
            ] != list(code):
                raise AssertionError("Zoom 验证码在提交前发生变化")
            MicrosoftAuthorizationPage(self.driver).submit_button(
                L.VERIFY_EMAIL_CODE, native_click=True
            )

    def _wait_after_email_submit(self) -> str:
        """提交后仅关闭一次 iOS 保存密码提示，再读取真实的 Zoom 授权结果。"""

        def changed(_: object) -> str | None:
            """继续等待旧表单或加载页，识别真实后续提示。"""
            stage = self.observed_stage()
            return stage if stage not in {"login", "unknown"} else None

        stage = self.wait_until(changed, timeout=60)
        if stage != "password_manager":
            return stage

        AuthorizationBrowserPage(self.driver).assert_foreground()
        buttons = [
            button for button in self.find_all(L.SAVE_PASSWORD_LATER) if button.is_displayed()
        ]
        if len(buttons) != 1:
            raise AssertionError("Zoom 登录后的 iOS 保存密码提示没有唯一的以后按钮")
        buttons[0].click()
        self.wait_until(lambda _: self.observed_stage() != "password_manager", timeout=15)
        return self.wait_until(changed, timeout=60)

    @private_step("在 Zoom 授权页核验当前专用测试账号")
    def _verify_consent_account(self, email: str) -> None:
        """打开已走查的页头头像菜单核对完整邮箱，再返回当前授权卡片。"""

        self.verify_origin()
        title = self.find_visible(L.CONSENT_TITLE)
        dismiss_point = self.visible_tap_point(title)
        switch = self.find_visible(L.SWITCH_ACCOUNT).rect
        width, _ = self.get_window_size()
        right = switch["x"] + switch["width"]
        if not 60 <= width - right <= 100 or not 140 <= switch["y"] <= 220:
            raise AssertionError("Zoom 页头账户区域与已走查布局不符，停止点击")
        # 当前头像未暴露独立原生按钮，以相邻 Switch account 的实际区域定位头像中心。
        self.tap_coordinates(round(right + 33), round(switch["y"] + switch["height"] / 2))

        def visible_emails(_: object) -> set[str]:
            """仅读取账户弹层中的可见完整邮箱，排除正文和隐藏账号。"""

            root = ET.fromstring(self.driver.page_source)
            values = {
                (node.get("label") or node.get("name") or "").strip().casefold()
                for node in root.iter("XCUIElementTypeStaticText")
                if node.get("visible") == "true"
            }
            return {value for value in values if re.fullmatch(r"[^@\s]+@[^@\s]+", value)}

        if self.wait_until(visible_emails, timeout=10) != {email.casefold()}:
            raise AssertionError("Zoom 当前登录账号与专用测试邮箱不一致，停止授权")
        self.tap_coordinates(*dismiss_point)
        self.find_visible(L.CONSENT_TITLE)

    @private_step("确认 Loona Deskmate 的 Zoom 权限并等待真实回调")
    def _allow_consent(self, account: AgentAccount) -> str:
        """在官方域名、指定应用及测试账号都匹配时提交允许，保持共享权限选项原值。"""

        with self.native_surface():
            self.find_visible(L.CONSENT_TITLE)
            self.find_visible(L.CONSENT_DECLINE)
            self._verify_consent_account(account.username)
            self.verify_origin()
            self.find_visible(L.CONSENT_TITLE)
            self.find_hittable(L.CONSENT_ALLOW).click()
        return self.wait_until(
            lambda _: (
                result if (result := self.observed_stage()) not in {"consent", "unknown"} else None
            ),
            timeout=60,
        )

    def _login_with_google(self, account: AgentAccount) -> str:
        """进入明确的 Google 登录入口，再在已验证的 Google 页面使用凭据。"""

        with self.native_surface():
            self.scroll_until_visible(L.GOOGLE_LOGIN, max_swipes=4)

            def ready(_: object):
                """仅重取重绘中失效的按钮引用，未点击前核对唯一可用的官方入口。"""
                self.verify_origin()
                try:
                    buttons = [
                        button for button in self.find_all(L.GOOGLE_LOGIN) if button.is_displayed()
                    ]
                    if len(buttons) > 1:
                        raise AssertionError("Zoom 的 Google 登录入口不唯一，停止操作")
                    return buttons[0] if buttons and buttons[0].is_enabled() else None
                except StaleElementReferenceException:
                    return None

            # 只重试读取按钮；点击、凭据提交和授权确认不在重试循环内。
            self.wait_until(ready, timeout=20).click()
        browser = AuthorizationBrowserPage(self.driver)

        def transition(_: object) -> str | None:
            """复用SSO时可能直接回Zoom确认页；仍以已知客户端及后续身份核验为准。"""
            if not browser.is_open():
                return "callback"
            host = browser.current_host()
            if provider_host_allowed(host, ("google.com",)):
                return "google"
            if provider_host_allowed(host, ("zoom.us",)):
                try:
                    with self.native_surface():
                        stage = self.observed_stage()
                except AssertionError:
                    # Zoom快照之后可能已经跳往Google；重新核对真实官方域名，不能重点击入口。
                    if browser.is_open() and provider_host_allowed(
                        browser.current_host(), ("google.com",)
                    ):
                        return "google"
                    raise
                return (
                    stage
                    if stage in {"consent", "credentials_rejected", "human_verification"}
                    else None
                )
            if host:
                raise AssertionError("Zoom SSO跳转到未授权网站，停止输入")
            return None

        result = self.wait_until(transition, timeout=60)
        if result != "google":
            return result
        try:
            stage = GoogleAuthorizationPage(self.driver).sign_in(
                account.username, account.password, return_domains=("zoom.us",)
            )
        except AssertionError:
            # 进入Google步骤前若已完成缓存跳转，只接受真实Zoom确认页或已关闭浏览器。
            # Zoom确认仍由_allow_consent逐一核对客户端和完整测试邮箱。
            result = transition(None)
            if result not in {"consent", "callback"}:
                raise
            return result
        if stage != "returned":
            return stage
        # 提供商跳转成功只代表返回，业务流程仍会检查 Loona 卡片和账号身份。
        return self.wait_until(
            lambda _: (
                result if (result := self.observed_stage()) not in {"login", "unknown"} else None
            ),
            timeout=45,
        )
