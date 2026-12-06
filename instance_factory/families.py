"""The declared families: the objective sense and the variable and constraint families a specification declares,
checked by name against the model that build_model returns.

build_model names every variable and row by its family: the family name, then its indices joined by
underscores (``x_3_7``, ``cover_12``; an unindexed family uses the bare name). A model name belongs to the
longest declared family it starts with, so ``x_dev_3`` belongs to ``x_dev`` when both ``x`` and ``x_dev`` are
declared.
"""
from __future__ import annotations

import re

TYPES = ("binary", "integer", "continuous")
# A declared type accepts these canonical model types (generic_validation.extract_model reads an integer
# column with bounds inside [0, 1] as binary).
ACCEPTS = {"binary": {"BINARY"}, "integer": {"INTEGER", "BINARY"}, "continuous": {"CONTINUOUS"}}
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
SEPARATORS = "_[(.#"
RELATION = re.compile(r"[<>=≤≥]")


def _items(value) -> list[dict] | None:
    if isinstance(value, list) and all(isinstance(item, dict) for item in value):
        return value
    if isinstance(value, dict) and all(isinstance(item, dict) for item in value.values()):
        return [{"name": name, **item} for name, item in value.items()]
    return None


def _family(raw, indices) -> str | None:
    """The bare family name of a declared name: x for x, x_ij, x_i_j, x[i,j] or x_{i,j} with indices [i, j]."""
    match = re.fullmatch(r"([A-Za-z][A-Za-z0-9_]*)\s*(?:[\[{(].*)?", raw.strip(), re.S) if isinstance(raw, str) else None
    if match is None:
        return None
    name = match.group(1)
    symbols = [str(index).strip() for index in indices if str(index).strip()]
    for suffix in ("_" + "_".join(symbols), "_" + "".join(symbols)) if symbols else ():
        if len(name) > len(suffix) and name.endswith(suffix):
            name = name[:-len(suffix)]
            break
    name = name.rstrip("_")
    return name if IDENTIFIER.fullmatch(name) else None


def _sense(objective) -> str | None:
    text = objective.get("sense") if isinstance(objective, dict) else objective
    if not isinstance(text, str) or not text.strip():
        return None
    word = re.split(r"[\s:(]", text.strip().lower(), maxsplit=1)[0]
    return "minimize" if word.startswith("min") else "maximize" if word.startswith("max") else None


def from_specification(plan: dict) -> tuple[dict | None, list[str]]:
    """The families a specification declares, or the problems that keep them from being read."""
    problems = []
    sense = _sense(plan.get("objective"))
    if sense is None:
        problems.append("objective must be {sense: minimize|maximize, expression}")
    families = {}
    for key in ("variables", "constraints"):
        items = _items(plan.get(key))
        if key == "constraints" and items == []:
            # A problem with only variable domains and bounds (an unconstrained binary QP, a box-constrained QP).
            families[key] = []
            continue
        if not items:
            problems.append(f"{key} must be a nonempty list of {{name, indices, ...}} objects"
                            + (" ([] for constraints when the problem has none beyond variable bounds)" if key == "constraints" else ""))
            continue
        declared = {}
        for item in items:
            indices = item.get("indices")
            if not isinstance(indices, list):
                problems.append(f"{key} entry {item.get('name')!r} needs indices: a list of index symbols ([] when unindexed)")
                continue
            name = _family(item.get("name"), indices)
            if name is None:
                problems.append(f"{key} entry {item.get('name')!r} needs a name that is an identifier without indices "
                                "(letters, digits and underscores, starting with a letter)")
                continue
            entry = {"name": name}
            if key == "variables":
                kind = str(item.get("type", "")).lower()
                kind = next((word for word in TYPES if re.search(rf"\b{word}\b", kind)),
                            "integer" if re.search(r"\bint\b", kind) else None)
                if kind is None:
                    problems.append(f"variable family {name} needs type binary, integer or continuous")
                    continue
                entry["type"] = kind
                if name in declared and declared[name]["type"] != kind:
                    problems.append(f"variable family {name} is declared twice with different types")
                    continue
            else:
                expression = item.get("expression")
                expression = " ".join(map(str, expression)) if isinstance(expression, list) else expression
                if not isinstance(expression, str) or not RELATION.search(expression):
                    problems.append(f"constraint family {name} needs an expression that states its rows as an equation "
                                    "or inequality over declared variables; domains, bounds and integrality belong to "
                                    "the variable family's type and description")
                    continue
                entry["optional"] = item.get("optional") is True
                if name in declared:
                    entry["optional"] = entry["optional"] and declared[name]["optional"]
            declared[name] = entry
        families[key] = list(declared.values())
    if problems:
        return None, problems
    return {"sense": sense, "variables": families["variables"], "constraints": families["constraints"]}, []


def family_of(name: str, families: list[str]) -> str | None:
    """The longest declared family that a model name belongs to."""
    best = None
    for family in families:
        if name == family or (name.startswith(family) and len(name) > len(family)
                              and (name[len(family)] in SEPARATORS or name[len(family)].isdigit())):
            if best is None or len(family) > len(best):
                best = family
    return best


def check(models: list[dict], declared: dict) -> list[str]:
    """What the built models (extract_model snapshots of the default-profile instances) miss of the declared families.

    A family is present when any of the models has a variable or row of it.
    """
    problems = []
    senses = sorted({model["sense"] for model in models} - {declared["sense"]})
    if senses:
        problems.append(f"the objective is to {senses[0]}, but the specification says {declared['sense']}")
    names = [family["name"] for family in declared["variables"]]
    types = {name: {} for name in names}
    for model in models:
        for variable in model["variables"]:
            family = family_of(variable["name"], names)
            if family is not None:
                types[family][variable["type"]] = types[family].get(variable["type"], 0) + 1
    for family in declared["variables"]:
        found = types[family["name"]]
        if not found:
            problems.append(f"variable family {family['name']} ({family['type']}) has no variables")
            continue
        wrong = {kind.lower(): count for kind, count in found.items() if kind not in ACCEPTS[family["type"]]}
        if wrong:
            problems.append(f"variable family {family['name']} is {family['type']} in the specification, but "
                            + ", ".join(f"{count} of {sum(found.values())} of its variables are {kind}"
                                        for kind, count in sorted(wrong.items())))
    names = [family["name"] for family in declared["constraints"]]
    rows = {name: 0 for name in names}
    for model in models:
        for row in model["rows"]:
            family = family_of(row["name"], names)
            if family is not None:
                rows[family] += 1
    problems += [f"constraint family {family['name']} has no rows" for family in declared["constraints"]
                 if not family["optional"] and not rows[family["name"]]]
    return problems


def describe(problems: list[str], model: dict) -> str:
    from .generic_validation import _by_prefix

    return ("The built model does not match the families the specification declares: " + "; ".join(problems)
            + f". Variables by name: {_by_prefix((v['name'] for v in model['variables']), top=8) or 'none'}. "
            f"Rows by name: {_by_prefix((r['name'] for r in model['rows']), top=8) or 'none'}. Implement every family "
            "the specification lists, with its declared type and the objective sense it states, and name each variable "
            "and row by its family: the family name, then its indices joined by underscores (x_3_7, cover_12; an "
            "unindexed family uses the bare name).")
