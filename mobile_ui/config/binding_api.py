from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from dotenv import load_dotenv

from mobile_ui.config.settings import PROJECT_ROOT
from mobile_ui.integrations.keychain import read_keychain_secret

AUTOMATED_BINDING_SERVICES = (
    "Gmail",
    "Google Calendar",
    "Google Contacts",
    "Google Drive",
    "Notion",
    "其他邮箱",
)
# 邮箱 IMAP 凭据和 Notion 的生命周期不能直接套用 Google 刷新令牌语义。
GOOGLE_BINDING_SERVICES = AUTOMATED_BINDING_SERVICES[:4]
DEFAULT_BINDING_API_CONFIG = PROJECT_ROOT / "test_data/loona/global/binding_api.local.yaml"


def validate_base_url(value: str) -> None:
    """验证接口地址，只允许加密连接或本机契约测试。"""
    url = urlsplit(value)
    local = url.hostname in {"localhost", "127.0.0.1", "::1"}
    if (
        not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
        or (url.scheme != "https" and not (local and url.scheme == "http"))
    ):
        raise ValueError("绑定接口需要 HTTPS 地址；仅本机契约测试允许 HTTP")


@dataclass(frozen=True, repr=False)
class BindingApiSettings:
    """测试后端连接配置；凭据只从环境变量或钥匙串读取，不随对象打印。"""

    base_url: str
    environment_id: str
    user_id: str
    token: str = field(repr=False)
    credential_aliases: dict[str, str] = field(repr=False)
    expected_identities: dict[str, str] = field(default_factory=dict, repr=False)
    provider_mode: str = "mock"
    timeout_seconds: float = 10
    ttl_seconds: int = 1800

    def __post_init__(self) -> None:
        """核对地址、独立用户和模式，避免错误配置产生未知范围的写入。"""

        validate_base_url(self.base_url)
        if not self.environment_id.strip() or self.environment_id.lower() in {"prod", "production"}:
            raise ValueError("必须配置明确的非生产 environment_id")
        if (
            not self.user_id.isascii()
            or not self.user_id.isdigit()
            or not 8 <= len(self.user_id) <= 32
        ):
            raise ValueError("必须配置专用 Loona 数字用户 ID")
        if not self.token or "\n" in self.token or "\r" in self.token:
            raise ValueError("缺少有效的测试接口访问令牌")
        if self.provider_mode not in {"mock", "real"}:
            raise ValueError("provider_mode 只支持 mock 或 real")
        if not 0 < self.timeout_seconds <= 30 or not 60 <= self.ttl_seconds <= 3600:
            raise ValueError("接口超时或测试租期超出支持范围")
        if any(k not in AUTOMATED_BINDING_SERVICES for k in self.credential_aliases):
            raise ValueError("绑定配置包含不支持的服务")

    def require_services(self, services: tuple[str, ...]) -> None:
        """在请求接口前要求每个执行服务都有后端凭据引用，不使用实际 token 代替引用。"""

        if not services or any(s not in AUTOMATED_BINDING_SERVICES for s in services):
            raise ValueError("请选择当前支持的应用服务")
        missing = [s for s in services if not self.credential_aliases.get(s)]
        if missing:
            raise ValueError("缺少后端 credential_alias：" + "、".join(missing))
        if any(not self.expected_identities.get(s) for s in services):
            raise ValueError("缺少已核验的后端 expected_identities，不从 SSO 邮箱猜测绑定身份")


def load_binding_api_settings(path: Path | None = None) -> BindingApiSettings:
    """加载私有测试配置；示例文件不会自动成为可执行环境。"""

    load_dotenv(PROJECT_ROOT / ".env")
    source = path or DEFAULT_BINDING_API_CONFIG
    if not source.is_file():
        raise ValueError("缺少 binding_api.local.yaml；请先配置实际测试后端，不能使用示例冒充")
    raw = _read_config(source)
    data = raw.get("binding_api") if isinstance(raw, dict) else None
    if not isinstance(data, dict):
        raise ValueError("绑定测试配置需要 binding_api 映射")
    token = os.getenv(str(data.get("token_env") or "LOONA_BINDING_API_TOKEN"), "")
    if not token and data.get("keychain_service") and data.get("keychain_account"):
        token = read_keychain_secret(str(data["keychain_service"]), str(data["keychain_account"]))
    aliases = data.get("credential_aliases", {})
    identities = data.get("expected_identities", {})
    if not isinstance(aliases, dict) or not isinstance(identities, dict):
        raise ValueError("credential_aliases 与 expected_identities 必须为服务映射")
    return BindingApiSettings(
        base_url=str(data.get("base_url") or "").rstrip("/"),
        environment_id=str(data.get("environment_id") or ""),
        user_id=str(data.get("user_id") or ""),
        token=token,
        credential_aliases={str(k): str(v or "").strip() for k, v in aliases.items()},
        expected_identities={str(k): str(v or "").strip() for k, v in identities.items()},
        provider_mode=str(data.get("provider_mode") or "mock"),
        timeout_seconds=float(data.get("timeout_seconds", 10)),
        ttl_seconds=int(data.get("ttl_seconds", 1800)),
    )


@dataclass(frozen=True, repr=False)
class BffApiSettings:
    """来自 DeskMate BFF 已发布协议的会话配置，不使用测试管理令牌代替用户令牌。"""

    base_url: str
    user_id: str
    app_version: str
    language: str = "zh-Hans"
    region: str = ""
    token: str = field(default="", repr=False)
    timeout_seconds: float = 10

    def __post_init__(self) -> None:
        """验证用户和公共 Header，禁止空版本及 Header 换行。"""
        validate_base_url(self.base_url)
        values = (self.app_version, self.language, self.region, self.token)
        if not self.app_version or not self.language or any("\n" in s or "\r" in s for s in values):
            raise ValueError("BFF 版本、语言或 Header 配置无效")
        if (
            not self.user_id.isascii()
            or not self.user_id.isdigit()
            or not 8 <= len(self.user_id) <= 32
        ):
            raise ValueError("BFF 需要专用 Loona 数字用户 ID")
        if not 0 < self.timeout_seconds <= 30:
            raise ValueError("BFF 超时配置无效")


def load_bff_api_settings(path: Path | None = None) -> BffApiSettings:
    """加载与测试包相同环境的 BFF 配置，用户令牌可以通过正常邮箱登录获取。"""
    load_dotenv(PROJECT_ROOT / ".env")
    source = path or DEFAULT_BINDING_API_CONFIG
    if not source.is_file():
        raise ValueError("缺少 binding_api.local.yaml 中的 BFF 测试环境配置")
    raw = _read_config(source)
    data = raw.get("bff")
    if not isinstance(data, dict):
        raise ValueError("绑定测试配置需要 bff 映射")
    token = os.getenv(str(data.get("token_env") or "LOONA_BFF_ACCESS_TOKEN"), "")
    return BffApiSettings(
        base_url=str(data.get("base_url") or "").rstrip("/"),
        user_id=str(data.get("user_id") or ""),
        app_version=str(data.get("app_version") or ""),
        region=str(data.get("region") or ""),
        token=token,
        language=str(data.get("language") or "zh-Hans"),
        timeout_seconds=float(data.get("timeout_seconds", 10)),
    )


def _read_config(source: Path) -> dict:
    """只返回结构正确的配置，解析错误不回显私有 YAML 正文。"""
    try:
        value = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (yaml.YAMLError, UnicodeError):
        raise ValueError("绑定测试配置 YAML 无效，请在本机核对") from None
    if not isinstance(value, dict):
        raise ValueError("绑定测试配置需要顶层映射")
    return value
