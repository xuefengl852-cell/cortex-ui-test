from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
from collections import Counter
from pathlib import Path

import pytest
import yaml
from allure_commons.utils import represent
from allure_pytest.utils import allure_full_name

from mobile_ui.config import PROJECT_ROOT

EXCLUDED_CASES = ("test_global_screen_mirroring_ui", "test_ios_settings_app_opens")
STATUS_LABELS = {
    "passed": "有通过记录",
    "failed": "失败待核对",
    "broken": "异常待复验",
    "skipped": "受阻／跳过",
    "no_result": "没有执行结果",
}


def public_text(value: object) -> str:
    """报告只输出转义后的公开名称，不显示邮箱及带参数的认证网址。"""
    text = re.sub(r"[^\s<>\"'@]+@[^\s<>\"'@]+", "[email]", str(value))
    text = re.sub(r"https?://\S+", "[URL omitted]", text)
    return html.escape(text)


def collect_cases() -> list[dict]:
    """只收集测试，不运行夹具、启动Appium或访问手机。"""
    rows = []

    class Collector:
        """在参数仍保留元组类型时生成 Allure 表示，避免 JSON 转换造成错误匹配。"""

        def pytest_collection_finish(self, session):
            """记录当前代码实际可收集的 UI 和接口用例，未实现分支另列。"""
            for item in session.items:
                ios = bool(item.get_closest_marker("ios"))
                if not ios and not item.get_closest_marker("binding_api"):
                    continue
                if any(name in item.nodeid for name in EXCLUDED_CASES):
                    continue
                call = getattr(item, "callspec", None)
                rows.append(
                    {
                        "nodeid": item.nodeid,
                        "full_name": allure_full_name(item),
                        "parameters": {k: represent(v) for k, v in call.params.items()}
                        if call
                        else {},
                        "kind": "UI" if ios else "API",
                        "title": (getattr(item.obj, "__doc__", "") or "").strip().split("\n")[0],
                    }
                )

    result = pytest.main(
        ["--collect-only", "-p", "no:terminal", "-o", "addopts=", str(PROJECT_ROOT / "tests")],
        plugins=[Collector()],
    )
    if result != 0 or not rows:
        raise RuntimeError("用例收集失败，禁止生成空白验收报告")
    return rows


def match_results(cases: list[dict], roots: list[Path]) -> dict[str, dict]:
    """以完整名称及真实参数匹配最新完成结果，不择优选通过，也不改写原始记录。"""
    by_name = {}
    for case in cases:
        by_name.setdefault(case["full_name"], []).append(case)
    matches = {}
    for root in roots:
        for path in root.rglob("*-result.json"):
            if path.is_symlink():
                continue
            try:
                data = json.loads(path.read_text())
            except (ValueError, OSError):
                continue
            params = {p["name"]: p["value"] for p in data.get("parameters", [])}
            for case in by_name.get(data.get("fullName"), []):
                if any(params.get(k) != v for k, v in case["parameters"].items()):
                    continue
                if data.get("status") not in STATUS_LABELS:
                    continue
                rank = (data.get("stop", 0), data.get("start", 0), path.stat().st_mtime_ns)
                previous = matches.get(case["nodeid"])
                if not previous or rank > previous["rank"]:
                    matches[case["nodeid"]] = {
                        "rank": rank,
                        "status": data["status"],
                        "source": str(path),
                    }
    return matches


def case_table(
    cases: list[dict], records: dict[str, dict], current: dict[str, dict] | None = None
) -> str:
    """逐条显示真实结果；未执行不能显示为通过，API记录不混入UI计数。"""
    rows = []
    for case in cases:
        state = records.get(case["nodeid"], {}).get("status", "no_result")
        current_state = (current or {}).get(case["nodeid"], {}).get("status")
        rows.append(
            '<tr class="case-row" data-state="'
            + state
            + '"><td>'
            + case["kind"]
            + "</td><td>"
            + public_text(case.get("title", ""))
            + "<br><code>"
            + public_text(case["nodeid"])
            + '</code></td><td class="'
            + state
            + '">'
            + STATUS_LABELS[state]
            + '</td><td class="'
            + (current_state or "no_result")
            + '">'
            + (STATUS_LABELS[current_state] if current_state else "本轮未执行")
            + "</td></tr>"
        )
    return "".join(rows)


def render_report(
    cases: list[dict],
    records: dict[str, dict],
    current: dict[str, dict],
    catalog: dict,
    admission: dict,
    screenshot: Path | None,
    reviewed: list[tuple[Path, str, str]] | None = None,
) -> str:
    """生成自包含HTML；当前实测、跨版本记录及待实现分支保持独立。"""
    ui = [case for case in cases if case["kind"] == "UI"]
    counts = Counter(records.get(c["nodeid"], {}).get("status", "no_result") for c in ui)
    current_counts = Counter(current[c["nodeid"]]["status"] for c in ui if c["nodeid"] in current)
    blocks = []
    for group in catalog["groups"]:
        scenarios = "；".join(group["scenarios"])
        blocks.append(
            '<article><span class="id">'
            + public_text(group["id"])
            + "</span><h3>"
            + public_text(group["title"])
            + "</h3><p><b>状态：</b>"
            + public_text(group["status"])
            + "</p><p><b>分支：</b>"
            + public_text(scenarios)
            + "</p><p><b>卡点：</b>"
            + public_text(group["blocker"])
            + "</p><p><b>所需条件：</b>"
            + public_text(group["need"])
            + "</p><p><b>源码：</b><code>"
            + public_text(group["source"])
            + "</code></p></article>"
        )
    picture = "<p>本轮未取得可交付的截图，不能用示意图替代真实证据。</p>"
    if screenshot:
        data = screenshot.read_bytes()
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("证据图片必须为真实采集的PNG")
        encoded = base64.b64encode(data).decode()
        picture = (
            '<img alt="本轮Xcode真实启动错误截图" src="data:image/png;base64,' + encoded + '">'
            '<p class="caption">来源：2026-11-20 本机 Xcode 的本轮 WDA.xcresult 原始窗口截图。'
            "显示 Developer App Certificate is not trusted。它是调试环境证据，"
            "不是 Loona 业务失败截图；未修改原图。SHA-256："
            + hashlib.sha256(data).hexdigest()
            + "</p>"
        )
    if reviewed:
        figures = []
        for path, title, caption in reviewed:
            data = path.read_bytes()
            if not data.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("已复核证据不是PNG")
            figures.append(
                "<figure><h3>"
                + public_text(title)
                + '</h3><a href="'
                + html.escape(path.name, quote=True)
                + '" target="_blank" rel="noopener"><img loading="lazy" alt="'
                + public_text(title)
                + '" src="data:image/png;base64,'
                + base64.b64encode(data).decode()
                + '"></a><figcaption class="caption">'
                + public_text(caption)
                + " 原图SHA-256："
                + hashlib.sha256(data).hexdigest()
                + "</figcaption></figure>"
            )
        picture = "".join(figures)
    if not admission.get("wda_session_created"):
        conclusion = "设备准入受阻，当前不能声明国际版UI全量通过。"
    elif not admission.get("final_batch_completed"):
        conclusion = "真机专项仍在执行，这是阶段报告；当前不能声明全部UI已闭环。"
    else:
        conclusion = "本轮可执行专项已结束；仍有未闭环内容，不能声明全部UI已通过。"
    summary = (
        f"当前软件UI设计 {len(ui)} 条；跨日期/版本最新可匹配通过 {counts['passed']} 条，"
        f"失败 {counts['failed']} 条，异常 {counts['broken']} 条，"
        f"跳过 {counts['skipped']} 条，无匹配结果 {counts['no_result']} 条。"
    )
    exclusions = "；".join(catalog["excluded"])
    completed = "".join(
        "<li>" + public_text(item) + "</li>" for item in catalog.get("completed_this_run", [])
    )
    findings = "".join(
        "<li>" + public_text(item) + "</li>" for item in catalog.get("current_findings", [])
    )
    skipped = "".join(
        "<li>" + public_text(reason) + "：" + str(count) + "条</li>"
        for reason, count in admission.get("skip_summary", {}).items()
    )
    page = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Loona 国际版 UI 自动化补齐与阻塞报告</title>
<style>
body{font:16px/1.7 system-ui,sans-serif;background:#f4f6fa;color:#162338;margin:0}
main{max-width:1180px;margin:auto;padding:32px 24px}h1{font-size:29px;line-height:1.35}
h2{margin-top:32px;font-size:23px}h3{font-size:18px;margin:4px 0}p{margin:8px 0}
.notice{background:#fff4df;border-left:5px solid #d18a00;padding:18px;border-radius:8px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px}
article{background:white;border:1px solid #dce3ee;border-radius:12px;padding:20px}
.id,.caption{font-size:13px;color:#52627c}code{font-size:13px;overflow-wrap:anywhere}
img{display:block;max-width:100%;max-height:720px;height:auto;object-fit:contain;
border:1px solid #ccd5e2;border-radius:8px;margin:auto}figure{margin:20px 0}
table{border-collapse:collapse;width:100%;background:white;font-size:14px}
th,td{padding:10px;border:1px solid #dce3ee;text-align:left;vertical-align:top}
.passed{color:#236738}.failed,.broken{color:#a42622}.skipped,.no_result{color:#8a5900}
input,button{padding:9px 12px;margin:4px 6px 12px 0;border:1px solid #abb8ca;border-radius:6px}
.scroll{overflow-x:auto}footer{margin-top:28px;color:#52627c;font-size:13px}
</style><main><h1>Loona 国际版 UI 自动化补齐与阻塞报告</h1>
<p>报告日期：2026-11-20（Asia/Shanghai）</p><div class="notice"><b>@@CONCLUSION@@</b>
<p>@@CURRENT@@</p><p>@@ENVIRONMENT@@</p>
<p class="caption">@@SUMMARY@@</p>
<p>这些累计结果不是本轮全量回归；单元测试、接口契约替身不作为真机通过证据。</p></div>
<p><a href="#evidence">现场截图</a> · <a href="#blockers">全部未闭环清单</a> ·
<a href="#case-list">逐条用例核对</a></p>
@@RECOVERY@@
<h2>本轮真实执行</h2>
<ul>@@COMPLETED@@</ul>
<h3>@@ISSUE_COUNT@@条最新异常的实际落点</h3><ul>@@FINDINGS@@</ul>
<h3>@@SKIP_COUNT@@条前置跳过的原因</h3><ul>@@SKIPPED@@</ul>
<p>本轮补充个人档案未保存草稿切后台/杀进程两条UI用例，验收状态见逐条结果；
新增WDA会话失败及共享目录前置失败后停批、公共文本区域截图和注册清理有限恢复。</p>
<p>当前服务端准备接口尚未接通：新增六条UI和十二条集成用例没有真实后端验收记录。</p>
<h2 id="evidence">本轮截图与实际卡点</h2>@@PICTURE@@
<p>@@ADMISSION@@</p>
<p>敏感认证页只保留公共标题区域。Google、Notion等后续权限页没有本轮截图；
未用历史截图或示意图冒充本轮现场。</p>
<p><a href="wda-launch-error.txt">查看本轮脱敏启动错误</a> ·
<a href="binding-preflight.json">查看真实测试接口准入结果</a> ·
<a href="ui-report/index.html">查看本轮真机 UI Allure</a> ·
<a href="attempt-history-report/index.html">查看全部原始尝试及重试</a> ·
<a href="unit-delivery-report/index.html">查看本轮单元 Allure（不含真机业务验收）</a> ·
<a href="execution-audit.json">查看执行范围与恢复审计</a></p>
<h2 id="blockers">全部已知未闭环内容及条件</h2><div class="grid">@@BLOCKS@@</div>
<h2 id="case-list">当前可收集用例逐条核对</h2>
<p>此表只列真实代码可收集项；上方未实现分支没有创建空测试或虚报通过。</p>
<input id="filter" placeholder="搜索模块或用例名" aria-label="搜索用例">
<button id="pending">仅显示未通过</button><button id="all">显示全部</button>
<div class="scroll"><table><thead><tr><th>类型</th><th>用例</th>
<th>跨版本最新记录</th><th>本轮记录</th></tr></thead>
<tbody>@@CASES@@</tbody></table></div>
<h2>范围排除</h2><p>@@EXCLUDED@@</p>
<footer>未修改原始Allure结果，不把跳过、未知、契约测试或未走查页面算作UI已闭环。
首次官方身份验证、后端协议安全与媒体声音质量需要各自的有效证据。</footer>
</main><script>
let onlyPending=false;const filter=document.querySelector('#filter');
function apply(){const term=filter.value.toLowerCase();
document.querySelectorAll('.case-row').forEach(row=>{
row.hidden=!row.textContent.toLowerCase().includes(term)||(onlyPending&&row.dataset.state==='passed');
});}
filter.addEventListener('input',apply);
document.querySelector('#pending').onclick=()=>{onlyPending=true;apply()};
document.querySelector('#all').onclick=()=>{onlyPending=false;apply()};
</script></html>"""
    replacements = {
        "CONCLUSION": public_text(conclusion),
        "SUMMARY": public_text(summary),
        "CURRENT": public_text(
            f"本轮UI结果 {sum(current_counts.values())} 条：通过 {current_counts['passed']}，"
            f"失败 {current_counts['failed']}，异常 {current_counts['broken']}，"
            f"受阻/跳过 {current_counts['skipped']}。"
            f"本轮WDA设备准入：{'成功' if admission.get('wda_session_created') else '未建立'}；"
            "App登录前置另见阻塞清单。"
        ),
        "ENVIRONMENT": public_text(
            (
                "App环境：测试/预发（用户确认），实际Auth域名待补。"
                if admission.get("app_environment_operator_confirmed") == "test/preproduction"
                else "App环境：待确认。"
            )
            + f"实测版本：{admission.get('observed_app_version', '未取得')}。"
            + "公网API诊断仅作连通性参考。"
            + (
                "旧AI助手控制已按用户确认移出当前范围。"
                if admission.get("ai_assistant_control_removed")
                else ""
            )
        ),
        "ADMISSION": public_text(
            "初始WDA证书阻塞通过信任确认和重新构建恢复，并已用于本轮真机操作；结束后自建服务已停止。"
            "已取得真实手机截图；当前主要前置是测试/预发环境登录，公网API返回不替代同环境核验。"
            if admission.get("wda_session_created")
            else "当前WDA会话尚未建立，手机截图受调试链路阻塞；初始启动错误见实际证据。"
        ),
        "PICTURE": picture,
        "RECOVERY": (
            '<div class="notice"><b>尚有本轮临时注册恢复义务。</b>'
            "原恢复记录保留在macOS钥匙串，后续注册密码提交会拒绝覆盖它。"
            "手机已恢复欢迎页；该邮箱是否成功创建需结合当前App环境和后端请求确认。"
            "这项恢复尚未完成，不能写成已注销或全量闭环。</div>"
            if admission.get("registration_recovery_pending")
            else ""
        ),
        "BLOCKS": "".join(blocks),
        "COMPLETED": completed,
        "FINDINGS": findings,
        "SKIPPED": skipped,
        "ISSUE_COUNT": str(current_counts["broken"] + current_counts["failed"]),
        "SKIP_COUNT": str(current_counts["skipped"]),
        "CASES": case_table(cases, records, current),
        "EXCLUDED": public_text(exclusions),
    }
    for key, value in replacements.items():
        page = page.replace("@@" + key + "@@", value)
    return page


def main() -> int:
    """在已有实测证据上生成可交付报告，不执行手机测试或制造Allure结果。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--screenshot", type=Path)
    parser.add_argument("--current-results", type=Path, action="append", default=[])
    args = parser.parse_args()
    run = args.run_dir.resolve()
    run.mkdir(parents=True, exist_ok=True)
    cases = collect_cases()
    history = match_results(cases, [PROJECT_ROOT / "artifacts"])
    current = match_results(cases, args.current_results)
    catalog = yaml.safe_load((PROJECT_ROOT / "docs/UI_CLOSURE_BLOCKERS.yaml").read_text())
    admission = json.loads((run / "admission.json").read_text())
    reviewed = []
    manifest_path = run / "reviewed-evidence.json"
    if manifest_path.exists():
        for item in json.loads(manifest_path.read_text()):
            if Path(item["file"]).name != item["file"] or item.get("reviewed") is not True:
                raise ValueError("截图必须为本目录内已明确复核的原图")
            path = run / item["file"]
            if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
                raise ValueError("已复核截图校验值变化，停止生成报告")
            reviewed.append((path, item["title"], item["caption"]))
    report = render_report(cases, history, current, catalog, admission, args.screenshot, reviewed)
    (run / "index.html").write_text(report)
    manifest = {
        "case_count": len(cases),
        "ui_cases": sum(c["kind"] == "UI" for c in cases),
        "current_ui_records": sum(c["kind"] == "UI" and c["nodeid"] in current for c in cases),
        "current_ui_statuses": dict(
            Counter(
                current[c["nodeid"]]["status"]
                for c in cases
                if c["kind"] == "UI" and c["nodeid"] in current
            )
        ),
        "unresolved_groups": len(catalog["groups"]),
        "current_admission": admission,
        "historical_results_are_not_current_acceptance": True,
    }
    (run / "report-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(json.dumps(manifest, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
