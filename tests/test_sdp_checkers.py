"""The independent solution checkers of the library (problem_checker.py): the contract every one follows, checked
statically, and some of the SDP collection's checkers run on small generated instances with the solutions their own
random_solutions build."""
import ast
import copy
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pytest

from instance_factory.llm import CHECKER_FUNCTIONS, audit_code

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "library"
CHECKERS = sorted(LIBRARY.glob("*/*/*/problem_checker.py"))
SDP_ENTRIES = sorted(path.parent for path in LIBRARY.glob("sdp/*/*/metadata.json"))
ALLOWED_IMPORTS = {"math", "random", "numpy", "typing", "collections", "itertools", "heapq", "bisect"}
ARGUMENTS = {"check_solution": 2, "solution_objective": 2, "random_solutions": 3}
# Small instances of a few SDP entries: parameter values inside each entry's declared range.
SMALL = {
    "max-cut": {"num_vertices": 100},
    "lovasz-theta": {"num_vertices": 32},
    "min-bisection": {"vertices_per_side": 8},
    "stable-set-moment-relaxation": {"edge_count": 6},
    "sparse-pca-relaxation": {"n": 10},
    "nearest-correlation-matrix": {"num_stocks": 10},
    "boxqp-shor-rlt": {"n": 6},
}


def entry_id(path: Path) -> str:
    return "/".join(path.parts[-4:-1])


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_sdp_entry_has_a_checker():
    assert SDP_ENTRIES
    assert [entry_id(path / "x") for path in SDP_ENTRIES if not (path / "problem_checker.py").is_file()] == []


@pytest.mark.parametrize("path", CHECKERS, ids=entry_id)
def test_checker_follows_the_contract(path):
    code = path.read_text()
    tree = ast.parse(code)
    audit_code(code, required=CHECKER_FUNCTIONS)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert {alias.name.split(".")[0] for alias in node.names} <= ALLOWED_IMPORTS, ast.unparse(node)
        if isinstance(node, ast.ImportFrom):
            assert not node.level and node.module.split(".")[0] in ALLOWED_IMPORTS, ast.unparse(node)
    for index, node in enumerate(tree.body):
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef)):
            continue
        if isinstance(node, ast.Expr):  # the module's docstring
            assert index == 0 and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
            continue
        assert isinstance(node, (ast.Assign, ast.AnnAssign)), f"line {node.lineno}: only imports, constants, functions"
        ast.literal_eval(node.value)  # a literal constant
    senses = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and any(isinstance(target, ast.Name) and target.id == "OBJECTIVE_SENSE" for target in node.targets)]
    assert len(senses) == 1 and ast.literal_eval(senses[0]) in ("minimize", "maximize", None)
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    for name, count in ARGUMENTS.items():
        assert name in functions and len(functions[name].args.args) == count, name


def small_instance(family: str, seed: int = 1):
    """An SDP entry's generated data at the SMALL settings, as data.json holds it, and its checker."""
    (path,) = [entry for entry in SDP_ENTRIES if entry.parent.name == family]
    profile = {item["name"]: item["default"] for item in json.loads((path / "parameter_schema.json").read_text())
               if "default" in item}
    profile.update(SMALL[family])
    generator = load(path / "generator.py", f"generator_{family.replace('-', '_')}")
    data = json.loads(json.dumps(generator.generate_data(seed, copy.deepcopy(profile))))
    return data, load(path / "problem_checker.py", f"checker_{family.replace('-', '_')}")


@pytest.mark.parametrize("family", sorted(SMALL))
def test_sdp_checker_accepts_the_solutions_random_solutions_builds(family):
    data, checker = small_instance(family)
    solutions = checker.random_solutions(data, 7, 3)
    assert solutions and solutions == checker.random_solutions(data, 7, 3)  # varied by the seed alone
    original = copy.deepcopy(data)
    for solution in solutions:
        kept = copy.deepcopy(solution)
        assert checker.check_solution(data, solution) == []
        assert math.isfinite(checker.solution_objective(data, solution))
        assert data == original and solution == kept
    issues = checker.check_solution(data, {})
    assert issues and all(isinstance(item, str) for item in issues)


def test_max_cut_checker_rejects_a_broken_diagonal_and_an_indefinite_matrix():
    data, checker = small_instance("max-cut")
    (solution,) = checker.random_solutions(data, 3, 1)
    matrix = np.array(solution["gram_matrix"])
    matrix[0, 0] = 2.0  # still positive semidefinite
    assert any("diagonal" in item for item in checker.check_solution(data, {"gram_matrix": matrix.tolist()}))
    indefinite = np.eye(data["num_vertices"])
    indefinite[0, 1] = indefinite[1, 0] = indefinite[1, 2] = indefinite[2, 1] = 1.0
    indefinite[0, 2] = indefinite[2, 0] = -1.0  # unit diagonal, eigenvalue -1
    assert any("semidefinite" in item for item in checker.check_solution(data, {"gram_matrix": indefinite.tolist()}))
