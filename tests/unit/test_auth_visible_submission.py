from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from mobile_ui.pages.base_page import BasePage
from mobile_ui.pages.loona.auth_base_page import AuthBasePage
from mobile_ui.workflows.email_resilience import EmailResilienceWorkflow
from tests.fixtures.email_auth_fixtures import EmailVerificationContext


def oversized_submit_page():
    """复现真机按钮AX底部超出屏幕的实际几何，原生中心点不可作为点击位置。"""
    driver = Mock()
    driver.get_window_size.return_value = {"width": 402, "height": 874}
    button = Mock(rect={"x": 36, "y": 752, "width": 330, "height": 416})
    button.get_attribute.return_value = "true"
    page = BasePage(driver)
    page.submit_locator = Mock(return_value=("id", "synthetic-submit"))
    page.reveal_auth_submit_button = Mock()
    page.find_visible = Mock(return_value=button)
    return page, button


@pytest.mark.parametrize("stage", ("email", "verification", "password"))
@pytest.mark.parametrize("double", (False, True))
def test_every_auth_stage_taps_visible_area_of_oversized_button(stage, double):
    """邮箱、验码和密码都必须点击屏幕内可见部分，不能使用越界元素中心。"""
    page, button = oversized_submit_page()
    flow = EmailResilienceWorkflow(SimpleNamespace(page=page))
    window = flow.submit_current(stage, double=double)
    name, point = page.driver.execute_script.call_args.args
    assert name == ("mobile: doubleTap" if double else "mobile: tap")
    assert point == {"x": 201, "y": 772}
    assert 0 < point["y"] < 874
    assert window.latest >= window.earliest
    button.click.assert_not_called()


@pytest.mark.parametrize("double", (False, True))
def test_verification_fixture_uses_same_visible_submit_geometry(double):
    """发码夹具也遵守相同可见坐标，保留新邮件游标和实际提交时间区间。"""
    page, button = oversized_submit_page()
    page.prepare_email = Mock()
    page.wait_until_verification_loaded = Mock()
    context = SimpleNamespace(page=page, email="synthetic@example.test", reader=Mock())
    EmailVerificationContext.issue_code(context, read=False, double=double)
    gesture, point = page.driver.execute_script.call_args.args
    assert gesture == ("mobile: doubleTap" if double else "mobile: tap")
    assert point == {"x": 201, "y": 772}
    assert context.request_started <= context.verification_loaded_at
    context.reader.checkpoint.assert_called_once()
    button.click.assert_not_called()


@pytest.mark.parametrize("survived", (False, True))
def test_fault_switch_reuses_same_candidate_and_rechecks_inputs(survived):
    """切换后空框只重填原候选，完整回读成功前不能进入提交，不重写义务。"""
    page = Mock()
    page.password_pair_matches.side_effect = [survived, True]
    flow = EmailResilienceWorkflow(SimpleNamespace(page=page))
    flow.stage = Mock(return_value="password")
    flow._submission_candidate = "Synthetic123"
    flow._submission_record = "owned-record"
    flow.record_password_submission = Mock()
    flow.prepare_inputs_after_fault("password", "Synthetic123")
    if survived:
        page.enter_password_pair.assert_not_called()
    else:
        page.enter_password_pair.assert_called_once_with("Synthetic123", "Synthetic123")
    flow.record_password_submission.assert_not_called()
    assert flow._submission_record == "owned-record"


def test_changed_stage_or_candidate_cannot_be_submitted_after_switch():
    """切回后阶段变化或候选变化必须阻止输入，不能从异常页面绕过认证。"""
    page = Mock()
    flow = EmailResilienceWorkflow(SimpleNamespace(page=page))
    flow.stage = Mock(return_value="authenticated")
    with pytest.raises(AssertionError):
        flow.prepare_inputs_after_fault("password", "Synthetic123")
    flow.stage.return_value = "password"
    flow._submission_candidate = "different-owned-candidate"
    with pytest.raises(RuntimeError):
        flow.prepare_inputs_after_fault("password", "Synthetic123")
    page.enter_password_pair.assert_not_called()


def test_reentry_that_still_cannot_be_read_back_stops_submission():
    """重新填写后仍为空必须报错，不能凭填写动作返回就认为请求有效。"""
    page = Mock()
    page.password_pair_matches.return_value = False
    flow = EmailResilienceWorkflow(SimpleNamespace(page=page))
    flow.stage = Mock(return_value="password")
    flow._submission_candidate = "Synthetic123"
    with pytest.raises(AssertionError):
        flow.prepare_inputs_after_fault("password", "Synthetic123")
    page.enter_password_pair.assert_called_once()
    page.driver.execute_script.assert_not_called()


def test_password_readback_observes_current_fields_after_system_switch():
    """回读当前框值而非缓存输入；某一框被清空必须返回不匹配。"""
    page = AuthBasePage(Mock())
    page._prepared_password_fields = (("id", "first"), ("id", "second"))
    page.value_of = Mock(side_effect=["••••••••", "••••••••", "", "••••••••"])
    assert page.password_pair_matches("Test1234")
    assert not page.password_pair_matches("Test1234")
