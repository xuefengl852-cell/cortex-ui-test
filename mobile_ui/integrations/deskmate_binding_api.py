from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote, urlencode

from mobile_ui.config.binding_api import BffApiSettings
from mobile_ui.integrations.binding_http import BindingProtocolError, request_json


@dataclass(frozen=True, repr=False)
class IntegrationAccount:
    """账户域仅保留身份和启停状态，不保存连接配置或 provider token。"""

    identity: str
    status: str


@dataclass(frozen=True, repr=False)
class Integration:
    """绑定关系使用后端目录下发的 provider/app，避免从产品名称猜映射。"""

    name: str
    provider: str
    app: str
    status: int
    accounts: tuple[IntegrationAccount, ...]


class DeskMateBindingApi:
    """复用 emb.bff.deskmate 协议中的正常登录、目录、启停和应用解绑接口。"""

    def __init__(self, settings: BffApiSettings) -> None:
        """分开保存 BFF 用户会话与测试管理 API 凭据。"""
        self.settings = settings
        self.token, self.region = settings.token, settings.region

    def _request(self, method: str, path: str, data: dict | None = None, *, login=False) -> dict:
        """按 header_profiles.yaml 发送公共与认证 Header，不记录敏感响应。"""
        headers = {
            "x-md-global-language": self.settings.language,
            "x-md-global-app-version": self.settings.app_version,
        }
        if not login:
            if not self.token or not self.region:
                raise BindingProtocolError("bff_user_session_missing")
            headers.update(
                {"Authorization": "Bearer " + self.token, "x-md-global-region": self.region}
            )
        body, response_headers = request_json(
            self.settings.base_url,
            self.settings.timeout_seconds,
            headers,
            method,
            path,
            data,
        )
        if login:
            token = body.get("access_token")
            region = response_headers.get("x-md-global-region")
            user = body.get("user", {})
            if (
                not isinstance(token, str)
                or not token
                or "\n" in token
                or "\r" in token
                or not region
                or "\n" in region
                or "\r" in region
                or not isinstance(user, dict)
                or str(user.get("user_id", "")) != self.settings.user_id
            ):
                raise BindingProtocolError("bff_login_identity_or_region_mismatch")
            self.token, self.region = token, region
        return body

    def login(self, email: str, password: str) -> None:
        """通过普通邮箱登录取得测试用户会话，不冒用 Google 身份令牌。"""
        if not email or not password:
            raise BindingProtocolError("bff_email_login_not_configured")
        self._request(
            "POST",
            "/api/v1/auth/login",
            {"email": {"email": email, "password": password}},
            login=True,
        )

    def verify_user(self) -> None:
        """在任何 BFF 状态变更前独立读取并核对当前用户。"""
        body = self._request("GET", "/api/v1/user")
        user = body.get("user")
        if not isinstance(user, dict) or str(user.get("user_id", "")) != self.settings.user_id:
            raise BindingProtocolError("bff_user_identity_mismatch")

    def integrations(self) -> tuple[Integration, ...]:
        """读取 v2 主列表；账户明细降级为空时不能用概要状态冒充身份已验证。"""
        data = self._request("GET", "/api/v2/integrations")
        items = data.get("items")
        if not isinstance(items, list):
            raise BindingProtocolError("bff_integration_items_missing")
        result = []
        for item in items:
            if not isinstance(item, dict) or any(
                not isinstance(item.get(k), str) or not item[k] for k in ("name", "provider", "app")
            ):
                raise BindingProtocolError("bff_integration_identity_missing")
            if type(item.get("status")) is not int or item["status"] not in {0, 1, 2, 3}:
                raise BindingProtocolError("bff_integration_status_invalid")
            accounts = item.get("accounts", [])
            if not isinstance(accounts, list) or any(
                not isinstance(a, dict)
                or not isinstance(a.get("authorized_account"), str)
                or not a["authorized_account"]
                or a.get("status") not in {"AUTHORIZED", "DISABLED"}
                for a in accounts
            ):
                raise BindingProtocolError("bff_integration_accounts_invalid")
            result.append(
                Integration(
                    item["name"],
                    item["provider"],
                    item["app"],
                    item["status"],
                    tuple(
                        IntegrationAccount(a["authorized_account"], a["status"]) for a in accounts
                    ),
                )
            )
        keys = [(v.provider, v.app) for v in result]
        if len(keys) != len(set(keys)):
            raise BindingProtocolError("bff_integration_keys_duplicated")
        return tuple(result)

    def integration(self, name: str) -> Integration:
        """以当前 UI 对应的目录名称精确定位一个服务，不按邮箱或类别猜测。"""
        matches = [v for v in self.integrations() if v.name == name]
        if len(matches) != 1:
            raise BindingProtocolError("bff_integration_name_not_unique")
        return matches[0]

    def assert_identity(self, name: str, identity: str, *, enabled: bool = True) -> Integration:
        """同时核验概要和唯一账户的身份、状态，拒绝仅概要已连接的降级响应。"""
        value = self.integration(name)
        expected_status = "AUTHORIZED" if enabled else "DISABLED"
        if (
            value.status != (2 if enabled else 3)
            or len(value.accounts) != 1
            or value.accounts[0].identity != identity
            or value.accounts[0].status != expected_status
        ):
            raise BindingProtocolError("bff_bound_identity_or_status_mismatch")
        return value

    def set_enabled(self, name: str, identity: str, enabled: bool) -> None:
        """核对已有测试身份后切换应用状态，不能把启用开关当作创建授权。"""
        self.verify_user()
        value = self.integration(name)
        if len(value.accounts) != 1 or value.accounts[0].identity != identity:
            raise BindingProtocolError("bff_toggle_identity_mismatch")
        provider = quote(value.provider, safe="")
        self._request(
            "PUT",
            f"/api/v1/user/oauth/{provider}/status",
            {"app": value.app, "disabled": not enabled},
        )

    def disconnect_owned(self, name: str, identity: str) -> None:
        """仅供已确认本轮归属的调用者解绑指定账户，始终传 account 避免清空其他账户。"""
        self.verify_user()
        value = self.integration(name)
        if not any(a.identity == identity for a in value.accounts):
            raise BindingProtocolError("bff_disconnect_identity_mismatch")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", value.provider):
            raise BindingProtocolError("bff_provider_path_invalid")
        query = urlencode({"app": value.app, "account": identity})
        self._request("DELETE", f"/api/v1/user/oauth/{value.provider}/permissions?{query}")
