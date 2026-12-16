class DeviceConnectionRequired(RuntimeError):
    """App明确要求硬件连接；当前软件测试范围不自动连接实体硬件。"""


class IntegrationCatalogUnavailable(AssertionError):
    """App目录加载出现明确错误，不把空列表或网页打开当作授权就绪。"""


class SettingsBaselineUnavailable(RuntimeError):
    """共享设置登录基线未核验，后续依赖用例不能重复提交相同凭据。"""
