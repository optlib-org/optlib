"""A problem no retrieved source defines, defined by the structure of its original instance (level Imitation).

Without a source that states the problem, the MIPLIB instance itself is the only record of it. ``structure`` reads the
instance: its variables fall into groups by name stem, type and whether they carry an objective coefficient, its rows
into groups by name stem, MIPLIB-style class (``features.classify_row``), sense and the variable groups they touch.
Each group keeps its count, the index ranges its names carry, its row lengths, the entries per touched variable group
and the values its numbers take. ``definition`` turns that into the problem definition the model works from, and
``block`` shows it in prompts.

The generated instances must have the same structure at any size: ``profile`` reduces a model to the shares of its
variable kinds and row kinds, which do not depend on names or size, and ``compare`` checks a generated default instance
against the original's profile within TOLERANCE (their total variation distance) and ROW_LENGTH (the ratio of mean row
lengths). The size itself is matched by the reference fit, which moves the size defaults to the original's size.
"""
from __future__ import annotations

import collections
import math
import re
import statistics

from . import features

MAX_GROUPS = 14  # groups of each side shown; the smallest beyond are merged into one
DISTINCT = 4  # a group's values are listed when it takes at most this many, else their range
TOLERANCE = {"rows": 0.15, "variables": 0.10}  # total variation distance of the kind shares
ROW_LENGTH = 1.5  # the largest ratio of mean row lengths
RELATION = "instance"
STEM = re.compile(r"^[A-Za-z]+")


def _stem(name: str) -> str:
    found = STEM.match(name)
    return found.group(0) if found else name[:1]


def _indices(name: str) -> list[int]:
    return [int(part) for part in re.findall(r"\d+", name[len(_stem(name)):])]


_sense = features.row_sense
_kind = features.variable_kind


def _number(value: float):
    return int(value) if float(value).is_integer() and abs(value) < 1e15 else round(value, 6)


def _values(values: list[float]) -> dict:
    """The values a group's numbers take: the distinct ones when few, else their range and median."""
    if not values:
        return {}
    distinct = sorted(set(values))
    if len(distinct) <= DISTINCT:
        return {"values": [_number(value) for value in distinct]}
    return {"min": _number(distinct[0]), "median": _number(statistics.median(values)), "max": _number(distinct[-1])}


def _index_ranges(names: list[str]) -> list[list[int]] | None:
    """The range of each index the names of a group carry, when they all carry the same number of indices."""
    parsed = [_indices(name) for name in names]
    arity = {len(item) for item in parsed}
    if len(arity) != 1 or not next(iter(arity)):
        return None
    return [[min(item[k] for item in parsed), max(item[k] for item in parsed)] for k in range(next(iter(arity)))]


def _merge(groups: dict, limit: int = MAX_GROUPS) -> list[tuple]:
    ordered = sorted(groups.items(), key=lambda item: -len(item[1]))
    if len(ordered) <= limit:
        return ordered
    rest = [member for _, members in ordered[limit - 1:] for member in members]
    return ordered[:limit - 1] + [(("other",), rest)]


def structure(snapshot: dict) -> dict:
    """The groups of variables and rows of an instance (a ``mps.read_mps`` or ``extract_model`` snapshot)."""
    variables, rows = snapshot["variables"], snapshot["rows"]
    types = {variable["name"]: variable["type"] for variable in variables}
    by_variable: dict[tuple, list[dict]] = collections.defaultdict(list)
    for variable in variables:
        by_variable[(_stem(variable["name"]), variable["type"], bool(variable["objective"]))].append(variable)
    variable_groups, group_of = [], {}
    for number, (key, members) in enumerate(_merge(by_variable), 1):
        label = f"V{number}"
        for variable in members:
            group_of[variable["name"]] = label
        kinds = collections.Counter(variable["type"].lower() for variable in members)
        variable_groups.append({
            "group": label, "name_stem": key[0], "count": len(members),
            "type": "/".join(sorted(kinds)) if len(kinds) > 1 else next(iter(kinds)),
            "index_ranges": _index_ranges([variable["name"] for variable in members]),
            "lower": _values([variable["lower"] for variable in members if variable["lower"] is not None]),
            "upper": _values([variable["upper"] for variable in members if variable["upper"] is not None]),
            "objective": _values([variable["objective"] for variable in members]),
        })
    by_row: dict[tuple, list[dict]] = collections.defaultdict(list)
    for row in rows:
        touched = tuple(sorted({group_of.get(name, "?") for name in row["coefficients"]}))
        by_row[(_stem(row["name"]), features.classify_row(row, types), _sense(row), touched)].append(row)
    degree = collections.Counter(name for row in rows for name in row["coefficients"])
    for group in variable_groups:
        members = [name for name, label in group_of.items() if label == group["group"]]
        group["rows_per_variable"] = _values([degree.get(name, 0) for name in members])
    row_groups = []
    for number, (key, members) in enumerate(_merge(by_row), 1):
        touched = key[3] if len(key) > 3 else sorted({group_of.get(name, "?") for row in members
                                                      for name in row["coefficients"]})
        per_group = collections.defaultdict(list)
        for row in members:
            counts = collections.Counter(group_of.get(name, "?") for name in row["coefficients"])
            for label in touched:
                per_group[label].append(counts.get(label, 0))
        coefficients = [value for row in members for value in row["coefficients"].values()]
        sides = [side for row in members for side in (row["lower"], row["upper"]) if side is not None]
        row_groups.append({
            "group": f"R{number}", "name_stem": key[0], "count": len(members),
            "class": key[1] if len(key) > 1 else "mixed", "sense": key[2] if len(key) > 2 else "mixed",
            "index_ranges": _index_ranges([row["name"] for row in members]),
            "length": _values([len(row["coefficients"]) for row in members]),
            "entries_per_variable_group": {label: _values(values) for label, values in sorted(per_group.items())},
            "coefficients": _values(coefficients), "right_hand_side": _values(sides),
        })
    nonzeros = sum(len(row["coefficients"]) for row in rows)
    return {"sense": snapshot.get("sense") or "minimize",
            "sizes": {"variables": len(variables), "constraints": len(rows), "nonzeros": nonzeros},
            "variable_groups": variable_groups, "row_groups": row_groups, "profile": profile(snapshot)}


def profile(snapshot: dict) -> dict:
    """The shares of an instance's variable kinds and row kinds (class, sense and the kinds of variables a row
    touches) and its mean row length: what its structure is, whatever its names and size."""
    variables, rows = snapshot["variables"], snapshot["rows"]
    types = {variable["name"]: variable["type"] for variable in variables}
    kind_of = {variable["name"]: _kind(variable) for variable in variables}
    variable_kinds = collections.Counter(kind_of.values())
    row_kinds = collections.Counter(
        f"{features.classify_row(row, types)} ({_sense(row)}) on {' + '.join(sorted({kind_of.get(name, '?') for name in row['coefficients']})) or 'nothing'}"
        for row in rows)

    def shares(counts):
        total = sum(counts.values()) or 1
        return {key: round(value / total, 4) for key, value in counts.most_common()}

    nonzeros = sum(len(row["coefficients"]) for row in rows)
    return {"variables": shares(variable_kinds), "rows": shares(row_kinds),
            "mean_row_length": round(nonzeros / len(rows), 3) if rows else 0.0}


def _distance(left: dict, right: dict) -> float:
    return 0.5 * sum(abs(left.get(key, 0.0) - right.get(key, 0.0)) for key in set(left) | set(right))


def compare(target: dict, snapshot: dict) -> dict:
    """Whether a generated instance has the original's structure (``profile``): its shares of variable and row kinds
    within TOLERANCE and its mean row length within a factor ROW_LENGTH; with the differences the repair must close."""
    built = profile(snapshot)
    distances = {side: round(_distance(target[side], built[side]), 4) for side in ("variables", "rows")}
    ratio = (built["mean_row_length"] / target["mean_row_length"]
             if target["mean_row_length"] and built["mean_row_length"] else math.inf)
    differences = []
    for side, noun in (("variables", "variables"), ("rows", "rows")):
        for key in sorted(set(target[side]) | set(built[side]),
                          key=lambda item: -abs(target[side].get(item, 0) - built[side].get(item, 0))):
            want, have = target[side].get(key, 0.0), built[side].get(key, 0.0)
            if abs(want - have) >= 0.02:
                differences.append(f"{noun} {key}: {want:.1%} in the original, {have:.1%} in the generated instance")
    matched = (distances["variables"] <= TOLERANCE["variables"] and distances["rows"] <= TOLERANCE["rows"]
               and 1 / ROW_LENGTH <= ratio <= ROW_LENGTH)
    return {"status": "matched" if matched else "different", "distances": distances,
            "mean_row_length": {"original": target["mean_row_length"], "generated": built["mean_row_length"]},
            "differences": differences[:12]}


def describe(comparison: dict) -> str:
    """The failure message of a generated instance whose structure differs from the original's."""
    lengths = comparison["mean_row_length"]
    return ("The generated default instance does not have the structure of the original instance, which defines this "
            "problem: " + "; ".join(comparison["differences"] or ["the shares of its kinds differ"])
            + f"; mean row length {lengths['generated']} against {lengths['original']}. Build every variable group and "
            "row group of the PROBLEM DEFINITION's structure with its kind, its row lengths and the entries it has per "
            "variable group, in the original's proportions, and nothing the structure does not have.")


def definition(task: dict, reference: dict, found: dict, missing: str = "") -> dict:
    """The problem definition of a problem no retrieved source defines: the original instance's structure."""
    name = reference.get("name") or task.get("miplib_instance") or "the instance"
    sizes = found["sizes"]
    requirements = [{"statement": f"Variable group {group['group']}: {group['count']} {group['type']} variables"
                                  + (f" named {group['name_stem']}..." if group["name_stem"] not in ("other",) else ""),
                     "structure": group} for group in found["variable_groups"]]
    requirements += [{"statement": f"Row group {group['group']}: {group['count']} {group['class']} rows ({group['sense']}) "
                                   f"over {', '.join(group['entries_per_variable_group']) or 'no variables'}",
                      "structure": group} for group in found["row_groups"]]
    return {
        "ready": True, "source": f"https://miplib.zib.de/instance_details_{name}.html", "relation": RELATION,
        "citation": {"title": f"MIPLIB 2017 instance {name}", "authors": [], "year": None},
        "problem": (f"No retrieved source defines the problem behind {name}; its own structure defines it. "
                    f"{task.get('title') or name}: generate instances with the structure of {name}, "
                    f"{sizes['variables']} variables, {sizes['constraints']} rows and {sizes['nonzeros']} nonzeros "
                    "at the original's size."),
        "missing": missing, "data": {}, "solution": {}, "requirements": requirements,
        "objective": {"sense": found["sense"],
                      "statement": "The objective coefficients of each variable group take the values its structure "
                                   "states."},
        "structure": {key: found[key] for key in ("sizes", "variable_groups", "row_groups")},
        "profile": found["profile"],
    }


def is_imitation(problem_definition) -> bool:
    return isinstance(problem_definition, dict) and problem_definition.get("relation") == RELATION


def block(problem_definition: dict) -> str:
    """The definition for a prompt."""
    import json

    shown = {key: problem_definition.get(key) for key in ("source", "problem", "objective", "structure")}
    return ("\nPROBLEM DEFINITION (no retrieved source states this problem, so the original instance's structure "
            "defines it: the model has a counterpart of every variable group and every row group below, with the "
            "same type, class and sense, each row touching the same variable groups with about as many entries of "
            "each, and no group the structure does not have; generate_data draws the numbers (objective "
            "coefficients, bounds, coefficients, right-hand sides) from the values each group takes, at the "
            "defaults; a number that grows with the size (a capacity that holds more items, a big-M over a longer "
            "horizon) grows past them at larger sizes, and a parameter that sets a number (how tight a capacity is) "
            "moves it away from them at values other than its default; name_stem and "
            "index_ranges show how the original indexes each group, which suggests the sets behind it; the task names "
            "what the instance models, and the model's entities follow that reading where the structure allows it. "
            "The counts and row lengths follow from the size parameters and the data: in about the original's "
            "proportions, and about the original's counts at the defaults; at another size a row may hold fewer "
            "entries than any original row of its group (a station that receives one item) and stays that group's "
            "row. The harness measures them on every "
            "generated instance against the original, so a review judges which groups the model builds and how, "
            "never whether a count at some size equals the original's. The groups are this problem's constraints: "
            "building them is never a row added to reproduce the original instance):\n"
            + json.dumps(shown, ensure_ascii=False))


def level(problem_definition: dict) -> dict:
    """The level of an entry defined by its instance's structure, and its reason."""
    name = problem_definition.get("citation", {}).get("title", "").replace("MIPLIB 2017 instance ", "") or "the instance"
    missing = str(problem_definition.get("missing") or "").strip().rstrip(".")[:500]
    lead = (missing if missing.lower().startswith(("no retrieved", "no known", "no available"))
            else f"No available source defines the problem behind {name}" + (f": {missing}" if missing else ""))
    return {"level": 3, "reason": lead + ". Instances copy the structure of the original, with its groups of variables "
                                         "and rows in the same proportions, and their objects follow that instance, "
                                         "since no source states the conditions they must meet."}
