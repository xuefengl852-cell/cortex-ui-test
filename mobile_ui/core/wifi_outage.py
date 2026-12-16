from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import allure

from mobile_ui.config import PROJECT_ROOT
from mobile_ui.core.auth_faults import (
    FaultInjectionUnavailable,
    FaultRestorationError,
    NetworkBlackhole,
)
from mobile_ui.pages.system.network_settings_page import IOSNetworkSettingsPage


def device_is_wired(device: str) -> bool:
    """从CoreDevice实际状态确认有线连接，不记录设备标识或依赖Wi-Fi调试。"""
    try:
        with tempfile.TemporaryDirectory(prefix="loona-wired-") as directory:
            output = Path(directory) / "details.json"
            result = subprocess.run(
                [
                    "/usr/bin/xcrun",
                    "devicectl",
                    "device",
                    "info",
                    "details",
                    "--device",
                    device,
                    "--json-output",
                    str(output),
                ],
                capture_output=True,
                timeout=20,
                check=False,
            )
            if result.returncode or not output.exists():
                return False
            data = json.loads(output.read_text())
            return (
                data.get("result", {}).get("connectionProperties", {}).get("transportType")
                == "wired"
            )
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


class WifiOffOutage:
    """仅在蜂窝数据原本关闭时，以真实Wi-Fi开关制造离线并恢复原连接。"""

    description = "physical Wi-Fi off; cellular already disabled; USB control"

    def __init__(self, driver) -> None:
        """保存当前控制会话和本轮恢复文件，不启用飞行模式或修改宿主机网络。"""
        self.driver = driver
        self.settings = IOSNetworkSettingsPage(driver)
        self.state_file = Path(
            os.getenv(
                "LOONA_NETWORK_FAULT_STATE",
                str(PROJECT_ROOT / "artifacts/network-radio-recovery.json"),
            )
        )
        self.original_network_hash = ""

    def preflight(self, return_to_app: bool = True) -> None:
        """核对独立有线控制、无未恢复义务、蜂窝已关闭和Wi-Fi原本开启。"""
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
            raise FaultInjectionUnavailable("Wi-Fi断网需要当前国际版真机和已验证USB本地WDA控制")
        if self.state_file.exists():
            try:
                restored = json.loads(self.state_file.read_text()).get("phase") == "restored"
            except (OSError, ValueError, AttributeError):
                restored = False
            if not restored:
                raise FaultRestorationError("存在未完成的Wi-Fi恢复义务，停止新故障")
        self.device_hash = hashlib.sha256(device.encode()).hexdigest()
        ready = False
        try:
            self.settings.open_root()
            if not self.settings.cellular_is_disabled():
                raise FaultInjectionUnavailable("当前蜂窝数据未明确关闭；不擅自切换SIM或蜂窝设置")
            label = self.settings.wifi_connection_label()
            if not label or any(word in label for word in ("关闭", "未连接", "未接入")):
                raise FaultInjectionUnavailable("当前Wi-Fi未明确连接，不能证明本轮离线起点")
            self.original_network_hash = hashlib.sha256(label.encode()).hexdigest()
            self.settings.open_wifi()
            if not self.settings.wifi_enabled():
                raise FaultInjectionUnavailable("Wi-Fi原本关闭，未修改当前网络状态")
            ready = True
        finally:
            if return_to_app or not ready:
                self.settings.return_to_app(self.bundle)

    def _write_state(self, phase: str) -> None:
        """在关闭Wi-Fi前落盘原状态，恢复确认前绝不清除义务，不保存SSID。"""
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "phase": phase,
            "original_wifi_enabled": True,
            "cellular_untouched": True,
            "device_hash": self.device_hash,
            "original_network_hash": self.original_network_hash,
        }
        descriptor, temporary = tempfile.mkstemp(dir=self.state_file.parent, prefix="wifi-state-")
        try:
            with os.fdopen(descriptor, "w") as stream:
                json.dump(payload, stream)
            os.replace(temporary, self.state_file)
        finally:
            Path(temporary).unlink(missing_ok=True)

    @contextmanager
    def active(self):
        """实际关闭并核验Wi-Fi，失败也恢复原开关及原连接，恢复不明则停批。"""
        self.preflight(return_to_app=False)
        try:
            self._write_state("armed")
        except Exception:
            self.settings.return_to_app(self.bundle)
            raise
        try:
            self.settings.set_wifi(False)
            self.settings.return_to_app(self.bundle)
            self._write_state("active")
            yield
        finally:
            for attempt in range(2):
                step = "open_settings"
                try:
                    self.settings.open_root()
                    step = "enable_original_wifi"
                    self.settings.set_wifi(True)
                    step = "confirm_original_connection"
                    self.settings.open_root()
                    self.settings.wait_until(
                        lambda _: (
                            hashlib.sha256(self.settings.wifi_connection_label().encode()).hexdigest()
                            == self.original_network_hash
                        ),
                        timeout=60,
                    )
                    step = "confirm_cellular_unchanged"
                    if not self.settings.cellular_is_disabled():
                        raise FaultRestorationError("蜂窝原值变化")
                    step = "return_to_app"
                    self.settings.return_to_app(self.bundle)
                    self._write_state("restored")
                    break
                except Exception as error:
                    allure.attach(
                        json.dumps(
                            {"attempt": attempt + 1, "step": step, "error": type(error).__name__}
                        ),
                        name="原网络恢复检查（不含网络名称）",
                        attachment_type=allure.attachment_type.JSON,
                    )
                    if step == "confirm_cellular_unchanged" or attempt:
                        raise FaultRestorationError(
                            f"原网络恢复未确认：{step}/{type(error).__name__}；保留义务并停止"
                        ) from None


def network_fault(driver, *, timeout_only: bool = False):
    """显式超时永远使用受控丢包；普通离线可显式选择已走查的系统Wi-Fi后端。"""
    mode = os.getenv("LOONA_NETWORK_FAULT_MODE", "condition")
    if mode not in {"condition", "wifi_off", "ios_nlc"}:
        raise ValueError("未知网络故障后端")
    if mode == "ios_nlc":
        from mobile_ui.core.network_conditioner import IOSNetworkConditioner

        return IOSNetworkConditioner(driver)
    return (
        WifiOffOutage(driver)
        if mode == "wifi_off" and not timeout_only
        else NetworkBlackhole(driver)
    )
