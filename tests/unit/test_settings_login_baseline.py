from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.config import LOONA_BUNDLE_IDS
from mobile_ui.core.ui_prerequisites import SettingsBaselineUnavailable
from tests.fixtures.settings_fixtures import global_settings_menu_page


def test_failed_identity_verification_stops_shared_login_and_restores_idle():
    """登录页消失不能作为成功；身份流程失败时只提交一次，恢复驱动设置并阻断共享前置。"""
    driver, menu, home, workflow = Mock(), Mock(), Mock(), Mock()
    driver.get_settings.return_value = {"waitForIdleTimeout": 10}
    home.is_welcome_screen_visible.return_value = True
    workflow.sign_in.side_effect = TimeoutException("synthetic")
    settings = SimpleNamespace(ios=SimpleNamespace(bundle_id=LOONA_BUNDLE_IDS["global"]))
    request = SimpleNamespace(config=SimpleNamespace())
    data = {"login": {"email": "synthetic@example.test", "password": "synthetic"}}
    with (
        patch("tests.fixtures.settings_fixtures.SettingsMenuPage", return_value=menu),
        patch("tests.fixtures.settings_fixtures.LoonaHomePage", return_value=home),
        patch("tests.fixtures.settings_fixtures.EmailSessionWorkflow", return_value=workflow),
    ):
        context = global_settings_menu_page.__wrapped__(driver, settings, data, request)
        with pytest.raises(SettingsBaselineUnavailable, match="身份核验"):
            next(context)
    assert request.config._loona_settings_baseline_unavailable is True
    workflow.sign_in.assert_called_once()
    menu.ensure_loaded.assert_not_called()
    driver.update_settings.assert_called_with({"waitForIdleTimeout": 10})
