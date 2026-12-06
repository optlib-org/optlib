"""Semidefinite programs: the model an SDP generator's build_model returns, its SDPA file, its solve and the check of
a solution, independent of generated code.

build_model returns its model as plain data (``library/formats.py``, ``sdp_standard``). ``extract`` checks it and
gives the snapshot the worker keeps: the same form with names checked, terms merged and sorted, and its dimensions.
The model file is SDPA sparse text; ``audit`` reads it back, solves it with an interior-point SDP solver through
``solvers`` (BRISK by default; COPT when the run names it, in a broker outside the sandbox where its license lies) and
checks the solution against the snapshot with Python and NumPy arithmetic: every constraint, every scalar bound and the
smallest eigenvalue of every matrix variable. Solving runs only inside a compute job.
"""
from __future__ import annotations

import math
from pathlib import Path

from .generic_validation import _finite, _name, canonical_json, compute_job_id, digest, formats

MAX_MATRIX_SIZE = 5_000
MAX_ENTRIES = 5_000_000  # matrix entries on and above the diagonal, with the scalars
MAX_CONSTRAINTS = 1_000_000
MAX_TERMS = 20_000_000
ABS_TOL = 1e-6
REL_TOL = 1e-6  # the objective recomputed against the solver's
DIMACS_TOL = 1e-5  # the DIMACS primal errors a solution may reach; the benchmarks flag a solver's result above 1e-4
SOLVER = "brisk"  # the SDP collection's solver; COPT (``solvers.SDP_SOLVERS``) when a run names it
SOLVER_NAMES = {"brisk": "BRISK", "copt": "COPT"}
# Each solver's raw status for a solution short of its tolerances, and for numerical trouble without a solution.
IMPRECISE = {"copt": "7", "brisk": "SOLVED TO REDUCED ACCURACY"}
NUMERICAL = {"copt": "5", "brisk": "NUMERICAL DIFFICULTIES"}
# What the solvers finish in several seconds (a Lovász theta SDP of 300 vertices, a 300-row matrix with 3,000
# constraints, takes COPT about 7 s and BRISK about half of that), and the phrase that makes a time-limited solve a
# size-limit failure.
SOLVABLE = "a 300-row matrix variable with 3,000 sparse constraints takes the solver several seconds"
TOO_LARGE = "too large for the validation solver"
# A larger matrix variable is not given to the solver at all: it checks its time limit between iterations, and an
# iteration on a matrix this large takes longer than a validation solve may.
SOLVER_MAX_SIZE = 1_500


def extract(model) -> dict:
    """Check the plain-data model build_model returned and canonicalize it (see ``formats.sdp_standard``)."""
    if not isinstance(model, dict):
        raise ValueError("An SDP's build_model must return its model as a dict with keys sense, matrices, scalars, "
                         "objective and constraints")
    unknown = set(model) - {"sense", "matrices", "scalars", "objective", "constraints"}
    if unknown:
        raise ValueError(f"The model has unknown keys {sorted(unknown)}; it has sense, matrices, scalars, objective "
                         "and constraints")
    sense = model.get("sense")
    if sense not in ("minimize", "maximize"):
        raise ValueError("The model's sense must be minimize or maximize")
    matrices, sizes, names = [], {}, set()
    for item in model.get("matrices") or []:
        name = _name(item.get("name") if isinstance(item, dict) else None, "Matrix name")
        if not name[0].isupper():
            raise ValueError(f"Matrix variable {name!r} must be named with a capital letter first (X, S), as a "
                             "semidefinite variable is written; scalars take lowercase names")
        size = item.get("size")
        if type(size) is not int or not 1 <= size <= MAX_MATRIX_SIZE:
            raise ValueError(f"Matrix {name} must have an integer size from 1 to {MAX_MATRIX_SIZE:,}")
        if name in names:
            raise ValueError(f"The model names {name} twice")
        names.add(name)
        sizes[name] = size
        matrices.append({"name": name, "size": size})
    if not matrices:
        raise ValueError("An SDP needs at least one matrix variable (matrices: [{name, size}])")
    scalars = []
    for item in model.get("scalars") or []:
        name = _name(item.get("name") if isinstance(item, dict) else None, "Scalar name")
        if not name[0].islower():
            raise ValueError(f"Scalar variable {name!r} must be named with a lowercase letter first (t, y_3); capital "
                             "names are for matrix variables")
        if name in names:
            raise ValueError(f"The model names {name} twice")
        names.add(name)
        lower, upper = (None if item.get(key) is None else _finite(item.get(key), f"Bound of scalar {name}")
                        for key in ("lower", "upper"))
        if lower is not None and upper is not None and lower > upper:
            raise ValueError(f"Scalar {name} has a lower bound above its upper bound")
        scalars.append({"name": name, "lower": lower, "upper": upper})
    entries = sum(size * (size + 1) // 2 for size in sizes.values()) + len(scalars)
    if entries > MAX_ENTRIES:
        raise ValueError(f"The model has {entries:,} matrix entries and scalars, more than {MAX_ENTRIES:,}; lower the "
                         "default sizes")
    scalar_names = {item["name"] for item in scalars}
    counted = [0]

    def terms(found, where: str) -> list:
        if not isinstance(found, list):
            raise ValueError(f"The terms of {where} must be a list of [ref, coefficient]")
        merged: dict = {}
        for term in found:
            if not (isinstance(term, list) and len(term) == 2):
                raise ValueError(f"A term of {where} must be [ref, coefficient]; found {str(term)[:80]}")
            ref, coefficient = term
            coefficient = _finite(coefficient, f"Coefficient in {where}")
            if isinstance(ref, str):
                if ref not in scalar_names:
                    raise ValueError(f"{where} refers to {ref!r}, which is no scalar of the model")
                key = (ref,)
            else:
                if not (isinstance(ref, list) and len(ref) == 3 and ref[0] in sizes
                        and all(type(index) is int for index in ref[1:])):
                    raise ValueError(f"{where} has the reference {str(ref)[:80]}; a reference is a scalar's name or "
                                     "[matrix name, i, j] with integer indices")
                i, j = sorted(ref[1:])
                if not 0 <= i <= j < sizes[ref[0]]:
                    raise ValueError(f"{where} refers to entry ({ref[1]}, {ref[2]}) of {ref[0]}, which has size "
                                     f"{sizes[ref[0]]} (indices start at 0)")
                key = (ref[0], i, j)
            merged[key] = merged.get(key, 0.0) + coefficient
        counted[0] += len(merged)
        if counted[0] > MAX_TERMS:
            raise ValueError(f"The model has more than {MAX_TERMS:,} terms; lower the default sizes")
        ordered = sorted(merged.items(), key=lambda item: (len(item[0]) == 1, item[0][0], item[0][1:]))
        return [[key[0] if len(key) == 1 else list(key), value] for key, value in ordered if value != 0]

    objective = model.get("objective")
    if not isinstance(objective, dict) or set(objective) - {"constant", "terms"}:
        raise ValueError("The objective must be {constant, terms}")
    objective = {"constant": _finite(objective.get("constant") or 0.0, "Objective constant"),
                 "terms": terms(objective.get("terms") or [], "the objective")}
    constraints, rows = [], set()
    for item in model.get("constraints") or []:
        name = _name(item.get("name") if isinstance(item, dict) else None, "Constraint name")
        if name in rows:
            raise ValueError(f"The model names constraint {name} twice")
        rows.add(name)
        lower, upper = (None if item.get(key) is None else _finite(item.get(key), f"Side of constraint {name}")
                        for key in ("lower", "upper"))
        if lower is None and upper is None:
            raise ValueError(f"Constraint {name} has no finite side")
        if lower is not None and upper is not None and lower > upper:
            raise ValueError(f"Constraint {name} has its lower side above its upper side")
        found = terms(item.get("terms"), f"constraint {name}")
        if not found:
            raise ValueError(f"Constraint {name} has no variable terms")
        constraints.append({"name": name, "lower": lower, "upper": upper, "terms": found})
        if len(constraints) > MAX_CONSTRAINTS:
            raise ValueError(f"The model has more than {MAX_CONSTRAINTS:,} constraints; lower the default sizes")
    constraints.sort(key=lambda row: row["name"])
    return {"schema_version": 1, "form": "sdp", "sense": sense, "matrices": matrices, "scalars": scalars,
            "objective": objective, "constraints": constraints,
            "dimensions": {"variables": entries, "constraints": len(constraints), "nonzeros": counted[0],
                           "integer_variables": 0, "matrices": len(matrices),
                           "largest_matrix": max(sizes.values()), "scalars": len(scalars)}}


def form_of(snapshot: dict) -> dict:
    return {key: snapshot[key] for key in ("sense", "matrices", "scalars", "objective", "constraints")}


def fingerprint(snapshot: dict) -> str:
    """The model's numbers without its names: matrix sizes, scalar bounds and every term by position."""
    position = {item["name"]: index for index, item in enumerate(snapshot["matrices"])}
    scalar = {item["name"]: index for index, item in enumerate(snapshot["scalars"])}

    def anonymous(terms):
        # A scalar as block -1 with its position, so that a row of scalars and matrix entries sorts by numbers alone.
        return sorted([[-1, scalar[ref], 0] if isinstance(ref, str) else [position[ref[0]], ref[1], ref[2]], value]
                      for ref, value in terms)

    return digest({"sense": snapshot["sense"], "sizes": [item["size"] for item in snapshot["matrices"]],
                   "scalars": [[item["lower"], item["upper"]] for item in snapshot["scalars"]],
                   "objective": [snapshot["objective"]["constant"], anonymous(snapshot["objective"]["terms"])],
                   "constraints": sorted(([row["lower"], row["upper"], anonymous(row["terms"])]
                                          for row in snapshot["constraints"]), key=canonical_json)})


def write(snapshot: dict, path: Path) -> dict:
    """Write the model's SDPA file; its SDPA data."""
    return formats().write_sdpa(form_of(snapshot), path)


def features(snapshot: dict) -> dict:
    dimensions = snapshot["dimensions"]
    equalities = sum(row["lower"] is not None and row["lower"] == row["upper"] for row in snapshot["constraints"])
    return {"sense": snapshot["sense"],
            "sizes": {"variables": dimensions["variables"], "constraints": dimensions["constraints"],
                      "nonzeros": dimensions["nonzeros"]},
            "matrices": [item["size"] for item in snapshot["matrices"]], "scalars": len(snapshot["scalars"]),
            "equality_rows": equalities,
            "row_length": {"mean": dimensions["nonzeros"] / max(1, dimensions["constraints"]),
                           "max": max((len(row["terms"]) for row in snapshot["constraints"]), default=0)},
            "objective": {"nonzeros": len(snapshot["objective"]["terms"])}}


# ------------------------------------------------------------------------------------------------------------ solving
def raw_is(result: dict, statuses: dict) -> bool:
    """Whether a solver's raw status is the one ``statuses`` gives for that solver (``IMPRECISE``, ``NUMERICAL``)."""
    expected = statuses.get(result.get("solver"))
    return bool(expected) and str(result.get("raw_status") or "").upper().startswith(expected)


def solve(path: Path, time_limit: float, solver: str | None = None) -> dict:
    """Solve an SDPA file, maximize <F0, Y> subject to <Fi, Y> = ci, Y positive semidefinite, with ``solver`` (default
    ``SOLVER``). Its status (optimal, imprecise, time_limit, infeasible, unbounded or other), whether the solver met
    numerical trouble, the SDPA objective <F0, Y>, seconds, iterations, and Y's blocks (a semidefinite block as a full
    matrix, the diagonal block as a list), empty without a solution."""
    from . import solvers

    name = solver or SOLVER
    data = formats().read_sdpa(Path(path).read_text())
    if max(data["blocks"]) > SOLVER_MAX_SIZE:
        return {"solver": name, "version": None, "raw_status": "TooLarge", "status": "time_limit", "objective": None,
                "dual_bound": None, "seconds": 0.0, "iterations": 0, "blocks": [], "numerical": False}
    result = solvers.solve_file_as_is(name, Path(path), time_limit, threads=1, with_values=True)
    # A solution short of the solver's tolerances (COPT's status 7, BRISK's reduced accuracy, or BRISK's numerical
    # difficulties with a point), as an ill-conditioned SDP (a moment relaxation) often ends with: the solution is
    # checked like any other, and the status says it is not proven optimal.
    imprecise = raw_is(result, IMPRECISE) or (raw_is(result, NUMERICAL) and bool((result.get("values") or {}).get("blocks")))
    blocks = (result.get("values") or {}).get("blocks") or [] if result["status"] == "optimal" or imprecise else []
    return {"solver": result.get("solver") or name, "version": result.get("version"), "raw_status": result["raw_status"],
            "status": "imprecise" if imprecise else result["status"], "objective": result["objective"] if blocks else None,
            "dual_bound": result.get("dual_bound") if blocks and not imprecise else None, "seconds": result["seconds"],
            "iterations": result.get("nodes") or 0, "blocks": blocks, "numerical": raw_is(result, NUMERICAL)}


def recover(snapshot: dict, standard: dict, blocks: list) -> tuple[dict, dict]:
    """The model's matrix variables and scalars from the solver's blocks."""
    matrices = {name: blocks[index] for index, name in enumerate(standard["matrices"])}
    diagonal = blocks[len(standard["matrices"])] if standard["diagonal"] else []
    matrices.update({name: [[diagonal[entry]]] for name, entry in (standard.get("unit_matrices") or {}).items()})
    scalars = {name: constant + math.fsum(factor * diagonal[entry] for entry, factor in parts)
               for name, (constant, parts) in standard["scalars"].items()}
    return matrices, scalars


def check(snapshot: dict, matrices: dict, scalars: dict, objective: float | None = None) -> dict:
    """A solution checked against the model, without the solver, by the primal error measures of the 7th DIMACS
    Challenge: err1 = ||violations of the constraints and scalar bounds||_2 / (1 + ||b||_1) and err2 = max(0, -smallest
    eigenvalue of a matrix variable) / (1 + ||b||_1), b the finite sides, each at most DIMACS_TOL (an interior-point
    solver meets its rows to a precision relative to the data as a whole, not row by row); and the objective
    recomputed. The rows that violate most are reported when err1 fails."""
    import numpy as np

    errors = []

    def value(ref):
        return scalars[ref] if isinstance(ref, str) else matrices[ref[0]][ref[1]][ref[2]]

    def activity(terms):
        return math.fsum(coefficient * value(ref) for ref, coefficient in terms)

    violations, sides, worst_row, worst_bound = [], [], [], 0.0
    for row in snapshot["constraints"]:
        found = activity(row["terms"])
        violation = max(0.0, (row["lower"] - found) if row["lower"] is not None else 0.0,
                        (found - row["upper"]) if row["upper"] is not None else 0.0)
        violations.append(violation)
        sides.append(max(abs(side) for side in (row["lower"], row["upper"]) if side is not None))
        worst_row.append((violation, row["name"], found, row["lower"], row["upper"]))
    for item in snapshot["scalars"]:
        found = scalars[item["name"]]
        violation = max(0.0, (item["lower"] - found) if item["lower"] is not None else 0.0,
                        (found - item["upper"]) if item["upper"] is not None else 0.0)
        violations.append(violation)
        worst_bound = max(worst_bound, violation)
        sides += [abs(bound) for bound in (item["lower"], item["upper"]) if bound is not None]
    scale = 1.0 + math.fsum(sides)
    err1 = float(np.linalg.norm(violations)) / scale if violations else 0.0
    if err1 > DIMACS_TOL:
        errors.append(f"The solution violates the constraints: DIMACS error 1 (||violations||_2 / (1 + ||b||_1)) is "
                      f"{err1:.3g}, more than {DIMACS_TOL:g}")
        for violation, name, found, lower, upper in sorted(worst_row, reverse=True)[:5]:
            if violation > 0:
                errors.append(f"Constraint violated: {name}; activity={found!r}, lower={lower}, upper={upper}")
    eigenvalues, err2 = {}, 0.0
    for item in snapshot["matrices"]:
        smallest = float(np.linalg.eigvalsh(np.asarray(matrices[item["name"]], dtype=float))[0])
        eigenvalues[item["name"]] = smallest
        err2 = max(err2, max(0.0, -smallest) / scale)
        if max(0.0, -smallest) / scale > DIMACS_TOL:
            errors.append(f"Matrix {item['name']} is not positive semidefinite: smallest eigenvalue {smallest!r}")
    recomputed = snapshot["objective"]["constant"] + activity(snapshot["objective"]["terms"])
    if objective is not None and not math.isclose(recomputed, objective, rel_tol=REL_TOL, abs_tol=ABS_TOL):
        errors.append(f"Solver objective {objective!r} and recomputed objective {recomputed!r} differ")
    largest = max(worst_row, default=(0.0,))[0]
    return {"valid": not errors, "errors": errors[:20], "objective": recomputed,
            "dimacs": {"err1": err1, "err2": err2, "tolerance": DIMACS_TOL},
            "max_row_violation": largest, "max_bound_violation": worst_bound, "smallest_eigenvalues": eigenvalues,
            "scope": "Feasibility in the recorded SDP model; domain semantics are not independently verified"}


def solve_file(path: Path, time_limit: float, solver: str | None = None, with_values: bool = False) -> dict:
    """Solve an SDPA file written by ``write`` with ``solver`` (default ``SOLVER``): the model's objective (its sense
    and constant applied) and dual bound, as ``solvers.solve`` reports a MILP's; with ``with_values``, Y's blocks
    (``{"blocks": [...]}``)."""
    if not compute_job_id():
        raise RuntimeError("SDP solving must run inside a compute job")
    data = formats().read_sdpa(Path(path).read_text())
    solved = solve(path, time_limit, solver)
    sign, constant = data["sign"] or 1.0, data["constant"]
    convert = (lambda value: None if value is None else sign * value + constant)
    return {**{key: solved[key] for key in ("solver", "version", "raw_status", "status", "seconds")},
            "objective": convert(solved["objective"]), "dual_bound": convert(solved["dual_bound"]),
            "has_solution": solved["objective"] is not None, "gap": None, "nodes": solved["iterations"],
            "sense": "maximize" if sign > 0 else "minimize",
            "values": {"blocks": solved["blocks"]} if with_values and solved["blocks"] else None}


def audit(path: Path, expected: dict, time_limit: float = 30, *, solve_model: bool = True,
          solver: str | None = None) -> dict:
    """Read an SDPA file back, compare it with the SDPA data of the expected model, solve it with ``solver`` (default
    ``SOLVER``) and check the solution against the model; the keys of ``generic_validation.audit_mps``."""
    if not compute_job_id():
        raise RuntimeError("SDP auditing must run inside a compute job")
    standard = formats().sdp_standard(form_of(expected))
    read = formats().read_sdpa(Path(path).read_text())
    errors = [f"SDPA {key} differ" for key in ("blocks", "c") if read[key] != standard[key]]
    if len(read["entries"]) != len(standard["entries"]) or any(
            left[:4] != right[:4] or not math.isclose(left[4], right[4], rel_tol=1e-12, abs_tol=0)
            for left, right in zip(read["entries"], standard["entries"])):
        errors.append("SDPA entries differ")
    roundtrip = {"valid": not errors, "errors": errors}
    report = {"valid": False, "status": "failed", "repairable": True, "mps_roundtrip": roundtrip,
              **expected["dimensions"], "domain_validation": "not_available", "source_alignment": "agent_reviewed"}
    if errors:
        report["errors"] = errors
        return report
    if not solve_model:
        report.update(valid=True, status="passed", solver_status="not_run", has_incumbent=None,
                      incumbent_validation="not_run", optimality_proven=False, errors=[])
        return report
    solved = solve(path, time_limit, solver)
    shown = SOLVER_NAMES.get(solved["solver"], solved["solver"])
    report.update({"solver": {"name": solved["solver"], "version": solved["version"]}, "solver_status": solved["status"],
                   "raw_status": solved["raw_status"], "has_incumbent": bool(solved["blocks"]),
                   "solve_seconds": solved["seconds"], "nodes": solved["iterations"], "gap": None})
    sign, constant = standard["sign"], standard["constant"]
    if solved["status"] == "infeasible":
        report.update(status="infeasible", repairable="data_only", incumbent_validation="not_available",
                      optimality_proven=False, errors=[
                          f"{shown} found this generated instance infeasible. Repair the data recipe so generated data "
                          "admit a feasible solution; do not weaken or remove model constraints."])
        return report
    if solved["status"] == "time_limit":
        # A default instance the solver cannot finish is too large to validate: a repair lowers the size defaults.
        largest = max(item["size"] for item in expected["matrices"])
        report.update(status="inconclusive", repairable=True, incumbent_validation="not_available",
                      optimality_proven=False, errors=[
                          (f"{shown} did not finish within the {time_limit:g} s solve limit" if solved["raw_status"] != "TooLarge"
                           else f"{shown} is given matrix variables of at most {SOLVER_MAX_SIZE:,} rows")
                          + f": the instance, whose largest matrix variable has {largest:,} rows and which has "
                          f"{expected['dimensions']['constraints']:,} constraints, is {TOO_LARGE}. Lower the size defaults "
                          f"to a solve of several seconds ({SOLVABLE}). The scale grows instances past the defaults."])
        return report
    if not solved["blocks"] and solved["numerical"]:
        # Numerical trouble on a default instance points to its data (scaling, no interior), which a repair can change.
        report.update(status="inconclusive", repairable=True, incumbent_validation="not_available",
                      optimality_proven=False, errors=[
                          f"{shown} stopped with numerical trouble ({solved['raw_status']}) and no solution on this "
                          "instance: its data may "
                          "span many orders of magnitude, or the problem may have no strictly feasible point (an "
                          "equality that fixes a matrix entry on a face of the cone). Scale the data the recipe draws, "
                          "and keep the instances strictly feasible where the problem states they are; do not weaken "
                          "the model."])
        return report
    if not solved["blocks"]:
        report.update(status="inconclusive", repairable=False, incumbent_validation="not_available",
                      optimality_proven=False,
                      errors=[f"{shown} returned no solution (status {solved['raw_status']}). Solver status does not authorize "
                              "weakening the source model."])
        return report
    objective = sign * solved["objective"] + constant
    bound = sign * solved["dual_bound"] + constant if solved["dual_bound"] is not None else None
    matrices, scalars = recover(expected, standard, solved["blocks"])
    checked = check(expected, matrices, scalars, objective)
    total = sum(item["size"] ** 2 for item in expected["matrices"])
    report.update({"valid": checked["valid"], "status": "passed" if checked["valid"] else "failed",
                   "incumbent_validation": "passed" if checked["valid"] else "failed", "objective": objective,
                   "dual_bound": bound, "independent_objective": checked["objective"],
                   "values": {"matrices": matrices, "scalars": scalars} if total <= 250_000 else None,
                   "optimality_proven": checked["valid"] and solved["status"] == "optimal", "solution_check": checked,
                   "errors": checked["errors"]})
    return report
