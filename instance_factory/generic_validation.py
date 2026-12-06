"""Structural MILP and incumbent checks, independent of generated domain code.

These checks certify consistency with a linear model, not fidelity to a paper.
No solver is imported until a Slurm-only audit is requested.
"""
from __future__ import annotations

import functools
import hashlib
import importlib.util
import json
import math
import re
import os
from itertools import islice
from pathlib import Path

from . import machine

# Guards against runaway generators, above the size of MIPLIB instances; generated models are not scaled down to them.
MAX_VARIABLES = 10_000_000
MAX_CONSTRAINTS = 10_000_000
MAX_NONZEROS = 100_000_000
MAX_DATA_BYTES = 2_000_000_000
MAX_DATA_VALUES = 100_000_000
MAX_DATA_DEPTH = 64
# Failure messages of the size limits above; a repair may then lower size defaults.
SIZE_LIMIT_FAILURE = re.compile(r"Model must have 1–[\d,]+ variables|nonzero coefficients|constraints, more than|"
                                r"more than [\d,]+ JSON values|more than the [\d,]+ MB limit|"
                                r"too large for the validation solver")
ABS_TOL = 1e-6
REL_TOL = 1e-9
INTEGER_TOL = 1e-6
QUADRATIC_REL_TOL = 1e-6


def compute_job_id() -> str | None:
    """ID of the compute job this process runs in (any backend; see ``compute``), or None on an orchestrator."""
    return os.environ.get("SLURM_JOB_ID") or machine.setting("JOB_ID") or machine.setting("LOCAL_JOB_ID") or None


def canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def validate_data(data: object) -> dict:
    """Validate plain JSON data without imposing an application-specific schema.

    Every offending path pattern is reported at once (indices collapsed to [*]), so one
    repair can fix them all.
    """
    if not isinstance(data, dict):
        raise ValueError("Generated data must be a JSON object")
    stack = [(data, 0, "data")]
    nodes = 0
    problems: dict[str, list] = {}

    def problem(path, kind):
        pattern = re.sub(r"\[\d+\]", "[*]", path)
        entry = problems.setdefault(f"{pattern} {kind}", [path, 0])
        entry[1] += 1

    while stack:
        value, depth, path = stack.pop()
        nodes += 1
        if depth > MAX_DATA_DEPTH:
            raise ValueError(f"Generated data nesting is deeper than {MAX_DATA_DEPTH} levels at {path[:120]}; use flat lists "
                             "or dicts keyed by index strings")
        if nodes > MAX_DATA_VALUES:
            raise ValueError(_too_many_values(data))
        if type(value) is dict:
            for key in value:
                if type(key) is not str:
                    problem(path, f"has a {type(key).__module__}.{type(key).__name__} key such as {key!r}")
            # Reversed pushes make the LIFO traversal visit entries in document order.
            stack.extend(reversed([(item, depth + 1, f"{path}[{key!r}]"[:200]) for key, item in value.items()]))
        elif type(value) is list:
            stack.extend(reversed([(item, depth + 1, f"{path}[{index}]"[:200]) for index, item in enumerate(value)]))
        elif type(value) is float:
            if not math.isfinite(value):
                problem(path, "is a nonfinite number")
        elif value is not None and type(value) not in (str, int, bool):
            problem(path, f"has type {type(value).__module__}.{type(value).__name__}")
    if problems:
        listed = [f"{example} {key.split(' ', 1)[1]}" + (f" ({count} similar entries)" if count > 1 else "")
                  for key, (example, count) in sorted(problems.items())[:12]]
        more = f"; and {len(problems) - 12} more patterns" if len(problems) > 12 else ""
        raise ValueError("Generated data must contain only plain JSON values (object keys must be strings; no "
                         "nonfinite number). build_model receives exactly the stored JSON data. Problems: "
                         + "; ".join(listed) + more + ". Convert tuples to lists, numpy numbers with int()/float(), "
                         "arrays with .tolist(); use string keys (str(i)) or nested lists, and read them the same "
                         "way in build_model.")
    encoded = canonical_json(data).encode()
    if len(encoded) > MAX_DATA_BYTES:
        raise ValueError(_too_many_bytes(data, len(encoded)))
    return {"valid": True, "bytes": len(encoded), "scope": "Plain finite JSON; domain schema is not independently verified"}


def _count_values(value, cap: int) -> int:
    count, stack = 0, [value]
    while stack and count < cap:
        item = stack.pop()
        count += 1
        if type(item) is dict:
            stack.extend(item.values())
        elif type(item) is list:
            stack.extend(item)
    return count


def _largest_entries(data: dict, measure, unit, minimum: int) -> str:
    """Name the entries that blow a data size limit, so a repair knows what to make sparse."""
    sizes = sorted(((measure(item), key) for key, item in data.items()), reverse=True)
    return ", ".join(f"data[{key!r}] ~{unit(size)}" for size, key in sizes[:4] if size >= minimum)


DATA_SIZE_ADVICE = ("Store sparse structures instead of dense matrices (for a 0/1 matrix, per-row lists of column indices; "
                    "for costs, values only for existing pairs), or lower the default sizes so models stay within "
                    f"{MAX_VARIABLES:,} variables")


def _too_many_values(data: dict) -> str:
    largest = _largest_entries(data, lambda item: _count_values(item, 5 * MAX_DATA_VALUES), lambda n: f"{n:,} values", 2)
    return f"Generated data holds more than {MAX_DATA_VALUES:,} JSON values (largest entries: {largest}). {DATA_SIZE_ADVICE}"


def _too_many_bytes(data: dict, size: int) -> str:
    largest = _largest_entries(data, lambda item: len(canonical_json(item)), lambda n: f"{n / 1e6:.1f} MB", 50_000)
    return (f"Generated data takes {size / 1e6:.1f} MB as JSON, more than the {MAX_DATA_BYTES // 1_000_000:,} MB limit "
            f"(largest entries: {largest}). {DATA_SIZE_ADVICE}")


def optimize(model) -> None:
    """Solve without holding the GIL when PySCIPOpt supports it, so concurrent seed solves run in parallel."""
    getattr(model, "optimizeNogil", model.optimize)()


def _finite(value, label: str) -> float:
    if type(value) not in (int, float):
        raise ValueError(f"{label} must be a finite number")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{label} must be a finite number") from None
    if not math.isfinite(number):
        raise ValueError(f"{label} must be a finite number")
    return 0.0 if number == 0 else number


def _name(value, label: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 255
            or not value.isascii() or any(ord(c) <= 32 or ord(c) >= 127 for c in value)):
        raise ValueError(f"{label} must be a nonempty ASCII name without whitespace, at most 255 characters")
    return value


def _by_prefix(names, top: int = 5) -> str:
    """Counts by name family (alphabetic tokens before the first index), largest first."""
    counts = {}
    for name in names:
        tokens = []
        for token in str(name).split("_"):
            if not token.isalpha():
                break
            tokens.append(token)
        family = "_".join(tokens) or str(name)[:1] or "?"
        counts[family] = counts.get(family, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: -item[1])
    return ", ".join(f"{family}_*: {count:,}" for family, count in ranked[:top])


# The library's collections whose models the harness validates, and the form of their models: the QP collections
# (continuous convex, continuous nonconvex, mixed-integer, unconstrained binary) share the QP form (``qp``, any of them).
QP_COLLECTIONS = ("convex-qp", "nonconvex-qp", "miqp", "qubo")
COLLECTIONS = ("milp", "qp", *QP_COLLECTIONS, "sdp")
FORMS = {name: "qp" for name in QP_COLLECTIONS}


def form_of(collection: str) -> str:
    """The form of a collection's models: milp, qp or sdp."""
    return FORMS.get(collection, collection)
ROOT = Path(__file__).resolve().parents[1]


@functools.lru_cache(maxsize=1)
def formats():
    """``library/formats.py``: the QPS writer that the library's generate.py uses too."""
    spec = importlib.util.spec_from_file_location("library_formats", ROOT / "library" / "formats.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def extract_model(model, collection: str = "milp") -> dict:
    """Snapshot the original, unsolved model; null bounds mean infinity. A MILP has linear constraints, a linear
    objective and an integer variable; a QP (``collection`` qp) has linear constraints and a quadratic objective set
    through an epigraph (``formats.quadratic_objective``), recorded as ``quadratic``: [name_i, name_j, q] with name_i <=
    name_j, q the coefficient of x_i x_j."""
    from pyscipopt import Model, SCIP_STAGE

    collection = form_of(collection)
    if not isinstance(model, Model):
        raise ValueError("build_model must return a PySCIPOpt Model")
    if model.getStage() != SCIP_STAGE.PROBLEM:
        raise ValueError("build_model must return an original model without solving or transforming it")
    if not 1 <= model.getNVars(transformed=False) <= MAX_VARIABLES:
        count = model.getNVars(transformed=False)
        raise ValueError(f"Model must have 1–{MAX_VARIABLES:,} variables but has {count:,}"
                         + (f" ({_by_prefix(v.name for v in model.getVars(transformed=False))})" if count else "")
                         + ". Create variables only for allowed combinations (sparse index sets), use an aggregated "
                         "formulation, or lower the default sizes")
    if not 0 <= model.getNConss(transformed=False) <= MAX_CONSTRAINTS:
        raise ValueError(f"Model has {model.getNConss(transformed=False):,} constraints, more than {MAX_CONSTRAINTS:,} "
                         f"({_by_prefix(c.name for c in model.getConss(transformed=False))}). Aggregate rows or lower "
                         "the default sizes")

    def bound(value, lower: bool):
        value = _finite(value, "Model bound")
        if model.isInfinity(abs(value)):
            if (lower and value > 0) or (not lower and value < 0):
                raise ValueError("A bound has infinity with an invalid sign")
            return None
        return value

    if collection not in ("milp", "qp"):
        raise ValueError(f"PySCIPOpt models belong to the milp and qp collections, not {collection!r}")
    folded = formats().quadratic_objective(model) if collection == "qp" else None
    if collection == "qp" and not (folded and folded["quadratic"]):
        raise ValueError("A QP needs a quadratic objective: set it with set_nonlinear_objective(model, expression, sense) "
                         "from pyscipopt.recipes.nonlinear, with at least one product or square of variables")
    variables = []
    names = set()
    for variable in model.getVars(transformed=False):
        if folded and variable.name == folded["variable"]:
            continue
        name = _name(variable.name, "Variable name")
        if collection == "qp" and name == formats().EPIGRAPH:
            raise ValueError(f"The variable name {name} is reserved for the objective of a QPS file; rename it")
        if name in names:
            raise ValueError("Model contains duplicate variable names")
        names.add(name)
        kind = variable.vtype()
        if kind not in {"BINARY", "INTEGER", "CONTINUOUS"}:
            raise ValueError(f"Unsupported variable type: {kind}")
        lower, upper = bound(variable.getLbOriginal(), True), bound(variable.getUbOriginal(), False)
        if lower is not None and upper is not None and lower > upper:
            raise ValueError("Variable lower bound exceeds its upper bound")
        if kind != "CONTINUOUS":
            # MPS has no binary type: SCIP reads an integer column with bounds inside [0, 1] as
            # binary and a fixed binary as integer. Canonical types keep the roundtrip exact.
            kind = "BINARY" if lower is not None and upper is not None and lower >= 0 and upper <= 1 else "INTEGER"
        objective = variable.getObj() + (folded["objective"].get(name, 0.0) if folded else 0.0)
        variables.append({"name": name, "type": kind, "lower": lower, "upper": upper,
                          "objective": _finite(objective, "Objective coefficient")})
    if collection == "milp" and not any(variable["type"] != "CONTINUOUS" for variable in variables):
        raise ValueError("A generic MILP must contain an integer or binary variable; pure LP models are unsupported")
    variables.sort(key=lambda item: item["name"])
    rows, row_names, nonzeros = [], set(), 0
    for constraint in model.getConss(transformed=False):
        if folded and constraint.name == folded["constraint"]:
            continue
        if constraint.getConshdlrName() != "linear":
            raise ValueError("Only explicit linear constraints are supported; nonlinear and specialized constraints must be linearized")
        name = _name(constraint.name, "Constraint name")
        if name in row_names:
            raise ValueError("Model contains duplicate constraint names")
        row_names.add(name)
        coefficients = {}
        for variable, raw in model.getValsLinear(constraint).items():
            if variable not in names:
                raise ValueError("Constraint references an unknown variable")
            value = _finite(raw, "Constraint coefficient")
            if value != 0:
                coefficients[variable] = value
        nonzeros += len(coefficients)
        if nonzeros > MAX_NONZEROS:
            raise ValueError(f"Model exceeds {MAX_NONZEROS:,} nonzero coefficients (reached in row {len(rows) + 1:,} of "
                             f"{model.getNConss(transformed=False):,}). Use a sparser or aggregated formulation, or "
                             "lower the default sizes")
        lower, upper = bound(model.getLhs(constraint), True), bound(model.getRhs(constraint), False)
        if lower is not None and upper is not None and lower > upper:
            raise ValueError("Constraint lower bound exceeds its upper bound")
        rows.append({"name": name, "lower": lower, "upper": upper, "coefficients": coefficients})
    sense = model.getObjectiveSense()
    if sense not in {"minimize", "maximize"}:
        raise ValueError("Model objective must minimize or maximize")
    snapshot = {"schema_version": 1, "sense": sense,
                "objective_offset": _finite(model.getObjoffset(original=True) + (folded["offset"] if folded else 0.0),
                                            "Objective offset"),
                "variables": variables, "rows": sorted(rows, key=lambda row: row["name"]),
                "dimensions": {"variables": len(variables), "constraints": len(rows), "nonzeros": nonzeros,
                               "integer_variables": sum(v["type"] != "CONTINUOUS" for v in variables)}}
    if folded:
        snapshot["quadratic"] = sorted([first, second, _finite(value, "Quadratic objective coefficient")]
                                       for (first, second), value in folded["quadratic"].items())
        snapshot["dimensions"]["quadratic_nonzeros"] = len(snapshot["quadratic"])
    return snapshot


def collection_of(snapshot: dict) -> str:
    """The collection whose form a snapshot has."""
    return "sdp" if snapshot.get("form") == "sdp" else "qp" if "quadratic" in snapshot else "milp"


CONVEXITY_MAX_BLOCK = 2500  # the largest connected block of the quadratic form whose eigenvalues are computed densely
LANCZOS_STEPS = 150  # Lanczos steps for the smallest eigenvalue of a larger block


def _lanczos_smallest(rows, columns, values, size: int, steps: int = LANCZOS_STEPS) -> float:
    """The smallest Ritz value of a sparse symmetric matrix (its entries as coordinate arrays) after ``steps`` Lanczos
    steps from a fixed random start, using matrix-vector products alone. A Ritz value lies within the spectrum, so a
    negative one shows a negative eigenvalue; a positive one estimates the smallest eigenvalue from above."""
    import numpy as np

    def product(vector):
        return np.bincount(rows, weights=values * vector[columns], minlength=size)

    vector = np.random.default_rng(0).standard_normal(size)
    vector /= np.linalg.norm(vector)
    previous, beta = np.zeros(size), 0.0
    alphas, betas = [], []
    for _ in range(min(steps, size)):
        found = product(vector)
        alpha = float(found @ vector)
        found = found - alpha * vector - beta * previous
        alphas.append(alpha)
        beta = float(np.linalg.norm(found))
        if beta <= 1e-12 * max(1.0, abs(alpha)):
            break
        betas.append(beta)
        previous, vector = vector, found / beta
    count = len(alphas)
    tridiagonal = np.diag(alphas) + np.diag(betas[:count - 1], 1) + np.diag(betas[:count - 1], -1)
    return float(np.linalg.eigvalsh(tridiagonal)[0])


def quadratic_convexity(snapshot: dict) -> dict:
    """Whether a QP snapshot's objective is convex (minimized) or concave (maximized), from the eigenvalues of its
    Hessian, block by block over the connected groups of variables its quadratic terms join (a separable objective is
    a set of 1 by 1 blocks). A block of up to CONVEXITY_MAX_BLOCK variables is decomposed densely; a larger one is
    positive semidefinite when its Gershgorin discs say so (a diagonally dominant matrix with a nonnegative diagonal),
    else its smallest eigenvalue is estimated by Lanczos (``method`` lanczos). ``convex`` when every block's smallest
    eigenvalue is at least -1e-9 of the largest magnitude (-1e-7 for a Lanczos estimate); ``nonconvex`` otherwise."""
    import numpy as np

    terms = snapshot.get("quadratic") or []
    parent: dict[str, str] = {}

    def root(name):
        while parent.setdefault(name, name) != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    for first, second, _ in terms:
        parent[root(first)] = root(second)
    blocks: dict[str, list] = {}
    for term in terms:
        blocks.setdefault(root(term[0]), []).append(term)
    sign = 1.0 if snapshot["sense"] == "minimize" else -1.0  # a maximized objective must be concave
    worst, largest, methods, nonconvex = 0.0, 0.0, set(), False
    for block in blocks.values():
        if len(block) == 1 and block[0][0] == block[0][1]:
            # A lone square term: its 1 by 1 Hessian is its own eigenvalue.
            smallest = magnitude = 2 * sign * block[0][2]
            magnitude = abs(magnitude)
            nonconvex = nonconvex or smallest < -1e-9 * max(1.0, magnitude)
            worst, largest = min(worst, smallest), max(largest, magnitude)
            methods.add("dense")
            continue
        names = sorted({name for first, second, _ in block for name in (first, second)})
        index = {name: position for position, name in enumerate(names)}
        rows, columns, values = [], [], []
        for first, second, value in block:
            i, j = index[first], index[second]
            if i == j:
                rows.append(i)
                columns.append(i)
                values.append(2 * sign * value)
            else:
                rows += [i, j]
                columns += [j, i]
                values += [sign * value, sign * value]
        rows, columns, values = np.asarray(rows), np.asarray(columns), np.asarray(values, dtype=float)
        size = len(names)
        if size <= CONVEXITY_MAX_BLOCK:
            hessian = np.zeros((size, size))
            np.add.at(hessian, (rows, columns), values)
            eigenvalues = np.linalg.eigvalsh(hessian)
            smallest, magnitude = float(eigenvalues[0]), float(np.max(np.abs(eigenvalues)))
            methods.add("dense")
            nonconvex = nonconvex or smallest < -1e-9 * max(1.0, magnitude)
        else:
            diagonal = np.bincount(rows[rows == columns], weights=values[rows == columns], minlength=size)
            off = np.bincount(rows[rows != columns], weights=np.abs(values[rows != columns]), minlength=size)
            magnitude = float(np.max(np.abs(diagonal) + off))
            smallest = float(np.min(diagonal - off))
            if smallest >= -1e-9 * max(1.0, magnitude):
                methods.add("gershgorin")
            else:
                smallest = _lanczos_smallest(rows, columns, values, size)
                methods.add("lanczos")
                nonconvex = nonconvex or smallest < -1e-7 * max(1.0, magnitude)
        worst, largest = min(worst, smallest), max(largest, magnitude)
    return {"status": "nonconvex" if nonconvex else "convex", "smallest_eigenvalue": worst, "largest_magnitude": largest,
            "blocks": len(blocks), "methods": sorted(methods),
            "orientation": "the Hessian of the objective, negated for a maximization"}


def qp_collection(snapshot: dict, convexity: dict | None = None) -> str | None:
    """The QP collection a QP snapshot belongs to: qubo (binary variables only, no constraint), miqp (some integer or
    binary variable), else convex-qp or nonconvex-qp by the curvature of its objective (``quadratic_convexity``)."""
    variables = snapshot["variables"]
    if snapshot["dimensions"].get("integer_variables"):
        return "qubo" if not snapshot["rows"] and all(variable["type"] == "BINARY" for variable in variables) else "miqp"
    status = (convexity or quadratic_convexity(snapshot))["status"]
    return {"convex": "convex-qp", "nonconvex": "nonconvex-qp"}.get(status)


def quadratic_value(snapshot: dict, values: dict) -> float:
    """The quadratic part of a QP snapshot's objective at ``values``; 0 for a MILP."""
    return math.fsum(value * values[first] * values[second] for first, second, value in snapshot.get("quadratic", ()))


def matrix_fingerprint(model: dict) -> str:
    """Exact numeric matrix identity in stable column order, excluding labels.

    This catches metadata/row-name changes, not arbitrary column permutations,
    redundant reformulations, or general mathematical equivalence.
    """
    if model.get("form") == "sdp":
        from . import sdp

        return sdp.fingerprint(model)
    indices = {variable["name"]: i for i, variable in enumerate(model["variables"])}
    variables = [{key: value for key, value in variable.items() if key != "name"}
                 for variable in model["variables"]]
    rows = [{"lower": row["lower"], "upper": row["upper"],
             "coefficients": sorted((indices[name], value) for name, value in row["coefficients"].items())}
            for row in model["rows"]]
    form = {"sense": model["sense"], "offset": model["objective_offset"], "variables": variables,
            "rows": sorted(rows, key=canonical_json)}
    if "quadratic" in model:
        form["quadratic"] = sorted(sorted((indices[first], indices[second])) + [value]
                                   for first, second, value in model["quadratic"])
    return digest(form)


def compare_models(before: dict, after: dict) -> dict:
    """Compare MPS roundtrip structure, allowing only numerical serialization error."""
    errors = []

    def compare(left, right, path="model"):
        if len(errors) >= 20:
            return
        if isinstance(left, dict) and isinstance(right, dict):
            if left.keys() != right.keys():
                errors.append(f"{path}: keys differ")
                return
            for key in left:
                compare(left[key], right[key], f"{path}.{key}")
        elif isinstance(left, list) and isinstance(right, list):
            if len(left) != len(right):
                errors.append(f"{path}: lengths differ")
                return
            for index, (a, b) in enumerate(zip(left, right)):
                compare(a, b, f"{path}[{index}]")
        elif type(left) in (float, int) and type(right) in (float, int):
            # SCIP reads a value below its epsilon (1e-9) as zero: a bound of 1e-12 comes back as 0.
            if not math.isclose(left, right, rel_tol=1e-10, abs_tol=1e-9):
                errors.append(f"{path}: numeric values differ")
        elif left != right:
            errors.append(f"{path}: values differ")

    compare(before, after)
    return {"valid": not errors, "errors": errors, "relative_tolerance": 1e-10, "absolute_tolerance": 1e-9}


def check_solution(model: dict, values: dict, objective: float | None = None, *, allow_zero_extras: bool = False,
                   allow_missing: bool = False) -> dict:
    """Recompute feasibility and objective with Python arithmetic, without SCIP.

    ``allow_zero_extras`` (feasibility witnesses only) ignores entries for variables the
    model does not create when their value is zero; such entries cannot affect any row.
    ``allow_missing`` (feasibility witnesses only) accepts a partial assignment: rows fully
    determined by the given values are checked exactly, and a row that no values of the
    omitted variables within their bounds can satisfy is reported. The caller must then
    complete the omitted variables (see ``complete_witness``) before accepting the witness.
    """
    errors = []
    expected = {variable["name"] for variable in model["variables"]}
    if not isinstance(values, dict):
        return {"valid": False, "errors": ["Solution must provide exactly the model's variables as an object mapping names to numbers"], "objective": None}
    if "quadratic" in model and formats().EPIGRAPH in values:
        # A solver that read the QPS file reports the objective's epigraph variable too.
        values = {name: value for name, value in values.items() if name != formats().EPIGRAPH}
    missing, extra = sorted(expected - set(values)), sorted(set(values) - expected)
    ignored = []
    if allow_zero_extras and extra:
        # One pass each: a flattened dense witness can carry ~10^5 zero entries for uncreated columns.
        ignored = [name for name in extra if type(values[name]) in (int, float) and values[name] == 0]
        extra = [name for name in extra if not (type(values[name]) in (int, float) and values[name] == 0)]
    if (missing and not allow_missing) or extra:
        message = "Solution must provide exactly the model's variables"
        if missing:
            message += f"; {len(missing)} model variables are missing, e.g. {missing[:8]}"
        if extra:
            message += f"; {len(extra)} names are not model variables" + (" (nonzero)" if allow_zero_extras else "") + f", e.g. {extra[:8]}"
        return {"valid": False, "errors": [message], "objective": None}
    if ignored:
        values = {name: value for name, value in values.items() if name in expected}
    try:
        values = {name: _finite(value, "Solution value") for name, value in values.items()}
    except ValueError as exc:
        return {"valid": False, "errors": [str(exc)], "objective": None}
    max_bound, max_integrality, max_row = 0.0, 0.0, 0.0
    # Every violation, beyond the 30 detailed errors, for the per-family summary.
    violated_rows, off_bounds, fractional = [], [], []
    # A few variable examples only: the summary counts them by family, and the slots go to rows, whose terms
    # show which coefficient or value is wrong.
    variable_errors = []
    detailed: dict[str, int] = {}  # violated rows per family so far

    def record_error(message):
        if len(errors) < 30:
            errors.append(message)

    def record_variable_error(message):
        if len(variable_errors) < 5:
            variable_errors.append(message)

    def shown(value, infinity):
        return infinity if value is None else value

    def bound_violation(value, lower, upper):
        return max(0.0, lower - value if lower is not None else 0.0,
                   value - upper if upper is not None else 0.0)

    # A QP's solution comes from a barrier or a nonlinear solve, which meets bounds and rows to a relative tolerance.
    relative = QUADRATIC_REL_TOL if "quadratic" in model else REL_TOL
    bounds = {variable["name"]: (variable["lower"], variable["upper"]) for variable in model["variables"]}
    for variable in model["variables"]:
        if variable["name"] not in values:
            continue
        value = values[variable["name"]]
        violation = bound_violation(value, variable["lower"], variable["upper"])
        max_bound = max(max_bound, violation)
        scale = max(1.0, abs(value), *(abs(v) for v in (variable["lower"], variable["upper"]) if v is not None))
        if violation > ABS_TOL + relative * scale:
            record_variable_error(f"Variable bound violated: {variable['name']} = {value!r} outside "
                                  f"[{shown(variable['lower'], '-inf')}, {shown(variable['upper'], 'inf')}]")
            off_bounds.append((variable["name"], value, variable["lower"], variable["upper"]))
        if variable["type"] != "CONTINUOUS":
            distance = abs(value - round(value))
            max_integrality = max(max_integrality, distance)
            if distance > INTEGER_TOL:
                record_variable_error(f"Integrality violated: {variable['name']} = {value!r}")
                fractional.append((variable["name"], value))
    try:
        for row in model["rows"]:
            omitted = [name for name in row["coefficients"] if name not in values]
            if omitted:
                if _partial_row(row, values, omitted, bounds, record_error):
                    violated_rows.append((row["name"], None, row["lower"], row["upper"]))
                continue
            terms = [coefficient * values[name] for name, coefficient in row["coefficients"].items()]
            activity = math.fsum(terms)
            scale = max(1.0, abs(activity), *(abs(v) for v in (row["lower"], row["upper"]) if v is not None))
            if not math.isfinite(activity):
                raise ValueError("Nonfinite row activity")
            violation = bound_violation(activity, row["lower"], row["upper"])
            max_row = max(max_row, violation)
            if violation > ABS_TOL + relative * scale:
                violated_rows.append((row["name"], activity, row["lower"], row["upper"]))
                family = _family(row["name"])
                detailed[family] = detailed.get(family, 0) + 1
            if violation > ABS_TOL + relative * scale and len(errors) < 30 and detailed[family] <= 5:
                # Describe the extracted row, so a repair sees unintended terms introduced by expression
                # construction as well as bad values; at most five rows per family, so every family shows.
                details = [
                    f"{name}(coefficient={coefficient!r}, value={values[name]!r}, "
                    f"contribution={coefficient * values[name]!r})"
                    for name, coefficient in islice(row["coefficients"].items(), 12)
                ]
                omitted = len(row["coefficients"]) - len(details)
                if omitted:
                    details.append(f"... {omitted} more terms omitted")
                lower = row["lower"] if row["lower"] is not None else "-inf"
                upper = row["upper"] if row["upper"] is not None else "inf"
                record_error(
                    f"Linear constraint violated: {row['name']}; activity={activity!r}, "
                    f"lower={lower}, upper={upper}; terms=[{'; '.join(details)}]"
                )
        if missing:
            raise _Partial()
        recomputed = math.fsum([model["objective_offset"], *(v["objective"] * values[v["name"]] for v in model["variables"]),
                                quadratic_value(model, values)])
        if not math.isfinite(recomputed):
            raise ValueError("Nonfinite recomputed objective")
        if objective is not None:
            objective = _finite(objective, "Solver objective")
            # A solver that read a QPS file meets the objective's epigraph within its feasibility tolerance.
            relative = QUADRATIC_REL_TOL if "quadratic" in model else REL_TOL
            if not math.isclose(recomputed, objective, rel_tol=relative, abs_tol=ABS_TOL):
                record_error("Solver and independently recomputed objectives differ")
    except _Partial:
        recomputed = None
    except (ValueError, OverflowError) as exc:
        record_error(str(exc))
        recomputed = None
    partial = {"omitted_variables": len(missing), "omitted_examples": missing[:8]} if missing else {}
    patterns = violation_patterns(model, violated_rows, off_bounds, fractional)
    errors = errors[:30 - len(variable_errors)] + variable_errors
    return {"valid": not errors, "errors": errors, "objective": recomputed, "ignored_zero_entries": len(ignored), **partial,
            **({"violation_patterns": patterns} if patterns else {}),
            "max_bound_violation": max_bound, "max_integrality_violation": max_integrality,
            "max_row_violation": max_row, "absolute_tolerance": ABS_TOL,
            "relative_tolerance": REL_TOL, "integrality_tolerance": INTEGER_TOL,
            "scope": "Feasibility in the recorded linear model; domain semantics are not independently verified"}


def _family(name) -> str:
    """A name with its indices replaced, so flow_3, flow_12 and flow_0 form the family flow_#."""
    return re.sub(r"\d+", "#", str(name))


def unlinked_variables(model: dict) -> dict | None:
    """Variables with an objective coefficient that share no constraint with another variable and are not fixed.

    The solver sets each one to the bound its cost prefers, so its objective term is a constant: a penalty
    variable not tied to the violation it measures, or a column that covers nothing. A row that holds only
    the variable itself is a bound, not a link. An SDP's matrix entries are linked by the semidefinite constraint.
    """
    if model.get("form") == "sdp":
        return None
    linked = {name for row in model["rows"] if sum(1 for value in row["coefficients"].values() if value) > 1
              for name, value in row["coefficients"].items() if value}
    found = [variable for variable in model["variables"] if variable["objective"] and variable["name"] not in linked
             and not (variable["lower"] is not None and variable["lower"] == variable["upper"])]
    if not found:
        return None
    families = {}
    for variable in found:
        families[_family(variable["name"])] = families.get(_family(variable["name"]), 0) + 1
    return {"count": len(found), "of": len(model["variables"]),
            "families": dict(sorted(families.items(), key=lambda item: -item[1])[:8]),
            "examples": [{key: variable[key] for key in ("name", "objective", "lower", "upper")} for variable in found[:3]]}


def describe_unlinked(found: dict) -> str:
    families = ", ".join(f"{family} ({count})" for family, count in found["families"].items())
    shown = lambda value, infinite: infinite if value is None else f"{value:g}"
    examples = "; ".join(f"{item['name']} (objective {item['objective']:g}, bounds [{shown(item['lower'], '-inf')}, "
                         f"{shown(item['upper'], 'inf')}])" for item in found["examples"])
    return (f"{found['count']} of {found['of']} variables have an objective coefficient but appear in no constraint "
            f"with another variable (seed {found.get('seed')}), so the solver sets each one to the bound its cost prefers "
            f"and its objective term is a constant. Families: {families}. Examples: {examples}. Tie every penalty, "
            "deviation or slack variable by constraints to what it measures (for example slack >= the violation "
            "expression), as the specification describes. A row that holds only the variable itself (x >= 0) is a "
            "bound and links nothing. Create no variable whose term can never change, such as a penalty for an index "
            "with nothing to measure, and no column that no row uses.")


def violation_patterns(model: dict, rows: list[tuple], off_bounds: list[tuple], fractional: list[tuple],
                       top: int = 4) -> list[str]:
    """Violations over the whole assignment, grouped by name family, with the forms that point to a cause.

    The detailed errors list at most 30 rows. A repair also needs to know which constraint families fail, how
    many of their rows, and whether the failing rows share a form: the opposite sign of the bound, a common
    factor, or zero activity.
    """
    patterns = []
    if rows:
        totals: dict[str, int] = {}
        for row in model["rows"]:
            family = _family(row["name"])
            totals[family] = totals.get(family, 0) + 1
        groups: dict[str, list] = {}
        for item in rows:
            groups.setdefault(_family(item[0]), []).append(item)
        for family, items in sorted(groups.items(), key=lambda pair: -len(pair[1]))[:top]:
            count, total = len(items), totals.get(family, len(items))
            text = f"rows {family}: {count} of {total} violated"
            ratios, zero = [], 0
            for _, activity, lower, upper in items:
                if activity is None:
                    continue
                target = lower if lower is not None and activity < lower else upper
                if target:
                    ratios.append(activity / target)
                    zero += abs(activity) <= ABS_TOL
            flipped = sum(abs(ratio + 1) <= 1e-6 for ratio in ratios)
            if flipped and flipped >= count / 2:
                text += ("; in " + ("every violated row" if flipped == count else f"{flipped} of them") + " the activity is "
                         "exactly the negative of the bound it must meet, so the witness and the model use opposite signs "
                         "for this constraint (for example net outflow versus net inflow, or a supply stored as a negative demand)")
            elif (count >= 2 and len(ratios) == count and abs(ratios[0]) > 1e-9 and abs(ratios[0] - 1) > 1e-6
                  and all(math.isclose(ratio, ratios[0], rel_tol=1e-6) for ratio in ratios)):
                text += (f"; the activity is {ratios[0]:.6g} times the bound in every violated row: a scaling or unit "
                         "mismatch between the witness and the model")
            elif ratios and zero == count:
                text += "; the activity is 0 in every violated row: no variable of these rows has a nonzero witness value"
            if total >= 5 and count == total:
                text += "; no row of this family holds, so the witness and the model define this constraint differently"
            elif total >= 5 and count <= total / 5:
                text += ("; the other rows hold, so the construction fails only in particular cases (first or last "
                         "index, boundary periods, extreme draws)")
            patterns.append(text)
        if len(groups) > top:
            patterns.append(f"{len(groups) - top} further row families have violated rows")
    for kind, items in (("outside their bounds", off_bounds), ("fractional although integer", fractional)):
        groups = {}
        for item in items:
            groups.setdefault(_family(item[0]), []).append(item)
        for family, members in sorted(groups.items(), key=lambda pair: -len(pair[1]))[:2]:
            name, value, *limits = members[0]
            example = f"{name} = {value:.6g}" + (f" with bounds [{limits[0]}, {limits[1]}]" if limits else "")
            patterns.append(f"variables {family}: {len(members)} {kind} (e.g. {example})")
    return patterns


class _Partial(Exception):
    """A partial witness has no objective value until its omitted variables are completed."""


def _partial_row(row: dict, values: dict, omitted: list, bounds: dict, record_error) -> bool:
    """Report a row that no values of its omitted variables (within their bounds) can satisfy."""
    given = math.fsum(coefficient * values[name] for name, coefficient in row["coefficients"].items() if name in values)
    low = high = given
    for name in omitted:
        coefficient = row["coefficients"][name]
        lower, upper = bounds[name]
        lower = -math.inf if lower is None else lower
        upper = math.inf if upper is None else upper
        low += coefficient * (lower if coefficient > 0 else upper)
        high += coefficient * (upper if coefficient > 0 else lower)
    scale = max(1.0, abs(given), *(abs(v) for v in (row["lower"], row["upper"]) if v is not None))
    tolerance = ABS_TOL + REL_TOL * scale
    if (row["upper"] is not None and low > row["upper"] + tolerance) or (row["lower"] is not None and high < row["lower"] - tolerance):
        lower = row["lower"] if row["lower"] is not None else "-inf"
        upper = row["upper"] if row["upper"] is not None else "inf"
        record_error(f"Linear constraint cannot be satisfied for any values of the omitted witness variables: {row['name']}; "
                     f"given-part activity={given!r}, reachable activity=[{low!r}, {high!r}], lower={lower}, upper={upper}; "
                     f"omitted={omitted[:6]}")
        return True
    return False


def complete_witness(path: Path, model: dict, values: dict, time_limit: float = 30) -> dict:
    """Fix the given witness values and ask SCIP for any feasible completion of the omitted variables.

    A completion found by SCIP is checked again with exact Python arithmetic over every row.
    """
    if not compute_job_id():
        raise RuntimeError("Witness completion must run inside a compute job")
    from pyscipopt import Model

    scip = Model()
    scip.hideOutput()
    try:
        scip.readProblem(str(path))
        variables = scip.getVars()
        fixed = 0
        for variable in variables:
            if variable.name in values:
                value = float(values[variable.name])
                if variable.vtype() in ("BINARY", "INTEGER", "IMPLINT"):
                    value = float(round(value))
                scip.chgVarLb(variable, value)
                scip.chgVarUb(variable, value)
                fixed += 1
        scip.setRealParam("limits/time", float(time_limit))
        scip.setIntParam("limits/solutions", 1)
        scip.setIntParam("parallel/maxnthreads", 1)
        optimize(scip)
        status = str(scip.getStatus())
        summary = {"fixed_variables": fixed, "completed_variables": len(variables) - fixed, "solver_status": status,
                   "seconds": float(scip.getSolvingTime())}
        if scip.getNSols() == 0:
            if status != "infeasible":
                return {**summary, "valid": False, "errors": [
                    f"SCIP found no completion within {time_limit:g} s ({status}); provide values for every variable"]}
            reason = ("SCIP proved that no values of the omitted variables complete the given witness values")
            conflicts = conflict_rows(path, model, values, time_limit)
            if conflicts and conflicts["rows"]:
                reason += ("; with the given values fixed, the least total violation breaks these rows "
                           "(shift = activity change each row needs; free = omitted variable, limited through other "
                           "rows by the fixed values): " + "; ".join(conflicts["rows"]))
            else:
                reason += "; a row mixing given and omitted variables is violated. Provide every variable to get the exact violated row"
            return {**summary, "valid": False, "errors": [reason], **({"conflicts": conflicts} if conflicts else {})}
        solution = scip.getBestSol()
        full = {variable.name: float(scip.getSolVal(solution, variable)) for variable in variables}
    finally:
        scip.freeProb()
    checked = check_solution(model, full)
    return {**summary, "valid": checked["valid"], "errors": checked["errors"], "objective": checked["objective"],
            "max_row_violation": checked.get("max_row_violation")}


def conflict_rows(path: Path, model: dict, values: dict, time_limit: float = 30, limit: int = 6) -> dict | None:
    """Diagnose an impossible witness completion with an elastic model.

    The given values stay fixed, every row gets nonnegative slacks, and SCIP minimizes the total
    slack. Rows with positive slack are those the fixed values force to break, with the activity
    shift each one needs. This is a diagnosis for repair feedback, never a certificate.
    """
    from pyscipopt import Model, quicksum

    rows = {row["name"]: row for row in model["rows"]}
    scip = Model()
    scip.hideOutput()
    try:
        scip.readProblem(str(path))
        for variable in scip.getVars():
            if variable.name in values:
                value = float(values[variable.name])
                if variable.vtype() in ("BINARY", "INTEGER", "IMPLINT"):
                    value = float(round(value))
                scip.chgVarLb(variable, value)
                scip.chgVarUb(variable, value)
        slacks = []
        for index, constraint in enumerate(scip.getConss()):
            if constraint.getConshdlrName() != "linear":
                continue
            plus = scip.addVar(name=f"elastic_plus_{index}", lb=0.0)
            minus = scip.addVar(name=f"elastic_minus_{index}", lb=0.0)
            scip.addConsCoeff(constraint, plus, 1.0)
            scip.addConsCoeff(constraint, minus, -1.0)
            slacks.append((constraint.name, plus, minus))
        # setObjective clears the original objective: only total row violation counts.
        scip.setObjective(quicksum(v for _, plus, minus in slacks for v in (plus, minus)), "minimize")
        scip.setRealParam("limits/time", float(time_limit))
        scip.setIntParam("parallel/maxnthreads", 1)
        optimize(scip)
        if scip.getNSols() == 0:
            return None
        solution = scip.getBestSol()
        shifts = [(name, scip.getSolVal(solution, plus) - scip.getSolVal(solution, minus)) for name, plus, minus in slacks]
        status = str(scip.getStatus())
    except Exception:
        return None
    finally:
        scip.freeProb()
    broken = sorted(((name, shift) for name, shift in shifts if abs(shift) > ABS_TOL), key=lambda item: -abs(item[1]))
    described = []
    for name, shift in broken[:limit]:
        row = rows.get(name, {"coefficients": {}, "lower": None, "upper": None})
        terms = [f"{var}={values[var]!r}" if var in values else f"{var}(free)" for var in islice(row["coefficients"], 8)]
        more = len(row["coefficients"]) - len(terms)
        described.append(f"{name} shift {shift:+.6g} (lower={row['lower']}, upper={row['upper']}; "
                         + ", ".join(terms) + (f", ... {more} more" if more > 0 else "") + ")")
    return {"status": status, "broken_rows": len(broken), "total_violation": math.fsum(abs(s) for _, s in broken),
            "rows": described}


def _solver_statistics(model, objective) -> dict:
    """Presolve and root-node statistics; unavailable values are recorded as null."""
    def safe(getter, *args):
        try:
            value = float(getter(*args))
        except Exception:
            return None
        return value if math.isfinite(value) and not model.isInfinity(abs(value)) else None

    original_vars, original_rows = model.getNVars(transformed=False), model.getNConss(transformed=False)
    presolved_vars, presolved_rows = safe(model.getNVars, True), safe(model.getNConss, True)
    root = safe(model.getDualboundRoot)
    root_gap = None
    if root is not None and objective is not None:
        root_gap = abs(objective - root) / max(abs(objective), abs(root), 1e-9)
    return {"presolve": {"seconds": safe(model.getPresolvingTime),
                         "variables_after": int(presolved_vars) if presolved_vars is not None else None,
                         "constraints_after": int(presolved_rows) if presolved_rows is not None else None,
                         "variables_removed_fraction": (1 - presolved_vars / original_vars) if presolved_vars is not None and original_vars else None,
                         "constraints_removed_fraction": (1 - presolved_rows / original_rows) if presolved_rows is not None and original_rows else None},
            "root_dual_bound": root, "root_gap": root_gap, "first_primal_bound": safe(model.getFirstPrimalBound),
            "lp_iterations": safe(model.getNLPIterations), "max_depth": safe(model.getMaxDepth),
            "cuts_applied": safe(model.getNCutsApplied)}


def lp_relaxation(path: Path, objective, time_limit: float) -> dict:
    """Bound from the continuous relaxation and the resulting integrality gap."""
    from pyscipopt import Model

    model = Model()
    model.hideOutput()
    try:
        model.readProblem(str(path))
        for variable in model.getVars():
            if variable.vtype() != "CONTINUOUS":
                model.chgVarType(variable, "C")
        model.setRealParam("limits/time", float(time_limit))
        model.setIntParam("parallel/maxnthreads", 1)
        optimize(model)
        if str(model.getStatus()) != "optimal":
            return {"status": str(model.getStatus()), "bound": None, "integrality_gap": None}
        bound = float(model.getObjVal())
        gap = abs(objective - bound) / max(abs(objective), abs(bound), 1e-9) if objective is not None else None
        return {"status": "optimal", "bound": bound, "integrality_gap": gap}
    finally:
        model.freeProb()


# Solver statuses in the SCIP vocabulary used by audits, difficulty tiers and witness handling.
_AUDIT_STATUS = {"optimal": "optimal", "time_limit": "timelimit", "infeasible": "infeasible",
                 "unbounded": "unbounded", "infeasible_or_unbounded": "inforunbd"}


# Objective coefficients beyond this magnitude leave a solver too few digits: COPT reported a 20-variable number
# partitioning QUBO with coefficients near 1e12 unbounded.
NUMERIC_LIMIT = 1e9


def numerical_failure(snapshot: dict, status: str, label: str) -> dict | None:
    """The audit of a solve that calls a model unbounded although every variable has finite bounds: the solve failed
    numerically, and the data have to bring the coefficients into range. None for any other solve."""
    variables = snapshot.get("variables") or []
    if status not in ("unbounded", "inforunbd") or not variables or not all(
            item.get("lower") is not None and item.get("upper") is not None for item in variables):
        return None
    largest = max([abs(float(item.get("objective") or 0.0)) for item in variables]
                  + [abs(float(entry[2])) for entry in snapshot.get("quadratic") or []])
    return {"status": "numerical", "repairable": True, "incumbent_validation": "not_available", "optimality_proven": False,
            "errors": [f"{label} reports this instance {status} although every variable has finite bounds, so the solve "
                       f"failed numerically: the objective's coefficients reach {largest:.3g}. Keep the problem as "
                       f"defined and bring every coefficient below {NUMERIC_LIMIT:.0e} in magnitude: smaller data "
                       "ranges, or a smaller default for the parameter that sets them."]}


def audit_mps(path: Path, expected: dict, time_limit: float = 30, *, solve: bool = True, solver: str = "scip") -> dict:
    """Reload, compare and solve an MPS in a compute job, then check its incumbent.

    With ``solve=False`` only the MPS roundtrip is checked (sampled large batches). SCIP always
    reloads the file for the roundtrip comparison; ``solver`` chooses who solves it (see
    ``solvers``). Every incumbent is rechecked here with exact arithmetic, whichever solver found it.
    """
    if not compute_job_id():
        raise RuntimeError("Generic model auditing must run inside a compute job")
    if not 0 < _finite(time_limit, "Solve time limit") <= 600:
        raise ValueError("Solve time limit must be greater than zero and at most 600 seconds")
    if expected.get("form") == "sdp":
        from . import sdp, solvers

        # The run's solver when it solves SDPs (COPT), else the SDP collection's default, BRISK.
        return sdp.audit(path, expected, time_limit, solve_model=solve,
                         solver=solver if solver in solvers.SDP_SOLVERS else None)
    from pyscipopt import Model

    from . import solvers

    model = Model()
    model.hideOutput()
    try:
        model.readProblem(str(path))
        snapshot = extract_model(model, collection_of(expected))
        roundtrip = compare_models(expected, snapshot)
        report = {"valid": False, "status": "failed", "repairable": True,
                  "mps_roundtrip": roundtrip, **snapshot["dimensions"],
                  "domain_validation": "not_available", "source_alignment": "agent_reviewed"}
        if not roundtrip["valid"]:
            report["errors"] = roundtrip["errors"]
            return report
        if not solve:
            report.update({"valid": True, "status": "passed", "solver_status": "not_run", "has_incumbent": None,
                           "incumbent_validation": "not_run", "optimality_proven": False, "errors": []})
            return report
        if solver == "scip":
            import pyscipopt

            model.setRealParam("limits/time", float(time_limit))
            model.setIntParam("parallel/maxnthreads", 1)
            model.setIntParam("lp/threads", 1)
            optimize(model)
            status = str(model.getStatus())

            def finite_or_none(value):
                value = float(value)
                return value if math.isfinite(value) and not model.isInfinity(abs(value)) else None

            has_incumbent = model.getNSols() > 0
            report.update({"solver": {"name": "scip", "version": pyscipopt.__version__}, "solver_status": status,
                           "has_incumbent": has_incumbent, "solve_seconds": float(model.getSolvingTime()),
                           "nodes": int(model.getNNodes()), "dual_bound": finite_or_none(model.getDualbound()),
                           "gap": finite_or_none(model.getGap())})
            values = objective = None
            if has_incumbent:
                best = model.getBestSol()
                values = {variable.name: float(model.getSolVal(best, variable)) for variable in model.getVars(transformed=False)}
                objective = float(model.getSolObjVal(best, original=True))
            report.update(_solver_statistics(model, float(model.getObjVal()) if has_incumbent else None))
            label = "SCIP"
        else:
            result = solvers.solve(solver, path, float(time_limit), threads=1, with_values=True)
            status = _AUDIT_STATUS.get(result["status"], result["raw_status"])
            has_incumbent = bool(result["has_solution"] and result.get("values") is not None)
            values, objective = (result["values"], result["objective"]) if has_incumbent else (None, None)
            report.update({"solver": {"name": solver, "version": result.get("version")}, "solver_status": status,
                           "has_incumbent": has_incumbent, "solve_seconds": result["seconds"], "nodes": result["nodes"],
                           "dual_bound": result["dual_bound"], "gap": result["gap"]})
            label = solver
        report["optimality_proven"] = status == "optimal"
        # A MILP's integrality gap. Not a QP's: SCIP's continuous relaxation of a mixed-integer QPS epigraph aborted the
        # process (a unit-commitment MIQP).
        if objective is not None and snapshot["dimensions"]["integer_variables"] and "quadratic" not in snapshot:
            report["lp_relaxation"] = lp_relaxation(path, objective, min(30.0, float(time_limit)))
        if status == "infeasible":
            # A proven-infeasible instance points to the data recipe. The orchestrator may
            # request a data-only repair; build_model must stay unchanged.
            report.update({"status": "infeasible", "repairable": "data_only", "incumbent_validation": "not_available",
                           "errors": [f"{label} proved this generated instance infeasible. Repair the data recipe so generated "
                                      "data admit a feasible solution; do not weaken or remove model constraints."]})
            return report
        failed = numerical_failure(snapshot, status, label)
        if failed is not None:
            report.update(failed)
            return report
        if not has_incumbent:
            report.update({"status": "inconclusive", "repairable": False,
                           "incumbent_validation": "not_available", "optimality_proven": False,
                           "errors": ["No incumbent is available. Solver status does not authorize weakening the source model."]})
            return report
        # A QP solve stopped before proving optimality is judged by the point it returns: COPT's incumbent value of a
        # continuous nonconvex QP at its time limit can differ from the objective of the point it hands back (a graph
        # bisection QP reported 2185.3 for a point whose objective, by COPT itself, is 1569.1).
        unfinished_qp = "quadratic" in snapshot and status != "optimal"
        checked = check_solution(snapshot, values, None if unfinished_qp else objective)
        if unfinished_qp and checked["objective"] is not None:
            if objective is not None and not math.isclose(objective, checked["objective"], rel_tol=QUADRATIC_REL_TOL,
                                                          abs_tol=ABS_TOL):
                report["reported_objective"] = objective
            objective = checked["objective"]
        report.update({"valid": checked["valid"], "status": "passed" if checked["valid"] else "failed",
                       "incumbent_validation": "passed" if checked["valid"] else "failed",
                       "objective": objective if objective is not None and math.isfinite(objective) else None,
                       "independent_objective": checked["objective"],
                       "values": {name: value if math.isfinite(value) else None for name, value in values.items()},
                       "optimality_proven": status == "optimal" and checked["valid"],
                       "solution_check": checked, "errors": checked["errors"]})
        if status in {"unbounded", "inforunbd"}:
            report.update({"valid": False, "status": "inconclusive", "repairable": False,
                           "errors": ["Solver reported an unbounded or ambiguous model; no formulation-changing repair is permitted."]})
        return report
    finally:
        model.freeProb()
