from unittest.mock import Mock

import pytest

from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.pages.loona.google_authorization_page import GoogleAuthorizationPage


@pytest.mark.parametrize("service", ("Gmail", "Google Calendar", "Google Drive", "Google Contacts"))
@pytest.mark.parametrize(
    "provider_result,expected",
    (
        ("returned", "callback"),
        ("human_verification", "human_verification"),
        ("verification_unavailable", "verification_unavailable"),
    ),
)
def test_google_service_preserves_actual_authentication_result(service, provider_result, expected):
    """验证四项服务复用受保护的身份输入流程，并保留尚未完成的验证结果。"""

    page = GoogleAuthorizationPage(Mock())
    page.sign_in = Mock(return_value=provider_result)
    account = AgentAccount(service, "synthetic@example.test", "synthetic-only")
    assert page.login_once(account) == expected
    page.sign_in.assert_called_once_with(
        account.username, account.password, allow_loona_consent=True, consent_service=service
    )


def test_google_app_authorization_rejects_other_service_before_sign_in():
    """验证其他提供商的凭据不会由 Google 应用授权入口提交。"""

    page = GoogleAuthorizationPage(Mock())
    page.sign_in = Mock()
    with pytest.raises(ValueError, match="不支持"):
        page.login_once(AgentAccount("Notion", "synthetic@example.test", "synthetic-only"))
    page.sign_in.assert_not_called()


def test_google_service_diagnostics_redact_identity_secrets_and_urls(monkeypatch):
    """验证新增权限诊断只保留公开状态，不能把账号、密码或完整链接写进报告。"""
    import json
    from xml.etree import ElementTree as ET

    from mobile_ui.pages.loona import google_authorization_page as module

    account = AgentAccount("Gmail", "synthetic@example.test", "synthetic-secret")
    root = ET.Element("root")
    ET.SubElement(
        root,
        "XCUIElementTypeStaticText",
        visible="true",
        name=f"Loona Deskmate {account.username} {account.password} https://example.test/private?token=private-token",
    )
    ET.SubElement(
        root, "XCUIElementTypeSwitch", visible="true", name=f"permission for {account.username}"
    )
    driver = Mock()
    driver.page_source = ET.tostring(root, encoding="unicode")
    page = GoogleAuthorizationPage(driver)
    page._verify_google_browser = Mock()
    attach = Mock()
    monkeypatch.setattr(module.allure, "attach", attach)
    page.attach_service_diagnostics(account)
    payload = attach.call_args.args[0]
    assert account.username not in payload
    assert account.password not in payload
    assert "private-token" not in payload
    assert json.loads(payload)["permission_controls"] == ["permission for [private]"]


def test_google_unreviewed_permission_choices_cannot_be_silently_approved():
    """验证未核验的细粒度权限不会沿用普通登录的继续按钮直接批准。"""
    from xml.etree import ElementTree as ET

    root = ET.Element("root")
    ET.SubElement(root, "XCUIElementTypeStaticText", visible="true", name="synthetic@example.test")
    ET.SubElement(root, "XCUIElementTypeSwitch", visible="true", name="synthetic scope")
    driver = Mock()
    driver.page_source = ET.tostring(root, encoding="unicode")
    page = GoogleAuthorizationPage(driver)
    page._verify_google_browser = Mock()
    page.find_visible = Mock()
    page.attach_service_diagnostics = Mock()
    page._tap_stable_button = Mock()
    with pytest.raises(AssertionError, match="权限选项"):
        page._confirm_loona_consent("synthetic@example.test")
    page._tap_stable_button.assert_not_called()


@pytest.mark.parametrize("initial", ("0", "1"))
@pytest.mark.parametrize("unexpected", (False, True))
def test_gmail_grants_only_the_complete_reviewed_permission_set(initial, unexpected):
    """验证已走查权限保持幂等，出现任何新增权限时一次点击也不发生。"""
    from xml.etree import ElementTree as ET

    names = sorted(GoogleAuthorizationPage.SERVICE_PERMISSIONS["Gmail"])
    if unexpected:
        names.append("unreviewed-scope")
    root = ET.Element("root")
    for name in ["全选", *names]:
        ET.SubElement(root, "XCUIElementTypeSwitch", visible="true", name=name, value=initial)
    driver = Mock()
    driver.page_source = ET.tostring(root, encoding="unicode")
    page = GoogleAuthorizationPage(driver)
    page._verify_google_browser = Mock()
    page._assert_test_account = Mock()
    page.attach_service_diagnostics = Mock()
    page.scroll_until_visible = Mock()
    controls = {}
    states = {name: initial for name in names}
    for name in names:
        control = Mock()
        control.get_attribute.side_effect = lambda _, name=name: states[name]
        control.click.side_effect = lambda name=name: states.update({name: "1"})
        controls[name] = control
    page.find_visible = Mock(side_effect=lambda locator: controls[locator[1]])
    page.wait_until = Mock(side_effect=lambda predicate, **_: predicate(None))
    if unexpected:
        with pytest.raises(AssertionError, match="权限选项"):
            page._select_service_permissions("synthetic@example.test", "Gmail")
        page.find_visible.assert_not_called()
    else:
        page._select_service_permissions("synthetic@example.test", "Gmail")
        assert all(state == "1" for state in states.values())
        assert sum(c.click.call_count for c in controls.values()) == (2 if initial == "0" else 0)


@pytest.mark.parametrize("page_changes", (False, True))
def test_google_two_consent_pages_require_actual_navigation(monkeypatch, page_changes):
    """验证登录确认和权限页分别处理，旧页未转场时不能重复点击继续。"""
    from contextlib import nullcontext

    from selenium.common.exceptions import TimeoutException

    from mobile_ui.pages.loona import google_authorization_page as module

    state = {"phase": 0, "clicks": 0}
    browser = Mock()
    browser.is_open.side_effect = lambda: state["phase"] < 2
    browser.current_host.return_value = "accounts.google.com"
    monkeypatch.setattr(module, "AuthorizationBrowserPage", Mock(return_value=browser))
    page = GoogleAuthorizationPage(Mock())
    page.native_surface = nullcontext
    page.requires_human_verification = Mock(return_value=False)
    page.is_present = Mock(
        side_effect=lambda locator, **_: (
            locator == module.GoogleAuthorizationLocators.LOONA_CONSENT_TITLE
        )
    )
    page._consent_signature = Mock(side_effect=lambda: (str(state["phase"]), ()))

    def submit(*args, **kwargs):
        """模拟正常转场和仍停在旧页两种提交结果。"""
        state["clicks"] += 1
        if page_changes:
            state["phase"] += 1

    def wait_for_change(predicate, **kwargs):
        """忽略尚未发生的页面变化，只返回实际阶段。"""
        result = predicate(None)
        if result:
            return result
        raise TimeoutException()

    page._confirm_loona_consent = Mock(side_effect=submit)
    page.wait_until = Mock(side_effect=wait_for_change)
    if page_changes:
        assert (
            page.sign_in(
                "synthetic@example.test",
                "synthetic",
                allow_loona_consent=True,
                consent_service="Gmail",
            )
            == "returned"
        )
        assert state["clicks"] == 2
    else:
        with pytest.raises(TimeoutException):
            page.sign_in(
                "synthetic@example.test",
                "synthetic",
                allow_loona_consent=True,
                consent_service="Gmail",
            )
        assert state["clicks"] == 1
