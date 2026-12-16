from unittest.mock import Mock

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.core.ui_prerequisites import DeviceConnectionRequired, IntegrationCatalogUnavailable
from mobile_ui.locators.loona.settings_menu_locators import SettingsMenuLocators
from mobile_ui.pages.loona import AppManagementPage, SettingsMenuPage


def test_module_tap_uses_visible_text_instead_of_blank_card_center():
    """复现大卡片中心无点击内容的布局，动作应落在唯一文案的矩形内。"""
    page = SettingsMenuPage(Mock())
    page.ensure_loaded = Mock()
    button, label = Mock(), Mock()
    label.is_displayed.return_value = True
    button.find_elements.return_value = [label]
    page.find_visible = Mock(return_value=button)
    page.visible_tap_point = Mock(return_value=(20, 40))
    page.tap_coordinates = Mock()
    page.wait_until = Mock(side_effect=lambda callback, **_: callback(None))
    page.is_displayed = Mock(return_value=False)
    page._open_module(SettingsMenuLocators.APP_MANAGEMENT_BUTTON)
    page.visible_tap_point.assert_called_once_with(label)
    page.tap_coordinates.assert_called_once_with(20, 40)


def test_explicit_hardware_gate_is_preserved_as_unmet_prerequisite():
    """App明确要求连接时返回真实前置阻塞，不伪造进入说明页或自动连接硬件。"""
    page = SettingsMenuPage(Mock())
    page.ensure_loaded = Mock()
    control = Mock()
    control.find_elements.return_value = []
    page.find_visible = Mock(return_value=control)
    page.visible_tap_point = Mock(return_value=(20, 40))
    page.tap_coordinates = Mock()
    page.driver.get_settings.return_value = {"waitForIdleTimeout": 10}
    page.wait_until = Mock(side_effect=lambda callback, **_: callback(None))
    page.is_displayed = Mock(side_effect=[True, False])
    with pytest.raises(DeviceConnectionRequired):
        page._open_module(SettingsMenuLocators.DEVICE_SETTINGS_BUTTON)
    assert page.is_displayed.call_count == 1
    page.driver.update_settings.assert_called_with({"waitForIdleTimeout": 10})


def test_catalog_error_is_not_misreported_as_missing_gmail_locator():
    """明确的请求超时应报告应用目录失败，不能等待Gmail后误诊定位器变化。"""
    page = AppManagementPage(Mock())
    page.find_visible = Mock()
    page.wait_until = Mock(side_effect=TimeoutException())
    page.is_displayed = Mock(return_value=True)
    page.find = Mock()
    with pytest.raises(IntegrationCatalogUnavailable, match="请求超时"):
        page.wait_until_loaded()
    page.find.assert_not_called()


def test_catalog_old_error_during_new_loading_waits_for_real_cards():
    """旧错误仍在时卡片可随后加载，不能用旧提示提前结束新请求的等待。"""
    page = AppManagementPage(Mock())
    page.find_visible = Mock()
    page.find = Mock()
    page.is_present = Mock(side_effect=[False, True])
    page.is_displayed = Mock(return_value=True)
    observed = []

    def wait_until(condition, timeout):
        """模拟两帧实际加载：首帧仅旧错误，次帧出现正式卡片。"""
        for _ in range(2):
            result = condition(None)
            observed.append(bool(result))
            if result:
                return result
        raise TimeoutException()

    page.wait_until = wait_until
    assert page.wait_until_loaded() is page
    assert observed == [False, True]
    page.is_displayed.assert_not_called()


def test_catalog_deadline_without_explicit_error_keeps_original_timeout():
    """卡片到期未出现且没有明确目录错误时，不捏造请求失败或自动重试。"""
    page = AppManagementPage(Mock())
    page.find_visible = Mock()
    error = TimeoutException()
    page.wait_until = Mock(side_effect=error)
    page.is_displayed = Mock(return_value=False)
    with pytest.raises(TimeoutException) as actual:
        page.wait_until_loaded()
    assert actual.value is error


def catalog_retry_page():
    """提供唯一已确认国际版前台和重试按钮，不模拟任何网络响应或绑定写入。"""
    driver = Mock()
    driver.capabilities = {"bundleId": "com.keyirobot.loona-dm"}
    page = AppManagementPage(driver)
    page.active_bundle_id = Mock(return_value="com.keyirobot.loona-dm")
    page.find_visible = Mock()
    page.is_displayed = Mock(return_value=True)
    page.find_all = Mock(return_value=[Mock()])
    page.tap_visible_area = Mock()
    page.wait_until_loaded = Mock(return_value=page)
    return page


def test_recovery_catalog_retry_clicks_once_and_requires_real_loading():
    """已核验错误页仅点击一次，随后仍等待真实目录，不能直接返回成功。"""
    page = catalog_retry_page()
    assert page.retry_catalog_once() is page
    page.tap_visible_area.assert_called_once()
    page.wait_until_loaded.assert_called_once_with(timeout=30)


@pytest.mark.parametrize("foreground", ["other.app", ""])
def test_catalog_retry_never_clicks_outside_target(foreground):
    """前台丢失或为其他应用时不点击看似相同的重试按钮。"""
    page = catalog_retry_page()
    page.active_bundle_id.return_value = foreground
    with pytest.raises(RuntimeError, match="停止点击"):
        page.retry_catalog_once()
    page.tap_visible_area.assert_not_called()


def test_ambiguous_catalog_retry_control_is_not_clicked():
    """多个可见按钮时停止，不取第一个按钮或猜坐标。"""
    page = catalog_retry_page()
    page.find_all.return_value = [Mock(), Mock()]
    with pytest.raises(AssertionError, match="不唯一"):
        page.retry_catalog_once()
    page.tap_visible_area.assert_not_called()


def test_catalog_retry_failure_is_propagated_without_another_click():
    """一次重试后目录仍失败，继续上报失败，不循环点击。"""
    page = catalog_retry_page()
    page.wait_until_loaded.side_effect = IntegrationCatalogUnavailable("still_unavailable")
    with pytest.raises(IntegrationCatalogUnavailable):
        page.retry_catalog_once()
    page.tap_visible_area.assert_called_once()
