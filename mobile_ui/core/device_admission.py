from __future__ import annotations

import json
import platform
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

LockState = Literal["not_applicable", "locked", "unlocked", "unavailable"]


def parse_passcode_state(result: object) -> LockState:
    """只按系统明确返回的passcodeRequired布尔值判定，不能把开机后解锁过当成当前已解锁。"""

    if not isinstance(result, dict):
        return "unavailable"
    required = result.get("passcodeRequired")
    if required is True:
        return "locked"
    if required is False:
        return "unlocked"
    return "unavailable"


def physical_ios_lock_state(udid: str | None) -> LockState:
    """新真机会话前只读检查手机锁定状态，不输入锁屏密码，不保存设备标识或原始日志。"""

    if (
        platform.system() != "Darwin"
        or not udid
        or not re.fullmatch(r"(?:[0-9a-fA-F]{8}-[0-9a-fA-F]{16}|[0-9a-fA-F]{40})", udid)
    ):
        return "not_applicable"
    xcrun = shutil.which("xcrun")
    if not xcrun:
        return "unavailable"
    try:
        with tempfile.TemporaryDirectory(prefix="loona-ui-lock-check-") as directory:
            output = Path(directory) / "lock.json"
            command = subprocess.run(
                [
                    xcrun,
                    "devicectl",
                    "device",
                    "info",
                    "lockState",
                    "--device",
                    udid,
                    "--timeout",
                    "15",
                    "--json-output",
                    str(output),
                ],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            if command.returncode != 0 or not output.is_file():
                return "unavailable"
            data = json.loads(output.read_text())
            return parse_passcode_state(data.get("result") if isinstance(data, dict) else None)
    except (OSError, ValueError, subprocess.SubprocessError):
        return "unavailable"
