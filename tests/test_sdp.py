"""Semidefinite programs: the plain-data model, its SDPA file, its solve and the check of a solution."""
import json
import math
import os

import pytest

from instance_factory import generic_prompts, sdp, solvers
from instance_factory.generic_validation import formats, matrix_fingerprint

IN_JOB = bool(os.environ.get("SLURM_JOB_ID") or os.environ.get("OPTLIB_JOB_ID"))
HAS_COPT = __import__("importlib.util").util.find_spec("coptpy") is not None
requires_solver = pytest.mark.skipif(not IN_JOB or solvers.brisk_binary() is None,
                                     reason="SDPs are solved by BRISK (solvers install brisk) inside a compute job")
# The SDP solvers installed here, each one a case of the tests that compare them.
SDP_SOLVERS = [pytest.param("brisk", marks=requires_solver),
               pytest.param("copt", marks=pytest.mark.skipif(not IN_JOB or not HAS_COPT,
                                                             reason="COPT needs coptpy inside a compute job"))]


def theta(vertices: int, edges: list) -> dict:
    """The Lovász theta function of a graph: maximize <J, X> subject to trace X = 1, X[i][j] = 0 on every edge, X
    positive semidefinite. A cycle of five vertices has theta sqrt(5)."""
    return {"sense": "maximize", "matrices": [{"name": "X", "size": vertices}],
            "objective": {"constant": 0.0, "terms": [[["X", i, j], 1.0 if i == j else 2.0]
                                                     for i in range(vertices) for j in range(i, vertices)]},
            "constraints": [{"name": "trace", "terms": [[["X", i, i], 1.0] for i in range(vertices)],
                             "lower": 1.0, "upper": 1.0}]
            + [{"name": f"edge_{i}_{j}", "terms": [[["X", i, j], 1.0]], "lower": 0.0, "upper": 0.0} for i, j in edges]}


CYCLE = [(i, (i + 1) % 5) for i in range(5)]


def largest_eigenvalue(matrix: list) -> dict:
    """minimize t subject to t I - A positive semidefinite, as a matrix variable S with S = t I - A entry by entry: a
    free scalar, equality rows and a constant."""
    n = len(matrix)
    return {"sense": "minimize", "matrices": [{"name": "S", "size": n}], "scalars": [{"name": "t", "lower": None, "upper": None}],
            "objective": {"constant": 0.5, "terms": [["t", 1.0]]},
            "constraints": [{"name": f"lmi_{i}_{j}", "terms": [[["S", i, j], 1.0]] + ([["t", -1.0]] if i == j else []),
                             "lower": -matrix[i][j], "upper": -matrix[i][j]} for i in range(n) for j in range(i, n)]}


def test_a_model_is_canonical_and_its_fingerprint_ignores_names():
    snapshot = sdp.extract(theta(5, CYCLE))
    assert snapshot["dimensions"] == {"variables": 15, "constraints": 6, "nonzeros": 25, "integer_variables": 0,
                                      "matrices": 1, "largest_matrix": 5, "scalars": 0}
    renamed = theta(5, CYCLE)
    renamed["matrices"][0]["name"] = "Y"
    for part in [renamed["objective"], *renamed["constraints"]]:
        part["terms"] = [[["Y", j, i], value] for (_, i, j), value in part["terms"]]  # the other triangle
    assert matrix_fingerprint(sdp.extract(renamed)) == matrix_fingerprint(snapshot)
    other = theta(5, CYCLE[:4])
    assert matrix_fingerprint(sdp.extract(other)) != matrix_fingerprint(snapshot)


@pytest.mark.parametrize("change, message", [
    (lambda model: model.update(matrices=[]), "at least one matrix variable"),
    (lambda model: model["constraints"][1].update(terms=[[["X", 0, 5], 1.0]]), "which has size 5"),
    (lambda model: model["constraints"][1].update(terms=[["s", 1.0]]), "no scalar of the model"),
    (lambda model: model["constraints"][2].update(name="trace"), "twice"),
    (lambda model: model["constraints"][1].update(lower=None, upper=None), "no finite side"),
    (lambda model: model.update(sense="max"), "minimize or maximize"),
])
def test_a_malformed_model_is_rejected_with_its_reason(change, message):
    model = theta(5, CYCLE)
    change(model)
    with pytest.raises(ValueError, match=message):
        sdp.extract(model)


def test_the_sdpa_file_reads_back_as_written_with_slacks_and_shifted_scalars(tmp_path):
    model = largest_eigenvalue([[2.0, 1.0], [1.0, 3.0]])
    model["scalars"].append({"name": "u", "lower": 1.0, "upper": 4.0})
    model["constraints"].append({"name": "cap", "terms": [["u", 1.0], [["S", 0, 1], 3.0]], "lower": None, "upper": 2.5})
    snapshot = sdp.extract(model)
    standard = sdp.write(snapshot, tmp_path / "model.dat-s")
    read = formats().read_sdpa((tmp_path / "model.dat-s").read_text())
    assert (read["blocks"], read["c"], read["entries"]) == (standard["blocks"], standard["c"], standard["entries"])
    assert standard["blocks"] == [2, -5] and (read["sign"], read["constant"]) == (-1.0, 0.5)
    # t is free (two diagonal entries); u is 1 + s with s + w = 3; cap's upper side has a slack, and its off-diagonal
    # coefficient 3 is 1.5 in the symmetric matrix.
    assert standard["rows"] == ["u-upper", "cap", "lmi_0_0", "lmi_0_1", "lmi_1_1"]
    assert [2, 1, 1, 2, 1.5] in standard["entries"] and standard["c"][:2] == [3.0, 2.5 - 1.0]


def test_sdp_prompts_describe_the_plain_data_model_and_milp_prompts_stay():
    try:
        generic_prompts.use_collection("sdp")
        assert '"matrices": [{"name": "X", "size": n}' in generic_prompts.CONTRACT
        assert "SOLUTION_FIELDS" not in generic_prompts.CONTRACT and "feasibility_witness\"]" not in generic_prompts.CONTRACT
        assert "build_model(data) -> dict" in generic_prompts.crosscheck_prompt(None, {}, "")
    finally:
        generic_prompts.use_collection("milp")
    assert "build_model(data) -> pyscipopt.Model" in generic_prompts.crosscheck_prompt(None, {}, "")


@requires_solver
def test_theta_of_the_five_cycle_is_the_square_root_of_five(tmp_path):
    snapshot = sdp.extract(theta(5, CYCLE))
    sdp.write(snapshot, tmp_path / "model.dat-s")
    audit = sdp.audit(tmp_path / "model.dat-s", snapshot, 30)
    assert audit["valid"] and audit["solver_status"] == "optimal", audit["errors"]
    assert audit["objective"] == pytest.approx(math.sqrt(5), rel=1e-6)
    assert audit["solution_check"]["objective"] == pytest.approx(math.sqrt(5), rel=1e-6)


@requires_solver
def test_an_lmi_with_a_free_scalar_finds_the_largest_eigenvalue_and_a_wrong_point_fails_the_check(tmp_path):
    snapshot = sdp.extract(largest_eigenvalue([[2.0, 1.0], [1.0, 3.0]]))
    sdp.write(snapshot, tmp_path / "model.dat-s")
    audit = sdp.audit(tmp_path / "model.dat-s", snapshot, 30)
    expected = (5 + math.sqrt(5)) / 2 + 0.5
    assert audit["valid"] and audit["objective"] == pytest.approx(expected, rel=1e-6)
    solved = sdp.solve_file(tmp_path / "model.dat-s", 30)
    assert solved["status"] == "optimal" and solved["objective"] == pytest.approx(expected, rel=1e-6)
    # t one below the largest eigenvalue leaves S = t I - A indefinite.
    t = (5 + math.sqrt(5)) / 2 - 1
    wrong = sdp.check(snapshot, {"S": [[t - 2.0, -1.0], [-1.0, t - 3.0]]}, {"t": t})
    assert not wrong["valid"] and "not positive semidefinite" in wrong["errors"][0]


SDP_GENERATOR = '''import random

DATA_FIELDS = {"vertices": "number of vertices", "edges": "edges: list of [u, v] with u < v"}


def generate_data(seed, profile):
    rng = random.Random(seed)
    n = int(profile["vertices"])
    edges = [[u, v] for u in range(n) for v in range(u + 1, n) if rng.random() < 0.5]
    return {"vertices": n, "edges": edges}


def build_model(data):
    n = data["vertices"]
    return {"sense": "maximize", "matrices": [{"name": "X", "size": n}],
            "objective": {"constant": 0.0, "terms": [[["X", i, j], 1.0 if i == j else 2.0]
                                                     for i in range(n) for j in range(i, n)]},
            "constraints": [{"name": "trace", "terms": [[["X", i, i], 1.0] for i in range(n)], "lower": 1.0, "upper": 1.0}]
            + [{"name": f"edge_{u}_{v}", "terms": [[["X", u, v], 1.0]], "lower": 0.0, "upper": 0.0}
               for u, v in data["edges"]]}
'''


@requires_solver
def test_the_worker_validates_an_sdp_generator_and_writes_sdpa_models(tmp_path):
    from instance_factory.generic_worker import run

    generator = tmp_path / "generator.py"
    generator.write_text(SDP_GENERATOR)
    config = tmp_path / "config.json"
    # A configuration made for MILPs may ask for the objective check, which solves the file with SCIP: an SDP skips it.
    config.write_text(json.dumps({"instance": "custom", "family": "custom_milp", "collection": "sdp",
                                  "problem": {"title": "Lovasz theta"}, "profile": {"vertices": 12}, "seeds": [3, 4],
                                  "solve_time_limit": 20, "objective_check": "gate"}))
    result = run(tmp_path / "output", generator, config)
    assert result["success"], result.get("error")
    path = tmp_path / "output" / "instances" / "seed_3" / "model.dat-s"
    assert formats().read_sdpa(path.read_text())["blocks"] == [12]
    assert result["instances"][0]["manifest"]["validation"]["incumbent_validation"] == "passed"


@requires_solver
def test_an_instance_the_solver_cannot_finish_in_time_is_a_size_limit_failure_a_repair_can_fix(tmp_path):
    from instance_factory.generic_validation import SIZE_LIMIT_FAILURE

    snapshot = sdp.extract(theta(250, [(i, j) for i in range(250) for j in range(i + 1, 250) if (i * j) % 7 == 0]))
    sdp.write(snapshot, tmp_path / "model.dat-s")
    audit = sdp.audit(tmp_path / "model.dat-s", snapshot, 0.01)
    assert audit["status"] == "inconclusive" and audit["repairable"] is True
    assert SIZE_LIMIT_FAILURE.search(audit["errors"][0]) and "250 rows" in audit["errors"][0]


def test_a_matrix_variable_beyond_the_solver_s_size_is_refused_at_once_as_too_large(tmp_path, monkeypatch):
    from instance_factory.generic_validation import SIZE_LIMIT_FAILURE

    monkeypatch.setenv("OPTLIB_JOB_ID", "test")
    monkeypatch.setattr(sdp, "SOLVER_MAX_SIZE", 10)
    size = sdp.SOLVER_MAX_SIZE + 1
    snapshot = sdp.extract(theta(size, [(i, i + 1) for i in range(size - 1)]))
    sdp.write(snapshot, tmp_path / "model.dat-s")
    audit = sdp.audit(tmp_path / "model.dat-s", snapshot, 60)
    assert audit["status"] == "inconclusive" and audit["repairable"] is True and audit["solve_seconds"] == 0.0
    assert SIZE_LIMIT_FAILURE.search(audit["errors"][0]) and f"{size} rows" in audit["errors"][0]
    assert sdp.solve_file(tmp_path / "model.dat-s", 60)["status"] == "time_limit"


def test_the_formulation_step_outlines_an_sdp_by_its_matrices_and_constraint_families():
    from instance_factory import formulation

    model = sdp.extract(theta(5, CYCLE))
    text = formulation.outline(model)
    assert "Matrix variables, positive semidefinite (1):\n  X: 5 by 5" in text
    assert "Constraints (6):" in text and "edge_*: 5, e.g. edge_0_1" in text
    answer = {"title": "Lovasz theta", "summary": "A bound.", "formulation_summary": "An SDP.", "data_recipe": "1. A graph.",
              "objective": {"sense": "maximize", "expression": "sum_{i,j} X_ij"},
              "variables": [{"name": "X", "indices": ["i", "j"], "type": "continuous"}],
              "constraints": [{"name": "trace", "indices": [], "expression": "sum_i X_ii = 1"},
                              {"name": "edge", "indices": ["i", "j"], "expression": "X_ij = 0"}]}
    assert formulation.problems(answer, [model]) == []


@pytest.mark.parametrize("solver", SDP_SOLVERS)
def test_each_sdp_solver_gives_back_each_block_whole_in_the_file_s_order(tmp_path, monkeypatch, solver):
    """Every entry of two matrix variables fixed by equality rows, and a scalar: COPT's packed lower triangles and its
    ordinary variables, and the entries of BRISK's solution file, come back as the blocks they are."""
    first = [[4.0, 1.0, 0.5], [1.0, 3.0, -0.25], [0.5, -0.25, 2.0]]
    second = [[2.0, 0.75], [0.75, 1.0]]
    fixed = [{"name": f"{name}_{i}_{j}", "terms": [[[name, i, j], 1.0]], "lower": matrix[i][j], "upper": matrix[i][j]}
             for name, matrix in (("A", first), ("B", second)) for i in range(len(matrix)) for j in range(i, len(matrix))]
    model = {"sense": "minimize", "matrices": [{"name": "A", "size": 3}, {"name": "B", "size": 2}],
             "scalars": [{"name": "s", "lower": 1.5, "upper": None}],
             "objective": {"constant": 0.0, "terms": [["s", 1.0]]}, "constraints": fixed}
    snapshot = sdp.extract(model)
    sdp.write(snapshot, tmp_path / "model.dat-s")
    audit = sdp.audit(tmp_path / "model.dat-s", snapshot, 30, solver=solver)
    assert audit["valid"] and audit["solver"]["name"] == solver, audit["errors"]
    for name, matrix in (("A", first), ("B", second)):
        for got, row in zip(audit["values"]["matrices"][name], matrix):
            assert got == pytest.approx(row, abs=1e-7)
    assert audit["values"]["scalars"]["s"] == pytest.approx(1.5, abs=1e-7) and audit["objective"] == pytest.approx(1.5)


def test_an_sdp_s_patterns_are_its_objective_and_its_constraint_matrices_together_over_its_blocks():
    from instance_factory import features

    drawn = features.sdp_pattern(formats().sdp_standard(theta(5, CYCLE)))
    # C is all ones (15 entries on and above the diagonal); the constraints hold the trace's diagonal and the 5 edges.
    assert (drawn["rows"], drawn["columns"], drawn["nonzeros"], drawn["blocks"]) == (5, 5, 10, [5])
    assert drawn["objective"]["nonzeros"] == 15 and set(drawn["objective"]["cells"]) == {"4"}
    cells = [drawn["cells"][row * 5:(row + 1) * 5] for row in range(5)]
    assert all(cells[i][j] == cells[j][i] for i in range(5) for j in range(5))
    assert cells[0][1] != "0" and cells[0][2] == "0"  # 0-1 is an edge of the cycle, 0-2 is not
    # Two matrix variables and a scalar: the blocks follow each other on the diagonal, the scalars' block last.
    model = largest_eigenvalue([[2.0, 1.0], [1.0, 3.0]])
    model["matrices"].append({"name": "T", "size": 3})
    model["constraints"].append({"name": "tr", "terms": [[["T", i, i], 1.0] for i in range(3)], "lower": 1.0, "upper": 1.0})
    drawn = features.sdp_pattern(formats().sdp_standard(sdp.form_of(sdp.extract(model))))
    assert drawn["blocks"] == [2, 3, 2] and drawn["rows"] == 7
    grid = [drawn["cells"][row * 7:(row + 1) * 7] for row in range(7)]
    assert all(grid[i][j] == "0" for i in range(2) for j in range(2, 5))  # nothing couples S and T


def test_a_dense_objective_binned_into_uneven_cells_comes_out_even():
    from instance_factory import features

    # 78 rows in 64 grid rows: some cells cover one entry, others two or four; C is all ones, so every cell is full.
    drawn = features.sdp_pattern(formats().sdp_standard(theta(78, [(0, 1)])))
    assert drawn["objective"]["gridRows"] == 64 and set(drawn["objective"]["cells"]) == {"4"}


@pytest.mark.parametrize("change, message", [
    (lambda model: model["matrices"][0].update(name="x"), "capital letter first"),
    (lambda model: model.update(scalars=[{"name": "T", "lower": 0.0, "upper": None}]), "lowercase letter first"),
])
def test_a_matrix_variable_takes_a_capital_name_and_a_scalar_a_lowercase_one(change, message):
    model = theta(5, CYCLE)
    change(model)
    with pytest.raises(ValueError, match=message):
        sdp.extract(model)


def test_an_imprecise_copt_solution_is_checked_and_not_called_optimal(tmp_path, monkeypatch):
    monkeypatch.setenv("OPTLIB_JOB_ID", "test")
    snapshot = sdp.extract(theta(5, CYCLE))
    sdp.write(snapshot, tmp_path / "model.dat-s")
    x = [[0.2 if i == j else 0.0 for j in range(5)] for i in range(5)]  # feasible: trace 1, zero on the edges
    monkeypatch.setattr(solvers, "solve_file_as_is", lambda *args, **kwargs: {
        "solver": "copt", "version": "8.0.6", "raw_status": "7", "status": "other", "objective": 1.0,
        "dual_bound": None, "seconds": 1.0, "nodes": 30, "values": {"blocks": [x]}})
    audit = sdp.audit(tmp_path / "model.dat-s", snapshot, 30)
    assert audit["valid"] and audit["solver_status"] == "imprecise" and audit["optimality_proven"] is False
    assert audit["objective"] == pytest.approx(1.0)


def test_a_solution_is_judged_by_the_dimacs_errors_relative_to_the_data():
    snapshot = sdp.extract(theta(5, CYCLE))
    x = [[0.2 if i == j else 0.0 for j in range(5)] for i in range(5)]
    x[0][0] += 1e-5  # the trace is 1 + 1e-5: DIMACS error 1 is 1e-5 / (1 + 1) = 5e-6
    found = sdp.check(snapshot, {"X": x}, {})
    assert found["valid"] and found["dimacs"]["err1"] == pytest.approx(5e-6)
    x[0][0] += 1e-3
    found = sdp.check(snapshot, {"X": x}, {})
    assert not found["valid"] and "DIMACS error 1" in found["errors"][0] and "trace" in found["errors"][1]


@pytest.mark.parametrize("name", [*SDP_SOLVERS, pytest.param("scip", marks=requires_solver)])
def test_every_solve_of_an_sdpa_file_reports_the_model_s_objective_whatever_solver_is_named(tmp_path, name):
    model = largest_eigenvalue([[2.0, 1.0], [1.0, 3.0]])  # minimized, with a constant 0.5: its file holds -<C, Y>
    snapshot = sdp.extract(model)
    sdp.write(snapshot, tmp_path / "model.dat-s")
    expected = (5 + math.sqrt(5)) / 2 + 0.5
    found = solvers.solve(name, tmp_path / "model.dat-s", 30, with_values=False)
    assert found["objective"] == pytest.approx(expected, rel=1e-6) and found["sense"] == "minimize"
    assert found["solver"] == (name if name in solvers.SDP_SOLVERS else "brisk")  # SCIP named: the default solves it


def test_the_fingerprint_of_a_model_whose_rows_mix_scalars_and_matrix_entries():
    first = matrix_fingerprint(sdp.extract(largest_eigenvalue([[2.0, 1.0], [1.0, 3.0]])))
    assert first == matrix_fingerprint(sdp.extract(largest_eigenvalue([[2.0, 1.0], [1.0, 3.0]])))
    assert first != matrix_fingerprint(sdp.extract(largest_eigenvalue([[2.0, 1.0], [1.0, 4.0]])))


def test_a_one_by_one_matrix_variable_goes_into_the_diagonal_block(tmp_path):
    model = theta(5, CYCLE)
    model["matrices"].append({"name": "T", "size": 1})
    model["constraints"].append({"name": "unit", "terms": [[["T", 0, 0], 1.0], [["X", 0, 0], 1.0]], "lower": 0.5, "upper": 0.5})
    standard = formats().sdp_standard(sdp.form_of(sdp.extract(model)))
    assert standard["blocks"] == [5, -1] and standard["unit_matrices"] == {"T": 0}
    x = [[0.2 if i == j else 0.0 for j in range(5)] for i in range(5)]
    matrices, _ = sdp.recover(sdp.extract(model), standard, [x, [0.3]])
    assert matrices["T"] == [[0.3]] and matrices["X"] is x
