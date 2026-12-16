from __future__ import annotations

import json
import secrets
from time import monotonic

import allure
import pytest

from mobile_ui.core.auth_faults import TimeWindow, wait_to
from mobile_ui.data.auth_state import classify_login_rejection
from mobile_ui.locators.loona.auth_locators import EmailLoginLocators
from mobile_ui.workflows.email_registration import EmailRegistrationWorkflow
from mobile_ui.workflows.email_session import EmailSessionWorkflow

pytestmark = [
    pytest.mark.ios,
    pytest.mark.auth,
    pytest.mark.global_app,
    pytest.mark.sensitive,
    pytest.mark.auth_boundary,
]


@pytest.mark.parametrize("side", ("before", "after"))
@allure.feature("邮箱锁定秒级边界")
@allure.title("独占账号分别验证锁定到期前或后，量化误差并自然解锁注销")
def test_global_lock_expiry_before_after_boundary(
    side,
    request,
    global_auth_data,
    global_email_auth_cases,
    global_auth_home_page,
    global_verification_code_reader,
    registration_cleanup_guard,
    settings,
):
    """每个边界使用独立新账号，避免599秒探测后的重新导航必然错过601秒窗口。"""

    if not (
        request.config.getoption("--auth-boundaries") and request.config.getoption("--auth-lockout")
    ):
        pytest.skip("锁定秒级边界需显式 --auth-boundaries --auth-lockout")
    email = global_auth_data["registration"]["email"]
    if any(
        email.casefold() == global_auth_data[key]["email"].casefold()
        for key in ("login", "password_reset")
    ):
        pytest.fail("锁定边界只允许独占临时邮箱", pytrace=False)
    session = EmailSessionWorkflow(global_auth_home_page.driver, settings.ios.bundle_id)
    registration = EmailRegistrationWorkflow(session, global_verification_code_reader)
    password = "Aa1" + secrets.token_hex(6)
    wrong = password[:-1] + ("x" if password[-1] != "x" else "y")
    registration.run_round_trip(email, password, registration_cleanup_guard)
    expected = session.identity()
    message = global_email_auth_cases["messages"]["credentials_rejected"]
    seconds = global_email_auth_cases["policy"]["password_lock_seconds"]
    count = global_email_auth_cases["policy"]["max_incorrect_password_attempts"]
    if seconds != 600 or count != 5:
        pytest.fail("锁定边界与已确认五次／600秒规则不一致", pytrace=False)
    potential_unlock = 0.0

    def heartbeat() -> None:
        """自然等待期间只保活，不提交认证请求。"""

        if session.home.active_bundle_id() != session.bundle_id:
            raise RuntimeError("锁定边界等待期间Loona离开前台")

    def prepare_login(value: str) -> None:
        """提前填写全新表单并清除旧错误证据，临界时刻只点击一次提交。"""

        session.home.return_to_welcome(max_back_steps=10)
        session.home.tap_email_login()
        session.login.wait_until_loaded()
        session.login.wait_until(
            lambda _: classify_login_rejection(session.driver.page_source, message) is None,
            timeout=15,
        )
        session.login.set_agreement(True)
        session.login.enter_email(email)
        session.login.enter_password(value)
        session.login.reveal_auth_submit_button(EmailLoginLocators.LOGIN_BUTTON)

    try:
        origin = TimeWindow(0, 0)
        for attempt in range(1, count + 1):
            prepare_login(wrong)
            start = monotonic()
            potential_unlock = start + seconds + 5
            session.login.find_visible(EmailLoginLocators.LOGIN_BUTTON).click()
            category = session.login.wait_until(
                lambda _: classify_login_rejection(session.driver.page_source, message),
                timeout=30,
            )
            if attempt < count:
                assert category == "credentials_rejected", "第五次前提前触发锁定"
            else:
                assert category == "locked", "第五次未观察到明确锁定提示"
                origin = TimeWindow(start, monotonic())
        # 在临界时刻之前完成导航、清空历史提示和预填；只在目标时刻提交一次。
        prepare_login(password)
        button = session.login.find_visible(EmailLoginLocators.LOGIN_BUTTON)
        target = origin.earliest + seconds - 1 if side == "before" else origin.latest + seconds + 1
        wait_to(target, heartbeat)
        start = monotonic()
        potential_unlock = start + seconds + 5
        button.click()
        submitted = TimeWindow(start, monotonic())
        outcome = session.login.wait_until(
            lambda _: session.login_outcome(message, expected),
            timeout=60,
        )
        interval = submitted.relative_to(origin)
        proven = submitted.proves_side(origin, seconds, side)
        facts = {
            "lock_seconds": seconds,
            "side": side,
            "elapsed_interval_seconds": [round(x, 3) for x in interval],
            "server_timestamp_available": False,
            "outcome": outcome,
            "entire_interval_proves_side": proven,
        }
        allure.attach(
            json.dumps(facts), name="锁定边界实测区间", attachment_type=allure.attachment_type.JSON
        )
        if proven:
            expected_outcome = "denied" if side == "before" else "authenticated"
            assert outcome == expected_outcome, "已量化区间内的锁定结果不符合600秒规则"
        if outcome == "denied":
            # 这里仅是到期后自然恢复／注销的保险收尾，不能冒充601秒精确验收结果。
            wait_to(origin.latest + seconds + 5, heartbeat)
            assert session.sign_in(email, password) == expected, "自然解锁后账号身份变化"
        assert session.identity() == expected, "自然解锁后账号身份变化"
        potential_unlock = 0
        precise = proven and (
            interval[0] >= seconds - 2 if side == "before" else interval[1] <= seconds + 2
        )
        if not precise:
            pytest.skip("已完成实际锁定恢复，但UI误差超过秒级预算；需后端锁定起止时间证据")
    finally:
        if potential_unlock and not session.account.is_logged_in():
            print("AUTH_BOUNDARY_CLEANUP_NATURAL_WAIT", flush=True)
            wait_to(potential_unlock, heartbeat)
