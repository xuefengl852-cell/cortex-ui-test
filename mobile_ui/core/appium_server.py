from __future__ import annotations

import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import TextIO

from mobile_ui.config import PROJECT_ROOT, AppiumSettings


class AppiumServerManager:
    """Owns the local Appium process when no reusable server is running."""

    def __init__(self, settings: AppiumSettings) -> None:
        """保存 Appium 服务配置并初始化进程与日志句柄。"""

        self.settings = settings
        self._process: subprocess.Popen[str] | None = None
        self._log_file: TextIO | None = None

    def start(self) -> None:
        """复用已运行的服务，或启动本地 Appium 并等待其就绪。"""

        if self.is_ready():
            return

        appium_binary = shutil.which("appium")
        if appium_binary is None:
            local_binary = Path.home() / ".local" / "bin" / "appium"
            if not local_binary.is_file():
                raise RuntimeError("未找到 Appium，请安装并确认 appium 命令在 PATH 中")
            appium_binary = str(local_binary)

        artifacts = PROJECT_ROOT / "artifacts"
        artifacts.mkdir(parents=True, exist_ok=True)
        self._log_file = (artifacts / "appium.log").open("w", encoding="utf-8")

        process_env = os.environ.copy()
        process_env["PATH"] = f"{Path.home() / '.local' / 'bin'}:{process_env.get('PATH', '')}"
        self._process = subprocess.Popen(
            [
                str(appium_binary),
                "--address",
                "127.0.0.1",
                "--port",
                "4723",
                "--log-level",
                "warn",
            ],
            cwd=PROJECT_ROOT,
            env=process_env,
            stdout=self._log_file,
            stderr=subprocess.STDOUT,
            text=True,
        )

        deadline = time.monotonic() + self.settings.startup_timeout_seconds
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                self.stop()
                raise RuntimeError("Appium stopped during startup. See artifacts/appium.log")
            if self.is_ready():
                return
            time.sleep(0.5)

        self.stop()
        raise RuntimeError("Timed out waiting for Appium. See artifacts/appium.log")

    def stop(self) -> None:
        """安全终止由当前测试进程启动的 Appium 服务并关闭日志。"""

        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait(timeout=5)
        self._process = None

        if self._log_file is not None:
            self._log_file.close()
            self._log_file = None

    def is_ready(self) -> bool:
        """通过 Appium 状态接口判断服务是否可以接受新会话。"""

        try:
            with urllib.request.urlopen(
                f"{self.settings.server_url.rstrip('/')}/status",
                timeout=2,
            ) as response:
                return response.status == 200
        except (OSError, urllib.error.URLError):
            return False
