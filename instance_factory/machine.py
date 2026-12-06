"""This machine's settings, read from environment variables, so that the repository names no user, account or path
of one machine. Every variable is optional; unset, each takes the default below, which works in a fresh checkout.

| Variable | What it sets | Default |
| --- | --- | --- |
| ``OPTLIB_CREDENTIALS`` | a model provider file, the default provider of every command and of the web service when the environment holds no provider (``providers.resolve_provider``) | none |
| ``OPTLIB_SCRATCH`` | the directory for temporary runs and caches: the web service's runs, browser checks, pip, npm and Playwright caches | ``cache/`` in the repository |
| ``OPTLIB_ENVIRONMENT`` | the Python environment compute jobs activate when the configuration and the compute profile name none; ``scripts/setup.sh`` creates it | the orchestrator's own |
| ``SBATCH_ACCOUNT``, ``SBATCH_PARTITION`` | the Slurm account and partition of compute jobs when the configuration and the compute profile name none (``sbatch`` itself reads them too) | none |
| ``OPTLIB_LOGIN_HOSTS`` | a regular expression of host names where the local backend refuses to compute | ``login`` |
| ``OPTLIB_PROVENANCE_DIR`` | where this machine records the runs that built its library entries (``publicize.py``) | ``.factory/provenance`` in the repository |

The scripts in ``scripts/`` also read ``OPTLIB_NODE_BIN`` (a directory holding Node.js 22 or newer) and
``OPTLIB_BROWSER_LIBS`` (extra shared libraries for the headless browser).

The model provider itself can come from environment variables (``OPTLIB_BASE_URL``, ``OPTLIB_MODEL``,
``OPTLIB_API_KEY`` and the others of ``providers.ENVIRONMENT``), which take precedence over ``OPTLIB_CREDENTIALS``.

``setting`` reads every ``OPTLIB_`` variable, here and in the other modules, and falls back to the variable's earlier
name with the prefix ``STRATUM_``, which machines set up before the rename still export; the scripts do the same with
``${OPTLIB_X:-${STRATUM_X:-default}}``. The provider variables are newer and have no earlier name.
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# A Slurm account and partition name: what ``compute._slurm_header`` accepts.
SLURM_VARIABLES = (("account", "SBATCH_ACCOUNT"), ("partition", "SBATCH_PARTITION"))


# The prefix of this machine's variables, and the prefix they had before, read when the new name is unset.
PREFIX, EARLIER_PREFIX = "OPTLIB_", "STRATUM_"


def setting(name: str, default: str = "") -> str:
    """The value of ``OPTLIB_<name>``, else of ``STRATUM_<name>``, stripped; ``default`` when neither is set."""
    for prefix in (PREFIX, EARLIER_PREFIX):
        value = os.environ.get(prefix + name, "").strip()
        if value:
            return value
    return default


def _path(name: str, default: Path) -> Path:
    value = setting(name)
    return Path(value).expanduser() if value else default


def credentials() -> Path | None:
    """The model provider file ``$OPTLIB_CREDENTIALS`` names, or None."""
    value = setting("CREDENTIALS")
    return Path(value).expanduser() if value else None


CREDENTIALS_HELP = ("Model provider file (default: the provider of the OPTLIB_ environment variables, else the file "
                    "$OPTLIB_CREDENTIALS names)")


def scratch() -> Path:
    """The directory for temporary runs and caches: ``$OPTLIB_SCRATCH``, else ``cache/`` in the repository."""
    return _path("SCRATCH", ROOT / "cache")


def provenance_dir() -> Path:
    """Where this machine records the runs that built its library entries."""
    return _path("PROVENANCE_DIR", ROOT / ".factory" / "provenance")


def fill(config: dict) -> dict:
    """The configuration with this machine's Slurm account and partition (``SBATCH_ACCOUNT``, ``SBATCH_PARTITION``) and
    Python environment (``OPTLIB_ENVIRONMENT``) where it names none."""
    slurm = dict(config.get("slurm") or {})
    for key, variable in SLURM_VARIABLES:
        if not slurm.get(key) and os.environ.get(variable, "").strip():
            slurm[key] = os.environ[variable].strip()
    if slurm:
        config["slurm"] = slurm
    compute = dict(config.get("compute") or {})
    environment = setting("ENVIRONMENT")
    if environment and not (compute.get("environment") or slurm.get("environment")):
        compute["environment"] = environment
        config["compute"] = compute
    return config


def login_node(host: str) -> bool:
    """Whether ``host`` is a login node, where the local backend must not compute: its name matches
    ``OPTLIB_LOGIN_HOSTS`` (default: names starting with ``login``), or Slurm is installed and this process runs
    outside any Slurm job."""
    pattern = setting("LOGIN_HOSTS", "login")
    return bool(re.match(pattern, host)) or (shutil.which("sbatch") is not None and not os.environ.get("SLURM_JOB_ID"))


def local_path(value: str) -> bool:
    """Whether a string is an absolute path on this machine's file systems: its top directory exists here
    (``/api/runs`` is not one; a path in a run's records is)."""
    if not value.startswith("/") or value.startswith("//"):
        return False
    top = value[1:].split("/", 1)[0]
    return bool(top) and top not in (".", "..") and os.path.isdir("/" + top)
