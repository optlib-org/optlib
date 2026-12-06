"""Evaluation labels: longer multi-solver solves with independently checked incumbents.

``python -m instance_factory label --source-run RUN --run-dir NEW --time-limit 600``
solves each accepted instance with every installed solver (SCIP, and HiGHS when
available) in a Slurm array, one task per instance. Labels record the best
checked objective, the tightest dual bound, statuses and cross-solver agreement,
which AI-solver evaluations need to score primal gaps. No model API is called.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

MAX_INSTANCES = 256


def instances_of(run: Path) -> list[dict]:
    summary = json.loads((run / "summary.json").read_text())
    if not summary.get("success"):
        raise ValueError(f"{run} has no accepted summary")
    items = []
    for item in summary.get("instances", []):
        directory = Path(item["directory"])
        model = directory / "model.mps"
        if model.is_file():
            items.append({"seed": item["seed"], "path": str(model), "mps_sha256": hashlib.sha256(model.read_bytes()).hexdigest()})
    if not items:
        raise ValueError(f"{run} lists no instance files")
    return items


def label(path: Path, solver_names: list[str], time_limit: float, threads: int = 1, mip_gap: float | None = None) -> dict:
    from . import solvers
    from .generic_validation import check_solution
    from .mps import read_mps

    snapshot = read_mps(path)
    results = []
    # A solver of SDPA files alone (BRISK) has nothing to label in an MPS file.
    for name in [name for name in solver_names if name not in solvers.SDPA_ONLY]:
        try:
            result = solvers.solve(name, path, time_limit, threads=threads,
                                   **({"mip_gap": mip_gap} if mip_gap is not None else {}))
        except Exception as exc:
            results.append({"solver": name, "status": "error", "error": f"{type(exc).__name__}: {exc}"[:500]})
            continue
        if result.get("values") is not None:
            check = check_solution(snapshot, result["values"], result["objective"])
            result["incumbent_check"] = {key: check[key] for key in ("valid", "objective", "errors")}
        result.pop("values", None)
        results.append(result)
    sense = snapshot["sense"]
    checked = [r for r in results if (r.get("incumbent_check") or {}).get("valid")]
    best = (max if sense == "maximize" else min)(checked, key=lambda r: r["objective"], default=None)
    bounds = [r["dual_bound"] for r in results if r.get("dual_bound") is not None]
    bound = ((min if sense == "maximize" else max)(bounds) if bounds else None)
    proven = any(r.get("status") == "optimal" for r in checked)
    gap = None
    if best is not None and bound is not None:
        gap = abs(best["objective"] - bound) / max(abs(best["objective"]), abs(bound), 1e-9)
    return {"sense": sense, "best_known_objective": best["objective"] if best else None,
            "best_known_solver": best["solver"] if best else None, "best_dual_bound": bound,
            "gap": 0.0 if proven else gap, "optimality_proven": proven,
            "agreement": solvers.agreement(results), "solvers": results, "time_limit": time_limit,
            "scope": "Labels from the listed solvers and limits; incumbents are rechecked against the MPS file"}


def solver_summary(labels: dict, names: list[str], time_limit: float, shift: float = 1.0) -> dict:
    """Per-solver comparison over the labeled instances.

    ``shifted_geomean_seconds`` is the usual benchmark mean (shift 1 s); runs without a proven optimum
    count at the time limit. Only incumbents that pass the recheck count as solutions.
    """
    summary = {}
    for name in names:
        runs = [next((r for r in item["solvers"] if r.get("solver") == name), None) for item in labels.values()]
        runs = [r for r in runs if r is not None]
        ok = [r for r in runs if r.get("status") != "error"]
        checked = [r for r in ok if (r.get("incumbent_check") or {}).get("valid")]
        optimal = [r for r in checked if r.get("status") == "optimal"]
        times = [r["seconds"] if r in optimal else time_limit for r in ok]
        gaps = [r["gap"] for r in checked if r.get("gap") is not None]
        summary[name] = {
            "instances": len(runs), "errors": len(runs) - len(ok), "solved_optimal": len(optimal),
            "with_checked_solution": len(checked),
            "shifted_geomean_seconds": (round(math.exp(sum(math.log(t + shift) for t in times) / len(times)) - shift, 4)
                                        if times else None),
            "mean_gap": round(sum(gaps) / len(gaps), 6) if gaps else None}
    return summary


def compute(run_dir: Path, config_path: Path, chunk_index: int) -> dict:
    from .generic_validation import compute_job_id
    from .generic_worker import _write_json

    if not compute_job_id():
        raise RuntimeError("Labels solve models; run them in a compute job")
    from . import solvers

    config = json.loads(config_path.read_text())
    settings = config["labels"]
    solvers.load_plugins((config.get("solver") or {}).get("plugins"))
    item = settings["instances"][chunk_index]
    path = Path(item["path"])
    record = {"seed": item["seed"], "path": str(path), "mps_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    if record["mps_sha256"] != item["mps_sha256"]:
        raise ValueError(f"{path} changed after the label job was configured")
    record.update(label(path, settings["solvers"], settings["time_limit"], settings.get("threads", 1), settings.get("mip_gap")))
    ok = any(result.get("status") != "error" for result in record["solvers"])
    report = {"success": ok, "status": "passed" if ok else "failed", "chunk": chunk_index, "instances": [record]}
    _write_json(run_dir / "chunks" / f"chunk_{chunk_index}" / "results.json", report)
    return report


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="instance_factory label", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--compute", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--config", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--chunk-index", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--source-run", type=Path, help="Accepted run or generate batch whose instances get labels")
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--time-limit", type=float, default=600, help="Seconds per solver and instance (default 600, at most 3600)")
    parser.add_argument("--solvers", help="Comma-separated solvers (default: every installed solver)")
    parser.add_argument("--threads", type=int, default=1, help="Threads per solver run (default 1)")
    parser.add_argument("--mip-gap", type=float, help="Common relative optimality gap for every solver (default: each "
                                                      "solver's own, SCIP 0 and HiGHS/Gurobi 1e-4)")
    parser.add_argument("--wait-timeout", type=int, default=6 * 3600)
    from . import compute, solvers as solver_registry
    solver_registry.add_arguments(parser, choose=False)
    compute.add_arguments(parser)
    args = parser.parse_args(argv)
    if args.compute:
        report = compute(args.run_dir.resolve(), args.config.resolve(), args.chunk_index)
        print(json.dumps({"success": report["success"], "chunk": report["chunk"]}))
        raise SystemExit(0 if report["success"] else 1)
    from . import solvers, workflow
    if not args.source_run:
        parser.error("--source-run is required")
    names = [name.strip() for name in (args.solvers or ",".join(solvers.available())).split(",") if name.strip()]
    try:
        items = instances_of(args.source_run.resolve())
        if len(items) > MAX_INSTANCES:
            raise ValueError(f"At most {MAX_INSTANCES} instances per label run")
        if not 0 < args.time_limit <= 3600:
            raise ValueError("--time-limit must be in (0, 3600]")
        if not names:
            raise ValueError("No solvers given")
        if not 1 <= args.threads <= 64:
            raise ValueError("--threads must be 1-64")
        if args.mip_gap is not None and not 0 <= args.mip_gap < 1:
            raise ValueError("--mip-gap must be in [0, 1)")
        source_config = json.loads((args.source_run.resolve() / "config.json").read_text())
        solver_settings = {"slurm": dict(source_config.get("slurm") or {}), "compute": dict(source_config.get("compute") or {})}
        solvers.apply_arguments(solver_settings, args, names=names)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    run = args.run_dir.resolve()
    if (run / "config.json").exists():
        parser.error("Use a fresh run directory")
    config = {"instance": "custom", "family": "custom_milp", "slurm": solver_settings["slurm"],
              "compute": solver_settings["compute"], "sandbox": "none",
              **({"solver": solver_settings["solver"]} if "solver" in solver_settings else {}),
              "labels": {"instances": items, "solvers": names, "time_limit": args.time_limit, "threads": args.threads,
                         "mip_gap": args.mip_gap, "source_run": str(args.source_run.resolve())}}
    try:
        compute.apply_arguments(config, args)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    compute.set_resources(config, time=compute.time_budget(len(names), args.time_limit, extra_solves=0),
                          memory="4G", cpus=args.threads)
    run.mkdir(parents=True, exist_ok=True)
    workflow.write_json(run / "config.json", config)
    workflow.event(run, "start", instance="custom", action="label")
    try:
        workflow.event(run, "label_instances", source_run=str(args.source_run.resolve()), instances=len(items))
        candidate = run / "attempt_0"
        candidate.mkdir()
        workflow.write_json(candidate / "config.json", config)
        result = workflow.submit_and_wait(candidate, config, candidate / "unused", args.wait_timeout,
                                          module="instance_factory.labels",
                                          module_args=["--compute", "--run-dir", str(candidate), "--config", str(candidate / "config.json")],
                                          array_size=len(items))
        labels = {str(item["seed"]): item for item in result.get("instances", [])}
        workflow.write_json(run / "labels.json", {"source_run": str(args.source_run.resolve()), "solvers": names,
                                                  "time_limit": args.time_limit, "threads": args.threads,
                                                  "summary": solver_summary(labels, names, args.time_limit),
                                                  "labels": labels})
        workflow.event(run, "labels_complete", job_id=result["job_id"], labeled=len(labels))
    except Exception as exc:
        workflow.event(run, "failed", error=f"{type(exc).__name__}: {exc}")
        raise
    disagreements = [seed for seed, item in labels.items() if item["agreement"]["status"] == "disagree"]
    print(json.dumps({"labeled": len(labels), "proven_optimal": sum(item["optimality_proven"] for item in labels.values()),
                      "solver_disagreements": disagreements, "summary": solver_summary(labels, names, args.time_limit),
                      "labels": str(run / "labels.json")}, indent=2))


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
