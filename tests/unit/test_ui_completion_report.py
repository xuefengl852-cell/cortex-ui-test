import hashlib
import json

import pytest

from scripts.build_ui_completion_report import match_results, render_report


def case(kind="UI"):
    """使用合成且不含凭据的测试身份，隔离报告统计验证。"""
    return {
        "nodeid": "tests/test_ui.py::test_case[before]",
        "full_name": "tests.test_ui#test_case",
        "parameters": {"side": "'before'"},
        "kind": kind,
    }


def catalog():
    """构造单个未闭环分支，验证它不会从报告中被隐藏。"""
    return {
        "groups": [
            {
                "id": "TEST-GAP",
                "title": "synthetic <gap>",
                "status": "待验收",
                "scenarios": ["未实现分支"],
                "blocker": "环境受阻",
                "need": "测试环境",
                "source": "test.py",
            }
        ],
        "excluded": ["明确排除项"],
    }


def test_latest_failure_is_not_replaced_by_older_pass(tmp_path):
    """完成时间最新的失败保留，文件修改时间或旧通过不得覆盖它。"""
    row = case()
    for name, stop, status in (("old", 1, "passed"), ("new", 2, "broken")):
        (tmp_path / f"{name}-result.json").write_text(
            json.dumps(
                {
                    "fullName": row["full_name"],
                    "parameters": [{"name": "side", "value": "'before'"}],
                    "stop": stop,
                    "status": status,
                }
            )
        )
    result = match_results([row], [tmp_path])
    assert result[row["nodeid"]]["status"] == "broken"


def test_other_parameter_result_is_not_counted_as_accepted(tmp_path):
    """同一函数不同参数不能借用通过记录，缺失结果必须保持未执行。"""
    row = case()
    (tmp_path / "different-result.json").write_text(
        json.dumps(
            {
                "fullName": row["full_name"],
                "parameters": [{"name": "side", "value": "'after'"}],
                "stop": 2,
                "status": "passed",
            }
        )
    )
    assert match_results([row], [tmp_path]) == {}


def test_contract_pass_does_not_become_ui_pass_and_gap_remains_visible():
    """接口替身通过和历史UI通过不能冒充本轮真机验收，缺口和转义均保留。"""
    row = case()
    api = {**case("API"), "nodeid": "tests/test_api.py::test_contract"}
    report = render_report(
        [row, api],
        {api["nodeid"]: {"status": "passed"}},
        {},
        catalog(),
        {"wda_session_created": False},
        None,
    )
    assert "当前软件UI设计 1 条" in report and "可匹配通过 0 条" in report
    assert "不能声明国际版UI全量通过" in report
    assert "TEST-GAP" in report and "synthetic &lt;gap&gt;" in report
    assert "未用历史截图或示意图冒充本轮现场" in report
    assert "本轮未执行" in report and "本轮UI结果 0 条" in report
    assert "ui-report/index.html" in report
    assert "App环境：待确认" in report


def test_report_embeds_original_evidence_with_hash_and_rejects_non_png(tmp_path):
    """截图按原始字节嵌入并给出校验值，其他格式不伪装成PNG证据。"""
    screenshot = tmp_path / "synthetic.png"
    data = b"\x89PNG\r\n\x1a\nsynthetic-test-bytes"
    screenshot.write_bytes(data)
    report = render_report([case()], {}, {}, catalog(), {}, screenshot)
    assert hashlib.sha256(data).hexdigest() in report and "data:image/png;base64," in report
    screenshot.write_bytes(b"not-a-screenshot")
    with pytest.raises(ValueError, match="PNG"):
        render_report([case()], {}, {}, catalog(), {}, screenshot)
