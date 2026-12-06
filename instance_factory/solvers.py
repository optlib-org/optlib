"""Pluggable MILP solvers with one result shape, used for validation, labels, calibration and cross-checks.

Built in: SCIP (PySCIPOpt, required), HiGHS (``highspy``), COPT (``coptpy`` plus a license file; it also solves the SDP
collection's SDPA files), BRISK (a C program built from its source; the SDP collection's default solver, which reads
SDPA files) and Gurobi (``gurobipy`` plus a license;
on a cluster with a Gurobi license module, load it in the compute job). HiGHS, COPT, BRISK and Gurobi are optional:
the operator decides whether to install them with ``python -m instance_factory solvers install NAME``,
and ``python -m instance_factory solvers`` lists what is installed. Other solvers plug in as
``name -> "package.module:function"`` or ``"/path/file.py:function"`` (config ``solver.plugins`` or
``--solver-plugin``). An adapter is called as ``function(path, time_limit, *, threads=1,
with_values=True, details=False)`` on an MPS file (callers may add ``mip_gap=`` for a common relative optimality
gap; otherwise each solver uses its default: SCIP 0, HiGHS and Gurobi 1e-4) and returns the dict described by ``RESULT_KEYS``:
``status`` is one of optimal, time_limit, infeasible, unbounded, infeasible_or_unbounded or other, and
``values`` maps variable names to the best solution when ``with_values`` is set. Validation rechecks
every returned solution independently, so an adapter is trusted only to report what it found.

Solving is compute work: call these only inside a compute job (any backend; see ``compute``).
"""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import math
import os
import re
import shlex
import socket
import subprocess
import sys
from pathlib import Path

from . import machine

RESULT_KEYS = ("solver", "version", "raw_status", "status", "sense", "has_solution", "objective", "dual_bound",
               "gap", "seconds", "nodes", "values")
STATUSES = ("optimal", "time_limit", "infeasible", "unbounded", "infeasible_or_unbounded", "other")
_PLUGINS: dict[str, object] = {}
GUROBI_LICENSE = ("Gurobi needs a license in the compute jobs: set GRB_LICENSE_FILE, or pass --module gurobi/VERSION "
                  "where the cluster provides a license module. Without a license gurobipy only solves small models. "
                  "Install the gurobipy release that matches the license, e.g. 'solvers install gurobi==11.0.1' "
                  "for a gurobi/11.0.1 license module.")
# Built-in solvers that are not installed by default; the operator chooses whether to install them.
COPT_LICENSE = ("COPT needs a license: license.dat and license.key in the home directory, in ~/copt or in the directory "
                "COPT_LICENSE_DIR names, for the coptpy release the license states. A sandboxed job reaches it through "
                "a broker outside the sandbox.")
OPTIONAL = {
    "highs": {"module": "highspy", "distribution": "highspy", "requirement": "highspy==1.11.0", "license": None},
    "gurobi": {"module": "gurobipy", "distribution": "gurobipy", "requirement": "gurobipy", "license": GUROBI_LICENSE},
    # COPT solves MILPs, QPs and the SDP collection's semidefinite programs, whose SDPA files it reads.
    "copt": {"module": "coptpy", "distribution": "coptpy", "requirement": "coptpy==8.0.6", "license": COPT_LICENSE},
    # BRISK, the SDP collection's solver, is a C program built from its source (``install_brisk``), not a package.
    "brisk": {"module": None, "distribution": None, "requirement": None, "license": None},
}
VERSION = r"[0-9][0-9A-Za-z.+!-]{0,40}"
# Solvers whose license lies out of the sandbox's reach: checked out from a server over the network (a cluster's Gurobi
# uses a token server), or a license file in the home directory, which the sandbox masks (COPT). In a sandboxed job these
# solve in a broker outside the sandbox (``serve``), reached through a Unix socket named by BROKER_SOCKET.
NETWORK_LICENSED = {"gurobi", "copt"}
BROKER_SOCKET = "OPTLIB_SOLVER_SOCKET"
BROKER_OPTIONS = {"threads", "with_values", "details", "mip_gap"}


def _installed(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


def available() -> list[str]:
    """Built-in solvers whose Python package (BRISK: whose program) is installed, then registered plugins (licenses are
    checked when solving)."""
    names = ["scip"]
    names += [name for name, item in OPTIONAL.items()
              if (_installed(item["module"]) if item["module"] else brisk_binary() is not None)]
    return names + [name for name in _PLUGINS if name not in names]


def not_installed(name: str) -> str:
    return (f"Solver {name} is not installed; install it with 'python -m instance_factory solvers install {name}'"
            + (" (it also needs a license)" if OPTIONAL.get(name, {}).get("license") else ""))


def register(name: str, function) -> None:
    if not name or not name.replace("_", "").replace("-", "").isalnum():
        raise ValueError(f"Invalid solver name {name!r}")
    if name in BUILTIN:
        raise ValueError(f"{name} is a built-in solver")
    _PLUGINS[name] = function


def load_plugins(specs: dict | None) -> None:
    """Register operator-configured adapters given as ``"package.module:function"`` or ``"/path/file.py:function"``."""
    for name, spec in (specs or {}).items():
        if not isinstance(spec, str) or ":" not in spec:
            raise ValueError(f"Solver plugin {name} must be 'module:function' or '/path/file.py:function'")
        target, function = spec.rsplit(":", 1)
        if target.endswith(".py"):
            location = importlib.util.spec_from_file_location(f"optlib_solver_{name}", target)
            if location is None or location.loader is None:
                raise ValueError(f"Cannot load solver plugin file {target}")
            module = importlib.util.module_from_spec(location)
            location.loader.exec_module(module)
        else:
            module = importlib.import_module(target)
        if not callable(getattr(module, function, None)):
            raise ValueError(f"Solver plugin {name}: {target} has no function {function}")
        register(name, getattr(module, function))


def _finite(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and abs(value) < 1e19 else None


def _first_solution_seconds(model):
    """Earliest time among retained solutions (SCIP keeps a bounded solution store)."""
    try:
        times = [float(model.getSolTime(solution)) for solution in model.getSols()]
    except Exception:
        return None
    return min(times) if times else None


def solve_scip(path: Path, time_limit: float, *, threads: int = 1, with_values: bool = True, details: bool = False,
               mip_gap: float | None = None) -> dict:
    import pyscipopt

    model = pyscipopt.Model()
    model.hideOutput()
    try:
        model.readProblem(str(path))
        model.setRealParam("limits/time", float(time_limit))
        model.setIntParam("parallel/maxnthreads", threads)
        model.setIntParam("lp/threads", threads)
        if mip_gap is not None:
            model.setRealParam("limits/gap", float(mip_gap))
        getattr(model, "optimizeNogil", model.optimize)()  # lets concurrent solves in one process run in parallel
        raw = str(model.getStatus())
        has_solution = model.getNSols() > 0
        result = {"solver": "scip", "version": pyscipopt.__version__, "raw_status": raw,
                  "status": {"optimal": "optimal", "timelimit": "time_limit", "infeasible": "infeasible",
                             "unbounded": "unbounded", "inforunbd": "infeasible_or_unbounded"}.get(raw, "other"),
                  "sense": model.getObjectiveSense(), "has_solution": has_solution,
                  "objective": _finite(model.getObjVal()) if has_solution else None,
                  "dual_bound": _finite(model.getDualbound()), "gap": _finite(model.getGap()) if has_solution else None,
                  "seconds": float(model.getSolvingTime()), "nodes": int(model.getNNodes()), "values": None}
        if details:
            result["first_solution_seconds"] = _first_solution_seconds(model) if has_solution else None
        if has_solution and with_values:
            best = model.getBestSol()
            result["values"] = {var.name: float(model.getSolVal(best, var)) for var in model.getVars(transformed=False)}
        return result
    finally:
        model.freeProb()


def solve_highs(path: Path, time_limit: float, *, threads: int = 1, with_values: bool = True, details: bool = False,
                mip_gap: float | None = None) -> dict:
    import highspy

    highs = highspy.Highs()
    highs.setOptionValue("output_flag", False)
    highs.setOptionValue("time_limit", float(time_limit))
    highs.setOptionValue("threads", int(threads))
    if mip_gap is not None:
        highs.setOptionValue("mip_rel_gap", float(mip_gap))
    if highs.readModel(str(path)) != highspy.HighsStatus.kOk:
        raise ValueError(f"HiGHS could not read {path}")
    highs.run()
    status = highs.getModelStatus()
    info = highs.getInfo()
    statuses = {highspy.HighsModelStatus.kOptimal: "optimal", highspy.HighsModelStatus.kTimeLimit: "time_limit",
                highspy.HighsModelStatus.kInfeasible: "infeasible", highspy.HighsModelStatus.kUnbounded: "unbounded",
                highspy.HighsModelStatus.kUnboundedOrInfeasible: "infeasible_or_unbounded"}
    has_solution = int(info.primal_solution_status) == 2
    lp = highs.getLp()
    result = {"solver": "highs", "version": highs.version() if hasattr(highs, "version") else None,
              "raw_status": highs.modelStatusToString(status), "status": statuses.get(status, "other"),
              "sense": "maximize" if lp.sense_ == highspy.ObjSense.kMaximize else "minimize",
              "has_solution": has_solution, "objective": _finite(info.objective_function_value) if has_solution else None,
              "dual_bound": _finite(info.mip_dual_bound), "gap": _finite(info.mip_gap) if has_solution else None,
              "seconds": float(highs.getRunTime()), "nodes": int(info.mip_node_count), "values": None}
    if details:
        result["first_solution_seconds"] = None  # not exposed by highspy without callbacks
    if has_solution and with_values:
        result["values"] = dict(zip(lp.col_names_, (float(v) for v in highs.getSolution().col_value)))
    return result


def solve_gurobi(path: Path, time_limit: float, *, threads: int = 1, with_values: bool = True, details: bool = False,
                 mip_gap: float | None = None) -> dict:
    import gurobipy as gp

    GRB = gp.GRB
    env = gp.Env(params={"OutputFlag": 0})  # raises GurobiError with Gurobi's message when no license is available
    model = None
    try:
        model = gp.read(str(path), env=env)
        model.Params.TimeLimit = float(time_limit)
        model.Params.Threads = int(threads)
        if mip_gap is not None:
            model.Params.MIPGap = float(mip_gap)
        model.optimize()
        raw = model.Status
        statuses = {GRB.OPTIMAL: "optimal", GRB.TIME_LIMIT: "time_limit", GRB.INFEASIBLE: "infeasible",
                    GRB.UNBOUNDED: "unbounded", GRB.INF_OR_UNBD: "infeasible_or_unbounded"}
        has_solution = model.SolCount > 0

        def attribute(name):
            try:
                return _finite(getattr(model, name))
            except Exception:  # attribute unavailable for this status
                return None

        result = {"solver": "gurobi", "version": ".".join(str(part) for part in gp.gurobi.version()),
                  "raw_status": str(raw), "status": statuses.get(raw, "other"),
                  "sense": "maximize" if model.ModelSense == GRB.MAXIMIZE else "minimize", "has_solution": has_solution,
                  "objective": attribute("ObjVal") if has_solution else None, "dual_bound": attribute("ObjBound"),
                  "gap": attribute("MIPGap") if has_solution else None, "seconds": float(model.Runtime),
                  "nodes": int(attribute("NodeCount") or 0), "values": None}
        if details:
            result["first_solution_seconds"] = None  # needs a callback; not recorded
        if has_solution and with_values:
            result["values"] = {var.VarName: float(var.X) for var in model.getVars()}
        return result
    finally:
        if model is not None:
            model.dispose()
        env.dispose()


COPT_STATUSES = {1: "optimal", 2: "infeasible", 3: "unbounded", 4: "infeasible_or_unbounded", 8: "time_limit"}


def _copt_environment():
    import coptpy

    if not os.environ.get("COPT_LICENSE_DIR") and (Path.home() / "copt" / "license.key").is_file():
        os.environ["COPT_LICENSE_DIR"] = str(Path.home() / "copt")
    return coptpy.Envr()


def solve_copt(path: Path, time_limit: float, *, threads: int = 1, with_values: bool = True, details: bool = False,
               mip_gap: float | None = None) -> dict:
    """COPT on an MPS (or QPS) file or an SDPA sparse file (``.dat-s``). An SDPA file is the problem maximize <F0, Y>
    subject to <Fi, Y> = ci, Y positive semidefinite: its objective is <F0, Y>, and its values are Y's blocks
    ({"blocks": [...]}: a semidefinite block as a full matrix, the diagonal block as a list)."""
    import coptpy
    from coptpy import COPT

    from .generic_validation import formats

    environment = _copt_environment()
    model = environment.createModel("optlib")
    try:
        model.setParam(COPT.Param.Logging, 0)
        model.setParam(COPT.Param.TimeLimit, float(time_limit))
        model.setParam(COPT.Param.Threads, int(threads))
        # A nonconvex QP to global optimality (2); by default COPT stops at a local optimum of a continuous one.
        model.setParam(COPT.Param.NonConvex, 2)
        # Barrier solutions (QPs, SDPs) meet rows to these tolerances, not the default 1e-6.
        model.setParam(COPT.Param.FeasTol, 1e-8)
        model.setParam(COPT.Param.DualTol, 1e-8)
        if mip_gap is not None:
            model.setParam(COPT.Param.RelGap, float(mip_gap))
        model.read(str(path))
        model.solve()
        raw = int(model.status)
        # A MIP, or a nonconvex QP solved globally by branching, keeps its solution as a MIP solution; an LP, a convex QP
        # or an SDP as an LP solution.
        searched = bool(model.getAttr(COPT.Attr.HasMipSol)) or bool(model.getAttr(COPT.Attr.IsMIP))
        has_solution = bool(model.getAttr(COPT.Attr.HasMipSol if searched else COPT.Attr.HasLpSol))
        objective = _finite(model.getAttr(COPT.Attr.BestObj if searched else COPT.Attr.LpObjVal)) if has_solution else None
        bound = _finite(model.getAttr(COPT.Attr.BestBnd)) if searched else objective if raw == COPT.OPTIMAL else None
        integer = searched
        result = {"solver": "copt", "version": _version("coptpy"), "raw_status": str(raw),
                  "status": COPT_STATUSES.get(raw, "other"),
                  "sense": "maximize" if model.objsense == COPT.MAXIMIZE else "minimize", "has_solution": has_solution,
                  "objective": objective, "dual_bound": bound,
                  "gap": _finite(model.getAttr(COPT.Attr.BestGap)) if integer and has_solution else None,
                  "seconds": float(model.getAttr(COPT.Attr.SolvingTime)),
                  "nodes": int(model.getAttr(COPT.Attr.NodeCnt) if integer else model.getAttr(COPT.Attr.BarrierIter)),
                  "values": None}
        if details:
            result["first_solution_seconds"] = None
        if has_solution and with_values:
            if str(path).endswith(".dat-s"):
                # COPT holds each semidefinite block as its lower triangle, column by column, and the diagonal block as
                # ordinary variables, both in the file's block order.
                packed, scalars = iter(model.getPsdValues()), list(model.getValues())
                blocks = []
                for size in formats().read_sdpa(Path(path).read_text())["blocks"]:
                    if size > 0:
                        matrix = [[0.0] * size for _ in range(size)]
                        for j in range(size):
                            for i in range(j, size):
                                matrix[i][j] = matrix[j][i] = float(next(packed))
                        blocks.append(matrix)
                    else:
                        blocks.append([float(value) for value in scalars[:-size]])
                        scalars = scalars[-size:]
                result["values"] = {"blocks": blocks}
            else:
                result["values"] = {var.name: float(var.x) for var in model.getVars()}
        return result
    finally:
        model.clear()
        environment.close()


def _version(distribution: str) -> str | None:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version(distribution)
    except PackageNotFoundError:
        return None


# ---------------------------------------------------------------------------------------------------------------- BRISK
# BRISK (https://github.com/MilanKorda/brisk, Apache-2.0) is an interior-point solver written in C on BLAS/LAPACK that
# reads SDPA sparse files; it solves the SDP collection's models. It is a program, not a Python package:
# ``solvers install brisk`` builds the pinned commit into this environment's bin folder, and OPTLIB_BRISK (or
# BRISK_BIN) names another binary.
BRISK_REPOSITORY = "https://github.com/MilanKorda/brisk.git"
BRISK_COMMIT = "9ec22c174d0b169c45b3bda33de93343a4c4301b"  # BRISK 1.7
BRISK_VARIABLES = ("OPTLIB_BRISK", "STRATUM_BRISK", "BRISK_BIN")  # STRATUM_BRISK: its earlier name
# The statuses of BRISK's summary in the result shape. Its "primal" is min <C,X> subject to A(X) = b, X positive
# semidefinite, which for an SDPA file is the model itself (C = -F0, X = Y): primal infeasible is an infeasible model,
# dual infeasible an unbounded one. Reduced accuracy, numerical difficulties and the iteration limit keep their raw
# status for ``sdp``, which accepts a reduced-accuracy solution as imprecise.
BRISK_STATUSES = {"OPTIMAL": "optimal", "PRIMAL INFEASIBLE": "infeasible", "DUAL INFEASIBLE": "unbounded",
                  "TIME LIMIT": "time_limit"}
BRISK_EXIT_CODES = {0: "OPTIMAL", 10: "SOLVED TO REDUCED ACCURACY", 11: "PRIMAL INFEASIBLE", 12: "DUAL INFEASIBLE",
                    13: "ITERATION LIMIT", 14: "NUMERICAL DIFFICULTIES", 15: "TIME LIMIT"}
BRISK_IMPRECISE = "SOLVED TO REDUCED ACCURACY"
BRISK_NUMERICAL = "NUMERICAL DIFFICULTIES"


def brisk_binary() -> Path | None:
    """The BRISK program: the one OPTLIB_BRISK or BRISK_BIN names, else this environment's bin/brisk, else brisk on
    PATH; None when there is none."""
    import shutil

    for variable in BRISK_VARIABLES:
        if os.environ.get(variable):
            path = Path(os.environ[variable]).expanduser()
            return path if path.is_file() and os.access(path, os.X_OK) else None
    own = Path(sys.prefix) / "bin" / "brisk"
    if own.is_file() and os.access(own, os.X_OK):
        return own
    found = shutil.which("brisk")
    return Path(found) if found else None


def brisk_version(binary: Path | None = None) -> str | None:
    """The version BRISK prints on the first line of a solve (``BRISK 1.7``), from a one-entry problem; None when it
    does not run."""
    import tempfile

    binary = binary or brisk_binary()
    if binary is None:
        return None
    with tempfile.TemporaryDirectory(prefix="brisk-") as work:
        problem = Path(work) / "one.dat-s"
        problem.write_text("1\n1\n1\n1.0\n0 1 1 1 1.0\n1 1 1 1 1.0\n")  # maximize Y11 subject to Y11 = 1
        try:
            done = subprocess.run([str(binary), str(problem), "-threads", "1"], capture_output=True, text=True,
                                  timeout=60, env={**os.environ, "OMP_NUM_THREADS": "1"})
        except (OSError, subprocess.TimeoutExpired):
            return None
    found = re.search(r"^BRISK (\S+)", done.stdout + done.stderr, re.M)
    return found.group(1) if found else None


def parse_brisk(text: str, code: int) -> dict:
    """BRISK's log read back: its version, the status of its summary (from the exit code when the log has none), the
    objectives of its primal min <C,X> and its dual max b'y, the solve time it reports (from the end of reading the
    file) and the iterations."""
    version = re.search(r"^BRISK (\S+)", text, re.M)
    summary = text[text.rfind("Summary"):] if "Summary" in text else text
    lines = re.findall(r"^\s*Status:\s+(.+?)\s*$", summary, re.M)
    raw = lines[-1] if lines else BRISK_EXIT_CODES.get(code, f"exit code {code}")
    base = raw.split(" (")[0].strip().upper()
    found = {"version": version.group(1) if version else None, "raw_status": raw,
             "status": BRISK_STATUSES.get(base, "other"), "imprecise": base == BRISK_IMPRECISE,
             "numerical": base == BRISK_NUMERICAL, "exit_code": code, "primal": None, "dual": None, "seconds": None,
             "iterations": None}
    objective = re.search(r"primal <C,X> = (\S+?),? dual b'y = (\S+)", summary)
    if objective:
        found["primal"], found["dual"] = float(objective.group(1)), float(objective.group(2).rstrip(","))
    seconds = re.search(r"^\s*Time:\s+([0-9.eE+-]+) s", summary, re.M)
    if seconds:
        found["seconds"] = float(seconds.group(1))
    iterations = re.findall(r"(\d+) iterations", summary)
    if iterations:
        found["iterations"] = int(iterations[-1])
    return found


def read_brisk_x(text: str, blocks: list[int]) -> list:
    """The blocks of the solution X that BRISK's ``-x`` writes (one nonzero per line: block, i, j, value, 1-based, i <=
    j), in the shape of COPT's: a semidefinite block as a full symmetric matrix, the diagonal block as a list."""
    found = [[[0.0] * size for _ in range(size)] if size > 0 else [0.0] * -size for size in blocks]
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 4:
            continue
        block, i, j, value = int(parts[0]) - 1, int(parts[1]) - 1, int(parts[2]) - 1, float(parts[3])
        if blocks[block] > 0:
            found[block][i][j] = found[block][j][i] = value
        else:
            found[block][i] = value
    return found


def solve_brisk(path: Path, time_limit: float, *, threads: int = 1, with_values: bool = True, details: bool = False,
                mip_gap: float | None = None) -> dict:
    """BRISK on an SDPA sparse file (``.dat-s``), the problem maximize <F0, Y> subject to <Fi, Y> = ci, Y positive
    semidefinite: its objective is <F0, Y> (minus BRISK's primal objective), its bound minus its dual objective when it
    proves optimality, and its values Y's blocks (``read_brisk_x``)."""
    import tempfile
    import time

    from .generic_validation import formats

    if not str(path).endswith(".dat-s"):
        raise ValueError("BRISK solves the SDP collection's SDPA files (.dat-s); choose another solver for an MPS or "
                         "QPS file")
    binary = brisk_binary()
    if binary is None:
        raise ValueError(not_installed("brisk"))
    with tempfile.TemporaryDirectory(prefix="brisk-") as work:
        written = Path(work) / "x.txt"
        # BRISK reads the limit as a real number of seconds, 0 meaning none.
        command = [str(binary), str(path), "-threads", str(int(threads)), "-timelimit",
                   f"{max(float(time_limit), 0.001):g}"] + (["-x", str(written)] if with_values else [])
        environment = {**os.environ, "OMP_NUM_THREADS": str(int(threads)), "OPENBLAS_NUM_THREADS": "1",
                       "BRISK_NOBUSY": "1"}
        started = time.perf_counter()
        try:
            done = subprocess.run(command, capture_output=True, text=True, timeout=float(time_limit) + 120,
                                  env=environment)
        except subprocess.TimeoutExpired:
            return {"solver": "brisk", "version": None, "raw_status": "did not stop at the time limit",
                    "status": "time_limit", "sense": "maximize", "has_solution": False, "objective": None,
                    "dual_bound": None, "gap": None, "seconds": float(time_limit), "nodes": 0, "values": None}
        elapsed = time.perf_counter() - started
        if done.returncode in (1, 2) or done.returncode < 0:
            tail = [line for line in (done.stdout + done.stderr).splitlines() if line.strip()][-3:]
            raise ValueError(f"BRISK ended with exit code {done.returncode}: " + " | ".join(tail))
        parsed = parse_brisk(done.stdout + "\n" + done.stderr, done.returncode)
        # Reduced accuracy and numerical difficulties end with a point of stated DIMACS error, which ``sdp`` checks
        # like any other solution.
        has_solution = (parsed["status"] == "optimal" or parsed["imprecise"] or parsed["numerical"]) \
            and parsed["primal"] is not None
        result = {"solver": "brisk", "version": parsed["version"], "raw_status": parsed["raw_status"],
                  "status": parsed["status"], "sense": "maximize", "has_solution": has_solution,
                  "objective": _finite(-parsed["primal"]) if has_solution else None,
                  "dual_bound": _finite(-parsed["dual"]) if parsed["status"] == "optimal" and parsed["dual"] is not None
                  else None, "gap": None, "seconds": parsed["seconds"] if parsed["seconds"] is not None else elapsed,
                  "nodes": parsed["iterations"] or 0, "values": None}
        if details:
            result["first_solution_seconds"] = None
        if has_solution and with_values and written.is_file():
            blocks = formats().read_sdpa(Path(path).read_text())["blocks"]
            result["values"] = {"blocks": read_brisk_x(written.read_text(), blocks)}
        return result


def portable_archflag(compiler: str = "cc") -> str:
    """A compiler flag for a BRISK binary that runs on any CPU of its kind, instead of the Makefile's -march=native:
    x86-64-v2 (SSE4.2 and POPCNT), or nehalem, the same instruction set, for a compiler older than GCC 11."""
    import platform

    machine = platform.machine().lower()
    if machine not in ("x86_64", "amd64"):
        return "-mcpu=apple-m1" if sys.platform == "darwin" else "-march=armv8-a"
    try:
        probe = subprocess.run([compiler, "-march=x86-64-v2", "-x", "c", "-c", "-", "-o", os.devnull],
                               input="int optlib_probe;\n", capture_output=True, text=True, timeout=60)
        accepted = probe.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        accepted = False
    return "-march=x86-64-v2" if accepted else "-march=nehalem"


def brisk_make_options(archflag: str | None = None) -> list[str]:
    """The make variables of a BRISK build here: a portable ARCHFLAG, and on glibc before 2.34 (RHEL 8) the GNU
    extensions BRISK's RTLD_DEFAULT needs and libdl, where dlopen lived then."""
    import platform

    options = [f"ARCHFLAG={archflag or portable_archflag()}"]
    library, version = platform.libc_ver()
    if library == "glibc" and version and tuple(int(part) for part in version.split(".")[:2]) < (2, 34):
        options += ["CC=cc -D_GNU_SOURCE", "OMPLD=-ldl"]
    return options


def install_brisk(prefix: Path | None = None, *, blas: str = "auto", archflag: str | None = None,
                  jobs: int | None = None, dry_run: bool = False) -> Path:
    """Build BRISK at BRISK_COMMIT into PREFIX/bin/brisk (default: this environment), from a clone in PREFIX/src/brisk.
    BLAS ``system`` links the system's BLAS/LAPACK (Debian and Ubuntu: libopenblas-dev, liblapack-dev; macOS:
    Accelerate), ``scipy`` SciPy's bundled OpenBLAS (no root needed; SciPy is installed with pip when it is missing),
    and ``auto`` tries the system's first. Needs git, make and a C compiler."""
    prefix = Path(prefix or sys.prefix).resolve()
    source, target = prefix / "src" / "brisk", prefix / "bin" / "brisk"
    options = brisk_make_options(archflag)
    jobs = jobs or max(1, min(8, len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1))
    print(f"Building BRISK {BRISK_COMMIT[:8]} from {BRISK_REPOSITORY} into {target} ({' '.join(options)})", flush=True)
    if dry_run:
        return target

    def run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
        return subprocess.run(command, check=False, **kwargs)

    head = source / ".git" / "HEAD"
    if not (head.is_file() and head.read_text().strip() == BRISK_COMMIT):  # a clone at the commit needs no git
        import shutil

        if shutil.which("git") is None:
            raise SystemExit(f"git is needed to fetch BRISK's source into {source}")
        if not (source / ".git").is_dir():
            source.parent.mkdir(parents=True, exist_ok=True)
            if run(["git", "clone", "--quiet", BRISK_REPOSITORY, str(source)]).returncode:
                raise SystemExit(f"git clone {BRISK_REPOSITORY} failed")
        if run(["git", "-C", str(source), "checkout", "--quiet", BRISK_COMMIT]).returncode:
            run(["git", "-C", str(source), "fetch", "--quiet", "origin"])
            if run(["git", "-C", str(source), "checkout", "--quiet", BRISK_COMMIT]).returncode:
                raise SystemExit(f"BRISK commit {BRISK_COMMIT} is not in {source}")
    # make finds SciPy through python3 on PATH: this environment's interpreter.
    environment = {**os.environ, "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ.get('PATH', '')}"}
    log = source / "optlib-build.log"

    def build(choice: str) -> bool:
        run(["make", "clean"], cwd=source, capture_output=True, env=environment)
        command = ["make", f"-j{jobs}", *options, *([f"BLAS={choice}"] if choice == "scipy" else []), "brisk"]
        with open(log, "w") as handle:
            done = run(command, cwd=source, stdout=handle, stderr=subprocess.STDOUT, env=environment)
        return done.returncode == 0 and (source / "brisk").is_file()

    built = False
    if blas in ("auto", "system"):
        built = build("system")
        if not built and blas == "system":
            raise SystemExit(f"The BRISK build with the system BLAS/LAPACK failed (see {log}): install them "
                             "(Debian, Ubuntu: libopenblas-dev liblapack-dev) or pass --blas scipy")
    if not built:
        if importlib.util.find_spec("scipy") is None:
            command = [sys.executable, "-m", "pip", "install", "--only-binary=:all:", "scipy"]
            print(f"No system BLAS/LAPACK to link: installing SciPy for its OpenBLAS: {shlex.join(command)}", flush=True)
            if run(command).returncode:
                raise SystemExit("pip could not install SciPy")
        if not build("scipy"):
            raise SystemExit(f"The BRISK build failed (see {log})")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name("brisk.new")
    temporary.write_bytes((source / "brisk").read_bytes())
    temporary.chmod(0o755)
    temporary.replace(target)
    version = brisk_version(target)
    if not version:
        raise SystemExit(f"{target} was built but does not run (see {log})")
    print(f"brisk: installed BRISK {version} at {target}", flush=True)
    return target


BUILTIN = {"scip": solve_scip, "highs": solve_highs, "gurobi": solve_gurobi, "copt": solve_copt, "brisk": solve_brisk}
# The solvers of the SDP collection's SDPA files, the default first; ``solve`` gives an SDPA file to the default when
# another solver is named. BRISK solves SDPA files alone.
SDP_SOLVERS = ("brisk", "copt")
SDPA_ONLY = ("brisk",)


def known() -> list[str]:
    return [*BUILTIN, *_PLUGINS]


MODULE_NAME = r"[A-Za-z0-9_.+/-]{1,100}"


def add_arguments(parser, *, choose: bool = True) -> None:
    """Shared CLI flags: --solver, --solver-plugin and --module (environment modules for compute jobs)."""
    if choose:
        parser.add_argument("--solver", help="Validation solver: scip (default), highs, gurobi, or a --solver-plugin name")
    parser.add_argument("--solver-plugin", action="append", default=[], metavar="NAME=MODULE:FUNCTION",
                        help="Register a solver adapter, e.g. cplex=my_solvers:solve_cplex or mine=/path/adapter.py:solve")
    parser.add_argument("--module", action="append", default=[], metavar="MODULE",
                        help="Extra environment module loaded in compute jobs, e.g. gurobi/11.0.1 (provides the Gurobi license)")


def apply_arguments(config: dict, args, names: list[str] | None = None) -> None:
    """Validate the flags from ``add_arguments`` without importing plugins, and store them in the config."""
    settings = dict(config.get("solver") or {})
    plugins = dict(settings.get("plugins") or {})
    for item in args.solver_plugin:
        name, _, spec = item.partition("=")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name) or name in BUILTIN or ":" not in spec:
            raise ValueError(f"--solver-plugin {item!r} must be NAME=MODULE:FUNCTION with a new solver name")
        plugins[name] = spec
    if plugins:
        settings["plugins"] = plugins
    chosen = names if names is not None else ([args.solver] if getattr(args, "solver", None) else [])
    for name in chosen:
        if name not in BUILTIN and name not in plugins:
            raise ValueError(f"Unknown solver {name}; built in: {', '.join(BUILTIN)}; or register it with --solver-plugin")
        if name in BUILTIN and name not in available():
            raise ValueError(not_installed(name))
    if getattr(args, "solver", None):
        settings["name"] = args.solver
    if settings:
        config["solver"] = settings
    for module in args.module:
        if not re.fullmatch(MODULE_NAME, module):
            raise ValueError(f"Invalid module name {module!r}")
    if args.module:
        # Loaded in compute jobs on any backend that has environment modules.
        settings_ = config.setdefault("compute", {})
        settings_["extra_modules"] = list(dict.fromkeys([*settings_.get("extra_modules", []), *args.module]))


def solve(name: str, path: Path, time_limit: float, **options) -> dict:
    if str(path).endswith(".dat-s"):
        # An SDP's SDPA file: the named solver when it solves SDPs (``SDP_SOLVERS``), else the SDP collection's default,
        # BRISK; ``sdp`` reports the model's objective (its sense and constant applied to the file's <F0, Y>).
        from . import sdp

        return sdp.solve_file(Path(path), time_limit, solver=name if name in SDP_SOLVERS else None,
                              with_values=bool(options.get("with_values")))
    return solve_file_as_is(name, path, time_limit, **options)


def solve_file_as_is(name: str, path: Path, time_limit: float, **options) -> dict:
    """``solve`` without reading an SDPA file's objective back: its <F0, Y> and its blocks, for ``sdp`` alone."""
    function = _PLUGINS.get(name) or BUILTIN.get(name)
    if function is None:
        raise ValueError(f"Unknown solver {name}; known: {', '.join(known())}")
    if name in BUILTIN and name not in available():
        raise ValueError(not_installed(name))
    socket_path = machine.setting("SOLVER_SOCKET")
    if socket_path and name in NETWORK_LICENSED:
        result = _brokered(socket_path, name, Path(path), time_limit, options)
    else:
        result = function(path, time_limit, **options)
    missing = [key for key in RESULT_KEYS if key not in result]
    if missing or result.get("status") not in STATUSES:
        raise ValueError(f"Solver adapter {name} returned an invalid result (missing {missing}, status {result.get('status')!r})")
    return result


def _gurobi_license() -> None:
    import gurobipy as gp

    gp.Env(params={"OutputFlag": 0}).dispose()


def _copt_license() -> None:
    _copt_environment().close()


LICENSE_CHECKS = {"gurobi": _gurobi_license, "copt": _copt_license}


def licensed(name: str) -> bool:
    """Whether a solver's license, where it needs one, is reachable here (an expired bundled license is not)."""
    try:
        LICENSE_CHECKS.get(name, lambda: None)()
    except Exception:  # the solver's own license error
        return False
    return True


def usable() -> list[str]:
    """The installed solvers that can solve here."""
    return [name for name in available() if licensed(name)]


def brokered(config: dict) -> list[str]:
    """The solvers a sandboxed job of this config solves with whose license lies out of the sandbox's reach: its broker
    serves these, and checks only their licenses (an installed solver with an expired license stays out of it)."""
    # An SDP's files go to BRISK, which needs no license, unless the run names COPT.
    named = [(config.get("solver") or {}).get("name", "scip"), *((config.get("labels") or {}).get("solvers") or [])]
    return sorted(set(named) & NETWORK_LICENSED) if config.get("sandbox", "unshare") != "none" else []


def needs_broker(config: dict) -> bool:
    """Whether a sandboxed job of this config needs a solver broker outside the sandbox (``brokered``)."""
    return bool(brokered(config))


def _brokered(socket_path: str, name: str, path: Path, time_limit: float, options: dict) -> dict:
    """Solve through the job's broker, which runs outside the sandbox and can reach the license server."""
    request = {"solver": name, "path": str(path.resolve()), "time_limit": float(time_limit),
               "options": {key: value for key, value in options.items() if key in BROKER_OPTIONS}}
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(2 * float(time_limit) + 300)
        connection.connect(socket_path)
        connection.sendall(json.dumps(request).encode() + b"\n")
        connection.shutdown(socket.SHUT_WR)
        reply = b"".join(iter(lambda: connection.recv(1 << 20), b""))
    answer = json.loads(reply or b"{}")
    if "result" not in answer:
        raise RuntimeError(f"Solver broker: {answer.get('error', 'no reply')}")
    return answer["result"]


def serve(socket_path: str, names: list[str] | None = None) -> None:
    """Answer solve requests on a Unix socket, each in its own process, until terminated.

    The job script starts this outside the sandbox when the solver needs a license server; sandboxed code reaches it
    through ``OPTLIB_SOLVER_SOCKET``. Requests name a model file and may only use the solvers it serves: ``names``
    (the job's, ``brokered``), else every installed one in ``NETWORK_LICENSED``.
    """
    served = set(names) & NETWORK_LICENSED if names else NETWORK_LICENSED & set(available())
    import signal
    import socketserver

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            try:
                request = json.loads(self.rfile.readline())
                name = request["solver"]
                if name not in served:
                    raise ValueError(f"the broker only runs {', '.join(sorted(served))}")
                options = {key: value for key, value in (request.get("options") or {}).items() if key in BROKER_OPTIONS}
                answer = {"result": BUILTIN[name](Path(request["path"]), float(request["time_limit"]), **options)}
            except Exception as exc:  # reported to the caller, which raises it
                answer = {"error": f"{type(exc).__name__}: {exc}"}
            self.wfile.write(json.dumps(answer).encode() + b"\n")

    class Server(socketserver.ForkingMixIn, socketserver.UnixStreamServer):
        block_on_close = False

    for name in sorted(served):
        LICENSE_CHECKS.get(name, lambda: None)()  # fails the job before any generated code runs when no license is reachable
    server = Server(socket_path, Handler)
    parent = os.getpid()

    def stop(*_):
        if os.getpid() != parent:
            os._exit(1)
        for pid in list(server.active_children or ()):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    try:
        server.serve_forever()
    finally:
        Path(socket_path).unlink(missing_ok=True)


def agreement(results: list[dict], *, rel_tol: float = 1e-6, abs_tol: float = 1e-6) -> dict:
    """Compare "optimal" claims across solvers; disagreement suggests a numerical or modeling issue.

    A solver's "optimal" means optimal within its gap tolerance, so each claim is the interval between
    its objective and its dual bound. Claims disagree only when those intervals do not overlap.
    """
    optimal = [r for r in results if r.get("status") == "optimal" and r.get("objective") is not None]
    if len(optimal) < 2:
        return {"status": "not_comparable", "reason": "Fewer than two solvers proved optimality"}
    intervals = {r["solver"]: sorted((r["objective"], r["dual_bound"] if r.get("dual_bound") is not None else r["objective"]))
                 for r in optimal}
    low, high = max(lo for lo, _ in intervals.values()), min(hi for _, hi in intervals.values())
    scale = max(1.0, *(abs(value) for interval in intervals.values() for value in interval))
    agree = low <= high + abs_tol + rel_tol * scale
    return {"status": "agree" if agree else "disagree", "objectives": {r["solver"]: r["objective"] for r in optimal},
            "intervals": intervals, "relative_tolerance": rel_tol, "absolute_tolerance": abs_tol}


def _version(distribution: str) -> str | None:
    from importlib import metadata

    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def status() -> list[dict]:
    """Built-in solvers, whether each is installed in this environment, and how to install the optional ones."""
    rows = [{"solver": "scip", "package": "PySCIPOpt", "required": True, "installed": _installed("pyscipopt"),
             "version": _version("PySCIPOpt"), "install": None, "license": None}]
    for name, item in OPTIONAL.items():
        if item["module"] is None:  # BRISK: a program built from source
            binary = brisk_binary()
            rows.append({"solver": name, "package": "BRISK", "required": False, "installed": binary is not None,
                         "version": brisk_version(binary) if binary else None, "path": str(binary) if binary else None,
                         "install": f"python -m instance_factory solvers install {name}", "license": None})
            continue
        rows.append({"solver": name, "package": item["distribution"], "required": False,
                     "installed": _installed(item["module"]), "version": _version(item["distribution"]),
                     "install": f"python -m instance_factory solvers install {name}", "license": item["license"]})
    return rows


def requirement(item: str) -> str:
    """pip requirement for ``NAME`` or ``NAME==VERSION`` of an optional built-in solver."""
    name, _, version = item.partition("==")
    if name not in OPTIONAL:
        raise ValueError(f"{name!r} is not an optional solver; choose from {', '.join(OPTIONAL)} "
                         "(SCIP is always installed; other solvers plug in with --solver-plugin)")
    if OPTIONAL[name]["requirement"] is None:
        raise ValueError(f"{name} is built from its source, not installed with pip: "
                         f"python -m instance_factory solvers install {name}")
    if version and not re.fullmatch(VERSION, version):
        raise ValueError(f"Invalid version {version!r}")
    return f"{OPTIONAL[name]['distribution']}=={version}" if version else OPTIONAL[name]["requirement"]


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(
        prog="instance_factory solvers",
        description="List the built-in solvers, or install an optional one (HiGHS, Gurobi, COPT with pip; BRISK, the SDP "
                    "solver, built from its source) into this Python environment. Nothing is installed unless you ask "
                    "for it.")
    actions = parser.add_subparsers(dest="action")
    listing = actions.add_parser("list", help="Show which solvers are installed (the default)")
    listing.add_argument("--json", action="store_true")
    install = actions.add_parser("install", help="install optional solvers into this environment")
    install.add_argument("names", nargs="+", metavar="NAME[==VERSION]",
                         help="highs, gurobi or copt, optionally pinned (e.g. gurobi==11.0.1), or brisk")
    install.add_argument("--dry-run", action="store_true", help="Print the commands without running them")
    install.add_argument("--prefix", type=Path, help="brisk: build into PREFIX/bin (default: this environment)")
    install.add_argument("--blas", choices=("auto", "system", "scipy"), default="auto",
                         help="brisk: the BLAS/LAPACK to link (auto: the system's, else SciPy's OpenBLAS)")
    install.add_argument("--archflag", help="brisk: the compiler's CPU flag (default: a portable one; -march=native "
                                            "for this CPU only)")
    broker = actions.add_parser("serve", help="Solve for sandboxed code on a Unix socket (started by compute jobs)")
    broker.add_argument("--socket", required=True)
    broker.add_argument("--solver", action="append", default=[], help="a solver to serve (the job's); repeatable")
    args = parser.parse_args(argv or ["list"])
    if args.action == "serve":
        serve(args.socket, args.solver or None)
        return
    if args.action == "install":
        built = [item for item in args.names if item.partition("==")[0] == "brisk"]
        if any(item != "brisk" for item in built):
            parser.error(f"brisk is built at the pinned commit {BRISK_COMMIT[:8]}; name it without a version")
        if built:
            install_brisk(args.prefix, blas=args.blas, archflag=args.archflag, dry_run=args.dry_run)
        names = [item for item in args.names if item not in built]
        if not names:
            return
        try:
            requirements = [requirement(item) for item in names]
        except ValueError as exc:
            parser.error(str(exc))
        command = [sys.executable, "-m", "pip", "install", "--only-binary=:all:", *requirements]
        print(f"Installing into {sys.prefix}: {shlex.join(command)}")
        if args.dry_run:
            return
        completed = subprocess.run(command, check=False)
        if completed.returncode:
            raise SystemExit(completed.returncode)
        importlib.invalidate_caches()
        chosen = {item.partition("==")[0] for item in args.names}
        for row in status():
            if row["solver"] in chosen:
                print(f"{row['solver']}: {'installed ' + (row['version'] or '') if row['installed'] else 'not importable'}")
                if row["license"]:
                    print(f"  {row['license']}")
        return
    rows = status()
    if getattr(args, "json", False):
        print(json.dumps(rows, indent=2))
        return
    for row in rows:
        state = "required" if row["required"] else ("installed" if row["installed"] else "not installed")
        line = f"{row['solver']:<8}{row['package']:<11}{state:<15}{row['version'] or '-'}"
        if not row["installed"] and row["install"]:
            line += f"    install: {row['install']}"
        print(line)
        if row["license"]:
            print(f"        {row['license']}")
    print("Other solvers: register an adapter with --solver-plugin NAME=MODULE:FUNCTION (see EVALUATION.md#solvers).")
