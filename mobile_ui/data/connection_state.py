from __future__ import annotations

import re
from xml.etree import ElementTree as ET

from mobile_ui.data.oauth_catalog import APPLICATION_CARD_TITLES, APPLICATION_SERVICE_NAMES


def account_panel_labels(source: str, service: str) -> list[str] | None:
    """限定标题至配置其他账号的面板范围提取身份文本，不能借用背景同名用户名。"""

    if service not in APPLICATION_SERVICE_NAMES:
        return None
    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        return None
    title = f"{service} 账户"
    titles = [
        node
        for node in root.iter("XCUIElementTypeStaticText")
        if node.get("name") == title and node.get("visible") == "true"
    ]
    if len(titles) != 1:
        return None
    parents = {child: parent for parent in root.iter() for child in parent}
    parent = parents.get(titles[0])
    while parent is not None:
        controls = {
            name: [
                node
                for node in parent.iter("XCUIElementTypeButton")
                if node.get("name") == name and node.get("visible") == "true"
            ]
            for name in ("断开", "配置其他账号", "取消")
        }
        if all(controls.values()):
            if any(len(nodes) != 1 for nodes in controls.values()):
                return None
            children = list(parent)

            def child_index(
                node: ET.Element, container: ET.Element, direct_children: list[ET.Element]
            ) -> int:
                """将嵌套控件映射到面板的直接子节点索引，不跨越面板边界。"""

                while parents.get(node) is not container:
                    node = parents[node]
                return direct_children.index(node)

            start = child_index(titles[0], parent, children)
            disconnect = child_index(controls["断开"][0], parent, children)
            end = child_index(controls["配置其他账号"][0], parent, children)
            if not start < disconnect <= end:
                return None
            reserved = {title, "管理当前应用下已连接的邮箱地址", "取消", "断开", "配置其他账号"}
            return [
                node.get("name", "")
                for child in children[start : end + 1]
                for node in child.iter("XCUIElementTypeStaticText")
                if node.get("visible") == "true" and node.get("name", "") not in reserved
            ]
        parent = parents.get(parent)
    return None


def connection_states(source: str) -> dict[str, str] | None:
    """解析当前扁平卡片列表的连接按钮、已连接标记和开关，不输出账号或原始XML。"""

    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        return None
    supported = set(APPLICATION_SERVICE_NAMES)
    candidates = []
    for parent in root.iter():
        children = list(parent)
        titles = [
            (index, child.get("name"))
            for index, child in enumerate(children)
            if child.tag == "XCUIElementTypeStaticText"
            and child.get("name") in APPLICATION_CARD_TITLES
        ]
        if supported <= {name for _, name in titles}:
            candidates.append((children, titles))
    if len(candidates) != 1:
        return None
    children, titles = candidates[0]
    if len({name for _, name in titles}) != len(titles):
        return None
    states = {}
    for position, (index, name) in enumerate(titles):
        if name not in supported:
            continue
        end = titles[position + 1][0] if position + 1 < len(titles) else len(children)
        card = children[index + 1 : end]
        connects = [c for c in card if c.tag == "XCUIElementTypeButton" and c.get("name") == "连接"]
        switches = [c for c in card if c.tag == "XCUIElementTypeSwitch" and c.get("name") == name]
        accounts = [
            c for c in card if c.tag == "XCUIElementTypeButton" and c.get("name") == f"{name} 账户"
        ]
        badges = [
            e
            for child in card
            for e in child.iter()
            if e.tag == "XCUIElementTypeStaticText"
            and (
                e.get("name") == "已连接"
                or (name == "其他邮箱" and re.fullmatch(r"已连接[1-9]\d*账号", e.get("name", "")))
            )
        ]
        if len(connects) == 1 and not switches and not accounts and not badges:
            states[name] = "连接"
        elif (
            not connects
            and len(switches) == len(accounts) == len(badges) == 1
            and switches[0].get("value") in {"0", "1"}
        ):
            states[name] = "已连接/启用" if switches[0].get("value") == "1" else "已连接/停用"
            count = re.fullmatch(r"已连接([1-9]\d*)账号", badges[0].get("name", ""))
            if count:
                states[name] += f"/{count[1]}账号"
        else:
            return None
    return states
