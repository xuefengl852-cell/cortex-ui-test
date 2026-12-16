#!/bin/zsh
set -euo pipefail

account="${1:-}"
service="${2:-loona-ui-test-imap}"

if [[ -z "${account}" ]]; then
  echo "用法: $0 <邮箱地址> [钥匙串服务名]" >&2
  exit 2
fi

echo "即将把密码或邮箱授权码保存到 macOS 钥匙串。"
echo "邮箱账号: ${account}"
echo "钥匙串服务: ${service}"
echo "请按所选服务输入邮箱授权码或 Loona 原密码，输入内容不会显示。"

security add-generic-password \
  -U \
  -a "${account}" \
  -s "${service}" \
  -l "Loona UI Test Credential" \
  -w

echo "凭据已保存到 macOS 钥匙串。"
