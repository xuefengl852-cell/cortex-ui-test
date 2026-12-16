#!/usr/bin/env bash
# 为本项目配置的国际版测试 iPhone 启动官方 Appium 调试隧道。
set -euo pipefail

if [[ $# -gt 1 || ( $# -eq 1 && "$1" != --check && "$1" != --restart-stale ) ]]; then
  printf '用法：bash %s [--check|--restart-stale]\n' "$0" >&2
  exit 2
fi

loona_project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$loona_project_dir"
loona_node_bin="$(command -v node)"
loona_appium_bin="$(command -v appium || true)"
loona_appium_bin="${loona_appium_bin:-$HOME/.local/bin/appium}"
loona_appium_home="${APPIUM_HOME:-$HOME/.appium}"

if [[ ! -x "$loona_project_dir/.venv/bin/python" || ! -f "$loona_appium_bin" ]]; then
  printf '缺少项目 Python 环境或 Appium，请先按项目 SETUP 配置。\n' >&2
  exit 1
fi

loona_device_id="$(.venv/bin/python - <<'PY'
import re

from mobile_ui.config import LOONA_BUNDLE_IDS, load_settings

ios = load_settings().ios
if ios.bundle_id != LOONA_BUNDLE_IDS["global"] or not re.fullmatch(
    r"(?:[0-9a-fA-F]{8}-[0-9a-fA-F]{16}|[0-9a-fA-F]{40})", ios.udid or ""
):
    raise SystemExit("未配置国际版测试真机，拒绝为全部连接设备建隧道。")
print(ios.udid)
PY
)"

if [[ "${1:-}" == --check ]]; then
  printf '国际版目标、设备标识格式、Python、Node 和 Appium 检查通过；未创建隧道。\n'
  exit 0
fi

if [[ "${1:-}" == --restart-stale ]]; then
  printf '核验并修复当前测试手机的失效隧道；遇到其他设备共用注册服务时停止。\n'
  exec /usr/bin/sudo /usr/bin/env "APPIUM_HOME=$loona_appium_home" \
    "$loona_project_dir/.venv/bin/python" -m scripts.restart_global_ui_tunnel \
    --node "$loona_node_bin" --appium "$loona_appium_bin"
fi

printf '只为项目配置的国际版测试 iPhone 创建调试隧道。\n'
printf '若系统提示，请在此终端输入本机管理员密码。成功后保持窗口打开；Ctrl+C 可停止。\n'
exec /usr/bin/sudo /usr/bin/env "APPIUM_HOME=$loona_appium_home" \
  "$loona_node_bin" "$loona_appium_bin" driver run xcuitest tunnel-creation \
  --udid "$loona_device_id"
