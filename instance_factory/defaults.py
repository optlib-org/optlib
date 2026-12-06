"""Default parameters of library entries: small instances that a solver does not solve quickly.

``python -m instance_factory library defaults ENTRY|--all --run-dir DIR`` measures an entry's current defaults, then
asks the agent for CANDIDATES settings of its adjustable parameters, the sizes small and the other parameters where the
problem's structure makes the instances hard, so that the difficulty of the defaults comes from the structure and not
from the size. Each setting is generated and built for SEEDS in the sandbox, with ``generate.py``'s profile (the
defaults, then the setting), and each model is solved by the solver on one thread within the time limit. A setting is
slow when its median solve takes at least QUICK_SECONDS, a solve that ends at the limit counting at the limit.

The defaults become the slow setting with the fewest variables among those of at most SMALL_VARIABLES variables (or as
many as the current defaults have), preferring settings whose median solve ends within the limit. While no slow
setting is solved within the limit, the agent sees every measurement and proposes again, up to ROUNDS rounds. Failing
a slow setting, the slowest one replaces the current defaults if it takes at least twice as long. The chosen values
are written into ``parameter_schema.json`` (and the metadata's copy), the sentences of the parameters' descriptions
that name a default are dropped, and the record of every measurement is ``defaults.json``. ``library scale`` measures
the scale ladder again from the new defaults.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import copy
import datetime as dt
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

from . import compute, generic_prompts
from .scale import BUILD_SECONDS, make_module

ROOT = Path(__file__).resolve().parents[1]
FILE = "defaults.json"
SEEDS = (1, 2, 3)
SOLVER = "gurobi"
TIME_LIMIT = 120.0
QUICK_SECONDS = 10.0
SMALL_VARIABLES = 10_000  # a default has at most this many variables, or as many as the current defaults have
CANDIDATES = 4
ROUNDS = 2
ATTEMPTS = 3
UNSOLVABLE = ("infeasible", "infeasible_or_unbounded", "unbounded")
# A solve that ended with its solution: proven optimal, or (an SDP) imprecise, a solution short of the solver's
# tolerances that the SDP check accepts elsewhere; it took its own time, not the limit.
FINISHED = ("optimal", "imprecise")


def current(entry: Path) -> dict | None:
    """The entry's default search, when it was made with the entry's generator."""
    path = entry / FILE
    if not path.is_file():
        return None
    record = json.loads(path.read_text())
    meta = json.loads((entry / "metadata.json").read_text())
    return record if record.get("generator_sha256") == meta["generator_sha256"] else None


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _key(values: dict) -> str:
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()[:10]


def profile(schema: list[dict], values: dict) -> dict:
    """The declared defaults with the setting's values."""
    return {item["name"]: item.get("default") for item in schema} | values


def candidate_problems(values, schema: list[dict], code: str) -> list[str]:
    """What keeps a setting from being measured: unknown or fixed parameters, wrong types, values outside the declared
    ranges (a bound may name another parameter), strings the generator never mentions."""
    if not isinstance(values, dict) or not values:
        return ["set must be a nonempty object of parameter values"]
    entries = {item["name"]: item for item in schema}
    full = profile(schema, values)
    found = []
    for name, value in values.items():
        item = entries.get(name)
        if item is None:
            found.append(f"{name} is not a parameter")
            continue
        if item.get("adjustable") is False and value != item.get("default"):
            found.append(f"{name} is fixed at {item.get('default')!r}")
            continue
        kind = item.get("type")
        if kind == "integer" and not (isinstance(value, int) and not isinstance(value, bool)):
            found.append(f"{name} must be an integer")
        elif kind == "number" and not _number(value):
            found.append(f"{name} must be a number")
        elif kind == "boolean" and not isinstance(value, bool):
            found.append(f"{name} must be true or false")
        elif kind == "string" and (not isinstance(value, str) or f"'{value}'" not in code and f'"{value}"' not in code):
            found.append(f"{name} must be one of the strings generate_data handles")
        elif _number(value):
            low, high = (full.get(bound) if isinstance(bound, str) else bound
                         for bound in (item.get("minimum"), item.get("maximum")))
            if _number(low) and value < low or _number(high) and value > high:
                found.append(f"{name}={value} leaves its declared range {item.get('minimum')}–{item.get('maximum')}")
    return found


def _build(entry: Path, values: dict, seed: int, out: Path) -> dict:
    """Inside the sandbox: generate and build one model at the setting, write it in its collection's format (a QP's
    QPS text under the name ``out``, which SCIP reads as MPS); its size."""
    make = make_module()
    chosen = make.profile_of(entry, [f"{name}={json.dumps(value)}" for name, value in values.items()])
    module = make.load(entry)
    started = time.perf_counter()
    model = module.build_model(module.generate_data(seed, copy.deepcopy(chosen)))
    seconds = time.perf_counter() - started
    return {**make.write_model(model, make.collection_of(entry), out), "build_seconds": round(seconds, 2)}


def _solve(path: Path, solver: str, limit: float) -> dict:
    from . import solvers

    result = solvers.solve(solver, path, limit, threads=1, with_values=False)
    return {key: result.get(key) for key in ("status", "seconds", "objective", "dual_bound", "gap", "nodes")}


def _last_json(command: list[str], timeout: float) -> dict:
    try:
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"error": f"took longer than {timeout:g} s"}
    if done.returncode != 0:
        return {"error": (done.stderr.strip().splitlines() or ["no output"])[-1][:300]}
    return json.loads(done.stdout.strip().splitlines()[-1])


def _probe(entry: Path, values: dict, seed: int, work: Path, sandbox: list[str], solver: str, limit: float) -> dict:
    """One seed of one setting: built in the sandbox, then solved."""
    # The SDPA file of an SDP keeps its suffix, by which the solvers module solves it.
    out = work / f"{_key(values)}-{seed}{'.dat-s' if make_module().collection_of(entry) == 'sdp' else '.mps'}"
    built = _last_json([*sandbox, sys.executable, "-m", "instance_factory.defaults", "--build", str(entry),
                        json.dumps(values), str(seed), str(out)], BUILD_SECONDS)
    if "error" in built:
        return {"seed": seed, **built}
    solved = _last_json([sys.executable, "-m", "instance_factory.defaults", "--solve", str(out), solver, str(limit)],
                        limit + 300)
    out.unlink(missing_ok=True)
    return {"seed": seed, **built, **solved}


def summarize(candidate: dict, runs: list[dict], limit: float) -> dict:
    """A measured setting: its median size and solve time over the seeds (an unfinished solve counts at the limit), or
    why it cannot be a default."""
    record = {**candidate, "runs": runs}
    errors = [run["error"] for run in runs if "error" in run]
    if errors:
        return {**record, "error": errors[0]}
    if any(run.get("status") in UNSOLVABLE for run in runs):
        return {**record, "error": "a seed gives an infeasible or unbounded model"}
    seconds = [round(float(run["seconds"]), 2) if run.get("status") in FINISHED else limit for run in runs]
    return {**record, "variables": int(statistics.median(run["variables"] for run in runs)),
            "constraints": int(statistics.median(run["constraints"] for run in runs)),
            "seconds": seconds, "median_seconds": round(statistics.median(seconds), 2),
            "solved": sum(run.get("status") in FINISHED for run in runs)}


def measure(entry: Path, candidates: list[dict], work: Path, *, solver: str, limit: float, workers: int) -> list[dict]:
    """Every seed of every setting, the solves side by side on one thread each."""
    wrapper = compute.sandbox_script(work, {})
    sandbox = ["unshare", "--user", "--map-root-user", "--net", "--mount", "--fork", "bash", str(wrapper)] if wrapper else []
    tasks = [(index, seed) for index in range(len(candidates)) for seed in SEEDS]
    with concurrent.futures.ThreadPoolExecutor(max(1, workers)) as pool:
        runs = list(pool.map(lambda task: _probe(entry, candidates[task[0]]["set"], task[1], work, sandbox, solver, limit),
                             tasks))
    return [summarize(candidate, [run for (index, _), run in zip(tasks, runs) if index == position], limit)
            for position, candidate in enumerate(candidates)]


def choose(measured: list[dict], limit: float, quick: float = QUICK_SECONDS, cap: int | None = None) -> dict | None:
    """Among the settings of at most ``cap`` variables, the slow one with the fewest variables solved within the limit;
    when no slow setting is solved, the current defaults (round 0) if they are unsolved too, since a smaller unsolved
    setting is no harder, else the smallest unsolved one; when none is slow, the slowest, when it takes at least twice
    as long as the current defaults."""
    usable = [item for item in measured if "error" not in item and (cap is None or item["variables"] <= cap)]
    slow = [item for item in usable if item["median_seconds"] >= quick]
    current = next((item for item in usable if item.get("round") == 0), None)
    if slow:
        solved = [item for item in slow if item["median_seconds"] < limit]
        if solved:
            return min(solved, key=lambda item: (item["variables"], -item["median_seconds"]))
        if current is not None and current["median_seconds"] >= limit:
            return current
        return min(slow, key=lambda item: (item["variables"], -item["median_seconds"]))
    slowest = max(usable, key=lambda item: (item["median_seconds"], -item["variables"]), default=None)
    return current if current and slowest and slowest["median_seconds"] < 2 * current["median_seconds"] else slowest


def propose(entry: Path, client, measured: list[dict], round_: int, *, solver: str, limit: float, quick: float,
            cap: int, count: int = CANDIDATES, attempts: int = ATTEMPTS) -> list[dict]:
    """The agent's next settings, checked; none repeats a measured one."""
    from .llm import TruncatedOutput

    meta = json.loads((entry / "metadata.json").read_text())
    schema = json.loads((entry / "parameter_schema.json").read_text())
    code = (entry / "generator.py").read_text()
    described = json.loads((entry / "formulation.json").read_text()) if (entry / "formulation.json").is_file() else {}
    problem = {"title": described.get("title") or meta.get("title"),
               "summary": described.get("summary") or meta.get("formulation_summary") or meta.get("description"),
               "problem_class": meta.get("problem_class"), "data_rules": meta.get("data_rules")}
    ladder = json.loads((entry / "scale.json").read_text()) if (entry / "scale.json").is_file() else {}
    steps = [{key: step.get(key) for key in ("factor", "set", "variables", "constraints")}
             for step in ladder.get("steps") or []] if ladder.get("generator_sha256") == meta["generator_sha256"] else []
    shown = [{key: item.get(key) for key in ("set", "rationale", "variables", "constraints", "seconds", "median_seconds",
                                             "error") if item.get(key) is not None} for item in measured]
    prompt = generic_prompts.defaults_prompt(problem, schema, code, shown, steps, solver=solver, limit=limit,
                                             quick=quick, seeds=len(SEEDS), count=count, cap=cap)
    seen = {_key(profile(schema, item["set"])) for item in measured}
    thinking = getattr(client, "supports_thinking", False)
    feedback, found, repeated = "", [], False
    for attempt in range(attempts):
        try:
            answer = client.call(f"defaults_{meta['family_id'][:80]}_{round_}_{attempt}", generic_prompts.SYSTEM,
                                 prompt + feedback, thinking=thinking)
        except TruncatedOutput:
            feedback = generic_prompts.COMPACT_RETRY
            continue
        candidates = answer.get("candidates")
        found = []
        if candidates == []:
            # No setting besides those measured (every parameter fixed, say): the search chooses among them.
            return []
        if not isinstance(candidates, list):
            found.append("candidates must be a nonempty list of {set, rationale}")
            candidates = []
        fresh, taken = [], set(seen)
        for position, item in enumerate(candidates[:count]):
            values = item.get("set") if isinstance(item, dict) else None
            problems = candidate_problems(values, schema, code)
            if problems:
                found.append(f"candidate {position + 1}: " + "; ".join(problems))
            elif _key(profile(schema, values)) not in taken:  # a setting measured already is not measured again
                taken.add(_key(profile(schema, values)))
                fresh.append(item)
        if not found and fresh:
            return [{"set": item["set"], "rationale": str(item.get("rationale") or "")[:600], "round": round_}
                    for item in fresh]
        repeated = not found
        if repeated:
            found = ["every candidate repeats a measured setting: propose settings not measured yet"]
        feedback = generic_prompts.MISMATCH.format(problems="; ".join(found)[:3000])
    if repeated:
        return []  # nothing new to measure: the search chooses among the settings it measured
    raise ValueError(f"{meta['id']}: no settings passed the checks after {attempts} answers"
                     + (": " + "; ".join(found)[:600] if found else " (output cut off)"))


def _without_default_notes(text: str | None) -> str | None:
    """A description without its sentences or clauses that name a default value."""
    if not text:
        return text
    parts = re.split(r"(?<=[.;])\s+", text.strip())
    kept = [part for part in parts if not re.search(r"\bdefaults?\b", part, re.IGNORECASE)]
    kept = [part[:-1] + "." if part.endswith(";") and (at == len(kept) - 1 or kept[at + 1][:1].isupper()) else part
            for at, part in enumerate(kept)]
    return " ".join(kept).strip() or None


def write(entry: Path, chosen: dict, measured: list[dict], *, solver: str, limit: float, quick: float, cap: int,
          model: str | None) -> dict:
    """The chosen setting as the entry's defaults, and ``defaults.json``."""
    meta = json.loads((entry / "metadata.json").read_text())
    schema = json.loads((entry / "parameter_schema.json").read_text())
    previous = {item["name"]: item.get("default") for item in schema}
    changed = {name: value for name, value in chosen["set"].items() if previous.get(name) != value}

    def updated(items: list[dict]) -> list[dict]:
        return [{**item, "default": changed.get(item["name"], item.get("default")),
                 "description": _without_default_notes(item.get("description"))} for item in items]

    (entry / "parameter_schema.json").write_text(json.dumps(updated(schema), indent=2) + "\n")
    if isinstance(meta.get("parameter_schema"), list):
        meta["parameter_schema"] = updated(meta["parameter_schema"])
        (entry / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    record = {"generator_sha256": meta["generator_sha256"], "model": model,
              "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              "solver_name": solver, "threads": 1, "time_limit": limit, "quick_seconds": quick, "max_variables": cap,
              "seeds": list(SEEDS),
              "previous": {name: previous.get(name) for name in changed},
              "chosen": {"set": changed, "variables": chosen["variables"], "constraints": chosen["constraints"],
                         "median_seconds": chosen["median_seconds"], "seconds": chosen["seconds"],
                         "slow": chosen["median_seconds"] >= quick},
              "candidates": measured}
    (entry / FILE).write_text(json.dumps(record, indent=2) + "\n")
    return record


def search_entry(entry: Path, client, run_dir: Path, *, solver: str = SOLVER, limit: float = TIME_LIMIT,
                 quick: float = QUICK_SECONDS, workers: int = 8, measurer: Callable[..., list[dict]] | None = None) -> dict:
    """Measure the defaults, ask for settings until one is slow (at most ROUNDS rounds), write the chosen one.
    ``measurer`` builds and solves the settings in place of ``measure`` (the workflow's publish stage runs it in a
    compute job)."""
    measure_with = measurer or measure
    meta = json.loads((entry / "metadata.json").read_text())
    work = run_dir / meta["family_id"]
    work.mkdir(parents=True, exist_ok=True)
    options = {"solver": solver, "limit": limit, "workers": workers}
    measured = measure_with(entry, [{"set": {}, "rationale": "the current defaults", "round": 0}], work, **options)
    cap = max(SMALL_VARIABLES, measured[0].get("variables") or 0)
    for round_ in range(1, ROUNDS + 1):
        proposed = propose(entry, client, measured, round_, solver=solver, limit=limit, quick=quick, cap=cap)
        if not proposed:  # every setting it proposes was measured: choose among those
            break
        measured += measure_with(entry, proposed, work, **options)
        (work / "measured.json").write_text(json.dumps(measured, indent=2))
        best = choose(measured, limit, quick, cap)
        if best and quick <= best["median_seconds"] < limit:  # slow, and solved within the limit
            break
    best = choose(measured, limit, quick, cap)
    if best is None:
        raise ValueError(f"{meta['id']}: no setting built and solved: " + "; ".join(
            str(item.get("error")) for item in measured)[:400])
    return write(entry, best, measured, solver=solver, limit=limit, quick=quick, cap=cap,
                 model=getattr(client, "model", None))


def search_entries(chosen: list[Path], credentials: Path | None, run_dir: Path, *, concurrency: int = 2, solver: str = SOLVER,
                   limit: float = TIME_LIMIT) -> list[str]:
    """Search each entry's defaults; the ids of the entries without a result. The solves share the CPUs."""
    from . import solvers
    from .llm import Client

    if solver not in solvers.usable():
        reason = "its license is not reachable" if solver in solvers.available() else "it is not installed"
        raise SystemExit(f"{solver} cannot solve here: {reason}")
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    workers = max(1, cpus // max(1, concurrency))
    failed = []

    def one(entry: Path) -> None:
        meta = json.loads((entry / "metadata.json").read_text())
        try:
            client = Client(credentials, meta.get("model") or "", run_dir.resolve() / meta["family_id"] / "agent_trace")
            record = search_entry(entry, client, run_dir.resolve(), solver=solver, limit=limit, workers=workers)
            chosen = record["chosen"]
            print(f"{meta['id']}: {chosen['variables']:,} variables, median {chosen['median_seconds']:g} s"
                  + (f"; set {json.dumps(chosen['set'])}" if chosen["set"] else "; defaults kept")
                  + ("" if chosen["slow"] else f"; no setting took {QUICK_SECONDS:g} s"), flush=True)
        except (ValueError, RuntimeError, OSError, KeyError) as exc:
            failed.append(meta["id"])
            print(f"{meta['id']}: no defaults: {exc}", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max(1, concurrency)) as pool:
        list(pool.map(one, chosen))
    return sorted(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--build", nargs=4, metavar=("ENTRY", "SET", "SEED", "OUT"))
    group.add_argument("--solve", nargs=3, metavar=("MPS", "SOLVER", "LIMIT"))
    args = parser.parse_args()
    if args.build:
        entry, values, seed, out = args.build
        print(json.dumps(_build(Path(entry), json.loads(values), int(seed), Path(out))))
    else:
        path, solver, limit = args.solve
        print(json.dumps(_solve(Path(path), solver, float(limit))))
