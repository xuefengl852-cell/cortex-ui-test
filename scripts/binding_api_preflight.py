from __future__ import annotations

import argparse
import json
from pathlib import Path

from mobile_ui.config.binding_api import (
    AUTOMATED_BINDING_SERVICES,
    DEFAULT_BINDING_API_CONFIG,
    load_bff_api_settings,
    load_binding_api_settings,
)
from mobile_ui.config.settings import PROJECT_ROOT
from mobile_ui.integrations.binding_test_api import BindingTestApi
from mobile_ui.workflows.test_binding_lease import recover_bindings


def main() -> int:
    """在启动手机之前报告实际接口准入；缺失条件返回非零，不制造 UI 通过记录。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_BINDING_API_CONFIG)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--service", choices=AUTOMATED_BINDING_SERVICES, action="append")
    parser.add_argument("--recover", action="store_true")
    args = parser.parse_args()
    result = {
        "accepted": False,
        "phone_session_started": False,
        "services": args.service or list(AUTOMATED_BINDING_SERVICES),
    }
    try:
        settings = load_binding_api_settings(args.config)
        bff = load_bff_api_settings(args.config)
        if settings.user_id != bff.user_id:
            raise ValueError("BFF 与测试接口用户配置不一致")
        client = BindingTestApi(settings)
        client.admit(tuple(result["services"]), faults=settings.provider_mode == "mock")
        directory = PROJECT_ROOT / "artifacts/binding-api-recovery"
        if args.recover:
            result["recovered_runs"] = recover_bindings(client, directory)
        elif any(directory.glob("*.json")):
            raise ValueError("存在未完成恢复，请先执行 --recover")
        result.update(
            accepted=True,
            provider_mode=settings.provider_mode,
            bff_authenticated=False,
            real_ui_accepted=False,
        )
    except Exception as error:
        result["reason"] = str(error) if isinstance(error, ValueError) else type(error).__name__
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["accepted"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
