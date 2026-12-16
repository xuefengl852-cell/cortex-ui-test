from __future__ import annotations

import re
from pathlib import Path
from xml.etree import ElementTree as ET

import allure

from mobile_ui.locators import Locator
from mobile_ui.pages.base_page import BasePage

PUBLIC_EVIDENCE_TITLES = {
    "账户注册",
    "重置密码",
    "密码设置",
    "请求超时，请重试！",
    "设备未连接，请先连接设备！",
    "邮箱登录",
    "账户验证",
    "第一步：填写个人信息",
    "添加其他邮箱",
    "让Loona Deskmate自动唤醒",
    "应用管理",
    "验证码已失效，请重新发送",
    "密码错误，请重试",
}


def capture_public_element(page: BasePage, locator: Locator, title: str, path: Path) -> bool:
    """只截取白名单标题或错误元素，拒绝账户、表单、网址及相邻私有区域。"""
    if title not in PUBLIC_EVIDENCE_TITLES:
        return False
    element = page.find_visible(locator, timeout=3)
    source = ET.fromstring(page.driver.page_source)
    text = element.get_attribute("label") or element.text or ""
    if text != title or re.search(r"@|https?://|\d{6,}", text):
        return False
    kind = element.get_attribute("type")
    if kind != "XCUIElementTypeStaticText":
        return False
    if page.active_bundle_id() != (
        page.driver.capabilities.get("appium:bundleId") or page.driver.capabilities.get("bundleId")
    ):
        return False
    # 原生单一文本节点截图不包含输入框；不使用全屏截图或截图后涂改方式。
    if not any(
        n.tag == kind and n.get("name") == title and n.get("visible") == "true"
        for n in source.iter()
    ):
        return False
    data = element.screenshot_as_png
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("原生截图接口没有返回 PNG，未保存为测试证据")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    allure.attach(
        data, name=title + "（原生文本区域截图）", attachment_type=allure.attachment_type.PNG
    )
    return True
