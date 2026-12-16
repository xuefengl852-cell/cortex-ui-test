from __future__ import annotations

from typing import Any

import yaml

from mobile_ui.config import PROJECT_ROOT


class SensitiveTestData(dict[str, Any]):
    """行为与字典一致，但在测试失败输出中隐藏账号、密码和邮箱凭据。"""

    def __repr__(self) -> str:
        """返回固定脱敏文本，避免 pytest 展示私有配置内容。"""

        return "<sensitive test data redacted>"


def _merge_mappings(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """递归合并两个字典，并让本地配置覆盖公共配置。"""

    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_mappings(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_yaml_data(relative_path: str) -> dict[str, Any]:
    """从项目级 test_data 目录加载并校验 YAML 测试数据。"""

    data_path = PROJECT_ROOT / "test_data" / relative_path
    with data_path.open(encoding="utf-8") as data_file:
        data = yaml.safe_load(data_file) or {}
    if not isinstance(data, dict):
        raise TypeError(f"Expected a mapping in test data file: {data_path}")
    return data


def load_optional_yaml_data(relative_path: str) -> dict[str, Any]:
    """加载可选 YAML 数据文件，文件不存在时返回空字典。"""

    data_path = PROJECT_ROOT / "test_data" / relative_path
    if not data_path.exists():
        return {}
    return load_yaml_data(relative_path)


def load_loona_variant_data(variant: str, file_name: str) -> dict[str, Any]:
    """加载 Loona 指定版本的公共数据，并合并不进入 Git 的本地敏感数据。"""

    normalized_variant = variant.strip().lower()
    if normalized_variant not in {"global", "cn"}:
        raise ValueError(f"不支持的 Loona 数据版本：{variant}")

    public_path = f"loona/{normalized_variant}/{file_name}"
    local_name = file_name.removesuffix(".yaml") + ".local.yaml"
    local_path = f"loona/{normalized_variant}/{local_name}"
    return SensitiveTestData(
        _merge_mappings(
            load_yaml_data(public_path),
            load_optional_yaml_data(local_path),
        )
    )
