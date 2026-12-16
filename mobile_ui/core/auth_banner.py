from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from time import monotonic, sleep

from mobile_ui.config import PROJECT_ROOT


class AuthRequestFailed(AssertionError):
    """App实际显示请求失败，不能仅以验证码控件缺失报告定位超时。"""


class RegistrationEmailUnavailable(AuthRequestFailed):
    """专用注册邮箱发码失败，后续新账号创建不得重复提交遗留密码。"""


@lru_cache(maxsize=2)
def _recognizer_binary(script: str = "recognize_auth_banner.swift") -> Path | None:
    """在macOS编译并缓存系统Vision识别器；不可用时保留原UI等待，不推断通过。"""
    compiler = shutil.which("swiftc") if platform.system() == "Darwin" else None
    if not compiler:
        return None
    if script not in {"recognize_auth_banner.swift", "recognize_cellular_notice.swift"}:
        raise ValueError("未知系统提示识别器")
    source = PROJECT_ROOT / "scripts" / script
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    directory = PROJECT_ROOT / "artifacts/tools"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"auth-banner-{digest}"
    if target.is_file() and os.access(target, os.X_OK):
        return target
    descriptor, temporary = tempfile.mkstemp(prefix="auth-banner-", dir=directory)
    os.close(descriptor)
    try:
        result = subprocess.run(
            [compiler, str(source), "-o", temporary],
            capture_output=True,
            timeout=60,
            check=False,
        )
        if result.returncode:
            return None
        os.replace(temporary, target)
        return target
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        Path(temporary).unlink(missing_ok=True)


def request_failure_visible(driver) -> bool:
    """仅在Loona前台分析内存截图，识别AX树遗漏的错误条，不保存截图或OCR原文。"""
    capabilities = driver.capabilities
    if not isinstance(capabilities, dict):
        return False
    target = capabilities.get("appium:bundleId") or capabilities.get("bundleId")
    if target not in {"com.keyirobot.loona-dm", "com.keyirobot.loona-dm-cn"}:
        return False
    binary = _recognizer_binary()
    if binary is None:
        return False
    try:
        if driver.execute_script("mobile: activeAppInfo").get("bundleId") != target:
            return False
        screenshot = driver.get_screenshot_as_png()
        if not isinstance(screenshot, bytes) or not screenshot.startswith(b"\x89PNG\r\n\x1a\n"):
            return False
        result = subprocess.run(
            [str(binary)], input=screenshot, capture_output=True, timeout=8, check=False
        )
        payload = json.loads(result.stdout)
        return (
            result.returncode == 0
            and isinstance(payload, dict)
            and set(payload) == {"request_failed"}
            and payload["request_failed"] is True
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def sample_request_failure(driver, seconds: float = 3) -> bool:
    """提交后的短窗口连续观察截图，避免慢AX快照错过不暴露节点的短暂错误条。"""
    capabilities = driver.capabilities
    if not isinstance(capabilities, dict) or (
        capabilities.get("appium:bundleId") or capabilities.get("bundleId")
    ) not in {"com.keyirobot.loona-dm", "com.keyirobot.loona-dm-cn"}:
        return False
    if _recognizer_binary() is None:
        return False
    deadline = monotonic() + seconds
    while True:
        if request_failure_visible(driver):
            return True
        remaining = deadline - monotonic()
        if remaining <= 0:
            return False
        sleep(min(0.15, remaining))


def network_feedback_visible(driver) -> str | None:
    """识别本次真机实际网络提示，明确区分断网、超时和通用请求失败。"""
    target = driver.capabilities.get("appium:bundleId") or driver.capabilities.get("bundleId")
    if target != "com.keyirobot.loona-dm":
        return None
    binary = _recognizer_binary()
    if binary is None:
        return None
    try:
        if driver.execute_script("mobile: activeAppInfo").get("bundleId") != target:
            return None
        screenshot = driver.get_screenshot_as_png()
        if not isinstance(screenshot, bytes) or not screenshot.startswith(b"\x89PNG\r\n\x1a\n"):
            return None
        result = subprocess.run(
            [str(binary), "--network-feedback"],
            input=screenshot,
            capture_output=True,
            timeout=8,
            check=False,
        )
        payload = json.loads(result.stdout)
        if (
            result.returncode == 0
            and isinstance(payload, dict)
            and set(payload) == {"network_feedback"}
            and payload["network_feedback"] in {"network", "timeout", "request_failed"}
        ):
            return payload["network_feedback"]
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return None
    return None


def prepare_auth_recognition() -> bool:
    """在提交前预热固定提示识别器，不读屏，避免首次编译错过短暂错误条。"""
    return _recognizer_binary() is not None


def password_rejection_visible(driver) -> bool:
    """只识别Loona前台实际显示的密码错误提示，网络失败不能冒充错密拒绝。"""
    caps = driver.capabilities
    if not isinstance(caps, dict):
        return False
    target = caps.get("appium:bundleId") or caps.get("bundleId")
    if target not in {"com.keyirobot.loona-dm", "com.keyirobot.loona-dm-cn"}:
        return False
    binary = _recognizer_binary()
    if binary is None:
        return False
    try:
        if driver.execute_script("mobile: activeAppInfo").get("bundleId") != target:
            return False
        screenshot = driver.get_screenshot_as_png()
        if not isinstance(screenshot, bytes) or not screenshot.startswith(b"\x89PNG\r\n\x1a\n"):
            return False
        result = subprocess.run(
            [str(binary), "--password-rejected"],
            input=screenshot,
            capture_output=True,
            timeout=8,
            check=False,
        )
        payload = json.loads(result.stdout)
        return (
            result.returncode == 0
            and isinstance(payload, dict)
            and set(payload) == {"password_rejected"}
            and payload["password_rejected"] is True
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def sample_password_rejection(driver, seconds: float = 3) -> bool:
    """先连续取样错密短提示，再交给AX轮询，不把超时或通用网络错误当成拒绝。"""
    caps = driver.capabilities
    if not isinstance(caps, dict) or (caps.get("appium:bundleId") or caps.get("bundleId")) not in {
        "com.keyirobot.loona-dm",
        "com.keyirobot.loona-dm-cn",
    }:
        return False
    deadline = monotonic() + seconds
    while True:
        if password_rejection_visible(driver):
            return True
        remaining = deadline - monotonic()
        if remaining <= 0:
            return False
        sleep(min(0.15, remaining))


def sample_network_feedback(driver, seconds: float = 3) -> str | None:
    """优先取样短暂网络错误条，避免慢AX快照错过实际可见提示。"""
    caps = driver.capabilities
    if not isinstance(caps, dict) or (
        caps.get("appium:bundleId") or caps.get("bundleId")
    ) != "com.keyirobot.loona-dm":
        return None
    deadline = monotonic() + seconds
    while True:
        category = network_feedback_visible(driver)
        if category:
            return category
        remaining = deadline - monotonic()
        if remaining <= 0:
            return None
        sleep(min(0.15, remaining))


def cellular_notice_tap_point(driver) -> tuple[float, float] | None:
    """仅识别完整系统蜂窝关闭提示及两个按钮的布局，不保存截图或OCR原文。"""
    binary = _recognizer_binary("recognize_cellular_notice.swift")
    if binary is None:
        return None
    try:
        screenshot = driver.get_screenshot_as_png()
        if not isinstance(screenshot, bytes) or not screenshot.startswith(b"\x89PNG\r\n\x1a\n"):
            return None
        result = subprocess.run(
            [str(binary)], input=screenshot, capture_output=True, timeout=8, check=False
        )
        payload = json.loads(result.stdout)
        if result.returncode or not isinstance(payload, dict):
            return None
        if set(payload) != {"cellular_off_notice", "x", "y"}:
            return None
        x, y = payload["x"], payload["y"]
        if (
            payload["cellular_off_notice"] is True
            and type(x) in {int, float}
            and type(y) in {int, float}
            and 0.05 < x < 0.48
            and 0.10 < y < 0.24
        ):
            return x, y
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return None
