#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
source "$project_dir/scripts/env.sh"
cd "$project_dir"

loona_open=1
if [[ "${1:-}" == "--no-open" ]]; then
  loona_open=0
  shift
fi
if (( $# > 2 )); then
  printf '%s\n' 'Usage: scripts/allure_report.sh [--no-open] [results-dir] [report-dir]' >&2
  exit 2
fi

loona_results="${1:-artifacts/allure-results}"
loona_report="${2:-artifacts/allure-report}"
allure awesome --single-file --output "$loona_report" "$loona_results"
.venv/bin/python -m scripts.build_issue_chain_report "$loona_report"
if (( loona_open )); then
  allure open "$loona_report"
fi
