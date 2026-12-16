from __future__ import annotations

from xml.etree import ElementTree as ET

from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.core.reporting import private_step
from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.locators.loona.clickup_authorization_locators import (
    ClickUpAuthorizationLocators as L,
)
from mobile_ui.pages.base_page import BasePage
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage
from mobile_ui.pages.loona.microsoft_authorization_page import MicrosoftAuthorizationPage


class ClickUpAuthorizationPage(BasePage):
    """ClickUp 专用账号和指定工作区授权，不切换到 Google 登录或创建任务。"""

    def verify_origin(self) -> None:
        """每次输入和同意前确认 ClickUp 官方域名及 LoonaDeskmate 客户端。"""

        browser = AuthorizationBrowserPage(self.driver)
        if not browser.is_open():
            raise AssertionError("ClickUp 授权浏览器未打开，停止输入")
        browser.wait_until_provider_host(("clickup.com",), timeout=10)
        self.find_visible(L.TITLE)
        self.find_visible(L.CLIENT)

    def stage(self) -> str:
        """以当前可见结构识别登录、工作区授权、回调及验证阻塞，不返回敏感网页内容。"""

        root = ET.fromstring(self.driver.page_source)
        nodes = [e for e in root.iter() if e.get("visible") == "true"]
        names = {e.get("name", "") for e in nodes}
        text = "\n".join(names).casefold()
        if any(v in text for v in ("captcha", "verify you are human", "验证身份", "人机验证")):
            return "human_verification"
        if any(
            v in text
            for v in (
                "invalid password",
                "incorrect password",
                "wrong password",
                "invalid credentials",
            )
        ):
            return "credentials_rejected"
        if L.CONNECT[1] in names:
            return "workspace"
        if L.LOGIN[1] in names and any(e.tag == "XCUIElementTypeSecureTextField" for e in nodes):
            return "login"
        if "连接应用，让Loona Deskmate做得更多" in names:
            return "callback"
        return "unknown"

    @private_step("单次登录 ClickUp 并授权指定测试工作区")
    def login_once(self, account: AgentAccount) -> str:
        """只使用本地账号及精确工作区，未知页面或人工验证不盲点、不标记成功。"""

        if account.service != "ClickUp" or not account.workspace:
            raise ValueError("ClickUp 需要配置专用账号和经过核验的 workspace")
        stage = self.wait_until(lambda _: self.stage() if self.stage() != "unknown" else None, 90)
        if stage == "login":
            self.verify_origin()
            fields, secure = self.find_all(L.EMAIL), self.find_all(L.PASSWORD)
            if len(fields) != 1 or len(secure) != 1:
                raise AssertionError("ClickUp 登录字段不唯一，停止输入")
            fields[0].click()
            fields[0].clear()
            fields[0].send_keys(account.username)
            if fields[0].get_attribute("value") != account.username:
                raise AssertionError("ClickUp 配置账号未保留，停止提交")
            secure[0].click()
            secure[0].clear()
            secure[0].send_keys(account.password)
            MicrosoftAuthorizationPage(self.driver).submit_button(L.LOGIN)
            stage = self.wait_until(
                lambda _: self.stage() if self.stage() not in {"unknown", "login"} else None, 60
            )
        if stage != "workspace":
            return stage
        self.verify_origin()
        expected = (AppiumBy.ACCESSIBILITY_ID, account.workspace)
        if len(self.find_all(expected)) != 1 or not self.is_displayed(expected):
            raise AssertionError("ClickUp 未唯一展示预期测试工作区，停止授权")
        # 当前唯一工作区默认选中；不盲点文字反向取消选择。
        if not self.find_visible(L.CONNECT).is_enabled():
            raise AssertionError("ClickUp 指定工作区不可授权，停止提交")
        self.find_visible(L.CONNECT).click()
        self.wait_until(lambda _: not AuthorizationBrowserPage(self.driver).is_open(), 60)
        return "callback"
