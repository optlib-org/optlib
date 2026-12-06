"""Quadratic programs: the objective read back from its epigraph, the QPS file, and the worker's checks."""
import json
import os

import pyscipopt
import pytest
from pyscipopt.recipes.nonlinear import set_nonlinear_objective

from instance_factory import generic_prompts, generic_validation
from instance_factory.generic_validation import check_solution, compare_models, extract_model, formats

requires_compute = pytest.mark.skipif(not (os.environ.get("SLURM_JOB_ID") or os.environ.get("OPTLIB_JOB_ID")),
                                      reason="Models are solved only inside a compute job")


def portfolio(sense: str = "minimize", offset: float = 0.0) -> pyscipopt.Model:
    """A small mean-variance model with every kind of row and bound: a budget, a ranged factor row, a sector cap,
    an integer lot count and a free factor exposure."""
    model = pyscipopt.Model()
    model.hideOutput()
    x = [model.addVar(f"x_{i}", lb=0, ub=0.6) for i in range(3)]
    y = model.addVar("y_0", lb=None, ub=None)
    lots = model.addVar("lots", vtype="I", lb=1, ub=7)
    model.addCons(pyscipopt.quicksum(x) == 1, name="budget")
    model.addCons(y == 0.4 * x[0] - 0.2 * x[1] + 0.9 * x[2], name="factor_0")
    model.addCons(pyscipopt.quicksum([x[0], x[1]]) <= 0.8, name="sector_0")
    ranged = model.addCons(pyscipopt.quicksum([x[1], x[2]]) >= 0.1, name="spread")
    model.chgRhs(ranged, 0.9)
    model.addCons(lots >= 10 * x[2], name="lots_link")
    risk = 0.5 * x[0] * x[0] + 0.25 * x[1] * x[1] + 0.1 * x[0] * x[1] + y * y
    returns = 0.08 * x[0] + 0.05 * x[1] + 0.12 * x[2] - 0.001 * lots
    set_nonlinear_objective(model, (risk - returns if sense == "minimize" else returns - risk) + offset, sense)
    return model


def test_the_objective_set_through_an_epigraph_is_read_back_as_linear_and_quadratic_terms():
    snapshot = extract_model(portfolio(offset=2.5), "qp")
    assert snapshot["dimensions"] == {"variables": 5, "constraints": 5, "nonzeros": 13, "integer_variables": 1,
                                      "quadratic_nonzeros": 4}
    objective = {variable["name"]: variable["objective"] for variable in snapshot["variables"]}
    assert objective == pytest.approx({"lots": 0.001, "x_0": -0.08, "x_1": -0.05, "x_2": -0.12, "y_0": 0.0})
    assert snapshot["quadratic"] == [["x_0", "x_0", 0.5], ["x_0", "x_1", 0.1], ["x_1", "x_1", 0.25], ["y_0", "y_0", 1.0]]
    assert snapshot["objective_offset"] == pytest.approx(2.5)
    maximized = extract_model(portfolio("maximize"), "qp")
    assert maximized["sense"] == "maximize" and maximized["quadratic"][0] == ["x_0", "x_0", -0.5]


@pytest.mark.parametrize("sense", ["minimize", "maximize"])
def test_a_qps_file_read_by_scip_gives_back_the_same_model(tmp_path, sense):
    snapshot = extract_model(portfolio(sense, offset=-1.25), "qp")
    path = tmp_path / "model.mps"
    formats().write_qps(snapshot, path)
    text = path.read_text()
    assert "QUADOBJ" in text and "'INTORG'" in text and "RANGES" in text
    model = pyscipopt.Model()
    model.hideOutput()
    model.readProblem(str(path))
    assert compare_models(snapshot, extract_model(model, "qp"))["valid"]


def test_the_library_writes_the_same_qps_file_as_the_harness():
    model = portfolio()
    snapshot = extract_model(model, "qp")
    form = formats().qp_form(model)
    keys = ("sense", "objective_offset", "variables", "rows", "quadratic")
    assert {key: form[key] for key in keys} == {key: snapshot[key] for key in keys}
    assert formats().qps_text(form) == formats().qps_text(snapshot)


def test_a_solution_s_objective_has_its_quadratic_terms_and_the_epigraph_variable_is_ignored():
    snapshot = extract_model(portfolio(), "qp")
    values = {"x_0": 0.5, "x_1": 0.3, "x_2": 0.2, "y_0": 0.4 * 0.5 - 0.2 * 0.3 + 0.9 * 0.2, "lots": 2}
    expected = (0.5 * 0.25 + 0.25 * 0.09 + 0.1 * 0.15 + values["y_0"] ** 2
                - (0.08 * 0.5 + 0.05 * 0.3 + 0.12 * 0.2 - 0.002))
    checked = check_solution(snapshot, {**values, formats().EPIGRAPH: expected}, expected)
    assert checked["valid"], checked["errors"]
    assert checked["objective"] == pytest.approx(expected)
    assert generic_validation.matrix_fingerprint(snapshot) != generic_validation.matrix_fingerprint(
        {**snapshot, "quadratic": snapshot["quadratic"][1:]})


def test_each_collection_rejects_the_other_s_objective():
    with pytest.raises(ValueError):  # the epigraph's unbounded variable, or its nonlinear row
        extract_model(portfolio(), "milp")
    linear = pyscipopt.Model()
    x = linear.addVar("x", lb=0, ub=1)
    linear.addCons(x >= 0.5, name="floor")
    linear.setObjective(x)
    with pytest.raises(ValueError, match="A QP needs a quadratic objective"):
        extract_model(linear, "qp")
    other = portfolio()
    z = other.addVar("z", lb=0, ub=1)
    other.addCons(z * z <= 0.5, name="disc")
    with pytest.raises(ValueError, match="one quadratic objective"):
        extract_model(other, "qp")


def test_qp_prompts_ask_for_the_objective_through_the_epigraph_and_milp_prompts_stay():
    try:
        generic_prompts.use_collection("qp")
        assert "set_nonlinear_objective" in generic_prompts.CONTRACT and "At least one integer" not in generic_prompts.CONTRACT
        assert "QP specification" in generic_prompts.analysis_prompt({}, "")
        assert "set_nonlinear_objective" in generic_prompts.crosscheck_prompt(None, {}, "")
    finally:
        generic_prompts.use_collection("milp")
    assert generic_prompts.CONTRACT == generic_prompts.MILP_CONTRACT and "MILP specification" in generic_prompts.analysis_prompt({}, "")


QP_GENERATOR = '''import random
import pyscipopt
from pyscipopt.recipes.nonlinear import set_nonlinear_objective

DATA_FIELDS = {"variance": "variance[i]: return variance of asset i", "mean": "mean[i]: expected return of asset i"}


def generate_data(seed, profile):
    rng = random.Random(seed)
    n = int(profile["assets"])
    return {"variance": [rng.uniform(0.01, 0.2) for _ in range(n)], "mean": [rng.uniform(0.0, 0.1) for _ in range(n)]}


def build_model(data):
    model = pyscipopt.Model()
    n = len(data["mean"])
    x = [model.addVar(f"x_{i}", lb=0, ub=1) for i in range(n)]
    model.addCons(pyscipopt.quicksum(x) == 1, name="budget")
    risk = pyscipopt.quicksum(data["variance"][i] * x[i] * x[i] for i in range(n))
    set_nonlinear_objective(model, risk - pyscipopt.quicksum(data["mean"][i] * x[i] for i in range(n)), "minimize")
    return model
'''


@requires_compute
def test_the_worker_validates_a_qp_generator_and_writes_qps_models(tmp_path):
    from instance_factory.generic_worker import run

    generator = tmp_path / "generator.py"
    generator.write_text(QP_GENERATOR)
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"instance": "custom", "family": "custom_milp", "collection": "qp",
                                  "problem": {"title": "Portfolio"}, "profile": {"assets": 6}, "seeds": [3, 4],
                                  "solve_time_limit": 10}))
    result = run(tmp_path / "output", generator, config)
    assert result["success"], result.get("error")
    model = (tmp_path / "output" / "instances" / "seed_3" / "model.mps").read_text()
    assert "QUADOBJ" in model and formats().EPIGRAPH not in model
    assert result["validation"]["incumbent_validation"] == "passed"



def test_a_qp_s_pattern_holds_its_objective_matrix_in_the_constraint_matrix_s_column_order():
    from instance_factory import scale

    drawn = scale.model_pattern(portfolio())
    quadratic = drawn["quadratic"]
    assert (drawn["rows"], drawn["columns"]) == (5, 5)  # the objective's epigraph is no row or column
    # x_0^2, x_0 x_1 (drawn on both sides of the diagonal), x_1^2 and y_0^2: four entries on and below the diagonal.
    assert (quadratic["rows"], quadratic["columns"], quadratic["nonzeros"]) == (5, 5, 4)
    assert sum(cell != "0" for cell in quadratic["cells"]) == 5
    cells = [quadratic["cells"][row * 5:(row + 1) * 5] for row in range(5)]
    assert all(cells[i][j] == cells[j][i] for i in range(5) for j in range(5))


@requires_compute
def test_copt_solves_the_qps_file_and_its_solution_checks_against_the_model(tmp_path):
    from instance_factory import solvers

    pytest.importorskip("coptpy")
    snapshot = extract_model(portfolio(offset=0.5), "qp")
    path = tmp_path / "model.mps"
    formats().write_qps(snapshot, path)
    copt = solvers.solve("copt", path, 30, with_values=True)
    scip = solvers.solve("scip", path, 30, with_values=False)
    assert copt["status"] == "optimal" and copt["objective"] == pytest.approx(scip["objective"], rel=1e-6, abs=1e-6)
    checked = check_solution(snapshot, copt["values"], copt["objective"])
    assert checked["valid"], checked["errors"]


def test_an_unfinished_qp_solve_is_judged_by_the_objective_of_the_point_it_returns(tmp_path, monkeypatch):
    from instance_factory import solvers

    monkeypatch.setenv("OPTLIB_JOB_ID", "test")  # audit_mps runs in compute jobs; the solve here is a stand-in
    snapshot = extract_model(portfolio(), "qp")
    path = tmp_path / "model.mps"
    formats().write_qps(snapshot, path)
    point = {"x_0": 0.4, "x_1": 0.3, "x_2": 0.3, "y_0": 0.37, "lots": 3.0}
    point.update({v["name"]: 0.0 for v in snapshot["variables"] if v["name"] not in point})
    true = check_solution(snapshot, point)["objective"]

    def solve(status):
        # The incumbent value a solver reports at its time limit, off from the objective of the point it returns.
        monkeypatch.setattr(solvers, "solve", lambda *args, **options: {
            "solver": "copt", "version": "8", "raw_status": "x", "status": status, "has_solution": True,
            "objective": true + 5.0, "dual_bound": true - 1.0, "gap": None, "seconds": 1.0, "nodes": 3, "values": point})
        return generic_validation.audit_mps(path, snapshot, 10, solver="copt")

    stopped = solve("time_limit")
    assert stopped["valid"] and stopped["objective"] == pytest.approx(true) and stopped["reported_objective"] == true + 5.0
    assert stopped["optimality_proven"] is False
    # A proven optimum must be the objective of its point.
    proven = solve("optimal")
    assert not proven["valid"] and "Solver and independently recomputed objectives differ" in proven["errors"]


@requires_compute
def test_copt_solves_a_continuous_nonconvex_qp_to_its_global_optimum(tmp_path):
    import random

    from instance_factory import solvers

    pytest.importorskip("coptpy")
    rng = random.Random(5)
    model = pyscipopt.Model()
    model.hideOutput()
    x = [model.addVar(f"x_{i}", lb=0, ub=1) for i in range(8)]
    model.addCons(pyscipopt.quicksum(rng.randint(1, 5) * v for v in x) <= 9, name="cap")
    q = [[rng.uniform(-4, 4) for _ in range(8)] for _ in range(8)]
    set_nonlinear_objective(model, pyscipopt.quicksum(q[i][j] * x[i] * x[j] for i in range(8) for j in range(i, 8)), "minimize")
    snapshot = extract_model(model, "qp")
    path = tmp_path / "model.mps"
    formats().write_qps(snapshot, path)
    copt = solvers.solve("copt", path, 60, with_values=True)
    scip = solvers.solve("scip", path, 60, with_values=False)
    assert copt["status"] == scip["status"] == "optimal"
    assert copt["objective"] == pytest.approx(scip["objective"], rel=1e-5, abs=1e-6)
    assert check_solution(snapshot, copt["values"], copt["objective"])["valid"]


def test_a_qp_solution_meets_rows_to_a_relative_tolerance_a_milp_solution_does_not_need():
    snapshot = extract_model(portfolio(), "qp")
    values = {"x_0": 0.5, "x_1": 0.3, "x_2": 0.2 + 1.5e-6, "y_0": 0.4 * 0.5 - 0.2 * 0.3 + 0.9 * (0.2 + 1.5e-6), "lots": 3}
    assert check_solution(snapshot, values)["valid"]  # the budget row is 1 + 1.5e-6, as a barrier leaves it
    values["x_2"] += 1e-4
    values["y_0"] = 0.4 * 0.5 - 0.2 * 0.3 + 0.9 * values["x_2"]
    assert not check_solution(snapshot, values)["valid"]


def test_a_problem_with_only_variable_bounds_declares_no_constraint_family():
    from instance_factory import families

    plan = {"objective": {"sense": "minimize", "expression": "sum_{i,j} q_ij x_i x_j"},
            "variables": [{"name": "x", "indices": ["i"], "type": "binary"}], "constraints": []}
    declared, problems = families.from_specification(plan)
    assert problems == [] and declared["constraints"] == []
    assert "[] for constraints" in families.from_specification({**plan, "constraints": None})[1][0]


def test_the_convexity_of_a_qp_objective_is_measured_block_by_block():
    from instance_factory.generic_validation import quadratic_convexity

    convex = extract_model(portfolio(), "qp")
    assert quadratic_convexity(convex)["status"] == "convex"
    maximized = extract_model(portfolio("maximize"), "qp")  # the negated objective, maximized: concave, so convex
    assert quadratic_convexity(maximized)["status"] == "convex"
    indefinite = {**convex, "quadratic": convex["quadratic"] + [["lots", "x_2", 5.0]]}
    found = quadratic_convexity(indefinite)
    assert found["status"] == "nonconvex" and found["smallest_eigenvalue"] < 0
    assert quadratic_convexity({**convex, "quadratic": [["x_0", "x_0", -1.0]]})["status"] == "nonconvex"


def test_both_qp_collections_build_qp_models_and_their_prompts_name_the_curvature():
    from instance_factory.generic_validation import form_of

    assert form_of("convex-qp") == form_of("nonconvex-qp") == "qp" and form_of("milp") == "milp"
    assert extract_model(portfolio(), "convex-qp")["quadratic"]
    try:
        generic_prompts.use_collection("convex-qp")
        assert "The problem is a convex QP" in generic_prompts.CONTRACT
        generic_prompts.use_collection("nonconvex-qp")
        assert "The problem is a nonconvex QP" in generic_prompts.CONTRACT and "global optimality" in generic_prompts.CONTRACT
    finally:
        generic_prompts.use_collection("milp")


def test_a_bound_below_scip_s_epsilon_reads_back_as_zero_and_the_roundtrip_holds(tmp_path):
    model = portfolio()
    snapshot = extract_model(model, "qp")
    index = next(position for position, variable in enumerate(snapshot["variables"]) if variable["name"] == "x_0")
    snapshot["variables"][index] = {**snapshot["variables"][index], "lower": 1.27e-12, "upper": 1.27e-12}
    path = tmp_path / "model.mps"
    formats().write_qps(snapshot, path)
    back = pyscipopt.Model()
    back.hideOutput()
    back.readProblem(str(path))
    assert compare_models(snapshot, extract_model(back, "qp"))["valid"]


def test_a_qp_model_s_collection_is_measured_from_its_variables_constraints_and_curvature():
    from instance_factory.generic_validation import qp_collection

    mixed = extract_model(portfolio(), "qp")  # an integer lot count and constraints
    assert qp_collection(mixed) == "miqp"
    continuous = {**mixed, "variables": [{**variable, "type": "CONTINUOUS"} for variable in mixed["variables"]],
                  "dimensions": {**mixed["dimensions"], "integer_variables": 0}}
    assert qp_collection(continuous) == "convex-qp"
    assert qp_collection({**continuous, "quadratic": [["x_0", "x_0", -1.0]]}) == "nonconvex-qp"
    binary = {**mixed, "rows": [], "variables": [{**variable, "type": "BINARY", "lower": 0.0, "upper": 1.0}
                                                 for variable in mixed["variables"]]}
    assert qp_collection(binary) == "qubo"


def test_the_curvature_of_a_large_block_comes_from_gershgorin_discs_or_lanczos(monkeypatch):
    from instance_factory import generic_validation
    from instance_factory.generic_validation import quadratic_convexity

    monkeypatch.setattr(generic_validation, "CONVEXITY_MAX_BLOCK", 10)
    n = 60
    # A path Laplacian plus a small diagonal: diagonally dominant, so Gershgorin certifies it.
    laplacian = [[f"x{i}", f"x{i}", 1.05] for i in range(n)] + [[f"x{i}", f"x{i + 1}", -1.0] for i in range(n - 1)]
    found = quadratic_convexity({"sense": "minimize", "quadratic": laplacian})
    assert found["status"] == "convex" and found["methods"] == ["gershgorin"]
    # Positive definite but not diagonally dominant (a dense correlation block): Lanczos estimates it convex.
    dense = [[f"x{i}", f"x{j}", (1.0 if i == j else 0.9)] for i in range(n) for j in range(i, n)]
    found = quadratic_convexity({"sense": "minimize", "quadratic": dense})
    assert found["status"] == "convex" and found["methods"] == ["lanczos"]
    # One negative curvature direction in a large block: Lanczos finds it.
    found = quadratic_convexity({"sense": "minimize", "quadratic": laplacian + [["x0", "x30", 3.0]]})
    assert found["status"] == "nonconvex" and found["methods"] == ["lanczos"] and found["smallest_eigenvalue"] < 0


def test_an_unbounded_solve_of_a_model_with_bounded_variables_is_a_numerical_failure_to_repair():
    from instance_factory.generic_validation import numerical_failure

    snapshot = {"variables": [{"name": "x_1", "lower": 0.0, "upper": 1.0, "objective": -6.3e11},
                              {"name": "x_2", "lower": 0.0, "upper": 1.0, "objective": -6.2e11}],
                "quadratic": [["x_1", "x_2", 1.4e12]]}
    failed = numerical_failure(snapshot, "unbounded", "copt")
    assert failed["status"] == "numerical" and failed["repairable"] is True and "1.4e+12" in failed["errors"][0]
    # A free variable can make a model unbounded, and a solve that ends otherwise is judged as before.
    free = {**snapshot, "variables": [*snapshot["variables"], {"name": "y", "lower": 0.0, "upper": None}]}
    assert numerical_failure(free, "unbounded", "copt") is None
    assert numerical_failure(snapshot, "time_limit", "copt") is None
