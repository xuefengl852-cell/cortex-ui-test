from __future__ import annotations

import json
from datetime import datetime

from mobile_ui.config import PROJECT_ROOT, load_settings
from mobile_ui.core.appium_server import AppiumServerManager
from mobile_ui.core.driver_factory import create_ios_driver


def main() -> None:
    """启动测试会话并保存当前页面的 XML、截图和设备元数据。"""

    settings = load_settings()
    manager = AppiumServerManager(settings.appium)
    output_dir = PROJECT_ROOT / "artifacts" / "inspection"
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")

    manager.start()
    driver = create_ios_driver(settings)
    try:
        prefix = f"{timestamp}-{settings.ios.bundle_id}"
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
