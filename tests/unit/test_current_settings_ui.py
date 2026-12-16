from __future__ import annotations

from unittest.mock import Mock

import pytest
import yaml
from selenium.common.exceptions import TimeoutException

from mobile_ui.data.agent_accounts import SERVICE_WORKBOOK_NAMES, load_agent_accounts
from mobile_ui.locators.loona import (
    AccountSettingsLocators,
    AppManagementLocators,
    DeviceSettingsLocators,
    LoonaHomeLocators,
    PersonalProfileLocators,
)
from mobile_ui.pages.loona import (
    AccountSettingsPage,
    AppManagementPage,
    DeviceSettingsPage,
    PersonalProfilePage,
    SettingsMenuPage,
)
from mobile_ui.pages.loona import settings_menu_page as menu_module

AUTO_WAKE_CONTROLS = (
    DeviceSettingsLocators.AUTO_WAKE_TITLE,
    DeviceSettingsLocators.AUTO_WAKE_DESCRIPTION,
    DeviceSettingsLocators.AUTO_WAKE_VIDEO,
    DeviceSettingsLocators.AUTO_WAKE_START_BUTTON,
    DeviceSettingsLocators.BACK_BUTTON,
)
PERSONAL_INFO_CONTROLS = (
    PersonalProfileLocators.PERSONAL_INFO_TITLE,
    PersonalProfileLocators.PERSONAL_INFO_SUBTITLE,
    PersonalProfileLocators.CALL_NAME_INPUT,
    PersonalProfileLocators.OCCUPATION_INPUT,
    PersonalProfileLocators.PREFERENCES_INPUT,
    PersonalProfileLocators.SAVE_AND_CONTINUE_BUTTON,
    PersonalProfileLocators.COMPLETE_LATER_BUTTON,
    PersonalProfileLocators.BACK_BUTTON,
)


def test_service_catalog_separates_current_ui_and_supported_authorization() -> None:
    """验证十四项列表与九项已有账号的授权范围分离，不再要求独立文档服务。"""

    expected = {
        "Gmail",
        "Google Calendar",
        "Google Drive",
        "Google Contacts",
        "Slack",
        "Notion",
        "Outlook Mail",
        "Outlook Calendar",
        "Outlook People",
    }
    assert set(SERVICE_WORKBOOK_NAMES) == expected
    assert set(AppManagementLocators.SERVICE_NAMES) == expected | {
        "Microsoft Teams",
        "Microsoft To Do",
        "ClickUp",
        "Zoom",
        "其他邮箱",
    }
    assert len(AppManagementLocators.SERVICE_NAMES) == 14


def test_removed_service_cannot_start_a_connection() -> None:
    """验证已合并的旧入口在任何真实设备操作之前被拒绝。"""

    driver = Mock()
    page = AppManagementPage(driver)
    with pytest.raises(ValueError, match="不支持"):
        page.open_connection("Google Docs")
    driver.find_element.assert_not_called()
    driver.execute_script.assert_not_called()


def test_legacy_private_data_does_not_reenable_removed_service(tmp_path) -> None:
    """验证旧私有文件残留的文档账号不会重新生成已删除的测试目标。"""

    source = tmp_path / "app_management.local.yaml"
    source.write_text(
        yaml.safe_dump(
            {
                "services": {
                    "Google Drive": {"username": "drive@example.test", "password": "test-only"},
                    "Google Docs": {"username": "old@example.test", "password": "unused-only"},
                }
            }
        ),
        encoding="utf-8",
    )
    assert set(load_agent_accounts(source)) == {"Google Drive"}


@pytest.mark.parametrize(
    "missing",
    (None, *AUTO_WAKE_CONTROLS),
    ids=("complete", "title", "description", "video", "start", "back"),
)
def test_auto_wake_requires_every_current_control(missing) -> None:
    """验证新版唤醒页缺少任意必要控件都不能通过，但不再要求旧跳过按钮。"""

    page = DeviceSettingsPage(Mock())
    page.is_displayed = Mock(side_effect=lambda locator: locator != missing)
    assert page.is_auto_wake_loaded() is (missing is None)
    assert set(call.args[0] for call in page.is_displayed.call_args_list) <= set(AUTO_WAKE_CONTROLS)


def test_auto_wake_returns_without_starting_shortcuts() -> None:
    """验证自动唤醒说明只点返回并确认页面已切换，不启动快捷指令设置。"""

    page = DeviceSettingsPage(Mock())
    page.tap_visible_area = Mock()
    page.wait_until_gone = Mock()
    page.wait_until_loaded = Mock(return_value=page)

    assert page.return_from_auto_wake() is page
    page.tap_visible_area.assert_called_once_with(DeviceSettingsLocators.BACK_BUTTON)
    page.wait_until_gone.assert_called_once_with(DeviceSettingsLocators.AUTO_WAKE_START_BUTTON)
    page.wait_until_loaded.assert_called_once_with()


@pytest.mark.parametrize(
    "missing",
    (None, *PERSONAL_INFO_CONTROLS),
    ids=(
        "complete",
        "title",
        "subtitle",
        "name",
        "occupation",
        "preferences",
        "save",
        "later",
        "back",
    ),
)
def test_personal_info_requires_every_current_control(missing) -> None:
    """验证新版个人信息第一步的每个字段与操作入口均为必要断言条件。"""

    page = PersonalProfilePage(Mock())
    page.is_displayed = Mock(side_effect=lambda locator: locator != missing)
    assert page.is_personal_info_loaded() is (missing is None)


def test_profile_creation_waits_for_new_personal_info_step() -> None:
    """验证创建入口等待填写个人信息，不再误等旧人脸记忆标题或提交资料。"""

    page = PersonalProfilePage(Mock())
    page.tap = Mock()
    page.wait_until_personal_info_loaded = Mock(return_value=page)

    assert page.open_create_profile() is page
    page.tap.assert_called_once_with(PersonalProfileLocators.CREATE_PROFILE_BUTTON)
    page.wait_until_personal_info_loaded.assert_called_once_with()


def test_deactivation_cancel_only_taps_current_cancel_button() -> None:
    """验证新版取消动作使用可见区域点击，且不触发确认注销。"""

    page = AccountSettingsPage(Mock())
    page.tap_visible_area = Mock()
    page.find_visible = Mock()

    page.cancel_deactivation()
    locator = AccountSettingsLocators.CANCEL_DEACTIVATION_BUTTON
    assert "label == '取消'" in locator[1]
    assert "XCUIElementTypeButton" in locator[1]
    page.tap_visible_area.assert_called_once_with(locator)
    page.find_visible.assert_called_once_with(AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE)


@pytest.mark.parametrize(
    "landmark",
    (
        None,
        LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON,
        AccountSettingsLocators.OPEN_SETTINGS_BUTTON,
        AccountSettingsLocators.LOGOUT_BUTTON,
    ),
    ids=("logged-out", "interactive-home", "legacy-entry", "settings-menu"),
)
def test_login_state_accepts_current_formal_settings_landmarks(landmark) -> None:
    """验证新版互动主页或正式设置菜单可作为登录证据，缺少证据则不能通过。"""

    page = AccountSettingsPage(Mock())
    page.is_displayed = Mock(side_effect=lambda locator, **_: locator == landmark)
    assert page.is_logged_in() is (landmark is not None)


@pytest.mark.parametrize("entry_still_visible", (True, False))
def test_settings_entry_retries_once_only_if_the_same_entry_is_visible(entry_still_visible):
    """设置未打开时只复查同一个入口，页面变化后停止重试。"""

    page = AccountSettingsPage(Mock())
    page.is_displayed = Mock(side_effect=[False, False, False, entry_still_visible])
    page.tap = Mock()
    page.tap_visible_area = Mock()
    first, second = Mock(), Mock()
    page.find_hittable = Mock(side_effect=[first, second])
    page.find_visible = Mock()

    page.open_settings()

    entry = AccountSettingsLocators.OPEN_SETTINGS_BUTTON
    page.tap.assert_not_called()
    page.tap_visible_area.assert_not_called()
    assert page.find_hittable.call_count == (2 if entry_still_visible else 1)
    assert all(call.args == (entry,) for call in page.find_hittable.call_args_list)
    first.click.assert_called_once_with()
    assert second.click.call_count == (1 if entry_still_visible else 0)


def test_account_navigation_uses_new_interactive_settings_entry() -> None:
    """验证从新版互动主页进入设置，不误等旧按钮或执行设备配对。"""

    page = AccountSettingsPage(Mock())
    page.is_displayed = Mock(side_effect=[False, True, True])
    page.tap_visible_area = Mock()
    page.tap = Mock()
    page.find_hittable = Mock()
    page.find_visible = Mock()

    page.open_settings()
    page.tap_visible_area.assert_not_called()
    page.find_hittable.assert_called_once_with(LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON)
    page.find_hittable.return_value.click.assert_called_once_with()
    page.tap.assert_not_called()


@pytest.mark.parametrize(
    "missing",
    (
        None,
        PersonalProfileLocators.PROFILE_READY_TITLE,
        PersonalProfileLocators.OCCUPATION_LABEL,
        PersonalProfileLocators.PREFERENCES_LABEL,
        PersonalProfileLocators.UPDATE_PROFILE_BUTTON,
    ),
    ids=("complete", "title", "occupation", "preferences", "update"),
)
def test_current_profile_summary_does_not_require_old_owner_fields(missing) -> None:
    """验证新版已建档摘要的必要结构，不依赖旧用户名、头像或重新绑定入口。"""

    page = PersonalProfilePage(Mock())
    page.is_displayed = Mock(side_effect=lambda locator: locator != missing)
    assert page.has_profile_summary() is (missing is None)


@pytest.mark.parametrize("intermediate", (False, True), ids=("direct", "via-profile"))
def test_account_cleanup_keeps_navigating_until_formal_menu(monkeypatch, intermediate) -> None:
    """验证账号页返回后允许经过个人档案等中间页，不能假定点一次就是设置菜单。"""

    alert = Mock()
    alert.button_labels.return_value = []
    browser = Mock()
    browser.is_open.return_value = False
    monkeypatch.setattr(menu_module, "SystemAlert", Mock(return_value=alert))
    monkeypatch.setattr(menu_module, "AuthorizationBrowserPage", Mock(return_value=browser))
    page = SettingsMenuPage(Mock())
    state = {"page": "account"}
    page.is_loaded = Mock(side_effect=lambda: state["page"] == "menu")

    def displayed(locator, **_) -> bool:
        """仅暴露当前状态下对应的账号标题或普通返回按钮。"""
        if locator == AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE:
            return state["page"] == "account"
        return locator == AccountSettingsLocators.BACK_BUTTON and state["page"] == "profile"

    def back() -> None:
        """模拟返回到设置菜单或先经过一个无副作用的中间页面。"""
        state["page"] = "profile" if state["page"] == "account" and intermediate else "menu"

    page.is_displayed = Mock(side_effect=displayed)
    entry = Mock()
    entry.click.side_effect = back
    page.find_hittable = Mock(return_value=entry)
    page.tap_visible_area = Mock()
    page.page_source = Mock(side_effect=lambda: state["page"])
    page.wait_until_gone = Mock()
    page.wait_until = Mock(side_effect=lambda condition, **_: condition(None))

    assert page.ensure_loaded() is page
    assert state["page"] == "menu"
    assert entry.click.call_count == (2 if intermediate else 1)
    page.tap_visible_area.assert_not_called()


def test_settings_navigation_stops_if_foreground_changes_while_waiting() -> None:
    """等待返回控件期间前台改变时，禁止把随后点击交给其他应用。"""
    driver = Mock(capabilities={"appium:bundleId": "com.example.target"})
    page = SettingsMenuPage(driver)
    entry = Mock()
    page.find_hittable = Mock(return_value=entry)
    page.active_bundle_id = Mock(return_value="com.example.foreign")

    with pytest.raises(RuntimeError, match="离开前台"):
        page._click_hittable_navigation(AccountSettingsLocators.BACK_BUTTON)
    entry.click.assert_not_called()


def test_obscured_settings_back_does_not_fall_back_to_coordinates(monkeypatch) -> None:
    """通知遮挡账号页返回控件时停止导航，避免坐标点击落到其他界面。"""
    browser = Mock()
    browser.is_open.return_value = False
    alert = Mock()
    alert.button_labels.return_value = []
    monkeypatch.setattr(menu_module, "AuthorizationBrowserPage", Mock(return_value=browser))
    monkeypatch.setattr(menu_module, "SystemAlert", Mock(return_value=alert))
    page = SettingsMenuPage(Mock(capabilities={}))
    page.is_loaded = Mock(return_value=False)
    page.is_displayed = Mock(
        side_effect=lambda locator, **_: locator == AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE
    )
    page.find_hittable = Mock(side_effect=TimeoutException("返回控件被遮挡"))
    page.tap = Mock()
    page.tap_visible_area = Mock()

    with pytest.raises(TimeoutException, match="被遮挡"):
        page.ensure_loaded()
    page.tap.assert_not_called()
    page.tap_visible_area.assert_not_called()


def test_settings_cleanup_does_not_navigate_a_foreign_app(monkeypatch) -> None:
    """验证通知将前台切到第三方 App 时停止恢复，不盲目点聊天界面的返回。"""

    browser = Mock()
    browser.is_open.return_value = False
    monkeypatch.setattr(menu_module, "AuthorizationBrowserPage", Mock(return_value=browser))
    alert = Mock()
    monkeypatch.setattr(menu_module, "SystemAlert", Mock(return_value=alert))
    driver = Mock()
    driver.capabilities = {"appium:bundleId": "com.example.target"}
    page = SettingsMenuPage(driver)
    page.active_bundle_id = Mock(return_value="com.example.foreign")
    page.tap_visible_area = Mock()
    page.tap = Mock()

    with pytest.raises(RuntimeError, match="不在前台"):
        page.ensure_loaded()
    page.tap_visible_area.assert_not_called()
    page.tap.assert_not_called()
    alert.button_labels.assert_not_called()


def test_wait_until_logged_in_dismisses_post_login_permissions_screen() -> None:
    """验证登录后遇到“登录成功！”权限引导页时自动点击完成并等待正式入口。"""

    page = AccountSettingsPage(Mock(), poll_frequency=0.001)
    dismissed = False

    def displayed(locator, **_):
        if not dismissed:
            return locator in (
                LoonaHomeLocators.LOGIN_PERMISSIONS_TITLE,
                LoonaHomeLocators.LOGIN_PERMISSIONS_COMPLETE_BUTTON,
            )
        return locator == LoonaHomeLocators.INTERACTIVE_SETTINGS_BUTTON

    def tap(locator, **_):
        nonlocal dismissed
        assert locator == LoonaHomeLocators.LOGIN_PERMISSIONS_COMPLETE_BUTTON
        dismissed = True

    page.is_displayed = Mock(side_effect=displayed)
    page.tap = Mock(side_effect=tap)
    page.wait_until_gone = Mock(return_value=True)

    page.wait_until_logged_in(timeout=5)
    page.tap.assert_called_once_with(LoonaHomeLocators.LOGIN_PERMISSIONS_COMPLETE_BUTTON)
    assert dismissed is True
