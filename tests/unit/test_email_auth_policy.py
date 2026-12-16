from pathlib import Path

import pytest
import yaml

from mobile_ui.data.email_auth_policy import password_length_for_case
from tests.auth.global_app.test_global_email_auth_closure import required_message


@pytest.mark.parametrize(
    "minimum,maximum,expected",
    ((8, 16, (8, 12, 16)), (6, 18, (6, 12, 18))),
)
def test_password_boundaries_follow_the_data_file(minimum, maximum, expected) -> None:
    """验证边界随配置推导，当前实测规则与历史规则均不会依赖测试函数硬编码。"""

    policy = {"password_min_length": minimum, "password_max_length": maximum}
    assert (
        tuple(password_length_for_case(policy, case) for case in ("minimum", "typical", "maximum"))
        == expected
    )


@pytest.mark.parametrize("minimum,maximum", ((True, 16), (8, "16"), (2, 16), (16, 8)))
def test_invalid_password_policy_stops_test_data_generation(minimum, maximum) -> None:
    """验证无效长度配置在生成密码前被拒绝，不把配置错误误当作产品失败。"""

    with pytest.raises(ValueError):
        password_length_for_case(
            {"password_min_length": minimum, "password_max_length": maximum}, "typical"
        )


def test_unknown_password_case_is_not_silently_replaced() -> None:
    """验证未知边界名称明确失败，不静默落到其他长度造成漏测。"""

    with pytest.raises(ValueError):
        password_length_for_case({"password_min_length": 8, "password_max_length": 16}, "unknown")


@pytest.mark.parametrize(
    "flow_kind,key,expected",
    (
        (None, "password_required", "请输入密码"),
        ("registration", "password_confirmation_required", "请输入密码"),
        (
            "password_reset",
            "password_confirmation_required",
            "请确保两次输入的密码一致，且建议长度在8-16个字符",
        ),
        ("password_reset", "password_required", "请输入密码"),
    ),
)
def test_observed_password_messages_remain_separate_by_flow(flow_kind, key, expected) -> None:
    """验证真机观察到的注册及改密提示分别维护，流程差异不会污染公共必填断言。"""

    path = Path(__file__).resolve().parents[2] / "test_data/loona/global/email_auth.yaml"
    data = yaml.safe_load(path.read_text())
    assert required_message(data, key, flow_kind) == expected


def test_explicit_unknown_flow_message_does_not_inherit_a_guessed_expectation() -> None:
    """验证流程专用预期显式为空时标记未验收，不能悄悄套用其他流程提示。"""

    data = {
        "messages": {"password_required": "请输入密码"},
        "messages_by_flow": {"password_reset": {"password_required": None}},
    }
    with pytest.raises(pytest.skip.Exception):
        required_message(data, "password_required", "password_reset")
