from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from mobile_ui.core.auth_banner import (
    AuthRequestFailed,
    RegistrationEmailUnavailable,
    cellular_notice_tap_point,
    network_feedback_visible,
    request_failure_visible,
    sample_request_failure,
)
from mobile_ui.pages.loona import RegistrationPage
from mobile_ui.workflows.email_session import EmailSessionWorkflow
from tests.fixtures.appium_fixtures import driver as driver_fixture


@pytest.mark.parametrize(
    "output,expected",
    (
        (b'{"network_feedback":"network"}', "network"),
        (b'{"network_feedback":"timeout"}', "timeout"),
        (b'{"network_feedback":"request_failed"}', "request_failed"),
        (b'{"network_feedback":"none"}', None),
        (b'{"network_feedback":true}', None),
        (b'{"network_feedback":[]}', None),
        (b'{"network_feedback":"network","extra":"text"}', None),
        (b"invalid", None),
    ),
)
def test_network_visual_feedback_preserves_exact_error_kind(output, expected):
    """实测断网文案与超时严格区分，未知或夹带原文的识别结果不作证据。"""
    driver = Mock(capabilities={"bundleId": "com.keyirobot.loona-dm"})
    driver.execute_script.return_value = {"bundleId": "com.keyirobot.loona-dm"}
    driver.get_screenshot_as_png.return_value = b"\x89PNG\r\n\x1a\nsynthetic"
    with (
        patch("mobile_ui.core.auth_banner._recognizer_binary", return_value="synthetic-tool"),
        patch("mobile_ui.core.auth_banner.subprocess.run") as run,
    ):
        run.return_value = SimpleNamespace(returncode=0, stdout=output)
        assert network_feedback_visible(driver) == expected
        assert run.call_args.args[0][-1] == "--network-feedback"


@pytest.mark.parametrize(
    "output,expected",
    (
        (b'{"cellular_off_notice":true,"x":0.28,"y":0.17}', (0.28, 0.17)),
        (b'{"cellular_off_notice":false}', None),
        (b'{"cellular_off_notice":1,"x":0.28,"y":0.17}', None),
        (b'{"cellular_off_notice":true,"x":0.72,"y":0.17}', None),
        (b'{"cellular_off_notice":true,"x":0.28,"y":0.69}', None),
        (b'{"cellular_off_notice":true,"x":true,"y":0.17}', None),
        (b'{"cellular_off_notice":true,"x":0.28,"y":0.17,"extra":"text"}', None),
        (b"invalid", None),
    ),
)
def test_system_notice_requires_exact_recognition_and_safe_ok_button(output, expected):
    """未知识别、ROI坐标错误、设置按钮和额外文字均不得触发系统点击。"""
    driver = Mock()
    driver.get_screenshot_as_png.return_value = b"\x89PNG\r\n\x1a\nsynthetic"
    with (
        patch("mobile_ui.core.auth_banner._recognizer_binary", return_value="synthetic-tool"),
        patch("mobile_ui.core.auth_banner.subprocess.run") as run,
    ):
        run.return_value = SimpleNamespace(returncode=0, stdout=output)
        assert cellular_notice_tap_point(driver) == expected


@pytest.mark.parametrize(
    ("output", "expected"),
    (
        (b'{"request_failed":true}', True),
        (b'{"request_failed":false}', False),
        (b'{"request_failed":1}', False),
        (b'{"request_failed":true,"untrusted":"text"}', False),
        (b"invalid-json", False),
    ),
)
def test_visual_banner_accepts_only_the_exact_native_boolean_result(output, expected):
    """识别器仅返回固定枚举，未知格式和其他文字不得转为业务错误。"""
    driver = Mock(capabilities={"bundleId": "com.keyirobot.loona-dm"})
    driver.execute_script.return_value = {"bundleId": "com.keyirobot.loona-dm"}
    driver.get_screenshot_as_png.return_value = b"\x89PNG\r\n\x1a\nsynthetic"
    with (
        patch("mobile_ui.core.auth_banner._recognizer_binary", return_value="synthetic-tool"),
        patch("mobile_ui.core.auth_banner.subprocess.run") as run,
    ):
        run.return_value = SimpleNamespace(returncode=0, stdout=output)
        assert request_failure_visible(driver) is expected
        assert run.call_args.kwargs["input"] == driver.get_screenshot_as_png.return_value


def test_visual_banner_never_captures_a_different_foreground_application():
    """飞书等其他App占用前台时不能采集其截图用于认证识别。"""
    driver = Mock(capabilities={"bundleId": "com.keyirobot.loona-dm"})
    driver.execute_script.return_value = {"bundleId": "synthetic.other-app"}
    with patch("mobile_ui.core.auth_banner._recognizer_binary", return_value="synthetic-tool"):
        assert request_failure_visible(driver) is False
    driver.get_screenshot_as_png.assert_not_called()


def test_unavailable_visual_tool_does_not_invent_a_request_failure():
    """系统识别工具不可用时保留原等待结果，不能将未观察到的错误写成事实。"""
    driver = Mock(capabilities={"bundleId": "com.keyirobot.loona-dm"})
    with patch("mobile_ui.core.auth_banner._recognizer_binary", return_value=None):
        assert request_failure_visible(driver) is False
    driver.get_screenshot_as_png.assert_not_called()


def test_registration_request_failure_is_not_reported_as_missing_verification_locator():
    """复现AX树遗漏错误条的真实场景，明确失败且不继续找验证码控件。"""
    driver = Mock()
    driver.page_source = '<App><XCUIElementTypeStaticText name="账户注册" visible="true"/></App>'
    page = RegistrationPage(driver)
    page.wait_until = Mock(side_effect=lambda condition, *_: condition(None))
    page.find_visible = Mock()
    with (
        patch("mobile_ui.pages.loona.registration_page.request_failure_visible", return_value=True),
        pytest.raises(RegistrationEmailUnavailable, match="请求失败"),
    ):
        page.wait_until_verification_loaded()
    page.find_visible.assert_not_called()


def test_submission_samples_visual_banner_before_a_slow_accessibility_snapshot():
    """提交后先观察短暂提示，不等AX快照结束才开始取截图，且发现失败立即停止。"""
    driver = Mock(capabilities={"bundleId": "com.keyirobot.loona-dm"})
    with (
        patch("mobile_ui.core.auth_banner._recognizer_binary", return_value="synthetic-tool"),
        patch("mobile_ui.core.auth_banner.request_failure_visible", return_value=True) as capture,
    ):
        assert sample_request_failure(driver) is True
    capture.assert_called_once_with(driver)


def test_registration_failure_probe_precedes_and_prevents_missing_control_wait():
    """已提交邮箱后的错误先判为真实业务失败，不继续进入验证码等待或再次提交。"""
    page = RegistrationPage(Mock())
    page._email_failure_probe_pending = True
    page.wait_until = Mock()
    page.find_visible = Mock()
    with (
        patch("mobile_ui.pages.loona.registration_page.sample_request_failure", return_value=True),
        pytest.raises(RegistrationEmailUnavailable),
    ):
        page.wait_until_verification_loaded()
    page.wait_until.assert_not_called()
    page.find_visible.assert_not_called()
    assert page._email_failure_probe_pending is False


def test_login_request_failure_cannot_become_an_authenticated_identity():
    """通用登录请求失败必须停止身份读取，不把请求结束或旧表单消失当成成功。"""
    flow = EmailSessionWorkflow(Mock(), "com.keyirobot.loona-dm")
    flow.home, flow.login, flow.account = Mock(), Mock(), Mock()
    flow.driver.page_source = "<App/>"
    flow._authenticated_page_kind = Mock(return_value=None)
    flow.login.wait_until = Mock(side_effect=lambda condition, **_: condition(None))
    flow.identity = Mock()
    with (
        patch("mobile_ui.workflows.email_session.request_failure_visible", return_value=True),
        pytest.raises(AuthRequestFailed, match="身份未验证"),
    ):
        flow.sign_in("synthetic@example.test", "synthetic-only")
    flow.identity.assert_not_called()


def test_login_locked_account_fails_fast_without_waiting_full_timeout():
    """登录出现账号锁定提示时立即明确失败，不再等待 60 秒超时。"""
    flow = EmailSessionWorkflow(Mock(), "com.keyirobot.loona-dm")
    flow.home, flow.login, flow.account = Mock(), Mock(), Mock()
    flow.driver.page_source = (
        '<r><XCUIElementTypeStaticText visible="true" name="该账号已锁定，请稍后重试"/></r>'
    )
    flow._authenticated_page_kind = Mock(return_value=None)
    flow.login.wait_until = Mock(side_effect=lambda condition, **_: condition(None))
    flow.identity = Mock()
    with pytest.raises(AuthRequestFailed, match="已锁定"):
        flow.sign_in("synthetic@example.test", "synthetic-only")
    flow.identity.assert_not_called()


@pytest.mark.parametrize("needs_registration", (True, False))
def test_failed_registration_admission_skips_only_registration_dependent_cases(needs_registration):
    """发码失败后停止后续注册凭据提交，独立登录等其他用例仍可执行。"""
    request = SimpleNamespace(
        config=SimpleNamespace(_loona_registration_unavailable=True),
        node=SimpleNamespace(
            fixturenames=["registration_cleanup_guard"] if needs_registration else []
        ),
    )
    with patch("tests.fixtures.appium_fixtures.physical_ios_lock_state", return_value="locked"):
        if needs_registration:
            with pytest.raises(pytest.skip.Exception, match="注册邮箱前置未通过"):
                next(driver_fixture.__wrapped__(Mock(), None, request))
        else:
            request.session = SimpleNamespace(shouldstop=False)
            with pytest.raises(pytest.fail.Exception, match="解锁"):
                next(driver_fixture.__wrapped__(Mock(), None, request))
