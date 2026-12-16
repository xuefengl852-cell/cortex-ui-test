from __future__ import annotations

import re

import allure

from mobile_ui.locators.loona.onboarding_locators import OnboardingLocators
from mobile_ui.pages.base_page import BasePage


class OnboardingPage(BasePage):
    """正式设置入口的五页产品使用引导，独立于个人档案和旧版四页说明。"""

    @staticmethod
    def parse_step(identifier: str) -> int:
        """解析实际控件标识，新增页或非法标识必须显式报错而不是误判通过。"""

        match = re.fullmatch(r"onboarding\.tutorial\.([0-4])", identifier)
        if match is None:
            raise ValueError(f"未知产品使用引导标识：{identifier}")
        return int(match[1])

    @staticmethod
    def parse_carousel_page(value: str) -> tuple[int, int]:
        """解析原生中文分页值，确认当前页和总页数有效。"""

        match = re.fullmatch(r"第(\d+)页（共(\d+)页）", value)
        if match is None:
            raise ValueError(f"未知卡片分页值：{value}")
        current, total = map(int, match.groups())
        if not 1 <= current <= total:
            raise ValueError("卡片分页值越界")
        return current, total

    def current_step(self) -> int:
        """读取唯一可见主按钮，避免同ID隐藏容器和返回按钮造成歧义。"""

        buttons = self.find_all(OnboardingLocators.PRIMARY_BUTTON)
        if len(buttons) != 1:
            raise ValueError(f"应有唯一引导主按钮，实际为{len(buttons)}个")
        return self.parse_step(buttons[0].get_attribute("name") or "")

    def is_loaded(self) -> bool:
        """判断当前是否为已识别的产品使用引导页面。"""

        buttons = self.find_all(OnboardingLocators.PRIMARY_BUTTON)
        return (
            len(buttons) == 1
            and re.fullmatch(r"onboarding\.tutorial\.[0-4]", buttons[0].get_attribute("name") or "")
            is not None
        )

    def wait_until_loaded(self, step: int = 0, timeout: float = 20) -> OnboardingPage:
        """等待目标页主按钮出现，并确认只显示一个有效页序。"""

        OnboardingLocators.validate_step(step)
        self.find_visible(OnboardingLocators.primary_button(step), timeout)
        self.wait_until(lambda _: self.is_loaded() and self.current_step() == step, timeout)
        return self

    def has_text(self, value: str) -> bool:
        """检查目标正文真实可见，不使用页面XML中隐藏文案充当断言。"""

        return self.is_displayed(OnboardingLocators.text(value), timeout=2)

    def has_back_button(self) -> bool:
        """判断本页是否提供可见返回按钮，首屏应不提供。"""

        return self.is_displayed(OnboardingLocators.BACK_BUTTON, timeout=0.5)

    def primary_label(self) -> str:
        """读取主按钮标签，区分下一步和完成。"""

        return self.attribute_of(OnboardingLocators.primary_button(self.current_step()), "label")

    def is_primary_enabled(self) -> bool:
        """确认主按钮可操作，不把存在但禁用的按钮算成功。"""

        return self.is_enabled(OnboardingLocators.primary_button(self.current_step()))

    def progress_value(self) -> str:
        """读取四个内容页的进度，首个介绍页不调用此方法。"""

        return self.attribute_of(OnboardingLocators.PROGRESS, "value")

    def has_video(self) -> bool:
        """确认介绍页视频容器可见；不将容器存在冒充声音或连续播放已验证。"""

        return self.is_displayed(OnboardingLocators.VIDEO)

    @allure.step("产品使用引导进入下一页")
    def next_step(self) -> OnboardingPage:
        """点击当前页下一步并等待恰好前进一页，末页不能隐式完成。"""

        before = self.current_step()
        if before == OnboardingLocators.STEP_COUNT - 1:
            raise ValueError("末页请显式调用complete，不能当作下一步")
        self.tap(OnboardingLocators.primary_button(before))
        return self.wait_until_loaded(before + 1)

    @allure.step("产品使用引导返回上一页")
    def previous_step(self) -> OnboardingPage:
        """返回恰好上一页；首屏返回属于退出回看，需显式调用 exit_from_intro。"""

        before = self.current_step()
        if before == 0:
            raise ValueError("介绍首屏没有返回按钮")
        self.tap(OnboardingLocators.BACK_BUTTON)
        return self.wait_until_loaded(before - 1)

    @allure.step("从产品引导首屏返回设置")
    def exit_from_intro(self) -> None:
        """只允许介绍首屏退出回看，等待引导关闭后由用例核验设置菜单。"""
        if self.current_step() != 0:
            raise ValueError("只有介绍首屏允许直接退出回看")
        self.tap(OnboardingLocators.BACK_BUTTON)
        self.wait_until_gone(OnboardingLocators.PRIMARY_BUTTON)

    def go_to_step(self, target: int) -> OnboardingPage:
        """有边界地按正式前进/返回路径进入目标页，不使用Debug快捷跳转。"""

        OnboardingLocators.validate_step(target)
        for _ in range(OnboardingLocators.STEP_COUNT):
            current = self.current_step()
            if current == target:
                return self
            if current < target:
                self.next_step()
            else:
                self.previous_step()
        raise AssertionError("引导未在五次导航内到达目标页")

    def carousel_page(self) -> tuple[int, int]:
        """读取邮件、日历或消息示例的当前页及总数。"""

        if self.current_step() not in OnboardingLocators.CAROUSEL_STEPS:
            raise ValueError("当前页没有示例轮播")
        value = self.attribute_of(OnboardingLocators.CAROUSEL_INDICATOR, "value")
        return self.parse_carousel_page(value)

    @allure.step("产品使用引导滑动示例卡片：{direction}")
    def swipe_carousel(self, direction: str) -> None:
        """只滑动轮播容器，等待页码更新或边界保持，并保证主流程不变。"""

        if direction not in {"left", "right"}:
            raise ValueError("示例轮播仅支持left或right")
        step = self.current_step()
        current, total = self.carousel_page()
        expected = max(1, min(total, current + (1 if direction == "left" else -1)))
        self.swipe(direction, OnboardingLocators.CAROUSEL)
        self.wait_until(
            lambda _: self.current_step() == step and self.carousel_page() == (expected, total)
        )

    def go_to_carousel_page(self, target: int) -> None:
        """进入指定卡片，拒绝越界编号且不跨越当前引导内容页。"""

        current, total = self.carousel_page()
        if type(target) is not int or not 1 <= target <= total:
            raise ValueError("示例轮播页码越界")
        for _ in range(total):
            current, _ = self.carousel_page()
            if current == target:
                return
            self.swipe_carousel("left" if current < target else "right")
        raise AssertionError("示例轮播未到达指定页")

    @allure.step("完成产品使用引导")
    def complete(self) -> None:
        """只允许末页显式完成，并等待引导真正关闭。"""

        if self.current_step() != OnboardingLocators.STEP_COUNT - 1:
            raise ValueError("只有多工具协作末页可以完成")
        self.tap(OnboardingLocators.primary_button(4))
        self.wait_until_gone(OnboardingLocators.PRIMARY_BUTTON)

    def finish_review_if_open(self) -> None:
        """夹具结束时完成尚未关闭的设置回看流程；不重置账号或首次使用标志。"""

        if self.is_loaded():
            self.go_to_step(4).complete()
