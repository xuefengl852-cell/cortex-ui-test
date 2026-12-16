from __future__ import annotations

from xml.etree import ElementTree as ET

from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import TimeoutException

from mobile_ui.core.input_verification import masked_input_matches
from mobile_ui.core.reporting import private_step
from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.data.oauth_catalog import MICROSOFT_AUTH_DOMAINS
from mobile_ui.locators.loona.microsoft_authorization_locators import (
    MicrosoftAuthorizationLocators as L,
)
from mobile_ui.pages.base_page import BasePage
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage


class MicrosoftAuthorizationPage(BasePage):
    """Microsoft 单次凭据提交及明确阻塞检测，不修改密码、不绕过人工验证。"""

    def verify_origin(self) -> None:
        """每次输入凭据前确认系统浏览器和官方 Microsoft 登录域名。"""

        browser = AuthorizationBrowserPage(self.driver)
        if not browser.is_open():
            raise AssertionError("Microsoft 授权浏览器未打开，停止输入")
        browser.wait_until_provider_host(MICROSOFT_AUTH_DOMAINS, timeout=10)

    def stage(self) -> str:
        """仅返回阶段枚举，绝不向调用者暴露网页、邮箱、密码或令牌。"""

        root = ET.fromstring(self.driver.page_source)
        visible = [e for e in root.iter() if e.get("visible") == "true"]
        text = "\n".join(e.get("name", "") for e in visible if e.tag == "XCUIElementTypeStaticText")
        buttons = {e.get("name", "") for e in visible if e.tag == "XCUIElementTypeButton"}
        if "更新密码？" in text:
            return "password_manager"
        if any(
            value in text
            for value in (
                "帐户或密码不正确",
                "Your account or password is incorrect",
                "密码不正确",
                "密码错误",
                "incorrect password",
            )
        ):
            return "credentials_rejected"
        if any(v in text for v in ("需要管理员批准", "Need admin approval", "管理员审批")):
            return "admin_approval"
        if any(
            v in text
            for v in (
                "验证身份",
                "批准登录请求",
                "验证你的身份",
                "证明你不是机器人",
                "Verify your identity",
            )
        ):
            return "human_verification"
        if "选择帐户" in text:
            return "account_picker"
        if (
            ("保持登录状态" in text or "Stay signed in" in text)
            and ({"是", "否"} <= buttons or {"Yes", "No"} <= buttons)
            and not any(e.tag == "XCUIElementTypeSecureTextField" for e in visible)
        ):
            return "stay_signed_in"
        if ("Loona Deskmate" in text or "LoonaDeskmate" in text) and any(
            value in text for value in ("请求的权限", "Permissions requested")
        ):
            return "consent"
        if any(e.tag == "XCUIElementTypeSecureTextField" for e in visible):
            return "password"
        if any(
            e.tag == "XCUIElementTypeTextField" and e.get("name") in L.EMAIL_NAMES for e in visible
        ):
            return "email"
        if any(e.get("name") == "连接应用，让Loona Deskmate做得更多" for e in visible):
            return "callback"
        return "unknown"

    def observed_stage(self) -> str:
        """授权页存在时读取真实Safari树，关闭后恢复自动识别Loona回调。"""
        browser = AuthorizationBrowserPage(self.driver)
        if browser.is_open():
            with browser.native_surface(MICROSOFT_AUTH_DOMAINS):
                stage = self.stage()
        else:
            stage = self.stage()
        if stage != getattr(self, "_last_observed_stage", None):
            print(f"MICROSOFT_PROVIDER_STAGE {stage}", flush=True)
        self._last_observed_stage = stage
        return stage

    def submit_button(self, locator: tuple[str, str], *, native_click: bool = False) -> None:
        """收起实际键盘再提交网页，不调用系统已存密码建议。"""

        if self.is_present(L.KEYBOARD, timeout=0.5):
            if self.is_displayed(L.DONE, timeout=0.5):
                self.tap_visible_area(L.DONE)
                self.wait_until_gone(L.KEYBOARD, timeout=5)
            elif not self.hide_keyboard():
                raise AssertionError("授权键盘未收起，停止提交")
        if native_click:
            self.find_hittable(locator).click()
        else:
            self.tap_visible_area(locator)

    def wait_after_submit(self, excluded: str, timeout: float = 60) -> str:
        """等待页面真正改变，处理保存密码提示但不确认或修改系统密码库。"""

        def changed(_: object) -> str | None:
            """排除正在加载及上一步残留页面，人工验证或拒绝直接返回阻塞。"""

            stage = self.observed_stage()
            if stage == "password_manager":
                self.find_visible((AppiumBy.ACCESSIBILITY_ID, "以后")).click()
                return None
            return stage if stage not in {excluded, "unknown"} else None

        try:
            return self.wait_until(changed, timeout)
        except TimeoutException:
            stage = getattr(self, "_last_observed_stage", "unknown")
            raise TimeoutException(f"Microsoft提交后等待阶段变化超时，最后阶段：{stage}") from None

    def finish_signed_in(self, stage: str, account: AgentAccount) -> str:
        """仅处理同一身份的官方保持登录和Loona用户授权，不授予组织级同意。"""
        browser = AuthorizationBrowserPage(self.driver)
        for _ in range(3):
            if stage not in {"stay_signed_in", "consent"}:
                return stage
            # 官方页面可能在检测到提示后自动回调；关闭后不再查找或点击旧网页按钮。
            if not browser.is_open():
                return self.wait_until(
                    lambda _: "callback" if self.stage() == "callback" else None, timeout=20
                )
            try:
                stage = self._confirm_signed_in_prompt(stage, account)
            except AssertionError:
                if browser.is_open():
                    raise
                return self.wait_until(
                    lambda _: "callback" if self.stage() == "callback" else None, timeout=20
                )
        raise AssertionError("Microsoft授权流程超过已支持步骤，停止操作")

    def _confirm_signed_in_prompt(self, stage: str, account: AgentAccount) -> str:
        """在仍存在的官方弹层核对身份并选择唯一按钮，随后重新观察真实阶段。"""
        with AuthorizationBrowserPage(self.driver).native_surface(MICROSOFT_AUTH_DOMAINS):
            root = ET.fromstring(self.driver.page_source)
            names = [node.get("name", "") for node in root.iter() if node.get("visible") == "true"]
            if not any(account.username.casefold() in name.casefold() for name in names):
                raise AssertionError("Microsoft后续提示未核验预期身份，停止确认")
            locator = L.STAY_NO if stage == "stay_signed_in" else L.ACCEPT
            matches = [element for element in self.find_all(locator) if element.is_displayed()]
            if len(matches) != 1:
                raise AssertionError("Microsoft后续确认按钮不唯一，停止操作")
            matches[0].click()
        return self.wait_after_submit(stage)

    @private_step("使用本地专用账号登录 Microsoft，单次提交且不破解验证")
    def login_once(self, account: AgentAccount) -> str:
        """只提交配置的测试身份一次；安全挑战、错误密码和审批明确返回阻塞状态。"""

        if account.service not in {
            "Microsoft Teams",
            "Microsoft To Do",
            "Outlook Mail",
            "Outlook Calendar",
            "Outlook People",
        }:
            raise ValueError("此流程只支持已走查的 Microsoft 服务")
        self.verify_origin()

        def ready(_: object) -> str | None:
            """每次轮询只读取一次页面，避免两次快照之间跳转导致阶段错判。"""

            value = self.observed_stage()
            return value if value != "unknown" else None

        initial = self.wait_until(ready, 90)
        if initial == "account_picker":
            with AuthorizationBrowserPage(self.driver).native_surface(MICROSOFT_AUTH_DOMAINS):
                self.select_expected_account(account)
            initial = self.wait_after_submit("account_picker")
        stage = initial
        if stage == "email":
            with AuthorizationBrowserPage(self.driver).native_surface(MICROSOFT_AUTH_DOMAINS):
                field = self.find_visible(L.EMAIL)
                field.click()
                field.clear()
                field.send_keys(account.username)
                if field.get_attribute("value") != account.username:
                    raise AssertionError("配置的 Microsoft 测试账号未保留，停止提交")
                self.submit_button(L.NEXT)
            stage = self.wait_after_submit("email")
        if stage != "password":
            return self.finish_signed_in(stage, account)
        with AuthorizationBrowserPage(self.driver).native_surface(MICROSOFT_AUTH_DOMAINS):
            self.verify_origin()
            fields = self.find_all(L.PASSWORD)
            if (
                len(fields) != 1
                or account.username.casefold()
                not in str(fields[0].get_attribute("name")).casefold()
            ):
                raise AssertionError("密码输入框不属于预期 Microsoft 测试身份，停止提交")
            fields[0].click()
            fields[0].clear()
            fields[0].send_keys(account.password)
            if not masked_input_matches(
                str(fields[0].get_attribute("value") or ""), account.password
            ):
                raise AssertionError("Microsoft密码输入未完整回读，尚未提交登录")
            self.submit_button(L.LOGIN, native_click=True)
        return self.finish_signed_in(self.wait_after_submit("password"), account)

    @private_step("只选择预期的 Microsoft 测试身份及账户类型")
    def select_expected_account(self, account: AgentAccount) -> None:
        """精确匹配邮箱和工作／个人类型，不点击首项、不使用其他设备个人账号。"""

        self.verify_origin()
        account_type = account.account_type or {
            "Microsoft Teams": "work",
            "Microsoft To Do": "personal",
        }.get(account.service, "")
        if account_type not in {"work", "personal"}:
            raise ValueError("Microsoft 服务需要明确 account_type 为 work 或 personal")
        kind = "工作或学校帐户" if account_type == "work" else "个人 Microsoft 帐户"
        expected = f"使用 {account.username} {kind}登录。".casefold()
        matches = [
            element
            for element in self.find_all(L.SAVED_ACCOUNTS)
            if str(element.get_attribute("name") or "").casefold() == expected
        ]
        if len(matches) > 1:
            raise AssertionError("Microsoft 测试身份选项重复，停止选择")
        if matches:
            matches[0].click()
        else:
            self.find_visible(L.OTHER_ACCOUNT).click()
