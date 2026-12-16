from __future__ import annotations

import json
from time import monotonic

import allure
import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.core.auth_faults import TimeWindow, auth_form_stage, verification_rejection, wait_to
from mobile_ui.workflows.email_resilience import EmailResilienceWorkflow

pytestmark = [pytest.mark.ios, pytest.mark.auth, pytest.mark.global_app, pytest.mark.sensitive]


@pytest.mark.parametrize("flow_kind", ("registration", "password_reset"))
@allure.feature("验证码重发策略")
@allure.title("五分钟内重发收到相同验证码，完成注册／改密闭环")
def test_global_resend_reuses_code_within_ttl(flow_kind, request, global_email_auth_cases):
    """读取重发后的独立邮件，并在首次发码的有效期内验证同一码。"""

    policy = global_email_auth_cases["policy"]
    assert policy["resend_reuses_code_within_ttl"] is True
    context = request.getfixturevalue("email_verification_context")
    deadline = context.request_started + policy["verification_ttl_seconds"]
    context.page.wait_until_resend_available(timeout=90)
    checkpoint = context.reader.checkpoint()
    if monotonic() >= deadline:
        pytest.skip("重发准备已超出首次发码的五分钟有效期")
    context.page.request_resend()
    resent_code = context.reader.wait_for_request_code(checkpoint)
    if monotonic() >= deadline:
        pytest.skip("读取重发邮件时已超出首次发码的五分钟有效期")
    if resent_code != context.code:
        pytest.fail("五分钟内重发收到不同验证码", pytrace=False)
    context.page.submit_verification_code(resent_code)
    if monotonic() >= deadline:
        pytest.skip("提交验证码的操作已跨过首次发码的五分钟有效期")
    context.page.wait_until_password_loaded()
    EmailResilienceWorkflow(context).finish()


@pytest.mark.parametrize("flow_kind", ("registration", "password_reset"))
@pytest.mark.parametrize("side", ("before", "after"))
@pytest.mark.auth_boundary
@allure.feature("验证码秒级边界")
@allure.title("真实验证码到期前后边界，记录请求区间，跨界误差不冒充精确通过")
def test_global_code_expiry_boundary(flow_kind, side, request, global_email_auth_cases):
    """按发码上下界自然等待；只有提交全区间落在指定秒级窗口才验收。"""

    if not request.config.getoption("--auth-boundaries"):
        pytest.skip("秒级长等待边界需显式 --auth-boundaries")
    context = request.getfixturevalue("email_verification_context")
    flow = EmailResilienceWorkflow(context)
    ttl = global_email_auth_cases["policy"]["verification_ttl_seconds"]
    offset = global_email_auth_cases["resilience"]["boundary_offset_seconds"]
    origin = context.issued_window
    target = origin.earliest + ttl - offset if side == "before" else origin.latest + ttl + offset
    if monotonic() >= target:
        pytest.skip("收邮件或前置操作已越过边界计划时刻，不能使用过时样本")
    flow.prepare_stage("verification")
    # 提前定位元素，避免临界时刻额外查找耗时；命令起止仍全量计入误差。
    button = context.page.find_visible(context.page.submit_locator("verification"))
    x, y = context.page.visible_tap_point(button)
    wait_to(target, flow.heartbeat)
    start = monotonic()
    context.page.tap_coordinates(x, y)
    submitted = TimeWindow(start, monotonic())
    interval = submitted.relative_to(origin)
    allure.attach(
        json.dumps(
            {
                "boundary_seconds": ttl,
                "requested_offset_seconds": offset,
                "side": side,
                "elapsed_interval_seconds": [round(x, 3) for x in interval],
                "origin_uncertainty_seconds": round(origin.latest - origin.earliest, 3),
                "server_timestamp_available": False,
            }
        ),
        name="边界测量区间与局限",
        attachment_type=allure.attachment_type.JSON,
    )

    def outcome(_):
        """每轮一份快照区分成功与拒绝，避免先等待某一种预期结果。"""

        source = context.page.driver.page_source
        if auth_form_stage(source) == "password":
            return "accepted"
        return verification_rejection(source, global_email_auth_cases["messages"]["expired_code"])

    try:
        result = context.page.wait_until(outcome, timeout=30)
    except TimeoutException:
        result = "unrecognized"
    allure.attach(result, name="真实验证码提交结果")
    proven = submitted.proves_side(origin, ttl, side)
    # 秒级验收还要求完整误差区间位于边界前／后2秒以内，不只检查单个时间点。
    precise = proven and (interval[0] >= ttl - 2 if side == "before" else interval[1] <= ttl + 2)
    if not proven or not precise:
        pytest.skip("已记录提交结果，测量区间超出边界单侧2秒预算；需后端时间证据")
    assert result == ("accepted" if side == "before" else "invalid_code")
    if side == "after":
        assert context.page.is_verification_loaded()
        context.page.wait_until_resend_available(timeout=90)
        checkpoint = context.reader.checkpoint()
        context.page.request_resend()
        context.code = context.reader.wait_for_request_code(checkpoint)
    flow.finish()
