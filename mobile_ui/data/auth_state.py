from __future__ import annotations

from xml.etree import ElementTree as ET


def safe_auth_page_summary(source: str) -> dict:
    """仅返回白名单页面名和输入框数量，诊断跳转失败时绝不输出输入值或完整XML。"""

    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        return {"readable": False}
    titles = {
        "欢迎",
        "Loona Deskmate",
        "邮箱登录",
        "账户注册",
        "账户验证",
        "重置密码",
        "密码设置",
        "用户协议",
        "隐私政策",
    }
    visible = [node for node in root.iter() if node.get("visible") == "true"]
    return {
        "readable": True,
        "visible_titles": sorted(
            {
                node.get("name")
                for node in visible
                if node.tag == "XCUIElementTypeStaticText" and node.get("name") in titles
            }
        ),
        "visible_text_fields": sum(node.tag == "XCUIElementTypeTextField" for node in visible),
        "visible_secure_fields": sum(
            node.tag == "XCUIElementTypeSecureTextField" for node in visible
        ),
    }


def has_visible_validation(source: str, expected: str) -> bool:
    """只匹配可见静态提示的完整文字，不把输入值、隐藏节点或局部文本当成错误证据。"""

    if not expected:
        return False
    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        return False
    return any(
        node.get("visible") == "true" and node.get("name") == expected
        for node in root.iter("XCUIElementTypeStaticText")
    )


def auth_account_unregistered(source: str) -> bool:
    """只在完整登录或重置邮箱表单中识别明确未注册提示，不推断账号被删除或环境已切换。"""

    if not isinstance(source, str):
        return False
    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        return False
    visible = [node for node in root.iter() if node.get("visible") == "true"]
    labels = {node.get("name") for node in visible if node.tag == "XCUIElementTypeStaticText"}
    buttons = {node.get("name") for node in visible if node.tag == "XCUIElementTypeButton"}
    has_email_field = any(node.tag == "XCUIElementTypeTextField" for node in visible)
    reset_form = {"重置密码", "请输入你账号的注册邮箱"} <= labels and "下一步" in buttons
    login_form = {"邮箱登录", "请输入邮箱和密码"} <= labels and "登录" in buttons
    return bool(has_email_field and (reset_form or login_form) and "该邮箱尚未注册" in labels)


def classify_login_rejection(source: str, credential_message: str) -> str | None:
    """只在完整邮箱登录表单内识别已知错密或锁定语义，返回枚举而不返回原始提示。"""

    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        return None
    visible = [node for node in root.iter() if node.get("visible") == "true"]
    labels = {node.get("name", "") for node in visible if node.tag == "XCUIElementTypeStaticText"}
    if "请输入邮箱和密码" not in labels or not any(
        node.tag == "XCUIElementTypeButton" and node.get("name") == "登录" for node in visible
    ):
        return None
    if not any(node.tag == "XCUIElementTypeSecureTextField" for node in visible):
        return None
    if any(
        any(
            word in label
            for word in ("锁定", "错误次数过多", "尝试次数过多", "频繁", "稍后再试", "分钟后")
        )
        and not any(word in label for word in ("网络", "连接", "超时", "服务器"))
        for label in labels
    ):
        return "locked"
    return "credentials_rejected" if credential_message and credential_message in labels else None


def authenticated_page_kind(source: str) -> str | None:
    """用同一快照识别认证后页面，不向登录轮询插入多次阻塞查找而漏过短暂拒绝提示。"""

    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        return None
    visible = [node for node in root.iter() if node.get("visible") == "true"]
    if any(
        node.tag == "XCUIElementTypeStaticText" and node.get("name") == "账号设置"
        for node in visible
    ):
        return "account_details"
    buttons = {node.get("name") for node in visible if node.tag == "XCUIElementTypeButton"}
    if "退出登录" in buttons:
        return "settings"
    if buttons & {"home.settings", "设置"}:
        return "home"
    labels = {node.get("name") for node in visible if node.tag == "XCUIElementTypeStaticText"}
    if labels & {"登录成功！", "登录成功", "Login Successful!", "Login Successful"} and (
        buttons & {"完成", "Done", "Complete"}
    ):
        return "permissions"
    return None


def safe_login_diagnostic(source: str) -> dict:
    """只保存页面类型、已知提示与状态布尔值，未知登录结果不得输出邮箱、密码或原始XML。"""

    summary = safe_auth_page_summary(source)
    if not summary.get("readable"):
        return summary
    root = ET.fromstring(source)
    visible = [node for node in root.iter() if node.get("visible") == "true"]
    labels = {node.get("name", "") for node in visible if node.tag == "XCUIElementTypeStaticText"}
    markers = {"home.settings", "设置", "退出登录", "账号设置", "登录成功！"}
    known = {
        "密码错误，请重试",
        "请先输入账户和密码",
        "请阅读并同意 用户协议 和 隐私政策",
        "邮箱格式不正确",
        "该邮箱尚未注册",
    }
    return {
        **summary,
        "visible_node_count": len(visible),
        "visible_alert": any(node.tag == "XCUIElementTypeAlert" for node in visible),
        "authenticated_page_markers": sorted(
            {node.get("name") for node in visible if node.get("name") in markers}
        ),
        "known_validation_messages": sorted(labels & known),
        "lock_semantics_visible": any(
            any(
                word in label for word in ("锁定", "错误次数过多", "尝试次数过多", "频繁", "分钟后")
            )
            and not any(word in label for word in ("网络", "连接", "超时", "服务器"))
            for label in labels
        ),
    }
