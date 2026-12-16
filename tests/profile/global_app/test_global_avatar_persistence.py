from __future__ import annotations

import json

import allure
import pytest

from mobile_ui.pages.loona import AccountSettingsPage, AvatarEditorPage
from mobile_ui.workflows.email_session import EmailSessionWorkflow

pytestmark = [pytest.mark.ios, pytest.mark.global_app, pytest.mark.profile, pytest.mark.sensitive]
CAMERA_AVATAR_RGB_TOLERANCE = 1.0


def _avatar_sample_distance(actual: bytes, expected: bytes) -> float:
    """比较相同大小的头像样本，返回每个 RGB 色彩分量的平均差。"""

    if not actual or len(actual) != len(expected):
        return float("inf")
    return sum(abs(a - b) for a, b in zip(actual, expected, strict=True)) / len(actual)


def _set_avatar(account: AccountSettingsPage, editor: AvatarEditorPage, photo_label: str) -> None:
    """在当前账号设置页选择指定测试图片并等待相册关闭。"""

    account.open_avatar_menu()
    editor.wait_until_menu_loaded().choose_photo_library()
    editor.wait_until_photo_picker_loaded().choose_fixture_photo(photo_label)
    editor.confirm_fixture_photo()
    account.ensure_account_settings_loaded()


@allure.title("保存相册头像，重启后保持，恢复测试基准头像")
def test_global_avatar_save_persistence_and_restore(
    avatar_fixture_photos: tuple[str, str], disposable_profile_session: EmailSessionWorkflow
) -> None:
    """只操作临时账号，对比头像区域图像，恢复基准后由夹具注销临时账号。"""

    session = disposable_profile_session
    account = session.account
    editor = AvatarEditorPage(session.driver)
    user_id = session.identity()
    original_photo, replacement_photo = avatar_fixture_photos
    default = account.avatar_image()
    _set_avatar(account, editor, original_photo)
    baseline = account.wait_until(
        lambda _: image if (image := account.avatar_image()) != default else None, timeout=45
    )
    session.assert_relaunch_preserves(user_id)
    account.wait_until(lambda _: account.avatar_image() == baseline, timeout=45)

    try:
        _set_avatar(account, editor, replacement_photo)
        replacement = account.wait_until(
            lambda _: (
                image if (image := account.avatar_image()) not in (default, baseline) else None
            ),
            timeout=45,
        )
        session.assert_relaunch_preserves(user_id)
        account.wait_until(lambda _: account.avatar_image() == replacement, timeout=45)
    finally:
        session.assert_relaunch_preserves(user_id)
        _set_avatar(account, editor, original_photo)
        account.wait_until(lambda _: account.avatar_image() == baseline, timeout=45)
        session.assert_relaunch_preserves(user_id)
        account.wait_until(lambda _: account.avatar_image() == baseline, timeout=45)


@allure.title("保存相机拍摄的头像，重启后保持同一用户和照片")
def test_global_camera_avatar_survives_relaunch(
    disposable_profile_session: EmailSessionWorkflow,
) -> None:
    """在临时测试账号拍照并保存，核验头像变化、重启后保持和夹具注销。"""

    session = disposable_profile_session
    account = session.account
    editor = AvatarEditorPage(session.driver)
    user_id = session.identity()
    original = account.avatar_image()
    account.open_avatar_menu()
    editor.wait_until_menu_loaded().choose_camera()
    editor.wait_until_camera_loaded().take_photo()
    assert editor.is_photo_confirmation_loaded()
    editor.use_captured_photo()
    account.ensure_account_settings_loaded()
    previous = original
    observed = None

    def saved_avatar(_) -> bytes | None:
        """等头像在保存完成后稳定，避免把上传期间的一帧当作重启比较基准。"""

        nonlocal previous
        current = account.avatar_image()
        stable = _avatar_sample_distance(current, previous) <= CAMERA_AVATAR_RGB_TOLERANCE
        previous = current
        changed = (
            len(current) == len(original)
            and _avatar_sample_distance(current, original) > CAMERA_AVATAR_RGB_TOLERANCE
        )
        return current if stable and changed else None

    def captured_avatar_preserved(_) -> bool:
        """容许重启重新渲染的轻微色差，同时排除回退到原头像。"""

        nonlocal observed
        observed = account.avatar_image()
        return (
            _avatar_sample_distance(observed, captured) <= CAMERA_AVATAR_RGB_TOLERANCE
            and _avatar_sample_distance(observed, original) > CAMERA_AVATAR_RGB_TOLERANCE
        )

    captured = account.wait_until(saved_avatar, timeout=45)
    session.assert_relaunch_preserves(user_id)
    try:
        account.wait_until(captured_avatar_preserved, timeout=45)
    finally:
        if observed:
            samples = (("与原头像的像素平均差", original), ("与拍照头像的像素平均差", captured))
            distances = {
                label: round(_avatar_sample_distance(observed, sample), 2)
                for label, sample in samples
                if len(observed) == len(sample) and observed
            }
            evidence = {
                "恢复为原头像": observed == original,
                "容许的 RGB 平均差": CAMERA_AVATAR_RGB_TOLERANCE,
                **distances,
            }
            allure.attach(
                json.dumps(evidence, ensure_ascii=False),
                name="拍照头像重启结果",
                attachment_type=allure.attachment_type.JSON,
            )
