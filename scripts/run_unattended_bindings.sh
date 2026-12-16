#!/usr/bin/env bash
set -u
if test "$#" -ne 0; then
  printf '此入口执行完整批次，不接收 pytest 参数；单项执行方式见 docs/UNATTENDED_BINDINGS.md。\n'
  exit 2
fi
project_dir="$(cd "$(dirname "$0")/.." && pwd -P)"
cd "$project_dir"
source scripts/env.sh
umask 077
loona_output="$(mktemp -d "$project_dir/artifacts/unattended-bindings-XXXXXXXX")"
loona_config="${LOONA_BINDING_API_CONFIG:-$project_dir/test_data/loona/global/binding_api.local.yaml}"

# 恢复只属于配置中同一环境、同一用户的既有义务；失败时不启动真机。
if ! .venv/bin/python -m scripts.binding_api_preflight --config "$loona_config" \
  --output "$loona_output/preflight.json" --recover; then
  printf '测试接口准入未通过，未运行真机。详情：%s\n' "$loona_output/preflight.json"
  exit 2
fi

loona_mode="$(.venv/bin/python - "$loona_output/preflight.json" <<'PY'
import json
import sys
print(json.load(open(sys.argv[1]))["provider_mode"])
PY
)"
loona_targets=(tests/settings/global_app/test_global_prepared_bindings_ui.py)
if test "$loona_mode" = mock; then
  loona_targets+=(tests/integration/test_prepared_binding_credentials.py)
fi

.venv/bin/pytest -o addopts='' --binding-api --binding-api-config "$loona_config" \
  --alluredir="$loona_output/results" --junitxml="$loona_output/junit.xml" \
  "${loona_targets[@]}"
loona_result=$?
bash scripts/allure_report.sh --no-open "$loona_output/results" "$loona_output/report" \
  >"$loona_output/report-generation.log" 2>&1
if test "$?" -ne 0; then
  loona_result=1
fi
# 有未执行用例时不宣称全量验收完成；历史真实授权用例不混入此报告。
if test -f "$loona_output/junit.xml"; then
  .venv/bin/python - "$loona_output/junit.xml" <<'PY'
import sys
from xml.etree import ElementTree as ET
root = ET.parse(sys.argv[1]).getroot()
raise SystemExit(1 if any(True for _ in root.iter("skipped")) else 0)
PY
  if test "$?" -ne 0; then
    loona_result=1
  fi
fi
printf '无人值守回归产物：%s\n' "$loona_output"
exit "$loona_result"
