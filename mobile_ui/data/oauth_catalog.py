from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class OAuthService:
    """描述正式应用服务与提供商，不包含账号、授权码或令牌。"""

    name: str
    provider: str
    domains: tuple[str, ...]


# 微软官方认证端点清单：
# https://learn.microsoft.com/azure/azure-portal/azure-portal-safelist-urls
MICROSOFT_AUTH_DOMAINS = ("microsoftonline.com", "live.com", "login.microsoft.com")


OAUTH_SERVICES = (
    OAuthService("Gmail", "google", ("google.com",)),
    OAuthService("Google Calendar", "google", ("google.com",)),
    OAuthService("Google Drive", "google", ("google.com",)),
    OAuthService("Google Contacts", "google", ("google.com",)),
    OAuthService("Slack", "slack", ("slack.com",)),
    OAuthService("Notion", "notion", ("notion.so", "notion.com")),
    OAuthService("Outlook Mail", "microsoft", MICROSOFT_AUTH_DOMAINS),
    OAuthService("Outlook Calendar", "microsoft", MICROSOFT_AUTH_DOMAINS),
    OAuthService("Outlook People", "microsoft", MICROSOFT_AUTH_DOMAINS),
    OAuthService("Microsoft Teams", "microsoft", MICROSOFT_AUTH_DOMAINS),
    OAuthService("Microsoft To Do", "microsoft", MICROSOFT_AUTH_DOMAINS),
    OAuthService("ClickUp", "clickup", ("clickup.com",)),
    OAuthService("Zoom", "zoom", ("zoom.us",)),
)
OAUTH_SERVICE_BY_NAME = {service.name: service for service in OAUTH_SERVICES}
APPLICATION_SERVICE_NAMES = (*OAUTH_SERVICE_BY_NAME, "其他邮箱")
# 0.9.3 仍可能展示已取消的卡片。仅用于划分卡片边界。
APPLICATION_CARD_TITLES = (*APPLICATION_SERVICE_NAMES, "Google Docs")


def provider_host_allowed(host: str, domains: tuple[str, ...]) -> bool:
    """按域名边界校验授权网站，拒绝相似域名、用户信息及非主机格式。"""

    normalized = host.lower().removesuffix(".")
    if not normalized or any(character in normalized for character in "/:@?#\\"):
        return False
    return any(normalized == domain or normalized.endswith(f".{domain}") for domain in domains)


def authorization_host(value: str) -> str:
    """只解析地址栏主机，不向日志返回查询参数、授权码或令牌。"""

    normalized = value.lstrip("\u200e").strip()
    if not normalized:
        return ""
    try:
        parsed = urlsplit(normalized if "://" in normalized else f"https://{normalized}")
        if parsed.scheme != "https" or parsed.username or parsed.password:
            return ""
        return (parsed.hostname or "").lower().removesuffix(".")
    except ValueError:
        return ""
