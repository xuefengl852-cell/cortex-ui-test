from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

from mobile_ui.integrations.binding_http import BindingProtocolError
from mobile_ui.integrations.binding_test_api import BindingRecord, BindingTestApi


class TestBindingLease:
    """在任何写入前持久登记恢复义务，只有后端明确清理成功才删除记录。"""

    __test__ = False

    def __init__(self, api: BindingTestApi, service: str, recovery_dir: Path) -> None:
        """为一个服务建立独立运行 ID，不采用运行前已有的绑定。"""
        self.api, self.service, self.directory = api, service, recovery_dir
        self.run_id = str(uuid4())
        self.path = recovery_dir / f"{self.run_id}.json"

    def _journal(self) -> None:
        """原子写入不含访问令牌的本地恢复记录，并限制文件权限。"""
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        data = {
            "version": 1,
            "run_id": self.run_id,
            "service": self.service,
            "user_id": self.api.settings.user_id,
            "environment_id": self.api.settings.environment_id,
            "provider_mode": self.api.settings.provider_mode,
            "backend_hash": hashlib.sha256(self.api.settings.base_url.encode()).hexdigest(),
        }
        temporary = self.path.with_suffix(".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w") as file:
            json.dump(data, file)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, self.path)

    def start(self) -> TestBindingLease:
        """登记后再请求创建租期，网络中断也能用预登记 ID 清理。"""
        self._journal()
        self.api.create_run(self.run_id, self.service)
        return self

    def prepare(self) -> BindingRecord:
        """准备当前已登记租期的绑定，身份仍由调用端及 App 分别核验。"""
        if not self.path.is_file():
            raise BindingProtocolError("binding_recovery_journal_missing")
        return self.api.prepare(self.run_id, self.service)

    def cleanup(self) -> None:
        """清理成功才移除恢复义务，失败时调用端应停止后续写入。"""
        if self.path.is_file():
            self.api.cleanup(self.run_id, self.service)
            self.path.unlink()


def recover_bindings(api: BindingTestApi, directory: Path) -> int:
    """仅恢复与当前测试后端、用户及模式完全匹配的记录，逐条确认后移除。"""
    recovered = 0
    for path in sorted(directory.glob("*.json")):
        try:
            data = json.loads(path.read_text())
        except (ValueError, UnicodeError):
            raise BindingProtocolError("invalid_recovery_journal") from None
        if not isinstance(data, dict) or data.get("run_id") != path.stem:
            raise BindingProtocolError("invalid_recovery_journal")
        expected = {
            "version": 1,
            "user_id": api.settings.user_id,
            "environment_id": api.settings.environment_id,
            "provider_mode": api.settings.provider_mode,
            "backend_hash": hashlib.sha256(api.settings.base_url.encode()).hexdigest(),
        }
        if any(data.get(k) != v for k, v in expected.items()):
            raise BindingProtocolError("recovery_environment_mismatch")
        service = data.get("service")
        api.settings.require_services((service,))
        api.cleanup(data.get("run_id"), service)
        path.unlink()
        recovered += 1
    return recovered
