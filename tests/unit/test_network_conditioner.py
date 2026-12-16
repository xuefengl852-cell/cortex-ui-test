from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from mobile_ui.core import network_conditioner, wifi_outage
from mobile_ui.core.auth_faults import FaultInjectionUnavailable, FaultRestorationError


class FakeConditionerPage:
    """记录调节器开关和预置选择，模拟故障后必须恢复的系统状态。"""

    def __init__(self, driver):
        """提供原本关闭且选中Wi-Fi预置的隔离状态。"""
        self.is_enabled = False
        self.profile = "Wi-Fi"
        self.transitions = []
        self.returned = []
        self.restore_fails = False

    def open(self):
        """模拟进入已走查的系统调节器页面。"""

    def enabled(self):
        """返回当前真实模拟开关值。"""
        return self.is_enabled

    def selected_profile(self):
        """返回当前实际选中预置。"""
        return self.profile

    def assert_loss_preset(self):
        """模拟已核对的系统100% Loss预置。"""

    def select_profile(self, name):
        """只在关闭状态下切换，防止无保护修改正在使用的配置。"""
        assert not self.is_enabled
        self.transitions.append(("profile", name))
        self.profile = name

    def set_enabled(self, enabled):
        """恢复失败时抛错，不能输出虚假的关闭确认。"""
        self.transitions.append(("enabled", enabled))
        if not enabled and self.restore_fails:
            raise RuntimeError("cannot restore")
        self.is_enabled = enabled

    def return_to_app(self, bundle):
        """记录最后恢复到被测App的动作。"""
        self.returned.append(bundle)


@pytest.fixture()
def fault(monkeypatch, tmp_path):
    """隔离恢复文件、驱动和有线验证，不接触实际设备。"""
    monkeypatch.setenv("LOONA_NLC_FAULT_STATE", str(tmp_path / "nlc.json"))
    monkeypatch.setattr(network_conditioner, "IOSNetworkConditionerPage", FakeConditionerPage)
    monkeypatch.setattr(network_conditioner, "device_is_wired", lambda _: True)
    driver = SimpleNamespace(
        capabilities={
            "bundleId": "com.keyirobot.loona-dm",
            "udid": "unit-device",
            "webDriverAgentUrl": "http://127.0.0.1:12345",
        }
    )
    return network_conditioner.IOSNetworkConditioner(driver)


def test_conditioner_restores_original_profile_after_business_failure(fault):
    """业务断言失败也须先停用100%丢包、恢复原预置并完成恢复记录。"""
    with pytest.raises(AssertionError, match="business failed"), fault.active():
        assert fault.page.enabled()
        assert fault.page.selected_profile() == "100% Loss"
        assert json.loads(fault.state_file.read_text())["phase"] == "active"
        raise AssertionError("business failed")
    assert not fault.page.enabled()
    assert fault.page.profile == "Wi-Fi"
    assert fault.page.transitions == [
        ("profile", "100% Loss"),
        ("enabled", True),
        ("enabled", False),
        ("profile", "Wi-Fi"),
    ]
    assert json.loads(fault.state_file.read_text())["phase"] == "restored"


def test_existing_condition_is_never_disabled_or_overwritten(fault):
    """调节器原本开启时拒绝接管，不能在预检失败时关闭用户配置。"""
    fault.page.is_enabled = True
    with pytest.raises(FaultInjectionUnavailable):
        fault.preflight()
    assert fault.page.transitions == []
    assert not fault.state_file.exists()
    assert fault.page.enabled()


def test_conditioner_restore_failure_keeps_pending_obligation(fault):
    """未能停用时保留义务并阻止新用例，禁止伪造已恢复。"""
    with pytest.raises(FaultRestorationError), fault.active():
        fault.page.restore_fails = True
    assert json.loads(fault.state_file.read_text())["phase"] == "active"
    with pytest.raises(FaultRestorationError):
        fault.preflight()
    assert fault.page.enabled()


@pytest.mark.parametrize("record", ('{"phase":"armed"}', "broken", "[]"))
def test_unknown_conditioner_obligation_is_preserved(fault, record):
    """损坏或非本轮已恢复的记录不能被覆盖或自行清除。"""
    fault.state_file.write_text(record)
    with pytest.raises(FaultRestorationError):
        fault.preflight()
    assert fault.state_file.read_text() == record
    assert fault.page.transitions == []


def test_conditioner_requires_independent_usb_control(fault, monkeypatch):
    """没有有线独立调试时不能启用会影响网络的系统调节器。"""
    monkeypatch.setattr(network_conditioner, "device_is_wired", lambda _: False)
    with pytest.raises(FaultInjectionUnavailable):
        fault.preflight()
    assert fault.page.transitions == []


def test_explicit_timeout_can_select_verified_system_blackhole(fault, monkeypatch):
    """显式选择系统预置100%丢包可用于超时，不依赖失效的Mac隧道。"""
    monkeypatch.setenv("LOONA_NETWORK_FAULT_MODE", "ios_nlc")
    assert isinstance(
        wifi_outage.network_fault(fault.driver, timeout_only=True),
        network_conditioner.IOSNetworkConditioner,
    )
