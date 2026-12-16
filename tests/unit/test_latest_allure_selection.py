import json

import pytest

from scripts.select_latest_allure_results import select_latest


def write_result(directory, uuid, stop, status):
    """创建不含真实测试数据的合成结果，用于验证汇总而非制造真机通过。"""

    directory.mkdir(exist_ok=True)
    data = {"uuid": uuid, "historyId": "same-case", "stop": stop, "status": status}
    (directory / f"{uuid}-result.json").write_text(json.dumps(data))


def test_latest_failure_is_not_replaced_by_older_pass(tmp_path):
    """最新失败必须保留为失败，不能为了全绿挑历史通过，也不能改原目录。"""

    old, new, output = (tmp_path / name for name in ("old", "new", "selected"))
    write_result(old, "older", 100, "passed")
    write_result(new, "newer", 200, "failed")
    counts = select_latest([old, new], output)
    assert counts == {"failed": 1}
    assert (new / "newer-result.json").is_file()
    assert len(list(output.glob("*-result.json"))) == 1
    with pytest.raises(ValueError):
        select_latest([old, new], output)


def test_selected_fixture_children_and_attachments_are_preserved(tmp_path):
    """只保留与最新结果关联的夹具，附件继续可用且旧结果不会混入统计。"""

    source, output = tmp_path / "source", tmp_path / "selected"
    write_result(source, "newer", 200, "broken")
    container = {
        "children": ["old", "newer"],
        "afters": [{"attachments": [{"source": "fixture.txt"}]}],
    }
    (source / "fixture.txt").write_text("synthetic safe evidence")
    (source / "fixture-container.json").write_text(json.dumps(container))
    select_latest([source], output)
    selected = json.loads((output / "fixture-container.json").read_text())
    assert selected["children"] == ["newer"]
    assert (output / "fixture.txt").read_text() == "synthetic safe evidence"


def test_empty_results_and_outputs_inside_evidence_are_rejected(tmp_path):
    """空结果不生成全绿报告，输出也不能污染或覆盖原始证据。"""

    source = tmp_path / "source"
    source.mkdir()
    with pytest.raises(ValueError):
        select_latest([source], tmp_path / "empty-output")
    with pytest.raises(ValueError):
        select_latest([source], source / "nested-output")


def test_protocol_interruption_without_history_identity_is_not_silently_merged(tmp_path):
    """协议中断的元数据不完整结果不冒充完整执行，保留原始文件并拒绝错误合并。"""

    source, output = tmp_path / "source", tmp_path / "selected"
    source.mkdir()
    path = source / "interrupted-result.json"
    path.write_text(json.dumps({"uuid": "interrupted", "status": "skipped"}))
    with pytest.raises(ValueError):
        select_latest([source], output)
    assert path.is_file()
    assert not output.exists()
