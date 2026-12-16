from unittest.mock import Mock, patch

import pytest
from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import TimeoutException

from mobile_ui.pages.loona import RegistrationPage


def test_auth_dismiss_falls_back_to_the_visible_toolbar_area():
    """复现原生收起点击后键盘仍在的情况，改用可见位置且确认消失才返回成功。"""
    page = RegistrationPage(Mock())
    page.is_displayed = Mock(return_value=True)
    page.tap_visible_area = Mock()
    page.wait_until_gone = Mock(return_value=True)
    with patch("mobile_ui.pages.base_page.BasePage.hide_keyboard", side_effect=TimeoutException()):
        assert page.hide_keyboard() is True
    page.tap_visible_area.assert_called_once_with(
        (AppiumBy.ACCESSIBILITY_ID, "收起"), vertical_offset=10
    )
    page.wait_until_gone.assert_called_once_with(
        (AppiumBy.CLASS_NAME, "XCUIElementTypeKeyboard"), timeout=2
    )


def test_auth_dismiss_can_defocus_on_a_noninteractive_public_title():
    """工具栏未能生效时只点当前认证标题，不点击其他业务按钮来掩盖键盘问题。"""
    page = RegistrationPage(Mock())
    page.is_displayed = Mock(
        side_effect=lambda locator, **_: (
            locator[1] in {"XCUIElementTypeKeyboard", "收起"} or "账户注册" in locator[1]
        )
    )
    page.tap_visible_area = Mock()
    page.wait_until_gone = Mock(side_effect=[TimeoutException(), TimeoutException(), True])
    with patch("mobile_ui.pages.base_page.BasePage.hide_keyboard", return_value=False):
        assert page.hide_keyboard() is True
    assert page.tap_visible_area.call_count == 3
    assert "账户注册" in page.tap_visible_area.call_args.args[0][1]


def test_visible_submit_button_does_not_override_an_unresolved_keyboard():
    """按钮虽被AX标记可见，只要键盘未收起就不能提交，也不能滚动后偷偷点击。"""
    page = RegistrationPage(Mock())
    page.hide_keyboard = Mock(side_effect=TimeoutException())
    page.is_displayed = Mock(return_value=True)
    page.tap_visible_area = Mock()
    page.scroll_to_element = Mock()
    with pytest.raises(TimeoutException, match="未点击"):
        page.submit_auth_form(("synthetic", "submit"))
    assert page.hide_keyboard.call_count == 2
    page.tap_visible_area.assert_not_called()
    page.scroll_to_element.assert_not_called()


def test_auth_dismiss_never_uses_the_generic_keyboard_action():
    """通用收键盘可能触发认证页提交；认证页只能操作明确的收起工具栏。"""
    page = RegistrationPage(Mock())
    page.is_displayed = Mock(return_value=True)
    page.tap_visible_area = Mock()
    page.wait_until_gone = Mock(return_value=True)
    with patch("mobile_ui.pages.base_page.BasePage.hide_keyboard") as generic:
        assert page.hide_keyboard() is True
    generic.assert_not_called()
    page.driver.hide_keyboard.assert_not_called()
