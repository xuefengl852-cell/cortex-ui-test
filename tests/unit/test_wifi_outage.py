from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from mobile_ui.core import wifi_outage
from mobile_ui.core.auth_faults import (
    FaultInjectionUnavailable,
    FaultRestorationError,
    NetworkBlackhole,
    network_failure_category,
)


class FakeNetworkPage:
    """模拟系统网络状态，记录真实故障生命周期所需的开关与恢复动作。"""

    def __init__(self, driver):
        """保存只用于单元测试的状态，不接触设备。"""
        self.enabled = True
        self.cellular_off = True
        self.restore_fails = False
        self.transitions = []
        self.returned = []

    def open_root(self):
        """模拟进入网络根页。"""

    def cellular_is_disabled(self):
        """返回原始蜂窝状态，不能由故障代码修改。"""
        return self.cellular_off

    def wifi_connection_label(self):
        """仅提供虚拟网络标签。"""
        return "无线局域网，专用测试网络"

    def open_wifi(self):
        """模拟打开Wi-Fi开关页。"""

    def wifi_enabled(self):
        """读取实际模拟状态。"""
        return self.enabled

    def set_wifi(self, enabled):
        """恢复失败时明确抛错，不能产生虚假的恢复记录。"""
        self.transitions.append(enabled)
        if enabled and self.restore_fails:
            raise RuntimeError("system unavailable")
        self.enabled = enabled

    def return_to_app(self, bundle):
        """记录前台恢复目标。"""
        self.returned.append(bundle)

    def wait_until(self, condition, timeout):
        """只有原连接确认匹配才完成恢复。"""
        assert condition(None)


@pytest.fixture()
def radio(monkeypatch, tmp_path):
    """注入有线真机前置的替身，并隔离每次测试的恢复义务文件。"""
    monkeypatch.setenv("LOONA_NETWORK_FAULT_STATE", str(tmp_path / "radio.json"))
    monkeypatch.setattr(wifi_outage, "IOSNetworkSettingsPage", FakeNetworkPage)
    monkeypatch.setattr(wifi_outage, "device_is_wired", lambda _: True)
    driver = SimpleNamespace(
        capabilities={
            "bundleId": "com.keyirobot.loona-dm",
            "udid": "unit-device",
            "webDriverAgentUrl": "http://127.0.0.1:12345",
        }
    )
    return wifi_outage.WifiOffOutage(driver)


def test_business_failure_still_restores_original_network(radio):
    """业务失败也必须恢复Wi-Fi、原连接、被测App并完成恢复记录。"""
    with pytest.raises(AssertionError, match="business failed"), radio.active():
        assert not radio.settings.enabled
        assert json.loads(radio.state_file.read_text())["phase"] == "active"
        raise AssertionError("business failed")
    assert radio.settings.transitions == [False, True]
    assert radio.settings.enabled
    assert radio.settings.returned[-1] == "com.keyirobot.loona-dm"
    assert json.loads(radio.state_file.read_text())["phase"] == "restored"


def test_restore_failure_preserves_obligation(radio):
    """恢复未确认时保留待恢复义务，专用异常会触发整批停止。"""
    with pytest.raises(FaultRestorationError), radio.active():
        radio.settings.restore_fails = True
    assert json.loads(radio.state_file.read_text())["phase"] == "active"
    with pytest.raises(FaultRestorationError):
        radio.preflight()
    assert radio.settings.transitions == [False, True, True]


def test_transient_restoration_retry_keeps_original_business_failure(radio):
    """恢复只重做原值确认；即使第二次恢复成功，正文失败仍必须传递。"""
    original = radio.settings.set_wifi
    attempts = []

    def set_wifi(enabled):
        """第一次恢复模拟系统页面短暂失效，第二次恢复原开关。"""
        if enabled:
            attempts.append(True)
            if len(attempts) == 1:
                raise TimeoutError("synthetic private network label")
        original(enabled)

    radio.settings.set_wifi = set_wifi
    with pytest.raises(AssertionError, match="business still failed"), radio.active():
        raise AssertionError("business still failed")
    assert len(attempts) == 2
    assert json.loads(radio.state_file.read_text())["phase"] == "restored"


def test_changed_cellular_is_never_overwritten_or_retried(radio):
    """蜂窝原值改变时立即保留义务，不反复切换或假装恢复成功。"""
    with pytest.raises(FaultRestorationError, match="confirm_cellular_unchanged"), radio.active():
        radio.settings.cellular_off = False
    assert radio.settings.transitions == [False, True]
    assert json.loads(radio.state_file.read_text())["phase"] == "active"


@pytest.mark.parametrize("record", ('{"phase":"active"}', "broken", "[]"))
def test_foreign_or_corrupt_obligation_is_never_overwritten(radio, record):
    """未知或损坏的恢复记录必须阻止新故障，不能自行清空。"""
    radio.state_file.write_text(record)
    with pytest.raises(FaultRestorationError):
        radio.preflight()
    assert radio.state_file.read_text() == record
    assert radio.settings.transitions == []


def test_non_wired_device_is_rejected_before_switching(radio, monkeypatch):
    """无线控制设备不能关闭其唯一调试网络。"""
    monkeypatch.setattr(wifi_outage, "device_is_wired", lambda _: False)
    with pytest.raises(FaultInjectionUnavailable):
        radio.preflight()
    assert radio.settings.transitions == []
    assert not radio.state_file.exists()


def test_enabled_cellular_is_not_silently_modified(radio):
    """蜂窝数据开启时拒绝伪造离线，仍返回被测App且不切开关。"""
    radio.settings.cellular_off = False
    with pytest.raises(FaultInjectionUnavailable):
        radio.preflight()
    assert radio.settings.transitions == []
    assert radio.settings.returned[-1] == "com.keyirobot.loona-dm"


def test_explicit_timeout_never_falls_back_to_radio_off(monkeypatch, radio):
    """物理断网只能验收离线，明确超时仍要求受控丢包。"""
    monkeypatch.setenv("LOONA_NETWORK_FAULT_MODE", "wifi_off")
    assert isinstance(wifi_outage.network_fault(radio.driver), wifi_outage.WifiOffOutage)
    assert isinstance(wifi_outage.network_fault(radio.driver, timeout_only=True), NetworkBlackhole)
    monkeypatch.setenv("LOONA_NETWORK_FAULT_MODE", "unknown")
    with pytest.raises(ValueError):
        wifi_outage.network_fault(radio.driver)


def test_generic_failure_cannot_prove_explicit_timeout():
    """请求失败可以证明离线反馈，但不能冒充timeout或验证码限流。"""
    assert network_failure_category("<root/>", request_failed=True) == "request_failed"
    assert network_failure_category("<root/>", request_failed=True, timeout_only=True) is None
    assert (
        network_failure_category(
            '<root><XCUIElementTypeStaticText name="次数过多" visible="true"/></root>'
        )
        is None
    )
    assert (
        network_failure_category(
            '<root><XCUIElementTypeStaticText name="请求超时" visible="true"/></root>',
            timeout_only=True,
        )
        == "timeout"
    )
