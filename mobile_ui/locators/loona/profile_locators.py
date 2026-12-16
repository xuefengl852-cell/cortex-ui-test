from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class PersonalProfileLocators:
    """国际版登录后个人档案页及头像详情页定位器。"""

    BACK_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "返回")
    PAGE_TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "个人档案")
    PROFILE_READY_TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "你的专属档案已生成")
    OCCUPATION_LABEL: Locator = (AppiumBy.ACCESSIBILITY_ID, "职业")
    PREFERENCES_LABEL: Locator = (AppiumBy.ACCESSIBILITY_ID, "偏好与习惯")
    UPDATE_PROFILE_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "更新个人信息")
    CANCEL_EDIT_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "取消")
    CONFIRM_PROFILE_UPDATE: Locator = (AppiumBy.ACCESSIBILITY_ID, "仍要更新")
    PROFILE_SUMMARY_TEXT: Locator = (
        AppiumBy.XPATH,
        "//XCUIElementTypeStaticText[@name='你的专属档案已生成']/.."
        "//XCUIElementTypeStaticText[@visible='true']",
    )
    AVATAR_IMAGE: Locator = (
        AppiumBy.XPATH,
        "//XCUIElementTypeImage[not(@name)]",
    )
    CREATE_PROFILE_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "建立个人档案")
    PERSONAL_INFO_TITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "第一步：填写个人信息")
    PERSONAL_INFO_SUBTITLE: Locator = (AppiumBy.ACCESSIBILITY_ID, "让 Loona 了解你")
    CALL_NAME_INPUT: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeTextField' AND name == '称呼'",
    )
    OCCUPATION_INPUT: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeTextField' AND name == '职业（选填）'",
    )
    PREFERENCES_INPUT: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeTextView' AND name == '偏好与习惯（选填）'",
    )
    PREFERENCES_VALUE_ELEMENT = ".//XCUIElementTypeTextView[@name='偏好与习惯（选填）']"
    SAVE_AND_CONTINUE_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "保存并继续")
    COMPLETE_LATER_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name IN {'稍后设置','稍后在设置-个人档案中补充'}",
    )
    FORM_PLACEHOLDERS = (
        "你希望 Loona 怎么称呼你？",
        "让 Loona 更了解你的工作",
        "偏好与习惯（选填）",
    )
