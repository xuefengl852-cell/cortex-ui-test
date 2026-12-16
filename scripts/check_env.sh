#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
source "$project_dir/scripts/env.sh"

printf 'Python:  '; "$project_dir/.venv/bin/python" --version
printf 'pytest:  '; "$project_dir/.venv/bin/pytest" --version
printf 'Node:    '; node --version
printf 'npm:     '; npm --version
printf 'Appium:  '; appium --version
printf 'Allure:  '; allure --version
if xcodebuild -version >/dev/null 2>&1; then
  printf 'Xcode:\n'; xcodebuild -version
  printf '\nAvailable iOS simulators:\n'
  xcrun simctl list devices available
else
  printf 'Xcode:   NOT INSTALLED\n'
fi
printf '\nInstalled Appium drivers:\n'
appium driver list --installed
