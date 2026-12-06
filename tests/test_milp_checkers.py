"""The problem checkers of nine MILP library entries: each follows the checker contract, accepts the solutions it
builds and rejects a solution that breaks one requirement; for the entries whose generators map solutions into their
models, those solutions are feasible in the model with the checker's objective."""
import copy
import importlib.util
import json
import math
from pathlib import Path

import pytest

from instance_factory import generic_worker
from instance_factory.llm import CHECKER_FUNCTIONS, audit_code

ROOT = Path(__file__).resolve().parents[1]
MILP = ROOT / "library" / "milp"


def _mutual_parents(data, solution):
    """Two vertices made each other's parent: neither reaches the root."""
    arcs = {tuple(arc) for arc in data["arcs"]}
    pair = next((u, v) for u, v in sorted(arcs) if u and (v, u) in arcs)
    parent = list(solution["parent"])
    parent[pair[1]], parent[pair[0]] = pair[0], pair[1]
    return {"parent": parent}


def _finished_item_skipped(data, solution):
    broken = copy.deepcopy(solution)
    item = next(i for i, record in enumerate(data["items"]) if record["parent"] is None
                and any(data["demand"][record["product"]]))
    broken["production"][item] = [0.0] * data["periods"]
    return broken


def _half_lot(data, solution):
    broken = copy.deepcopy(solution)
    index = next(k for k, (i, s, e, _) in enumerate(solution["lot_fractions"]) if any(data["d"][i - 1][s - 1:e]))
    broken["lot_fractions"][index][3] /= 2
    return broken


def _stacked_twice(data, solution):
    broken = copy.deepcopy(solution)
    broken["positions"][1] = list(broken["positions"][0])
    broken["rotated"][1] = broken["rotated"][0]
    return broken


def _same_corner(data, solution):
    broken = copy.deepcopy(solution)
    broken["positions"][1] = list(broken["positions"][0])
    return broken


def _every_account(data, solution):
    return {"selected_accounts": list(range(data["n_accounts"]))}


def _first_case_open(data, solution):
    case = data["cases"][0]
    patch = {data["atlas"][case["v"] + t * case["dv"]][case["u"] + t * case["du"]] for t in range(case["length"])}
    return {"selected_patterns": [j for j in solution["selected_patterns"] if j not in patch]}


def _piece_short(data, solution):
    rolls = copy.deepcopy(solution["rolls"])
    r = next(k for k, roll in enumerate(rolls) if roll)
    rolls[r] = rolls[r][1:]
    return {"rolls": rolls}


def _demand_missed(data, solution):
    broken = copy.deepcopy(solution)
    g = next(g for g in range(data["G"]) if broken["commitment"][g][0])
    broken["power"][g][0] += 1.0
    return broken


# Each entry at a small size, and a change that breaks one requirement of a feasible solution.
CASES = {
    "aflow40b": ({"nodes": 8}, _mutual_parents),
    "b1c1s1": ({"product_pairs": 1}, _finished_item_skipped),
    "cmflsp50-24-8-8": ({"items": 6}, _half_lot),
    "fhnw-binpack4-4": ({"boxes_count": 5}, _stacked_twice),
    "graphdraw-domain": ({"symbols": 4}, _same_corner),
    "markshare-4-0": ({"n_accounts": 8, "n_products": 2}, _every_account),
    "seymour": ({"patterns": 76}, _first_case_open),
    "cutting-stock-description": ({"num_items": 4, "demand_low": 2, "demand_high": 3}, _piece_short),
    "irish-electricity": ({"num_units": 8, "num_periods": 24, "num_segments": 2}, _demand_missed),
}
MAPPED = [family for family in CASES if family not in ("cutting-stock-description", "irish-electricity")]


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _entry(family: str):
    """The entry's generator and checker, and a small instance's data without its planted solution."""
    entry = next((MILP / family).glob("*/problem_checker.py")).parent
    generator = _load(entry / "generator.py", f"generator_{family.replace('-', '_')}")
    checker = _load(entry / "problem_checker.py", f"checker_{family.replace('-', '_')}")
    profile = {item["name"]: item["default"] for item in json.loads((entry / "parameter_schema.json").read_text())}
    profile.update(CASES[family][0])
    data = generator.generate_data(7, profile)
    public = {key: value for key, value in data.items() if key != "feasibility_witness"}
    return entry, generator, checker, data, public


@pytest.mark.parametrize("family", sorted(CASES))
def test_a_checker_follows_the_contract(family):
    entry = next((MILP / family).glob("*/problem_checker.py")).parent
    audit_code((entry / "problem_checker.py").read_text(), required=CHECKER_FUNCTIONS)
    checker = _load(entry / "problem_checker.py", f"contract_{family.replace('-', '_')}")
    assert checker.OBJECTIVE_SENSE in ("minimize", "maximize", None)
    generator = _load(entry / "generator.py", f"contract_generator_{family.replace('-', '_')}")
    fields = getattr(generator, "SOLUTION_FIELDS", None) or getattr(checker, "SOLUTION_FIELDS", None)
    assert isinstance(fields, dict) and fields and all(isinstance(text, str) for text in fields.values())


@pytest.mark.parametrize("family", sorted(CASES))
def test_a_checker_accepts_the_solutions_it_builds_and_rejects_a_broken_one(family):
    _, _, checker, _, public = _entry(family)
    before = json.dumps(public, sort_keys=True)
    solutions = checker.random_solutions(public, 3, 3)
    assert solutions, f"{family}: random_solutions built no solution"
    assert len({json.dumps(solution, sort_keys=True) for solution in solutions}) == len(solutions)
    for solution in solutions:
        frozen = json.dumps(solution, sort_keys=True)
        assert checker.check_solution(public, solution) == []
        assert math.isfinite(checker.solution_objective(public, solution))
        assert json.dumps(solution, sort_keys=True) == frozen
    broken = CASES[family][1](public, solutions[0])
    assert checker.check_solution(public, broken), f"{family}: the broken solution passed"
    assert json.dumps(public, sort_keys=True) == before


@pytest.mark.parametrize("family", MAPPED)
def test_solutions_a_checker_builds_are_feasible_in_the_model_with_its_objective(family, tmp_path):
    _, generator, checker, data, public = _entry(family)
    try:
        planted = generator.solution_from_model(copy.deepcopy(data), dict(data["feasibility_witness"]))
    except KeyError:  # the generator plants only some of the variables
        planted = None
    if planted is not None:
        assert checker.check_solution(public, planted) == []
    model = generator.build_model(copy.deepcopy(data))
    model.hideOutput()
    model.writeProblem(str(tmp_path / "model.mps"))
    solutions = checker.random_solutions(public, 5, 2)
    assert solutions
    for solution in solutions:
        assignment = generator.model_from_solution(copy.deepcopy(data), copy.deepcopy(solution))
        fixed = generic_worker._fixed_solve(tmp_path / "model.mps", assignment, 30)
        assert fixed["status"] == "optimal", fixed
        if checker.OBJECTIVE_SENSE is not None:
            value = checker.solution_objective(public, solution)
            assert abs(fixed["objective"] - value) <= 1e-6 * (1 + abs(value)), (fixed, value)
