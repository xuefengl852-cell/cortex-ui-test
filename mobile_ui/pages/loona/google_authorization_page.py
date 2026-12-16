from __future__ import annotations

import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from xml.etree import ElementTree as ET

import allure
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.actions.pointer_input import PointerInput

from mobile_ui.core.input_verification import masked_input_matches
from mobile_ui.core.reporting import private_step
from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.data.oauth_catalog import provider_host_allowed
from mobile_ui.locators import Locator
from mobile_ui.locators.loona.google_authorization_locators import GoogleAuthorizationLocators
from mobile_ui.pages.base_page import BasePage
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage


class GoogleAuthorizationPage(BasePage):
    """在 iOS 系统授权浏览器中操作 Google 账号登录入口。"""

    SERVICE_PERMISSIONS = {
        "Gmail": frozenset(
            {
                "查看您的电子邮件及设置。 查看这项访问权限的详情",
                "代表您发送电子邮件。 查看这项访问权限的详情",
            }
        ),
    }

    def login_once(self, account: AgentAccount) -> str:
        """为指定 Google 服务提交测试身份，实际连接和身份由业务工作流再次核验。"""

        if account.service not in {"Gmail", "Google Calendar", "Google Drive", "Google Contacts"}:
            raise ValueError("Google 应用授权不支持该服务")
        try:
            result = self.sign_in(
                account.username,
                account.password,
                allow_loona_consent=True,
                consent_service=account.service,
            )
        except (TimeoutException, AssertionError):
            try:
                with self.native_surface():
                    self.attach_service_diagnostics(account)
            except Exception:
                pass
            raise
        return "callback" if result == "returned" else result

    def attach_service_diagnostics(self, account: AgentAccount) -> None:
        """仅记录授权客户端标题、公开权限项和输入完整性，不保存账号、密码或 URL。"""

        self._verify_google_browser()
        root = ET.fromstring(self.driver.page_source)
        visible = [node for node in root.iter() if node.get("visible") == "true"]

        def public_label(value: str) -> str:
            """移除可能出现在权限描述中的邮箱、测试凭据及完整链接。"""
            for private in (account.username, account.password):
                if private:
                    value = value.replace(private, "[private]")
            value = re.sub(r"[\w.+-]+@[\w.-]+", "[email]", value)
            return re.sub(r"https?://\S+", "[url]", value)[:220]

        passwords = [
            node.get("value", "")
            for node in visible
            if node.tag == "XCUIElementTypeSecureTextField"
        ]
        info = {
            "client_headings": [
                public_label(node.get("name", ""))
                for node in visible
                if node.tag == "XCUIElementTypeStaticText"
                and "Loona Deskmate" in node.get("name", "")
            ],
            "permission_controls": [
                public_label(node.get("name", ""))
                for node in visible
                if node.tag in {"XCUIElementTypeSwitch", "XCUIElementTypeCheckBox"}
            ],
            "permission_states": [
                {
                    "name": public_label(node.get("name", "")),
                    "checked": node.get("value") if node.get("value") in {"0", "1"} else "unknown",
                }
                for node in visible
                if node.tag in {"XCUIElementTypeSwitch", "XCUIElementTypeCheckBox"}
            ],
            "buttons": [
                node.get("name")
                for node in visible
                if node.tag == "XCUIElementTypeButton"
                and node.get("name")
                in {"继续", "Continue", "允许", "Allow", "下一步", "Next", "取消", "重试"}
            ],
            "password_fields": len(passwords),
            "password_complete": len(passwords) == 1
            and masked_input_matches(passwords[0], account.password),
            "identity_rejected": any(
                node.get("name") == GoogleAuthorizationLocators.IDENTITY_REJECTED[1]
                for node in visible
            ),
        }
        allure.attach(
            json.dumps(info, ensure_ascii=False),
            "Google 授权阶段（脱敏）",
            allure.attachment_type.JSON,
        )

    def wait_until_loaded(self, timeout: float = 30) -> GoogleAuthorizationPage:
        """等待账号选择、邮箱、密码或人机验证中的任一阶段出现。"""

        self.wait_until(
            lambda _: (
                self.is_present(GoogleAuthorizationLocators.ACCOUNT_PICKER)
                or self.is_present(GoogleAuthorizationLocators.EMAIL_FIELD)
                or self.is_present(GoogleAuthorizationLocators.PASSWORD_FIELD)
                or self.requires_human_verification()
            ),
            timeout,
        )
        return self

    def requires_human_verification(self) -> bool:
        """识别 Google 官方验证阶段，交由测试人员完成后接续。"""

        return any(
            self.is_present(locator)
            for locator in (
                GoogleAuthorizationLocators.CAPTCHA,
                GoogleAuthorizationLocators.HUMAN_VERIFICATION,
            )
        )

    def _verify_google_browser(self) -> None:
        """每次提交凭据前核验真实授权浏览器及Google域名，页面异常时禁止输入。"""

        browser = AuthorizationBrowserPage(self.driver)
        if not browser.is_open():
            raise AssertionError("Google 授权浏览器未打开，已停止输入测试凭据")
        browser.assert_foreground()
        browser.wait_until_provider_host(("google.com",), timeout=10)

    @contextmanager
    def native_surface(self) -> Iterator[None]:
        """使用 Safari 授权弹层的元素树，退出后恢复原会话设置。"""

        self._verify_google_browser()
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
            self._verify_google_browser()
            yield
        finally:
            self.driver.update_settings(original)

    def _tap_next(self) -> None:
        """收起键盘并滚动网页，等下一步按钮位置稳定后执行触屏点击。"""

        if self._keyboard_visible():
            if self.is_displayed(GoogleAuthorizationLocators.KEYBOARD_DONE, timeout=0.5):
                self.tap_visible_area(GoogleAuthorizationLocators.KEYBOARD_DONE)
            heading = GoogleAuthorizationLocators.SIGN_IN_HEADING
            if self._keyboard_visible() and self.is_displayed(heading, timeout=1):
                self.tap_visible_area(heading)
            if self._keyboard_visible():
                self.hide_keyboard()
            try:
                self.wait_until_not(lambda _: self._keyboard_visible(), timeout=5)
            except TimeoutException:
                raise AssertionError("Google 页面键盘未收起，已停止点击被遮挡的下一步") from None
        # iOS 26 收键盘后仍可能保留旧视口。先滚动网页，再读取实际按钮位置。
        width, height = self.get_window_size()
        x = round(width * 0.46)
        self.driver.swipe(x, round(height * 0.62), x, round(height * 0.33), 580)
        self._tap_stable_button(GoogleAuthorizationLocators.NEXT_BUTTON)

    def _tap_stable_button(self, locator: Locator) -> None:
        """由可交互元素计算稳定坐标，再向已核验的 Google 页面发出单次触控。"""

        previous: tuple[int, int] | None = None

        def settled_point(_: object) -> tuple[int, int] | None:
            """用连续两次相同的可点击坐标排除滚动和视口动画。"""

            nonlocal previous
            button = self.find_hittable(locator)
            point = self.visible_tap_point(button)
            settled = point == previous
            previous = point
            return point if settled else None

        x, y = self.wait_until(settled_point, timeout=8)
        if self._keyboard_visible():
            raise AssertionError("Google 页面键盘重新出现，已停止提交")
        self._touch_google_point(x, y)

    def _touch_google_point(self, x: int, y: int) -> None:
        """核验 Google 网页后按实际页面坐标执行一次触屏点击。"""

        self._verify_google_browser()
        actions = ActionBuilder(self.driver, mouse=PointerInput("touch", "google-button"))
        actions.pointer_action.move_to_location(x, y)
        actions.pointer_action.pointer_down()
        actions.pointer_action.pause(0.12)
        actions.pointer_action.pointer_up()
        actions.perform()

    def _keyboard_visible(self) -> bool:
        """从 Safari 弹层快照检查可见键盘，避免控件查找漏掉键盘。"""

        root = ET.fromstring(self.driver.page_source)
        return any(node.get("visible") == "true" for node in root.iter("XCUIElementTypeKeyboard"))

    @private_step("在已核验 Google 网站选择或输入测试账号")
    def select_or_enter_email(self, email: str) -> None:
        """选择已保存账号，或从其他账号入口输入工作簿中的邮箱。"""

        self._verify_google_browser()
        account_locator = GoogleAuthorizationLocators.account(email)
        if self.is_present(account_locator):
            self.scroll_until_visible(account_locator, max_swipes=5)
            # 账号定位器包含邮箱，不能传给会自动记录定位器参数的公共点击步骤。
            self.find_visible(account_locator).click()
            self.wait_until_not(
                lambda _: self.is_present(GoogleAuthorizationLocators.ACCOUNT_PICKER),
                timeout=30,
            )
            return

        if self.is_present(GoogleAuthorizationLocators.ACCOUNT_PICKER):
            self.scroll_until_visible(GoogleAuthorizationLocators.OTHER_ACCOUNT, max_swipes=5)
            self.tap(GoogleAuthorizationLocators.OTHER_ACCOUNT)

        email_field = self.find_visible(GoogleAuthorizationLocators.EMAIL_FIELD, timeout=30)
        email_field.click()
        email_field.clear()
        email_field.send_keys(email)
        # 不点击系统已存密码建议，避免覆盖项目账号或使用未授权的手机个人身份。
        self.wait_until(
            lambda _: self.value_of(GoogleAuthorizationLocators.EMAIL_FIELD, timeout=1) == email,
            timeout=10,
        )
        self._tap_next()
        self.wait_until(
            lambda _: (
                self.requires_human_verification()
                or self.is_displayed(GoogleAuthorizationLocators.PASSWORD_FIELD, timeout=0.5)
                or not self.is_displayed(GoogleAuthorizationLocators.EMAIL_FIELD, timeout=0.5)
            ),
            timeout=40,
        )

    @private_step("在已核验 Google 网站按需输入测试密码")
    def enter_password_if_requested(self, password: str) -> bool:
        """核验 Google 密码页，必要时改用字段输入，完整回读后才提交。"""

        self._verify_google_browser()
        self.wait_until_loaded()
        if self.requires_human_verification():
            return False
        if not self.is_present(GoogleAuthorizationLocators.PASSWORD_FIELD):
            return False
        if not password:
            raise ValueError("Google 测试密码未配置")
        for use_native_keys in (True, False):
            self._verify_google_browser()
            password_field = self.find_visible(GoogleAuthorizationLocators.PASSWORD_FIELD)
            password_field.click()
            password_field.clear()
            if use_native_keys:
                self.driver.execute_script(
                    "mobile: keys", {"elementId": password_field.id, "keys": list(password)}
                )
            else:
                password_field.send_keys(password)
            try:
                self.wait_until(
                    lambda _: masked_input_matches(
                        self.find_visible(
                            GoogleAuthorizationLocators.PASSWORD_FIELD, timeout=1
                        ).get_attribute("value") or "",
                        password,
                    ),
                    timeout=3,
                )
            except TimeoutException:
                continue
            self._tap_next()
            return True
        raise AssertionError("Google 密码输入不完整，已停止且未提交密码表单")

    def _assert_test_account(self, email: str) -> None:
        """核对 Google 当前页面公开显示的完整测试邮箱。"""

        root = ET.fromstring(self.driver.page_source)
        identity = email.casefold()
        if not any(
            node.get("visible") == "true"
            and any(
                (node.get(field) or "").casefold() == identity
                for field in ("name", "label", "value")
            )
            for node in root.iter()
        ):
            raise AssertionError("Google 页面未显示预期测试账号，停止提交")

    @private_step("核验 Loona Deskmate 和测试账号后确认 Google 登录授权")
    def _confirm_loona_consent(self, email: str, *, service: str | None = None) -> None:
        """核对当前服务的实际权限后提交，未知权限停止，不扩大授权范围。"""

        self._verify_google_browser()
        self.find_visible(GoogleAuthorizationLocators.LOONA_CONSENT_TITLE)
        self._assert_test_account(email)
        self._select_service_permissions(email, service)
        button = GoogleAuthorizationLocators.CONSENT_CONTINUE
        self.scroll_until_visible(button, max_swipes=4)
        self._tap_stable_button(button)

    def _permission_names(self) -> tuple[str, ...]:
        """只读取当前可见的授权选项名称，不读取账号字段及权限选择状态。"""

        return tuple(
            node.get("name", "")
            for node in ET.fromstring(self.driver.page_source).iter()
            if node.get("visible") == "true"
            and node.tag in {"XCUIElementTypeSwitch", "XCUIElementTypeCheckBox"}
        )

    def _consent_signature(self) -> tuple[str, tuple[str, ...]]:
        """以已识别的标题和权限项区分两层授权页，防止在转场前重复提交。"""

        title = self.find_visible(GoogleAuthorizationLocators.LOONA_CONSENT_TITLE)
        return title.get_attribute("name") or "", self._permission_names()

    def _select_service_permissions(self, email: str, service: str | None) -> None:
        """仅选择真机走查确认的完整权限集合，新增或缺失权限都停止提交。"""

        names = self._permission_names()
        if not names:
            return
        actual = tuple(name for name in names if name not in {"全选", "Select all"})
        expected = self.SERVICE_PERMISSIONS.get(service or "")
        if expected is None or len(actual) != len(set(actual)) or set(actual) != expected:
            self.attach_service_diagnostics(AgentAccount("Google consent", email, ""))
            raise AssertionError("Google 服务权限选项尚需按当前页面核验，未提交授权")
        from appium.webdriver.common.appiumby import AppiumBy

        for name in actual:
            self._verify_google_browser()
            self._assert_test_account(email)
            locator = (AppiumBy.ACCESSIBILITY_ID, name)
            self.scroll_until_visible(locator, max_swipes=4)
            control = self.find_visible(locator)
            state = control.get_attribute("value")
            if state == "0":
                control.click()
            elif state != "1":
                raise AssertionError("Google 权限选项未暴露明确选中状态，停止提交")
            self.wait_until(
                lambda _, target=locator: self.find_visible(target).get_attribute("value") == "1",
                timeout=8,
            )

    @private_step("在 Google 授权页自动提交已配置的测试身份")
    def sign_in(
        self,
        email: str,
        password: str,
        return_domains: tuple[str, ...] = (),
        *,
        allow_loona_consent: bool = False,
        consent_service: str | None = None,
    ) -> str:
        """提交测试账号及指定的 Loona 授权，返回实际回调或验证状态。"""

        browser = AuthorizationBrowserPage(self.driver)

        def stage(_: object) -> str | None:
            """优先检测回调和真实挑战，再判断当前可输入的表单。"""

            if not browser.is_open():
                return "returned"
            host = browser.current_host()
            if provider_host_allowed(host, return_domains):
                return "returned"
            if not provider_host_allowed(host, ("google.com",)):
                return None
            if self.is_present(GoogleAuthorizationLocators.IDENTITY_REJECTED, timeout=0.5):
                self._assert_test_account(email)
                return "identity_verification_rejected"
            # 验证组件错误弹窗会遮住原验证标题，必须先识别，不能继续空等或重试挑战。
            if self.is_present(GoogleAuthorizationLocators.VERIFICATION_ERROR, timeout=0.5):
                return "verification_unavailable"
            if self.requires_human_verification():
                return "human_verification"
            if allow_loona_consent and self.is_present(
                GoogleAuthorizationLocators.LOONA_CONSENT_TITLE, timeout=0.5
            ):
                return "loona_consent"
            if self.is_present(GoogleAuthorizationLocators.PASSWORD_FIELD, timeout=0.5):
                return "password"
            if self.is_present(
                GoogleAuthorizationLocators.ACCOUNT_PICKER, timeout=0.5
            ) or self.is_present(GoogleAuthorizationLocators.EMAIL_FIELD, timeout=0.5):
                return "email"
            return None

        def authentication_result(_: object) -> str | None:
            """等待跳转、挑战或已核验授权标题，忽略仍在处理的密码表单。"""

            result = stage(None)
            return (
                result
                if result
                in {
                    "returned",
                    "human_verification",
                    "loona_consent",
                    "verification_unavailable",
                    "identity_verification_rejected",
                }
                else None
            )

        def resolve_verification(current: str) -> str:
            """只读等待测试人员完成官方验证，不操作验证框或挑战内容。"""

            wait_seconds = getattr(self.driver, "provider_verification_wait_seconds", 0)
            if (
                current != "human_verification"
                or type(wait_seconds) is not int
                or wait_seconds <= 0
            ):
                return current
            self._verify_google_browser()
            self._assert_test_account(email)
            print("[authorization] waiting_for_manual_google_verification", flush=True)
            with allure.step("等待测试人员完成 Google 官方验证并继续"):
                try:
                    return self.wait_until(
                        lambda _: (
                            result
                            if (result := stage(None))
                            in {
                                "password",
                                "loona_consent",
                                "returned",
                                "verification_unavailable",
                                "identity_verification_rejected",
                            }
                            else None
                        ),
                        timeout=wait_seconds,
                    )
                except TimeoutException:
                    return "human_verification"

        with self.native_surface():
            current = resolve_verification(self.wait_until(stage, timeout=45))
            if current == "email":
                self.select_or_enter_email(email)
                current = resolve_verification(
                    self.wait_until(
                        lambda _: result if (result := stage(None)) != "email" else None,
                        timeout=45,
                    )
                )
            if current == "password":
                self._assert_test_account(email)
                submitted = self.enter_password_if_requested(password)
                current = resolve_verification(
                    self.wait_until(authentication_result, timeout=60 if submitted else 15)
                )
            for _ in range(3):
                if current != "loona_consent":
                    break
                before = self._consent_signature()
                self._confirm_loona_consent(email, service=consent_service)
                current = self.wait_until(
                    lambda _, previous=before: (
                        result
                        if (result := stage(None))
                        in {
                            "returned",
                            "human_verification",
                            "verification_unavailable",
                            "identity_verification_rejected",
                        }
                        or (result == "loona_consent" and self._consent_signature() != previous)
                        else None
                    ),
                    timeout=60,
                )
                current = resolve_verification(current)
            if current == "loona_consent":
                raise AssertionError("Google 授权页超过已走查的步骤预算，停止提交")
            return current

    def close(self) -> None:
        """关闭系统网页授权页并返回 Loona，不撤销已成功的授权。"""

        AuthorizationBrowserPage(self.driver).close()
