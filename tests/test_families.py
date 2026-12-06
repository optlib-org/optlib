"""The families a specification declares and their check against built models."""
from instance_factory import families

SPEC = {"objective": {"sense": "minimize", "expression": "sum c x"},
        "variables": [{"name": "x_{i,j}", "indices": ["i", "j"], "type": "binary"},
                      {"name": "x_dev_t", "indices": ["t"], "type": "Continuous, nonnegative"},
                      {"name": "load[b]", "indices": ["b"], "type": "general integer"}],
        "constraints": [{"name": "assign_j", "indices": ["j"], "expression": "sum_i x_ij = 1"},
                        {"name": "prec", "indices": ["i", "k"], "expression": "s_k >= s_i + p_i, only for precedence pairs", "optional": True}]}


def model(sense="minimize", variables=(), rows=()):
    return {"sense": sense, "variables": [{"name": name, "type": kind} for name, kind in variables],
            "rows": [{"name": name} for name in rows]}


def test_a_specification_declares_bare_family_names_types_and_sense():
    declared, problems = families.from_specification(SPEC)
    assert problems == []
    assert declared == {"sense": "minimize",
                        "variables": [{"name": "x", "type": "binary"}, {"name": "x_dev", "type": "continuous"},
                                      {"name": "load", "type": "integer"}],
                        "constraints": [{"name": "assign", "optional": False}, {"name": "prec", "optional": True}]}


def test_dict_forms_and_a_text_objective_are_read():
    plan = {"objective": "Maximize total profit", "variables": {"y": {"indices": [], "type": "integer"}},
            "constraints": {"cap": {"indices": ["r"], "expression": "sum y <= c"}}}
    declared, problems = families.from_specification(plan)
    assert problems == [] and declared["sense"] == "maximize"
    assert declared["variables"] == [{"name": "y", "type": "integer"}] and declared["constraints"] == [{"name": "cap", "optional": False}]


def test_unreadable_families_are_listed_for_a_fix():
    plan = {"objective": "sum of costs", "variables": ["x"],
            "constraints": [{"name": "Each unit u: sum <= 1", "indices": []}, {"name": "cover", "expression": "sum x >= 1"}]}
    declared, problems = families.from_specification(plan)
    assert declared is None
    assert problems[0].startswith("objective must be") and problems[1].startswith("variables must be a nonempty list")
    assert "constraints entry 'Each unit u: sum <= 1' needs a name that is an identifier" in problems[2]
    assert problems[3].startswith("constraints entry 'cover' needs indices")
    _, problems = families.from_specification({**SPEC, "variables": [{"name": "z", "indices": [], "type": "semicontinuous"}]})
    assert problems == ["variable family z needs type binary, integer or continuous"]


def test_a_constraint_family_states_rows_not_domains():
    plan = {**SPEC, "constraints": [{"name": "integer_period", "indices": ["a"], "expression": "z_a integer"},
                                    {"name": "link", "indices": ["i"], "expression": ["x_i <= M y_i", "for open i"]},
                                    {"name": "terminal", "indices": ["b"]}]}
    declared, problems = families.from_specification(plan)
    assert declared is None and [problem.split(" needs")[0] for problem in problems] == [
        "constraint family integer_period", "constraint family terminal"]
    assert "domains, bounds and integrality belong to the variable family's type" in problems[0]


def test_a_model_name_belongs_to_the_longest_declared_family():
    names = ["x", "x_dev", "load"]
    assert families.family_of("x_dev_3", names) == "x_dev"
    assert families.family_of("x_3_7", names) == "x" and families.family_of("x[3,7]", names) == "x"
    assert families.family_of("x3", names) == "x" and families.family_of("xy_3", names) is None
    assert families.family_of("loading_2", names) is None and families.family_of("load", names) == "load"


def test_the_check_names_a_wrong_sense_missing_families_and_wrong_types():
    declared, _ = families.from_specification(SPEC)
    good = model(variables=[("x_0_1", "BINARY"), ("x_dev_0", "CONTINUOUS"), ("load_2", "BINARY")], rows=["assign_0"])
    assert families.check([good], declared) == []
    bad = model("maximize", variables=[("x_0_1", "CONTINUOUS"), ("x_0_2", "BINARY"), ("aux_1", "CONTINUOUS")],
                rows=["assignment_0"])
    assert families.check([bad], declared) == [
        "the objective is to maximize, but the specification says minimize",
        "variable family x is binary in the specification, but 1 of 2 of its variables are continuous",
        "variable family x_dev (continuous) has no variables",
        "variable family load (integer) has no variables",
        "constraint family assign has no rows"]


def test_a_family_in_any_default_instance_counts_and_the_feedback_shows_the_names_present():
    declared, _ = families.from_specification(SPEC)
    first = model(variables=[("x_0_1", "BINARY"), ("x_dev_0", "CONTINUOUS")])
    second = model(variables=[("load_0", "INTEGER")], rows=["assign_3"])
    assert families.check([first, second], declared) == []
    text = families.describe(["constraint family assign has no rows"], first)
    assert text.startswith("The built model does not match the families the specification declares: constraint family "
                           "assign has no rows. Variables by name: x_*: 1, x_dev_*: 1. Rows by name: none.")
