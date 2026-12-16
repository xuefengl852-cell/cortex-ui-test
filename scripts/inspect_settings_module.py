from __future__ import annotations

import argparse
import json
from datetime import datetime

from mobile_ui.config import PROJECT_ROOT, load_settings
from mobile_ui.core.appium_server import AppiumServerManager
from mobile_ui.core.driver_factory import create_ios_driver
from mobile_ui.pages.loona import SettingsMenuPage

MODULE_OPENERS = {
    "screen-mirroring": "open_screen_mirroring",
    "app-management": "open_app_management",
    "personal-profile": "open_personal_profile",
    "device-settings": "open_device_settings",
    "system-settings": "open_system_settings",
}


def parse_args() -> argparse.Namespace:
    """解析需要检查的设置模块。"""

    parser = argparse.ArgumentParser(description="检查 Loona 登录后设置模块")
    parser.add_argument("module", choices=tuple(MODULE_OPENERS))
    return parser.parse_args()


def main() -> None:
    """进入指定设置模块并保存页面 XML、截图和设备元数据。"""

    args = parse_args()
    settings = load_settings()
    manager = AppiumServerManager(settings.appium)
    output_dir = PROJECT_ROOT / "artifacts" / "inspection"
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")

    manager.start()
    driver = create_ios_driver(settings)
    try:
        menu_page = SettingsMenuPage(driver)
        menu_page.ensure_loaded()
        getattr(menu_page, MODULE_OPENERS[args.module])()

        prefix = f"{timestamp}-{settings.ios.bundle_id}-{args.module}"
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
                    "active_app": menu_page.active_bundle_id(),
                    "module": args.module,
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
