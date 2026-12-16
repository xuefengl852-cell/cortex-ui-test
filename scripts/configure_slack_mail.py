from __future__ import annotations

import argparse
import getpass

from mobile_ui.data.agent_accounts import load_agent_accounts
from mobile_ui.integrations.keychain import write_keychain_secret
from mobile_ui.integrations.slack_verification_email import SlackConfirmationCodeReader


def main() -> int:
    """从本机静默输入Slack收码邮箱专用密码，并只验证IMAP只读登录，不查看邮件。"""

    parser = argparse.ArgumentParser(description="配置Slack飞书邮箱收码；不输出密码或验证码")
    parser.add_argument(
        "--store-password", action="store_true", help="静默输入并覆盖本机钥匙串专用密码"
    )
    args = parser.parse_args()
    account = load_agent_accounts().get("Slack")
    if account is None or account.verification_email is None:
        print("请先在本地app_management.local.yaml启用Slack.verification_email")
        return 2
    settings = account.verification_email
    if args.store_password:
        secret = getpass.getpass("粘贴飞书邮箱专用密码（不回显，不是Slack密码）: ")
        if not secret:
            print("输入为空，未修改钥匙串")
            return 2
        write_keychain_secret(settings.keychain_service, settings.address, secret)
    try:
        valid = SlackConfirmationCodeReader(settings).validate_connection()
    except RuntimeError:
        valid = False
    if valid:
        print("Slack邮箱IMAP只读登录通过；未读取任何邮件正文")
        return 0
    print("Slack邮箱IMAP认证未通过，请核对原始专用密码和飞书第三方客户端配置；未重试登录")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
