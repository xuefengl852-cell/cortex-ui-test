from __future__ import annotations

import allure
import pytest

from mobile_ui.data import load_loona_variant_data
from mobile_ui.pages.loona import (
    AccountSettingsPage,
    AuthorizationBrowserPage,
    LoonaHomePage,
    SettingsMenuPage,
)
from mobile_ui.pages.loona.google_authorization_page import GoogleAuthorizationPage
from mobile_ui.workflows.third_party_login import ThirdPartyLoginWorkflow
from tests.fixtures.app_connection_fixtures import block_shared_google_identity
from tests.fixtures.third_party_auth_fixtures import ThirdPartyAuthCase, announce_manual_auth

pytestmark = [
    pytest.mark.ios,
    pytest.mark.auth,
    pytest.mark.global_app,
    pytest.mark.sensitive,
    pytest.mark.manual_auth,
]


@pytest.mark.parametrize("third_party_auth_case", ("apple", "google"), indirect=True)
@allure.epic("Loona iOS 国际版")
@allure.feature("第三方登录")
@allure.story("真实系统认证后的完整会话闭环")
def test_global_third_party_login_round_trip(
    third_party_auth_case: ThirdPartyAuthCase,
    request: pytest.FixtureRequest,
    loona_home_page: LoonaHomePage,
    account_settings_page: AccountSettingsPage,
    settings_menu_page: SettingsMenuPage,
    authorization_browser_page: AuthorizationBrowserPage,
) -> None:
    """核验真实登录、重启保持、退出及再次登录；Google 支持无人工输入的配置路径。"""

    case = third_party_auth_case
    home = loona_home_page
    account = account_settings_page
    workflow = ThirdPartyLoginWorkflow(home, account, settings_menu_page)
    automatic_google = case.provider == "google" and request.config.getoption("--automated-google")
    allure.dynamic.title(f"{case.provider} 真实登录、身份一致、重启、再次登录和退出")
    resume = request.config.getoption("--resume-third-party-auth") == case.provider
    google_account = None
    if automatic_google:
        expected = load_loona_variant_data("global", "auth.yaml").get("google", {}).get("email")
        accounts = request.getfixturevalue("agent_service_accounts")
        google_account = accounts.get("Gmail")
        if not google_account or google_account.username.casefold() != str(expected).casefold():
            pytest.skip("Google 登录测试邮箱须与本地 Gmail 专用账号一致")
        if resume:
            pytest.fail("Google 自动化模式要求从未登录状态发起真实授权", pytrace=False)
    if not resume:
        home.return_to_welcome()

    def sign_in() -> None:
        """自动模式输入指定账号并等待真实回调，人工模式继续保留原入口。"""

        if case.provider == "apple":
            home.tap_apple_login()
        else:
            home.tap_google_login()
        if google_account:
            authorization_browser_page.wait_until_loaded()
            outcome = GoogleAuthorizationPage(home.driver).sign_in(
                google_account.username, google_account.password, allow_loona_consent=True
            )
            if outcome == "human_verification":
                block_shared_google_identity(request.config, google_account)
                pytest.skip("Google 要求真人验证，无人值守认证未完成")
            if outcome == "identity_verification_rejected":
                block_shared_google_identity(request.config, google_account)
                pytest.skip("Google官方无法验证测试账号归属，未继续重复提交")
        else:
            announce_manual_auth(request, case.provider)
        account.wait_until_logged_in(case.timeout)
        if case.provider == "apple":
            home.mark_apple_login_completed()

    try:
        if resume:
            allure.attach(
                "本次首个登录检查承接操作者刚完成的真实系统认证；"
                "本用例仍将核验预期身份、重启、退出和再次实际认证。",
                name="operator-confirmed-session-resumed",
                attachment_type=allure.attachment_type.TEXT,
            )
        else:
            sign_in()
        workflow.assert_expected_identity(case.expected_user_id)
        workflow.assert_relaunch_persists(case.expected_user_id)
        workflow.assert_repeat_login(sign_in, case.expected_user_id)
    finally:
        if authorization_browser_page.is_open():
            authorization_browser_page.close()
        if account.is_logged_in():
            workflow.logout_to_welcome()
        elif case.provider == "apple" and home.apple_login_pending():
            allure.attach(
                "Apple 系统验证未完成；未盲点或输入密码。"
                "请在手机手动取消后再运行，后续会话应停止。",
                name="manual-auth-not-completed",
                attachment_type=allure.attachment_type.TEXT,
            )
