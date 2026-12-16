from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from mobile_ui.core.auth_banner import password_rejection_visible
from mobile_ui.pages.loona.email_login_page import EmailLoginPage


@pytest.mark.parametrize(
    "output,expected",
    (
        (b'{"password_rejected":true}', True),
        (b'{"password_rejected":false}', False),
        (b'{"password_rejected":1}', False),
        (b'{"network_feedback":"network"}', False),
        (b'{"password_rejected":true,"other":"text"}', False),
        (b"invalid", False),
    ),
)
def test_password_rejection_requires_actual_exact_visual_evidence(output, expected):
    """只有明确错密枚举成立才接受，普通网络失败、未知结果和额外原文均不接受。"""
    driver = Mock(capabilities={"bundleId": "com.keyirobot.loona-dm"})
    driver.execute_script.return_value = {"bundleId": "com.keyirobot.loona-dm"}
    driver.get_screenshot_as_png.return_value = b"\x89PNG\r\n\x1a\nsynthetic"
    with (
        patch("mobile_ui.core.auth_banner._recognizer_binary", return_value="synthetic"),
        patch("mobile_ui.core.auth_banner.subprocess.run") as run,
    ):
        run.return_value = SimpleNamespace(returncode=0, stdout=output)
        assert password_rejection_visible(driver) is expected
        assert run.call_args.args[0][-1] == "--password-rejected"


def test_wrong_password_probe_does_not_capture_another_app():
    """测试机被其他App占用时不能拿其画面判断密码拒绝。"""
    driver = Mock(capabilities={"bundleId": "com.keyirobot.loona-dm"})
    driver.execute_script.return_value = {"bundleId": "synthetic.other-app"}
    with patch("mobile_ui.core.auth_banner._recognizer_binary", return_value="synthetic"):
        assert password_rejection_visible(driver) is False
    driver.get_screenshot_as_png.assert_not_called()


def test_immediate_feedback_always_restores_animation_setting():
    """提交失败也恢复原动画等待设置，不能影响后续系统页面或其他用例。"""
    driver = Mock()
    driver.get_settings.return_value = {"animationCoolOffTimeout": 2}
    page = EmailLoginPage(driver)
    page.submit_auth_form = Mock(side_effect=RuntimeError("synthetic UI failure"))
    with pytest.raises(RuntimeError):
        page.submit(immediate_feedback=True)
    assert driver.update_settings.call_args_list[0].args[0] == {"animationCoolOffTimeout": 0}
    assert driver.update_settings.call_args_list[-1].args[0] == {"animationCoolOffTimeout": 2}


def test_recognizer_is_ready_before_rejection_request_is_submitted():
    """在业务提交前编译识别器，不能等短暂错误条出现后才冷启动编译。"""
    page = EmailLoginPage(Mock())
    page.set_agreement = Mock()
    page.enter_email = Mock()
    page.enter_password = Mock()
    page.submit = Mock()
    page.wait_for_validation = Mock()
    calls = Mock()
    with patch("mobile_ui.pages.loona.email_login_page.prepare_auth_recognition") as warm:
        calls.attach_mock(warm, "warm")
        calls.attach_mock(page.submit, "submit")
        page.login("synthetic@example.test", "Synthetic123", expected_validation="密码错误，请重试")
    assert [call[0] for call in calls.mock_calls] == ["warm", "submit"]
    page.submit.assert_called_once_with(immediate_feedback=True)
    page.wait_for_validation.assert_called_once_with("密码错误，请重试")
