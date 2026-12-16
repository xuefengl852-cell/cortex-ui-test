#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
source "$project_dir/scripts/env.sh"

if ! xcodebuild -version >/dev/null 2>&1; then
  printf '%s\n' 'Xcode is not installed. Install Xcode from the App Store first.' >&2
  exit 2
fi

xcodebuild -runFirstLaunch
if appium driver list --installed | grep -q xcuitest; then
  printf '%s\n' 'The XCUITest driver is already installed.'
else
  PYTHON="$project_dir/.venv/bin/python" npm_config_python="$project_dir/.venv/bin/python" appium driver install xcuitest
fi
appium driver doctor xcuitest
