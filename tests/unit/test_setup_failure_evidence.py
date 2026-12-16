from types import SimpleNamespace
from unittest.mock import Mock

from tests.hooks.allure_hooks import existing_driver


def test_setup_failure_reuses_created_driver_without_requesting_another_fixture():
    """依赖夹具setup失败时，根参数尚无driver也能复用已有会话，不能为截图产生新动作。"""
    driver = Mock()
    request = SimpleNamespace(
        _fixture_defs={"driver": SimpleNamespace(cached_result=(driver, None, None))},
        getfixturevalue=Mock(),
    )
    item = SimpleNamespace(funcargs={}, _request=request)
    assert existing_driver(item) is driver
    request.getfixturevalue.assert_not_called()


def test_missing_or_failed_driver_cache_never_starts_a_session_for_evidence():
    """WDA本身没有创建成功时返回无截图条件，保留原失败，禁止补建会话。"""
    request = SimpleNamespace(
        _fixture_defs={
            "driver": SimpleNamespace(cached_result=(None, None, RuntimeError("synthetic")))
        },
        getfixturevalue=Mock(),
    )
    assert existing_driver(SimpleNamespace(funcargs={}, _request=request)) is None
    assert existing_driver(SimpleNamespace()) is None
    request.getfixturevalue.assert_not_called()
