import allure
import pytest

from mobile_ui.workflows.email_session import EmailSessionWorkflow
from mobile_ui.workflows.notification_preference import NotificationPreferenceWorkflow

pytestmark = [
    pytest.mark.ios,
    pytest.mark.global_app,
    pytest.mark.profile,
    pytest.mark.auth,
    pytest.mark.requires_auth_data,
    pytest.mark.sensitive,
]


@allure.title("国际版系统通知已授权，关闭指引、重进及重启保持")
def test_global_notification_round_trip(notification_test_credentials, driver, settings) -> None:
    """验证 0.9.3 的系统通知关闭指引、授权状态及最终退出。"""

    email, password = notification_test_credentials
    session = EmailSessionWorkflow(driver, settings.ios.bundle_id)
    NotificationPreferenceWorkflow(session).run(email, password)


@allure.title("在 iOS 撤销及重新授予 Loona 通知权限，验证应用同步并恢复")
def test_global_ios_notification_permission_round_trip(
    notification_test_credentials, driver, settings
) -> None:
    """切换系统权限并重启核对 Loona 状态，结束后恢复原授权和欢迎页。"""

    if not settings.ios.udid:
        pytest.skip("通知权限闭环需要配置专用 iPhone")
    email, password = notification_test_credentials
    session = EmailSessionWorkflow(driver, settings.ios.bundle_id)
    NotificationPreferenceWorkflow(session).run_system_permission_round_trip(
        email, password, settings.ios.udid
    )
