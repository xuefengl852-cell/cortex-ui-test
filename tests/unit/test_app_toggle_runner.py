from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from scripts.managed_ui_session import (
    coredevice_wda_url,
    ensure_paired_transport,
    wda_startup_failure_reason,
)
from scripts.run_app_toggle_tests import matrix


@pytest.mark.parametrize("transport", ("USB", "Network"))
def test_paired_admission_queries_exact_device_and_selected_transport(monkeypatch, transport):
    """准入查询与正式转发共用同一实现，只接受指定手机的唯一所选通道。"""

    def run(command, **kwargs):
        assert command[-1] == "--probe"
        assert command[-2].endswith("/scripts/paired_wda_forward.cjs")
        assert kwargs["env"]["LOONA_DEVICE_ID"] == "configured-test-device"
        assert kwargs["env"]["LOONA_WDA_TRANSPORT"] == transport
        return SimpleNamespace(
            returncode=0, stdout=json.dumps({"transport": transport, "selected_count": 1})
        )

    monkeypatch.setattr("scripts.managed_ui_session.subprocess.run", run)
    ensure_paired_transport("configured-test-device", transport)


@pytest.mark.parametrize(
    "proof",
    [
        {"transport": "Network", "selected_count": 1},
        {"transport": "USB", "selected_count": 0},
        {"transport": "USB", "selected_count": 2},
        {"transport": "USB", "selected_count": True},
        {"transport": "USB", "selected_count": "1"},
        [],
        None,
    ],
)
def test_usb_admission_never_accepts_network_ambiguous_or_invalid_proof(monkeypatch, proof):
    """拒绝无线替代、重复目标及无效结果，不能用插线反馈跳过实际USB通道核验。"""
    monkeypatch.setattr(
        "scripts.managed_ui_session.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=json.dumps(proof)),
    )
    with pytest.raises(RuntimeError, match="唯一USB调试通道"):
        ensure_paired_transport("configured-test-device", "USB")


def test_transport_probe_failure_does_not_expose_process_output(monkeypatch):
    """诊断失败只报告通道状态，原始进程输出中的设备标识和账号不得进入公开异常。"""
    monkeypatch.setattr(
        "scripts.managed_ui_session.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=2, stdout="private-target private-user@example.invalid"
        ),
    )
    with pytest.raises(RuntimeError) as error:
        ensure_paired_transport("private-target", "USB")
    assert "private-target" not in str(error.value)
    assert "@" not in str(error.value)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Timed out while enabling automation mode.", "XCTest启用UI自动化模式超时"),
        ("Developer App Certificate is not trusted", "iOS拒绝WDA开发者证书信任"),
        ("Exiting due to IDE disconnection.", "XCTest与IDE控制通道断开"),
        (
            "Developer App Certificate is not trusted\nExiting due to IDE disconnection.",
            "XCTest与IDE控制通道断开",
        ),
        (
            "Developer App Certificate is not trusted\nTimed out while enabling automation mode.",
            "XCTest启用UI自动化模式超时",
        ),
        ("unexpected failure for private-account@example.invalid", "原可信WDA启动未通过"),
    ],
)
def test_startup_diagnosis_uses_latest_known_error_without_private_log(tmp_path, message, expected):
    """系统授权超时与证书拒绝分别提示，未知日志及账号信息不得直接进入公开报告。"""
    log = tmp_path / "wda-private.log"
    log.write_text(message)
    reason = wda_startup_failure_reason(log)
    assert reason.startswith(expected)
    assert "@" not in reason


def test_startup_diagnosis_without_log_does_not_invent_trust_failure(tmp_path):
    """没有启动日志时仅报告启动未通过，不能猜测需要重新信任证书。"""
    assert wda_startup_failure_reason(tmp_path / "absent").startswith("原可信WDA启动未通过")


def test_matrix_keeps_teardown_failure_and_unexecuted_targets(tmp_path):
    """调用通过但恢复异常只能记为broken；缺失结果不得补成通过。"""
    path = tmp_path / "junit.xml"
    path.write_text("""<testsuites><testsuite>
      <testcase name="test_global_app_toggle_round_trip[Slack]"/>
      <testcase name="test_global_app_toggle_round_trip[Slack]"><error/></testcase>
      <testcase name="test_global_app_toggle_round_trip[Other Mail]"><skipped/></testcase>
    </testsuite></testsuites>""")
    assert matrix(path, ["Slack", "其他邮箱", "Notion"]) == [
        {"service": "Slack", "status": "broken"},
        {"service": "其他邮箱", "status": "skipped"},
        {"service": "Notion", "status": "unexecuted"},
    ]


@pytest.mark.parametrize(
    "changes",
    [
        {"pairingState": "unpaired"},
        {"tunnelState": "disconnected"},
        {"tunnelIPAddress": "127.0.0.1"},
        {"tunnelIPAddress": "8.8.8.8"},
        {"tunnelIPAddress": "::"},
    ],
)
def test_coredevice_requires_paired_connected_private_target(monkeypatch, changes):
    """系统隧道未配对、未连接或地址不可信时拒绝接管，不猜其他设备地址。"""
    properties = {
        "pairingState": "paired",
        "tunnelState": "connected",
        "tunnelIPAddress": "fd13:1::1",
        **changes,
    }

    def run(command, **kwargs):
        assert command[command.index("--device") + 1] == "configured-test-target"
        output = command[command.index("--json-output") + 1]
        with open(output, "w") as stream:
            json.dump({"result": {"connectionProperties": properties}}, stream)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("scripts.managed_ui_session.subprocess.run", run)
    with pytest.raises(RuntimeError):
        coredevice_wda_url("configured-test-target")


def test_coredevice_uses_only_exact_target_system_tunnel(monkeypatch):
    """IPv6地址来自指定手机的系统查询，形成正确URL，不扫描或改动其他隧道。"""
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        assert command[command.index("--device") + 1] == "configured-test-target"
        with open(command[command.index("--json-output") + 1], "w") as stream:
            json.dump(
                {
                    "result": {
                        "connectionProperties": {
                            "pairingState": "paired",
                            "tunnelState": "connected",
                            "tunnelIPAddress": "fd13:1::1",
                        }
                    }
                },
                stream,
            )
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("scripts.managed_ui_session.subprocess.run", run)
    assert coredevice_wda_url("configured-test-target") == "http://[fd13:1::1]:8100"
    assert len(calls) == 1


def test_interrupted_allure_temporary_pass_is_not_presented_as_ui_success(tmp_path):
    """中断时Allure临时标记passed但没有完整身份，派生报告必须排除且原件不改。"""
    from scripts.run_app_toggle_tests import reportable_results

    raw = tmp_path / "raw"
    raw.mkdir()
    result = {
        "uuid": "interrupted",
        "status": "passed",
        "parameters": [{"name": "service", "value": "'Slack'"}],
    }
    original = raw / "interrupted-result.json"
    original.write_text(json.dumps(result))
    saved = original.read_bytes()
    log = tmp_path / "run.log"
    log.write_text("TOGGLE_CASE_START Slack\n")
    output = tmp_path / "report-input"
    audit = reportable_results(raw, output, log)
    assert audit["verified_pass_services"] == []
    assert audit["included_results"] == 0
    assert not list(output.glob("*-result.json"))
    assert original.read_bytes() == saved
    assert audit["excluded"][0]["reason"] == "missing_completed_identity"


def test_report_pass_requires_restoration_after_completion_and_keeps_attachments(tmp_path):
    """旧恢复记录不能充当本次收尾；完整调用后恢复成功才纳入通过及其夹具附件。"""
    from scripts.run_app_toggle_tests import reportable_results

    raw = tmp_path / "raw"
    raw.mkdir()
    result = {
        "uuid": "complete",
        "historyId": "fixed-history",
        "status": "passed",
        "parameters": [{"name": "service", "value": "'Slack'"}],
    }
    (raw / "complete-result.json").write_text(json.dumps(result))
    container = {
        "uuid": "fixture",
        "children": ["complete", "unrelated"],
        "afters": [{"attachments": [{"source": "proof.txt", "type": "text/plain"}]}],
    }
    (raw / "fixture-container.json").write_text(json.dumps(container))
    (raw / "proof.txt").write_text("public fixture evidence")
    log = tmp_path / "run.log"
    log.write_text("TOGGLE_RESTORE_COMPLETED Slack\nTOGGLE_CALL_COMPLETED Slack\n")
    audit = reportable_results(raw, tmp_path / "incomplete", log)
    assert audit["verified_pass_services"] == []
    log.write_text("TOGGLE_CALL_COMPLETED Slack\nTOGGLE_RESTORE_COMPLETED Slack\n")
    output = tmp_path / "verified"
    audit = reportable_results(raw, output, log)
    assert audit["verified_pass_services"] == ["Slack"]
    assert json.loads((output / "fixture-container.json").read_text())["children"] == ["complete"]
    assert (output / "proof.txt").read_text() == "public fixture evidence"
    assert (
        json.loads((raw / "fixture-container.json").read_text())["children"]
        == container["children"]
    )


@pytest.mark.parametrize("call_status", ("passed", "skipped"))
def test_report_marks_failed_recovery_as_broken_without_altering_original(tmp_path, call_status):
    """业务调用通过或跳过但收尾失败时，报告整体记异常并保留原始结果字节。"""
    from scripts.run_app_toggle_tests import reportable_results

    raw = tmp_path / "raw"
    raw.mkdir()
    original = raw / "case-result.json"
    original.write_text(
        json.dumps(
            {
                "uuid": "case",
                "historyId": "fixed-history",
                "status": call_status,
                "parameters": [{"name": "service", "value": "'Slack'"}],
            }
        )
    )
    saved = original.read_bytes()
    (raw / "recovery-container.json").write_text(
        json.dumps(
            {
                "uuid": "recovery",
                "children": ["case"],
                "afters": [{"name": "toggle_workflow", "status": "broken"}],
            }
        )
    )
    log = tmp_path / "run.log"
    log.write_text("TOGGLE_CALL_COMPLETED Slack\nTOGGLE_RESTORE_START Slack\n")
    output = tmp_path / "report-input"
    audit = reportable_results(raw, output, log)
    assert json.loads((output / original.name).read_text())["status"] == "broken"
    assert audit["verified_pass_services"] == []
    assert audit["included_results"] == 1
    assert audit["fixture_failure_overrides"][0]["original_call_status"] == call_status
    assert original.read_bytes() == saved
