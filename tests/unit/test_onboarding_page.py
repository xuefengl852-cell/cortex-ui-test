from __future__ import annotations

from unittest.mock import Mock, patch

import pytest

from mobile_ui.data import load_yaml_data
from mobile_ui.locators.loona.onboarding_locators import OnboardingLocators
from mobile_ui.pages.loona.onboarding_page import OnboardingPage


@pytest.mark.parametrize("step", range(5))
def test_step_identifiers_and_buttons_are_unambiguous(step: int) -> None:
    """验证同ID下同时限制按钮类型和操作标签，避免匹配隐藏容器或返回。"""

    locator = OnboardingLocators.primary_button(step)
    assert "type == 'XCUIElementTypeButton'" in locator[1]
    assert f"name == 'onboarding.tutorial.{step}'" in locator[1]
    label = "完成" if step == 4 else "下一步"
    assert f"label == '{label}'" in locator[1]
    assert OnboardingPage.parse_step(f"onboarding.tutorial.{step}") == step


@pytest.mark.parametrize("step", (-1, 5, 999, True, 1.0, "1", None))
def test_invalid_step_is_rejected(step: object) -> None:
    """验证非法页序在发出任何设备操作前被拒绝。"""

    with pytest.raises(ValueError):
        OnboardingLocators.primary_button(step)


@pytest.mark.parametrize(
    "identifier",
    ("onboarding.tutorial.5", "onboarding.tutorial.01", "onboarding.tutorial.1.back", "下一步", ""),
)
def test_unknown_version_identifier_fails_closed(identifier: str) -> None:
    """验证新增页面或旧版标签不会被悄悄识别成新版引导成功。"""

    with pytest.raises(ValueError):
        OnboardingPage.parse_step(identifier)


@pytest.mark.parametrize("value,expected", [("第1页（共3页）", (1, 3)), ("第3页（共3页）", (3, 3))])
def test_carousel_indicator_parser(value: str, expected: tuple[int, int]) -> None:
    """验证读取原生分页数据，不依赖不可见分页圆点的点击坐标。"""

    assert OnboardingPage.parse_carousel_page(value) == expected


@pytest.mark.parametrize(
    "value", ("", "1 / 3", "第0页（共3页）", "第4页（共3页）", "第1页（共0页）")
)
def test_invalid_carousel_indicator_is_rejected(value: str) -> None:
    """验证分页缺失或越界时不能当作首卡通过。"""

    with pytest.raises(ValueError):
        OnboardingPage.parse_carousel_page(value)


def test_duplicate_primary_buttons_are_not_a_loaded_page() -> None:
    """验证转场中多个主按钮同时出现时不误判页面已稳定。"""

    page = OnboardingPage(Mock())
    page.find_all = Mock(return_value=[Mock(), Mock()])
    assert not page.is_loaded()
    with pytest.raises(ValueError, match="唯一"):
        page.current_step()


@pytest.mark.parametrize("step", range(4))
def test_next_click_waits_for_exact_next_step(step: int) -> None:
    """验证一次前进使用当前页唯一按钮，并等待恰好下一页而非仅XML变化。"""

    page = OnboardingPage(Mock())
    page.current_step = Mock(return_value=step)
    page.tap = Mock()
    page.wait_until_loaded = Mock(return_value=page)
    assert page.next_step() is page
    page.tap.assert_called_once_with(OnboardingLocators.primary_button(step))
    page.wait_until_loaded.assert_called_once_with(step + 1)


def test_last_next_and_first_back_do_not_send_taps() -> None:
    """验证首末页错误动作不会误点其他页面或提前完成。"""

    page = OnboardingPage(Mock())
    page.tap = Mock()
    page.current_step = Mock(return_value=4)
    with pytest.raises(ValueError):
        page.next_step()
    page.current_step.return_value = 0
    with pytest.raises(ValueError):
        page.previous_step()
    with pytest.raises(ValueError):
        page.complete()
    page.tap.assert_not_called()


def test_cleanup_does_not_touch_a_closed_tutorial() -> None:
    """验证已经完成的回看不会在清理阶段再次点击设置菜单或退出登录。"""

    page = OnboardingPage(Mock())
    page.is_loaded = Mock(return_value=False)
    page.go_to_step = Mock()
    page.finish_review_if_open()
    page.go_to_step.assert_not_called()


def test_cleanup_completes_only_the_open_review() -> None:
    """验证清理只完成本夹具打开的回看，不调用重装、重置或注销。"""

    page = OnboardingPage(Mock())
    page.is_loaded = Mock(return_value=True)
    page.go_to_step = Mock(return_value=page)
    page.complete = Mock()
    page.finish_review_if_open()
    page.go_to_step.assert_called_once_with(4)
    page.complete.assert_called_once_with()


def test_intro_exit_rejects_content_pages_before_any_tap() -> None:
    """退出操作只用于介绍页，内容页必须通过逐页返回或末页完成。"""
    page = OnboardingPage(Mock())
    page.current_step = Mock(return_value=2)
    page.tap = Mock()
    with pytest.raises(ValueError, match="介绍首屏"):
        page.exit_from_intro()
    page.tap.assert_not_called()


def test_review_cleanup_failure_still_restores_device_idle_setting() -> None:
    """回看收尾失败也不能把临时视频查询设置遗留给下一模块。"""
    from tests.fixtures.onboarding_fixtures import global_product_guide_page

    driver, menu, page = Mock(), Mock(), Mock()
    driver.get_settings.return_value = {"waitForIdleTimeout": 10}
    page.finish_review_if_open.side_effect = RuntimeError("synthetic cleanup failure")
    with patch("tests.fixtures.onboarding_fixtures.OnboardingPage", return_value=page):
        context = global_product_guide_page.__wrapped__(driver, menu)
        assert next(context) is page
        with pytest.raises(RuntimeError, match="cleanup"):
            next(context)
    driver.update_settings.assert_called_with({"waitForIdleTimeout": 10})


def test_public_tutorial_data_covers_every_step_and_card() -> None:
    """验证五页中文预期和全部卡片均有正文，数据不混入账号或凭据。"""

    data = load_yaml_data("loona/global/onboarding.yaml")
    assert data["step_count"] == len(data["steps"]) == 5
    assert [step["index"] for step in data["steps"]] == list(range(5))
    for step in data["steps"]:
        assert step["title"] and step["description"] and step["button"]
        if step["index"] in OnboardingLocators.CAROUSEL_STEPS:
            assert len(step["cards"]) == {1: 3, 2: 3, 3: 2}[step["index"]]
            assert all(card["title"] and card["description"] for card in step["cards"])
    assert "password" not in str(data).lower()
