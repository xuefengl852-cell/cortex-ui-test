import json
from unittest.mock import Mock, patch

import pytest
from selenium.common.exceptions import TimeoutException

from mobile_ui.workflows.email_registration import EmailRegistrationWorkflow


@pytest.mark.parametrize("second_succeeds", (True, False))
def test_deleted_account_reuse_timeout_never_repeats_deletion_or_drops_obligation(second_succeeds):
    """删除后检查应答丢失只复验一次；始终不重复删除，只有明确验证码页才清除恢复记录。"""
    email = "synthetic@example.test"
    state = {"password": "synthetic-password", "user_id": "123456789", "phase": "deleted"}
    session = Mock(bundle_id="test.loona")
    session.home.active_bundle_id.return_value = session.bundle_id
    session.driver.page_source = "<App/>"
    flow = EmailRegistrationWorkflow(session, Mock())
    page = Mock()
    page.wait_until_loaded.return_value = page
    page.is_loaded.return_value = True
    page.value_of.return_value = email
    page.wait_until_verification_loaded.side_effect = [
        TimeoutException(),
        None if second_succeeds else TimeoutException(),
    ]
    flow.registration = page
    flow._wait_for_reuse_retry = Mock()
    with (
        patch(
            "mobile_ui.workflows.email_registration.read_keychain_secret",
            return_value=json.dumps(state),
        ),
        patch("mobile_ui.workflows.email_registration.delete_keychain_secret") as clear,
    ):
        if second_succeeds:
            flow.cleanup_pending(email)
            clear.assert_called_once()
        else:
            with pytest.raises(TimeoutException):
                flow.cleanup_pending(email)
            clear.assert_not_called()
    assert page.submit_email.call_count == 2
    flow._wait_for_reuse_retry.assert_called_once()
    session.account.open_deactivation.assert_not_called()
    session.account.confirm_deactivation.assert_not_called()


def test_registered_rejection_is_not_retried_as_transient_reuse_timeout():
    """明确仍已注册时保留问题，不把真实删除失败当作网络瞬态或发起第二次请求。"""
    session = Mock(bundle_id="test.loona")
    session.home.active_bundle_id.return_value = session.bundle_id
    session.driver.page_source = (
        '<App><XCUIElementTypeStaticText name="该邮箱已注册" visible="true"/></App>'
    )
    flow = EmailRegistrationWorkflow(session, Mock())
    page = Mock()
    page.is_loaded.return_value = True
    page.value_of.return_value = "synthetic@example.test"
    page.wait_until_verification_loaded.side_effect = TimeoutException()
    flow.registration = page
    flow._wait_for_reuse_retry = Mock()
    with pytest.raises(TimeoutException):
        flow._verify_reusable_email("synthetic@example.test")
    page.submit_email.assert_called_once()
    flow._wait_for_reuse_retry.assert_not_called()
