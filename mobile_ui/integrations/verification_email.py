from __future__ import annotations

import imaplib
import re
import ssl
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email import message_from_bytes
from email.header import decode_header
from email.message import Message
from email.utils import getaddresses, parsedate_to_datetime
from typing import Any

from mobile_ui.core.reporting import private_step
from mobile_ui.integrations.mail_content import MailVisibleText


@dataclass(frozen=True, repr=False)
class VerificationCheckpoint:
    """保存发码前的收件人及UID游标，不在对象表示中展示邮箱或请求元数据。"""

    address: str
    uid_validity: bytes
    next_uid: int
    requested_at: datetime


@dataclass(frozen=True)
class ImapVerificationSettings:
    """读取邮箱验证码所需的 IMAP 与匹配规则配置。"""

    address: str
    host: str
    port: int = 993
    mailbox: str = "INBOX"
    keychain_service: str = "loona-ui-test-feishu-imap"
    sender_contains: str = ""
    subject_contains: str = ""
    code_pattern: str = r"(?<!\d)(\d{6})(?!\d)"
    timeout_seconds: int = 120
    poll_interval_seconds: int = 5
    send_client_id: bool = False

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> ImapVerificationSettings:
        """从合并后的 YAML 数据创建并校验 IMAP 配置。"""

        address = str(data.get("address", "")).strip()
        host = str(data.get("host", "")).strip()
        if not address or not host:
            raise ValueError("邮箱验证码配置必须包含 address 和 host")
        return cls(
            address=address,
            host=host,
            port=int(data.get("port", 993)),
            mailbox=str(data.get("mailbox", "INBOX")),
            keychain_service=str(data.get("keychain_service", "loona-ui-test-feishu-imap")),
            sender_contains=str(data.get("sender_contains", "")),
            subject_contains=str(data.get("subject_contains", "")),
            code_pattern=str(data.get("code_pattern", r"(?<!\d)(\d{6})(?!\d)")),
            timeout_seconds=int(data.get("timeout_seconds", 120)),
            poll_interval_seconds=int(data.get("poll_interval_seconds", 5)),
            send_client_id=bool(data.get("send_client_id", False)),
        )


class ImapVerificationCodeReader:
    """通过 IMAP 轮询邮箱并提取 Loona 一次性验证码。"""

    def __init__(self, settings: ImapVerificationSettings) -> None:
        """保存 IMAP 配置并预编译验证码正则表达式。"""

        self.settings = settings
        self._code_pattern = re.compile(settings.code_pattern)

    def _password_from_keychain(self) -> str:
        """从 macOS 钥匙串读取邮箱专用密码，避免明文写入项目。"""

        try:
            result = subprocess.run(
                [
                    "security",
                    "find-generic-password",
                    "-w",
                    "-s",
                    self.settings.keychain_service,
                    "-a",
                    self.settings.address,
                ],
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as error:
            raise RuntimeError(
                "未在 macOS 钥匙串中找到邮箱专用密码，请先运行 scripts/store_imap_password.command"
            ) from error
        password = result.stdout.strip()
        if not password:
            raise RuntimeError("macOS 钥匙串中的邮箱专用密码为空")
        return password

    @contextmanager
    def _client(self) -> Iterator[imaplib.IMAP4_SSL]:
        """登录 IMAP 并确保成功登录的连接在使用后安全退出。"""

        client = imaplib.IMAP4_SSL(
            self.settings.host,
            self.settings.port,
            ssl_context=ssl.create_default_context(),
            timeout=15,
        )
        logged_in = False
        try:
            client.login(self.settings.address, self._password_from_keychain())
            logged_in = True
            if self.settings.send_client_id:
                self._identify_client(client)
            yield client
        except (imaplib.IMAP4.error, OSError):
            raise RuntimeError("验证码邮箱连接或认证失败，已停止且未使用旧邮件") from None
        finally:
            if logged_in:
                with suppress(imaplib.IMAP4.error, OSError):
                    client.logout()
            else:
                with suppress(imaplib.IMAP4.error, OSError):
                    client.shutdown()

    def _select_metadata(self, client: imaplib.IMAP4_SSL) -> tuple[bytes, int]:
        """只读打开邮箱并验证可靠UID元数据；不支持游标时拒绝退回历史邮件扫描。"""

        status, _ = client.select(self.settings.mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError("验证码邮箱无法以只读方式打开")
        _, validity = client.response("UIDVALIDITY")
        _, next_uid = client.response("UIDNEXT")
        if (
            not validity
            or not isinstance(validity[0], bytes)
            or not validity[0].isdigit()
            or int(validity[0]) <= 0
        ):
            raise RuntimeError("验证码邮箱缺少可靠UID有效期，拒绝读取旧邮件")
        if (
            next_uid
            and isinstance(next_uid[0], bytes)
            and next_uid[0].isdigit()
            and int(next_uid[0]) > 0
        ):
            return validity[0], int(next_uid[0])
        # 网易空邮箱可能返回非正数UIDNEXT；只读枚举当前UID建立上界，不读取旧邮件正文。
        status, found = client.uid("search", None, "ALL")
        if status != "OK" or not found or not isinstance(found[0], bytes):
            raise RuntimeError("验证码邮箱无法建立可靠UID边界")
        ids = found[0].split()
        if any(not uid.isdigit() or int(uid) <= 0 for uid in ids):
            raise RuntimeError("验证码邮箱UID清单无效")
        return validity[0], max((int(uid) for uid in ids), default=0) + 1

    @private_step("记录发码前的只读邮箱游标")
    def checkpoint(self) -> VerificationCheckpoint:
        """每次初次发码或重发之前单独记录游标，不能在验证码页事后补建。"""

        with self._client() as client:
            validity, next_uid = self._select_metadata(client)
        return VerificationCheckpoint(self.settings.address, validity, next_uid, datetime.now(UTC))

    def _matches_request(self, message: Message, checkpoint: VerificationCheckpoint) -> bool:
        """限定真机已核验的Loona发件域、精确收件人及本轮时间，拒绝显示名伪装。"""

        senders = getaddresses(message.get_all("From", []))
        if len(senders) != 1 or senders[0][1].rpartition("@")[2].casefold() != "email.loonadm.com":
            return False
        recipients = {
            address.casefold()
            for _, address in getaddresses(message.get_all("To", []) + message.get_all("Cc", []))
        }
        if self.settings.address.casefold() not in recipients:
            return False
        try:
            sent = parsedate_to_datetime(message.get("Date", ""))
        except (ValueError, TypeError, OverflowError):
            return False
        if sent is None or sent.tzinfo is None:
            return False
        return (
            # Date头只有秒精度；不能容许30秒旧码窗口与当前30秒重发间隔重叠。
            checkpoint.requested_at - timedelta(seconds=2)
            <= sent
            <= datetime.now(UTC) + timedelta(seconds=30)
        ) and self._matches_filters(message, None)

    @staticmethod
    def _raw_message(data: list) -> bytes | None:
        """提取IMAP响应的字节，不记录服务端原文、邮件正文或验证码。"""

        return next(
            (item[1] for item in data if isinstance(item, tuple) and isinstance(item[1], bytes)),
            None,
        )

    def _request_code(self, checkpoint: VerificationCheckpoint) -> str | None:
        """仅搜索请求游标之后的新邮件，先核验头部再读取匹配的正文且不标记已读。"""

        if checkpoint.address.casefold() != self.settings.address.casefold():
            raise ValueError("验证码游标不属于当前测试邮箱")
        with self._client() as client:
            validity, _ = self._select_metadata(client)
            if validity != checkpoint.uid_validity:
                raise RuntimeError("验证码邮箱UID有效期已变化，必须重新发起请求")
            status, found = client.uid("search", None, "UID", f"{checkpoint.next_uid}:*")
            if status != "OK" or not found or not isinstance(found[0], bytes):
                return None
            ids = [
                uid for uid in found[0].split() if uid.isdigit() and int(uid) >= checkpoint.next_uid
            ]
            for uid in reversed(ids[-20:]):
                status, parts = client.uid(
                    "fetch", uid, "(BODY.PEEK[HEADER.FIELDS (FROM TO CC SUBJECT DATE)])"
                )
                raw = self._raw_message(parts or []) if status == "OK" else None
                if raw is None or not self._matches_request(message_from_bytes(raw), checkpoint):
                    continue
                status, parts = client.uid("fetch", uid, "(BODY.PEEK[])")
                raw = self._raw_message(parts or []) if status == "OK" else None
                if raw:
                    message = message_from_bytes(raw)
                    if self._matches_request(message, checkpoint):
                        code = self._extract_unique_code(message)
                        if code:
                            return code
        return None

    def _extract_unique_code(self, message: Message) -> str | None:
        """仅接受唯一六位候选，排除HTML标签及样式数字，不从多个候选中猜选。"""

        parser = MailVisibleText()
        parser.feed(self._message_text(message))
        text = self._decode_header(message.get("Subject")) + "\n" + " ".join(parser.parts)
        codes = {
            m.group(1) if m.lastindex else m.group(0) for m in self._code_pattern.finditer(text)
        }
        return codes.pop() if len(codes) == 1 else None

    @private_step("只读获取本轮新到达的邮箱验证码")
    def wait_for_request_code(self, checkpoint: VerificationCheckpoint) -> str:
        """等待本轮新码，超时或邮箱错误即停止，不重发、不使用上一轮注册或改密码。"""

        deadline = time.monotonic() + self.settings.timeout_seconds
        while time.monotonic() < deadline:
            code = self._request_code(checkpoint)
            if code:
                return code
            time.sleep(self.settings.poll_interval_seconds)
        raise TimeoutError("等待本轮邮箱验证码超时，未使用旧邮件")

    @staticmethod
    def _identify_client(client: imaplib.IMAP4_SSL) -> None:
        """向要求 RFC 2971 ID 的邮箱服务声明测试客户端身份。"""

        imaplib.Commands.setdefault("ID", ("AUTH",))
        status, _ = client._simple_command(
            "ID",
            '("name" "LoonaUITest" "version" "1.0" "vendor" "Keyirobot")',
        )
        if status != "OK":
            raise RuntimeError("IMAP 服务拒绝客户端 ID 声明")

    @staticmethod
    def _decode_header(value: str | None) -> str:
        """将邮件主题或发件人中的 MIME 编码文本转换为普通字符串。"""

        if not value:
            return ""
        parts: list[str] = []
        for content, charset in decode_header(value):
            if isinstance(content, bytes):
                parts.append(content.decode(charset or "utf-8", errors="replace"))
            else:
                parts.append(content)
        return "".join(parts)

    @staticmethod
    def _message_text(message: Message) -> str:
        """提取邮件的纯文本和 HTML 正文，忽略附件内容。"""

        parts: list[str] = []
        messages = message.walk() if message.is_multipart() else [message]
        for part in messages:
            if part.get_content_disposition() == "attachment":
                continue
            if part.get_content_type() not in {"text/plain", "text/html"}:
                continue
            payload = part.get_payload(decode=True)
            if not isinstance(payload, bytes):
                continue
            parts.append(payload.decode(part.get_content_charset() or "utf-8", errors="replace"))
        return "\n".join(parts)

    def _matches_filters(self, message: Message, received_after: datetime | None) -> bool:
        """判断邮件时间、发件人和主题是否符合验证码邮件过滤条件。"""

        if received_after is not None:
            try:
                message_date = parsedate_to_datetime(message.get("Date", ""))
            except (TypeError, ValueError):
                message_date = None
            if message_date is not None:
                if message_date.tzinfo is None and received_after.tzinfo is not None:
                    message_date = message_date.replace(tzinfo=received_after.tzinfo)
                elif message_date.tzinfo is not None and received_after.tzinfo is None:
                    received_after = received_after.replace(tzinfo=message_date.tzinfo)
                if message_date < received_after:
                    return False

        sender = self._decode_header(message.get("From"))
        subject = self._decode_header(message.get("Subject"))
        if self.settings.sender_contains.casefold() not in sender.casefold():
            return False
        return self.settings.subject_contains.casefold() in subject.casefold()

    def _extract_code(self, message: Message) -> str | None:
        """从邮件主题和正文中提取第一个符合规则的验证码。"""

        searchable_text = "\n".join(
            (self._decode_header(message.get("Subject")), self._message_text(message))
        )
        match = self._code_pattern.search(searchable_text)
        if match is None:
            return None
        return match.group(1) if match.lastindex else match.group(0)

    def _latest_code(self, received_after: datetime | None) -> str | None:
        """连接邮箱并从最近的邮件开始查找符合条件的验证码。"""

        with self._client() as client:
            status, _ = client.select(self.settings.mailbox, readonly=True)
            if status != "OK":
                raise RuntimeError(f"无法打开邮箱目录：{self.settings.mailbox}")

            status, search_data = client.uid("search", None, "ALL")
            if status != "OK" or not search_data:
                return None
            message_ids = search_data[0].split()[-50:]
            for message_id in reversed(message_ids):
                status, message_data = client.uid("fetch", message_id, "(BODY.PEEK[])")
                if status != "OK" or not message_data:
                    continue
                raw_message = next(
                    (
                        item[1]
                        for item in message_data
                        if isinstance(item, tuple) and isinstance(item[1], bytes)
                    ),
                    None,
                )
                if raw_message is None:
                    continue
                message = message_from_bytes(raw_message)
                if not self._matches_filters(message, received_after):
                    continue
                code = self._extract_code(message)
                if code:
                    return code
        return None

    def validate_connection(self) -> bool:
        """验证钥匙串凭据能否登录 IMAP 并以只读方式打开目标邮箱目录。"""

        with self._client() as client:
            status, _ = client.select(self.settings.mailbox, readonly=True)
            return status == "OK"

    def wait_for_code(self, received_after: datetime | None = None) -> str:
        """持续轮询邮箱，直到找到验证码或达到配置的超时时间。"""

        deadline = time.monotonic() + self.settings.timeout_seconds
        while time.monotonic() < deadline:
            code = self._latest_code(received_after)
            if code:
                return code
            time.sleep(self.settings.poll_interval_seconds)
        raise TimeoutError(f"等待邮箱验证码超时：{self.settings.timeout_seconds} 秒")
