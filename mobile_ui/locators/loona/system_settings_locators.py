from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class SystemSettingsLocators:
    """系统设置页的版本、语言、协议和帮助入口定位器。"""

    BACK_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "返回")
    APP_ICON: Locator = (AppiumBy.ACCESSIBILITY_ID, "rb_icon_72")
    APP_NAME: Locator = (AppiumBy.ACCESSIBILITY_ID, "Loona Deskmate")
    VERSION_UPDATE_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name BEGINSWITH '版本更新、'",
    )
    LANGUAGE_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "语言设置")
    FAQ_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "常见问题")
    USER_AGREEMENT_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "用户协议")
    PRIVACY_POLICY_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "隐私政策")
    FEEDBACK_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "问题反馈")
    LANGUAGE_PICKER_TITLE: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "切换 Loona Deskmate 语言",
    )
    LANGUAGE_PICKER_ENGLISH: Locator = (AppiumBy.ACCESSIBILITY_ID, "English")
    LOCALIZED_SYSTEM_TITLES: dict[str, Locator] = {
        language: (AppiumBy.ACCESSIBILITY_ID, title)
        for language, title in (("zh", "系统设置"), ("en", "System Settings"))
    }
    LOCALIZED_LANGUAGE_BUTTONS: dict[str, Locator] = {
        "zh": LANGUAGE_BUTTON,
        "en": (AppiumBy.ACCESSIBILITY_ID, "Language Settings"),
    }
    LOCALIZED_PICKER_TITLES: dict[str, Locator] = {
        "zh": LANGUAGE_PICKER_TITLE,
        "en": (AppiumBy.ACCESSIBILITY_ID, "Switch Loona Deskmate Language"),
    }
    LANGUAGE_OPTIONS: dict[str, Locator] = {
        language: (
            AppiumBy.IOS_PREDICATE,
            f"type == 'XCUIElementTypeButton' AND name == '{label}'",
        )
        for language, label in (("zh", "简体中文"), ("en", "English"))
    }
    SETTINGS_HOME_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name IN {'设置','Settings','home.settings'}",
    )
    FAQ_CATEGORY_ACCOUNT: Locator = (AppiumBy.ACCESSIBILITY_ID, "账号与登录")
    FAQ_CATEGORY_DEVICE: Locator = (AppiumBy.ACCESSIBILITY_ID, "硬件设备")
    FAQ_CATEGORY_STRIP: Locator = (AppiumBy.XPATH, "(//XCUIElementTypeScrollView)[1]")
    FAQ_CATEGORY_BUTTONS: dict[str, Locator] = {
        category: (AppiumBy.ACCESSIBILITY_ID, category)
        for category in (
            "设备配对与连接",
            "账号与登录",
            "售后支持",
            "硬件设备",
            "语音任务",
            "隐私安全",
            "应用授权与管理",
        )
    }
    FAQ_CATEGORY_FIRST_QUESTION: dict[str, Locator] = {
        "设备配对与连接": (
            AppiumBy.ACCESSIBILITY_ID,
            "Loona Deskmate 设备配对与连接功能纵览",
        ),
        "账号与登录": (
            AppiumBy.ACCESSIBILITY_ID,
            "注销账号后我的信息会被删除吗？",
        ),
        "售后支持": (AppiumBy.ACCESSIBILITY_ID, "人工客服联系方式"),
        "硬件设备": (
            AppiumBy.ACCESSIBILITY_ID,
            "硬件设备运动过程中为什么有噪声？",
        ),
        "语音任务": (
            AppiumBy.ACCESSIBILITY_ID,
            "为什么我说话后 Loona Deskmate 没有回应？",
        ),
        "隐私安全": (
            AppiumBy.ACCESSIBILITY_ID,
            "Loona Deskmate 怎么保护我的隐私？",
        ),
        "应用授权与管理": (
            AppiumBy.ACCESSIBILITY_ID,
            "第三方应用授权失败了怎么办？",
        ),
    }
    FAQ_ACCOUNT_DEACTIVATION_QUESTION: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "注销账号后我的信息会被删除吗？",
    )
    FAQ_SCROLL_AREAS = ".//XCUIElementTypeScrollView"
    FAQ_QUESTION_ELEMENTS = ".//XCUIElementTypeButton"
    FAQ_ARTICLE_ELEMENTS = ".//XCUIElementTypeStaticText"
    FAQ_ARTICLE_BODY: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeStaticText' AND "
        "name BEGINSWITH '注销账号后，你的个人数据处理情况如下：'",
    )
    FEEDBACK_INPUT: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeTextField' AND visible == true",
    )
    FEEDBACK_INPUT_PLACEHOLDER = "请简要描述您遇到的问题"
    FEEDBACK_SEND_BUTTON: Locator = (
        AppiumBy.XPATH,
        "//XCUIElementTypeButton[(@name='确定' or @name='发送')"
        " and not(ancestor::XCUIElementTypeKeyboard)]",
    )
    FEEDBACK_SUBMITTED: Locator = (
        AppiumBy.ACCESSIBILITY_ID,
        "反馈已提交，感谢您的帮助。我们将尽快分析诊断日志。",
    )
    CANCEL_BUTTON: Locator = (AppiumBy.ACCESSIBILITY_ID, "取消")
    MENU_BUTTONS = (
        VERSION_UPDATE_BUTTON,
        LANGUAGE_BUTTON,
        FAQ_BUTTON,
        USER_AGREEMENT_BUTTON,
        PRIVACY_POLICY_BUTTON,
        FEEDBACK_BUTTON,
    )
