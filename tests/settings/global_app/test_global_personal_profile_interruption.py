from __future__ import annotations

import allure
import pytest

from mobile_ui.config import PROJECT_ROOT
from mobile_ui.core.public_evidence import capture_public_element
from mobile_ui.locators.loona.profile_locators import PersonalProfileLocators as L
from mobile_ui.pages.loona import PersonalProfilePage, SettingsMenuPage

pytestmark = [
    pytest.mark.ios,
    pytest.mark.auth,  # 临时账号先注册再注销，沿用认证会话的提示采集与收码超时。
    pytest.mark.settings,
    pytest.mark.global_app,
    pytest.mark.sensitive,
]


@pytest.mark.parametrize("interruption", ("background", "terminate"))
@allure.feature("个人档案草稿中断恢复")
def test_unsaved_profile_interruption_does_not_publish_and_can_resume(
    disposable_profile_session, interruption
):
    """未保存草稿中断不能生成档案，恢复后实际保存并核验同一身份和重启持久化。"""
    session = disposable_profile_session
    expected_id = session.identity()
    menu, profile = SettingsMenuPage(session.driver), PersonalProfilePage(session.driver)
    menu.ensure_loaded().open_personal_profile()
    profile.wait_until_loaded().open_create_profile()
    profile.fill_personal_info("LoonaDraft", "QA", "自动化测试草稿")
    capture_public_element(
        profile,
        L.PERSONAL_INFO_TITLE,
        "第一步：填写个人信息",
        PROJECT_ROOT / "artifacts/public-ui-evidence" / f"profile-draft-{interruption}.png",
    )
    with allure.step("实际中断并核验进程状态，未点击保存"):
        if interruption == "background":
            session.driver.background_app(-1)
            profile.wait_until(
                lambda _: (
                    session.driver.query_app_state(session.bundle_id) in {2, 3}
                    and profile.active_bundle_id() != session.bundle_id
                ),
                timeout=15,
            )
        else:
            session.driver.terminate_app(session.bundle_id)
            profile.wait_until(lambda _: session.driver.query_app_state(session.bundle_id) == 1)
        session.driver.activate_app(session.bundle_id)
    with allure.step("恢复同一账号，未提交的草稿未生成档案"):
        menu.ensure_loaded().open_personal_profile()
        profile.wait_until_loaded()
        assert not profile.has_profile_summary()
        assert profile.is_onboarding_visible()
    with allure.step("重新填写并真实保存，重启后同一用户显示新档案"):
        profile.open_create_profile()
        profile.fill_personal_info("LoonaSaved", "QA", "自动化测试已保存")
        profile.save_and_continue()
        session.assert_relaunch_preserves(expected_id)
        menu.ensure_loaded().open_personal_profile()
        saved = profile.summary_texts()
        assert "LoonaSaved" in saved and "自动化测试已保存" in saved
        menu.ensure_loaded()
