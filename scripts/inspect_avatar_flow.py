from __future__ import annotations

import argparse
import json
from datetime import datetime

from mobile_ui.components import SystemAlert
from mobile_ui.config import PROJECT_ROOT, load_settings
from mobile_ui.core.appium_server import AppiumServerManager
from mobile_ui.core.driver_factory import create_ios_driver
from mobile_ui.pages.loona import (
    AccountSettingsPage,
    AvatarEditorPage,
    PersonalProfilePage,
)


def parse_args() -> argparse.Namespace:
    """解析需要检查的头像流程节点。"""

    parser = argparse.ArgumentParser(description="检查 Loona 头像编辑流程")
    parser.add_argument(
        "--action",
        choices=("menu", "camera", "capture", "library"),
        default="menu",
        help="需要停留并抓取的头像流程节点",
    )
    return parser.parse_args()


def main() -> None:
    """从登录态打开头像界面，并保存页面 XML、截图和设备元数据。"""

    args = parse_args()
    settings = load_settings()
    manager = AppiumServerManager(settings.appium)
    output_dir = PROJECT_ROOT / "artifacts" / "inspection"
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")

    manager.start()
    driver = create_ios_driver(settings)
    try:
        page = AccountSettingsPage(driver)
        avatar_page = AvatarEditorPage(driver)
        profile_page = PersonalProfilePage(driver)
        system_alert = SystemAlert(driver)
        system_alert.allow_if_present()
        if avatar_page.is_photo_confirmation_loaded():
            avatar_page.retake_photo()
        if avatar_page.is_camera_loaded():
            avatar_page.close_camera()
        if avatar_page.is_menu_loaded():
            avatar_page.dismiss_menu()
        if profile_page.is_loaded():
            profile_page.go_back()
        if not page.is_account_settings_loaded():
            page.wait_until_logged_in()
            page.open_settings()
            page.open_account_settings()
        page.open_avatar_menu()
        avatar_page.wait_until_menu_loaded()
        if args.action in {"camera", "capture"}:
            avatar_page.choose_camera()
            avatar_page.wait_until_camera_loaded()
            if args.action == "capture":
                avatar_page.take_photo()
        elif args.action == "library":
            avatar_page.choose_photo_library()
            system_alert.allow_if_present()

        prefix = f"{timestamp}-{settings.ios.bundle_id}-avatar-{args.action}"
        xml_path = output_dir / f"{prefix}.xml"
        screenshot_path = output_dir / f"{prefix}.png"
        metadata_path = output_dir / f"{prefix}.json"

        xml_path.write_text(driver.page_source, encoding="utf-8")
        screenshot_path.write_bytes(driver.get_screenshot_as_png())
        metadata_path.write_text(
            json.dumps(
                {
                    "bundle_id": settings.ios.bundle_id,
                    "context": driver.current_context,
                    "active_app": page.active_bundle_id(),
                    "device_name": settings.ios.device_name,
                    "platform_version": settings.ios.platform_version,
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
