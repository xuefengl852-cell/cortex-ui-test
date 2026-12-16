from __future__ import annotations

from contextlib import suppress

from appium import webdriver
from appium.options.ios import XCUITestOptions
from appium.webdriver.client_config import AppiumClientConfig

from mobile_ui.config import TestSettings


def create_ios_driver(
    settings: TestSettings, *, force_app_launch: bool = False
) -> webdriver.Remote:
    """根据测试配置组装 XCUITest 能力并创建 iOS Appium 驱动。"""

    ios = settings.ios
    external_wda = ios.web_driver_agent_url
    if external_wda and (
        not ios.udid or not ios.bundle_id or not ios.no_reset or ios.app or ios.use_preinstalled_wda
    ):
        raise ValueError("外部 WDA 需要指定已安装应用、真机和 noReset，且不能启用预装 WDA 启动")
    capabilities: dict[str, object] = {
        "platformName": "iOS",
        "appium:automationName": "XCUITest",
        "appium:deviceName": ios.device_name,
        "appium:noReset": ios.no_reset,
        "appium:newCommandTimeout": ios.new_command_timeout_seconds,
        "appium:allowProvisioningDeviceRegistration": (ios.allow_provisioning_device_registration),
    }
    if force_app_launch:
        if not external_wda:
            capabilities["appium:forceAppLaunch"] = True
        # 认证提示可能在系统空闲等待期间消失；页面仍由显式条件等待就绪。
        capabilities["appium:waitForIdleTimeout"] = 0
        # 163实测投递接近200秒，认证会话须容纳240秒收码等待；不改变页面等待断言。
        capabilities["appium:newCommandTimeout"] = max(ios.new_command_timeout_seconds, 360)
    if ios.use_preinstalled_wda:
        # 复用已签名部署的 WDA；不为每条用例重新传输或改装 App。
        capabilities["appium:usePreinstalledWDA"] = True
        capabilities["appium:wdaStartupRetries"] = 1

    optional_capabilities = {
        "appium:udid": ios.udid,
        "appium:platformVersion": ios.platform_version,
        "appium:app": ios.app,
        # 无线设备可能无法通过安装代理查询应用；外部 WDA 会在会话建立后启动指定包名。
        "appium:bundleId": None if external_wda else ios.bundle_id,
        "appium:webDriverAgentUrl": external_wda,
        "appium:xcodeOrgId": ios.xcode_org_id,
        "appium:xcodeSigningId": ios.xcode_signing_id,
        "appium:updatedWDABundleId": ios.updated_wda_bundle_id,
    }
    capabilities.update({key: value for key, value in optional_capabilities.items() if value})

    if external_wda:
        capabilities["appium:wdaConnectionTimeout"] = 45000
    options = XCUITestOptions().load_capabilities(capabilities)
    if not external_wda:
        return webdriver.Remote(settings.appium.server_url, options=options)

    config = AppiumClientConfig(remote_server_addr=settings.appium.server_url, timeout=75)
    driver = webdriver.Remote(settings.appium.server_url, options=options, client_config=config)
    try:
        if force_app_launch:
            driver.terminate_app(ios.bundle_id)
        driver.execute_script(
            "mobile: launchApp", {"bundleId": ios.bundle_id, "asAppUnderTest": True}
        )
        if driver.execute_script("mobile: activeAppInfo").get("bundleId") != ios.bundle_id:
            raise RuntimeError("外部 WDA 未将配置的被测应用切换到前台")
        driver.capabilities["bundleId"] = ios.bundle_id
    except Exception:
        with suppress(Exception):
            driver.quit()
        raise
    return driver
