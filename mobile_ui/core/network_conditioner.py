from __future__ import annotations

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from mobile_ui.config import PROJECT_ROOT
from mobile_ui.core.auth_faults import FaultInjectionUnavailable, FaultRestorationError
from mobile_ui.core.wifi_outage import device_is_wired
from mobile_ui.pages.system.network_conditioner_page import IOSNetworkConditionerPage


class IOSNetworkConditioner:
    """使用手机系统网络调节器的预置100% Loss注入受控丢包并恢复原选项。"""

    description = "iOS Network Link Conditioner: verified built-in 100% Loss; USB control"

    def __init__(self, driver):
        """保存独立控制会话和持续恢复文件，不启动管理员隧道或修改Mac网络。"""
        self.driver = driver
        self.page = IOSNetworkConditionerPage(driver)
        self.state_file = Path(
            os.getenv(
                "LOONA_NLC_FAULT_STATE",
                str(PROJECT_ROOT / "artifacts/network-conditioner-recovery.json"),
            )
        )

    def preflight(self, return_to_app=True):
        """要求当前国际版有线真机、调节器原本关闭、明确原配置且没有遗留恢复义务。"""
        caps = self.driver.capabilities
        self.bundle = caps.get("appium:bundleId") or caps.get("bundleId")
        device = caps.get("appium:udid") or caps.get("udid")
        url = caps.get("appium:webDriverAgentUrl") or caps.get("webDriverAgentUrl")
        if (
            self.bundle != "com.keyirobot.loona-dm"
            or not device
            or not url
            or urlsplit(url).hostname not in {"localhost", "127.0.0.1", "::1"}
            or not device_is_wired(device)
        ):
            raise FaultInjectionUnavailable("系统丢包需要已核验的USB独立WDA控制")
        if self.state_file.exists():
            try:
                restored = json.loads(self.state_file.read_text()).get("phase") == "restored"
            except (OSError, ValueError, AttributeError):
                restored = False
            if not restored:
                raise FaultRestorationError("存在网络调节器恢复义务，禁止覆盖")
        self.device_hash = hashlib.sha256(device.encode()).hexdigest()
        ready = False
        try:
            self.page.open()
            if self.page.enabled():
                raise FaultInjectionUnavailable("系统网络调节器已启用，禁止覆盖原有故障")
            self.original_profile = self.page.selected_profile()
            self.page.assert_loss_preset()
            ready = True
        finally:
            if return_to_app or not ready:
                self.page.return_to_app(self.bundle)

    def _write_state(self, phase):
        """启用丢包前原子记录关闭原值和原配置，恢复确认前始终保留义务。"""
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(dir=self.state_file.parent, prefix="nlc-state-")
        try:
            with os.fdopen(descriptor, "w") as stream:
                json.dump(
                    {
                        "phase": phase,
                        "device_hash": self.device_hash,
                        "original_enabled": False,
                        "original_profile": self.original_profile,
                    },
                    stream,
                )
            os.replace(temporary, self.state_file)
        finally:
            Path(temporary).unlink(missing_ok=True)

    @contextmanager
    def active(self):
        """启用预置100%丢包；任何失败都先停用并恢复原配置，恢复不明则停批。"""
        self.preflight(return_to_app=False)
        try:
            self._write_state("armed")
        except Exception:
            self.page.return_to_app(self.bundle)
            raise
        try:
            self.page.select_profile("100% Loss")
            self.page.set_enabled(True)
            if self.page.selected_profile() != "100% Loss":
                raise FaultInjectionUnavailable("系统未确认100%丢包配置")
            self.page.return_to_app(self.bundle)
            self._write_state("active")
            yield
        finally:
            try:
                self.page.open()
                self.page.set_enabled(False)
                self.page.select_profile(self.original_profile)
                if self.page.enabled() or self.page.selected_profile() != self.original_profile:
                    raise RuntimeError("restoration not confirmed")
                self.page.return_to_app(self.bundle)
                self._write_state("restored")
            except Exception:
                raise FaultRestorationError(
                    "系统网络调节器或原配置未恢复，保留义务并停止"
                ) from None
