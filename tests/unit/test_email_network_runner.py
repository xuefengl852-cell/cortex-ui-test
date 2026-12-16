from __future__ import annotations

import hashlib
import json
import plistlib
import subprocess
from contextlib import ExitStack
from unittest.mock import Mock

import pytest

from scripts import run_email_network_tests as runner


def test_targeted_rerun_names_exact_parameterized_nodes():
    """定向复验按精确参数ID执行；默认仍选择六条完整矩阵。"""
    root = runner.SUITES["offline"][1]
    assert runner.selected_nodes("offline", []) == [root]
    assert runner.selected_nodes("offline", ["verification-password_reset"]) == [
        root + "[verification-password_reset]"
    ]


@pytest.mark.parametrize("cases", (["unknown"], ["email-registration", "email-registration"]))
def test_targeted_rerun_rejects_unknown_or_duplicate_cases(cases):
    """复验不能接受未知或重复节点，避免计划数和实际执行数不一致。"""
    with pytest.raises(ValueError):
        runner.selected_nodes("timeout", cases)


@pytest.mark.parametrize(
    "status,idle",
    (
        ({"sessionId": None, "value": {"ready": True}}, True),
        ({"sessionId": "synthetic-active-session", "value": {"ready": True}}, False),
        ({"value": {"ready": True}}, False),
    ),
)
def test_wda_status_must_explicitly_prove_no_existing_session(status, idle):
    """WDA可响应不代表空闲；有现存会话或缺少会话字段都禁止接管。"""
    if idle:
        runner.ensure_wda_idle(status)
    else:
        with pytest.raises(RuntimeError):
            runner.ensure_wda_idle(status)


def test_junit_counts_failures_and_teardown_errors_once(tmp_path):
    """同例既有调用失败又有收尾错误时只计一个异常，不能被重复计数冲淡。"""
    path = tmp_path / "run.xml"
    path.write_text(
        "<testsuites><testsuite><testcase/><testcase><failure/></testcase>"
        "<testcase><failure/><error/></testcase><testcase><skipped/></testcase>"
        "</testsuite></testsuites>"
    )
    assert runner.junit_counts([path, tmp_path / "not-created.xml"]) == {
        "passed": 1,
        "failed": 1,
        "broken": 1,
        "skipped": 1,
    }


def test_pytest_duplicate_call_and_teardown_testcases_are_one_broken_case(tmp_path):
    """真实JUnit可能分两节点记录同一例的调用失败和收尾错误，必须合并且保留异常。"""
    path = tmp_path / "real-shape.xml"
    path.write_text(
        '<testsuites><testsuite><testcase classname="email" name="reset[verification]">'
        '<failure/></testcase><testcase classname="email" name="reset[verification]">'
        '<error/></testcase><testcase classname="email" name="register[email]"/>'
        '</testsuite></testsuites>'
    )
    assert runner.junit_counts([path]) == {
        "passed": 1, "failed": 0, "broken": 1, "skipped": 0,
    }


@pytest.mark.parametrize(
    "counts,planned,codes,expected",
    (
        ({"passed": 6, "failed": 0, "broken": 0, "skipped": 0}, 6, [0], True),
        ({"passed": 0, "failed": 0, "broken": 0, "skipped": 6}, 6, [0], False),
        ({"passed": 5, "failed": 0, "broken": 0, "skipped": 0}, 6, [0], False),
        ({"passed": 6, "failed": 0, "broken": 0, "skipped": 0}, 6, [2], False),
        ({"passed": 6, "failed": 0, "broken": 0, "skipped": 1}, 6, [0], False),
        ({"passed": 0, "failed": 0, "broken": 0, "skipped": 0}, 6, [], False),
    ),
)
def test_no_green_for_skipped_partial_or_interrupted_ui(counts, planned, codes, expected):
    """跳过、部分执行、停批和多余结果都不能被报告为计划全部通过。"""
    assert runner.ui_suite_complete(counts, planned, codes) is expected


@pytest.mark.parametrize(
    "data,allowed",
    (
        ({"WebDriverAgentRunner": {}, "__xctestrun_metadata__": {}}, True),
        (
            {"TestConfigurations": [{"TestTargets": [{"BlueprintName": "WebDriverAgentRunner"}]}]},
            True,
        ),
        ({"BusinessAppUITests": {}}, False),
        ({"WebDriverAgentRunner": {}, "BusinessAppUITests": {}}, False),
        ({"__xctestrun_metadata__": {}}, False),
    ),
)
def test_only_existing_wda_test_product_can_be_started(tmp_path, data, allowed):
    """启动器只能执行WDA产物，不能误运行会改动业务数据的其他测试目标。"""
    path = tmp_path / "target.xctestrun"
    path.write_bytes(plistlib.dumps(data))
    if allowed:
        assert runner.validate_wda_product(path) == path.resolve()
    else:
        with pytest.raises(RuntimeError):
            runner.validate_wda_product(path)


def test_trusted_product_pointer_rejects_changed_device(tmp_path, monkeypatch):
    """本机已验证产物记录不能自动挪用于另一个设备。"""
    monkeypatch.setattr(runner, "PROJECT_ROOT", tmp_path)
    monkeypatch.delenv("IOS_WDA_XCTESTRUN", raising=False)
    folder = tmp_path / "artifacts"
    folder.mkdir()
    product = folder / "trusted.xctestrun"
    product.write_bytes(plistlib.dumps({"WebDriverAgentRunner": {}}))
    (folder / ".trusted-wda-build.json").write_text(
        json.dumps(
            {
                "xctestrun": str(product),
                "sha256": hashlib.sha256(product.read_bytes()).hexdigest(),
                "device_sha256": hashlib.sha256(b"original-device").hexdigest(),
            }
        )
    )
    with pytest.raises(RuntimeError):
        runner.trusted_product(None, "different-device")


def test_interrupt_waits_for_pytest_cleanup_before_stopping_wda(monkeypatch):
    """第一次中断应保留控制链路等账号收尾，不能先关闭WDA造成恢复失败。"""
    events = []
    process = Mock()
    process.poll.return_value = None
    attempts = iter(("interrupt", "waiting", "completed"))

    def wait(timeout=None):
        """模拟pytest需要一次等待才能完成恢复夹具。"""
        step = next(attempts)
        if step == "interrupt":
            raise KeyboardInterrupt
        if step == "waiting":
            raise subprocess.TimeoutExpired("pytest", 20)
        events.append("pytest_cleanup_completed")
        process.poll.return_value = 0
        return 0

    process.wait.side_effect = wait
    monkeypatch.setattr(runner.subprocess, "Popen", Mock(return_value=process))
    with pytest.raises(KeyboardInterrupt), ExitStack() as stack:
        stack.callback(lambda: events.append("wda_stopped"))
        runner.run_owned_pytest(stack, ["synthetic-pytest"], {}, Mock())
    assert events == ["pytest_cleanup_completed", "wda_stopped"]
    process.kill.assert_not_called()
