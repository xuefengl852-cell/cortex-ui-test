from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

import allure
from appium.webdriver.common.appiumby import AppiumBy
from appium.webdriver.webdriver import WebDriver
from selenium.common.exceptions import (
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as conditions
from selenium.webdriver.support.ui import WebDriverWait

from mobile_ui.locators import Locator

T = TypeVar("T")


class BasePage:
    """所有页面对象的基类，集中封装通用的 Appium 页面操作。"""

    def __init__(
        self,
        driver: WebDriver,
        timeout: float = 15,
        poll_frequency: float = 0.5,
    ) -> None:
        """保存驱动并设置页面默认的显式等待时间和轮询间隔。"""

        self.driver = driver
        self.timeout = timeout
        self.poll_frequency = poll_frequency
        self.wait = self._wait(timeout)

    def _wait(self, timeout: float | None = None) -> WebDriverWait:
        """创建一个使用页面默认配置的显式等待对象。"""

        return WebDriverWait(
            self.driver,
            self.timeout if timeout is None else timeout,
            poll_frequency=self.poll_frequency,
        )

    def find(self, locator: Locator, timeout: float | None = None) -> WebElement:
        """等待元素出现在页面结构中并返回该元素。"""

        return self._wait(timeout).until(conditions.presence_of_element_located(locator))

    def find_visible(self, locator: Locator, timeout: float | None = None) -> WebElement:
        """等待元素可见并返回该元素。"""

        return self._wait(timeout).until(conditions.visibility_of_element_located(locator))

    def find_clickable(self, locator: Locator, timeout: float | None = None) -> WebElement:
        """等待元素可见且可点击并返回该元素。"""

        return self._wait(timeout).until(conditions.element_to_be_clickable(locator))

    def find_hittable(self, locator: Locator, timeout: float = 10) -> WebElement:
        """等待 iOS 确认唯一匹配项可以实际接收点击。"""

        def ready(_: object) -> WebElement | None:
            """过滤隐藏、失效、禁用和被遮挡的元素。"""

            candidates = []
            for element in self.find_all(locator):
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
                raise AssertionError("出现多个可交互的元素匹配")
            return candidates[0] if candidates else None

        return self.wait_until(ready, timeout=timeout)

    def find_all(self, locator: Locator) -> list[WebElement]:
        """立即返回当前页面结构中所有匹配的元素，不进行等待。"""

        return self.driver.find_elements(*locator)

    def wait_for_all(
        self,
        locator: Locator,
        timeout: float | None = None,
    ) -> list[WebElement]:
        """等待至少一个匹配元素出现并返回全部匹配元素。"""

        return self._wait(timeout).until(conditions.presence_of_all_elements_located(locator))

    def wait_until_gone(self, locator: Locator, timeout: float | None = None) -> bool:
        """等待元素消失或变为不可见，并返回等待结果。"""

        return bool(self._wait(timeout).until(conditions.invisibility_of_element_located(locator)))

    def wait_until(self, condition: Callable[[WebDriver], T], timeout: float | None = None) -> T:
        """等待自定义条件成立，并返回条件函数产生的结果。"""

        return self._wait(timeout).until(condition)

    def wait_until_not(
        self,
        condition: Callable[[WebDriver], object],
        timeout: float | None = None,
    ) -> bool:
        """等待自定义条件不再成立。"""

        return bool(self._wait(timeout).until_not(condition))

    @allure.step("点击元素：{locator}")
    def tap(self, locator: Locator, timeout: float | None = None) -> None:
        """等待元素可点击后执行点击操作。"""

        self.find_clickable(locator, timeout).click()

    @allure.step("元素存在时点击：{locator}")
    def tap_if_present(self, locator: Locator, timeout: float = 2) -> bool:
        """在限定时间内点击元素；元素不存在时返回 False。"""

        try:
            self.tap(locator, timeout)
            return True
        except TimeoutException:
            return False

    @allure.step("点击屏幕坐标：({x}, {y})")
    def tap_coordinates(self, x: int, y: int) -> None:
        """使用 XCUITest 的移动端命令点击指定屏幕坐标。"""

        self.driver.execute_script("mobile: tap", {"x": x, "y": y})

    @allure.step("点击元素可见区域：{locator}")
    def tap_visible_area(
        self,
        locator: Locator,
        vertical_offset: int = 20,
        timeout: float | None = None,
    ) -> None:
        """点击元素靠近顶部的可见区域，兼容 iOS 元素边界超出屏幕的问题。"""

        element = self.find_visible(locator, timeout)
        x, y = self.visible_tap_point(element, vertical_offset)
        self.tap_coordinates(x, y)

    def visible_tap_point(self, element: WebElement, vertical_offset: int = 20) -> tuple[int, int]:
        """计算元素在屏幕内的点击点，供单击、双击和定时提交共用。"""

        rect = element.rect
        window_width, window_height = self.get_window_size()
        left = max(0, int(rect["x"]))
        top = max(0, int(rect["y"]))
        right = min(window_width, int(rect["x"] + rect["width"]))
        bottom = min(window_height, int(rect["y"] + rect["height"]))
        if left >= right or top >= bottom:
            raise ValueError("元素没有可点击的屏幕可见区域")

        x = left + (right - left) // 2
        y = min(bottom - 1, top + min(vertical_offset, max(1, (bottom - top) // 2)))
        return x, y

    @allure.step("清空元素内容：{locator}")
    def clear_text(self, locator: Locator, timeout: float | None = None) -> None:
        """等待输入元素可见后清空其中的文本。"""

        self.find_visible(locator, timeout).clear()

    def enter_text(
        self,
        locator: Locator,
        value: str,
        clear: bool = True,
        hide_keyboard: bool = False,
        timeout: float | None = None,
    ) -> None:
        """向元素输入文本，并按需先清空内容和收起键盘。"""

        element = self.find_visible(locator, timeout)
        if clear:
            element.clear()
        element.send_keys(value)
        if hide_keyboard:
            self.hide_keyboard()

    def text_of(self, locator: Locator, timeout: float | None = None) -> str:
        """读取可见元素的文本内容。"""

        return self.find_visible(locator, timeout).text

    def attribute_of(
        self,
        locator: Locator,
        name: str,
        timeout: float | None = None,
    ) -> str | None:
        """读取元素的指定属性，属性不存在时返回 None。"""

        return self.find(locator, timeout).get_attribute(name)

    def value_of(self, locator: Locator, timeout: float | None = None) -> str | None:
        """读取 iOS 元素常用的 value 属性。"""

        return self.attribute_of(locator, "value", timeout)

    def wait_for_text(
        self,
        locator: Locator,
        expected_text: str,
        timeout: float | None = None,
    ) -> bool:
        """等待元素文本包含期望内容。"""

        return bool(
            self._wait(timeout).until(
                conditions.text_to_be_present_in_element(locator, expected_text)
            )
        )

    def is_present(self, locator: Locator, timeout: float = 0) -> bool:
        """判断元素是否存在；传入大于零的超时时间时会进行短暂等待。"""

        if timeout <= 0:
            return bool(self.find_all(locator))
        try:
            self.find(locator, timeout)
            return True
        except TimeoutException:
            return False

    def is_displayed(self, locator: Locator, timeout: float = 3) -> bool:
        """判断元素是否在指定时间内可见。"""

        try:
            self.find_visible(locator, timeout)
            return True
        except TimeoutException:
            return False

    def is_enabled(self, locator: Locator, timeout: float = 3) -> bool:
        """判断元素是否存在且处于可用状态。"""

        try:
            return self.find(locator, timeout).is_enabled()
        except TimeoutException:
            return False

    def is_selected(self, locator: Locator, timeout: float = 3) -> bool:
        """判断复选框、开关等元素是否处于选中状态。"""

        try:
            return self.find(locator, timeout).is_selected()
        except TimeoutException:
            return False

    def get_window_size(self) -> tuple[int, int]:
        """返回当前设备窗口的宽度和高度。"""

        size = self.driver.get_window_size()
        return int(size["width"]), int(size["height"])

    @allure.step("向{direction}方向滑动")
    def swipe(self, direction: str, locator: Locator | None = None) -> None:
        """在屏幕或指定元素区域内向上、下、左、右滑动。"""

        normalized_direction = direction.lower()
        supported_directions = {"up", "down", "left", "right"}
        if normalized_direction not in supported_directions:
            supported = ", ".join(sorted(supported_directions))
            raise ValueError(f"不支持的滑动方向：{direction}，可选值为：{supported}")

        arguments: dict[str, object] = {"direction": normalized_direction}
        if locator is not None:
            arguments["elementId"] = self.find(locator).id
        self.driver.execute_script("mobile: swipe", arguments)

    def swipe_up(self, locator: Locator | None = None) -> None:
        """在屏幕或指定元素区域内向上滑动。"""

        self.swipe("up", locator)

    def swipe_down(self, locator: Locator | None = None) -> None:
        """在屏幕或指定元素区域内向下滑动。"""

        self.swipe("down", locator)

    def swipe_left(self, locator: Locator | None = None) -> None:
        """在屏幕或指定元素区域内向左滑动。"""

        self.swipe("left", locator)

    def swipe_right(self, locator: Locator | None = None) -> None:
        """在屏幕或指定元素区域内向右滑动。"""

        self.swipe("right", locator)

    @allure.step("拖动屏幕：({start_x}, {start_y}) → ({end_x}, {end_y})")
    def drag(
        self,
        start_x: int,
        start_y: int,
        end_x: int,
        end_y: int,
        duration: float = 0.5,
    ) -> None:
        """从起点坐标拖动到终点坐标，适用于自定义距离的滑动操作。"""

        self.driver.execute_script(
            "mobile: dragFromToForDuration",
            {
                "duration": duration,
                "fromX": start_x,
                "fromY": start_y,
                "toX": end_x,
                "toY": end_y,
            },
        )

    def scroll_until_visible(
        self,
        locator: Locator,
        direction: str = "up",
        max_swipes: int = 5,
    ) -> WebElement:
        """重复滑动查找元素，超过最大次数后交由默认等待抛出超时异常。"""

        for _ in range(max_swipes):
            if self.is_displayed(locator, timeout=0.5):
                return self.find_visible(locator)
            self.swipe(direction)
        return self.find_visible(locator)

    @allure.step("原生滚动到元素：{locator}")
    def scroll_to_element(self, locator: Locator, timeout: float | None = None) -> WebElement:
        """由 XCTest 自动计算滚动方向与距离，避免整屏滑动跳过中间卡片。"""

        element = self.find(locator, timeout)
        self.driver.execute_script("mobile: scrollToElement", {"elementId": element.id})
        return self.find_visible(locator, timeout)

    def hide_keyboard(self) -> bool:
        """尝试收起软键盘，并兼容 iOS 数字键盘只能点击“收起”的情况。"""

        keyboard_locator: Locator = (AppiumBy.CLASS_NAME, "XCUIElementTypeKeyboard")
        if not self.is_present(keyboard_locator, timeout=0.5):
            return False
        try:
            self.driver.hide_keyboard()
        except WebDriverException:
            pass

        if self.is_present(keyboard_locator, timeout=0.5):
            dismiss_locator: Locator = (AppiumBy.ACCESSIBILITY_ID, "收起")
            if self.tap_if_present(dismiss_locator, timeout=1):
                return self.wait_until_gone(keyboard_locator, timeout=3)
        return not self.is_present(keyboard_locator, timeout=0.5)

    def press_back(self) -> None:
        """执行驱动的返回操作。"""

        self.driver.back()

    def activate_app(self, bundle_id: str) -> None:
        """将指定 Bundle ID 的应用切换到前台。"""

        self.driver.activate_app(bundle_id)

    def terminate_app(self, bundle_id: str) -> bool:
        """终止指定 Bundle ID 的应用并返回操作结果。"""

        return bool(self.driver.terminate_app(bundle_id))

    def active_bundle_id(self) -> str:
        """返回当前前台应用的 Bundle ID，获取失败时返回空字符串。"""

        app_info = self.driver.execute_script("mobile: activeAppInfo")
        if not isinstance(app_info, dict):
            return ""
        return str(app_info.get("bundleId", ""))

    def available_contexts(self) -> list[str]:
        """返回当前会话可用的原生和 WebView 上下文名称。"""

        return [str(context) for context in self.driver.contexts]

    def switch_to_context(self, context_name: str) -> None:
        """切换到指定的 Appium 上下文。"""

        self.driver.switch_to.context(context_name)

    def switch_to_native_context(self) -> None:
        """切换回 iOS 原生页面上下文。"""

        self.switch_to_context("NATIVE_APP")

    def switch_to_webview(self, timeout: float | None = None) -> str:
        """等待首个 WebView 上下文出现，完成切换并返回上下文名称。"""

        def first_webview(_: WebDriver) -> str | bool:
            """从当前可用上下文中查找第一个 WebView。"""

            return next(
                (context for context in self.available_contexts() if "WEBVIEW" in context),
                False,
            )

        context_name = self.wait_until(first_webview, timeout)
        self.switch_to_context(context_name)
        return context_name

    def is_native_context(self) -> bool:
        """判断当前是否处于原生页面上下文。"""

        return self.driver.current_context == "NATIVE_APP"

    def page_source(self) -> str:
        """返回当前页面的 XML 结构。"""

        return self.driver.page_source

    def has_page_source(self) -> bool:
        """判断当前页面是否包含非空的 XML 结构。"""

        return bool(self.page_source().strip())

    def screenshot(self) -> bytes:
        """以 PNG 字节形式截取当前设备屏幕。"""

        return self.driver.get_screenshot_as_png()

    def save_screenshot(self, file_path: str) -> bool:
        """将当前设备截图保存到指定文件路径。"""

        return self.driver.save_screenshot(file_path)

    def attach_screenshot(self, name: str = "页面截图") -> None:
        """将当前设备截图作为 PNG 附件添加到 Allure 报告。"""

        allure.attach(
            self.screenshot(),
            name=name,
            attachment_type=allure.attachment_type.PNG,
        )

    def attach_page_source(self, name: str = "页面结构") -> None:
        """将当前页面 XML 结构作为附件添加到 Allure 报告。"""

        allure.attach(
            self.page_source(),
            name=name,
            attachment_type=allure.attachment_type.XML,
        )
