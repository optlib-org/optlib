#!/bin/bash
# Usage: OPTLIB_ENVIRONMENT=$HOME/envs/optlib bash scripts/setup.sh [highs] [gurobi[==VERSION]]
# Creates the Python environment at OPTLIB_ENVIRONMENT; pip's cache goes under OPTLIB_SCRATCH (default: cache/ in the
# repository); each OPTLIB_ variable falls back to its earlier name with the prefix STRATUM_. SCIP is always
# installed. HiGHS and Gurobi are optional; name them to install them too (later: python -m instance_factory solvers
# install NAME). Gurobi also needs a license.
set -euo pipefail
if command -v module >/dev/null 2>&1; then
  module purge
  module load python/3.12.10
fi
FACTORY_ENV="${OPTLIB_ENVIRONMENT:-${STRATUM_ENVIRONMENT:?Set OPTLIB_ENVIRONMENT to the directory of the Python environment to create}}"
export PIP_CACHE_DIR="${OPTLIB_SCRATCH:-${STRATUM_SCRATCH:-$PWD/cache}}/pip-cache"
mkdir -p "$PIP_CACHE_DIR"
python -m venv "$FACTORY_ENV"
source "$FACTORY_ENV/bin/activate"
python -m pip install --only-binary=:all: -r requirements.lock
if [ "$#" -gt 0 ]; then
  python -m instance_factory solvers install "$@"
fi
python -m instance_factory solvers
python --version
