"""Difficulty calibration: search declared parameters for a target difficulty band.

``python -m instance_factory calibrate --source-run RUN --run-dir NEW --target-seconds 10:120``
submits one compute job. Two strategies:

* ``monotone`` (default for one size parameter): double the parameter while
  instances are too easy, bisect once a too-hard value is found.
* ``scan`` (default otherwise): evaluate a grid over the declared range of one or
  two parameters. It suits knobs whose effect is not monotone, such as capacity
  tightness, which is often hardest near the feasibility boundary.

``--metric`` selects what is targeted: ``seconds`` (SCIP solve time), ``nodes``,
``first_solution_seconds`` (primal difficulty) or ``integrality_gap`` (LP relaxation
weakness, a dual-side measure). ``--seeds-per-probe`` uses the median over several
seeds. Every probe is recorded, so the result doubles as a difficulty curve, and
each parameter's effect is reported; a parameter that barely moves the metric over
its scanned range is flagged ``ineffective``. No model API is called.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import tempfile
from pathlib import Path

from . import compute as compute_backends, parameters, solvers

MAX_PROBES = 25
METRICS = ("seconds", "nodes", "first_solution_seconds", "integrality_gap")
LOG_METRICS = {"seconds", "nodes", "first_solution_seconds"}


def load_source(path: Path) -> dict:
    """An accepted generic run or library entry with matching generator hash."""
    origin = path.resolve()
    summary = json.loads((origin / "summary.json").read_text())
    code = (origin / "generator.py").read_text()
    if not summary.get("success") or summary.get("generator_sha256") != hashlib.sha256(code.encode()).hexdigest():
        raise ValueError(f"{origin} is not an accepted run whose generator matches its recorded hash")
    config = json.loads((origin / "config.json").read_text())
    if config.get("instance") != "custom":
        raise ValueError("Calibration and labels require a generic (custom) generator")
    schema_path = origin / "parameter_schema.json"
    specification = json.loads((origin / "specification.json").read_text()) if (origin / "specification.json").is_file() else {}
    schema = (json.loads(schema_path.read_text()) if schema_path.is_file()
              else parameters.normalize(specification.get("parameter_schema"), config.get("problem", {}).get("parameters", {})))
    return {"origin": origin, "summary": summary, "config": config, "schema": schema, "generator": origin / "generator.py"}


def search(probe, entry: dict, start, low: float, high: float, max_probes: int) -> list[dict]:
    """Doubling then bisection over one numeric parameter; ``probe(value)`` returns a record with ``outcome``."""
    integer = entry["type"] == "integer"
    clamp = lambda value: min(entry["maximum"], max(entry["minimum"], int(round(value)) if integer else value))
    easy, hard, value, records = None, None, clamp(start), []
    for _ in range(max_probes):
        record = probe(value)
        records.append(record)
        if record["outcome"] == "in_band":
            break
        if record["outcome"] == "too_easy":
            easy = value
            nxt = value * 2 if hard is None else (value + hard) / 2
            if hard is None and value <= 0:
                nxt = value + 1
        else:
            hard = value
            nxt = (easy + value) / 2 if easy is not None else value / 2
        nxt = clamp(nxt)
        if integer and easy is not None and hard is not None and hard - easy <= 1:
            break
        if not integer and easy is not None and hard is not None and (hard - easy) <= 1e-3 * max(1.0, abs(hard)):
            break
        if any(item["value"] == nxt for item in records):
            break
        value = nxt
    return records


def grid_values(entry: dict, points: int) -> list:
    """Evenly spaced values over the declared range (geometric for wide positive ranges)."""
    low, high = entry["minimum"], entry["maximum"]
    if low == high or points <= 1:
        return [entry.get("default", low)]
    if low > 0 and high / low > 20:
        values = [low * (high / low) ** (i / (points - 1)) for i in range(points)]
    else:
        values = [low + (high - low) * i / (points - 1) for i in range(points)]
    if entry["type"] == "integer":
        values = [int(round(v)) for v in values]
    return sorted(set(values))


def classify(value, low: float, high: float) -> str:
    if value is None:
        return "error"
    return "too_easy" if value < low else "in_band" if value <= high else "too_hard"


def _measure(result: dict, metric: str, limit: float):
    """Per-seed metric value; an unfinished solve counts at the time limit (a lower bound)."""
    if metric == "seconds":
        return result["seconds"] if result.get("status") == "optimal" else limit
    if metric == "nodes":
        return float(result["nodes"])
    if metric == "first_solution_seconds":
        return result.get("first_solution_seconds") if result.get("has_solution") else limit
    return result.get("integrality_gap")


def _median(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    middle = len(values) // 2
    return values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2


def seed_spread(records: list[dict], metric: str):
    """Median spread of the metric across seeds within one probe (same scale as parameter effects)."""
    spreads = []
    for record in records:
        values = [run["metric_value"] for run in record.get("seeds", []) if run.get("metric_value") is not None]
        if len(values) >= 2:
            spreads.append(max(values) / max(min(values), 1e-3) if metric in LOG_METRICS else max(values) - min(values))
    return round(_median(spreads), 6) if spreads else None


def effects(records: list[dict], names: list[str], metric: str, seeds_spread=None) -> dict:
    """Spread of the metric across each parameter's values (averaged over the other parameter).

    With several seeds per probe, ``below_seed_variation`` marks a parameter whose effect is
    smaller than the variation between seeds at a fixed profile: choosing seeds (``sample``)
    then controls difficulty better than this parameter does.
    """
    out = {}
    usable = [r for r in records if r.get("metric_value") is not None]
    for name in names:
        groups = {}
        for record in usable:
            value = record["metric_value"]
            transformed = math.log(max(value, 1e-3)) if metric in LOG_METRICS else value
            groups.setdefault(record["values"][name], []).append(transformed)
        if len(groups) < 2:
            out[name] = {"probed_values": len(groups), "ineffective": None}
            continue
        means = [sum(items) / len(items) for _, items in sorted(groups.items())]
        spread = max(means) - min(means)
        increasing = all(b >= a for a, b in zip(means, means[1:]))
        decreasing = all(b <= a for a, b in zip(means, means[1:]))
        out[name] = {"probed_values": len(groups),
                     "spread": round(math.exp(spread), 4) if metric in LOG_METRICS else round(spread, 6),
                     "spread_scale": "max/min ratio" if metric in LOG_METRICS else "absolute difference",
                     "trend": "increasing" if increasing else "decreasing" if decreasing else "non_monotone",
                     "ineffective": spread < (math.log(1.5) if metric in LOG_METRICS else 0.05)}
        if seeds_spread is not None:
            out[name]["below_seed_variation"] = out[name]["spread"] <= seeds_spread
    return out


def _product(axes):
    combinations = [[]]
    for axis in axes:
        combinations = [combination + [value] for combination in combinations for value in axis]
    return combinations


def compute(run_dir: Path, generator_path: Path, config_path: Path) -> dict:
    from .generic_validation import compute_job_id, lp_relaxation, MAX_VARIABLES
    from .generic_worker import _build, _generate, _load_generator, _write_json
    from . import solvers

    if not compute_job_id():
        raise RuntimeError("Calibration solves models; run it in a compute job")
    config = json.loads(config_path.read_text())
    settings = config["calibration"]
    names = settings.get("parameters") or [settings["parameter"]]
    metric = settings.get("metric", "seconds")
    low, high = settings.get("target") or settings["target_seconds"]
    limit = settings["time_limit"]
    probe_seeds = settings.get("seeds") or [settings["seed"]]
    strategy = settings.get("strategy", "monotone")
    entries = {item["name"]: item for item in config["parameter_schema"]}
    generator = _load_generator(generator_path)
    from .generic_worker import solver_of
    solver_name = solver_of(config)

    def probe(values: dict) -> dict:
        profile = {**settings["base_profile"], **values}
        record = {"values": values, "profile": profile, "seeds": []}
        if len(names) == 1:
            record["value"] = values[names[0]]
        for seed in probe_seeds:
            run = {"seed": seed}
            record["seeds"].append(run)
            try:
                data = _generate(generator, seed, profile)
                with tempfile.TemporaryDirectory(dir=run_dir) as scratch:
                    path = Path(scratch) / "model.mps"
                    snapshot = _build(generator, data, path)
                    result = solvers.solve(solver_name, path, limit, with_values=False, details=True)
                    if metric == "integrality_gap" and result.get("objective") is not None:
                        result["integrality_gap"] = lp_relaxation(path, result["objective"], min(30.0, limit)).get("integrality_gap")
            except (ValueError, TimeoutError) as exc:
                # Size limits and invalid recipes at this value bound the usable range.
                run.update(error=f"{type(exc).__name__}: {exc}"[:500])
                continue
            run.update(dimensions=snapshot["dimensions"], status=result["status"], seconds=round(result["seconds"], 3),
                       nodes=result["nodes"], gap=result["gap"], objective=result["objective"],
                       first_solution_seconds=result.get("first_solution_seconds"),
                       integrality_gap=result.get("integrality_gap"), metric_value=_measure(result, metric, limit))
        measured = [run["metric_value"] for run in record["seeds"] if run.get("metric_value") is not None]
        record["metric_value"] = _median(measured)
        record["outcome"] = classify(record["metric_value"], low, high)
        if strategy == "monotone" and record["outcome"] == "error":
            record["outcome"] = "too_hard"  # an invalid or oversized value bounds the search from above
        first = next((run for run in record["seeds"] if "seconds" in run), {})
        record.update({key: first.get(key) for key in ("dimensions", "status", "seconds", "nodes", "gap", "objective")})
        return record

    if strategy == "monotone":
        entry = entries[names[0]]
        start = settings["base_profile"].get(entry["name"], entry.get("default"))
        records = search(lambda value: probe({entry["name"]: value}), entry, start, low, high, settings["max_probes"])
    else:
        axes = [grid_values(entries[name], settings.get("points", 5)) for name in names]
        while math.prod(len(axis) for axis in axes) > settings["max_probes"] and max(len(axis) for axis in axes) > 2:
            longest = max(range(len(axes)), key=lambda index: len(axes[index]))
            axes[longest] = grid_values(entries[names[longest]], len(axes[longest]) - 1)
        grid = [dict(zip(names, combination)) for combination in _product(axes)]
        records = [probe(values) for values in grid[:settings["max_probes"]]]
    in_band = [r for r in records if r["outcome"] == "in_band"]
    measured = [r for r in records if r.get("metric_value") is not None]
    center = math.sqrt(max(low, 1e-9) * high) if metric in LOG_METRICS else (low + high) / 2
    distance = (lambda r: abs(math.log(max(r["metric_value"], 1e-3) / center))) if metric in LOG_METRICS else \
        (lambda r: abs(r["metric_value"] - center))
    recommended = min(in_band or measured, key=distance, default=None)
    report = {"success": recommended is not None, "status": "calibrated" if in_band else "best_effort" if recommended else "failed",
              "parameter": names[0], "parameters": names, "strategy": strategy, "metric": metric, "target": [low, high],
              "time_limit": limit, "seeds": probe_seeds,
              "generator_sha256": hashlib.sha256(generator_path.read_bytes()).hexdigest(),
              "recommended": {"value": recommended.get("value"), "values": recommended["values"], "profile": recommended["profile"],
                              "metric_value": recommended["metric_value"], "seconds": recommended.get("seconds"),
                              "status": recommended.get("status")} if recommended else None,
              "seed_spread": seed_spread(records, metric),
              "effects": effects(records, names, metric, seed_spread(records, metric)),
              "curve": sorted(records, key=lambda r: [r["values"][name] for name in names]),
              "scope": "SCIP on one thread of this machine for the listed seeds; other seeds, solvers and hardware will vary.",
              "size_limit_variables": MAX_VARIABLES}
    if metric == "seconds":
        report["target_seconds"] = [low, high]
    _write_json(run_dir / "results.json", report)
    return report


def _target(text: str, metric: str = "seconds") -> list[float]:
    low, _, high = text.partition(":")
    values = [float(low), float(high)]
    if metric in ("seconds", "first_solution_seconds"):
        if not 0 < values[0] < values[1] <= 600:
            raise ValueError("The target must be LOW:HIGH seconds with 0 < LOW < HIGH <= 600")
    elif not 0 <= values[0] < values[1] or (metric == "integrality_gap" and values[1] > 1):
        raise ValueError("The target must be LOW:HIGH with 0 <= LOW < HIGH (integrality_gap is a fraction <= 1)")
    return values


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="instance_factory calibrate", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--compute", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--generator", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--config", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--source-run", type=Path, help="Accepted generic run or library entry")
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--target-seconds", default="10:120", help="Solve-time band LOW:HIGH in seconds (default 10:120)")
    parser.add_argument("--metric", choices=METRICS, default="seconds", help="Difficulty measure to target (default seconds)")
    parser.add_argument("--target", help="Band LOW:HIGH for --metric (seconds, nodes, or a 0-1 integrality-gap fraction)")
    parser.add_argument("--parameter", action="append", default=[],
                        help="Declared size/difficulty parameter to search; give twice for a two-parameter scan "
                             "(default: first size parameter)")
    parser.add_argument("--strategy", choices=["auto", "monotone", "scan"], default="auto",
                        help="auto: monotone for one size parameter, otherwise scan")
    parser.add_argument("--points", type=int, default=5, help="scan: values per parameter (default 5)")
    parser.add_argument("--seed", type=int, help="First seed for probes (default: the source run's first seed)")
    parser.add_argument("--seeds-per-probe", type=int, default=1, help="Seeds per probe; the median is used (default 1)")
    parser.add_argument("--max-probes", type=int, default=8)
    parser.add_argument("--time-limit", type=float, help="Per-probe limit (default: 2 x HIGH, at most 600)")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="Fix other declared parameters")
    compute_backends.add_arguments(parser)
    parser.add_argument("--sandbox", choices=["unshare", "none"])
    parser.add_argument("--wait-timeout", type=int, default=14400)
    solvers.add_arguments(parser)
    args = parser.parse_args(argv)
    if args.compute:
        report = compute(args.run_dir.resolve(), args.generator.resolve(), args.config.resolve())
        print(json.dumps({key: report[key] for key in ("status", "parameters", "recommended", "effects")}))
        raise SystemExit(0 if report["success"] else 1)
    from . import workflow
    if not args.source_run:
        parser.error("--source-run is required")
    try:
        source = load_source(args.source_run)
        target = _target(args.target if args.target else args.target_seconds, args.metric if args.target else "seconds")
        if args.target is None and args.metric != "seconds":
            raise ValueError(f"--metric {args.metric} needs --target LOW:HIGH")
        schema = source["schema"]
        candidates = {e["name"]: e for e in parameters.size_parameters(schema)}
        if len(args.parameter) > 2 or len(set(args.parameter)) != len(args.parameter):
            raise ValueError("Give one or two distinct --parameter names")
        missing = [name for name in args.parameter if name not in candidates]
        if missing:
            raise ValueError("Not an adjustable numeric size or difficulty parameter of the accepted generator: "
                             + ", ".join(missing) + (f" (declared: {', '.join(candidates)})" if candidates else ""))
        if not args.parameter:
            first = next((e for e in candidates.values() if e["role"] == "size"), next(iter(candidates.values()), None))
            if first is None:
                raise ValueError("The accepted generator declares no adjustable numeric size or difficulty parameter")
        entries = [candidates[name] for name in args.parameter] or [first]
        strategy = args.strategy
        if strategy == "auto":
            strategy = "monotone" if len(entries) == 1 and entries[0]["role"] == "size" else "scan"
        if strategy == "monotone" and len(entries) != 1:
            raise ValueError("The monotone strategy searches exactly one parameter; use --strategy scan for two")
        base = parameters.base_profile(schema, source["config"].get("profile", {}))
        base.update(parameters.validate_profile(schema, workflow._parse_settings(args.set)))
        if not 1 <= args.max_probes <= MAX_PROBES:
            raise ValueError(f"--max-probes must be between 1 and {MAX_PROBES}")
        if not 1 <= args.seeds_per_probe <= 5 or not 2 <= args.points <= 10:
            raise ValueError("--seeds-per-probe must be 1-5 and --points 2-10")
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
    seconds_band = target if args.metric in ("seconds", "first_solution_seconds") else None
    limit = args.time_limit or (min(600.0, max(2 * seconds_band[1], seconds_band[1] + 30)) if seconds_band
                                else source["config"].get("solve_time_limit", 60))
    run = args.run_dir.resolve()
    if (run / "config.json").exists():
        parser.error("Use a fresh run directory")
    config = {key: value for key, value in source["config"].items()
              if key not in {"chunks", "crosscheck", "validation_profiles", "reference", "solve_policy"}}
    seed = args.seed if args.seed is not None else source["config"].get("seeds", [0])[0]
    probe_seeds = [seed + offset for offset in range(args.seeds_per_probe)]
    config.update(parameter_schema=schema, seeds=probe_seeds, calibration={
        "parameter": entries[0]["name"], "parameters": [entry["name"] for entry in entries], "strategy": strategy,
        "metric": args.metric, "target": target, "time_limit": limit, "seed": seed, "seeds": probe_seeds,
        "points": args.points, "max_probes": args.max_probes, "base_profile": base, "source_run": str(source["origin"])})
    try:
        compute_backends.apply_arguments(config, args)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.sandbox:
        config["sandbox"] = args.sandbox
    try:
        solvers.apply_arguments(config, args)
    except ValueError as exc:
        parser.error(str(exc))
    config["calibration"]["solver"] = (config.get("solver") or {}).get("name", "scip")
    compute_backends.set_resources(config, time=compute_backends.time_budget(args.max_probes * args.seeds_per_probe, limit + 30))
    run.mkdir(parents=True, exist_ok=True)
    workflow.write_json(run / "config.json", config)
    workflow.event(run, "start", instance="custom", action="calibrate")
    try:
        workflow.event(run, "calibrate_generator", generator=str(source["generator"]),
                       parameter=",".join(entry["name"] for entry in entries))
        candidate = run / "attempt_0"
        candidate.mkdir()
        generator = candidate / "generator.py"
        generator.write_text(source["generator"].read_text())
        workflow.write_json(candidate / "config.json", config)
        result = workflow.submit_and_wait(candidate, config, generator, args.wait_timeout, module="instance_factory.calibrate",
                                          module_args=["--compute", "--run-dir", str(candidate), "--generator", str(generator),
                                                       "--config", str(candidate / "config.json")])
        workflow.write_json(run / "calibration.json", result)
        workflow.event(run, "calibration_complete", job_id=result["job_id"], status=result.get("status", "failed"),
                       recommended=(result.get("recommended") or {}).get("values"))
    except Exception as exc:
        workflow.event(run, "failed", error=f"{type(exc).__name__}: {exc}")
        raise
    print(json.dumps({key: result.get(key) for key in ("status", "parameters", "metric", "recommended", "effects")}, indent=2))
    if result.get("recommended"):
        profile = result["recommended"]["profile"]
        print("Generate calibrated instances with: python -m instance_factory generate --config "
              f"{source['origin'] / 'config.json'} --generator {source['generator']} "
              + " ".join(f"--set {name}={json.dumps(value)}" for name, value in profile.items()
                         if source["config"].get("profile", {}).get(name) != value)
              + " --run-dir NEW_RUN_DIRECTORY")


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
