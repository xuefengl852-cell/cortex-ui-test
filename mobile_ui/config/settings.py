from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]

LOONA_BUNDLE_IDS = {
    "global": "com.keyirobot.loona-dm",
    "cn": "com.keyirobot.loona-dm-cn",
}


def _as_bool(value: str | bool) -> bool:
    """将环境变量或配置文件中的常见布尔值转换为 bool。"""

    if isinstance(value, bool):
        return value
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env(name: str, fallback: Any) -> Any:
    """优先读取环境变量，未配置时返回 YAML 中的默认值。"""

    value = os.getenv(name)
    return fallback if value in (None, "") else value


def _ios_bundle_id(fallback: str) -> str:
    """根据显式 Bundle ID 或 Loona 国内外版本配置解析被测应用。"""

    explicit_bundle_id = os.getenv("IOS_BUNDLE_ID", "").strip()
    if explicit_bundle_id:
        return explicit_bundle_id

    loona_variant = os.getenv("LOONA_VARIANT", "").strip().lower()
    if not loona_variant:
        return fallback
    try:
        return LOONA_BUNDLE_IDS[loona_variant]
    except KeyError as error:
        supported = ", ".join(sorted(LOONA_BUNDLE_IDS))
        raise ValueError(
            f"Unsupported LOONA_VARIANT={loona_variant!r}; expected one of: {supported}"
        ) from error


@dataclass(frozen=True)
class AppiumSettings:
    server_url: str
    startup_timeout_seconds: int


@dataclass(frozen=True)
class IOSSettings:
    device_name: str
    udid: str
    platform_version: str
    app: str
    bundle_id: str
    no_reset: bool
    new_command_timeout_seconds: int
    xcode_org_id: str
    xcode_signing_id: str
    updated_wda_bundle_id: str
    allow_provisioning_device_registration: bool
    use_preinstalled_wda: bool = False
    web_driver_agent_url: str = ""


@dataclass(frozen=True)
class TestSettings:
    appium: AppiumSettings
    ios: IOSSettings


def load_settings(config_path: Path | None = None) -> TestSettings:
    """合并 .env、环境变量与 YAML 文件，生成强类型测试配置。"""

    load_dotenv(PROJECT_ROOT / ".env")
    path = config_path or PROJECT_ROOT / "config" / "ios.yaml"
    with path.open(encoding="utf-8") as config_file:
        raw = yaml.safe_load(config_file)

    appium = raw["appium"]
    ios = raw["ios"]
    return TestSettings(
        appium=AppiumSettings(
            server_url=str(_env("APPIUM_SERVER_URL", appium["server_url"])),
            startup_timeout_seconds=int(appium["startup_timeout_seconds"]),
        ),
        ios=IOSSettings(
            device_name=str(_env("IOS_DEVICE_NAME", ios["device_name"])),
            udid=str(_env("IOS_UDID", ios["udid"])),
            platform_version=str(_env("IOS_PLATFORM_VERSION", ios["platform_version"])),
            app=str(_env("IOS_APP", ios["app"])),
            bundle_id=_ios_bundle_id(str(ios["bundle_id"])),
            no_reset=_as_bool(_env("IOS_NO_RESET", ios["no_reset"])),
            new_command_timeout_seconds=int(ios["new_command_timeout_seconds"]),
            xcode_org_id=str(_env("IOS_XCODE_ORG_ID", ios["xcode_org_id"])),
            xcode_signing_id=str(_env("IOS_XCODE_SIGNING_ID", ios["xcode_signing_id"])),
            updated_wda_bundle_id=str(
                _env("IOS_UPDATED_WDA_BUNDLE_ID", ios["updated_wda_bundle_id"])
            ),
            allow_provisioning_device_registration=_as_bool(
                _env(
                    "IOS_ALLOW_PROVISIONING_DEVICE_REGISTRATION",
                    ios["allow_provisioning_device_registration"],
                )
            ),
            use_preinstalled_wda=_as_bool(
                _env("IOS_USE_PREINSTALLED_WDA", ios.get("use_preinstalled_wda", False))
            ),
            web_driver_agent_url=str(
                _env("IOS_WEB_DRIVER_AGENT_URL", ios.get("web_driver_agent_url", ""))
            ).strip(),
        ),
    )
