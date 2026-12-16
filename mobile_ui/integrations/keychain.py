from __future__ import annotations

import shlex
import subprocess


def read_keychain_secret(service: str, account: str, *, missing_ok: bool = False) -> str:
    """读取指定钥匙串条目，错误信息中不包含敏感值。"""

    result = subprocess.run(
        ["security", "find-generic-password", "-w", "-s", service, "-a", account],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        if missing_ok and result.returncode == 44:
            return ""
        raise RuntimeError(f"无法读取钥匙串条目：{service}")
    return result.stdout.removesuffix("\n")


def write_keychain_secret(service: str, account: str, secret: str) -> None:
    """通过标准输入保存临时密码，避免敏感值进入进程命令行参数。"""

    command = shlex.join(["add-generic-password", "-U", "-s", service, "-a", account, "-w", secret])
    subprocess.run(
        ["security", "-i"],
        input=command + "\n",
        capture_output=True,
        text=True,
        check=False,
    )
    if read_keychain_secret(service, account) != secret:
        raise RuntimeError(f"无法验证钥匙串条目写入结果：{service}")


def delete_keychain_secret(service: str, account: str) -> None:
    """仅在原密码恢复验证通过后移除本次测试的临时密码条目。"""

    result = subprocess.run(
        ["security", "delete-generic-password", "-s", service, "-a", account],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode not in (0, 44):
        raise RuntimeError(f"无法清理钥匙串条目：{service}")
