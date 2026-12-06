"""Slurm-only execution of a generated, application-independent linear MILP.

The harness checks reproducibility, MPS consistency and incumbent feasibility.
It does not certify that an unseen model correctly represents its source paper.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import copy
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import platform
import re
import signal
import socket
import sys
import threading
import time
from contextlib import contextmanager
import traceback

from . import families as declared_families
from . import features as instance_features
from . import imitation
from . import parameters
from . import solvers
from .generic_validation import (COLLECTIONS, QP_COLLECTIONS, SIZE_LIMIT_FAILURE, audit_mps, form_of,
                                 qp_collection, quadratic_convexity, check_solution, complete_witness,
                                 compute_job_id, digest, extract_model, formats, matrix_fingerprint, unlinked_variables,
                                 validate_data)
from .llm import CHECKER_FUNCTIONS, audit_code
from .mps import read_mps


def _now():
    return datetime.now(timezone.utc).isoformat()


def _file_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _write_json(path, value):
    """Reports stay indented for reading; large payloads (data, solutions) are written compactly."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if len(text) < 1_000_000:
        text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
    path.write_text(text + "\n")


def _load_module(path, required=("generate_data", "build_model"), name="agent_generated_generic"):
    # The CLI is also callable directly, outside the normal orchestration path.
    audit_code(Path(path).read_text(), required=required)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValueError("Unable to load generated module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for function in required:
        if not callable(getattr(module, function, None)):
            raise ValueError(f"Generated module must define {function}")
    return module


def _load_generator(path):
    return _load_module(path)


LIMITS = {"code_seconds": 120.0}
# The collection whose form the generated models have (config "collection") and the name of a model file: milp; qp,
# whose model files are QPS text under the name model.mps, which SCIP reads as MPS; or sdp, whose build_model returns
# plain data (``sdp``) written as SDPA sparse text, model.dat-s.
MODEL = {"collection": "milp", "form": "milp", "file": "model.mps"}
MODEL_FILES = {"milp": "model.mps", "qp": "model.mps", "sdp": "model.dat-s"}
# What a QP collection's default instance must be, for the repair of a model of another kind.
QP_MISMATCH = {
    "convex-qp": ("This problem belongs to the convex QP collection: continuous variables and a convex objective "
                  "(concave when maximized); generate the data that make its quadratic form positive semidefinite by "
                  "construction, as the problem states."),
    "nonconvex-qp": ("This problem belongs to the nonconvex QP collection: continuous variables and an indefinite "
                     "objective (concave when minimized), as the problem states; generate the data the problem "
                     "definition describes, which a convex form does not satisfy."),
    "miqp": ("This problem belongs to the mixed-integer QP collection: some decisions are binary or integer, under "
             "linear constraints, as the problem states."),
    "qubo": ("This problem belongs to the QUBO collection: binary variables only and no constraint, the objective a "
             "quadratic form in 0-1 variables (spins s = 2x - 1)."),
}


class _Expired(BaseException):
    """Raised by the alarm; a BaseException so generated `except Exception` blocks cannot swallow it."""


_PACKAGE_DIR = str(Path(__file__).resolve().parent)


def _generated_frames(trace, limit: int = 3) -> str:
    """Where generated code was when the alarm fired: its innermost frames, outside the harness and libraries."""
    system = tuple({sys.prefix, sys.base_prefix, sys.exec_prefix})
    frames = [frame for frame in traceback.extract_tb(trace)
              if not frame.filename.startswith(_PACKAGE_DIR) and not frame.filename.startswith(system)]
    return " <- ".join(f"line {frame.lineno} in {frame.name}: {(frame.line or '').strip()[:160]}"
                       for frame in reversed(frames[-limit:]))


@contextmanager
def _time_limit(what: str, advice: str):
    """Bound one call into generated code, so a hang becomes repair feedback instead of a Slurm kill."""
    seconds = LIMITS["code_seconds"]
    if not seconds or threading.current_thread() is not threading.main_thread() or not hasattr(signal, "SIGALRM"):
        yield
        return

    def expire(signum, frame):
        raise _Expired()

    previous = signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    except _Expired as exc:
        where = _generated_frames(exc.__traceback__)
        raise TimeoutError(f"{what} did not return within {seconds:g} s"
                           + (f"; it was interrupted at {where}" if where else "") + f". {advice}") from None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


class ConstructionFailures(ValueError):
    """Several data-generation or model-building cases failed; the message lists each one."""


# Extra seeds whose data are generated and built (not solved) before validation, beyond the configured seeds.
SMOKE_EXTRA_SEEDS = 2


def _construction_failure(failures: list, cases: int) -> None:
    """Raise a single failure unchanged, or one error that names every failing case and where it failed."""
    if not failures:
        return
    if len(failures) == 1:
        raise failures[0][1]
    lines = []
    for case, exc in failures[:8]:
        where = _generated_frames(exc.__traceback__, limit=1)
        lines.append(f"{case}: {type(exc).__name__}: {str(exc)[:300]}" + (f" (at {where})" if where else ""))
    raise ConstructionFailures(
        f"Data generation or model building failed in {len(failures)} of {cases} cases, before any solve: "
        + "; ".join(lines) + ". generate_data must succeed for every seed and every profile inside the declared ranges: "
        "construct the data around a planted solution instead of retrying random constructions until one fits.")


def _generate(generator, seed, profile):
    argument = copy.deepcopy(profile)
    before = digest(argument)
    with _time_limit(f"generate_data(seed={seed})", "Make every loop bounded, construct data directly instead of "
                     "retrying until a random condition holds, and keep the work close to linear in the default sizes "
                     "(no loops over all pairs or subsets of a large index set; sample what you need)."):
        data = generator.generate_data(seed, argument)
    if digest(argument) != before:
        raise ValueError("generate_data modified its profile argument")
    validate_data(data)
    return copy.deepcopy(data)


def _build(generator, data, destination=None):
    from pyscipopt import Model

    argument = copy.deepcopy(data)
    before = digest(argument)
    with _time_limit("build_model", "Avoid nested loops over all index combinations; iterate only over the "
                     "pairs that actually appear in a constraint."):
        model = generator.build_model(argument)
    try:
        if digest(argument) != before:
            raise ValueError("build_model modified its data argument")
        if MODEL["form"] == "sdp":
            from . import sdp

            snapshot = sdp.extract(model)
            if destination is not None:
                sdp.write(snapshot, destination)
            return snapshot
        snapshot = extract_model(model, MODEL["form"])
        if destination is not None and MODEL["form"] == "qp":
            formats().write_qps(snapshot, destination)
        elif destination is not None:
            model.hideOutput()
            model.writeProblem(str(destination), trans=False)
        return snapshot
    finally:
        if isinstance(model, Model):
            model.freeProb()


# Size fit after a size-limit failure: scaled-down default profiles, generated and built but not solved.
SIZE_FIT_PROBES = 8
SIZE_FIT_SECONDS = 120


def fit_sizes(generator, config: dict, profile: dict, seeds: list) -> dict:
    """Largest common scale of the adjustable size parameters at which every seed builds within the limits.

    The scale halves until all seeds build, then one step goes back up to the geometric midpoint. Task-supplied
    parameters keep their values. The returned ``profile`` holds only the size parameters that change.
    """
    schema = config.get("parameter_schema") or []
    fixed = (config.get("problem") or {}).get("parameters") or {}
    if not any(entry["role"] == "size" and entry["name"] not in fixed for entry in parameters.size_parameters(schema)):
        return {"status": "no_size_parameters"}
    deadline, probes = time.monotonic() + SIZE_FIT_SECONDS, []

    def probe(factor: float) -> dict | None:
        scaled = parameters.scaled_sizes(schema, profile, fixed, factor)
        record = {"factor": round(factor, 4), "profile": {k: v for k, v in scaled.items() if v != profile.get(k)},
                  "fits": True}
        for seed in seeds:
            if time.monotonic() > deadline:
                return None
            try:
                _build(generator, _generate(generator, seed, scaled))
            except Exception as exc:
                record.update(fits=False, size_limit=bool(SIZE_LIMIT_FAILURE.search(str(exc))),
                              error=f"seed {seed}: {type(exc).__name__}: {exc}"[:400])
                break
        probes.append(record)
        return record

    factor, failing, best = 0.5, 1.0, None
    while len(probes) < SIZE_FIT_PROBES:
        record = probe(factor)
        if record is None or not record["profile"] or (probes[:-1] and record["profile"] == probes[-2]["profile"]):
            break  # out of time, or every size parameter is at its minimum
        if record["fits"]:
            best = record
            break
        if not record["size_limit"]:
            return {"status": "failed", "probes": probes}  # smaller sizes fail for another reason
        failing, factor = factor, factor / 2
    if best is None:
        smallest = probes[-1] if probes else None
        # The same size at every scale: the code does not size its data or model by these parameters.
        sizes = {re.sub(r"^seed \d+: ", "", probe["error"]) for probe in probes if probe.get("size_limit")}
        scales = {json.dumps(probe["profile"], sort_keys=True) for probe in probes}
        return {"status": "no_fit", "probes": probes, "unchanged": len(scales) >= 2 and len(sizes) == 1,
                **({"minimum_profile": smallest["profile"], "error": smallest.get("error")} if smallest else {})}
    middle = probe((best["factor"] * failing) ** 0.5)
    if middle is not None and middle["fits"] and middle["profile"] != best["profile"]:
        best = middle
    return {"status": "fits", "factor": best["factor"], "profile": best["profile"], "probes": probes}


# Reference fit: a default model outside REFERENCE_BAND times the original instance's variables, far from its size, is
# moved toward its variable and constraint counts. Probes are generated and built, not solved; one inside
# REFERENCE_STOP ends the search.
REFERENCE_BAND = (0.1, 10.0)
REFERENCE_STOP = (0.8, 1.25)
REFERENCE_FIT_PROBES = 14
REFERENCE_FIT_SECONDS = 600
# A probe whose generate_data or build_model takes more than this share of the code time limit counts as too large.
REFERENCE_TIME_SHARE = 0.4
# Constraints count half as much as variables; the small ridge term prefers the smallest change of the parameters.
REFERENCE_WEIGHTS = (1.0, 0.5)
REFERENCE_RIDGE = 1e-3


def _ridge_step(columns: dict, target: tuple) -> dict:
    """Log-scale change per parameter that moves (log variables, log constraints) by ``target`` under the linear
    model ``columns``: the weighted least-squares solution with a small ridge term, so parameters that matter less
    move less."""
    names = list(columns)
    rows = [[REFERENCE_WEIGHTS[r] * columns[name][r] for name in names] for r in range(2)]
    goal = [REFERENCE_WEIGHTS[r] * target[r] for r in range(2)]
    gram = [[sum(a * b for a, b in zip(rows[i], rows[j])) + (REFERENCE_RIDGE if i == j else 0) for j in range(2)]
            for i in range(2)]
    det = gram[0][0] * gram[1][1] - gram[0][1] * gram[1][0]
    if abs(det) < 1e-12:
        return {name: 0.0 for name in names}
    dual = [(gram[1][1] * goal[0] - gram[0][1] * goal[1]) / det, (gram[0][0] * goal[1] - gram[1][0] * goal[0]) / det]
    return {name: rows[0][k] * dual[0] + rows[1][k] * dual[1] for k, name in enumerate(names)}


def fit_reference(generator, config: dict, profile: dict, seed, dimensions: dict) -> dict | None:
    """Size defaults at which the default model has about the original instance's variables and constraints.

    None without a reference size. Each adjustable size parameter is first moved alone (doubled, or halved for a
    model that is too large), which gives how the logarithms of the variable and constraint counts change with its
    logarithm. That linear model gives a direction for all of them together toward both reference counts (toward
    the variables alone when matching the constraints would move a parameter against the others). A bracketed
    one-dimensional search along it then finds the step at which the variables match; when the variables stop
    growing along it, all parameters are scaled equally instead. The declared ranges do not bound the search: the
    orchestrator widens a range that a fitted default leaves. The returned ``profile`` holds only the parameters that
    change; ``outside_range`` names those whose value leaves its declared range.
    """
    reference = (config.get("reference") or {}).get("dimensions") or {}
    goal_variables, goal_constraints = reference.get("variables"), reference.get("constraints")
    variables, constraints = dimensions.get("variables"), dimensions.get("constraints")
    if not goal_variables or not variables:
        return None
    record = {"reference_variables": goal_variables, "reference_constraints": goal_constraints,
              "default_variables": variables, "default_constraints": constraints,
              "ratio": round(variables / goal_variables, 4)}
    if REFERENCE_BAND[0] <= variables / goal_variables <= REFERENCE_BAND[1]:
        return {"status": "within", **record}
    schema = config.get("parameter_schema") or []
    fixed = (config.get("problem") or {}).get("parameters") or {}
    sizes = {entry["name"]: entry for entry in parameters.size_parameters(schema)
             if entry["role"] == "size" and entry["name"] not in fixed}
    if not sizes:
        return {"status": "no_size_parameters", **record}
    deadline, probes, seen = time.monotonic() + REFERENCE_FIT_SECONDS, [], {}

    def measure(values: dict) -> dict | None:
        changed = {name: value for name, value in values.items() if value != profile.get(name)}
        key = json.dumps(changed, sort_keys=True)
        if key in seen or not changed:
            return seen.get(key, {"variables": variables, "constraints": constraints})
        if len(probes) >= REFERENCE_FIT_PROBES or time.monotonic() > deadline:
            return None
        entry = {"profile": changed}
        try:
            started = time.monotonic()
            data = _generate(generator, seed, {**profile, **changed})
            generated = time.monotonic()
            built = _build(generator, data)["dimensions"]
            slowest = max(generated - started, time.monotonic() - generated)
            entry.update(variables=built["variables"], constraints=built["constraints"], seconds=round(slowest, 1))
            if slowest > REFERENCE_TIME_SHARE * LIMITS["code_seconds"]:
                # Validation generates and builds every seed twice under the same limit; a slower seed would fail.
                entry["error"] = (f"generate_data or build_model took {slowest:.0f} s, more than "
                                  f"{REFERENCE_TIME_SHARE:.0%} of the {LIMITS['code_seconds']:g} s limit")
            else:
                entry["ratio"] = round(built["variables"] / goal_variables, 4)
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"[:400]
        probes.append(entry)
        seen[key] = entry
        return entry

    def value_of(name: str, scaled: float):
        return max(1, int(round(scaled))) if sizes[name]["type"] == "integer" else float(scaled)

    grow = goal_variables > variables
    starts = {name: profile.get(name, entry["default"]) for name, entry in sizes.items()}
    starts = {name: value for name, value in starts.items() if parameters._number(value) and value > 0}
    columns, failed = {}, []
    for name, start in starts.items():
        for factor in ((2, 1.25) if grow else (0.5, 0.8)):  # a smaller move when the first is too large to build
            moved = value_of(name, start * factor)
            if moved == start:
                moved = start + 1 if grow else start - 1
            probe = measure({name: moved}) if moved > 0 else None
            if probe is None or "error" not in probe:
                break
        if probe is not None and "error" in probe:
            failed.append(name)
        if probe is None or "error" in probe:
            continue
        span = math.log(moved / start)
        column = (math.log(probe["variables"] / variables) / span,
                  math.log(max(1, probe["constraints"]) / max(1, constraints or 1)) / span)
        if any(abs(value) > 1e-9 for value in column):
            columns[name] = column
    if not any(abs(column[0]) > 1e-9 for column in columns.values()):
        return {"status": "no_fit", **record, "probes": probes, "reason": (
            f"{'larger' if grow else 'smaller'} values of {', '.join(failed)} fail to build or build too slowly, and "
            "no other size parameter changes the number of variables" if failed
            else "no size parameter changes the number of variables")}

    def search(direction: dict) -> None:
        """Steps t along ``direction`` (log scale per parameter) until the variables reach the band. ``short`` is the
        largest step whose model is still on the side of the defaults, ``past`` the smallest beyond the reference (or
        too large to build): secant steps, bisection when a secant step leaves the bracket, and a stop when the
        variables no longer change."""
        points, short, past, t = [(0.0, math.log(variables / goal_variables))], 0.0, None, 1.0
        limited, landed = False, False  # past is a failure to build in time; a probe on the defaults' side is in the band

        def secant():
            if len(points) < 2 or points[-1][1] == points[-2][1]:
                return None
            (t0, v0), (t1, v1) = points[-2], points[-1]
            return t1 - v1 * (t1 - t0) / (v1 - v0)

        while True:
            entry = measure({name: value_of(name, starts[name] * math.exp(t * step)) for name, step in direction.items()})
            if entry is None:
                return
            if "error" in entry:
                past, limited = (t, True) if past is None or t < past else (past, limited)
            else:
                if REFERENCE_STOP[0] <= entry["variables"] / goal_variables <= REFERENCE_STOP[1]:
                    return
                value = math.log(entry["variables"] / goal_variables)
                if past is None and abs(value - points[-1][1]) < 0.02:
                    return  # the variables no longer move along this direction
                points.append((t, value))
                if (value < 0) == grow:
                    short = max(short, t)
                    landed = landed or REFERENCE_BAND[0] <= entry["variables"] / goal_variables <= REFERENCE_BAND[1]
                else:
                    past, limited = (t, False) if past is None or t < past else (past, limited)
            if past is not None:
                if past - short < 1e-3 or (limited and landed):
                    return  # bracketed closely, or inside the band below sizes that do not build in time
                guess = secant()
                t = guess if guess is not None and short < guess < past else (short + past) / 2
            else:
                guess = secant()
                t = min(max(guess if guess is not None else 4 * short, 1.5 * short), 4 * short)

    target = (math.log(goal_variables / variables),
              math.log(goal_constraints / max(1, constraints or 1)) if goal_constraints else 0.0)
    joint = _ridge_step(columns, target)
    if any((step > 0) != grow for step in joint.values() if abs(step) > 1e-9):
        joint = _ridge_step({name: (column[0], 0.0) for name, column in columns.items()}, (target[0], 0.0))
    search(joint)
    if not any("ratio" in entry and REFERENCE_BAND[0] <= entry["ratio"] <= REFERENCE_BAND[1] for entry in probes):
        search({name: 1.0 if grow else -1.0 for name in columns})
    inside = [entry for entry in probes if "ratio" in entry and REFERENCE_BAND[0] <= entry["ratio"] <= REFERENCE_BAND[1]]
    if not inside:
        measured = [entry for entry in probes if "ratio" in entry]
        closest = min(measured, key=lambda entry: abs(math.log(entry["ratio"])), default=None)
        return {"status": "no_fit", **record, "probes": probes,
                **({"closest_variables": closest["variables"], "closest_profile": closest["profile"]} if closest else {})}

    def distance(entry: dict) -> float:
        off = abs(math.log(entry["ratio"]))
        if goal_constraints and entry.get("constraints"):
            off += REFERENCE_WEIGHTS[1] * abs(math.log(max(1, entry["constraints"]) / goal_constraints))
        return off

    best = min(inside, key=distance)
    outside = sorted(name for name, value in best["profile"].items()
                     if not sizes[name]["minimum"] <= value <= sizes[name]["maximum"])
    return {"status": "fits", **record, "profile": best["profile"], "variables": best["variables"],
            "constraints": best["constraints"], "outside_range": outside, "probes": probes}


# Feasibility fit after a proven-infeasible instance: one declared difficulty parameter at a time is moved to an end
# of its range, then halfway back, and the same seeds are generated, built and solved until a first solution.
FEASIBILITY_FIT_SECONDS = 180
FEASIBILITY_PROBE_SECONDS = 20


def _first_solution(path: Path, time_limit: float) -> dict:
    """SCIP until its first solution, checked row by row against the reloaded model outside the generated code."""
    from pyscipopt import Model

    model = Model()
    model.hideOutput()
    try:
        model.readProblem(str(path))
        snapshot = extract_model(model, MODEL["form"])
        model.setRealParam("limits/time", float(time_limit))
        model.setIntParam("limits/solutions", 1)
        model.setIntParam("parallel/maxnthreads", 1)
        model.setIntParam("lp/threads", 1)
        getattr(model, "optimizeNogil", model.optimize)()
        status = str(model.getStatus())
        if model.getNSols() == 0:
            return {"status": status, "feasible": False}
        best = model.getBestSol()
        values = {variable.name: float(model.getSolVal(best, variable)) for variable in model.getVars(transformed=False)}
        return {"status": status, "feasible": bool(check_solution(snapshot, values)["valid"])}
    finally:
        model.freeProb()


def fit_feasibility(generator, config: dict, profile: dict, seeds: list, directory: Path) -> dict:
    """Smallest move of one declared difficulty parameter at which every seed's instance has a checked solution.

    Each adjustable difficulty parameter is tried at the ends of its declared range; at the first end where every
    seed has a solution (and its own matrix, and the small validation profile is not infeasible), halfway back to
    the default is tried too and kept when it also works. Task-supplied parameters keep their values. The returned
    ``profile`` holds the one parameter that changes.
    """
    schema = config.get("parameter_schema") or []
    fixed = (config.get("problem") or {}).get("parameters") or {}
    tunable = [entry for entry in schema if entry.get("role") == "difficulty" and entry.get("adjustable")
               and entry["type"] in ("integer", "number") and entry["name"] not in fixed]
    if not tunable:
        return {"status": "no_difficulty_parameters"}
    limit = min(FEASIBILITY_PROBE_SECONDS, float(config.get("solve_time_limit", 30)))
    deadline, probes = time.monotonic() + FEASIBILITY_FIT_SECONDS, []
    directory.mkdir(parents=True, exist_ok=True)
    from .compute import resources
    workers = max(1, min(len(seeds), resources(config)["cpus"]))

    small = next((item["profile"] for item in config.get("validation_profiles") or [] if item.get("name") == "small"), None)

    def probe(name: str, value) -> dict | None:
        """Every seed needs a checked solution and its own matrix; the small profile must not be infeasible."""
        record = {"profile": {name: value}, "feasible": True}
        cases = [(f"seed {seed}", seed, {**profile, name: value}) for seed in seeds]
        if small is not None:
            cases.append((f"small profile, seed {seeds[0]}", seeds[0], {**small, name: value}))
        paths, matrices = [], set()
        try:
            for label, seed, case_profile in cases:  # generated code runs here, in the main thread, under its time limit
                if time.monotonic() > deadline:
                    return None
                path = directory / f"probe_{len(probes)}_{len(paths)}.mps"
                try:
                    snapshot = _build(generator, _generate(generator, seed, case_profile), path)
                except Exception as exc:
                    record.update(feasible=False, error=f"{label}: {type(exc).__name__}: {exc}"[:300])
                    break
                if label.startswith("seed"):
                    matrices.add(matrix_fingerprint(snapshot))
                paths.append((label, path))
            if record["feasible"] and len(matrices) < len(seeds):
                record.update(feasible=False, error="different seeds give an identical matrix")
            if record["feasible"]:
                with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                    solved = list(pool.map(lambda item: _first_solution(item[1], limit), paths))
                failing = [f"{label}: {result['status']}" for (label, _), result in zip(paths, solved)
                           if not result["feasible"] and (label.startswith("seed") or result["status"] == "infeasible")]
                if failing:
                    record.update(feasible=False, status="; ".join(failing))
        finally:
            for _, path in paths:
                path.unlink(missing_ok=True)
        probes.append(record)
        return record

    def cast(entry: dict, value):
        return int(round(value)) if entry["type"] == "integer" else float(value)

    for entry in tunable:
        name = entry["name"]
        default = profile.get(name, entry["default"])
        for end in (entry["minimum"], entry["maximum"]):
            if end == default:
                continue
            record = probe(name, cast(entry, end))
            if record is None:
                return {"status": "out_of_time", "probes": probes}
            if not record["feasible"]:
                continue
            middle = cast(entry, (default + end) / 2)
            if middle not in (default, cast(entry, end)):
                closer = probe(name, middle)
                if closer is not None and closer["feasible"]:
                    record = closer
            return {"status": "fits", "parameter": name, "previous": default, "profile": record["profile"],
                    "probes": probes}
    return {"status": "no_fit", "parameters": [entry["name"] for entry in tunable], "probes": probes}


MAX_SEEDS_PER_JOB = 8


def _seeds(config: dict, chunk_index):
    seeds = config.get("seeds")
    if chunk_index is not None:
        chunks = config.get("chunks")
        if not isinstance(chunks, list) or type(chunk_index) is not int or not 0 <= chunk_index < len(chunks):
            raise ValueError("Chunk index does not match the configured seed chunks")
        if sorted(seed for chunk in chunks for seed in chunk) != sorted(seeds or []):
            raise ValueError("Seed chunks must partition the configured seeds")
        seeds = chunks[chunk_index]
    if (not isinstance(seeds, list) or not seeds or len(seeds) > MAX_SEEDS_PER_JOB
            or any(type(seed) is not int or not 0 <= seed <= 2147483647 for seed in seeds)
            or len(seeds) != len(set(seeds))):
        raise ValueError("Configuration needs 1–8 unique nonnegative 32-bit integer seeds")
    return seeds


def _reference_features(config: dict, run_dir: Path) -> dict | None:
    reference = config.get("reference")
    if not isinstance(reference, dict) or not reference.get("path"):
        return None
    cache = run_dir / "reference_features.json"
    try:
        snapshot = read_mps(Path(reference["path"]))
        features = instance_features.structural_features(snapshot)
        features["numbers"] = instance_features.coefficient_statistics(snapshot)
    except (OSError, ValueError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
    _write_json(cache, {"instance": reference.get("name"), "features": features})
    return features


FEASIBILITY_POLICIES = ("certified", "allow_unverified")
# "prefer": a planted witness is expected, but an instance whose witness fails is still certified by a
# checked solver incumbent (flagged witness_invalid). "require": a failing witness rejects the instance.
WITNESS_POLICIES = ("prefer", "require")


def _witness_outcome(audit: dict) -> None:
    """Reconcile a valid witness with the solver audit (the witness already proves feasibility)."""
    if audit.get("status") == "inconclusive" and not audit.get("has_incumbent") \
            and audit.get("solver_status") not in ("unbounded", "inforunbd"):
        # No incumbent within the limit only means the instance is hard for this solver.
        audit.update(valid=True, status="passed", repairable=False, errors=[],
                     note="No solver incumbent within the time limit; feasibility is certified by the checked witness")
    elif audit.get("status") == "infeasible":
        audit.update(valid=False, status="failed", repairable=True, errors=[
            "The validation solver reported this instance infeasible although the feasibility witness satisfies every row exactly: the "
            "model is numerically unstable. Reduce big-M constants and coefficient ranges (derive tight bounds from data)."])


def _feasibility(witness_check, audit: dict, policy: str) -> dict:
    """How this instance's feasibility is established: a checked witness and/or a checked solver incumbent."""
    basis = []
    if witness_check is not None and witness_check.get("valid"):
        basis.append("witness")
    if audit.get("incumbent_validation") == "passed":
        basis.append("incumbent")
    record = {"certified": bool(basis), "basis": basis, "policy": policy}
    if "witness" in basis:
        record["witness_objective"] = witness_check.get("objective")
    if witness_check is not None and not witness_check.get("valid"):
        record["witness_invalid"] = True
        record["warning"] = ("The planted feasibility witness violates the model; feasibility rests on the solver "
                             "incumbent. This can indicate a modeling error.")
    if not basis:
        record["reason"] = ("Not solved under the sampled solve policy and no witness was provided; only structure and "
                            "the MPS roundtrip were checked")
    return record


def feasibility_summary(records: list[dict], policy: str) -> dict:
    certified = [r for r in records if r.get("certified")]
    return {"policy": policy, "instances": len(records), "certified": len(certified),
            "unverified": len(records) - len(certified),
            "by_witness": sum("witness" in r.get("basis", []) for r in records),
            "by_incumbent": sum("incumbent" in r.get("basis", []) for r in records),
            "witness_only": sum(r.get("basis") == ["witness"] for r in records),
            "witness_invalid": sum(bool(r.get("witness_invalid")) for r in records)}


def witness_summary(checks: list[dict]) -> str:
    passed = sum(check.get("feasibility_witness") == "passed" for check in checks)
    failed = sum(check.get("feasibility_witness") == "failed" for check in checks)
    return ("passed" if checks and passed == len(checks) else "invalid_for_some" if failed
            else "partial" if passed else "not_provided")


_ROW = re.compile(r"Linear constraint violated: ([^;]+);")


def solver_evidence(audit: dict, witness_errors: list[str], snapshot: dict, limit: int = 5) -> str:
    """What the solver says about an instance whose planted witness failed, for the repair agent."""
    if audit.get("incumbent_validation") == "passed":
        text = ("The solver found a feasible solution of this instance that passes the independent row check "
                f"(objective {audit.get('objective')!r}), so the instance is feasible and the planted construction is "
                "what is wrong. Fix the construction; if it follows the specification, the model may encode a "
                "constraint differently from it.")
        values, rows = audit.get("values") or {}, {row["name"]: row for row in snapshot["rows"]}
        shown = []
        for name in dict.fromkeys(m.group(1) for error in witness_errors for m in _ROW.finditer(error)):
            row = rows.get(name)
            if row is None or len(shown) >= limit:
                continue
            activity = math.fsum(c * (values.get(v) or 0.0) for v, c in row["coefficients"].items())
            shown.append(f"{name}: solver activity {activity:.6g} within [{row['lower']}, {row['upper']}]")
        return text + (" Rows the witness violates, at the solver's solution: " + "; ".join(shown) if shown else "")
    if audit.get("status") == "infeasible":
        return ("The solver proves this instance infeasible: no assignment satisfies the model for this data. Either the "
                "data recipe does not produce what the planted construction assumes, or the model forbids something "
                "the specification allows.")
    return (f"The solver found no feasible solution within the time limit ({audit.get('solver_status')}); "
            "the instance's feasibility is unknown without a valid witness.")


def flatten_witness(witness):
    """Map nested witness values such as {"x": [[1, 0]], "y": {"a": 2}} to names x_0_0 and y_a.

    A flat witness is returned unchanged. Any assignment that satisfies every row certifies
    feasibility, so a mapping that guesses the naming wrongly can only be rejected, never
    accept an infeasible instance.
    """
    if not isinstance(witness, dict) or not any(isinstance(value, (list, dict)) for value in witness.values()):
        return witness, False
    flat, stack = {}, [(str(key), value, 0) for key, value in witness.items()]
    while stack:
        name, value, depth = stack.pop()
        if isinstance(value, list) and depth < 8:
            stack.extend((f"{name}_{index}", item, depth + 1) for index, item in enumerate(value))
        elif isinstance(value, dict) and depth < 8:
            stack.extend((f"{name}_{key}", item, depth + 1) for key, item in value.items())
        else:
            flat[name] = value
    return flat, True


def _integer_witness(snapshot, witness, failed, model_path, time_limit):
    """Retry a rejected witness with only its integer part fixed; SCIP recomputes the continuous values.

    The integer assignment plus a checked continuous completion is still a feasibility
    certificate. The original row violations are kept as a warning, because they can point
    to a mismatch between the data recipe and the model.
    """
    integers = {v["name"]: v for v in snapshot["variables"] if v["type"] != "CONTINUOUS"}
    if not isinstance(witness, dict) or any("exactly the model's variables" in error for error in failed["errors"]):
        return failed
    if len(integers) == len(snapshot["variables"]):
        return failed  # no continuous values to recompute: the row errors already say everything
    names = {v["name"] for v in snapshot["variables"]}
    if any(type(value) not in (int, float) or not math.isfinite(value) for name, value in witness.items() if name in names):
        return failed  # malformed values are a recipe error, not a numerical discrepancy
    part = {}
    for name, variable in integers.items():
        value = witness.get(name)
        if value is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value) or abs(value - round(value)) > 1e-6:
            return failed
        if (variable["lower"] is not None and value < variable["lower"] - 1e-6) or \
                (variable["upper"] is not None and value > variable["upper"] + 1e-6):
            return failed
        part[name] = value
    if not part:
        return failed
    completion = complete_witness(model_path, snapshot, part, time_limit)
    if not completion["valid"]:
        # Tell the repair that the integer assignment itself is wrong, not only its continuous values.
        return {**failed, "integer_completion": completion,
                "errors": [*failed["errors"][:3], "The integer assignment itself is infeasible: with only the witness's "
                           "integer values fixed, " + completion["errors"][0], *failed["errors"][3:29]]}
    return {"valid": True, "errors": [], "objective": completion.get("objective"), "completion": completion,
            "continuous_values_recomputed": True, "given_integer_values": len(part),
            "warning": "The witness's own continuous values violated rows; SCIP recomputed them with its integer values fixed",
            "original_errors": failed["errors"][:10]}


def _profile_witness(data, snapshot, model_path, time_limit) -> bool:
    """Whether the profile instance's own witness (if any) is a valid, completable assignment."""
    if not isinstance(data, dict) or "feasibility_witness" not in data:
        return False
    witness, _ = flatten_witness(data["feasibility_witness"])
    check = check_solution(snapshot, witness, allow_zero_extras=True, allow_missing=True)
    if check["valid"] and check.get("omitted_variables"):
        check = complete_witness(model_path, snapshot, witness, time_limit)
    return bool(check["valid"])


def solver_of(config: dict) -> str:
    """The configured validation solver (default SCIP), with operator plugins registered."""
    settings = config.get("solver") or {}
    solvers.load_plugins(settings.get("plugins"))
    name = settings.get("name", "scip")
    if name not in solvers.known():
        raise ValueError(f"Unknown solver {name}; known: {', '.join(solvers.known())}")
    return name


def size_floor(generator, config: dict, profile: dict, seed) -> dict | None:
    """The instance at the smallest sizes the declared ranges allow (every adjustable size parameter at its minimum),
    against the original instance: ``above`` when it has more constraints or more variables than the original, so
    that no declared size makes an instance as small as the original. None without a reference size or a size
    parameter."""
    reference = (config.get("reference") or {}).get("dimensions") or {}
    if not reference.get("variables"):
        return None
    fixed = (config.get("problem") or {}).get("parameters") or {}
    smallest = {entry["name"]: entry["minimum"] for entry in parameters.size_parameters(config.get("parameter_schema") or [])
                if entry["role"] == "size" and entry["name"] not in fixed and parameters._number(entry.get("minimum"))}
    if not smallest:
        return None
    record = {"profile": smallest, "reference_variables": reference.get("variables"),
              "reference_constraints": reference.get("constraints")}
    try:
        built = _build(generator, _generate(generator, seed, {**profile, **smallest}))["dimensions"]
    except Exception as exc:
        return {"status": "failed", **record, "error": f"{type(exc).__name__}: {exc}"[:400]}
    record.update(variables=built["variables"], constraints=built["constraints"])
    larger = built["variables"] > reference["variables"] or (
        reference.get("constraints") and built["constraints"] > reference["constraints"])
    return {"status": "above" if larger else "below", **record}


PROBE_SECONDS = 120.0  # the time the parameter probes may take in all


def _probe_values(item: dict, current) -> list:
    """Values of one declared parameter to try against its current value: the other boolean, or the minimum and a value
    above (a size parameter grows by half, any other goes to its maximum), inside the declared range."""
    if item.get("type") == "boolean" or isinstance(current, bool):
        return [not current]
    if item.get("type") not in ("integer", "number") or not isinstance(current, (int, float)):
        return []
    low, high = item.get("minimum"), item.get("maximum")
    up = (current + max(1, abs(current) / 2) if item.get("role") == "size" else high)
    values = [value for value in (low, min(up, high) if up is not None and high is not None else up)
              if isinstance(value, (int, float)) and not isinstance(value, bool)]
    if item.get("type") == "integer":
        values = [int(round(value)) for value in values]
    return [value for value in dict.fromkeys(values) if value != current]


def _parameter_effects(generator, config, seed, profile) -> dict:
    """Declared parameters that leave the generated data unchanged at every probed value: generate_data reads them,
    or not even that, but the data do not depend on them. Each parameter is moved alone from ``profile``; one that
    changes the data at some value has an effect. A parameter whose probes all fail is not judged."""
    fixed = set(((config.get("problem") or {}).get("parameters") or {}))

    def fingerprint(data):
        return digest({key: value for key, value in data.items() if key != "feasibility_witness"})

    base, started = fingerprint(_generate(generator, seed, profile)), time.monotonic()
    idle, unprobed = [], []
    for item in config.get("parameter_schema") or []:
        name = item.get("name") if isinstance(item, dict) else None
        if not name or name in fixed or name not in profile:
            continue
        values = _probe_values(item, profile[name])
        if not values:
            continue
        if time.monotonic() - started > float(config.get("parameter_probe_seconds", PROBE_SECONDS)):
            unprobed.append(name)
            continue
        tried = []
        for value in values:
            try:
                changed = fingerprint(_generate(generator, seed, {**profile, name: value})) != base
            except Exception:  # an invalid combination says nothing about the parameter's effect
                continue
            tried.append(value)
            if changed:
                break
        else:
            if tried:
                idle.append({"name": name, "value": profile[name], "tried": tried})
    return {"idle": idle, "unprobed": unprobed, "seconds": round(time.monotonic() - started, 1)}


def _profile_checks(generator, config, seed, solve_limit, run_dir):
    """Validate declared reduced profiles: reproducibility, structure, MPS and a checked incumbent."""
    checks, small = [], None
    for item in config.get("validation_profiles") or []:
        name, profile = item["name"], item["profile"]
        validate_data(profile)
        check = {"name": name, "profile": profile, "seed": seed}
        checks.append(check)
        directory = run_dir / "profiles" / name / f"seed_{seed}"
        directory.mkdir(parents=True, exist_ok=True)
        try:
            data = _generate(generator, seed, profile)
            if digest(data) != digest(_generate(generator, seed, profile)):
                raise ValueError("generation is not reproducible")
            _write_json(directory / "data.json", data)
            snapshot = _build(generator, data, directory / MODEL["file"])
        except Exception as exc:
            # The default profile passed; say which declared-range profile broke the generator.
            raise ValueError(f"Validation profile {name} {json.dumps(profile, sort_keys=True)} (seed {seed}) failed: "
                             f"{type(exc).__name__}: {exc}. generate_data and build_model must work for every value "
                             "inside the declared parameter_schema ranges (derive or clamp dependent quantities inside generate_data).") from exc
        limit = min(solve_limit, config.get("profile_time_limit", 30))
        audit = audit_mps(directory / MODEL["file"], snapshot, time_limit=limit, solver=solver_of(config))
        if (not audit["valid"] and audit.get("status") == "inconclusive" and not audit.get("has_incumbent")
                and audit.get("solver_status") not in ("unbounded", "inforunbd")):
            # No incumbent within the short profile budget means hard, not broken: generation, structure
            # and the MPS roundtrip already passed. A checked witness additionally certifies feasibility.
            certified = _profile_witness(data, snapshot, directory / MODEL["file"], limit)
            audit.update(valid=True, status="passed", repairable=False, errors=[],
                         note="No incumbent within the profile time limit"
                              + ("; feasibility certified by the checked witness" if certified else ""))
            check["certified_by_witness"] = certified
        check.update(dimensions=snapshot["dimensions"], status=audit["status"], solver_status=audit.get("solver_status"),
                     objective=audit.get("objective"), errors=audit.get("errors", []))
        _write_json(directory / "audit.json", {k: v for k, v in audit.items() if k != "values"})
        if not audit["valid"]:
            return checks, None, {"status": audit["status"], "repairable": audit.get("repairable", True),
                                  "message": f"Validation profile {name} {profile} failed: " + "; ".join(audit.get("errors", []))}
        if name == "small" and audit.get("objective") is not None:  # crosscheck needs a solved reference
            small = {"data": data, "snapshot": snapshot, "audit": audit}
    return checks, small, None


def _independent_built(path, index, reference_case, run_dir) -> tuple[dict, dict | None, Path]:
    """Build one independent version on the shared data (generated code: main thread, time-limited)."""
    entry = {"module": path}
    destination = run_dir / "crosscheck" / f"independent_{index}{Path(MODEL['file']).suffix}"
    try:
        independent = _load_module(path, required=("build_model",), name=f"independent_builder_{index}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        snapshot = _build(independent, reference_case["data"], destination)
    except Exception as exc:  # The independent version is itself agent-written.
        entry.update(status="failed", error=f"{type(exc).__name__}: {exc}"[:600])
        return entry, None, destination
    entry.update(sense=snapshot["sense"], dimensions=snapshot["dimensions"])
    return entry, snapshot, destination


def _independent_solved(entry, snapshot, destination, reference_case, time_limit, solver: str = "scip") -> dict:
    """Solve a built independent version; no generated code runs here, so versions solve concurrently."""
    solved = solvers.solve(solver, destination, time_limit, with_values=False)  # same solver as the candidate
    objective, bound = solved["objective"], solved.get("dual_bound")
    if snapshot["sense"] != reference_case["snapshot"]["sense"]:
        # max f and min -f describe the same optimum with opposite sign.
        objective = -objective if objective is not None else None
        bound = -bound if bound is not None else None
    entry.update(status=solved["status"], objective=objective, dual_bound=bound, seconds=solved.get("seconds"),
                 time_limit=time_limit)
    return entry


def _interval(objective: float, bound: float | None) -> tuple[float, float]:
    """Where a solve places the optimum: between its incumbent and its dual bound. An "optimal" status means optimal
    within the solver's gap tolerance, so even a proven optimum is this interval rather than a single value."""
    return tuple(sorted((objective, bound if bound is not None else objective)))


def _overlap(first: tuple[float, float], second: tuple[float, float], slack: float = 1e-6) -> bool:
    """Whether two solves can share one optimum: their intervals meet, up to a relative ``slack``."""
    scale = max(1.0, *(abs(value) for value in (*first, *second)))
    return max(first[0], second[0]) <= min(first[1], second[1]) + slack * scale


def _optimum_slack() -> float:
    """How far apart two solves of the same model may place its optimum. An interior-point SDP solve is accurate to
    about the DIMACS tolerance its solution is checked to, less on an SDP without a strictly feasible point; two
    equivalent formulations (one with redundant rows) then differ by more than 1e-6."""
    if MODEL["form"] == "sdp":
        from .sdp import DIMACS_TOL

        return DIMACS_TOL
    return 1e-6


def _await_independents(path: Path, limit: float) -> tuple[dict, float]:
    """Crosscheck settings the orchestrator writes once the independent versions exist (they are written
    while this job already runs); seconds waited."""
    started = time.monotonic()
    while not path.is_file():
        if time.monotonic() - started > limit:
            return ({"mode": "unavailable", "error": f"The independent versions were not written within {limit:.0f} s"},
                    round(time.monotonic() - started, 1))
        time.sleep(1)
    return json.loads(path.read_text()), round(time.monotonic() - started, 1)


CROSSCHECK_REDUCTIONS = 3


def _crosscheck_case(generator, config, seed, solve_limit, run_dir, case):
    """The shared data for the crosscheck: ``case`` when the candidate optimum is proven there, otherwise the first of
    up to three further halvings of the size parameters, down to their declared minimums, at which it is (``case``
    again when there is none).

    Comparing optima needs a proven candidate optimum; a hard model can be too hard to solve even at the small profile,
    and a smaller instance of the same model still shows whether the formulations agree.
    """
    if case is None or case["audit"].get("solver_status") == "optimal":
        return case
    schema = config.get("parameter_schema") or []
    profiles = config.get("validation_profiles") or []
    profile = profiles[0]["profile"] if case["profile_name"] == "small" and profiles else config.get("profile") or {}
    limit = min(solve_limit, config.get("profile_time_limit", 30))
    for step in range(1, CROSSCHECK_REDUCTIONS + 1):
        profile = parameters.halved_sizes(schema, profile, keep_two=False)
        if profile is None:
            break
        directory = run_dir / "profiles" / f"crosscheck_{step}" / f"seed_{seed}"
        directory.mkdir(parents=True, exist_ok=True)
        try:
            data = _generate(generator, seed, profile)
            snapshot = _build(generator, data, directory / MODEL["file"])
        except Exception:  # the declared profiles passed; a smaller size the generator rejects ends the search
            break
        audit = audit_mps(directory / MODEL["file"], snapshot, time_limit=limit, solver=solver_of(config))
        if audit.get("solver_status") == "optimal" and audit.get("objective") is not None:
            return {"data": data, "snapshot": snapshot, "audit": audit, "profile_name": f"reduced_{step}", "profile": profile}
    return case


def _crosscheck(config, run_dir, reference_case, solve_limit) -> dict:
    """Compare the candidate with independently written build_model versions on the same data.

    The candidate agrees when its optimum matches any independent version, so one faulty
    independent author cannot reject a correct candidate. It disagrees when it matches none of
    the independent versions that were solved to optimality. Optima match when the two solves'
    objective-to-bound intervals meet. A candidate without objective terms agrees with a version
    that finds a solution on the same data and disagrees with one that proves it infeasible.
    """
    settings = config.get("crosscheck")
    waited = None
    if isinstance(settings, dict) and settings.get("pending"):
        settings, waited = _await_independents(run_dir / Path(settings["pending"]).name,
                                               float(config.get("crosscheck_wait_seconds", 900)))
    if isinstance(settings, dict) and settings.get("mode") == "unavailable":
        return {"status": "unavailable", "error": settings.get("error")}
    modules = []
    if isinstance(settings, dict):
        modules = list(settings.get("modules") or ([settings["module"]] if settings.get("module") else []))
    if not isinstance(settings, dict) or settings.get("mode") not in {"report", "gate"} or not modules:
        return {"status": "not_requested"}
    candidate = reference_case["audit"]
    comparable = candidate.get("solver_status") == "optimal" and candidate.get("objective") is not None
    # Independent versions get a limit scaled to how long the candidate needed on the same data
    # (they encode the same model); without a proven candidate optimum nothing can be compared,
    # so they are only built (which still checks that they run) and not solved.
    limit = min(solve_limit, config.get("crosscheck_time_limit", 60))
    if comparable and candidate.get("solve_seconds") is not None:
        limit = min(limit, max(20.0, 5 * float(candidate["solve_seconds"])))
    result = {"mode": settings["mode"], "modules": modules, "data_profile": reference_case["profile_name"],
              **({"data_profile_values": reference_case["profile"]} if reference_case.get("profile") else {}),
              "candidate": {"sense": reference_case["snapshot"]["sense"], "status": candidate.get("solver_status"),
                            "objective": candidate.get("objective"), "dimensions": reference_case["snapshot"]["dimensions"]},
              "independent_time_limit": limit if comparable else None}
    if waited is not None:
        result["waited_for_independents_seconds"] = waited
    builds = [_independent_built(path, index, reference_case, run_dir) for index, path in enumerate(modules)]
    independents = [entry for entry, _, _ in builds]
    bases = settings.get("bases") or []
    for index, entry in enumerate(independents):
        if index < len(bases):
            entry["basis"] = bases[index]  # what its author saw: the specification, or the task and its sources
    solvable = [item for item in builds if item[1] is not None]
    if not comparable:
        for entry, _, _ in solvable:
            entry.update(status="not_solved", objective=None)
    elif solvable:
        from .compute import resources
        workers = max(1, min(len(solvable), resources(config)["cpus"]))
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(lambda item: _independent_solved(*item, reference_case, limit, solver_of(config)), solvable))
    result["independents"] = independents
    result["independent"] = independents[0]  # first version, kept for older report readers
    built = [entry for entry in independents if entry["status"] != "failed"]
    if not built:
        result.update(status="independent_failed", error="; ".join(entry["error"] for entry in independents))
        return result
    if not comparable:
        result["status"] = "inconclusive"
        result["reason"] = ("The candidate was not solved to optimality on the shared data, so optima cannot be compared; "
                            "the independent versions were built but not solved")
        return result
    a = candidate["objective"]
    variables = reference_case["snapshot"].get("variables")
    if variables is not None and not any(variable.get("objective") for variable in variables):
        # Without objective terms every feasible solution is optimal (a feasibility problem, as some MIPLIB instances
        # are). Independent authors may still choose an objective, so the versions are compared on feasibility.
        result["comparison"] = "feasibility"
        for entry in built:
            if entry.get("objective") is not None or entry["status"] == "unbounded":
                entry["matches"] = True
            elif entry["status"] == "infeasible":
                entry["matches"] = False
        decided = [entry for entry in built if "matches" in entry]
        if not decided:
            result["status"] = "inconclusive"
            result["reason"] = ("The candidate has no objective, and no independent model found a solution or proved "
                                "the data infeasible within its limit")
            return result
        agree = sum(entry["matches"] for entry in decided)
        result.update(status="agree" if agree else "disagree", votes={"agree": agree, "disagree": len(decided) - agree})
        return result
    result["comparison"] = "optimum"
    mine = _interval(a, candidate.get("dual_bound"))
    slack = _optimum_slack()
    optimal = [entry for entry in built if entry["status"] == "optimal"]
    matches = [_overlap(mine, _interval(entry["objective"], entry.get("dual_bound")), slack) for entry in optimal]
    # An unfinished independent solve still decides when its objective-to-bound interval misses the candidate's.
    excluded = [entry for entry in built if entry["status"] != "optimal" and entry.get("objective") is not None
                and entry.get("dual_bound") is not None
                and not _overlap(mine, _interval(entry["objective"], entry["dual_bound"]), slack)]
    for entry, match in zip(optimal, matches):
        entry["matches"] = match
    for entry in excluded:
        entry["matches"] = False
    if not optimal and not excluded:
        result["status"] = "inconclusive"
        result["reason"] = ("No independent model was solved to optimality within its limit, and none of their "
                            "objective-to-bound intervals excludes the candidate optimum")
        return result
    agree = sum(matches)
    result.update(status="agree" if agree else "disagree",
                  compared_objectives=[a, *(entry["objective"] for entry in optimal)],
                  votes={"agree": agree, "disagree": len(matches) - agree + len(excluded)})
    if excluded:
        result["excluded_by_bounds"] = [{"module": entry["module"], "objective": entry["objective"],
                                         "dual_bound": entry["dual_bound"]} for entry in excluded]
    if len(optimal) > 1 and not agree:
        others = [_interval(entry["objective"], entry.get("dual_bound")) for entry in optimal]
        result["independents_agree"] = all(_overlap(others[0], other, slack) for other in others[1:])
    return result


RANDOM_SOLUTIONS = 5  # solutions the checker builds from the problem's definition, each tried in the model
FINDING_CHARACTERS = 6000  # of a solution or of the data shown in a finding


def _shown(value) -> object:
    """A solution or data for a finding: as it is when small, else its JSON cut at FINDING_CHARACTERS."""
    text = json.dumps(value, default=str)
    return value if len(text) <= FINDING_CHARACTERS else text[:FINDING_CHARACTERS] + " ...[cut]"


def _fixed_solve(path: Path, assignment: dict, limit: float) -> dict:
    """The model at ``path`` with the variables of ``assignment`` fixed and the rest completed by SCIP: its status and
    objective, or which assigned values the model's own bounds exclude."""
    import pyscipopt

    model = pyscipopt.Model()
    model.hideOutput()
    try:
        model.readProblem(str(path))
        variables = {var.name: var for var in model.getVars()}
        unknown = [name for name in assignment if name not in variables]
        if unknown:
            return {"status": "unknown_variables", "names": unknown[:10]}
        outside = []
        for name, value in assignment.items():
            var, value = variables[name], float(value)
            if var.vtype() in ("BINARY", "INTEGER", "IMPLINT"):
                value = float(round(value))
            lower, upper = var.getLbOriginal(), var.getUbOriginal()
            if not math.isfinite(value) or value < lower - 1e-9 or value > upper + 1e-9:
                outside.append(f"{name}={value:g} outside its bounds [{lower:g}, {upper:g}]")
                continue
            model.chgVarLb(var, value)
            model.chgVarUb(var, value)
        if outside:
            return {"status": "infeasible", "bounds": outside[:10]}
        model.setRealParam("limits/time", limit)
        model.setIntParam("parallel/maxnthreads", 1)
        model.setIntParam("lp/threads", 1)
        getattr(model, "optimizeNogil", model.optimize)()
        return {"status": str(model.getStatus()), "objective": model.getObjVal() if model.getNSols() else None}
    finally:
        model.freeProb()


CONTINUOUS_OBJECTIVE_TOLERANCE = 1e-4  # relative, between the problem's and a continuous model's objectives


def _problem_check(generator, config, run_dir, case, solve_limit) -> dict:
    """Whether the candidate's model is the problem the task names, tested on the crosscheck data with a checker of the
    problem's solutions written independently from the task (never from the model).

    The model's incumbent, read by the candidate's solution_from_model, must satisfy every requirement the checker
    tests; each solution the checker builds from the problem's definition, written into the model by
    model_from_solution, must be feasible there; and the model's objective must give every such solution the
    problem's objective value up to one constant, with the sign the two senses imply. A failing solution is the
    finding: a concrete counterexample for the adjudication and the repair.
    """
    settings, waited = config.get("problem_check"), None
    if isinstance(settings, dict) and settings.get("pending"):
        settings, waited = _await_independents(run_dir / Path(settings["pending"]).name,
                                               float(config.get("crosscheck_wait_seconds", 900)))
    if not isinstance(settings, dict) or settings.get("mode") not in ("report", "gate"):
        return {"status": "not_requested"}
    if not settings.get("module"):
        return {"status": "unavailable", "mode": settings.get("mode"), "error": settings.get("error")}
    result = {"mode": settings["mode"], "module": settings["module"], "data_profile": case["profile_name"]}
    if waited is not None:
        result["waited_for_checker_seconds"] = waited
    data, audit = case["data"], case["audit"]
    # The checker sees the problem's data only: never the solution the generator planted.
    public = {key: value for key, value in data.items() if key != "feasibility_witness"}
    limit = min(solve_limit, float(config.get("crosscheck_time_limit", 60)), 30.0)

    def disagree(kind: str, solution, **details) -> dict:
        finding = {"kind": kind, "solution": _shown(solution), **details, "data": _shown(data)}
        return {**result, "status": "disagree", "finding": finding}

    try:
        checker = _load_module(settings["module"], required=CHECKER_FUNCTIONS, name="problem_checker")
        sense = getattr(checker, "OBJECTIVE_SENSE", None)
        if sense not in ("minimize", "maximize", None):
            raise ValueError(f"OBJECTIVE_SENSE must be 'minimize', 'maximize' or None, not {sense!r}")
    except Exception as exc:  # the checker is agent-written too
        return {**result, "status": "checker_failed", "error": f"{type(exc).__name__}: {exc}"[:600]}
    result["problem_sense"] = sense
    # The composite objects of the data (crew pairings, routes, patterns) meet the conditions the problem definition
    # states for their kind: an object that breaks one, or whose data lack what a condition refers to, is no object of
    # the problem.
    if callable(getattr(checker, "check_objects", None)):
        try:
            with _time_limit("check_objects", "Check each object's conditions directly from the data."):
                broken = checker.check_objects(copy.deepcopy(public))
            if not isinstance(broken, list):
                raise ValueError("check_objects must return a list of strings")
        except Exception as exc:
            return {**result, "status": "checker_failed", "error": f"check_objects failed: {type(exc).__name__}: {exc}"[:600]}
        result["objects"] = {"violations": [str(item) for item in broken[:20]], "count": len(broken)}
        if broken:
            return disagree("objects_violate_definition", None, violations=[str(item) for item in broken[:20]])
    # The model's objective is the problem's up to a constant, negated when the model optimizes the other way.
    sign = -1.0 if sense and sense != case["snapshot"]["sense"] else 1.0
    offsets = []  # model objective minus sign times problem objective, one per solution both sides valued

    def check(solution) -> tuple[list, float | None]:
        with _time_limit("check_solution", "Check each requirement directly from the data."):
            violations = checker.check_solution(copy.deepcopy(public), copy.deepcopy(solution))
        if not isinstance(violations, list):
            raise ValueError("check_solution must return a list of strings")
        if violations or sense is None:
            return violations, None
        with _time_limit("solution_objective", "Compute the objective directly from the data."):
            value = float(checker.solution_objective(copy.deepcopy(public), copy.deepcopy(solution)))
        return violations, value

    values = audit.get("values")
    if values:
        try:
            with _time_limit("solution_from_model", "Read the solution from the variable values directly."):
                solution = generator.solution_from_model(copy.deepcopy(data), dict(values))
        except Exception as exc:
            return {**result, "status": "candidate_error",
                    "error": f"solution_from_model failed: {type(exc).__name__}: {exc}"[:600]}
        try:
            violations, value = check(solution)
        except Exception as exc:
            return {**result, "status": "checker_failed", "error": f"check_solution failed: {type(exc).__name__}: {exc}"[:600]}
        result["incumbent"] = {"violations": violations[:20], "problem_objective": value,
                               "model_objective": audit.get("objective"), "solver_status": audit.get("solver_status")}
        if violations:
            return disagree("model_solution_violates_problem", solution, violations=[str(item) for item in violations[:20]],
                            model_objective=audit.get("objective"))
        if value is not None and audit.get("objective") is not None:
            offsets.append(("model incumbent", solution, audit["objective"] - sign * value, value, audit["objective"]))
    try:
        with _time_limit("random_solutions", "Build each solution directly; bound every loop."):
            built = checker.random_solutions(copy.deepcopy(public), int(_seeds(config, None)[0]), RANDOM_SOLUTIONS)
        built = list(built or [])[:RANDOM_SOLUTIONS]
    except Exception as exc:
        return {**result, "status": "checker_failed", "error": f"random_solutions failed: {type(exc).__name__}: {exc}"[:600]}
    path = run_dir / "problem_check" / "model.mps"
    path.parent.mkdir(parents=True, exist_ok=True)
    _build(generator, data, path)
    tried, rejected_by_checker = [], 0
    for index, solution in enumerate(built):
        try:
            violations, value = check(solution)
        except Exception as exc:
            return {**result, "status": "checker_failed", "error": f"check_solution failed on a solution random_solutions "
                    f"built: {type(exc).__name__}: {exc}"[:600]}
        if violations:
            rejected_by_checker += 1  # the checker contradicts itself: this solution decides nothing
            continue
        try:
            with _time_limit("model_from_solution", "Map the solution to variable values directly."):
                assignment = generator.model_from_solution(copy.deepcopy(data), copy.deepcopy(solution))
            fixed = _fixed_solve(path, {str(name): value for name, value in dict(assignment).items()}, limit)
        except Exception as exc:
            return {**result, "status": "candidate_error",
                    "error": f"model_from_solution failed: {type(exc).__name__}: {exc}"[:600]}
        tried.append({"solution": index, "model_status": fixed["status"], "model_objective": fixed.get("objective"),
                      "problem_objective": value})
        if fixed["status"] == "unknown_variables":
            return {**result, "status": "candidate_error", "error": "model_from_solution names variables the model lacks: "
                    + ", ".join(fixed["names"])}
        if fixed["status"] in ("infeasible", "inforunbd"):
            return disagree("problem_solution_infeasible_in_model", solution, model_status=fixed["status"],
                            excluded_by_bounds=fixed.get("bounds"), problem_objective=value)
        if value is not None and fixed["status"] == "optimal" and fixed.get("objective") is not None:
            offsets.append((f"problem solution {index}", solution, fixed["objective"] - sign * value, value,
                            fixed["objective"]))
    distinct = len({json.dumps(solution, sort_keys=True, default=str) for solution in built})
    result.update(solutions_built=len(built), distinct_solutions=distinct, solutions_tried=tried,
                  checker_rejected_own=rejected_by_checker)
    if len(offsets) > 1:
        scale = max(1.0, *(abs(item[3]) for item in offsets), *(abs(item[4]) for item in offsets))
        # A model without integer variables is solved to the solver's feasibility tolerance in every row, and a
        # quadratic objective carries that tolerance into its value through auxiliary variables (y = F'x, y'y).
        tolerance = 1e-6 if case["snapshot"]["dimensions"].get("integer_variables") != 0 else CONTINUOUS_OBJECTIVE_TOLERANCE
        first = offsets[0]
        for item in offsets[1:]:
            if abs(item[2] - first[2]) > tolerance * scale:
                return disagree("objective_differs", item[1], reference=first[0], compared=item[0],
                                problem_objectives=[first[3], item[3]], model_objectives=[first[4], item[4]],
                                note="The model's objective minus the problem's (sign-adjusted) should be one constant.")
        result["objective_offset"] = first[2]
    if not values and not tried:
        return {**result, "status": "inconclusive",
                "reason": "No model incumbent and no solution of the problem to compare"}
    return {**result, "status": "agree"}


def _data_fields(generator, data: dict) -> dict:
    """Which data keys the generator's DATA_FIELDS describes: independent authors and library users read them there."""
    fields = getattr(generator, "DATA_FIELDS", None)
    keys = [key for key in data if key != "feasibility_witness"]
    if not isinstance(fields, dict):
        return {"status": "missing", "keys": len(keys)}
    undescribed = [key for key in keys if key not in fields]
    return {"status": "complete" if not undescribed else "partial", "keys": len(keys), "undescribed": undescribed[:50]}


OBJECTIVE_CHECK_SECONDS = 20.0


def _objective_check(generator, case, run_dir, config) -> dict:
    """Whether the objective can rank solutions: optimizing it in the opposite direction on the same data must reach
    another value. An objective that is constant on the feasible set (its terms cancel, or the constraints force every
    variable in it) makes every feasible solution optimal, and a point with every variable at its bound nearest zero
    that is feasible and optimal solves the instance whatever its data. Both are decided on the LP relaxation, so they
    need no proven optimum. A model without objective terms is a feasibility problem."""
    audit = case["audit"]
    optimum = audit.get("objective") if audit.get("solver_status") == "optimal" else None
    profile = case.get("profile_name", "default")
    import pyscipopt

    path = run_dir / "objective_check" / "model.mps"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        _build(generator, case["data"], path)
    except Exception as exc:  # the same data built before; a failure here only skips the check
        return {"status": "not_checked", "data_profile": profile, "reason": f"{type(exc).__name__}: {exc}"[:300]}
    limit = min(float(config.get("objective_check_time_limit", OBJECTIVE_CHECK_SECONDS)),
                float(config.get("solve_time_limit", 60)))
    model = pyscipopt.Model()
    model.hideOutput()
    try:
        model.readProblem(str(path))
        if not any(model.getObjective().terms.values()):
            return {"status": "no_objective", "data_profile": profile}
        # The point with every variable at its bound nearest zero.
        zero = model.createSol()
        for var in model.getVars():
            model.setSolVal(zero, var, min(max(0.0, var.getLbOriginal()), var.getUbOriginal()))
        zero_feasible = bool(model.checkSol(zero, printreason=False, original=True))
        zero_objective = model.getSolObjVal(zero, original=True) if zero_feasible else None
        sense = model.getObjectiveSense()
    finally:
        model.freeProb()
    close = lambda value, target: (value is not None and target is not None and math.isfinite(value)
                                   and math.isclose(value, target, rel_tol=1e-6, abs_tol=1e-6))
    # Both properties are decided on the LP relaxation, which contains every integer solution: an objective constant
    # over it is constant on the integer points too, and a feasible zero point at the LP bound is optimal. An integer
    # optimum that merely meets a bound on one instance (a first-fit roll count that is optimal, say) is the data's
    # doing and does not count.
    relaxed, opposite = _relaxation_optima(path, sense, limit)
    result = {"data_profile": profile, "sense": sense, "optimum": optimum,
              "relaxation": {"optimum": relaxed, "opposite": opposite}, "time_limit": limit}
    if close(relaxed, opposite):
        return {**result, "status": "constant", "message": (
            f"The objective is constant on the LP relaxation of the {profile} instance, and so on its feasible set: "
            f"minimizing and maximizing it give the same value {relaxed:g}, so every feasible solution is optimal and the "
            "instances cannot rank solutions. An objective term the task requires is missing or cancels, or the "
            "constraints force every variable in the objective to a fixed value.")}
    if zero_feasible and close(zero_objective, relaxed):
        return {**result, "status": "trivial_solution", "zero_objective": zero_objective, "message": (
            f"The solution that sets every variable to its bound nearest zero is feasible and reaches the LP relaxation's "
            f"bound on the {profile} instance (objective {zero_objective:g}), so it is optimal whatever the data. A "
            "constraint or a linearization the task requires is missing or wrong, or the objective rewards choosing "
            "nothing.")}
    if optimum is None:
        return {**result, "status": "not_checked", "reason": "The candidate optimum is not proven on the shared data"}
    model = pyscipopt.Model()
    model.hideOutput()
    try:
        model.readProblem(str(path))
        model.setMaximize() if sense == "minimize" else model.setMinimize()
        model.setRealParam("limits/time", limit)
        model.setIntParam("parallel/maxnthreads", 1)
        model.setIntParam("lp/threads", 1)
        getattr(model, "optimizeNogil", model.optimize)()
        status = str(model.getStatus())
        other = model.getObjVal() if model.getNSols() else None
        bound = model.getDualbound()
    finally:
        model.freeProb()
    result.update(opposite_status=status, opposite_objective=other, opposite_bound=bound)
    # An opposite solution with the optimum's value is constant only on this instance's integer points, since the
    # relaxation varies: the data's doing, so the objective varies.
    return {**result, "status": "varies" if status in ("unbounded", "inforunbd") or other is not None else "inconclusive"}

def _relaxation_optima(path, sense: str, limit: float) -> tuple[float | None, float | None]:
    """The objective's optimum over the LP relaxation of the model at ``path``, in its own sense and in the opposite
    one; None where the LP is not solved to optimality within ``limit``."""
    import pyscipopt

    values = []
    for maximize in ((sense == "maximize"), (sense != "maximize")):
        model = pyscipopt.Model()
        model.hideOutput()
        try:
            model.readProblem(str(path))
            for var in model.getVars():
                model.chgVarType(var, "C")
            model.setMaximize() if maximize else model.setMinimize()
            model.setRealParam("limits/time", limit)
            model.setIntParam("parallel/maxnthreads", 1)
            model.setIntParam("lp/threads", 1)
            getattr(model, "optimizeNogil", model.optimize)()
            values.append(model.getObjVal() if str(model.getStatus()) == "optimal" else None)
        finally:
            model.freeProb()
    return values[0], values[1]


FAULT_WAIT_SECONDS = 180


def _fault(config, run_dir, case, solve_limit) -> dict:
    """Which side is wrong when the candidate proves an instance infeasible and its planted witness fails.

    The independent build_model versions are written from the specification alone. When one of them finds the
    same data feasible, the candidate model is more restrictive than the specification; when every one of them
    proves it infeasible too, the data recipe generates infeasible instances.
    """
    settings = config.get("crosscheck")
    if isinstance(settings, dict) and settings.get("pending"):
        settings, _ = _await_independents(run_dir / Path(settings["pending"]).name,
                                          float(config.get("fault_wait_seconds", FAULT_WAIT_SECONDS)))
    modules = []
    if isinstance(settings, dict) and settings.get("mode") in {"report", "gate"}:
        modules = list(settings.get("modules") or ([settings["module"]] if settings.get("module") else []))
    if not modules:
        return {"side": "unknown", "reason": "no independent build_model versions"}
    limit = min(solve_limit, config.get("crosscheck_time_limit", 60))
    versions = []
    for index, path in enumerate(modules):
        entry, snapshot, destination = _independent_built(path, index, {"data": case["data"]}, run_dir)
        if snapshot is not None:
            solved = solvers.solve(solver_of(config), destination, limit, with_values=False)
            entry.update(status=solved["status"], feasible=bool(solved.get("has_solution")) or solved["status"] == "optimal")
        versions.append(entry)
    built = [entry for entry in versions if entry.get("status") != "failed"]
    feasible = sum(bool(entry.get("feasible")) for entry in built)
    infeasible = sum(entry.get("status") == "infeasible" for entry in built)
    fault = {"versions": versions, "seed": case["seed"]}
    if feasible:
        return {**fault, "side": "model", "message": (
            f"Diagnosis: {feasible} of {len(built)} build_model versions written independently from the specification "
            "find this instance feasible, while the candidate's build_model proves it infeasible. The candidate model "
            "is more restrictive than the specification: check the constraint families the witness violates against "
            "the specification before changing the data recipe.")}
    if built and infeasible == len(built):
        return {**fault, "side": "data", "message": (
            f"Diagnosis: all {len(built)} build_model versions written independently from the specification also prove "
            "this instance infeasible, so the data recipe generates infeasible instances: fix the planted construction "
            "and the witness built from it, not the model.")}
    return {**fault, "side": "unknown", "reason": "the independent versions did not decide feasibility"}


def run(run_dir: Path, generator_path: Path, config_path: Path, chunk_index: int | None = None) -> dict:
    job_id = compute_job_id()
    if not job_id:
        raise RuntimeError("Computation must run inside a compute job; refusing login-node execution")
    import pyscipopt

    run_dir, generator_path, config_path = Path(run_dir), Path(generator_path), Path(config_path)
    results_dir = run_dir if chunk_index is None else run_dir / "chunks" / f"chunk_{chunk_index}"
    results_dir.mkdir(parents=True, exist_ok=True)
    report = {"success": False, "status": "failed", "repairable": True,
              "started_at": _now(), "host": socket.gethostname(), "slurm_job_id": job_id, "chunk": chunk_index,
              "software": {"python": platform.python_version(), "pyscipopt": pyscipopt.__version__},
              "trusted_code_sha256": {name: _file_digest(Path(__file__).with_name(name))
                                      for name in ("generic_worker.py", "generic_validation.py", "features.py", "parameters.py", "families.py")},
              "domain_validation": "not_available", "source_alignment": "agent_reviewed",
              "instances": [], "generation_checks": []}
    try:
        version_probe = pyscipopt.Model()
        try:
            report["software"]["scip"] = ".".join(str(getattr(version_probe, name)()) for name in
                ("getMajorVersion", "getMinorVersion", "getTechVersion"))
        finally:
            version_probe.freeProb()
        config = json.loads(config_path.read_text())
        if config.get("instance") != "custom" or config.get("family") != "custom_milp":
            raise ValueError("Generic worker requires instance=custom and family=custom_milp")
        MODEL["collection"] = config.get("collection", "milp")
        if MODEL["collection"] not in COLLECTIONS:
            raise ValueError(f"collection must be one of {', '.join(COLLECTIONS)}")
        MODEL["form"] = form_of(MODEL["collection"])
        MODEL["file"] = MODEL_FILES[MODEL["form"]]
        report["collection"] = MODEL["collection"]
        problem = config.get("problem", {})
        if not isinstance(problem, dict) or type(problem.get("allow_synthetic_data", True)) is not bool:
            raise ValueError("Problem must be an object with a boolean allow_synthetic_data flag")
        report["synthetic_data_permitted"] = problem.get("allow_synthetic_data", True)
        profile = config.get("profile", {})
        validate_data(profile)
        seeds = _seeds(config, chunk_index)
        solve_limit = config.get("solve_time_limit", 30)
        if type(solve_limit) not in (int, float) or not 0 < solve_limit <= 600:
            raise ValueError("Solve time limit must be greater than zero and at most 600 seconds")
        LIMITS["code_seconds"] = float(config.get("code_time_limit", 120))
        solve_every = int((config.get("solve_policy") or {}).get("every", 1))
        if solve_every < 1:
            raise ValueError("solve_policy.every must be a positive integer")
        feasibility_policy = (config.get("feasibility") or {}).get("policy", "certified")
        if feasibility_policy not in FEASIBILITY_POLICIES:
            raise ValueError(f"feasibility.policy must be one of {', '.join(FEASIBILITY_POLICIES)}")
        witness_policy = (config.get("feasibility") or {}).get("witness", "prefer")
        if witness_policy not in WITNESS_POLICIES:
            raise ValueError(f"feasibility.witness must be one of {', '.join(WITNESS_POLICIES)}")
        witness_warning = unlinked = None
        solver_name = solver_of(config)
        generator = _load_generator(generator_path)
        report["generator_sha256"] = _file_digest(generator_path)
        report["config_sha256"] = _file_digest(config_path)
        seen_models = {}
        snapshots, audits, structures, tiers, numbers = [], [], [], [], []
        first_case = None
        prepared, failures = [], []
        for position, seed in enumerate(seeds):
            # Generated code runs here, in the main thread, under its alarm-based time limit.
            checks = {"seed": seed}
            try:
                report["generation_checks"].append(checks)
                data = _generate(generator, seed, profile)
                repeated = _generate(generator, seed, profile)
                checks["reproducible_data"] = digest(data) == digest(repeated)
                if not checks["reproducible_data"]:
                    raise ValueError(f"Generation is not reproducible for seed {seed}")
                instance_dir = run_dir / "instances" / f"seed_{seed}"
                instance_dir.mkdir(parents=True, exist_ok=True)
                data_path, model_path = instance_dir / "data.json", instance_dir / MODEL["file"]
                _write_json(data_path, data)
                if position == 0 and isinstance(data, dict):
                    report["data_fields"] = _data_fields(generator, data)
                snapshot = _build(generator, data, model_path)
                repeated_model = _build(generator, repeated)
                checks["reproducible_model"] = digest(snapshot) == digest(repeated_model)
                if not checks["reproducible_model"]:
                    raise ValueError(f"Model construction is not reproducible for seed {seed}")
                del repeated_model, repeated
                fingerprint = matrix_fingerprint(snapshot)
                checks["distinct_model"] = fingerprint not in seen_models
                if not checks["distinct_model"] and not config.get("deterministic"):
                    raise ValueError(
                        f"Distinct seeds produced an identical mathematical matrix: seeds {seen_models[fingerprint]} and {seed}. "
                        "generate_data must draw every random value from its seed argument (random.Random(seed)), never "
                        "from a profile value or a fixed seed, and build_model must use the sampled data")
                seen_models[fingerprint] = seed
                checks["structural_validation"] = "passed"
                _write_json(instance_dir / "model_structure.json", snapshot)
                prepared.append({"position": position, "seed": seed, "checks": checks, "data": data, "snapshot": snapshot,
                                 "fingerprint": fingerprint, "instance_dir": instance_dir, "data_path": data_path,
                                 "model_path": model_path, "structure": instance_features.structural_features(snapshot)})
            except Exception as exc:  # collect every construction failure; the report lists them together
                failures.append((f"default profile, seed {seed}", exc))
                if isinstance(exc, TimeoutError):
                    break
        cases = len(seeds)
        if chunk_index is None and not any(isinstance(exc, TimeoutError) for _, exc in failures):
            # A few more seeds and the reduced validation profiles, generated and built but not solved, so a
            # repair sees every construction failure at once instead of one seed per attempt.
            extra = [("default profile", max(seeds) + offset, profile) for offset in range(1, SMOKE_EXTRA_SEEDS + 1)]
            extra += [(f"{item['name']} profile", seed, item["profile"])
                      for item in config.get("validation_profiles") or [] for seed in seeds[:2]]
            cases += len(extra)
            for case, seed, case_profile in extra:
                try:
                    _build(generator, _generate(generator, seed, case_profile))
                except Exception as exc:
                    failures.append((f"{case}, seed {seed}", exc))
                    if isinstance(exc, TimeoutError):
                        break
        if (chunk_index is None and not any(isinstance(exc, TimeoutError) for _, exc in failures)
                and any(case.startswith("default profile") and SIZE_LIMIT_FAILURE.search(str(exc)) for case, exc in failures)):
            # The default sizes exceed a limit: measure the largest scale that fits, on the same default-profile
            # seeds, so the orchestrator can lower the defaults and validate again without a repair.
            report["size_fit"] = fit_sizes(generator, config, profile,
                                           [*seeds[:2], *(max(seeds) + offset for offset in range(1, SMOKE_EXTRA_SEEDS + 1))])
        try:
            _construction_failure(failures, cases)
        except Exception as exc:
            fit = report.get("size_fit") or {}
            if fit.get("status") == "no_fit" and fit.get("unchanged"):
                name = next(iter(fit["minimum_profile"]))
                exc.args = (f"{exc} The data and model have the same size at every scale of the size parameters tried, "
                            f"down to {json.dumps(fit['minimum_profile'])}: generate_data does not size them by these "
                            f"parameters. Read each one from the profile argument, a flat object (profile[{name!r}]), "
                            "and generate exactly as many items as it says.",)
            elif fit.get("status") == "no_fit" and fit.get("error"):
                tried = json.dumps(fit["minimum_profile"]) if fit["minimum_profile"] else "every size parameter at its minimum"
                exc.args = (f"{exc} At the smallest size profile tried ({tried}) the model "
                            f"still exceeds a size limit ({fit['error'][:300]}), so lower defaults cannot fix it: make "
                            "the formulation sparser or aggregated.",)
            raise
        if isinstance(config.get("families"), dict) and prepared:
            # The declared families and objective sense, before any solve: a model that misses one is rebuilt anyway.
            problems = declared_families.check([case["snapshot"] for case in prepared], config["families"])
            report["families"] = {"status": "failed" if problems else "passed", "problems": problems}
            if problems:
                report.update(status="family_mismatch", repairable=True, error={
                    "type": "FamilyMismatch", "message": declared_families.describe(problems, prepared[0]["snapshot"])})
                return report
        if chunk_index is None and prepared and config.get("reference_fit", "off") == "auto":
            # The default size against the original instance; the orchestrator moves defaults outside the band.
            fit = fit_reference(generator, config, profile, prepared[0]["seed"], prepared[0]["snapshot"]["dimensions"])
            if fit is not None:
                report["reference_fit"] = fit
            # The declared sizes must reach down to the original instance's size, so that instances of every size
            # from below the original's to well above it can be made.
            floor = size_floor(generator, config, profile, prepared[0]["seed"])
            if floor is not None:
                report["size_floor"] = floor
                if floor["status"] in ("above", "failed"):
                    report.update(status="size_floor_above_original", repairable=True, error={
                        "type": "SizeFloorAboveOriginal",
                        "message": (f"At the smallest sizes the declared ranges allow ({json.dumps(floor['profile'], sort_keys=True)}) "
                                    + (f"the instance has {floor['constraints']} constraints and {floor['variables']} variables"
                                       if floor["status"] == "above" else f"generate_data or build_model failed: {floor['error']}")
                                    + f", against the original instance's {floor['reference_constraints']} constraints and "
                                    f"{floor['reference_variables']} variables. Size parameters must scale the simulated "
                                    "scenario itself, the number of its entities and not only its horizon or repetitions, "
                                    "with minima that give instances well below the original's size; declare such parameters "
                                    "in parameter_schema and use them in generate_data.")})
                    return report
        if chunk_index is None and prepared and MODEL["collection"] in QP_COLLECTIONS:
            # A QP collection's default instance must be of the collection's kind: QUBO (binary, unconstrained), MIQP
            # (some integer variable), or a continuous QP of the collection's curvature, measured by the eigenvalues of
            # its objective's Hessian. A run made for a continuous collection whose model has integer variables is
            # classified when its entry is installed.
            snapshot = prepared[0]["snapshot"]
            convexity = report["convexity"] = quadratic_convexity(snapshot)
            found = report["qp_collection"] = qp_collection(snapshot, convexity)
            wanted = MODEL["collection"]
            continuous = not snapshot["dimensions"].get("integer_variables")
            if found is not None and found != wanted and (wanted in ("miqp", "qubo") or continuous):
                report.update(status="collection_mismatch", repairable=True, error={
                    "type": "CollectionMismatch", "message": QP_MISMATCH[wanted] + (
                        f" The default instance is a {found.replace('-', ' ')} instead"
                        + (f": the smallest eigenvalue of its objective's Hessian (negated for a maximization) is "
                           f"{convexity['smallest_eigenvalue']:.6g}." if continuous else ".")) })
                return report
        if chunk_index is None and prepared and isinstance(config.get("imitation_target"), dict):
            # A problem its original instance's structure defines: the default instance must have that structure.
            comparison = imitation.compare(config["imitation_target"], prepared[0]["snapshot"])
            report["imitation"] = comparison
            if comparison["status"] != "matched":
                report.update(status="imitation_mismatch", repairable=True, error={
                    "type": "ImitationMismatch", "message": imitation.describe(comparison)})
                return report

        def certify(case: dict) -> dict:
            """Witness check and solve for one seed; no generated code runs here, so seeds run concurrently."""
            snapshot, model_path, checks, data = case["snapshot"], case["model_path"], case["checks"], case["data"]
            witness_check, warning = None, None
            checks["feasibility_witness"] = "not_provided"
            completion_limit = min(solve_limit, config.get("witness_completion_time_limit", 30))
            if "feasibility_witness" in data and MODEL["form"] != "sdp":
                witness, flattened = flatten_witness(data["feasibility_witness"])
                witness_check = check_solution(snapshot, witness, allow_zero_extras=True, allow_missing=True)
                if flattened:
                    witness_check["nested_witness_flattened"] = True
                    if not witness_check["valid"]:
                        witness_check["errors"] = [
                            "nested witness values were read as flat names joined by underscores (x[i][j] -> x_i_j); "
                            "give a flat dict of exact model variable names instead", *witness_check["errors"][:29]]
                if not witness_check["valid"]:
                    witness_check = _integer_witness(snapshot, witness, witness_check, model_path, completion_limit)
                elif witness_check.get("omitted_variables"):
                    # Partial witnesses fix the given values; SCIP completes the omitted (auxiliary) variables.
                    completion = complete_witness(model_path, snapshot, witness, completion_limit)
                    witness_check["completion"] = completion
                    witness_check["valid"] = completion["valid"]
                    witness_check["errors"] = completion["errors"]
                    witness_check["objective"] = completion.get("objective")
                checks["feasibility_witness"] = "passed" if witness_check["valid"] else "failed"
                checks["witness_check"] = witness_check
            if witness_check is not None and not witness_check["valid"]:
                # Solve anyway: the verdict tells the repair whether the construction or the instance is wrong,
                # and under the "prefer" policy a checked incumbent still certifies the instance.
                audit = audit_mps(model_path, snapshot, time_limit=solve_limit, solve=True, solver=solver_name)
                witness_errors = ["Invalid feasibility_witness: " + error for error in witness_check["errors"]]
                if witness_check.get("violation_patterns"):
                    # First, so it survives every cut of the feedback: which families fail and in what form.
                    witness_errors.insert(0, "Invalid feasibility_witness, violations over the whole instance: "
                                          + " | ".join(witness_check["violation_patterns"]))
                evidence = solver_evidence(audit, witness_check["errors"], snapshot)
                if audit["valid"] and witness_policy == "prefer":
                    audit["warnings"] = [*witness_errors[:5], evidence]
                    warning = {"seed": case["seed"], "message": "; ".join([*witness_errors[:10], evidence])}
                elif audit["mps_roundtrip"].get("valid", True):
                    audit.update(valid=False, status="failed", repairable=True, errors=[*witness_errors, evidence])
            else:
                witnessed = witness_check is not None
                # Sampled solving may skip only instances a checked witness already certifies,
                # unless the operator explicitly allows unverified instances.
                solve = case["position"] % solve_every == 0 or (feasibility_policy == "certified" and not witnessed)
                audit = audit_mps(model_path, snapshot, time_limit=solve_limit, solve=solve, solver=solver_name)
                if witnessed:
                    _witness_outcome(audit)
            return {"witness_check": witness_check, "audit": audit, "warning": warning}

        # Each solve is single-threaded; with more CPUs the seeds of a batch are solved concurrently
        # (SCIP runs without the GIL), which shortens jobs whose instances use the full time limit.
        from .compute import resources
        workers = max(1, min(len(prepared), resources(config)["cpus"]))
        if workers > 1:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                certified = list(pool.map(certify, prepared))
        else:
            certified = [certify(case) for case in prepared]

        for case, outcome in zip(prepared, certified):
            seed, checks, snapshot, structure = case["seed"], case["checks"], case["snapshot"], case["structure"]
            instance_dir, data_path, model_path, fingerprint = (case["instance_dir"], case["data_path"],
                                                                case["model_path"], case["fingerprint"])
            witness_check, audit = outcome["witness_check"], outcome["audit"]
            if outcome["warning"] and witness_warning is None:
                witness_warning = outcome["warning"]
            checks["audit"] = {key: value for key, value in audit.items() if key != "values"}
            level = instance_features.difficulty(audit, solve_limit, config.get("difficulty"))
            feasibility = _feasibility(witness_check, audit, feasibility_policy)
            validation = {"scope": "structural_and_numerical", "structural_validation": "passed", "reproducible_data": True,
                          "reproducible_model": True, "distinct_model": checks["distinct_model"],
                          "feasibility_witness": checks["feasibility_witness"],
                          "mps_roundtrip": audit["mps_roundtrip"].get("status") or ("passed" if audit["mps_roundtrip"]["valid"] else "failed"),
                          "incumbent_validation": audit.get("incumbent_validation", "not_available"),
                          "domain_validation": "not_available", "source_alignment": "agent_reviewed",
                          "feasibility": "certified" if feasibility["certified"] else "unverified"}
            _write_json(instance_dir / "solution.json", {"values": audit.get("values"),
                "witness_objective": feasibility.get("witness_objective"),
                "objective": audit.get("objective"), "solver_status": audit.get("solver_status"),
                "validation_status": audit["status"], "incumbent_validation": validation["incumbent_validation"]})
            manifest = {"source_instance": "custom", "family": "custom_milp",
                        "problem_title": problem.get("title", "Custom MILP"),
                        "origin": "Problem-specific application data; see specification assumptions. The formulation is agent-reviewed and domain semantics are unverified",
                        "synthetic_data_permitted": report["synthetic_data_permitted"],
                        "exact_reproduction_of_miplib_instance": False,
                        "generator_sha256": report["generator_sha256"], "data_sha256": _file_digest(data_path),
                        "mathematical_data_sha256": fingerprint, "model_matrix_sha256": fingerprint,
                        "fingerprint_scope": "Exact numeric matrix in stable column order; not general mathematical equivalence",
                        "mps_sha256": _file_digest(model_path), "seed": seed, "profile": profile,
                        "dimensions": snapshot["dimensions"], "data_validation": validate_data(case["data"]),
                        "validation": validation, "reproducible_data": True, "reproducible_model": True,
                        "witness_check": witness_check, "feasibility": feasibility, "features": structure, "difficulty": level,
                        "domain_validation": "not_available", "source_alignment": "agent_reviewed",
                        "optimality_proven": bool(audit.get("optimality_proven")),
                        "audit": {key: value for key, value in audit.items() if key != "values"},
                        "software": report["software"], "trusted_code_sha256": report["trusted_code_sha256"],
                        "slurm_job_id": report["slurm_job_id"], "created_at": _now(),
                        "source_evidence": "../../../evidence/index.json", "agent_specification": "../../specification.json",
                        "source_registry": "../../source_registry.json"}
            _write_json(instance_dir / "manifest.json", manifest)
            if not audit["valid"]:
                message = "; ".join(audit.get("errors", []))
                if checks["feasibility_witness"] == "failed" and audit.get("solver_status") == "infeasible":
                    # The planted solution and the model disagree; the independent versions tell which is wrong.
                    report["fault"] = _fault(config, run_dir, case, solve_limit)
                    if report["fault"].get("message"):
                        message = report["fault"]["message"] + " " + message
                if (audit.get("solver_status") == "infeasible" and chunk_index is None
                        and config.get("feasibility_fit", "on") == "on" and (report.get("fault") or {}).get("side") != "model"):
                    # Infeasible data: measure whether one difficulty parameter at another value gives every seed a
                    # solution, so the orchestrator can change that default and validate again without a repair.
                    fit = report["feasibility_fit"] = fit_feasibility(
                        generator, config, profile, [seed, *(other for other in seeds if other != seed)][:3],
                        run_dir / "feasibility_fit")
                    if fit["status"] == "no_fit" and fit["probes"]:
                        message += (" Every declared difficulty parameter (" + ", ".join(fit["parameters"]) + ") was "
                                    "also tried at both ends of its range without giving every seed a solution, so the "
                                    "construction has to change, not a parameter value.")
                report.update({"status": audit["status"], "repairable": audit.get("repairable", True),
                               "error": {"type": "InvalidFeasibilityWitness" if checks["feasibility_witness"] == "failed"
                                         else "InfeasibleInstance" if audit["status"] == "infeasible" else "ModelAuditFailure",
                                         "message": message},
                               "validation": validation})
                return report
            report["instances"].append({"seed": seed, "directory": str(instance_dir), "manifest": manifest})
            if unlinked is None and (found := unlinked_variables(snapshot)):
                unlinked = {**found, "seed": seed}
            snapshots.append(snapshot)
            numbers.append(instance_features.coefficient_statistics(snapshot))
            audits.append(audit)
            structures.append(structure)
            tiers.append(level["tier"])
            if first_case is None and audit.get("solver_status") not in (None, "not_run"):
                first_case = {"data": case["data"], "snapshot": snapshot, "audit": audit, "profile_name": "default"}
        report["feasibility"] = feasibility_summary([item["manifest"]["feasibility"] for item in report["instances"]],
                                                    feasibility_policy)
        report["feasibility"]["witness_policy"] = witness_policy
        if witness_warning:
            report["witness_warning"] = {**witness_warning, "instances": report["feasibility"]["witness_invalid"]}
        if unlinked:
            report["unlinked_variables"] = unlinked
        report["usefulness"] = instance_features.usefulness(tiers, config.get("usefulness"))
        report["diversity"] = instance_features.diversity(snapshots, audits)
        del snapshots
        if chunk_index in (None, 0):
            reference = _reference_features(config, results_dir)
            if reference is not None:
                report["fidelity"] = (instance_features.fidelity(reference, structures) if "error" not in reference
                                      else {"status": "not_available", "reason": reference["error"]})
                if "error" not in reference and reference.get("numbers"):
                    # How far the generated numbers lie from the original's (data distributions fitted to it).
                    report["fidelity"]["numbers"] = instance_features.coefficient_distance(reference["numbers"], numbers)
            report["profile_checks"], small, failure = _profile_checks(generator, config, seeds[0], solve_limit, run_dir)
            if failure:
                report.update(status=failure["status"], repairable=failure["repairable"],
                              error={"type": "ValidationProfileFailure", "message": failure["message"]})
                return report
            # Every declared parameter must shape the data; probed from the small profile, which is cheap to generate.
            probe = next((item["profile"] for item in config.get("validation_profiles") or []
                          if item.get("name") == "small"), config.get("profile"))
            if config.get("parameter_schema") and isinstance(probe, dict) and probe:
                report["parameter_effects"] = _parameter_effects(generator, config, seeds[0], probe)
                idle = report["parameter_effects"]["idle"]
                if idle:
                    report.update(status="parameters_without_effect", repairable=True, error={
                        "type": "ParametersWithoutEffect",
                        "message": "These declared parameters change nothing in the generated data: " + "; ".join(
                            f"{item['name']} (at {item['value']}; the data stay the same at "
                            + " and ".join(map(str, item["tried"])) + ")" for item in idle)
                        + ". generate_data must use every declared parameter as parameter_schema describes it."})
                    return report
            if small is not None:
                small["profile_name"] = "small"
            case = small or first_case
            settings = config.get("crosscheck")
            # The objective check solves LP relaxations of the model's file with SCIP: a MILP's alone.
            policy = config.get("objective_check", "off") if MODEL["form"] == "milp" else "off"
            if case and (isinstance(settings, dict) or settings in ("report", "gate") or policy in ("gate", "report")):
                case = _crosscheck_case(generator, config, seeds[0], solve_limit, run_dir, case)
            if case and policy in ("gate", "report"):
                # Recorded only: under "gate" the orchestrator asks whether the task's problem itself makes the
                # objective constant or the zero point optimal (a puzzle, a feasibility problem) before it fails one.
                report["objective_check"] = _objective_check(generator, case, run_dir, config)
            report["crosscheck"] = _crosscheck(config, run_dir, case, solve_limit) if case else {"status": "not_available"}
            _write_json(run_dir / "crosscheck.json", report["crosscheck"])
            if report["crosscheck"].get("mode") == "gate" and report["crosscheck"]["status"] == "disagree":
                report.update(status="crosscheck_failed", repairable=True, error={"type": "CrosscheckDisagreement",
                    "message": (("The candidate has no objective, and every independently written build_model version that "
                                 "decided proved the same data infeasible" if report["crosscheck"].get("comparison") == "feasibility"
                                 else "Independently written build_model versions all gave a different optimum on the same data")
                                + (", and they agree with each other" if report["crosscheck"].get("independents_agree") else "")
                                + ": " + json.dumps({k: report["crosscheck"].get(k) for k in ("data_profile", "candidate", "independents")}))})
                return report
            if case and config.get("problem_check") and MODEL["form"] != "sdp":
                report["problem_check"] = _problem_check(generator, config, run_dir, case, solve_limit)
                _write_json(run_dir / "problem_check.json", report["problem_check"])
                found = report["problem_check"]
                if found.get("mode") == "gate" and found["status"] in ("disagree", "candidate_error"):
                    report.update(status="problem_check_failed", repairable=True, error={"type": "ProblemCheckFailure",
                        "message": (("An independent checker of the task's problem found objects in the data that break "
                                     "the conditions the problem definition states for them: "
                                     if (found.get("finding") or {}).get("kind") == "objects_violate_definition" else
                                     "An independent checker of the task's problem found a solution on which the model and "
                                     "the problem disagree: ") + json.dumps(found.get("finding"), default=str)[:8000]
                                    if found["status"] == "disagree" else
                                    "The generator's solution functions failed on the shared data: " + str(found.get("error")))})
                    return report
        # Usefulness is a batch property: array chunks only report it, and the merge applies the gate. Easy data are
        # the data recipe's to change, from what the solver measured.
        if report["usefulness"]["status"] == "failed" and chunk_index is None:
            report.update(status="not_useful", repairable="data_only",
                          error={"type": "TrivialInstances", "message": instance_features.trivial_feedback(
                              report["instances"], report["usefulness"])})
            return report
        report.update({"success": True, "status": "passed", "repairable": False,
                       "validation": {"scope": "structural_and_numerical", "structural_validation": "passed", "reproducible_data": True,
                                      "reproducible_model": True,
                                      "distinct_models": "same by definition" if config.get("deterministic") else True,
                                      "mps_roundtrip": "passed",
                                      "incumbent_validation": ("passed" if report["feasibility"]["by_incumbent"] == len(report["instances"])
                                                               else "sampled" if solve_every > 1 else "witness_only_for_some"),
                                      "feasibility": ("all_certified" if report["feasibility"]["unverified"] == 0
                                                      else "partially_unverified"),
                                      "solved_instances": sum(audit.get("solver_status") not in (None, "not_run") for audit in audits),
                                      "domain_validation": "not_available",
                                      "feasibility_witness": witness_summary(report["generation_checks"]),
                                      "feasibility_witnesses_checked": sum(check["feasibility_witness"] == "passed" for check in report["generation_checks"]),
                                      "feasibility_witnesses_not_provided": sum(check["feasibility_witness"] == "not_provided" for check in report["generation_checks"]),
                                      "usefulness": report["usefulness"]["status"],
                                      "crosscheck": (report.get("crosscheck") or {}).get("status", "not_requested"),
                                      "source_alignment": "agent_reviewed"}})
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()}
    finally:
        report["finished_at"] = _now()
        _write_json(results_dir / "results.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--generator", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--chunk-index", type=int, help="Seed chunk for array jobs; see config chunks")
    args = parser.parse_args()
    try:
        result = run(args.run_dir.resolve(), args.generator.resolve(), args.config.resolve(), chunk_index=args.chunk_index)
    except Exception as exc:
        print(f"Worker refused execution: {exc}", file=sys.stderr)
        raise SystemExit(2)
    print(json.dumps({"success": result["success"], "status": result["status"],
                      "instances": len(result["instances"]), "job_id": result["slurm_job_id"]}))
    raise SystemExit(0 if result["success"] else 1)


if __name__ == "__main__":
    main()
