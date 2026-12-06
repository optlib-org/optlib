"""Declared generator parameters: ranges for reuse, validation profiles and calibration.

The specification proposes a ``parameter_schema``. User-supplied task parameters
always win: their values are kept and ranges are widened to include them. A
parameter without a valid declaration is fixed at its value, so reuse can
change only what the accepted run declared and validated. Proposed parameters
named like a random seed or a solver setting are dropped: the harness supplies
seeds and solver limits, and a profile seed makes every instance identical.
"""
from __future__ import annotations

import math

TYPES = {"integer", "number", "boolean", "string"}
ROLES = {"size", "difficulty", "data", "other"}
ADJUSTABLE_ROLES = ("size", "difficulty")
RESERVED = {"seed", "random_seed", "rng_seed", "random_state", "seed_value", "base_seed", "time_limit",
            "solve_time_limit", "solver_time_limit", "timelimit", "threads", "num_threads"}


def reserved(name: str) -> bool:
    return name.strip().lower() in RESERVED


def _kind(value) -> str:
    if type(value) is bool:
        return "boolean"
    if type(value) is int:
        return "integer"
    if type(value) is float:
        return "number"
    return "string"


def _number(value):
    return type(value) in (int, float) and type(value) is not bool and math.isfinite(value)


def _fixed(name: str, value) -> dict:
    entry = {"name": name, "type": _kind(value), "default": value, "role": "other", "adjustable": False,
             "description": "Task parameter fixed at its supplied value (no validated range was declared)"}
    if _number(value):
        entry.update(minimum=value, maximum=value)
    return entry


def normalize(schema, defaults: dict) -> list[dict]:
    """Merge an agent-proposed schema with the task's parameters into a validated list."""
    proposed = {}
    for item in schema if isinstance(schema, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
            continue
        name = item["name"].strip()
        if reserved(name) and name not in defaults:
            continue
        kind = item.get("type") if item.get("type") in TYPES else _kind(item.get("default"))
        role = item.get("role") if item.get("role") in ROLES else "other"
        entry = {"name": name, "type": kind, "role": role, "description": str(item.get("description", ""))[:400]}
        default = defaults.get(name, item.get("default"))
        if kind in {"integer", "number"}:
            low, high = item.get("minimum"), item.get("maximum")
            invalid = (not (_number(default) and _number(low) and _number(high)) or low > high
                       or (kind == "integer" and not all(float(v).is_integer() for v in (default, low, high))))
            if invalid:
                # The generator still reads this parameter: keep it at its default rather than dropping
                # it (which would leave the profile without it), but allow no adjustment.
                if name in defaults or (_number(default) and (kind == "number" or float(default).is_integer())):
                    value = defaults.get(name, int(default) if kind == "integer" and _number(default) else default)
                    proposed[name] = {**_fixed(name, value), "role": role,
                                      "description": "Fixed at its default: the declared range was not a valid numeric "
                                                     "range (e.g. an expression)"}
                continue
            cast = int if kind == "integer" else float
            if name in defaults:
                # A user-supplied value is kept exactly; the range widens to include it.
                low, high = min(low, default), max(high, default)
            else:
                # The declared range is the contract (and usually the harness size limit): an agent
                # default outside it, e.g. a reference size above the variable cap, moves inside it.
                default = min(max(default, low), high)
            low, high, default = cast(low), cast(high), cast(default)
            entry.update(default=default, minimum=low, maximum=high, adjustable=low < high)
        elif kind == "boolean" and type(default) is bool:
            entry.update(default=default, adjustable=True)
        elif name in defaults or default is not None:
            entry = _fixed(name, defaults.get(name, default))
        else:
            continue
        proposed[name] = entry
    for name, value in defaults.items():
        proposed.setdefault(name, _fixed(name, value))
    return sorted(proposed.values(), key=lambda entry: entry["name"])


def adjust_defaults(schema: list[dict], requested, fixed: dict, *, roles: tuple = ("size",),
                    lower_only: bool = True, widen: bool = False) -> tuple[list[dict], dict, dict]:
    """Apply new defaults for adjustable parameters of the given roles, inside their declared ranges.

    User-supplied parameters (``fixed``) never change. With ``lower_only`` a value must also be below
    the current default (a size-limit repair). With ``widen`` a positive value outside the declared range
    moves that end of the range to it (a measured fit to the original instance's size). Returns the schema,
    the applied values and the rejected requests with reasons.
    """
    applied, rejected, updated = {}, {}, []
    requested = requested if isinstance(requested, dict) else {}
    entries = {entry["name"]: entry for entry in schema}
    for name in requested:
        if name not in entries:
            rejected[name] = "not a declared parameter"
    for entry in schema:
        name = entry["name"]
        if name in requested:
            value = requested[name]
            if name in fixed:
                rejected[name] = "set by the task"
            elif entry.get("role") not in roles or not entry.get("adjustable") or entry["type"] not in {"integer", "number"}:
                rejected[name] = f"not an adjustable {' or '.join(roles)} parameter"
            elif not _number(value) or (entry["type"] == "integer" and not float(value).is_integer()):
                rejected[name] = f"not a valid {entry['type']}"
            elif not entry["minimum"] <= value <= entry["maximum"] and not (widen and value > 0):
                rejected[name] = f"outside the declared range [{entry['minimum']}, {entry['maximum']}]"
            elif lower_only and not value < entry["default"]:
                rejected[name] = f"must be smaller than the default {entry['default']} and at least {entry['minimum']}"
            else:
                value = int(value) if entry["type"] == "integer" else float(value)
                entry = {**entry, "default": value, "minimum": min(entry["minimum"], value),
                         "maximum": max(entry["maximum"], value)}
                applied[name] = value
        updated.append(entry)
    return updated, applied, rejected


def size_summary(schema: list[dict], fixed: dict) -> str:
    """Adjustable size parameters a repair may lower: ``name=default [minimum, maximum]``."""
    return "; ".join(f"{entry['name']}={entry['default']} [{entry['minimum']}, {entry['maximum']}]"
                     for entry in size_parameters(schema) if entry["role"] == "size" and entry["name"] not in fixed)


def base_profile(schema: list[dict], profile: dict) -> dict:
    """Explicit profile: declared defaults overridden by the supplied profile."""
    return {**{entry["name"]: entry["default"] for entry in schema if "default" in entry}, **profile}


def validate_profile(schema: list[dict], profile: dict) -> dict:
    """Reject unknown parameters, wrong types and values outside validated ranges."""
    if not isinstance(profile, dict):
        raise ValueError("Profile must be a JSON object")
    entries = {entry["name"]: entry for entry in schema}
    for name, value in profile.items():
        entry = entries.get(name)
        if entry is None:
            raise ValueError(f"Parameter {name} is not declared by the accepted generator")
        if entry["type"] == "integer" and type(value) is not int:
            raise ValueError(f"Parameter {name} must be an integer")
        if entry["type"] == "number" and not _number(value):
            raise ValueError(f"Parameter {name} must be a finite number")
        if entry["type"] == "boolean" and type(value) is not bool:
            raise ValueError(f"Parameter {name} must be true or false")
        if entry["type"] in {"integer", "number"} and not entry["minimum"] <= value <= entry["maximum"]:
            raise ValueError(f"Parameter {name}={value} is outside the validated range "
                             f"[{entry['minimum']}, {entry['maximum']}]")
        if entry["type"] == "string" and value != entry["default"]:
            raise ValueError(f"Parameter {name} is fixed at {entry['default']!r}")
    return profile


def size_parameters(schema: list[dict]) -> list[dict]:
    return [entry for entry in schema if entry.get("role") in ADJUSTABLE_ROLES and entry.get("adjustable")
            and entry["type"] in {"integer", "number"}]


def scaled_sizes(schema: list[dict], base: dict, fixed: dict, factor: float) -> dict:
    """Every adjustable size parameter times ``factor`` (kept inside its declared range); others unchanged."""
    profile = dict(base)
    for entry in size_parameters(schema):
        if entry["role"] != "size" or entry["name"] in fixed:
            continue
        value = min(entry["maximum"], max(entry["minimum"], base.get(entry["name"], entry["default"]) * factor))
        profile[entry["name"]] = int(round(value)) if entry["type"] == "integer" else float(value)
    return profile


def validation_profiles(schema: list[dict], profile: dict) -> list[dict]:
    """A reduced 'small' profile that exercises the declared range and stays cheap to solve.

    Size parameters are halved, and integer sizes stay at least 2 when they were, so the
    reduced instance keeps the problem's combinatorial structure (two jobs, two machines).
    """
    small = halved_sizes(schema, base_profile(schema, profile))
    return [{"name": "small", "profile": small}] if small else []


def halved_sizes(schema: list[dict], profile: dict, keep_two: bool = True) -> dict | None:
    """``profile`` with every adjustable size parameter halved, or None when none can shrink further.

    Every size stays at least its declared minimum, and with ``keep_two`` integer sizes stay at least 2 when they were.
    """
    smaller, changed = dict(profile), False
    for entry in size_parameters(schema):
        if entry["role"] != "size" or entry["name"] not in profile:
            continue
        current = profile[entry["name"]]
        if entry["type"] == "integer":
            value = max(entry["minimum"], math.ceil(current / 2), min(current, 2) if keep_two else entry["minimum"])
        else:
            value = max(entry["minimum"], current / 2)
        if value != current:
            smaller[entry["name"]] = value
            changed = True
    return smaller if changed else None
