from __future__ import annotations

from typing import Any

import allure
import pytest

from mobile_ui.config import TestSettings as Settings
from mobile_ui.locators.loona.onboarding_locators import OnboardingLocators
from mobile_ui.pages.loona import OnboardingPage, SettingsMenuPage

pytestmark = [
    pytest.mark.ios,
    pytest.mark.settings,
    pytest.mark.global_app,
    pytest.mark.requires_auth_data,
    pytest.mark.onboarding,
]


def assert_card(page: OnboardingPage, expected: dict[str, Any]) -> None:
    """在用例层断言当前卡片标题和示例正文，不将断言藏到页面动作里。"""

    assert page.has_text(expected["title"])
    assert page.has_text(expected["description"])


@allure.epic("Loona iOS 国际版")
@allure.feature("重构后产品使用引导")
class TestGlobalProductGuideUI:
    """覆盖正式入口回看流程；首次自动触发另需无旁路的新用户测试条件。"""

    @pytest.mark.parametrize(
        "step", range(5), ids=("intro", "mail", "calendar", "messages", "collaboration")
    )
    @allure.title("引导第{step}页正文、控件、进度及首末页差异")
    def test_page_content(
        self,
        step: int,
        global_product_guide_page: OnboardingPage,
        global_onboarding_data: dict[str, Any],
    ) -> None:
        """逐页校验文案和按钮，首屏有返回和视频，末页有完成与三条协作示例。"""

        page = global_product_guide_page.go_to_step(step)
        expected = global_onboarding_data["steps"][step]
        assert page.current_step() == step
        assert page.has_text(expected["title"])
        assert page.has_text(expected["description"])
        assert page.primary_label() == expected["button"]
        assert page.is_primary_enabled()
        assert page.has_back_button() == expected["has_back"]
        if expected["progress"] is None:
            assert not page.is_present(OnboardingLocators.PROGRESS)
            assert page.has_video()
        else:
            assert page.progress_value() == expected["progress"]
        for text in expected.get("examples", []):
            assert page.has_text(text)
        if step in OnboardingLocators.CAROUSEL_STEPS:
            assert page.carousel_page() == (1, len(expected["cards"]))
            assert_card(page, expected["cards"][0])

    @allure.title("完整前进链路严格按五页顺序展示，不启动外部授权")
    def test_forward_sequence(
        self, global_product_guide_page: OnboardingPage, settings: Settings
    ) -> None:
        """从介绍到协作每次只前进一页，保持被测应用为前台且不打开第三方OAuth。"""

        page = global_product_guide_page
        for step in range(5):
            assert page.current_step() == step
            assert page.active_bundle_id() == settings.ios.bundle_id
            if step < 4:
                page.next_step()

    @pytest.mark.parametrize("step", (1, 2, 3, 4))
    @allure.title("引导第{step}页返回恰好上一页，并可再次前进")
    def test_back_and_forward(
        self,
        step: int,
        global_product_guide_page: OnboardingPage,
        global_onboarding_data: dict[str, Any],
    ) -> None:
        """覆盖四个返回入口，不把同ID的返回按钮误当下一步。"""

        page = global_product_guide_page.go_to_step(step)
        page.previous_step()
        assert page.current_step() == step - 1
        assert page.has_text(global_onboarding_data["steps"][step - 1]["title"])
        page.next_step()
        assert page.current_step() == step

    @pytest.mark.parametrize("step", OnboardingLocators.CAROUSEL_STEPS)
    @allure.title("第{step}内容页的所有示例卡片可正向及反向浏览")
    def test_all_carousel_cards(
        self,
        step: int,
        global_product_guide_page: OnboardingPage,
        global_onboarding_data: dict[str, Any],
    ) -> None:
        """遍历每张实际卡片，验证页码、标题、示例正文和主引导页序。"""

        page = global_product_guide_page.go_to_step(step)
        cards = global_onboarding_data["steps"][step]["cards"]
        for number in (*range(1, len(cards) + 1), *range(len(cards) - 1, 0, -1)):
            page.go_to_carousel_page(number)
            assert page.carousel_page() == (number, len(cards))
            assert page.current_step() == step
            assert_card(page, cards[number - 1])

    @pytest.mark.parametrize("step", OnboardingLocators.CAROUSEL_STEPS)
    @allure.title("第{step}内容页轮播首尾边界不越界、不绕回、不切换主步骤")
    def test_carousel_boundaries(
        self,
        step: int,
        global_product_guide_page: OnboardingPage,
        global_onboarding_data: dict[str, Any],
    ) -> None:
        """在首卡右滑和末卡左滑，校验保持原卡片及主流程位置。"""

        page = global_product_guide_page.go_to_step(step)
        cards = global_onboarding_data["steps"][step]["cards"]
        page.swipe_carousel("right")
        assert page.carousel_page() == (1, len(cards))
        assert_card(page, cards[0])
        page.go_to_carousel_page(len(cards))
        page.swipe_carousel("left")
        assert page.carousel_page() == (len(cards), len(cards))
        assert page.current_step() == step
        assert_card(page, cards[-1])

    @pytest.mark.parametrize("step", OnboardingLocators.CAROUSEL_STEPS)
    @allure.title("第{step}内容页离开再返回，卡片恢复首张且主进度正确")
    def test_carousel_resets_after_navigation(
        self,
        step: int,
        global_product_guide_page: OnboardingPage,
        global_onboarding_data: dict[str, Any],
    ) -> None:
        """确认跨主步骤后卡片状态按新版回看行为重置，不残留另一页的卡片内容。"""

        page = global_product_guide_page.go_to_step(step)
        cards = global_onboarding_data["steps"][step]["cards"]
        page.go_to_carousel_page(len(cards))
        page.next_step().previous_step()
        assert page.current_step() == step
        assert page.progress_value() == f"{step} / 4"
        assert page.carousel_page() == (global_onboarding_data["carousel_return_page"], len(cards))
        assert_card(page, cards[0])

    @allure.title("末页完成返回原设置菜单，保持已登录状态")
    def test_complete_returns_to_settings(
        self, global_product_guide_page: OnboardingPage, global_settings_menu_page: SettingsMenuPage
    ) -> None:
        """只在末页完成回看，断言六个设置入口恢复且引导已关闭。"""

        page = global_product_guide_page.go_to_step(4)
        page.complete()
        assert not page.is_loaded()
        assert global_settings_menu_page.wait_until_loaded().is_loaded()

    @allure.title("介绍首屏返回设置，再次进入仍从介绍页开始")
    def test_intro_back_exits_and_reopens(
        self, global_product_guide_page: OnboardingPage, global_settings_menu_page: SettingsMenuPage
    ) -> None:
        """验收新版首屏退出入口，不误前进、不注销且重新进入从第一页开始。"""
        page = global_product_guide_page
        assert page.current_step() == 0 and page.has_back_button()
        page.exit_from_intro()
        assert not page.is_loaded()
        assert global_settings_menu_page.wait_until_loaded().is_loaded()
        global_settings_menu_page.open_product_guide()
        assert page.current_step() == 0

    @allure.title("完成后可连续三次重新进入产品使用引导，每次从介绍页开始")
    def test_reopen_after_completion(
        self, global_product_guide_page: OnboardingPage, global_settings_menu_page: SettingsMenuPage
    ) -> None:
        """验证回看入口可重复使用，不需要注销、重装或重置硬件。"""

        page = global_product_guide_page
        for _ in range(3):
            page.go_to_step(4).complete()
            assert global_settings_menu_page.wait_until_loaded().is_loaded()
            global_settings_menu_page.open_product_guide()
            assert page.current_step() == 0

    @pytest.mark.parametrize("step", (0, 2, 4))
    @allure.title("引导第{step}页短暂切后台再恢复，保持当前主步骤")
    def test_background_resume(
        self,
        step: int,
        global_product_guide_page: OnboardingPage,
        global_onboarding_data: dict[str, Any],
    ) -> None:
        """覆盖首屏、中间页和末页的前后台切换，不将其当性能测试计时。"""

        page = global_product_guide_page.go_to_step(step)
        page.driver.background_app(2)
        page.wait_until_loaded(step)
        assert page.current_step() == step
        assert page.has_text(global_onboarding_data["steps"][step]["title"])
        assert page.is_primary_enabled()

    @allure.title("中断回看并重启App后，仍能恢复设置菜单并重新进入引导")
    def test_relaunch_can_reenter(
        self,
        global_product_guide_page: OnboardingPage,
        global_settings_menu_page: SettingsMenuPage,
        settings: Settings,
    ) -> None:
        """验证中断后不陷入不可恢复页；未规定重启续播策略，不伪造首次触发结论。"""

        page = global_product_guide_page.go_to_step(2)
        page.terminate_app(settings.ios.bundle_id)
        page.activate_app(settings.ios.bundle_id)
        page.finish_review_if_open()
        assert global_settings_menu_page.ensure_loaded().is_loaded()
        global_settings_menu_page.open_product_guide()
        assert page.current_step() == 0
