from __future__ import annotations

from contextlib import suppress
from xml.etree import ElementTree

import allure
from selenium.common.exceptions import TimeoutException

from mobile_ui.core.reporting import private_step
from mobile_ui.locators import Locator
from mobile_ui.locators.loona.profile_locators import PersonalProfileLocators
from mobile_ui.pages.base_page import BasePage


class PersonalProfilePage(BasePage):
    """国际版登录后的个人档案和头像详情流程页面对象。"""

    FORM_FIELDS = (
        PersonalProfileLocators.CALL_NAME_INPUT,
        PersonalProfileLocators.OCCUPATION_INPUT,
        PersonalProfileLocators.PREFERENCES_INPUT,
    )

    def wait_until_loaded(self, timeout: float = 20) -> PersonalProfilePage:
        """等待个人档案页加载，兼容已建立和未建立两种状态。"""

        self.find_visible(PersonalProfileLocators.PAGE_TITLE, timeout)
        self.wait_until(
            lambda _: self.has_profile_summary() or self.is_onboarding_visible(),
            timeout,
        )
        return self

    def is_loaded(self) -> bool:
        """通过个人档案标题判断当前页面是否加载完成。"""

        return self.is_displayed(PersonalProfileLocators.PAGE_TITLE)

    def has_profile_summary(self) -> bool:
        """判断新版已生成摘要及职业、偏好、更新入口，不写死用户的称呼或职业值。"""

        required = (
            PersonalProfileLocators.PROFILE_READY_TITLE,
            PersonalProfileLocators.OCCUPATION_LABEL,
            PersonalProfileLocators.PREFERENCES_LABEL,
            PersonalProfileLocators.UPDATE_PROFILE_BUTTON,
        )
        return all(self.is_displayed(locator) for locator in required)

    def is_onboarding_visible(self) -> bool:
        """判断当前账号尚未创建个人档案，页面显示创建入口。"""

        return self.is_displayed(PersonalProfileLocators.CREATE_PROFILE_BUTTON, timeout=0.5)

    @allure.step("打开个人档案创建引导")
    def open_create_profile(self) -> PersonalProfilePage:
        """进入新版填写个人信息第一步，不提交资料或开始人脸录制。"""

        self.tap(PersonalProfileLocators.CREATE_PROFILE_BUTTON)
        return self.wait_until_personal_info_loaded()

    def summary_texts(self) -> tuple[str, ...]:
        """读取已生成档案卡片内的可见文字，用于验证保存和取消更新。"""

        self.wait_until(lambda _: self.has_profile_summary())
        texts = self.find_all(PersonalProfileLocators.PROFILE_SUMMARY_TEXT)
        return tuple(element.text for element in texts)

    @allure.step("打开重新录入主人特征的确认弹窗")
    def open_profile_update_confirmation(self) -> None:
        """更新个人信息先展示重新录入人脸和声纹的确认弹窗。"""

        self.wait_until(lambda _: self.has_profile_summary())
        self.tap(PersonalProfileLocators.UPDATE_PROFILE_BUTTON)
        self.find_visible(PersonalProfileLocators.CONFIRM_PROFILE_UPDATE)

    @allure.step("取消重新录入并保留当前档案")
    def cancel_profile_update(self) -> None:
        """关闭重新录入确认并等待原档案摘要恢复。"""

        self.find_visible(PersonalProfileLocators.CONFIRM_PROFILE_UPDATE)
        self.tap(PersonalProfileLocators.CANCEL_EDIT_BUTTON)
        self.wait_until_gone(PersonalProfileLocators.CONFIRM_PROFILE_UPDATE)
        self.wait_until(lambda _: self.has_profile_summary())

    def wait_until_personal_info_loaded(self, timeout: float = 20) -> PersonalProfilePage:
        """等待新版第一步标题、三项输入控件和两个后续操作入口全部可见。"""

        self.wait_until(lambda _: self.is_personal_info_loaded(), timeout)
        return self

    def is_personal_info_loaded(self) -> bool:
        """判断称呼、可选职业及偏好、保存继续、稍后补充与返回入口是否齐全。"""

        required = (
            PersonalProfileLocators.PERSONAL_INFO_TITLE,
            PersonalProfileLocators.PERSONAL_INFO_SUBTITLE,
            PersonalProfileLocators.CALL_NAME_INPUT,
            PersonalProfileLocators.OCCUPATION_INPUT,
            PersonalProfileLocators.PREFERENCES_INPUT,
            PersonalProfileLocators.SAVE_AND_CONTINUE_BUTTON,
            PersonalProfileLocators.COMPLETE_LATER_BUTTON,
            PersonalProfileLocators.BACK_BUTTON,
        )
        return all(self.is_displayed(locator) for locator in required)

    def personal_info(self) -> tuple[str, str, str]:
        """读取三个字段当前的值，并将系统占位文字按空值处理。"""

        values = []
        for locator, placeholder in zip(
            self.FORM_FIELDS, PersonalProfileLocators.FORM_PLACEHOLDERS, strict=True
        ):
            values.append(self._field_value(locator, placeholder))
        return values[0], values[1], values[2]

    def _field_value(self, locator: Locator, placeholder: str) -> str:
        """读取实际输入值，偏好文本区以无障碍树里的 TextView 为准。"""

        if locator == PersonalProfileLocators.PREFERENCES_INPUT:
            source = ElementTree.fromstring(self.driver.page_source)
            fields = source.findall(PersonalProfileLocators.PREFERENCES_VALUE_ELEMENT)
            if len(fields) != 1:
                raise AssertionError("无法唯一识别个人档案偏好文本区")
            value = fields[0].get("value") or ""
        else:
            value = self.value_of(locator) or ""
        return "" if value == placeholder else value

    @private_step("填写个人档案并回读字段")
    def fill_personal_info(self, name: str, occupation: str, preferences: str) -> None:
        """逐个聚焦、填写或清空字段，确认输入未串到其他字段后才允许保存。"""

        values = (name, occupation, preferences)
        fields = list(enumerate(zip(self.FORM_FIELDS, values, strict=True), start=1))
        # 从底部开始填写，键盘打开后也能继续访问上方两个输入框。
        for index, (locator, value) in reversed(fields):
            try:
                placeholder = PersonalProfileLocators.FORM_PLACEHOLDERS[index - 1]
                original = self._field_value(locator, placeholder)
                if original == value:
                    continue
                if not self.is_displayed(locator, timeout=0.5):
                    self.scroll_to_element(locator, timeout=8)
                field = self.find_visible(locator)
                if locator == PersonalProfileLocators.PREFERENCES_INPUT:
                    self.tap_visible_area(locator, vertical_offset=8)
                    field = self.find_visible(locator)
                else:
                    field.click()
                if original:
                    field.clear()
                if value:
                    field.send_keys(value)

                def matches(
                    _: object,
                    expected_locator=locator,
                    expected_placeholder=placeholder,
                    expected_value=value,
                ) -> bool:
                    """重新定位字段，等待编辑后的值同步到无障碍树。"""

                    actual = self._field_value(expected_locator, expected_placeholder)
                    return actual == expected_value

                self.wait_until(matches, timeout=6)
            except TimeoutException as error:
                raise AssertionError(f"个人档案第 {index} 个字段未完成输入和回读") from error
            with suppress(TimeoutException):
                self.hide_keyboard()

    @allure.step("保存个人信息并继续")
    def save_and_continue(self) -> None:
        """提交个人信息，后续页面由用例核验。"""

        with suppress(TimeoutException):
            self.hide_keyboard()
        self.wait_until(lambda _: not self.driver.is_keyboard_shown(), timeout=8)
        self.tap_visible_area(PersonalProfileLocators.SAVE_AND_CONTINUE_BUTTON)
        self.wait_until_gone(PersonalProfileLocators.PERSONAL_INFO_TITLE)

    def cancel_personal_info(self) -> None:
        """从创建表单返回，等待表单真正关闭后再访问个人档案。"""

        self.tap(PersonalProfileLocators.BACK_BUTTON)
        self.wait_until_gone(PersonalProfileLocators.CALL_NAME_INPUT)

    @allure.step("点击个人档案头像")
    def tap_avatar(self) -> None:
        """点击个人档案中的头像图片并等待后续头像界面出现。"""

        self.tap(PersonalProfileLocators.AVATAR_IMAGE)

    @allure.step("返回设置页")
    def go_back(self) -> None:
        """点击返回按钮离开个人档案页。"""

        self.tap(PersonalProfileLocators.BACK_BUTTON)
