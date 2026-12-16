from __future__ import annotations

from unittest.mock import Mock

import pytest

from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.pages.loona import clickup_authorization_page as clickup
from mobile_ui.pages.loona import microsoft_authorization_page as microsoft
from mobile_ui.pages.loona import zoom_authorization_page as zoom
from mobile_ui.workflows.app_connection import AppConnectionWorkflow


def test_slack_missing_identity_stops_workflow_before_connecting() -> None:
    """验证缺少用户确认的Slack标识时不打开网页或创建无法安全清理的绑定。"""

    app = Mock()
    flow = AppConnectionWorkflow(app)
    with pytest.raises(ValueError, match="expected_account_label"):
        flow.connect(AgentAccount("Slack", "synthetic@example.test", "secret"))
    app.is_disconnected.assert_not_called()
    app.open_connection.assert_not_called()


@pytest.mark.parametrize(
    "module,page_class",
    (
        (microsoft, microsoft.MicrosoftAuthorizationPage),
        (clickup, clickup.ClickUpAuthorizationPage),
        (zoom, zoom.ZoomAuthorizationPage),
    ),
)
def test_provider_origin_is_checked_before_input(monkeypatch, module, page_class) -> None:
    """验证缺少真实系统浏览器时不查找或输入账号密码。"""

    browser = Mock()
    browser.is_open.return_value = False
    monkeypatch.setattr(module, "AuthorizationBrowserPage", Mock(return_value=browser))
    driver = Mock()
    page = page_class(driver)
    with pytest.raises(AssertionError, match="停止输入"):
        page.verify_origin()
    driver.find_element.assert_not_called()


@pytest.mark.parametrize(
    "text,expected",
    (
        ("帐户或密码不正确。如果你忘记了密码，请", "credentials_rejected"),
        ("需要管理员批准", "admin_approval"),
        ("验证身份", "human_verification"),
        ("更新密码？", "password_manager"),
        ("连接应用，让Loona Deskmate做得更多", "callback"),
    ),
)
def test_microsoft_stage_returns_only_a_fixed_status(text, expected) -> None:
    """验证凭据拒绝、管理员审批及人工挑战不会被误报为成功。"""

    driver = Mock()
    driver.page_source = f'<root><XCUIElementTypeStaticText visible="true" name="{text}"/></root>'
    assert microsoft.MicrosoftAuthorizationPage(driver).stage() == expected


@pytest.mark.parametrize("stage", ("human_verification", "admin_approval", "credentials_rejected"))
def test_microsoft_never_submits_credentials_during_a_block(stage) -> None:
    """验证遇到验证、审批或错误阶段时不继续输入或重复提交测试密码。"""

    page = microsoft.MicrosoftAuthorizationPage(Mock())
    page.verify_origin = Mock()
    page.wait_until = Mock(return_value=stage)
    page.find_visible = Mock()
    account = AgentAccount("Microsoft Teams", "synthetic@example.test", "secret-only")
    assert page.login_once(account) == stage
    page.find_visible.assert_not_called()


def test_clickup_requires_a_verified_workspace_before_any_input() -> None:
    """验证没有明确测试工作区时不能默认授权所有工作区。"""

    driver = Mock()
    page = clickup.ClickUpAuthorizationPage(driver)
    with pytest.raises(ValueError, match="workspace"):
        page.login_once(AgentAccount("ClickUp", "synthetic@example.test", "secret-only"))
    driver.find_element.assert_not_called()


def test_configured_workspace_is_private_and_not_part_of_repr() -> None:
    """验证新增工作区字段不会通过数据对象表示泄露到报告。"""

    account = AgentAccount("ClickUp", "synthetic@example.test", "secret-only", "private-workspace")
    assert "secret-only" not in repr(account)
    assert "private-workspace" not in repr(account)


@pytest.mark.parametrize(
    "text,expected",
    (
        ("电子邮件或密码不正确。请再次输入您的登录信息，或", "credentials_rejected"),
        ("Zoom受验证码保护，并且适用Google", "unknown"),
        ("我不是机器人", "human_verification"),
        ("输入验证码", "human_verification"),
    ),
)
def test_zoom_error_and_verification_are_not_success(text, expected) -> None:
    """验证真实凭据错误阻塞；页脚说明不误判为挑战，也不误报授权成功。"""

    driver = Mock()
    driver.page_source = f'<root><XCUIElementTypeStaticText visible="true" name="{text}"/></root>'
    assert zoom.ZoomAuthorizationPage(driver).stage() == expected


@pytest.mark.parametrize(
    "service,kind",
    (
        ("Microsoft Teams", "工作或学校帐户"),
        ("Microsoft To Do", "个人 Microsoft 帐户"),
    ),
)
def test_saved_identity_selection_matches_both_email_and_account_type(service, kind) -> None:
    """验证不会选择首个个人账号，也不会混用同邮箱的工作和个人身份。"""

    page = microsoft.MicrosoftAuthorizationPage(Mock())
    page.verify_origin = Mock()
    wrong_email, wrong_type, expected = Mock(), Mock(), Mock()
    wrong_email.get_attribute.return_value = f"使用 other@example.test {kind}登录。"
    other_kind = "工作或学校帐户" if service == "Microsoft To Do" else "个人 Microsoft 帐户"
    wrong_type.get_attribute.return_value = f"使用 test@example.test {other_kind}登录。"
    expected.get_attribute.return_value = f"使用 TEST@example.test {kind}登录。"
    page.find_all = Mock(return_value=[wrong_email, wrong_type, expected])
    page.select_expected_account(AgentAccount(service, "test@example.test", "not-a-real-secret"))
    expected.click.assert_called_once()
    wrong_email.click.assert_not_called()
    wrong_type.click.assert_not_called()


def test_unknown_saved_identity_uses_other_account_instead_of_a_personal_account() -> None:
    """验证没有精确匹配时只进入其他账号输入，不操作已有个人身份。"""

    page = microsoft.MicrosoftAuthorizationPage(Mock())
    page.verify_origin = Mock()
    page.find_all = Mock(return_value=[])
    other = Mock()
    page.find_visible = Mock(return_value=other)
    page.select_expected_account(AgentAccount("Microsoft To Do", "test@example.test", "secret"))
    page.find_visible.assert_called_once_with(microsoft.L.OTHER_ACCOUNT)
    other.click.assert_called_once()


def test_zoom_cookie_notice_is_not_a_login_or_a_challenge() -> None:
    """验证遮挡密码框的Cookie提示可单独识别，不误等登录或模拟验证码。"""

    driver = Mock()
    driver.page_source = (
        '<root><XCUIElementTypeButton visible="true" name="Cookie 设置"/>'
        '<XCUIElementTypeButton visible="true" name="接受所有 COOKIE"/></root>'
    )
    assert zoom.ZoomAuthorizationPage(driver).stage() == "cookie_notice"


def test_zoom_google_account_never_fills_the_zoom_password_form(monkeypatch) -> None:
    """Google 模式仅在入口跳转后使用凭据，Google 挑战如实传给业务工作流。"""

    browser = Mock()
    google = Mock()
    google.sign_in.return_value = "human_verification"
    monkeypatch.setattr(zoom, "AuthorizationBrowserPage", Mock(return_value=browser))
    monkeypatch.setattr(zoom, "GoogleAuthorizationPage", Mock(return_value=google))
    page = zoom.ZoomAuthorizationPage(Mock())
    from contextlib import nullcontext

    page.native_surface = nullcontext
    page.verify_origin = Mock()
    page.stage = Mock(return_value="login")
    page.is_displayed = Mock(return_value=False)
    page.scroll_until_visible = Mock()
    control = Mock()
    page.wait_until = Mock(side_effect=[True, control, "google"])
    page.find_all = Mock(return_value=[control])
    page.find_visible = Mock()
    account = AgentAccount("Zoom", "test@example.test", "synthetic", account_type="google")

    assert page.login_once(account) == "human_verification"
    page.find_visible.assert_not_called()
    control.click.assert_called_once()
    google.sign_in.assert_called_once_with(
        account.username, account.password, return_domains=("zoom.us",)
    )


@pytest.mark.parametrize(
    "account_type,kind", (("work", "工作或学校帐户"), ("personal", "个人 Microsoft 帐户"))
)
def test_outlook_uses_an_explicit_account_type(account_type, kind) -> None:
    """验证Outlook支持组织及个人身份，但必须按数据明确选择而不凭邮箱猜测。"""

    page = microsoft.MicrosoftAuthorizationPage(Mock())
    page.verify_origin = Mock()
    expected = Mock()
    expected.get_attribute.return_value = f"使用 test@example.test {kind}登录。"
    page.find_all = Mock(return_value=[expected])
    page.select_expected_account(
        AgentAccount("Outlook Mail", "test@example.test", "secret", account_type=account_type)
    )
    expected.click.assert_called_once()


def test_outlook_with_unknown_account_type_cannot_select_a_saved_identity() -> None:
    """验证缺少Outlook账户类型时在设备操作前失败，不复用任意个人账号。"""

    page = microsoft.MicrosoftAuthorizationPage(Mock())
    page.verify_origin = Mock()
    page.find_all = Mock()
    with pytest.raises(ValueError, match="account_type"):
        page.select_expected_account(AgentAccount("Outlook Mail", "test@example.test", "secret"))
    page.find_all.assert_not_called()


def test_microsoft_observation_uses_safari_tree_and_restores_before_callback(monkeypatch):
    """宿主树不可见时读官方浏览器树，回调后不继续绑定在已关闭的Safari树上。"""
    from contextlib import contextmanager

    browser = Mock()
    settings = {"surface": "auto"}

    @contextmanager
    def surface(domains):
        """模拟授权域名已核验后的临时原生控件树选择。"""
        assert domains == ("microsoftonline.com", "live.com", "login.microsoft.com")
        settings["surface"] = "safari"
        try:
            yield
        finally:
            settings["surface"] = "auto"

    browser.native_surface = surface
    browser.is_open.return_value = True
    monkeypatch.setattr(microsoft, "AuthorizationBrowserPage", lambda driver: browser)
    page = microsoft.MicrosoftAuthorizationPage(Mock())
    page.stage = lambda: "email" if settings["surface"] == "safari" else "callback"
    assert page.observed_stage() == "email"
    assert settings["surface"] == "auto"
    browser.is_open.return_value = False
    assert page.observed_stage() == "callback"


def test_microsoft_empty_password_readback_never_submits(monkeypatch):
    """WDA输入应答成功但密码仍空时，必须停止在提交前，避免错密计数。"""
    from contextlib import nullcontext

    account = AgentAccount("Microsoft Teams", "synthetic@example.test", "unused-pass")
    browser = Mock()
    browser.native_surface = lambda domains: nullcontext()
    monkeypatch.setattr(microsoft, "AuthorizationBrowserPage", lambda driver: browser)
    field = Mock()
    field.get_attribute.side_effect = lambda key: account.username if key == "name" else ""
    page = microsoft.MicrosoftAuthorizationPage(Mock())
    page.verify_origin = Mock()
    page.wait_until = Mock(return_value="password")
    page.find_all = Mock(return_value=[field])
    page.submit_button = Mock()
    with pytest.raises(AssertionError, match="尚未提交"):
        page.login_once(account)
    page.submit_button.assert_not_called()


def test_microsoft_consent_for_different_identity_is_not_accepted(monkeypatch):
    """Loona客户端页面仍须核对提供商身份，不能默认同意其他账号授权。"""
    from contextlib import nullcontext

    browser = Mock()
    browser.native_surface = lambda domains: nullcontext()
    monkeypatch.setattr(microsoft, "AuthorizationBrowserPage", lambda driver: browser)
    driver = Mock()
    driver.page_source = (
        '<root><XCUIElementTypeStaticText visible="true" name="Loona Deskmate 请求的权限"/></root>'
    )
    page = microsoft.MicrosoftAuthorizationPage(driver)
    page.find_all = Mock()
    with pytest.raises(AssertionError, match="预期身份"):
        page.finish_signed_in(
            "consent", AgentAccount("Microsoft Teams", "synthetic@example.test", "unused")
        )
    page.find_all.assert_not_called()


def test_microsoft_closed_browser_callback_never_clicks_stale_prompt(monkeypatch):
    """保持登录提示自动回调后，只确认Loona回调，不在旧坐标点击网页。"""
    browser = Mock()
    browser.is_open.return_value = False
    monkeypatch.setattr(microsoft, "AuthorizationBrowserPage", lambda driver: browser)
    driver = Mock()
    driver.page_source = (
        '<root><XCUIElementTypeStaticText visible="true" '
        'name="连接应用，让Loona Deskmate做得更多"/></root>'
    )
    page = microsoft.MicrosoftAuthorizationPage(driver)
    page._confirm_signed_in_prompt = Mock()
    assert (
        page.finish_signed_in(
            "stay_signed_in", AgentAccount("Microsoft Teams", "test@example.invalid", "unused")
        )
        == "callback"
    )
    page._confirm_signed_in_prompt.assert_not_called()


def test_microsoft_callback_between_open_check_and_native_scope_is_rechecked(monkeypatch):
    """浏览器存在检查与读取之间关闭时重新核验回调，未确认回调不能默认成功。"""
    browser = Mock()
    browser.is_open.side_effect = [True, False]
    monkeypatch.setattr(microsoft, "AuthorizationBrowserPage", lambda driver: browser)
    driver = Mock()
    driver.page_source = (
        '<root><XCUIElementTypeStaticText visible="true" '
        'name="连接应用，让Loona Deskmate做得更多"/></root>'
    )
    page = microsoft.MicrosoftAuthorizationPage(driver)
    page._confirm_signed_in_prompt = Mock(side_effect=AssertionError("closed during navigation"))
    assert (
        page.finish_signed_in(
            "stay_signed_in", AgentAccount("Microsoft Teams", "test@example.invalid", "unused")
        )
        == "callback"
    )
    page._confirm_signed_in_prompt.assert_called_once()


def test_microsoft_password_page_checkbox_is_not_a_signed_in_confirmation():
    """密码页的保持登录复选文案不能误判为已经登录的确认页。"""
    driver = Mock()
    driver.page_source = (
        '<root><XCUIElementTypeStaticText visible="true" name="保持登录状态"/>'
        '<XCUIElementTypeSecureTextField visible="true" name="password"/>'
        '<XCUIElementTypeButton visible="true" name="登录"/></root>'
    )
    assert microsoft.MicrosoftAuthorizationPage(driver).stage() == "password"


def test_microsoft_signed_in_prompt_requires_its_two_confirmation_buttons():
    """只有明确的是/否确认控件且无密码框时才进入保持登录分支。"""
    driver = Mock()
    driver.page_source = (
        '<root><XCUIElementTypeStaticText visible="true" name="是否保持登录状态？"/>'
        '<XCUIElementTypeButton visible="true" name="是"/>'
        '<XCUIElementTypeButton visible="true" name="否"/></root>'
    )
    assert microsoft.MicrosoftAuthorizationPage(driver).stage() == "stay_signed_in"
