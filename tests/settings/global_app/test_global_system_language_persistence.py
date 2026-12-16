from __future__ import annotations

import allure
import pytest

from mobile_ui.config import TestSettings as Settings
from mobile_ui.pages.loona import SettingsMenuPage, SystemSettingsPage

pytestmark = [pytest.mark.ios, pytest.mark.settings, pytest.mark.global_app, pytest.mark.sensitive]


@allure.title("Loona 语言切换为英文，重启保持并恢复简体中文")
def test_global_system_language_persists_and_restores(
    global_settings_menu_page: SettingsMenuPage,
    system_settings_page: SystemSettingsPage,
    settings: Settings,
) -> None:
    """验证真实界面语言变化，重启复核后在同一台测试机恢复原语言。"""

    global_settings_menu_page.open_system_settings()
    page = system_settings_page
    page.wait_until(lambda _: page.displayed_language() == "zh")
    bundle_id = settings.ios.bundle_id
    try:
        page.switch_language("en")
        assert page.displayed_language() == "en"
        page.reopen_after_relaunch(bundle_id)
        assert page.displayed_language() == "en"
    finally:
        page.reopen_after_relaunch(bundle_id)
        page.switch_language("zh")
        page.reopen_after_relaunch(bundle_id)
        assert page.displayed_language() == "zh"
