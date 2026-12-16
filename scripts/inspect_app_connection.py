from __future__ import annotations

import argparse
import json
from datetime import datetime

from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.components import SystemAlert
from mobile_ui.config import PROJECT_ROOT, load_settings
from mobile_ui.core.appium_server import AppiumServerManager
from mobile_ui.core.driver_factory import create_ios_driver
from mobile_ui.data.agent_accounts import load_agent_accounts
from mobile_ui.locators.loona.app_management_locators import AppManagementLocators
from mobile_ui.pages.loona import AppManagementPage, SettingsMenuPage


def main() -> None:
    """打开指定服务的连接入口，并保存脱离凭据输入前的页面快照。"""

    parser = argparse.ArgumentParser(description="检查应用管理连接入口")
    parser.add_argument("service", choices=AppManagementLocators.SERVICE_NAMES)
    parser.add_argument("--resume", action="store_true", help="继续当前已有的授权弹窗")
    parser.add_argument(
        "--other-account", action="store_true", help="在 Google 账号列表选择其他账号"
    )
    parser.add_argument(
        "--submit-email", action="store_true", help="使用本地账号表提交 Google 邮箱"
    )
    parser.add_argument(
        "--fill-saved-username", action="store_true", help="处理 iOS 密码自动填充弹层"
    )
    parser.add_argument("--next", action="store_true", help="点击 Google 下一步")
    args = parser.parse_args()
    service_name = args.service

    settings = load_settings()
    manager = AppiumServerManager(settings.appium)
    output_dir = PROJECT_ROOT / "artifacts" / "inspection"
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")

    manager.start()
    driver = create_ios_driver(settings)
    try:
        app_page = AppManagementPage(driver)
        if not args.resume:
            menu_page = SettingsMenuPage(driver).ensure_loaded()
            menu_page.open_app_management()
            app_page.wait_until_loaded().open_connection(service_name)
        SystemAlert(driver).tap_first_available(("继续", "Continue"))
        app_page.wait_until(
            lambda _: (
                app_page.active_bundle_id() != settings.ios.bundle_id
                or not app_page.is_displayed(AppManagementLocators.PAGE_TITLE, timeout=0.5)
            ),
            timeout=20,
        )
        if args.other_account:
            other_account = (AppiumBy.ACCESSIBILITY_ID, "使用其他账号")
            app_page.scroll_until_visible(other_account, max_swipes=4)
            app_page.tap(other_account)
        if args.submit_email:
            account = load_agent_accounts()[service_name]
            app_page.enter_text((AppiumBy.ACCESSIBILITY_ID, "邮箱或电话号码"), account.username)
            app_page.tap((AppiumBy.ACCESSIBILITY_ID, "下一步"))
        if args.fill_saved_username:
            app_page.tap((AppiumBy.ACCESSIBILITY_ID, "FillPasswordButton"))
        if args.next:
            app_page.tap((AppiumBy.ACCESSIBILITY_ID, "下一步"))

        prefix = f"{timestamp}-{settings.ios.bundle_id}-connect-{service_name.replace(' ', '-')}"
        xml_path = output_dir / f"{prefix}.xml"
        screenshot_path = output_dir / f"{prefix}.png"
        metadata_path = output_dir / f"{prefix}.json"

        xml_path.write_text(driver.page_source, encoding="utf-8")
        screenshot_path.write_bytes(driver.get_screenshot_as_png())
        metadata_path.write_text(
            json.dumps(
                {
                    "bundle_id": settings.ios.bundle_id,
                    "active_app": app_page.active_bundle_id(),
                    "contexts": app_page.available_contexts(),
                    "service": service_name,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"Page source: {xml_path}")
        print(f"Screenshot:  {screenshot_path}")
        print(f"Metadata:    {metadata_path}")
    finally:
        driver.quit()
        manager.stop()


if __name__ == "__main__":
    main()
