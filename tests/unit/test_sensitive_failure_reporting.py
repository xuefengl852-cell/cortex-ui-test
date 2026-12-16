import json
import os
import subprocess
import sys
from pathlib import Path

from mobile_ui.core.reporting import private_step, sensitive_exception_text


def test_sensitive_exception_omits_argument_values_and_keeps_location() -> None:
    """验证异常文本保留类型与文件位置，但不暴露密码、邮箱或一次性验证码。"""

    @private_step("合成敏感操作")
    def operation(email, password, code):
        """模拟在敏感动作内发生错误，不连接设备或账号系统。"""

        raise ValueError(f"failure {email} {password} {code}")

    email, password, code = "synthetic@example.test", "synthetic-secret-123", "735291"
    try:
        operation(email, password, code)
    except ValueError as error:
        message, trace = sensitive_exception_text(error)
    assert all(secret not in message + trace for secret in (email, password, code))
    assert "ValueError" in trace
    assert "test_sensitive_failure_reporting.py" in trace


def test_real_pytest_and_allure_failure_artifacts_hide_sensitive_frame_arguments(tmp_path) -> None:
    """运行独立合成失败用例，验证Allure步骤、错误消息和pytest堆栈均不包含私有实参。"""

    content = """import pytest
from mobile_ui.core.reporting import private_step
@private_step("synthetic private step")
def operation(email, password, code):
    raise ValueError(f"failure {email} {password} {code}")
@pytest.mark.sensitive
def test_failure():
    email = "synthetic@example.test"
    password = "synthetic-secret-123"
    code = "735291"
    operation(email, password, code)
"""
    (tmp_path / "test_failure.py").write_text(content)
    root = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(root)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "test_failure.py",
            "-p",
            "tests.hooks.allure_hooks",
            "-c",
            "/dev/null",
            "--confcutdir",
            str(tmp_path),
            "-o",
            "addopts=",
            "-o",
            "markers=sensitive: private synthetic case",
            "--alluredir",
            str(tmp_path / "results"),
            "-q",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1
    files = list((tmp_path / "results").glob("*-result.json"))
    assert len(files) == 1
    text = files[0].read_text()
    data = json.loads(text)
    assert data["status"] in {"failed", "broken"}
    for private in ("synthetic@example.test", "synthetic-secret-123", "735291"):
        assert private not in text
        assert private not in result.stdout + result.stderr
