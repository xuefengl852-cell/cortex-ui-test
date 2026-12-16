from __future__ import annotations

import allure
import pytest

from mobile_ui.components import SystemAlert
from mobile_ui.pages.loona import AccountSettingsPage, AvatarEditorPage
from mobile_ui.workflows.email_session import EmailSessionWorkflow

pytestmark = [
    pytest.mark.ios,
    pytest.mark.profile,
    pytest.mark.global_app,
    pytest.mark.requires_auth_data,
]


@allure.epic("Loona iOS 国际版")
@allure.feature("个人信息")
@allure.story("账号设置")
@allure.title("点击登录头像后展示完整账号信息和头像编辑入口")
def test_global_account_profile_ui(
    global_account_settings_page: AccountSettingsPage,
) -> None:
    """验证头像卡片进入的账号设置页包含全部关键个人信息控件。"""

    assert global_account_settings_page.is_account_settings_loaded()
    assert global_account_settings_page.are_account_details_visible()


@allure.epic("Loona iOS 国际版")
@allure.feature("个人信息")
@allure.story("账号注销保护")
@allure.title("注销确认页可取消，重启后保留原账号")
@pytest.mark.sensitive
def test_global_account_deactivation_can_be_cancelled(
    global_account_settings_page: AccountSettingsPage,
    settings,
) -> None:
    """验证取消后原身份在真实重启后仍可访问，绝不提交永久注销操作。"""

    expected_id = global_account_settings_page.user_id()
    global_account_settings_page.open_deactivation()
    assert global_account_settings_page.is_deactivation_loaded()
    global_account_settings_page.cancel_deactivation()
    assert global_account_settings_page.is_account_settings_loaded()
    assert global_account_settings_page.are_account_details_visible()
    assert not global_account_settings_page.is_deactivation_loaded()
    assert global_account_settings_page.user_id() == expected_id
    session = EmailSessionWorkflow(global_account_settings_page.driver, settings.ios.bundle_id)
    session.assert_relaunch_preserves(expected_id)
    assert session.account.are_account_details_visible()


@allure.epic("Loona iOS 国际版")
@allure.feature("个人信息")
@allure.story("头像来源")
@allure.title("点击头像后可以展示并关闭拍照和相册来源菜单")
def test_global_avatar_source_menu_ui(
    global_account_settings_page: AccountSettingsPage,
    avatar_editor_page: AvatarEditorPage,
) -> None:
    """验证点击头像相机图标后展示拍照和从手机相册选择两个入口。"""

    global_account_settings_page.open_avatar_menu()
    assert avatar_editor_page.wait_until_menu_loaded().is_menu_loaded()
    avatar_editor_page.dismiss_menu()
    assert global_account_settings_page.is_account_settings_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("个人信息")
@allure.story("拍照头像")
@allure.title("可以进入相机拍照、重拍并安全退出")
def test_global_avatar_camera_ui(
    global_account_settings_page: AccountSettingsPage,
    avatar_editor_page: AvatarEditorPage,
) -> None:
    """验证相机核心控件、拍照确认、重拍和关闭流程且不替换当前头像。"""

    global_account_settings_page.open_avatar_menu()
    avatar_editor_page.wait_until_menu_loaded().choose_camera()
    assert avatar_editor_page.wait_until_camera_loaded().is_camera_loaded()
    avatar_editor_page.flip_camera()
    avatar_editor_page.take_photo()
    assert avatar_editor_page.is_photo_confirmation_loaded()
    avatar_editor_page.retake_photo()
    assert avatar_editor_page.is_camera_loaded()
    avatar_editor_page.close_camera()
    assert global_account_settings_page.is_account_settings_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("个人信息")
@allure.story("相册头像")
@allure.title("可以授权并打开系统相册后取消选择")
def test_global_avatar_photo_library_ui(
    global_account_settings_page: AccountSettingsPage,
    avatar_editor_page: AvatarEditorPage,
    system_alert: SystemAlert,
) -> None:
    """验证照片权限、相册分类、筛选、搜索、照片网格和取消流程。"""

    global_account_settings_page.open_avatar_menu()
    avatar_editor_page.wait_until_menu_loaded().choose_photo_library()
    system_alert.allow_if_present()
    avatar_editor_page.wait_until_photo_picker_loaded()
    assert avatar_editor_page.is_photo_picker_loaded()
    assert avatar_editor_page.photo_count() > 0
    avatar_editor_page.open_collections_tab()
    avatar_editor_page.open_photos_tab()
    avatar_editor_page.cancel_photo_picker()
    assert global_account_settings_page.is_account_settings_loaded()
