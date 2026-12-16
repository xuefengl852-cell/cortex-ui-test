from __future__ import annotations

from unittest.mock import Mock
from xml.etree import ElementTree as ET

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.data.connection_state import account_panel_labels, connection_states
from mobile_ui.data.oauth_catalog import APPLICATION_SERVICE_NAMES
from mobile_ui.pages.loona.app_management_page import AppManagementPage


def card_source(connected: bool = False, value: str = "1", mutation: str = "") -> str:
    """生成不含真实账号的扁平卡片及嵌套开关样本，用于回归真实页面结构。"""

    root = ET.Element("root")
    parent = ET.SubElement(root, "XCUIElementTypeOther")
    for name in APPLICATION_SERVICE_NAMES:
        ET.SubElement(parent, "XCUIElementTypeStaticText", name=name)
        if connected and name == "Microsoft To Do":
            toggle = ET.SubElement(parent, "XCUIElementTypeSwitch", name=name, value=value)
            ET.SubElement(toggle, "XCUIElementTypeStaticText", name=name)
            ET.SubElement(toggle, "XCUIElementTypeSwitch", value=value)
            badge = ET.SubElement(parent, "XCUIElementTypeOther")
            if mutation != "missing-badge":
                ET.SubElement(badge, "XCUIElementTypeStaticText", name="已连接")
            if mutation != "missing-account":
                ET.SubElement(parent, "XCUIElementTypeButton", name=f"{name} 账户")
            if mutation == "mixed":
                ET.SubElement(parent, "XCUIElementTypeButton", name="连接")
        elif mutation == "missing-connect" and name == "Microsoft To Do":
            continue
        else:
            ET.SubElement(parent, "XCUIElementTypeButton", name="连接")
            if mutation == "duplicate-connect" and name == "Microsoft To Do":
                ET.SubElement(parent, "XCUIElementTypeButton", name="连接")
    return ET.tostring(root, encoding="unicode")


def test_all_disconnected_cards_have_unambiguous_states() -> None:
    """验证十四项未连接状态正确读取，不跨服务借用按钮。"""

    assert connection_states(card_source()) == dict.fromkeys(APPLICATION_SERVICE_NAMES, "连接")


@pytest.mark.parametrize("count", ("1", "2", "0", "01", "?"))
def test_other_mail_account_count_is_preserved_and_invalid_badges_rejected(count):
    """验证新版其他邮箱计数标记参与快照比较，账户数变化不会被隐藏。"""

    source = card_source(True).replace("Microsoft To Do", "temporary-card")
    source = source.replace("其他邮箱", "Microsoft To Do").replace("temporary-card", "其他邮箱")
    source = source.replace('name="已连接"', f'name="已连接{count}账号"')
    states = connection_states(source)
    if count in {"1", "2"}:
        assert states is not None
        assert states["其他邮箱"] == f"已连接/启用/{count}账号"
    else:
        assert states is None


@pytest.mark.parametrize("drive_has_button", (True, False))
def test_legacy_docs_card_cannot_supply_a_drive_connection_button(drive_has_button: bool) -> None:
    """旧版独立文档卡片只划分边界，不能充当 Google Drive 的连接入口。"""

    root = ET.fromstring(card_source())
    parent = root[0]
    drive = next(index for index, child in enumerate(parent) if child.get("name") == "Google Drive")
    if not drive_has_button:
        parent.remove(parent[drive + 1])
    docs = drive + (2 if drive_has_button else 1)
    parent.insert(docs, ET.Element("XCUIElementTypeStaticText", name="Google Docs"))
    parent.insert(docs + 1, ET.Element("XCUIElementTypeButton", name="连接"))
    states = connection_states(ET.tostring(root, encoding="unicode"))
    expected = dict.fromkeys(APPLICATION_SERVICE_NAMES, "连接") if drive_has_button else None
    assert states == expected


@pytest.mark.parametrize(("value", "expected"), (("1", "已连接/启用"), ("0", "已连接/停用")))
def test_connected_card_requires_badge_account_and_outer_switch(value, expected) -> None:
    """验证已连接卡片不把嵌套开关或同名文本计为重复标题。"""

    states = connection_states(card_source(True, value))
    assert states is not None
    assert states.pop("Microsoft To Do") == expected
    assert set(states.values()) == {"连接"}


@pytest.mark.parametrize("mutation", ("missing-badge", "missing-account", "mixed"))
def test_partial_connection_never_counts_as_success(mutation) -> None:
    """验证只有开关、缺少标记或同时显示连接按钮时不能假报授权成功。"""

    assert connection_states(card_source(True, mutation=mutation)) is None


@pytest.mark.parametrize("mutation", ("missing-connect", "duplicate-connect"))
def test_missing_or_ambiguous_button_does_not_steal_the_next_card(mutation) -> None:
    """验证目标按钮缺失或重复时拒绝读取，不借用下一张卡片的连接按钮。"""

    assert connection_states(card_source(mutation=mutation)) is None


@pytest.mark.parametrize("value", ("", "2", "true"))
def test_unknown_toggle_values_are_not_a_valid_connection(value) -> None:
    """验证未知开关状态不能被当成有效的已连接证据。"""

    assert connection_states(card_source(True, value)) is None


def test_incomplete_or_duplicate_list_is_rejected() -> None:
    """验证加载不全或重复列表不能通过快照一致性断言。"""

    assert connection_states("<root/>") is None
    assert connection_states("<broken") is None
    duplicate = card_source() + card_source()
    assert connection_states(f"<wrapper>{duplicate}</wrapper>") is None


@pytest.mark.parametrize("emails", ([], ["wrong@example.test"], ["test@example.test"] * 2))
def test_account_identity_failure_never_exposes_an_email(emails) -> None:
    """验证缺失、错误和重复身份均失败，且错误消息不泄漏任何邮箱。"""

    driver = Mock()
    root = ET.Element("root")
    for email in emails:
        ET.SubElement(root, "XCUIElementTypeStaticText", visible="true", name=email)
    driver.page_source = ET.tostring(root, encoding="unicode")
    page = AppManagementPage(driver)
    page.find_visible = Mock()
    with pytest.raises(AssertionError) as error:
        page.assert_account_identity("Microsoft To Do", "test@example.test")
    assert "@" not in str(error.value)


def test_account_identity_is_case_insensitive() -> None:
    """验证 Microsoft 规范化邮箱大小写后仍能匹配同一测试身份。"""

    driver = Mock()
    driver.page_source = (
        '<root><XCUIElementTypeStaticText visible="true" name="TEST@example.test"/></root>'
    )
    page = AppManagementPage(driver)
    page.find_visible = Mock()
    page.assert_account_identity("Microsoft To Do", "test@example.test")


def test_already_closed_account_panel_never_taps_the_background() -> None:
    """验证断开后已自动关闭面板时不再点击背景或其他同名取消按钮。"""

    page = AppManagementPage(Mock())
    page.is_displayed = Mock(return_value=False)
    page.find_visible = Mock()
    page.close_account_panel("ClickUp")
    page.find_visible.assert_not_called()


def test_account_panel_can_close_between_visibility_check_and_click() -> None:
    """验证检查后面板自行消失的竞态不会使已完成的最终清理误报异常。"""

    page = AppManagementPage(Mock())
    page.is_displayed = Mock(side_effect=[True, False])
    page.find_visible = Mock(side_effect=TimeoutException())
    page.close_account_panel("ClickUp")


def test_missing_cancel_with_an_open_panel_still_fails() -> None:
    """验证真正无法关闭面板仍报告异常，不因竞态兼容吞掉恢复失败。"""

    page = AppManagementPage(Mock())
    page.is_displayed = Mock(return_value=True)
    page.find_visible = Mock(side_effect=TimeoutException())
    with pytest.raises(TimeoutException):
        page.close_account_panel("ClickUp")


def slack_panel_source(labels: tuple[str, ...] = ("synthetic-member",)) -> str:
    """构造含背景同名文本的嵌套账户面板，所有身份均为虚构测试值。"""

    root = ET.Element("root")
    ET.SubElement(root, "XCUIElementTypeStaticText", visible="true", name="synthetic-member")
    panel = ET.SubElement(root, "XCUIElementTypeOther")
    ET.SubElement(panel, "XCUIElementTypeStaticText", visible="true", name="Slack 账户")
    ET.SubElement(
        panel, "XCUIElementTypeStaticText", visible="true", name="管理当前应用下已连接的邮箱地址"
    )
    ET.SubElement(panel, "XCUIElementTypeButton", visible="true", name="取消")
    row = ET.SubElement(panel, "XCUIElementTypeOther")
    for label in labels:
        ET.SubElement(row, "XCUIElementTypeStaticText", visible="true", name=label)
    ET.SubElement(row, "XCUIElementTypeButton", visible="true", name="断开")
    ET.SubElement(panel, "XCUIElementTypeButton", visible="true", name="配置其他账号")
    return ET.tostring(root, encoding="unicode")


def test_slack_identity_is_scoped_to_the_unique_account_panel() -> None:
    """验证只提取面板内部身份，不能把面板之外的背景同名文本计入身份。"""

    assert account_panel_labels(slack_panel_source(), "Slack") == ["synthetic-member"]
    assert account_panel_labels(slack_panel_source(()), "Slack") == []


@pytest.mark.parametrize("control", ("Slack 账户", "取消", "断开", "配置其他账号"))
def test_slack_identity_requires_all_unique_visible_panel_controls(control) -> None:
    """验证标题、取消、断开与其他账号控件缺失或重复时一律拒绝识别身份。"""

    root = ET.fromstring(slack_panel_source())
    node = next(n for n in root.iter() if n.get("name") == control)
    node.set("visible", "false")
    assert account_panel_labels(ET.tostring(root, encoding="unicode"), "Slack") is None
    node.set("visible", "true")
    parent = next(p for p in root.iter() if node in list(p))
    ET.SubElement(parent, node.tag, **node.attrib)
    assert account_panel_labels(ET.tostring(root, encoding="unicode"), "Slack") is None


@pytest.mark.parametrize("source", ("<broken", "<root/>", slack_panel_source()))
def test_unknown_or_malformed_panel_never_provides_identity(source) -> None:
    """验证非法页面或未知服务不会通过通用文本匹配产生身份。"""

    assert account_panel_labels(source, "Unknown Service") is None
    if source != slack_panel_source():
        assert account_panel_labels(source, "Slack") is None


@pytest.mark.parametrize(
    "labels", ((), ("other-member",), ("synthetic-member", "synthetic-member"))
)
def test_slack_identity_must_be_one_exact_confirmed_label(labels) -> None:
    """验证缺失、错误或重复身份不能借用背景同名文本通过，异常不包含身份值。"""

    page = AppManagementPage(Mock(page_source=slack_panel_source(labels)))
    page.find_visible = Mock()
    with pytest.raises(AssertionError) as error:
        page.assert_account_identity(
            "Slack", "synthetic@example.test", expected_account_label="synthetic-member"
        )
    assert "synthetic" not in str(error.value)
    assert "other-member" not in str(error.value)


def test_slack_identity_accepts_only_explicit_user_confirmed_label() -> None:
    """验证Slack使用明确配置的面板用户名，不依赖面板没有展示的邮箱。"""

    page = AppManagementPage(Mock(page_source=slack_panel_source()))
    page.find_visible = Mock()
    page.assert_account_identity(
        "Slack", "different-prefix@example.test", expected_account_label="synthetic-member"
    )


def test_slack_missing_confirmed_identity_cannot_touch_device_or_infer_email_prefix() -> None:
    """验证未配置用户确认标识时在读取页面前停止，不能自动猜测邮箱前缀。"""

    page = AppManagementPage(Mock())
    page.find_visible = Mock()
    with pytest.raises(ValueError, match="expected_account_label"):
        page.assert_account_identity("Slack", "synthetic-member@example.test")
    page.find_visible.assert_not_called()
