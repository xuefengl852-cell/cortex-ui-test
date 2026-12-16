from unittest.mock import Mock, patch

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.data.auth_state import auth_account_unregistered, safe_login_diagnostic
from mobile_ui.pages.loona.auth_base_page import UnregisteredEmailAccount
from mobile_ui.pages.loona.password_reset_page import PasswordResetPage
from mobile_ui.workflows.email_session import EmailSessionWorkflow
from mobile_ui.workflows.password_reset import PasswordResetRecoveryError, PasswordResetWorkflow


def _source(kind: str = "reset", message_type: str = "StaticText", visible: str = "true") -> str:
    """构造不含真实账号的认证快照，覆盖完整表单与提示的元素角色。"""

    title, description, button = (
        ("重置密码", "请输入你账号的注册邮箱", "下一步")
        if kind == "reset"
        else ("邮箱登录", "请输入邮箱和密码", "登录")
    )
    return (
        f'<r><XCUIElementTypeStaticText visible="true" name="{title}"/>'
        f'<XCUIElementTypeStaticText visible="true" name="{description}"/>'
        f'<XCUIElementTypeButton visible="true" name="{button}"/>'
        '<XCUIElementTypeTextField visible="true" value="synthetic@example.test"/>'
        f'<XCUIElementType{message_type} visible="{visible}" name="该邮箱尚未注册"/></r>'
    )


@pytest.mark.parametrize("kind", ("reset", "login"))
def test_explicit_unregistered_rejection_requires_the_matching_auth_form(kind) -> None:
    """登录和重置邮箱页中的完整可见提示才算未注册证据。"""

    assert auth_account_unregistered(_source(kind))


@pytest.mark.parametrize(
    "source",
    (
        None,
        Mock(),
        "<broken",
        '<r><XCUIElementTypeStaticText visible="true" name="该邮箱尚未注册"/></r>',
        _source(message_type="TextField"),
        _source(message_type="Button"),
        _source(visible="false"),
        _source().replace('name="重置密码"', 'name="其他页面"'),
        _source().replace("该邮箱尚未注册", "该邮箱尚未注册，请检查"),
    ),
)
def test_unregistered_detection_rejects_hidden_partial_or_out_of_context_messages(source) -> None:
    """隐藏提示、输入内容、部分匹配或非认证页不能误判为账号不存在。"""

    assert not auth_account_unregistered(source)


def test_safe_diagnostic_exposes_the_known_message_without_the_test_email() -> None:
    """诊断只新增固定提示白名单，不输出邮箱或原始快照。"""

    diagnostic = safe_login_diagnostic(_source("login"))
    assert "该邮箱尚未注册" in diagnostic["known_validation_messages"]
    assert "synthetic@example.test" not in str(diagnostic)


def test_reset_wait_stops_on_unregistered_without_waiting_for_missing_controls() -> None:
    """重置邮箱被明确拒绝时立即失败，不能继续阻塞查找验证码控件。"""

    driver = Mock()
    driver.page_source = _source()
    page = PasswordResetPage(driver)
    page.find_visible = Mock()
    with pytest.raises(UnregisteredEmailAccount) as error:
        page.wait_until_verification_loaded(timeout=0.01)
    page.find_visible.assert_not_called()
    assert "synthetic@example.test" not in str(error.value)


def test_reset_verification_success_still_requires_all_original_controls() -> None:
    """合法验证码阶段仍检查描述、输入框和验证按钮，不放宽成功断言。"""

    driver = Mock()
    driver.page_source = (
        '<r><XCUIElementTypeStaticText visible="true" name="重置密码"/>'
        '<XCUIElementTypeButton visible="true" name="验证"/>'
        '<XCUIElementTypeTextField visible="true"/></r>'
    )
    page = PasswordResetPage(driver)
    page.find_visible = Mock()
    assert page.wait_until_verification_loaded(timeout=0.01) is page
    assert page.find_visible.call_count == 3


def test_registration_verification_page_cannot_satisfy_the_reset_page_wait() -> None:
    """注册与改密共用验证控件时，必须核验重置标题，防止跨流程假通过。"""

    driver = Mock()
    driver.page_source = (
        '<r><XCUIElementTypeStaticText visible="true" name="账户验证"/>'
        '<XCUIElementTypeButton visible="true" name="验证"/>'
        '<XCUIElementTypeTextField visible="true"/></r>'
    )
    page = PasswordResetPage(driver)
    page.find_visible = Mock()
    with pytest.raises(TimeoutException):
        page.wait_until_verification_loaded(timeout=0.01)
    page.find_visible.assert_not_called()


@pytest.mark.parametrize("title_visible", (True, False))
def test_login_stops_on_unregistered_before_reading_identity(title_visible: bool) -> None:
    """登录提交后即使标题被遮挡，明确未注册也不读取旧登录身份或创建账号。"""

    flow = object.__new__(EmailSessionWorkflow)
    flow.home, flow.login, flow.driver = Mock(), Mock(), Mock()
    source = _source("login")
    if not title_visible:
        source = source.replace('visible="true" name="邮箱登录"', 'visible="false" name="邮箱登录"')
    flow.driver.page_source = source
    flow.login.wait_until_loaded.return_value = flow.login
    flow.login.wait_until.side_effect = lambda condition, timeout: condition(None)
    flow.identity = Mock()
    with pytest.raises(UnregisteredEmailAccount):
        flow.sign_in("synthetic@example.test", "synthetic-password")
    flow.identity.assert_not_called()


def test_unregistered_cannot_be_accepted_as_password_lockout_evidence() -> None:
    """账号未注册与密码锁定不同，不能把该提示算成锁定测试成功。"""

    flow = object.__new__(EmailSessionWorkflow)
    flow.driver = Mock()
    flow.driver.page_source = _source("login")
    with pytest.raises(UnregisteredEmailAccount):
        flow.login_outcome("密码错误，请重试", "synthetic-id")


def test_pending_recovery_retains_journal_when_current_environment_reports_unregistered() -> None:
    """恢复发现未注册时保留钥匙串义务，并明确要求确认环境而非重试密码。"""

    flow = object.__new__(PasswordResetWorkflow)
    flow.reset_password = Mock(side_effect=UnregisteredEmailAccount("synthetic"))
    flow.verify_password_login = Mock()
    with (
        patch(
            "mobile_ui.workflows.password_reset.read_keychain_secret",
            side_effect=["pending", "original"],
        ),
        patch("mobile_ui.workflows.password_reset.delete_keychain_secret") as remove,
    ):
        with pytest.raises(PasswordResetRecoveryError, match="尚未注册"):
            flow.recover_pending("synthetic@example.test", "synthetic-service")
        remove.assert_not_called()
        flow.verify_password_login.assert_not_called()
