"""外部服务集成，例如通过邮箱读取一次性验证码。"""

from mobile_ui.integrations.verification_email import (
    ImapVerificationCodeReader,
    ImapVerificationSettings,
)

__all__ = ["ImapVerificationCodeReader", "ImapVerificationSettings"]
