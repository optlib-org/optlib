"""Generic checks must establish mathematical consistency without claiming domain truth."""
from copy import deepcopy
import os
from pathlib import Path

import pytest

from instance_factory.generic_validation import (
    audit_mps, check_solution, compare_models, extract_model, matrix_fingerprint, validate_data,
)

requires_slurm = pytest.mark.skipif(not (os.environ.get("SLURM_JOB_ID") or os.environ.get("OPTLIB_JOB_ID")),
                                    reason="SCIP checks run only inside a compute job")


@pytest.fixture
def matrix():
    return {
        "schema_version": 1, "sense": "minimize", "objective_offset": -3.0,
        "variables": [
            {"name": "x", "type": "BINARY", "lower": 0.0, "upper": 1.0, "objective": -4.0},
            {"name": "y", "type": "CONTINUOUS", "lower": -2.0, "upper": None, "objective": 1.5},
            {"name": "z", "type": "INTEGER", "lower": -2.0, "upper": 3.0, "objective": -1.0},
        ],
        "rows": [{"name": "balance", "lower": 2.0, "upper": 2.0,
                  "coefficients": {"x": 2.0, "y": 1.0, "z": 1.0}}],
        "dimensions": {"variables": 3, "constraints": 1, "nonzeros": 3, "integer_variables": 2},
    }


def test_independent_check_handles_mixed_variables_negative_bounds_and_offset(matrix):
    checked = check_solution(matrix, {"x": 1.0, "y": 1.0, "z": -1.0}, -4.5)
    assert checked["valid"]
    assert checked["objective"] == pytest.approx(-4.5)
    assert checked["max_row_violation"] == 0
    matrix["sense"] = "maximize"
    assert check_solution(matrix, {"x": 1.0, "y": 1.0, "z": -1.0}, -4.5)["valid"]


@pytest.mark.parametrize("values, fragment", [
    ({"x": 2.0, "y": -1.0, "z": -1.0}, "bound"),
    ({"x": 1.0, "y": 0.5, "z": -0.5}, "Integrality"),
    ({"x": 0.0, "y": 1.0, "z": -1.0}, "constraint"),
    ({"x": 1.0, "y": float("nan"), "z": -1.0}, "finite"),
    ({"x": True, "y": 1.0, "z": -1.0}, "finite"),
    ({"x": "1", "y": 1.0, "z": -1.0}, "finite"),
    ({"x": 1.0, "y": 1.0}, "exactly"),
    ({"x": 1.0, "y": 1.0, "z": -1.0, "extra": 0}, "exactly"),
])
def test_bad_incumbents_rejected(matrix, values, fragment):
    checked = check_solution(matrix, values)
    assert not checked["valid"]
    assert any(fragment in error for error in checked["errors"])
    if fragment == "constraint":
        error = checked["errors"][0]
        assert error.startswith("Linear constraint violated: balance")
        assert "activity=0.0, lower=2.0, upper=2.0" in error
        assert "x(coefficient=2.0, value=0.0, contribution=0.0)" in error
        assert "y(coefficient=1.0, value=1.0, contribution=1.0)" in error
        assert "z(coefficient=1.0, value=-1.0, contribution=-1.0)" in error


def test_row_diagnostics_are_bounded_without_stopping_feasibility_checks(matrix):
    names = [f"v_{index:02d}" for index in range(14)]
    matrix["variables"] = [
        {"name": name, "type": "INTEGER", "lower": None, "upper": None, "objective": 0.0}
        for name in names
    ]
    # Seven constraint families of five rows each: at most five detailed rows per family, 30 in all.
    matrix["rows"] = [
        {"name": f"{'abcdefg'[index % 7]}_{index}", "lower": None, "upper": -float(index),
         "coefficients": {name: 1.0 for name in names}}
        for index in range(35)
    ]
    checked = check_solution(matrix, {name: 1.0 for name in names})
    assert not checked["valid"]
    assert len(checked["errors"]) == 30
    assert checked["errors"][-1].startswith("Linear constraint violated: b_29;")
    assert checked["max_row_violation"] == 48.0
    single = check_solution({**matrix, "rows": [{**row, "name": f"row_{index}"} for index, row in enumerate(matrix["rows"])]},
                            {name: 1.0 for name in names})
    assert len(single["errors"]) == 5 and single["violation_patterns"][0].startswith("rows row_#: 35 of 35 violated")
    for error in checked["errors"]:
        assert "activity=14.0, lower=-inf" in error
        assert error.count("coefficient=") == 12
        assert "v_11(coefficient=" in error
        assert "v_12(coefficient=" not in error
        assert "2 more terms omitted" in error


def test_independent_objective_mismatch_is_not_a_pass(matrix):
    assert not check_solution(matrix, {"x": 1.0, "y": 1.0, "z": -1.0}, 4.5)["valid"]


def test_numeric_overflow_is_rejected(matrix):
    matrix["rows"][0]["coefficients"]["y"] = 1e308
    result = check_solution(matrix, {"x": 1.0, "y": 1e308, "z": -1.0})
    assert not result["valid"]
    assert result["objective"] is None


def test_small_recorded_tolerance_does_not_round_away_large_violation(matrix):
    assert check_solution(matrix, {"x": 1.0, "y": 1.0000001, "z": -1.0})["valid"]
    assert not check_solution(matrix, {"x": 1.0, "y": 1.001, "z": -1.0})["valid"]


@pytest.mark.parametrize("data", [[], {1: "not a JSON object key"}, {"x": float("inf")},
                                 {"x": float("nan")}, {"x": (1, 2)}, {"x": {1, 2}}])
def test_malformed_data_rejected(data):
    with pytest.raises(ValueError):
        validate_data(data)


def test_application_specific_json_is_accepted():
    report = validate_data({"machines": [1, 2], "jobs": [{"duration": 4.25}], "label": "synthetic", "optional": None})
    assert report["valid"]
    assert "not independently verified" in report["scope"]


def test_cyclic_data_is_bounded():
    data = {}
    data["cycle"] = data
    with pytest.raises(ValueError, match="nesting"):
        validate_data(data)


def test_roundtrip_checks_sign_bounds_coefficients_and_types(matrix):
    assert compare_models(matrix, deepcopy(matrix))["valid"]
    for field, value in (("sense", "maximize"), ("objective_offset", 3.0)):
        changed = deepcopy(matrix)
        changed[field] = value
        assert not compare_models(matrix, changed)["valid"]
    changed = deepcopy(matrix)
    changed["rows"][0]["coefficients"]["x"] = 2.1
    assert not compare_models(matrix, changed)["valid"]
    changed = deepcopy(matrix)
    changed["variables"][0]["type"] = "CONTINUOUS"
    assert not compare_models(matrix, changed)["valid"]


def test_matrix_fingerprint_ignores_labels_but_detects_mathematical_change(matrix):
    baseline = matrix_fingerprint(matrix)
    renamed = deepcopy(matrix)
    renamed["rows"][0]["name"] = "new_seed_label"
    assert matrix_fingerprint(renamed) == baseline
    renamed["variables"][0]["name"] = "a"
    renamed["rows"][0]["coefficients"]["a"] = renamed["rows"][0]["coefficients"].pop("x")
    assert matrix_fingerprint(renamed) == baseline
    changed = deepcopy(matrix)
    changed["variables"][0]["objective"] = -4.1
    assert matrix_fingerprint(changed) != baseline


def test_solver_refuses_login_execution(matrix, monkeypatch):
    monkeypatch.delenv("SLURM_JOB_ID", raising=False)
    for name in ("OPTLIB_JOB_ID", "OPTLIB_LOCAL_JOB_ID", "STRATUM_JOB_ID", "STRATUM_LOCAL_JOB_ID"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="compute job"):
        audit_mps(Path("missing.mps"), matrix)


def mixed_model():
    from pyscipopt import Model
    model = Model()
    model.hideOutput()
    x = model.addVar("x", vtype="B")
    y = model.addVar("y", vtype="C", lb=-2, ub=5)
    z = model.addVar("z", vtype="I", lb=-2, ub=3)
    model.addCons(2 * x + y + z >= 2, name="demand")
    model.addCons(y + 3 * z <= 5, name="capacity")
    model.setObjective(-4 * x + 1.5 * y - z - 3, "minimize")
    return model


@requires_slurm
def test_real_mixed_integer_mps_roundtrip_and_independent_audit(tmp_path):
    model = mixed_model()
    try:
        before = extract_model(model)
        model.writeProblem(str(tmp_path / "mixed.mps"), trans=False)
    finally:
        model.freeProb()
    audit = audit_mps(tmp_path / "mixed.mps", before, 5)
    assert audit["valid"], audit
    assert audit["objective"] < 0
    assert audit["solver_status"] == "optimal"
    assert audit["mps_roundtrip"]["valid"]
    assert audit["solution_check"]["valid"]
    assert audit["domain_validation"] == "not_available"


@requires_slurm
def test_zero_objective_is_valid(tmp_path):
    from pyscipopt import Model
    model = Model()
    model.hideOutput()
    model.addVar("x", vtype="B")
    model.setObjective(0, "maximize")
    try:
        before = extract_model(model)
        model.writeProblem(str(tmp_path / "zero.mps"), trans=False)
    finally:
        model.freeProb()
    audit = audit_mps(tmp_path / "zero.mps", before, 5)
    assert audit["valid"], audit
    assert audit["objective"] == 0


@requires_slurm
def test_infeasibility_has_no_incumbent_and_authorizes_only_data_repair(tmp_path):
    from pyscipopt import Model
    model = Model()
    model.hideOutput()
    x = model.addVar("x", vtype="B")
    model.addCons(x >= 2, name="impossible")
    try:
        before = extract_model(model)
        model.writeProblem(str(tmp_path / "infeasible.mps"), trans=False)
    finally:
        model.freeProb()
    audit = audit_mps(tmp_path / "infeasible.mps", before, 5)
    assert audit["solver_status"] == "infeasible"
    assert not audit["valid"]
    assert audit["status"] == "infeasible"
    assert audit["repairable"] == "data_only"
    assert "do not weaken" in audit["errors"][0]
    assert audit["incumbent_validation"] == "not_available"


@requires_slurm
@pytest.mark.parametrize("case", ["linear_program", "nonlinear", "duplicate_names", "solved"])
def test_unsupported_or_ambiguous_models_are_rejected(case):
    from pyscipopt import Model
    model = Model()
    model.hideOutput()
    try:
        x = model.addVar("x", vtype="C" if case == "linear_program" else "B")
        if case == "nonlinear":
            y = model.addVar("y", vtype="C")
            model.addCons(x * y <= 3, name="nonlinear")
        elif case == "duplicate_names":
            model.addVar("x", vtype="B")
        elif case == "solved":
            model.optimize()
        with pytest.raises(ValueError):
            extract_model(model)
    finally:
        model.freeProb()
