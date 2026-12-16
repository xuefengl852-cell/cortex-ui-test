"""Build a problem-chain index from the cases displayed by an Allure Awesome report."""

from __future__ import annotations

import argparse
import ast
import base64
import html
import json
import re
import tempfile
from collections import Counter
from pathlib import Path

from mobile_ui.config import PROJECT_ROOT
from mobile_ui.data.oauth_catalog import APPLICATION_SERVICE_NAMES

STATUS = {
    "failed": "失败",
    "broken": "异常",
    "skipped": "跳过",
    "unknown": "未知",
}
PHASE = {"setup": "前置", "call": "执行", "teardown": "收尾"}
PHASE_STEPS = {"setup": "setup", "call": "steps", "teardown": "teardown"}
MODULE_NAMES = {
    "auth": "认证",
    "profile": "账号、头像与通知",
    "settings": "设置",
    "onboarding": "产品使用引导",
    "smoke": "冒烟",
    "integration": "接口回归",
}
FIXTURE_NAMES = {
    "driver": "真机控制会话",
    "global_auth_home_page": "认证欢迎页恢复",
    "global_settings_menu_page": "设置页与登录态",
    "registration_cleanup_guard": "临时账号清理",
    "disposable_profile_session": "临时资料账号",
    "email_verification_context": "注册／改密账号收尾",
    "toggle_workflow": "应用绑定与启停状态恢复",
    "connection_account": "专用服务账号与授权",
    "binding_api_lease": "测试绑定与租约",
}
PARAMETERS = {
    "flow_kind": {"registration": "注册", "password_reset": "改密"},
    "auth_stage": {"email": "邮箱阶段", "verification": "验证码阶段", "password": "密码阶段"},
    "interruption": {"background": "切后台", "terminate": "杀进程"},
    "side": {"before": "到期前", "after": "到期后"},
    "third_party_auth_case": {"apple": "Apple", "google": "Google"},
}
SERVICE_PARAMETERS = {"connection_account", "service", "binding_service"}
SERVICE_NAMES = frozenset((*APPLICATION_SERVICE_NAMES, "Other Mail"))
ROUTES = (
    ("app_toggle", "应用管理", "设置 → 应用管理 → 核验或建立绑定 → 停用／启用 → 重启 → 恢复"),
    ("app_binding", "应用管理", "设置 → 应用管理 → 提供商授权 → 回调 → 断开重连 → 清理"),
    ("prepared_binding", "应用管理", "测试接口准备 → 应用管理 → 验证绑定与恢复"),
    ("app_connection", "应用管理", "设置 → 应用管理 → 打开授权入口 → 取消并回到目录"),
    ("third_party", "第三方登录", "欢迎页 → 提供商认证 → Loona 回调 → 核验身份与重启"),
    ("apple_login_can_be_cancelled", "第三方登录", "欢迎页 → Apple 认证 → 取消 → 邮箱入口"),
    ("auth_entries_are_visible", "认证", "启动 Loona → 欢迎页 → 核对正式认证入口"),
    ("email_resilience", "邮箱异常恢复", "邮箱认证 → 目标表单 → 注入故障或中断 → 继续认证 → 恢复"),
    ("email_code", "邮箱规则", "邮箱认证 → 发码 → 提交验证码 → 核验到期规则"),
    ("email_lock", "邮箱规则", "邮箱登录 → 连续错密 → 锁定 → 解锁后重登 → 清理"),
    ("email_auth_closure", "邮箱认证", "欢迎页 → 邮箱认证 → 输入校验／验码 → 验证结果"),
    ("password_reset", "邮箱认证", "邮箱登录 → 忘记密码 → 收码改密 → 恢复原密码"),
    ("personal_profile", "个人档案", "设置 → 个人档案 → 编辑或保存 → 重启／退出"),
    ("avatar", "头像", "账号信息 → 头像 → 相机或相册 → 保存或返回"),
    ("device_settings", "设备设置", "设置 → 设备设置 → 自动唤醒"),
    ("screen_mirroring", "电脑同屏", "设置 → 电脑同屏 → 功能介绍 → 二维码入口"),
    ("system_settings", "系统设置", "设置 → 系统设置 → 目标入口 → 核对内容或恢复状态"),
)
REASONS = (
    (r"iPhone系统要求解锁|手机(?:已)?锁屏", "真机锁屏"),
    (r"Developer App Certificate is not trusted|开发者证书.*信任", "WDA 开发者证书未受信任"),
    (r"Timed out while enabling automation mode|启用UI自动化", "XCTest 自动化准入异常"),
    (r"socket hang up|Could not proxy command|连接(?:断开|中断)", "真机控制连接中断"),
    (r"StaleElementReferenceException", "页面切换或控件引用失效"),
    (r"未在前台|不在前台|前台为其他应用", "被测 App 前台状态异常"),
    (r"IntegrationCatalogUnavailable|应用目录加载失败", "应用目录加载失败"),
    (
        r"SettingsBaselineUnavailable|设置登录基线未通过|专用邮箱登录及身份核验失败",
        "专用账号登录前置失败",
    ),
    (r"AuthRequestFailed|RegistrationEmailUnavailable|请求失败", "认证请求失败"),
    (r"PasswordResetRecoveryError|原密码恢复|改密恢复", "原密码恢复流程异常"),
    (r"RegistrationRecoveryError|注册账号清理失败", "临时注册账号清理异常"),
    (r"FaultRestorationError|网络.*未恢复", "网络恢复核验异常"),
    (r"ToggleRestorationError|应用启停恢复未核验", "绑定状态恢复异常"),
    (r"实际.*超出.*(?:窗口|预算)|时间精度不足|误差.*超|跨过.*有效期", "时间边界证据不足"),
    (r"尚未注册|UnregisteredEmailAccount", "测试邮箱尚未注册"),
    (r"human_verification|真人验证|系统认证|CAPTCHA", "提供商要求人工身份验证"),
    (r"无遗留|没有遗留注册恢复义务", "当前无历史恢复义务"),
    (r"绑定.*(?:测试接口|未启用)|测试接口回归|--binding-api", "测试绑定接口或专项开关未启用"),
    (r"测试图片|图片标签", "缺少专用相册图片或标签"),
    (r"电脑端联动|iOS Settings is the configured app", "当前目标或执行范围不适用"),
    (r"未连接设备|设备未连接", "设备设置入口缺少连接前置"),
    (r"--resume-third-party-auth", "缺少已确认的第三方会话"),
    (r"TimeoutException|等待.*超时", "等待页面或条件超时"),
    (r"AssertionError|Failed:", "验收断言未通过"),
)
ISSUE_LINK_ID = "loona-issue-chain-link"
EMBEDDED_CASE = re.compile(
    r'd\(\s*"data/test-results/([a-f0-9]{32})\.json"\s*,\s*"([A-Za-z0-9+/=]+)"\s*\)'
)
SAFE_FUNCTION = re.compile(r"[A-Za-z0-9_.]+#([A-Za-z_][A-Za-z0-9_]*)")
ESCAPE = html.escape


def read_cases(report_dir: Path, index: str) -> list[dict]:
    """读取 Allure 正在展示的用例及其实际详情页标识。"""

    paths = sorted((report_dir / "data/test-results").glob("*.json"))
    cases = (
        [json.loads(path.read_text()) for path in paths if path.is_file()]
        if paths
        else [json.loads(base64.b64decode(data)) for _, data in EMBEDDED_CASE.findall(index)]
    )
    cases = [
        case
        for case in cases
        if re.fullmatch(r"[a-f0-9]{32}", case.get("id", "")) and not case.get("isRetry")
    ]
    if not cases:
        raise ValueError("未找到 Allure Awesome 用例详情，保留原报告")
    return cases


def source_catalog(root: Path) -> tuple[set[str], dict[str, str]]:
    """提取源码中的固定报告步骤和测试说明。"""

    steps = set()
    titles = {}
    for folder in ("mobile_ui", "tests"):
        for path in (root / folder).rglob("*.py"):
            if path.name.startswith("test_") and "unit" in path.parts:
                continue
            try:
                tree = ast.parse(path.read_text(), filename=str(path))
            except (OSError, SyntaxError, UnicodeError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    summary = ast.get_docstring(node)
                    if summary:
                        titles[node.name] = summary.splitlines()[0].strip()
                    for decorator in node.decorator_list:
                        if (
                            isinstance(decorator, ast.Call)
                            and isinstance(decorator.func, ast.Attribute)
                            and decorator.func.attr == "title"
                            and (title := literal_title(decorator))
                        ):
                            titles[node.name] = title
                if isinstance(node, ast.Call):
                    func = node.func
                    is_step = (
                        isinstance(func, ast.Attribute)
                        and isinstance(func.value, ast.Name)
                        and func.value.id == "allure"
                        and func.attr == "step"
                    ) or (isinstance(func, ast.Name) and func.id == "private_step")
                    if is_step and (title := literal_title(node)):
                        steps.add(title)
    return steps, titles


def literal_title(call: ast.Call) -> str:
    """只接受不含格式化参数的静态报告标题。"""

    if call.args and isinstance(call.args[0], ast.Constant):
        value = call.args[0].value
        if isinstance(value, str) and not re.search(r"[{}@]|https?://|\d{6,}", value):
            return value.strip()
    return ""


def test_context(case: dict, titles: dict[str, str]) -> tuple[str, str, str, str]:
    """组装用例名称、计划路径和已知参数，参数值只使用业务枚举。"""

    full_name = case.get("fullName", "")
    match = SAFE_FUNCTION.fullmatch(full_name)
    function = match[1] if match else ""
    suite = MODULE_NAMES.get(full_name.split(".")[1] if match and "." in full_name else "", "其他")
    route = ""
    for token, module, planned in ROUTES:
        if token in full_name:
            suite, route = module, planned
            break
    params = []
    for entry in case.get("parameters", []):
        name = entry.get("name")
        value = str(entry.get("value", "")).strip("'\u0022")
        if name in SERVICE_PARAMETERS and value in SERVICE_NAMES:
            params.append("其他邮箱" if value == "Other Mail" else value)
        elif value in PARAMETERS.get(name, {}):
            params.append(PARAMETERS[name][value])
    title = titles.get(function, function or "Allure 环境或会话记录")
    variant = " · ".join(params)
    return suite, title, variant, route


def step_chain(steps: list[dict], catalog: set[str], parents: tuple = ()):
    """遍历真实步骤和夹具树，仅输出固定标题或已知夹具名。"""

    for step in steps:
        name = step.get("name", "")
        label = name if name in catalog else FIXTURE_NAMES.get(name.partition("::")[0], "")
        path = (*parents, label) if label else parents
        if label or step.get("status") in STATUS:
            yield path, step
        yield from step_chain(step.get("steps", []), catalog, path)


def issue_details(case: dict, catalog: set[str]) -> tuple[str, str, str, str]:
    """根据实际记录提取问题阶段、业务轨迹、现象和专项收尾。"""

    labels = {p["value"] for p in case.get("labels", []) if p.get("name") == "loonaIssuePhase"}
    events = {
        phase: list(step_chain(case.get(key, []), catalog)) for phase, key in PHASE_STEPS.items()
    }
    problems = {
        # Allure 的 unknown 通常是 pytest 为夹具附带的内部占位节点。
        phase: [
            (path, step)
            for path, step in events[phase]
            if step.get("status") in {"failed", "broken", "skipped"}
        ]
        for phase in PHASE_STEPS
    }
    primary = next(
        (p for p in PHASE_STEPS if problems[p] or p in labels),
        "call" if any(path for path, _ in events["call"]) else "",
    )
    paths = problems.get(primary, [])
    point, point_step = max(paths, key=lambda item: len(item[0]), default=((), None))
    prior_steps = events["call"] if primary in {"call", "teardown"} else []
    if primary == "call" and point_step is not None:
        index = next(i for i, (_, step) in enumerate(prior_steps) if step is point_step)
        prior_steps = prior_steps[:index]
    observed = list(
        dict.fromkeys(
            path[-1] for path, step in prior_steps if path and step.get("status") == "passed"
        )
    )
    trace = " → ".join(observed if len(observed) <= 6 else [*observed[:2], "…", *observed[-4:]])
    if point:
        marker = "跳过步骤" if case.get("status") == "skipped" else "出错步骤"
        trace = " · ".join(part for part in (trace, f"{marker} {' → '.join(point)}") if part)
    elif trace:
        trace += " · 现有记录未定位到具体步骤"

    primary_errors = [str(step.get("message", "")) for _, step in paths]
    error_text = "\n".join([*primary_errors, str((case.get("error") or {}).get("message", ""))])
    reason = next(
        (label for pattern, label in REASONS if re.search(pattern, error_text)),
        "具体原因待核对",
    )
    teardown_bad = [
        (path, step) for path, step in problems["teardown"] if step["status"] != "skipped"
    ]
    teardown_good = {
        path[-1]
        for path, step in events["teardown"]
        if path
        and step.get("status") == "passed"
        and (path[-1] in FIXTURE_NAMES.values() or "恢复" in path[-1] or "注销" in path[-1])
    }
    teardown_good -= {path[-1] for path, _ in teardown_bad if path}
    if teardown_bad:
        cleanup = "收尾异常 · " + "、".join(
            dict.fromkeys(path[-1] if path else "查看夹具详情" for path, _ in teardown_bad)
        )
    elif teardown_good:
        cleanup = "已记录收尾通过 · " + "、".join(sorted(teardown_good))
    else:
        cleanup = "无专项收尾记录"
    return PHASE.get(primary, "未定位"), trace or "无可公开的业务步骤记录", reason, cleanup


def recovery_records(report_dir: Path) -> str:
    """只引用合并运行目录内可核验的独立收尾记录。"""

    root = report_dir.parent
    if not (root / "merged-summary.json").is_file():
        return ""
    names = {
        "to-do-restore": "Microsoft To Do 绑定",
        "contact-binding-restore": "Google Contacts 绑定",
        "password-reset-restore": "改密账号原密码",
        "password-verify": "改密账号原密码",
        "registration-restore": "临时注册账号",
    }
    verified = set()
    for proof in root.glob("resume-*/*/recovery-outcome.json"):
        try:
            data = json.loads(proof.read_text())
        except (OSError, ValueError):
            continue
        if (
            isinstance(data, dict)
            and data.get("recovery_passed") is True
            and data.get("journal_cleared") is True
        ):
            if label := names.get(proof.parent.name.rpartition("-")[0]):
                verified.add(label)
    if not verified:
        return ""
    return (
        '<aside class="recovery"><strong>独立恢复复验通过</strong><span>'
        + ESCAPE("、".join(sorted(verified)))
        + "</span></aside>"
    )


STYLES = """
:root{color-scheme:light;--ink:#172332;--sub:#526174;--rule:#dce3eb;--paper:#fff;--blue:#135cad}
*{box-sizing:border-box}body{margin:0;background:#f2f5f9;color:var(--ink);font:15px/1.6
system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
main{max-width:1180px;margin:auto;padding:38px 24px 60px}header{padding-bottom:20px}
h1{font-size:34px;letter-spacing:-.035em;line-height:1.2;margin:12px 0}p{margin:6px 0}
a{color:var(--blue)}.back{font-weight:650}.muted{color:var(--sub)}.stats{display:grid;
grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:10px;margin:14px 0}
.stats div,.issue,.filter,.recovery{background:var(--paper);
border:1px solid var(--rule);border-radius:12px}
.stats div{padding:13px 16px}.stats b{display:block;font-size:26px;line-height:1.2}
.recovery{padding:12px 16px;margin:12px 0}.recovery span{display:inline-block;margin-left:12px}
.filter{padding:12px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:16px 0 10px}
select,input{min-width:0;padding:8px 10px;font:inherit;background:white;border:1px solid #a6b4c5;
border-radius:7px;color:var(--ink)}input{flex:1 1 250px}.issue{padding:14px 16px;margin:8px 0}
.issue h2{font-size:16px;margin:0;overflow-wrap:anywhere}.head{display:flex;align-items:baseline;
flex-wrap:wrap;gap:8px}.badge{border-radius:5px;padding:0 7px;font-size:13px;font-weight:650}
.failed{background:#ffe3e1;color:#a8242a}.broken{background:#fff1cf;color:#80571a}
.skipped,.unknown{background:#e8edf6;color:#414f65}details{margin-top:6px}
summary{cursor:pointer;color:var(--blue);font-weight:550}dl{margin:8px 0 0}
dt{font-size:13px;font-weight:700;color:#475a6f}dd{margin:2px 0 8px;overflow-wrap:anywhere}
.evidence{font-size:14px;font-weight:650;margin-top:8px;display:inline-block}
@media(max-width:620px){main{padding:22px 14px}h1{font-size:27px}}
"""


def render_issue(case: dict, steps: set[str], titles: dict[str, str]) -> tuple[str, str]:
    """给每条问题提供可浏览的实际路径、验收现象和原 Allure 详情。"""

    suite, title, variant, route = test_context(case, titles)
    phase, trace, reason, cleanup = issue_details(case, steps)
    status = case["status"]
    heading = " · ".join(value for value in (title, variant) if value)
    route_row = f"<dt>设计链路</dt><dd>{ESCAPE(route)}</dd>" if route else ""
    return suite, (
        f'<article class="issue" data-status="{status}" data-suite="{ESCAPE(suite)}">'
        f'<div class="head"><span class="badge {status}">{STATUS[status]}</span>'
        f"<h2>{ESCAPE(heading)}</h2></div>"
        f'<p class="muted">{ESCAPE(suite)} · {ESCAPE(phase)} · {ESCAPE(reason)}</p>'
        "<details><summary>业务步骤与收尾</summary><dl>"
        f"{route_row}<dt>实际记录</dt><dd>{ESCAPE(trace)}</dd>"
        f"<dt>收尾核验</dt><dd>{ESCAPE(cleanup)}</dd></dl></details>"
        f'<a class="evidence" href="index.html#{case["id"]}">查看原用例与证据 ↗</a></article>'
    )


def write_report_file(path: Path, content: str) -> None:
    """原子更新页面，保留现有报告的访问权限。"""

    permissions = path.stat().st_mode & 0o777 if path.exists() else 0o600
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.close()
            temporary.chmod(permissions)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def build_issue_report(report_dir: Path, *, project_root: Path = PROJECT_ROOT) -> int:
    """为已生成的 Allure 添加问题链路入口，不修改原用例数据。"""

    index_path = report_dir / "index.html"
    index = index_path.read_text()
    cases = read_cases(report_dir, index)
    counts = Counter(case.get("status", "unknown") for case in cases)
    steps, titles = source_catalog(project_root)
    issues = sorted(
        (case for case in cases if case.get("status") in STATUS),
        key=lambda case: (
            tuple(STATUS).index(case["status"]),
            case.get("fullName", ""),
            case["id"],
        ),
    )
    rows = [render_issue(case, steps, titles) for case in issues]
    suites = "".join(f"<option>{ESCAPE(suite)}</option>" for suite in sorted({s for s, _ in rows}))
    options = "".join(f'<option value="{name}">{label}</option>' for name, label in STATUS.items())
    summary = {"用例": len(cases), "通过": counts["passed"]}
    summary.update({label: counts[name] for name, label in STATUS.items() if counts[name]})
    stats = "".join(f"<div><b>{value}</b>{label}</div>" for label, value in summary.items())
    report = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Loona UI 问题链路</title><style>{STYLES}</style></head>
<body><main><header><a class="back" href="index.html">← 返回 Allure</a>
<h1>问题链路</h1><p class="muted">查看失败、异常及跳过的用例，展开实际步骤、出错阶段和收尾核验。</p>
</header><section class="stats" aria-label="用例统计">{stats}</section>
{recovery_records(report_dir)}
<section class="filter" aria-label="筛选问题"><select id="status" aria-label="结果">
<option value="">所有结果</option>{options}</select><select id="suite" aria-label="模块">
<option value="">所有模块</option>{suites}</select><input id="search" type="search"
aria-label="搜索问题" placeholder="搜索用例、步骤或服务"></section>
<p class="muted" id="shown" aria-live="polite">{len(issues)} 条问题记录</p>
<section>{"".join(row for _, row in rows)}</section></main>
<script>
const status = document.querySelector('#status');
const suite = document.querySelector('#suite');
const search = document.querySelector('#search');
const rows = [...document.querySelectorAll('.issue')];
function filter() {{
  const q = search.value.trim().toLowerCase();
  let count = 0;
  for (const row of rows) {{
    row.hidden = Boolean((status.value && row.dataset.status !== status.value) ||
      (suite.value && row.dataset.suite !== suite.value) ||
      (q && !row.textContent.toLowerCase().includes(q)));
    if (!row.hidden) count++;
  }}
  document.querySelector('#shown').textContent = count + ' 条问题记录';
}}
for (const field of [status, suite, search]) field.addEventListener('input', filter);
</script></body></html>"""
    link = (
        f'<a id="{ISSUE_LINK_ID}" href="issue-chains.html" '
        'style="position:fixed;bottom:18px;right:22px;z-index:9999;background:#135cad;'
        "color:white;padding:8px 13px;border-radius:8px;font:600 14px system-ui,sans-serif;"
        f'text-decoration:none;box-shadow:0 2px 8px #0003">问题链路 · {len(issues)}</a>'
    )
    rewritten = re.sub(rf'<a id="{ISSUE_LINK_ID}"[^\n]+</a>', "", index)
    body, closing, tail = rewritten.rpartition("</body>")
    if not closing:
        raise ValueError("Allure HTML 缺少正文结束标记，保留原报告")
    write_report_file(report_dir / "issue-chains.html", report)
    write_report_file(index_path, body.rstrip() + "\n" + link + "\n" + closing + tail)
    return len(issues)


def main() -> None:
    """为指定报告目录建立问题链路索引。"""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report_dir", type=Path)
    count = build_issue_report(parser.parse_args().report_dir)
    print(f"问题链路已生成，{count} 条记录。")


if __name__ == "__main__":
    main()
