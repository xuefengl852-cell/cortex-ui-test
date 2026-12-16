from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.locators.loona.auth_locators import RegistrationPasswordLocators as Locators
from mobile_ui.pages.loona import RegistrationPage


def test_native_keys_wait_until_the_exact_field_has_keyboard_focus():
    """转场中其他字段仍有焦点时不得发按键，只能等目标框成为活动元素。"""
    element, other = Mock(id="target"), Mock(id="other")
    focused = []

    class Focus:
        @property
        def active_element(self):
            """模拟点击后焦点延迟转移，而不是固定延时后假定已就绪。"""
            current = other if len(focused) < 2 else element
            focused.append(current)
            return current

    driver = Mock(capabilities={}, switch_to=Focus())
    page = RegistrationPage(driver, poll_frequency=0.001)
    page.find_visible = Mock(return_value=element)
    page.value_of = Mock(return_value="•" * 8)

    def send_only_to_ready_field(*args):
        """按键发出时最近的活动元素必须是目标框。"""
        assert focused[-1] is element

    element.send_keys.side_effect = send_only_to_ready_field
    page._enter_native_password_field(Locators.PASSWORD_INPUT, "Aa123456")
    assert focused[:2] == [other, other]
    element.send_keys.assert_called_once_with("Aa123456")


def test_missing_native_focus_never_sends_password_keys():
    """焦点未就绪必须停止，不能把密码打入其他框，也不能点击提交。"""
    driver = Mock(capabilities={}, switch_to=SimpleNamespace(active_element=Mock(id="other")))
    page = RegistrationPage(driver)
    page.find_visible = Mock(return_value=Mock(id="target"))
    original_wait = page.wait_until
    page.wait_until = lambda condition, timeout: original_wait(condition, timeout=0.001)
    with pytest.raises(TimeoutException):
        page._enter_native_password_field(Locators.PASSWORD_INPUT, "Aa123456")
    page.find_visible.return_value.send_keys.assert_not_called()


def test_empty_native_input_is_cleared_and_retyped_once_before_any_submit():
    """按键应答成功但字段仍空时，仅在未提交表单重输一次，仍要求真实回读一致。"""
    element = Mock(id="target")
    driver = Mock(capabilities={}, switch_to=SimpleNamespace(active_element=element))
    page = RegistrationPage(driver)
    page.find_visible = Mock(return_value=element)
    page.value_of = Mock(side_effect=["输入占位", "•" * 8])

    def ready_or_fail(condition, timeout):
        """立即评估真实条件，模拟等待预算耗尽后仅允许一次局部重输。"""
        if condition(driver):
            return True
        raise TimeoutException()

    page.wait_until = ready_or_fail
    page._enter_native_password_field(Locators.PASSWORD_INPUT, "Aa123456")
    assert element.clear.call_count == 2
    assert element.send_keys.call_count == 2
