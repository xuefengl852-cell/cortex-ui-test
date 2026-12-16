from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from time import monotonic
from urllib.request import ProxyHandler, build_opener

from selenium.common.exceptions import TimeoutException

from mobile_ui.components import SystemAlert
from mobile_ui.data.oauth_catalog import authorization_host, provider_host_allowed
from mobile_ui.locators.loona.authorization_browser_locators import AuthorizationBrowserLocators
from mobile_ui.pages.base_page import BasePage


class AuthorizationBrowserPage(BasePage):
    """第三方账号授权使用的 iOS 系统网页弹层。"""

    def assert_foreground(self, *, springboard_timeout: float = 3) -> None:
        """核验真实前台，防止 Safari 控件树仍存在时向其他应用输入或点击。"""

        capabilities = self.driver.capabilities
        target = capabilities.get("appium:bundleId") or capabilities.get("bundleId")
        if not isinstance(target, str) or not target:
            raise AssertionError("无法确认被测应用，已停止授权操作")
        external = capabilities.get("appium:webDriverAgentUrl") or capabilities.get(
            "webDriverAgentUrl"
        )

        def read_active(timeout: float = 5) -> str:
            """只读真实前台，不激活App或使用残留的Safari控件树代替核验。"""
            if isinstance(external, str) and external:
                try:
                    opener = build_opener(ProxyHandler({}))
                    with opener.open(
                        external.rstrip("/") + "/wda/activeAppInfo", timeout=timeout
                    ) as response:
                        return json.load(response).get("value", {}).get("bundleId", "")
                except (OSError, ValueError):
                    raise RuntimeError("无法核验真实前台，已停止授权操作") from None
            return self.active_bundle_id()

        allowed = {
            target,
            "com.apple.SafariViewService",
            "com.apple.AuthenticationServicesUI",
        }
        active = read_active()
        if active == "com.apple.springboard":

            def returned_to_authorization(_: object) -> bool:
                """主屏过渡期仅等待；真实第三方前台立即拒绝，不执行输入、点击或唤起。"""
                nonlocal active
                active = read_active(timeout=1)
                if active not in allowed and active != "com.apple.springboard":
                    raise RuntimeError(
                        f"被测应用或系统授权浏览器不在前台，已停止输入和点击；前台应用：{active}"
                    )
                return active in allowed

            try:
                self.wait_until(returned_to_authorization, timeout=springboard_timeout)
            except TimeoutException:
                raise RuntimeError(
                    "被测应用或系统授权浏览器不在前台，主屏过渡等待超时；未执行输入、点击或唤起"
                ) from None
        if active not in allowed:
            raise RuntimeError(
                f"被测应用或系统授权浏览器不在前台，已停止输入和点击；前台应用：{active}"
            )

    @contextmanager
    def native_surface(self, domains: tuple[str, ...]) -> Iterator[None]:
        """核验授权网站后使用 Safari 控件树，结束时恢复原会话设置。"""

        if not self.is_open():
            raise AssertionError("授权浏览器未打开，停止输入")
        self.assert_foreground()
        self.wait_until_provider_host(domains, timeout=15)
        settings = self.driver.get_settings()
        original = {
            key: settings.get(key, default)
            for key, default in (
                ("defaultActiveApplication", "auto"),
                ("boundElementsByIndex", False),
                ("waitForIdleTimeout", 10),
            )
        }
        try:
            self.driver.update_settings(
                {
                    "defaultActiveApplication": "com.apple.SafariViewService",
                    "boundElementsByIndex": True,
                    "waitForIdleTimeout": 1,
                }
            )
            self.wait_until_provider_host(domains, timeout=15)
            yield
        finally:
            self.driver.update_settings(original)

    def is_open(self) -> bool:
        """确认当前显示的是系统授权浏览器，而不是普通页面上的关闭按钮。"""

        return self.is_displayed(AuthorizationBrowserLocators.URL, timeout=1) and self.is_displayed(
            AuthorizationBrowserLocators.CLOSE_BUTTON, timeout=1
        )

    def wait_until_loaded(self, timeout: float = 30) -> AuthorizationBrowserPage:
        """等待并确认延迟出现的系统授权提示，再等待浏览器地址栏显示。"""

        alert = SystemAlert(self.driver)
        self.wait_until(
            lambda _: (
                self.is_open()
                or any(label in alert.button_labels() for label in ("继续", "Continue"))
            ),
            timeout,
        )
        alert.tap_first_available(("继续", "Continue"))
        self.find_visible(AuthorizationBrowserLocators.URL, timeout)
        self.wait_until(lambda _: bool(self.current_host()), timeout)
        return self

    def current_host(self) -> str:
        """读取地址栏当前主机名，不记录账号、URL 参数或令牌。"""

        value = self.attribute_of(AuthorizationBrowserLocators.URL, "value") or ""
        return authorization_host(value)

    def wait_until_provider_host(self, domains: tuple[str, ...], timeout: float = 40) -> str:
        """等待跳转到指定服务商域名，排除空白页和中间跳转页造成的假通过。"""

        try:
            self.wait_until(
                lambda _: provider_host_allowed(self.current_host(), domains),
                timeout,
            )
        except TimeoutException:
            raise AssertionError(
                f"授权页未进入预期服务商域名 {domains}；当前主机：{self.current_host()}"
            ) from None
        return self.current_host()

    def close(self) -> None:
        """取消当前网页授权并返回 Loona 应用管理页。"""

        capabilities = self.driver.capabilities
        target = capabilities.get("appium:bundleId") or capabilities.get("bundleId")
        if not isinstance(target, str) or not target:
            raise AssertionError("无法确认取消后应返回的被测应用，停止点击")
        self.assert_foreground()
        close = self.find_visible(AuthorizationBrowserLocators.CLOSE_BUTTON).rect
        address = self.find_visible(AuthorizationBrowserLocators.URL).rect
        x, y = self.close_point(close, address)
        self.tap_coordinates(x, y)
        returned_since: float | None = None

        def returned_to_app(_: object) -> bool:
            """浏览器消失且被测应用持续在前台后才继续，避免取消动画期间立即重开。"""

            nonlocal returned_since
            self.assert_foreground()
            if self.is_open() or self.active_bundle_id() != target:
                returned_since = None
                return False
            now = monotonic()
            if returned_since is None:
                returned_since = now
                return False
            return now - returned_since >= 1

        self.wait_until(returned_to_app, timeout=20)

    @staticmethod
    def close_point(close: dict[str, float], address: dict[str, float]) -> tuple[int, int]:
        """避开iOS26地址栏与取消按钮重叠的无障碍边界，找不到独立区域则停止点击。"""

        left, right = close["x"], close["x"] + close["width"]
        top, bottom = close["y"], close["y"] + close["height"]
        if right <= left or bottom <= top:
            raise AssertionError("授权浏览器取消按钮没有有效区域")
        y = int((top + bottom) / 2)
        address_right = address["x"] + address["width"]
        if address["y"] <= y < address["y"] + address["height"]:
            segments = [(left, min(right, address["x"])), (max(left, address_right), right)]
            start, end = max(segments, key=lambda segment: segment[1] - segment[0])
            if end - start < 3:
                raise AssertionError("授权浏览器取消按钮被地址栏覆盖，停止盲点")
            return int((start + end) / 2), y
        return int((left + right) / 2), y
