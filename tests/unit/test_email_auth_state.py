import json
from unittest.mock import Mock

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.data.auth_state import (
    authenticated_page_kind,
    classify_login_rejection,
    has_visible_validation,
    safe_auth_page_summary,
    safe_login_diagnostic,
)
from mobile_ui.locators.loona.auth_locators import (
    AuthCommonLocators,
    EmailLoginLocators,
    RegistrationPasswordLocators,
    RegistrationVerificationLocators,
)
from mobile_ui.pages.loona.auth_base_page import AuthBasePage


@pytest.mark.parametrize(
    "source",
    (
        "<broken",
        "<root/>",
        '<root><XCUIElementTypeStaticText visible="false" name="邮箱格式不正确"/></root>',
        '<root><XCUIElementTypeTextField visible="true" value="邮箱格式不正确"/></root>',
        '<root><XCUIElementTypeButton visible="true" name="邮箱格式不正确"/></root>',
        '<root><XCUIElementTypeStaticText visible="true" name="邮箱格式不正确，请检查"/></root>',
    ),
)
def test_auth_validation_requires_the_exact_visible_static_message(source) -> None:
    """验证隐藏提示、输入值、按钮和部分匹配都不能代替真实认证校验。"""

    assert not has_visible_validation(source, "邮箱格式不正确")


def test_auth_validation_matches_only_a_known_full_message() -> None:
    """验证完整且可见的真实提示才作为负向用例通过依据。"""

    source = '<root><XCUIElementTypeStaticText visible="true" name="邮箱格式不正确"/></root>'
    assert has_visible_validation(source, "邮箱格式不正确")
    assert not has_visible_validation(source, "")


def test_auth_stage_summary_cannot_include_private_text_or_hidden_titles() -> None:
    """验证导航诊断只保留白名单阶段及数量，不复制邮箱、密码、验证码或隐藏页面。"""

    source = (
        '<root><XCUIElementTypeStaticText visible="true" name="邮箱登录"/>'
        '<XCUIElementTypeStaticText visible="false" name="账户注册"/>'
        '<XCUIElementTypeStaticText visible="true" name="synthetic@example.test"/>'
        '<XCUIElementTypeTextField visible="true" value="735291"/>'
        '<XCUIElementTypeSecureTextField visible="true" value="synthetic-private"/></root>'
    )
    assert safe_auth_page_summary(source) == {
        "readable": True,
        "visible_titles": ["邮箱登录"],
        "visible_text_fields": 1,
        "visible_secure_fields": 1,
    }
    assert safe_auth_page_summary("<broken") == {"readable": False}


def test_unknown_login_diagnostic_keeps_only_fixed_markers_and_boolean_evidence() -> None:
    """验证登录未知态诊断不复制输入值、任意姓名、账号ID或未知错误正文。"""

    private_values = ("synthetic@example.test", "synthetic-password", "735291")
    source = (
        '<root><XCUIElementTypeStaticText visible="true" name="邮箱登录"/>'
        '<XCUIElementTypeStaticText visible="true" name="尝试次数过多，请10分钟后再试"/>'
        '<XCUIElementTypeStaticText visible="true" name="synthetic@example.test"/>'
        '<XCUIElementTypeTextField visible="true" value="735291"/>'
        '<XCUIElementTypeSecureTextField visible="true" value="synthetic-password"/>'
        '<XCUIElementTypeAlert visible="true"/>'
        '<XCUIElementTypeStaticText visible="false" name="账号设置"/></root>'
    )
    result = safe_login_diagnostic(source)
    assert result["lock_semantics_visible"] is True
    assert result["visible_alert"] is True
    assert result["authenticated_page_markers"] == []
    assert not any(value in json.dumps(result) for value in private_values)
    assert "尝试次数过多" not in json.dumps(result, ensure_ascii=False)


def test_unknown_login_diagnostic_handles_unreadable_source_without_leaking_it() -> None:
    """无法解析时只记录不可读，不把原始页面放进失败证据。"""

    assert safe_login_diagnostic("<broken") == {"readable": False}


@pytest.mark.parametrize(
    "source,expected",
    (
        ('<r><XCUIElementTypeButton visible="true" name="home.settings"/></r>', "home"),
        ('<r><XCUIElementTypeButton visible="true" name="设置"/></r>', "home"),
        ('<r><XCUIElementTypeButton visible="true" name="退出登录"/></r>', "settings"),
        ('<r><XCUIElementTypeStaticText visible="true" name="账号设置"/></r>', "account_details"),
        (
            '<r><XCUIElementTypeStaticText visible="true" name="登录成功！"/>'
            '<XCUIElementTypeButton visible="true" name="完成"/></r>',
            "permissions",
        ),
        ('<r><XCUIElementTypeButton visible="true" name="完成"/></r>', None),
        ('<r><XCUIElementTypeStaticText visible="true" name="登录成功！"/></r>', None),
        ('<r><XCUIElementTypeStaticText visible="true" name="设置"/></r>', None),
        ('<r><XCUIElementTypeButton visible="false" name="home.settings"/></r>', None),
        ("<broken", None),
    ),
)
def test_atomic_authenticated_page_detection_requires_visible_correct_element_roles(
    source, expected
) -> None:
    """验证同快照状态识别不误用隐藏节点或普通设置文字，也不借助远程隐式等待。"""

    assert authenticated_page_kind(source) == expected


def test_auth_data_does_not_trim_password_characters() -> None:
    """验证账号读取仅清理邮箱边界空白，不暗中修改密码本身的字符。"""

    from tests.auth.global_app.test_global_auth_ui import _required_value

    data = {"login": {"email": " synthetic@example.test ", "password": " Aa1-valid "}}
    assert _required_value(data, "login", "email") == "synthetic@example.test"
    assert _required_value(data, "login", "password") == " Aa1-valid "


def test_missing_validation_fails_without_disclosing_values() -> None:
    """验证错误提示未出现时明确失败，异常不包含预期值或页面中的敏感内容。"""

    page = AuthBasePage(Mock())
    page.wait_until = Mock(side_effect=TimeoutException())
    with pytest.raises(AssertionError) as error:
        page.wait_for_validation("synthetic-private@example.test")
    assert "synthetic-private" not in str(error.value)


@pytest.mark.parametrize("hittable", ("true", "1", True))
def test_auth_navigation_waits_for_hit_testing_and_ignores_hidden_matches(hittable) -> None:
    """验证导航只点击唯一真实可交互按钮，隐藏的历史页面匹配不参与点击。"""

    hidden, target = Mock(), Mock()
    hidden.is_displayed.return_value = False
    target.is_displayed.return_value = True
    target.is_enabled.return_value = True
    target.get_attribute.return_value = hittable
    page = AuthBasePage(Mock())
    page.driver.find_elements.return_value = [hidden, target]
    page.tap_auth_navigation(AuthCommonLocators.BACK_BUTTON, timeout=0.01)
    target.click.assert_called_once()
    hidden.click.assert_not_called()


def test_auth_navigation_does_not_click_an_obscured_button() -> None:
    """验证可见且启用但被遮挡的按钮不能被当成可点击，也不会盲目再次点击。"""

    target = Mock()
    target.is_displayed.return_value = True
    target.is_enabled.return_value = True
    target.get_attribute.return_value = "false"
    page = AuthBasePage(Mock())
    page.driver.find_elements.return_value = [target]
    with pytest.raises(TimeoutException):
        page.tap_auth_navigation(AuthCommonLocators.BACK_BUTTON, timeout=0.01)
    target.click.assert_not_called()


def test_auth_navigation_rejects_multiple_hittable_matches() -> None:
    """验证多处可交互同名导航时立即暴露定位歧义，不任取首项继续执行。"""

    targets = [Mock(), Mock()]
    for target in targets:
        target.is_displayed.return_value = True
        target.is_enabled.return_value = True
        target.get_attribute.return_value = "true"
    page = AuthBasePage(Mock())
    page.driver.find_elements.return_value = targets
    with pytest.raises(AssertionError, match="多个"):
        page.tap_auth_navigation(AuthCommonLocators.BACK_BUTTON)
    for target in targets:
        target.click.assert_not_called()


def test_verification_locator_does_not_disappear_after_a_code_is_entered() -> None:
    """验证验证码框不依赖会被输入内容覆盖的placeholder，便于错码后继续恢复。"""

    assert "value" not in RegistrationVerificationLocators.CODE_INPUT[1]


@pytest.mark.parametrize(
    "locator",
    (
        AuthCommonLocators.EMAIL_INPUT,
        EmailLoginLocators.PASSWORD_INPUT,
        RegistrationPasswordLocators.PASSWORD_INPUT,
    ),
)
def test_auth_input_locators_exclude_hidden_previous_pages(locator) -> None:
    """验证返回协议或切换认证步骤后不再按索引匹配隐藏旧页面的输入框。"""

    assert "@visible='true'" in locator[1]


@pytest.mark.parametrize(
    "text,expected",
    (
        ("密码错误，请重试", "credentials_rejected"),
        ("尝试次数过多，请10分钟后再试", "locked"),
        ("网络连接失败", None),
        ("网络错误，请稍后再试", None),
        ("服务器超时，请10分钟后再试", None),
        ("错误次数为1", None),
        ("尝试次数为4", None),
    ),
)
def test_lock_rejection_requires_the_email_login_form(text, expected) -> None:
    """验证错密和锁定只在完整邮箱表单内识别，网络异常不能冒充账号锁定。"""

    source = (
        '<root><XCUIElementTypeStaticText visible="true" name="请输入邮箱和密码"/>'
        '<XCUIElementTypeSecureTextField visible="true"/>'
        '<XCUIElementTypeButton visible="true" name="登录"/>'
        f'<XCUIElementTypeStaticText visible="true" name="{text}"/></root>'
    )
    assert classify_login_rejection(source, "密码错误，请重试") == expected
    assert (
        classify_login_rejection(
            source.replace('name="登录"', 'name="其他按钮"'), "密码错误，请重试"
        )
        is None
    )
