from __future__ import annotations

import hashlib

import pytest

from mobile_ui.data.agent_accounts import AgentAccount

SUPPORTED_CONNECTIONS = (
    "Gmail",
    "Google Calendar",
    "Google Drive",
    "Google Contacts",
    "其他邮箱",
    "Notion",
    "Microsoft Teams",
    "Microsoft To Do",
    "ClickUp",
    "Zoom",
    "Outlook Mail",
    "Outlook Calendar",
    "Outlook People",
    "Slack",
)


def block_shared_google_identity(config, account: AgentAccount) -> None:
    """本批次官方验证受阻后只标记同一Google测试身份，不再重复提交其余服务。"""
    if (
        account.service not in {"Gmail", "Google Calendar", "Google Contacts", "Google Drive"}
        and account.account_type != "google"
    ):
        return
    key = hashlib.sha256(account.username.casefold().encode()).hexdigest()
    blocked = getattr(config, "_loona_google_identity_blocked", set())
    config._loona_google_identity_blocked = blocked | {key}


def google_identity_is_blocked(config, account: AgentAccount) -> bool:
    """仅对同一身份的Google或显式Google SSO服务复用阻塞，不影响其他测试账号。"""
    google_service = account.service in {
        "Gmail",
        "Google Calendar",
        "Google Contacts",
        "Google Drive",
    }
    if not google_service and account.account_type != "google":
        return False
    key = hashlib.sha256(account.username.casefold().encode()).hexdigest()
    return key in getattr(config, "_loona_google_identity_blocked", set())


def pytest_addoption(parser: pytest.Parser) -> None:
    """真实绑定必须显式选择服务，避免日常回归意外写入第三方授权。"""

    parser.addoption(
        "--authorize-service",
        action="append",
        choices=SUPPORTED_CONNECTIONS,
        default=[],
        help="允许本轮创建并清理指定服务的专用测试绑定，可重复指定",
    )
    parser.addoption(
        "--provider-verification-wait-seconds",
        type=int,
        default=0,
        help="应用绑定遇到官方验证时等待测试人员完成的秒数，默认 0，最多 1800",
    )
    parser.addoption(
        "--toggle-account-source",
        choices=("login", "registration"),
        default="login",
        help="启停基线使用长期登录或独立注册并最终注销的临时账号",
    )
    parser.addoption(
        "--toggle-reconnect-owned",
        action="store_true",
        default=False,
        help="启停后断开并重连本轮新建的绑定，不采用运行前已有授权",
    )


def pytest_configure(config: pytest.Config) -> None:
    """在创建真机会话前拒绝无效的人工验证等待预算。"""

    if not 0 <= config.getoption("--provider-verification-wait-seconds") <= 1800:
        raise pytest.UsageError("provider-verification-wait-seconds 必须在 0–1800 之间")


@pytest.fixture()
def connection_account(
    request: pytest.FixtureRequest,
    agent_service_accounts: dict[str, AgentAccount],
) -> AgentAccount:
    """只向已显式启用的服务提供私有账号，不将凭据加入参数或报告。"""

    service = request.param
    if service not in request.config.getoption("--authorize-service"):
        pytest.skip("真实服务绑定未通过 --authorize-service 显式启用")
    account = agent_service_accounts.get(service)
    if account is None:
        pytest.skip("本地私有文件缺少该服务的专用测试账号")
    if google_identity_is_blocked(request.config, account):
        pytest.skip("同一Google测试身份本批次已遇官方验证阻塞，未重复发起授权")
    if service == "ClickUp" and not account.workspace:
        pytest.skip("ClickUp 需要核验并配置预期测试 workspace")
    if service == "Slack" and not account.workspace:
        pytest.skip("Slack需要配置指定测试工作区的HTTPS地址")
    if service == "Slack" and not account.expected_account_label:
        pytest.skip("Slack需要配置用户已确认的expected_account_label")
    if service.startswith("Outlook ") and account.account_type not in {"work", "personal"}:
        pytest.skip("Outlook 需要显式配置 account_type 为 work 或 personal")
    if service == "其他邮箱" and account.account_type != "auto":
        pytest.skip("其他邮箱需要配置 account_type 为 auto，使用 App 自动识别服务器")
    if service == "Notion" and account.account_type != "google":
        pytest.skip("Notion 需要配置已核验的 Google 登录身份，邮箱验证码流程须另配收码条件")
    wait_seconds = request.config.getoption("--provider-verification-wait-seconds")
    if wait_seconds:
        request.getfixturevalue("driver").provider_verification_wait_seconds = wait_seconds
    return account
