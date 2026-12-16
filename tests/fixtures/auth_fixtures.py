from __future__ import annotations

from collections.abc import Generator
from typing import Any

import allure
import pytest
from appium.webdriver.webdriver import WebDriver

from mobile_ui.pages.loona import LoonaHomePage
from mobile_ui.workflows import RegistrationCleanupGuard


def pytest_addoption(parser: pytest.Parser) -> None:
    """锁定专项必须显式开启，只对本轮创建并在结束后注销的独占邮箱执行。"""

    parser.addoption(
        "--auth-lockout",
        action="store_true",
        default=False,
        help="允许创建专用临时账号并验证五次错密锁定及自然解锁，至少等待10分钟",
    )
    parser.addoption(
        "--auth-boundaries",
        action="store_true",
        default=False,
        help="允许自然等待验证码300秒／错密锁定600秒，误差超预算记未验收",
    )


@pytest.fixture()
def registration_cleanup_guard(
    request: pytest.FixtureRequest,
    driver: WebDriver,
    global_auth_data: dict[str, Any],
    global_auth_home_page: LoonaHomePage,
) -> Generator[RegistrationCleanupGuard, None, None]:
    """先完成注册账号删除，再由认证基线夹具恢复欢迎页。"""

    registration_data = global_auth_data.get("registration", {})
    cleanup_data = registration_data.get("cleanup", {})
    guard = RegistrationCleanupGuard(
        email=str(registration_data.get("email", "")).strip(),
        delete_account_after_test=bool(cleanup_data.get("delete_account_after_test", True)),
        fail_test_if_cleanup_fails=bool(cleanup_data.get("fail_test_if_cleanup_fails", True)),
    )
    try:
        yield guard
    finally:
        try:
            guard.cleanup()
        except Exception:  # noqa: BLE001
            allure.attach(
                "测试注册账号清理失败；为保护凭据未附加截图或原始XML。后续用例已停止。",
                name="注册账号清理状态",
                attachment_type=allure.attachment_type.TEXT,
            )
            if guard.fail_test_if_cleanup_fails:
                request.session.shouldstop = "注册账号清理失败，必须恢复专用账号基线后再执行"
                pytest.fail("注册账号清理失败，已停止后续用例；不输出凭据或页面原文", pytrace=False)
