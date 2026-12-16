from email.message import EmailMessage
from unittest.mock import Mock

from mobile_ui.integrations import ImapVerificationCodeReader, ImapVerificationSettings


def test_extracts_six_digit_verification_code() -> None:
    """验证 IMAP 邮件解析器能够从邮件主题和正文中提取六位验证码。"""

    settings = ImapVerificationSettings(
        address="tester@example.com",
        host="imap.example.com",
    )
    reader = ImapVerificationCodeReader(settings)
    message = EmailMessage()
    message["Subject"] = "Loona verification code"
    message.set_content("Your verification code is 123456 and it expires soon.")

    assert reader._extract_code(message) == "123456"


def test_ignores_numbers_with_wrong_length() -> None:
    """验证邮件解析器不会把非六位数字误识别为验证码。"""

    settings = ImapVerificationSettings(
        address="tester@example.com",
        host="imap.example.com",
    )
    reader = ImapVerificationCodeReader(settings)
    message = EmailMessage()
    message.set_content("Order 12345 and tracking number 1234567 are not codes.")

    assert reader._extract_code(message) is None


def test_netease_client_id_is_sent_before_mailbox_selection() -> None:
    """验证网易邮箱所需的 IMAP ID 通过独立配置启用。"""

    settings = ImapVerificationSettings.from_mapping(
        {
            "address": "tester@163.com",
            "host": "imap.163.com",
            "send_client_id": True,
        }
    )
    assert settings.send_client_id

    client = Mock()
    client._simple_command.return_value = ("OK", [])
    ImapVerificationCodeReader._identify_client(client)
    client._simple_command.assert_called_once()
    assert client._simple_command.call_args.args[0] == "ID"
