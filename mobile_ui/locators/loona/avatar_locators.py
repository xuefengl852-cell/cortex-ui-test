from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class AvatarEditorLocators:
    """账号头像编辑菜单、相机页和系统相册选择页定位器。"""

    TAKE_PHOTO_OPTION: Locator = (AppiumBy.ACCESSIBILITY_ID, "拍照")
    CHOOSE_FROM_LIBRARY_OPTION: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "从手机相册选择",
    )
    CAMERA_FLASH_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "FlashButton")
    CAMERA_CLOSE_BUTTON: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "DismissImagePickerButton",
    )
    CAMERA_MODE_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "Camera Mode")
    CAMERA_FLIP_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "FlipButton")
    PHOTO_CAPTURE_CONTROL: Locator = (AppiumBy.ACCESSIBILITY_ID, "PhotoCapture")
    PHOTO_PICKER_CANCEL_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND (name == 'Cancel' OR label == '取消')",
    )
    PHOTO_PICKER_PHOTOS_TAB: Locator = (AppiumBy.ACCESSIBILITY_ID, "照片")
    PHOTO_PICKER_COLLECTIONS_TAB: Locator = (AppiumBy.ACCESSIBILITY_ID, "精选集")
    PHOTO_PICKER_SORT_FILTER_BUTTON: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "Sort and Filter",
    )
    PHOTO_PICKER_SEARCH_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "搜索")
    PHOTO_PICKER_GRID_IMAGES: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeImage' AND name == 'PXGGridLayout-Info'",
    )
    PHOTO_PREVIEW_TITLE: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeNavigationBar' AND name == '选取照片'",
    )
    PHOTO_PREVIEW_CHOOSE: Locator = (AppiumBy.ACCESSIBILITY_ID, "选取")
