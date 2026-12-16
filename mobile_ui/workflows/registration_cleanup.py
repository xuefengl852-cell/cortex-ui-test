from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass(repr=False)
class RegistrationCleanupGuard:
    """记录测试创建的 Loona 账号，并保证用例结束时执行删除动作。"""

    email: str
    delete_account_after_test: bool = True
    fail_test_if_cleanup_fails: bool = True
    _account_created: bool = field(default=False, init=False)
    _delete_action: Callable[[], None] | None = field(default=None, init=False)

    def mark_account_created(self, delete_action: Callable[[], None]) -> None:
        """在注册成功后登记账号删除动作，供 Fixture teardown 强制执行。"""

        self._account_created = True
        self._delete_action = delete_action

    def cleanup(self) -> None:
        """删除本次创建的 Loona 账号；缺少删除动作时明确报错。"""

        if not self._account_created or not self.delete_account_after_test:
            return
        if self._delete_action is None:
            raise RuntimeError("测试账号已创建，但没有配置注销动作")
        self._delete_action()
        self._account_created = False

    def needs_cleanup(self) -> bool:
        """判断当前是否存在需要在用例结束时删除的测试账号。"""

        return self._account_created and self.delete_account_after_test

    def mark_creation_rejected(self) -> None:
        """仅在调用方核验明确拒绝提示且仍在密码表单后解除本次提交的清理义务。"""

        self._account_created = False
        self._delete_action = None
