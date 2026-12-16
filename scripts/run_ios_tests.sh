#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
source "$project_dir/scripts/env.sh"
cd "$project_dir"

if [ -f "$project_dir/.env" ]; then
  set -a
  source "$project_dir/.env"
  set +a
fi

if ! xcodebuild -version >/dev/null 2>&1; then
  printf '%s\n' 'Xcode is required. Install it from the App Store, then run this script again.' >&2
  exit 2
fi

if [ -z "${IOS_UDID:-}" ]; then
  simulator_info=$("$project_dir/.venv/bin/python" scripts/select_ios_simulator.py)
  IFS='|' read -r IOS_UDID IOS_DEVICE_NAME IOS_PLATFORM_VERSION <<< "$simulator_info"
  export IOS_UDID IOS_DEVICE_NAME IOS_PLATFORM_VERSION
  xcrun simctl boot "$IOS_UDID" >/dev/null 2>&1 || true
  open "/Applications/Xcode.app/Contents/Developer/Applications/Simulator.app"
  xcrun simctl bootstatus "$IOS_UDID" -b
fi

"$project_dir/.venv/bin/python" -m pytest "$@"
