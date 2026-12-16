"""串行运行国际版14项应用启停闭环，严格区分真机通过、授权受阻和未执行。"""

from __future__ import annotations

import argparse
import ast
import fcntl
import hashlib
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from time import time
from uuid import uuid4

from mobile_ui.config import PROJECT_ROOT
from scripts.build_issue_chain_report import build_issue_report
from scripts.managed_ui_session import managed_ui_environment
from scripts.run_email_network_tests import (
    junit_counts,
    private_log,
    run_owned_pytest,
    ui_suite_complete,
)
from scripts.select_latest_allure_results import attachment_sources
from tests.settings.global_app.test_global_app_toggle_round_trip import SERVICES

NODE = (
    "tests/settings/global_app/test_global_app_toggle_round_trip.py"
    "::test_global_app_toggle_round_trip"
)
JOURNAL = PROJECT_ROOT / "artifacts/app-toggle-recovery.json"
SOURCES = (
    "mobile_ui/workflows/app_toggle.py",
    "mobile_ui/pages/loona/app_management_page.py",
    "mobile_ui/pages/loona/account_settings_page.py",
    "mobile_ui/pages/loona/settings_menu_page.py",
    "mobile_ui/locators/loona/settings_menu_locators.py",
    "mobile_ui/locators/loona/account_locators.py",
    "mobile_ui/locators/loona/home_locators.py",
    "mobile_ui/pages/loona/home_page.py",
    "mobile_ui/workflows/email_session.py",
    "mobile_ui/workflows/email_registration.py",
    "mobile_ui/workflows/registration_cleanup.py",
    "mobile_ui/pages/loona/registration_page.py",
    "mobile_ui/pages/loona/auth_base_page.py",
    "mobile_ui/core/driver_factory.py",
    "tests/fixtures/data_fixtures.py",
    "tests/fixtures/app_toggle_fixtures.py",
    "tests/conftest.py",
    "mobile_ui/locators/loona/app_management_locators.py",
    "mobile_ui/data/connection_state.py",
    "mobile_ui/data/oauth_catalog.py",
    "mobile_ui/workflows/app_connection.py",
    "mobile_ui/pages/loona/microsoft_authorization_page.py",
    "mobile_ui/pages/loona/zoom_authorization_page.py",
    "mobile_ui/pages/loona/google_authorization_page.py",
    "mobile_ui/locators/loona/google_authorization_locators.py",
    "mobile_ui/pages/loona/slack_authorization_page.py",
    "mobile_ui/pages/loona/notion_authorization_page.py",
    "mobile_ui/locators/loona/slack_authorization_locators.py",
    "mobile_ui/locators/loona/notion_authorization_locators.py",
    "mobile_ui/locators/loona/zoom_authorization_locators.py",
    "mobile_ui/locators/loona/microsoft_authorization_locators.py",
    "mobile_ui/pages/loona/authorization_browser_page.py",
    "tests/hooks/allure_hooks.py",
    "tests/hooks/network_evidence_hooks.py",
    "tests/settings/global_app/test_global_app_toggle_round_trip.py",
    "tests/fixtures/app_connection_fixtures.py",
    "scripts/managed_ui_session.py",
    "scripts/paired_wda_forward.cjs",
    "scripts/run_app_toggle_tests.py",
)


def restored() -> bool:
    """固定恢复文件不存在或明确完成才算收尾成功，损坏记录不能算恢复。"""
    if not JOURNAL.exists():
        return True
    try:
        return json.loads(JOURNAL.read_text())["phase"] == "restored"
    except (OSError, ValueError, KeyError, TypeError):
        return False


def result_service(data: dict) -> str | None:
    """仅解析固定服务参数，不接受任意对象、凭据或未识别的用例名称。"""
    for parameter in data.get("parameters", []):
        if parameter.get("name") != "service":
            continue
        value = parameter.get("value", "")
        try:
            value = ast.literal_eval(value)
        except (ValueError, SyntaxError, TypeError):
            pass
        if isinstance(value, str) and value in SERVICES:
            return value
    return None


def reportable_results(raw: Path, output: Path, log: Path) -> dict:
    """保留原始证据，派生报告排除中断临时结果和缺少完整调用、恢复标记的通过。"""
    output.mkdir(parents=True, exist_ok=False)
    transcript = log.read_text(errors="replace") if log.exists() else ""
    containers = [(path, json.loads(path.read_text())) for path in raw.glob("*-container.json")]
    fixture_errors = {
        child
        for _, container in containers
        if any(
            fixture.get("status") in {"failed", "broken"}
            for phase in ("befores", "afters")
            for fixture in container.get(phase, [])
        )
        for child in container.get("children", [])
    }
    entries, excluded, passes, overrides = [], [], [], []
    for path in raw.glob("*-result.json"):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            excluded.append({"file": path.name, "reason": "invalid_json"})
            continue
        service = result_service(data)
        infrastructure = data.get("fullName") == "app_toggle.infrastructure_admission"
        reason = ""
        if not data.get("uuid") or (not infrastructure and not data.get("historyId")):
            reason = "missing_completed_identity"
        elif data.get("status") not in {"passed", "failed", "broken", "skipped", "unknown"}:
            reason = "missing_result_status"
        elif not infrastructure and data.get("status") == "passed":
            call = transcript.find(f"TOGGLE_CALL_COMPLETED {service}") if service else -1
            restoration = (
                transcript.find(f"TOGGLE_RESTORE_COMPLETED {service}", call) if call >= 0 else -1
            )
            if restoration < 0 and data["uuid"] not in fixture_errors:
                reason = "missing_completed_round_trip_evidence"
        if reason:
            excluded.append(
                {
                    "file": path.name,
                    "service": service,
                    "reported_status": data.get("status"),
                    "reason": reason,
                }
            )
            continue
        if not infrastructure and data["uuid"] in fixture_errors:
            overrides.append(
                {
                    "file": path.name,
                    "service": service,
                    "original_call_status": data["status"],
                    "derived_status": "broken",
                    "reason": "associated_fixture_failed",
                }
            )
            # Allure调用可标为跳过，而独立收尾夹具已报错；派生结果必须保留整体异常。
            data = {
                **data,
                "status": "broken",
                "statusDetails": {
                    **data.get("statusDetails", {}),
                    "message": "前置或收尾夹具未通过，完整闭环未完成；请查看夹具异常记录。",
                },
            }
        entries.append((path, data))
        if not infrastructure and data.get("status") == "passed":
            passes.append(service)
    valid_ids = {data["uuid"] for _, data in entries}
    for path, data in containers:
        children = [value for value in data.get("children", []) if value in valid_ids]
        if children:
            entries.append((path, {**data, "children": children}))
    attachments = set()
    for path, data in entries:
        attachments.update(attachment_sources(data))
        (output / path.name).write_text(json.dumps(data, ensure_ascii=False))
    for source in attachments:
        path = raw / source
        if not path.is_file() or path.is_symlink():
            raise ValueError("报告附件缺失或不可校验，原始证据未修改")
        shutil.copyfile(path, output / source)
    audit = {
        "source": str(raw),
        "included_results": len(valid_ids),
        "verified_pass_services": passes,
        "fixture_failure_overrides": overrides,
        "excluded": excluded,
        "original_results_unchanged": True,
    }
    (output / "evidence-audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2))
    return audit


def matrix(junit: Path, services: list[str]) -> list[dict[str, str]]:
    """按JUnit唯一节点还原每个服务真实状态，没有结果的保留为未执行。"""
    from xml.etree import ElementTree as ET

    states = {service: "unexecuted" for service in services}
    if junit.exists():
        severity = {"unexecuted": -1, "passed": 0, "skipped": 1, "failed": 2, "broken": 3}
        for case in ET.parse(junit).getroot().iter("testcase"):
            name = case.get("name", "")
            if "[" not in name:
                continue
            service = name.rsplit("[", 1)[1].removesuffix("]")
            if service == "Other Mail":
                service = "其他邮箱"
            # pytest默认可能把中文参数编码；此处只解码字面Unicode转义。
            if "\\u" in service:
                import re

                service = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), service)
            if service not in states:
                continue
            value = (
                "broken"
                if case.find("error") is not None
                else "failed"
                if case.find("failure") is not None
                else "skipped"
                if case.find("skipped") is not None
                else "passed"
            )
            states[service] = max((states[service], value), key=severity.__getitem__)
    return [{"service": service, "status": states[service]} for service in services]


def admission_result(raw: Path, reason: str, started: int) -> None:
    """准入失败只记录一项明确的环境异常，不伪造14条业务测试结果。"""
    raw.mkdir(exist_ok=True)
    (raw / f"{uuid4()}-result.json").write_text(
        json.dumps(
            {
                "uuid": str(uuid4()),
                "name": "环境准入失败：应用启停尚未执行",
                "fullName": "app_toggle.infrastructure_admission",
                "status": "broken",
                "statusDetails": {"message": reason},
                "start": started,
                "stop": int(time() * 1000),
                "labels": [
                    {"name": "parentSuite", "value": "应用启停专项"},
                    {"name": "suite", "value": "环境准入（不计作业务用例）"},
                ],
            },
            ensure_ascii=False,
        )
    )


def main() -> int:
    """锁定本专项恢复记录并执行选中服务，最后生成带真实覆盖矩阵的独立报告。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", choices=("USB", "Network", "CoreDevice"), default="USB")
    parser.add_argument("--service", choices=SERVICES, action="append", default=[])
    parser.add_argument(
        "--prepare-bindings", action="store_true", help="允许为未连接服务创建并最终清理专用测试绑定"
    )
    parser.add_argument("--provider-verification-wait-seconds", type=int, default=0)
    parser.add_argument("--account-source", choices=("login", "registration"), default="login")
    parser.add_argument("--verify-reconnect", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.provider_verification_wait_seconds <= 1800:
        parser.error("验证等待时间必须在0–1800秒")
    if (
        args.account_source == "registration" or args.verify_reconnect
    ) and not args.prepare_bindings:
        parser.error("临时账号或断开重连必须同时显式启用 --prepare-bindings")
    services = args.service or list(SERVICES)
    if len(set(services)) != len(services):
        parser.error("服务不能重复指定")
    artifacts = PROJECT_ROOT / "artifacts"
    run = Path(
        tempfile.mkdtemp(prefix="app-toggle-" + datetime.now().strftime("%Y%m%d-"), dir=artifacts)
    )
    (artifacts / ".latest-app-toggle-run").write_text(str(run))
    print("本轮目录：" + str(run), flush=True)
    source_hashes = {}
    for name in SOURCES:
        source = PROJECT_ROOT / name
        source_hashes[name] = hashlib.sha256(source.read_bytes()).hexdigest()
        target = run / "source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    (run / "source-sha256.json").write_text(json.dumps(source_hashes, indent=2))
    raw, junit = run / "ui-results", run / "ui-junit.xml"
    codes, safe_reason, error_type, admission_ok = [], "", "", False
    started = int(time() * 1000)
    try:
        with ExitStack() as stack:
            descriptor = os.open(artifacts / ".app-toggle.lock", os.O_CREAT | os.O_RDWR, 0o600)
            lock = stack.enter_context(os.fdopen(descriptor, "r+"))
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            # 整个pytest收尾期间控制链路仍保持，不提前停止WDA。
            runtime = run / "runtime"
            runtime.mkdir(mode=0o700)
            env = stack.enter_context(managed_ui_environment(runtime, transport=args.transport))
            env["LOONA_NETWORK_RUN"] = str(run)
            command = [
                sys.executable,
                "-m",
                "pytest",
                *[f"{NODE}[{'Other Mail' if s == '其他邮箱' else s}]" for s in services],
                "-q",
                "-s",
                "-n",
                "0",
                "-p",
                "tests.hooks.network_evidence_hooks",
                "--safe-ui-screenshots",
                "--alluredir",
                str(raw),
                "--junitxml",
                str(junit),
                "--provider-verification-wait-seconds",
                str(args.provider_verification_wait_seconds),
                "--toggle-account-source",
                args.account_source,
            ]
            if args.verify_reconnect:
                command.append("--toggle-reconnect-owned")
            if args.prepare_bindings:
                for service in services:
                    command.extend(["--authorize-service", service])
            admission_ok = True
            print(f"准入通过，串行执行{len(services)}项启停闭环。", flush=True)
            with private_log(stack, run / "pytest-private.log") as log:
                codes.append(run_owned_pytest(stack, command, env, log))
    except (Exception, KeyboardInterrupt) as error:
        error_type = type(error).__name__
        safe_reason = str(error) if type(error) is RuntimeError else f"运行中断：{error_type}"
        if not admission_ok:
            admission_result(raw, safe_reason, started)
    junit_summary = junit_counts([junit])
    report_input = run / "report-input"
    evidence = reportable_results(raw, report_input, run / "pytest-private.log")
    coverage = matrix(junit, services)
    for row in coverage:
        if row["status"] == "passed" and row["service"] not in evidence["verified_pass_services"]:
            row["status"] = "incomplete"
    counts = {
        status: sum(row["status"] == status for row in coverage)
        for status in ("passed", "failed", "broken", "skipped", "incomplete")
    }
    complete = bool(
        admission_ok
        and not error_type
        and restored()
        and ui_suite_complete(counts, len(services), codes)
    )
    summary = {
        "planned_ui_cases": len(services),
        "counts": counts,
        "junit_counts": junit_summary,
        "evidence_audit": evidence,
        "counts_source": (
            "JUnit唯一业务用例；调用异常计入failed，Allure按异常类型可能显示broken；"
            "通过还须完整调用和恢复标记；环境准入项不计入业务覆盖"
        ),
        "matrix": coverage,
        "unexecuted": sum(row["status"] == "unexecuted" for row in coverage),
        "transport": args.transport,
        "binding_preparation_allowed": args.prepare_bindings,
        "account_source": args.account_source,
        "owned_reconnect_requested": args.verify_reconnect,
        "admission_ok": admission_ok,
        "baseline_restored": restored(),
        "complete": complete,
        "all_services_complete": complete and set(services) == set(SERVICES),
        "error_type": error_type,
        "reason": safe_reason,
        "pytest_exit_codes": codes,
    }
    config = run / "allure.config.mjs"
    config.write_text(
        'export default {plugins:{awesome:{options:{singleFile:true,reportLanguage:"zh"}}}};\n'
    )
    allure = shutil.which("allure") or str(Path.home() / ".local/bin/allure")
    if any(report_input.glob("*-result.json")):
        with (run / "report-generation.log").open("w") as log:
            subprocess.run(
                [
                    allure,
                    "generate",
                    str(report_input),
                    "-o",
                    str(run / "report"),
                    "--config",
                    str(config),
                ],
                cwd=PROJECT_ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,
                timeout=120,
            )
    summary["report_generated"] = (run / "report/index.html").is_file()
    if summary["report_generated"]:
        try:
            summary["issue_chain_records"] = build_issue_report(run / "report")
        except (OSError, ValueError) as error:
            summary["issue_chain_report_error"] = type(error).__name__
    summary["complete"] = complete and summary["report_generated"]
    summary["all_services_complete"] = summary["complete"] and set(services) == set(SERVICES)
    (run / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    report_link = (
        '<p><a href="report/index.html">打开Allure</a></p>'
        if summary["report_generated"]
        else "<p>本轮没有可纳入Allure的完整结果，请查看证据排除记录。</p>"
    )
    if "issue_chain_records" in summary:
        report_link += '<p><a href="report/issue-chains.html">查看问题链路</a></p>'
    (run / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>应用管理启停验收</title>'
        "<h1>应用管理启停验收</h1><p>只有14项全部真机通过且恢复原始状态，才算全量闭环。</p>"
        + report_link
        + "<pre>"
        + html.escape(json.dumps(summary, ensure_ascii=False, indent=2))
        + "</pre>"
    )
    print("结果：" + str(run / "index.html"), flush=True)
    return 0 if summary["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
