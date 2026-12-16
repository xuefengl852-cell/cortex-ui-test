import allure
import pytest

from mobile_ui.config.binding_api import AUTOMATED_BINDING_SERVICES
from mobile_ui.workflows.unattended_binding import UnattendedBindingCase

pytestmark = [
    pytest.mark.ios,
    pytest.mark.settings,
    pytest.mark.global_app,
    pytest.mark.sensitive,
    pytest.mark.binding_api,
]


@pytest.mark.parametrize("binding_service", AUTOMATED_BINDING_SERVICES)
@allure.epic("Loona 国际版：测试接口准备的 UI 回归")
@allure.feature("应用绑定业务状态；不覆盖 Google 真实登录网页")
def test_prepared_binding_ui_round_trip(
    binding_service, unattended_binding_case: UnattendedBindingCase
):
    """接口准备后验证 UI 身份、取消、启停、重进、重启、解绑重连及全部状态恢复。"""
    case = unattended_binding_case
    allure.dynamic.title(f"{binding_service} 接口准备后的完整 UI 闭环")
    with allure.step("使用后端受控凭据引用准备绑定，正常 BFF 目录核验身份"):
        case.prepare()
        case.reopen()
        case.assert_bound()
    with allure.step("账户面板取消后绑定保持"):
        connected = case.app.connection_snapshot()
        case.app.open_account_panel(binding_service)
        case.app.close_account_panel(binding_service)
        assert case.app.connection_snapshot() == connected
    with allure.step("通过真实 UI 关闭和开启应用，BFF 独立核对状态"):
        case.app.set_service_enabled(binding_service, False)
        case.assert_bound(enabled=False)
        case.app.set_service_enabled(binding_service, True)
        case.assert_bound()
    with allure.step("实际返回重进和终止重启后保持连接与身份"):
        case.reopen()
        case.assert_bound()
        case.app.driver.terminate_app(case.settings.ios.bundle_id)
        case.app.driver.activate_app(case.settings.ios.bundle_id)
        case.reopen()
        case.assert_bound()
    with allure.step("只断开本轮绑定，并独立核对后端已解绑"):
        case.app.open_account_panel(binding_service)
        case.app.disconnect_owned_account(
            binding_service,
            case.account.username,
            expected_account_label=case.account.expected_account_label,
        )
        case.app.close_account_panel(binding_service)
        case.assert_backend_disconnected()
        assert case.app.connection_snapshot() == case.before
    with allure.step("再次使用测试接口准备同一身份并验证 UI 连接"):
        case.prepare()
        case.reopen()
        case.assert_bound()
