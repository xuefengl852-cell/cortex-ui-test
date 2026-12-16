from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree as ET

import pytest

from mobile_ui.config import PROJECT_ROOT
from mobile_ui.core.auth_faults import auth_form_stage
from mobile_ui.data.oauth_catalog import OAUTH_SERVICES, authorization_host, provider_host_allowed
from mobile_ui.pages.loona.authorization_browser_page import AuthorizationBrowserPage
from tests.hooks.allure_hooks import existing_driver


def capture_network_failure(item, phase: str) -> None:
    """只在忽略目录保存本轮测试界面的失败原图，不附到公开Allure或捕获其他App。"""
    configured = os.getenv("LOONA_NETWORK_RUN", "")
    if not configured:
        return
    run = Path(configured).resolve()
    if not run.is_relative_to((PROJECT_ROOT / "artifacts").resolve()):
        return
    driver = existing_driver(item)
    if driver is None:
        return
    folder = run / "private-failures"
    folder.mkdir(exist_ok=True, mode=0o700)
    key = hashlib.sha256(item.nodeid.encode()).hexdigest()[:12] + "-" + uuid4().hex[:10]
    try:
        active = driver.execute_script("mobile: activeAppInfo").get("bundleId")
        auth_diagnostics = os.getenv("LOONA_CAPTURE_PRIVATE_AUTH_DIAGNOSTICS") == "1"
        allowed = {"com.keyirobot.loona-dm", "com.apple.Preferences"}
        if auth_diagnostics:
            allowed |= {"com.apple.SafariViewService", "com.apple.AuthenticationServicesUI"}
        if active not in allowed:
            return
        if driver.query_app_state(active) != 4:
            return
        source = driver.page_source
        # SFSafari弹层的宿主仍可能报告Loona；地址栏存在时禁止采集第三方认证网页。
        root = ET.fromstring(source)
        addresses = [
            node
            for node in root.iter("XCUIElementTypeButton")
            if node.get("name") == "URL" and node.get("visible") == "true"
        ]
        is_auth = bool(addresses)
        if is_auth:
            if not auth_diagnostics or len(addresses) != 1:
                return
            domains = tuple({domain for item in OAUTH_SERVICES for domain in item.domains}) + (
                "api.loonadm.com",
            )
            if not provider_host_allowed(
                authorization_host(addresses[0].get("value", "")), domains
            ):
                return
            AuthorizationBrowserPage(driver).assert_foreground()
        elif active not in {"com.keyirobot.loona-dm", "com.apple.Preferences"}:
            return
        # 显式诊断授权时只留本机私有PNG，不保留可能含OAuth查询参数的认证XML。
        items = [("png", driver.get_screenshot_as_png())]
        if not is_auth:
            items.append(("xml", source.encode()))
        for suffix, data in items:
            descriptor = os.open(
                folder / f"{key}-private.{suffix}", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600
            )
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
        (folder / f"{key}-summary.json").write_text(
            json.dumps(
                {
                    "node": item.nodeid,
                    "phase": phase,
                    "foreground_bundle": active,
                    "auth_stage": auth_form_stage(source),
                    "private_capture": True,
                    "private_authorization_image": is_auth,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        print("PRIVATE_NETWORK_FAILURE_EVIDENCE_SAVED", flush=True)
    except Exception:
        print("PRIVATE_NETWORK_FAILURE_EVIDENCE_UNAVAILABLE", flush=True)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    """前置及用例异常时只读采集，不新建驱动或改变原始结果。"""
    outcome = yield
    report = outcome.get_result()
    private_auth_skip = (
        os.getenv("LOONA_CAPTURE_PRIVATE_AUTH_DIAGNOSTICS") == "1"
        and report.skipped
        and report.when == "call"
        and "toggle_workflow" in getattr(item, "fixturenames", ())
    )
    if (report.failed and report.when in {"call", "setup"}) or private_auth_skip:
        capture_network_failure(item, report.when)


def pytest_fixture_post_finalizer(fixturedef, request):
    """账号恢复失败后、驱动释放前采集现场，保留自动停批的原有行为。"""
    if (
        fixturedef.argname in {"email_verification_context", "toggle_workflow"}
        and request.session.shouldstop
    ):
        capture_network_failure(request.node, "account_cleanup")
