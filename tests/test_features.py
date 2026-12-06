"""Solver-free features, MPS reading, parameters and code splitting."""
import json
import os
import stat

import pytest

from instance_factory import codeparts, features, parameters, seeds
from instance_factory.mps import read_mps

TYPES = {"x1": "BINARY", "x2": "BINARY", "x3": "BINARY", "y": "INTEGER", "z": "CONTINUOUS", "w": "CONTINUOUS"}


def row(coefficients, lower=None, upper=None):
    return {"name": "r", "lower": lower, "upper": upper, "coefficients": coefficients}


@pytest.mark.parametrize("candidate, expected", [
    (row({"x1": 1, "x2": 1, "x3": 1}, 1, 1), "set_partitioning"),
    (row({"x1": 1, "x2": 1, "x3": 1}, None, 1), "set_packing"),
    (row({"x1": 1, "x2": 1, "x3": 1}, 1, None), "set_covering"),
    (row({"x1": -1, "x2": -1, "x3": -1}, None, -1), "set_covering"),
    (row({"x1": 1, "x2": 1, "x3": 1}, 2, 2), "cardinality"),
    (row({"x1": 1, "x2": 1, "x3": 1}, None, 2), "invariant_knapsack"),
    (row({"x1": 3, "x2": 5, "x3": 4}, None, 9), "knapsack"),
    (row({"x1": 3, "x2": 9, "x3": 4}, None, 9), "binpacking"),
    (row({"x1": 3, "x2": 5, "x3": 4}, 7, 7), "equation_knapsack"),
    (row({"x1": 1, "x2": -1}, None, 0), "precedence"),
    (row({"z": 1, "x1": -5}, None, 0), "variable_bound"),
    (row({"z": 1, "w": 2}, 3, 3), "aggregations"),
    (row({"y": 2, "x1": 3, "x2": 1}, None, 7), "integer_knapsack"),
    (row({"z": 1, "w": 1, "x1": -4}, None, 2), "mixed_binary"),
    (row({"z": 1, "w": 1, "y": 2}, None, 2), "general_linear"),
    (row({"z": 1}, None, 2), "singleton"),
    (row({}, None, 0), "empty"),
    (row({"z": 1, "w": 1}, None, None), "free"),
])
def test_rows_follow_miplib_classification_names(candidate, expected):
    assert features.classify_row(candidate, TYPES) == expected


def snapshot(scale=1.0, extra_row=False):
    variables = [{"name": name, "type": kind, "lower": 0.0, "upper": 1.0 if kind == "BINARY" else 10.0, "objective": scale * index}
                 for index, (name, kind) in enumerate(sorted(TYPES.items()), 1)]
    rows = [{"name": "c1", "lower": 1.0, "upper": 1.0, "coefficients": {"x1": 1.0, "x2": 1.0, "x3": 1.0}},
            {"name": "c2", "lower": None, "upper": 5.0 * scale, "coefficients": {"z": 1.0, "w": 2.0 * scale, "x1": -3.0}}]
    if extra_row:
        rows.append({"name": "c3", "lower": None, "upper": 0.0, "coefficients": {"x1": 1.0, "x2": -1.0}})
    return {"sense": "minimize", "objective_offset": 0.0, "variables": variables, "rows": rows,
            "dimensions": {"variables": len(variables), "constraints": len(rows), "nonzeros": 0, "integer_variables": 4}}


def test_structural_features_and_identical_fidelity():
    first = features.structural_features(snapshot())
    assert first["constraint_classes"]["set_partitioning"] == 1 and first["constraint_classes"]["mixed_binary"] == 1
    assert first["variable_types"] == {"binary": 3, "integer": 1, "continuous": 2, "free": 0, "unbounded_above": 0}
    report = features.fidelity(first, [first, first])
    assert report["structure_score"] == 1.0 and report["label"] == "close"
    different = features.fidelity(first, [features.structural_features(snapshot(extra_row=True))])
    assert different["structure_score"] < 1.0 and "precedence" in different["additional_classes"]


def test_diversity_flags_near_duplicates_but_not_scaled_data():
    audits = [{"objective": 1.0, "solve_seconds": 1.0, "nodes": 1}] * 2
    same = features.diversity([snapshot(), snapshot()], audits)
    assert same["status"] == "near_duplicates" and same["near_duplicate_pairs"] == [[0, 1]]
    varied = features.diversity([snapshot(), snapshot(scale=1.5)], audits)
    assert varied["status"] == "ok" and varied["min_value_change"] > 0.01
    structural = features.diversity([snapshot(), snapshot(extra_row=True)], audits)
    assert structural["distinct_structures"] == 2


@pytest.mark.parametrize("audit, tier", [
    ({"solver_status": "optimal", "has_incumbent": True, "optimality_proven": True, "solve_seconds": 0.1, "nodes": 1}, "trivial"),
    ({"solver_status": "optimal", "has_incumbent": True, "optimality_proven": True, "solve_seconds": 5, "nodes": 1}, "trivial"),
    ({"solver_status": "optimal", "has_incumbent": True, "optimality_proven": True, "solve_seconds": 5, "nodes": 300}, "easy"),
    ({"solver_status": "optimal", "has_incumbent": True, "optimality_proven": True, "solve_seconds": 30, "nodes": 3}, "medium"),
    ({"solver_status": "timelimit", "has_incumbent": True, "solve_seconds": 60, "nodes": 9}, "hard"),
    ({"solver_status": "timelimit", "has_incumbent": False}, "unsolved"),
    ({"solver_status": "not_run"}, "not_solved"),
])
def test_difficulty_tiers(audit, tier):
    assert features.difficulty(audit, 60)["tier"] == tier


def test_usefulness_reports_or_rejects_trivial_batches():
    assert features.usefulness(["trivial", "trivial", "easy"])["status"] == "flagged"
    assert features.usefulness(["trivial", "easy", "hard"])["status"] == "passed"
    assert features.usefulness(["trivial"], {"policy": "require_nontrivial"})["status"] == "failed"
    assert features.usefulness(["not_solved", "medium"])["trivial_fraction"] == 0.0


def test_trivial_feedback_gives_the_repair_what_the_solver_measured():
    instances = [{"seed": 7, "manifest": {"seed": 7, "difficulty": {
        "tier": "trivial", "solve_seconds": 0.002, "nodes": 0, "integrality_gap": 0.0,
        "presolve": {"variables_removed_fraction": 1.0, "constraints_removed_fraction": 0.98}}}},
                 {"seed": 8, "manifest": {"difficulty": {"tier": "easy", "solve_seconds": 3.1, "nodes": 40}}}]
    text = features.trivial_feedback(instances, features.usefulness(["trivial", "easy"], {"policy": "require_nontrivial"}))
    assert text.startswith("50% of the solved instances are trivial")
    assert "seed 7: trivial, 0.002 s, 0 nodes, presolve removed 100% of the variables and 98% of the constraints" in text
    assert "LP relaxation gap 0.00%" in text and "seed 8: easy, 3.1 s, 40 nodes" in text and "unknown" in text


MPS_TEXT = """NAME demo
OBJSENSE
    MAX
ROWS
 N  obj
 L  cap
 G  cover
 E  link
COLUMNS
    MARKER                 'MARKER'                 'INTORG'
    x  obj  3  cap  2
    x  cover  1
    y  obj  1  cover  1
    y  link  1
    MARKER                 'MARKER'                 'INTEND'
    z  obj  -1  link  -1
    z  cap  1
RHS
    RHS  cap  10  cover  1
    RHS  obj  -4
RANGES
    RNG  link  2
BOUNDS
 UP BND x 7
 BV BND y
 MI BND z
ENDATA
"""


def test_reference_dimensions_and_size_guidance(tmp_path):
    import gzip
    from instance_factory import generic_prompts
    from instance_factory.mps import dimensions
    path = tmp_path / "demo.mps.gz"
    with gzip.open(path, "wt") as handle:
        handle.write(MPS_TEXT)
    model = read_mps(path)
    counts = dimensions(path)
    assert counts == {"variables": len(model["variables"]), "constraints": len(model["rows"]),
                      "nonzeros": model["dimensions"]["nonzeros"],
                      "integer_variables": sum(v["type"] != "CONTINUOUS" for v in model["variables"])}
    text = generic_prompts.analysis_prompt({"title": "t"}, "evidence", {**counts, "variables": 7195})
    assert "REFERENCE INSTANCE SIZE (downloaded MPS file): 7,195 variables" in text
    assert "Declare size maxima that reach at least the reference size" in text and "20,000" not in text
    assert "REFERENCE INSTANCE SIZE" not in generic_prompts.analysis_prompt({"title": "t"}, "evidence")


def test_mps_reader_handles_markers_bounds_ranges_and_offset(tmp_path):
    path = tmp_path / "demo.mps"
    path.write_text(MPS_TEXT)
    model = read_mps(path)
    assert model["sense"] == "maximize" and model["objective_offset"] == 4.0
    kinds = {v["name"]: (v["type"], v["lower"], v["upper"], v["objective"]) for v in model["variables"]}
    assert kinds == {"x": ("INTEGER", 0.0, 7.0, 3.0), "y": ("BINARY", 0.0, 1.0, 1.0), "z": ("CONTINUOUS", None, None, -1.0)}
    rows = {r["name"]: (r["lower"], r["upper"], r["coefficients"]) for r in model["rows"]}
    assert rows["cap"] == (None, 10.0, {"x": 2.0, "z": 1.0})
    assert rows["cover"] == (1.0, None, {"x": 1.0, "y": 1.0})
    assert rows["link"] == (0.0, 2.0, {"y": 1.0, "z": -1.0})
    assert model["dimensions"]["nonzeros"] == 6


def test_mps_reader_matches_scip_extraction(tmp_path):
    pyscipopt = pytest.importorskip("pyscipopt")
    from instance_factory.generic_validation import compare_models, extract_model
    model = pyscipopt.Model()
    model.hideOutput()
    x = model.addVar("x", vtype="I", lb=0, ub=9)
    b = model.addVar("b", vtype="B")
    c = model.addVar("c", vtype="C", lb=-2, ub=None)
    model.addCons(2 * x + 3 * b - c <= 11, name="r1")
    model.addCons(x + b >= 1, name="r2")
    model.addCons(x - 4 * b == 0, name="r3")
    model.setObjective(x + 2 * b + c + 5, "maximize")
    expected = extract_model(model)
    model.writeProblem(str(tmp_path / "m.mps"), trans=False)
    model.freeProb()
    assert compare_models(expected, read_mps(tmp_path / "m.mps"))["valid"]


def test_parameter_schema_keeps_user_values_and_rejects_out_of_range():
    schema = parameters.normalize([
        {"name": "items", "type": "integer", "default": 4, "minimum": 2, "maximum": 50, "role": "size"},
        {"name": "periods", "type": "integer", "default": 12, "minimum": 6, "maximum": 10, "role": "size"},
        {"name": "tightness", "type": "number", "default": 0.7, "minimum": 0.3, "maximum": 0.95, "role": "difficulty"},
        {"name": "broken", "type": "integer", "default": "x", "minimum": 1, "maximum": 3},
        "not a dict"], {"items": 4, "periods": 12, "label": "east"})
    entries = {entry["name"]: entry for entry in schema}
    assert entries["periods"]["maximum"] == 12  # widened to include the user's value
    assert entries["label"]["adjustable"] is False and "broken" not in entries
    assert parameters.validate_profile(schema, {"items": 40, "tightness": 0.9}) == {"items": 40, "tightness": 0.9}
    for bad, message in (({"items": 51}, "outside"), ({"items": 4.5}, "integer"), ({"unknown": 1}, "not declared"),
                         ({"label": "west"}, "fixed")):
        with pytest.raises(ValueError, match=message):
            parameters.validate_profile(schema, bad)
    assert parameters.validation_profiles(schema, {"items": 4, "periods": 12}) == [
        {"name": "small", "profile": {"items": 2, "periods": 6, "label": "east", "tightness": 0.7}}]
    assert [e["name"] for e in parameters.size_parameters(schema)] == ["items", "periods", "tightness"]


def test_seed_and_solver_settings_are_not_generator_parameters():
    from instance_factory.llm import audit_code
    schema = parameters.normalize([
        {"name": "items", "type": "integer", "default": 4, "minimum": 2, "maximum": 50, "role": "size"},
        {"name": "seed", "type": "integer", "default": 0, "minimum": 0, "maximum": 2147483647, "role": "other"},
        {"name": "time_limit", "type": "number", "default": 60, "minimum": 1, "maximum": 600, "role": "other"},
        {"name": "seed_fraction", "type": "number", "default": 0.3, "minimum": 0.1, "maximum": 0.9, "role": "data"}], {})
    assert [entry["name"] for entry in schema] == ["items", "seed_fraction"]
    code = GENERATOR.replace("rng = random.Random(seed)", "rng = random.Random(profile.get('seed', 0))")
    assert code != GENERATOR
    with pytest.raises(ValueError, match="reads a random seed from profile"):
        audit_code(code)
    with pytest.raises(ValueError, match="reads a random seed from profile"):
        audit_code(GENERATOR.replace("rng = random.Random(seed)", "rng = random.Random(profile['random_seed'])"))
    audit_code(GENERATOR.replace("rng = random.Random(seed)", "rng = random.Random(seed + profile.get('seed_fraction', 0))"))


def test_expression_ranges_keep_the_parameter_fixed_at_its_default():
    # From a real specification: dependent ranges written as expressions.
    schema = parameters.normalize([
        {"name": "num_events", "type": "integer", "default": 30, "minimum": 5, "maximum": 200, "role": "size"},
        {"name": "num_activities", "type": "integer", "default": 60, "minimum": "num_events-1",
         "maximum": "min(5000, num_events*(num_events-1))", "role": "size"},
        {"name": "max_weight", "type": "number", "default": 10, "minimum": "min_weight", "maximum": 100, "role": "difficulty"},
        {"name": "bad", "type": "integer", "default": 2.5, "minimum": "x", "maximum": 3}], {})
    entries = {entry["name"]: entry for entry in schema}
    assert "bad" not in entries
    assert entries["num_activities"]["default"] == 60 and entries["num_activities"]["adjustable"] is False
    assert entries["max_weight"]["default"] == 10 and entries["max_weight"]["role"] == "difficulty"
    assert parameters.base_profile(schema, {}) == {"num_events": 30, "num_activities": 60, "max_weight": 10}
    with pytest.raises(ValueError, match="outside"):
        parameters.validate_profile(schema, {"num_activities": 80})
    assert [entry["name"] for entry in parameters.size_parameters(schema)] == ["num_events"]


def test_compile_time_errors_are_caught_statically():
    from instance_factory.llm import audit_code
    with pytest.raises(SyntaxError, match="'break' outside loop"):
        audit_code(GENERATOR.replace("    rng = random.Random(seed)", "    rng = random.Random(seed)\n    break"))


PARAMETER_SCHEMA = [{"name": "n", "type": "integer", "role": "size", "description": "number of items"},
                    {"name": "density", "type": "number", "role": "difficulty", "description": "fraction of pairs linked"},
                    {"name": "seed_shift", "type": "integer", "role": "other"},
                    {"name": "variant", "type": "string", "role": "other"},
                    {"name": "time_limit", "type": "number", "role": "other"}]
KEYED_HELPERS = '''
def _param(profile, name, default):
    return profile.get(name, default) if name in profile else default

def _number(profile, name, default):
    return float(_param(profile, name, default))

def generate_data(seed, profile):
    density = _number(profile, "density", 0.1)
    n = int(profile["n"])
    return {"n": n}
'''


@pytest.mark.parametrize("code, expected", [
    # Read through a chain of keyed helpers into a name that is never used; exempt kinds are not reported.
    (KEYED_HELPERS, ["reads density but never uses the value", "density: fraction of pairs linked"]),
    (KEYED_HELPERS.replace('return {"n": n}', 'return {"n": n, "d": density}'), []),
    # A nested profile: the declared names are never read from the profile itself.
    ("def generate_data(seed, profile):\n    p = profile.get('parameters', {})\n    return {'n': p.get('n', 5), "
     "'d': p.get('density', 0.1)}\n", ["never reads n, density from its profile", "instead ('parameters')"]),
    # An undeclared key read without a default fails; a copied profile hides which keys are read.
    ("def generate_data(seed, profile):\n    q = dict(profile)\n    return {'t': profile['T'], 'n': q['n']}\n",
     ["with no default: 'T' (line 3)"]),
    ("def build(params):\n    return {'n': params['n'], 'd': params['density']}\n\n"
     "def generate_data(seed, profile):\n    settings = profile\n    return build(params=settings)\n", []),
])
def test_declared_parameters_without_effect_are_found_statically(code, expected):
    import ast
    from instance_factory.lint import parameter_findings
    found = " ".join(parameter_findings(ast.parse(code), PARAMETER_SCHEMA))
    assert all(text in found for text in expected) and bool(found) == bool(expected), found
    reported = found.split("The profile is a flat object holding exactly")[0]  # that sentence lists every declared name
    assert not any(name in reported for name in ("seed_shift", "variant", "time_limit"))


def test_a_size_parameter_that_cannot_grow_is_reported_as_the_shape_of_an_entity():
    import ast
    from instance_factory.lint import parameter_findings
    code = ("def generate_data(seed, profile):\n    return {'n': profile['num_jobs'], 'p': profile['paths_per_job']}\n")
    schema = [{"name": "num_jobs", "type": "integer", "role": "size", "default": 4, "minimum": 2, "maximum": 40},
              {"name": "paths_per_job", "type": "integer", "role": "size", "default": 3, "minimum": 1, "maximum": 3}]
    found = " ".join(parameter_findings(ast.parse(code), schema))
    assert "marks paths_per_job (default 3, maximum 3) as role size" in found and "num_jobs (" not in found
    assert "takes role difficulty or other" in found
    schema[1]["role"] = "difficulty"  # the shape of each job keeps its range
    assert parameter_findings(ast.parse(code), schema) == []


def test_audit_reports_parameter_findings_only_with_a_schema():
    from instance_factory.llm import audit_code
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    audit_code(code)
    with pytest.raises(ValueError, match="declared parameters that change nothing: generate_data never reads n, density"):
        audit_code(code, schema=PARAMETER_SCHEMA)
    audit_code(code, required=("build_model",), schema=PARAMETER_SCHEMA)


def test_objective_variables_in_no_constraint_are_reported_by_family():
    from instance_factory.generic_validation import describe_unlinked, unlinked_variables
    variable = lambda name, objective, lower=0.0, upper=1.0: {"name": name, "type": "BINARY", "lower": lower,
                                                              "upper": upper, "objective": objective}
    model = {"variables": [variable("x_0", 1.0), variable("x_1", 1.0), variable("pen_0", 5.0, upper=None),
                           variable("pen_1", 5.0, upper=None), variable("fixed_0", 2.0, 1.0, 1.0), variable("idle_0", 0.0)],
             "rows": [{"name": "cover", "lower": 1.0, "upper": None, "coefficients": {"x_0": 1.0, "x_1": 1.0}}]}
    found = unlinked_variables(model)
    assert found["count"] == 2 and found["of"] == 6 and found["families"] == {"pen_#": 2}
    assert "pen_0 (objective 5, bounds [0, inf])" in describe_unlinked({**found, "seed": 7})
    # A row holding only the variable (pen_0 >= 0) restates a bound and links nothing.
    model["rows"] += [{"name": "lb_0", "lower": 0.0, "upper": None, "coefficients": {"pen_0": 1.0}},
                      {"name": "lb_1", "lower": 0.0, "upper": None, "coefficients": {"pen_1": 1.0, "x_0": 0.0}}]
    assert unlinked_variables(model)["count"] == 2
    model["rows"].append({"name": "link", "lower": 0.0, "upper": None, "coefficients": {"pen_0": 1.0, "pen_1": 1.0}})
    assert unlinked_variables(model) is None


def test_size_limit_errors_name_the_offending_entries(monkeypatch):
    from instance_factory import generic_validation
    from instance_factory.generic_validation import validate_data
    from instance_factory.generic_validation import SIZE_LIMIT_FAILURE
    # Smaller guards than the shipped ones keep the offending entries cheap to build.
    for name, value in (("MAX_DATA_VALUES", 1_000_000), ("MAX_DATA_BYTES", 20_000_000), ("MAX_VARIABLES", 20_000)):
        monkeypatch.setattr(generic_validation, name, value)
    with pytest.raises(ValueError, match=r"data\['matrix'\] ~1,101,001 values.*per-row lists of column indices") as raised:
        validate_data({"matrix": [[0] * 1100 for _ in range(1000)], "costs": [1, 2, 3]})
    assert SIZE_LIMIT_FAILURE.search(str(raised.value))
    with pytest.raises(ValueError, match=r"takes 21\.0 MB as JSON, more than the 20 MB limit \(largest entries: "
                                         r"data\['names'\] ~21\.0 MB\).*per-row lists of column indices") as raised:
        validate_data({"names": ["x" * 20_998] * 1000, "costs": [1, 2, 3]})
    assert SIZE_LIMIT_FAILURE.search(str(raised.value))
    pyscipopt = pytest.importorskip("pyscipopt")
    from instance_factory.generic_validation import extract_model
    model = pyscipopt.Model()
    model.hideOutput()
    for i in range(20001):
        model.addVar(f"x_{i % 7}_{i}", vtype="B")
    model.addVar("room_used_c0_1", vtype="B")
    try:
        with pytest.raises(ValueError, match=r"has 20,002.*x_\*: 20,001, room_used_\*: 1"):
            extract_model(model)
    finally:
        model.freeProb()


def test_mps_roundtrip_keeps_fixed_binaries_and_unit_integers_equal(tmp_path):
    pyscipopt = pytest.importorskip("pyscipopt")
    from instance_factory.generic_validation import compare_models, extract_model
    model = pyscipopt.Model()
    model.hideOutput()
    fixed = model.addVar("fixed", vtype="B", lb=0, ub=0)
    unit = model.addVar("unit", vtype="I", lb=0, ub=1)
    wide = model.addVar("wide", vtype="I", lb=0, ub=5)
    model.addCons(fixed + unit + wide >= 1, name="r")
    expected = extract_model(model)
    model.writeProblem(str(tmp_path / "m.mps"), trans=False)
    model.freeProb()
    kinds = {v["name"]: v["type"] for v in expected["variables"]}
    assert kinds == {"fixed": "BINARY", "unit": "BINARY", "wide": "INTEGER"}
    again = pyscipopt.Model()
    again.hideOutput()
    again.readProblem(str(tmp_path / "m.mps"))
    try:
        assert compare_models(expected, extract_model(again))["valid"]
    finally:
        again.freeProb()
    assert compare_models(expected, read_mps(tmp_path / "m.mps"))["valid"]


GENERATOR = '''import random
from pyscipopt import Model, quicksum

LIMIT = 5
SCALE = 2


def _sample(rng, n):
    return [rng.randint(1, LIMIT) for _ in range(n)]


def generate_data(seed, profile):
    rng = random.Random(seed)
    return {"w": _sample(rng, profile.get("n", 3))}


def _terms(x, data):
    return quicksum(SCALE * w * v for w, v in zip(data["w"], x))


def build_model(data):
    model = Model()
    x = [model.addVar(f"x{i}", vtype="B") for i in range(len(data["w"]))]
    model.addCons(_terms(x, data) <= 10, name="cap")
    return model
'''


def test_code_split_isolates_data_recipe_and_detects_builder_changes():
    data_code = codeparts.extract(GENERATOR, "generate_data")
    assert "_sample" in data_code and "LIMIT = 5" in data_code
    assert "build_model" not in data_code and "_terms" not in data_code and "SCALE" not in data_code
    data_change = GENERATOR.replace("rng.randint(1, LIMIT)", "rng.randint(2, LIMIT)")
    assert codeparts.frozen_changes(GENERATOR, data_change) == []
    assert codeparts.frozen_changes(GENERATOR, GENERATOR.replace("SCALE = 2", "SCALE = 3")) == ["SCALE"]
    assert codeparts.frozen_changes(GENERATOR, GENERATOR.replace("<= 10", "<= 99")) == ["build_model"]


def test_restore_puts_the_frozen_model_back_and_keeps_the_data_recipe():
    data_change = GENERATOR.replace("rng.randint(1, LIMIT)", "rng.randint(2, LIMIT)")
    # The repair changed a constant and the builder, dropped the helper and the quicksum import,
    # and added a helper of its own.
    repaired = (data_change.replace("SCALE = 2", "SCALE = 3").replace("<= 10", "<= 99")
                .replace("from pyscipopt import Model, quicksum", "from pyscipopt import Model")
                .replace('def _terms(x, data):\n    return quicksum(SCALE * w * v for w, v in zip(data["w"], x))\n', "")
                .replace("_terms(x, data) <= 99", "_mine(x) <= 99") + "\n\ndef _mine(x):\n    return sum(x)\n")
    restored = codeparts.restore(GENERATOR, repaired)
    assert codeparts.frozen_changes(GENERATOR, restored) == []
    assert "rng.randint(2, LIMIT)" in restored and "SCALE = 2" in restored and "from pyscipopt import Model, quicksum" in restored
    compile(restored, "generator.py", "exec")
    namespace = {}
    exec(restored, namespace)
    assert namespace["generate_data"](1, {"n": 4})["w"] and namespace["build_model"]({"w": [2, 3]}).getNConss() == 1
    assert codeparts.restore(GENERATOR, data_change) == data_change.rstrip("\n") + "\n"


def test_holdout_seeds_are_deterministic_private_and_release_specific(tmp_path):
    secret = b"0123456789abcdef0123456789abcdef"
    first = seeds.derive(secret, "lotsize", "2026-11", 8)
    assert first == seeds.derive(secret, "lotsize", "2026-11", 8) and len(set(first)) == 8
    assert first != seeds.derive(secret, "lotsize", "2026-12", 8)
    assert all(0 <= seed <= 2**31 - 1 for seed in first)
    path = tmp_path / "secret"
    path.write_bytes(secret)
    os.chmod(path, 0o644)
    with pytest.raises(ValueError, match="chmod 600"):
        seeds.read_secret(path)
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    assert seeds.read_secret(path) == secret
    with pytest.raises(ValueError, match="16 bytes"):
        seeds.derive(b"short", "f", "r", 1)


PILOT_BUG = '''from pyscipopt import Model, quicksum

def generate_data(seed, profile):
    total = 0
    for value in [1, 2]:
        step = value
        step += 1
        total += step
    return {"d": [3, 4], "total": total}

def build_model(data):
    model = Model()
    y = {t: model.addVar(f"y{t}") for t in range(2)}
    s = {t: model.addVar(f"s{t}") for t in range(2)}
    objective = 0
    for t in range(2):
        objective += y[t]
        lhs = y[t]
        lhs += -s[t]
        model.addCons(lhs == data["d"][t], name=f"flow{t}")
        fresh = y[t] + s[t]
        fresh += 1
    model.setObjective(objective, "minimize")
    return model
'''


def test_alias_mutation_inside_build_model_is_rejected_with_line_and_fix():
    from instance_factory.llm import alias_mutations, audit_code
    problems = alias_mutations(PILOT_BUG)
    assert len(problems) == 1 and "Line 19: `lhs += ...`" in problems[0] and "line 18" in problems[0]
    with pytest.raises(ValueError, match="Unsafe in-place expression update"):
        audit_code(PILOT_BUG)
    assert alias_mutations(PILOT_BUG.replace("lhs = y[t]\n        lhs += -s[t]", "lhs = y[t] - s[t]")) == []


def test_static_and_data_errors_say_where_and_how_to_fix():
    from instance_factory.generic_validation import check_solution, validate_data
    from instance_factory.llm import audit_code
    wrapped = "try:\n    from pyscipopt import Model\nexcept ImportError:\n    Model = None\n\n" + GENERATOR.split("\n", 2)[2]
    with pytest.raises(ValueError, match=r"line 1 `try:` \(Try\): remove the try/except"):
        audit_code(wrapped)
    with pytest.raises(ValueError, match=r"data\['jobs'\]\[1\]\['p'\] has type numpy\.int64"):
        import numpy
        validate_data({"jobs": [{"p": 1}, {"p": numpy.int64(2)}]})
    model = snapshot()
    names = {v["name"]: 0.0 for v in model["variables"]}
    names.update(x1=1.0, z=2.0)
    assert check_solution(model, {**names, "x_unused": 0}, allow_zero_extras=True)["ignored_zero_entries"] == 1
    result = check_solution(model, {**names, "x_unused": 1.0}, allow_zero_extras=True)
    assert not result["valid"] and "x_unused" in result["errors"][0] and "nonzero" in result["errors"][0]
    missing = check_solution(model, {"x1": 1.0})
    assert "5 model variables are missing" in missing["errors"][0]


def test_data_errors_list_every_offending_pattern_at_once():
    import numpy
    from instance_factory.generic_validation import validate_data
    data = {"arcs": [(0, 1), (1, 2), (2, 0)], "supply": {0: 3, 1: 4}, "cost": [1.0, numpy.float64(2.0)],
            "ok": {"a": [1, 2]}}
    with pytest.raises(ValueError) as error:
        validate_data(data)
    message = str(error.value)
    assert "data['arcs'][0] has type builtins.tuple (3 similar entries)" in message
    assert "data['supply'] has a builtins.int key such as 0" in message
    assert "data['cost'][1] has type numpy.float64" in message
    assert "build_model receives exactly the stored JSON data" in message and "keys must be strings" in message


def test_partial_witness_checks_determined_rows_and_unreachable_rows():
    from instance_factory.generic_validation import check_solution
    model = {"sense": "minimize", "objective_offset": 0.0,
             "variables": [{"name": "x", "type": "BINARY", "lower": 0.0, "upper": 1.0, "objective": 1.0},
                           {"name": "y", "type": "BINARY", "lower": 0.0, "upper": 1.0, "objective": 1.0},
                           {"name": "s", "type": "CONTINUOUS", "lower": 0.0, "upper": 2.0, "objective": 0.0}],
             "rows": [{"name": "pair", "coefficients": {"x": 1.0, "y": 1.0}, "lower": 1.0, "upper": None},
                      {"name": "slack", "coefficients": {"x": 1.0, "s": 1.0}, "lower": 2.0, "upper": 2.0}]}
    ok = check_solution(model, {"x": 1, "y": 0}, allow_zero_extras=True, allow_missing=True)
    assert ok["valid"] and ok["omitted_variables"] == 1 and ok["omitted_examples"] == ["s"] and ok["objective"] is None
    determined = check_solution(model, {"x": 0, "y": 0}, allow_missing=True)
    assert not determined["valid"] and "Linear constraint violated: pair" in determined["errors"][0]
    model["rows"][1]["lower"] = model["rows"][1]["upper"] = 4.0
    unreachable = check_solution(model, {"x": 1, "y": 0}, allow_missing=True)
    assert not unreachable["valid"] and "cannot be satisfied for any values of the omitted witness variables: slack" in unreachable["errors"][0]
    assert "model variables are missing" in check_solution(model, {"x": 1, "y": 0})["errors"][0]


def test_witness_violations_are_summarized_by_family_and_form():
    from instance_factory.generic_validation import check_solution
    demand = [3.0, -1.0, -2.0, 4.0, -2.0, -2.0]  # flow_i: net inflow x_i equals demand_i
    model = {"sense": "minimize", "objective_offset": 0.0,
             "variables": [*({"name": f"x_{i}", "type": "CONTINUOUS", "lower": -10.0, "upper": 10.0, "objective": 0.0}
                             for i in range(6)),
                           {"name": "y_0", "type": "BINARY", "lower": 0.0, "upper": 1.0, "objective": 1.0},
                           {"name": "z_0", "type": "INTEGER", "lower": 0.0, "upper": 1.0, "objective": 0.0}],
             "rows": [*({"name": f"flow_{i}", "coefficients": {f"x_{i}": 1.0}, "lower": d, "upper": d} for i, d in enumerate(demand)),
                      *({"name": f"link_{i}", "coefficients": {"y_0": 1.0}, "lower": None, "upper": 0.0 if i == 9 else 1.0}
                        for i in range(10))]}
    names = lambda flows: {**{f"x_{i}": value for i, value in enumerate(flows)}, "y_0": 1, "z_0": 0}
    assert "violation_patterns" not in check_solution(model, {**names(demand), "y_0": 0})

    # A witness built as net outflow: every flow row has the opposite sign; one link row of ten fails.
    flipped = check_solution(model, {**names([-d for d in demand]), "z_0": 2.5})["violation_patterns"]
    assert flipped[0].startswith("rows flow_#: 6 of 6 violated; in every violated row the activity is exactly the negative")
    assert flipped[0].endswith("no row of this family holds, so the witness and the model define this constraint differently")
    assert flipped[1].startswith("rows link_#: 1 of 10 violated; the other rows hold")
    assert flipped[2:] == ["variables z_#: 1 outside their bounds (e.g. z_0 = 2.5 with bounds [0.0, 1.0])",
                           "variables z_#: 1 fractional although integer (e.g. z_0 = 2.5)"]
    halved = check_solution(model, {**names([d / 2 for d in demand]), "y_0": 0})["violation_patterns"]
    assert halved == ["rows flow_#: 6 of 6 violated; the activity is 0.5 times the bound in every violated row: a scaling or unit "
                      "mismatch between the witness and the model; no row of this family holds, so the witness and the model "
                      "define this constraint differently"]
    zero = check_solution(model, {**names([0.0] * 6), "y_0": 0})["violation_patterns"]
    assert "the activity is 0 in every violated row" in zero[0]


def test_witness_errors_show_rows_of_every_family_before_a_few_variable_examples():
    from instance_factory.generic_validation import check_solution
    # 40 stocks below zero, 8 violated balance rows and 8 violated capacity rows.
    model = {"sense": "minimize", "objective_offset": 0.0,
             "variables": [{"name": f"s_{i}", "type": "CONTINUOUS", "lower": 0.0, "upper": None, "objective": 0.0}
                           for i in range(40)],
             "rows": [*({"name": f"balance_{i}", "coefficients": {f"s_{i}": 1.0}, "lower": 5.0, "upper": 5.0} for i in range(8)),
                      *({"name": f"cap_{i}", "coefficients": {f"s_{i + 8}": 1.0}, "lower": None, "upper": -2.0} for i in range(8))]}
    check = check_solution(model, {f"s_{i}": -1.0 for i in range(40)})
    rows = [error for error in check["errors"] if error.startswith("Linear constraint violated")]
    variables = [error for error in check["errors"] if error.startswith("Variable bound violated")]
    assert not check["valid"] and check["errors"] == rows + variables
    assert sum("balance_" in error for error in rows) == 5 and sum("cap_" in error for error in rows) == 5
    assert "s_0(coefficient=1.0, value=-1.0, contribution=-1.0)" in rows[0]
    assert variables == [f"Variable bound violated: s_{i} = -1.0 outside [0.0, inf]" for i in range(5)]
    assert "variables s_#: 40 outside their bounds" in check["violation_patterns"][-1]


def test_agent_defaults_stay_inside_declared_ranges_and_repairs_only_lower_sizes():
    schema = parameters.normalize([
        {"name": "cols", "type": "integer", "default": 63009, "minimum": 100, "maximum": 20000, "role": "size"},
        {"name": "rows", "type": "integer", "default": 500, "minimum": 10, "maximum": 1000, "role": "size"},
        {"name": "density", "type": "number", "default": 0.0005, "minimum": 0.001, "maximum": 0.2, "role": "difficulty"}],
        {"rows": 2000})
    entries = {entry["name"]: entry for entry in schema}
    assert entries["cols"]["default"] == 20000 and entries["cols"]["maximum"] == 20000
    assert entries["density"]["default"] == 0.001
    assert entries["rows"]["default"] == 2000 and entries["rows"]["maximum"] == 2000  # the task's value is kept
    assert parameters.size_summary(schema, {"rows": 2000}) == "cols=20000 [100, 20000]"


def test_reference_size_targets_follow_the_original_instance():
    from instance_factory import generic_prompts
    # Defaults stay within a factor of ten of the original, maxima reach it, and the formulation decides the counts.
    large = generic_prompts.reference_size({"variables": 63019, "integer_variables": 63009, "constraints": 509,
                                            "nonzeros": 468878})
    assert "between a tenth and ten times this size" in large and "reach at least the reference size" in large
    assert "exceeds" not in large and "never sample, drop or add constraints" in large
    small = generic_prompts.reference_size({"variables": 1758, "constraints": 351, "nonzeros": 6379})
    assert "between a tenth and ten times" in small and "exceeds" not in small and "inside its declared minimum" in small
    # Only a reference above the runaway guards is scaled down.
    huge = generic_prompts.reference_size({"variables": 29_067_690, "constraints": 19_708_639, "nonzeros": 104_000_000})
    assert "exceeds the harness limits" in huge and "about 9,000,000 variables" in huge


def test_difficulty_repairs_may_raise_size_and_difficulty_defaults_inside_their_ranges():
    schema = parameters.normalize([
        {"name": "items", "type": "integer", "default": 20, "minimum": 5, "maximum": 200, "role": "size"},
        {"name": "tightness", "type": "number", "default": 0.5, "minimum": 0.1, "maximum": 0.95, "role": "difficulty"},
        {"name": "noise", "type": "number", "default": 0.1, "minimum": 0.0, "maximum": 1.0, "role": "data"}], {})
    updated, applied, rejected = parameters.adjust_defaults(
        schema, {"items": 80, "tightness": 0.9, "noise": 0.5}, {}, roles=("size", "difficulty"), lower_only=False)
    assert applied == {"items": 80, "tightness": 0.9} and set(rejected) == {"noise"}
    assert parameters.adjust_defaults(schema, {"items": 500}, {}, lower_only=False)[2]["items"].startswith("outside")
    # A measured fit to the original instance's size may leave the declared range; that end moves to the value.
    widened, applied, _ = parameters.adjust_defaults(schema, {"items": 500}, {}, lower_only=False, widen=True)
    assert applied == {"items": 500} and (widened[0]["minimum"], widened[0]["maximum"]) == (5, 500)
    assert parameters.adjust_defaults(schema, {"items": 2}, {}, lower_only=False, widen=True)[0][0]["minimum"] == 2


def test_coefficient_statistics_summarize_each_part_and_measure_distances_in_decades():
    snapshot = {"variables": [{"name": "x", "type": "BINARY", "objective": 3.0, "upper": 1.0},
                              {"name": "y", "type": "CONTINUOUS", "objective": 0.0, "upper": 10.0},
                              {"name": "z", "type": "INTEGER", "objective": -1.5, "upper": None}],
                "rows": [{"name": "c1", "coefficients": {"x": 2.0, "y": 1.0}, "lower": None, "upper": 4.0},
                         {"name": "c2", "coefficients": {"y": 1.0, "z": -1.0}, "lower": 0.0, "upper": 0.0},
                         {"name": "c3", "coefficients": {}, "lower": None, "upper": 0.0}]}
    numbers = features.coefficient_statistics(snapshot)
    assert (numbers["objective"]["count"], numbers["objective"]["negative"], numbers["objective"]["integral"]) == (2, 0.5, 0.5)
    assert (numbers["matrix"]["count"], numbers["matrix"]["negative"]) == (4, 0.25)
    assert numbers["rhs"] == {**numbers["rhs"], "count": 3, "zero": round(2 / 3, 4)}
    assert numbers["upper_bounds"]["count"] == 1  # the continuous y; binaries and unbounded variables are left out
    # A class of empty rows has no row lengths to summarize.
    assert numbers["row_classes"]["empty"]["row_length"] is None and numbers["row_classes"]["empty"]["rows"] == 1
    assert features.value_summary([0, 0]) == {"count": 2, "zero": 1.0}
    same = features.coefficient_distance(numbers, [numbers])
    assert same["matrix"] == {"zero": 0.0, "integral": 0.0, "negative": 0.0, "decades": 0.0}
    tenfold = {**numbers, "matrix": {**numbers["matrix"], "magnitude": {key: value * 10 for key, value in
                                                                        numbers["matrix"]["magnitude"].items()}}}
    assert features.coefficient_distance(numbers, [tenfold])["matrix"]["decades"] == 1.0
    assert features.coefficient_distance(numbers, [{**numbers, "objective": {"count": 0}}])["objective"] is None
