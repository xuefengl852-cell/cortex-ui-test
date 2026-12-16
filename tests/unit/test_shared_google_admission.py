from types import SimpleNamespace

from mobile_ui.data.agent_accounts import AgentAccount
from tests.fixtures.app_connection_fixtures import (
    block_shared_google_identity,
    google_identity_is_blocked,
)


def test_official_challenge_blocks_only_same_google_identity_for_current_batch():
    """同一验证受阻身份不重复请求，其他Google账号及独立提供商不被误阻塞。"""
    config = SimpleNamespace()
    account = AgentAccount("Gmail", "synthetic@example.test", "fake")
    block_shared_google_identity(config, account)
    assert google_identity_is_blocked(
        config, AgentAccount("Google Drive", account.username, "fake")
    )
    assert google_identity_is_blocked(
        config, AgentAccount("Notion", account.username, "fake", account_type="google")
    )
    assert not google_identity_is_blocked(
        config, AgentAccount("Gmail", "another@example.test", "fake")
    )
    assert not google_identity_is_blocked(config, AgentAccount("Slack", account.username, "fake"))
    assert account.username not in repr(config)
