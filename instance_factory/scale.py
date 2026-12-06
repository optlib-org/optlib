"""Scale ladders of library entries: the instance size along one knob that grows every size parameter together.

``python -m instance_factory library scale ENTRY|--all --run-dir DIR`` builds models without solving them and
without any model call. Its steps are the factors of ``generate.py --scale`` (1/8 upward; 1 is the defaults): at
factor k every adjustable size parameter is its default times k, rounded for integers and at least its declared
minimum, and the other parameters keep their defaults. Factors whose profiles coincide are one step, under the
smallest factor. Within the declared ranges each step is generated and built for SEEDS; past a declared maximum
(``past_maxima``) for the first seed only, so that the website's figures follow the slider further, while the models
stay within PAST_MAXIMA_VARIABLES. Each build runs with ``generate.py``'s profile and generator in the sandbox that
hides credentials and cuts network access, and records the variables and constraints (median over the seeds), the
build seconds, and from the first seed the nonzero count and the binned nonzero pattern (``model_pattern``). The
ladder ends at the first step that fails to build or takes longer than BUILD_SECONDS, and after the first step past
MAX_VARIABLES (PAST_MAXIMA_VARIABLES past the maxima). The result is ``scale.json`` in the entry.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import importlib.util
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

from . import compute, features

ROOT = Path(__file__).resolve().parents[1]
SEEDS = (1, 2)
BUILD_SECONDS = 300
MAX_VARIABLES = 2_000_000
PAST_MAXIMA_VARIABLES = 300_000  # past the declared maxima the ladder goes on, one seed a step, while models stay this small
SAMPLED_ROWS = 200_000  # rows read for the nonzero pattern of a larger model
FILE = "scale.json"
PATTERN_ORDER = "grouped"  # rows and columns of a pattern grouped by kind (features.grouped_pattern)


def make_module():
    """``library/generate.py``: the profile and generator a visitor's ``--scale`` uses."""
    spec = importlib.util.spec_from_file_location("library_make", ROOT / "library" / "generate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ladder(schema: list[dict]) -> list[dict]:
    """The distinct size settings along the scale factors; a step that takes a size parameter past its declared
    maximum is marked ``past_maxima``."""
    make = make_module()
    sizes = make.size_parameters(schema)
    steps = []
    for factor in make.SCALES:
        values = {item["name"]: make.scaled(item, factor) for item in sizes}
        past = any(item.get("maximum") is not None and values[item["name"]] > item["maximum"] for item in sizes)
        if not steps or values != steps[-1]["set"]:
            steps.append({"factor": factor, "set": values, **({"past_maxima": True} if past else {})})
    return steps


def current(entry: Path, *, defaults: bool = True) -> dict | None:
    """The entry's ladder, when it was measured with the entry's generator and, with ``defaults``, from its current
    defaults (``library defaults`` changes them)."""
    path = entry / FILE
    if not path.is_file():
        return None
    ladder_ = json.loads(path.read_text())
    meta = json.loads((entry / "metadata.json").read_text())
    if ladder_.get("generator_sha256") != meta["generator_sha256"]:
        return None
    if defaults:
        expected = {step["factor"]: step["set"] for step in ladder(json.loads((entry / "parameter_schema.json").read_text()))}
        if any(expected.get(step["factor"]) != step["set"] for step in ladder_.get("steps") or []):
            return None
    return ladder_


def model_pattern(model) -> dict:
    """The binned nonzero pattern of a built model's linear rows, rows and columns grouped by kind
    (``features.grouped_pattern``); a model of more than SAMPLED_ROWS rows is read every k-th row, its nonzero count
    scaled up accordingly. A QP's pattern also holds its objective matrix Q's (``quadratic``)."""
    from .generic_validation import formats

    rows = model.getConss(transformed=False)
    # A QP's objective epigraph (its only nonlinear row) is the objective, not part of the constraint matrix.
    folded = formats().quadratic_objective(model) if any(not row.isLinear() for row in rows) else None
    variables = [{"name": variable.name, "type": variable.vtype(), "objective": variable.getObj()}
                 for variable in model.getVars(transformed=False) if not folded or variable.name != folded["variable"]]
    rows = [row for row in rows if row.isLinear()]
    stride = max(1, -(-len(rows) // SAMPLED_ROWS))
    sampled = []
    for position in range(0, len(rows), stride):
        if rows[position].isLinear():
            lower, upper = model.getLhs(rows[position]), model.getRhs(rows[position])
            sampled.append({"lower": None if model.isInfinity(-lower) else lower,
                            "upper": None if model.isInfinity(upper) else upper,
                            "coefficients": {name: value for name, value in model.getValsLinear(rows[position]).items()
                                             if value}})
    found = features.grouped_pattern(variables, sampled, max(1, len(rows)),
                                     list(folded["quadratic"]) if folded else None)
    return {**found, "nonzeros": found["nonzeros"] * stride, "sampled_every": stride, "order": PATTERN_ORDER}


def _measure(entry: Path, factor: float, seed: int, pattern: bool = False) -> dict:
    """Inside the sandbox: generate and build one model at a scale factor; its size, build seconds and, with
    ``pattern``, its nonzero pattern."""
    import copy

    make = make_module()
    profile = make.profile_of(entry, [], factor)
    module = make.load(entry)
    started = time.perf_counter()
    model = module.build_model(module.generate_data(seed, copy.deepcopy(profile)))
    result = {**make.model_sizes(model, make.collection_of(entry)), "seconds": round(time.perf_counter() - started, 2)}
    if not pattern:
        return result
    # An SDP's model is plain data: its patterns are those of its SDPA data over the matrix variable's entries.
    return {**result, "pattern": features.sdp_pattern(make.formats().sdp_standard(model)) if isinstance(model, dict)
            else model_pattern(model)}


def measure_entry(entry: Path, run_dir: Path) -> dict:
    """Build every step of the entry's ladder and write ``scale.json``."""
    meta = json.loads((entry / "metadata.json").read_text())
    schema = json.loads((entry / "parameter_schema.json").read_text())
    work = run_dir / meta["family_id"]
    work.mkdir(parents=True, exist_ok=True)
    wrapper = compute.sandbox_script(work, {})
    sandbox = ["unshare", "--user", "--map-root-user", "--net", "--mount", "--fork", "bash", str(wrapper)] if wrapper else []
    steps, stopped = [], None
    for step in ladder(schema):
        runs = []
        for seed in SEEDS[:1] if step.get("past_maxima") else SEEDS:
            command = [*sandbox, sys.executable, "-m", "instance_factory.scale", "--measure", str(entry),
                       str(step["factor"]), str(seed), *(["--pattern"] if seed == SEEDS[0] else [])]
            try:
                done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=BUILD_SECONDS)
            except subprocess.TimeoutExpired:
                stopped = f"factor {step['factor']:g} took longer than {BUILD_SECONDS} s to build"
                break
            if done.returncode != 0:
                stopped = f"factor {step['factor']:g} did not build: " + (done.stderr.strip().splitlines() or ["no output"])[-1][:300]
                break
            runs.append(json.loads(done.stdout.strip().splitlines()[-1]))
        if stopped:
            break
        pattern = runs[0].get("pattern")
        steps.append({**step, "variables": int(statistics.median(run["variables"] for run in runs)),
                      "constraints": int(statistics.median(run["constraints"] for run in runs)),
                      "seconds": max(run["seconds"] for run in runs),
                      **({"nonzeros": pattern["nonzeros"], "pattern": pattern} if pattern else {}),
                      **({"quadratic_nonzeros": pattern["quadratic"]["nonzeros"]} if pattern and "quadratic" in pattern
                         else {}),
                      **({"objective_nonzeros": pattern["objective"]["nonzeros"]} if pattern and "objective" in pattern
                         else {})})
        limit = PAST_MAXIMA_VARIABLES if step.get("past_maxima") else MAX_VARIABLES
        if steps[-1]["variables"] > limit:
            stopped = f"factor {step['factor']:g} passed {limit:,} variables"
            break
    formula = carried_formula(entry, schema, steps)
    result = {"generator_sha256": meta["generator_sha256"], "parameters": [item["name"] for item in
                                                                         make_module().size_parameters(schema)],
              "seeds": list(SEEDS), "build_seconds": BUILD_SECONDS, "past_maxima_variables": PAST_MAXIMA_VARIABLES,
              "steps": steps, "stopped": stopped,
              "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              **({"formula": formula} if formula else {})}
    (entry / FILE).write_text(json.dumps(result, indent=2) + "\n")
    return result


def repattern_entry(entry: Path, run_dir: Path) -> dict:
    """Draw the nonzero pattern of every step of the entry's ladder again (``model_pattern``), from the first seed,
    keeping its measured sizes; ``scale.json`` records each pattern's order."""
    ladder = current(entry, defaults=False)
    if not ladder or not ladder.get("steps"):
        raise ValueError("no ladder to draw")
    meta = json.loads((entry / "metadata.json").read_text())
    work = run_dir / meta["family_id"]
    work.mkdir(parents=True, exist_ok=True)
    wrapper = compute.sandbox_script(work, {})
    sandbox = ["unshare", "--user", "--map-root-user", "--net", "--mount", "--fork", "bash", str(wrapper)] if wrapper else []
    # A QP's pattern holds its objective matrix Q's too, and an SDP's patterns follow its blocks.
    from .generic_validation import FORMS

    collection = meta.get("collection") or "milp"
    for step in ladder["steps"]:
        drawn = step.get("pattern") or {}
        if (drawn.get("order") == PATTERN_ORDER and (FORMS.get(collection, collection) != "qp" or "quadratic" in drawn)
                or collection == "sdp" and drawn.get("order") == "blocks"):
            continue
        command = [*sandbox, sys.executable, "-m", "instance_factory.scale", "--measure", str(entry),
                   str(step["factor"]), str(SEEDS[0]), "--pattern"]
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=BUILD_SECONDS)
        if done.returncode != 0:
            raise ValueError(f"factor {step['factor']:g} did not build: "
                             + (done.stderr.strip().splitlines() or ["no output"])[-1][:300])
        pattern = json.loads(done.stdout.strip().splitlines()[-1])["pattern"]
        step.update(pattern=pattern, nonzeros=pattern["nonzeros"],
                    **({"quadratic_nonzeros": pattern["quadratic"]["nonzeros"]} if "quadratic" in pattern else {}),
                    **({"objective_nonzeros": pattern["objective"]["nonzeros"]} if "objective" in pattern else {}))
        (entry / FILE).write_text(json.dumps(ladder, indent=2) + "\n")  # each step kept as it is drawn
    return ladder


def repattern_entries(chosen: list[Path], run_dir: Path, *, concurrency: int = 6) -> list[str]:
    """Draw each entry's patterns again; the ids of the entries whose patterns were not all drawn."""
    failed = []

    def one(entry: Path) -> None:
        meta = json.loads((entry / "metadata.json").read_text())
        try:
            ladder = repattern_entry(entry, run_dir.resolve())
            print(f"{meta['id']}: {len(ladder['steps'])} patterns drawn", flush=True)
        except (ValueError, OSError, KeyError, subprocess.TimeoutExpired) as exc:
            failed.append(meta["id"])
            print(f"{meta['id']}: not drawn: {exc}", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max(1, concurrency)) as pool:
        list(pool.map(one, chosen))
    return sorted(failed)


def earlier_formula(entry: Path) -> dict | None:
    """The size formula of the entry's own ladder, else of the version it revises: ``library datarules`` keeps
    build_model, so the sizes keep their dependence on the parameters."""
    formula = (current(entry, defaults=False) or {}).get("formula")
    if formula:
        return formula
    revises = json.loads((entry / "metadata.json").read_text()).get("revises")
    previous = entry.parent.parent / revises if revises else None
    return ((current(previous, defaults=False) or {}).get("formula")
            if previous and (previous / "metadata.json").is_file() else None)


def carried_formula(entry: Path, schema: list[dict], steps: list[dict]) -> dict | None:
    """The entry's size formula (``library sizes``), kept through a new measurement while it still gives the new
    steps within its limit, with its errors on them."""
    from . import sizes

    formula = earlier_formula(entry)
    if not formula or not steps:
        return None
    keys = tuple(key for key in sizes.KEYS if formula.get(key))
    found, _, worst = sizes.problems({key: formula[key] for key in keys}, schema, steps, keys)
    return None if found else {**formula, "max_error": {key: round(value, 4) for key, value in worst.items()}}


def measure_entries(chosen: list[Path], run_dir: Path, *, concurrency: int = 6) -> list[str]:
    """Measure each entry's ladder; the ids of the entries without a ladder."""
    failed = []

    def one(entry: Path) -> None:
        meta = json.loads((entry / "metadata.json").read_text())
        try:
            result = measure_entry(entry, run_dir.resolve())
            last = result["steps"][-1] if result["steps"] else None
            print(f"{meta['id']}: {len(result['steps'])} steps"
                  + (f" up to factor {last['factor']:g} ({last['variables']:,} variables)" if last else "")
                  + (f"; {result['stopped']}" if result["stopped"] else ""), flush=True)
            if not result["steps"]:
                failed.append(meta["id"])
        except (ValueError, OSError, KeyError) as exc:
            failed.append(meta["id"])
            print(f"{meta['id']}: not measured: {exc}", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max(1, concurrency)) as pool:
        list(pool.map(one, chosen))
    return sorted(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--measure", nargs=3, metavar=("ENTRY", "FACTOR", "SEED"), required=True)
    parser.add_argument("--pattern", action="store_true", help="also bin the model's nonzero pattern")
    args = parser.parse_args()
    entry, factor, seed = args.measure
    print(json.dumps(_measure(Path(entry), float(factor), int(seed), args.pattern)))
