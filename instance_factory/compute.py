"""Compute backends: where validation, calibration and label jobs run.

The agent needs one thing from a backend: run a job directory's ``job.sh`` on a machine that sees
that directory, and say when each task ended. Everything else is backend-neutral:

- One job script for every backend (environment setup, harness self-test, sandboxed worker); only a
  scheduler header and a launch prefix differ.
- Each task writes ``status/task_N.json`` (exit code, start, end, host) when it exits, even when the
  environment fails to load. That file is how completion and success are detected. A scheduler is
  asked only whether a job that has not written its status yet is still alive.
- Resources are requested as ``resources`` = {cpus, memory, time}; each backend translates them.
  Older configurations that keep them under ``slurm`` are still read.

Backends:

- ``local``: tasks run as processes on this machine. At most ``compute.max_cpus`` CPUs are in use at
  a time across every run of this user on this host (a lock-file slot pool), so concurrent runs and
  benchmarks share one cap. Time limits are enforced; memory is recorded, not enforced.
- ``slurm``: batch jobs through ``sbatch``; ``squeue``/``sacct`` only for jobs that died silently. Every waiting
  process of a user reads one shared ``squeue`` snapshot, refreshed at most every three minutes.
- ``auto`` (default): Slurm when ``sbatch`` is installed and the configuration names a Slurm account,
  the local backend otherwise.

Per-machine settings live in a compute profile, ``configs/compute.local.json`` (Git-ignored, loaded
automatically): backend, max_cpus, the Python ``environment`` to activate,
environment ``modules``, extra ``setup`` shell lines, ``sandbox`` and the ``slurm`` account and
partition. ``--compute-profile FILE`` selects another profile. The Slurm account and partition and the environment
that neither the configuration nor the profile names come from ``SBATCH_ACCOUNT``, ``SBATCH_PARTITION`` and
``OPTLIB_ENVIRONMENT`` (``machine.fill``). ``python -m instance_factory compute check``
submits a small job that verifies the path.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import fcntl
import getpass
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import flow, machine, solvers

ROOT = Path(__file__).resolve().parents[1]
BACKENDS = ("auto", "local", "slurm")
PROFILE = ROOT / "configs" / "compute.local.json"
SANDBOXED = "OPTLIB_SANDBOXED"  # set inside the sandbox, so a worker's own subprocesses are not wrapped again
PROFILE_KEYS = ("backend", "max_cpus", "slots_dir", "environment", "modules", "setup")
# Written by the job script after the environment loaded and the harness self-test passed, just
# before generated code runs. Without it, a failed job is an infrastructure failure.
READY_MARKER = ".harness_ready"
# One stamp per code and environment fingerprint whose full test suite passed in a compute job.
HARNESS_STAMPS = ROOT / "cache" / "harness"
STATUS_DIR = "status"
JOB_SCRIPT = "job.sh"
# Present in a job directory when its result is no longer needed: the job is stopped, or never submitted.
CANCEL_MARKER = "cancel_requested"
# Credential files named on the command line are hidden from compute jobs as well.
SANDBOX_MASKS: list[Path] = []
MODULE_NAME = r"[A-Za-z0-9_.+/-]{1,100}"
SLURM_SETTING = r"[A-Za-z0-9_./:-]+"
TERMINAL = {"COMPLETED", "FAILED", "TIMEOUT", "CANCELLED", "OUT_OF_MEMORY", "NODE_FAIL", "PREEMPTED",
            "BOOT_FAIL", "DEADLINE", "REVOKED", "LOST"}


def write_json(path: Path, data) -> None:
    """Write whole or not at all: a running job may read the file while the orchestrator replaces it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    os.replace(temporary, path)


_event_lock = threading.Lock()


def event(run: Path, stage: str, **data) -> None:
    with _event_lock:  # local tasks report from worker threads
        flow.emit(run, stage, **data)


def command(args: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(args, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode:
        raise RuntimeError(f"Command failed: {shlex.join(args)}\n{proc.stdout[-3000:]}\n{proc.stderr[-3000:]}")
    return proc.stdout.strip()


# --------------------------------------------------------------------------- configuration

def load_profile(path: Path | None = None) -> dict:
    """The machine's compute profile: ``path``, else ``configs/compute.local.json`` when present."""
    path = path or (PROFILE if PROFILE.is_file() else None)
    if path is None:
        return {}
    profile = json.loads(Path(path).read_text())
    if not isinstance(profile, dict):
        raise ValueError(f"Compute profile {path} must be a JSON object")
    unknown = set(profile) - {*PROFILE_KEYS, "sandbox", "slurm", "harness_selftest"}
    if unknown:
        raise ValueError(f"Compute profile {path} has unknown keys: {', '.join(sorted(unknown))}")
    return profile


def apply_profile(config: dict, profile: dict) -> dict:
    """Machine settings override the run configuration's defaults; this machine's variables fill in the Slurm account,
    partition and environment that neither names (``machine.fill``)."""
    if not profile:
        return machine.fill(config)
    compute = dict(config.get("compute") or {})
    compute.update({key: profile[key] for key in PROFILE_KEYS if key in profile})
    config["compute"] = compute
    if "slurm" in profile:
        config["slurm"] = {**(config.get("slurm") or {}), **profile["slurm"]}
    for key in ("sandbox", "harness_selftest"):
        if key in profile:
            config[key] = profile[key]
    return machine.fill(config)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """Shared CLI flags: --compute-profile, --compute-backend and --max-cpus."""
    parser.add_argument("--compute-profile", type=Path, metavar="FILE",
                        help="Compute profile JSON (default: configs/compute.local.json when present)")
    parser.add_argument("--compute-backend", choices=BACKENDS,
                        help="Where compute jobs run: local processes, Slurm, or auto (Slurm when available)")
    parser.add_argument("--max-cpus", type=int, help="Local backend: CPUs in use at once on this machine, across runs")


def apply_arguments(config: dict, args) -> dict:
    apply_profile(config, load_profile(getattr(args, "compute_profile", None)))
    compute = config.setdefault("compute", {})
    if getattr(args, "compute_backend", None):
        compute["backend"] = args.compute_backend
    if getattr(args, "max_cpus", None) is not None:
        compute["max_cpus"] = args.max_cpus
    settings(config)  # validate early, before any API call
    return config


def passthrough(args) -> list[str]:
    """The same flags for a child command (benchmark and sample launch runs)."""
    flags = []
    for flag, value in (("--compute-profile", getattr(args, "compute_profile", None)), ("--compute-backend", getattr(args, "compute_backend", None)),
                        ("--max-cpus", getattr(args, "max_cpus", None))):
        if value is not None:
            flags += [flag, str(value)]
    return flags


def _host_cpus() -> int:
    try:
        return len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def settings(config: dict) -> dict:
    """Resolved compute settings: backend (and why), CPU cap, environment setup."""
    compute = dict(config.get("compute") or {})
    slurm = dict(config.get("slurm") or {})
    backend = compute.get("backend", "auto")
    if backend not in BACKENDS:
        raise ValueError(f"compute.backend must be one of {', '.join(BACKENDS)}")
    if backend == "auto":
        if shutil.which("sbatch") and slurm.get("account"):
            backend, reason = "slurm", "auto: sbatch is installed and the configuration names a Slurm account"
        else:
            backend, reason = "local", "auto: no Slurm scheduler or account, so jobs run on this machine"
    else:
        reason = "configured"
    max_cpus = compute.get("max_cpus", max(1, _host_cpus() // 2))
    if type(max_cpus) is not int or not 1 <= max_cpus <= 4096:
        raise ValueError("compute.max_cpus must be an integer between 1 and 4096")
    base = compute.get("modules")
    if base is None:
        # Older configurations name the Slurm Python module; it is loaded only on Slurm.
        base = [slurm["python_module"]] if backend == "slurm" and slurm.get("python_module") else []
    modules = list(dict.fromkeys([*base, *slurm.get("modules", []), *compute.get("extra_modules", [])]))
    for module in modules:
        if not re.fullmatch(MODULE_NAME, str(module)):
            raise ValueError(f"Invalid environment module {module!r}")
    setup = compute.get("setup", [])
    if not isinstance(setup, list) or any(not isinstance(line, str) or "\n" in line for line in setup):
        raise ValueError("compute.setup must be a list of single-line shell commands")
    environment = compute.get("environment") or slurm.get("environment")
    slots = Path(compute.get("slots_dir") or Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
                 / "instance_factory" / "cpu-slots") / socket.gethostname()
    return {"backend": backend, "reason": reason, "max_cpus": max_cpus, "slots_dir": str(slots),
            "modules": modules, "purge_modules": backend == "slurm" and bool(modules),
            "environment": str(environment) if environment else None, "setup": setup}


def resources(config: dict) -> dict:
    """Requested resources; ``resources`` overrides the older ``slurm`` keys."""
    legacy = config.get("slurm") or {}
    merged = {key: legacy[key] for key in ("cpus", "memory", "time") if key in legacy}
    merged.update(config.get("resources") or {})
    merged.setdefault("cpus", 1)
    merged.setdefault("memory", "2G")
    merged.setdefault("time", "00:30:00")
    cpus = int(merged["cpus"])
    if not 1 <= cpus <= 64:
        raise ValueError("resources.cpus must be between 1 and 64")
    if not re.fullmatch(r"[0-9]+[KMGT]?", str(merged["memory"])):
        raise ValueError("resources.memory must look like 2G or 512M")
    seconds(merged["time"])
    return {"cpus": cpus, "memory": str(merged["memory"]), "time": str(merged["time"])}


def set_resources(config: dict, **values) -> None:
    """Set ``config``'s resources without touching configs it was shallow-copied from or into."""
    config["resources"] = {**(config.get("resources") or {}), **{key: value for key, value in values.items() if value is not None}}


def seconds(limit: str) -> int:
    """Slurm-style time limit (MM:SS, HH:MM:SS or D-HH:MM:SS) in seconds."""
    match = re.fullmatch(r"(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+)", str(limit))
    if not match:
        raise ValueError(f"Invalid time limit {limit!r}; use HH:MM:SS")
    days, hours, minutes, secs = (int(part or 0) for part in match.groups())
    return ((days * 24 + hours) * 60 + minutes) * 60 + secs


def time_budget(seeds: int, solve_limit: float, extra_solves: int = 0, extra_seconds: float = 0) -> str:
    """Job time limit. Per seed: the solve plus up to 30 s LP relaxation and 30 s witness completion."""
    total = seeds * (solve_limit + 60) + extra_solves * solve_limit + extra_seconds + 300
    minutes = max(5, int((total + 59) // 60))
    return f"{minutes // 60:02d}:{minutes % 60:02d}:00"


# --------------------------------------------------------------------------- job script

def credential_files() -> list[Path]:
    """The provider files the sandbox hides: an ``api.txt`` an earlier version kept in the repository, the file
    OPTLIB_CREDENTIALS names and those named on the command line. The provider of the environment has no file; the job
    script unsets its key."""
    named = machine.credentials()
    return [ROOT / "api.txt", *([named.resolve()] if named else []), *SANDBOX_MASKS]


def sandbox_script(run: Path, config: dict) -> Path | None:
    """Write the wrapper that cuts network access and hides local credentials from generated code."""
    mode = config.get("sandbox", "unshare")
    if mode == "none" or machine.setting("SANDBOXED") == "1":
        return None  # inside the sandbox already: what runs here inherits it
    if mode != "unshare":
        raise ValueError("sandbox must be unshare or none")
    environment = settings(config)["environment"]
    needed = [run.resolve(), ROOT, *([Path(environment)] if environment else [])]
    masks = [*credential_files(), ROOT / ".factory", *sorted(ROOT.glob("configs/*.local.json"))]
    lines = ["#!/bin/bash", "# Generated code runs here without network access and with local credentials hidden.",
             "set -euo pipefail"]
    if not any(str(path).startswith("/home/") for path in needed):
        lines.append("mount -t tmpfs -o size=1m,mode=755 none /home")
    for path in dict.fromkeys(str(Path(p)) for p in masks):
        quoted = shlex.quote(path)
        lines.append(f'if [ -d {quoted} ]; then mount -t tmpfs -o size=1m,mode=700 none {quoted}; '
                     f'elif [ -e {quoted} ]; then mount --bind /dev/null {quoted}; fi')
    lines += ["ulimit -f 4194304", f"export {SANDBOXED}=1", 'exec "$@"', ""]
    script = run / "sandbox.sh"
    script.write_text("\n".join(lines))
    return script


def _environment_lines(config: dict) -> list[str]:
    resolved = settings(config)
    lines = []
    if resolved["modules"]:
        if resolved["purge_modules"]:
            lines.append("module purge")
        lines.append("module load " + " ".join(shlex.quote(module) for module in resolved["modules"]))
    if resolved["environment"]:
        lines.append(f"source {shlex.quote(str(Path(resolved['environment']) / 'bin/activate'))}")
    elif resolved["backend"] == "local":
        # Without a configured environment, local jobs use the orchestrator's own interpreter.
        if sys.prefix != sys.base_prefix:
            lines.append(f"source {shlex.quote(str(Path(sys.prefix) / 'bin/activate'))}")
        else:
            lines.append(f'export PATH={shlex.quote(str(Path(sys.executable).parent))}:"$PATH"')
    return lines + list(resolved["setup"])


def harness_fingerprint(config: dict) -> str:
    """Hash of the trusted code, the tests and the compute environment (setup and installed packages).

    The full test suite runs once per fingerprint in a compute job; later jobs run the quick
    ``selftest``. Any change to the code, the tests, the environment setup or the installed packages
    (for example installing an optional solver) changes the fingerprint.
    """
    digest = hashlib.sha256()
    files = [*ROOT.glob("instance_factory/**/*"), *ROOT.glob("tests/**/*")]
    for path in sorted(p for p in files if p.is_file() and "__pycache__" not in p.parts and p.suffix not in {".pyc", ".pyo"}):
        digest.update(str(path.relative_to(ROOT)).encode() + b"\0" + path.read_bytes() + b"\0")
    resolved = settings(config)
    environment = Path(resolved["environment"] or sys.prefix)
    packages = sorted(p.name for p in environment.glob("lib/python*/site-packages/*.dist-info"))
    digest.update(json.dumps([resolved["backend"], str(environment), resolved["modules"], resolved["setup"], packages]).encode())
    return digest.hexdigest()[:32]


def _slurm_header(config: dict, array_size: int | None) -> str:
    slurm, request = config.get("slurm") or {}, resources(config)
    for name in ("account", "partition"):
        if not re.fullmatch(SLURM_SETTING, str(slurm.get(name, ""))):
            raise ValueError(f"The Slurm backend needs slurm.{name} (letters, digits and ._/:- only)")
    log = "%A_%a" if array_size else "%j"
    return (f"#SBATCH --job-name=mipfactory\n#SBATCH --account={slurm['account']}\n#SBATCH --partition={slurm['partition']}\n"
            f"#SBATCH --time={request['time']}\n#SBATCH --nodes=1\n#SBATCH --ntasks=1\n#SBATCH --cpus-per-task={request['cpus']}\n"
            f"#SBATCH --mem={request['memory']}\n#SBATCH --output=logs/%x-{log}.out\n#SBATCH --error=logs/%x-{log}.err\n"
            + (f"#SBATCH --array=0-{array_size - 1}\n" if array_size else ""))


def job_script(run: Path, config: dict, generator: Path, *, module: str | None = None,
               module_args: list[str] | None = None, array_size: int | None = None) -> Path:
    """The job script every backend runs: environment, self-test, then the sandboxed worker."""
    resolved = settings(config)
    resources(config)
    (run / "logs").mkdir(parents=True, exist_ok=True)
    worker_module = module or "instance_factory.generic_worker"
    arguments = module_args if module_args is not None else [
        "--run-dir", str(run), "--generator", str(generator), "--config", str(run / "config.json")]
    if array_size:
        arguments = [*arguments, "--chunk-index", "${OPTLIB_TASK_INDEX}"]
    rendered = " ".join(argument if argument.startswith("${") else shlex.quote(argument) for argument in arguments)
    wrapper = sandbox_script(run, config)
    sandbox = f"unshare --user --map-root-user --net --mount --fork bash {shlex.quote(str(wrapper))} " if wrapper else ""
    launch = "srun " if resolved["backend"] == "slurm" else ""
    header = _slurm_header(config, array_size) if resolved["backend"] == "slurm" else ""
    mode = config.get("harness_selftest", "auto")
    if mode not in {"auto", "quick", "full"}:
        raise ValueError("harness_selftest must be auto, quick or full")
    fingerprint = harness_fingerprint(config)
    stamp = HARNESS_STAMPS / fingerprint
    status = shlex.quote(str(run / STATUS_DIR))
    full = (f"{launch}python -m pytest {shlex.quote(str(ROOT / 'tests'))} -q\n"
            f"  mkdir -p {shlex.quote(str(stamp.parent))} && touch {shlex.quote(str(stamp))} || true")
    quick = (f'echo "harness: full test suite already passed for fingerprint {fingerprint}; quick self-test"\n'
             f"  {launch}python -m instance_factory.selftest")
    selftest = {"quick": f"  {quick}", "full": f"  {full}",
                "auto": f"if [ -f {shlex.quote(str(stamp))} ]; then\n  {quick}\nelse\n  {full}\nfi"}[mode]
    if mode != "auto":
        selftest = "if true; then\n" + selftest + "\nfi"
    environment = "\n".join(_environment_lines(config))
    broker = ""
    if wrapper and solvers.needs_broker(config):
        # The solver's license server is out of the sandbox's reach: a broker outside it solves for the worker.
        broker = (
            'solver_socket="/tmp/optlib-solver-$OPTLIB_JOB_ID-$OPTLIB_TASK_INDEX-$$.sock"\n'
            'python -m instance_factory solvers serve --socket "$solver_socket"'
            + "".join(f" --solver {name}" for name in solvers.brokered(config)) + ' &\n'
            "solver_broker=$!\n"
            'for _ in $(seq 600); do [ -S "$solver_socket" ] || ! kill -0 "$solver_broker" 2>/dev/null && break; sleep 0.1; done\n'
            '[ -S "$solver_socket" ] || { echo "The solver broker did not start (see its error above)"; exit 1; }\n'
            f'export {solvers.BROKER_SOCKET}="$solver_socket"\n')
    script = run / JOB_SCRIPT
    script.write_text(f"""#!/bin/bash
{header}set -euo pipefail
cd {shlex.quote(str(run))}
export OPTLIB_TASK_INDEX="${{SLURM_ARRAY_TASK_ID:-${{OPTLIB_TASK_INDEX:-0}}}}"
export OPTLIB_JOB_ID="${{SLURM_JOB_ID:-${{OPTLIB_JOB_ID:-unknown}}}}"
started="$(date -u +%FT%TZ)"
mkdir -p {status}
# Every exit, including a failed environment setup, leaves a status file: completion and success are
# read from it, whatever ran the job.
finish() {{
  code=$?
  if [ -n "${{solver_broker:-}}" ]; then kill "$solver_broker" 2>/dev/null || true; fi
  file={status}/task_"$OPTLIB_TASK_INDEX".json
  printf '{{"task": %s, "exit": %s, "start": "%s", "end": "%s", "host": "%s", "job_id": "%s"}}\\n' \\
    "$OPTLIB_TASK_INDEX" "$code" "$started" "$(date -u +%FT%TZ)" "$(hostname)" "$OPTLIB_JOB_ID" > "$file.tmp" && mv "$file.tmp" "$file"
  echo "job_id=$OPTLIB_JOB_ID task=$OPTLIB_TASK_INDEX end=$(date -u +%FT%TZ) exit=$code"
  exit "$code"
}}
trap finish EXIT
echo "job_id=$OPTLIB_JOB_ID task=$OPTLIB_TASK_INDEX host=$(hostname) start=$started"
{environment}
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
export PYTHONPATH={shlex.quote(str(ROOT))}
export PYTHONDONTWRITEBYTECODE=1
for name in $(compgen -e); do case $name in *_API_KEY) unset "$name";; esac; done
python --version
python -c 'import pyscipopt; print("pyscipopt=" + pyscipopt.__version__)'
{selftest}
{broker}touch {shlex.quote(str(run / READY_MARKER))}
{launch}{sandbox}python -m {worker_module} {rendered}
""")
    return script


def request_cancel(run: Path) -> None:
    """Stop the job of one job directory, or keep it from being submitted; its runner returns soon after."""
    (run / CANCEL_MARKER).touch()


def cancel_requested(run: Path) -> bool:
    return (run / CANCEL_MARKER).exists()


def _cancelled_before_submission(run: Path, count: int) -> tuple[str, list[dict]]:
    event(run, "job_state", job_id="not_submitted", state="CANCELLED")
    return "not_submitted", [{"task": index, "state": "CANCELLED", "exit": None} for index in range(count)]


def read_status(run: Path, index: int) -> dict | None:
    path = run / STATUS_DIR / f"task_{index}.json"
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


# --------------------------------------------------------------------------- local backend

SANDBOX_UNAVAILABLE = ("The unshare sandbox is not permitted on this machine (user namespaces are disabled), so generated "
                       "code cannot be isolated here. Run on a machine that allows it, or set \"sandbox\": \"none\" in the "
                       "compute profile (or pass --sandbox none) to run generated code without network isolation and "
                       "without hidden credential files.")
_unshare: dict[str, bool] = {}


def unshare_works() -> bool:
    """Whether this machine lets an unprivileged user create the sandbox's namespaces (tested once)."""
    if "ok" not in _unshare:
        try:
            probe = subprocess.run(["unshare", "--user", "--map-root-user", "--net", "--mount", "true"],
                                   capture_output=True, timeout=10)
            _unshare["ok"] = probe.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            _unshare["ok"] = False
    return _unshare["ok"]


@contextmanager
def cpu_slots(directory: Path, count: int, capacity: int, poll: float = 1.0):
    """Hold ``count`` of ``capacity`` CPU slots on this host; every run of this user shares the pool.

    Slots are lock files: a crashed holder releases its slots with its file descriptors.
    """
    if count > capacity:
        raise ValueError(f"A task needs {count} CPUs but compute.max_cpus is {capacity}")
    directory.mkdir(parents=True, exist_ok=True)
    held: list[int] = []
    try:
        while True:
            for index in range(capacity):
                if len(held) == count:
                    break
                descriptor = os.open(directory / f"slot_{index}", os.O_RDWR | os.O_CREAT, 0o600)
                try:
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    held.append(descriptor)
                except BlockingIOError:
                    os.close(descriptor)
            if len(held) == count:
                break
            for descriptor in held:  # never hold part of a request while waiting
                os.close(descriptor)
            held = []
            time.sleep(poll)
        yield
    finally:
        for descriptor in held:
            os.close(descriptor)


class LocalBackend:
    name = "local"

    def __init__(self, resolved: dict):
        self.resolved = resolved

    def check(self, sandbox: str = "unshare") -> None:
        host = socket.gethostname()
        if machine.login_node(host) and not machine.setting("ALLOW_LOCAL_COMPUTE"):
            raise RuntimeError(f"The local compute backend refuses to run on login node {host}; use Slurm "
                               "(--compute-backend slurm) or run from a compute node or server")
        # Local jobs run on this machine, so the sandbox can be tested here, before any model call.
        if sandbox == "unshare" and not unshare_works():
            raise RuntimeError(SANDBOX_UNAVAILABLE)

    def run(self, run: Path, script: Path, config: dict, array_size: int | None, timeout: float) -> tuple[str, list[dict]]:
        self.check(config.get("sandbox", "unshare"))
        request = resources(config)
        limit = min(seconds(request["time"]), timeout)
        job_id = "local-" + uuid.uuid4().hex[:12]
        count = array_size or 1
        if cancel_requested(run):
            return _cancelled_before_submission(run, count)
        write_json(run / "job.json", {"job_id": job_id, "backend": "local", "array_size": array_size,
                                      "submitted_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                                      "max_cpus": self.resolved["max_cpus"], "cpus_per_task": request["cpus"]})
        event(run, "job_submitted", job_id=job_id)
        processes: dict[int, subprocess.Popen] = {}
        lock = threading.Lock()
        cancelled = threading.Event()

        def task(index: int) -> dict:
            with cpu_slots(Path(self.resolved["slots_dir"]), request["cpus"], self.resolved["max_cpus"]):
                if cancelled.is_set() or cancel_requested(run):
                    return {"task": index, "state": "CANCELLED", "exit": None}
                environment = {**os.environ, "OPTLIB_JOB_ID": job_id, "OPTLIB_LOCAL_JOB_ID": job_id,
                               "OPTLIB_TASK_INDEX": str(index)}
                for name in ("SLURM_JOB_ID", "SLURM_ARRAY_TASK_ID"):
                    environment.pop(name, None)
                with (run / "logs" / f"local-{index}.out").open("w") as out, (run / "logs" / f"local-{index}.err").open("w") as err:
                    # Own process group: a time-out or cancellation stops the whole task tree.
                    process = subprocess.Popen(["bash", str(script)], cwd=run, env=environment, stdout=out, stderr=err,
                                               start_new_session=True)
                    with lock:
                        processes[index] = process
                        write_json(run / "local_tasks.json", {"job_id": job_id, "process_groups": {
                            str(i): p.pid for i, p in processes.items()}})
                    event(run, "job_state", job_id=job_id, state=f"RUNNING task {index}", source="local")
                    deadline, state = time.monotonic() + limit, None
                    while process.poll() is None:
                        if cancel_requested(run):
                            _stop(process.pid, grace=3)
                            state = "CANCELLED"
                        elif time.monotonic() > deadline:
                            _stop(process.pid)
                            state = "TIMEOUT"
                        else:
                            time.sleep(0.5)
                    process.wait()
                    state = state or ("COMPLETED" if process.returncode == 0 else "FAILED")
            if cancelled.is_set():
                state = "CANCELLED"
            event(run, "job_state", job_id=job_id, state=f"{state} task {index}", exit_code=f"{process.returncode}:0", source="local")
            return {"task": index, "state": state, "exit": process.returncode}

        previous = {}

        def stop_all(signum, frame):
            # A cancelled orchestrator stops its tasks, which run in their own process groups.
            cancelled.set()
            with lock:
                for process in processes.values():
                    _stop(process.pid, grace=0)
            handler = previous.get(signum)
            if callable(handler):
                handler(signum, frame)
            raise KeyboardInterrupt(f"Stopped by signal {signum}")

        if threading.current_thread() is threading.main_thread():
            for signum in (signal.SIGTERM, signal.SIGINT):
                previous[signum] = signal.signal(signum, stop_all)
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(count, self.resolved["max_cpus"])) as pool:
                outcomes = list(pool.map(task, range(count)))
        finally:
            for signum, handler in previous.items():
                signal.signal(signum, handler)
        return job_id, outcomes


def _stop(pid: int, grace: float = 10.0) -> None:
    for signum in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pid, signum)
        except (ProcessLookupError, PermissionError):
            return
        deadline = time.monotonic() + grace
        while time.monotonic() < deadline:
            try:
                os.killpg(pid, 0)
            except (ProcessLookupError, PermissionError):
                return
            time.sleep(0.2)


# --------------------------------------------------------------------------- Slurm backend

QUEUE_REFRESH = 180.0  # seconds between this user's squeue calls, shared by every waiting process


def queue_file() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "instance_factory" / "slurm-queue.json"


def queue_snapshot(refresh: float = QUEUE_REFRESH) -> tuple[float, dict[str, list[str]]]:
    """This user's queued jobs as (time taken, {job ID: ["STATE|REASON", ...]}), array tasks under their job ID.

    One ``squeue -u`` call serves every waiting process of the user, on any login node, and is repeated at most every
    ``refresh`` seconds: the scheduler load stays the same however many jobs are waited on.
    """
    path = queue_file()

    def load() -> tuple[float, dict]:
        try:
            saved = json.loads(path.read_text())
            return float(saved["taken"]), dict(saved["jobs"])
        except (OSError, ValueError, KeyError, TypeError):
            return float("-inf"), {}

    taken, jobs = load()
    if time.time() - taken < refresh:
        return taken, jobs
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.parent / "slurm-queue.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # one process asks the scheduler; the others wait and read its answer
        taken, jobs = load()
        if time.time() - taken < refresh:
            return taken, jobs
        taken, jobs = time.time(), {}
        for line in slurm_command(["squeue", "-h", "-u", getpass.getuser(), "-o", "%F|%T|%R"]).splitlines():
            job, _, state = line.strip().partition("|")
            if job:
                jobs.setdefault(job, []).append(state)
        scratch = path.with_name(f"{path.name}.{os.getpid()}")
        scratch.write_text(json.dumps({"taken": taken, "jobs": jobs}))
        scratch.replace(path)
        return taken, jobs


def queue_state(job_id: str, submitted: float) -> str | None:
    """The job's queue lines ("STATE|REASON"), "" once it has left the queue, None until a snapshot postdates it."""
    taken, jobs = queue_snapshot()
    return "\n".join(jobs.get(job_id, [])) if taken > submitted else None


# Controller errors that a later call usually does not repeat.
TRANSIENT_SLURM = re.compile(r"Socket timed out|Unable to contact slurm controller|Connection (?:refused|reset|timed out)"
                             r"|Transport endpoint|Resource temporarily unavailable|Zero Bytes were transmitted"
                             r"|slurm_load_jobs error|backup controller|Communication connection failure", re.I)


def slurm_command(args: list[str], cwd: Path | None = None, attempts: int = 4) -> str:
    """A Slurm command without side effects (sbatch --test-only, squeue, sacct), repeated after a transient error."""
    for attempt in range(attempts):
        try:
            return command(args, cwd=cwd)
        except RuntimeError as exc:
            if attempt == attempts - 1 or not TRANSIENT_SLURM.search(str(exc)):
                raise
            time.sleep(min(60, 5 * 3 ** attempt))
    raise AssertionError("unreachable")


def submit_job(run: Path, script: Path, attempts: int = 4) -> str:
    """sbatch --parsable, repeated after a transient error. Such an error can come after the job was queued, so the
    queue is searched for a job started in this directory before submitting again."""
    for attempt in range(attempts):
        try:
            return command(["sbatch", "--parsable", str(script)], cwd=run)
        except RuntimeError as exc:
            if attempt == attempts - 1 or not TRANSIENT_SLURM.search(str(exc)):
                raise
        time.sleep(min(60, 5 * 3 ** attempt))
        queued = slurm_command(["squeue", "-h", "-u", getpass.getuser(), "-o", "%F|%Z"])
        for line in queued.splitlines():
            job, _, directory = line.partition("|")
            if directory.strip() and Path(directory.strip()).resolve() == run.resolve():
                return job.strip()
    raise AssertionError("unreachable")


class SlurmBackend:
    name = "slurm"

    def __init__(self, resolved: dict):
        self.resolved = resolved

    def check(self, sandbox: str = "unshare") -> None:
        # The sandbox runs on compute nodes, which cannot be tested from here; `compute check` does.
        missing = [name for name in ("sbatch", "squeue", "sacct") if not shutil.which(name)]
        if missing:
            raise RuntimeError(f"The Slurm backend needs {', '.join(missing)} on PATH; use --compute-backend local "
                               "on a machine without Slurm")

    def run(self, run: Path, script: Path, config: dict, array_size: int | None, timeout: float) -> tuple[str, list[dict]]:
        self.check(config.get("sandbox", "unshare"))
        if cancel_requested(run):
            return _cancelled_before_submission(run, array_size or 1)
        # The preflight is repeated for each candidate so changed resource settings are always checked.
        preflight = slurm_command(["sbatch", "--test-only", str(script)], cwd=run)
        (run / "slurm_preflight.txt").write_text(preflight or "sbatch --test-only completed successfully (exit 0).\n")
        result = submit_job(run, script)
        job_id = result.split(";")[0].strip()
        if not job_id.isdigit():
            raise RuntimeError(f"Unexpected sbatch job ID: {result}")
        write_json(run / "job.json", {"job_id": job_id, "backend": "slurm", "array_size": array_size,
                                      "submitted_utc": dt.datetime.now(dt.timezone.utc).isoformat()})
        event(run, "job_submitted", job_id=job_id)
        submitted = time.time()
        count = array_size or 1
        start = time.monotonic()
        last_state, last_notice, gone, stopping = None, 0.0, None, False
        while True:
            # Status files say when tasks ended; the queue is consulted only for tasks still without one.
            if all(read_status(run, index) for index in range(count)):
                break
            if cancel_requested(run) and not stopping:
                subprocess.run(["scancel", job_id], capture_output=True, text=True, timeout=30)
                stopping = True
            seen = queue_state(job_id, submitted)
            raw = seen or ""
            # COMPLETING only waits for the node epilog; the status files are already final or never will be.
            active = ["SUBMITTED"] if seen is None else [line for line in raw.splitlines()
                                                         if line.strip() and not line.startswith("COMPLETING")]
            state = "submitted" if seen is None else ",".join(sorted(set(raw.splitlines()))) if array_size else raw
            if state != last_state or time.monotonic() - last_notice >= 45:
                event(run, "job_state", job_id=job_id, state=state or "left_queue_check_accounting")
                last_state, last_notice = state, time.monotonic()
            if active:
                gone = None
            elif stopping:
                break  # cancelled here: nothing more to wait for
            elif gone is None:
                gone = time.monotonic()
            elif time.monotonic() - gone > 15:
                break  # left the queue without a status file: it was killed (time limit, memory, node)
            if time.monotonic() - start > timeout:
                raise TimeoutError(f"Job {job_id} still queued/running; not cancelled. Inspect job.json and squeue.")
            time.sleep(3 if time.monotonic() - start < 300 else 10)
        names = [f"{job_id}_{index}" for index in range(array_size)] if array_size else [job_id]
        missing = [index for index in range(count) if not read_status(run, index)]
        accounting = ""
        for _ in range(8 if missing else 1):
            accounting = slurm_command(["sacct", "-j", job_id, "--parsable2", "--noheader",
                                        "--format=JobID,State,ExitCode,Elapsed,AllocCPUS,MaxRSS,NodeList"])
            rows = {line.split("|")[0]: line.split("|") for line in accounting.splitlines()}
            if all(rows.get(names[index], ["", ""])[1].split(" ")[0].rstrip("+") in TERMINAL for index in missing):
                break
            time.sleep(2)
        (run / "sacct.txt").write_text(accounting + "\n")
        rows = {line.split("|")[0]: line.split("|") for line in accounting.splitlines()}
        efficiency = subprocess.run(["seff", job_id], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (run / "seff.txt").write_text(efficiency.stdout)
        outcomes = []
        for index, name in enumerate(names):
            row = rows.get(name, [])
            state = row[1].split(" ")[0].rstrip("+") if len(row) > 1 else "LOST"
            outcomes.append({"task": index, "state": state, "slurm_exit": row[2] if len(row) > 2 else None})
        event(run, "job_state", job_id=job_id, source="sacct",
              state=outcomes[0]["state"] if not array_size else
              f"{sum(o['state'] == 'COMPLETED' for o in outcomes)}/{len(outcomes)} COMPLETED")
        return job_id, outcomes


BACKEND_CLASSES = {"local": LocalBackend, "slurm": SlurmBackend}


def backend(config: dict):
    resolved = settings(config)
    return BACKEND_CLASSES[resolved["backend"]](resolved)


# --------------------------------------------------------------------------- running jobs

def _elapsed(status: dict | None) -> str:
    if not status:
        return ""
    try:
        start = dt.datetime.fromisoformat(status["start"].replace("Z", "+00:00"))
        end = dt.datetime.fromisoformat(status["end"].replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return ""
    total = max(0, int((end - start).total_seconds()))
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def run_job(run: Path, config: dict, script: Path, timeout: float, array_size: int | None) -> dict:
    """Run the job and combine the status files with the backend's view of each task."""
    chosen = backend(config)
    job_id, outcomes = chosen.run(run, script, config, array_size, timeout)
    request = resources(config)
    tasks, rows = [], []
    for outcome in outcomes:
        status = read_status(run, outcome["task"])
        if status is not None:
            state = "COMPLETED" if status.get("exit") == 0 else (outcome["state"] if outcome["state"] in {"TIMEOUT", "CANCELLED"} else "FAILED")
            exit_code = status.get("exit")
        else:
            state, exit_code = (outcome["state"] if outcome["state"] in TERMINAL - {"COMPLETED"} else "LOST"), outcome.get("exit")
        tasks.append({"task": outcome["task"], "state": state, "exit": exit_code, "status": status})
        name = f"{job_id}_{outcome['task']}" if array_size else job_id
        rows.append("|".join([name, state, f"{exit_code if exit_code is not None else ''}:0", _elapsed(status),
                              str(request["cpus"]), "", (status or {}).get("host", "")]))
    # One accounting format for every backend (JobID|State|ExitCode|Elapsed|AllocCPUS|MaxRSS|NodeList).
    (run / "accounting.txt").write_text("\n".join(rows) + "\n")
    return {"job_id": job_id, "backend": chosen.name, "tasks": tasks,
            "success": all(task["state"] == "COMPLETED" for task in tasks)}


def accounting_rows(attempt: Path) -> list[list[str]]:
    """Accounting rows of an attempt (``accounting.txt``, or ``sacct.txt`` of older runs)."""
    for name in ("accounting.txt", "sacct.txt"):
        path = attempt / name
        if path.is_file():
            return [line.split("|") for line in path.read_text().splitlines() if line.strip()]
    return []


def cancel(directory: Path) -> dict:
    """Stop every recorded job of a run directory; returns per-job states and unconfirmed jobs."""
    slurm_jobs, local_groups = [], {}
    for path in [*directory.glob("attempt_*/job.json"), *directory.glob("attempt_*/*/job.json"),
                 *directory.glob("attempt_*/*/*/job.json")]:  # nested: difficulty calibration and its validation
        record = json.loads(path.read_text())
        job = str(record.get("job_id", ""))
        if record.get("backend", "slurm") == "slurm" and job.isdigit():
            slurm_jobs.append(job)
        tasks = path.parent / "local_tasks.json"
        if tasks.is_file():
            local_groups.update({f"{job}_{index}": pid for index, pid in json.loads(tasks.read_text())["process_groups"].items()})
    states, failures = {}, []
    for name, pid in local_groups.items():
        _stop(int(pid), grace=3)
        try:
            os.killpg(int(pid), 0)
            failures.append(name)
        except (ProcessLookupError, PermissionError):
            states[name] = "CANCELLED"
    if slurm_jobs:
        slurm_states, slurm_failures = _cancel_slurm(slurm_jobs)
        states.update(slurm_states)
        failures += slurm_failures
    return {"states": states, "failures": failures}


def _cancel_slurm(jobs: list[str]) -> tuple[dict, list[str]]:
    failures = []
    for job in jobs:
        try:
            result = subprocess.run(["scancel", job], capture_output=True, text=True, timeout=10)
            if result.returncode and "Invalid job id" not in result.stderr:
                failures.append(job)
        except (OSError, subprocess.TimeoutExpired):
            failures.append(job)
    active = []
    if not failures:
        for _ in range(4):
            try:
                result = subprocess.run(["squeue", "-h", "-j", ",".join(jobs), "-o", "%i|%T"],
                                        capture_output=True, text=True, timeout=10)
                if result.returncode:
                    failures.extend(jobs)
                    break
                active = result.stdout.strip().splitlines()
                if not active:
                    break
                time.sleep(0.5)
            except (OSError, subprocess.TimeoutExpired):
                failures.extend(jobs)
                break
    accounted = {}
    if not failures and not active:
        for _ in range(4):
            try:
                result = subprocess.run(["sacct", "-j", ",".join(jobs), "--parsable2", "--noheader",
                                         "--format=JobID,State,ExitCode"], capture_output=True, text=True, timeout=10)
                if result.returncode:
                    break
                for line in result.stdout.splitlines():
                    fields = line.split("|")
                    if len(fields) >= 3 and fields[0] in jobs:
                        accounted[fields[0]] = fields[1]
                if all(accounted.get(job, "").split(" ")[0].rstrip("+") in TERMINAL for job in jobs):
                    break
                time.sleep(0.5)
            except (OSError, subprocess.TimeoutExpired):
                break
        failures.extend(job for job in jobs if accounted.get(job, "").split(" ")[0].rstrip("+") not in TERMINAL)
    else:
        failures.extend(job for job in jobs if job not in failures)
    return accounted, failures


def preflight(config: dict) -> None:
    """Fail before any model call when jobs cannot run from here (no scheduler, login node, no sandbox)."""
    backend(config).check(config.get("sandbox", "unshare"))


def availability(config: dict) -> dict:
    """Whether jobs can be launched from here, for the server's health check."""
    try:
        resolved = settings(config)
        preflight(config)
        return {"available": True, "backend": resolved["backend"], "reason": resolved["reason"]}
    except (ValueError, RuntimeError) as exc:
        return {"available": False, "backend": (config.get("compute") or {}).get("backend", "auto"), "reason": str(exc)}


# --------------------------------------------------------------------------- compute check

def probe(run_dir: Path) -> dict:
    """Runs inside a check job's sandbox: what the generated code would see."""
    from .generic_validation import compute_job_id

    report = {"job_id": compute_job_id(), "host": socket.gethostname(), "python": sys.version.split()[0]}
    try:
        import pyscipopt
        report["pyscipopt"] = pyscipopt.__version__
    except ImportError as exc:
        report["pyscipopt"] = f"missing: {exc}"
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=3).close()
        report["network"] = "reachable"
    except OSError:
        report["network"] = "blocked"
    hidden = [path for path in credential_files() if path.exists()]
    report["credential_files_hidden"] = all(not path.is_file() or path.stat().st_size == 0 for path in hidden) if hidden else None
    write_json(run_dir / "results.json", {"success": True, "status": "passed", "probe": report})
    return report


def check(config: dict, run_dir: Path, timeout: float = 900) -> dict:
    """Submit a small job through the configured backend and report each step."""
    steps = []
    resolved = settings(config)
    steps.append({"step": "backend", "ok": True, "detail": f"{resolved['backend']} ({resolved['reason']})"
                  + (f", max_cpus={resolved['max_cpus']}" if resolved["backend"] == "local" else "")})
    try:
        preflight(config)
        steps.append({"step": "launch here", "ok": True, "detail": "allowed" + (
            "; the unshare sandbox works on this machine" if resolved["backend"] == "local" and config.get("sandbox", "unshare") == "unshare" else "")})
    except RuntimeError as exc:
        steps.append({"step": "launch here", "ok": False, "detail": str(exc)})
        return {"ok": False, "steps": steps}
    run_dir.mkdir(parents=True, exist_ok=False)
    probe_config = {**config, "instance": "custom"}
    set_resources(probe_config, time="00:15:00", cpus=1, memory="2G")
    write_json(run_dir / "config.json", probe_config)
    script = job_script(run_dir, probe_config, run_dir / "unused", module="instance_factory.compute",
                        module_args=["--probe", "--run-dir", str(run_dir)])
    started = time.monotonic()
    try:
        outcome = run_job(run_dir, probe_config, script, timeout, None)
    except (RuntimeError, TimeoutError, ValueError) as exc:
        steps.append({"step": "job", "ok": False, "detail": str(exc)[:500]})
        return {"ok": False, "steps": steps}
    task = outcome["tasks"][0]
    steps.append({"step": "job", "ok": task["status"] is not None,
                  "detail": f"{outcome['backend']} job {outcome['job_id']}: {task['state']} in {time.monotonic() - started:.0f} s"
                  + ("" if task["status"] else "; no status file (the job never started or was killed)")})
    ready = (run_dir / READY_MARKER).exists()
    logs = "\n".join(path.read_text()[-1500:] for path in sorted((run_dir / "logs").glob("*")))
    steps.append({"step": "environment and harness self-test", "ok": ready,
                  "detail": "passed" if ready else "failed; log tail:\n" + logs[-1500:]})
    results = run_dir / "results.json"
    report = json.loads(results.read_text()).get("probe", {}) if results.is_file() else {}
    steps.append({"step": "results read back", "ok": bool(report),
                  "detail": json.dumps(report) if report else "no results.json; log tail:\n" + logs[-1200:]})
    if not report and ready and "unshare:" in logs:
        steps.append({"step": "sandbox", "ok": False, "detail": SANDBOX_UNAVAILABLE})
    sandbox = config.get("sandbox", "unshare")
    if report:
        isolated = report.get("network") == "blocked"
        steps.append({"step": "sandbox", "ok": isolated or sandbox == "none",
                      "detail": (f"{sandbox}: network {report.get('network')}, credential files hidden: "
                                 f"{report.get('credential_files_hidden')}")
                      + ("" if isolated else "; generated code would have network access")})
    return {"ok": all(step["ok"] for step in steps), "steps": steps, "run_dir": str(run_dir)}


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="instance_factory compute", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", nargs="?", choices=["show", "check"], default="show")
    parser.add_argument("--config", type=Path, default=ROOT / "configs/default.json",
                        help="Run configuration whose compute settings are used (default configs/default.json)")
    parser.add_argument("--sandbox", choices=["unshare", "none"])
    parser.add_argument("--run-dir", type=Path, help="check: directory for the test job (default under cache/compute-check)")
    parser.add_argument("--probe", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--chunk-index", type=int, help=argparse.SUPPRESS)  # array tasks of a probe
    add_arguments(parser)
    args = parser.parse_args(argv)
    if args.probe:
        directory = args.run_dir.resolve()
        print(json.dumps(probe(directory if args.chunk_index is None else directory / "chunks" / f"chunk_{args.chunk_index}")))
        return
    config = json.loads(args.config.read_text())
    try:
        apply_arguments(config, args)
    except ValueError as exc:
        parser.error(str(exc))
    if args.sandbox:
        config["sandbox"] = args.sandbox
    resolved = settings(config)
    if args.action == "show":
        print(json.dumps({**resolved, "resources": resources(config), "sandbox": config.get("sandbox", "unshare"),
                          "profile": str(args.compute_profile or (PROFILE if PROFILE.is_file() else "none"))}, indent=2))
        return
    run_dir = (args.run_dir or ROOT / "cache" / "compute-check" / dt.datetime.now().strftime("%Y%m%d-%H%M%S")).resolve()
    result = check(config, run_dir)
    for step in result["steps"]:
        print(f"[{'ok' if step['ok'] else 'FAIL'}] {step['step']}: {step['detail']}")
    print("compute check " + ("passed" if result["ok"] else "failed") + (f" ({result.get('run_dir')})" if result.get("run_dir") else ""))
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
