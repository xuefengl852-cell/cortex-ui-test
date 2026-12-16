from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime
from unittest.mock import Mock

import pytest

from mobile_ui.integrations.verification_email import (
    ImapVerificationCodeReader,
    ImapVerificationSettings,
    VerificationCheckpoint,
)


def reader() -> ImapVerificationCodeReader:
    """创建完全使用合成身份的请求级收码器，单元测试不访问网络。"""

    return ImapVerificationCodeReader(
        ImapVerificationSettings("test@example.test", "imap.example.test")
    )


def mail(sender="no-reply@email.loonadm.com", recipient="test@example.test", age=0) -> EmailMessage:
    """生成带明确收件人、Loona发件域和时间的合成验证码邮件。"""

    message = EmailMessage()
    message["From"], message["To"] = sender, recipient
    message["Date"] = format_datetime(datetime.now(UTC) - timedelta(seconds=age))
    message["Subject"] = "Loona authentication"
    message.set_content("Code: 123456")
    return message


def checkpoint() -> VerificationCheckpoint:
    """生成请求发起前的邮箱游标，敏感元数据不进入对象表示。"""

    return VerificationCheckpoint("test@example.test", b"7", 101, datetime.now(UTC))


@pytest.mark.parametrize(
    "sender,recipient,age,expected",
    (
        ("no-reply@email.loonadm.com", "TEST@example.test", 0, True),
        ("no-reply@email.loonadm.com.attacker.test", "test@example.test", 0, False),
        ('"Loona email.loonadm.com" <attacker@example.test>', "test@example.test", 0, False),
        ("no-reply@email.loonadm.com", "other@example.test", 0, False),
        ("no-reply@email.loonadm.com", "test@example.test", 3600, False),
        ("no-reply@email.loonadm.com", "test@example.test", 25, False),
        ("no-reply@email.loonadm.com", "test@example.test", -3600, False),
    ),
)
def test_only_the_current_recipient_and_verified_sender_match(
    sender, recipient, age, expected
) -> None:
    """验证相似发件域、显示名伪装、错误收件人和旧／未来邮件都被拒绝。"""

    assert reader()._matches_request(mail(sender, recipient, age), checkpoint()) is expected


def test_missing_date_and_cross_mailbox_cursor_are_rejected() -> None:
    """验证不可靠日期与跨邮箱游标不能读取正文或建立网络连接。"""

    message = mail()
    del message["Date"]
    client = reader()
    assert not client._matches_request(message, checkpoint())
    client._client = Mock()
    wrong = VerificationCheckpoint("other@example.test", b"7", 101, datetime.now(UTC))
    with pytest.raises(ValueError):
        client._request_code(wrong)
    client._client.assert_not_called()
    assert "test@example.test" not in repr(checkpoint())


def test_old_uids_and_unrelated_headers_do_not_fetch_body() -> None:
    """验证服务端范围搜索返回旧UID仍会过滤，只匹配头部后才允许读取正文。"""

    code_reader = reader()
    connection = Mock()
    code_reader._select_metadata = Mock(return_value=(b"7", 102))
    connection.uid.side_effect = [
        ("OK", [b"99 101"]),
        ("OK", [(b"", mail(recipient="other@example.test").as_bytes())]),
    ]

    @contextmanager
    def fake_client():
        """提供虚拟只读连接，不访问测试邮箱。"""

        yield connection

    code_reader._client = fake_client
    assert code_reader._request_code(checkpoint()) is None
    assert connection.uid.call_count == 2
    assert "HEADER.FIELDS" in connection.uid.call_args.args[2]


def test_new_matching_mail_is_read_with_peek_only() -> None:
    """验证新邮件头部与正文均使用PEEK，保持邮件未读且不执行删除或写入。"""

    code_reader = reader()
    connection = Mock()
    code_reader._select_metadata = Mock(return_value=(b"7", 102))
    raw = mail().as_bytes()
    connection.uid.side_effect = [("OK", [b"101"]), ("OK", [(b"", raw)]), ("OK", [(b"", raw)])]

    @contextmanager
    def fake_client():
        """提供带新邮件的合成只读响应。"""

        yield connection

    code_reader._client = fake_client
    assert code_reader._request_code(checkpoint()) == "123456"
    assert all("PEEK" in c.args[2] for c in connection.uid.call_args_list if c.args[0] == "fetch")


def test_delayed_previous_code_is_not_used_after_thirty_second_resend() -> None:
    """验证旧请求迟到邮件即使UID更新，也不能落入30秒重发的匹配窗口或读取正文。"""

    code_reader = reader()
    connection = Mock()
    code_reader._select_metadata = Mock(return_value=(b"7", 102))
    raw = mail(age=25).as_bytes()
    connection.uid.side_effect = [("OK", [b"101"]), ("OK", [(b"", raw)])]

    @contextmanager
    def fake_client():
        """模拟上一请求邮件在重发后才入箱，不连接真实邮箱。"""

        yield connection

    code_reader._client = fake_client
    assert code_reader._request_code(checkpoint()) is None
    assert connection.uid.call_count == 2
    assert "HEADER.FIELDS" in connection.uid.call_args.args[2]


@pytest.mark.parametrize(
    "body,expected",
    (
        ("123456", "123456"),
        ("123456 654321", None),
        ("<style>.x{color:#654321}</style><p>123456</p>", "123456"),
        ('<a href="https://example.test/?id=654321">123456</a>', "123456"),
        ("12345 1234567", None),
    ),
)
def test_unique_code_excludes_html_styles_links_and_ambiguity(body, expected) -> None:
    """验证HTML属性、样式及多个候选不会被错误识别为当前一次性验证码。"""

    message = mail()
    message.set_content(body)
    assert reader()._extract_unique_code(message) == expected


@pytest.mark.parametrize("uids,expected", ((b"", 1), (b"5 9 21", 22)))
def test_netease_missing_uidnext_uses_only_readonly_uid_metadata(uids, expected) -> None:
    """验证网易未提供有效UIDNEXT时从当前UID上界建游标，不能读取任何历史邮件正文。"""

    connection = Mock()
    connection.select.return_value = ("OK", [])
    connection.response.side_effect = [("UIDVALIDITY", [b"7"]), ("UIDNEXT", [b"-1"])]
    connection.uid.return_value = ("OK", [uids])
    assert reader()._select_metadata(connection) == (b"7", expected)
    connection.select.assert_called_once_with("INBOX", readonly=True)
    connection.uid.assert_called_once_with("search", None, "ALL")


def test_uid_validity_change_stops_before_searching_messages() -> None:
    """验证UID有效期变化时不把旧游标用于新的邮件集合。"""

    code_reader = reader()
    connection = Mock()
    code_reader._select_metadata = Mock(return_value=(b"8", 200))

    @contextmanager
    def fake_client():
        """模拟邮箱重新建立后的元数据，不连接真实邮箱。"""

        yield connection

    code_reader._client = fake_client
    with pytest.raises(RuntimeError, match="有效期"):
        code_reader._request_code(checkpoint())
    connection.uid.assert_not_called()
