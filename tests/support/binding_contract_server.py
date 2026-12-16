from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from mobile_ui.config.binding_api import AUTOMATED_BINDING_SERVICES


class BindingContractServer:
    """仅供本机 HTTP 契约测试的替身，不连接 Google，也不代表 Loona 后端已实现测试接口。"""

    def __init__(self) -> None:
        """为每个测试分配独立内存、监听端口和事件记录。"""
        self.runs: dict[str, dict] = {}
        self.tombstones: dict[str, dict] = {}
        self.events: list[tuple[str, str, dict]] = []
        self.mode = "mock"
        self.environment = "test"
        self.cleanup_fails = False
        self.lose_write_response = False
        self.create_failure = ""
        self.expose_secret = False
        self.wrong_owner = False
        self.degraded_accounts = False
        self.foreign_binding = {"id": "unrelated-existing-binding", "enabled": True}
        parent = self

        class Handler(BaseHTTPRequestHandler):
            """把真实 HTTP 请求交给测试内存模型，关闭默认请求日志。"""

            def log_message(self, format, *args):
                """测试日志不输出授权头、查询参数或账户。"""
                return

            def do_GET(self):
                """处理读取请求。"""
                self.handle_request()

            def do_POST(self):
                """处理创建、故障注入和只读探测。"""
                self.handle_request()

            def do_PUT(self):
                """处理绑定准备和启停更新。"""
                self.handle_request()

            def do_DELETE(self):
                """处理本轮清理和指定账户解绑。"""
                self.handle_request()

            def handle_request(self):
                """保留实际线协议供断言，不为非法请求生成成功结果。"""
                parsed = urlsplit(self.path)
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length)) if length else {}
                parent.events.append((self.command, self.path, body))
                token = self.headers.get("Authorization")
                expected = (
                    "Bearer fake-support-token"
                    if parsed.path.startswith("/test-support/")
                    else "Bearer fake-bff-token"
                )
                login = parsed.path == "/api/v1/auth/login"
                if not login and token != expected:
                    self.respond(401, {"error": "secret-body-must-not-escape"})
                    return
                if parsed.path == "/test-support/v1/capabilities":
                    self.respond(
                        200,
                        {
                            "contract_version": "1",
                            "environment": parent.environment,
                            "environment_id": "local-contract",
                            "provider_modes": [parent.mode],
                            "services": list(AUTOMATED_BINDING_SERVICES),
                            "operations": ["prepare", "query", "cleanup", "inject_fault", "probe"],
                        },
                    )
                    return
                if login:
                    if body != {"email": {"email": "test@example.test", "password": "fake-login"}}:
                        self.respond(401, {"error": "secret-body-must-not-escape"})
                    else:
                        self.respond(
                            200,
                            {"access_token": "fake-bff-token", "user": {"user_id": "123456789"}},
                            region=True,
                        )
                    return
                if parsed.path == "/api/v1/user":
                    self.respond(200, {"user": {"user_id": "123456789"}})
                    return
                if parsed.path == "/api/v2/integrations":
                    items = []
                    for index, service in enumerate(AUTOMATED_BINDING_SERVICES):
                        records = [
                            r
                            for r in parent.runs.values()
                            if r["service"] == service and r.get("binding_id")
                        ]
                        record = records[0] if records else None
                        active = record and record.get("state") in {"connected", "expired"}
                        accounts = []
                        if active and not parent.degraded_accounts:
                            accounts = [
                                {
                                    "authorized_account": record["identity"],
                                    "status": "AUTHORIZED" if record["enabled"] else "DISABLED",
                                }
                            ]
                        items.append(
                            {
                                "name": service,
                                "provider": f"provider_{index}",
                                "app": f"app_{index}",
                                "status": (2 if record["enabled"] else 3) if active else 1,
                                "accounts": accounts,
                            }
                        )
                    self.respond(200, {"items": items})
                    return
                if parsed.path.startswith("/api/v1/user/oauth/"):
                    provider = parsed.path.split("/")[5]
                    query = parse_qs(parsed.query)
                    app = body.get("app") if self.command == "PUT" else query.get("app", [None])[0]
                    matched = None
                    for index, service in enumerate(AUTOMATED_BINDING_SERVICES):
                        if provider == f"provider_{index}" and app == f"app_{index}":
                            matched = next(
                                (r for r in parent.runs.values() if r["service"] == service), None
                            )
                    if not matched:
                        self.respond(404, {})
                        return
                    if self.command == "PUT":
                        matched["enabled"] = not body["disabled"]
                    elif query.get("account") == [matched.get("identity")]:
                        matched["state"] = "disconnected"
                    else:
                        self.respond(409, {})
                        return
                    self.respond(200, {})
                    return
                prefix = "/test-support/v1/runs"
                if parsed.path == prefix and self.command == "POST":
                    run_id = body["run_id"]
                    if run_id in parent.tombstones:
                        self.respond(409, {})
                        return
                    if parent.create_failure == "before_write":
                        self.respond(503, {})
                        return
                    parent.runs.setdefault(run_id, {**body})
                    if parent.create_failure == "after_write":
                        self.close_connection = True
                        return
                    self.respond(200, parent.runs[run_id])
                    return
                pieces = parsed.path.removeprefix(prefix + "/").split("/")
                if (
                    parsed.path.startswith(prefix + "/")
                    and len(pieces) == 2
                    and pieces[1] == "cleanup"
                    and self.command == "POST"
                ):
                    run_id = pieces[0]
                    owner = {"run_id": run_id, **body}
                    record = parent.runs.get(run_id) or parent.tombstones.get(run_id)
                    if record and any(record.get(k) != v for k, v in owner.items()):
                        self.respond(409, {})
                    elif parent.cleanup_fails:
                        self.respond(503, {"error": "secret-body-must-not-escape"})
                    else:
                        parent.runs.pop(run_id, None)
                        parent.tombstones[run_id] = owner
                        self.respond(
                            200, {**owner, "cleaned": True, "foreign_bindings_unchanged": True}
                        )
                    return
                if not parsed.path.startswith(prefix + "/") or pieces[0] not in parent.runs:
                    self.respond(404, {})
                    return
                run_id = pieces[0]
                record = parent.runs[run_id]
                operation = pieces[-1]
                if operation == "binding" and self.command == "PUT":
                    if record.get("state") in {"connected", "expired"}:
                        self.respond(409, {})
                        return
                    record.update(
                        {
                            "binding_id": "owned-" + run_id,
                            "owner_run_id": run_id,
                            "identity": "test@example.test",
                            "state": "connected",
                            "enabled": True,
                            "refresh_count": 0,
                        }
                    )
                    if parent.lose_write_response:
                        parent.lose_write_response = False
                        self.close_connection = True
                        return
                elif operation == "fault":
                    record["state"] = {
                        "access_token_expired": "expired",
                        "grant_revoked": "revoked",
                        "insufficient_scope": "insufficient_scope",
                    }[body["fault"]]
                elif operation == "probe" and record.get("state") == "expired":
                    record["state"] = "connected"
                    record["refresh_count"] += 1
                value = dict(record)
                if parent.expose_secret:
                    value["refresh_token"] = "secret-body-must-not-escape"
                if parent.wrong_owner:
                    value["owner_run_id"] = "foreign-owner"
                self.respond(200, value)

            def respond(self, status, value, *, region=False):
                """返回可检查的 JSON 报文，不回显请求中的真实凭据。"""
                payload = json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                if region:
                    self.send_header("x-md-global-region", "contract-region")
                self.end_headers()
                self.wfile.write(payload)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = Thread(
            target=lambda: self.server.serve_forever(poll_interval=0.01), daemon=True
        )

    def start(self) -> BindingContractServer:
        """启动仅监听回环地址的契约替身。"""
        self.thread.start()
        return self

    def close(self) -> None:
        """只关闭当前测试创建的服务和线程。"""
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
