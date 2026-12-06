"""Solver-free MPS reader for structural comparison.

Produces the same snapshot shape as ``generic_validation.extract_model`` so
features can be computed for an original MIPLIB instance and for generated
instances by one implementation. It reads free-format MPS (names without
spaces), including gzip files, integer markers, RANGES and the common bound
types. Semicontinuous and other special bounds are rejected.
"""
from __future__ import annotations

import gzip
import math
from pathlib import Path

DEFAULT_MAX_NONZEROS = 3_000_000
INF = math.inf


def _open(path: Path):
    path = Path(path)
    return gzip.open(path, "rt", encoding="ascii", errors="replace") if path.suffix == ".gz" else path.open("r", encoding="ascii", errors="replace")


def dimensions(path: Path) -> dict:
    """Variable, integer-variable, constraint and nonzero counts from one streaming pass.

    Builds no model, so it is cheap enough to run in the orchestrator (to tell the
    specification how large the reference instance is). Integer columns come from markers
    and from BV/LI/UI bounds.
    """
    objective, section, last, integer_block = None, None, None, False
    counts = {"variables": 0, "integer_variables": 0, "constraints": 0, "nonzeros": 0}
    integers = set()
    with _open(path) as handle:
        for raw in handle:
            if not raw.strip() or raw.startswith("*"):
                continue
            if not raw[0].isspace():
                section = raw.split()[0].upper()
                if section == "ENDATA":
                    break
                continue
            fields = raw.split()
            if section == "BOUNDS" and len(fields) >= 3 and fields[0].upper() in {"BV", "LI", "UI"}:
                integers.add(fields[2])
            elif section == "ROWS" and len(fields) >= 2:
                if fields[0].upper() != "N":
                    counts["constraints"] += 1
                elif objective is None:
                    objective = fields[1]
            elif section == "COLUMNS" and fields:
                if len(fields) >= 3 and fields[1].strip("'").upper() == "MARKER":
                    marker = fields[2].strip("'").upper()
                    integer_block = marker == "INTORG" if marker in {"INTORG", "INTEND"} else integer_block
                    continue
                if fields[0] != last:
                    last = fields[0]
                    counts["variables"] += 1
                    if integer_block:
                        integers.add(last)
                counts["nonzeros"] += sum(1 for row, value in zip(fields[1::2], fields[2::2])
                                          if row != objective and float(value) != 0)
    counts["integer_variables"] = len(integers)
    return counts


def read_mps(path: Path, *, max_nonzeros: int = DEFAULT_MAX_NONZEROS) -> dict:
    sense = "minimize"
    objective_name = None
    row_kind: dict[str, str] = {}
    row_order: list[str] = []
    coefficients: dict[str, dict[str, float]] = {}
    rhs: dict[str, float] = {}
    ranges: dict[str, float] = {}
    columns: dict[str, dict] = {}
    integer_block = False
    nonzeros = 0
    offset = 0.0
    section = None
    with _open(path) as handle:
        for raw in handle:
            if not raw.strip() or raw.startswith("*"):
                continue
            if not raw[0].isspace():
                fields = raw.split()
                section = fields[0].upper()
                if section == "OBJSENSE" and len(fields) > 1:
                    sense = "maximize" if fields[1].upper().startswith("MAX") else "minimize"
                if section == "ENDATA":
                    break
                continue
            fields = raw.split()
            if section == "OBJSENSE":
                sense = "maximize" if fields[0].upper().startswith("MAX") else "minimize"
            elif section == "ROWS":
                kind, name = fields[0].upper(), fields[1]
                if kind == "N":
                    if objective_name is None:
                        objective_name = name
                    else:
                        row_kind[name] = "FREE"
                    continue
                if kind not in {"E", "L", "G"}:
                    raise ValueError(f"Unsupported MPS row type {kind}")
                row_kind[name] = kind
                row_order.append(name)
                coefficients[name] = {}
            elif section == "COLUMNS":
                if len(fields) >= 3 and fields[1].strip("'").upper() == "MARKER":
                    marker = fields[2].strip("'").upper()
                    integer_block = marker == "INTORG" if marker in {"INTORG", "INTEND"} else integer_block
                    continue
                column = columns.setdefault(fields[0], {"name": fields[0], "integer": integer_block, "objective": 0.0,
                                                        "lower": None, "upper": None, "binary": False})
                for row, value in zip(fields[1::2], fields[2::2]):
                    number = float(value)
                    if row == objective_name:
                        column["objective"] = number
                    elif row in coefficients and number != 0:
                        coefficients[row][fields[0]] = number
                        nonzeros += 1
                        if nonzeros > max_nonzeros:
                            raise ValueError(f"MPS file exceeds {max_nonzeros} nonzeros")
            elif section in {"RHS", "RANGES"}:
                pairs = fields[1:] if len(fields) % 2 else fields
                for row, value in zip(pairs[0::2], pairs[1::2]):
                    if section == "RHS" and row == objective_name:
                        offset = -float(value)
                    elif row in coefficients:
                        (rhs if section == "RHS" else ranges)[row] = float(value)
            elif section == "BOUNDS":
                kind = fields[0].upper()
                valued = kind in {"UP", "LO", "FX", "LI", "UI", "SC"}
                if valued:
                    name, value = (fields[2], float(fields[3])) if len(fields) >= 4 else (fields[1], float(fields[2]))
                else:
                    name, value = (fields[2] if len(fields) >= 3 else fields[1]), None
                if kind == "SC":
                    raise ValueError("Semicontinuous bounds are not supported")
                column = columns.setdefault(name, {"name": name, "integer": False, "objective": 0.0,
                                                   "lower": None, "upper": None, "binary": False})
                if kind in {"UP", "UI"}:
                    column["upper"] = value
                    if value < 0 and column["lower"] is None:
                        column["lower"] = -INF
                elif kind in {"LO", "LI"}:
                    column["lower"] = value
                elif kind == "FX":
                    column["lower"] = column["upper"] = value
                elif kind == "FR":
                    column["lower"], column["upper"] = -INF, INF
                elif kind == "MI":
                    column["lower"] = -INF
                elif kind == "PL":
                    column["upper"] = INF
                elif kind == "BV":
                    column.update(integer=True, binary=True, lower=0.0, upper=1.0)
                if kind in {"LI", "UI"}:
                    column["integer"] = True
    variables = []
    for column in columns.values():
        lower = 0.0 if column["lower"] is None else column["lower"]
        upper = INF if column["upper"] is None else column["upper"]
        if column["integer"] and column["lower"] is None and column["upper"] is None:
            upper = 1.0  # SCIP and MIPLIB convention: an unbounded marker integer is binary.
        if column["integer"]:
            kind = "BINARY" if column["binary"] or (lower >= 0 and upper <= 1) else "INTEGER"
        else:
            kind = "CONTINUOUS"
        variables.append({"name": column["name"], "type": kind,
                          "lower": None if math.isinf(lower) else lower,
                          "upper": None if math.isinf(upper) else upper,
                          "objective": column["objective"]})
    rows = []
    for name in row_order:
        kind, value, span = row_kind[name], rhs.get(name, 0.0), ranges.get(name)
        if kind == "E":
            lower = upper = value
            if span is not None:
                lower, upper = (value, value + abs(span)) if span > 0 else (value - abs(span), value)
        elif kind == "L":
            lower, upper = (value - abs(span) if span is not None else None), value
        else:
            lower, upper = value, (value + abs(span) if span is not None else None)
        rows.append({"name": name, "lower": lower, "upper": upper, "coefficients": coefficients[name]})
    return {"schema_version": 1, "sense": sense, "objective_offset": offset,
            "variables": sorted(variables, key=lambda item: item["name"]),
            "rows": sorted(rows, key=lambda row: row["name"]),
            "dimensions": {"variables": len(variables), "constraints": len(rows), "nonzeros": nonzeros,
                           "integer_variables": sum(v["type"] != "CONTINUOUS" for v in variables)}}
