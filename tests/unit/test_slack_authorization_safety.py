from __future__ import annotations

from contextlib import nullcontext
from unittest.mock import Mock, call
from xml.sax.saxutils import quoteattr

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.integrations.verification_email import ImapVerificationSettings
from mobile_ui.pages.loona import slack_authorization_page as slack


@pytest.mark.parametrize("second_value", ("synthetic@example.test", "synthetic@exa"))
def test_slack_refills_a_truncated_email_before_submitting(monkeypatch, second_value):
    """Safari 丢字时只重填一次，完整回读后才允许继续。"""
    browser = Mock()
    browser.current_host.return_value = "synthetic.slack.com"
    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock(return_value=browser))
    page = slack.SlackAuthorizationPage(Mock())
    field = Mock(id="email-field")
    field.get_attribute.side_effect = ["synthetic@exa", second_value]
    page.find_hittable = Mock(return_value=field)
    page.find_visible = Mock(return_value=field)

    def wait_for_address(predicate, **_):
        """用输入后实际读到的地址模拟等待结果。"""
        if not predicate(None):
            raise TimeoutException()

    page.wait_until = Mock(side_effect=wait_for_address)
    address = "synthetic@example.test"
    account = AgentAccount("Slack", address, "secret", "https://synthetic.slack.com")
    if second_value == address:
        page._enter_login_email(account)
    else:
        with pytest.raises(AssertionError, match="邮箱输入未完整保留"):
            page._enter_login_email(account)
    field.send_keys.assert_called_once_with(address)
    page.driver.execute_script.assert_called_once_with(
        "mobile: keys", {"elementId": field.id, "keys": list(address)}
    )


@pytest.mark.parametrize(
    "label",
    [
        "Cookie 设置, 打开首选项中心对话框",
        "Cookie同意管理, 打开首选项中心对话框",
        "拒绝所有",
    ],
)
def test_current_and_legacy_cookie_controls_precede_workspace_input(monkeypatch, label):
    """新旧Cookie遮挡均先识别，不能把被覆盖的工作区字段当成可输入表单。"""
    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock())
    driver = Mock()
    driver.page_source = (
        f'<root><XCUIElementTypeButton visible="true" name={quoteattr(label)}/>'
        '<XCUIElementTypeTextField visible="true" name="输入工作区的 Slack 网址"/></root>'
    )
    page = slack.SlackAuthorizationPage(driver)
    page.native_surface = nullcontext
    assert page.stage() == "cookie_notice"


def test_cookie_reject_all_is_preferred_without_accepting_tracking(monkeypatch):
    """已走查的拒绝所有按钮出现时直接拒绝，不误点接受或猜测偏好开关。"""
    submit = Mock()
    monkeypatch.setattr(slack, "MicrosoftAuthorizationPage", Mock(return_value=submit))
    page = slack.SlackAuthorizationPage(Mock())
    page.stage = Mock(side_effect=["cookie_notice", "workspace"])
    page.native_surface = nullcontext
    page.is_displayed = Mock(return_value=True)
    assert page.prepare_form() == "workspace"
    submit.submit_button.assert_called_once_with(slack.L.COOKIE_REJECT_ALL)


@pytest.mark.parametrize("login_hittable", (True, False))
def test_cookie_banner_preserves_current_settings_when_login_is_reachable(
    monkeypatch, login_hittable
):
    """表单全部能命中才保留横幅继续，否则进入 Cookie 设置。"""
    submit = Mock()
    monkeypatch.setattr(slack, "MicrosoftAuthorizationPage", Mock(return_value=submit))
    page = slack.SlackAuthorizationPage(Mock())
    page.stage = Mock(side_effect=["cookie_notice", "workspace"])
    page.native_surface = nullcontext
    page.is_displayed = Mock(return_value=False)
    page.find_hittable = Mock(side_effect=None if login_hittable else TimeoutException())

    assert page.prepare_form() == ("login" if login_hittable else "workspace")
    if login_hittable:
        submit.submit_button.assert_not_called()
    else:
        submit.submit_button.assert_called_once_with(slack.L.COOKIE_SETTINGS)


def test_workspace_retries_only_public_input_after_delayed_overlay(monkeypatch):
    """异步遮挡后只重填公开工作区一次，回读通过前不能提交，也不输入密码。"""
    submit = Mock()
    monkeypatch.setattr(slack, "MicrosoftAuthorizationPage", Mock(return_value=submit))
    page = slack.SlackAuthorizationPage(Mock())
    page.prepare_form = Mock(side_effect=["workspace", "workspace", "human_verification"])
    page.native_surface = nullcontext
    page.find_hittable = Mock()
    page.find_visible = Mock()
    page.find_visible.return_value.get_attribute.return_value = "synthetic"
    page.wait_until = Mock(side_effect=[TimeoutException(), True, True])
    account = AgentAccount(
        "Slack", "synthetic@example.test", "secret", "https://synthetic.slack.com"
    )
    assert page.login_once(account) == "human_verification"
    assert page.find_hittable.return_value.send_keys.call_args_list == [
        call("synthetic"),
        call("synthetic"),
    ]
    submit.submit_button.assert_called_once_with(slack.L.CONTINUE, native_click=True)


def test_workspace_failed_readback_never_submits(monkeypatch):
    """工作区仍未保留则停止，不能向其他工作区继续或提交凭据。"""
    submit = Mock()
    monkeypatch.setattr(slack, "MicrosoftAuthorizationPage", Mock(return_value=submit))
    page = slack.SlackAuthorizationPage(Mock())
    page.prepare_form = Mock(return_value="workspace")
    page.native_surface = nullcontext
    page.find_hittable = Mock()
    page.find_visible = Mock()
    page.wait_until = Mock(side_effect=TimeoutException())
    account = AgentAccount(
        "Slack", "synthetic@example.test", "secret", "https://synthetic.slack.com"
    )
    with pytest.raises(AssertionError, match="工作区输入未保留"):
        page.login_once(account)
    submit.submit_button.assert_not_called()


@pytest.mark.parametrize("loaded_stage", ("workspace", "login", "human_verification"))
def test_unknown_loading_waits_for_a_known_stage_without_input(loaded_stage) -> None:
    """验证域名先加载时等到已知页面才继续，人工验证仍只返回阻塞而不进行操作。"""

    page = slack.SlackAuthorizationPage(Mock())
    page.stage = Mock(side_effect=["unknown", "unknown", loaded_stage])
    page.find_visible = Mock()
    page.wait_until = Mock(
        side_effect=lambda predicate, timeout: predicate(None) or predicate(None)
    )
    assert page.prepare_form() == loaded_stage
    page.wait_until.assert_called_once()
    page.find_visible.assert_not_called()


def test_unrecognized_slack_page_times_out_without_clicking_or_submitting() -> None:
    """验证未知页面有限等待后仍停止，不能点击猜测按钮或重试登录密码。"""

    page = slack.SlackAuthorizationPage(Mock())
    page.stage = Mock(return_value="unknown")
    page.wait_until = Mock(side_effect=TimeoutException())
    page.find_visible = Mock()
    assert page.prepare_form() == "unknown"
    page.find_visible.assert_not_called()


@pytest.mark.parametrize(
    "workspace",
    (
        "",
        "synthetic",
        "http://synthetic.slack.com",
        "https://slack.com",
        "https://synthetic.slack.com.attacker.test",
        "https://name:secret@synthetic.slack.com",
        "https://synthetic.slack.com:443",
        "https://synthetic.slack.com/channel",
        "https://synthetic.slack.com?code=secret",
        "https://synthetic.slack.com#secret",
    ),
)
def test_invalid_workspace_stops_before_device_operation(workspace) -> None:
    """验证缺少或非精确工作区地址时，不输入密码、不操作设备且不泄露配置值。"""

    page = slack.SlackAuthorizationPage(Mock())
    page.prepare_form = Mock()
    with pytest.raises(ValueError, match="HTTPS") as error:
        page.login_once(AgentAccount("Slack", "synthetic@example.test", "secret-only", workspace))
    assert "secret" not in str(error.value)
    page.prepare_form.assert_not_called()


def test_explicit_workspace_accepts_only_the_configured_host() -> None:
    """验证返回明确工作区主机，不扩展成任意Slack子域名或其他工作区。"""

    assert slack.slack_workspace_host("https://synthetic.slack.com/") == "synthetic.slack.com"


def test_missing_browser_cannot_switch_to_a_normal_safari_session(monkeypatch) -> None:
    """验证没有Loona授权浏览器时不会切换Safari进程或查找账号字段。"""

    browser = Mock()
    browser.is_open.return_value = False
    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock(return_value=browser))
    driver = Mock()
    with (
        pytest.raises(AssertionError, match="停止输入"),
        slack.SlackAuthorizationPage(driver).native_surface(),
    ):
        pytest.fail("不应进入授权输入范围")
    driver.update_settings.assert_not_called()


def test_safari_surface_always_restores_automatic_app_detection(monkeypatch) -> None:
    """验证敏感步骤失败仍恢复自动前台识别，不能让后续恢复守卫固定指向Safari。"""

    browser = Mock()
    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock(return_value=browser))
    driver = Mock()
    with (
        pytest.raises(RuntimeError, match="synthetic"),
        slack.SlackAuthorizationPage(driver).native_surface(),
    ):
        raise RuntimeError("synthetic")
    assert driver.update_settings.call_args.args[0] == {
        "defaultActiveApplication": "auto",
        "boundElementsByIndex": False,
    }
    driver.activate_app.assert_not_called()


@pytest.mark.parametrize(
    "text,expected",
    (
        ("我们无法识别此浏览器", "human_verification"),
        ("6 位数字确认码", "human_verification"),
        ("密码不正确", "credentials_rejected"),
        ("需要管理员批准", "admin_approval"),
    ),
)
def test_slack_returns_fixed_block_status_without_page_content(monkeypatch, text, expected) -> None:
    """验证验证码、错误密码及审批只返回枚举，不返回邮箱或原始网页。"""

    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock())
    driver = Mock()
    driver.page_source = (
        f'<root><XCUIElementTypeStaticText visible="true" name={quoteattr(text)}/></root>'
    )
    page = slack.SlackAuthorizationPage(driver)
    page.native_surface = Mock(side_effect=nullcontext)
    assert page.stage() == expected


def test_slack_challenge_never_submits_another_password() -> None:
    """验证新浏览器确认码分支立即停止，不尝试填写验证码、重复密码或其他登录渠道。"""

    page = slack.SlackAuthorizationPage(Mock())
    page.prepare_form = Mock(return_value="human_verification")
    page.find_visible = Mock()
    assert (
        page.login_once(
            AgentAccount(
                "Slack", "synthetic@example.test", "secret-only", "https://synthetic.slack.com"
            )
        )
        == "human_verification"
    )
    page.find_visible.assert_not_called()


def test_six_email_fields_are_distinguished_from_a_captcha(monkeypatch) -> None:
    """验证只有已走查标题及6个数字输入框同时出现才进入邮箱收码分支。"""

    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock())
    driver = Mock()
    driver.page_source = (
        '<root><XCUIElementTypeStaticText visible="true" name="我们无法识别此浏览器"/>'
        + "".join(
            f'<XCUIElementTypeTextField visible="true" name="6 个中的第 {index} 位数字"/>'
            for index in range(1, 7)
        )
        + "</root>"
    )
    page = slack.SlackAuthorizationPage(driver)
    page.native_surface = Mock(side_effect=nullcontext)
    assert page.stage() == "email_confirmation"


def test_mail_auth_failure_stops_before_submitting_slack_password(monkeypatch) -> None:
    """验证邮箱认证失败时不再提交Slack密码或发起新的确认码请求。"""

    mail = ImapVerificationSettings(address="synthetic@example.test", host="imap.feishu.cn")
    account = AgentAccount(
        "Slack",
        "synthetic@example.test",
        "secret-only",
        "https://synthetic.slack.com",
        verification_email=mail,
    )
    code_reader = Mock()
    code_reader.checkpoint.side_effect = RuntimeError("synthetic mail failure")
    monkeypatch.setattr(slack, "SlackConfirmationCodeReader", Mock(return_value=code_reader))
    page = slack.SlackAuthorizationPage(Mock())
    page.prepare_form = Mock(return_value="login")
    page.find_visible = Mock()
    assert page.login_once(account) == "email_reader_unavailable"
    page.find_visible.assert_not_called()


def test_existing_confirmation_page_never_searches_yesterdays_mail(monkeypatch) -> None:
    """验证未由本轮触发的旧确认码页面不临时补游标、不搜索历史验证码。"""

    factory = Mock()
    monkeypatch.setattr(slack, "SlackConfirmationCodeReader", factory)
    mail = ImapVerificationSettings(address="synthetic@example.test", host="imap.feishu.cn")
    page = slack.SlackAuthorizationPage(Mock())
    page.prepare_form = Mock(return_value="email_confirmation")
    assert (
        page.login_once(
            AgentAccount(
                "Slack",
                "synthetic@example.test",
                "secret-only",
                "https://synthetic.slack.com",
                verification_email=mail,
            )
        )
        == "email_confirmation"
    )
    factory.assert_not_called()


@pytest.mark.parametrize("focus_is_secure", (False, True))
def test_slack_blocks_password_in_email_field_and_does_not_submit(
    monkeypatch, focus_is_secure
) -> None:
    """焦点错误时禁止输入，输入后若邮箱被改写则清空且停止提交。"""

    account = AgentAccount(
        "Slack", "synthetic@example.test", "secret", "https://synthetic.slack.com"
    )
    driver = Mock()
    active = driver.switch_to.active_element
    active.tag_name = (
        "XCUIElementTypeSecureTextField" if focus_is_secure else "XCUIElementTypeTextField"
    )
    active.get_attribute.side_effect = lambda name: (
        ("密码" if focus_is_secure else "电子邮件地址") if name == "name" else ""
    )
    page = slack.SlackAuthorizationPage(driver)
    page.prepare_form = Mock(return_value="login")
    page.native_surface = Mock(side_effect=nullcontext)
    page.find_hittable = Mock()
    page.find_hittable.return_value.get_attribute.return_value = ""
    page.hide_keyboard = Mock()
    page.scroll_until_visible = Mock()
    email_field = Mock()
    email_field.get_attribute.side_effect = [account.username, account.username + account.password]
    page.find_visible = Mock(return_value=email_field)

    def wait_for_focus(predicate, *, timeout):
        """保留谓词真值，同时缩短等待失败的单元路径。"""

        result = predicate(None)
        if not result:
            raise TimeoutException()
        return result

    page.wait_until = Mock(side_effect=wait_for_focus)
    browser = Mock()
    browser.current_host.return_value = "synthetic.slack.com"
    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock(return_value=browser))
    submitter = Mock()
    monkeypatch.setattr(slack, "MicrosoftAuthorizationPage", Mock(return_value=submitter))

    match = "邮箱框在密码输入期间发生变化" if focus_is_secure else "密码框未取得键盘焦点"
    with pytest.raises(AssertionError, match=match):
        page.login_once(account)
    if focus_is_secure:
        active.send_keys.assert_called_once_with(account.password)
        driver.execute_script.assert_not_called()
    else:
        active.send_keys.assert_not_called()
        driver.execute_script.assert_called_once_with(
            "mobile: keys", {"elementId": active.id, "keys": ["XCUIKeyboardKeyTab"]}
        )
    assert email_field.clear.call_count == 1 + int(focus_is_secure)
    submitter.submit_button.assert_not_called()


def test_confirmation_code_cannot_be_entered_on_another_workspace(monkeypatch) -> None:
    """验证即使已取得验证码，也不能向非配置工作区填写。"""

    browser = Mock()
    browser.current_host.return_value = "other.slack.com"
    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock(return_value=browser))
    page = slack.SlackAuthorizationPage(Mock())
    page.native_surface = Mock(side_effect=nullcontext)
    page.find_visible = Mock()
    with pytest.raises(AssertionError, match="工作区不匹配"):
        page.enter_email_confirmation(
            AgentAccount(
                "Slack", "synthetic@example.test", "secret-only", "https://synthetic.slack.com"
            ),
            "123456",
        )
    page.find_visible.assert_not_called()


def test_save_password_overlay_is_not_a_closed_browser(monkeypatch) -> None:
    """验证系统保存密码遮挡URL时仍识别弹窗，而不误报网页关闭或绑定成功。"""

    browser = Mock()
    browser.is_open.return_value = False
    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock(return_value=browser))
    driver = Mock()
    driver.page_source = (
        "<root>"
        + "".join(
            f'<XCUIElementTypeStaticText visible="true" name="{name}"/>'
            for name in ("保存密码？", "以后", "保存")
        )
        + "</root>"
    )
    assert slack.SlackAuthorizationPage(driver).stage() == "password_manager"


def test_save_password_dismissal_does_not_require_the_covered_browser() -> None:
    """验证只点被测前台的以后，不切换Safari或保存系统密码。"""

    driver = Mock()
    driver.capabilities = {"appium:bundleId": "synthetic.app"}
    page = slack.SlackAuthorizationPage(driver)
    page.stage = Mock(side_effect=["password_manager", "email_confirmation"])
    page.active_bundle_id = Mock(return_value="synthetic.app")
    page.find_visible = Mock()
    page.native_surface = Mock()
    page.wait_until = Mock(return_value=True)
    assert page.prepare_form() == "email_confirmation"
    page.find_visible.assert_called_once_with(slack.L.LATER)
    page.find_visible.return_value.click.assert_called_once()
    page.native_surface.assert_not_called()


def test_save_password_overlay_in_another_app_is_not_clicked() -> None:
    """验证前台已切换时停止，不操作其他应用的保存密码弹窗。"""

    driver = Mock()
    driver.capabilities = {"appium:bundleId": "synthetic.app"}
    page = slack.SlackAuthorizationPage(driver)
    page.stage = Mock(return_value="password_manager")
    page.active_bundle_id = Mock(return_value="another.app")
    page.find_visible = Mock()
    with pytest.raises(AssertionError, match="不属于被测前台"):
        page.prepare_form()
    page.find_visible.assert_not_called()


def test_email_confirmation_title_may_scroll_behind_keyboard(monkeypatch) -> None:
    """验证键盘将标题滚出可见区后，仍识别同一已走查邮箱确认页。"""

    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock())
    driver = Mock()
    driver.page_source = (
        '<root><XCUIElementTypeStaticText visible="false" name="我们无法识别此浏览器"/>'
        + "".join(
            f'<XCUIElementTypeTextField visible="true" name="6 个中的第 {i} 位数字"/>'
            for i in range(1, 7)
        )
        + "</root>"
    )
    page = slack.SlackAuthorizationPage(driver)
    page.native_surface = Mock(side_effect=nullcontext)
    assert page.stage() == "email_confirmation"


def test_each_code_field_is_focused_and_first_five_digits_are_read_back(monkeypatch) -> None:
    """验证输入前逐框聚焦，并回读前五位，避免首位丢失后继续提交不完整验证码。"""

    browser = Mock()
    browser.current_host.return_value = "synthetic.slack.com"
    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock(return_value=browser))
    driver = Mock()
    driver.page_source = (
        '<root><XCUIElementTypeStaticText visible="false" name="我们无法识别此浏览器"/>'
        '<XCUIElementTypeStaticText visible="true" name="发送到 synthetic@example.test"/></root>'
    )
    page = slack.SlackAuthorizationPage(driver)
    page.native_surface = Mock(side_effect=nullcontext)
    fields = [Mock() for _ in range(6)]
    page.find_visible = Mock(side_effect=fields)
    page.wait_until = Mock(return_value=True)
    page.enter_email_confirmation(
        AgentAccount(
            "Slack", "synthetic@example.test", "synthetic-secret", "https://synthetic.slack.com"
        ),
        "123456",
    )
    for field, digit in zip(fields, "123456", strict=True):
        field.click.assert_called_once()
        field.send_keys.assert_called_once_with(digit)
        assert field.method_calls[:2] == [call.click(), call.send_keys(digit)]
    assert page.wait_until.call_count == 5


def test_consent_can_be_detected_before_allow_button_is_scrolled_into_view(monkeypatch) -> None:
    """验证正式授权标题及真实允许按钮共同识别权限页，不要求按钮初始就在可见区。"""

    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock())
    driver = Mock()
    driver.page_source = (
        '<root><XCUIElementTypeStaticText visible="true" name="允许 Loona Deskmate 访问 Slack"/>'
        '<XCUIElementTypeButton visible="false" name="允许"/></root>'
    )
    page = slack.SlackAuthorizationPage(driver)
    page.native_surface = Mock(side_effect=nullcontext)
    assert page.stage() == "consent"


def test_consent_for_another_workspace_never_clicks_allow(monkeypatch) -> None:
    """验证允许前必须匹配精确工作区域名，不能授权同提供商的其他工作区。"""

    browser = Mock()
    browser.current_host.return_value = "other.slack.com"
    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock(return_value=browser))
    page = slack.SlackAuthorizationPage(Mock())
    page.native_surface = Mock(side_effect=nullcontext)
    page.find_visible = Mock()
    with pytest.raises(AssertionError, match="工作区不匹配"):
        page.allow_configured_workspace(
            AgentAccount(
                "Slack", "synthetic@example.test", "synthetic-secret", "https://synthetic.slack.com"
            )
        )
    page.find_visible.assert_not_called()


def test_disabled_allow_cannot_create_a_binding(monkeypatch) -> None:
    """验证唯一允许按钮不可用时不盲点、不滚动或提交其他权限。"""

    browser = Mock()
    browser.current_host.return_value = "synthetic.slack.com"
    monkeypatch.setattr(slack, "AuthorizationBrowserPage", Mock(return_value=browser))
    page = slack.SlackAuthorizationPage(Mock())
    page.native_surface = Mock(side_effect=nullcontext)
    page.find_visible = Mock()
    button = Mock()
    button.is_enabled.return_value = False
    page.find_all = Mock(return_value=[button])
    page.scroll_to_element = Mock()
    with pytest.raises(AssertionError, match="不可用"):
        page.allow_configured_workspace(
            AgentAccount(
                "Slack", "synthetic@example.test", "synthetic-secret", "https://synthetic.slack.com"
            )
        )
    button.click.assert_not_called()
    page.scroll_to_element.assert_not_called()
