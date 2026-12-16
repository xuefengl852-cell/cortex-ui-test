from __future__ import annotations

from pathlib import Path

import allure
import pytest

from mobile_ui.config.binding_api import (
    AUTOMATED_BINDING_SERVICES,
    DEFAULT_BINDING_API_CONFIG,
    load_bff_api_settings,
    load_binding_api_settings,
)
from mobile_ui.config.settings import PROJECT_ROOT
from mobile_ui.integrations.binding_http import BindingProtocolError
from mobile_ui.integrations.binding_test_api import BindingTestApi
from mobile_ui.integrations.deskmate_binding_api import DeskMateBindingApi
from mobile_ui.pages.loona.account_settings_page import AccountSettingsPage
from mobile_ui.workflows.test_binding_lease import TestBindingLease, recover_bindings
from mobile_ui.workflows.unattended_binding import UnattendedBindingCase


def pytest_addoption(parser):
    """将测试后端回归与真实第三方授权用例分别显式选择。"""
    parser.addoption("--binding-api", action="store_true", default=False)
    parser.addoption("--binding-api-config", default=str(DEFAULT_BINDING_API_CONFIG))
    parser.addoption("--binding-service", action="append", choices=AUTOMATED_BINDING_SERVICES)


def pytest_configure(config):
    """显式执行时立即校验必需配置，避免无配置全跳过却返回绿色验收。"""
    if config.getoption("--binding-api"):
        try:
            path = Path(config.getoption("--binding-api-config"))
            settings = load_binding_api_settings(path)
            services = tuple(config.getoption("--binding-service") or AUTOMATED_BINDING_SERVICES)
            settings.require_services(services)
            bff = load_bff_api_settings(path)
            if bff.user_id != settings.user_id:
                raise ValueError("BFF 和测试准备接口必须配置同一专用用户")
            if config.getoption("numprocesses", default=None) not in (None, 0):
                raise ValueError("单用户绑定与真机用例需要串行执行")
        except (ValueError, OSError) as error:
            raise pytest.UsageError(str(error)) from None


def pytest_collection_modifyitems(config, items):
    """默认不接触测试管理接口，未选服务在任何真机会话创建前跳过。"""
    selected = config.getoption("--binding-service") or AUTOMATED_BINDING_SERVICES
    for item in items:
        if not item.get_closest_marker("binding_api"):
            continue
        service = getattr(item, "callspec", None)
        name = service.params.get("binding_service") if service else None
        if not config.getoption("--binding-api") or (name and name not in selected):
            item.add_marker(pytest.mark.skip(reason="本轮未启用该服务的测试接口回归"))


@pytest.fixture(scope="session")
def binding_api_client(request):
    """先完成测试环境准入和遗留租期恢复，再允许准备任何新绑定。"""
    settings = load_binding_api_settings(Path(request.config.getoption("--binding-api-config")))
    services = tuple(request.config.getoption("--binding-service") or AUTOMATED_BINDING_SERVICES)
    client = BindingTestApi(settings)
    client.admit(services, faults=settings.provider_mode == "mock")
    recover_bindings(client, PROJECT_ROOT / "artifacts/binding-api-recovery")
    return client


@pytest.fixture(scope="session")
def binding_bff_client(request, binding_api_client, global_auth_data):
    """用现有专用邮箱取得正常 BFF 会话，不接收或伪造 Google 登录身份。"""
    settings = load_bff_api_settings(Path(request.config.getoption("--binding-api-config")))
    client = DeskMateBindingApi(settings)
    if not settings.token:
        login = global_auth_data.get("login", {})
        client.login(str(login.get("email") or ""), str(login.get("password") or ""))
    client.verify_user()
    return client


@pytest.fixture()
def binding_api_lease(request, binding_api_client, binding_service):
    """在 API 专项每条用例前登记租期，清理失败时停止整批并保留恢复记录。"""
    lease = TestBindingLease(
        binding_api_client, binding_service, PROJECT_ROOT / "artifacts/binding-api-recovery"
    )
    allure.dynamic.tag("provider-mode:" + binding_api_client.settings.provider_mode)
    try:
        lease.start()
        yield lease
    finally:
        try:
            lease.cleanup()
        except Exception:
            request.session.shouldstop = "测试绑定清理未确认，已保留恢复义务并停止后续写入"
            raise


@pytest.fixture()
def unattended_binding_case(
    request,
    binding_api_client,
    binding_bff_client,
    binding_service,
    global_settings_menu_page,
    app_management_page,
    settings,
    agent_service_accounts,
):
    """真机核验同一用户后才准备数据，清理后再次核对全部卡片恢复。"""
    account = agent_service_accounts.get(binding_service)
    if account is None:
        pytest.fail("缺少该服务已配置的专用测试身份", pytrace=False)
    menu, app = global_settings_menu_page, app_management_page
    details = AccountSettingsPage(app.driver)
    details.open_account_settings()
    if details.user_id() != binding_api_client.settings.user_id:
        raise BindingProtocolError("ui_user_and_test_backend_user_mismatch")
    menu.ensure_loaded().open_app_management()
    app.wait_until_loaded()
    before = app.connection_snapshot()
    if before[binding_service] != "连接":
        pytest.skip("目标服务存在运行前绑定，不覆盖或断开原有授权")
    if binding_bff_client.integration(binding_service).accounts:
        raise BindingProtocolError("preexisting_backend_binding_not_owned_by_run")
    lease = TestBindingLease(
        binding_api_client, binding_service, PROJECT_ROOT / "artifacts/binding-api-recovery"
    )
    case = UnattendedBindingCase(lease, binding_bff_client, account, app, menu, settings, before)
    allure.dynamic.tag("provider-mode:" + binding_api_client.settings.provider_mode)
    try:
        lease.start()
        yield case
    finally:
        try:
            lease.cleanup()
            case.reopen()
            with allure.step("确认 UI 全部服务恢复到运行前状态"):
                assert app.connection_snapshot() == before
            app.go_back()
            menu.wait_until_loaded()
        except Exception:
            request.session.shouldstop = "绑定或页面恢复未确认，已停止后续真机写入"
            raise
