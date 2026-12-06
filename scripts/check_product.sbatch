#!/bin/bash
#SBATCH --job-name=optlib-check
#SBATCH --time=00:15:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --output=logs/%x-%j.out
#SBATCH --error=logs/%x-%j.err
# The account and partition come from SBATCH_ACCOUNT and SBATCH_PARTITION (or --account and --partition), the Python
# environment from OPTLIB_ENVIRONMENT, an optional Node.js directory from OPTLIB_NODE_BIN, extra shared libraries for
# the headless browser from OPTLIB_BROWSER_LIBS, and the Playwright browsers and check output go under OPTLIB_SCRATCH
# (default: cache/ in the repository). Each OPTLIB_ variable falls back to its earlier name with the prefix STRATUM_.
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
module purge
module load python/3.12.10
source "${OPTLIB_ENVIRONMENT:-${STRATUM_ENVIRONMENT:?Set OPTLIB_ENVIRONMENT to the Python environment scripts/setup.sh created}}/bin/activate"
optlib_node_bin="${OPTLIB_NODE_BIN:-${STRATUM_NODE_BIN:-}}"
if [[ -n "$optlib_node_bin" ]]; then
  export PATH="$optlib_node_bin:$PATH"
fi
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export PLAYWRIGHT_BROWSERS_PATH="${OPTLIB_SCRATCH:-${STRATUM_SCRATCH:-$PWD/cache}}/playwright"
optlib_browser_libs="${OPTLIB_BROWSER_LIBS:-${STRATUM_BROWSER_LIBS:-}}"
if [[ -n "$optlib_browser_libs" ]]; then
  export LD_LIBRARY_PATH="$optlib_browser_libs:${LD_LIBRARY_PATH:-}"
fi
export PYTHONDONTWRITEBYTECODE=1
for name in $(compgen -e); do case $name in *_API_KEY) unset "$name";; esac; done
echo "job_id=$SLURM_JOB_ID host=$(hostname) start=$(date -u +%FT%TZ)"
trap 'optlib_status=$?; echo "job_id=$SLURM_JOB_ID end=$(date -u +%FT%TZ) exit=$optlib_status"; exit "$optlib_status"' EXIT
python --version
node --version
if [[ "${OPTLIB_SKIP_UNIT_TESTS:-${STRATUM_SKIP_UNIT_TESTS:-0}}" != 1 ]]; then
  srun python -m pytest tests -q
fi
if [[ "${OPTLIB_UNIT_ONLY:-${STRATUM_UNIT_ONLY:-0}}" == 1 ]]; then
  exit 0
fi
srun node web/node_modules/playwright/cli.js install chromium --only-shell
if [[ "${OPTLIB_BROWSER_INSTALL_ONLY:-${STRATUM_BROWSER_INSTALL_ONLY:-0}}" == 1 ]]; then
  exit 0
fi
srun python scripts/run_browser_checks.py
