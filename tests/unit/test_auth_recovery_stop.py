from types import SimpleNamespace

import pytest

from mobile_ui.workflows.email_registration import RegistrationRecoveryError
from mobile_ui.workflows.password_reset import PasswordResetRecoveryError
from tests.hooks.allure_hooks import stop_on_auth_recovery_error


@pytest.mark.parametrize("recovery_failed", (True, False))
@pytest.mark.parametrize("recovery_error", (PasswordResetRecoveryError, RegistrationRecoveryError))
def test_only_unfinished_password_recovery_stops_the_next_case(
    recovery_failed, recovery_error
) -> None:
    """验证账号恢复异常触发整批停测，普通业务断言失败不伪装成账号恢复故障。"""

    item = SimpleNamespace(session=SimpleNamespace(shouldstop=False))
    error = recovery_error("synthetic recovery") if recovery_failed else AssertionError()
    assert stop_on_auth_recovery_error(item, error) is recovery_failed
    assert bool(item.session.shouldstop) is recovery_failed
