from __future__ import annotations

import ssl
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime
from unittest.mock import Mock

import pytest
import yaml

from mobile_ui.data.agent_accounts import load_agent_accounts
from mobile_ui.integrations import slack_verification_email as slack_mail
from mobile_ui.integrations.slack_verification_email import (
    SlackConfirmationCodeReader,
    SlackMailCheckpoint,
)
from mobile_ui.integrations.verification_email import ImapVerificationSettings


def reader() -> SlackConfirmationCodeReader:
    """构造只使用合成测试身份的收码器，不连接真实邮箱。"""

    return SlackConfirmationCodeReader(
        ImapVerificationSettings(address="synthetic@example.test", host="imap.feishu.cn")
    )


def message(
    *, sender="no-reply@slack.com", recipient="synthetic@example.test", age=0
) -> EmailMessage:
    """构造带明确收发件人和时间的合成确认码邮件。"""

    mail = EmailMessage()
    mail["From"], mail["To"] = sender, recipient
    mail["Date"] = format_datetime(datetime.now(UTC) - timedelta(seconds=age))
    mail["Subject"] = "Slack browser confirmation"
    mail.set_content("Your code is 123456")
    return mail


@pytest.mark.parametrize(
    "sender,recipient,age,expected",
    (
        ("no-reply@slack.com", "synthetic@example.test", 0, True),
        ("no-reply@mail.slack.com", "SYNTHETIC@example.test", 0, True),
        ("no-reply@slack.com.attacker.test", "synthetic@example.test", 0, False),
        ('"Slack slack.com" <attacker@example.test>', "synthetic@example.test", 0, False),
        ("no-reply@slack.com", "other@example.test", 0, False),
        ("no-reply@slack.com", "synthetic@example.test", 3600, False),
    ),
)
def test_only_expected_new_slack_headers_match(sender, recipient, age, expected) -> None:
    """验证相似域名、伪装显示名、其他收件人和旧邮件不能进入正文读取。"""

    checkpoint = SlackMailCheckpoint(b"7", 101, datetime.now(UTC))
    assert (
        reader()._matches_confirmation(
            message(sender=sender, recipient=recipient, age=age), checkpoint
        )
        is expected
    )


def test_missing_date_cannot_match_a_current_request() -> None:
    """验证没有可靠时间的邮件不能被当成本轮确认码。"""

    mail = message()
    del mail["Date"]
    assert not reader()._matches_confirmation(
        mail, SlackMailCheckpoint(b"7", 101, datetime.now(UTC))
    )


@pytest.mark.parametrize(
    "body,expected",
    (
        ("Confirmation 123456", "123456"),
        ("Confirmation 123-456", "123456"),
        ("Codes 123456 and 654321", None),
        ("Not codes: 12345 or 1234567", None),
        ('<style>.x {color:#616061}</style><p style="color:#654321">123456</p>', "123456"),
        ('<a href="https://example.test/?id=654321">123456</a>', "123456"),
    ),
)
def test_code_extraction_ignores_html_attributes_and_ambiguous_codes(body, expected) -> None:
    """验证格式转换、非6位、多个候选以及HTML样式和链接参数不会误取验证码。"""

    mail = message()
    mail.set_content(body)
    assert reader()._extract_code(mail) == expected


def test_unrelated_or_old_uids_never_fetch_body() -> None:
    """验证服务端范围返回旧UID或无关头部时，客户端仍不获取任何正文。"""

    code_reader = reader()
    client = Mock()
    code_reader._select = Mock(return_value=(b"7", 102))
    unrelated = message(sender="other@example.test").as_bytes()
    client.uid.side_effect = [("OK", [b"99 101"]), ("OK", [(b"", unrelated)])]

    @contextmanager
    def fake_client():
        """提供合成IMAP响应，不访问网络。"""

        yield client

    code_reader._client = fake_client
    assert code_reader._new_code(SlackMailCheckpoint(b"7", 101, datetime.now(UTC))) is None
    assert client.uid.call_count == 2
    assert "HEADER.FIELDS" in client.uid.call_args.args[2]
    assert all(
        call.args[1] != b"99" for call in client.uid.call_args_list if call.args[0] == "fetch"
    )


def test_new_matching_message_is_fetched_with_peek_only() -> None:
    """验证匹配的新邮件才读取正文，且不使用会设置已读标记的BODY命令。"""

    code_reader = reader()
    client = Mock()
    code_reader._select = Mock(return_value=(b"7", 102))
    raw = message().as_bytes()
    client.uid.side_effect = [("OK", [b"101"]), ("OK", [(b"", raw)]), ("OK", [(b"", raw)])]

    @contextmanager
    def fake_client():
        """提供匹配头部与正文的合成响应。"""

        yield client

    code_reader._client = fake_client
    assert code_reader._new_code(SlackMailCheckpoint(b"7", 101, datetime.now(UTC))) == "123456"
    assert client.uid.call_args.args == ("fetch", b"101", "(BODY.PEEK[])")


def test_changed_uid_validity_refuses_old_checkpoint() -> None:
    """验证邮箱重建后不复用无效游标，防止错误读取旧邮件。"""

    code_reader = reader()
    client = Mock()
    code_reader._select = Mock(return_value=(b"8", 102))

    @contextmanager
    def fake_client():
        """提供UID有效期变化的合成响应。"""

        yield client

    code_reader._client = fake_client
    with pytest.raises(RuntimeError, match="UID有效期变化"):
        code_reader._new_code(SlackMailCheckpoint(b"7", 101, datetime.now(UTC)))
    client.uid.assert_not_called()


@pytest.mark.parametrize(
    "address,host",
    (("other@example.test", "imap.feishu.cn"), ("synthetic@example.test", "imap.attacker.test")),
)
def test_private_config_rejects_another_mailbox_or_unapproved_server(
    tmp_path, address, host
) -> None:
    """验证仅接受当前Slack身份与已核验飞书地址，防止错账号或凭据发送到非预期主机。"""

    source = tmp_path / "app_management.local.yaml"
    source.write_text(
        yaml.safe_dump(
            {
                "services": {
                    "Slack": {
                        "username": "synthetic@example.test",
                        "password": "synthetic-secret",
                        "verification_email": {"enabled": True, "address": address, "host": host},
                    }
                }
            }
        )
    )
    with pytest.raises(ValueError):
        load_agent_accounts(source)


def test_reader_requests_readonly_mailbox() -> None:
    """验证收码时不打开可写邮箱，不删除或标记邮件。"""

    client = Mock()
    client.select.return_value = ("OK", [])
    client.response.side_effect = [("UIDVALIDITY", [b"7"]), ("UIDNEXT", [b"101"])]
    assert reader()._select(client) == (b"7", 101)
    client.select.assert_called_once_with("INBOX", readonly=True)


def test_imap_checks_server_certificate_and_hostname(monkeypatch) -> None:
    """验证发送邮箱专用密码前使用证书链与主机名校验，而不仅仅建立加密连接。"""

    client = Mock()
    factory = Mock(return_value=client)
    monkeypatch.setattr(slack_mail.imaplib, "IMAP4_SSL", factory)
    code_reader = reader()
    code_reader._password_from_keychain = Mock(return_value="synthetic-secret")
    with code_reader._client() as opened:
        assert opened is client
    context = factory.call_args.kwargs["ssl_context"]
    assert context.check_hostname
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert factory.call_args.kwargs["timeout"] == 15
    client.logout.assert_called_once()
