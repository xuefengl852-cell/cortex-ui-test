from typing import Any

import pytest

from mobile_ui.data import load_loona_variant_data, load_yaml_data
from mobile_ui.data.agent_accounts import AgentAccount, load_agent_accounts
from mobile_ui.integrations import ImapVerificationCodeReader, ImapVerificationSettings
from mobile_ui.integrations.keychain import read_keychain_secret


def _load_auth_data(variant: str) -> dict[str, Any]:
    """加载指定版本的认证配置，并从钥匙串读取显式配置的登录和注册密码。"""

    data = load_loona_variant_data(variant, "auth.yaml")
    for section in ("login", "registration"):
        entry = data.get(section, {})
        service = str(entry.get("password_keychain_service") or "").strip()
        if not service:
            continue
        account = str(entry.get("email") or entry.get("account") or "").strip()
        password = read_keychain_secret(service, account) if account else ""
        if not password:
            pytest.fail(f"{variant}.{section} 缺少账号或钥匙串密码，请检查本地配置", pytrace=False)
        data[section] = {**entry, "password": password}
    return data


@pytest.fixture(scope="session")
def loona_test_data() -> dict[str, Any]:
    """加载并共享 Loona 用例所需的 YAML 测试数据。"""

    return load_yaml_data("loona.yaml")


@pytest.fixture(scope="session")
def global_auth_data() -> dict[str, Any]:
    """加载国际版认证公共数据和本地敏感账号数据。"""

    return _load_auth_data("global")


@pytest.fixture(scope="session")
def global_email_auth_cases() -> dict[str, Any]:
    """读取已走查的邮箱认证提示与可选产品规则，不把未确认规则补成猜测值。"""

    return load_loona_variant_data("global", "email_auth.yaml")


@pytest.fixture(scope="session")
def cn_auth_data() -> dict[str, Any]:
    """加载国内版认证公共数据和本地敏感账号数据。"""

    return _load_auth_data("cn")


@pytest.fixture(scope="session")
def agent_service_accounts() -> dict[str, AgentAccount]:
    """优先从国际版本地私有 YAML 加载第三方服务账号，不写入测试报告。"""

    try:
        return load_agent_accounts()
    except FileNotFoundError:
        pytest.skip("请填写 test_data/loona/global/app_management.local.yaml")


@pytest.fixture(scope="session")
def global_verification_code_reader(
    global_auth_data: dict[str, Any],
) -> ImapVerificationCodeReader:
    """创建从国际版测试邮箱读取一次性验证码的 IMAP 客户端。"""

    settings = ImapVerificationSettings.from_mapping(global_auth_data.get("verification_email", {}))
    return ImapVerificationCodeReader(settings)


@pytest.fixture(scope="session")
def global_password_reset_code_reader(
    global_auth_data: dict[str, Any],
) -> ImapVerificationCodeReader:
    """为独立的国际版重置账号创建 163 邮箱验证码读取器。"""

    reset_data = global_auth_data.get("password_reset", {})
    settings = ImapVerificationSettings.from_mapping(reset_data.get("verification_email", {}))
    return ImapVerificationCodeReader(settings)
