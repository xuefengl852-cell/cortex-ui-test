from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class ScreenMirroringLocators:
    """电脑同屏三页引导和二维码扫描页定位器。"""

    BACK_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "返回")
    PAGE_INDICATOR: Locator = (AppiumBy.CLASS_NAME, "XCUIElementTypePageIndicator")
    FIRST_PAGE_TITLE: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "登录电脑端，开启实时信息互传",
    )
    SECOND_PAGE_TITLE: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "电脑端的文件，实时交给 Loona Deskmate 处理",
    )
    THIRD_PAGE_TITLE: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "回复可复制，文件自动同步",
    )
    FIRST_PAGE_IMAGE: Locator = (AppiumBy.ACCESSIBILITY_ID, "rb_pc_help1")
    SECOND_PAGE_IMAGE: Locator = (AppiumBy.ACCESSIBILITY_ID, "rb_pc_help2")
    THIRD_PAGE_IMAGE: Locator = (AppiumBy.ACCESSIBILITY_ID, "rb_pc_help3")
    DELIVERY_FOOTNOTE: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "*部分功能将在后续版本中交付",
    )
    SCAN_QR_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "扫描二维码")
    SCAN_DESCRIPTION: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "扫描电脑端二维码登录并连接",
    )
    VISIBLE_SCANNER_DESCRIPTION: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeStaticText' AND "
        "name == '扫描电脑端二维码登录并连接' AND visible == 1",
    )
