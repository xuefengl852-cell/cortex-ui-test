import allure_commons

from mobile_ui.core.reporting import private_step


def test_private_step_omits_sensitive_arguments() -> None:
    """验证敏感步骤仍有报告标题，但不会向 Allure 事件传递密码参数。"""

    events = []

    class StepListener:
        """接收实际 Allure 步骤事件以检查敏感参数是否被排除。"""

        @allure_commons.hookimpl
        def start_step(self, uuid, title, params):
            """记录报告层收到的标题和参数，不读取调用函数的实参。"""

            events.append((title, params))

    @private_step("输入敏感凭据")
    def operation(password: str) -> bool:
        """模拟使用敏感值完成操作。"""

        return bool(password)

    listener = StepListener()
    allure_commons.plugin_manager.register(listener)
    try:
        assert operation("dummy-value-never-in-report")
    finally:
        allure_commons.plugin_manager.unregister(listener)
    assert events == [("输入敏感凭据", {})]
