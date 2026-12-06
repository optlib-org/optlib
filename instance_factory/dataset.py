"""Export accepted instances as an evaluation dataset.

``python -m instance_factory dataset --source RUN [--source RUN ...] --labels LABEL_RUN --out DIR``
writes compressed MPS files, metadata (JSON Lines and CSV), optional solutions,
family-level train/test splits, checksums and a dataset card. Splitting by family
tests generalization across problem structure, not only across seeds. With
``--withhold-seeds`` the release omits seeds and uses opaque instance identifiers.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
from pathlib import Path

from .library import slug

COLUMNS = ("id", "family", "split", "release", "seed", "problem_title", "miplib_instance", "generator_sha256",
           "variables", "constraints", "nonzeros", "binary", "integer", "continuous", "difficulty_tier",
           "solve_seconds", "nodes", "best_known_objective", "best_dual_bound", "gap", "optimality_proven",
           "solver_agreement", "sense", "mps_sha256", "file")


def _gzip_bytes(data: bytes) -> bytes:
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0, compresslevel=9) as handle:
        handle.write(data)
    return buffer.getvalue()


def _family_split(families: list[str], test_families: list[str] | None, test_fraction: float) -> dict[str, str]:
    if test_families is not None:
        unknown = set(test_families) - set(families)
        if unknown:
            raise ValueError(f"Unknown test families: {', '.join(sorted(unknown))}")
        return {family: "test" if family in test_families else "train" for family in families}
    ordered = sorted(families, key=lambda family: hashlib.sha256(family.encode()).hexdigest())
    count = round(len(ordered) * test_fraction)
    if test_fraction > 0 and len(ordered) > 1:
        count = max(1, min(count, len(ordered) - 1))
    return {family: "test" if index < count else "train" for index, family in enumerate(ordered)}


def collect(sources: list[Path], families: dict[str, str]) -> list[dict]:
    rows = []
    for source in sources:
        source = source.resolve()
        summary = json.loads((source / "summary.json").read_text())
        if not summary.get("success"):
            raise ValueError(f"{source} is not an accepted run")
        config = json.loads((source / "config.json").read_text())
        problem = config.get("problem", {})
        family = families.get(str(source)) or slug(problem.get("miplib_instance") or problem.get("title") or source.name)
        for item in summary.get("instances", []):
            directory = Path(item["directory"])
            manifest = json.loads((directory / "manifest.json").read_text())
            rows.append({"family": family, "source": source, "directory": directory, "manifest": manifest,
                         "problem": problem, "solution": directory / "solution.json"})
    return rows


def _labels(paths: list[Path]) -> dict[str, dict]:
    labels = {}
    for path in paths:
        data = json.loads((path.resolve() / "labels.json").read_text())
        for item in data.get("labels", {}).values():
            labels[item["mps_sha256"]] = item
    return labels


def export(sources: list[Path], out: Path, *, labels: list[Path] = (), test_families: list[str] | None = None,
           test_fraction: float = 0.2, release: str | None = None, withhold_seeds: bool = False,
           include_solutions: bool = False, families: dict[str, str] | None = None, name: str = "optlib") -> dict:
    out = out.resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"{out} is not empty")
    release = release or dt.date.today().isoformat()
    rows = collect(sources, families or {})
    if not rows:
        raise ValueError("No accepted instances found")
    label_index = _labels(list(labels))
    split = _family_split(sorted({row["family"] for row in rows}), test_families, test_fraction)
    counters: dict[str, int] = {}
    records, checksums, seen = [], [], set()
    for row in sorted(rows, key=lambda r: (r["family"], r["manifest"]["seed"])):
        manifest = row["manifest"]
        mps = (row["directory"] / "model.mps").read_bytes()
        mps_sha = hashlib.sha256(mps).hexdigest()
        if manifest.get("model_matrix_sha256") in seen:
            continue  # The same mathematical instance from another source run.
        seen.add(manifest.get("model_matrix_sha256"))
        index = counters[row["family"]] = counters.get(row["family"], 0) + 1
        identifier = f"{row['family']}-{index:04d}" if withhold_seeds else f"{row['family']}-s{manifest['seed']}"
        relative = Path("instances") / row["family"] / f"{identifier}.mps.gz"
        (out / relative).parent.mkdir(parents=True, exist_ok=True)
        compressed = _gzip_bytes(mps)
        (out / relative).write_bytes(compressed)
        checksums.append((hashlib.sha256(compressed).hexdigest(), str(relative)))
        if include_solutions and row["solution"].is_file():
            solution = json.loads(row["solution"].read_text())
            target = out / "solutions" / row["family"] / f"{identifier}.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps({"objective": solution.get("objective"), "solver_status": solution.get("solver_status"),
                                          "values": solution.get("values")}))
            checksums.append((hashlib.sha256(target.read_bytes()).hexdigest(), str(target.relative_to(out))))
        label = label_index.get(mps_sha, {})
        features = manifest.get("features") or {}
        kinds = features.get("variable_types") or {}
        difficulty = manifest.get("difficulty") or {}
        records.append({
            "id": identifier, "family": row["family"], "split": split[row["family"]], "release": release,
            "seed": None if withhold_seeds else manifest["seed"], "problem_title": row["problem"].get("title"),
            "miplib_instance": row["problem"].get("miplib_instance"), "generator_sha256": manifest.get("generator_sha256"),
            "variables": manifest["dimensions"]["variables"], "constraints": manifest["dimensions"]["constraints"],
            "nonzeros": manifest["dimensions"]["nonzeros"], "binary": kinds.get("binary"), "integer": kinds.get("integer"),
            "continuous": kinds.get("continuous"), "difficulty_tier": difficulty.get("tier"),
            "solve_seconds": difficulty.get("solve_seconds"), "nodes": difficulty.get("nodes"),
            "best_known_objective": label.get("best_known_objective", (manifest.get("audit") or {}).get("objective")),
            "best_dual_bound": label.get("best_dual_bound", (manifest.get("audit") or {}).get("dual_bound")),
            "gap": label.get("gap", (manifest.get("audit") or {}).get("gap")),
            "optimality_proven": label.get("optimality_proven", manifest.get("optimality_proven")),
            "solver_agreement": (label.get("agreement") or {}).get("status"),
            "sense": label.get("sense") or features.get("sense"), "mps_sha256": mps_sha, "file": str(relative),
            "constraint_classes": features.get("constraint_classes"), "profile": manifest.get("profile"),
            "label_source": "multi_solver_labels" if label else "acceptance_solve"})
    with (out / "metadata.jsonl").open("w") as handle:
        for record in records:
            handle.write(json.dumps(record) + "\n")
    with (out / "metadata.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)
    splits = {"policy": "family" if test_families is None else "explicit_families", "release": release,
              "families": split, "seed_disclosure": "withheld" if withhold_seeds else "public",
              "counts": {name: sum(r["split"] == name for r in records) for name in ("train", "test")}}
    (out / "splits.json").write_text(json.dumps(splits, indent=2))
    summary = {"name": name, "release": release, "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
               "instances": len(records), "families": sorted(split), "splits": splits["counts"],
               "tiers": {tier: sum(r["difficulty_tier"] == tier for r in records) for tier in sorted({r["difficulty_tier"] for r in records}, key=str)},
               "labeled": sum(r["label_source"] == "multi_solver_labels" for r in records),
               "sources": [str(source.resolve()) for source in sources]}
    (out / "dataset.json").write_text(json.dumps(summary, indent=2))
    (out / "DATASET_CARD.md").write_text(_card(summary, splits, records))
    for name_ in ("metadata.jsonl", "metadata.csv", "splits.json", "dataset.json", "DATASET_CARD.md"):
        checksums.append((hashlib.sha256((out / name_).read_bytes()).hexdigest(), name_))
    (out / "checksums.sha256").write_text("".join(f"{digest}  {path}\n" for digest, path in sorted(checksums, key=lambda c: c[1])))
    return summary


def _card(summary: dict, splits: dict, records: list[dict]) -> str:
    families = {}
    for record in records:
        families.setdefault(record["family"], []).append(record)
    lines = [f"# {summary['name']} — release {summary['release']}", "",
             f"{summary['instances']} MILP instances from {len(families)} generator families, produced by the OPTLIB "
             "source-to-instance workflow. Each family comes from one accepted generator; instances differ by seed and profile.", "",
             "## Families", "", "| Family | Split | Instances | Tiers | Problem |", "| --- | --- | --- | --- | --- |"]
    for family, items in sorted(families.items()):
        tiers = ", ".join(f"{tier}: {sum(i['difficulty_tier'] == tier for i in items)}" for tier in sorted({i['difficulty_tier'] for i in items}, key=str))
        lines.append(f"| {family} | {items[0]['split']} | {len(items)} | {tiers} | {items[0]['problem_title'] or ''} |")
    lines += ["", "## Validation scope", "",
              "- Every instance passed reproducibility, MPS roundtrip and independent incumbent checks when solved.",
              "- Formulations were reviewed by language models; correspondence with source papers is not proven.",
              "- Data are synthetic unless a family's provenance says otherwise; they do not represent industrial distributions.",
              "- Difficulty tiers come from one-thread SCIP solves on the generating machine.",
              f"- Labels: {summary['labeled']} of {summary['instances']} instances carry multi-solver labels (best-known objective and dual bound); "
              "the rest use the acceptance solve.", "",
              "## Splits", "", f"Split policy: {splits['policy']}. Seeds are {splits['seed_disclosure']}.",
              "Train and test splits contain different generator families, so a method is evaluated on unseen problem structure.", "",
              "## Files", "", "- `instances/<family>/<id>.mps.gz`: models", "- `metadata.jsonl`, `metadata.csv`: one row per instance",
              "- `splits.json`, `dataset.json`, `checksums.sha256`", ""]
    return "\n".join(lines)


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="instance_factory dataset", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, action="append", required=True, help="Accepted run or generate batch; repeatable")
    parser.add_argument("--labels", type=Path, action="append", default=[], help="Label run directory; repeatable")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--name", default="optlib")
    parser.add_argument("--release", help="Release label (default: today's date)")
    parser.add_argument("--test-family", action="append", help="Assign this family to the test split; repeatable")
    parser.add_argument("--test-fraction", type=float, default=0.2, help="Hash-based share of families for test (default 0.2)")
    parser.add_argument("--family", action="append", default=[], metavar="RUN=FAMILY", help="Override a source's family identifier")
    parser.add_argument("--withhold-seeds", action="store_true", help="Omit seeds; use for holdout releases")
    parser.add_argument("--include-solutions", action="store_true")
    args = parser.parse_args(argv)
    families = {}
    for item in args.family:
        run, separator, family = item.partition("=")
        if not separator:
            parser.error("--family expects RUN=FAMILY")
        families[str(Path(run).resolve())] = slug(family)
    try:
        summary = export(args.source, args.out, labels=args.labels, test_families=args.test_family,
                         test_fraction=args.test_fraction, release=args.release, withhold_seeds=args.withhold_seeds,
                         include_solutions=args.include_solutions, families=families, name=args.name)
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
