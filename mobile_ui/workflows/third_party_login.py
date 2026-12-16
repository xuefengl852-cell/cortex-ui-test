from __future__ import annotations

from collections.abc import Callable

import allure

from mobile_ui.config import LOONA_BUNDLE_IDS
from mobile_ui.core.reporting import private_step
from mobile_ui.pages.loona.account_settings_page import AccountSettingsPage
from mobile_ui.pages.loona.home_page import LoonaHomePage
from mobile_ui.pages.loona.settings_menu_page import SettingsMenuPage


class ThirdPartyLoginWorkflow:
    """第三方登录后身份、会话持久化、退出及再次登录的真实 UI 断言。"""

    def __init__(
        self,
        home: LoonaHomePage,
        account: AccountSettingsPage,
        menu: SettingsMenuPage,
    ) -> None:
        """组合页面对象；不持有或记录 Apple 密码、验证码和 OAuth 令牌。"""

        self.home = home
        self.account = account
        self.menu = menu

    @private_step("核验当前 Loona 身份与预期测试账号一致")
    def assert_expected_identity(self, expected_user_id: str) -> None:
        """核验前台目标、登录状态、欢迎页消失以及详情中的预期用户ID。"""

        if self.home.active_bundle_id() != LOONA_BUNDLE_IDS["global"]:
            raise AssertionError("身份核验时 Loona 不在前台")
        if not self.account.is_logged_in() or self.home.is_welcome_screen_visible():
            raise AssertionError("第三方登录未形成有效的 Loona 登录态")
        self.account.open_settings()
        self.account.open_account_settings()
        if self.account.user_id() != expected_user_id:
            raise AssertionError("第三方回调后的 Loona 身份与预期测试账号不一致")
        self.menu.ensure_loaded()

    @private_step("重启 App 后核验第三方登录身份保持")
    def assert_relaunch_persists(self, expected_user_id: str) -> None:
        """终止并重新启动被测 App，核验真实用户ID而不只判断页面存在。"""

        self.home.terminate_app(LOONA_BUNDLE_IDS["global"])
        self.home.activate_app(LOONA_BUNDLE_IDS["global"])
        self.account.wait_until_logged_in()
        self.assert_expected_identity(expected_user_id)

    @allure.step("退出第三方登录并核验欢迎页")
    def logout_to_welcome(self) -> None:
        """仅退出 Loona，不撤销 Apple／Google 系统授权或删除测试账号。"""

        self.menu.ensure_loaded()
        self.account.logout_current_user()
        if self.account.is_logged_in():
            raise AssertionError("退出后仍能识别到 Loona 登录态")
        self.home.wait_until_welcome_loaded()

    @private_step("再次使用同一第三方身份登录并核验账号未重复创建")
    def assert_repeat_login(
        self,
        sign_in: Callable[[], None],
        expected_user_id: str,
    ) -> None:
        """退出后重新走提供商认证，并核对同一 Loona 用户ID。"""

        self.logout_to_welcome()
        sign_in()
        self.assert_expected_identity(expected_user_id)
