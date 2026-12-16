from contextlib import nullcontext
from unittest.mock import Mock

import pytest
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException

from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.locators.loona.other_mail_authorization_locators import (
    OtherMailAuthorizationLocators as L,
)
from mobile_ui.pages.loona import notion_authorization_page as notion
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage
from mobile_ui.pages.loona.notion_authorization_page import NotionAuthorizationPage
from mobile_ui.pages.loona.other_mail_authorization_page import OtherMailAuthorizationPage


def test_native_authorization_surface_restores_settings_after_failure():
    """验证授权网页异常后恢复原 App 控件树和空闲等待。"""
    driver = Mock()
    original = {
        "defaultActiveApplication": "auto",
        "boundElementsByIndex": False,
        "waitForIdleTimeout": 0,
    }
    driver.get_settings.return_value = original.copy()
    driver.capabilities = {"bundleId": "com.example.test"}
    page = AuthorizationBrowserPage(driver)
    page.active_bundle_id = Mock(return_value="com.example.test")
    page.is_open = Mock(return_value=True)
    page.wait_until_provider_host = Mock()
    with pytest.raises(RuntimeError), page.native_surface(("example.test",)):
        raise RuntimeError("synthetic")
    driver.update_settings.assert_called_with(original)


def test_authorization_foreground_guard_rejects_another_app_before_typing():
    """验证浏览器控件还存在时也不能向另一前台应用输入。"""
    driver = Mock()
    driver.capabilities = {"bundleId": "com.example.test"}
    page = AuthorizationBrowserPage(driver)
    page.active_bundle_id = Mock(return_value="com.example.other")
    with pytest.raises(RuntimeError, match="不在前台"):
        page.assert_foreground()
    driver.find_element.assert_not_called()


def test_foreground_guard_ignores_a_stale_safari_surface(monkeypatch):
    """验证外部 WDA 读取真实前台，不能借用仍存在的 Safari 控件树绕过检查。"""
    from io import BytesIO

    from mobile_ui.pages.loona import authorization_browser_page as module

    driver = Mock()
    driver.capabilities = {
        "bundleId": "com.example.test",
        "webDriverAgentUrl": "http://127.0.0.1:8100",
    }
    opener = Mock()
    opener.open.return_value = BytesIO(b'{"value":{"bundleId":"com.example.other"}}')
    monkeypatch.setattr(module, "build_opener", Mock(return_value=opener))
    page = AuthorizationBrowserPage(driver)
    page.active_bundle_id = Mock(return_value="com.apple.SafariViewService")
    with pytest.raises(RuntimeError, match="不在前台"):
        page.assert_foreground()
    opener.open.assert_called_once_with("http://127.0.0.1:8100/wda/activeAppInfo", timeout=5)
    page.active_bundle_id.assert_not_called()


@pytest.mark.parametrize(
    "returned",
    ("com.example.test", "com.apple.SafariViewService", "com.apple.AuthenticationServicesUI"),
)
def test_authorization_waits_read_only_for_a_brief_launcher_transition(returned):
    """系统主屏短暂过渡后只认可真实目标或授权宿主，不通过激活App改变现场。"""
    driver = Mock(capabilities={"bundleId": "com.example.test"})
    page = AuthorizationBrowserPage(driver)
    page.active_bundle_id = Mock(side_effect=["com.apple.springboard", returned])
    page.wait_until = Mock(side_effect=lambda condition, **_: condition(None))

    page.assert_foreground()
    page.wait_until.assert_called_once()
    assert page.wait_until.call_args.kwargs["timeout"] == 3
    driver.activate_app.assert_not_called()
    driver.find_element.assert_not_called()


@pytest.mark.parametrize("timeout", (3, 10))
def test_persistent_launcher_cannot_pass_the_authorization_foreground_guard(timeout):
    """持续停留主屏时有界失败，不能把主屏等待本身当作授权前台通过。"""
    from selenium.common.exceptions import TimeoutException

    driver = Mock(capabilities={"bundleId": "com.example.test"})
    page = AuthorizationBrowserPage(driver)
    page.active_bundle_id = Mock(return_value="com.apple.springboard")
    page.wait_until = Mock(side_effect=TimeoutException())

    with pytest.raises(RuntimeError, match="主屏过渡等待超时"):
        page.assert_foreground(springboard_timeout=timeout)
    assert page.wait_until.call_args.kwargs["timeout"] == timeout
    driver.activate_app.assert_not_called()
    driver.find_element.assert_not_called()


def test_foreign_app_during_launcher_wait_is_rejected_immediately():
    """等待中出现其他应用时立即停止，不能等它离开后继续输入。"""
    driver = Mock(capabilities={"bundleId": "com.example.test"})
    page = AuthorizationBrowserPage(driver)
    page.active_bundle_id = Mock(side_effect=["com.apple.springboard", "com.example.foreign"])
    page.wait_until = Mock(side_effect=lambda condition, **_: condition(None))

    with pytest.raises(RuntimeError, match="com.example.foreign"):
        page.assert_foreground()
    driver.activate_app.assert_not_called()
    driver.find_element.assert_not_called()


def test_other_mail_never_inputs_without_auto_mode_configuration():
    """验证没有显式选择自动识别时不读取或输入网页字段。"""
    driver = Mock()
    with pytest.raises(ValueError, match="auto"):
        OtherMailAuthorizationPage(driver).login_once(
            AgentAccount("其他邮箱", "test@example.test", "synthetic")
        )
    driver.find_element.assert_not_called()


def test_other_mail_wrong_host_never_reads_client_code_fields(monkeypatch):
    """验证相似主机名即使通过外层等待，也不能输入邮箱授权码。"""
    from mobile_ui.pages.loona import other_mail_authorization_page as module

    browser = Mock()
    browser.assert_foreground = Mock()
    browser.is_open.return_value = True
    browser.current_host.return_value = "other.api.loonadm.com"
    monkeypatch.setattr(module, "AuthorizationBrowserPage", Mock(return_value=browser))
    page = OtherMailAuthorizationPage(Mock())
    page.find_visible = Mock()
    with pytest.raises(AssertionError, match="精确匹配"):
        page.verify_origin()
    page.find_visible.assert_not_called()


@pytest.mark.parametrize(
    "message,rejected",
    (
        ("授权码或密码不正确。请到邮箱设置中重新获取授权码/应用专用密码后重试", True),
        ("请勿填写邮箱登录密码；授权码 / 应用专用密码在邮箱设置中获取", False),
    ),
)
def test_other_mail_rejection_is_terminal_but_the_password_hint_is_not(
    monkeypatch, message, rejected
):
    """验证真实服务端拒绝立即结束等待，表单安全提示不误判为连接错误。"""

    from xml.etree import ElementTree as ET

    from mobile_ui.pages.loona import other_mail_authorization_page as module

    browser = Mock()
    browser.is_open.return_value = True
    monkeypatch.setattr(module, "AuthorizationBrowserPage", Mock(return_value=browser))
    root = ET.Element("root")
    ET.SubElement(root, "XCUIElementTypeStaticText", visible="true", name=message)
    driver = Mock()
    driver.page_source = ET.tostring(root, encoding="unicode")
    assert OtherMailAuthorizationPage(driver).stage() == (
        "connection_rejected" if rejected else None
    )


@pytest.mark.parametrize(
    "actual,expected,valid",
    (
        ("•", "synthetic", False),
        ("•••••••••", "synthetic", True),
        ("synthetic", "synthetic", True),
        ("synthetiX", "synthetic", False),
    ),
)
def test_mail_client_code_must_be_complete_before_submission(actual, expected, valid):
    """验证弹层截断的单字符、错误字符均拒绝，完整掩码及精确值可通过。"""
    assert OtherMailAuthorizationPage.client_code_matches(actual, expected) is valid


@pytest.mark.parametrize("recovers", (False, True))
def test_mail_retypes_a_truncated_code_without_submitting_it(recovers):
    """验证丢键只补当前字符，持续丢键时停止，不能提交不完整授权码。"""

    page = OtherMailAuthorizationPage(Mock())
    page.verify_origin = Mock()
    page.dismiss_password_suggestion = Mock()
    page.driver.capabilities = {"bundleId": "com.example.test"}
    page.driver.execute_script.return_value = {"bundleId": "com.example.test"}
    element = Mock()
    element.id = "synthetic-field"
    state = {"value": "", "dropped": False}
    element.get_attribute.side_effect = lambda _: state["value"]
    element.clear.side_effect = lambda: state.update(value="")

    def type_character(char):
        """模拟系统首次丢键以及持续拒绝输入两种情况。"""
        if not recovers or not state["dropped"]:
            state["dropped"] = True
            return
        state["value"] += char

    element.send_keys.side_effect = type_character

    def wait_for_ack(condition, **kwargs):
        """同步模拟写入确认，丢键时返回超时以触发受限补写。"""
        result = condition(None)
        if not result:
            raise TimeoutException()
        return result

    page.wait_until = Mock(side_effect=wait_for_ack)
    page.find_visible = Mock(return_value=element)
    account = AgentAccount("其他邮箱", "synthetic@example.test", "synthetic", account_type="auto")
    if recovers:
        page.fill_client_code(account)
    else:
        with pytest.raises(AssertionError, match="输入不完整"):
            page.fill_client_code(account)
    assert element.send_keys.call_count == (10 if recovers else 4)
    assert state["value"] == (account.password if recovers else "")
    assert all(
        call.args[0] == "mobile: activeAppInfo"
        for call in page.driver.execute_script.call_args_list
    )


@pytest.mark.parametrize("write_completed", (False, True))
def test_mail_stale_field_confirms_unknown_write_before_repeating(write_completed):
    """验证字段失效时先确认写入结果，既恢复丢键也不重复已写入字符。"""

    page = OtherMailAuthorizationPage(Mock())
    page.verify_origin = Mock()
    page.dismiss_password_suggestion = Mock()
    page.driver.capabilities = {"bundleId": "com.example.test"}
    page.driver.execute_script.return_value = {"bundleId": "com.example.test"}
    field = Mock()
    state = {"value": "", "stale": True}
    field.get_attribute.side_effect = lambda _: state["value"]
    field.clear.side_effect = lambda: state.update(value="")

    def send_character(char):
        """仅在第一次输入模拟响应不确定，其余输入正常写入。"""
        if state["stale"]:
            state["stale"] = False
            if write_completed:
                state["value"] += char
            raise StaleElementReferenceException()
        state["value"] += char

    def acknowledged(condition, **kwargs):
        """没有读到完整前缀时模拟显式等待超时。"""
        result = condition(None)
        if not result:
            raise TimeoutException()
        return result

    field.send_keys.side_effect = send_character
    page.find_visible = Mock(return_value=field)
    page.wait_until = Mock(side_effect=acknowledged)
    account = AgentAccount("其他邮箱", "synthetic@example.test", "sample", account_type="auto")
    page.fill_client_code(account)
    assert state["value"] == account.password
    assert field.send_keys.call_count == len(account.password) + (not write_completed)


@pytest.mark.parametrize("suggestion", (False, True))
def test_mail_password_suggestion_is_closed_only_with_its_known_title(suggestion):
    """验证只关闭已识别的强密码弹层，不盲点未知关闭按钮。"""
    page = OtherMailAuthorizationPage(Mock())
    page.is_displayed = Mock(return_value=suggestion)
    page.find_visible = Mock()
    page.wait_until_gone = Mock()
    page.dismiss_password_suggestion()
    if suggestion:
        page.find_visible.assert_called_once_with(L.STRONG_PASSWORD_CLOSE)
        page.wait_until_gone.assert_called_once_with(L.STRONG_PASSWORD_TITLE, timeout=10)
    else:
        page.find_visible.assert_not_called()


@pytest.mark.parametrize("stage", ("human_verification", "verification_unavailable"))
def test_notion_sso_preserves_google_verification_blocks(monkeypatch, stage):
    """验证 Google 验证阻塞不会被 Notion 工作流误报为回调或批准工作区。"""
    browser = Mock(spec=AuthorizationBrowserPage)
    browser.native_surface.return_value = nullcontext()
    browser.is_open.return_value = True
    browser.current_host.side_effect = ["app.notion.com", "accounts.google.com"]
    monkeypatch.setattr(notion, "AuthorizationBrowserPage", Mock(return_value=browser))
    google = Mock()
    google.sign_in.return_value = stage
    monkeypatch.setattr(notion, "GoogleAuthorizationPage", Mock(return_value=google))
    page = NotionAuthorizationPage(Mock())
    page.is_displayed = Mock(side_effect=lambda locator, **_: locator == notion.L.GOOGLE)
    page.is_present = Mock(side_effect=lambda locator, **_: locator == notion.Google.EMAIL_FIELD)
    page.find_hittable = Mock()
    page.wait_until = Mock(side_effect=lambda predicate, timeout: predicate(None))
    assert (
        page.login_once(
            AgentAccount("Notion", "synthetic@example.test", "synthetic", account_type="google")
        )
        == stage
    )
    google.sign_in.assert_called_once_with(
        "synthetic@example.test", "synthetic", return_domains=page.DOMAINS
    )
    browser.assert_foreground.assert_called_once_with(springboard_timeout=10)
    page.find_hittable.return_value.click.assert_called_once()


def test_notion_cached_return_does_not_reenter_google_credentials(monkeypatch):
    """缓存会话直接到工作区时不强等Google域名或再次输入密码，权限仍需明确验收。"""
    browser = Mock()
    browser.native_surface.return_value = nullcontext()
    browser.is_open.return_value = True
    browser.current_host.return_value = "app.notion.com"
    monkeypatch.setattr(notion, "AuthorizationBrowserPage", Mock(return_value=browser))
    google = Mock()
    monkeypatch.setattr(notion, "GoogleAuthorizationPage", google)
    page = NotionAuthorizationPage(Mock())
    page.is_displayed = Mock(return_value=True)
    page.find_hittable = Mock()
    page.wait_until = Mock(side_effect=lambda predicate, timeout: predicate(None))
    account = AgentAccount("Notion", "synthetic@example.test", "secret", account_type="google")
    assert page.login_once(account) == "workspace_selection_required"
    page.find_hittable.assert_not_called()
    google.assert_not_called()


@pytest.mark.parametrize("client_present", (False, True))
def test_notion_unknown_page_cannot_be_a_callback_or_a_confirmed_workspace(
    monkeypatch, client_present
):
    """验证未知 Notion 页面不会伪装成工作区权限页，也不会提交任何授权。"""

    browser = Mock()
    browser.native_surface.return_value = nullcontext()
    browser.is_open.return_value = True
    browser.current_host.return_value = "app.notion.com"
    monkeypatch.setattr(notion, "AuthorizationBrowserPage", Mock(return_value=browser))
    google = Mock()
    monkeypatch.setattr(notion, "GoogleAuthorizationPage", google)
    page = NotionAuthorizationPage(Mock())
    page.is_displayed = Mock(
        side_effect=lambda locator, **_: client_present and locator == notion.L.CLIENT_TITLE
    )
    page.wait_until = Mock(
        side_effect=lambda predicate, timeout: NotionAuthorizationPage.wait_until(
            page, predicate, timeout=0
        )
    )
    result = page.login_once(
        AgentAccount("Notion", "synthetic@example.test", "synthetic", account_type="google")
    )
    assert result == (
        "workspace_selection_required" if client_present else "unhandled_provider_stage"
    )
    google.assert_not_called()


@pytest.mark.parametrize("page_scope", ("", "all"))
def test_notion_opens_page_picker_only_for_configured_scope(monkeypatch, page_scope):
    """已核验客户端时，只有明确配置页面范围才打开页面选择器。"""
    browser = Mock()
    browser.native_surface.return_value = nullcontext()
    browser.is_open.return_value = True
    browser.current_host.return_value = "app.notion.com"
    monkeypatch.setattr(notion, "AuthorizationBrowserPage", Mock(return_value=browser))
    page = NotionAuthorizationPage(Mock())
    page.is_displayed = Mock(
        side_effect=lambda locator, **_: locator in {notion.L.CLIENT_TITLE, notion.L.SELECT_PAGES}
    )
    page._open_page_picker = Mock()
    account = AgentAccount(
        "Notion",
        "synthetic@example.test",
        "synthetic",
        account_type="google",
        page_scope=page_scope,
    )

    assert page.login_once(account) == "workspace_selection_required"
    if page_scope:
        page._open_page_picker.assert_called_once_with(browser)
    else:
        page._open_page_picker.assert_not_called()


@pytest.mark.parametrize(
    ("workspace", "workspace_visible", "approved"),
    (("", True, False), ("💼 Test Workspace", False, False), ("💼 Test Workspace", True, True)),
)
def test_notion_submits_only_the_matching_approved_workspace(
    monkeypatch, workspace, workspace_visible, approved
):
    """只在官方页面命中配置的专用工作区时提交现有选择。"""
    browser = Mock(spec=AuthorizationBrowserPage)
    browser.native_surface.return_value = nullcontext()
    monkeypatch.setattr(notion, "AuthorizationBrowserPage", Mock(return_value=browser))
    page = NotionAuthorizationPage(Mock())
    page.is_displayed = Mock(
        side_effect=lambda locator, **_: locator == notion.L.PICKER_TITLE or workspace_visible
    )
    page.find_visible = Mock()
    page.find_hittable = Mock()
    account = AgentAccount(
        "Notion", "synthetic@example.test", "secret", workspace=workspace, page_scope="all"
    )

    assert page.approve_workspace_selection(account) is approved
    if approved:
        browser.wait_until_provider_host.assert_called_once_with(page.DOMAINS, timeout=4)
        page.find_visible.assert_called_with(notion.L.workspace(workspace), timeout=4)
        page.find_hittable.return_value.click.assert_called_once()
    else:
        page.find_hittable.assert_not_called()


def test_notion_waits_for_login_content_and_reports_google_redirect_without_form(monkeypatch):
    """真机的 Notion 正文延迟和 Google 回跳都不能触发错误的凭据提交。"""
    browser = Mock(spec=AuthorizationBrowserPage)
    browser.native_surface.return_value = nullcontext()
    browser.is_open.return_value = True
    browser.current_host.side_effect = [
        "app.notion.com",
        "app.notion.com",
        "accounts.google.com",
        "app.notion.com",
        "app.notion.com",
    ]
    monkeypatch.setattr(notion, "AuthorizationBrowserPage", Mock(return_value=browser))
    google = Mock()
    monkeypatch.setattr(notion, "GoogleAuthorizationPage", google)
    page = NotionAuthorizationPage(Mock())
    page.is_displayed = Mock(side_effect=[False, False, False, True, False, True])
    page.is_present = Mock(return_value=False)
    page.find_hittable = Mock()

    def poll_twice(predicate, timeout):
        """验证第一帧为空时继续等待，再按下一帧的实际控件决定。"""
        assert timeout == 60
        assert predicate(None) is None
        return NotionAuthorizationPage.wait_until(page, predicate, timeout=0)

    page.wait_until = Mock(side_effect=poll_twice)
    account = AgentAccount("Notion", "synthetic@example.test", "secret", account_type="google")
    assert page.login_once(account) == "google_sign_in_not_reached"
    page.find_hittable.return_value.click.assert_called_once()
    google.assert_not_called()


@pytest.mark.parametrize("keyboard_reappears", (False, True))
def test_mail_submission_requires_a_stable_unobstructed_button(monkeypatch, keyboard_reappears):
    """验证网页滚动后只提交稳定按钮，键盘重新遮挡时不发出触控。"""

    from mobile_ui.pages.loona import other_mail_authorization_page as module

    actions = Mock()
    build = Mock(return_value=actions)
    monkeypatch.setattr(module, "ActionBuilder", build)
    page = OtherMailAuthorizationPage(Mock())
    page.keyboard_visible = Mock(side_effect=[False, keyboard_reappears])
    page.get_window_size = Mock(return_value=(402, 874))
    page.find_hittable = Mock()
    page.visible_tap_point = Mock(return_value=(201, 570))
    page.wait_until = Mock(side_effect=lambda predicate, **_: predicate(None) or predicate(None))
    page.verify_origin = Mock()
    if keyboard_reappears:
        with pytest.raises(AssertionError, match="键盘遮挡"):
            page.submit_form()
        build.assert_not_called()
    else:
        page.submit_form()
        actions.perform.assert_called_once()
    assert page.visible_tap_point.call_count == 2
