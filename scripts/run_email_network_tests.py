"""管理USB独立控制和已有可信WDA，串行执行邮箱断网／明确超时并生成Allure。"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import plistlib
import shutil
import signal
import subprocess
import sys
import tempfile
import urllib.request
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from time import monotonic, sleep
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from mobile_ui.config import PROJECT_ROOT, load_settings
from mobile_ui.core.appium_server import AppiumServerManager
from mobile_ui.core.device_admission import physical_ios_lock_state
from mobile_ui.core.wifi_outage import device_is_wired
from scripts.build_issue_chain_report import build_issue_report

NODE = "tests/auth/global_app/test_global_email_resilience_ui.py::"
SUITES = {
    "offline": ("wifi_off", NODE + "test_global_auth_network_timeout_and_recovery"),
    "timeout": ("ios_nlc", NODE + "test_global_auth_explicit_timeout_and_recovery"),
}
CASES = tuple(
    f"{stage}-{flow}"
    for stage in ("email", "verification", "password")
    for flow in ("registration", "password_reset")
)


def selected_nodes(mode: str, cases: list[str]) -> list[str]:
    """只按固定矩阵选择复验节点，不用宽泛关键字意外少跑其他参数。"""
    if any(case not in CASES for case in cases) or len(cases) != len(set(cases)):
        raise ValueError("未知或重复的网络复验用例")
    node = SUITES[mode][1]
    return [f"{node}[{case}]" for case in cases] if cases else [node]


def read_json_url(url: str, timeout: float = 3):
    """只读取本机控制服务，不使用系统代理，不输出包含设备信息的原始响应。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as response:
        return json.load(response)


def ready(url: str) -> bool:
    """以实际WDA状态确认可用，不把本地转发端口已监听当成设备就绪。"""
    try:
        return read_json_url(url + "/status").get("value", {}).get("ready") is True
    except (OSError, ValueError, AttributeError):
        return False


def ensure_wda_idle(status: dict) -> None:
    """依据WDA标准状态响应的顶层会话字段确认目标空闲，不查询不存在的旧路由。"""
    if "sessionId" not in status or status["sessionId"] is not None:
        raise RuntimeError("目标WDA已有会话或未提供可校验状态，未接管其他控制任务")


def validate_wda_product(path: Path) -> Path:
    """只接受已构建的WDA运行描述，禁止误运行其他App的测试目标。"""
    data = plistlib.loads(path.read_bytes())
    if "TestConfigurations" in data:
        targets = [
            t.get("BlueprintName")
            for c in data["TestConfigurations"]
            for t in c.get("TestTargets", [])
        ]
    else:
        targets = [name for name in data if not name.startswith("__")]
    if not targets or any(name != "WebDriverAgentRunner" for name in targets):
        raise RuntimeError("运行描述不是仅包含WebDriverAgentRunner的可信构建产物")
    return path.resolve()


def trusted_product(explicit: Path | None, device: str) -> Path:
    """优先使用显式已有构建，否则验证本机记录的设备和产物摘要，不重新签名。"""
    configured = explicit or os.getenv("IOS_WDA_XCTESTRUN")
    if configured:
        return validate_wda_product(Path(configured))
    pointer = PROJECT_ROOT / "artifacts/.trusted-wda-build.json"
    data = json.loads(pointer.read_text())
    path = Path(data["xctestrun"])
    if (
        data["device_sha256"] != hashlib.sha256(device.encode()).hexdigest()
        or data["sha256"] != hashlib.sha256(path.read_bytes()).hexdigest()
    ):
        raise RuntimeError("已验证WDA产物或目标设备发生变化，未重建或改签名")
    return validate_wda_product(path)


def private_log(stack: ExitStack, path: Path):
    """创建仅当前用户可读的控制服务日志，不将签名或设备明细放入公开报告。"""
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    return stack.enter_context(os.fdopen(descriptor, "w"))


def stop_owned(process: subprocess.Popen, interrupt: bool = False) -> None:
    """只结束本脚本持有的子进程，不终止复用的服务、用户隧道或其他设备任务。"""
    if process.poll() is not None:
        return
    process.send_signal(signal.SIGINT if interrupt else signal.SIGTERM)
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def run_owned_pytest(stack: ExitStack, command: list[str], env: dict[str, str], log) -> int:
    """用户中断时先让pytest完成恢复夹具，再释放USB和WDA，防止提前切断清理链路。"""
    process = subprocess.Popen(
        command, cwd=PROJECT_ROOT, env=env, stdout=log, stderr=subprocess.STDOUT
    )
    stack.callback(stop_owned, process, True)
    try:
        return process.wait()
    except KeyboardInterrupt:
        process.send_signal(signal.SIGINT)
        while process.poll() is None:
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                print("等待测试完成账号和网络收尾，保留USB/WDA控制。", flush=True)
        raise


def junit_counts(paths: list[Path]) -> dict[str, int]:
    """合并pytest为调用和收尾分别写出的同名testcase，按最严重结果每例只计一次。"""
    counts = {"passed": 0, "failed": 0, "broken": 0, "skipped": 0}
    cases = {}
    severity = {"passed": 0, "skipped": 1, "failed": 2, "broken": 3}
    for path in paths:
        if not path.exists():
            continue
        for index, case in enumerate(ET.parse(path).getroot().iter("testcase")):
            status = (
                "broken"
                if case.find("error") is not None
                else "failed"
                if case.find("failure") is not None
                else "skipped"
                if case.find("skipped") is not None
                else "passed"
            )
            # pytest在call失败且teardown报错时生成两个同名节点，不能算两条用例。
            identity = (
                str(path.resolve()),
                case.get("classname", ""),
                case.get("name") or ("unnamed", index),
            )
            previous = cases.get(identity, "passed")
            cases[identity] = max((previous, status), key=severity.__getitem__)
    for status in cases.values():
        counts[status] += 1
    return counts


def network_restored(env: dict[str, str]) -> bool:
    """两个后端的原恢复文件都必须已完成；不能换新文件绕过遗留义务。"""
    for name in ("LOONA_NETWORK_FAULT_STATE", "LOONA_NLC_FAULT_STATE"):
        path = Path(env[name])
        if path.exists():
            try:
                if json.loads(path.read_text()).get("phase") != "restored":
                    return False
            except (OSError, ValueError, AttributeError):
                return False
    return True


def ui_suite_complete(counts: dict[str, int], planned: int, codes: list[int]) -> bool:
    """只有全部计划用例真正通过才算完成，部分执行、跳过或收尾异常都不能全绿。"""
    return bool(
        planned > 0
        and codes
        and all(code == 0 for code in codes)
        and counts["passed"] == planned
        and sum(counts.values()) == planned
    )


def main() -> int:
    """复用既有可信WDA或无构建启动它，执行指定矩阵，按实际结果返回非全绿状态。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("all", "offline", "timeout"), default="all")
    parser.add_argument("--xctestrun", type=Path)
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--admission-only", action="store_true")
    parser.add_argument("--case", action="append", choices=CASES, default=[])
    args = parser.parse_args()
    settings = load_settings()
    if (
        settings.ios.bundle_id != "com.keyirobot.loona-dm"
        or not settings.ios.udid
        or not settings.ios.no_reset
        or settings.ios.app
    ):
        raise RuntimeError("只运行已配置的国际版真机")
    server_url = urlsplit(settings.appium.server_url)
    if (
        server_url.hostname not in {"localhost", "127.0.0.1"}
        or server_url.port != 4723
        or server_url.path not in {"", "/"}
    ):
        raise RuntimeError("此脚本只管理本机4723端口的Appium，不向远程服务发送USB地址")
    if args.run_dir:
        run = args.run_dir.resolve()
        run.mkdir(parents=True, exist_ok=False)
    else:
        root = PROJECT_ROOT / "artifacts"
        root.mkdir(exist_ok=True)
        run = Path(
            tempfile.mkdtemp(prefix=datetime.now().strftime("email-network-%Y%m%d-"), dir=root)
        )
    modes = ["offline", "timeout"] if args.mode == "all" else [args.mode]
    planned = 0 if args.admission_only else (len(args.case) or 6) * len(modes)
    env = os.environ.copy()
    env.update(NO_PROXY="*", no_proxy="*", IOS_USE_PREINSTALLED_WDA="false")
    env["LOONA_NETWORK_RUN"] = str(run)
    snapshot = run / "executed-source"
    hashes = {}
    for name in (
        "scripts/run_email_network_tests.py",
        "scripts/usb_wda_forward.cjs",
        "mobile_ui/core/wifi_outage.py",
        "mobile_ui/core/network_conditioner.py",
        "mobile_ui/core/auth_banner.py",
        "mobile_ui/core/auth_faults.py",
        "mobile_ui/core/driver_factory.py",
        "scripts/recognize_auth_banner.swift",
        "scripts/recognize_cellular_notice.swift",
        "mobile_ui/workflows/email_resilience.py",
        "mobile_ui/workflows/email_registration.py",
        "mobile_ui/workflows/email_session.py",
        "mobile_ui/workflows/password_reset.py",
        "mobile_ui/pages/loona/auth_base_page.py",
        "mobile_ui/pages/loona/email_login_page.py",
        "mobile_ui/pages/loona/password_reset_page.py",
        "mobile_ui/pages/loona/registration_page.py",
        "mobile_ui/pages/base_page.py",
        "mobile_ui/pages/system/network_settings_page.py",
        "mobile_ui/pages/system/network_conditioner_page.py",
        "tests/fixtures/email_auth_fixtures.py",
        "tests/auth/global_app/test_global_email_resilience_ui.py",
        "tests/hooks/network_evidence_hooks.py",
    ):
        source = PROJECT_ROOT / name
        hashes[name] = hashlib.sha256(source.read_bytes()).hexdigest()
        target = snapshot / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    (run / "source-sha256.json").write_text(json.dumps(hashes, indent=2))
    env.setdefault(
        "LOONA_NETWORK_FAULT_STATE", str(PROJECT_ROOT / "artifacts/network-radio-recovery.json")
    )
    env.setdefault(
        "LOONA_NLC_FAULT_STATE", str(PROJECT_ROOT / "artifacts/network-conditioner-recovery.json")
    )
    xmls, results, exit_codes = [], [], []
    phase, admission_ok, error_type, safe_reason = "admission", False, "", ""
    try:
        with ExitStack() as stack:
            if not network_restored(env) or not device_is_wired(settings.ios.udid):
                raise RuntimeError("网络遗留义务未恢复或当前手机不是有线连接")
            if physical_ios_lock_state(settings.ios.udid) == "locked":
                raise RuntimeError("手机当前锁定，未启动新UI会话；请在手机解锁后重试")
            server = AppiumServerManager(settings.appium)
            server.start()
            stack.callback(server.stop)
            if server._process is None:  # 已复用服务的进程不属于本启动器。
                try:
                    sessions = read_json_url(
                        settings.appium.server_url.rstrip("/") + "/appium/sessions"
                    )["value"]
                except (OSError, ValueError, KeyError):
                    raise RuntimeError(
                        "现有Appium未开放只读会话查询，无法确认空闲；未接管该服务"
                    ) from None
                if not isinstance(sessions, list) or sessions:
                    raise RuntimeError("Appium已有会话或无法确认空闲，未接管他人测试")
            node = shutil.which("node") or str(Path.home() / ".local/bin/node")
            driver_package = (
                (
                    Path(env.get("APPIUM_HOME", str(Path.home() / ".appium")))
                    / "node_modules/appium-xcuitest-driver/package.json"
                )
                .expanduser()
                .resolve()
            )
            if not driver_package.is_file():
                raise RuntimeError("未找到已安装的XCUITest驱动")
            port_file = run / "usb-port.txt"
            env.update(
                LOONA_DEVICE_ID=settings.ios.udid,
                LOONA_PORT_FILE=str(port_file),
                LOONA_APPIUM_DRIVER_PACKAGE=str(driver_package),
            )
            phase = "usb_forward"
            forward = subprocess.Popen(
                [node, str(PROJECT_ROOT / "scripts/usb_wda_forward.cjs")],
                env=env,
                stdout=private_log(stack, run / "usb-private.log"),
                stderr=subprocess.STDOUT,
            )
            stack.callback(stop_owned, forward)
            deadline = monotonic() + 15
            while not port_file.exists() and monotonic() < deadline and forward.poll() is None:
                sleep(0.2)
            url = "http://127.0.0.1:" + port_file.read_text().strip()
            phase = "wda_start"
            if not ready(url):
                product = trusted_product(args.xctestrun, settings.ios.udid)
                wda = subprocess.Popen(
                    [
                        "/usr/bin/xcodebuild",
                        "test-without-building",
                        "-xctestrun",
                        str(product),
                        "-destination",
                        "id=" + settings.ios.udid,
                        "-resultBundlePath",
                        str(run / "WDA.xcresult"),
                        "-test-timeouts-enabled",
                        "NO",
                    ],
                    cwd=PROJECT_ROOT,
                    env=env,
                    stdout=private_log(stack, run / "wda-private.log"),
                    stderr=subprocess.STDOUT,
                )
                stack.callback(stop_owned, wda, True)
                deadline = monotonic() + 150
                while monotonic() < deadline and wda.poll() is None and not ready(url):
                    sleep(0.5)
                if not ready(url):
                    raise RuntimeError("既有可信WDA未能启动；未重新构建、安装新证书或索要密码")
            ensure_wda_idle(read_json_url(url + "/status"))
            env["IOS_WEB_DRIVER_AGENT_URL"] = url
            admission_ok = True
            print("USB独立控制和WDA准入通过。", flush=True)
            if not args.admission_only:
                for mode in modes:
                    phase = mode
                    backend, _ = SUITES[mode]
                    nodes = selected_nodes(mode, args.case)
                    env["LOONA_NETWORK_FAULT_MODE"] = backend
                    raw, junit = run / (mode + "-results"), run / (mode + "-junit.xml")
                    print(f"开始{mode} {len(args.case) or 6}条真机用例。", flush=True)
                    with private_log(stack, run / (mode + "-private.log")) as log:
                        code = run_owned_pytest(
                            stack,
                            [
                                sys.executable,
                                "-m",
                                "pytest",
                                *nodes,
                                "-q",
                                "-s",
                                "-p",
                                "tests.hooks.network_evidence_hooks",
                                "--safe-ui-screenshots",
                                "--alluredir",
                                str(raw),
                                "--junitxml",
                                str(junit),
                            ],
                            env,
                            log,
                        )
                    xmls.append(junit)
                    results.append(raw)
                    exit_codes.append(code)
                    if code not in {0, 1} or not network_restored(env):
                        break
    except (Exception, KeyboardInterrupt) as error:
        error_type = type(error).__name__
        if type(error) is RuntimeError:
            safe_reason = str(error)
    try:
        counts = junit_counts(xmls)
    except (OSError, ET.ParseError):
        error_type = error_type or "JUnitParseError"
        counts = {"passed": 0, "failed": 0, "broken": 0, "skipped": 0}
    executed = sum(counts.values())
    complete = (
        admission_ok
        and not error_type
        and network_restored(env)
        and (args.admission_only or ui_suite_complete(counts, planned, exit_codes))
    )
    summary = {
        "mode": args.mode,
        "admission_only": args.admission_only,
        "selected_cases": args.case or list(CASES),
        "planned_ui_cases": planned,
        "counts": counts,
        "counts_source": (
            "JUnit唯一用例：failed为调用失败，broken为前置或收尾错误；"
            "Allure按异常类型独立分类"
        ),
        "unexecuted": max(0, planned - executed),
        "complete": complete,
        "last_phase": phase,
        "error_type": error_type,
        "reason": safe_reason,
        "pytest_exit_codes": exit_codes,
        "network_restored": network_restored(env),
    }
    summary["ui_complete"] = complete
    config = run / "allure.config.mjs"
    config.write_text(
        'export default {plugins:{awesome:{options:{singleFile:true,reportLanguage:"zh"}}}};\n'
    )
    allure = shutil.which("allure") or str(Path.home() / ".local/bin/allure")
    if any(list(raw.glob("*-result.json")) for raw in results):
        try:
            with (run / "report-generation.log").open("w") as log:
                subprocess.run(
                    [
                        allure,
                        "generate",
                        *map(str, results),
                        "-o",
                        str(run / "report"),
                        "--config",
                        str(config),
                    ],
                    cwd=PROJECT_ROOT,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=False,
                )
        except OSError as error:
            summary["report_error_type"] = type(error).__name__
    generated = (run / "report/index.html").exists()
    summary["report_generated"] = generated
    if generated:
        try:
            summary["issue_chain_records"] = build_issue_report(run / "report")
        except (OSError, ValueError) as error:
            summary["issue_chain_report_error"] = type(error).__name__
    complete = complete and (args.admission_only or generated)
    summary["complete"] = complete
    (run / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    link = (
        '<p><a href="report/index.html">打开Allure报告</a></p>'
        if (run / "report/index.html").exists()
        else ""
    )
    if "issue_chain_records" in summary:
        link += '<p><a href="report/issue-chains.html">查看问题链路</a></p>'
    (run / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>邮箱网络验收</title>'
        "<h1>邮箱网络验收</h1><pre>"
        + html.escape(json.dumps(summary, ensure_ascii=False, indent=2))
        + "</pre>"
        + link
    )
    print("结果：" + str(run / "index.html"), flush=True)
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
