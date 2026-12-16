from __future__ import annotations

from collections.abc import Mapping
from uuid import uuid4

import allure
import pytest
from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.config import PROJECT_ROOT
from mobile_ui.core.auth_banner import RegistrationEmailUnavailable
from mobile_ui.core.auth_faults import FaultRestorationError
from mobile_ui.core.public_evidence import capture_public_element
from mobile_ui.core.reporting import sensitive_exception_text
from mobile_ui.core.ui_prerequisites import (
    IntegrationCatalogUnavailable,
    SettingsBaselineUnavailable,
)
from mobile_ui.pages.base_page import BasePage
from mobile_ui.workflows.app_toggle import ToggleRestorationError
from mobile_ui.workflows.email_registration import RegistrationRecoveryError
from mobile_ui.workflows.notification_preference import NotificationRestorationError
from mobile_ui.workflows.password_reset import PasswordResetRecoveryError


def pytest_addoption(parser):
    """允许显式采集公共文本区域，敏感用例始终禁止全屏截图及XML附件。"""
    parser.addoption("--safe-ui-screenshots", action="store_true", default=False)


def attach_public_failure(item):
    """只在明确前台与固定公共文字匹配时截图，未能采集也不改业务结果。"""
    driver = existing_driver(item)
    if driver is None or not item.config.getoption("--safe-ui-screenshots", default=False):
        return
    page = BasePage(driver)
    for title in (
        "请求超时，请重试！",
        "设备未连接，请先连接设备！",
        "验证码已失效，请重新发送",
        "密码错误，请重试",
        "第一步：填写个人信息",
        "邮箱登录",
        "账户验证",
        "账户注册",
        "重置密码",
        "密码设置",
        "应用管理",
    ):
        try:
            locator = (AppiumBy.ACCESSIBILITY_ID, title)
            if not page.is_displayed(locator, timeout=0.2):
                continue
            if capture_public_element(
                page,
                locator,
                title,
                PROJECT_ROOT / "artifacts/public-ui-evidence" / f"{uuid4()}.png",
            ):
                return
        except Exception:
            return


def existing_driver(item):
    """设置夹具失败时只读已创建的驱动缓存，不为补截图重新创建会话或访问新夹具。"""
    current = getattr(item, "funcargs", {}).get("driver")
    if current is not None:
        return current
    definitions = getattr(getattr(item, "_request", None), "_fixture_defs", {})
    definition = definitions.get("driver") if isinstance(definitions, Mapping) else None
    cached = getattr(definition, "cached_result", None)
    if isinstance(cached, tuple) and len(cached) == 3 and cached[2] is None:
        return cached[0]
    return None


def stop_on_auth_recovery_error(item: pytest.Item, error: BaseException) -> bool:
    """原密码恢复失败时在报告阶段停止整批，不能只让单个用例失败后继续发起新认证。"""

    if not isinstance(
        error,
        (
            PasswordResetRecoveryError,
            RegistrationRecoveryError,
            FaultRestorationError,
            NotificationRestorationError,
            ToggleRestorationError,
        ),
    ):
        return False
    item.session.shouldstop = "账号或故障环境恢复未通过，后续用例已停止；请先恢复基线"
    return True


@pytest.hookimpl(hookwrapper=True, trylast=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[object]):
    """在用例执行失败时自动将截图和页面 XML 添加到 Allure。"""

    outcome = yield
    report = outcome.get_result()
    if (report.failed or report.skipped) and item.get_closest_marker("ios"):
        allure.dynamic.label("loonaIssuePhase", report.when)
    if (
        report.when == "call"
        and report.failed
        and getattr(item, "originalname", "") == "test_global_registration_email_step"
    ):
        # 邮箱准入未通过时，不再让长度参数用例反复登录同一遗留注册账号。
        item.config._loona_registration_unavailable = True
    if call.excinfo is not None:
        stop_on_auth_recovery_error(item, call.excinfo.value)
        if isinstance(call.excinfo.value, RegistrationEmailUnavailable):
            item.config._loona_registration_unavailable = True
        if isinstance(call.excinfo.value, IntegrationCatalogUnavailable):
            item.config._loona_catalog_unavailable = True
        if isinstance(call.excinfo.value, SettingsBaselineUnavailable):
            attach_public_failure(item)
    if item.get_closest_marker("sensitive") and call.excinfo is not None:
        attach_public_failure(item)
        message, trace = sensitive_exception_text(call.excinfo.value)
        if report.skipped and isinstance(report.longrepr, tuple):
            # pytest/JUnit约定跳过结果必须保持(path, line, reason)，不能用堆栈字符串替换。
            path, line, _ = report.longrepr
            report.longrepr = (path, line, message)
        else:
            report.longrepr = trace
    if report.when != "call" or not report.failed:
        return

    if item.get_closest_marker("sensitive"):
        allure.attach(
            "此用例包含认证敏感信息，已禁用失败截图与页面XML，并省略失败堆栈实参。",
            name="sensitive-artifact-policy",
            attachment_type=allure.attachment_type.TEXT,
        )
        return

    mobile_driver = item.funcargs.get("driver")
    if mobile_driver is None:
        return

    try:
        capabilities = mobile_driver.capabilities
        target_bundle = capabilities.get("appium:bundleId") or capabilities.get("bundleId")
        active_bundle = mobile_driver.execute_script("mobile: activeAppInfo").get("bundleId")
        if not isinstance(target_bundle, str) or active_bundle != target_bundle:
            allure.attach(
                "失败时未能确认被测 App 正在前台；为保护第三方应用信息，未采集截图与页面 XML。",
                name="foreground-artifact-policy",
                attachment_type=allure.attachment_type.TEXT,
            )
            return
        allure.attach(
            mobile_driver.get_screenshot_as_png(),
            name="failure-screenshot",
            attachment_type=allure.attachment_type.PNG,
        )
        allure.attach(
            mobile_driver.page_source,
            name="page-source",
            attachment_type=allure.attachment_type.XML,
        )
    except Exception as error:  # noqa: BLE001
        allure.attach(str(error), name="attachment-error")
