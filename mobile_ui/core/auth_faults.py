from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from time import monotonic, sleep
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from mobile_ui.data.auth_state import authenticated_page_kind


class FaultInjectionUnavailable(RuntimeError):
    """真实故障注入条件不满足，调用方应记录受阻，不能用模拟成功代替真机验收。"""


class FaultRestorationError(RuntimeError):
    """故障注入恢复失败，必须停止后续认证并先恢复设备网络。"""


@dataclass(frozen=True)
class TimeWindow:
    """用单调时钟保存操作的上下界，不把UI命令返回时刻伪装成后端生效时间。"""

    earliest: float
    latest: float

    def relative_to(self, origin: TimeWindow) -> tuple[float, float]:
        """计算两个真实事件区间的最小／最大间隔，保留网络和驱动造成的不确定性。"""

        if self.latest < self.earliest or origin.latest < origin.earliest:
            raise ValueError("时间区间上下界无效")
        return self.earliest - origin.latest, self.latest - origin.earliest

    def proves_side(self, origin: TimeWindow, boundary: float, side: str) -> bool:
        """只有整个测量区间严格落在到期前／后才接受边界证据，跨界不得记通过。"""

        lower, upper = self.relative_to(origin)
        if side == "before":
            return upper < boundary
        if side == "after":
            return lower >= boundary
        raise ValueError("未知边界方向")


def wait_to(deadline: float, heartbeat: Callable[[], None]) -> None:
    """自然等待且每20秒保活，不修改系统时间、不刷请求，并输出不含账号的进度。"""

    progress = monotonic() + 60
    while monotonic() < deadline:
        sleep(min(20, max(0, deadline - monotonic())))
        heartbeat()
        if monotonic() >= progress:
            print(
                f"AUTH_NATURAL_WAIT_REMAINING:{max(0, round(deadline - monotonic()))}s", flush=True
            )
            progress = monotonic() + 60


def verification_rejection(source: str, invalid_message: str) -> str | None:
    """只在验证码表单内识别可见的错码、限流、网络／超时语义，不记录页面原文。"""

    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        return None
    visible = [node for node in root.iter() if node.get("visible") == "true"]
    if not any(
        node.tag == "XCUIElementTypeButton" and node.get("name") == "验证" for node in visible
    ):
        return None
    return known_failure(source, invalid_message)


def known_failure(source: str, invalid_message: str = "") -> str | None:
    """仅返回有限分类；网络错误不能误计为认证限流，输入框和隐藏提示不参与判断。"""

    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        return None
    labels = {
        node.get("name", "")
        for node in root.iter("XCUIElementTypeStaticText")
        if node.get("visible") == "true"
    }
    for label in labels:
        if any(word in label for word in ("超时", "timed out", "timeout")):
            return "timeout"
        if any(word in label for word in ("网络", "连接失败", "无法连接", "network", "offline")):
            return "network"
    if any(
        any(word in label for word in ("锁定", "次数过多", "频繁", "稍后再试", "分钟后"))
        for label in labels
    ):
        return "rate_limited"
    return "invalid_code" if invalid_message and invalid_message in labels else None


def network_failure_category(
    source: str, *, request_failed: bool = False, timeout_only: bool = False
) -> str | None:
    """真实故障下区分网络、明确超时与通用失败；通用条不得作为超时验收证据。"""
    category = known_failure(source)
    if category in {"network", "timeout"}:
        return category
    return "request_failed" if request_failed and not timeout_only else None


def auth_form_stage(source: str) -> str:
    """用同一快照判断认证阶段，避免串行等待不存在的控件漏过瞬时校验提示。"""

    if authenticated_page_kind(source):
        return "authenticated"
    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        return "unknown"
    visible = [node for node in root.iter() if node.get("visible") == "true"]
    labels = {node.get("name") for node in visible if node.tag == "XCUIElementTypeStaticText"}
    buttons = {node.get("name") for node in visible if node.tag == "XCUIElementTypeButton"}
    secure = sum(node.tag == "XCUIElementTypeSecureTextField" for node in visible)
    fields = sum(node.tag == "XCUIElementTypeTextField" for node in visible)
    if "密码设置" in labels and secure == 2 and "确认" in buttons:
        return "password"
    if fields == 1 and "验证" in buttons and labels & {"账户验证", "重置密码"}:
        return "verification"
    if fields == 1 and "下一步" in buttons and labels & {"账户注册", "重置密码"}:
        return "email"
    if "请输入邮箱和密码" in labels and "登录" in buttons and secure == 1:
        return "login"
    if "欢迎" in labels and "使用电子邮箱登录" in buttons:
        return "welcome"
    return "unknown"


class NetworkBlackhole:
    """通过设备实际100%丢包配置注入请求无响应，不触碰Wi-Fi／蜂窝或宿主机网络。"""

    description = "device condition: 100% packet loss; independent USB control"

    def __init__(self, driver) -> None:
        """仅持有当前会话；不新建代理、不安装证书，也不修改全局设备网络配置。"""

        self.driver = driver
        self.condition_id = ""
        self.profile_id = ""

    def preflight(self) -> None:
        """从当前真机列出的配置选择100%丢包，已有条件或能力缺失均拒绝覆盖。"""

        capabilities = getattr(self.driver, "capabilities", {})
        if isinstance(capabilities, dict):
            url = capabilities.get("webDriverAgentUrl") or capabilities.get(
                "appium:webDriverAgentUrl"
            )
            if url and urlsplit(url).hostname not in {"localhost", "127.0.0.1", "::1"}:
                raise FaultInjectionUnavailable("当前 WDA 通过网络直连，丢包测试需要独立控制链路")
        try:
            conditions = self.driver.execute_script("mobile: listConditionInducers")
        except Exception:
            raise FaultInjectionUnavailable(
                "真机网络条件接口不可用，需要RemoteXPC／网络故障环境"
            ) from None
        if not isinstance(conditions, list):
            raise FaultInjectionUnavailable("真机未返回可校验的网络条件清单")
        if any(item.get("isActive") for item in conditions):
            raise FaultInjectionUnavailable("设备已有激活条件，禁止覆盖用户当前环境")
        for item in conditions:
            if item.get("identifier") != "SlowNetworkCondition":
                continue
            for profile in item.get("profiles", []):
                if profile.get("identifier") == "SlowNetwork100PctLoss":
                    self.condition_id, self.profile_id = item["identifier"], profile["identifier"]
                    return
        raise FaultInjectionUnavailable("当前设备未提供100%丢包配置，不能假装断网")

    @contextmanager
    def active(self) -> Iterator[None]:
        """启用实际丢包后执行请求，任何异常都恢复；恢复失败以专用错误中止后续UI。"""

        self.preflight()
        attempted = False
        try:
            attempted = True
            enabled = self.driver.execute_script(
                "mobile: enableConditionInducer",
                {"conditionID": self.condition_id, "profileID": self.profile_id},
            )
            if enabled is not True:
                raise FaultInjectionUnavailable("网络条件未明确启用，故障测试受阻")
            yield
        finally:
            if attempted:
                try:
                    restored = self.driver.execute_script("mobile: disableConditionInducer")
                    if restored is not True:
                        raise FaultRestorationError("网络条件未明确恢复，停止后续认证")
                except FaultRestorationError:
                    raise
                except Exception:
                    raise FaultRestorationError("无法确认设备网络恢复，停止后续认证") from None
