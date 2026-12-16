from contextlib import contextmanager, nullcontext
from unittest.mock import Mock

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.integrations.verification_email import ImapVerificationSettings
from mobile_ui.pages.loona import zoom_authorization_page as module
from mobile_ui.pages.loona.zoom_authorization_page import ZoomAuthorizationPage


@pytest.mark.parametrize("complete_password", (True, False))
def test_zoom_requeries_the_secure_field_after_focus_and_checks_the_mask(
    monkeypatch, complete_password
):
    """聚焦后旧密码框失效时只使用新控件，密码未完整回读时停止。"""
    page = ZoomAuthorizationPage(Mock())
    page.native_surface = nullcontext
    page.verify_origin = Mock()
    email, password_before_focus, password_after_focus = Mock(), Mock(), Mock()
    email.get_attribute.return_value = "test@example.test"
    password_after_focus.get_attribute.return_value = "•••••••••" if complete_password else "••"
    page.find_hittable = Mock(side_effect=[email, password_before_focus])
    page.find_visible = Mock(
        side_effect=lambda locator, **_: (
            email if locator == module.L.EMAIL else password_after_focus
        )
    )

    def wait_for_password(predicate, **_):
        """以真实回读条件判断是否应超时。"""
        if not predicate(None):
            raise TimeoutException()

    page.wait_until = Mock(side_effect=wait_for_password)
    submit = Mock()
    monkeypatch.setattr(module, "MicrosoftAuthorizationPage", Mock(return_value=submit))
    account = AgentAccount("Zoom", "test@example.test", "synthetic", account_type="email")
    if complete_password:
        page._submit_email_credentials(account)
        submit.submit_button.assert_called_once_with(module.L.LOGIN, native_click=True)
    else:
        with pytest.raises(AssertionError, match="密码输入未回读完整"):
            page._submit_email_credentials(account)
        submit.submit_button.assert_not_called()
    password_before_focus.clear.assert_not_called()
    password_after_focus.send_keys.assert_called_once_with("synthetic")


def test_zoom_captures_the_mail_checkpoint_before_login(monkeypatch):
    """登录发码前记录收件游标，验证码分支只用同一游标。"""
    carrier = Mock()
    reader = Mock()
    carrier.attach_mock(reader.checkpoint, "checkpoint")
    monkeypatch.setattr(module, "ZoomVerificationCodeReader", Mock(return_value=reader))
    page = ZoomAuthorizationPage(Mock())
    page.verify_origin = Mock()
    page.wait_until = Mock()
    page.observed_stage = Mock(return_value="login")
    page.is_displayed = Mock(return_value=False)
    page._submit_email_credentials = Mock()
    carrier.attach_mock(page._submit_email_credentials, "submit_credentials")
    page._wait_after_email_submit = Mock(return_value="human_verification")
    page._complete_configured_email_verification = Mock(return_value="consent")
    page._allow_consent = Mock(return_value="callback")
    account = AgentAccount(
        "Zoom", "test@example.test", "synthetic", account_type="email",
        verification_email=ImapVerificationSettings("test@example.test", "imap.example.test"),
    )

    assert page.login_once(account) == "callback"
    assert [call[0] for call in carrier.mock_calls] == ["checkpoint", "submit_credentials"]
    page._complete_configured_email_verification.assert_called_once_with(
        account, reader, reader.checkpoint.return_value
    )


@pytest.mark.parametrize(
    "title,decline,expected",
    (
        ("Loona Deskmate would like permission to:", True, "consent"),
        ("Another app would like permission to:", True, "unknown"),
        ("Loona Deskmate would like permission to:", False, "unknown"),
    ),
)
def test_zoom_requires_the_known_client_and_consent_controls(title, decline, expected) -> None:
    """仅将指定应用及完整允许、拒绝控件识别为已走查的授权确认页。"""

    driver = Mock()
    driver.page_source = (
        f'<root><XCUIElementTypeStaticText visible="true" name="{title}"/>'
        '<XCUIElementTypeButton visible="true" name="Allow"/>'
        + ('<XCUIElementTypeButton visible="true" name="Decline"/>' if decline else "")
        + "</root>"
    )
    assert ZoomAuthorizationPage(driver).stage() == expected


@pytest.mark.parametrize("initial_stage", ("login", "consent"))
def test_zoom_completes_consent_after_google_or_an_existing_zoom_session(initial_stage) -> None:
    """首次 Google 登录和已有 Zoom 会话都须完成同一账号核验及授权分支。"""

    page = ZoomAuthorizationPage(Mock())
    page.verify_origin = Mock()
    page.wait_until = Mock()
    page.stage = Mock(return_value=initial_stage)
    page.is_displayed = Mock(return_value=False)
    page._login_with_google = Mock(return_value="consent")
    page._allow_consent = Mock(return_value="callback")
    page.find_visible = Mock()
    account = AgentAccount("Zoom", "test@example.test", "synthetic", account_type="google")

    assert page.login_once(account) == "callback"
    page._allow_consent.assert_called_once_with(account)
    page.find_visible.assert_not_called()
    if initial_stage == "login":
        page._login_with_google.assert_called_once_with(account)
    else:
        page._login_with_google.assert_not_called()


@pytest.mark.parametrize("account_email", ("test@example.test", "other@example.test"))
def test_zoom_profile_popover_requires_the_exact_test_email(account_email) -> None:
    """核对头像弹层内的完整邮箱，其他账号不能继续允许授权。"""

    driver = Mock()
    driver.page_source = (
        f'<root><XCUIElementTypeStaticText visible="true" name="{account_email}"/></root>'
    )
    page = ZoomAuthorizationPage(driver)
    page.verify_origin = Mock()
    page.find_visible = Mock()
    page.find_visible.return_value.rect = {"x": 226, "y": 167, "width": 103, "height": 21}
    page.visible_tap_point = Mock(return_value=(201, 444))
    page.get_window_size = Mock(return_value=(402, 874))
    page.tap_coordinates = Mock()
    page.wait_until = Mock(side_effect=lambda predicate, **_: predicate(None))

    if account_email == "test@example.test":
        page._verify_consent_account("test@example.test")
        assert [call.args for call in page.tap_coordinates.call_args_list] == [
            (362, 178),
            (201, 444),
        ]
    else:
        with pytest.raises(AssertionError, match="专用测试邮箱不一致"):
            page._verify_consent_account("test@example.test")
        page.tap_coordinates.assert_called_once_with(362, 178)


def test_zoom_does_not_allow_consent_after_an_identity_mismatch() -> None:
    """已有提供商登录态与测试身份不符时，允许按钮始终不会被点击。"""

    page = ZoomAuthorizationPage(Mock())
    page.native_surface = nullcontext
    page.find_visible = Mock()
    page._verify_consent_account = Mock(side_effect=AssertionError("wrong test identity"))
    page.find_hittable = Mock()
    account = AgentAccount("Zoom", "test@example.test", "synthetic", account_type="google")

    with pytest.raises(AssertionError, match="wrong test identity"):
        page._allow_consent(account)
    page.find_hittable.assert_not_called()


def test_zoom_allows_the_verified_client_and_waits_for_the_actual_callback() -> None:
    """确认允许后仍等待真实回调，不能仅把点击成功当作绑定完成。"""

    page = ZoomAuthorizationPage(Mock())
    page.native_surface = nullcontext
    page.verify_origin = Mock()
    page.find_visible = Mock()
    page._verify_consent_account = Mock()
    page.find_hittable = Mock()
    page.stage = Mock(return_value="callback")
    page.wait_until = Mock(side_effect=lambda predicate, **_: predicate(None))
    account = AgentAccount("Zoom", "test@example.test", "synthetic", account_type="google")

    assert page._allow_consent(account) == "callback"
    page._verify_consent_account.assert_called_once_with(account.username)
    page.find_hittable.assert_called_once_with(module.L.CONSENT_ALLOW)
    page.find_hittable.return_value.click.assert_called_once_with()
    page.stage.assert_called_once_with()


@pytest.mark.parametrize("correct_foreground", (True, False))
def test_zoom_email_login_resumes_from_the_native_save_password_prompt(
    monkeypatch, correct_foreground
) -> None:
    """复现邮箱密码登录后的 iOS 提示，验证只选择以后并继续真实授权。"""
    driver = Mock()
    driver.page_source = (
        '<root><XCUIElementTypeStaticText visible="true" name="保存密码？"/>'
        '<XCUIElementTypeStaticText visible="true" name="安全储存密码，以便下次需要时自动填充。"/>'
        '<XCUIElementTypeButton visible="true" name="保存"/>'
        '<XCUIElementTypeButton visible="true" name="以后"/></root>'
    )
    browser = Mock(spec=module.AuthorizationBrowserPage)
    if not correct_foreground:
        browser.assert_foreground.side_effect = RuntimeError("wrong foreground")
    monkeypatch.setattr(module, "AuthorizationBrowserPage", Mock(return_value=browser))
    page = ZoomAuthorizationPage(driver)
    page.wait_until = lambda predicate, **_: predicate(None)
    later = Mock()
    page.find_all = Mock(return_value=[later])

    def show_consent():
        """系统弹窗关闭后，动态出现已知客户端的授权确认。"""
        driver.page_source = (
            '<root><XCUIElementTypeStaticText visible="true" '
            'name="Loona Deskmate would like permission to:"/>'
            '<XCUIElementTypeButton visible="true" name="Allow"/>'
            '<XCUIElementTypeButton visible="true" name="Decline"/></root>'
        )

    later.click.side_effect = show_consent
    if correct_foreground:
        assert page._wait_after_email_submit() == "consent"
        page.find_all.assert_called_once_with(module.L.SAVE_PASSWORD_LATER)
        later.click.assert_called_once_with()
    else:
        with pytest.raises(RuntimeError, match="wrong foreground"):
            page._wait_after_email_submit()
        later.click.assert_not_called()


@pytest.mark.parametrize("after_verification", ("consent", "human_verification"))
def test_zoom_waits_for_the_verified_provider_stage_without_clicking(after_verification):
    """验证码待输入时保持页面，只有出现真实后续阶段才能继续。"""
    driver = Mock(provider_verification_wait_seconds=120)
    page = ZoomAuthorizationPage(driver)
    page.verify_origin = Mock()
    page.observed_stage = Mock(side_effect=["human_verification", after_verification])
    page.find_hittable = Mock()

    def wait_for_verification(predicate, timeout):
        """模拟停留验证页和后续真实变化。"""
        assert timeout == 120
        assert predicate(None) is None
        stage = predicate(None)
        if stage is None:
            raise TimeoutException()
        return stage

    page.wait_until = Mock(side_effect=wait_for_verification)
    assert page._wait_for_manual_verification() == after_verification
    page.verify_origin.assert_called_once_with()
    page.find_hittable.assert_not_called()


def prepared_sso_page(monkeypatch, host, stage):
    """准备单次Google入口和官方浏览器替身，不生成真实授权或访问网络。"""
    page = ZoomAuthorizationPage(Mock())
    page.verify_origin = Mock()
    page.scroll_until_visible = Mock()
    button = Mock()
    button.is_displayed.return_value = True
    button.is_enabled.return_value = True
    page.find_all = Mock(return_value=[button])
    page.native_surface = nullcontext
    page.stage = Mock(return_value=stage)
    page.wait_until = lambda predicate, **kwargs: predicate(None)
    browser = Mock()
    browser.is_open.return_value = True
    browser.current_host.return_value = host
    monkeypatch.setattr(module, "AuthorizationBrowserPage", lambda driver: browser)
    google = Mock()
    factory = Mock(return_value=google)
    monkeypatch.setattr(module, "GoogleAuthorizationPage", factory)
    return page, browser, google, factory


def test_zoom_cached_google_session_can_return_directly_to_consent(monkeypatch):
    """已有SSO直接回Zoom时不能错误等待Google或重复提交凭据，确认仍交给身份校验分支。"""
    page, _, _, factory = prepared_sso_page(monkeypatch, "zoom.us", "consent")
    account = AgentAccount("Zoom", "test@example.test", "synthetic", account_type="google")
    assert page._login_with_google(account) == "consent"
    factory.assert_not_called()


def test_zoom_keeps_real_google_human_verification_as_a_block(monkeypatch):
    """真实Google验证不能被缓存返回分支改写成已授权。"""
    page, _, google, _ = prepared_sso_page(monkeypatch, "accounts.google.com", "login")
    google.sign_in.return_value = "human_verification"
    account = AgentAccount("Zoom", "test@example.test", "synthetic", account_type="google")
    assert page._login_with_google(account) == "human_verification"
    google.sign_in.assert_called_once()


def test_zoom_unknown_redirect_never_reaches_google_credential_entry(monkeypatch):
    """Google按钮跳往其他网站时停止，不提交账号或密码。"""
    page, _, _, factory = prepared_sso_page(monkeypatch, "unrelated.invalid", "unknown")
    account = AgentAccount("Zoom", "test@example.test", "synthetic", account_type="google")
    with pytest.raises(AssertionError, match="未授权网站"):
        page._login_with_google(account)
    factory.assert_not_called()


def test_zoom_fast_return_between_google_detection_and_handler_is_not_retried(monkeypatch):
    """检测Google之后已回到Zoom确认页时复查真实页面，不重复登录。"""
    page, browser, google, _ = prepared_sso_page(monkeypatch, "accounts.google.com", "consent")
    browser.current_host.side_effect = ["accounts.google.com", "zoom.us"]
    google.sign_in.side_effect = AssertionError("official page already returned")
    account = AgentAccount("Zoom", "test@example.test", "synthetic", account_type="google")
    assert page._login_with_google(account) == "consent"
    google.sign_in.assert_called_once()


@pytest.mark.parametrize("redirect_host", ("accounts.google.com", "unrelated.invalid", "zoom.us"))
def test_zoom_redirect_during_native_origin_check_revalidates_without_another_click(
    monkeypatch, redirect_host
):
    """Zoom快照与原生校验之间发生跳转时只接续官方Google；未知来源及其他断言仍停止。"""
    page, browser, google, factory = prepared_sso_page(monkeypatch, "zoom.us", "login")
    browser.current_host.side_effect = ["zoom.us", redirect_host]
    google.sign_in.return_value = "human_verification"
    entries = 0

    @contextmanager
    def provider_surface():
        """复现入口已点一次、第二次读取Zoom时页面刚跳转的真实顺序。"""
        nonlocal entries
        entries += 1
        if entries == 2:
            raise AssertionError("provider changed during native origin check")
        yield

    page.native_surface = provider_surface
    account = AgentAccount("Zoom", "test@example.test", "synthetic", account_type="google")
    if redirect_host == "accounts.google.com":
        assert page._login_with_google(account) == "human_verification"
        google.sign_in.assert_called_once_with(
            account.username, account.password, return_domains=("zoom.us",)
        )
    else:
        with pytest.raises(AssertionError, match="provider changed"):
            page._login_with_google(account)
        factory.assert_not_called()
    page.find_all.return_value[0].click.assert_called_once_with()


def test_zoom_google_entry_requeries_stale_reference_before_one_click(monkeypatch):
    """网页重绘使读取按钮失效时重新查找，旧引用和凭据均不重复提交。"""
    from selenium.common.exceptions import StaleElementReferenceException

    page, _, _, factory = prepared_sso_page(monkeypatch, "zoom.us", "consent")
    stale, fresh = Mock(), Mock()
    stale.is_displayed.return_value = True
    stale.is_enabled.side_effect = StaleElementReferenceException()
    fresh.is_displayed.return_value = fresh.is_enabled.return_value = True
    page.find_all.side_effect = [[stale], [fresh]]

    def poll(predicate, **kwargs):
        """按真实显式等待语义重取一次尚未发生点击的控件。"""
        value = predicate(None)
        return value or predicate(None)

    page.wait_until = poll
    account = AgentAccount("Zoom", "test@example.test", "synthetic", account_type="google")
    assert page._login_with_google(account) == "consent"
    stale.click.assert_not_called()
    fresh.click.assert_called_once_with()
    factory.assert_not_called()


def test_zoom_ambiguous_google_entries_never_click_or_enter_credentials(monkeypatch):
    """重复Google入口无法唯一定位时停止，不能点击第一项或继续提交凭据。"""
    page, _, _, factory = prepared_sso_page(monkeypatch, "zoom.us", "consent")
    buttons = [Mock(), Mock()]
    page.find_all.return_value = buttons
    account = AgentAccount("Zoom", "test@example.test", "synthetic", account_type="google")
    with pytest.raises(AssertionError, match="不唯一"):
        page._login_with_google(account)
    for button in buttons:
        button.click.assert_not_called()
    factory.assert_not_called()
