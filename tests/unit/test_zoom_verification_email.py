from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime

import pytest

from mobile_ui.integrations.verification_email import (
    ImapVerificationSettings,
    VerificationCheckpoint,
)
from mobile_ui.integrations.zoom_verification_email import ZoomVerificationCodeReader


@pytest.mark.parametrize(
    ("sender", "recipient", "subject", "offset", "accepted"),
    (
        ("no-reply@zoom.us", "test@example.test", "Zoom verification code", 0, True),
        ("no-reply@zoom.us.evil.test", "test@example.test", "Zoom verification code", 0, False),
        ("no-reply@zoom.us", "other@example.test", "Zoom verification code", 0, False),
        ("no-reply@zoom.us", "test@example.test", "Password reset verification code", 0, False),
        ("no-reply@zoom.us", "test@example.test", "Zoom verification code", -30, False),
    ),
)
def test_zoom_mail_matches_only_this_sign_in(sender, recipient, subject, offset, accepted):
    """拒绝非官方发件人、其他收件人、密码重置和本轮之前的邮件。"""

    now = datetime.now(UTC)
    settings = ImapVerificationSettings("test@example.test", "imap.example.test")
    reader = ZoomVerificationCodeReader(settings)
    checkpoint = VerificationCheckpoint("test@example.test", b"1", 42, now)
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message["Date"] = format_datetime(now + timedelta(seconds=offset))
    message.set_content("Your verification code is 123456.")

    assert reader._matches_request(message, checkpoint) is accepted
    if accepted:
        assert reader._extract_unique_code(message) == "123456"
