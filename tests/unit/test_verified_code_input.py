from unittest.mock import Mock

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.pages.loona.auth_base_page import AuthBasePage

TARGET = "com.keyirobot.loona-dm"
LOCATOR = ("accessibility id", "synthetic-code-input")


def page(values):
    """模拟原生焦点和回读，不连接手机或读取真实验证码。"""
    view = object.__new__(AuthBasePage)
    view.driver = Mock(capabilities={"bundleId": TARGET})
    element = Mock(id="synthetic-code-field")
    view.driver.switch_to.active_element.id = element.id
    view.find_visible = Mock(return_value=element)
    view.value_of = Mock(side_effect=values)
    view.hide_keyboard = Mock()
    view.active_bundle_id = Mock(return_value=TARGET)
    view._uses_native_password_keys = Mock(return_value=True)

    def wait(predicate, timeout=None):
        """每次检查真实条件，失败立即模拟等待结束。"""
        if not predicate(view.driver):
            raise TimeoutException("synthetic condition not satisfied")
        return True

    view.wait_until = wait
    return view, element


def test_verified_code_is_read_back_after_keyboard_hides():
    """键盘收起之后仍须回读一致，输入准备不发送业务验证请求。"""
    view, element = page(["123456"])
    view.enter_auth_verification_code(LOCATOR, "123456")
    element.send_keys.assert_called_once_with("123456")
    view.hide_keyboard.assert_called_once()
    view.driver.execute_script.assert_not_called()


def test_empty_first_read_can_only_retry_same_unsubmitted_code_once():
    """iOS丢掉首次输入时，最多在提交前清空并重输同一码一次。"""
    view, element = page(["请输入验证码", "123456"])
    view.enter_auth_verification_code(LOCATOR, "123456")
    assert element.send_keys.call_count == 2
    assert all(call.args == ("123456",) for call in element.send_keys.call_args_list)
    view.driver.execute_script.assert_not_called()


def test_repeated_missing_code_raises_before_submission():
    """两次仍为空即失败，不靠后续页面超时或重复提交业务请求掩盖输入问题。"""
    view, element = page(["请输入验证码", "请输入验证码"])
    with pytest.raises(AssertionError, match="未提交验证请求"):
        view.enter_auth_verification_code(LOCATOR, "123456")
    assert element.send_keys.call_count == 2
    view.driver.execute_script.assert_not_called()


def test_wrong_focus_never_receives_verification_code():
    """原生焦点不是验证码框时禁止发送字符。"""
    view, element = page([])
    view.driver.switch_to.active_element.id = "different-field"
    with pytest.raises(TimeoutException):
        view.enter_auth_verification_code(LOCATOR, "123456")
    element.send_keys.assert_not_called()


def test_foreign_foreground_never_receives_code():
    """Loona离开前台时禁止向别的应用输入验证码。"""
    view, element = page([])
    view.active_bundle_id.return_value = "com.example.foreign"
    with pytest.raises(RuntimeError):
        view.enter_auth_verification_code(LOCATOR, "123456")
    element.send_keys.assert_not_called()


@pytest.mark.parametrize("code", ("", "abc", "1234567"))
def test_negative_input_boundaries_are_left_to_actual_form_validation(code):
    """空值、字符和超长边界不被输入辅助层改写为合法验证码。"""
    view, element = page([])
    view.enter_auth_verification_code(LOCATOR, code)
    view.value_of.assert_not_called()
    if code:
        element.send_keys.assert_called_once_with(code)
    else:
        element.send_keys.assert_not_called()


def test_non_external_wda_keeps_standard_input_path():
    """未使用目标原生会话时保持原标准输入行为。"""
    view, _ = page([])
    view._uses_native_password_keys.return_value = False
    view.enter_text = Mock()
    view.enter_auth_verification_code(LOCATOR, "123456")
    view.enter_text.assert_called_once_with(LOCATOR, "123456")
