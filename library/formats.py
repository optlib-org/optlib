"""The model files of the QP and SDP collections, written without the OPTLIB harness.

A QP generator builds a PySCIPOpt model with linear constraints and sets its quadratic objective with
``pyscipopt.recipes.nonlinear.set_nonlinear_objective``, which adds one variable and one quadratic constraint (the
epigraph). ``qp_form`` reads the objective back from them, and ``write_qps`` writes the model in QPS format: MPS with a
QUADOBJ section that holds the lower triangle of Q, the objective being c'x + 1/2 x'Qx + constant, as in the
Maros-Meszaros set.

An SDP generator's build_model returns its model as plain data (``sdp_standard`` states the form): symmetric matrix
variables that must be positive semidefinite, optional scalar variables with bounds, and linear constraints and a
linear objective over matrix entries and scalars. ``write_sdpa`` writes it in SDPA sparse format, as SDPLIB does, in
the form maximize <F0, Y> subject to <Fi, Y> = ci and Y positive semidefinite, Y block diagonal: one block per matrix
variable, then one diagonal (nonnegative) block for the scalars and the slacks of inequalities.

``generate.py`` writes each seed's model with these functions; the harness writes the models it validates with them.
"""
from __future__ import annotations

from pathlib import Path

# The variable SCIP's MPS reader adds for a QUADOBJ section (with the constraint "qmatrix"); a model solved from a QPS
# file reports it beside the model's own variables.
EPIGRAPH = "qmatrixvar"


def quadratic_objective(model) -> dict | None:
    """The quadratic objective of a PySCIPOpt model whose objective an epigraph sets, or None when the model has no
    nonlinear constraint. The epigraph is a quadratic constraint holding one variable t without bounds that appears in
    no other constraint and carries an objective coefficient w; t meets the constraint's side the objective pushes it
    toward, so the objective's terms are w/a (side - q(x) - l(x)), where a is t's coefficient. Returns the epigraph
    variable and constraint, the objective coefficients and quadratic coefficients (keyed by sorted name pairs, the
    coefficient of x_i x_j) to add, and the constant."""
    constraints = model.getConss(transformed=False)
    nonlinear = [constraint for constraint in constraints if constraint.getConshdlrName() != "linear"]
    if not nonlinear:
        return None
    if len(nonlinear) > 1 or nonlinear[0].getConshdlrName() != "nonlinear" or not model.checkQuadraticNonlinear(nonlinear[0]):
        raise ValueError("Only linear constraints and one quadratic objective are supported: set the objective with "
                         "set_nonlinear_objective(model, expression, sense) once, and write every constraint as a linear "
                         "constraint")
    constraint = nonlinear[0]
    bilinear, squares, linear = model.getTermsQuadratic(constraint)
    in_rows = {variable for other in constraints if other is not constraint
               for variable in model.getValsLinear(other)}
    candidates = [(variable, coefficient) for variable, coefficient in linear
                  if variable.getObj() != 0 and variable.vtype() == "CONTINUOUS" and variable.name not in in_rows
                  and model.isInfinity(-variable.getLbOriginal()) and model.isInfinity(variable.getUbOriginal())]
    if len(candidates) != 1:
        raise ValueError("The quadratic constraint is not an objective epigraph: set the objective with "
                         "set_nonlinear_objective(model, expression, sense) once; every constraint must be linear")
    epigraph, a = candidates[0]
    weight = epigraph.getObj()
    lower, upper = model.getLhs(constraint), model.getRhs(constraint)
    down = (model.getObjectiveSense() == "minimize") == (weight > 0)
    side, other = (lower, upper) if down == (a > 0) else (upper, lower)
    if model.isInfinity(abs(side)) or not model.isInfinity(abs(other)):
        raise ValueError("The quadratic constraint is not an objective epigraph: set the objective with "
                         "set_nonlinear_objective(model, expression, sense) once; every constraint must be linear")
    factor = weight / a
    objective: dict[str, float] = {}
    quadratic: dict[tuple[str, str], float] = {}

    def add(table, key, value):
        table[key] = table.get(key, 0.0) - factor * value

    for variable, square, coefficient in squares:
        add(quadratic, (variable.name, variable.name), square)
        if coefficient:
            add(objective, variable.name, coefficient)
    for first, second, coefficient in bilinear:
        add(quadratic, tuple(sorted((first.name, second.name))), coefficient)
    for variable, coefficient in linear:
        if variable.name != epigraph.name:
            add(objective, variable.name, coefficient)
    return {"variable": epigraph.name, "constraint": constraint.name, "objective": objective,
            "quadratic": {key: value for key, value in quadratic.items() if value != 0}, "offset": factor * side}


def qp_form(model) -> dict:
    """A PySCIPOpt model with linear constraints and a quadratic objective as the form ``write_qps`` takes: sense,
    objective_offset, variables ({name, type, lower, upper, objective}; None bounds are infinite), rows ({name, lower,
    upper, coefficients}) and quadratic ([name_i, name_j, q] with name_i <= name_j: q is the coefficient of x_i x_j)."""
    folded = quadratic_objective(model) or {"variable": None, "constraint": None, "objective": {}, "quadratic": {},
                                            "offset": 0.0}

    def bound(value):
        return None if model.isInfinity(abs(value)) else float(value)

    variables = []
    for variable in model.getVars(transformed=False):
        if variable.name == folded["variable"]:
            continue
        kind = variable.vtype()
        lower, upper = bound(variable.getLbOriginal()), bound(variable.getUbOriginal())
        if kind != "CONTINUOUS":
            kind = "BINARY" if lower is not None and upper is not None and lower >= 0 and upper <= 1 else "INTEGER"
        variables.append({"name": variable.name, "type": kind, "lower": lower, "upper": upper,
                          "objective": variable.getObj() + folded["objective"].get(variable.name, 0.0)})
    rows = [{"name": constraint.name, "lower": bound(model.getLhs(constraint)), "upper": bound(model.getRhs(constraint)),
             "coefficients": {name: value for name, value in model.getValsLinear(constraint).items() if value != 0}}
            for constraint in model.getConss(transformed=False) if constraint.name != folded["constraint"]]
    return {"sense": model.getObjectiveSense(), "objective_offset": model.getObjoffset(original=True) + folded["offset"],
            "variables": sorted(variables, key=lambda item: item["name"]), "rows": sorted(rows, key=lambda row: row["name"]),
            "quadratic": sorted([first, second, value] for (first, second), value in folded["quadratic"].items())}


def _number(value: float) -> str:
    return repr(float(value))


def qps_text(form: dict, name: str = "model") -> str:
    """The QPS text of a ``qp_form``: free MPS with every bound written out, integer columns between markers and the
    objective constant as the negated right-hand side of the objective row."""
    rows = form["rows"]
    taken = {row["name"] for row in rows}
    objective = "obj"
    while objective in taken:
        objective += "_"
    lines = [f"NAME          {name}", "OBJSENSE", "    MAX" if form["sense"] == "maximize" else "    MIN", "ROWS",
             f" N  {objective}"]
    columns: dict[str, list[tuple[str, float]]] = {variable["name"]: [] for variable in form["variables"]}
    rhs, ranges = [], []
    for row in rows:
        lower, upper = row["lower"], row["upper"]
        if lower is None and upper is None:
            raise ValueError(f"Constraint {row['name']} has no finite side")
        if lower is not None and upper is not None and lower == upper:
            kind, value = "E", lower
        elif upper is None:
            kind, value = "G", lower
        elif lower is None:
            kind, value = "L", upper
        else:
            kind, value = "G", lower
            ranges.append(f"    RNG       {row['name']}  {_number(upper - lower)}")
        lines.append(f" {kind}  {row['name']}")
        if value != 0:
            rhs.append(f"    RHS       {row['name']}  {_number(value)}")
        for variable, coefficient in row["coefficients"].items():
            columns[variable].append((row["name"], coefficient))
    lines.append("COLUMNS")
    integer = False
    for variable in form["variables"]:
        if (variable["type"] != "CONTINUOUS") != integer:
            integer = not integer
            lines.append("    MARKER    'MARKER'  " + ("'INTORG'" if integer else "'INTEND'"))
        entries = ([(objective, variable["objective"])] if variable["objective"] else []) + columns[variable["name"]]
        for row, coefficient in entries or [(objective, 0.0)]:
            lines.append(f"    {variable['name']}  {row}  {_number(coefficient)}")
    if integer:
        lines.append("    MARKER    'MARKER'  'INTEND'")
    lines.append("RHS")
    lines += rhs
    if form["objective_offset"]:
        lines.append(f"    RHS       {objective}  {_number(-form['objective_offset'])}")
    if ranges:
        lines += ["RANGES", *ranges]
    lines.append("BOUNDS")
    for variable in form["variables"]:
        name, lower, upper = variable["name"], variable["lower"], variable["upper"]
        if lower is not None and upper is not None and lower == upper:
            lines.append(f" FX BND       {name}  {_number(lower)}")
            continue
        if lower is None and upper is None:
            lines.append(f" FR BND       {name}")
            continue
        lines.append(f" MI BND       {name}" if lower is None else f" LO BND       {name}  {_number(lower)}")
        lines.append(f" PL BND       {name}" if upper is None else f" UP BND       {name}  {_number(upper)}")
    order = {variable["name"]: index for index, variable in enumerate(form["variables"])}
    if form["quadratic"]:
        lines.append("QUADOBJ")
        for first, second, value in form["quadratic"]:
            first, second = sorted((first, second), key=order.__getitem__)
            # Q's lower triangle: an off-diagonal entry once, a diagonal entry doubled (the objective holds 1/2 x'Qx).
            lines.append(f"    {first}  {second}  {_number(2 * value if first == second else value)}")
    lines.append("ENDATA")
    return "\n".join(lines) + "\n"


def write_qps(form: dict, path: Path | str, name: str = "model") -> None:
    Path(path).write_text(qps_text(form, name))


# ---------------------------------------------------------------------------------------------------------------- SDP
def sdp_standard(form: dict) -> dict:
    """The SDPA data of an SDP model given as plain data:

    - sense: "minimize" or "maximize";
    - matrices: [{name, size}], symmetric matrix variables constrained positive semidefinite;
    - scalars (optional): [{name, lower, upper}], continuous scalar variables, None for an infinite bound;
    - objective: {constant, terms}; constraints: [{name, terms, lower, upper}], None for an infinite side;
    - terms: [[ref, coefficient], ...], ref [matrix name, i, j] (0-based; the entry X[i][j], which is X[j][i]) or a
      scalar's name. A term multiplies the entry itself: coefficient c on [X, i, j] with i != j adds c * X[i][j] once.

    In SDPA's form, maximize <F0, Y> subject to <Fi, Y> = ci and Y positive semidefinite, Y holds one block per matrix
    variable and a last diagonal block of nonnegative entries: a scalar with a lower bound l is l + s, with only an
    upper bound u it is u - s, a free one s+ - s-, and a second finite bound adds a row; each finite side of an
    inequality adds a slack. An entry's coefficient c in a matrix Fi is c for a diagonal entry and c / 2 for an
    off-diagonal one (Fi is symmetric). F0 is the objective's matrix, negated for a minimization; the model's objective
    is sign * <F0, Y> + constant. Returns the blocks (SDPA's block structure, the diagonal block's size negative), c,
    the entries [matrix number, block, i, j, value] (1-based, i <= j), sign, constant, the labels of the rows and of the
    diagonal entries, and how each scalar is recovered ([constant, [[diagonal entry, coefficient], ...]])."""
    sign = 1.0 if form["sense"] == "maximize" else -1.0
    # A 1 by 1 matrix variable is a nonnegative scalar: it goes into the diagonal block (solvers such as COPT read a
    # 1 by 1 semidefinite block as an ordinary column).
    squares = [matrix for matrix in form["matrices"] if int(matrix["size"]) > 1]
    block_of = {matrix["name"]: index for index, matrix in enumerate(squares)}
    diagonal: list[str] = []

    def slack(label: str) -> tuple:
        diagonal.append(label)
        return ("diagonal", len(diagonal) - 1, len(diagonal) - 1)

    units = {matrix["name"]: slack(matrix["name"]) for matrix in form["matrices"] if int(matrix["size"]) == 1}

    scalars, rows = {}, []
    for scalar in form.get("scalars") or []:
        name, lower, upper = scalar["name"], scalar.get("lower"), scalar.get("upper")
        if lower is not None and upper is not None and lower == upper:
            scalars[name] = (float(lower), [])
        elif lower is not None:
            entry = slack(f"{name}-above-lower")
            scalars[name] = (float(lower), [(entry, 1.0)])
            if upper is not None:
                rows.append((f"{name}-upper", {entry: 1.0, slack(f"{name}-below-upper"): 1.0}, float(upper - lower)))
        elif upper is not None:
            scalars[name] = (float(upper), [(slack(f"{name}-below-upper"), -1.0)])
        else:
            scalars[name] = (0.0, [(slack(f"{name}-positive"), 1.0), (slack(f"{name}-negative"), -1.0)])

    def linear(terms) -> tuple[dict, float]:
        found, shift = {}, 0.0
        for ref, coefficient in terms:
            if isinstance(ref, str):
                constant, parts = scalars[ref]
                shift += coefficient * constant
                for entry, factor in parts:
                    found[entry] = found.get(entry, 0.0) + coefficient * factor
            else:
                name, i, j = ref
                i, j = min(i, j), max(i, j)
                key = units[name] if name in units else (block_of[name], i, j)
                found[key] = found.get(key, 0.0) + (coefficient if i == j else coefficient / 2)
        return {key: value for key, value in found.items() if value != 0}, shift

    for constraint in form["constraints"]:
        terms, shift = linear(constraint["terms"])
        name, lower, upper = constraint["name"], constraint.get("lower"), constraint.get("upper")
        if not terms:
            raise ValueError(f"Constraint {name} has no variable terms")
        if lower is not None and upper is not None and lower == upper:
            rows.append((name, terms, float(lower) - shift))
            continue
        if lower is None and upper is None:
            raise ValueError(f"Constraint {name} has no finite side")
        if lower is not None:
            rows.append((f"{name}-lower" if upper is not None else name,
                         {**terms, slack(f"{name}-above-lower"): -1.0}, float(lower) - shift))
        if upper is not None:
            rows.append((f"{name}-upper" if lower is not None else name,
                         {**terms, slack(f"{name}-below-upper"): 1.0}, float(upper) - shift))
    objective, shift = linear(form["objective"]["terms"])
    blocks = [int(matrix["size"]) for matrix in squares] + ([-len(diagonal)] if diagonal else [])
    diagonal_block = len(squares)

    def entries(number: int, terms: dict, factor: float = 1.0) -> list:
        return [[number, (diagonal_block if key[0] == "diagonal" else key[0]) + 1, key[1] + 1, key[2] + 1, factor * value]
                for key, value in terms.items()]

    found = entries(0, objective, sign)
    for number, (_, terms, _) in enumerate(rows, start=1):
        found += entries(number, terms)
    return {"sense": form["sense"], "sign": sign,
            "constant": float(form["objective"].get("constant") or 0.0) + shift, "blocks": blocks,
            "c": [rhs for _, _, rhs in rows], "entries": sorted(found), "rows": [label for label, _, _ in rows],
            "diagonal": diagonal, "matrices": [matrix["name"] for matrix in squares],
            "unit_matrices": {name: entry[1] for name, entry in units.items()},
            "scalars": {name: [constant, [[entry[1], factor] for entry, factor in parts]]
                        for name, (constant, parts) in scalars.items()}}


def sdpa_text(standard: dict, name: str = "model") -> str:
    """SDPA sparse text: comment lines, the number of constraints, of blocks, the block structure, c, then one entry
    per line (matrix number, block, i, j, value; matrix 0 is F0)."""
    lines = [f'"{name}: maximize <F0, Y> subject to <Fi, Y> = ci, Y positive semidefinite',
             f'"objective of the model: {standard["sign"]:+g} * <F0, Y> + {_number(standard["constant"])}',
             str(len(standard["c"])), str(len(standard["blocks"])), " ".join(map(str, standard["blocks"])),
             " ".join(_number(value) for value in standard["c"]) or "0"]
    lines += [f"{number} {block} {i} {j} {_number(value)}" for number, block, i, j, value in standard["entries"]]
    return "\n".join(lines) + "\n"


def write_sdpa(form: dict, path: Path | str, name: str = "model") -> dict:
    """Write an SDP model in SDPA sparse format; its SDPA data (``sdp_standard``)."""
    standard = sdp_standard(form)
    Path(path).write_text(sdpa_text(standard, name))
    return standard


def read_sdpa(text: str) -> dict:
    """The blocks, c and entries of SDPA sparse text (``sdpa_text``, or a file from SDPLIB: braces, commas and
    parentheses separate numbers as spaces do), and the objective's sign and constant when its comment states them."""
    sign, constant, numbers = None, 0.0, []
    for line in text.splitlines():
        if line.startswith(('"', "*")):
            if line.startswith('"objective of the model:'):
                parts = line.split(":", 1)[1].replace("* <F0, Y> +", " ").split()
                sign, constant = float(parts[0]), float(parts[1])
            continue
        numbers.append(line.translate(str.maketrans("{},()", "     ")).split())
    rows = [row for row in numbers if row]
    m, count = int(float(rows[0][0])), int(float(rows[1][0]))
    blocks = [int(float(value)) for value in rows[2][:count]]
    c = [float(value) for value in rows[3][:m]] if m else []
    entries = sorted([int(row[0]), int(row[1]), int(row[2]), int(row[3]), float(row[4])] for row in rows[4:])
    return {"blocks": blocks, "c": c, "entries": entries, "sign": sign, "constant": constant}


def sdp_sizes(form: dict) -> dict:
    """The numbers of variables (matrix entries on and above the diagonal, and scalars) and constraints of an SDP
    model given as plain data."""
    entries = sum(int(matrix["size"]) * (int(matrix["size"]) + 1) // 2 for matrix in form["matrices"])
    return {"variables": entries + len(form.get("scalars") or []), "constraints": len(form["constraints"])}
