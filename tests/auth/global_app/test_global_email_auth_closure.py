from __future__ import annotations

import json
import secrets
from time import monotonic, sleep

import allure
import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.core.auth_faults import auth_form_stage, verification_rejection
from mobile_ui.data.email_auth_policy import password_length_for_case
from mobile_ui.integrations.keychain import write_keychain_secret

pytestmark = [pytest.mark.ios, pytest.mark.auth, pytest.mark.global_app, pytest.mark.sensitive]


def required_message(data: dict, name: str, flow_kind: str | None = None) -> str:
    """优先使用已走查的流程专用提示，未配置时继承公共值，缺失预期明确未验收。"""

    value = (
        data.get("messages_by_flow", {})
        .get(flow_kind, {})
        .get(name, data.get("messages", {}).get(name))
    )
    if not value:
        pytest.skip(f"尚缺产品规则或真机提示：messages.{name}")
    return str(value)


def resend_and_accept(context) -> None:
    """正常等待冷却后只重发一次，以新游标取新邮件并进入密码表单。"""

    context.page.wait_until_resend_available()
    checkpoint = context.reader.checkpoint()
    context.page.request_resend()
    code = context.reader.wait_for_request_code(checkpoint)
    context.page.submit_verification_code(code)
    context.page.wait_until_password_loaded()


@pytest.mark.parametrize("missing", ("both", "email", "password"))
@allure.feature("邮箱认证异常与恢复")
@allure.title("登录缺少必填字段时有明确提示，且不会进入登录态")
def test_global_login_missing_required_fields(
    missing, global_auth_home_page, email_login_page, global_email_auth_cases
):
    """分别校验两项为空、缺少邮箱和缺少密码，不使用真实账号制造失败登录。"""

    global_auth_home_page.tap_email_login()
    page = email_login_page.wait_until_loaded()
    page.enter_email("synthetic@example.invalid" if missing == "password" else "")
    page.enter_password("synthetic-only" if missing == "email" else "")
    page.hide_keyboard()
    page.set_agreement(True)
    page.submit()
    page.wait_for_validation(required_message(global_email_auth_cases, "credentials_required"))
    assert page.wait_until_loaded().is_loaded()


@allure.feature("邮箱认证异常与恢复")
@allure.title("重复注册已有测试邮箱被明确拒绝，不修改已有账号")
def test_global_duplicate_registration_is_rejected(
    global_auth_home_page,
    email_login_page,
    registration_page,
    global_auth_data,
    global_email_auth_cases,
):
    """使用已注册登录账号验证重复邮箱提示，不注销、改密或覆盖其资料。"""

    expected = required_message(global_email_auth_cases, "duplicate_account")
    global_auth_home_page.tap_email_login()
    email_login_page.wait_until_loaded().open_registration()
    registration_page.wait_until_loaded().submit_email(global_auth_data["login"]["email"])
    registration_page.wait_for_validation(expected)
    assert registration_page.wait_until_loaded().is_loaded()


@pytest.mark.parametrize("flow_kind", ("registration", "password_reset"))
@allure.feature("邮箱验证码")
@allure.title("验证码冷却后正常重发，使用本轮新邮件进入密码设置")
def test_global_verification_resend_and_accept(flow_kind, request, global_email_auth_cases):
    """独立验证初始冷却、等待重发、新邮箱游标和新码成功，不使用历史邮件。"""

    context = request.getfixturevalue("email_verification_context")
    assert context.cooldown_observed, "未观察到初次发码后的重发冷却"
    context.page.wait_until_resend_available(timeout=90)
    elapsed = monotonic() - context.request_started
    resend_and_accept(context)
    expected = global_email_auth_cases["policy"]["resend_cooldown_seconds"]
    assert elapsed >= expected - 2, f"重发按钮约{elapsed:.1f}秒已可用，短于预期{expected}秒"


@pytest.mark.parametrize("flow_kind", ("registration", "password_reset"))
@allure.feature("邮箱验证码")
@allure.title("错误验证码被明确拒绝，正常重发后可继续")
def test_global_incorrect_code_then_recover(flow_kind, request, global_email_auth_cases):
    """只修改本轮真实码的一位提交一次，保证不是碰巧有效的固定数字或循环猜码。"""

    expected = required_message(global_email_auth_cases, "invalid_code")
    context = request.getfixturevalue("email_verification_context")
    wrong = str((int(context.code[0]) + 1) % 10) + context.code[1:]
    context.page.submit_verification_code(wrong)
    context.page.wait_for_validation(expected)
    assert context.page.is_verification_loaded()
    resend_and_accept(context)


@pytest.mark.parametrize("flow_kind", ("registration", "password_reset"))
@allure.feature("邮箱密码设置")
@allure.title("密码必填、长度和两次不一致均被拒绝，账号最终恢复")
def test_global_password_form_validation_and_restore(flow_kind, request, global_email_auth_cases):
    """在同一合法验证码会话验证密码表单，可能改变密码的操作之前即登记恢复义务。"""

    messages = {
        key: required_message(global_email_auth_cases, key, flow_kind)
        for key in (
            "password_required",
            "password_confirmation_required",
            "password_length",
            "password_mismatch",
        )
    }
    context = request.getfixturevalue("email_verification_context")
    context.page.submit_verification_code(context.code)
    context.page.wait_until_password_loaded()
    policy = global_email_auth_cases["policy"]
    minimum = password_length_for_case(policy, "minimum")
    maximum = password_length_for_case(policy, "maximum")
    typical = password_length_for_case(policy, "typical")
    valid = "Aa1" + "x" * (typical - 3)
    short = ("Aa1" + "x" * minimum)[: minimum - 1]
    long = "Aa1" + "x" * (maximum - 2)
    cases = (
        ("两项为空", "", "", "password_required"),
        ("确认密码为空", valid, "", "password_confirmation_required"),
        ("密码为空但确认值不为空", "", valid, "password_required"),
        (f"{minimum - 1}位密码", short, short, "password_length"),
        (f"{maximum + 1}位密码", long, long, "password_length"),
        ("两次不一致", valid, valid[:-1] + "y", "password_mismatch"),
    )
    for title, password, confirmation, message in cases:
        with allure.step(title):
            if flow_kind == "registration":
                context.registration_flow.register_submission(
                    context.email, password, context.guard
                )
            else:
                write_keychain_secret(
                    f"{context.original_service}-pending-reset",
                    context.email,
                    json.dumps({"candidate": password}),
                )
            context.page.enter_password_pair(password, confirmation)
            context.page.confirm_password_form()
            if flow_kind == "registration":
                context.registration_flow.assert_submission_rejected(
                    context.email, messages[message], context.guard
                )
            else:
                context.page.wait_for_validation(messages[message])
                context.page.wait_until_password_loaded()
                assert not context.session.account.is_logged_in()
    context.password_rejections_proven = True


@pytest.mark.parametrize("flow_kind", ("registration", "password_reset"))
@allure.feature("邮箱验证码")
@allure.title("真实验证码到期后被拒绝，重新获取后恢复")
def test_global_real_code_expires_then_recover(flow_kind, request, global_email_auth_cases):
    """等待真实有效期后提交真实旧码；缺少有效期或准确提示时明确未验收，不用错码冒充过期。"""

    ttl = global_email_auth_cases.get("policy", {}).get("verification_ttl_seconds")
    expected = required_message(global_email_auth_cases, "expired_code")
    if not isinstance(ttl, int) or isinstance(ttl, bool) or ttl <= 0:
        pytest.skip("尚缺验证码有效期 verification_ttl_seconds")
    context = request.getfixturevalue("email_verification_context")
    # 从发码页确认时刻计时，不能再从延迟收邮件结束后额外等待一整个有效期。
    deadline = context.verification_loaded_at + ttl + 2
    print(f"AUTH_CODE_EXPIRY_NATURAL_WAIT_STARTED:{ttl}s", flush=True)
    progress_at = monotonic()
    while monotonic() < deadline:
        sleep(min(30, max(0, deadline - monotonic())))
        assert context.page.active_bundle_id() == context.session.bundle_id
        if monotonic() >= progress_at + 60:
            print(
                f"AUTH_CODE_EXPIRY_WAIT_REMAINING:{max(0, round(deadline - monotonic()))}s",
                flush=True,
            )
            progress_at = monotonic()
    context.page.submit_verification_code(context.code)

    def outcome(_) -> str | None:
        """区分旧码被接受、明确过期拒绝及网络等其他已识别结果。"""

        source = context.page.driver.page_source
        if auth_form_stage(source) == "password":
            return "accepted"
        return verification_rejection(source, expected)

    try:
        result = context.page.wait_until(outcome, timeout=30)
    except TimeoutException:
        allure.attach(auth_form_stage(context.page.driver.page_source), name="提交旧码后的阶段")
        raise AssertionError("自然到期后未观察到明确验证码结果") from None
    allure.attach(result, name="自然到期后实际验证码结果")
    assert result != "accepted", f"自然等待 {ttl} 秒后旧验证码仍被接受"
    assert result == "invalid_code", f"自然到期后未收到预期拒绝，实际分类为 {result}"
    assert context.page.is_verification_loaded()
    resend_and_accept(context)
    print("AUTH_CODE_EXPIRED_AND_FRESH_REQUEST_ACCEPTED", flush=True)


@allure.feature("邮箱登录")
@allure.title("错误密码只提交一次，明确拒绝后使用正确密码恢复登录")
def test_global_incorrect_password_then_success(
    request,
    global_email_auth_cases,
    global_auth_data,
    global_auth_home_page,
    email_login_page,
    settings,
):
    """对专用登录账号仅发起一次失败尝试，随后核验正确登录；不循环尝试密码。"""

    from mobile_ui.workflows.email_session import EmailSessionWorkflow

    expected = required_message(global_email_auth_cases, "credentials_rejected")
    data = global_auth_data["login"]
    wrong = "Bad1" + secrets.token_hex(6)
    assert wrong != data["password"]
    global_auth_home_page.tap_email_login()
    page = email_login_page.wait_until_loaded()
    page.login(data["email"], wrong)
    page.wait_for_validation(expected)
    assert page.wait_until_loaded().is_loaded()
    EmailSessionWorkflow(page.driver, settings.ios.bundle_id).sign_in(
        data["email"], data["password"]
    )
