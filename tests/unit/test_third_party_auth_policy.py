from __future__ import annotations

from unittest.mock import Mock

import pytest

from tests.fixtures import third_party_auth_fixtures as fixtures


def make_request() -> Mock:
    """创建已显式允许人工认证的请求替身，不访问手机。"""

    request = Mock()
    request.param = "apple"
    request.config.getoption.return_value = True
    return request


def make_data(identity="1234567890123456789", timeout=180) -> dict:
    """生成只用于单元测试的虚构身份配置。"""

    return {
        "manual_wait_seconds": timeout,
        "providers": {"apple": {"enabled": True, "expected_user_id": identity}},
    }


def test_manual_auth_needs_an_explicit_cli_flag(monkeypatch) -> None:
    """验证普通回归不会自动要求用户输入系统密码或弹出人工认证。"""

    request = make_request()
    request.config.getoption.return_value = False
    loader = Mock()
    monkeypatch.setattr(fixtures, "load_loona_variant_data", loader)
    with pytest.raises(pytest.skip.Exception, match="--manual-auth"):
        fixtures.third_party_auth_case.__wrapped__(request)
    loader.assert_not_called()


@pytest.mark.parametrize("identity", ("", "用户 ID", "123", "１２３４５６７８９"))
def test_manual_auth_requires_a_preverified_numeric_identity(monkeypatch, identity) -> None:
    """验证缺少预期身份时跳过，不把仅打开系统登录页当成成功。"""

    monkeypatch.setattr(fixtures, "load_loona_variant_data", lambda *_: make_data(identity))
    with pytest.raises(pytest.skip.Exception, match="expected_user_id"):
        fixtures.third_party_auth_case.__wrapped__(make_request())


@pytest.mark.parametrize("timeout", (True, "180", 29, 601))
def test_manual_auth_has_a_bounded_integer_timeout(monkeypatch, timeout) -> None:
    """验证等待上限明确，不接受布尔值、文本或无限人工等待。"""

    monkeypatch.setattr(fixtures, "load_loona_variant_data", lambda *_: make_data(timeout=timeout))
    with pytest.raises(ValueError, match="30到600"):
        fixtures.third_party_auth_case.__wrapped__(make_request())


def test_manual_auth_case_hides_the_identity(monkeypatch) -> None:
    """验证用例对象字符串不包含真实用户ID，避免参数和错误输出泄露身份。"""

    monkeypatch.setattr(fixtures, "load_loona_variant_data", lambda *_: make_data())
    case = fixtures.third_party_auth_case.__wrapped__(make_request())
    assert case.provider == "apple"
    assert case.timeout == 180
    assert "1234567890123456789" not in repr(case)


@pytest.mark.parametrize("enabled", (False, "true"))
def test_manual_auth_does_not_infer_identity_permission(monkeypatch, enabled) -> None:
    """验证必须显式布尔启用测试身份，不将字符串或默认状态视为许可。"""

    data = make_data()
    data["providers"]["apple"]["enabled"] = enabled
    monkeypatch.setattr(fixtures, "load_loona_variant_data", lambda *_: data)
    with pytest.raises(pytest.skip.Exception, match="显式启用"):
        fixtures.third_party_auth_case.__wrapped__(make_request())


@pytest.mark.parametrize("provider", (None, "google"))
def test_session_checkpoint_needs_the_matching_operator_confirmation(provider) -> None:
    """验证已登录本身不能证明Apple认证来源，必须显式承接对应提供商会话。"""

    from tests.auth.global_app.test_global_third_party_session_checkpoint import (
        confirmed_third_party_case,
    )

    request = make_request()
    request.config.getoption.return_value = provider
    case = fixtures.ThirdPartyAuthCase("apple", "1234567890123456789", 180)
    with pytest.raises(pytest.skip.Exception, match="来源需显式"):
        confirmed_third_party_case.__wrapped__(case, request)


def test_session_checkpoint_accepts_the_confirmed_provider_only() -> None:
    """验证匹配的操作者声明只用于现有会话验收，不改写配置或预期身份。"""

    from tests.auth.global_app.test_global_third_party_session_checkpoint import (
        confirmed_third_party_case,
    )

    request = make_request()
    request.config.getoption.return_value = "apple"
    case = fixtures.ThirdPartyAuthCase("apple", "1234567890123456789", 180)
    assert confirmed_third_party_case.__wrapped__(case, request) is case


def test_manual_auth_rejects_unknown_providers_before_loading_credentials(monkeypatch) -> None:
    """验证不支持的提供商在读取私有配置或进行设备交互前即被拒绝。"""

    request = make_request()
    request.param = "unknown-provider"
    loader = Mock()
    monkeypatch.setattr(fixtures, "load_loona_variant_data", loader)
    with pytest.raises(ValueError, match="不支持"):
        fixtures.third_party_auth_case.__wrapped__(request)
    loader.assert_not_called()
