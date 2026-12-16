#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd "$(dirname "$0")/.." && pwd)"
source "$project_dir/scripts/env.sh"
cd "$project_dir"
exec "$project_dir/.venv/bin/python" -m scripts.run_email_network_tests "$@"
