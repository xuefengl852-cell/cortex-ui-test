from __future__ import annotations

import json

from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators import Locator


class OnboardingLocators:
    """2026-11-03真机走查后的产品使用引导；ID被复用，必须同时限定类型和标签。"""

    STEP_COUNT = 5
    CONTENT_STEPS = (1, 2, 3, 4)
    CAROUSEL_STEPS = (1, 2, 3)
    ID_PREFIX = "onboarding.tutorial."
    ENTRY: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name == '产品使用引导'",
    )
    PRIMARY_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name BEGINSWITH 'onboarding.tutorial.' "
        "AND (label == '下一步' OR label == '完成') AND visible == true",
    )
    BACK_BUTTON: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeButton' AND name BEGINSWITH 'onboarding.tutorial.' "
        "AND label == '返回' AND visible == true",
    )
    PROGRESS: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeOther' AND name BEGINSWITH 'onboarding.tutorial.' "
        "AND value MATCHES '[1-4] / 4' AND visible == true",
    )
    VIDEO: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeOther' AND label == '视频' AND visible == true",
    )
    CAROUSEL: Locator = (
        AppiumBy.IOS_PREDICATE,
        "type == 'XCUIElementTypeCollectionView' AND visible == true",
    )
    # 原生指示器在XML中存在但自身为visible=false；只读取页码，不声称可见圆点正常。
    CAROUSEL_INDICATOR: Locator = (AppiumBy.CLASS_NAME, "XCUIElementTypePageIndicator")

    @classmethod
    def validate_step(cls, step: int) -> None:
        """拒绝越界或布尔页序，防止落到错误的引导控件。"""

        if type(step) is not int or not 0 <= step < cls.STEP_COUNT:
            raise ValueError("产品使用引导页序必须是0至4的整数")

    @classmethod
    def primary_button(cls, step: int) -> Locator:
        """根据真实页序生成唯一的下一步或完成按钮定位器。"""

        cls.validate_step(step)
        label = "完成" if step == cls.STEP_COUNT - 1 else "下一步"
        return (
            AppiumBy.IOS_PREDICATE,
            f"type == 'XCUIElementTypeButton' AND name == '{cls.ID_PREFIX}{step}' "
            f"AND label == '{label}' AND visible == true",
        )

    @staticmethod
    def text(value: str) -> Locator:
        """按可见正文精确定位，转义文案中的引号和换行。"""

        return (
            AppiumBy.IOS_PREDICATE,
            "type == 'XCUIElementTypeStaticText' AND name == "
            + json.dumps(value, ensure_ascii=False)
            + " AND visible == true",
        )
