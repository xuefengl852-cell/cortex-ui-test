"""复用已有可信WDA，为专项UI提供明确选定的已配对控制链路。"""

from __future__ import annotations

import ipaddress
import json
import os
import shutil
import subprocess
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path
from time import monotonic, sleep
from urllib.parse import urlsplit

from mobile_ui.config import PROJECT_ROOT, load_settings
from mobile_ui.core.appium_server import AppiumServerManager
from mobile_ui.core.device_admission import physical_ios_lock_state
from scripts.run_email_network_tests import (
    ensure_wda_idle,
    private_log,
    read_json_url,
    ready,
    stop_owned,
    trusted_product,
)


def wda_startup_failure_reason(log: Path) -> str:
    """仅输出日志中最后一种明确的启动阻塞，不把原始设备或账号信息写入公开报告。"""
    try:
        with log.open("rb") as stream:
            stream.seek(0, os.SEEK_END)
            stream.seek(max(0, stream.tell() - 200_000))
            text = stream.read().decode(errors="replace")
    except OSError:
        text = ""
    known = {
        "Developer App Certificate is not trusted": (
            "iOS拒绝WDA开发者证书信任；需核对本次安装的系统信任状态"
        ),
        "Timed out while enabling automation mode": (
            "XCTest启用UI自动化模式超时；需核对手机的系统授权"
        ),
        "Exiting due to IDE disconnection": ("XCTest与IDE控制通道断开；本轮WDA服务未就绪"),
    }
    marker = max(known, key=text.rfind)
    if text.rfind(marker) >= 0:
        return known[marker] + "；未重签或更换证书"
    return "原可信WDA启动未通过；未重签或更换证书"


def coredevice_wda_url(device: str) -> str:
    """从指定配对手机的实际CoreDevice隧道读取地址，不猜IP或改动系统隧道。"""
    with tempfile.TemporaryDirectory(prefix="loona-toggle-device-") as directory:
        output = Path(directory) / "device.json"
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
            raise RuntimeError("不能读取指定手机的CoreDevice隧道")
        properties = json.loads(output.read_text())["result"]["connectionProperties"]
    if properties.get("pairingState") != "paired" or properties.get("tunnelState") != "connected":
        raise RuntimeError("指定手机的配对隧道尚未连接")
    address = ipaddress.ip_address(properties["tunnelIPAddress"])
    if not address.is_private or address.is_loopback or address.is_unspecified:
        raise RuntimeError("CoreDevice未提供可核验的专用隧道地址")
    host = f"[{address}]" if address.version == 6 else str(address)
    return f"http://{host}:8100"


def ensure_paired_transport(device: str, transport: str) -> None:
    """只读核验指定手机的唯一传输记录，不把CoreDevice路由等同于数据线插拔状态。"""
    if transport not in {"USB", "Network"}:
        raise ValueError("配对转发准入仅支持USB或Network")
    env = os.environ.copy()
    env.update(
        LOONA_DEVICE_ID=device,
        LOONA_WDA_TRANSPORT=transport,
        LOONA_APPIUM_DRIVER_PACKAGE=str(
            Path(env.get("APPIUM_HOME", str(Path.home() / ".appium")))
            / "node_modules/appium-xcuitest-driver/package.json"
        ),
    )
    try:
        result = subprocess.run(
            [
                shutil.which("node") or str(Path.home() / ".local/bin/node"),
                str(PROJECT_ROOT / "scripts/paired_wda_forward.cjs"),
                "--probe",
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        proof = json.loads(result.stdout) if result.returncode == 0 else None
        if (
            not isinstance(proof, dict)
            or proof.get("transport") != transport
            or type(proof.get("selected_count")) is not int
            or proof["selected_count"] != 1
        ):
            raise ValueError("所选配对通道不唯一或不可用")
    except (OSError, ValueError, subprocess.SubprocessError):
        raise RuntimeError(
            f"未确认指定手机的唯一{transport}调试通道；未启动UI，也未回退其他链路。"
            "此结果不能单独判断数据线是否已插入"
        ) from None


@contextmanager
def managed_ui_environment(run: Path, xctestrun: Path | None = None, *, transport: str = "USB"):
    """只管理本次创建的服务和进程，复用可信签名，不接管已有UI会话或管理员隧道。"""
    settings = load_settings()
    server_url = urlsplit(settings.appium.server_url)
    if (
        settings.ios.bundle_id != "com.keyirobot.loona-dm"
        or not settings.ios.udid
        or settings.ios.app
        or not settings.ios.no_reset
        or server_url.hostname not in {"localhost", "127.0.0.1"}
        or server_url.port != 4723
        or server_url.path not in {"", "/"}
    ):
        raise RuntimeError("专项只支持当前已安装的国际版及本机4723端口")
    if transport not in {"USB", "Network", "CoreDevice"}:
        raise ValueError("调试链路必须显式选择USB、Network或CoreDevice")
    if transport in {"USB", "Network"}:
        ensure_paired_transport(settings.ios.udid, transport)
    if physical_ios_lock_state(settings.ios.udid) != "unlocked":
        raise RuntimeError("未确认手机已解锁，未启动UI")
    env = os.environ.copy()
    env.update(NO_PROXY="*", no_proxy="*", IOS_USE_PREINSTALLED_WDA="false")
    with ExitStack() as stack:
        server = AppiumServerManager(settings.appium)
        server.start()
        stack.callback(server.stop)
        if server._process is None:
            try:
                sessions = read_json_url(settings.appium.server_url + "/appium/sessions")["value"]
            except (OSError, ValueError, KeyError):
                raise RuntimeError("现有Appium不能确认空闲，未接管其他任务") from None
            if not isinstance(sessions, list) or sessions:
                raise RuntimeError("现有Appium有会话，未接管其他任务")
        env.update(
            LOONA_DEVICE_ID=settings.ios.udid,
            LOONA_WDA_TRANSPORT=transport,
            LOONA_PORT_FILE=str(run / "usb-port.txt"),
            LOONA_APPIUM_DRIVER_PACKAGE=str(
                Path(env.get("APPIUM_HOME", str(Path.home() / ".appium")))
                / "node_modules/appium-xcuitest-driver/package.json"
            ),
        )
        if transport == "CoreDevice":
            url = coredevice_wda_url(settings.ios.udid)
        else:
            node = shutil.which("node") or str(Path.home() / ".local/bin/node")
            forward = subprocess.Popen(
                [node, str(PROJECT_ROOT / "scripts/paired_wda_forward.cjs")],
                env=env,
                stdout=private_log(stack, run / "usb-private.log"),
                stderr=subprocess.STDOUT,
            )
            stack.callback(stop_owned, forward)
            deadline = monotonic() + 15
            port = run / "usb-port.txt"
            while not port.exists() and forward.poll() is None and monotonic() < deadline:
                sleep(0.2)
            if not port.exists():
                raise RuntimeError("所选配对链路转发未建立，未回退或切换网络")
            url = "http://127.0.0.1:" + port.read_text().strip()
        if not ready(url):
            product = trusted_product(xctestrun, settings.ios.udid)
            wda = subprocess.Popen(
                [
                    "/usr/bin/xcodebuild",
                    "test-without-building",
                    "-xctestrun",
                    str(product),
                    "-destination",
                    "id=" + settings.ios.udid,
                    "-resultBundlePath",
                    str(run / "WDA.xcresult"),
                    "-test-timeouts-enabled",
                    "NO",
                ],
                cwd=PROJECT_ROOT,
                env=env,
                stdout=private_log(stack, run / "wda-private.log"),
                stderr=subprocess.STDOUT,
            )
            stack.callback(stop_owned, wda, True)
            deadline = monotonic() + 150
            while wda.poll() is None and not ready(url) and monotonic() < deadline:
                sleep(0.5)
            if not ready(url):
                raise RuntimeError(wda_startup_failure_reason(run / "wda-private.log"))
        ensure_wda_idle(read_json_url(url + "/status"))
        env["IOS_WEB_DRIVER_AGENT_URL"] = url
        destination = run / "wda-url-private.txt"
        destination.write_text(url)
        destination.chmod(0o600)
        print(f"{transport}配对链路及可信WDA准入通过。", flush=True)
        yield env
