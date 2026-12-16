from __future__ import annotations

import re
import traceback
from collections.abc import Callable
from functools import wraps
from typing import ParamSpec, TypeVar

import allure

P = ParamSpec("P")
R = TypeVar("R")


def sensitive_exception_text(error: BaseException) -> tuple[str, str]:
    """生成不含实参或局部变量的异常文本，并遮盖堆栈中可识别的密码、邮箱和验证码。"""

    private_names = {
        "email",
        "password",
        "confirmation",
        "original",
        "temporary",
        "verification_code",
        "code",
        "wrong",
        "wrong_code",
        "wrong_fresh_code",
        "reset_code",
        "next_reset_code",
        "token",
        "access_token",
        "refresh_token",
        "client_secret",
    }
    secrets: set[str] = set()
    cursor = error.__traceback__
    while cursor is not None:
        for name, value in tuple(cursor.tb_frame.f_locals.items()):
            if (
                isinstance(value, str)
                and len(value) >= 3
                and (name in private_names or name.endswith("_password") or name.endswith("_code"))
            ):
                secrets.add(value)
            if isinstance(value, dict):
                mappings = [value]
                for _ in range(4):
                    next_mappings = []
                    for mapping in mappings:
                        for key, item in tuple(mapping.items()):
                            if (
                                isinstance(item, str)
                                and len(item) >= 3
                                and key
                                in {
                                    "email",
                                    "password",
                                    "verification_code",
                                    "client_secret",
                                    "access_token",
                                }
                            ):
                                secrets.add(item)
                            elif isinstance(item, dict):
                                next_mappings.append(item)
                    mappings = next_mappings
        cursor = cursor.tb_next

    def redact(value: str) -> str:
        """只处理待输出文本，不修改测试逻辑、断言状态或保存在内存中的测试凭据。"""

        for secret in sorted(secrets, key=len, reverse=True):
            value = value.replace(secret, "[private]")
        value = re.sub(r"[^\s<>\"'@]+@[^\s<>\"'@]+", "[email]", value)
        return re.sub(r"(?<!\d)\d{6,}(?!\d)", "[private-number]", value)

    message = redact(str(error))
    trace = redact("".join(traceback.format_exception(type(error), error, error.__traceback__)))
    error.args = tuple(redact(arg) if isinstance(arg, str) else arg for arg in error.args)
    if isinstance(getattr(error, "msg", None), str):
        error.msg = redact(error.msg)
    return message, trace


def private_step(title: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """创建不自动记录函数参数的 Allure 步骤，保护密码、邮箱和验证码。"""

    def decorate(action: Callable[P, R]) -> Callable[P, R]:
        """为敏感输入操作包装一个仅包含固定标题的报告步骤。"""

        @wraps(action)
        def run(*args: P.args, **kwargs: P.kwargs) -> R:
            """执行敏感操作，参数仅传给函数而不传给报告。"""

            with allure.step(title):
                try:
                    return action(*args, **kwargs)
                except Exception as error:
                    sensitive_exception_text(error)
                    raise

        return run

    return decorate
