"""修复当前国际版测试手机的失效官方隧道，不终止其他设备或未知服务。"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import signal
import subprocess
import urllib.error
import urllib.request
from contextlib import suppress
from pathlib import Path
from time import monotonic, sleep

from mobile_ui.config import LOONA_BUNDLE_IDS, load_settings

REGISTRY = "http://127.0.0.1:42314/remotexpc/tunnels"


def target_tunnel_processes(rows: str, device: str) -> list[tuple[int, str]]:
    """仅选择root拥有、官方隧道命令且唯一设备参数精确匹配当前手机的进程。"""
    matches = []
    for line in rows.splitlines():
        parts = line.split(None, 2)
        if len(parts) != 3 or parts[0] != "0" or not parts[1].isdigit():
            continue
        try:
            args = shlex.split(parts[2])
        except ValueError:
            continue
        if not any(
            arg == "tunnel-creation" or arg.endswith("/tunnel-creation.mjs") for arg in args
        ):
            continue
        positions = [i for i, arg in enumerate(args) if arg == "--udid"]
        if len(positions) != 1 or positions[0] + 1 >= len(args):
            continue
        if args[positions[0] + 1].casefold() == device.casefold():
            matches.append((int(parts[1]), parts[2]))
    return matches


def registry_tunnels() -> dict | None:
    """读取本机官方注册接口，拒绝把未知HTTP服务或坏数据当成可安全重启的空注册表。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(REGISTRY, timeout=3) as response:
            data = json.load(response)
    except urllib.error.HTTPError:
        raise RuntimeError("注册端口由未知HTTP服务占用，未停止任何进程") from None
    except urllib.error.URLError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("tunnels"), dict):
        raise RuntimeError("注册服务数据结构不符，未停止任何进程")
    return data["tunnels"]


def check_registry_scope(tunnels: dict | None, device: str) -> None:
    """只允许处理当前手机或空注册表；其他手机共用时拒绝重启。"""
    if tunnels and any(key.casefold() != device.casefold() for key in tunnels):
        raise RuntimeError("注册服务还包含其他设备，禁止自动重启共享隧道")


def process_rows() -> str:
    """仅在内存读取进程列表，设备标识和完整命令不输出到共享日志。"""
    return subprocess.run(
        ["ps", "-axo", "uid=,pid=,command="], capture_output=True, text=True, check=True
    ).stdout


def main() -> None:
    """确认目标及注册范围后终止精确匹配的旧进程，再运行官方隧道工具。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", type=Path, required=True)
    parser.add_argument("--appium", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    settings = load_settings()
    if settings.ios.bundle_id != LOONA_BUNDLE_IDS["global"] or not settings.ios.udid:
        raise RuntimeError("未配置国际版测试手机，未停止任何进程")
    device = settings.ios.udid
    current = registry_tunnels()
    check_registry_scope(current, device)
    processes = target_tunnel_processes(process_rows(), device)
    if args.check:
        print(
            json.dumps(
                {
                    "matching_old_processes": len(processes),
                    "registry_devices": len(current or {}),
                    "modified": False,
                }
            )
        )
        return
    if current:
        raise RuntimeError("当前手机已有隧道记录，先核验其可用性；未停止已有服务")
    if os.geteuid() != 0:
        raise RuntimeError("需要本机管理员认证；请使用start_global_ui_tunnel.sh --restart-stale")
    if not args.node.is_file() or not args.appium.is_file():
        raise RuntimeError("缺少已安装的Node或Appium，未停止任何进程")
    for pid, command in processes:
        # 每次发送信号前重查PID与原命令，防止PID复用或命中其他设备。
        if (pid, command) in target_tunnel_processes(process_rows(), device):
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGTERM)
    deadline = monotonic() + 12
    while monotonic() < deadline:
        if not target_tunnel_processes(process_rows(), device) and registry_tunnels() is None:
            break
        sleep(0.3)
    else:
        raise RuntimeError("旧服务未完全退出；未强杀、未启动冲突服务")
    print("已退出本测试手机对应的失效隧道；启动官方隧道并保持窗口打开。", flush=True)
    os.execv(
        str(args.node),
        [
            str(args.node),
            str(args.appium),
            "driver",
            "run",
            "xcuitest",
            "tunnel-creation",
            "--udid",
            device,
        ],
    )


if __name__ == "__main__":
    main()
