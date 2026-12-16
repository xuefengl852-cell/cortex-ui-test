from datetime import UTC, datetime, timedelta
from email.message import Message
from email.utils import getaddresses, parsedate_to_datetime

from mobile_ui.integrations.verification_email import (
    ImapVerificationCodeReader,
    VerificationCheckpoint,
)


class ZoomVerificationCodeReader(ImapVerificationCodeReader):
    """从专用测试邮箱的本轮新邮件读取 Zoom 登录验证码。"""

    def _matches_request(self, message: Message, checkpoint: VerificationCheckpoint) -> bool:
        """按官方发件人、精确收件人、登录验证码主题和本轮时间筛选。"""

        senders = [address.casefold() for _, address in getaddresses(message.get_all("From", []))]
        recipients = [address.casefold() for _, address in getaddresses(message.get_all("To", []))]
        subject = self._decode_header(message.get("Subject")).casefold()
        if (
            senders != ["no-reply@zoom.us"]
            or recipients != [self.settings.address.casefold()]
            or not any(marker in subject for marker in ("verification code", "passcode", "验证码"))
            or any(marker in subject for marker in ("reset", "重置", "activate", "激活"))
        ):
            return False
        try:
            sent = parsedate_to_datetime(message.get("Date", ""))
        except (ValueError, TypeError, OverflowError):
            return False
        return bool(
            sent is not None
            and sent.tzinfo is not None
            and checkpoint.requested_at - timedelta(seconds=2)
            <= sent
            <= datetime.now(UTC) + timedelta(seconds=30)
        )
