from unittest.mock import Mock, patch

import pytest

from mobile_ui.core.public_evidence import capture_public_element

TITLE = "第一步：填写个人信息"
LOCATOR = ("accessibility id", TITLE)


def public_page(*, label=TITLE, kind="XCUIElementTypeStaticText", foreground="test.loona"):
    """构造纯合成页面，验证只截取公共文本节点，不连接手机或产生真实截图。"""
    page, element = Mock(), Mock()
    page.find_visible.return_value = element
    element.get_attribute.side_effect = lambda name: {"label": label, "type": kind}.get(name)
    element.screenshot_as_png = b"\x89PNG\r\n\x1a\nsynthetic-element-only"
    page.driver.page_source = (
        f'<App><XCUIElementTypeStaticText name="{TITLE}" visible="true"/></App>'
    )
    page.driver.capabilities = {"bundleId": "test.loona"}
    page.active_bundle_id.return_value = foreground
    return page, element


def test_public_capture_uses_only_native_element_and_never_fullscreen(tmp_path):
    """公共标题区域可保存，并且从不调用包含账户和表单的全屏截图接口。"""
    page, element = public_page()
    path = tmp_path / "evidence.png"
    with patch("mobile_ui.core.public_evidence.allure.attach") as attach:
        assert capture_public_element(page, LOCATOR, TITLE, path)
    assert path.read_bytes() == element.screenshot_as_png
    page.driver.get_screenshot_as_png.assert_not_called()
    attach.assert_called_once()


@pytest.mark.parametrize("mode", ("private_text", "wrong_foreground", "input_field"))
def test_private_or_unrelated_surface_does_not_produce_evidence(tmp_path, mode):
    """身份内容、第三方前台和输入框不能进入公共证据截图。"""
    kwargs = {
        "private_text": {"label": "private@example.test"},
        "wrong_foreground": {"foreground": "other.app"},
        "input_field": {"kind": "XCUIElementTypeTextField"},
    }[mode]
    page, _ = public_page(**kwargs)
    path = tmp_path / "evidence.png"
    assert not capture_public_element(page, LOCATOR, TITLE, path)
    assert not path.exists()


def test_unknown_title_is_rejected_before_device_access(tmp_path):
    """未审阅的标题不能被作为公共内容捕获，也不会向设备发起查找。"""
    page = Mock()
    assert not capture_public_element(page, LOCATOR, "unknown", tmp_path / "evidence.png")
    page.find_visible.assert_not_called()
