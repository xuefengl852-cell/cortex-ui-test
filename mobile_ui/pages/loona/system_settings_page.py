from __future__ import annotations

import json
from xml.etree import ElementTree

import allure
from appium.webdriver.common.appiumby import AppiumBy

from mobile_ui.locators.loona.settings_menu_locators import SettingsMenuLocators
from mobile_ui.locators.loona.system_settings_locators import SystemSettingsLocators
from mobile_ui.pages.base_page import BasePage


class SystemSettingsPage(BasePage):
    """系统设置中版本、语言、协议、帮助和反馈页页面对象。"""

    def wait_until_loaded(self, timeout: float = 20) -> SystemSettingsPage:
        """等待应用图标、应用名称和版本更新入口显示。"""

        self.find_visible(SystemSettingsLocators.APP_ICON, timeout)
        self.find_visible(SystemSettingsLocators.APP_NAME, timeout)
        self.find_visible(SystemSettingsLocators.VERSION_UPDATE_BUTTON, timeout)
        return self

    def is_loaded(self) -> bool:
        """通过应用名称和版本更新入口判断系统设置是否已加载。"""

        return self.is_displayed(SystemSettingsLocators.APP_NAME) and self.is_displayed(
            SystemSettingsLocators.VERSION_UPDATE_BUTTON
        )

    def menu_item_count(self) -> int:
        """统计系统设置页中已加载的标准功能入口数量。"""

        return sum(self.is_present(locator) for locator in SystemSettingsLocators.MENU_BUTTONS)

    def current_app_version(self) -> str:
        """从版本更新入口读取当前 App 版本号，不发起在线更新。"""

        name = self.attribute_of(SystemSettingsLocators.VERSION_UPDATE_BUTTON, "name") or ""
        return name.rsplit("、", 1)[-1] if "、" in name else ""

    @allure.step("滑动到系统设置问题反馈入口")
    def scroll_to_feedback(self) -> None:
        """向上滑动列表，直到问题反馈入口可见。"""

        self.scroll_until_visible(SystemSettingsLocators.FEEDBACK_BUTTON, max_swipes=3)

    @allure.step("打开系统语言选择")
    def open_language_picker(self) -> None:
        """打开语言选择弹层，但不切换当前设备语言。"""

        self.tap(SystemSettingsLocators.LANGUAGE_BUTTON)
        self.find_visible(SystemSettingsLocators.LANGUAGE_PICKER_TITLE)

    def is_language_picker_loaded(self) -> bool:
        """检查语言选择弹层包含标题、英文选项和取消按钮。"""

        return all(
            self.is_displayed(locator)
            for locator in (
                SystemSettingsLocators.LANGUAGE_PICKER_TITLE,
                SystemSettingsLocators.LANGUAGE_PICKER_ENGLISH,
                SystemSettingsLocators.CANCEL_BUTTON,
            )
        )

    @allure.step("取消系统语言选择")
    def cancel_language_picker(self) -> None:
        """关闭语言选择弹层，保持原语言不变。"""

        self.tap(SystemSettingsLocators.CANCEL_BUTTON)
        self.wait_until_gone(SystemSettingsLocators.LANGUAGE_PICKER_TITLE)

    def displayed_language(self) -> str | None:
        """根据当前系统设置标题判断简中或英文界面。"""

        for language, title in SystemSettingsLocators.LOCALIZED_SYSTEM_TITLES.items():
            if self.is_displayed(title, timeout=0.5) and self.is_displayed(
                SystemSettingsLocators.LOCALIZED_LANGUAGE_BUTTONS[language], timeout=0.5
            ):
                return language
        return None

    @allure.step("将 Loona 应用语言切换为 {target}")
    def switch_language(self, target: str) -> None:
        """从当前语种的选择弹层切换，等待目标语言的真实页面内容。"""

        if target not in SystemSettingsLocators.LANGUAGE_OPTIONS:
            raise ValueError("语言切换用例仅覆盖简体中文和英文")
        current = self.wait_until(lambda _: self.displayed_language())
        if current == target:
            return
        picker_title = SystemSettingsLocators.LOCALIZED_PICKER_TITLES[current]
        if not self.is_displayed(picker_title, timeout=0.5):
            self.tap(SystemSettingsLocators.LOCALIZED_LANGUAGE_BUTTONS[current])
        self.find_visible(picker_title)
        self.tap(SystemSettingsLocators.LANGUAGE_OPTIONS[target])
        self.wait_until_gone(picker_title)
        self.wait_until(lambda _: self.displayed_language() == target)

    @allure.step("重启 Loona 并回到系统设置")
    def reopen_after_relaunch(self, bundle_id: str) -> None:
        """支持简中和英文的首页设置入口，重启后重新读取页面语言。"""

        self.terminate_app(bundle_id)
        self.activate_app(bundle_id)
        self.wait_until(lambda _: self.active_bundle_id() == bundle_id)
        self.tap(SystemSettingsLocators.SETTINGS_HOME_BUTTON)
        self.tap(SettingsMenuLocators.SYSTEM_SETTINGS_BUTTON)
        self.wait_until(lambda _: self.displayed_language())

    @allure.step("打开常见问题")
    def open_faq(self) -> None:
        """进入常见问题列表并等待账号与硬件分类显示。"""

        self.tap(SystemSettingsLocators.FAQ_BUTTON)
        self.find_visible(SystemSettingsLocators.FAQ_CATEGORY_ACCOUNT)
        self.find(SystemSettingsLocators.FAQ_CATEGORY_DEVICE)

    def is_faq_loaded(self) -> bool:
        """通过账号与硬件分类确认常见问题列表已加载。"""

        return self.is_displayed(SystemSettingsLocators.FAQ_CATEGORY_ACCOUNT) and self.is_present(
            SystemSettingsLocators.FAQ_CATEGORY_DEVICE
        )

    @allure.step("打开常见问题分类：{category}")
    def open_faq_category(self, category: str) -> None:
        """切换至指定 FAQ 分类，并等待该分类首篇问题加载。"""

        first_question = SystemSettingsLocators.FAQ_CATEGORY_FIRST_QUESTION.get(category)
        if first_question is None:
            raise ValueError(f"不支持的常见问题分类：{category}")
        strip = SystemSettingsLocators.FAQ_CATEGORY_STRIP
        bounds = self.find_visible(strip).rect
        left, right = round(bounds["x"] + 14), round(bounds["x"] + bounds["width"] - 14)
        y = round(bounds["y"] + bounds["height"] / 2)
        locator = SystemSettingsLocators.FAQ_CATEGORY_BUTTONS[category]
        for _ in range(6):
            tab = self.find(locator)
            rect = tab.rect
            center = rect["x"] + rect["width"] / 2
            if tab.is_displayed() and str(tab.get_attribute("hittable")).lower() == "true":
                tab.click()
                break
            start, end = (right, left) if center >= right else (left, right)
            self.drag(start, y, end, y, duration=0.25)
        else:
            raise AssertionError("无法将指定 FAQ 分类滚动到可点击区域")
        self.find_visible(first_question)

    def is_faq_category_content_loaded(self, category: str) -> bool:
        """确认所选 FAQ 分类首篇问题已显示。"""

        first_question = SystemSettingsLocators.FAQ_CATEGORY_FIRST_QUESTION.get(category)
        if first_question is None:
            return False
        return self.is_displayed(first_question)

    def visible_faq_questions(self, category: str) -> tuple[str, ...]:
        """读取当前分类和可见的问题标题，适配按需加载的列表。"""

        source = ElementTree.fromstring(self.driver.page_source)
        areas = source.findall(SystemSettingsLocators.FAQ_SCROLL_AREAS)
        if len(areas) != 2:
            return ()
        selected = any(
            tab.get("name") == category
            and any(
                child.get("name") == category
                for child in tab.findall(SystemSettingsLocators.FAQ_ARTICLE_ELEMENTS)
            )
            for tab in areas[0].findall(SystemSettingsLocators.FAQ_QUESTION_ELEMENTS)
        )
        if not selected:
            return ()
        return tuple(
            title
            for question in areas[-1].findall(SystemSettingsLocators.FAQ_QUESTION_ELEMENTS)
            if question.get("visible") == "true" and (title := question.get("name"))
        )

    @allure.step("打开常见问题正文：{title}")
    def open_faq_question(self, title: str) -> None:
        """点击指定问题，离开分类列表后等待文章正文。"""

        locator = (
            AppiumBy.IOS_PREDICATE,
            f"type == 'XCUIElementTypeButton' AND name == {json.dumps(title, ensure_ascii=False)}",
        )
        if not self.is_displayed(locator, timeout=0.5):
            self.scroll_to_element(locator)
        self.tap(locator)
        self.wait_until(lambda _: self.faq_article_has_body(title))

    def faq_article_has_body(self, title: str) -> bool:
        """要求文章首段是问题标题，且至少另有一段可见正文。"""

        source = ElementTree.fromstring(self.driver.page_source)
        areas = source.findall(SystemSettingsLocators.FAQ_SCROLL_AREAS)
        if len(areas) != 1:
            return False
        texts = [
            (item.get("name") or "").strip()
            for item in areas[0].findall(SystemSettingsLocators.FAQ_ARTICLE_ELEMENTS)
            if item.get("visible") == "true"
        ]
        return bool(texts and texts[0] == title and any(texts[1:]))

    @allure.step("打开账号与登录常见问题")
    def open_account_faq(self) -> None:
        """打开账号与登录 FAQ 分类，并等待账号注销问题加载。"""

        self.tap(SystemSettingsLocators.FAQ_CATEGORY_ACCOUNT)
        self.find_visible(SystemSettingsLocators.FAQ_ACCOUNT_DEACTIVATION_QUESTION)

    @allure.step("打开账号注销数据说明")
    def open_account_deactivation_article(self) -> None:
        """进入账号注销数据处理说明页，不执行账号注销。"""

        self.tap(SystemSettingsLocators.FAQ_ACCOUNT_DEACTIVATION_QUESTION)
        self.find_visible(SystemSettingsLocators.FAQ_ARTICLE_BODY)

    def is_account_deactivation_article_loaded(self) -> bool:
        """判断账号注销 FAQ 的问题标题和正文是否均已显示。"""

        return self.is_displayed(
            SystemSettingsLocators.FAQ_ACCOUNT_DEACTIVATION_QUESTION
        ) and self.is_displayed(SystemSettingsLocators.FAQ_ARTICLE_BODY)

    @allure.step("打开问题反馈表单")
    def open_feedback(self) -> None:
        """进入反馈表单并等待发送与取消操作显示，不发送内容。"""

        self.scroll_to_feedback()
        self.tap(SystemSettingsLocators.FEEDBACK_BUTTON)
        self.find_visible(SystemSettingsLocators.FEEDBACK_INPUT)
        self.find_visible(SystemSettingsLocators.FEEDBACK_SEND_BUTTON)
        self.find_visible(SystemSettingsLocators.CANCEL_BUTTON)

    def is_feedback_loaded(self) -> bool:
        """通过发送和取消入口确认反馈表单已打开。"""

        return all(
            self.is_displayed(locator)
            for locator in (
                SystemSettingsLocators.FEEDBACK_INPUT,
                SystemSettingsLocators.FEEDBACK_SEND_BUTTON,
                SystemSettingsLocators.CANCEL_BUTTON,
            )
        )

    @allure.step("输入测试反馈并回读")
    def fill_feedback(self, message: str) -> None:
        """输入合成测试文本，回读确认后才允许提交。"""

        self.enter_text(SystemSettingsLocators.FEEDBACK_INPUT, message, hide_keyboard=True)
        if self.value_of(SystemSettingsLocators.FEEDBACK_INPUT) != message:
            raise AssertionError("反馈输入回读与测试文本不一致")

    def feedback_text(self) -> str:
        """读取表单内容，并将空表单的占位文字返回为空。"""

        text = self.value_of(SystemSettingsLocators.FEEDBACK_INPUT) or ""
        return "" if text == SystemSettingsLocators.FEEDBACK_INPUT_PLACEHOLDER else text

    @allure.step("提交一条标注为自动化测试的反馈")
    def submit_feedback(self) -> None:
        """点击一次确认，必须观察到提交成功提示，再等待表单关闭。"""

        self.tap(SystemSettingsLocators.FEEDBACK_SEND_BUTTON)
        self.find_visible(SystemSettingsLocators.FEEDBACK_SUBMITTED, timeout=20)
        self.wait_until_gone(SystemSettingsLocators.FEEDBACK_INPUT)

    @allure.step("取消问题反馈")
    def cancel_feedback(self) -> None:
        """关闭反馈表单，不提交任何用户数据。"""

        self.hide_keyboard()
        self.tap(SystemSettingsLocators.CANCEL_BUTTON)
        self.wait_until_gone(SystemSettingsLocators.FEEDBACK_SEND_BUTTON)

    @allure.step("打开系统设置法律文档：{document_kind}")
    def open_legal_document(self, document_kind: str) -> None:
        """进入用户协议或隐私政策独立页面，不接受或修改协议。"""

        documents = {
            "terms": SystemSettingsLocators.USER_AGREEMENT_BUTTON,
            "privacy": SystemSettingsLocators.PRIVACY_POLICY_BUTTON,
        }
        if document_kind not in documents:
            raise ValueError(f"不支持的法律文档类型：{document_kind}")
        self.scroll_until_visible(documents[document_kind], max_swipes=3)
        self.tap(documents[document_kind])
        self.find_visible(documents[document_kind])

    def is_legal_document_loaded(self, document_kind: str) -> bool:
        """通过独立页面标题和设置列表消失确认法律文档已打开。"""

        documents = {
            "terms": SystemSettingsLocators.USER_AGREEMENT_BUTTON,
            "privacy": SystemSettingsLocators.PRIVACY_POLICY_BUTTON,
        }
        if document_kind not in documents:
            return False
        return self.is_displayed(documents[document_kind]) and not self.is_loaded()

    @allure.step("退出系统设置模块")
    def go_back(self) -> None:
        """点击返回按钮离开系统设置模块。"""

        self.tap(SystemSettingsLocators.BACK_BUTTON)
