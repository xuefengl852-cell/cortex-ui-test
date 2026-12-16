#!/bin/zsh
set -euo pipefail

export DEVELOPER_DIR="/Applications/Xcode.app/Contents/Developer"

echo "Xcode 26.3 initialization"
echo "Enter your Mac login password when Password: appears."
echo "No characters will be displayed while you type."
echo

sudo -v
sudo xcode-select --switch "$DEVELOPER_DIR"
sudo DEVELOPER_DIR="$DEVELOPER_DIR" xcodebuild -license accept
sudo DEVELOPER_DIR="$DEVELOPER_DIR" xcodebuild -runFirstLaunch

echo
echo "XCODE_INITIALIZATION_COMPLETE"
echo "You can close this Terminal window and return to Codex."
read -r "?Press Return to close this window..."
