"""Generate-and-filter sampling: keep instances whose measured difficulty is in a target band.

``python -m instance_factory sample --source-run RUN --run-dir NEW --tiers medium,hard,unsolved --count 8``
generates batches of fresh seeds with an accepted generator (each batch is an
ordinary validated ``generate`` run), measures every instance with SCIP, and keeps
those in the requested tiers and optional solve-time band until COUNT are kept or
the batch budget is spent. Only certified-feasible instances are kept.

NEW/summary.json lists only the kept instances, so ``label``, ``dataset`` and
``library`` accept NEW like any accepted run. NEW/selection.json records the
criteria, every considered instance and the measured difficulty distribution of the
profile. Combine with ``calibrate`` (choose a profile) and ``--set`` (apply it).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .features import TIERS
from . import compute

SELECTABLE = tuple(tier for tier in TIERS if tier != "not_solved")
MAX_SEED = 2_147_483_647


def matches(manifest: dict, criteria: dict) -> bool:
    difficulty = manifest.get("difficulty") or {}
    if difficulty.get("tier") not in criteria["tiers"]:
        return False
    if not (manifest.get("feasibility") or {}).get("certified"):
        return False
    seconds = difficulty.get("solve_seconds")
    if criteria.get("min_seconds") is not None and (seconds is None or seconds < criteria["min_seconds"]):
        return False
    if criteria.get("max_seconds") is not None and (seconds is None or seconds > criteria["max_seconds"]):
        return False
    return True


def batch_seeds(source_seeds: list[int], batch: int, batches: int, first_seed: int | None = None,
                holdout: list[int] | None = None) -> list[list[int]]:
    """Fresh seeds split into batches; source seeds are skipped so earlier instances are not repeated."""
    used = set(source_seeds)
    if holdout is not None:
        pool = [seed for seed in holdout if seed not in used]
    else:
        start = first_seed if first_seed is not None else max(source_seeds, default=0) + 1
        pool, seed = [], start
        while len(pool) < batch * batches:
            if seed > MAX_SEED:
                raise ValueError("Seeds would exceed 2147483647; choose a smaller --first-seed")
            if seed not in used:
                pool.append(seed)
            seed += 1
    return [pool[index:index + batch] for index in range(0, len(pool), batch)][:batches]


def considered(summary: dict, batch: int) -> list[dict]:
    rows = []
    for item in summary.get("instances", []):
        manifest = item.get("manifest") or {}
        difficulty = manifest.get("difficulty") or {}
        rows.append({"batch": batch, "seed": item.get("seed"), "directory": item.get("directory"),
                     "tier": difficulty.get("tier"), "solve_seconds": difficulty.get("solve_seconds"),
                     "nodes": difficulty.get("nodes"), "integrality_gap": difficulty.get("integrality_gap"),
                     "feasibility": (manifest.get("feasibility") or {}).get("basis"), "item": item})
    return rows


def _last_error(directory: Path) -> str | None:
    events = directory / "events.jsonl"
    if not events.is_file():
        return None
    for line in reversed(events.read_text().splitlines()):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if record.get("stage") == "failed":
            return str(record.get("error"))[:1000]
    return None


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="instance_factory sample", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source-run", type=Path, required=True, help="Accepted generic run or library entry")
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--tiers", default="medium,hard,unsolved",
                        help=f"Comma-separated tiers to keep from {', '.join(SELECTABLE)} (default medium,hard,unsolved)")
    parser.add_argument("--count", type=int, default=8, help="Instances to keep (default 8)")
    parser.add_argument("--min-seconds", type=float, help="Also require at least this SCIP solve time")
    parser.add_argument("--max-seconds", type=float, help="Also require at most this SCIP solve time")
    parser.add_argument("--batch", type=int, default=16, help="Seeds per generate batch (default 16)")
    parser.add_argument("--max-batches", type=int, default=4, help="Batch budget (default 4)")
    parser.add_argument("--first-seed", type=int, help="First seed (default: after the source run's seeds)")
    parser.add_argument("--secret-file", type=Path, help="Draw holdout seeds from this private secret (see `seeds`)")
    parser.add_argument("--family", help="Holdout family identifier (with --secret-file)")
    parser.add_argument("--release", help="Holdout release label (with --secret-file)")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="Profile parameter, e.g. from calibrate")
    parser.add_argument("--solve-time-limit", type=float, help="Per-instance SCIP limit; tiers are relative to it")
    compute.add_arguments(parser)
    parser.add_argument("--sandbox", choices=["unshare", "none"])
    parser.add_argument("--wait-timeout", type=int, default=14400)
    from . import solvers
    solvers.add_arguments(parser)
    args = parser.parse_args(argv)
    from . import workflow
    from .calibrate import load_source

    try:
        tiers = [tier.strip() for tier in args.tiers.split(",") if tier.strip()]
        unknown = set(tiers) - set(SELECTABLE)
        if not tiers or unknown:
            raise ValueError(f"--tiers must name tiers from {', '.join(SELECTABLE)}")
        if not 1 <= args.count <= 4096 or not 1 <= args.batch <= workflow.MAX_BATCH_SEEDS or not 1 <= args.max_batches <= 64:
            raise ValueError(f"--count 1-4096, --batch 1-{workflow.MAX_BATCH_SEEDS} and --max-batches 1-64 are required")
        if args.min_seconds is not None and args.max_seconds is not None and args.min_seconds > args.max_seconds:
            raise ValueError("--min-seconds exceeds --max-seconds")
        source = load_source(args.source_run)
        holdout = None
        if args.secret_file:
            if not args.family or not args.release:
                raise ValueError("--secret-file needs --family and --release")
            from .seeds import derive, read_secret
            holdout = derive(read_secret(args.secret_file), args.family, args.release, args.batch * args.max_batches)
        batches = batch_seeds(source["config"].get("seeds", []), args.batch, args.max_batches, args.first_seed, holdout)
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
    run = args.run_dir.resolve()
    if (run / "config.json").exists():
        parser.error("Use a fresh run directory")
    run.mkdir(parents=True, exist_ok=True)
    criteria = {"tiers": tiers, "min_seconds": args.min_seconds, "max_seconds": args.max_seconds, "count": args.count,
                "certified_feasibility_required": True, "profile_overrides": args.set,
                "solve_time_limit": args.solve_time_limit or source["config"].get("solve_time_limit")}
    config = {**source["config"], "sample": {**criteria, "source_run": str(source["origin"])}}
    workflow.write_json(run / "config.json", config)
    workflow.event(run, "start", instance="custom", action="sample")
    rows, batch_records, selected = [], [], []
    try:
        for index, seeds in enumerate(batches):
            if len(selected) >= args.count:
                break
            directory = run / "batches" / f"batch_{index:02d}"
            command = [sys.executable, "-m", "instance_factory", "generate", "--config", str(source["origin"] / "config.json"),
                       "--generator", str(source["generator"]), "--run-dir", str(directory),
                       "--seeds", ",".join(map(str, seeds)), "--wait-timeout", str(args.wait_timeout)]
            for item in args.set:
                command += ["--set", item]
            command += compute.passthrough(args)
            for flag, value in (("--solve-time-limit", args.solve_time_limit), ("--sandbox", args.sandbox), ("--solver", args.solver)):
                if value is not None:
                    command += [flag, str(value)]
            for flag, values in (("--solver-plugin", args.solver_plugin), ("--module", args.module)):
                for value in values:
                    command += [flag, value]
            log = run / "batches" / f"batch_{index:02d}.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open("w") as stream:
                completed = subprocess.run(command, cwd=workflow.ROOT, stdout=stream, stderr=subprocess.STDOUT, text=True)
            summary_path = directory / "summary.json"
            summary = json.loads(summary_path.read_text()) if summary_path.is_file() else {}
            record = {"batch": index, "seeds": seeds, "directory": str(directory), "exit_code": completed.returncode}
            if completed.returncode != 0 or not summary.get("success"):
                # A failed batch (for example one infeasible seed) yields no accepted instances.
                record.update(status="failed", error=_last_error(directory))
            else:
                batch_rows = considered(summary, index)
                kept = 0
                for row in batch_rows:
                    row["selected"] = len(selected) < args.count and matches(row["item"]["manifest"], criteria)
                    if row["selected"]:
                        selected.append(row["item"])
                        kept += 1
                rows += batch_rows
                record.update(status="passed", instances=len(batch_rows), kept=kept)
            batch_records.append(record)
            workflow.event(run, "sample_batch", batch=index, seeds=len(seeds), status=record["status"],
                           kept=record.get("kept", 0))
    except Exception as exc:
        workflow.event(run, "failed", error=f"{type(exc).__name__}: {exc}")
        raise
    histogram = {tier: sum(row["tier"] == tier for row in rows) for tier in TIERS if any(row["tier"] == tier for row in rows)}
    status = "complete" if len(selected) >= args.count else "partial" if selected else "none_selected"
    selection = {"status": status, "criteria": criteria, "source_run": str(source["origin"]), "selected": len(selected),
                 "considered": len(rows), "acceptance_rate": round(len(selected) / len(rows), 4) if rows else None,
                 "tier_histogram": histogram, "batches": batch_records,
                 "instances": [{key: value for key, value in row.items() if key != "item"} for row in rows],
                 "scope": "Tiers are relative to SCIP with one thread and the batch time limit on this machine."}
    workflow.write_json(run / "selection.json", selection)
    workflow.write_json(run / "summary.json", {
        "success": bool(selected), "kind": "sample", "status": status, "source_run": str(source["origin"]),
        "generator_sha256": source["summary"].get("generator_sha256"), "instances": selected,
        "selection": {key: selection[key] for key in ("criteria", "selected", "considered", "acceptance_rate", "tier_histogram")}})
    workflow.event(run, "sample_complete", selected=len(selected), considered=len(rows), status=status)
    print(json.dumps({key: selection[key] for key in ("status", "selected", "considered", "acceptance_rate", "tier_histogram")},
                     indent=2))
    if status != "complete":
        print("Fewer instances than requested matched. Raise --max-batches, relax --tiers, or calibrate a harder profile "
              "with `python -m instance_factory calibrate`.", file=sys.stderr)
    raise SystemExit(0 if selected else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
