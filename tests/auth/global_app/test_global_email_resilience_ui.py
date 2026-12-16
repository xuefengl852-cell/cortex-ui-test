from __future__ import annotations

import json
from contextlib import contextmanager
from time import monotonic

import allure
import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.core.auth_banner import (
    network_feedback_visible,
    prepare_auth_recognition,
    sample_network_feedback,
)
from mobile_ui.core.auth_faults import (
    FaultInjectionUnavailable,
    auth_form_stage,
    network_failure_category,
    verification_rejection,
)
from mobile_ui.core.wifi_outage import network_fault
from mobile_ui.workflows.email_resilience import EmailResilienceWorkflow

pytestmark = [pytest.mark.ios, pytest.mark.auth, pytest.mark.global_app, pytest.mark.sensitive]


@contextmanager
def fault_body_evidence(node):
    """故障期间失败先保存私有现场，再恢复网络；采集失败不能覆盖原业务异常。"""
    try:
        yield
    except Exception:
        try:
            from tests.hooks.network_evidence_hooks import capture_network_failure

            capture_network_failure(node, "fault_body_before_restoration")
        except Exception:
            pass
        raise


@pytest.fixture()
def defer_email_verification(auth_stage):
    """邮箱阶段不提前发码，其余阶段保持独立本轮验证码上下文。"""

    return auth_stage == "email"


@pytest.mark.parametrize("flow_kind", ("registration", "password_reset"))
@pytest.mark.parametrize("auth_stage", ("email", "verification", "password"))
@pytest.mark.parametrize("interruption", ("background", "terminate"))
@allure.feature("邮箱认证异常恢复")
@allure.title("注册／改密三个阶段切后台或杀进程后，可安全继续并恢复基线")
def test_global_auth_interruption_and_recovery(
    flow_kind,
    auth_stage,
    interruption,
    request,
    global_email_auth_cases,
):
    """六个阶段分别真实中断；不允许未验证直达密码页或未提交密码产生登录态。"""

    print(f"AUTH_CASE_BEGIN:{interruption}:{auth_stage}:{flow_kind}", flush=True)
    context = request.getfixturevalue("email_verification_context")
    flow = EmailResilienceWorkflow(context)
    flow.prepare_stage(auth_stage)
    flow.interrupt(interruption, global_email_auth_cases["resilience"]["background_seconds"])
    flow.resume_without_bypass(auth_stage)
    flow.finish()
    print("AUTH_CASE_BODY_VERIFIED_TEARDOWN_PENDING", flush=True)


@pytest.mark.parametrize("flow_kind", ("registration", "password_reset"))
@pytest.mark.parametrize("auth_stage", ("email", "verification", "password"))
@allure.feature("邮箱认证重复提交")
@allure.title("注册／改密三个阶段连续双击提交，UI单一落点且账号可恢复")
def test_global_auth_double_submit_and_recovery(flow_kind, auth_stage, request):
    """用一次原生双击触发连续点击；核验UI及身份，不声称已证明后端请求数为一。"""

    print(f"AUTH_CASE_BEGIN:double_submit:{auth_stage}:{flow_kind}", flush=True)
    context = request.getfixturevalue("email_verification_context")
    flow = EmailResilienceWorkflow(context)
    if auth_stage == "email":
        context.issue_code(double=True)
        assert context.page.is_verification_loaded()
    elif auth_stage == "verification":
        flow.prepare_stage(auth_stage)
        value = context.page.value_of(context.page.verification_input_locator()) or ""
        if "".join(value.split()) != context.code:
            raise AssertionError("验证码输入回读不一致，未双击提交")
        flow.submit_current(auth_stage, double=True)
        try:
            context.page.wait_until_password_loaded()
        except TimeoutException:
            source = context.page.driver.page_source
            allure.attach(
                json.dumps(
                    {
                        "stage": auth_form_stage(source),
                        "rejection": verification_rejection(source, "验证码已失效，请重新发送"),
                    },
                    ensure_ascii=False,
                ),
                name="双击验证码提交后的页面状态",
                attachment_type=allure.attachment_type.JSON,
            )
            raise
    else:
        flow.prepare_stage(auth_stage)
    flow.finish(double_password=auth_stage == "password")
    print("AUTH_CASE_BODY_VERIFIED_TEARDOWN_PENDING", flush=True)


@pytest.mark.parametrize("flow_kind", ("registration", "password_reset"))
@pytest.mark.parametrize("auth_stage", ("email", "verification", "password"))
@allure.feature("邮箱真实断网恢复")
@allure.title("真实网络故障后显示失败反馈，恢复网络后完成同一业务链路并恢复账号")
def test_global_auth_network_timeout_and_recovery(
    flow_kind,
    auth_stage,
    request,
    driver,
    global_email_auth_cases,
    timeout_only=False,
):
    """先检查实际注入能力，缺失则不发邮件；无明确错误不能只凭页面没跳转判通过。"""

    print(f"AUTH_CASE_BEGIN:network:{auth_stage}:{flow_kind}", flush=True)
    prepare_auth_recognition()
    fault = network_fault(driver, timeout_only=timeout_only)
    try:
        fault.preflight()
    except FaultInjectionUnavailable as error:
        pytest.skip(str(error))
    context = request.getfixturevalue("email_verification_context")
    flow = EmailResilienceWorkflow(context)
    flow.prepare_stage(auth_stage)
    password = ""
    if auth_stage == "password":
        # 写入义务后才允许网络中断下提交；任何未知结果由外层夹具恢复。
        import secrets

        password = "Aa1" + secrets.token_hex(6)
        context.page.enter_password_pair(password, password)
        flow.record_password_submission(password)
    with fault.active(), fault_body_evidence(request.node):
        flow.prepare_inputs_after_fault(auth_stage, password)
        started = monotonic()

        def failure_feedback(_):
            """只返回已观察的有限错误类型，显式超时不使用通用请求失败替代。"""
            visual = network_feedback_visible(driver)
            if visual in {"network", "timeout"}:
                return visual
            return network_failure_category(
                driver.page_source,
                request_failed=visual == "request_failed",
                timeout_only=timeout_only,
            )

        previous = driver.get_settings()
        driver.update_settings({"animationCoolOffTimeout": 0})
        try:
            flow.submit_current(auth_stage)
            category = sample_network_feedback(driver)
            if category == "request_failed" and timeout_only:
                category = None
            if not category:
                category = context.page.wait_until(
                    failure_feedback,
                    timeout=global_email_auth_cases["resilience"][
                        "network_failure_observation_seconds"
                    ],
                )
        finally:
            driver.update_settings(
                {
                    "animationCoolOffTimeout": previous.get("animationCoolOffTimeout", 2),
                }
            )
        assert category in {"network", "timeout", "request_failed"}, "未观察到失败反馈"
        assert flow.stage() == auth_stage, "网络失败后页面意外越过当前认证阶段"
        allure.attach(
            json.dumps(
                {
                    "injection": fault.description,
                    "failure_kind": category,
                    "observed_seconds": round(monotonic() - started, 2),
                }
            ),
            name="实际网络故障与可见失败反馈",
            attachment_type=allure.attachment_type.JSON,
        )
    # 请求可能到达服务端但应答丢失，必须重用同一候选密码，不覆盖成另一个未知候选。
    flow.finish(password=password or None)
    if timeout_only and category != "timeout":
        pytest.skip("已验证网络失败恢复，但未观察到明确超时分支；需可控超时故障环境")
    print("AUTH_NETWORK_BODY_VERIFIED_TEARDOWN_PENDING", flush=True)


@pytest.mark.parametrize("flow_kind", ("registration", "password_reset"))
@pytest.mark.parametrize("auth_stage", ("email", "verification", "password"))
@allure.feature("邮箱明确超时恢复")
@allure.title("注册／改密三个阶段明确出现超时后可恢复，普通网络错误不能替代")
def test_global_auth_explicit_timeout_and_recovery(
    flow_kind,
    auth_stage,
    request,
    driver,
    global_email_auth_cases,
):
    """复用故障及恢复保护，但必须捕获明确超时；只有普通网络失败则保持未验收。"""

    test_global_auth_network_timeout_and_recovery(
        flow_kind,
        auth_stage,
        request,
        driver,
        global_email_auth_cases,
        timeout_only=True,
    )
