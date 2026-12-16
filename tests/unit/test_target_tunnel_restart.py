import pytest

from scripts.restart_global_ui_tunnel import check_registry_scope, target_tunnel_processes


@pytest.mark.parametrize(
    "wrapper",
    (
        "node /installed/appium driver run xcuitest tunnel-creation",
        "node ./scripts/tunnel-creation.mjs",
        "/usr/bin/sudo node /installed/appium driver run xcuitest tunnel-creation",
    ),
)
def test_only_exact_root_owned_target_tunnel_is_selected(wrapper):
    """原进程链包装形式不同，也只能选唯一目标手机，不能按名称批量终止。"""
    rows = (
        f"0 31 {wrapper} --udid Test-Phone\n"
        f"0 32 {wrapper} --udid other-phone\n"
        f"501 33 {wrapper} --udid Test-Phone\n"
        "0 34 node unrelated.js --udid Test-Phone\n"
    )
    assert [pid for pid, _ in target_tunnel_processes(rows, "test-phone")] == [31]


@pytest.mark.parametrize(
    "args",
    ("--udid test-phone-extra", "--udid test-phone --udid other", "--udid", "--device test-phone"),
)
def test_ambiguous_or_partial_device_match_never_selects_process(args):
    """前缀、重复目标及不完整参数均不能成为终止进程的依据。"""
    assert not target_tunnel_processes(
        f"0 31 node ./scripts/tunnel-creation.mjs {args}", "test-phone"
    )


def test_shared_registry_prevents_target_restart():
    """同一注册服务包含其他手机时，必须保留共享服务。"""
    with pytest.raises(RuntimeError, match="其他设备"):
        check_registry_scope({"test-phone": {}, "another-phone": {}}, "test-phone")
    check_registry_scope({}, "test-phone")
    check_registry_scope({"TEST-PHONE": {}}, "test-phone")
