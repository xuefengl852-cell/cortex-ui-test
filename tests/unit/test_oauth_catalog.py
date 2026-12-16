from __future__ import annotations

import pytest
import yaml

from mobile_ui.data.agent_accounts import load_agent_accounts
from mobile_ui.data.oauth_catalog import (
    APPLICATION_SERVICE_NAMES,
    OAUTH_SERVICES,
    authorization_host,
    provider_host_allowed,
)


def test_catalog_has_thirteen_oauth_services_and_one_mailbox() -> None:
    """验证正式十四项服务中十三项使用 OAuth，其他邮箱不冒充 OAuth。"""

    assert len(OAUTH_SERVICES) == 13
    assert len(set(APPLICATION_SERVICE_NAMES)) == 14
    assert "其他邮箱" not in {service.name for service in OAUTH_SERVICES}
    assert "Google Docs" not in APPLICATION_SERVICE_NAMES


@pytest.mark.parametrize(
    ("host", "allowed"),
    (
        ("accounts.google.com", True),
        ("google.com", True),
        ("ACCOUNTS.GOOGLE.COM.", True),
        ("evilgoogle.com", False),
        ("google.com.attacker.test", False),
        ("google.com@attacker.test", False),
        ("google.com/attacker.test", False),
        ("https://google.com", False),
        ("", False),
    ),
)
def test_provider_domain_has_an_exact_boundary(host, allowed) -> None:
    """验证授权提供商使用完整域名边界，而不是危险的子串匹配。"""

    assert provider_host_allowed(host, ("google.com",)) is allowed


@pytest.mark.parametrize(
    ("value", "host"),
    (
        ("\u200eaccounts.google.com", "accounts.google.com"),
        ("https://accounts.google.com/path?code=hidden&state=hidden", "accounts.google.com"),
        ("http://accounts.google.com", ""),
        ("https://user:password@accounts.google.com", ""),
        ("https://[", ""),
        ("", ""),
    ),
)
def test_address_parser_exposes_only_a_safe_https_host(value, host) -> None:
    """验证地址栏解析不返回令牌、不接受明文 HTTP 或带用户信息的地址。"""

    assert authorization_host(value) == host


@pytest.mark.parametrize("service", APPLICATION_SERVICE_NAMES)
def test_every_current_service_can_load_private_credentials(tmp_path, service) -> None:
    """验证新增五项服务也能读取本地账号，且密码不进入对象表示。"""

    source = tmp_path / "app_management.local.yaml"
    source.write_text(
        yaml.safe_dump(
            {"services": {service: {"username": "test@example.test", "password": "test-secret"}}}
        ),
        encoding="utf-8",
    )
    accounts = load_agent_accounts(source)
    assert service in accounts
    assert accounts[service].username == "test@example.test"
    assert "test-secret" not in repr(accounts)


def test_authorization_cancel_really_waits_until_browser_closes(monkeypatch) -> None:
    """验证取消不是只发出一次点击，而是等待授权浏览器真正消失。"""

    from unittest.mock import Mock

    from mobile_ui.pages.loona import authorization_browser_page as module
    from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage

    driver = Mock()
    driver.capabilities = {"bundleId": "test.loona"}
    page = AuthorizationBrowserPage(driver)
    element = Mock()
    element.rect = {"x": 16, "y": 88, "width": 44, "height": 44}
    address = Mock()
    address.rect = {"x": 26, "y": 88, "width": 350, "height": 44}
    page.find_visible = Mock(side_effect=[element, address])
    page.tap_coordinates = Mock()
    page.wait_until = Mock()
    page.is_open = Mock(return_value=False)
    page.active_bundle_id = Mock(return_value="test.loona")
    clock = iter((0, 2))
    monkeypatch.setattr(module, "monotonic", lambda: next(clock))
    page.close()
    condition = page.wait_until.call_args.args[0]
    assert not condition(None)
    assert condition(None)
    page.tap_coordinates.assert_called_once_with(21, 110)


def test_cancel_coordinates_are_outside_the_overlapping_address_bar() -> None:
    """验证使用真机采集的重叠边界时，取消坐标不会落入地址栏。"""

    from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage

    close = {"x": 16, "y": 88, "width": 44, "height": 44}
    address = {"x": 26, "y": 88, "width": 350, "height": 44}
    assert AuthorizationBrowserPage.close_point(close, address) == (21, 110)


def test_completely_occluded_cancel_button_never_guesses_a_point() -> None:
    """验证地址栏完全覆盖取消控件时失败，不点击地址栏或网页中的其他元素。"""

    from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage

    close = {"x": 16, "y": 88, "width": 44, "height": 44}
    with pytest.raises(AssertionError, match="停止盲点"):
        AuthorizationBrowserPage.close_point(close, close)


def test_cancel_does_not_succeed_in_another_foreground_application() -> None:
    """验证浏览器暂时消失但前台不是Loona时不认为取消完成，也不强制拉起伪造成功。"""

    from unittest.mock import Mock

    from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage

    driver = Mock()
    driver.capabilities = {"bundleId": "test.loona"}
    page = AuthorizationBrowserPage(driver)
    page.find_visible = Mock(return_value=Mock(rect={"x": 0, "y": 0, "width": 100, "height": 40}))
    page.close_point = Mock(return_value=(10, 20))
    page.tap_coordinates = Mock()
    page.wait_until = Mock()
    page.is_open = Mock(return_value=False)
    page.active_bundle_id = Mock(return_value="another.app")
    with pytest.raises(RuntimeError, match="不在前台"):
        page.close()
    page.tap_coordinates.assert_not_called()
    page.wait_until.assert_not_called()
    driver.activate_app.assert_not_called()


def test_cancel_stability_timer_resets_if_foreground_changes(monkeypatch) -> None:
    """验证允许的系统授权窗口过渡会重新计时，不能用瞬时返回通过取消断言。"""

    from unittest.mock import Mock

    from mobile_ui.pages.loona import authorization_browser_page as module

    driver = Mock()
    driver.capabilities = {"bundleId": "test.loona"}
    page = module.AuthorizationBrowserPage(driver)
    page.find_visible = Mock(return_value=Mock(rect={"x": 0, "y": 0, "width": 100, "height": 40}))
    page.close_point = Mock(return_value=(10, 20))
    page.tap_coordinates = Mock()
    page.wait_until = Mock()
    page.is_open = Mock(return_value=False)
    page.active_bundle_id = Mock(return_value="test.loona")
    clock = iter((0, 3, 5))
    monkeypatch.setattr(module, "monotonic", lambda: next(clock))
    page.close()
    condition = page.wait_until.call_args.args[0]
    results = []
    for active in ("test.loona", "com.apple.SafariViewService", "test.loona", "test.loona"):
        page.active_bundle_id.return_value = active
        results.append(condition(None))
    assert results == [False, False, False, True]


@pytest.mark.parametrize(
    "host,allowed",
    (
        ("login.microsoft.com", True),
        ("login.microsoftonline.com", True),
        ("login.live.com", True),
        ("login.microsoft.com.attacker.invalid", False),
        ("other.microsoft.com", False),
        ("fake-login.microsoft.com.attacker.invalid", False),
    ),
)
def test_microsoft_redirect_origin_is_precise(host, allowed):
    """允许官方新增登录端点，同时拒绝相似域名和无关微软站点。"""
    from mobile_ui.data.oauth_catalog import MICROSOFT_AUTH_DOMAINS

    assert provider_host_allowed(host, MICROSOFT_AUTH_DOMAINS) is allowed
