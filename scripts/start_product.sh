#!/bin/bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# Each OPTLIB_ variable falls back to its earlier name with the prefix STRATUM_.
optlib_environment="${OPTLIB_ENVIRONMENT:-${STRATUM_ENVIRONMENT:-}}"
optlib_python="${OPTLIB_PYTHON:-${STRATUM_PYTHON:-${optlib_environment:+$optlib_environment/bin/python}}}"
if [[ -z "$optlib_python" || ! -x "$optlib_python" ]]; then
  echo "Set OPTLIB_ENVIRONMENT to your configured Python environment, or OPTLIB_PYTHON to its interpreter." >&2
  exit 1
fi
exec "$optlib_python" -u run.py serve "$@"
