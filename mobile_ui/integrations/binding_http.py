from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class BindingApiError(RuntimeError):
    """只携带固定错误类型，不包含请求、响应正文或令牌。"""


class BindingProtocolError(BindingApiError):
    """接口身份、状态或回执不符合约定。"""


class NoRedirect(HTTPRedirectHandler):
    """授权接口不自动跳转，避免把访问令牌转发给其他地址。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """拒绝重定向，保留原请求的失败结果。"""
        return None


def request_json(
    base_url: str,
    timeout: float,
    headers: dict[str, str],
    method: str,
    path: str,
    data: dict | None = None,
) -> tuple[dict, dict[str, str]]:
    """发送单次 JSON 请求；未知写入不重放，异常不回显敏感正文。"""
    request = Request(
        base_url.rstrip("/") + path,
        data=None if data is None else json.dumps(data).encode(),
        method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json", **headers},
    )
    try:
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(1_048_577)
            response_headers = {k.lower(): v for k, v in response.headers.items()}
    except HTTPError as error:
        raise BindingApiError(f"binding_api_http_{error.code}") from None
    except (URLError, OSError, TimeoutError):
        raise BindingApiError("binding_api_transport_unavailable") from None
    if len(raw) > 1_048_576:
        raise BindingProtocolError("response_too_large")
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeError):
        raise BindingProtocolError("response_not_json") from None
    if not isinstance(value, dict):
        raise BindingProtocolError("response_not_object")
    return value, response_headers
