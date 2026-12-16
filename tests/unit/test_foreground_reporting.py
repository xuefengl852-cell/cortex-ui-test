from __future__ import annotations

from unittest.mock import Mock

import pytest

from tests.hooks import allure_hooks


@pytest.mark.parametrize("active", ("com.example.foreign", None))
def test_foreign_or_unknown_foreground_does_not_capture_private_ui(monkeypatch, active) -> None:
    """验证失败时不是目标前台便不采集第三方截图或页面结构。"""

    attach = Mock()
    monkeypatch.setattr(allure_hooks.allure, "attach", attach)
    driver = Mock()
    driver.capabilities = {"appium:bundleId": "com.example.target"}
    driver.execute_script.return_value = {"bundleId": active}
    item = Mock()
    item.get_closest_marker.return_value = None
    item.funcargs = {"driver": driver}
    outcome = Mock()
    outcome.get_result.return_value = Mock(when="call", failed=True)

    hook = allure_hooks.pytest_runtest_makereport(item, Mock())
    next(hook)
    with pytest.raises(StopIteration):
        hook.send(outcome)
    driver.get_screenshot_as_png.assert_not_called()
    assert attach.call_count == 1
    assert attach.call_args.kwargs["name"] == "foreground-artifact-policy"


def test_target_foreground_still_provides_failure_evidence(monkeypatch) -> None:
    """验证目标 App 的失败仍正常采集截图和 XML，不因隐私保护丢失有效证据。"""

    attach = Mock()
    monkeypatch.setattr(allure_hooks.allure, "attach", attach)
    driver = Mock()
    driver.capabilities = {"bundleId": "com.example.target"}
    driver.execute_script.return_value = {"bundleId": "com.example.target"}
    driver.get_screenshot_as_png.return_value = b"png"
    driver.page_source = "<target/>"
    item = Mock()
    item.get_closest_marker.return_value = None
    item.funcargs = {"driver": driver}
    outcome = Mock()
    outcome.get_result.return_value = Mock(when="call", failed=True)

    hook = allure_hooks.pytest_runtest_makereport(item, Mock())
    next(hook)
    with pytest.raises(StopIteration):
        hook.send(outcome)
    assert [call.kwargs["name"] for call in attach.call_args_list] == [
        "failure-screenshot",
        "page-source",
    ]
