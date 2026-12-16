from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.core.auth_faults import (
    FaultInjectionUnavailable,
    FaultRestorationError,
    NetworkBlackhole,
    TimeWindow,
    auth_form_stage,
    known_failure,
    verification_rejection,
)
from mobile_ui.workflows import email_resilience
from mobile_ui.workflows.email_resilience import EmailResilienceWorkflow
from tests.hooks.allure_hooks import pytest_runtest_makereport, stop_on_auth_recovery_error


@pytest.mark.parametrize(
    "event,side,expected",
    (
        (TimeWindow(398, 399), "before", True),
        (TimeWindow(399, 401), "before", False),
        (TimeWindow(401, 402), "after", False),
        (TimeWindow(403, 404), "after", True),
    ),
)
def test_boundary_uses_entire_generation_and_submission_intervals(event, side, expected):
    """验证发码和提交的整个误差区间，不按单个时间戳误报临界秒通过。"""

    assert event.proves_side(TimeWindow(100, 103), 300, side) is expected


def test_invalid_time_windows_and_sides_are_rejected():
    """无效区间或未知方向必须失败，不能被当成时间边界成功证据。"""

    with pytest.raises(ValueError):
        TimeWindow(2, 1).relative_to(TimeWindow(0, 0))
    with pytest.raises(ValueError):
        TimeWindow(2, 3).proves_side(TimeWindow(0, 0), 1, "unknown")


def source(label, tag="XCUIElementTypeStaticText", visible="true", form=True):
    """生成不含真实邮箱或验证码的最小UI快照，覆盖隐藏／输入内容误判。"""

    button = '<XCUIElementTypeButton name="验证" visible="true" />' if form else ""
    return f'<root>{button}<{tag} name="{label}" visible="{visible}" /></root>'


@pytest.mark.parametrize(
    "label,expected",
    (
        ("验证码已失效，请重新发送", "invalid_code"),
        ("尝试次数过多，请稍后再试", "rate_limited"),
        ("网络连接失败，请稍后再试", "network"),
        ("网络请求超时", "timeout"),
    ),
)
def test_code_failure_distinguishes_network_from_real_rate_limit(label, expected):
    """网络／超时提示即使包含稍后重试，也不能被统计为错码限流。"""

    assert verification_rejection(source(label), "验证码已失效，请重新发送") == expected


@pytest.mark.parametrize(
    "xml",
    (
        source("频繁", visible="false"),
        source("频繁", tag="XCUIElementTypeTextField"),
        source("频繁", form=False),
        "broken",
    ),
)
def test_code_failure_requires_visible_form_and_non_input_evidence(xml):
    """不从隐藏节点、输入值、其他页面或坏XML中推断验证码限流。"""

    assert verification_rejection(xml, "invalid") is None


def test_network_classifier_does_not_return_unknown_page_text():
    """白名单之外的原始文字不得作为诊断返回或写进报告。"""

    assert known_failure(source("unknown-private-value")) is None


def test_sensitive_skip_keeps_junit_tuple_contract():
    """敏感用例跳过仍保持JUnit要求的三元组，避免报告内部异常中断后续用例。"""

    report = SimpleNamespace(
        skipped=True,
        longrepr=("test.py", 1, "skip reason"),
        when="call",
        failed=False,
    )
    item = SimpleNamespace(get_closest_marker=lambda _: True)
    call = SimpleNamespace(excinfo=SimpleNamespace(value=pytest.skip.Exception("public reason")))
    hook = pytest_runtest_makereport(item, call)
    next(hook)
    with pytest.raises(StopIteration):
        hook.send(SimpleNamespace(get_result=lambda: report))
    assert report.longrepr == ("test.py", 1, "public reason")


def test_real_sensitive_skip_exports_junit_and_runs_next_case(tmp_path):
    """真实合成pytest会话验证跳过不泄密、JUnit不崩溃且后续用例仍执行。"""

    content = """import pytest
@pytest.mark.sensitive
def test_a_skip():
    email, password, code = "synthetic@example.test", "synthetic-secret-123", "735291"
    pytest.skip(f"blocked {email} {password} {code}")
def test_b_continues():
    assert True
"""
    (tmp_path / "test_synthetic.py").write_text(content)
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "test_synthetic.py",
            "-p",
            "tests.hooks.allure_hooks",
            "-c",
            "/dev/null",
            "--confcutdir",
            str(tmp_path),
            "-o",
            "addopts=",
            "-o",
            "markers=sensitive: synthetic",
            "--alluredir",
            str(tmp_path / "results"),
            "--junitxml",
            str(tmp_path / "junit.xml"),
            "-q",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 passed, 1 skipped" in result.stdout
    artifacts = "".join(p.read_text() for p in (tmp_path / "results").glob("*.json"))
    artifacts += (tmp_path / "junit.xml").read_text() + result.stdout + result.stderr
    for private in ("synthetic@example.test", "synthetic-secret-123", "735291"):
        assert private not in artifacts


class FakeDriver:
    """提供最小网络条件接口，验证故障注入与恢复，不声称是实际真机故障。"""

    def __init__(self, profiles=None, enable=True, disable=True):
        """保存可控返回值和命令清单，不使用真实设备网络。"""

        self.profiles = (
            profiles
            if profiles is not None
            else [
                {
                    "identifier": "SlowNetworkCondition",
                    "isActive": False,
                    "profiles": [{"identifier": "SlowNetwork100PctLoss"}],
                }
            ]
        )
        self.enable, self.disable, self.calls = enable, disable, []

    def execute_script(self, name, args=None):
        """模拟已知接口结果以验证finally和异常分支。"""

        self.calls.append(name)
        if "listCondition" in name:
            return self.profiles
        return self.disable if "disableCondition" in name else self.enable


def test_network_fault_restores_after_business_failure():
    """业务断言失败也必须停用已激活的网络故障。"""

    driver = FakeDriver()
    with pytest.raises(AssertionError):
        with NetworkBlackhole(driver).active():
            raise AssertionError("business failure")
    assert driver.calls[-1] == "mobile: disableConditionInducer"


def test_direct_network_wda_cannot_start_a_packet_loss_condition():
    """WDA 经网络直连时，在注入前停止，避免丢包切断恢复命令。"""

    driver = FakeDriver()
    driver.capabilities = {"webDriverAgentUrl": "http://192.0.2.1:8100"}
    with pytest.raises(FaultInjectionUnavailable, match="独立控制链路"):
        NetworkBlackhole(driver).preflight()
    assert not driver.calls


@pytest.mark.parametrize("profiles", ([], {}, [{"isActive": True}]))
def test_network_fault_never_overwrites_existing_or_unknown_conditions(profiles):
    """现有条件或无有效配置时直接受阻，不启用未知网络故障。"""

    driver = FakeDriver(profiles=profiles)
    with pytest.raises(FaultInjectionUnavailable):
        NetworkBlackhole(driver).preflight()
    assert driver.calls == ["mobile: listConditionInducers"]


def test_network_enable_failure_still_attempts_restoration():
    """启用未确认时也尝试恢复，以处理命令超时但设备已生效的可能性。"""

    driver = FakeDriver(enable=False)
    with pytest.raises(FaultInjectionUnavailable):
        with NetworkBlackhole(driver).active():
            pytest.fail("故障未启用，不应执行业务请求")
    assert driver.calls[-1] == "mobile: disableConditionInducer"


def test_network_restoration_failure_stops_next_ui_cases():
    """恢复未确认必须触发整批停止，不能在黑洞网络下继续下一个认证账号。"""

    with pytest.raises(FaultRestorationError) as captured:
        with NetworkBlackhole(FakeDriver(disable=False)).active():
            pass
    item = SimpleNamespace(session=SimpleNamespace(shouldstop=False))
    assert stop_on_auth_recovery_error(item, captured.value)
    assert item.session.shouldstop


@pytest.mark.parametrize("stage", ("authenticated", "unknown", "password"))
def test_interruption_cannot_bypass_authentication(stage):
    """验证码前中断后不得直接出现密码页／登录态，未知页面也不能算安全恢复。"""

    page = SimpleNamespace(wait_until=lambda callback, timeout: callback(None))
    flow = EmailResilienceWorkflow(SimpleNamespace(page=page))
    flow.stage = lambda: stage
    with pytest.raises(AssertionError):
        flow.resume_without_bypass("email")


@pytest.mark.parametrize(
    "title,button,secure,expected",
    (
        ("密码设置", "确认", 2, "password"),
        ("账户验证", "验证", 0, "verification"),
        ("重置密码", "验证", 0, "verification"),
        ("重置密码", "下一步", 0, "email"),
        ("账户注册", "下一步", 0, "email"),
        ("请输入邮箱和密码", "登录", 1, "login"),
        ("密码设置", "确认", 0, "unknown"),
    ),
)
def test_auth_stage_uses_single_visible_snapshot(title, button, secure, expected):
    """同名重置标题必须结合按钮与输入类型区分，密码页不能只凭标题判成功。"""

    source = (
        f'<root><XCUIElementTypeStaticText name="{title}" visible="true" />'
        f'<XCUIElementTypeButton name="{button}" visible="true" />'
        '<XCUIElementTypeTextField visible="true" />'
        + '<XCUIElementTypeSecureTextField visible="true" />' * secure
        + "</root>"
    )
    assert auth_form_stage(source) == expected


@pytest.mark.parametrize("first_result", ("accepted", "invalid_code", "network", "rate_limited"))
def test_interrupted_verification_only_resends_after_explicit_expiry(first_result):
    """仅明确失效可重发一次；网络和限流不得触发自动重发绕过，成功也不重复取码。"""

    events = []
    password_xml = (
        '<root><XCUIElementTypeStaticText name="密码设置" visible="true" />'
        '<XCUIElementTypeButton name="确认" visible="true" />'
        '<XCUIElementTypeSecureTextField visible="true" />'
        '<XCUIElementTypeSecureTextField visible="true" /></root>'
    )
    xml = {
        "accepted": password_xml,
        "invalid_code": source("验证码已失效，请重新发送"),
        "network": source("网络错误"),
        "rate_limited": source("尝试次数过多"),
    }
    driver = SimpleNamespace(page_source=xml[first_result])

    def submit(_):
        """第二次提交代表已正常取得新码，模拟进入密码页，不模拟真机通过。"""

        events.append("submit")
        if events.count("submit") == 2:
            driver.page_source = password_xml

    page = SimpleNamespace(
        driver=driver,
        submit_verification_code=submit,
        wait_until=lambda callback, timeout: callback(None),
        wait_until_password_loaded=lambda: events.append("password_page"),
        wait_until_resend_available=lambda timeout: events.append("cooldown"),
        request_resend=lambda: events.append("resend"),
    )
    reader = SimpleNamespace(
        checkpoint=lambda: events.append("checkpoint"),
        wait_for_request_code=lambda _: "synthetic-new-code",
    )
    context = SimpleNamespace(page=page, reader=reader, code="synthetic-current-code")
    flow = EmailResilienceWorkflow(context)
    if first_result in {"network", "rate_limited"}:
        with pytest.raises(AssertionError):
            flow.verify_or_resend_once()
        assert events == ["submit"]
    else:
        flow.verify_or_resend_once()
        assert events.count("resend") == (1 if first_result == "invalid_code" else 0)
        if "resend" in events:
            assert events.index("checkpoint") < events.index("resend")


def test_background_waits_for_ios_transition_then_reactivates(monkeypatch):
    """只有系统状态和前台包名确认后台后才计时，结束后恢复 Loona。"""

    bundle = "synthetic.app"
    page = Mock()
    page.driver.query_app_state.side_effect = [4, 3, 3]
    page.active_bundle_id.side_effect = ["com.apple.springboard", "com.apple.springboard", bundle]
    page.wait_until.side_effect = lambda condition, timeout: condition(None) or condition(None)
    monkeypatch.setattr(email_resilience, "wait_to", lambda deadline, heartbeat: heartbeat())
    context = SimpleNamespace(page=page, session=SimpleNamespace(bundle_id=bundle))
    flow = EmailResilienceWorkflow(context)

    flow.interrupt("background")

    page.driver.execute_script.assert_called_once_with("mobile: pressButton", {"name": "home"})
    page.driver.activate_app.assert_called_once_with(bundle)
    assert page.driver.query_app_state.call_count == 3


def test_background_failure_still_reactivates_the_test_app():
    """后台状态无法确认仍需恢复前台，以便夹具核对欢迎页。"""

    bundle = "synthetic.app"
    page = Mock()
    page.wait_until.side_effect = [TimeoutException(), True]
    context = SimpleNamespace(page=page, session=SimpleNamespace(bundle_id=bundle))
    flow = EmailResilienceWorkflow(context)

    with pytest.raises(TimeoutException):
        flow.interrupt("background")

    page.driver.activate_app.assert_called_once_with(bundle)


def test_verification_prefill_reveals_button_without_submitting():
    """中断前只预填验证码和准备按钮，业务提交由对应测试步骤控制。"""

    page = Mock()
    page.verification_input_locator.return_value = ("synthetic", "code")
    page.submit_locator.return_value = ("synthetic", "verify")
    flow = EmailResilienceWorkflow(SimpleNamespace(page=page, code="000000"))

    flow.prepare_stage("verification")

    page.enter_auth_verification_code.assert_called_once_with(("synthetic", "code"), "000000")
    page.enter_text.assert_not_called()
    page.reveal_auth_submit_button.assert_called_once_with(("synthetic", "verify"))
    page.submit_auth_form.assert_not_called()


def test_double_submit_rejects_an_unhittable_button():
    """表单按钮被遮挡时不能把双击当成业务请求。"""

    page = Mock()
    page.find_visible.return_value.get_attribute.return_value = "false"
    flow = EmailResilienceWorkflow(SimpleNamespace(page=page))

    with pytest.raises(AssertionError, match="不可实际点击"):
        flow.submit_current("verification", double=True)

    page.driver.execute_script.assert_not_called()
