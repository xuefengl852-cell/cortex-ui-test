from __future__ import annotations

from typing import Any

import allure
import pytest

from mobile_ui.pages.loona import LoonaHomePage


@allure.epic("Mobile UI Automation")
@allure.feature("Loona iOS app")
@allure.story("App launch")
@allure.title("Loona opens on the connected iPhone")
@pytest.mark.ios
@pytest.mark.smoke
def test_loona_app_opens(
    loona_home_page: LoonaHomePage,
    loona_test_data: dict[str, Any],
) -> None:
    """验证当前配置的 Loona 国内版或国外版能够在真机正常启动。"""

    smoke_data = loona_test_data["smoke"]
    loona_home_page.wait_until_loaded()
    assert loona_home_page.is_loaded(), smoke_data["failure_message"]
    allure.attach(
        loona_home_page.capture_screen(),
        name=smoke_data["screenshot_name"],
        attachment_type=allure.attachment_type.PNG,
    )
