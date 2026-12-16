from __future__ import annotations

import imaplib
import re
import ssl
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email import message_from_bytes
from email.message import Message
from email.utils import getaddresses, parsedate_to_datetime

from mobile_ui.core.reporting import private_step
from mobile_ui.integrations.mail_content import MailVisibleText
from mobile_ui.integrations.verification_email import ImapVerificationCodeReader


@dataclass(frozen=True, repr=False)
class SlackMailCheckpoint:
    """保存提交登录前的邮箱游标，禁止把昨日或上一轮邮件作为本次确认码。"""

    uid_validity: bytes
    next_uid: int
    requested_at: datetime


class SlackConfirmationCodeReader(ImapVerificationCodeReader):
    """只读获取新到达且精确收件人匹配的Slack邮件，不扫描其他邮件正文。"""

    @contextmanager
    def _client(self) -> Iterator[imaplib.IMAP4_SSL]:
        """以TLS连接并限制网络等待，错误不包含邮箱、专用密码或服务器返回内容。"""

        client = None
        logged_in = False
        try:
            client = imaplib.IMAP4_SSL(
                self.settings.host,
                self.settings.port,
                ssl_context=ssl.create_default_context(),
                timeout=15,
            )
            client.login(self.settings.address, self._password_from_keychain())
            logged_in = True
            yield client
        except (imaplib.IMAP4.error, OSError):
            raise RuntimeError("Slack收码邮箱连接或认证未通过，请核对本机配置和专用密码") from None
        finally:
            if client is not None:
                with suppress(imaplib.IMAP4.error, OSError):
                    if logged_in:
                        client.logout()
                    else:
                        client.shutdown()

    def _select(self, client: imaplib.IMAP4_SSL) -> tuple[bytes, int]:
        """只读打开收件箱并核验UID有效期和下一封邮件游标，缺失时拒绝退化为旧邮件搜索。"""

        status, _ = client.select(self.settings.mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError("Slack收码邮箱无法以只读方式打开收件箱")
        _, validity = client.response("UIDVALIDITY")
        _, next_uid = client.response("UIDNEXT")
        if (
            not validity
            or not isinstance(validity[0], bytes)
            or not validity[0].isdigit()
            or not next_uid
            or not isinstance(next_uid[0], bytes)
            or not next_uid[0].isdigit()
            or int(validity[0]) <= 0
            or int(next_uid[0]) <= 0
        ):
            raise RuntimeError("Slack收码邮箱缺少可靠UID游标，停止读取旧邮件")
        return validity[0], int(next_uid[0])

    @private_step("记录Slack请求前的只读邮箱游标")
    def checkpoint(self) -> SlackMailCheckpoint:
        """在提交Slack密码前记录游标；已有确认码页面不允许补建游标冒充新请求。"""

        with self._client() as client:
            validity, next_uid = self._select(client)
        return SlackMailCheckpoint(validity, next_uid, datetime.now(UTC))

    def _matches_confirmation(self, message: Message, checkpoint: SlackMailCheckpoint) -> bool:
        """精确核验Slack发件域、测试收件人和本轮时间，不使用显示名称或相似域名。"""

        senders = getaddresses(message.get_all("From", []))
        if len(senders) != 1:
            return False
        domain = senders[0][1].rpartition("@")[2].casefold()
        if domain != "slack.com" and not domain.endswith(".slack.com"):
            return False
        recipients = {
            address.casefold()
            for _, address in getaddresses(message.get_all("To", []) + message.get_all("Cc", []))
        }
        if self.settings.address.casefold() not in recipients:
            return False
        try:
            sent_at = parsedate_to_datetime(message.get("Date", ""))
        except (ValueError, TypeError, OverflowError):
            return False
        if sent_at is None or sent_at.tzinfo is None:
            return False
        return (
            checkpoint.requested_at - timedelta(seconds=30)
            <= sent_at
            <= datetime.now(UTC) + timedelta(seconds=30)
        )

    def _extract_code(self, message: Message) -> str | None:
        """只接受唯一的6位或3-3格式确认码，多个候选时不猜测，不读取附件。"""

        parser = MailVisibleText()
        parser.feed(self._message_text(message))
        text = self._decode_header(message.get("Subject")) + "\n" + " ".join(parser.parts)
        candidates = {
            first + second for first, second in re.findall(r"(?<!\d)(\d{3})-?(\d{3})(?!\d)", text)
        }
        return candidates.pop() if len(candidates) == 1 else None

    @staticmethod
    def _raw_message(data: list) -> bytes | None:
        """提取IMAP响应中的邮件字节，不向日志输出服务端数据。"""

        return next(
            (item[1] for item in data if isinstance(item, tuple) and isinstance(item[1], bytes)),
            None,
        )

    def _new_code(self, checkpoint: SlackMailCheckpoint) -> str | None:
        """先按UID和Slack发件人搜索，再核验邮件头，仅匹配后获取该封正文。"""

        with self._client() as client:
            validity, _ = self._select(client)
            if validity != checkpoint.uid_validity:
                raise RuntimeError("Slack收码邮箱UID有效期变化，请重新发起登录")
            status, found = client.uid(
                "search", None, "UID", f"{checkpoint.next_uid}:*", "FROM", '"slack.com"'
            )
            if status != "OK" or not found or not isinstance(found[0], bytes):
                return None
            ids = [
                uid for uid in found[0].split() if uid.isdigit() and int(uid) >= checkpoint.next_uid
            ]
            for uid in reversed(ids[-20:]):
                status, data = client.uid(
                    "fetch", uid, "(BODY.PEEK[HEADER.FIELDS (FROM TO CC SUBJECT DATE)])"
                )
                raw = self._raw_message(data or []) if status == "OK" else None
                if raw is None or not self._matches_confirmation(
                    message_from_bytes(raw), checkpoint
                ):
                    continue
                status, data = client.uid("fetch", uid, "(BODY.PEEK[])")
                raw = self._raw_message(data or []) if status == "OK" else None
                if raw is not None:
                    message = message_from_bytes(raw)
                    if self._matches_confirmation(message, checkpoint):
                        code = self._extract_code(message)
                        if code:
                            return code
        return None

    @private_step("只读等待本轮新到达的Slack邮箱确认码")
    def wait_for_code(self, checkpoint: SlackMailCheckpoint) -> str:
        """只等本轮游标之后的新确认码，超时不重发、不重试密码、不使用历史邮件。"""

        deadline = time.monotonic() + self.settings.timeout_seconds
        while time.monotonic() < deadline:
            code = self._new_code(checkpoint)
            if code:
                return code
            time.sleep(self.settings.poll_interval_seconds)
        raise TimeoutError("等待本轮Slack邮箱确认码超时，未使用旧邮件")
