from __future__ import annotations

import allure

from mobile_ui.locators.loona.screen_mirroring_locators import (
    ScreenMirroringLocators,
)
from mobile_ui.pages.base_page import BasePage


class ScreenMirroringPage(BasePage):
    """电脑同屏功能引导与二维码扫描页页面对象。"""

    def wait_until_loaded(self, timeout: float = 20) -> ScreenMirroringPage:
        """等待电脑同屏页的分页指示器和扫码入口显示。"""

        self.find_visible(ScreenMirroringLocators.PAGE_INDICATOR, timeout)
        self.find_visible(ScreenMirroringLocators.SCAN_QR_BUTTON, timeout)
        return self

    def is_loaded(self) -> bool:
        """判断当前是否处于电脑同屏引导页。"""

        return self.is_displayed(ScreenMirroringLocators.PAGE_INDICATOR)

    def current_page(self) -> int:
        """读取当前引导页序号，无法解析时返回零。"""

        value = self.value_of(ScreenMirroringLocators.PAGE_INDICATOR) or ""
        for page_number in range(1, 4):
            if str(page_number) in value:
                return page_number
        return 0

    @allure.step("切换到电脑同屏引导第 {page_number} 页")
    def go_to_page(self, page_number: int) -> ScreenMirroringPage:
        """通过左右滑动切换到指定的电脑同屏引导页。"""

        if page_number not in {1, 2, 3}:
            raise ValueError("电脑同屏引导页序号只能是 1、2 或 3")

        for _ in range(3):
            current = self.current_page()
            if current == page_number:
                return self
            self.swipe_left() if current < page_number else self.swipe_right()
            self.wait_until(lambda _: self.current_page() == page_number, timeout=8)
        return self

    def is_page_content_visible(self, page_number: int) -> bool:
        """判断指定引导页的标题与图片是否同时显示。"""

        page_elements = {
            1: (
                ScreenMirroringLocators.FIRST_PAGE_TITLE,
                ScreenMirroringLocators.FIRST_PAGE_IMAGE,
            ),
            2: (
                ScreenMirroringLocators.SECOND_PAGE_TITLE,
                ScreenMirroringLocators.SECOND_PAGE_IMAGE,
            ),
            3: (
                ScreenMirroringLocators.THIRD_PAGE_TITLE,
                ScreenMirroringLocators.THIRD_PAGE_IMAGE,
            ),
        }
        if page_number not in page_elements:
            raise ValueError("电脑同屏引导页序号只能是 1、2 或 3")
        return all(self.is_displayed(locator) for locator in page_elements[page_number])

    @allure.step("打开电脑同屏二维码扫描器")
    def open_qr_scanner(self) -> None:
        """点击扫描二维码按钮并等待扫描页显示。"""

        self.tap(ScreenMirroringLocators.SCAN_QR_BUTTON)
        self.find_visible(ScreenMirroringLocators.VISIBLE_SCANNER_DESCRIPTION)

    def is_qr_scanner_loaded(self) -> bool:
        """通过扫描页描述文案判断二维码扫描器是否已打开。"""

        return self.is_displayed(ScreenMirroringLocators.VISIBLE_SCANNER_DESCRIPTION)

    @allure.step("关闭电脑同屏二维码扫描器")
    def close_qr_scanner(self) -> ScreenMirroringPage:
        """点击扫描页返回按钮并回到电脑同屏引导页。"""

        self.tap(ScreenMirroringLocators.BACK_BUTTON)
        return self.wait_until_loaded()

    @allure.step("退出电脑同屏模块")
    def go_back(self) -> None:
        """点击返回按钮离开电脑同屏模块。"""

        self.tap(ScreenMirroringLocators.BACK_BUTTON)
