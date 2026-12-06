"""A problem no retrieved source defines, defined by the structure of its original instance."""
from instance_factory import definition, imitation


def facility(sites: int, customers: int, *, linked: bool = True) -> dict:
    """A snapshot of an uncapacitated facility location model: open[i] binary with a cost, serve[i,j] continuous with a
    cost, one assignment row per customer and, when ``linked``, one serve <= open row per pair."""
    variables = [{"name": f"open_{i}", "type": "BINARY", "lower": 0, "upper": 1, "objective": 10 + i}
                 for i in range(sites)]
    variables += [{"name": f"serve_{i}_{j}", "type": "CONTINUOUS", "lower": 0, "upper": 1, "objective": 1 + i + j}
                  for i in range(sites) for j in range(customers)]
    rows = [{"name": f"assign_{j}", "lower": 1, "upper": 1,
             "coefficients": {f"serve_{i}_{j}": 1 for i in range(sites)}} for j in range(customers)]
    if linked:
        rows += [{"name": f"link_{i}_{j}", "lower": None, "upper": 0,
                  "coefficients": {f"serve_{i}_{j}": 1, f"open_{i}": -1}} for i in range(sites) for j in range(customers)]
    else:
        rows += [{"name": f"cap_{i}", "lower": None, "upper": 0,
                  "coefficients": {**{f"serve_{i}_{j}": 1 for j in range(customers)}, f"open_{i}": -customers}}
                 for i in range(sites)]
    return {"sense": "minimize", "variables": variables, "rows": rows}


def test_the_structure_of_an_instance_has_its_groups_with_counts_kinds_and_index_ranges():
    found = imitation.structure(facility(3, 5))
    groups = {group["name_stem"]: group for group in found["variable_groups"]}
    assert groups["open"]["count"] == 3 and groups["open"]["type"] == "binary"
    assert groups["serve"]["count"] == 15 and groups["serve"]["index_ranges"] == [[0, 2], [0, 4]]
    rows = {group["name_stem"]: group for group in found["row_groups"]}
    assert (rows["assign"]["class"], rows["assign"]["sense"], rows["assign"]["count"]) == ("general_linear", "=", 5)
    assert rows["link"]["count"] == 15 and rows["link"]["length"] == {"values": [2]}
    assert set(rows["link"]["entries_per_variable_group"]) == {groups["open"]["group"], groups["serve"]["group"]}
    assert found["sizes"] == {"variables": 18, "constraints": 20, "nonzeros": 45}


def test_a_generated_instance_matches_the_original_structure_at_another_size_and_names():
    target = imitation.structure(facility(4, 10))["profile"]
    renamed = facility(4, 10)
    names = {variable["name"]: "v" + variable["name"] for variable in renamed["variables"]}
    for variable in renamed["variables"]:
        variable["name"] = names[variable["name"]]
    for row in renamed["rows"]:
        row["name"], row["coefficients"] = "r" + row["name"], {names[k]: v for k, v in row["coefficients"].items()}
    assert imitation.compare(target, renamed)["status"] == "matched"
    # The shares of kinds move little with the size: 8 sites and 20 customers against 4 and 10.
    assert imitation.compare(target, facility(8, 20))["status"] == "matched"


def test_a_generated_instance_with_other_groups_does_not_match_and_says_how_it_differs():
    target = imitation.structure(facility(4, 10))["profile"]
    compared = imitation.compare(target, facility(4, 10, linked=False))
    assert compared["status"] == "different" and compared["differences"]
    message = imitation.describe(compared)
    assert "does not have the structure of the original instance" in message and "in the original" in message


def test_an_imitation_definition_shows_the_structure_and_rates_the_entry_imitation():
    found = imitation.structure(facility(3, 5))
    defined = imitation.definition({"title": "Toy location"}, {"name": "toy"}, found, "no document states the model")
    assert imitation.is_imitation(defined) and defined["relation"] in definition.RELATIONS
    shown = definition.block(defined)
    assert "the original instance's structure defines it" in shown and '"row_groups"' in shown
    assert definition.record(defined)["relation"] == "instance"
    level = imitation.level(defined)
    assert level["level"] == 3 and "No available source defines the problem behind toy" in level["reason"]


def test_a_grouped_pattern_is_the_same_whatever_order_and_names_a_model_gives_its_rows_and_columns():
    from instance_factory import features
    original = facility(4, 10)
    shuffled = facility(4, 10)
    names = {variable["name"]: f"z{index:03d}" for index, variable in enumerate(reversed(shuffled["variables"]))}
    shuffled["variables"] = [{**variable, "name": names[variable["name"]]} for variable in reversed(shuffled["variables"])]
    shuffled["rows"] = [{**row, "coefficients": {names[k]: v for k, v in row["coefficients"].items()}}
                        for row in reversed(shuffled["rows"])]
    drawn = [features.grouped_pattern(item["variables"], item["rows"]) for item in (original, shuffled)]
    assert drawn[0] == drawn[1] and drawn[0]["nonzeros"] == 120
    # A sample of every other row stands for all of them.
    sampled = features.grouped_pattern(original["variables"], original["rows"][::2], len(original["rows"]))
    assert sampled["rows"] == 50 and sampled["gridRows"] == drawn[0]["gridRows"]


def test_a_built_model_s_pattern_groups_rows_and_columns_by_kind():
    import pyscipopt
    from instance_factory import scale
    model = pyscipopt.Model()
    serve = [model.addVar(f"serve{j}", vtype="C", lb=0, ub=1, obj=1) for j in range(6)]
    opened = model.addVar("open", vtype="B", obj=10)
    for j, variable in enumerate(serve):
        model.addCons(variable <= opened, name=f"link{j}")
    model.addCons(pyscipopt.quicksum(serve) == 3, name="demand")
    drawn = scale.model_pattern(model)
    assert drawn["order"] == scale.PATTERN_ORDER and drawn["rows"] == 7 and drawn["columns"] == 7
    assert drawn["nonzeros"] == 18 and drawn["sampled_every"] == 1
