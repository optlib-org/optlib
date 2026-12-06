#!/bin/bash
#SBATCH --job-name=optlib-web
#SBATCH --time=00:15:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --output=logs/%x-%j.out
#SBATCH --error=logs/%x-%j.err
# The account and partition come from SBATCH_ACCOUNT and SBATCH_PARTITION (or --account and --partition), the Python
# environment from OPTLIB_ENVIRONMENT, an optional Node.js directory from OPTLIB_NODE_BIN and the npm and Playwright
# caches go under OPTLIB_SCRATCH (default: cache/ in the repository). Each OPTLIB_ variable falls back to its earlier
# name with the prefix STRATUM_.
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
module purge
module load python/3.12.10
source "${OPTLIB_ENVIRONMENT:-${STRATUM_ENVIRONMENT:?Set OPTLIB_ENVIRONMENT to the Python environment scripts/setup.sh created}}/bin/activate"
optlib_node_bin="${OPTLIB_NODE_BIN:-${STRATUM_NODE_BIN:-}}"
if [[ -n "$optlib_node_bin" ]]; then
  export PATH="$optlib_node_bin:$PATH"
fi
optlib_scratch="${OPTLIB_SCRATCH:-${STRATUM_SCRATCH:-$PWD/cache}}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 GOMAXPROCS=2
export NODE_OPTIONS="--max-old-space-size=3072"
export npm_config_cache="$optlib_scratch/npm-cache"
export PLAYWRIGHT_BROWSERS_PATH="$optlib_scratch/playwright"
for name in $(compgen -e); do case $name in *_API_KEY) unset "$name";; esac; done
echo "job_id=$SLURM_JOB_ID host=$(hostname) start=$(date -u +%FT%TZ)"
trap 'optlib_status=$?; echo "job_id=$SLURM_JOB_ID end=$(date -u +%FT%TZ) exit=$optlib_status"; exit "$optlib_status"' EXIT
python --version
node --version
npm --version
node -e 'if (Number(process.versions.node.split(".")[0]) < 22) throw Error("Node.js 22 or newer is required")'
cd web
optlib_inputs=$(sha256sum package.json package-lock.json | sha256sum | cut -d' ' -f1)
mkdir -p .build-cache
if [[ ! -f .build-cache/installed-deps.sha256 ]] || [[ "$(cat .build-cache/installed-deps.sha256)" != "$optlib_inputs" ]]; then
  srun npm ci --include=dev --include=optional --no-audit --no-fund
  printf '%s\n' "$optlib_inputs" > .build-cache/installed-deps.sha256
fi
if [[ "${OPTLIB_WEB_INSTALL_ONLY:-${STRATUM_WEB_INSTALL_ONLY:-0}}" == 1 ]]; then
  exit 0
fi
srun npm run typecheck
srun npm run build
