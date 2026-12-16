from unittest.mock import Mock, call

import pytest
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException

from mobile_ui.locators.loona.auth_locators import (
    EmailLoginLocators,
    PasswordResetLocators,
    RegistrationPasswordLocators,
    RegistrationVerificationLocators,
)
from mobile_ui.pages.loona import EmailLoginPage, PasswordResetPage, RegistrationPage


@pytest.mark.parametrize("accept_agreement", (True, False))
def test_email_login_handles_agreement_before_keyboard(accept_agreement: bool) -> None:
    """协议应在键盘弹出前处理，保留故意不勾选的登录用法。"""

    page = EmailLoginPage(Mock())
    actions = Mock()
    page.set_agreement = actions.set_agreement
    page.enter_email = actions.enter_email
    page.enter_password = actions.enter_password
    page.submit = actions.submit

    page.login("synthetic@example.invalid", "synthetic-only", accept_agreement)

    expected = [call.set_agreement(True)] if accept_agreement else []
    assert actions.mock_calls == expected + [
        call.enter_email("synthetic@example.invalid"),
        call.enter_password("synthetic-only"),
        call.submit(),
    ]


@pytest.mark.parametrize("visibility", ([True], [False, True], [False, False]))
def test_email_login_only_submits_once_after_restoring_visibility(visibility: list[bool]) -> None:
    """登录按钮被遮住时只重试收键盘或滚动，始终只提交一次表单。"""

    page = EmailLoginPage(Mock())
    page.hide_keyboard = Mock()
    page.is_displayed = Mock(side_effect=visibility)
    page.scroll_to_element = Mock()
    page.tap_visible_area = Mock()

    page.submit()

    assert page.hide_keyboard.call_count == len(visibility)
    if visibility[-1]:
        page.scroll_to_element.assert_not_called()
    else:
        page.scroll_to_element.assert_called_once_with(EmailLoginLocators.LOGIN_BUTTON, timeout=8)
    page.tap_visible_area.assert_called_once_with(EmailLoginLocators.LOGIN_BUTTON)


@pytest.mark.parametrize("keyboard_error", (TimeoutException, StaleElementReferenceException))
def test_verification_keyboard_race_retries_visibility_before_one_submit(keyboard_error) -> None:
    """键盘收起超时或按钮失效后重查验证按钮，避免丢掉实际提交。"""

    page = RegistrationPage(Mock())
    page.enter_text = Mock()
    page.hide_keyboard = Mock(side_effect=[keyboard_error(), True])
    page.is_displayed = Mock(side_effect=[False, True])
    page.tap_visible_area = Mock()

    page.submit_verification_code("000000")

    assert page.hide_keyboard.call_count == 2
    page.tap_visible_area.assert_called_once_with(RegistrationVerificationLocators.VERIFY_BUTTON)


@pytest.mark.parametrize(
    "page_type, locators",
    ((RegistrationPage, RegistrationPasswordLocators), (PasswordResetPage, PasswordResetLocators)),
)
@pytest.mark.parametrize("capability", ("usePreinstalledWDA", "appium:usePreinstalledWDA"))
def test_preinstalled_wda_targets_each_password_field(page_type, locators, capability) -> None:
    """预装 WDA 下分别聚焦、清空及原生输入，防止确认密码拼接进首个字段。"""

    driver = Mock(capabilities={capability: True})
    page = page_type(driver)
    first, second = Mock(id="first"), Mock(id="second")
    page.find_visible = Mock(side_effect=[first, second])
    page.hide_keyboard = Mock()
    first.click.side_effect = lambda: setattr(driver.switch_to, "active_element", first)
    second.click.side_effect = lambda: setattr(driver.switch_to, "active_element", second)
    page.value_of = Mock(
        side_effect=lambda locator: "•" * (12 if locator == locators.PASSWORD_INPUT else 13)
    )
    page.enter_password_pair("Aa1234567890", "Bb12345678901")
    assert page.find_visible.call_args_list == [
        call(locators.PASSWORD_INPUT),
        call(locators.CONFIRM_PASSWORD_INPUT),
    ]
    assert first.method_calls == [
        call.click(),
        call.clear(),
        call.click(),
        call.send_keys("Aa1234567890"),
    ]
    assert second.method_calls == [
        call.click(),
        call.clear(),
        call.click(),
        call.send_keys("Bb12345678901"),
    ]
    driver.execute_script.assert_not_called()
    page.hide_keyboard.assert_called_once_with()


def test_preinstalled_wda_rejects_password_append_before_submission() -> None:
    """回读发现首框拼接或确认框为空时不点击确认，也不在错误信息暴露输入。"""

    driver = Mock(capabilities={"usePreinstalledWDA": True})
    page = RegistrationPage(driver)
    element = Mock(id="first")
    page.find_visible = Mock(return_value=element)
    driver.switch_to.active_element = element
    page.hide_keyboard = Mock()
    page.value_of = Mock(return_value="•" * 24)

    def ready_or_fail(condition, timeout):
        """保留真实条件求值，省去预期失败用例的墙钟等待。"""
        if condition(driver):
            return True
        raise TimeoutException()

    page.wait_until = ready_or_fail
    page.confirm_password_form = Mock()
    with pytest.raises(AssertionError, match="未提交密码表单") as error:
        page.submit_password("Aa1234567890")
    page.confirm_password_form.assert_not_called()
    assert "Aa1234567890" not in str(error.value)


@pytest.mark.parametrize(("version", "expected"), (("26.3", True), ("16.7", False)))
def test_external_wda_uses_native_password_keys_on_supported_ios(version, expected) -> None:
    """外部 WDA 在支持原生按键的 iOS 上使用独立字段输入。"""

    capabilities = {"webDriverAgentUrl": "http://192.0.2.1:8100", "platformVersion": version}
    page = RegistrationPage(Mock(capabilities=capabilities))
    assert page._uses_native_password_keys() is expected


def test_preinstalled_wda_leaves_intentional_empty_field_for_app_validation() -> None:
    """空值用例仍清空字段，不能因原生按键为空而在提交前被测试工具拒绝。"""

    driver = Mock(capabilities={"usePreinstalledWDA": True})
    page = PasswordResetPage(driver)
    first, second = Mock(id="first"), Mock(id="second")
    page.find_visible = Mock(side_effect=[first, second])
    page.hide_keyboard = Mock()
    first.click.side_effect = lambda: setattr(driver.switch_to, "active_element", first)
    page.value_of = Mock(return_value="•" * 12)
    page.enter_password_pair("Aa1234567890", "")
    assert second.method_calls == [call.click(), call.clear()]
    first.send_keys.assert_called_once_with("Aa1234567890")
    second.send_keys.assert_not_called()
    driver.execute_script.assert_not_called()


def test_standard_wda_keeps_existing_password_entry_path() -> None:
    """非预装 WDA 不强行改变原有输入行为。"""

    driver = Mock(capabilities={})
    page = RegistrationPage(driver)
    page.enter_text = Mock()
    page.hide_keyboard = Mock()
    page.enter_password_pair("Aa1234567890", "Bb12345678901")
    assert page.enter_text.call_args_list == [
        call(RegistrationPasswordLocators.PASSWORD_INPUT, "Aa1234567890"),
        call(RegistrationPasswordLocators.CONFIRM_PASSWORD_INPUT, "Bb12345678901"),
    ]
    driver.execute_script.assert_not_called()
