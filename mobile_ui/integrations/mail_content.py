from html.parser import HTMLParser


class MailVisibleText(HTMLParser):
    """只提取邮件可见文字，忽略附件外HTML的样式、脚本和属性中的数字。"""

    def __init__(self) -> None:
        """初始化可见文字列表及隐藏区块计数，不保存元素属性。"""

        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """进入脚本、样式或头部时停止收集正文，不解析URL参数。"""

        if tag in {"script", "style", "head"}:
            self.hidden += 1

    def handle_endtag(self, tag: str) -> None:
        """离开隐藏区块时恢复收集正文。"""

        if tag in {"script", "style", "head"}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data: str) -> None:
        """仅保存可见正文，不记录或打印其中的验证码。"""

        if not self.hidden:
            self.parts.append(data)
