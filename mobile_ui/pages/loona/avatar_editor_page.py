from __future__ import annotations

import allure

from mobile_ui.locators.loona.account_locators import AccountSettingsLocators
from mobile_ui.locators.loona.avatar_locators import AvatarEditorLocators
from mobile_ui.pages.base_page import BasePage


class AvatarEditorPage(BasePage):
    """账号头像编辑菜单以及相机、相册选择流程页面对象。"""

    def wait_until_menu_loaded(self, timeout: float = 15) -> AvatarEditorPage:
        """等待拍照和手机相册两个头像来源选项全部显示。"""

        self.find_visible(AvatarEditorLocators.TAKE_PHOTO_OPTION, timeout)
        self.find_visible(AvatarEditorLocators.CHOOSE_FROM_LIBRARY_OPTION, timeout)
        return self

    def is_menu_loaded(self) -> bool:
        """通过手机相册选项判断头像来源菜单是否已经打开。"""

        return self.is_displayed(
            AvatarEditorLocators.CHOOSE_FROM_LIBRARY_OPTION,
            timeout=1,
        )

    @allure.step("关闭头像来源菜单")
    def dismiss_menu(self) -> None:
        """点击弹层外部区域关闭头像来源菜单。"""

        self.tap_coordinates(40, 300)
        self.wait_until_gone(AvatarEditorLocators.CHOOSE_FROM_LIBRARY_OPTION)

    @allure.step("选择拍照作为头像")
    def choose_camera(self) -> None:
        """点击拍照选项并进入系统相机流程。"""

        self._photo_confirmation_expected = False
        self.tap(AvatarEditorLocators.TAKE_PHOTO_OPTION)

    @allure.step("从手机相册选择头像")
    def choose_photo_library(self) -> None:
        """点击手机相册选项并进入系统照片选择流程。"""

        self.tap(AvatarEditorLocators.CHOOSE_FROM_LIBRARY_OPTION)

    def wait_until_camera_loaded(self, timeout: float = 20) -> AvatarEditorPage:
        """等待系统相机的关闭、闪光灯、模式和翻转控件显示。"""

        self.find_visible(AvatarEditorLocators.CAMERA_CLOSE_BUTTON, timeout)
        self.find_visible(AvatarEditorLocators.CAMERA_FLASH_BUTTON, timeout)
        self.find_visible(AvatarEditorLocators.CAMERA_MODE_BUTTON, timeout)
        self.find_visible(AvatarEditorLocators.CAMERA_FLIP_BUTTON, timeout)
        return self

    def is_camera_loaded(self) -> bool:
        """通过系统相机关闭按钮判断相机界面是否已经打开。"""

        return self.is_displayed(AvatarEditorLocators.CAMERA_CLOSE_BUTTON, timeout=1)

    @allure.step("切换头像相机闪光灯")
    def toggle_camera_flash(self) -> None:
        """点击系统相机闪光灯按钮切换当前闪光灯状态。"""

        self.tap(AvatarEditorLocators.CAMERA_FLASH_BUTTON)

    @allure.step("切换头像相机前后摄像头")
    def flip_camera(self) -> None:
        """点击系统相机切换按钮切换前置或后置摄像头。"""

        self.tap(AvatarEditorLocators.CAMERA_FLIP_BUTTON)

    @allure.step("拍摄头像照片")
    def take_photo(self) -> None:
        """按当前屏幕比例点击系统相机快门，拍摄一张待确认的头像照片。"""

        width, height = self.get_window_size()
        self.tap_coordinates(width // 2, round(height * 0.824))
        self.wait_until_gone(AvatarEditorLocators.CAMERA_CLOSE_BUTTON, timeout=15)
        self._photo_confirmation_expected = True

    def is_photo_confirmation_loaded(self) -> bool:
        """通过确认页中保留的隐藏拍照控件判断照片确认页是否显示。"""

        return not self.is_camera_loaded() and (
            bool(getattr(self, "_photo_confirmation_expected", False))
            or (
                self.is_present(AvatarEditorLocators.PHOTO_CAPTURE_CONTROL, timeout=1)
                and not self.is_displayed(
                    AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE,
                    timeout=1,
                )
            )
        )

    @allure.step("重拍头像照片")
    def retake_photo(self) -> None:
        """点击照片确认页左下角的重拍按钮并返回相机。"""

        width, height = self.get_window_size()
        self.tap_coordinates(round(width * 0.1), round(height * 0.927))
        self.wait_until_camera_loaded()
        self._photo_confirmation_expected = False

    @allure.step("使用拍摄的头像照片")
    def use_captured_photo(self) -> None:
        """点击照片确认页右下角的使用照片按钮提交头像。"""

        width, height = self.get_window_size()
        self.tap_coordinates(round(width * 0.86), round(height * 0.927))
        self._photo_confirmation_expected = False

    @allure.step("关闭头像相机")
    def close_camera(self) -> None:
        """点击系统相机关闭按钮并返回账号设置页。"""

        self.tap(AvatarEditorLocators.CAMERA_CLOSE_BUTTON)
        self._photo_confirmation_expected = False

    def wait_until_photo_picker_loaded(self, timeout: float = 20) -> AvatarEditorPage:
        """等待系统相册的取消、分类、筛选、搜索和照片网格加载。"""

        self.find_visible(AvatarEditorLocators.PHOTO_PICKER_CANCEL_BUTTON, timeout)
        self.find_visible(AvatarEditorLocators.PHOTO_PICKER_PHOTOS_TAB, timeout)
        self.find_visible(AvatarEditorLocators.PHOTO_PICKER_COLLECTIONS_TAB, timeout)
        self.find_visible(AvatarEditorLocators.PHOTO_PICKER_SORT_FILTER_BUTTON, timeout)
        self.find_visible(AvatarEditorLocators.PHOTO_PICKER_SEARCH_BUTTON, timeout)
        self.wait_for_all(AvatarEditorLocators.PHOTO_PICKER_GRID_IMAGES, timeout)
        return self

    def is_photo_picker_loaded(self) -> bool:
        """通过系统相册取消按钮判断照片选择器是否已经打开。"""

        return self.is_displayed(
            AvatarEditorLocators.PHOTO_PICKER_CANCEL_BUTTON,
            timeout=1,
        )

    def photo_count(self) -> int:
        """返回系统相册当前已加载到页面结构中的照片数量。"""

        return len(self.find_all(AvatarEditorLocators.PHOTO_PICKER_GRID_IMAGES))

    @allure.step("切换到系统相册照片页")
    def open_photos_tab(self) -> None:
        """点击系统相册的照片分类标签。"""

        self.tap(AvatarEditorLocators.PHOTO_PICKER_PHOTOS_TAB)

    @allure.step("切换到系统相册精选集")
    def open_collections_tab(self) -> None:
        """点击系统相册的精选集分类标签。"""

        self.tap(AvatarEditorLocators.PHOTO_PICKER_COLLECTIONS_TAB)

    @allure.step("选择系统相册中的第一张照片")
    def choose_first_photo(self) -> None:
        """按第一张照片的元素边界点击，供需要真实替换头像的用例复用。"""

        photo = self.wait_for_all(AvatarEditorLocators.PHOTO_PICKER_GRID_IMAGES)[0]
        self._tap_photo_at_center(photo.rect)

    def choose_fixture_photo(self, label: str) -> None:
        """按精确的相册无障碍标签选择唯一可见的测试图片。"""

        photos = self.wait_for_all(AvatarEditorLocators.PHOTO_PICKER_GRID_IMAGES)
        matches = [photo for photo in photos if photo.get_attribute("label") == label]
        if len(matches) != 1:
            raise AssertionError("未找到唯一匹配的测试头像图片")
        self._tap_photo_at_center(matches[0].rect)

    def _tap_photo_at_center(self, rect: dict) -> None:
        """系统相册可能将格子标为不可见，只点击中心确实落在屏幕上的格子。"""

        x = round(rect["x"] + rect["width"] / 2)
        y = round(rect["y"] + rect["height"] / 2)
        width, height = self.get_window_size()
        if not (0 < x < width and 0 < y < height and rect["width"] > 0 and rect["height"] > 0):
            raise AssertionError("测试图片不在当前可点击的相册网格")
        self.tap_coordinates(x, y)

    @allure.step("确认在 iOS 照片预览中选取测试头像")
    def confirm_fixture_photo(self) -> None:
        """适配 iOS 26 的选取照片预览，确认后等待预览关闭。"""

        def selection_stage(_):
            """等待系统预览或直接回到账号页。"""

            if self.is_displayed(AvatarEditorLocators.PHOTO_PREVIEW_TITLE, timeout=0.5):
                return "preview"
            if self.is_displayed(AccountSettingsLocators.ACCOUNT_SETTINGS_TITLE, timeout=0.5):
                return "account"
            return None

        if self.wait_until(selection_stage) == "preview":
            self.tap_visible_area(AvatarEditorLocators.PHOTO_PREVIEW_CHOOSE)
            self.wait_until_gone(AvatarEditorLocators.PHOTO_PREVIEW_TITLE)

    @allure.step("取消系统相册头像选择")
    def cancel_photo_picker(self) -> None:
        """点击系统相册取消按钮并返回账号设置页。"""

        self.tap(AvatarEditorLocators.PHOTO_PICKER_CANCEL_BUTTON)
