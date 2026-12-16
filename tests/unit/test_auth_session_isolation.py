from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from mobile_ui.core.driver_factory import create_ios_driver
from tests.fixtures.appium_fixtures import driver
from tests.fixtures.data_fixtures import global_auth_data


@pytest.mark.parametrize("force_launch", (False, True))
@pytest.mark.parametrize("preinstalled", (False, True))
def test_force_launch_does_not_reset_app_data(force_launch, preinstalled) -> None:
    """验证认证会话可显式重启进程，但不清除账号数据或改变其他用例默认启动方式。"""

    ios = SimpleNamespace(
        device_name="synthetic-phone",
        no_reset=True,
        new_command_timeout_seconds=180,
        allow_provisioning_device_registration=False,
        web_driver_agent_url="",
        udid=None,
        platform_version=None,
        app=None,
        bundle_id="synthetic.app",
        xcode_org_id=None,
        xcode_signing_id=None,
        updated_wda_bundle_id=None,
        use_preinstalled_wda=preinstalled,
    )
    settings = SimpleNamespace(ios=ios, appium=SimpleNamespace(server_url="http://localhost:4723"))
    with patch("mobile_ui.core.driver_factory.webdriver.Remote") as remote:
        create_ios_driver(settings, force_app_launch=force_launch)
        capabilities = remote.call_args.kwargs["options"].to_capabilities()
        assert capabilities["appium:noReset"] is True
        assert capabilities.get("appium:forceAppLaunch", False) is force_launch
        assert capabilities["appium:bundleId"] == "synthetic.app"
        assert capabilities["appium:newCommandTimeout"] == (360 if force_launch else 180)
        assert capabilities.get("appium:usePreinstalledWDA", False) is preinstalled
        assert "appium:prebuiltWDAPath" not in capabilities
        assert capabilities.get("appium:wdaStartupRetries") == (1 if preinstalled else None)
        if force_launch:
            assert capabilities["appium:waitForIdleTimeout"] == 0
        else:
            assert "appium:waitForIdleTimeout" not in capabilities


@pytest.mark.parametrize("foreground_matches", (True, False))
def test_external_wda_launches_and_verifies_the_configured_app(foreground_matches) -> None:
    """外部 WDA 先建立会话，再启动并核对指定包名，错误时关闭自己的会话。"""

    ios = SimpleNamespace(
        web_driver_agent_url="http://192.0.2.1:8100",
        device_name="synthetic-phone",
        no_reset=True,
        new_command_timeout_seconds=180,
        allow_provisioning_device_registration=False,
        udid="synthetic-device",
        platform_version="26.3",
        app="",
        bundle_id="synthetic.app",
        xcode_org_id=None,
        xcode_signing_id=None,
        updated_wda_bundle_id=None,
        use_preinstalled_wda=False,
    )
    settings = SimpleNamespace(ios=ios, appium=SimpleNamespace(server_url="http://localhost:4723"))
    with patch("mobile_ui.core.driver_factory.webdriver.Remote") as remote:
        client = remote.return_value
        client.capabilities = {}
        actual = ios.bundle_id if foreground_matches else "other.app"
        client.execute_script.side_effect = [None, {"bundleId": actual}]
        if foreground_matches:
            assert create_ios_driver(settings, force_app_launch=True) is client
            assert client.capabilities["bundleId"] == ios.bundle_id
            client.quit.assert_not_called()
        else:
            with pytest.raises(RuntimeError, match="前台"):
                create_ios_driver(settings, force_app_launch=True)
            client.quit.assert_called_once_with()
        caps = remote.call_args.kwargs["options"].to_capabilities()
        assert caps["appium:webDriverAgentUrl"] == ios.web_driver_agent_url
        assert "appium:bundleId" not in caps
        assert "appium:forceAppLaunch" not in caps
        client.terminate_app.assert_called_once_with(ios.bundle_id)


@pytest.mark.parametrize("auth_marker", (None, object()), ids=("other-ui", "email-auth"))
def test_only_auth_fixtures_request_a_fresh_app_process(auth_marker) -> None:
    """验证认证用例显式隔离App进程，其他业务测试不被无关改动影响。"""

    settings = SimpleNamespace(ios=SimpleNamespace(udid="synthetic-device"))
    request = SimpleNamespace(node=Mock())
    request.node.get_closest_marker.side_effect = (
        lambda name: auth_marker if name == "auth" else None
    )
    with (
        patch("tests.fixtures.appium_fixtures.physical_ios_lock_state", return_value="unlocked"),
        patch("tests.fixtures.appium_fixtures.create_ios_driver") as create,
    ):
        context = driver.__wrapped__(settings, None, request)
        assert next(context) is create.return_value
        create.assert_called_once_with(settings, force_app_launch=auth_marker is not None)
        context.close()
        create.return_value.quit.assert_called_once()


def test_resume_third_party_auth_preserves_the_confirmed_session() -> None:
    """承接已验证的系统会话时不在执行前终止应用。"""

    settings = SimpleNamespace(ios=SimpleNamespace(udid="synthetic-device"))
    request = SimpleNamespace(node=Mock(), config=Mock())
    request.config.getoption.return_value = "google"
    with (
        patch("tests.fixtures.appium_fixtures.physical_ios_lock_state", return_value="unlocked"),
        patch("tests.fixtures.appium_fixtures.create_ios_driver") as create,
    ):
        context = driver.__wrapped__(settings, None, request)
        assert next(context) is create.return_value
        create.assert_called_once_with(settings, force_app_launch=False)
        context.close()


@pytest.mark.parametrize("service", (None, "", "synthetic-login-keychain"))
def test_global_login_resolves_optional_keychain_password(service: str | None) -> None:
    """独立登录可用钥匙串，未配置引用时保留原有本地密码。"""

    email = "synthetic@example.test"
    inline_password = "synthetic-inline"
    keychain_password = "synthetic-keychain"
    login = {"email": email, "password": inline_password, "password_keychain_service": service}
    with (
        patch(
            "tests.fixtures.data_fixtures.load_loona_variant_data", return_value={"login": login}
        ),
        patch(
            "tests.fixtures.data_fixtures.read_keychain_secret", return_value=keychain_password
        ) as read,
    ):
        result = global_auth_data.__wrapped__()
    if service:
        read.assert_called_once_with(service, email)
    else:
        read.assert_not_called()
    assert result["login"]["password"] == (keychain_password if service else inline_password)
    assert login["password"] == inline_password
