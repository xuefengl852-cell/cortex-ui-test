from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from openpyxl import load_workbook

from mobile_ui.config import PROJECT_ROOT
from mobile_ui.data.oauth_catalog import APPLICATION_SERVICE_NAMES
from mobile_ui.integrations.keychain import read_keychain_secret
from mobile_ui.integrations.verification_email import ImapVerificationSettings

SERVICE_WORKBOOK_NAMES = {
    "Gmail": "google mail",
    "Google Calendar": "google calendar",
    "Google Drive": "google drive",
    "Google Contacts": "google contacts",
    "Slack": "slack",
    "Notion": "notion",
    "Outlook Mail": "outlook mail",
    "Outlook Calendar": "outlook calendar",
    "Outlook People": "outlook people",
}


@dataclass(frozen=True, repr=False)
class AgentAccount:
    """仅在内存中保存第三方服务测试账号，避免日志意外展示凭据。"""

    service: str
    username: str = field(repr=False)
    password: str = field(repr=False)
    workspace: str = field(default="", repr=False)
    account_type: str = field(default="", repr=False)
    verification_email: ImapVerificationSettings | None = field(default=None, repr=False)
    expected_account_label: str = field(default="", repr=False)
    page_scope: str = field(default="", repr=False)


def account_workbook_path() -> Path:
    """读取原始测试账号工作簿路径，用于首次导入或兼容旧配置。"""

    configured = os.getenv("AGENT_TEST_ACCOUNTS_XLSX", "").strip()
    if configured:
        return Path(configured).expanduser()
    return Path.home() / "Downloads" / "agent服务测试账号.xlsx"


def local_account_data_path() -> Path:
    """返回国际版应用管理的本地私有 YAML 数据文件路径。"""

    return PROJECT_ROOT / "test_data" / "loona" / "global" / "app_management.local.yaml"


def _load_workbook_accounts(source: Path) -> dict[str, AgentAccount]:
    """按工作簿第一列的服务名读取对应首个账号与密码。"""

    if not source.is_file():
        raise FileNotFoundError("未找到应用管理测试账号表，请设置 AGENT_TEST_ACCOUNTS_XLSX")

    # 这份表格的工作表维度元数据不准确，不能使用 openpyxl 的 read_only 模式。
    workbook = load_workbook(source, read_only=False, data_only=True)
    try:
        rows: dict[str, tuple[str, str]] = {}
        for service, username, password, *_ in workbook.active.iter_rows(
            min_row=2, values_only=True
        ):
            name = str(service or "").strip().casefold()
            if name and name not in rows:
                rows[name] = (str(username or "").strip(), str(password or "").strip())

        accounts: dict[str, AgentAccount] = {}
        for service, workbook_name in SERVICE_WORKBOOK_NAMES.items():
            username, password = rows.get(workbook_name, ("", ""))
            if username and password:
                accounts[service] = AgentAccount(service, username, password)
        return accounts
    finally:
        workbook.close()


def _load_yaml_accounts(source: Path) -> dict[str, AgentAccount]:
    """从项目本地私有数据文件读取应用管理账号并进行基础校验。"""

    with source.open(encoding="utf-8") as data_file:
        raw = yaml.safe_load(data_file) or {}
    services = raw.get("services") if isinstance(raw, dict) else None
    if not isinstance(services, dict):
        raise TypeError("应用管理账号数据文件需要 services 映射")

    accounts: dict[str, AgentAccount] = {}
    for service in APPLICATION_SERVICE_NAMES:
        values = services.get(service)
        if not isinstance(values, dict):
            continue
        username = str(values.get("username") or "").strip()
        password = str(values.get("password") or "").strip()
        keychain_service = str(values.get("password_keychain_service") or "").strip()
        if username and not password and keychain_service:
            password = read_keychain_secret(keychain_service, username)
        if username and password:
            workspace = str(values.get("workspace") or "").strip()
            account_type = str(values.get("account_type") or "").strip()
            page_scope = str(values.get("page_scope") or "").strip().casefold()
            if service == "Notion" and page_scope not in {"", "all"}:
                raise ValueError("Notion page_scope 只支持留空或显式填写 all")
            mail = values.get("verification_email")
            mail_settings = None
            if (
                service in {"Slack", "Zoom"}
                and isinstance(mail, dict)
                and mail.get("enabled") is True
            ):
                mail_settings = ImapVerificationSettings.from_mapping(mail)
                if mail_settings.address.casefold() != username.casefold():
                    raise ValueError(f"{service} 收码邮箱必须与登录测试账号完全一致")
                if service == "Slack" and (
                    mail_settings.host != "imap.feishu.cn" or mail_settings.port != 993
                ):
                    raise ValueError("本轮Slack收码只支持已核验的飞书IMAP TLS地址及993端口")
            accounts[service] = AgentAccount(
                service,
                username,
                password,
                workspace,
                account_type,
                mail_settings,
                str(values.get("expected_account_label") or "").strip(),
                page_scope,
            )
    return accounts


def load_agent_accounts(path: Path | None = None) -> dict[str, AgentAccount]:
    """优先从项目本地 YAML 加载账号，未导入时兼容原始工作簿。"""

    if path is not None:
        if path.suffix.lower() == ".xlsx":
            return _load_workbook_accounts(path)
        return _load_yaml_accounts(path)
    local_path = local_account_data_path()
    if local_path.is_file():
        return _load_yaml_accounts(local_path)
    return _load_workbook_accounts(account_workbook_path())
