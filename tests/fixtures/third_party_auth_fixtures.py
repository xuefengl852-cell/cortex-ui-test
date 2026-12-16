from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from mobile_ui.data import load_loona_variant_data


@dataclass(frozen=True)
class ThirdPartyAuthCase:
    """仅携带用例所需身份，不向 pytest 或 Allure 参数输出用户ID。"""

    provider: str
    expected_user_id: str = field(repr=False)
    timeout: int


def pytest_addoption(parser: pytest.Parser) -> None:
    """为必须人工完成真实系统认证的用例提供显式运行开关。"""

    parser.addoption(
        "--manual-auth",
        action="store_true",
        default=False,
        help="Allow assisted Apple/Google authentication on the physical device",
    )
    parser.addoption(
        "--automated-google",
        action="store_true",
        default=False,
        help="Use the configured test identity for Google without operator prompts",
    )
    parser.addoption(
        "--resume-third-party-auth",
        choices=("apple", "google"),
        default=None,
        help="Verify a manually confirmed existing provider session",
    )


@pytest.fixture()
def third_party_auth_case(request: pytest.FixtureRequest) -> ThirdPartyAuthCase:
    """先校验人工执行许可和预期身份，再允许创建需要人工参与的 UI 会话。"""

    provider = str(request.param)
    automatic_google = (
        provider == "google"
        and request.config.getoption("--automated-google", default=False) is True
    )
    if not request.config.getoption("--manual-auth") and not automatic_google:
        pytest.skip("授权用例需显式启用 --manual-auth 或 --automated-google")
    if provider not in {"apple", "google"}:
        raise ValueError("不支持的第三方登录提供商")
    data = load_loona_variant_data("global", "third_party_auth.yaml")
    values = data.get("providers", {}).get(provider, {})
    if values.get("enabled") is not True:
        pytest.skip(f"请在 third_party_auth.local.yaml 显式启用 {provider} 测试身份")
    identity = str(values.get("expected_user_id") or "").strip()
    if not identity.isascii() or not identity.isdigit() or not 8 <= len(identity) <= 32:
        pytest.skip(f"请先核验并填写 {provider}.expected_user_id，不接受只打开授权页")
    timeout = data.get("manual_wait_seconds", 180)
    if not isinstance(timeout, int) or isinstance(timeout, bool) or not 30 <= timeout <= 600:
        raise ValueError("manual_wait_seconds 必须是30到600之间的整数")
    return ThirdPartyAuthCase(provider, identity, timeout)


def announce_manual_auth(request: pytest.FixtureRequest, provider: str) -> None:
    """在 pytest 捕获输出时仍提示人工操作，但不显示任何账号凭据。"""

    message = f"\nMANUAL_AUTH_REQUIRED: 请在手机完成 {provider} 系统认证。\n"
    message += "不要在终端输入密码或验证码。"
    capture = request.config.pluginmanager.getplugin("capturemanager")
    if capture is None:
        print(message, flush=True)
    else:
        with capture.global_and_fixture_disabled():
            print(message, flush=True)
