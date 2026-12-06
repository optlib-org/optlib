"""Exercise generic generation acceptance and its failure boundaries."""
import json
import threading
import time
import os
from pathlib import Path

import pytest

from instance_factory.generic_worker import _generate, _load_generator, run
from instance_factory import generic_worker, parameters

requires_slurm = pytest.mark.skipif(not (os.environ.get("SLURM_JOB_ID") or os.environ.get("OPTLIB_JOB_ID")),
                                    reason="Generated models run only inside a compute job")

GENERATOR = '''from pyscipopt import Model

def generate_data(seed, profile):
    return {"cost": float(seed + 10), "demand": profile.get("demand", 2)}

def build_model(data):
    model = Model()
    model.hideOutput()
    opening = model.addVar("opening", vtype="B")
    flow = model.addVar("flow", vtype="C", lb=0, ub=3)
    model.addCons(flow >= data["demand"], name="demand")
    model.addCons(flow <= 3 * opening, name="capacity")
    model.setObjective(-data["cost"] * opening + flow, "minimize")
    return model
'''


def prepare(tmp_path, code=GENERATOR, seeds=None, profile=None, **extra):
    generator = tmp_path / "generator.py"
    generator.write_text(code)
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"instance": "custom", "family": "custom_milp",
        "problem": {"title": "Custom capacity planning"}, "profile": profile or {"demand": 2},
        "seeds": seeds or [11, 12], "solve_time_limit": 5, **extra}))
    return generator, config


def test_worker_refuses_login_execution(tmp_path, monkeypatch):
    monkeypatch.delenv("SLURM_JOB_ID", raising=False)
    for name in ("OPTLIB_JOB_ID", "OPTLIB_LOCAL_JOB_ID", "STRATUM_JOB_ID", "STRATUM_LOCAL_JOB_ID"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="compute job"):
        run(tmp_path, tmp_path / "generator.py", tmp_path / "config.json")


def test_profile_mutation_is_rejected():
    class MutatingGenerator:
        @staticmethod
        def generate_data(seed, profile):
            profile["demand"] = 999
            return {"valid": True}
    with pytest.raises(ValueError, match="modified"):
        _generate(MutatingGenerator, 1, {"demand": 2})


def test_direct_generator_loading_audits_before_any_top_level_execution(tmp_path):
    sentinel = tmp_path / "must-not-exist"
    generator = tmp_path / "unsafe.py"
    generator.write_text(f"from pathlib import Path\nPath({str(sentinel)!r}).write_text('executed')\n" + GENERATOR)
    with pytest.raises(ValueError, match="Disallowed generated import"):
        _load_generator(generator)
    assert not sentinel.exists()


@requires_slurm
def test_generic_worker_accepts_unseen_mixed_problem_and_keeps_scope_honest(tmp_path):
    generator, config = prepare(tmp_path)
    result = run(tmp_path / "output", generator, config)
    assert result["success"], result.get("error")
    assert result["validation"]["domain_validation"] == "not_available"
    assert result["validation"]["incumbent_validation"] == "passed"
    assert len(result["instances"]) == 2
    fingerprints = set()
    for instance in result["instances"]:
        manifest = instance["manifest"]
        assert manifest["family"] == "custom_milp"
        assert manifest["audit"]["objective"] < 0
        assert manifest["source_alignment"] == "agent_reviewed"
        assert manifest["validation"]["reproducible_model"]
        assert manifest["validation"]["feasibility_witness"] == "not_provided"
        assert manifest["witness_check"] is None
        fingerprints.add(manifest["model_matrix_sha256"])
        solution = json.loads((Path(instance["directory"]) / "solution.json").read_text())
        assert set(solution["values"]) == {"opening", "flow"}
        assert "schedule" not in solution
    assert len(fingerprints) == 2
    assert result["validation"]["feasibility_witnesses_checked"] == 0
    assert result["validation"]["feasibility_witnesses_not_provided"] == 2
    assert result["validation"]["feasibility_witness"] == "not_provided"
    assert json.loads((tmp_path / "output/results.json").read_text())["success"]
    assert "unlinked_variables" not in result


@requires_slurm
def test_objective_variables_in_no_constraint_are_reported_with_a_passing_result(tmp_path):
    code = GENERATOR.replace('    model.setObjective(-data["cost"] * opening + flow, "minimize")',
                             '    shortfall = model.addVar("shortfall_0", vtype="C", lb=0)\n'
                             '    model.setObjective(-data["cost"] * opening + flow + 9 * shortfall, "minimize")')
    generator, config = prepare(tmp_path, code)
    result = run(tmp_path / "output", generator, config)
    assert result["success"], result.get("error")
    assert result["unlinked_variables"] == {
        "count": 1, "of": 3, "families": {"shortfall_#": 1}, "seed": 11,
        "examples": [{"name": "shortfall_0", "objective": 9.0, "lower": 0.0, "upper": None}]}


@requires_slurm
@pytest.mark.parametrize("flow_type, extra_family, problems", [
    ("continuous", "capacity", []),
    ("integer", "balance", ["variable family flow is integer in the specification, but 2 of 2 of its variables are continuous",
                            "constraint family balance has no rows"])])
def test_declared_families_are_checked_before_any_solve(tmp_path, monkeypatch, flow_type, extra_family, problems):
    declared = {"sense": "minimize", "variables": [{"name": "opening", "type": "binary"}, {"name": "flow", "type": flow_type}],
                "constraints": [{"name": "demand", "optional": False}, {"name": extra_family, "optional": False}]}
    generator, config = prepare(tmp_path, families=declared)
    if problems:
        monkeypatch.setattr(generic_worker, "audit_mps", lambda *args, **kwargs: pytest.fail("solved before the family check"))
    result = run(tmp_path / "output", generator, config)
    assert result["families"] == {"status": "failed" if problems else "passed", "problems": problems}
    if problems:
        assert result["status"] == "family_mismatch" and result["error"]["type"] == "FamilyMismatch"
        assert "Variables by name: flow_*: 1, opening_*: 1. Rows by name: capacity_*: 1, demand_*: 1." in result["error"]["message"]
    else:
        assert result["success"], result.get("error")


@requires_slurm
def test_seed_labels_alone_do_not_create_new_mathematical_instances(tmp_path):
    code = GENERATOR.replace('float(seed + 10)', '10.0').replace('"cost": 10.0', '"seed_label": seed, "cost": 10.0')
    generator, config = prepare(tmp_path, code)
    result = run(tmp_path / "output", generator, config)
    assert not result["success"]
    assert "identical mathematical matrix" in result["error"]["message"]


@requires_slurm
def test_model_nondeterminism_is_checked_even_when_data_is_reproducible(tmp_path):
    code = GENERATOR.replace('from pyscipopt import Model', 'from pyscipopt import Model\nCOUNTER = [0]')
    code = code.replace('model = Model()', 'COUNTER[0] += 1\n    model = Model()')
    code = code.replace('-data["cost"] * opening', '-(data["cost"] + COUNTER[0]) * opening')
    generator, config = prepare(tmp_path, code, seeds=[11])
    result = run(tmp_path / "output", generator, config)
    assert not result["success"]
    assert "Model construction is not reproducible" in result["error"]["message"]


@requires_slurm
def test_data_mutation_in_model_builder_is_rejected(tmp_path):
    code = GENERATOR.replace('model = Model()', 'data["cost"] = 999\n    model = Model()')
    generator, config = prepare(tmp_path, code, seeds=[11])
    result = run(tmp_path / "output", generator, config)
    assert not result["success"]
    assert "build_model modified" in result["error"]["message"]


@requires_slurm
def test_proven_infeasible_instance_permits_only_data_recipe_repair(tmp_path):
    generator, config = prepare(tmp_path, seeds=[11], profile={"demand": 4})
    result = run(tmp_path / "output", generator, config)
    assert not result["success"]
    assert result["status"] == "infeasible"
    assert result["repairable"] == "data_only"
    assert result["error"]["type"] == "InfeasibleInstance"
    manifest = json.loads((tmp_path / "output/instances/seed_11/manifest.json").read_text())
    assert manifest["audit"]["solver_status"] == "infeasible"
    assert manifest["validation"]["incumbent_validation"] == "not_available"
    assert result["instances"] == []


@requires_slurm
def test_valid_named_witness_is_checked_and_preserved_before_solver_validation(tmp_path):
    code = GENERATOR.replace('return {"cost":',
        'return {"feasibility_witness": {"opening": 1, "flow": profile.get("demand", 2)}, "cost":')
    generator, config = prepare(tmp_path, code)
    result = run(tmp_path / "output", generator, config)
    assert result["success"], result.get("error")
    assert result["validation"]["feasibility_witnesses_checked"] == 2
    assert result["validation"]["feasibility_witnesses_not_provided"] == 0
    assert result["validation"]["feasibility_witness"] == "passed"
    for check, instance in zip(result["generation_checks"], result["instances"]):
        assert check["feasibility_witness"] == "passed"
        assert check["witness_check"]["valid"]
        manifest = instance["manifest"]
        assert manifest["validation"]["feasibility_witness"] == "passed"
        assert manifest["validation"]["mps_roundtrip"] == "passed"
        assert manifest["validation"]["incumbent_validation"] == "passed"
        assert manifest["witness_check"]["objective"] < 0


@requires_slurm
@pytest.mark.parametrize("witness, expected_error", [
    ({"opening": 0, "flow": 2}, "capacity"),
    ({"opening": 1, "bogus": 1.0}, "exactly"),
    ({"opening": 1, "flow": "2"}, "finite"),
    (None, "exactly"),
])
@pytest.mark.parametrize("policy", ["require", "prefer"])
def test_invalid_witness_is_reported_with_the_solver_verdict(tmp_path, witness, expected_error, policy):
    code = GENERATOR.replace('return {"cost":', f'return {{"feasibility_witness": {witness!r}, "cost":')
    generator, config = prepare(tmp_path, code, seeds=[11], feasibility={"witness": policy})
    result = run(tmp_path / "output", generator, config)
    manifest = json.loads((tmp_path / "output/instances/seed_11/manifest.json").read_text())
    assert manifest["witness_check"]["valid"] is False and manifest["validation"]["feasibility_witness"] == "failed"
    # The solver still runs, so the repair learns whether the instance itself is feasible.
    assert manifest["validation"]["incumbent_validation"] == "passed"
    if policy == "require":
        assert not result["success"] and result["repairable"] is True and result["instances"] == []
        assert result["error"]["type"] == "InvalidFeasibilityWitness"
        message = result["error"]["message"]
        assert expected_error in message and "solver found a feasible solution" in message
        if expected_error == "capacity":
            assert message.startswith("Invalid feasibility_witness, violations over the whole instance: rows capacity: 1 of 1 violated")
    else:
        assert result["success"], result.get("error")
        assert manifest["feasibility"]["basis"] == ["incumbent"] and manifest["feasibility"]["witness_invalid"] is True
        assert result["feasibility"]["witness_invalid"] == 1 and result["witness_warning"]["seed"] == 11
        assert expected_error in result["witness_warning"]["message"]
        assert result["validation"]["feasibility_witness"] == "invalid_for_some"


@requires_slurm
def test_manifests_record_features_difficulty_and_batch_quality(tmp_path):
    generator, config = prepare(tmp_path)
    result = run(tmp_path / "output", generator, config)
    assert result["success"], result.get("error")
    manifest = result["instances"][0]["manifest"]
    assert manifest["features"]["constraint_classes"]["variable_bound"] == 1
    assert manifest["difficulty"]["tier"] == "trivial"
    assert manifest["audit"]["presolve"]["variables_after"] is not None
    assert manifest["audit"]["lp_relaxation"]["status"] == "optimal" and manifest["difficulty"]["integrality_gap"] >= 0
    assert result["usefulness"]["status"] == "flagged" and result["validation"]["usefulness"] == "flagged"
    # Seeds change only one cost coefficient by about 5%, which the batch report flags without failing.
    assert result["diversity"]["status"] == "near_duplicates" and result["diversity"]["near_duplicate_pairs"] == [[0, 1]]
    assert 0 < result["diversity"]["min_value_change"] < 0.01
    strict_dir = tmp_path / "strict"
    strict_dir.mkdir()
    generator, config = prepare(strict_dir, usefulness={"policy": "require_nontrivial"})
    strict = run(strict_dir / "output", generator, config)
    assert not strict["success"] and strict["status"] == "not_useful" and strict["repairable"] == "data_only"
    assert "presolve removed" in strict["error"]["message"] and "nodes" in strict["error"]["message"]


INDEPENDENT = """from pyscipopt import Model

def build_model(data):
    model = Model()
    opened = model.addVar("o", vtype="B")
    shipped = model.addVar("f", vtype="C", lb=0, ub=3)
    model.addCons(shipped >= data["demand"], name="d")
    model.addCons(shipped <= 3 * opened, name="c")
    model.setObjective(data["cost"] * opened - shipped, "maximize")
    return model
"""


@requires_slurm
@pytest.mark.parametrize("variant, expected", [("same", "agree"), ("different", "disagree")])
def test_validation_profile_and_independent_crosscheck(tmp_path, variant, expected):
    independent = tmp_path / "independent.py"
    independent.write_text(INDEPENDENT if variant == "same" else INDEPENDENT.replace("- shipped", "- 2 * shipped"))
    generator, config = prepare(tmp_path, validation_profiles=[{"name": "small", "profile": {"demand": 1}}],
                                crosscheck={"mode": "gate", "module": str(independent)})
    result = run(tmp_path / "output", generator, config)
    assert result["profile_checks"][0]["status"] == "passed"
    assert result["crosscheck"]["status"] == expected and result["crosscheck"]["data_profile"] == "small"
    assert result["success"] is (expected == "agree")
    if expected == "disagree":
        assert result["error"]["type"] == "CrosscheckDisagreement" and result["repairable"] is True


@requires_slurm
@pytest.mark.parametrize("side", ["model", "data", "unknown"])
def test_an_infeasible_instance_with_a_failing_witness_is_diagnosed_by_the_independent_versions(tmp_path, side):
    # model: the candidate caps the flow at 1 where the specification allows 3; data: a demand of 5 exceeds
    # every version's capacity of 3; unknown: no independent versions to ask.
    code = GENERATOR.replace('return {"cost":', 'return {"feasibility_witness": {"opening": 1, "flow": data_flow}, "cost":')
    code = code.replace("def generate_data(seed, profile):", "def generate_data(seed, profile):\n    data_flow = profile.get('demand', 2)")
    if side == "model":
        code = code.replace("flow <= 3 * opening", "flow <= 1 * opening")
    independent = tmp_path / "independent.py"
    independent.write_text(INDEPENDENT)
    crosscheck = {"mode": "gate", "modules": [str(independent)]} if side != "unknown" else "off"
    generator, config = prepare(tmp_path, code, seeds=[11], profile={"demand": 2 if side == "model" else 5},
                                crosscheck=crosscheck)
    result = run(tmp_path / "output", generator, config)
    assert not result["success"] and result["error"]["type"] == "InvalidFeasibilityWitness"
    assert result["fault"]["side"] == side
    message = result["error"]["message"]
    if side == "model":
        assert message.startswith("Diagnosis: 1 of 1 build_model versions written independently") and "more restrictive" in message
    elif side == "data":
        assert message.startswith("Diagnosis: all 1 build_model versions") and "data recipe generates infeasible" in message
    else:
        assert message.startswith("Invalid feasibility_witness")


@requires_slurm
def test_solvers_label_and_agree_on_a_small_knapsack(tmp_path):
    import pyscipopt
    from instance_factory import labels, solvers
    model = pyscipopt.Model()
    model.hideOutput()
    items = [model.addVar(f"x{i}", vtype="B") for i in range(6)]
    model.addCons(pyscipopt.quicksum((i + 2) * x for i, x in enumerate(items)) <= 11, name="cap")
    model.setObjective(pyscipopt.quicksum((i + 3) * x for i, x in enumerate(items)) + 1, "maximize")
    model.writeProblem(str(tmp_path / "k.mps"), trans=False)
    model.freeProb()
    scip = solvers.solve_scip(tmp_path / "k.mps", 10)
    assert scip["status"] == "optimal" and scip["sense"] == "maximize" and len(scip["values"]) == 6
    result = labels.label(tmp_path / "k.mps", solvers.usable(), 10)
    assert result["optimality_proven"] and result["best_known_objective"] == scip["objective"]
    assert all(entry["incumbent_check"]["valid"] for entry in result["solvers"])
    if "highs" in solvers.usable():
        assert result["agreement"]["status"] == "agree"


WITNESS_GENERATOR = GENERATOR.replace(
    'return {"cost": float(seed + 10), "demand": profile.get("demand", 2)}',
    'return {"cost": float(seed + 10), "demand": profile.get("demand", 2), '
    '"feasibility_witness": {"opening": profile.get("open", 1)}}')


@requires_slurm
@pytest.mark.parametrize("opened, accepted", [(1, True), (0, False)])
def test_partial_witness_is_completed_by_scip_or_rejected(tmp_path, opened, accepted):
    # Strict policy: under the default "prefer" an uncompletable witness falls back to the solver incumbent.
    generator, config = prepare(tmp_path, code=WITNESS_GENERATOR, profile={"demand": 2, "open": opened},
                                feasibility={"witness": "require"})
    result = run(tmp_path / "output", generator, config)
    assert result["success"] is accepted, result.get("error")
    if accepted:
        check = result["instances"][0]["manifest"]["witness_check"]
        assert check["omitted_examples"] == ["flow"] and check["completion"]["completed_variables"] == 1
        assert result["instances"][0]["manifest"]["validation"]["feasibility_witness"] == "passed"
    else:
        message = result["error"]["message"]
        assert result["error"]["type"] == "InvalidFeasibilityWitness" and "SCIP proved" in message
        # The elastic diagnosis names a row the fixed opening=0 forces to break.
        assert "least total violation breaks these rows" in message and ("capacity shift" in message or "demand shift" in message)
        assert "flow(free)" in message


NESTED_WITNESS = '''from pyscipopt import Model, quicksum

def generate_data(seed, profile):
    return {"cap": [2.0 + seed % 3, 3.0], "feasibility_witness": {"x": [[1, 0], [0, 1]], "y": [2.0, 3.0]}}

def build_model(data):
    model = Model()
    model.hideOutput()
    x = [[model.addVar(f"x_{i}_{j}", vtype="B") for j in range(2)] for i in range(2)]
    y = [model.addVar(f"y_{i}", lb=0) for i in range(2)]
    for i in range(2):
        model.addCons(quicksum(x[i]) == 1, name=f"assign_{i}")
        model.addCons(y[i] <= data["cap"][i] * x[i][i], name=f"cap_{i}")
    model.setObjective(quicksum(y), "maximize")
    return model
'''


@requires_slurm
def test_nested_witness_is_flattened_to_model_names(tmp_path):
    assert generic_worker.flatten_witness({"x": [[1, 0]], "y": {"a": 2}, "z": 3}) == (
        {"x_0_0": 1, "x_0_1": 0, "y_a": 2, "z": 3}, True)
    assert generic_worker.flatten_witness({"x_0": 1}) == ({"x_0": 1}, False)
    generator, config = prepare(tmp_path, code=NESTED_WITNESS)
    result = run(tmp_path / "output", generator, config)
    assert result["success"], result.get("error")
    check = result["instances"][0]["manifest"]["witness_check"]
    assert check["valid"] and check["nested_witness_flattened"] and "omitted_variables" not in check
    wrong = NESTED_WITNESS.replace('"y": [2.0, 3.0]', '"y": [2.0, 3.0], "w": [1]')
    (tmp_path / "wrong").mkdir()
    generator, config = prepare(tmp_path / "wrong", code=wrong)
    result = run(tmp_path / "wrong" / "output", generator, config)
    # Default "prefer": the solver incumbent certifies the instance and the warning carries the flattening hint.
    assert result["success"] and "x[i][j] -> x_i_j" in result["witness_warning"]["message"]


CONSTANT = GENERATOR.replace('    model.setObjective(-data["cost"] * opening + flow, "minimize")',
                             '    model.addCons(opening == 1, name="open")\n    model.setObjective(data["cost"] * opening, "minimize")')
ZERO = GENERATOR.replace('    model.setObjective(-data["cost"] * opening + flow, "minimize")',
                         '    model.addCons(flow <= data["cost"], name="budget")\n    model.setObjective(0 * flow, "minimize")')


@requires_slurm
@pytest.mark.parametrize("variant, status", [("varies", "varies"), ("constant", "constant"), ("zero", "no_objective")])
def test_the_job_records_whether_the_objective_can_rank_solutions(tmp_path, variant, status):
    code = {"varies": GENERATOR, "constant": CONSTANT, "zero": ZERO}[variant]
    generator, config = prepare(tmp_path, code=code, objective_check="gate")
    result = run(tmp_path / "output", generator, config)
    # Recorded, never failing the job: the orchestrator decides (one repair, the candidate kept).
    assert result["objective_check"]["status"] == status and result["success"] is True
    if status == "constant":
        assert result["objective_check"]["message"].startswith("The objective is constant")


@requires_slurm
def test_the_job_reports_which_data_keys_data_fields_describes(tmp_path):
    described = 'DATA_FIELDS = {"cost": "reward for opening the facility"}\n\n' + GENERATOR
    for name, code, expected in (("missing", GENERATOR, {"status": "missing", "keys": 2}),
                                 ("partial", described, {"status": "partial", "keys": 2, "undescribed": ["demand"]})):
        (tmp_path / name).mkdir()
        generator, config = prepare(tmp_path / name, code=code)
        assert run(tmp_path / name / "output", generator, config)["data_fields"] == expected


@requires_slurm
def test_crosscheck_agrees_when_any_independent_version_matches(tmp_path):
    wrong = tmp_path / "wrong.py"
    wrong.write_text(INDEPENDENT.replace("- shipped", "- 2 * shipped"))
    right = tmp_path / "right.py"
    right.write_text(INDEPENDENT)
    broken = tmp_path / "broken.py"
    broken.write_text(INDEPENDENT.replace('data["demand"]', 'data["missing"]'))
    cases = (("split", [wrong, right], "agree"), ("one_broken", [broken, wrong], "disagree"),
             ("all_broken", [broken], "independent_failed"))
    for name, modules, expected in cases:
        directory = tmp_path / name
        directory.mkdir()
        generator, config = prepare(directory, validation_profiles=[{"name": "small", "profile": {"demand": 1}}],
                                    crosscheck={"mode": "gate", "modules": [str(m) for m in modules],
                                                "bases": ["specification", "task"][:len(modules)]})
        result = run(directory / "output", generator, config)
        assert result["crosscheck"]["status"] == expected, name
        assert result["success"] is (expected != "disagree"), name
        if name == "split":  # each version records what its author read and whether it matches
            assert [(entry["basis"], entry["matches"]) for entry in result["crosscheck"]["independents"]] == [
                ("specification", False), ("task", True)]
    assert result["crosscheck"]["independents"][0]["status"] == "failed"


@requires_slurm
def test_witness_with_wrong_continuous_values_is_certified_by_its_integer_part(tmp_path):
    code = GENERATOR.replace('return {"cost": float(seed + 10), "demand": profile.get("demand", 2)}',
                             'return {"cost": float(seed + 10), "demand": 2, "feasibility_witness": {"opening": 1, "flow": 0.5}}')
    generator, config = prepare(tmp_path, code=code, seeds=[11])
    result = run(tmp_path / "output", generator, config)
    assert result["success"], result.get("error")
    check = result["instances"][0]["manifest"]["witness_check"]
    assert check["continuous_values_recomputed"] and "Linear constraint violated: demand" in check["original_errors"][0]


@requires_slurm
def test_hanging_generate_data_becomes_actionable_feedback(tmp_path):
    code = GENERATOR.replace('    return {"cost": float(seed + 10), "demand": profile.get("demand", 2)}',
                             '    while True:\n        try:\n            pass\n        except Exception:\n            pass')
    generator, config = prepare(tmp_path, code=code, seeds=[11], code_time_limit=1)
    result = run(tmp_path / "output", generator, config)
    assert not result["success"] and result["error"]["type"] == "TimeoutError"
    assert "generate_data(seed=11) did not return within 1 s" in result["error"]["message"]
    assert "interrupted at line" in result["error"]["message"] and "in generate_data" in result["error"]["message"]


COMPLETE_WITNESS = GENERATOR.replace(
    'return {"cost": float(seed + 10), "demand": profile.get("demand", 2)}',
    'return {"cost": float(seed + 10), "demand": 2, "feasibility_witness": {"opening": 1, "flow": 2}}')


def fake_audit(status, solver_status):
    def audit(path, snapshot, time_limit, solve=True, solver="scip"):
        return {"valid": False, "status": status, "repairable": "data_only" if status == "infeasible" else False,
                "solver_status": solver_status, "has_incumbent": False, "incumbent_validation": "not_available",
                "optimality_proven": False, "mps_roundtrip": {"valid": True, "status": "passed", "errors": []},
                "solve_seconds": time_limit, "nodes": 1000, "errors": ["No incumbent is available."]}
    return audit


@requires_slurm
@pytest.mark.parametrize("witnessed", [True, False])
def test_hard_instance_with_checked_witness_is_accepted_as_unsolved(tmp_path, monkeypatch, witnessed):
    monkeypatch.setattr(generic_worker, "audit_mps", fake_audit("inconclusive", "timelimit"))
    generator, config = prepare(tmp_path, code=COMPLETE_WITNESS if witnessed else GENERATOR, seeds=[11])
    result = run(tmp_path / "output", generator, config)
    if witnessed:
        assert result["success"], result.get("error")
        manifest = result["instances"][0]["manifest"]
        assert manifest["difficulty"]["tier"] == "unsolved" and manifest["validation"]["feasibility"] == "certified"
        assert manifest["feasibility"] == {"certified": True, "basis": ["witness"], "policy": "certified", "witness_objective": -19.0}
        assert result["feasibility"]["witness_only"] == 1 and result["validation"]["feasibility"] == "all_certified"
    else:
        assert not result["success"] and result["status"] == "inconclusive"


@requires_slurm
@pytest.mark.parametrize("witnessed", [True, False])
def test_hard_validation_profile_is_a_warning_not_a_run_ending_failure(tmp_path, monkeypatch, witnessed):
    real = generic_worker.audit_mps
    hard = fake_audit("inconclusive", "timelimit")
    # Only the reduced profile is hard; the default seeds solve normally.
    monkeypatch.setattr(generic_worker, "audit_mps", lambda path, *args, **kwargs: (
        hard if "/profiles/" in str(path) else real)(path, *args, **kwargs))
    generator, config = prepare(tmp_path, code=COMPLETE_WITNESS if witnessed else GENERATOR, seeds=[11],
                                validation_profiles=[{"name": "small", "profile": {"demand": 1}}])
    result = run(tmp_path / "output", generator, config)
    assert result["success"], result.get("error")
    check = result["profile_checks"][0]
    assert check["status"] == "passed" and check["certified_by_witness"] is witnessed
    assert result["crosscheck"].get("data_profile") != "small"


@requires_slurm
def test_worker_validates_with_the_configured_solver(tmp_path):
    pytest.importorskip("highspy")
    generator, config = prepare(tmp_path, solver={"name": "highs"},
                                validation_profiles=[{"name": "small", "profile": {"demand": 1}}])
    result = run(tmp_path / "output", generator, config)
    assert result["success"], result.get("error")
    manifest = result["instances"][0]["manifest"]
    assert manifest["audit"]["solver"]["name"] == "highs" and manifest["difficulty"]["solver"] == "highs"
    assert manifest["validation"]["incumbent_validation"] == "passed"


@requires_slurm
def test_solver_infeasible_despite_valid_witness_is_reported_as_numerical(tmp_path, monkeypatch):
    monkeypatch.setattr(generic_worker, "audit_mps", fake_audit("infeasible", "infeasible"))
    generator, config = prepare(tmp_path, code=COMPLETE_WITNESS, seeds=[11])
    result = run(tmp_path / "output", generator, config)
    assert not result["success"] and result["repairable"] is True and "numerically unstable" in result["error"]["message"]


@requires_slurm
@pytest.mark.parametrize("policy, certified", [("certified", [True, True]), ("allow_unverified", [True, False])])
def test_sampled_solving_never_skips_an_unwitnessed_instance_unless_allowed(tmp_path, policy, certified):
    generator, config = prepare(tmp_path, seeds=[11, 12], solve_policy={"every": 2}, feasibility={"policy": policy})
    result = run(tmp_path / "output", generator, config)
    assert result["success"], result.get("error")
    assert [item["manifest"]["feasibility"]["certified"] for item in result["instances"]] == certified
    assert result["feasibility"]["unverified"] == certified.count(False)
    assert result["validation"]["feasibility"] == ("all_certified" if all(certified) else "partially_unverified")


@requires_slurm
def test_calibration_scan_reports_curve_and_ineffective_parameter(tmp_path):
    from instance_factory import calibrate
    generator = tmp_path / "generator.py"
    generator.write_text(GENERATOR)
    config = {"parameter_schema": [{"name": "demand", "type": "integer", "default": 2, "minimum": 1, "maximum": 3,
                                    "role": "difficulty", "adjustable": True}],
              "calibration": {"parameters": ["demand"], "strategy": "scan", "metric": "nodes", "target": [0, 5],
                              "time_limit": 5, "seeds": [1, 2], "points": 3, "max_probes": 5, "base_profile": {"demand": 2}}}
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    report = calibrate.compute(tmp_path, generator, path)
    assert report["status"] == "calibrated" and [r["values"]["demand"] for r in report["curve"]] == [1, 2, 3]
    assert len(report["curve"][0]["seeds"]) == 2 and report["effects"]["demand"]["ineffective"] is True
    assert report["recommended"]["values"]["demand"] in (1, 2, 3)


def test_crosscheck_skips_pointless_solves_and_decides_from_bounds(tmp_path, monkeypatch):
    calls = []

    def built(path, index, case, run_dir):
        return {"module": path, "sense": "minimize", "dimensions": {}}, {"sense": "minimize"}, run_dir / path

    def solved(entry, snapshot, destination, case, limit, solver="scip"):
        calls.append((entry["module"], limit))
        entry.update(outcomes[entry["module"]])
        return entry

    monkeypatch.setattr(generic_worker, "_independent_built", built)
    monkeypatch.setattr(generic_worker, "_independent_solved", solved)
    config = {"crosscheck": {"mode": "gate", "modules": ["a.py", "b.py"]}}

    def case(status, objective, seconds):
        return {"profile_name": "small", "snapshot": {"sense": "minimize", "dimensions": {}},
                "audit": {"solver_status": status, "objective": objective, "solve_seconds": seconds}}

    # Without a proven candidate optimum the independents are built but not solved.
    outcomes = {}
    result = generic_worker._crosscheck(config, tmp_path, case("timelimit", 10.0, 60.0), 60)
    assert result["status"] == "inconclusive" and calls == []
    assert [entry["status"] for entry in result["independents"]] == ["not_solved", "not_solved"]

    # The independent limit scales with the candidate's solve time; an unfinished solve whose
    # incumbent-to-bound interval excludes the candidate optimum is a decided mismatch.
    calls.clear()
    outcomes = {"a.py": {"status": "time_limit", "objective": 14.0, "dual_bound": 12.0},
                "b.py": {"status": "time_limit", "objective": 11.0, "dual_bound": 9.0}}
    result = generic_worker._crosscheck(config, tmp_path, case("optimal", 10.0, 2.0), 60)
    assert [limit for _, limit in calls] == [20.0, 20.0]
    assert result["status"] == "disagree" and result["votes"] == {"agree": 0, "disagree": 1}
    assert result["excluded_by_bounds"][0]["module"] == "a.py"
    outcomes["b.py"] = {"status": "optimal", "objective": 10.0, "dual_bound": 10.0}
    assert generic_worker._crosscheck(config, tmp_path, case("optimal", 10.0, 2.0), 60)["status"] == "agree"
    outcomes = {name: {"status": "time_limit", "objective": 11.0, "dual_bound": 9.0} for name in ("a.py", "b.py")}
    assert generic_worker._crosscheck(config, tmp_path, case("optimal", 10.0, 30.0), 60)["status"] == "inconclusive"

    # The job starts before the independent versions exist; it reads them when the orchestrator writes them.
    pending = {"crosscheck": {"mode": "gate", "pending": "crosscheck_modules.json"}, "crosscheck_wait_seconds": 30}
    writer = threading.Timer(1.0, lambda: (tmp_path / "crosscheck_modules.json").write_text(json.dumps(config["crosscheck"])))
    writer.start()
    result = generic_worker._crosscheck(pending, tmp_path, case("optimal", 10.0, 30.0), 60)
    assert result["modules"] == ["a.py", "b.py"] and result["waited_for_independents_seconds"] >= 0.9
    (tmp_path / "crosscheck_modules.json").unlink()
    late = generic_worker._crosscheck({**pending, "crosscheck_wait_seconds": 0}, tmp_path, case("optimal", 10.0, 30.0), 60)
    assert late["status"] == "unavailable" and "not written within" in late["error"]


def test_crosscheck_reads_optima_within_the_gap_and_feasibility_problems_by_feasibility(tmp_path, monkeypatch):
    def built(path, index, case, run_dir):
        return {"module": path, "sense": "maximize", "dimensions": {}}, {"sense": "maximize"}, run_dir / path

    def solved(entry, snapshot, destination, case, limit, solver="scip"):
        entry.update(outcomes[entry["module"]])
        return entry

    monkeypatch.setattr(generic_worker, "_independent_built", built)
    monkeypatch.setattr(generic_worker, "_independent_solved", solved)
    config = {"crosscheck": {"mode": "gate", "modules": ["a.py", "b.py"]}}

    def case(objective, bound, cost=1.0):
        return {"profile_name": "small", "audit": {"solver_status": "optimal", "objective": objective, "dual_bound": bound,
                                                   "solve_seconds": 1.0},
                "snapshot": {"sense": "maximize", "dimensions": {}, "variables": [{"name": "x", "objective": cost}]}}

    # "Optimal" means optimal within the solver's gap: optima 1e-5 apart whose bounds reach each other agree.
    outcomes = {"a.py": {"status": "optimal", "objective": 390998.02, "dual_bound": 391023.68},
                "b.py": {"status": "optimal", "objective": 390992.76, "dual_bound": 391023.87}}
    assert generic_worker._crosscheck(config, tmp_path, case(391003.57, 391020.0), 60)["status"] == "agree"
    outcomes = {"a.py": {"status": "optimal", "objective": 9851.32, "dual_bound": 9851.9},
                "b.py": {"status": "optimal", "objective": 9851.52, "dual_bound": 9851.9}}
    result = generic_worker._crosscheck(config, tmp_path, case(197.36, 197.37), 60)
    assert result["status"] == "disagree" and result["independents_agree"] is True

    # Without objective terms the versions are compared on feasibility, whatever objective their authors chose.
    outcomes = {"a.py": {"status": "infeasible", "objective": None, "dual_bound": None},
                "b.py": {"status": "optimal", "objective": 1.0, "dual_bound": 1.0}}
    result = generic_worker._crosscheck(config, tmp_path, case(0.0, 0.0, cost=0.0), 60)
    assert (result["status"], result["comparison"], result["votes"]) == ("agree", "feasibility", {"agree": 1, "disagree": 1})
    outcomes["b.py"] = {"status": "infeasible", "objective": None, "dual_bound": None}
    assert generic_worker._crosscheck(config, tmp_path, case(0.0, 0.0, cost=0.0), 60)["status"] == "disagree"
    outcomes = {name: {"status": "time_limit", "objective": None, "dual_bound": 3.0} for name in ("a.py", "b.py")}
    assert generic_worker._crosscheck(config, tmp_path, case(0.0, 0.0, cost=0.0), 60)["status"] == "inconclusive"


def test_crosscheck_compares_sdp_optima_at_the_dimacs_tolerance(tmp_path, monkeypatch):
    # Two equivalent SDP formulations (one with redundant rows) on an SDP without a strictly feasible point: the
    # interior-point optima differ by 5e-6 relative, within the DIMACS tolerance but not within 1e-6.
    monkeypatch.setattr(generic_worker, "_independent_built", lambda path, index, case, run_dir: (
        {"module": path, "sense": "minimize", "dimensions": {}}, {"sense": "minimize"}, run_dir / path))
    monkeypatch.setattr(generic_worker, "_independent_solved", lambda entry, *rest, **options: entry.update(
        status="optimal", objective=21650.025127453962, dual_bound=21650.025127453962) or entry)
    config = {"crosscheck": {"mode": "gate", "modules": ["a.py"]}}
    case = {"profile_name": "small", "audit": {"solver_status": "optimal", "objective": 21650.13962085733,
                                               "dual_bound": 21650.13962085733, "solve_seconds": 1.0},
            "snapshot": {"sense": "minimize", "dimensions": {}, "variables": [{"name": "Y", "objective": 1.0}]}}
    monkeypatch.setitem(generic_worker.MODEL, "form", "milp")
    assert generic_worker._crosscheck(config, tmp_path, case, 60)["status"] == "disagree"
    monkeypatch.setitem(generic_worker.MODEL, "form", "sdp")
    assert generic_worker._crosscheck(config, tmp_path, case, 60)["status"] == "agree"
    case["audit"].update(objective=21651.0, dual_bound=21651.0)
    assert generic_worker._crosscheck(config, tmp_path, case, 60)["status"] == "disagree"


@requires_slurm
def test_quick_selftest_passes_in_a_compute_job(capsys):
    from instance_factory import selftest
    selftest.main()
    assert "harness selftest passed" in capsys.readouterr().out


@requires_slurm
def test_seeds_solved_concurrently_match_the_sequential_results(tmp_path):
    outcomes = {}
    for cpus in (1, 2):
        directory = tmp_path / f"cpus_{cpus}"
        directory.mkdir()
        generator, config = prepare(directory, seeds=[11, 12, 13], slurm={"cpus": cpus})
        result = run(directory / "output", generator, config)
        assert result["success"], result.get("error")
        outcomes[cpus] = [(item["seed"], item["manifest"]["audit"]["solver_status"], item["manifest"]["audit"]["objective"],
                           item["manifest"]["model_matrix_sha256"], item["manifest"]["feasibility"]["certified"])
                          for item in result["instances"]]
    assert outcomes[1] == outcomes[2] and [seed for seed, *_ in outcomes[2]] == [11, 12, 13]


SIZED = '''from pyscipopt import Model, quicksum

def generate_data(seed, profile):
    return {"n": profile["n"], "extra": EXTRA, "cost": seed}

def build_model(data):
    model = Model()
    xs = [model.addVar("x_" + str(i), vtype="B") for i in range(data["n"] + data["extra"])]
    model.addCons(quicksum(xs) >= 1, name="cover")
    model.setObjective(quicksum(xs), "minimize")
    return model
'''


@requires_slurm
@pytest.mark.parametrize("case", ["fits", "too_large", "ignores_profile"])
def test_size_limit_failures_measure_the_largest_scale_that_fits(tmp_path, monkeypatch, case):
    from instance_factory import generic_validation
    monkeypatch.setattr(generic_validation, "MAX_VARIABLES", 100)
    schema = [{"name": "n", "type": "integer", "default": 400, "minimum": 10, "maximum": 1000, "role": "size", "adjustable": True}]
    code = SIZED.replace("EXTRA", "500" if case == "too_large" else "0")
    if case == "ignores_profile":
        code = code.replace('profile["n"]', '(profile.get("parameters") or {}).get("n", 400)')
    generator, config = prepare(tmp_path, code=code, profile={"n": 400}, parameter_schema=schema)
    result = run(tmp_path / "output", generator, config)
    fit, message = result["size_fit"], result["error"]["message"]
    assert not result["success"] and "Model must have 1–100 variables" in message
    if case == "ignores_profile":
        assert fit["status"] == "no_fit" and fit["unchanged"]
        assert ('same size at every scale of the size parameters tried, down to {"n": 10}: generate_data does not size '
                "them by these parameters" in message and "profile['n']" in message)
    elif case == "fits":
        # Halving until four seeds build (100 variables), then the midpoint back up (141) does not fit.
        assert fit["status"] == "fits" and fit["profile"] == {"n": 100} and fit["factor"] == 0.25
        assert [probe["factor"] for probe in fit["probes"]] == [0.5, 0.25, 0.3536]
        assert "sparser" not in message
    else:
        # Fewer variables at each scale, but never within the limit.
        assert fit["status"] == "no_fit" and fit["minimum_profile"] == {"n": 10} and not fit["unchanged"]
        assert ('At the smallest size profile tried ({"n": 10}) the model still exceeds a size limit' in message
                and "make the formulation sparser" in message)


class Cover:
    """``cols`` binary variables and ``rows`` covering constraints; ``ignore`` makes the size fixed, and more than
    ``fails_above`` columns fail, more than ``slow_above`` take 2 s."""

    ignore, fails_above, slow_above = False, None, None

    @classmethod
    def generate_data(cls, seed, profile):
        if cls.fails_above and profile["cols"] > cls.fails_above:
            raise ValueError("too many columns for this recipe")
        if cls.slow_above and profile["cols"] > cls.slow_above:
            time.sleep(2.0)
        return {"rows": 50 if cls.ignore else profile["rows"], "cols": 200 if cls.ignore else profile["cols"], "seed": seed}

    @staticmethod
    def build_model(data):
        from pyscipopt import Model, quicksum
        model = Model()
        xs = [model.addVar(f"x_{k}", vtype="B") for k in range(data["cols"])]
        for i in range(data["rows"]):
            model.addCons(quicksum(xs[k] for k in range(i, data["cols"], data["rows"])) >= 1, name=f"cover_{i}")
        model.setObjective(quicksum(xs), "minimize")
        return model


def _cover_fit(monkeypatch, reference, default, ignore=False, fails_above=None, slow_above=None):
    monkeypatch.setattr(Cover, "ignore", ignore)
    monkeypatch.setattr(Cover, "fails_above", fails_above)
    monkeypatch.setattr(Cover, "slow_above", slow_above)
    schema = [{"name": "rows", "type": "integer", "default": default[1], "minimum": 2, "maximum": 5000, "role": "size",
               "adjustable": True},
              {"name": "cols", "type": "integer", "default": default[0], "minimum": 10, "maximum": 20000, "role": "size",
               "adjustable": True}]
    config = {"reference": {"dimensions": {"variables": reference[0], "constraints": reference[1]}}, "parameter_schema": schema}
    profile = {"rows": default[1], "cols": default[0]}
    return generic_worker.fit_reference(Cover, config, profile, 7, {"variables": default[0], "constraints": default[1]})


@pytest.mark.parametrize("case", ["within", "grows", "shrinks", "too_large", "fixed_size", "doubling_fails", "too_slow",
                                  "never_larger"])
def test_reference_fit_moves_each_size_parameter_toward_the_original_instance(monkeypatch, case):
    from instance_factory import generic_validation
    reference, default = {"within": ((220, 40), (200, 50)), "shrinks": ((1_000, 100), (40_000, 2_000)),
                          "fixed_size": ((63_000, 509), (200, 50)), "doubling_fails": ((25_000, 500), (2_000, 500)),
                          "never_larger": ((25_000, 500), (2_000, 500))}.get(case, ((63_000, 509), (2_000, 500)))
    if case == "too_large":
        monkeypatch.setattr(generic_validation, "MAX_VARIABLES", 50_000)
    if case == "too_slow":
        monkeypatch.setitem(generic_worker.LIMITS, "code_seconds", 4.0)
    fit = _cover_fit(monkeypatch, reference, default, ignore=case == "fixed_size",
                     fails_above={"doubling_fails": 3_000, "never_larger": 2_000}.get(case),
                     slow_above=40_000 if case == "too_slow" else None)
    assert fit["reference_variables"] == reference[0] and fit["default_variables"] == default[0]
    if case == "within":
        assert fit["status"] == "within" and "probes" not in fit
    elif case == "fixed_size":
        assert fit["status"] == "no_fit" and "no size parameter changes" in fit["reason"]
    elif case == "never_larger":
        # cols cannot grow at all, and rows grows freely but does not change the variables.
        assert fit["status"] == "no_fit" and fit["reason"] == (
            "larger values of cols fail to build or build too slowly, and no other size parameter changes the number "
            "of variables")
    elif case == "doubling_fails":
        # 4,000 columns fail, 2,500 build: the sensitivity comes from the smaller move, and the fit stays below 3,000.
        assert fit["status"] == "fits" and 2_500 <= fit["variables"] <= 3_000
        assert {"cols": 2_500} in [probe["profile"] for probe in fit["probes"]]
    elif case == "too_slow":
        # Generation above 40,000 columns takes half the 4 s limit, so those sizes count as too large; the fit ends
        # inside a factor of ten of the original.
        assert fit["status"] == "fits" and 6_300 <= fit["variables"] <= 40_000
        assert any("more than 40% of the 4 s limit" in probe.get("error", "") for probe in fit["probes"])
    elif case == "too_large":
        # Steps past the size limit fail to build and are shortened; the fit ends inside a factor of ten of the original.
        assert fit["status"] == "fits" and 6_300 <= fit["variables"] <= 50_000
        assert any("error" in probe for probe in fit["probes"])
    else:
        # Variables follow cols and constraints follow rows, so each parameter moves to its own count.
        assert fit["status"] == "fits" and 0.8 <= fit["variables"] / reference[0] <= 1.25
        assert 0.8 <= fit["constraints"] / reference[1] <= 1.25 and len(fit["probes"]) <= generic_worker.REFERENCE_FIT_PROBES
        assert fit["outside_range"] == (["cols"] if case == "grows" else [])


def test_reference_fit_needs_a_reference_and_size_parameters():
    schema = [{"name": "k", "type": "number", "default": 0.5, "minimum": 0.1, "maximum": 0.9, "role": "difficulty",
               "adjustable": True}]
    size = {"variables": 100, "constraints": 10}
    assert generic_worker.fit_reference(Cover, {"parameter_schema": schema}, {"k": 0.5}, 7, size) is None
    fit = generic_worker.fit_reference(Cover, {"reference": {"dimensions": {"variables": 10_000, "constraints": 50}},
                                               "parameter_schema": schema}, {"k": 0.5}, 7, size)
    assert fit["status"] == "no_size_parameters" and fit["ratio"] == 0.01


LOOSENED = '''from pyscipopt import Model

def generate_data(seed, profile):
    return {"demand": profile["demand"], "capacity": profile["capacity"], "seed": seed}

def build_model(data):
    model = Model()
    x = model.addVar("x", vtype="I", lb=0, ub=10)
    model.addCons(x >= data["demand"] + EXTRA, name="demand")
    model.addCons(x <= data["capacity"], name="capacity")
    model.setObjective(x + 0.01 * SEEDED, "minimize")
    return model
'''


@requires_slurm
@pytest.mark.parametrize("case", ["fits", "identical", "no_fit", "no_difficulty_parameters", "off"])
def test_infeasible_instances_measure_one_difficulty_default_that_gives_every_seed_a_solution(tmp_path, case):
    schema = [{"name": "capacity", "type": "integer", "default": 4, "minimum": 2, "maximum": 9, "role": "difficulty",
               "adjustable": True},
              {"name": "demand", "type": "integer", "default": 6, "minimum": 0, "maximum": 8, "role": "difficulty",
               "adjustable": True}]
    if case == "no_difficulty_parameters":
        schema = [{**entry, "role": "data"} for entry in schema]
    code = LOOSENED.replace("EXTRA", "11" if case == "no_fit" else "0").replace(
        "SEEDED", 'data["seed"] * (data["capacity"] < 9)' if case == "identical" else 'data["seed"]')
    generator, config = prepare(tmp_path, code=code, profile={"capacity": 4, "demand": 6}, parameter_schema=schema,
                                **({"feasibility_fit": "off"} if case == "off" else {}))
    result = run(tmp_path / "output", generator, config)
    assert not result["success"] and result["repairable"] == "data_only"
    message = result["error"]["message"]
    if case == "off":
        assert "feasibility_fit" not in result
        return
    fit = result["feasibility_fit"]
    if case == "fits":
        # Capacity at its minimum stays infeasible; at its maximum every seed is feasible, and so is halfway back.
        assert fit["status"] == "fits" and fit["parameter"] == "capacity" and fit["previous"] == 4
        assert fit["profile"] == {"capacity": 6}
        assert [(probe["profile"], probe["feasible"]) for probe in fit["probes"]] == [
            ({"capacity": 2}, False), ({"capacity": 9}, True), ({"capacity": 6}, True)]
        assert "both ends of its range" not in message
    elif case == "identical":
        # Capacity 9 gives every seed a solution but the same matrix, so demand is moved instead.
        assert fit["status"] == "fits" and fit["profile"] == {"demand": 3} and fit["previous"] == 6
        assert [(probe["profile"], probe["feasible"]) for probe in fit["probes"]] == [
            ({"capacity": 2}, False), ({"capacity": 9}, False), ({"demand": 0}, True), ({"demand": 3}, True)]
        assert fit["probes"][1]["error"] == "different seeds give an identical matrix"
    elif case == "no_fit":
        assert fit["status"] == "no_fit" and len(fit["probes"]) == 4
        assert ("Every declared difficulty parameter (capacity, demand) was also tried at both ends of its range "
                "without giving every seed a solution, so the construction has to change" in message)
    else:
        assert fit == {"status": "no_difficulty_parameters"} and "both ends" not in message
    assert not list((tmp_path / "output/feasibility_fit").glob("*.mps"))


@requires_slurm
def test_construction_failures_across_seeds_and_profiles_are_reported_together(tmp_path):
    # Fails for one extra seed and for the reduced profile; the configured seed itself works.
    code = GENERATOR.replace('    return {"cost": float(seed + 10), "demand": profile.get("demand", 2)}',
                             '    if seed == 12 or profile.get("demand", 2) < 2:\n'
                             '        raise ValueError("could not place every item")\n'
                             '    return {"cost": float(seed + 10), "demand": profile.get("demand", 2)}')
    generator, config = prepare(tmp_path, code=code, seeds=[11],
                                validation_profiles=[{"name": "small", "profile": {"demand": 1}}])
    result = run(tmp_path / "output", generator, config)
    assert not result["success"] and result["error"]["type"] == "ConstructionFailures"
    message = result["error"]["message"]
    assert "failed in 2 of 4 cases" in message and "default profile, seed 12: ValueError: could not place every item" in message
    assert "small profile, seed 11" in message and "in generate_data" in message and result["instances"] == []


def test_halved_sizes_respect_minimums_and_stop_when_nothing_shrinks():
    schema = [{"name": "n", "type": "integer", "role": "size", "adjustable": True, "minimum": 1, "maximum": 99, "default": 9},
              {"name": "w", "type": "number", "role": "size", "adjustable": True, "minimum": 2.0, "maximum": 99, "default": 3.0},
              {"name": "rho", "type": "number", "role": "difficulty", "adjustable": True, "minimum": 0, "maximum": 1, "default": 0.5}]
    assert parameters.halved_sizes(schema, {"n": 9, "w": 3.0, "rho": 0.5}) == {"n": 5, "w": 2.0, "rho": 0.5}
    assert parameters.halved_sizes(schema, {"n": 3, "w": 2.0, "rho": 0.5}) == {"n": 2, "w": 2.0, "rho": 0.5}
    assert parameters.halved_sizes(schema, {"n": 2, "w": 2.0, "rho": 0.5}) is None
    # The crosscheck needs only a solvable instance of the same model: it goes down to the declared minimum.
    assert parameters.halved_sizes(schema, {"n": 2, "w": 2.0, "rho": 0.5}, keep_two=False) == {"n": 1, "w": 2.0, "rho": 0.5}
    assert parameters.halved_sizes(schema, {"n": 1, "w": 2.0, "rho": 0.5}, keep_two=False) is None


def test_the_crosscheck_moves_to_smaller_data_until_the_candidate_optimum_is_proven(tmp_path, monkeypatch):
    schema = [{"name": "n", "type": "integer", "role": "size", "adjustable": True, "minimum": 1, "maximum": 99, "default": 32}]
    config = {"parameter_schema": schema, "profile": {"n": 32}, "validation_profiles": [{"name": "small", "profile": {"n": 16}}]}
    solved = []
    monkeypatch.setattr(generic_worker, "_generate", lambda generator, seed, profile: {"n": profile["n"]})
    monkeypatch.setattr(generic_worker, "_build", lambda generator, data, path: {"n": data["n"]})

    def audit(path, snapshot, time_limit, solver):
        solved.append(snapshot["n"])
        return {"solver_status": "optimal" if snapshot["n"] <= 4 else "timelimit", "objective": float(snapshot["n"])}

    monkeypatch.setattr(generic_worker, "audit_mps", audit)
    hard = {"data": {"n": 16}, "snapshot": {}, "audit": {"solver_status": "timelimit"}, "profile_name": "small"}
    case = generic_worker._crosscheck_case(None, config, 7, 60, tmp_path, hard)
    assert solved == [8, 4] and case["profile_name"] == "reduced_2" and case["profile"] == {"n": 4}
    assert case["data"] == {"n": 4} and case["audit"]["objective"] == 4.0
    solved.clear()
    config["validation_profiles"] = [{"name": "small", "profile": {"n": 64}}]
    assert generic_worker._crosscheck_case(None, config, 7, 60, tmp_path, {**hard, "data": {"n": 64}}) is not None
    assert solved == [32, 16, 8]  # three halvings at most; the original case stands when none is solved
    proven = {**hard, "audit": {"solver_status": "optimal", "objective": 1.0}}
    assert generic_worker._crosscheck_case(None, config, 7, 60, tmp_path, proven) is proven
    # A small profile already at two of a size still shrinks to the declared minimum of one.
    solved.clear()
    config["validation_profiles"] = [{"name": "small", "profile": {"n": 2}}]
    monkeypatch.setattr(generic_worker, "audit_mps", lambda path, snapshot, time_limit, solver: solved.append(snapshot["n"])
                        or {"solver_status": "optimal" if snapshot["n"] == 1 else "timelimit", "objective": 1.0})
    case = generic_worker._crosscheck_case(None, config, 7, 60, tmp_path, {**hard, "data": {"n": 2}})
    assert solved == [1] and case["profile"] == {"n": 1}


@pytest.mark.parametrize("objective, expected", [
    ("3 * x[0] + 3 * x[1] + 3 * x[2]", "constant"),    # x0 + x1 + x2 == 1 makes every solution cost 3
    ("10 - (w[0] * x[0] + w[1] * x[1])", "trivial_solution"),  # maximized: choosing nothing is optimal
    ("w[0] * x[0] + w[1] * x[1] + 5 * x[2]", "varies"),
    ("x[0] + x[1]", "coincident"),  # 2 x0 + 2 x1 >= 3 forces both to 1, but the LP relaxation ranges over [1.5, 2]
    ("3 * x[0] + 3 * x[1] + 3 * x[2]", "constant_unproven"),  # the relaxation decides without a proven optimum
])
def test_the_objective_check_finds_constant_objectives_and_optima_at_zero(tmp_path, objective, expected):
    import types
    import pyscipopt

    sense = "maximize" if expected == "trivial_solution" else "minimize"
    rows = {"trivial_solution": "", "coincident": "    model.addCons(2 * x[0] + 2 * x[1] >= 3)\n"}.get(
        expected, "    model.addCons(x[0] + x[1] + x[2] == 1)\n")
    module = types.ModuleType("candidate")
    exec("from pyscipopt import Model\n\ndef build_model(data):\n    w = data['w']\n    model = Model('m')\n"
         "    x = [model.addVar(f'x{i}', vtype='B') for i in range(3)]\n" + rows
         + f"    model.setObjective({objective}, '{sense}')\n    return model\n", module.__dict__)
    data = {"w": [4, 7]}
    model = module.build_model(data)
    model.hideOutput()
    model.optimize()
    audit = ({"solver_status": "timelimit", "objective": None} if expected == "constant_unproven"
             else {"solver_status": "optimal", "objective": model.getObjVal()})
    case = {"audit": audit, "data": data, "profile_name": "small"}
    result = generic_worker._objective_check(module, case, tmp_path, {"solve_time_limit": 10})
    assert result["status"] == {"coincident": "varies", "constant_unproven": "constant"}.get(expected, expected)
    assert ("message" in result) is (expected in ("constant", "trivial_solution", "constant_unproven"))


KNAPSACK = '''from pyscipopt import Model, quicksum

SOLUTION_FIELDS = {"chosen": "sorted list of the indices of the chosen items"}


def generate_data(seed, profile):
    return {"weights": [4, 3, 2, 5], "values": [7, 4, 3, 8], "capacity": 7}


def build_model(data):
    model = Model("knapsack")
    n = len(data["weights"])
    x = [model.addVar(name=f"x_{i}", vtype="B") for i in range(n)]
    CAPACITY
    EXTRA
    model.setObjective(quicksum(OBJECTIVE[i] * x[i] for i in range(n)), "maximize")
    return model


def solution_from_model(data, values):
    DECODE


def model_from_solution(data, solution):
    return {f"x_{i}": 1 if i in solution["chosen"] else 0 for i in range(len(data["weights"]))}
'''

CHECKER = '''import random

OBJECTIVE_SENSE = "maximize"


def check_solution(data, solution):
    BROKEN
    weight = sum(data["weights"][i] for i in solution["chosen"])
    return [f"weight {weight} exceeds the capacity {data['capacity']}"] if weight > data["capacity"] else []


def solution_objective(data, solution):
    return float(sum(data["values"][i] for i in solution["chosen"]))


def random_solutions(data, seed, count):
    return [{"chosen": [0, 1]}, {"chosen": [2]}, {"chosen": []}]
'''


@pytest.mark.parametrize("variant, expected, kind", [
    ("exact", "agree", None),
    ("relaxed", "disagree", "model_solution_violates_problem"),  # the capacity row is missing
    ("restricted", "disagree", "problem_solution_infeasible_in_model"),  # x_0 = 0 excludes the solution {0, 1}
    ("objective", "disagree", "objective_differs"),  # the model maximizes weight, not value
    ("checker_fails", "checker_failed", None),
    ("decode_fails", "candidate_error", None),
])
def test_the_problem_check_tests_the_model_against_an_independent_checker(tmp_path, variant, expected, kind):
    import types

    capacity = "" if variant == "relaxed" else (
        'model.addCons(quicksum(data["weights"][i] * x[i] for i in range(n)) <= data["capacity"], name="capacity")')
    extra = 'model.addCons(x[0] == 0, name="no_first")' if variant == "restricted" else ""
    objective = 'data["weights"]' if variant == "objective" else 'data["values"]'
    decode = ('raise KeyError("x")' if variant == "decode_fails"
              else 'return {"chosen": [i for i in range(len(data["weights"])) if values[f"x_{i}"] > 0.5]}')
    source = (KNAPSACK.replace("CAPACITY", capacity).replace("EXTRA", extra).replace("OBJECTIVE", objective)
              .replace("DECODE", decode))
    (tmp_path / "generator.py").write_text(source)
    (tmp_path / "checker.py").write_text(CHECKER.replace(
        "BROKEN", 'raise RuntimeError("bad")' if variant == "checker_fails" else "pass"))
    generator = generic_worker._load_generator(tmp_path / "generator.py")
    data = generator.generate_data(1, {})
    snapshot = generic_worker._build(generator, data, tmp_path / "model.mps")
    model = generator.build_model(data)
    model.hideOutput()
    model.optimize()
    values = {var.name: model.getVal(var) for var in model.getVars()}
    case = {"data": data, "snapshot": snapshot, "profile_name": "small",
            "audit": {"solver_status": "optimal", "objective": model.getObjVal(), "values": values}}
    config = {"seeds": [1], "problem_check": {"mode": "gate", "module": str(tmp_path / "checker.py")}}
    result = generic_worker._problem_check(generator, config, tmp_path, case, 10)
    assert result["status"] == expected, result
    if kind:
        assert result["finding"]["kind"] == kind and "solution" in result["finding"] and "data" in result["finding"]
    if variant == "exact":
        assert result["incumbent"]["violations"] == [] and len(result["solutions_tried"]) == 3
        assert result["distinct_solutions"] == 3
        assert result["objective_offset"] == 0.0
        assert "objects" not in result  # a checker without check_objects checks no objects


@pytest.mark.parametrize("objects, expected", [("[]", "agree"), ('["item 3 weighs more than the capacity"]', "disagree")])
def test_the_problem_check_checks_the_objects_of_the_data_first(tmp_path, objects, expected):
    capacity = 'model.addCons(quicksum(data["weights"][i] * x[i] for i in range(n)) <= data["capacity"], name="capacity")'
    source = (KNAPSACK.replace("CAPACITY", capacity).replace("EXTRA", "").replace("OBJECTIVE", 'data["values"]')
              .replace("DECODE", 'return {"chosen": [i for i in range(len(data["weights"])) if values[f"x_{i}"] > 0.5]}'))
    (tmp_path / "generator.py").write_text(source)
    (tmp_path / "checker.py").write_text(CHECKER.replace("BROKEN", "pass")
                                         + f"\n\ndef check_objects(data):\n    return {objects}\n")
    generator = generic_worker._load_generator(tmp_path / "generator.py")
    data = generator.generate_data(1, {})
    snapshot = generic_worker._build(generator, data, tmp_path / "model.mps")
    model = generator.build_model(data)
    model.hideOutput()
    model.optimize()
    case = {"data": data, "snapshot": snapshot, "profile_name": "small",
            "audit": {"solver_status": "optimal", "objective": model.getObjVal(),
                      "values": {var.name: model.getVal(var) for var in model.getVars()}}}
    config = {"seeds": [1], "problem_check": {"mode": "gate", "module": str(tmp_path / "checker.py")}}
    result = generic_worker._problem_check(generator, config, tmp_path, case, 10)
    assert result["status"] == expected, result
    assert result["objects"]["count"] == (0 if expected == "agree" else 1)
    if expected == "disagree":
        assert result["finding"]["kind"] == "objects_violate_definition"
        assert result["finding"]["violations"] == ["item 3 weighs more than the capacity"]


def test_probe_values_move_one_parameter_inside_its_range():
    probe = generic_worker._probe_values
    assert probe({"type": "integer", "minimum": 2, "maximum": 400, "role": "size"}, 40) == [2, 60]
    assert probe({"type": "number", "minimum": 0.0, "maximum": 1.0, "role": "difficulty"}, 0.15) == [0.0, 1.0]
    assert probe({"type": "integer", "minimum": 5, "maximum": 5, "role": "difficulty"}, 5) == []
    assert probe({"type": "boolean"}, True) == [False]
    assert probe({"type": "string"}, "hub") == []


def test_parameters_that_leave_the_data_unchanged_are_found():
    class Generator:
        @staticmethod
        def generate_data(seed, profile):
            # num_spokes is read but shapes nothing; a failing probe says nothing about its parameter.
            profile.get("num_spokes")
            if profile["noise"] > 0.9:
                raise ValueError("too noisy")
            return {"flights": list(range(profile["flights"])), "noise": profile["noise"],
                    "feasibility_witness": {"x": 1}}

    schema = [{"name": "flights", "type": "integer", "minimum": 2, "maximum": 100, "role": "size"},
              {"name": "num_spokes", "type": "integer", "minimum": 1, "maximum": 40, "role": "size"},
              {"name": "noise", "type": "number", "minimum": 0.95, "maximum": 0.99, "role": "data"},
              {"name": "fixed", "type": "integer", "minimum": 1, "maximum": 9, "role": "size"}]
    config = {"parameter_schema": schema, "problem": {"parameters": {"fixed": 3}}}
    found = generic_worker._parameter_effects(Generator, config, 1, {"flights": 10, "num_spokes": 8, "noise": 0.5,
                                                                     "fixed": 3})
    assert found["idle"] == [{"name": "num_spokes", "value": 8, "tried": [1, 12]}] and found["unprobed"] == []


@requires_slurm
def test_a_declared_parameter_without_effect_fails_the_batch(tmp_path):
    schema = [{"name": "demand", "type": "integer", "default": 2, "minimum": 1, "maximum": 3, "role": "size"},
              {"name": "spokes", "type": "integer", "default": 4, "minimum": 1, "maximum": 8, "role": "size"}]
    generator, config = prepare(tmp_path, seeds=[11], profile={"demand": 2, "spokes": 4}, parameter_schema=schema,
                                validation_profiles=[{"name": "small", "profile": {"demand": 1, "spokes": 2}}])
    result = run(tmp_path / "output", generator, config)
    assert not result["success"] and result["repairable"] is True
    assert result["error"]["type"] == "ParametersWithoutEffect" and "spokes (at 2;" in result["error"]["message"]
    assert [item["name"] for item in result["parameter_effects"]["idle"]] == ["spokes"]


@requires_slurm
def test_the_smallest_declared_sizes_must_reach_below_the_original():
    from pyscipopt import Model

    class Generator:
        @staticmethod
        def generate_data(seed, profile):
            return {"legs": 2000 * profile["cycles"] + 10 * profile["stations"]}

        @staticmethod
        def build_model(data):
            model = Model()
            x = [model.addVar(f"x_{i}", vtype="B") for i in range(data["legs"])]
            for i, var in enumerate(x):
                model.addCons(var <= 1, name=f"c_{i}")
            return model

    schema = [{"name": "cycles", "type": "integer", "default": 2, "minimum": 1, "maximum": 8, "role": "size",
               "adjustable": True},
              {"name": "stations", "type": "integer", "default": 20, "minimum": 4, "maximum": 160, "role": "size",
               "adjustable": True}]
    config = {"parameter_schema": schema, "reference": {"dimensions": {"variables": 7195, "constraints": 426}}}
    above = generic_worker.size_floor(Generator, config, {"cycles": 2, "stations": 20}, 1)
    assert above["status"] == "above" and above["profile"] == {"cycles": 1, "stations": 4}
    assert above["constraints"] == 2040 and above["reference_constraints"] == 426
    config["parameter_schema"][0].update(minimum=0)
    assert generic_worker.size_floor(Generator, config, {"cycles": 2, "stations": 20}, 1)["status"] == "below"
    assert generic_worker.size_floor(Generator, {"parameter_schema": schema}, {"cycles": 2}, 1) is None
