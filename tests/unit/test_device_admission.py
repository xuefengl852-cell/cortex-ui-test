import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from selenium.common.exceptions import WebDriverException

from mobile_ui.core.device_admission import parse_passcode_state, physical_ios_lock_state
from tests.fixtures.appium_fixtures import driver


@pytest.mark.parametrize(
    "result,expected",
    (
        ({"passcodeRequired": True, "unlockedSinceBoot": True}, "locked"),
        ({"passcodeRequired": False}, "unlocked"),
        ({"unlockedSinceBoot": True}, "unavailable"),
        ({"passcodeRequired": "false"}, "unavailable"),
        (None, "unavailable"),
    ),
)
def test_lock_admission_requires_current_explicit_passcode_state(result, expected) -> None:
    """验证开机后曾解锁、缺少字段和字符串布尔值不能误判当前手机已解锁。"""

    assert parse_passcode_state(result) == expected


def test_simulator_lock_admission_never_calls_real_device_tools() -> None:
    """验证模拟器UUID不触发真机CoreDevice查询，不影响模拟器测试。"""

    with patch("mobile_ui.core.device_admission.subprocess.run") as run:
        assert physical_ios_lock_state("11111111-2222-3333-4444-555555555555") == "not_applicable"
        run.assert_not_called()


@pytest.mark.parametrize("returncode", (0, 1))
def test_real_device_lock_probe_is_readonly_and_never_logs_output(returncode) -> None:
    """验证只读锁定查询使用临时JSON，失败关闭准入且不输出设备标识或命令原文。"""

    def execute(command, **kwargs):
        """用临时合成结果模拟系统工具，不连接真实设备。"""

        assert command[1:5] == ["devicectl", "device", "info", "lockState"]
        assert kwargs["capture_output"] is True
        Path(command[-1]).write_text(json.dumps({"result": {"passcodeRequired": True}}))
        return SimpleNamespace(returncode=returncode)

    with (
        patch("mobile_ui.core.device_admission.platform.system", return_value="Darwin"),
        patch("mobile_ui.core.device_admission.shutil.which", return_value="/usr/bin/xcrun"),
        patch("mobile_ui.core.device_admission.subprocess.run", side_effect=execute),
    ):
        assert physical_ios_lock_state("00000000-0000000000000000") == (
            "locked" if returncode == 0 else "unavailable"
        )


@pytest.mark.parametrize("state", ("locked", "unavailable"))
def test_driver_admission_stops_before_starting_an_unusable_ui_session(state) -> None:
    """验证已锁屏或无法确认状态时停止整批新会话，不连续触发WDA启动失败。"""

    settings = SimpleNamespace(ios=SimpleNamespace(udid="synthetic-device"))
    request = SimpleNamespace(session=SimpleNamespace(shouldstop=False))
    with (
        patch("tests.fixtures.appium_fixtures.physical_ios_lock_state", return_value=state),
        patch("tests.fixtures.appium_fixtures.create_ios_driver") as create,
    ):
        context = driver.__wrapped__(settings, None, request)
        with pytest.raises(pytest.fail.Exception):
            next(context)
        assert request.session.shouldstop
        create.assert_not_called()


def test_session_start_failure_stops_batch_before_repeated_device_launches() -> None:
    """证书或传输导致 WDA 启动失败时，停批保留原异常，避免批量伪业务失败。"""
    settings = SimpleNamespace(ios=SimpleNamespace(udid="synthetic-device"))
    request = SimpleNamespace(node=Mock(), session=SimpleNamespace(shouldstop=False))
    request.node.get_closest_marker.return_value = None
    with (
        patch("tests.fixtures.appium_fixtures.physical_ios_lock_state", return_value="unlocked"),
        patch(
            "tests.fixtures.appium_fixtures.create_ios_driver",
            side_effect=WebDriverException("synthetic WDA failure"),
        ) as create,
    ):
        context = driver.__wrapped__(settings, None, request)
        with pytest.raises(WebDriverException):
            next(context)
        assert request.session.shouldstop
        create.assert_called_once()


def test_shared_catalog_failure_blocks_only_dependent_cases_before_new_session():
    """共享目录已失败时不再创建授权会话，独立模块仍可在同批次继续。"""
    settings = SimpleNamespace(ios=SimpleNamespace(udid="synthetic-device"))
    request = SimpleNamespace(
        config=SimpleNamespace(_loona_catalog_unavailable=True),
        node=SimpleNamespace(fixturenames=("app_management_page",)),
    )
    with patch("tests.fixtures.appium_fixtures.create_ios_driver") as create:
        context = driver.__wrapped__(settings, None, request)
        with pytest.raises(pytest.skip.Exception):
            next(context)
        create.assert_not_called()


def test_settings_login_failure_blocks_shared_cases_before_repeated_credentials():
    """共享邮箱基线失败后不再新建设置会话，避免跨用例累计错误登录导致锁号。"""
    settings = SimpleNamespace(ios=SimpleNamespace(udid="synthetic-device"))
    request = SimpleNamespace(
        config=SimpleNamespace(_loona_settings_baseline_unavailable=True),
        node=SimpleNamespace(fixturenames=("global_settings_menu_page",)),
    )
    with patch("tests.fixtures.appium_fixtures.create_ios_driver") as create:
        context = driver.__wrapped__(settings, None, request)
        with pytest.raises(pytest.skip.Exception):
            next(context)
        create.assert_not_called()
