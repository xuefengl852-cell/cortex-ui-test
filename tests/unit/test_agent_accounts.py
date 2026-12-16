from __future__ import annotations

import pytest
import yaml
from openpyxl import Workbook

from mobile_ui.data import agent_accounts
from mobile_ui.data.agent_accounts import SERVICE_WORKBOOK_NAMES, load_agent_accounts


def test_load_agent_accounts_uses_first_matching_service_row(tmp_path) -> None:
    """验证每个服务只读取其主账号，且密码不会进入对象的字符串表示。"""

    path = tmp_path / "accounts.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["agent服务", "账号", "密码", "备注"])
    for name in SERVICE_WORKBOOK_NAMES.values():
        sheet.append([name, f"{name}@example.test", "private-password"])
        sheet.append([None, "alternate@example.test", "other-password"])
    workbook.save(path)

    accounts = load_agent_accounts(path)

    assert set(accounts) == set(SERVICE_WORKBOOK_NAMES)
    assert accounts["Gmail"].username == "google mail@example.test"
    assert accounts["Gmail"].password == "private-password"
    assert "private-password" not in repr(accounts["Gmail"])


def test_load_agent_accounts_omits_incomplete_rows(tmp_path) -> None:
    """验证缺少密码的服务不会产生可用于登录的账号。"""

    path = tmp_path / "accounts.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["agent服务", "账号", "密码"])
    sheet.append(["google mail", "one@example.test", None])
    workbook.save(path)

    assert "Gmail" not in load_agent_accounts(path)


def test_local_yaml_takes_priority_over_workbook(tmp_path, monkeypatch) -> None:
    """验证用例优先读取项目本地数据文件，不依赖原始工作簿持续存在。"""

    path = tmp_path / "app_management.local.yaml"
    path.write_text(
        yaml.safe_dump(
            {"services": {"Gmail": {"username": "yaml@example.test", "password": "yaml-secret"}}}
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(agent_accounts, "local_account_data_path", lambda: path)
    monkeypatch.setattr(
        agent_accounts,
        "account_workbook_path",
        lambda: tmp_path / "missing.xlsx",
    )

    accounts = load_agent_accounts()

    assert accounts["Gmail"].username == "yaml@example.test"
    assert accounts["Gmail"].password == "yaml-secret"
    assert "yaml-secret" not in repr(accounts)


def test_confirmed_account_label_is_local_and_private(tmp_path, monkeypatch) -> None:
    """验证显式面板标识从本地数据加载，且不进入对象或集合的字符串表示。"""

    path = tmp_path / "app_management.local.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "services": {
                    "Slack": {
                        "username": "test@example.test",
                        "password": "secret",
                        "expected_account_label": " synthetic-member ",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(agent_accounts, "local_account_data_path", lambda: path)
    accounts = load_agent_accounts()
    assert accounts["Slack"].expected_account_label == "synthetic-member"
    assert "synthetic-member" not in repr(accounts)


def test_mail_client_password_can_be_loaded_from_keychain(tmp_path, monkeypatch) -> None:
    """验证自动识别邮箱的客户端授权码可以仅保存在钥匙串，不写入 YAML。"""

    path = tmp_path / "app_management.local.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "services": {
                    "其他邮箱": {
                        "username": "synthetic@example.test",
                        "password_keychain_service": "synthetic-mail",
                        "account_type": "auto",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    calls = []

    def read_secret(service, username):
        """只为预期条目返回虚构凭据。"""
        calls.append((service, username))
        return "synthetic-client-secret"

    monkeypatch.setattr(agent_accounts, "read_keychain_secret", read_secret)
    loaded = load_agent_accounts(path)
    assert calls == [("synthetic-mail", "synthetic@example.test")]
    assert loaded["其他邮箱"].password == "synthetic-client-secret"
    assert loaded["其他邮箱"].account_type == "auto"
    assert "synthetic-client-secret" not in repr(loaded)


def test_incomplete_account_does_not_access_keychain(tmp_path, monkeypatch) -> None:
    """验证缺少邮箱时不读取任意钥匙串凭据。"""

    path = tmp_path / "app_management.local.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "services": {
                    "其他邮箱": {
                        "password_keychain_service": "synthetic-mail",
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    def unexpected_read(*args):
        """将无邮箱的凭据读取视为测试失败。"""
        raise AssertionError("unexpected keychain read")

    monkeypatch.setattr(agent_accounts, "read_keychain_secret", unexpected_read)
    assert load_agent_accounts(path) == {}


@pytest.mark.parametrize("scope,expected", ((None, ""), (" all ", "all")))
def test_notion_page_scope_requires_explicit_local_configuration(tmp_path, scope, expected):
    """验证未配置时不默认全部授权，显式范围从私有文件准确读取。"""

    path = tmp_path / "accounts.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "services": {
                    "Notion": {
                        "username": "synthetic@example.test",
                        "password": "synthetic-only",
                        "page_scope": scope,
                    }
                }
            }
        )
    )
    assert load_agent_accounts(path)["Notion"].page_scope == expected


def test_notion_unknown_page_scope_cannot_become_all_pages(tmp_path):
    """验证误写授权范围不会被当作全部页面权限。"""

    path = tmp_path / "accounts.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "services": {
                    "Notion": {
                        "username": "synthetic@example.test",
                        "password": "synthetic-only",
                        "page_scope": "unknown",
                    }
                }
            }
        )
    )
    with pytest.raises(ValueError, match="page_scope"):
        load_agent_accounts(path)
