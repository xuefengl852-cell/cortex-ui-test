from __future__ import annotations

import json
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from mobile_ui.core.ui_prerequisites import IntegrationCatalogUnavailable
from mobile_ui.data.agent_accounts import AgentAccount
from mobile_ui.data.oauth_catalog import APPLICATION_SERVICE_NAMES
from mobile_ui.workflows.app_connection import AuthorizationBlocked
from mobile_ui.workflows.app_toggle import (
    AppToggleWorkflow,
    ToggleRestorationError,
    digest,
    enabled_snapshot,
)


@pytest.fixture()
def rig(tmp_path, monkeypatch):
    """用可观察的页面替身验证写入顺序、持久化和恢复保护，不连接真机。"""
    states = {service: "连接" for service in APPLICATION_SERVICE_NAMES}
    states["Microsoft Teams"] = "已连接/停用"
    app = Mock()
    app.assert_account_identity = Mock()
    app.connection_snapshot.side_effect = lambda: states.copy()
    app.wait_until_loaded.return_value = app
    app.is_displayed.return_value = False
    app.active_bundle_id.return_value = "test.bundle"
    app.set_service_enabled.side_effect = lambda name, enabled: states.update(
        enabled_snapshot(states, name, enabled)
    )
    app.disconnect_owned_account.side_effect = lambda name, *args, **kw: states.update(
        {name: "连接"}
    )
    menu = Mock()
    menu.ensure_loaded.return_value = menu
    session = SimpleNamespace(identity=Mock(return_value="123456789"), bundle_id="test.bundle")
    browser = Mock()
    browser.assert_foreground = Mock()
    browser.is_open.return_value = False
    monkeypatch.setattr(
        "mobile_ui.workflows.app_toggle.AuthorizationBrowserPage", lambda driver: browser
    )
    account = AgentAccount("Microsoft Teams", "only-test@example.invalid", "unused")
    journal = tmp_path / "recovery.json"
    flow = AppToggleWorkflow(app, menu, session, digest("device"), digest("123456789"), journal)
    return SimpleNamespace(
        flow=flow,
        states=states,
        app=app,
        menu=menu,
        session=session,
        account=account,
        journal=journal,
        browser=browser,
    )


def test_existing_disabled_binding_round_trip_restores_without_disconnect(rig):
    """原本停用的既有绑定在完整双态测试后恢复停用，绝不解除绑定。"""
    baseline = rig.states.copy()
    assert rig.flow.begin(rig.account, prepare_binding=False)
    rig.flow.exercise()
    rig.flow.restore()
    assert rig.states == baseline
    rig.app.disconnect_owned_account.assert_not_called()
    assert [call.args[1] for call in rig.app.set_service_enabled.call_args_list] == [
        True,
        False,
        False,
        True,
        True,
        False,
    ]
    assert rig.app.driver.terminate_app.call_count == 3
    assert rig.app.driver.activate_app.call_count == 3
    assert json.loads(rig.journal.read_text())["phase"] == "restored"
    assert rig.journal.stat().st_mode & 0o777 == 0o600
    text = rig.journal.read_text()
    assert rig.account.username not in text and "123456789" not in text


def test_relaunch_waits_for_system_home_transition_before_identity_and_navigation(rig):
    """启动后短暂主屏只读等待，Loona真正回到前台后才读取身份并打开设置。"""
    rig.app.active_bundle_id.side_effect = [
        "com.apple.springboard",
        "com.apple.springboard",
        rig.session.bundle_id,
    ]

    def wait(condition, timeout):
        """验证过渡期间没有读取身份或导航，模拟有限轮询后的真实前台返回。"""
        assert timeout == 10
        rig.session.identity.assert_not_called()
        rig.menu.ensure_loaded.assert_not_called()
        assert condition(None) is False
        assert condition(None) is True

    rig.app.wait_until.side_effect = wait
    rig.flow.relaunch()
    rig.session.identity.assert_called_once()
    rig.app.driver.activate_app.assert_called_once_with(rig.session.bundle_id)


def test_relaunch_stops_when_another_app_takes_foreground(rig):
    """前台出现其他应用立即停止，不能持续激活Loona或继续读取设置与绑定。"""
    rig.app.active_bundle_id.return_value = "test.unrelated.app"
    with pytest.raises(RuntimeError, match="其他应用或未知"):
        rig.flow.relaunch()
    rig.app.wait_until.assert_not_called()
    rig.session.identity.assert_not_called()
    rig.menu.ensure_loaded.assert_not_called()
    rig.app.driver.activate_app.assert_called_once()


def test_relaunch_persistent_system_home_does_not_read_identity_or_modify_bindings(rig):
    """一直停在系统主屏时有界超时，不能把启动动作本身当作应用已经恢复。"""
    from selenium.common.exceptions import TimeoutException

    rig.app.active_bundle_id.return_value = "com.apple.springboard"
    rig.app.wait_until.side_effect = TimeoutException("test startup transition timeout")
    with pytest.raises(TimeoutException):
        rig.flow.relaunch()
    rig.session.identity.assert_not_called()
    rig.menu.ensure_loaded.assert_not_called()
    rig.app.set_service_enabled.assert_not_called()
    rig.app.disconnect_owned_account.assert_not_called()


def test_reconnect_refuses_preexisting_binding_before_disconnect(rig):
    """运行前已有绑定不能因启用重连选项而被断开。"""
    rig.flow.begin(rig.account, prepare_binding=False)
    with pytest.raises(ToggleRestorationError):
        rig.flow.reconnect_owned_binding()
    rig.app.disconnect_owned_account.assert_not_called()


def test_owned_reconnect_preserves_journal_identity_and_other_services(rig, monkeypatch):
    """断开重连期间原记录持续armed，非目标服务和最终原状态均保持。"""
    rig.states[rig.account.service] = "连接"
    rig.states["Slack"] = "已连接/启用"
    baseline = rig.states.copy()
    calls = []

    def connect(account):
        """每次授权前都应已有同一完整恢复记录。"""
        record = json.loads(rig.journal.read_text())
        assert record["phase"] == "armed" and record["before"] == baseline
        calls.append(account.service)
        rig.states[account.service] = "已连接/启用"

    monkeypatch.setattr(
        "mobile_ui.workflows.app_toggle.AppConnectionWorkflow",
        lambda app: SimpleNamespace(connect=connect),
    )
    rig.flow.begin(rig.account, prepare_binding=True)
    rig.flow.exercise()
    rig.flow.reconnect_owned_binding()
    assert calls == [rig.account.service, rig.account.service]
    assert rig.states["Slack"] == baseline["Slack"]
    assert json.loads(rig.journal.read_text())["phase"] == "armed"
    rig.flow.restore()
    assert rig.states == baseline
    assert rig.app.disconnect_owned_account.call_count == 2
    assert rig.app.driver.terminate_app.call_count == 4


def test_reconnect_failure_keeps_original_obligation_recoverable(rig, monkeypatch):
    """重连被提供商阻止时，保留原记录并仍能恢复到本轮开始前未绑定状态。"""
    rig.states[rig.account.service] = "连接"
    baseline = rig.states.copy()
    connects = 0

    def connect(account):
        """第一次连接成功，第二次在未建立新绑定时明确受阻。"""
        nonlocal connects
        connects += 1
        if connects == 2:
            raise AuthorizationBlocked("admin_approval")
        rig.states[account.service] = "已连接/启用"

    monkeypatch.setattr(
        "mobile_ui.workflows.app_toggle.AppConnectionWorkflow",
        lambda app: SimpleNamespace(connect=connect),
    )
    rig.flow.begin(rig.account, prepare_binding=True)
    with pytest.raises(AuthorizationBlocked):
        rig.flow.reconnect_owned_binding()
    assert json.loads(rig.journal.read_text())["phase"] == "armed"
    rig.flow.restore()
    assert rig.states == baseline


def test_reconnect_checks_current_loona_user_before_disconnection(rig, monkeypatch):
    """当前用户漂移时在断开之前停止，不删除其他用户的授权。"""
    rig.states[rig.account.service] = "连接"
    monkeypatch.setattr(
        "mobile_ui.workflows.app_toggle.AppConnectionWorkflow",
        lambda app: SimpleNamespace(
            connect=lambda account: rig.states.update({account.service: "已连接/启用"})
        ),
    )
    rig.flow.begin(rig.account, prepare_binding=True)
    rig.session.identity.return_value = "different-user"
    with pytest.raises(ToggleRestorationError):
        rig.flow.reconnect_owned_binding()
    rig.app.disconnect_owned_account.assert_not_called()


def test_recovery_catalog_retry_keeps_full_baseline_and_actual_relaunch(rig):
    """目录首次失败仅恢复阶段重试，仍完成完整状态和实际重启核验。"""
    baseline = rig.states.copy()
    rig.flow.begin(rig.account, prepare_binding=False)
    rig.app.wait_until_loaded.side_effect = [IntegrationCatalogUnavailable("timeout"), rig.app]
    rig.flow.restore()
    rig.app.retry_catalog_once.assert_called_once()
    rig.app.driver.terminate_app.assert_called_once()
    assert rig.states == baseline
    assert json.loads(rig.journal.read_text())["phase"] == "restored"


def test_recovery_retries_only_once_across_initial_read_and_relaunch(rig):
    """整个恢复流程共用一次预算，再次超时保留armed记录，不冒充已恢复。"""
    rig.flow.begin(rig.account, prepare_binding=False)
    rig.app.wait_until_loaded.side_effect = IntegrationCatalogUnavailable("timeout")
    with pytest.raises(ToggleRestorationError):
        rig.flow.restore()
    rig.app.retry_catalog_once.assert_called_once()
    assert json.loads(rig.journal.read_text())["phase"] == "armed"


def test_business_catalog_failure_is_not_hidden_by_recovery_retry(rig):
    """业务前置遇到目录失败仍上报，不借恢复重试把原测试变成通过。"""
    rig.app.wait_until_loaded.side_effect = IntegrationCatalogUnavailable("timeout")
    with pytest.raises(IntegrationCatalogUnavailable):
        rig.flow.begin(rig.account, prepare_binding=False)
    rig.app.retry_catalog_once.assert_not_called()
    assert not rig.journal.exists()


def test_new_owned_binding_journal_precedes_authorization_and_only_it_is_removed(rig, monkeypatch):
    """授权前必须落盘，即便其他服务原已连接，也只能清理本轮新建目标。"""
    rig.states[rig.account.service] = "连接"
    rig.states["Slack"] = "已连接/启用"
    baseline = rig.states.copy()

    def connect(account):
        data = json.loads(rig.journal.read_text())
        assert data["phase"] == "armed" and data["before"] == baseline
        rig.states[account.service] = "已连接/启用"

    monkeypatch.setattr(
        "mobile_ui.workflows.app_toggle.AppConnectionWorkflow",
        lambda app: SimpleNamespace(connect=connect),
    )
    rig.flow.begin(rig.account, prepare_binding=True)
    rig.flow.exercise()
    rig.flow.restore()
    assert rig.states == baseline
    rig.app.disconnect_owned_account.assert_called_once()
    assert rig.app.disconnect_owned_account.call_args.args[0] == rig.account.service


def test_unbound_without_explicit_preparation_is_not_a_pass_or_mutation(rig):
    """未绑定不能冒充启停通过，不创建恢复记录或点击开关。"""
    rig.states[rig.account.service] = "连接"
    assert rig.flow.begin(rig.account, prepare_binding=False) is False
    assert not rig.journal.exists()
    rig.app.set_service_enabled.assert_not_called()
    rig.app.disconnect_owned_account.assert_not_called()


def test_foreign_provider_identity_is_not_adopted(rig):
    """已有绑定身份不符必须在首个写入之前拒绝。"""
    rig.app.assert_account_identity.side_effect = AssertionError("different account")
    with pytest.raises(AssertionError):
        rig.flow.begin(rig.account, prepare_binding=False)
    assert not rig.journal.exists()
    rig.app.set_service_enabled.assert_not_called()


def test_unrelated_service_drift_fails_instead_of_repairing_it(rig):
    """其他服务变化既要断言失败，也不能在收尾时擅自覆盖。"""
    rig.flow.begin(rig.account, prepare_binding=False)
    rig.states["Slack"] = "已连接/启用"
    with pytest.raises(AssertionError, match="隔离"):
        rig.flow.assert_state(False)
    with pytest.raises(ToggleRestorationError):
        rig.flow.restore()
    assert json.loads(rig.journal.read_text())["phase"] == "armed"
    rig.app.set_service_enabled.assert_not_called()
    rig.app.disconnect_owned_account.assert_not_called()


def test_wrong_loona_identity_preserves_recovery_record_and_does_not_restore(rig):
    """中途换Loona账号时保留恢复义务，不能把旧基线写入新账号。"""
    rig.flow.begin(rig.account, prepare_binding=False)
    rig.session.identity.return_value = "987654321"
    with pytest.raises(ToggleRestorationError):
        rig.flow.restore()
    rig.app.set_service_enabled.assert_not_called()
    assert json.loads(rig.journal.read_text())["phase"] == "armed"


def test_new_process_recovers_original_disabled_state(rig):
    """进程中断后从同一份记录恢复原状态，不把中断时启用当新基线。"""
    rig.flow.begin(rig.account, prepare_binding=False)
    rig.states[rig.account.service] = "已连接/启用"
    fresh = AppToggleWorkflow(
        rig.app, rig.menu, rig.session, digest("device"), digest("123456789"), rig.journal
    )
    fresh.recover_pending({rig.account.service: rig.account})
    assert rig.states[rig.account.service] == "已连接/停用"
    assert json.loads(rig.journal.read_text())["phase"] == "restored"


def test_pending_foreign_configuration_cannot_be_overwritten(rig):
    """改变提供商身份配置后拒绝旧恢复，不新建记录覆盖。"""
    rig.flow.begin(rig.account, prepare_binding=False)
    original = rig.journal.read_bytes()
    with pytest.raises(ToggleRestorationError):
        rig.flow.recover_pending(
            {
                rig.account.service: AgentAccount(
                    rig.account.service, "other@example.invalid", "unused"
                )
            }
        )
    assert rig.journal.read_bytes() == original
    with pytest.raises(ToggleRestorationError):
        rig.flow.begin(rig.account, prepare_binding=False)


def test_authorization_blocked_without_callback_can_restore_unchanged_baseline(rig, monkeypatch):
    """授权未完成明确跳过业务验收，但仍需恢复菜单和重启核验原始基线。"""
    rig.states[rig.account.service] = "连接"
    baseline = rig.states.copy()
    monkeypatch.setattr(
        "mobile_ui.workflows.app_toggle.AppConnectionWorkflow",
        lambda app: SimpleNamespace(
            connect=Mock(side_effect=AuthorizationBlocked("human_verification"))
        ),
    )
    with pytest.raises(AuthorizationBlocked):
        rig.flow.begin(rig.account, prepare_binding=True)
    rig.flow.restore()
    assert rig.states == baseline
    rig.app.disconnect_owned_account.assert_not_called()
    assert json.loads(rig.journal.read_text())["phase"] == "restored"


def test_unknown_callback_identity_cannot_be_deleted_as_owned(rig, monkeypatch):
    """本轮发起授权后出现未知身份，也不能以本轮所有权为由删除。"""
    rig.states[rig.account.service] = "连接"

    def connect(account):
        rig.states[account.service] = "已连接/启用"
        rig.app.assert_account_identity.side_effect = AssertionError("foreign identity")
        raise AssertionError("callback mismatch")

    monkeypatch.setattr(
        "mobile_ui.workflows.app_toggle.AppConnectionWorkflow",
        lambda app: SimpleNamespace(connect=connect),
    )
    with pytest.raises(AssertionError):
        rig.flow.begin(rig.account, prepare_binding=True)
    with pytest.raises(ToggleRestorationError):
        rig.flow.restore()
    rig.app.disconnect_owned_account.assert_not_called()
    assert json.loads(rig.journal.read_text())["phase"] == "armed"


def test_restart_lost_disabled_state_is_a_real_failure(rig):
    """内存中开关正确却在杀进程后丢失，必须被双态持久化断言发现。"""
    rig.flow.begin(rig.account, prepare_binding=False)
    rig.app.driver.activate_app.side_effect = lambda bundle: rig.states.update(
        {rig.account.service: "已连接/启用"}
    )
    with pytest.raises(AssertionError, match="启停"):
        rig.flow.exercise()


def test_multi_account_count_is_preserved_and_invalid_unbound_rejected():
    """其他邮箱数量随开关保持，未连接不能转换为虚假的已连接快照。"""
    states = {"其他邮箱": "已连接/启用/1账号", "Slack": "连接"}
    assert enabled_snapshot(states, "其他邮箱", False) == {
        "其他邮箱": "已连接/停用/1账号",
        "Slack": "连接",
    }
    with pytest.raises(AssertionError):
        enabled_snapshot(states, "Slack", True)


def test_page_repeated_same_state_does_not_click_switch():
    """同值重复提交在真实Page方法层也必须幂等，不能二次翻转。"""
    from mobile_ui.pages.loona.app_management_page import AppManagementPage

    page = AppManagementPage(Mock())
    page.connection_snapshot = Mock(return_value={"Slack": "已连接/停用"})
    page.scroll_to_element = Mock()
    page.find_visible = Mock()
    page.set_service_enabled("Slack", False)
    page.scroll_to_element.assert_not_called()
    page.find_visible.assert_not_called()


def test_page_waits_for_actual_target_change_and_preserves_count():
    """Page点击后等待目标状态与账户数吻合，不能用其他服务开关变化判成功。"""
    from mobile_ui.pages.loona.app_management_page import AppManagementPage

    page = AppManagementPage(Mock())
    page.connection_snapshot = Mock(
        side_effect=[
            {"其他邮箱": "已连接/启用/1账号"},
            {"其他邮箱": "已连接/停用/1账号"},
        ]
    )
    page.scroll_to_element = Mock()
    page.find_visible = Mock()
    page.wait_until = lambda condition, timeout: condition(None)
    page.set_service_enabled("其他邮箱", False)
    page.find_visible.return_value.click.assert_called_once()
    assert page.connection_snapshot.call_count == 2


def test_recovery_failure_stops_remaining_ui_batch():
    """恢复错误即使发生在用例调用阶段，也触发全批停止保护。"""
    from tests.hooks.allure_hooks import stop_on_auth_recovery_error

    item = SimpleNamespace(session=SimpleNamespace(shouldstop=False))
    assert stop_on_auth_recovery_error(item, ToggleRestorationError("unrestored"))
    assert item.session.shouldstop


def test_recovery_can_reactivate_only_loona_from_system_launcher(rig):
    """收尾中回到系统主屏时重启本次App，仍须完整恢复和核验原基线。"""
    rig.flow.begin(rig.account, prepare_binding=False)
    rig.app.active_bundle_id.return_value = "com.apple.springboard"

    def activated(bundle):
        """模拟启动配置的被测App后真实前台改变。"""
        assert bundle == rig.session.bundle_id
        rig.app.active_bundle_id.return_value = bundle

    rig.app.driver.activate_app.side_effect = activated
    rig.app.wait_until.side_effect = lambda predicate, timeout: predicate(None)
    rig.flow.restore()
    assert json.loads(rig.journal.read_text())["phase"] == "restored"
    assert rig.app.driver.activate_app.call_count == 2


def test_recovery_never_overrides_an_unrelated_foreground_app(rig):
    """真实前台是其他应用时保留义务并停止，不强行拉起Loona。"""
    rig.flow.begin(rig.account, prepare_binding=False)
    rig.app.active_bundle_id.return_value = "synthetic.other-app"
    with pytest.raises(ToggleRestorationError):
        rig.flow.restore()
    rig.app.driver.activate_app.assert_not_called()
    assert json.loads(rig.journal.read_text())["phase"] == "armed"


def test_pending_provider_surface_is_cancelled_before_final_relaunch(rig):
    """先原生取消授权再进行原基线重启验证，不在认证弹层仍开着时杀进程。"""
    rig.flow.begin(rig.account, prepare_binding=False)
    opened = {"value": True}
    rig.browser.is_open.side_effect = lambda: opened["value"]
    rig.browser.native_surface = lambda domains: nullcontext()
    rig.browser.find_all.return_value = [Mock()]
    rig.browser.find_hittable.return_value.click.side_effect = lambda: opened.update(value=False)
    rig.app.wait_until.side_effect = lambda predicate, timeout: predicate(None)

    def terminated(bundle):
        """原生取消完成前禁止任何终止App操作，完成后仍必须实际重启。"""
        assert opened["value"] is False

    rig.app.driver.terminate_app.side_effect = terminated
    rig.flow.restore()
    rig.browser.close.assert_not_called()
    rig.browser.tap_coordinates.assert_not_called()
    rig.browser.find_hittable.return_value.click.assert_called_once_with()
    assert rig.app.driver.terminate_app.call_count == 1
    assert rig.app.driver.activate_app.call_count == 1
    assert json.loads(rig.journal.read_text())["phase"] == "restored"


def test_ambiguous_native_cancel_keeps_obligation_without_clicking_or_restarting(rig):
    """取消按钮重复时保留义务，不能盲点第一项或改用杀进程绕过失败。"""
    rig.flow.begin(rig.account, prepare_binding=False)
    rig.browser.is_open.return_value = True
    rig.browser.native_surface = lambda domains: nullcontext()
    rig.browser.find_all.return_value = [Mock(), Mock()]
    with pytest.raises(ToggleRestorationError):
        rig.flow.restore()
    rig.browser.find_hittable.assert_not_called()
    rig.app.driver.terminate_app.assert_not_called()
    assert json.loads(rig.journal.read_text())["phase"] == "armed"


def test_untrusted_cancel_surface_never_uses_coordinates_or_process_restart(rig):
    """浏览器域名或前台核验失败时，未点击、未终止，原义务仍保留。"""
    rig.flow.begin(rig.account, prepare_binding=False)
    rig.browser.is_open.return_value = True
    rig.browser.native_surface.side_effect = AssertionError("untrusted provider surface")
    with pytest.raises(ToggleRestorationError):
        rig.flow.restore()
    rig.browser.find_all.assert_not_called()
    rig.browser.tap_coordinates.assert_not_called()
    rig.app.driver.terminate_app.assert_not_called()
    assert json.loads(rig.journal.read_text())["phase"] == "armed"


def test_global_toggle_fixture_never_uses_global_credentials_in_cn_app():
    """误选国内版时在任何业务UI操作前跳过，保持国内国际数据隔离。"""
    from tests.fixtures.app_toggle_fixtures import toggle_workflow

    driver = Mock()
    generator = toggle_workflow.__wrapped__(
        None,
        driver,
        SimpleNamespace(ios=SimpleNamespace(bundle_id="com.keyirobot.loona-dm-cn")),
        None,
        None,
        None,
    )
    with pytest.raises(pytest.skip.Exception):
        next(generator)
    driver.get_settings.assert_not_called()
    driver.update_settings.assert_not_called()
    driver.terminate_app.assert_not_called()


def test_new_binding_rechecks_loona_identity_before_any_toggle(rig, monkeypatch):
    """OAuth回调后Loona身份若改变，首个开关操作之前即停止并保留原记录。"""
    rig.states[rig.account.service] = "连接"
    rig.session.identity.side_effect = ["123456789", "987654321"]

    def connect(account):
        """模拟已回调但Loona账号上下文发生错位。"""
        rig.states[account.service] = "已连接/启用"

    monkeypatch.setattr(
        "mobile_ui.workflows.app_toggle.AppConnectionWorkflow",
        lambda app: SimpleNamespace(connect=connect),
    )
    with pytest.raises(ToggleRestorationError):
        rig.flow.begin(rig.account, prepare_binding=True)
    rig.app.set_service_enabled.assert_not_called()
    rig.app.disconnect_owned_account.assert_not_called()
    assert json.loads(rig.journal.read_text())["phase"] == "armed"


def test_unbound_skipped_case_returns_to_settings_without_changing_bindings(rig):
    """缺少绑定而跳过时也返回设置菜单，不创建虚假的写入或恢复记录。"""
    rig.states[rig.account.service] = "连接"
    current = {"menu": True}

    def show_menu():
        """模拟设置导航，不触发任何账号或开关写入。"""
        current["menu"] = True
        return rig.menu

    rig.menu.ensure_loaded.side_effect = show_menu
    rig.menu.open_app_management.side_effect = lambda: current.update(menu=False)
    assert not rig.flow.begin(rig.account, prepare_binding=False)
    assert current["menu"] is False
    rig.flow.restore()
    assert current["menu"] is True
    assert not rig.journal.exists()
    rig.app.set_service_enabled.assert_not_called()
    rig.app.disconnect_owned_account.assert_not_called()
