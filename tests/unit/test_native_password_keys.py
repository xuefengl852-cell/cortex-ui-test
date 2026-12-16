import pytest

from mobile_ui.pages.loona.auth_base_page import AuthBasePage


@pytest.mark.parametrize(
    ("password", "expected"),
    (
        ("Aa1Z", [{"key": "a", "modifierFlags": 2}, "a", "1", {"key": "z", "modifierFlags": 2}]),
        ("lower123", list("lower123")),
        ("", []),
    ),
)
def test_native_password_case_has_explicit_modifiers(password, expected):
    """固定原生按键大小写回归，不能再用掩码长度相等代替输入内容一致。"""
    assert AuthBasePage.native_password_keys(password) == expected
