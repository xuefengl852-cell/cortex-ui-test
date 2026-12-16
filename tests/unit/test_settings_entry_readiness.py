from unittest.mock import Mock

import pytest
from selenium.common.exceptions import StaleElementReferenceException

from mobile_ui.locators.loona import AccountSettingsLocators, LoonaHomeLocators
from mobile_ui.pages.loona import AccountSettingsPage

BUNDLE = "com.keyirobot.loona-dm"


@pytest.mark.parametrize("interactive", (True, False))
def test_visible_enabled_gear_is_not_tapped_until_ios_reports_it_hittable(interactive):
    """入口虽可见启用，仍须等iOS确认未被遮挡后才允许唯一一次点击。"""
    driver = Mock(capabilities={"bundleId": BUNDLE})
    element = Mock()
    element.is_displayed.return_value = True
    element.is_enabled.return_value = True
    checks = []

    def hittable(name):
        """模拟转场期间不可命中、结束后可命中的真实状态变化。"""
        assert name == "hittable"
        value = "false" if not checks else "true"
        checks.append(value)
        return value

    element.get_attribute.side_effect = hittable
    driver.find_elements.return_value = [element]
    page = AccountSettingsPage(driver, poll_frequency=0.001)
    page.active_bundle_id = Mock(return_value=BUNDLE)
    clicks = []
    page.is_displayed = Mock(
        side_effect=lambda locator, **_: (
            bool(clicks)
            if locator == AccountSettingsLocators.LOGOUT_BUTTON
            else interactive and locator == LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON
        )
    )

    def tap():
        """断言实际点击只能发生在最近一次命中检查成功之后。"""
        assert checks[-1] == "true"
        clicks.append(
            LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON
            if interactive
            else AccountSettingsLocators.OPEN_SETTINGS_BUTTON
        )

    element.click.side_effect = tap
    page.tap_visible_area = Mock()
    page.find_visible = Mock()
    page.open_settings()
    expected = (
        LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON
        if interactive
        else AccountSettingsLocators.OPEN_SETTINGS_BUTTON
    )
    assert checks == ["false", "true"]
    assert clicks == [expected]
    page.tap_visible_area.assert_not_called()


def test_foreground_change_while_waiting_prevents_tapping_another_app():
    """等待入口时前台被切换，应停止操作，不能点击另一应用中的同名控件。"""
    driver = Mock(capabilities={"bundleId": BUNDLE})
    element = Mock()
    element.is_displayed.return_value = True
    element.is_enabled.return_value = True
    element.get_attribute.return_value = "true"
    driver.find_elements.return_value = [element]
    page = AccountSettingsPage(driver)
    page.active_bundle_id = Mock(side_effect=[BUNDLE, "com.example.interrupting-app"])
    page.is_displayed = Mock(
        side_effect=lambda locator, **_: locator == LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON
    )
    page.tap_visible_area = Mock()
    with pytest.raises(RuntimeError, match="离开前台"):
        page.open_settings()
    element.click.assert_not_called()
    page.tap_visible_area.assert_not_called()


def test_stale_settings_entry_does_not_fall_back_to_an_unverified_coordinate():
    """入口重绘后旧元素失效必须停止，不能把原点击位置用于新页面。"""
    driver = Mock(capabilities={"bundleId": BUNDLE})
    page = AccountSettingsPage(driver)
    page.active_bundle_id = Mock(return_value=BUNDLE)
    page.is_displayed = Mock(return_value=False)
    entry = Mock()
    entry.click.side_effect = StaleElementReferenceException()
    page.find_hittable = Mock(return_value=entry)
    page.tap_visible_area = Mock()
    with pytest.raises(StaleElementReferenceException):
        page.open_settings()
    entry.click.assert_called_once_with()
    page.tap_visible_area.assert_not_called()
