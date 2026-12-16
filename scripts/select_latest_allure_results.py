from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path


def attachment_sources(value) -> set[str]:
    """递归收集报告附件引用，严格限制为当前结果目录内的普通文件名。"""

    sources = set()
    if isinstance(value, dict):
        for attachment in value.get("attachments", []):
            source = attachment.get("source", "")
            if not source or Path(source).name != source:
                raise ValueError("报告附件引用不安全")
            sources.add(source)
        for item in value.values():
            sources.update(attachment_sources(item))
    elif isinstance(value, list):
        for item in value:
            sources.update(attachment_sources(item))
    return sources


def select_latest(inputs: list[Path], output: Path) -> dict[str, int]:
    """按完成时间选最新结果，不择优挑通过；保留夹具与附件，绝不改原始证据。"""

    roots = [p.resolve(strict=True) for p in inputs]
    output = output.resolve()
    if any(output == root or output.is_relative_to(root) for root in roots):
        raise ValueError("输出不能位于原始证据目录内")
    if output.exists() and any(output.iterdir()):
        raise ValueError("输出目录非空，拒绝覆盖报告证据")
    selected = {}
    for root in roots:
        for path in root.glob("*-result.json"):
            data = json.loads(path.read_text())
            key = data.get("historyId")
            if (
                not key
                or not data.get("uuid")
                or data.get("status")
                not in {
                    "passed",
                    "failed",
                    "broken",
                    "skipped",
                    "unknown",
                }
            ):
                raise ValueError("结果缺少可核验的身份或状态")
            rank = (data.get("stop", 0), data.get("start", 0), path.stat().st_mtime_ns)
            if key not in selected or rank > selected[key][0]:
                selected[key] = (rank, path, data)
    if not selected:
        raise ValueError("没有可汇总的真实执行结果，禁止生成空白全绿报告")
    uuids = {entry[2]["uuid"] for entry in selected.values()}
    entries = [(path, data) for _, path, data in selected.values()]
    for root in roots:
        for path in root.glob("*-container.json"):
            data = json.loads(path.read_text())
            children = [child for child in data.get("children", []) if child in uuids]
            if children:
                entries.append((path, {**data, "children": children}))
    # 写文件之前先验证所有附件完整，避免产生可被误当成完整结果的半成品。
    attachments = {}
    for path, data in entries:
        for source in attachment_sources(data):
            original = path.parent / source
            if not original.is_file() or original.is_symlink():
                raise ValueError("报告附件缺失或为符号链接，停止汇总")
            previous = attachments.get(source)
            if previous and previous.read_bytes() != original.read_bytes():
                raise ValueError("同名附件内容冲突，不能静默覆盖")
            attachments[source] = original
    output.mkdir(parents=True, exist_ok=True)
    for path, data in entries:
        target = output / path.name
        if target.exists():
            raise ValueError("结果文件名称冲突，停止汇总")
        target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    for name, original in attachments.items():
        shutil.copy2(original, output / name)
    counts = dict(Counter(data["status"] for _, _, data in selected.values()))
    manifest = {
        "selection": "latest completion regardless of status; never best pass",
        "source_directories": [str(root) for root in roots],
        "selected_count": len(selected),
        "statuses": counts,
    }
    (output / "selection-audit.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return counts


def main() -> None:
    """从命令行汇总独立批次，默认拒绝覆盖且只输出计数，不打印结果正文。"""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(select_latest(args.inputs, args.output), ensure_ascii=False))


if __name__ == "__main__":
    main()
