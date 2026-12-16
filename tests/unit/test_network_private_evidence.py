from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tests.hooks import network_evidence_hooks as hooks


def test_network_failure_capture_never_screenshots_another_app(tmp_path, monkeypatch):
    """手机被其他App占用时只停止取证，不能保存用户其他应用的画面。"""
    monkeypatch.setattr(hooks, "PROJECT_ROOT", tmp_path)
    run = tmp_path / "artifacts/run"
    run.mkdir(parents=True)
    monkeypatch.setenv("LOONA_NETWORK_RUN", str(run))
    driver = Mock()
    driver.execute_script.return_value = {"bundleId": "synthetic.other-app"}
    monkeypatch.setattr(hooks, "existing_driver", lambda _: driver)
    hooks.capture_network_failure(SimpleNamespace(nodeid="synthetic-network-case"), "call")
    driver.get_screenshot_as_png.assert_not_called()
    assert not list(run.rglob("*.png"))


def test_private_capture_is_restricted_and_never_overwrites_an_attempt(tmp_path, monkeypatch):
    """同一用例重复失败仍各留独立原图，私有XML及PNG文件仅当前用户可读。"""
    monkeypatch.setattr(hooks, "PROJECT_ROOT", tmp_path)
    run = tmp_path / "artifacts/run"
    run.mkdir(parents=True)
    monkeypatch.setenv("LOONA_NETWORK_RUN", str(run))
    driver = Mock()
    driver.execute_script.return_value = {"bundleId": "com.keyirobot.loona-dm"}
    driver.query_app_state.return_value = 4
    driver.page_source = "<root/>"
    driver.get_screenshot_as_png.return_value = b"synthetic-private-screenshot"
    monkeypatch.setattr(hooks, "existing_driver", lambda _: driver)
    item = SimpleNamespace(nodeid="synthetic-network-case")
    hooks.capture_network_failure(item, "call")
    hooks.capture_network_failure(item, "call")
    assert len(list(run.rglob("*.png"))) == 2
    for path in list(run.rglob("*.xml")) + list(run.rglob("*.png")):
        assert path.stat().st_mode & 0o777 == 0o600


def test_embedded_auth_browser_never_captures_private_webpage(tmp_path, monkeypatch):
    """系统授权弹层即使报告Loona前台，也不能把提供商认证网页抓入附件。"""
    monkeypatch.setattr(hooks, "PROJECT_ROOT", tmp_path)
    run = tmp_path / "artifacts/run"
    run.mkdir(parents=True)
    monkeypatch.setenv("LOONA_NETWORK_RUN", str(run))
    driver = Mock()
    driver.execute_script.return_value = {"bundleId": "com.keyirobot.loona-dm"}
    driver.query_app_state.return_value = 4
    driver.page_source = '<root><XCUIElementTypeButton name="URL" visible="true"/></root>'
    monkeypatch.setattr(hooks, "existing_driver", lambda _: driver)
    hooks.capture_network_failure(SimpleNamespace(nodeid="synthetic-toggle-case"), "call")
    driver.get_screenshot_as_png.assert_not_called()
    assert not list(run.rglob("*.png"))


@pytest.mark.parametrize(
    "host,accepted",
    (
        ("login.microsoft.com", True),
        ("login.microsoft.com.attacker.invalid", False),
    ),
)
def test_explicit_private_auth_diagnostic_saves_only_png(tmp_path, monkeypatch, host, accepted):
    """显式授权诊断仅对官方域名留本机PNG，认证URL参数不能落入XML或公开报告。"""
    monkeypatch.setattr(hooks, "PROJECT_ROOT", tmp_path)
    run = tmp_path / "artifacts/run"
    run.mkdir(parents=True)
    monkeypatch.setenv("LOONA_NETWORK_RUN", str(run))
    monkeypatch.setenv("LOONA_CAPTURE_PRIVATE_AUTH_DIAGNOSTICS", "1")
    driver = Mock()
    driver.capabilities = {"bundleId": "com.keyirobot.loona-dm"}
    driver.execute_script.return_value = {"bundleId": "com.apple.SafariViewService"}
    driver.query_app_state.return_value = 4
    driver.page_source = f'<root><XCUIElementTypeButton name="URL" visible="true" value="https://{host}/?code=synthetic-private-code"/></root>'
    driver.get_screenshot_as_png.return_value = b"synthetic-private-screenshot"
    monkeypatch.setattr(hooks, "existing_driver", lambda _: driver)
    hooks.capture_network_failure(SimpleNamespace(nodeid="synthetic-auth-case"), "call")
    assert len(list(run.rglob("*.png"))) == int(accepted)
    assert not list(run.rglob("*.xml"))
    for path in run.rglob("*-summary.json"):
        assert "synthetic-private-code" not in path.read_text()
    for path in run.rglob("*.png"):
        assert path.stat().st_mode & 0o777 == 0o600


def test_private_auth_diagnostic_still_rejects_unrelated_apps(tmp_path, monkeypatch):
    """开启授权截图诊断也不能抓取其他用户应用的屏幕。"""
    monkeypatch.setattr(hooks, "PROJECT_ROOT", tmp_path)
    run = tmp_path / "artifacts/run"
    run.mkdir(parents=True)
    monkeypatch.setenv("LOONA_NETWORK_RUN", str(run))
    monkeypatch.setenv("LOONA_CAPTURE_PRIVATE_AUTH_DIAGNOSTICS", "1")
    driver = Mock()
    driver.execute_script.return_value = {"bundleId": "unrelated.app"}
    monkeypatch.setattr(hooks, "existing_driver", lambda _: driver)
    hooks.capture_network_failure(SimpleNamespace(nodeid="synthetic-auth-case"), "call")
    driver.get_screenshot_as_png.assert_not_called()
