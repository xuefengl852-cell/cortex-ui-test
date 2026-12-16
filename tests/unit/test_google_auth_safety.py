from __future__ import annotations

from contextlib import nullcontext
from unittest.mock import Mock

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.pages.loona import google_authorization_page as module
from mobile_ui.pages.loona.google_authorization_page import GoogleAuthorizationPage


def test_google_browser_restores_app_wait_settings_even_after_a_failure() -> None:
    """验证 Google 网页异常退出时恢复原 App 的空闲等待与元素查询设置。"""

    driver = Mock()
    original = {
        "defaultActiveApplication": "auto",
        "boundElementsByIndex": False,
        "waitForIdleTimeout": 0,
    }
    driver.get_settings.return_value = original.copy()
    page = GoogleAuthorizationPage(driver)
    page._verify_google_browser = Mock()
    with pytest.raises(RuntimeError, match="synthetic-failure"), page.native_surface():
        assert driver.update_settings.call_args.args[0]["waitForIdleTimeout"] == 1
        raise RuntimeError("synthetic-failure")
    driver.update_settings.assert_called_with(original)


@pytest.mark.parametrize("action", ("email", "password"))
def test_google_credentials_never_enter_a_missing_browser(monkeypatch, action) -> None:
    """验证系统验证页或普通App页面不会被当成Google网站输入账号密码。"""

    browser = Mock()
    browser.is_open.return_value = False
    monkeypatch.setattr(module, "AuthorizationBrowserPage", Mock(return_value=browser))
    driver = Mock()
    page = GoogleAuthorizationPage(driver)
    with pytest.raises(AssertionError, match="停止输入"):
        if action == "email":
            page.select_or_enter_email("synthetic@example.test")
        else:
            page.enter_password_if_requested("synthetic-password")
    driver.find_element.assert_not_called()


@pytest.mark.parametrize("action", ("email", "password"))
def test_google_credentials_stop_when_provider_origin_is_rejected(monkeypatch, action) -> None:
    """验证网站来源不符会在查找输入框之前失败，不发生凭据泄露。"""

    browser = Mock()
    browser.assert_foreground = Mock()
    browser.is_open.return_value = True
    browser.wait_until_provider_host.side_effect = AssertionError("wrong origin")
    monkeypatch.setattr(module, "AuthorizationBrowserPage", Mock(return_value=browser))
    driver = Mock()
    page = GoogleAuthorizationPage(driver)
    with pytest.raises(AssertionError, match="wrong origin"):
        if action == "email":
            page.select_or_enter_email("synthetic@example.test")
        else:
            page.enter_password_if_requested("synthetic-password")
    driver.find_element.assert_not_called()
    browser.wait_until_provider_host.assert_called_once_with(("google.com",), timeout=10)


def test_saved_google_account_is_not_logged_as_a_public_locator() -> None:
    """验证含邮箱的账号定位器不进入会记录参数的公共点击步骤。"""

    page = GoogleAuthorizationPage(Mock())
    page._verify_google_browser = Mock()
    page.is_present = Mock(return_value=True)
    page.scroll_until_visible = Mock()
    page.wait_until_not = Mock()
    element = Mock()
    page.find_visible = Mock(return_value=element)
    page.tap = Mock()
    page.select_or_enter_email("synthetic@example.test")
    page._verify_google_browser.assert_called_once()
    element.click.assert_called_once()
    page.tap.assert_not_called()


def test_google_email_is_focused_and_never_uses_device_saved_credentials() -> None:
    """验证邮箱明确聚焦后再清空输入，且不触发手机密码自动填充建议。"""

    page = GoogleAuthorizationPage(Mock())
    page._verify_google_browser = Mock()
    page.is_present = Mock(return_value=False)
    page.wait_until = Mock()
    page.wait_until_not = Mock()
    page._tap_next = Mock()
    events = []
    element = Mock()
    element.click.side_effect = lambda: events.append("focus")
    element.clear.side_effect = lambda: events.append("clear")
    element.send_keys.side_effect = lambda _: events.append("type")
    page.find_visible = Mock(return_value=element)
    page.tap = Mock()
    page.select_or_enter_email("synthetic@example.test")
    assert events == ["focus", "clear", "type"]
    page._tap_next.assert_called_once()
    page.tap.assert_not_called()


@pytest.fixture()
def google_submit_page(monkeypatch) -> tuple[GoogleAuthorizationPage, Mock]:
    """配置可观测的提交手势和连续两次的位置采样。"""

    page = GoogleAuthorizationPage(Mock())
    page.get_window_size = Mock(return_value=(402, 874))
    page.find_hittable = Mock()
    page.visible_tap_point = Mock(return_value=(333, 468))
    page.wait_until = Mock(side_effect=lambda predicate, **_: predicate(None) or predicate(None))
    page._verify_google_browser = Mock()
    actions = Mock()
    monkeypatch.setattr(module, "ActionBuilder", Mock(return_value=actions))
    return page, actions


def test_google_next_hides_the_actual_keyboard_before_submitting(google_submit_page) -> None:
    """验证先点击系统键盘完成并等待消失，再点击网页下一步。"""

    page, actions = google_submit_page
    page._keyboard_visible = Mock(side_effect=[True, False, False, False])
    page.is_displayed = Mock(return_value=True)
    events = []
    page.tap_visible_area = Mock(side_effect=lambda locator: events.append(locator))
    page.wait_until_not = Mock(side_effect=lambda *_, **__: events.append("keyboard-gone"))
    page.driver.swipe.side_effect = lambda *_: events.append("scroll")
    actions.perform.side_effect = lambda: events.append("next-click")
    page._tap_next()
    assert events == [
        module.GoogleAuthorizationLocators.KEYBOARD_DONE,
        "keyboard-gone",
        "scroll",
        "next-click",
    ]


def test_google_next_stops_if_the_keyboard_cannot_be_dismissed() -> None:
    """验证键盘无法收起时不盲点下一步，也不误操作自动填充建议。"""

    page = GoogleAuthorizationPage(Mock())
    page._keyboard_visible = Mock(return_value=True)
    page.is_displayed = Mock(return_value=False)
    page.hide_keyboard = Mock(return_value=False)
    page.tap_visible_area = Mock()
    page.wait_until_not = Mock(side_effect=TimeoutException)
    with pytest.raises(AssertionError, match="键盘未收起"):
        page._tap_next()
    page.tap_visible_area.assert_not_called()


def test_google_next_blurs_the_form_when_keyboard_stays_visible(google_submit_page) -> None:
    """点击完成未收起键盘时，先点已核验的标题使输入框失焦。"""

    page, actions = google_submit_page
    page._keyboard_visible = Mock(side_effect=[True, True, False, False, False])
    page.is_displayed = Mock(return_value=True)
    page.tap_visible_area = Mock()
    page.wait_until_not = Mock(side_effect=lambda predicate, **_: not predicate(None))

    page._tap_next()

    assert [call.args[0] for call in page.tap_visible_area.call_args_list] == [
        module.GoogleAuthorizationLocators.KEYBOARD_DONE,
        module.GoogleAuthorizationLocators.SIGN_IN_HEADING,
    ]
    actions.perform.assert_called_once_with()


def test_google_next_reloads_coordinates_after_the_viewport_moves(google_submit_page) -> None:
    """验证视口滚动后重新采样，稳定后才使用新坐标。"""

    page, actions = google_submit_page
    page._keyboard_visible = Mock(return_value=False)
    page.tap_visible_area = Mock()
    page.visible_tap_point.side_effect = [(333, 585), (333, 468), (333, 468)]
    page.wait_until.side_effect = lambda predicate, **_: (
        predicate(None) or predicate(None) or predicate(None)
    )
    page._tap_next()
    page.tap_visible_area.assert_not_called()
    page.driver.swipe.assert_called_once_with(185, 542, 185, 288, 580)
    assert page.find_hittable.call_count == 3
    actions.pointer_action.move_to_location.assert_called_once_with(333, 468)
    actions.perform.assert_called_once_with()


def test_google_next_stops_if_keyboard_reappears_after_scroll(google_submit_page) -> None:
    """验证滚动后键盘重新出现时不再发起触控。"""

    page, actions = google_submit_page
    page._keyboard_visible = Mock(side_effect=[False, True])
    with pytest.raises(AssertionError, match="键盘重新出现"):
        page._tap_next()
    actions.perform.assert_not_called()


@pytest.mark.parametrize(
    "visible",
    (
        None,
        module.GoogleAuthorizationLocators.CAPTCHA,
        module.GoogleAuthorizationLocators.HUMAN_VERIFICATION,
    ),
)
def test_google_detects_human_verification_without_a_captcha_iframe(visible) -> None:
    """验证iframe未进入WDA树时仍按已捕获的本人验证标题要求人工操作。"""

    page = GoogleAuthorizationPage(Mock())
    page.is_present = Mock(side_effect=lambda locator: locator == visible)
    assert page.requires_human_verification() is (visible is not None)


@pytest.mark.parametrize("correct_identity", (False, True))
def test_google_identity_rejection_stops_before_any_credential_submission(
    monkeypatch, correct_identity
):
    """验证 Google 拒绝确认所有权时核验当前身份并停止，不重复提交账号密码。"""

    browser = Mock()
    browser.is_open.return_value = True
    browser.current_host.return_value = "accounts.google.com"
    monkeypatch.setattr(module, "AuthorizationBrowserPage", Mock(return_value=browser))
    driver = Mock()
    email = "synthetic@example.test" if correct_identity else "other@example.test"
    driver.page_source = f'<root><node visible="true" name="{email}"/></root>'
    page = GoogleAuthorizationPage(driver)
    page.native_surface = nullcontext
    page.wait_until = Mock(side_effect=lambda condition, **_: condition(None))
    page.is_present = Mock(
        side_effect=lambda locator, **_: (
            locator == module.GoogleAuthorizationLocators.IDENTITY_REJECTED
        )
    )
    page.select_or_enter_email = Mock()
    page.enter_password_if_requested = Mock()
    if correct_identity:
        assert (
            page.sign_in("synthetic@example.test", "synthetic") == "identity_verification_rejected"
        )
    else:
        with pytest.raises(AssertionError, match="未显示预期测试账号"):
            page.sign_in("synthetic@example.test", "synthetic")
    page.select_or_enter_email.assert_not_called()
    page.enter_password_if_requested.assert_not_called()


@pytest.mark.parametrize("official_origin", (True, False))
def test_google_verification_error_stops_when_challenge_heading_is_obscured(
    monkeypatch, official_origin
) -> None:
    """官方验证错误遮住标题时及时结束；陌生网站不能借同名提示被认作Google阶段。"""
    browser = Mock()
    browser.is_open.return_value = True
    browser.current_host.return_value = (
        "accounts.google.com" if official_origin else "unrelated.invalid"
    )
    monkeypatch.setattr(module, "AuthorizationBrowserPage", Mock(return_value=browser))
    page = GoogleAuthorizationPage(Mock())
    page.native_surface = nullcontext
    page.requires_human_verification = Mock(return_value=False)
    page.is_present = Mock(
        side_effect=lambda locator, **_: (
            locator == module.GoogleAuthorizationLocators.VERIFICATION_ERROR
        )
    )
    page.select_or_enter_email = Mock()
    page.enter_password_if_requested = Mock()
    page._touch_google_point = Mock()

    def waiting(condition, **_):
        """没有已核验阶段时模拟超时，防止未知网页变成已识别的错误页。"""
        result = condition(None)
        if result:
            return result
        raise TimeoutException()

    page.wait_until = Mock(side_effect=waiting)
    if official_origin:
        assert page.sign_in("test@example.test", "synthetic") == "verification_unavailable"
    else:
        with pytest.raises(TimeoutException):
            page.sign_in("test@example.test", "synthetic")
        page.is_present.assert_not_called()
    page.select_or_enter_email.assert_not_called()
    page.enter_password_if_requested.assert_not_called()
    page._touch_google_point.assert_not_called()


def test_google_does_not_type_a_password_during_human_verification() -> None:
    """验证遇到安全挑战时不输入密码，也不点击验证控件。"""

    page = GoogleAuthorizationPage(Mock())
    page._verify_google_browser = Mock()
    page.wait_until_loaded = Mock()
    page.requires_human_verification = Mock(return_value=True)
    page.find_visible = Mock()
    page._tap_next = Mock()
    assert page.enter_password_if_requested("synthetic-password") is False
    page.find_visible.assert_not_called()
    page._tap_next.assert_not_called()


@pytest.mark.parametrize("recovery", ("immediate", "retry", "truncated"))
def test_google_password_is_submitted_only_after_complete_input(recovery):
    """验证密码完整才提交，截断时仅重填一次且不向 Google 发送错误密码。"""

    page = GoogleAuthorizationPage(Mock())
    page._verify_google_browser = Mock()
    page.wait_until_loaded = Mock()
    page.requires_human_verification = Mock(return_value=False)
    page.is_present = Mock(return_value=True)
    field = Mock()
    field.id = "synthetic-field"
    values = {"immediate": ["•••••••••"], "retry": ["•", "•••••••••"], "truncated": ["•", "•"]}
    field.get_attribute.side_effect = values[recovery]
    page.find_visible = Mock(return_value=field)
    page._tap_next = Mock()

    def wait_for_mask(condition, timeout):
        """模拟遮罩已更新，或输入未完整保留直至轮询结束。"""
        assert timeout == 3
        if not condition(None):
            raise TimeoutException()

    page.wait_until = Mock(side_effect=wait_for_mask)
    if recovery == "truncated":
        with pytest.raises(AssertionError, match="输入不完整"):
            page.enter_password_if_requested("synthetic")
        page._tap_next.assert_not_called()
    else:
        assert page.enter_password_if_requested("synthetic") is True
        page._tap_next.assert_called_once()
    assert page.driver.execute_script.call_count == 1
    assert page.driver.execute_script.call_args.args[0] == "mobile: keys"
    if recovery == "immediate":
        field.send_keys.assert_not_called()
    else:
        field.send_keys.assert_called_once_with("synthetic")


def test_google_automatic_password_requires_the_configured_account(monkeypatch) -> None:
    """已打开其他账号的 Google 密码页时，不能向该账号输入测试凭据。"""

    browser = Mock()
    browser.current_host.return_value = "accounts.google.com"
    monkeypatch.setattr(module, "AuthorizationBrowserPage", Mock(return_value=browser))
    driver = Mock()
    driver.page_source = '<root><node visible="true" name="other@example.test"/></root>'
    page = GoogleAuthorizationPage(driver)
    page.native_surface = nullcontext
    page.wait_until = Mock(side_effect=lambda predicate, **_: predicate(None))
    page.requires_human_verification = Mock(return_value=False)
    page.is_present = Mock(return_value=True)
    page.enter_password_if_requested = Mock()

    with pytest.raises(AssertionError, match="未显示预期测试账号"):
        page.sign_in("test@example.test", "synthetic-password")

    page.enter_password_if_requested.assert_not_called()


@pytest.mark.parametrize("displayed_email", ("test@example.test", "other@example.test"))
def test_google_loona_consent_matches_the_test_email(displayed_email) -> None:
    """只有授权页显示配置的邮箱时才滚动并点击继续。"""

    driver = Mock()
    driver.page_source = f'<root><node visible="true" name="{displayed_email}"/></root>'
    page = GoogleAuthorizationPage(driver)
    page._verify_google_browser = Mock()
    page.find_visible = Mock()
    page.scroll_until_visible = Mock()
    page._tap_stable_button = Mock()

    if displayed_email == "test@example.test":
        page._confirm_loona_consent("test@example.test")
        page.find_visible.assert_called_once_with(
            module.GoogleAuthorizationLocators.LOONA_CONSENT_TITLE
        )
        page.scroll_until_visible.assert_called_once_with(
            module.GoogleAuthorizationLocators.CONSENT_CONTINUE, max_swipes=4
        )
        page._tap_stable_button.assert_called_once_with(
            module.GoogleAuthorizationLocators.CONSENT_CONTINUE
        )
    else:
        with pytest.raises(AssertionError, match="未显示预期测试账号"):
            page._confirm_loona_consent("test@example.test")
        page.scroll_until_visible.assert_not_called()
        page._tap_stable_button.assert_not_called()


def test_google_sign_in_requires_loona_consent_opt_in(monkeypatch) -> None:
    """其他服务的 Google 登录不会确认 Loona 授权，Loona 登录等待实际回调。"""

    browser = Mock()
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

    def wait_for_stage(predicate, **_):
        """模拟未匹配页面超时，匹配阶段时返回实际状态。"""

        if result := predicate(None):
            return result
        raise TimeoutException()

    def complete_consent(_):
        """模拟确认授权后系统浏览器关闭并将控制权交回 App。"""

        browser.is_open.return_value = False

    page.wait_until = Mock(side_effect=wait_for_stage)
    page._consent_signature = Mock(return_value=("known-client", ()))
    page._confirm_loona_consent = Mock(side_effect=lambda _, **kwargs: complete_consent(None))
    with pytest.raises(TimeoutException):
        page.sign_in("test@example.test", "synthetic-password", return_domains=("zoom.us",))
    page._confirm_loona_consent.assert_not_called()

    outcome = page.sign_in("test@example.test", "synthetic-password", allow_loona_consent=True)
    assert outcome == "returned"
    page._confirm_loona_consent.assert_called_once_with("test@example.test", service=None)


@pytest.mark.parametrize("wait_seconds", (0, 30))
def test_google_unfinished_challenge_never_clicks_or_submits(monkeypatch, wait_seconds):
    """验证未完成人工验证时只等待或返回受阻，不能操作挑战或提交密码。"""
    browser = Mock()
    browser.is_open.return_value = True
    browser.current_host.return_value = "accounts.google.com"
    monkeypatch.setattr(module, "AuthorizationBrowserPage", Mock(return_value=browser))
    driver = Mock()
    driver.provider_verification_wait_seconds = wait_seconds
    page = GoogleAuthorizationPage(driver)
    page.native_surface = nullcontext
    page._verify_google_browser = Mock()
    page._assert_test_account = Mock()
    page.requires_human_verification = Mock(return_value=True)
    page.is_present = Mock(return_value=False)
    page._touch_google_point = Mock()
    page.enter_password_if_requested = Mock()

    def waiting(condition, **kwargs):
        """模拟持续停留在同一官方验证页。"""
        result = condition(None)
        if result:
            return result
        raise TimeoutException()

    page.wait_until = Mock(side_effect=waiting)
    assert page.sign_in("test@example.test", "synthetic-password") == "human_verification"
    page._touch_google_point.assert_not_called()
    page.enter_password_if_requested.assert_not_called()
    driver.get_screenshot_as_png.assert_not_called()
    driver.find_element.assert_not_called()


@pytest.mark.parametrize("completed_stage", ("password", "identity_verification_rejected"))
def test_manual_verification_resumes_only_the_actual_next_stage(monkeypatch, completed_stage):
    """验证人工完成后按真实页面续跑，账号归属拒绝时仍停止输入。"""
    browser = Mock()
    browser.is_open.return_value = True
    browser.current_host.return_value = "accounts.google.com"
    monkeypatch.setattr(module, "AuthorizationBrowserPage", Mock(return_value=browser))
    driver = Mock()
    driver.provider_verification_wait_seconds = 30
    page = GoogleAuthorizationPage(driver)
    page.native_surface = nullcontext
    page._verify_google_browser = Mock()
    page._assert_test_account = Mock()
    state = {"challenge": True}
    page.requires_human_verification = Mock(side_effect=lambda: state["challenge"])
    page.is_present = Mock(
        side_effect=lambda locator, **_: (
            not state["challenge"]
            and locator
            == (
                module.GoogleAuthorizationLocators.PASSWORD_FIELD
                if completed_stage == "password"
                else module.GoogleAuthorizationLocators.IDENTITY_REJECTED
            )
        )
    )

    def waiting(condition, **kwargs):
        """只在人工等待阶段模拟测试人员完成验证并进入实际下一页。"""
        if kwargs.get("timeout") == 30:
            state["challenge"] = False
        result = condition(None)
        if result:
            return result
        raise TimeoutException()

    def submit_password(_):
        """模拟正常密码提交后的真实回调。"""
        browser.is_open.return_value = False
        return True

    page.wait_until = Mock(side_effect=waiting)
    page.enter_password_if_requested = Mock(side_effect=submit_password)
    page._touch_google_point = Mock()
    result = page.sign_in("test@example.test", "synthetic-password")
    assert result == ("returned" if completed_stage == "password" else completed_stage)
    assert page.enter_password_if_requested.call_count == (completed_stage == "password")
    page._touch_google_point.assert_not_called()
    driver.get_screenshot_as_png.assert_not_called()


@pytest.mark.parametrize("wait_seconds", (-1, 1801))
def test_invalid_provider_verification_budget_is_rejected_before_device_use(wait_seconds):
    """验证非法等待参数在任何真机夹具运行前被拒绝。"""
    from tests.fixtures.app_connection_fixtures import pytest_configure

    config = Mock()
    config.getoption.return_value = wait_seconds
    with pytest.raises(pytest.UsageError, match="0–1800"):
        pytest_configure(config)
