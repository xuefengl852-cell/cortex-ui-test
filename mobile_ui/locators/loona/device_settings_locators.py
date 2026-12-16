from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class DeviceSettingsLocators:
    """设备设置与新版自动唤醒说明的页面控件，不包含实体硬件读数或配对。"""

    BACK_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "返回")
    PAGE_TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "Loona Deskmate")
    AUTO_WAKE_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "自动唤醒设置")

    AUTO_WAKE_TITLE: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "让Loona Deskmate自动唤醒",
    )
    AUTO_WAKE_DESCRIPTION: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "在“快捷指令”设置「自动化」，下次使用时，将手机吸附到设备即可自动唤醒Loona Deskmate。",
    )
    AUTO_WAKE_VIDEO: Locator = (AppiumBy.ACCESSIBILITY_ID, "视频")
    AUTO_WAKE_START_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "开始设置")
