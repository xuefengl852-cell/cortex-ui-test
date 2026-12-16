from __future__ import annotations

import allure
import pytest

from mobile_ui.pages.loona import PersonalProfilePage, SettingsMenuPage
from mobile_ui.workflows.email_session import EmailSessionWorkflow

pytestmark = [pytest.mark.ios, pytest.mark.settings, pytest.mark.global_app, pytest.mark.sensitive]


@allure.title("个人档案可保存并重启保持，取消更新保留原档案")
@pytest.mark.parametrize(
    "test_profile",
    (
        ("Loona", "", ""),
        ("Loona", "QA", "Loonaabc123"),
    ),
    ids=("required-only", "all-fields"),
)
def test_global_personal_profile_save_and_reopen(
    disposable_profile_session: EmailSessionWorkflow,
    test_profile: tuple[str, str, str],
) -> None:
    """用临时账号验证个人信息持久化，由注册夹具注销账号并核验可再次注册。"""

    session = disposable_profile_session
    user_id = session.identity()
    menu = SettingsMenuPage(session.driver)
    profile = PersonalProfilePage(session.driver)

    menu.open_personal_profile()
    profile.wait_until_loaded().open_create_profile()
    assert profile.personal_info() == ("", "", "")

    profile.fill_personal_info(*test_profile)
    profile.cancel_personal_info()
    profile.wait_until_loaded().open_create_profile()
    assert profile.personal_info() == ("", "", "")

    profile.fill_personal_info(*test_profile)
    profile.save_and_continue()
    session.assert_relaunch_preserves(user_id)
    menu.open_personal_profile()
    saved = profile.summary_texts()
    assert all(value in saved for value in test_profile if value)
    profile.open_profile_update_confirmation()
    profile.cancel_profile_update()
    assert profile.summary_texts() == saved
    menu.ensure_loaded()
