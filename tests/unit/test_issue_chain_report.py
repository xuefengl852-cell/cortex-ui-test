import base64
import json
from pathlib import Path

from scripts.build_issue_chain_report import build_issue_report


def make_case(index: int, status: str, **fields) -> dict:
    """构造与 Allure Awesome 用例详情同形的无敏感测试记录。"""

    return {
        "id": f"{index:032x}",
        "fullName": "tests.settings.global_app.test_global_app_binding_round_trip#test_binding",
        "status": status,
        **fields,
    }


def embedded_case(case: dict) -> str:
    """模拟 Allure 单文件详情的嵌入格式。"""

    encoded = base64.b64encode(json.dumps(case).encode()).decode()
    return f'd("data/test-results/{case["id"]}.json","{encoded}")'


def test_issue_index_reports_trusted_steps_and_links_without_copying_secrets(tmp_path: Path):
    """失败链路引用实际步骤和用例，动态名称、异常私有内容和重试记录留在原始报告中。"""

    source = tmp_path / "tests"
    source.mkdir()
    (source / "test_case.py").write_text(
        """from allure import title
import allure

@allure.title("专用账号绑定")
def test_binding():
    with allure.step("打开应用管理"):
        pass
    with allure.step("核对授权回调"):
        pass
    with allure.step("问题发生后的补充操作"):
        pass
"""
    )
    issue = make_case(
        1,
        "broken",
        steps=[
            {"name": "打开应用管理", "status": "passed"},
            {"name": "secret-action-and-token", "status": "passed"},
            {"name": "核对授权回调", "status": "broken"},
            {"name": "问题发生后的补充操作", "status": "passed"},
        ],
        parameters=[
            {"name": "connection_account", "value": "'Google Calendar'"},
            {"name": "email", "value": "'not-public@example.test'"},
        ],
        error={"message": "TimeoutException: secret-diagnostic-token"},
        teardown=[{"name": "toggle_workflow::1", "status": "failed"}],
    )
    cases = [issue, make_case(2, "broken", isRetry=True), make_case(3, "passed")]
    report_dir = tmp_path / "report"
    report_dir.mkdir()
    index = report_dir / "index.html"
    case_data = ";".join(map(embedded_case, cases))
    index.write_text(f"<html><body><script>{case_data}</script></body></html>")

    assert build_issue_report(report_dir, project_root=tmp_path) == 1
    assert build_issue_report(report_dir, project_root=tmp_path) == 1
    assert index.read_text().count('id="loona-issue-chain-link"') == 1
    assert case_data in index.read_text()
    issue_page = (report_dir / "issue-chains.html").read_text()
    assert "打开应用管理" in issue_page and "出错步骤 核对授权回调" in issue_page
    assert "问题发生后的补充操作" not in issue_page
    assert "Google Calendar" in issue_page and "等待页面或条件超时" in issue_page
    assert "收尾异常 · 应用绑定与启停状态恢复" in issue_page
    assert f"index.html#{issue['id']}" in issue_page
    assert f"index.html#{cases[1]['id']}" not in issue_page
    for private_value in (
        "not-public@example.test",
        "secret-action-and-token",
        "secret-diagnostic",
    ):
        assert private_value not in issue_page


def test_multifile_issue_index_uses_runtime_phase_and_preserves_restoration_outcome(tmp_path: Path):
    """无步骤的前置失败使用 hook 阶段，独立恢复复验不会改变用例原状态。"""

    (tmp_path / "index.html").write_text("<html><body></body></html>")
    data = tmp_path / "data" / "test-results"
    data.mkdir(parents=True)
    case = make_case(
        4,
        "skipped",
        labels=[{"name": "loonaIssuePhase", "value": "setup"}],
        error={"message": "Skipped: 本批次设置登录基线未通过"},
        teardown=[{"name": "registration_cleanup_guard::1", "status": "passed"}],
    )
    (data / f"{case['id']}.json").write_text(json.dumps(case))

    assert build_issue_report(tmp_path, project_root=tmp_path) == 1
    issue_page = (tmp_path / "issue-chains.html").read_text()
    assert 'data-status="skipped"' in issue_page
    assert "前置 · 专用账号登录前置失败" in issue_page
    assert "已记录收尾通过 · 临时账号清理" in issue_page
    assert "无可公开的业务步骤记录" in issue_page
