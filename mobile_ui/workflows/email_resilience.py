from __future__ import annotations

import json
import secrets
from time import monotonic

import allure

from mobile_ui.core.auth_banner import AuthRequestFailed, sample_network_feedback
from mobile_ui.core.auth_faults import TimeWindow, auth_form_stage, verification_rejection, wait_to
from mobile_ui.core.reporting import private_step
from mobile_ui.data.auth_state import authenticated_page_kind
from mobile_ui.integrations.keychain import (
    read_keychain_secret,
    write_keychain_secret,
)
from mobile_ui.workflows.email_registration import REGISTRATION_PENDING_SERVICE


class EmailResilienceWorkflow:
    """编排注册／改密异常后的真实恢复，所有密码提交仍先登记清理或恢复义务。"""

    def __init__(self, context) -> None:
        """复用独占上下文，不复制私密配置或把验证码保存到报告。"""

        self.context = context
        self._submission_candidate = ""
        self._submission_record = ""

    @private_step("登记或复用当前故障用例的同一密码恢复记录")
    def record_password_submission(self, password: str) -> None:
        """仅复用本流程已落盘的原候选；拒绝外来记录、候选变更及恢复记录被改写。"""

        c = self.context
        service = (
            REGISTRATION_PENDING_SERVICE
            if c.kind == "registration"
            else f"{c.original_service}-pending-reset"
        )
        pending = read_keychain_secret(service, c.email, missing_ok=True)
        if self._submission_candidate:
            if password != self._submission_candidate or pending != self._submission_record:
                raise RuntimeError("故障恢复记录或候选密码发生变化，禁止覆盖与重新提交")
            return
        if pending:
            raise RuntimeError("存在其他未完成的密码恢复记录，禁止覆盖")
        if c.kind == "registration":
            c.registration_flow.register_submission(c.email, password, c.guard)
        else:
            write_keychain_secret(service, c.email, json.dumps({"candidate": password}))
        recorded = read_keychain_secret(service, c.email)
        if not recorded:
            raise RuntimeError("未确认密码恢复记录已落盘，禁止提交")
        self._submission_candidate, self._submission_record = password, recorded

    def heartbeat(self) -> None:
        """长等待期间确认仍是Loona前台，避免系统锁屏后继续操作。"""

        c = self.context
        if c.page.active_bundle_id() != c.session.bundle_id:
            raise RuntimeError("自然等待期间Loona不在前台，停止后续认证")

    def open_email(self) -> None:
        """从欢迎页进入本轮指定流程，不借用已登录会话绕过邮箱认证。"""

        c = self.context
        c.session.home.return_to_welcome(max_back_steps=10)
        c.session.home.tap_email_login()
        c.session.login.wait_until_loaded()
        if c.kind == "registration":
            c.session.login.open_registration()
        else:
            c.session.login.open_password_reset()
        c.page.wait_until_loaded()

    def stage(self) -> str:
        """只返回阶段名，不输出输入值；已登录必须与中间认证页面严格区分。"""

        return auth_form_stage(self.context.page.driver.page_source)

    def prepare_stage(self, stage: str) -> None:
        """将合法新验证码会话推进到指定阶段，准备数据与实际提交分离。"""

        c = self.context
        if stage == "email":
            c.page.prepare_email(c.email)
        elif stage == "verification":
            c.page.enter_auth_verification_code(c.page.verification_input_locator(), c.code)
            c.page.reveal_auth_submit_button(c.page.submit_locator("verification"))
        elif stage == "password":
            c.page.submit_verification_code(c.code)
            c.page.wait_until_password_loaded()
        else:
            raise ValueError("未知认证阶段")

    def submit_current(self, stage: str, double: bool = False) -> TimeWindow:
        """点击已预填的当前按钮；双击只用一次原生双击命令，不重试业务请求。"""

        c = self.context
        locator = c.page.submit_locator(stage)
        c.page.reveal_auth_submit_button(locator)
        button = c.page.find_visible(locator)
        if double and str(button.get_attribute("hittable")).lower() not in {"true", "1"}:
            raise AssertionError("提交按钮不可实际点击，未发送原生双击")
        # 真机AX按钮高度可延伸到屏幕外，所有阶段都只点击已核验的可见区域。
        x, y = c.page.visible_tap_point(button)
        start = monotonic()
        gesture = "mobile: doubleTap" if double else "mobile: tap"
        c.page.driver.execute_script(gesture, {"x": x, "y": y})
        return TimeWindow(start, monotonic())

    @private_step("切回App后核对当前阶段并恢复同一组未提交输入")
    def prepare_inputs_after_fault(self, stage: str, password: str = "") -> None:
        """系统设置切换后重新核对输入；不换候选、不覆盖恢复义务或绕过认证阶段。"""
        if self.stage() != stage:
            raise AssertionError("故障切回后认证阶段变化，未继续提交")
        if stage != "password":
            self.prepare_stage(stage)
            return
        if not password or password != self._submission_candidate:
            raise RuntimeError("故障阶段必须复用已登记的原候选密码")
        survived = self.context.page.password_pair_matches(password)
        if not survived:
            self.context.page.enter_password_pair(password, password)
        if not self.context.page.password_pair_matches(password):
            raise AssertionError("切回后密码回读不一致，未提交请求")
        allure.attach(
            json.dumps(
                {
                    "inputs_survived_system_switch": survived,
                    "inputs_verified_before_submission": True,
                    "candidate_changed": False,
                }
            ),
            name="密码断网提交前的输入核验",
            attachment_type=allure.attachment_type.JSON,
        )

    @private_step("中断后验证当前验证码，明确失效时仅正常重发恢复一次")
    def verify_or_resend_once(self) -> None:
        """进程重启可能安全废弃旧会话，允许新码恢复但不循环重发或掩盖网络错误。"""

        c = self.context
        c.page.submit_verification_code(c.code)

        def outcome(_):
            """单次快照分类合法成功与明确失效，其他错误原样失败。"""

            source = c.page.driver.page_source
            if auth_form_stage(source) == "password":
                return "accepted"
            return verification_rejection(source, "验证码已失效，请重新发送")

        result = c.page.wait_until(outcome, timeout=30)
        if result == "invalid_code":
            c.page.wait_until_resend_available(timeout=90)
            checkpoint = c.reader.checkpoint()
            c.page.request_resend()
            c.code = c.reader.wait_for_request_code(checkpoint)
            c.page.submit_verification_code(c.code)
            c.page.wait_until_password_loaded()
            allure.attach("旧验证码会话失效；正常重发一次后新码成功", name="中断后验证码恢复方式")
        elif result != "accepted":
            raise AssertionError("验证码恢复遇到网络或限流错误，不允许重发绕过")
        c.page.wait_until_password_loaded()

    def resume_without_bypass(self, previous_stage: str) -> None:
        """允许恢复原表单或安全回退；未提交密码却出现登录态／未验码直达密码页均失败。"""

        current = self.context.page.wait_until(
            lambda _: stage if (stage := self.stage()) != "unknown" else None,
            timeout=30,
        )
        allure.attach(
            json.dumps({"before": previous_stage, "after": current}),
            name="中断前后阶段（不含输入值）",
            attachment_type=allure.attachment_type.JSON,
        )
        if current == "authenticated":
            raise AssertionError("未提交注册／改密密码却意外进入登录态")
        if current == "password" and previous_stage != "password":
            raise AssertionError("中断恢复绕过验证码校验")
        if current not in {"email", "verification", "password", "login", "welcome"}:
            raise AssertionError("中断后没有恢复可识别的安全页面")
        if current in {"login", "welcome"}:
            self.open_email()

    @private_step("完成异常后的注册或改密并验证账号身份与恢复")
    def finish(self, double_password: bool = False, password: str | None = None) -> None:
        """继续合法链路；注册交给专用账号注销，改密必须证明新旧密码并恢复原密码。"""

        c = self.context
        current = self.stage()
        if current == "email":
            c.issue_code()
            current = "verification"
        if current == "verification":
            self.verify_or_resend_once()
            current = "password"
        if current != "password":
            raise AssertionError("恢复流程未到达合法密码表单")
        password = password or self._submission_candidate or "Aa1" + secrets.token_hex(6)
        c.page.enter_password_pair(password, password)
        self.record_password_submission(password)
        self.submit_current("password", double=double_password)
        print("AUTH_PASSWORD_COMMIT_SUBMITTED_RECOVERY_JOURNALED", flush=True)
        # 恢复后的正常提交仍必须成功；固定短错误提示要及时记录，不能等消失后只报页面超时。
        feedback = sample_network_feedback(c.page.driver)
        if feedback:
            allure.attach(feedback, name="恢复联网后密码提交实际失败提示")
            raise AuthRequestFailed(f"恢复后密码提交实际出现失败反馈：{feedback}")
        if c.kind == "registration":
            c.page.wait_until(
                lambda _: authenticated_page_kind(c.page.driver.page_source), timeout=60
            )
            expected = c.session.identity()
            pending = read_keychain_secret(REGISTRATION_PENDING_SERVICE, c.email)
            state = json.loads(pending)
            state["user_id"] = expected
            write_keychain_secret(REGISTRATION_PENDING_SERVICE, c.email, json.dumps(state))
            c.session.assert_relaunch_preserves(expected)
            if c.session.sign_in(c.email, password) != expected:
                raise AssertionError("异常恢复后注册账号重登身份不一致")
            print("AUTH_REGISTRATION_RELAUNCH_AND_RELOGIN_VERIFIED", flush=True)
        else:
            c.page.wait_until(lambda _: not c.page.is_password_loaded(), timeout=60)
            if c.reset_workflow.verify_password_login(c.email, password) != c.baseline_id:
                raise AssertionError("异常恢复后改密账号身份不一致")
            print("AUTH_RESET_NEW_PASSWORD_SAME_ID_VERIFIED", flush=True)
            original = read_keychain_secret(c.original_service, c.email)
            c.reset_workflow.verify_password_rejected(c.email, original)
            c.original_restore_attempted = True
            c.reset_workflow.recover_pending(c.email, c.original_service)
            c.reset_workflow.verify_password_rejected(c.email, password)
            if c.reset_workflow.verify_password_login(c.email, original) != c.baseline_id:
                raise AssertionError("恢复原密码后账号身份不一致")
            print("AUTH_RESET_ORIGINAL_RESTORED_CANDIDATE_REJECTED_SAME_ID", flush=True)

    def interrupt(self, kind: str, seconds: int = 3) -> None:
        """实际切后台或杀掉被测App进程，再启动；不关闭WDA或清除App数据。"""

        c = self.context
        driver = c.page.driver
        bundle = c.session.bundle_id
        if kind not in {"background", "terminate"}:
            raise ValueError("未知进程中断方式")

        def in_background(_) -> bool:
            """系统进程状态和前台包名都须证明 Loona 已进入后台。"""

            return driver.query_app_state(bundle) in {2, 3} and c.page.active_bundle_id() != bundle

        def verify_background() -> None:
            """等待结束时再次核对状态，排除 App 提前回前台。"""

            if not in_background(None):
                raise AssertionError("等待期间 Loona 未保持后台状态")

        try:
            if kind == "background":
                driver.execute_script("mobile: pressButton", {"name": "home"})
                c.page.wait_until(in_background, timeout=15)
                wait_to(monotonic() + seconds, verify_background)
            else:
                driver.terminate_app(bundle)
                c.page.wait_until(lambda _: driver.query_app_state(bundle) == 1, timeout=15)
        finally:
            driver.activate_app(bundle)
            c.page.wait_until(lambda _: c.page.active_bundle_id() == bundle, timeout=30)
