from __future__ import annotations

from typing import Any

import allure
import pytest
from appium.webdriver.webdriver import WebDriver

from mobile_ui.config import TestSettings as AutomationSettings
from mobile_ui.integrations import ImapVerificationCodeReader
from mobile_ui.pages.loona import LoonaHomePage
from mobile_ui.workflows.password_reset import PasswordResetWorkflow


@pytest.mark.ios
@pytest.mark.auth
@pytest.mark.global_app
@pytest.mark.requires_auth_data
@pytest.mark.sensitive
@allure.epic("Loona iOS 国际版")
@allure.feature("重置密码")
@allure.title("修改专用账号为{password_length}位密码后可登录，结束时恢复原密码")
def test_global_password_reset_changes_password_and_restores_original(
    password_length: int,
    driver: WebDriver,
    settings: AutomationSettings,
    global_auth_home_page: LoonaHomePage,
    global_auth_data: dict[str, Any],
    global_password_reset_code_reader: ImapVerificationCodeReader,
) -> None:
    """执行真实改密与登录闭环，失败时也恢复原密码并保留可重试凭据。"""

    data = global_auth_data.get("password_reset", {})
    email = str(data.get("email", "")).strip()
    service = str(data.get("original_password_keychain_service", "")).strip()
    if not email or not service:
        pytest.skip("请填写 password_reset.email 和 original_password_keychain_service")
    assert global_auth_home_page.is_welcome_screen_visible()
    workflow = PasswordResetWorkflow(
        driver, settings.ios.bundle_id, global_password_reset_code_reader
    )
    workflow.run_round_trip(email, service, password_length)
    assert global_auth_home_page.is_welcome_screen_visible()
