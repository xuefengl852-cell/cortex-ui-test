from mobile_ui.data.yaml_loader import SensitiveTestData


def test_sensitive_test_data_hides_values_in_repr() -> None:
    """验证敏感测试数据在失败日志中不会暴露账号或密码。"""

    data = SensitiveTestData({"email": "test@example.com", "password": "secret"})

    assert repr(data) == "<sensitive test data redacted>"
    assert data["email"] == "test@example.com"
