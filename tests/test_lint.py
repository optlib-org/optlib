"""Static checks for common run-time errors in generated generators (precise rules only)."""
import ast

import pytest

from instance_factory import lint
from instance_factory.llm import audit_code

BASE = """import random
from pyscipopt import Model, quicksum


def generate_data(seed, profile):
    rng = random.Random(seed)
    n = int(profile.get("n", 4))
    BODY
    return RETURN


def build_model(data):
    model = Model()
    x = [model.addVar(name=f"x_{i}", vtype="B") for i in range(data["n"])]
    BUILD
    model.setObjective(quicksum(x), "maximize")
    return model
"""


def module(body="pass", returned='{"n": n}', build="pass"):
    return BASE.replace("BODY", body).replace("RETURN", returned).replace("BUILD", build)


@pytest.mark.parametrize("body, returned, build, message", [
    ("value = math.sqrt(n)", '{"n": n}', "pass", "never imported or defined.*math"),
    ("lam = rng.poisson(3)", '{"n": n}', "pass", r"random.Random has no such method: rng.poisson"),
    ("pass", '{"n": n}', "terms = quicksum(x)\n    if terms.size() > 0:\n        pass", r"call \.size\(\)"),
    ("edges = []\n    for i in range(n):\n        edges.append((i, i + 1))", '{"n": n, "edges": edges}', "pass",
     r"returns tuples in data entries 'edges'"),
    ("cost = {}\n    for i in range(n):\n        cost[i, i] = 1", '{"n": n, "cost": cost}', "pass", r"tuples in data entries 'cost'"),
    ("pairs = list(zip(range(n), range(n)))", '{"n": n, "pairs": pairs}', "pass", r"tuples in data entries 'pairs'"),
    ("pairs = []\n    for i in range(n):\n        pairs.append((i, i))\n    pairs = list(dict.fromkeys(pairs))[:n]",
     '{"n": n, "pairs": pairs}', "pass", r"tuples in data entries 'pairs'"),
    ("cap = {i: 1 for i in range(n)}", '{"n": n, "cap": cap}', "pass", r"integer keys in data entries 'cap'"),
    ("pass", '{"n": n, "w": [[1] * n for _ in range(n)]}', "w = data['w']\n    total = w[0, 1]",
     r"index the stored JSON data with a tuple"),
    ("pass", '{"n": n}', "x[0].setLb(-1)\n    x[0].setUb(2)", r"no setter methods: setLb \(line \d+\), setUb"),
])
def test_likely_runtime_errors_are_found_before_any_compute_job(body, returned, build, message):
    with pytest.raises(ValueError, match="Static checks found likely run-time errors: .*" + message):
        audit_code(module(body, returned, build))


@pytest.mark.parametrize("body, returned, build", [
    # Tuples used only for bookkeeping, or converted before they are stored, are fine.
    ("seen = {(0, 1): True}\n    edges = [list(pair) for pair in [(0, 1), (1, 2)]]", '{"n": n, "edges": edges}', "pass"),
    ("coords = [(rng.random(), rng.random()) for _ in range(n)]\n    dist = [[abs(a[0] - b[0]) for b in coords] for a in coords]",
     '{"n": n, "dist": dist}', "pass"),
    ("pair = (1, 2)\n    edge = list(pair)", '{"n": n, "edge": edge}', "pass"),
    # A comprehension's tuple variable is not the loop index of the same name elsewhere.
    ("arcs = [(i, i + 1) for i in range(n)]\n    tails = [a[0] for a in arcs]\n    low = [0] * n\n"
     "    for a in range(n):\n        low[a] = 1", '{"n": n, "tails": tails, "low": low}', "pass"),
    # Rebinding a list of tuples to a list of lists.
    ("pairs = sorted({(i, i) for i in range(n)})\n    pairs = [list(p) for p in pairs]", '{"n": n, "pairs": pairs}', "pass"),
    ("cap = {str(i): 1 for i in range(n)}\n    lam = rng.gauss(0, 1) + rng.choice([1, 2])", '{"n": n, "cap": cap}', "pass"),
    ("pass", '{"n": n, "w": [[1] * n for _ in range(n)]}', "import_free = 0\n    w = data['w']\n    total = w[0][1]"),
])
def test_correct_patterns_pass(body, returned, build):
    audit_code(module(body, returned, build))


def test_numpy_arrays_built_from_data_may_use_tuple_indices():
    code = module("pass", '{"n": n, "w": [[1] * n for _ in range(n)]}',
                  "w = data['w']\n    w = numpy.array(w)\n    total = w[0, 1]").replace("import random", "import random\nimport numpy")
    audit_code(code)


DECLARED = {"sense": "minimize", "variables": [{"name": "x", "type": "binary"}, {"name": "s", "type": "continuous"}],
            "constraints": [{"name": "flow_balance", "optional": False}, {"name": "initial_conditions", "optional": False},
                            {"name": "prec", "optional": True}]}


def test_declared_families_without_a_matching_name_start_are_found_before_any_job():
    code = ("def build_model(data):\n    m = Model()\n"
            "    x = {i: m.addVar(f'x_{i}', vtype='B') for i in range(3)}\n"
            "    s = m.addVar(name='s_' + str(0))\n"
            "    m.addCons(x[0] <= 1, name='flow_balance_{}'.format(0))\n"
            "    m.addCons(s >= 0, 'initial_s_%d' % 0)\n    return m\n")
    found = lint.family_findings(ast.parse(code), DECLARED)
    assert found and found[0].startswith("build_model creates no name of the declared constraint families "
                                         "initial_conditions. Its variable names start with: s_, x_; its row names start "
                                         "with: flow_balance_, initial_s_.")
    split = code.replace("'initial_s_%d'", "'initial_conditions_s_%d'")
    assert lint.family_findings(ast.parse(split), DECLARED) == []


def test_family_names_are_not_judged_when_a_name_cannot_be_read():
    code = ("def build_model(data):\n    m = Model()\n    x = m.addVar(f'x_{0}')\n"
            "    m.addCons(x <= 1, name=data['row_name'])\n    return m\n")
    assert lint.created_names(ast.parse(code)) == {"variables": ["x_"], "rows": None}
    # The row names cannot be read, so only the variable families are judged.
    found = lint.family_findings(ast.parse(code), DECLARED)
    assert "declared variable families s." in found[0] and "constraint families" not in found[0]
    missing_variable = code.replace("f'x_{0}'", "f'y_{0}'")
    assert "declared variable families x, s" in lint.family_findings(ast.parse(missing_variable), DECLARED)[0]


def test_the_audit_reports_unmatched_families_only_when_given_them():
    module = ("from pyscipopt import Model\n\n\ndef generate_data(seed, profile):\n    return {}\n\n\n"
              "def build_model(data):\n    m = Model()\n    x = m.addVar('x_0', vtype='B')\n    s = m.addVar('s_0')\n"
              "    m.addCons(x + s <= 1, name='flow_balance_0')\n    return m\n")
    audit_code(module)
    with pytest.raises(ValueError, match="declared families with no matching names: build_model creates no name of the "
                                         "declared constraint families initial_conditions"):
        audit_code(module, families=DECLARED)
