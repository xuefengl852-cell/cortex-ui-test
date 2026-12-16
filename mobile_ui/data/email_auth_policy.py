from __future__ import annotations

from collections.abc import Mapping


def password_length_for_case(policy: Mapping, case: str) -> int:
    """从公共规则推导最小、典型和最大密码长度，避免用例与数据文件各写一套边界。"""

    minimum = policy.get("password_min_length")
    maximum = policy.get("password_max_length")
    if type(minimum) is not int or type(maximum) is not int or minimum < 3 or minimum > maximum:
        raise ValueError("邮箱密码长度规则无效，停止生成测试密码")
    lengths = {"minimum": minimum, "typical": (minimum + maximum) // 2, "maximum": maximum}
    if case not in lengths:
        raise ValueError("未知邮箱密码边界类型")
    return lengths[case]
