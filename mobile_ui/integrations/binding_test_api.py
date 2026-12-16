from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from mobile_ui.config.binding_api import BindingApiSettings
from mobile_ui.integrations.binding_http import BindingProtocolError, request_json

FAULTS = ("access_token_expired", "grant_revoked", "insufficient_scope")
STATES = {"connected", "disconnected", "expired", "revoked", "insufficient_scope"}


@dataclass(frozen=True, repr=False)
class BindingRecord:
    """不含访问令牌的绑定回执，仅用于核对本次资源及实际后端状态。"""

    run_id: str
    binding_id: str
    identity: str
    state: str
    enabled: bool
    refresh_count: int


class BindingTestApi:
    """对接约定的非生产测试接口；这些路径是待后端实现的契约，不代表现有线上 API。"""

    PREFIX = "/test-support/v1"

    def __init__(self, settings: BindingApiSettings) -> None:
        """共享私有配置并禁用环境代理和重定向。"""
        self.settings = settings
        self.admitted = False

    @staticmethod
    def _run_id(value: str) -> str:
        """只接受规范 UUID 资源名，拒绝路径注入。"""
        try:
            canonical = str(UUID(value))
        except (ValueError, TypeError, AttributeError):
            raise BindingProtocolError("invalid_run_id") from None
        if canonical != value:
            raise BindingProtocolError("invalid_run_id")
        return canonical

    @staticmethod
    def _no_credentials(value: object) -> None:
        """拒绝返回实际 OAuth 凭据的接口响应，测试端仅使用后端引用。"""
        if isinstance(value, dict):
            if {str(k).lower().replace("_", "").replace("-", "") for k in value} & {
                "accesstoken",
                "refreshtoken",
                "clientsecret",
                "authorizationcode",
                "idtoken",
            }:
                raise BindingProtocolError("credentials_exposed_in_response")
            for item in value.values():
                BindingTestApi._no_credentials(item)
        elif isinstance(value, list):
            for item in value:
                BindingTestApi._no_credentials(item)

    def _request(self, method: str, path: str, data: dict | None = None) -> dict[str, Any]:
        """执行单次 JSON 请求，不在异常中回显响应内容，也不盲目重试未知写入。"""
        if path != "/capabilities" and not self.admitted:
            raise BindingProtocolError("test_backend_not_admitted")
        value, _ = request_json(
            self.settings.base_url,
            self.settings.timeout_seconds,
            {"Authorization": "Bearer " + self.settings.token},
            method,
            self.PREFIX + path,
            data,
        )
        self._no_credentials(value)
        return value

    def admit(self, services: tuple[str, ...], *, faults: bool = False) -> None:
        """只接受声明了相同环境和模式的测试服务，生产服务及缺失能力均拒绝。"""
        self.settings.require_services(services)
        self.admitted = False
        data = self._request("GET", "/capabilities")

        def members(name: str) -> set[str]:
            """拒绝非字符串能力列表，不能从错误响应推断已接通。"""
            values = data.get(name)
            if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
                raise BindingProtocolError("invalid_backend_capabilities")
            return set(values)

        required = {"prepare", "query", "cleanup", "probe"} | (
            {"inject_fault", "probe"} if faults else set()
        )
        if (
            data.get("contract_version") != "1"
            or data.get("environment") not in {"test", "staging"}
            or data.get("environment_id") != self.settings.environment_id
            or self.settings.provider_mode not in members("provider_modes")
            or not set(services) <= members("services")
            or not required <= members("operations")
        ):
            raise BindingProtocolError("test_backend_admission_failed")
        self.admitted = True

    def _owned(self, data: dict, run_id: str, service: str) -> None:
        """逐项核对资源回执，不使用服务端返回的陌生 ID 发起清理。"""
        if not self.admitted:
            raise BindingProtocolError("test_backend_not_admitted")
        if any(
            data.get(k) != v
            for k, v in {
                "run_id": run_id,
                "user_id": self.settings.user_id,
                "service": service,
                "provider_mode": self.settings.provider_mode,
            }.items()
        ):
            raise BindingProtocolError("binding_owner_mismatch")

    def create_run(self, run_id: str, service: str) -> None:
        """使用测试端预先登记的 UUID 创建租期，重复同一请求必须由后端幂等处理。"""
        self._run_id(run_id)
        self.settings.require_services((service,))
        if not self.admitted:
            raise BindingProtocolError("test_backend_not_admitted")
        data = self._request(
            "POST",
            "/runs",
            {
                "run_id": run_id,
                "user_id": self.settings.user_id,
                "service": service,
                "provider_mode": self.settings.provider_mode,
                "ttl_seconds": self.settings.ttl_seconds,
            },
        )
        self._owned(data, run_id, service)

    def _record(self, data: dict, run_id: str, service: str) -> BindingRecord:
        """验证绑定、状态及回执类型，缺失字段不作为默认成功。"""
        self._owned(data, run_id, service)
        if (
            data.get("owner_run_id") != run_id
            or data.get("state") not in STATES
            or not isinstance(data.get("binding_id"), str)
            or not data["binding_id"]
            or not isinstance(data.get("identity"), str)
            or not data["identity"]
            or type(data.get("enabled")) is not bool
            or type(data.get("refresh_count")) is not int
            or data["refresh_count"] < 0
        ):
            raise BindingProtocolError("invalid_binding_receipt")
        return BindingRecord(
            run_id,
            data["binding_id"],
            data["identity"],
            data["state"],
            data["enabled"],
            data["refresh_count"],
        )

    def prepare(self, run_id: str, service: str) -> BindingRecord:
        """仅准备当前运行的绑定；后端必须在已有外部绑定时返回冲突。"""
        self._run_id(run_id)
        data = self._request(
            "PUT",
            f"/runs/{run_id}/binding",
            {
                "credential_alias": self.settings.credential_aliases[service],
                "expected_unbound": True,
            },
        )
        return self._record(data, run_id, service)

    def query(self, run_id: str, service: str) -> BindingRecord:
        """查询本轮绑定或已断开的同一逻辑记录，不返回 provider token。"""
        data = self._request("GET", f"/runs/{self._run_id(run_id)}/binding")
        return self._record(data, run_id, service)

    def inject_fault(self, run_id: str, service: str, fault: str) -> BindingRecord:
        """只在测试环境为本轮资源注入约定故障，不触碰真实 Google 网站。"""
        if fault not in FAULTS:
            raise BindingProtocolError("unsupported_binding_fault")
        data = self._request("POST", f"/runs/{self._run_id(run_id)}/fault", {"fault": fault})
        return self._record(data, run_id, service)

    def probe(self, run_id: str, service: str) -> BindingRecord:
        """要求后端执行只读 provider 探测；real 模式必须实际使用对应授权凭据。"""
        data = self._request("POST", f"/runs/{self._run_id(run_id)}/probe", {})
        return self._record(data, run_id, service)

    def cleanup(self, run_id: str, service: str) -> None:
        """要求后端幂等清理本轮资源；没有明确恢复回执时保留恢复义务。"""
        self.settings.require_services((service,))
        data = self._request(
            "POST",
            f"/runs/{self._run_id(run_id)}/cleanup",
            {
                "user_id": self.settings.user_id,
                "service": service,
                "provider_mode": self.settings.provider_mode,
            },
        )
        self._owned(data, run_id, service)
        if data.get("cleaned") is not True or data.get("foreign_bindings_unchanged") is not True:
            raise BindingProtocolError("binding_cleanup_unconfirmed")
