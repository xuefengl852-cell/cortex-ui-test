from __future__ import annotations

import secrets
import string
from typing import Any

import allure
import pytest

from mobile_ui.components import SystemAlert
from mobile_ui.integrations import ImapVerificationCodeReader
from mobile_ui.pages.loona import (
    AccountSettingsPage,
    AuthorizationBrowserPage,
    EmailLoginPage,
    LoonaHomePage,
    PasswordResetPage,
    RegistrationPage,
)
from mobile_ui.workflows import RegistrationCleanupGuard
from mobile_ui.workflows.email_registration import EmailRegistrationWorkflow
from mobile_ui.workflows.email_session import EmailSessionWorkflow

pytestmark = [pytest.mark.ios, pytest.mark.auth, pytest.mark.global_app, pytest.mark.sensitive]


def _open_email_login(
    home_page: LoonaHomePage,
    login_page: EmailLoginPage,
) -> EmailLoginPage:
    """从国际版欢迎页进入邮箱登录页。"""

    home_page.tap_email_login()
    return login_page.wait_until_loaded()


def _open_registration(
    home_page: LoonaHomePage,
    login_page: EmailLoginPage,
    registration_page: RegistrationPage,
) -> RegistrationPage:
    """从国际版欢迎页经邮箱登录入口进入账户注册页。"""

    _open_email_login(home_page, login_page)
    login_page.open_registration()
    return registration_page.wait_until_loaded()


def _open_password_reset(
    home_page: LoonaHomePage,
    login_page: EmailLoginPage,
    password_reset_page: PasswordResetPage,
) -> PasswordResetPage:
    """从国际版欢迎页经邮箱登录入口进入重置密码页。"""

    _open_email_login(home_page, login_page)
    login_page.open_password_reset()
    return password_reset_page.wait_until_loaded()


def _required_value(data: dict[str, Any], section: str, key: str) -> str:
    """读取私有认证数据，未填写时跳过需要真实账号的用例。"""

    value = str(data.get(section, {}).get(key, ""))
    if key != "password":
        value = value.strip()
    if not value:
        pytest.skip(f"请在 test_data/loona/global/auth.local.yaml 中填写 {section}.{key}")
    return value


@allure.epic("Loona iOS 国际版")
@allure.feature("登录与注册")
@allure.story("认证入口")
@allure.title("欢迎页展示三个正式认证入口")
def test_global_auth_entries_are_visible(global_auth_home_page: LoonaHomePage) -> None:
    """验证正式版欢迎页展示 Apple、Google 和电子邮箱认证入口。"""

    assert global_auth_home_page.is_welcome_screen_visible()
    assert global_auth_home_page.are_auth_entries_visible()


@pytest.mark.sensitive
@allure.epic("Loona iOS 国际版")
@allure.feature("第三方登录")
@allure.story("Apple 系统弹层")
@allure.title("Apple 登录弹层取消后仍可进入邮箱登录")
def test_global_apple_login_can_be_cancelled(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
) -> None:
    """打开并取消 Apple 系统登录弹层，确认未误登录且欢迎页入口可继续使用。"""

    global_auth_home_page.tap_apple_login()
    global_auth_home_page.cancel_apple_login()
    global_auth_home_page.tap_email_login()
    assert email_login_page.wait_until_loaded().is_loaded()


@pytest.mark.sensitive
@allure.epic("Loona iOS 国际版")
@allure.feature("第三方登录")
@allure.story("Google 授权入口")
@allure.title("Google 登录打开授权浏览器并可取消")
def test_global_google_login_opens_authorization(
    global_auth_home_page: LoonaHomePage,
    authorization_browser_page: AuthorizationBrowserPage,
    system_alert: SystemAlert,
) -> None:
    """只验证 Google 授权入口和取消，不输入第三方账号或绕过人机验证。"""

    global_auth_home_page.tap_google_login()
    try:
        global_auth_home_page.wait_until(
            lambda _: bool(system_alert.button_labels()) or authorization_browser_page.is_open(),
            timeout=20,
        )
        system_alert.tap_first_available(("继续", "Continue"))
        authorization_browser_page.wait_until_loaded()
        assert authorization_browser_page.wait_until_provider_host(("google.com",))
    finally:
        if authorization_browser_page.is_open():
            authorization_browser_page.close()


@allure.epic("Loona iOS 国际版")
@allure.feature("邮箱登录")
@allure.story("登录页面")
@allure.title("可以从欢迎页进入邮箱登录页面")
def test_global_email_login_page_ui(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
) -> None:
    """验证邮箱登录页核心元素加载完成且协议默认未勾选。"""

    _open_email_login(global_auth_home_page, email_login_page)
    assert email_login_page.is_loaded()
    assert not email_login_page.is_agreement_accepted()


@allure.epic("Loona iOS 国际版")
@allure.feature("邮箱登录")
@allure.story("协议开关")
@allure.title("可以勾选和取消用户协议")
def test_global_agreement_switch_can_be_toggled(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
) -> None:
    """验证异常可访问区域下仍能可靠切换用户协议开关。"""

    _open_email_login(global_auth_home_page, email_login_page)
    email_login_page.set_agreement(True)
    assert email_login_page.is_agreement_accepted()
    email_login_page.set_agreement(False)
    assert not email_login_page.is_agreement_accepted()


@allure.epic("Loona iOS 国际版")
@allure.feature("邮箱登录")
@allure.story("密码显隐")
@allure.title("登录密码可以显示后再次隐藏")
def test_global_login_password_visibility_can_be_toggled(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
) -> None:
    """验证密码框在安全输入与普通输入之间切换，结束时恢复隐藏。"""

    _open_email_login(global_auth_home_page, email_login_page)
    email_login_page.enter_password("ui-only-not-a-real-password")
    email_login_page.hide_keyboard()
    assert email_login_page.is_password_masked()
    email_login_page.toggle_password_visibility()
    assert not email_login_page.is_password_masked()
    email_login_page.toggle_password_visibility()
    assert email_login_page.is_password_masked()


@pytest.mark.parametrize("document_kind", ("terms", "privacy"))
@allure.epic("Loona iOS 国际版")
@allure.feature("邮箱登录")
@allure.story("法律文档")
@allure.title("登录页用户协议和隐私政策可打开并返回")
def test_global_login_legal_document_ui(
    document_kind: str,
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
) -> None:
    """从登录页检查两份独立法律文档，返回后协议仍为未勾选。"""

    _open_email_login(global_auth_home_page, email_login_page)
    if document_kind == "terms":
        email_login_page.open_terms()
    else:
        email_login_page.open_privacy_policy()
    assert email_login_page.is_legal_document_loaded(document_kind)
    email_login_page.close_legal_document(document_kind)
    assert email_login_page.wait_until_loaded().is_loaded()
    assert not email_login_page.is_agreement_accepted()


@pytest.mark.parametrize("page_kind", ("registration", "password_reset"))
@pytest.mark.parametrize("document_kind", ("terms", "privacy"))
@allure.epic("Loona iOS 国际版")
@allure.feature("账户注册与重置密码")
@allure.story("法律文档")
@allure.title("注册和重置页的用户协议及隐私政策可打开并返回")
def test_global_secondary_auth_legal_document_ui(
    page_kind: str,
    document_kind: str,
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    registration_page: RegistrationPage,
    password_reset_page: PasswordResetPage,
) -> None:
    """验证注册、重置两个入口的法律文档均可阅读且不自动勾选协议。"""

    if page_kind == "registration":
        page = _open_registration(global_auth_home_page, email_login_page, registration_page)
    else:
        page = _open_password_reset(
            global_auth_home_page,
            email_login_page,
            password_reset_page,
        )
    if document_kind == "terms":
        page.open_terms()
    else:
        page.open_privacy_policy()
    assert page.is_legal_document_loaded(document_kind)
    page.close_legal_document(document_kind)
    assert page.wait_until_loaded().is_loaded()
    assert not page.is_agreement_accepted()


@allure.epic("Loona iOS 国际版")
@allure.feature("邮箱登录")
@allure.story("协议校验")
@allure.title("未同意协议时登录会显示提示")
def test_global_login_requires_agreement(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
) -> None:
    """验证未勾选用户协议与隐私政策时不能直接提交登录。"""

    _open_email_login(global_auth_home_page, email_login_page)
    email_login_page.submit()
    assert email_login_page.is_agreement_warning_visible()


@allure.epic("Loona iOS 国际版")
@allure.feature("邮箱登录")
@allure.story("输入校验")
@allure.title("邮箱格式错误时不能完成登录")
def test_global_login_rejects_invalid_email(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
) -> None:
    """提交明显无效的邮箱后应继续停留在登录页。"""

    _open_email_login(global_auth_home_page, email_login_page)
    email_login_page.enter_email("invalid-email")
    email_login_page.enter_password("not-a-real-password")
    email_login_page.hide_keyboard()
    email_login_page.set_agreement(True)
    email_login_page.submit()
    email_login_page.wait_for_validation("邮箱格式不正确")
    assert email_login_page.is_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("账户注册")
@allure.story("注册页面")
@allure.title("可以从邮箱登录页进入账户注册页面")
def test_global_registration_page_ui(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    registration_page: RegistrationPage,
) -> None:
    """验证账户注册页核心元素加载完成且可以返回登录页。"""

    _open_registration(global_auth_home_page, email_login_page, registration_page)
    assert registration_page.is_loaded()
    assert not registration_page.is_agreement_accepted()
    registration_page.open_login()
    assert email_login_page.wait_until_loaded().is_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("账户注册")
@allure.story("协议校验")
@allure.title("未同意协议时注册会显示提示")
def test_global_registration_requires_agreement(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    registration_page: RegistrationPage,
) -> None:
    """验证未勾选用户协议与隐私政策时不能提交注册邮箱。"""

    _open_registration(global_auth_home_page, email_login_page, registration_page)
    registration_page.submit_email(accept_agreement=False)
    assert registration_page.is_agreement_warning_visible()


@pytest.mark.parametrize("invalid_email", ("", "invalid-email"), ids=("empty", "malformed"))
@allure.epic("Loona iOS 国际版")
@allure.feature("账户注册")
@allure.story("输入校验")
@allure.title("无效邮箱不能进入注册验证码步骤")
def test_global_registration_rejects_invalid_email(
    invalid_email: str,
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    registration_page: RegistrationPage,
) -> None:
    """提交空邮箱或非法格式时，注册页应阻止进入验证码步骤。"""

    _open_registration(global_auth_home_page, email_login_page, registration_page)
    registration_page.submit_email(invalid_email)
    registration_page.wait_for_validation(
        "请输入完整的邮箱地址" if not invalid_email else "邮箱格式不正确"
    )
    assert registration_page.is_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("重置密码")
@allure.story("重置密码页面")
@allure.title("可以从邮箱登录页进入重置密码页面")
def test_global_password_reset_page_ui(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    password_reset_page: PasswordResetPage,
) -> None:
    """验证重置密码页面核心元素加载完成且协议默认未勾选。"""

    _open_password_reset(global_auth_home_page, email_login_page, password_reset_page)
    assert password_reset_page.is_loaded()
    assert not password_reset_page.is_agreement_accepted()


@allure.epic("Loona iOS 国际版")
@allure.feature("重置密码")
@allure.story("协议校验")
@allure.title("未同意协议时不能提交重置密码邮箱")
def test_global_password_reset_requires_agreement(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    password_reset_page: PasswordResetPage,
) -> None:
    """不勾选用户协议时提交重置密码，确认出现统一协议提示。"""

    _open_password_reset(global_auth_home_page, email_login_page, password_reset_page)
    password_reset_page.submit_email(accept_agreement=False)
    assert password_reset_page.is_agreement_warning_visible()


@pytest.mark.parametrize("invalid_email", ("", "invalid-email"), ids=("empty", "malformed"))
@allure.epic("Loona iOS 国际版")
@allure.feature("重置密码")
@allure.story("输入校验")
@allure.title("无效邮箱不能进入重置密码验证码步骤")
def test_global_password_reset_rejects_invalid_email(
    invalid_email: str,
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    password_reset_page: PasswordResetPage,
) -> None:
    """空邮箱与错误格式邮箱提交后，应继续停留在重置邮箱页。"""

    _open_password_reset(global_auth_home_page, email_login_page, password_reset_page)
    password_reset_page.submit_email(invalid_email)
    password_reset_page.wait_for_validation(
        "请输入完整的邮箱地址" if not invalid_email else "邮箱格式不正确"
    )
    assert password_reset_page.is_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("邮箱登录")
@allure.story("真实账号登录")
@allure.title("使用本地配置的国际版账号登录并退出")
@pytest.mark.requires_auth_data
def test_global_email_login_with_configured_account(
    settings,
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    account_settings_page: AccountSettingsPage,
    global_auth_data: dict[str, Any],
) -> None:
    """真实邮箱登录后验证账号状态，再安全退出并返回欢迎页。"""

    email = _required_value(global_auth_data, "login", "email")
    password = _required_value(global_auth_data, "login", "password")
    EmailSessionWorkflow(email_login_page.driver, settings.ios.bundle_id).run_round_trip(
        email, password
    )
    assert global_auth_home_page.is_welcome_screen_visible()


@allure.epic("Loona iOS 国际版")
@allure.feature("账户注册")
@allure.story("注册邮箱提交")
@allure.title("使用本地配置的新邮箱进入验证码步骤")
@pytest.mark.requires_auth_data
def test_global_registration_email_step(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    registration_page: RegistrationPage,
    global_auth_data: dict[str, Any],
) -> None:
    """提交本地配置的新邮箱，未配置注册邮箱时自动跳过。"""

    email = _required_value(global_auth_data, "registration", "email")
    _open_registration(global_auth_home_page, email_login_page, registration_page)
    registration_page.submit_email(email)
    assert registration_page.wait_until_email_step_completed()
    assert registration_page.wait_until_verification_loaded().is_verification_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("账户注册")
@allure.story("邮箱验证码")
@allure.title("提交注册邮箱后自动读取并验证QQ邮箱验证码")
@pytest.mark.requires_auth_data
def test_global_registration_verification_code_is_accepted(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    registration_page: RegistrationPage,
    global_auth_data: dict[str, Any],
    global_verification_code_reader: ImapVerificationCodeReader,
) -> None:
    """提交注册邮箱，通过 IMAP 自动读取本次验证码并在 App 内完成验证。"""

    email = _required_value(global_auth_data, "registration", "email")
    mailbox_address = global_verification_code_reader.settings.address
    if email.casefold() != mailbox_address.casefold():
        pytest.fail(
            "registration.email 必须与 verification_email.address 相同，"
            "否则无法自动读取本次注册验证码",
            pytrace=False,
        )

    checkpoint = global_verification_code_reader.checkpoint()
    _open_registration(global_auth_home_page, email_login_page, registration_page)
    registration_page.submit_email(email)
    assert registration_page.wait_until_email_step_completed()
    registration_page.wait_until_verification_loaded()

    verification_code = global_verification_code_reader.wait_for_request_code(checkpoint)
    assert verification_code.isdigit() and len(verification_code) == 6
    registration_page.submit_verification_code(verification_code)
    assert registration_page.wait_until_verification_completed()
    assert registration_page.wait_until_password_loaded().is_password_loaded()
    allure.attach(
        "已从测试邮箱自动读取并成功提交 6 位验证码；报告中不展示验证码内容。",
        name="验证码读取结果",
        attachment_type=allure.attachment_type.TEXT,
    )


@allure.epic("Loona iOS 国际版")
@allure.feature("账户注册")
@allure.story("完整注册与清理")
@allure.title("使用{password_length}位密码完成注册、重登、重启并自动注销，邮箱可再次注册")
@pytest.mark.requires_auth_data
def test_global_registration_complete_and_cleanup(
    password_length: int,
    settings,
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    registration_page: RegistrationPage,
    account_settings_page: AccountSettingsPage,
    registration_cleanup_guard: RegistrationCleanupGuard,
    global_auth_data: dict[str, Any],
    global_verification_code_reader: ImapVerificationCodeReader,
) -> None:
    """完成邮箱注册、自动读取验证码、设置密码并由 Fixture 注销测试账号。"""

    email = _required_value(global_auth_data, "registration", "email")
    password = "Aa1" + "".join(
        secrets.choice(string.ascii_letters + string.digits) for _ in range(password_length - 3)
    )
    mailbox_address = global_verification_code_reader.settings.address
    if email.casefold() != mailbox_address.casefold():
        pytest.fail(
            "registration.email 必须与 verification_email.address 相同，"
            "否则无法自动读取本次注册验证码",
            pytrace=False,
        )

    if any(
        email.casefold() == str(global_auth_data.get(section, {}).get("email", "")).casefold()
        for section in ("login", "password_reset")
    ):
        pytest.fail("注册专用邮箱必须与登录及长期改密账号分离", pytrace=False)
    session = EmailSessionWorkflow(registration_page.driver, settings.ios.bundle_id)
    EmailRegistrationWorkflow(session, global_verification_code_reader).run_round_trip(
        email, password, registration_cleanup_guard
    )


@allure.epic("Loona iOS 国际版")
@allure.feature("账户注册")
@allure.story("首次注册会话持久化")
@allure.title("首次注册自动登录后直接重启，保持同一用户并最终注销")
@pytest.mark.requires_auth_data
def test_global_registration_fresh_session_survives_relaunch(
    settings,
    global_auth_home_page,
    registration_page,
    registration_cleanup_guard,
    global_auth_data,
    global_verification_code_reader,
):
    """独立保留首次注册会话的重启断言，不用后续显式重登掩盖首次会话异常。"""
    email = _required_value(global_auth_data, "registration", "email")
    if any(
        email.casefold() == str(global_auth_data.get(role, {}).get("email", "")).casefold()
        for role in ("login", "password_reset")
    ):
        pytest.fail("首次会话测试必须使用独立注册邮箱", pytrace=False)
    password = "Aa1" + secrets.token_hex(5)
    session = EmailSessionWorkflow(registration_page.driver, settings.ios.bundle_id)
    flow = EmailRegistrationWorkflow(session, global_verification_code_reader)
    expected = flow.create_test_account(email, password, registration_cleanup_guard)
    session.assert_relaunch_preserves(expected)


@allure.epic("Loona iOS 国际版")
@allure.feature("重置密码")
@allure.story("重置邮箱提交")
@allure.title("使用本地配置的邮箱进入验证码步骤")
@pytest.mark.requires_auth_data
def test_global_password_reset_email_step(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    password_reset_page: PasswordResetPage,
    global_auth_data: dict[str, Any],
) -> None:
    """提交本地配置的已注册邮箱，未配置邮箱时自动跳过。"""

    email = _required_value(global_auth_data, "password_reset", "email")
    _open_password_reset(global_auth_home_page, email_login_page, password_reset_page)
    password_reset_page.submit_email(email)
    assert password_reset_page.wait_until_email_step_completed()
    assert password_reset_page.wait_until_verification_loaded().is_verification_loaded()


@allure.epic("Loona iOS 国际版")
@allure.feature("重置密码")
@allure.story("邮箱验证码")
@allure.title("使用163邮箱自动获取重置验证码并进入密码设置")
@pytest.mark.requires_auth_data
def test_global_password_reset_verification_code_is_accepted(
    global_auth_home_page: LoonaHomePage,
    email_login_page: EmailLoginPage,
    password_reset_page: PasswordResetPage,
    global_auth_data: dict[str, Any],
    global_password_reset_code_reader: ImapVerificationCodeReader,
) -> None:
    """从长期保留的重置账号邮箱自动收码，验证后停在密码设置页。"""

    email = _required_value(global_auth_data, "password_reset", "email")
    if email.casefold() != global_password_reset_code_reader.settings.address.casefold():
        pytest.fail(
            "password_reset.email 必须与 password_reset.verification_email.address 相同",
            pytrace=False,
        )

    checkpoint = global_password_reset_code_reader.checkpoint()
    _open_password_reset(global_auth_home_page, email_login_page, password_reset_page)
    password_reset_page.submit_email(email)
    password_reset_page.wait_until_verification_loaded()

    verification_code = global_password_reset_code_reader.wait_for_request_code(checkpoint)
    assert verification_code.isdigit() and len(verification_code) == 6
    password_reset_page.submit_verification_code(verification_code)
    assert password_reset_page.wait_until_password_loaded().is_password_loaded()
    allure.attach(
        "已通过163邮箱自动读取并验证验证码；未修改账号密码。",
        name="重置密码验证码结果",
        attachment_type=allure.attachment_type.TEXT,
    )
