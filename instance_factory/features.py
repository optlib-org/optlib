"""Instance features, difficulty tiers, batch diversity and source fidelity.

Everything here is solver-free and works on the snapshot produced by
``generic_validation.extract_model`` or ``mps.read_mps``. Row classes follow
the MIPLIB 2017 constraint classification names; the rules are a documented
approximation, not SCIP's classifier.
"""
from __future__ import annotations

import hashlib
import math
import random
import statistics

CLASSES = ("empty", "free", "singleton", "aggregations", "precedence", "variable_bound", "set_partitioning",
           "set_packing", "set_covering", "cardinality", "invariant_knapsack", "equation_knapsack", "binpacking",
           "knapsack", "integer_knapsack", "mixed_binary", "general_linear")
TIERS = ("trivial", "easy", "medium", "hard", "unsolved", "not_solved")
DEFAULT_DIFFICULTY = {"trivial_seconds": 1.0, "easy_seconds": 10.0}
TOL = 1e-9


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= TOL * max(1.0, abs(a), abs(b))


def classify_row(row: dict, types: dict[str, str]) -> str:
    """Classify one linear row ``lower <= a x <= upper`` into a MIPLIB-style class."""
    lower, upper, terms = row["lower"], row["upper"], row["coefficients"]
    if lower is None and upper is None:
        return "free"
    if not terms:
        return "empty"
    if len(terms) == 1:
        return "singleton"
    equality = lower is not None and upper is not None and _close(lower, upper)
    # Inequalities are read as a x <= b; a lone lower side is negated.
    if equality:
        coefficients, rhs = dict(terms), lower
    elif upper is not None:
        coefficients, rhs = dict(terms), upper
    else:
        coefficients, rhs = {name: -value for name, value in terms.items()}, -lower
    kinds = {types.get(name, "CONTINUOUS") for name in coefficients}
    values = list(coefficients.values())
    if len(values) == 2:
        names = list(coefficients)
        if equality:
            return "aggregations"
        if _close(values[0], -values[1]) and types.get(names[0]) == types.get(names[1]):
            return "precedence"
        if "BINARY" in kinds:
            return "variable_bound"
    if kinds == {"BINARY"}:
        scale = values[0]
        if all(_close(value, scale) for value in values):
            k = rhs / scale
            relation = "=" if equality else ("<=" if scale > 0 else ">=")
            if _close(k, 1.0):
                return {"=": "set_partitioning", "<=": "set_packing", ">=": "set_covering"}[relation]
            if k >= 2 - TOL and _close(k, round(k)):
                if relation == "=":
                    return "cardinality"
                if relation == "<=":
                    return "invariant_knapsack"
            return "general_linear"
        if equality:
            return "equation_knapsack" if abs(rhs) >= 2 - TOL else "general_linear"
        if all(value >= 0 for value in values):
            return "binpacking" if any(_close(value, rhs) for value in values) and rhs >= 2 - TOL else "knapsack"
        return "general_linear"
    if "CONTINUOUS" not in kinds:
        return "integer_knapsack" if not equality and all(value >= 0 for value in values) else "general_linear"
    if "INTEGER" not in kinds and "BINARY" in kinds:
        return "mixed_binary"
    return "general_linear"


def _log10(value: float) -> float:
    return math.log10(value) if value > 0 else 0.0


def structural_features(snapshot: dict) -> dict:
    if snapshot.get("form") == "sdp":
        from . import sdp

        return sdp.features(snapshot)
    variables, rows = snapshot["variables"], snapshot["rows"]
    types = {variable["name"]: variable["type"] for variable in variables}
    classes = dict.fromkeys(CLASSES, 0)
    degree: dict[str, int] = {}
    magnitudes_min, magnitudes_max = math.inf, 0.0
    rhs_values, lengths, equalities = [], [], 0
    for row in rows:
        classes[classify_row(row, types)] += 1
        lengths.append(len(row["coefficients"]))
        if row["lower"] is not None and row["upper"] is not None and _close(row["lower"], row["upper"]):
            equalities += 1
        for name, value in row["coefficients"].items():
            degree[name] = degree.get(name, 0) + 1
            magnitude = abs(value)
            magnitudes_min, magnitudes_max = min(magnitudes_min, magnitude), max(magnitudes_max, magnitude)
        for side in (row["lower"], row["upper"]):
            if side is not None and side != 0:
                rhs_values.append(abs(side))
    objective = [abs(variable["objective"]) for variable in variables if variable["objective"] != 0]
    n_vars, n_rows = len(variables), len(rows)
    nonzeros = sum(lengths)
    kinds = [variable["type"] for variable in variables]
    unbounded = sum(1 for variable in variables if variable["type"] != "BINARY" and variable["upper"] is None)
    free = sum(1 for variable in variables if variable["lower"] is None and variable["upper"] is None)
    return {
        "sense": snapshot.get("sense"),
        "sizes": {"variables": n_vars, "constraints": n_rows, "nonzeros": nonzeros,
                  "density": nonzeros / (n_vars * n_rows) if n_vars and n_rows else 0.0},
        "variable_types": {"binary": kinds.count("BINARY"), "integer": kinds.count("INTEGER"),
                           "continuous": kinds.count("CONTINUOUS"), "free": free, "unbounded_above": unbounded},
        "constraint_classes": classes,
        "equality_rows": equalities,
        "row_length": {"mean": nonzeros / n_rows if n_rows else 0.0, "max": max(lengths, default=0)},
        "column_degree": {"mean": nonzeros / n_vars if n_vars else 0.0, "max": max(degree.values(), default=0),
                          "unused_variables": n_vars - len(degree)},
        "coefficients": {"min_abs": magnitudes_min if magnitudes_max else 0.0, "max_abs": magnitudes_max,
                         "log10_range": _log10(magnitudes_max / magnitudes_min) if magnitudes_max else 0.0},
        "objective": {"nonzeros": len(objective), "log10_range": _log10(max(objective) / min(objective)) if objective else 0.0},
        "rhs": {"log10_range": _log10(max(rhs_values) / min(rhs_values)) if rhs_values else 0.0},
        "classification": "MIPLIB-style rules approximated by OPTLIB; not SCIP's classifier",
    }


def _distribution(counts: dict[str, int]) -> dict[str, float]:
    total = sum(counts.values())
    return {key: value / total for key, value in counts.items()} if total else {key: 0.0 for key in counts}


def _total_variation(left: dict[str, float], right: dict[str, float]) -> float:
    return 0.5 * sum(abs(left.get(key, 0.0) - right.get(key, 0.0)) for key in set(left) | set(right))


def fidelity(reference: dict, generated: list[dict]) -> dict:
    """Compare structural statistics of generated instances with an original instance."""
    if not generated:
        return {"status": "not_available", "reason": "No generated instances"}

    def mean(path):
        values = []
        for item in generated:
            value = item
            for key in path:
                value = value[key]
            values.append(value)
        return statistics.fmean(values)

    ref_classes = _distribution(reference["constraint_classes"])
    gen_classes = _distribution({name: mean(("constraint_classes", name)) for name in CLASSES})
    kinds = ("binary", "integer", "continuous")
    ref_types = _distribution({kind: reference["variable_types"][kind] for kind in kinds})
    gen_types = _distribution({kind: mean(("variable_types", kind)) for kind in kinds})
    ref_eq = reference["equality_rows"] / max(1, reference["sizes"]["constraints"])
    gen_eq = statistics.fmean(item["equality_rows"] / max(1, item["sizes"]["constraints"]) for item in generated)

    def log_ratio(a, b):
        return abs(math.log10(a / b)) if a > 0 and b > 0 else 1.0

    components = {
        "constraint_class_tv": _total_variation(ref_classes, gen_classes),
        "variable_type_tv": _total_variation(ref_types, gen_types),
        "equality_fraction_difference": abs(ref_eq - gen_eq),
        "density_log_ratio": min(1.0, log_ratio(mean(("sizes", "density")), reference["sizes"]["density"]) / 2),
        "coefficient_range_difference": min(1.0, abs(mean(("coefficients", "log10_range")) - reference["coefficients"]["log10_range"]) / 6),
        "row_length_log_ratio": min(1.0, log_ratio(mean(("row_length", "mean")), reference["row_length"]["mean"])),
    }
    score = 1 - statistics.fmean(components.values())
    present = {name for name, share in ref_classes.items() if share >= 0.01}
    produced = {name for name, share in gen_classes.items() if share >= 0.01}
    return {
        "status": "computed", "structure_score": round(score, 4),
        "label": "close" if score >= 0.85 else "similar" if score >= 0.65 else "different",
        "components": {key: round(value, 4) for key, value in components.items()},
        "size_ratio": {key: round(mean(("sizes", key)) / reference["sizes"][key], 4) if reference["sizes"][key] else None
                       for key in ("variables", "constraints", "nonzeros")},
        "reference_classes": {k: round(v, 4) for k, v in ref_classes.items() if v},
        "generated_classes": {k: round(v, 4) for k, v in gen_classes.items() if v},
        "missing_classes": sorted(present - produced), "additional_classes": sorted(produced - present),
        "scope": "Heuristic comparison of structural statistics. Similar statistics do not prove the same formulation; size differences reflect the chosen profile.",
    }


PATTERN_LEVELS = 4


def pattern_level(count: int, peak: int, levels: int = PATTERN_LEVELS) -> int:
    """A cell's shade, 1 to ``levels``, on a logarithmic scale up to the fullest cell (0 for an empty cell)."""
    return 0 if not count else 1 + min(levels - 1, int(math.log1p(count) / math.log1p(peak) * levels))


def nonzero_pattern(rows: int, columns: int, entries, grid_columns: int = 64, grid_rows: tuple[int, int] = (8, 64),
                    density: bool = False) -> dict:
    """The binned nonzero pattern of a constraint matrix: ``entries`` yields (row, column) positions; the grid keeps
    the matrix's aspect within ``grid_rows`` and stores each cell's shade (``pattern_level``) as one digit, row by row.
    With ``density``, a cell is shaded by its nonzeros over the positions it covers, so that a dense matrix binned into
    cells of one and two rows or columns comes out even."""
    width = max(1, min(grid_columns, columns))
    height = max(1, min(rows, max(grid_rows[0], min(grid_rows[1], round(width * rows / max(columns, 1))))))
    counts = [0] * (width * height)
    nonzeros = 0
    for row, column in entries:
        counts[row * height // rows * width + column * width // columns] += 1
        nonzeros += 1
    if density:
        tall, wide = [0] * height, [0] * width
        for row in range(rows):
            tall[row * height // rows] += 1
        for column in range(columns):
            wide[column * width // columns] += 1
        counts = [count / (tall[index // width] * wide[index % width]) for index, count in enumerate(counts)]
    peak = max(counts, default=0)
    return {"rows": rows, "columns": columns, "nonzeros": nonzeros, "gridRows": height, "gridColumns": width,
            "cells": "".join(str(pattern_level(count, peak)) for count in counts)}


def row_sense(row: dict) -> str:
    """=, <=, >=, range or free: the sense of a row ``lower <= a x <= upper``."""
    lower, upper = row["lower"], row["upper"]
    if lower is not None and upper is not None:
        return "=" if abs(lower - upper) <= 1e-9 * max(1.0, abs(lower)) else "range"
    return "<=" if upper is not None else ">=" if lower is not None else "free"


def variable_kind(variable: dict) -> str:
    """A variable's type and whether it has an objective coefficient: binary, continuous without objective, ..."""
    return f"{variable['type'].lower()}{'' if variable['objective'] else ' without objective'}"


def grouped_pattern(variables: list[dict], rows: list[dict], total_rows: int | None = None,
                    quadratic: list[tuple[str, str]] | None = None) -> dict:
    """The binned nonzero pattern (``nonzero_pattern``) with rows and columns grouped by kind, so that two models of
    one structure look alike whatever order their names or their builder give them. Columns are grouped by
    ``variable_kind``; rows by MIPLIB-style class, sense and the kinds of the variables they hold. Within its group a
    row follows its first column, and a column the first row that holds it. ``rows`` may be a sample of every k-th
    row of ``total_rows``: each then stands at k times its rank. With the (name_i, name_j) pairs of a QP's quadratic
    objective terms, the pattern also holds ``quadratic``, Q's pattern in the same column order
    (``quadratic_pattern``)."""
    types = {variable["name"]: variable["type"] for variable in variables}
    kind = {variable["name"]: variable_kind(variable) for variable in variables}
    position = {variable["name"]: place for place, variable in
                enumerate(sorted(variables, key=lambda item: kind[item["name"]]))}

    def ordered(items: list[dict]) -> list[dict]:
        def key(row):
            held = sorted({kind[name] for name in row["coefficients"]})
            return (classify_row(row, types), row_sense(row), held,
                    min((position[name] for name in row["coefficients"]), default=0))
        return sorted(items, key=key)

    rows = ordered(rows)
    first = {}
    for rank, row in enumerate(rows):
        for name in row["coefficients"]:
            first.setdefault(name, rank)
    position = {variable["name"]: place for place, variable in
                enumerate(sorted(variables, key=lambda item: (kind[item["name"]], first.get(item["name"], len(rows)))))}
    rows = ordered(rows)
    total = max(total_rows or len(rows), 1)
    stride = total / max(len(rows), 1)
    entries = ((min(total - 1, int(rank * stride)), position[name]) for rank, row in enumerate(rows)
               for name in row["coefficients"])
    found = nonzero_pattern(total, max(1, len(variables)), entries)
    return {**found, "quadratic": quadratic_pattern(position, quadratic)} if quadratic is not None else found


def sdp_pattern(standard: dict) -> dict:
    """The binned nonzero patterns of an SDP's data (``formats.sdp_standard``) over the entries of its block-diagonal
    matrix variable, the blocks in order (the scalars' diagonal block last): the constraint matrices A_1 to A_m together
    (each nonzero counted once per matrix that holds it, and a cell shaded by its count over the entries it covers),
    with the objective matrix C's pattern as ``objective`` and the blocks' sizes as ``blocks``. Each entry is drawn on
    both sides of the diagonal; ``nonzeros`` counts the entries on and above it, as the SDPA file lists them."""
    sizes = [abs(size) for size in standard["blocks"]]
    offsets = [sum(sizes[:index]) for index in range(len(sizes))]
    size = max(1, sum(sizes))

    def drawn(lines: list) -> dict:
        entries = []
        for _, block, i, j in lines:
            row, column = offsets[block - 1] + i - 1, offsets[block - 1] + j - 1
            entries += [(row, column)] if row == column else [(row, column), (column, row)]
        return {**nonzero_pattern(size, size, entries, density=True), "nonzeros": len(lines)}

    objective = [line[:4] for line in standard["entries"] if line[0] == 0]
    constraints = [line[:4] for line in standard["entries"] if line[0] != 0]
    return {**drawn(constraints), "objective": drawn(objective), "blocks": sizes, "order": "blocks"}


def quadratic_pattern(position: dict[str, int], pairs: list[tuple[str, str]]) -> dict:
    """The binned nonzero pattern of a QP's symmetric objective matrix Q, its rows and columns at the variables'
    ``position``s (the constraint matrix's column order): each pair (name_i, name_j) of a quadratic term is drawn on
    both sides of the diagonal, and ``nonzeros`` counts the entries on and below it, as a QPS file lists them."""
    entries = []
    for first, second in pairs:
        i, j = position[first], position[second]
        entries += [(i, j)] if i == j else [(i, j), (j, i)]
    size = max(1, len(position))
    return {**nonzero_pattern(size, size, entries), "nonzeros": len(pairs)}


QUANTILES = (("min", 0.0), ("p05", 0.05), ("p25", 0.25), ("median", 0.5), ("p75", 0.75), ("p95", 0.95), ("max", 1.0))


def _round(value: float) -> float:
    return float(f"{value:.6g}")


STATISTICS_MAX_NONZEROS = 3_000_000  # the largest original instance whose numbers the orchestrator reads for fitting


def value_summary(values: list[float]) -> dict:
    """How a set of numbers is distributed: count and zero share, then over the nonzero ones the integral and negative
    shares, distinct values, quantiles of the magnitudes and the most common values."""
    count = len(values)
    if not count:
        return {"count": 0}
    nonzero = [value for value in values if value != 0]
    summary = {"count": count, "zero": round(1 - len(nonzero) / count, 4)}
    if not nonzero:
        return summary
    magnitudes = sorted(abs(value) for value in nonzero)
    common: dict[float, int] = {}
    for value in nonzero:
        key = _round(value)
        common[key] = common.get(key, 0) + 1
    last = len(nonzero) - 1
    return {**summary,
            "integral": round(sum(1 for value in nonzero if abs(value - round(value)) <= 1e-9) / len(nonzero), 4),
            "negative": round(sum(1 for value in nonzero if value < 0) / len(nonzero), 4),
            "distinct": len(common),
            "magnitude": {name: _round(magnitudes[min(last, round(share * last))]) for name, share in QUANTILES},
            "most_common": [[value, number] for value, number in sorted(common.items(), key=lambda item: -item[1])[:6]]}


def coefficient_statistics(snapshot: dict, classes: int = 6) -> dict:
    """The numbers of a model, for fitting data distributions to an original instance: objective coefficients, matrix
    coefficients, right-hand sides and finite upper bounds of non-binary variables, and the matrix coefficients and
    right-hand sides of the largest MIPLIB-style row classes with their row lengths. None of an SDP's."""
    if snapshot.get("form") == "sdp":
        return {}
    variables, rows = snapshot["variables"], snapshot["rows"]
    types = {variable["name"]: variable["type"] for variable in variables}
    by_class: dict[str, dict[str, list]] = {}
    matrix, rhs = [], []
    for row in rows:
        group = by_class.setdefault(classify_row(row, types), {"coefficients": [], "rhs": [], "lengths": []})
        values = list(row["coefficients"].values())
        matrix += values
        group["coefficients"] += values
        group["lengths"].append(len(values))
        sides = {side for side in (row["lower"], row["upper"]) if side is not None}
        rhs += sorted(sides)
        group["rhs"] += sorted(sides)
    largest = sorted(by_class.items(), key=lambda item: -len(item[1]["lengths"]))[:classes]
    return {"objective": value_summary([variable["objective"] for variable in variables if variable["objective"]]),
            "matrix": value_summary(matrix), "rhs": value_summary(rhs),
            "upper_bounds": value_summary([variable["upper"] for variable in variables
                                           if variable["type"] != "BINARY" and variable["upper"] is not None]),
            "row_classes": {name: {"rows": len(group["lengths"]),
                                   "row_length": value_summary(group["lengths"]).get("magnitude"),
                                   "coefficients": value_summary(group["coefficients"]), "rhs": value_summary(group["rhs"])}
                            for name, group in largest}}


def coefficient_distance(original: dict, generated: list[dict]) -> dict:
    """How far generated numbers lie from an original instance's, part by part: the mean distance in decades between
    the p05, p25, median, p75 and p95 magnitudes of their nonzero values, and the differences of their zero, integral
    and negative shares."""
    def part(name):
        reference = original.get(name) or {}
        mine = [item.get(name) or {} for item in generated]
        if not reference.get("magnitude") or not all(item.get("magnitude") for item in mine):
            return None
        decades = []
        for key in ("p05", "p25", "median", "p75", "p95"):
            left = reference["magnitude"][key]
            right = statistics.fmean(item["magnitude"][key] for item in mine)
            decades.append(abs(math.log10(max(left, 1e-12)) - math.log10(max(right, 1e-12))))
        return {key: round(abs(reference[key] - statistics.fmean(item[key] for item in mine)), 4)
                for key in ("zero", "integral", "negative")} | {"decades": round(statistics.fmean(decades), 4)}
    return {name: part(name) for name in ("objective", "matrix", "rhs", "upper_bounds")}


def difficulty(audit: dict, time_limit: float, policy: dict | None = None) -> dict:
    """Tier one solve relative to its budget: trivial, easy, medium, hard or unsolved."""
    policy = {**DEFAULT_DIFFICULTY, **(policy or {})}
    if audit.get("solver_status") in (None, "not_run"):
        tier = "not_solved"
    elif not audit.get("has_incumbent"):
        tier = "unsolved"
    elif audit.get("optimality_proven") or audit.get("solver_status") == "optimal":
        seconds, nodes = float(audit.get("solve_seconds") or 0.0), int(audit.get("nodes") or 0)
        # A model without integer variables (a QP) is solved without branching: only its time counts.
        branching = audit.get("integer_variables") != 0
        if seconds < policy["trivial_seconds"] or (branching and nodes <= 1 and seconds < policy["easy_seconds"]):
            tier = "trivial"
        elif seconds < policy["easy_seconds"]:
            tier = "easy"
        else:
            tier = "medium"
    else:
        tier = "hard"
    return {"tier": tier, "time_limit": time_limit, "solve_seconds": audit.get("solve_seconds"),
            "nodes": audit.get("nodes"), "root_gap": audit.get("root_gap"), "gap": audit.get("gap"),
            "integrality_gap": (audit.get("lp_relaxation") or {}).get("integrality_gap"),
            "presolve": audit.get("presolve"), "thresholds": policy,
            "solver": (audit.get("solver") or {}).get("name", "scip"),
            "scope": f"Relative to {(audit.get('solver') or {}).get('name', 'scip')} with one thread and the configured time limit on this machine"}


def usefulness(tiers: list[str], policy: dict | None = None) -> dict:
    """Summarize whether a batch is informative for solver evaluation."""
    policy = {"policy": "report", "max_trivial_fraction": 0.5, **(policy or {})}
    solved = [tier for tier in tiers if tier != "not_solved"]
    counts = {tier: tiers.count(tier) for tier in TIERS if tier in tiers}
    trivial = solved.count("trivial") / len(solved) if solved else 0.0
    flagged = bool(solved) and trivial > policy["max_trivial_fraction"]
    status = "passed" if not flagged else ("failed" if policy["policy"] == "require_nontrivial" else "flagged")
    reason = None
    if flagged:
        reason = (f"{trivial:.0%} of solved instances are trivial for the solver (optimal at the root or within "
                  "the trivial threshold). Calibrate a larger or harder profile with `python -m instance_factory calibrate`.")
    return {"status": status, "policy": policy["policy"], "tiers": counts, "trivial_fraction": round(trivial, 4),
            "max_trivial_fraction": policy["max_trivial_fraction"], "reason": reason}


def trivial_feedback(instances: list[dict], summary: dict, limit: int = 6) -> str:
    """What a data-recipe repair learns from a batch that is too easy: the share of trivial instances and, for each
    instance, its solve time, nodes, presolve reductions and the gap between the LP relaxation and the optimum."""
    lines = []
    for item in instances[:limit]:
        manifest = item.get("manifest") or {}
        found = manifest.get("difficulty") or {}
        presolve = found.get("presolve") or {}

        def share(key: str) -> str:
            value = presolve.get(key)
            return f"{value:.0%}" if isinstance(value, (int, float)) else "unknown"

        gap = found.get("integrality_gap")
        lines.append(f"seed {manifest.get('seed', item.get('seed'))}: {found.get('tier')}, "
                     f"{found.get('solve_seconds')} s, {found.get('nodes')} nodes, presolve removed "
                     f"{share('variables_removed_fraction')} of the variables and {share('constraints_removed_fraction')} "
                     f"of the constraints, LP relaxation gap "
                     + (f"{gap:.2%}" if isinstance(gap, (int, float)) else "unknown"))
    return (f"{summary.get('trivial_fraction', 0):.0%} of the solved instances are trivial for the solver (optimal at "
            f"the root or within {DEFAULT_DIFFICULTY['trivial_seconds']:g} s). Measured at the validation profiles: "
            + "; ".join(lines) + ".")


def _pattern(snapshot: dict) -> str:
    hasher = hashlib.sha256()
    for variable in snapshot["variables"]:
        hasher.update(f"v|{variable['name']}|{variable['type']}\n".encode())
    for row in snapshot["rows"]:
        hasher.update(f"r|{row['name']}|{row['lower'] is None}|{row['upper'] is None}|{','.join(sorted(row['coefficients']))}\n".encode())
    return hasher.hexdigest()


def _relative(a, b) -> float:
    if a is None or b is None:
        return 0.0 if a is b else 1.0
    return abs(a - b) / max(abs(a), abs(b), 1e-12) if a != b else 0.0


def _value_change(left: dict, right: dict, sample: int = 20000) -> float:
    """Mean relative change over objective, bounds, sides and a deterministic sample of coefficients."""
    changes = []
    for a, b in zip(left["variables"], right["variables"]):
        changes.extend((_relative(a["objective"], b["objective"]), _relative(a["lower"], b["lower"]), _relative(a["upper"], b["upper"])))
    for a, b in zip(left["rows"], right["rows"]):
        changes.extend((_relative(a["lower"], b["lower"]), _relative(a["upper"], b["upper"])))
    entries = [(index, name) for index, row in enumerate(left["rows"]) for name in row["coefficients"]]
    if len(entries) > sample:
        entries = random.Random(0).sample(entries, sample)
    changes.extend(_relative(left["rows"][index]["coefficients"][name], right["rows"][index]["coefficients"][name])
                   for index, name in entries)
    return statistics.fmean(changes) if changes else 0.0


def _cv(values: list[float]) -> float | None:
    values = [float(value) for value in values if value is not None]
    if len(values) < 2:
        return None
    mean = statistics.fmean(values)
    return round(statistics.pstdev(values) / abs(mean), 4) if mean else None


def diversity(snapshots: list[dict], audits: list[dict], *, near_duplicate: float = 0.01) -> dict:
    """Pairwise variation within one batch: data changes, structure changes and solver behavior (an SDP batch: its
    solver behavior)."""
    if any(snapshot.get("form") == "sdp" for snapshot in snapshots):
        return {"status": "ok" if len(snapshots) > 1 else "single_instance", "instances": len(snapshots),
                "objective_cv": _cv([audit.get("objective") for audit in audits]),
                "solve_seconds_cv": _cv([audit.get("solve_seconds") for audit in audits])}
    patterns = [_pattern(snapshot) for snapshot in snapshots]
    pairs = []
    for i in range(len(snapshots)):
        for j in range(i + 1, len(snapshots)):
            if patterns[i] == patterns[j]:
                change = _value_change(snapshots[i], snapshots[j])
                pairs.append({"pair": [i, j], "same_structure": True, "value_change": round(change, 6),
                              "near_duplicate": change < near_duplicate})
            else:
                pairs.append({"pair": [i, j], "same_structure": False, "value_change": None, "near_duplicate": False})
    duplicates = [pair["pair"] for pair in pairs if pair["near_duplicate"]]
    changes = [pair["value_change"] for pair in pairs if pair["value_change"] is not None]
    return {"status": "near_duplicates" if duplicates else ("ok" if pairs else "single_instance"),
            "instances": len(snapshots), "distinct_structures": len(set(patterns)),
            "min_value_change": round(min(changes), 6) if changes else None,
            "mean_value_change": round(statistics.fmean(changes), 6) if changes else None,
            "near_duplicate_pairs": duplicates, "near_duplicate_threshold": near_duplicate,
            "objective_cv": _cv([audit.get("objective") for audit in audits]),
            "solve_seconds_cv": _cv([audit.get("solve_seconds") for audit in audits]),
            "nodes_cv": _cv([audit.get("nodes") for audit in audits]),
            "scope": "Mean relative change of objective, bounds, row sides and sampled coefficients between same-structure instances"}
