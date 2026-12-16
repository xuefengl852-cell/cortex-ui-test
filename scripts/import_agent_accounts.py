from __future__ import annotations

import os

import yaml

from mobile_ui.data.agent_accounts import (
    SERVICE_WORKBOOK_NAMES,
    account_workbook_path,
    load_agent_accounts,
    local_account_data_path,
)
from mobile_ui.integrations.keychain import read_keychain_secret, write_keychain_secret


def main() -> None:
    """将工作簿主账号写入本地配置，密码存入 macOS 钥匙串。"""

    destination = local_account_data_path()
    if destination.exists():
        raise FileExistsError("本地应用管理账号数据文件已存在；为避免覆盖，请先人工检查")

    accounts = load_agent_accounts(account_workbook_path())
    missing = sorted(set(SERVICE_WORKBOOK_NAMES) - set(accounts))
    if missing:
        raise ValueError(f"工作簿缺少应用管理主账号或密码：{', '.join(missing)}")

    services = {}
    for service in SERVICE_WORKBOOK_NAMES:
        account = accounts[service]
        reference = "loona-ui-test-app-" + service.lower().replace(" ", "-")
        current = read_keychain_secret(reference, account.username, missing_ok=True)
        if current and current != account.password:
            raise ValueError(f"{service} 的工作簿密码与本机钥匙串不同，未覆盖现有凭据")
        if not current:
            write_keychain_secret(reference, account.username, account.password)
        services[service] = {"username": account.username, "password_keychain_service": reference}
    payload = {"services": services}
    serialized = yaml.safe_dump(payload, allow_unicode=True, sort_keys=False)
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as data_file:
        data_file.write(serialized)
    print(f"已为 {len(services)} 项应用导入本地账号和钥匙串密码引用")


if __name__ == "__main__":
    main()
