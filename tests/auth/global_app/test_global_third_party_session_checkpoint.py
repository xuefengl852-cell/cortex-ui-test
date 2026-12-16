from __future__ import annotations

import allure
import pytest

from mobile_ui.pages.loona import AccountSettingsPage, LoonaHomePage, SettingsMenuPage
from mobile_ui.workflows.third_party_login import ThirdPartyLoginWorkflow
from tests.fixtures.third_party_auth_fixtures import ThirdPartyAuthCase

pytestmark = [
    pytest.mark.ios,
    pytest.mark.auth,
    pytest.mark.global_app,
    pytest.mark.sensitive,
    pytest.mark.manual_auth,
]


@pytest.fixture()
def confirmed_third_party_case(
    third_party_auth_case: ThirdPartyAuthCase,
    request: pytest.FixtureRequest,
) -> ThirdPartyAuthCase:
    """只承接操作者明确确认的现有提供商会话，不把任意邮箱登录冒充第三方登录。"""

    if request.config.getoption("--resume-third-party-auth") != third_party_auth_case.provider:
        pytest.skip("当前会话来源需显式通过 --resume-third-party-auth 指定并经操作者确认")
    return third_party_auth_case


@pytest.mark.parametrize("third_party_auth_case", ("apple", "google"), indirect=True)
@allure.epic("Loona iOS 国际版")
@allure.feature("第三方登录")
@allure.story("操作者确认后的真实会话验收")
def test_global_confirmed_third_party_session_identity(
    confirmed_third_party_case: ThirdPartyAuthCase,
    loona_home_page: LoonaHomePage,
    account_settings_page: AccountSettingsPage,
    settings_menu_page: SettingsMenuPage,
) -> None:
    """验证当前真实回调已形成登录态，详情身份与核验过的测试身份一致。"""

    case = confirmed_third_party_case
    allure.dynamic.title(f"{case.provider} 已人工完成认证的会话具有预期 Loona 身份")
    workflow = ThirdPartyLoginWorkflow(loona_home_page, account_settings_page, settings_menu_page)
    try:
        settings_menu_page.ensure_loaded()
        workflow.assert_expected_identity(case.expected_user_id)
    finally:
        if account_settings_page.is_logged_in():
            settings_menu_page.ensure_loaded()


@pytest.mark.parametrize("third_party_auth_case", ("apple", "google"), indirect=True)
@allure.epic("Loona iOS 国际版")
@allure.feature("第三方登录")
@allure.story("操作者确认后的真实会话验收")
def test_global_confirmed_third_party_session_survives_relaunch(
    confirmed_third_party_case: ThirdPartyAuthCase,
    loona_home_page: LoonaHomePage,
    account_settings_page: AccountSettingsPage,
    settings_menu_page: SettingsMenuPage,
) -> None:
    """先核验现有身份，真正终止并重启 App 后核对同一用户，最终保留登录态。"""

    case = confirmed_third_party_case
    allure.dynamic.title(f"{case.provider} 已人工认证的会话重启后保持同一 Loona 身份")
    workflow = ThirdPartyLoginWorkflow(loona_home_page, account_settings_page, settings_menu_page)
    try:
        settings_menu_page.ensure_loaded()
        workflow.assert_expected_identity(case.expected_user_id)
        workflow.assert_relaunch_persists(case.expected_user_id)
    finally:
        if account_settings_page.is_logged_in():
            settings_menu_page.ensure_loaded()
