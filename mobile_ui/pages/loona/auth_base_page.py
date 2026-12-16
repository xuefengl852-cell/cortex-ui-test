from __future__ import annotations

import json
from collections.abc import Callable
from contextlib import suppress

import allure
from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException

from mobile_ui.core.auth_banner import (
    AuthRequestFailed,
    password_rejection_visible,
    request_failure_visible,
    sample_password_rejection,
)
from mobile_ui.core.reporting import private_step
from mobile_ui.data.auth_state import has_visible_validation, safe_auth_page_summary
from mobile_ui.locators import Locator
from mobile_ui.locators.loona import AuthCommonLocators
from mobile_ui.pages.base_page import BasePage


class UnregisteredEmailAccount(AssertionError):
    """当前环境明确拒绝未注册邮箱；不能当成错密、限流或自动重建原账号。"""


class AuthBasePage(BasePage):
    """邮箱登录、注册和重置密码页面共享的认证基础页面。"""

    def hide_keyboard(self) -> bool:
        """只点收起区或公共标题，不让通用收键盘操作触发登录或确认等键盘提交动作。"""
        keyboard = (AppiumBy.CLASS_NAME, "XCUIElementTypeKeyboard")
        if not self.is_displayed(keyboard, timeout=0.3):
            return False
        dismiss = (AppiumBy.ACCESSIBILITY_ID, "收起")
        for _ in range(2):
            if not self.is_displayed(dismiss, timeout=0.3):
                break
            with suppress(TimeoutException, StaleElementReferenceException):
                self.tap_visible_area(dismiss, vertical_offset=10)
                self.wait_until_gone(keyboard, timeout=2)
                return True
        for title in ("邮箱登录", "账户注册", "账户验证", "重置密码", "密码设置"):
            locator = (
                AppiumBy.IOS_PREDICATE,
                f"type == 'XCUIElementTypeStaticText' AND name == '{title}' AND visible == true",
            )
            if self.is_displayed(locator, timeout=0.2):
                with suppress(TimeoutException, StaleElementReferenceException):
                    self.tap_visible_area(locator)
                    self.wait_until_gone(keyboard, timeout=2)
                    return True
        if self.is_displayed(keyboard, timeout=0.3):
            raise TimeoutException("认证页键盘未收起，未继续提交表单")
        return True

    def _uses_native_password_keys(self) -> bool:
        """在预装或外部WDA会话使用逐框原生焦点校验，文本仍按普通字符串输入。"""

        capabilities = self.driver.capabilities
        if not isinstance(capabilities, dict):
            return False
        if any(
            capabilities.get(name) is True
            for name in ("usePreinstalledWDA", "appium:usePreinstalledWDA")
        ):
            return True
        external_wda = capabilities.get("webDriverAgentUrl") or capabilities.get(
            "appium:webDriverAgentUrl"
        )
        version = capabilities.get("platformVersion") or capabilities.get("appium:platformVersion")
        major = str(version).partition(".")[0]
        return bool(external_wda) and major.isdecimal() and int(major) >= 17

    @private_step("输入验证码并核对原生焦点及实际回读")
    def enter_auth_verification_code(self, locator: Locator, code: str) -> None:
        """外部WDA先聚焦再输入；六位验证码回读不符时仅在未提交表单内重输一次。"""
        if not self._uses_native_password_keys():
            self.enter_text(locator, code)
            return
        require_match = len(code) == 6 and code.isascii() and code.isdigit()
        for attempt in range(2):
            element = self.find_visible(locator)
            element.click()
            element.clear()
            element.click()
            self.wait_until(
                lambda driver: driver.switch_to.active_element.id == element.id,  # noqa: B023
                timeout=5,
            )
            caps = self.driver.capabilities
            target = caps.get("appium:bundleId") or caps.get("bundleId")
            if isinstance(target, str) and self.active_bundle_id() != target:
                raise RuntimeError("输入验证码前Loona离开前台，未发送验证码")
            if code:
                element.send_keys(code)
            self.hide_keyboard()
            if not require_match:
                return  # 长度和字符边界交给实际UI校验，不在输入层改写用例数据。
            try:
                self.wait_until(lambda _: self.value_of(locator) == code, timeout=3)
                allure.attach(
                    json.dumps({"code_readback_after_keyboard_hide": True, "attempt": attempt + 1}),
                    name="验证码输入准备回读证据（不含验证码）",
                    attachment_type=allure.attachment_type.JSON,
                )
                return
            except TimeoutException:
                if attempt:
                    raise AssertionError("验证码输入回读不一致，未提交验证请求") from None
                allure.attach(
                    "尚未提交验证请求；清空并重输同一验证码一次",
                    name="验证码输入准备回读重试",
                )

    @staticmethod
    def native_password_keys(password: str) -> list[str | dict[str, str | int]]:
        """XCTest按键不是字符注入；ASCII大写必须明确加Shift，避免长度正确但大小写错误。"""
        return [
            {"key": char.lower(), "modifierFlags": 2} if "A" <= char <= "Z" else char
            for char in password
        ]

    @staticmethod
    def _password_value_matches(actual: str, expected: str) -> bool:
        """兼容安全框掩码和末位短暂明文，逐位校验但不记录密码内容。"""

        return len(actual) == len(expected) and all(
            char in "•●*·∙⬤◦" or char == expected[index] for index, char in enumerate(actual)
        )

    def _enter_native_password_field(self, locator: Locator, expected: str) -> None:
        """清空后重新确认原生焦点，未提交表单内最多重输一次，失败则禁止提交。"""

        for attempt in range(2):
            element = self.find_visible(locator)
            element.click()
            element.clear()
            if not expected:
                return
            element.click()
            self.wait_until(
                lambda driver: driver.switch_to.active_element.id == element.id,  # noqa: B023
                timeout=5,
            )
            target = self.driver.capabilities.get(
                "appium:bundleId"
            ) or self.driver.capabilities.get("bundleId")
            if isinstance(target, str) and self.active_bundle_id() != target:
                raise RuntimeError("输入密码前Loona离开前台，未继续发送按键")
            # typeKey硬件按键已实测间歇性丢字；焦点确认后用完整字符串输入。
            element.send_keys(expected)
            try:
                self.wait_until(
                    lambda _: self._password_value_matches(self.value_of(locator) or "", expected),
                    timeout=3,
                )
                return
            except TimeoutException:
                if attempt:
                    raise AssertionError("密码字段的回读与输入不一致，未提交密码表单") from None
                allure.attach(
                    "尚未提交表单；当前字段回读未就绪，清空并重输同一候选密码一次",
                    name="原生密码字段准备重试",
                    attachment_type=allure.attachment_type.TEXT,
                )

    @private_step("分别填写密码字段并确认输入落在正确位置")
    def enter_auth_password_pair(
        self, first: Locator, second: Locator, password: str, confirmation: str
    ) -> None:
        """分别聚焦两个密码框；已观察到预装 WDA 常规输入会串到第一个字段。"""

        self._prepared_password_fields = (first, second)
        fields = ((first, password), (second, confirmation))
        native_keys = self._uses_native_password_keys()
        for locator, expected in fields:
            if not native_keys:
                self.enter_text(locator, expected)
                continue
            self._enter_native_password_field(locator, expected)
        self.hide_keyboard()
        if not native_keys:
            return
        for locator, expected in fields:
            if not expected:
                continue  # 空值仍由真实表单校验；iOS 的空字段 value 可能是占位文字。
            actual = self.value_of(locator) or ""
            if not self._password_value_matches(actual, expected):
                raise AssertionError("密码字段的回读与输入不一致，未提交密码表单")

    def password_pair_matches(self, password: str) -> bool:
        """只回读本对象已准备的两个密码框，返回匹配布尔值，不记录输入内容。"""
        fields = getattr(self, "_prepared_password_fields", ())
        return bool(fields and password) and all(
            self._password_value_matches(self.value_of(locator) or "", password)
            for locator in fields
        )

    def tap_auth_navigation(self, locator: Locator, timeout: float | None = None) -> None:
        """只点击唯一可见、启用且经iOS命中测试可交互的导航按钮，不点击隐藏旧页面。"""

        def ready(_: object):
            """等待遮挡和转场结束；多个可交互匹配属于定位歧义，不能任选首项。"""

            candidates = []
            for element in self.driver.find_elements(*locator):
                try:
                    if (
                        element.is_displayed()
                        and element.is_enabled()
                        and str(element.get_attribute("hittable")).lower() in {"true", "1"}
                    ):
                        candidates.append(element)
                except StaleElementReferenceException:
                    continue
            if len(candidates) > 1:
                raise AssertionError("认证导航按钮出现多个可交互匹配，禁止不确定点击")
            return candidates[0] if candidates else False

        self.wait_until(ready, timeout).click()

    def reveal_auth_submit_button(self, locator: Locator) -> None:
        """必要时重试收起键盘或滚动表单，准备可见的提交按钮。"""

        keyboard_error = None
        for _ in range(2):
            try:
                self.hide_keyboard()
                keyboard_error = None
            except (TimeoutException, StaleElementReferenceException) as error:
                keyboard_error = error
            if self.is_displayed(locator, timeout=3) and keyboard_error is None:
                break
        else:
            if keyboard_error is not None:
                raise TimeoutException("认证页键盘未收起，未点击被遮挡的提交按钮") from None
            self.scroll_to_element(locator, timeout=8)

    def submit_auth_form(self, locator: Locator) -> None:
        """确认按钮可见后只提交一次。"""

        self.reveal_auth_submit_button(locator)
        self.tap_visible_area(locator)

    def wait_for_auth_page(self, condition: Callable, timeout: float | None = None) -> None:
        """沿用原页面就绪条件；超时时只附白名单阶段诊断，不重试点击、不弱化断言。"""

        try:
            self.wait_until(condition, timeout)
        except TimeoutException:
            try:
                state = safe_auth_page_summary(self.driver.page_source)
                evidence = json.dumps(state, ensure_ascii=False)
            except Exception:
                evidence = "无法读取脱敏认证页面状态"
            allure.attach(
                evidence, name="认证页面阶段诊断", attachment_type=allure.attachment_type.TEXT
            )
            raise

    @private_step("核验认证表单的明确校验提示")
    def wait_for_validation(self, expected: str, timeout: float = 15) -> None:
        """要求实际出现完整可见提示；失败不输出输入内容、邮箱、密码或页面原文。"""

        if not expected:
            raise ValueError("认证提示预期不能为空")
        if expected == "密码错误，请重试" and sample_password_rejection(self.driver):
            allure.attach("password_rejected: native Vision", name="明确错密拒绝实测")
            return

        def outcome(_: object) -> bool:
            """保留目标校验提示断言，通用请求失败不得冒充密码或邮箱校验通过。"""
            if expected == "密码错误，请重试" and password_rejection_visible(self.driver):
                return True
            if has_visible_validation(self.driver.page_source, expected):
                return True
            if request_failure_visible(self.driver):
                raise AuthRequestFailed("App显示请求失败，请重试；目标表单校验尚未验收")
            return False

        try:
            self.wait_until(outcome, timeout)
        except TimeoutException:
            raise AssertionError("未观察到预期认证校验提示，不能仅凭页面未跳转判定通过") from None

    def is_agreement_accepted(self) -> bool:
        """判断用户协议与隐私政策开关是否已经选中。"""

        return self.value_of(AuthCommonLocators.AGREEMENT_SWITCH) == "1"

    @allure.step("设置协议勾选状态为：{accepted}")
    def set_agreement(self, accepted: bool = True) -> None:
        """仅在当前状态不符合预期时切换协议开关。"""

        if self.is_agreement_accepted() == accepted:
            return
        self.tap_visible_area(AuthCommonLocators.AGREEMENT_SWITCH, vertical_offset=12)
        self.wait_until(
            lambda _: self.is_agreement_accepted() == accepted,
            timeout=3,
        )

    @allure.step("打开用户协议")
    def open_terms(self) -> None:
        """点击用户协议链接。"""

        self.tap_auth_navigation(AuthCommonLocators.TERMS_LINK)

    @allure.step("打开隐私政策")
    def open_privacy_policy(self) -> None:
        """点击隐私政策链接。"""

        self.tap_auth_navigation(AuthCommonLocators.PRIVACY_LINK)

    def is_legal_document_loaded(self, document_kind: str) -> bool:
        """判断认证页面打开的用户协议或隐私政策文档是否可见。"""

        titles = {
            "terms": AuthCommonLocators.TERMS_PAGE_TITLE,
            "privacy": AuthCommonLocators.PRIVACY_PAGE_TITLE,
        }
        if document_kind not in titles:
            raise ValueError(f"不支持的法律文档类型：{document_kind}")
        return self.is_displayed(titles[document_kind])

    @allure.step("返回认证页面")
    def close_legal_document(self, document_kind: str) -> None:
        """从认证法律文档页返回；兼容首次返回只收起文档内层的情况。"""

        titles = {
            "terms": AuthCommonLocators.TERMS_PAGE_TITLE,
            "privacy": AuthCommonLocators.PRIVACY_PAGE_TITLE,
        }
        if document_kind not in titles:
            raise ValueError(f"不支持的法律文档类型：{document_kind}")
        self.go_back()
        try:
            self.wait_until_gone(titles[document_kind], timeout=8)
        except TimeoutException:
            if self.is_present(AuthCommonLocators.BACK_BUTTON):
                self.go_back()
            self.wait_until_gone(titles[document_kind], timeout=8)

    def is_agreement_warning_visible(self, timeout: float = 3) -> bool:
        """判断未勾选协议时的提示消息是否可见。"""

        return self.is_displayed(AuthCommonLocators.AGREEMENT_REQUIRED_MESSAGE, timeout)

    @allure.step("返回上一个认证页面")
    def go_back(self) -> None:
        """点击认证页面左上角的返回按钮。"""

        self.tap_auth_navigation(AuthCommonLocators.BACK_BUTTON)
