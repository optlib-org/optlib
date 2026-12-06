import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

from instance_factory import benchmark, classes, library

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = '''import random
from pyscipopt import Model, quicksum


def generate_data(seed, profile):
    rng = random.Random(seed)
    n = int(profile["items"])
    weights = [rng.randint(1, 20) for _ in range(n)]
    return {"weights": weights, "values": [w + rng.randint(0, 5) for w in weights],
            "capacity": int(sum(weights) * profile["tightness"])}


def build_model(data):
    model = Model()
    take = [model.addVar(f"take_{i}", vtype="B") for i in range(len(data["weights"]))]
    model.addCons(quicksum(w * x for w, x in zip(data["weights"], take)) <= data["capacity"], name="capacity")
    model.setObjective(quicksum(v * x for v, x in zip(data["values"], take)), "maximize")
    return model
'''
SCHEMA = [{"name": "items", "type": "integer", "role": "size", "adjustable": True, "default": 10, "minimum": 4, "maximum": 80,
           "description": "number of items"},
          {"name": "tightness", "type": "number", "role": "difficulty", "adjustable": True, "default": 0.5, "minimum": 0.1,
           "maximum": 0.9, "description": "capacity as a share of total weight"}]


def make_entry(library_dir: Path, family="knapsack", version="abc123") -> Path:
    entry = library_dir / family / version
    entry.mkdir(parents=True)
    (entry / "generator.py").write_text(GENERATOR)
    (entry / "parameter_schema.json").write_text(json.dumps(SCHEMA))
    (entry / "metadata.json").write_text(json.dumps({
        "id": f"{family}/{version}", "family_id": family, "version": version, "title": "0-1 knapsack",
        "description": "Generate new instances of a knapsack.", "formulation_summary": "Pick items under a capacity.",
        "created_utc": "2026-11-11T00:00:00+00:00",
        "generator_sha256": hashlib.sha256(GENERATOR.encode()).hexdigest(), "parameter_schema": SCHEMA,
        "validated": {"tiers": {"easy": 2}, "crosscheck": "agree", "fidelity": None}, "model": "m",
        "workflow_version": "0.5.0", "problem_class": "packing",
        "evaluation": {"valid": True, "nontrivial": True, "agree": True}}))
    return entry


def load_make():
    spec = importlib.util.spec_from_file_location("library_generate", ROOT / "library" / "generate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def probe(values, runs):
    return {"values": values, "profile": {"items": 10, "tightness": 0.5, **values}, "seeds": runs}


def solves(seconds=None, gap=None, nodes=50):
    run = {"status": "optimal", "seconds": seconds, "nodes": nodes} if gap is None else \
        {"status": "time_limit", "seconds": 120, "gap": gap, "nodes": nodes}
    return {**run, "objective": 1.0}


def fake_calibrations(commands, medium_mixed=False, flat_tightness=False):
    def fake_run(batch, logs, concurrency):
        for name, command in batch.items():
            commands[name] = command
            out = Path(command[command.index("--run-dir") + 1])
            out.mkdir(parents=True, exist_ok=True)
            if name.startswith("preset-"):
                tier = name.split("-")[1]
                (out / "summary.json").write_text(json.dumps({"instances": [
                    {"manifest": {"difficulty": {"tier": tier if index else "easy"}}} for index in range(5)]}))
                continue
            if name.startswith("context-"):
                fixed = dict(command[i + 1].split("=") for i, item in enumerate(command) if item == "--set")
                runs = {0.1: [solves(5)] * 2, 0.5: [solves(30)] * 2, 0.9: [solves(gap=0.1)] * 2}
                curve = [{"values": {"tightness": t}, "profile": {"items": int(fixed["items"]), "tightness": t},
                          "seeds": runs[t]} for t in runs]
                (out / "calibration.json").write_text(json.dumps({"status": "calibrated", "curve": curve}))
                continue
            names = [command[i + 1] for i, item in enumerate(command) if item == "--parameter"]
            if name.startswith("search-"):
                probed = [{"items": 24}, {"items": 28}]
            elif len(names) == 2:
                probed = [{"items": i, "tightness": t} for i in (10, 40, 80) for t in (0.1, 0.9)]
            else:
                probed = [{"items": i} for i in (10, 40, 80)] if names == ["items"] else [{"tightness": t} for t in (0.1, 0.5, 0.9)]
            curve = []
            for values in probed:
                items, tightness = values.get("items", 10), values.get("tightness", 0.5)
                if items == 10 and flat_tightness and names == ["tightness"]:
                    runs = [solves(0.5, nodes=1)] * 2
                elif items == 10:
                    runs = ([solves(2)] * 2 if tightness == 0.5 else [solves(4)] * 2 if tightness == 0.1
                            else [solves(20), solves(2)] if medium_mixed else [solves(20)] * 2)
                elif items == 40:
                    runs = [solves(30), solves(gap=0.1)] if medium_mixed else [solves(30)] * 2
                else:
                    runs = [solves(30)] * 2 if items in (24, 28) else [solves(gap=0.05)] * 2
                curve.append(probe(values, [{**run, "dimensions": {"variables": items}} for run in runs]))
            (out / "calibration.json").write_text(json.dumps({"status": "calibrated", "curve": curve}))
        return {name: 0 for name in batch}
    return fake_run


def test_cards_describe_parameters_scale_and_how_to_generate(tmp_path):
    entry = make_entry(tmp_path / "lib")
    sha = json.loads((entry / "metadata.json").read_text())["generator_sha256"]
    (entry / "scale.json").write_text(json.dumps({"generator_sha256": sha, "parameters": ["items"], "seeds": [1, 2],
                                                  "steps": [{"factor": 1, "set": {"items": 10}, "variables": 10,
                                                             "constraints": 1}]}))
    catalog = library.write_cards(tmp_path / "lib")
    text = (entry / "README.md").read_text()
    assert "| `items` | size | 10 | 4–80 | number of items |" in text and "Difficulty" not in text
    assert "| 1 | `items=10` | 10 | 1 |" in text
    assert "python library/generate.py knapsack --scale 4 --seeds 1-10 --out instances/" in text
    assert "| [knapsack](knapsack/abc123/README.md) | 0-1 knapsack | Packing, cutting and knapsack | – | 2 | 10 |" in catalog.read_text()
    assert "- Imitation: Instances copy the structure and statistics of an existing instance" in catalog.read_text() and "Level:" not in text


def test_a_level_names_how_the_data_are_generated_on_the_card_the_catalog_and_the_page(tmp_path):
    from instance_factory import site

    entry = make_entry(tmp_path / "lib")
    meta = json.loads((entry / "metadata.json").read_text())
    reason = "Item weights and values are drawn at random."
    (entry / "metadata.json").write_text(json.dumps({**meta, "level": {"level": 2, "reason": reason}}))
    catalog = library.write_cards(tmp_path / "lib")
    assert f"- Level: Synthetic. {site.LEVELS[2][1]} {reason}" in (entry / "README.md").read_text()
    assert "| Packing, cutting and knapsack | Synthetic |" in catalog.read_text()
    assert site.summary(entry, "milp")["level"] == {"rank": 2, "name": "Synthetic", "meaning": site.LEVELS[2][1],
                                                    "reason": reason}
    (entry / "metadata.json").write_text(json.dumps({**meta, "level": {"level": 5}}))
    assert site.summary(entry, "milp")["level"] is None


def test_an_entry_takes_its_class_from_the_task_then_the_suites_then_the_specification():
    known = library.suite_classes()
    instance, listed = next(iter((key, value) for key, value in known.items() if key))
    assert library.problem_class({"miplib_instance": instance}, {"family": "a free description"}) == listed
    assert library.problem_class({"problem_class": "scheduling", "miplib_instance": instance}, {}) == "scheduling"
    assert library.problem_class({"miplib_instance": "no-such-instance"}, {"family": "lot sizing"}) == "lot sizing"


def test_an_entry_names_the_source_that_defines_its_problem_and_its_relation_to_the_instance(tmp_path):
    from instance_factory import definition, site

    entry = make_entry(tmp_path / "lib")
    meta = json.loads((entry / "metadata.json").read_text())
    answer = {"source": "https://dx.doi.org/10.1/prepack", "relation": "same_authors",
              "citation": {"title": "The prepack optimization problem", "year": 2016,
                           "authors": ["Matteo Fischetti", "Michele Monaci", "Domenico Salvagnin"]}}
    (entry / "metadata.json").write_text(json.dumps({**meta, "definition": definition.record(answer)}))
    (entry / "specification.json").write_text(json.dumps({"objective": {"sense": "maximize", "expression": "v x"},
                                                          "evidence_links": ["https://example.org/survey"]}))
    library.write_cards(tmp_path / "lib")
    shown = site.summary(entry, "milp")
    assert shown["definition"] == {"url": "https://doi.org/10.1/prepack", "title": "The prepack optimization problem",
                                   "authors": answer["citation"]["authors"], "year": 2016, "relation": "same_authors",
                                   "citation": "Fischetti et al. (2016)",
                                   "relation_label": definition.RELATIONS["same_authors"]}
    assert shown["formulation"]["sources"] == ["https://doi.org/10.1/prepack", "https://example.org/survey"]
    assert ("- Defined by: Fischetti et al. (2016), [The prepack optimization problem](https://doi.org/10.1/prepack). "
            + definition.RELATIONS["same_authors"]) in (entry / "README.md").read_text()
    task = definition.record({"source": "task"})
    (entry / "metadata.json").write_text(json.dumps({**meta, "definition": task}))
    assert site.summary(entry, "milp")["definition"]["relation_label"] == definition.RELATIONS["task"]
    (entry / "metadata.json").write_text(json.dumps(meta))
    assert site.summary(entry, "milp")["definition"] is None


def test_generate_writes_data_and_models_and_checks_settings(tmp_path, monkeypatch):
    make = load_make()
    make_entry(tmp_path / "lib" / "milp")
    monkeypatch.setattr(make, "LIBRARY", tmp_path / "lib")
    written = make.generate("knapsack", [1, 2], tmp_path / "out", ["tightness=0.3"], "both", scale=1.2)
    assert [path.name for path in written] == ["seed_1", "seed_2"]
    data = json.loads((written[0] / "data.json").read_text())
    assert len(data["weights"]) == 12 and data["capacity"] == int(sum(data["weights"]) * 0.3)
    assert (written[0] / "model.mps").read_text().count("take_") >= 12
    assert json.loads((written[1] / "instance.json").read_text())["profile"] == {"items": 12, "tightness": 0.3}
    again = make.generate("knapsack", [1], tmp_path / "again", ["items=12", "tightness=0.3"], "data")
    assert (again[0] / "data.json").read_text() == (written[0] / "data.json").read_text()
    assert not (again[0] / "model.mps").exists()
    for bad in (["items=2"], ["tightness=2"], ["items=1.5"], ["colour=3"]):
        with pytest.raises(SystemExit):
            make.generate("knapsack", [1], tmp_path / "bad", bad, "data")
    assert make.profile_of(make.entry_dir("knapsack"), [], 64)["items"] == 640  # the scale goes past the maximum
    assert make.seeds_of("1-3,7") == [1, 2, 3, 7]
    assert make.entry_dir("milp/knapsack") == make.entry_dir("knapsack/abc123") == tmp_path / "lib/milp/knapsack/abc123"
    with pytest.raises(SystemExit, match="Name a problem"):
        make.entry_dir(None)
    (tmp_path / "lib/milp/knapsack/abc123/generator.py").write_text(GENERATOR + "\n# changed\n")
    with pytest.raises(SystemExit, match="does not match the hash"):
        make.generate("knapsack", [1], tmp_path / "bad", [], "data")


def test_select_takes_each_tasks_best_evaluated_run(tmp_path, monkeypatch):
    root = tmp_path / "bench"
    root.mkdir()
    tasks = [{"id": "lotsize", "problem_class": "production_and_mining"}, {"id": "air05", "problem_class": "partitioning"}]
    (root / "benchmark.json").write_text(json.dumps({"tasks": ["lotsize", "air05"], "repeats": 2, "arms": {"a": {}, "b": {}}}))
    cards = {("a", "lotsize", 0): {"valid": True, "nontrivial": True, "agree": False, "fidelity": 0.9},
             ("b", "lotsize", 0): {"valid": True, "nontrivial": True, "agree": True, "fidelity": 0.5},
             ("a", "lotsize", 1): {"valid": False, "nontrivial": False, "agree": False},
             ("a", "air05", 0): None, ("b", "air05", 1): {"valid": True, "nontrivial": False, "agree": False}}
    for (arm, task, repeat) in cards:
        run_dir = root / arm / task / f"rep_{repeat}"
        run_dir.mkdir(parents=True)
        (run_dir / "summary.json").write_text("{}")

    def inspect(run_dir):
        arm, task, rep = run_dir.parts[-3:]
        return {"run_dir": str(run_dir), "success": True, "usefulness": "passed", "crosscheck": "agree", "fidelity": 0.7,
                "evaluation": cards[(arm, task, int(rep.split("_")[1]))]}

    monkeypatch.setattr(benchmark, "inspect", inspect)
    chosen = {item["task"]: item for item in library.select([root], tasks)}
    assert chosen["lotsize"]["arm"] == "b" and chosen["lotsize"]["evaluation"]["agree"] is True
    assert chosen["air05"]["arm"] == "a" and chosen["air05"]["evaluation"] is None  # not evaluated beats a disagreement
    assert chosen["lotsize"]["problem_class"] == "production_and_mining"


def test_a_family_whose_newest_version_is_withdrawn_is_not_on_the_website(tmp_path):
    import shutil

    spec = importlib.util.spec_from_file_location("export_library", ROOT / "scripts" / "export_library.py")
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    lib = tmp_path / "library"
    kept = make_entry(lib / "milp")
    withdrawn = make_entry(lib / "milp", family="bins")
    meta = json.loads((withdrawn / "metadata.json").read_text())
    (withdrawn / "metadata.json").write_text(json.dumps({**meta, "withdrawn": {"reason": "cut rows are sampled"}}))
    shutil.copy2(ROOT / "library" / "generate.py", lib / "generate.py")
    shutil.copy2(ROOT / "library" / "collections.json", lib / "collections.json")
    index = exporter.export(lib, tmp_path / "public" / "library")
    assert [item["family"] for item in index["entries"]] == ["knapsack"] and index["collections"][0]["count"] == 1
    assert not (tmp_path / "public" / "library" / "milp" / "bins").exists() and kept.is_dir()
    catalog = library.write_cards(lib / "milp").read_text()
    assert "| [bins](bins/abc123/README.md) | 0-1 knapsack | Packing, cutting and knapsack | withdrawn |" in catalog


def test_the_website_export_lists_newest_entries_and_bundles_runnable_downloads(tmp_path):
    import shutil
    import subprocess
    import sys
    import zipfile

    spec = importlib.util.spec_from_file_location("export_library", ROOT / "scripts" / "export_library.py")
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    lib = tmp_path / "library"
    entry = make_entry(lib / "milp")
    sha = json.loads((entry / "metadata.json").read_text())["generator_sha256"]
    (entry / "scale.json").write_text(json.dumps({"generator_sha256": sha, "parameters": ["items"], "seeds": [1], "steps": [
        {"factor": 1, "set": {"items": 10}, "variables": 10, "constraints": 1, "nonzeros": 10,
         "pattern": {"rows": 1, "columns": 10, "nonzeros": 10, "gridRows": 1, "gridColumns": 10, "cells": "4" * 10}}]}))
    built = json.loads((entry / "metadata.json").read_text())
    (entry / "metadata.json").write_text(json.dumps({**built, "source_run": "/runs/knapsack"}))
    old = make_entry(lib / "milp", version="old000")
    meta = json.loads((old / "metadata.json").read_text())
    (old / "metadata.json").write_text(json.dumps({**meta, "created_utc": "2020-01-01T00:00:00+00:00"}))
    shutil.copy2(ROOT / "library" / "generate.py", lib / "generate.py")
    shutil.copy2(ROOT / "library" / "collections.json", lib / "collections.json")
    index = exporter.export(lib, tmp_path / "public" / "library")
    # Every collection of the registry, the ones without entries too, with its form, files and number of problems.
    registry = json.loads((ROOT / "library" / "collections.json").read_text())["collections"]
    assert index["collections"] == [{**item, "count": int(item["id"] == "milp")} for item in registry]
    shown = index["entries"][0]
    assert shown["version"] == "abc123" and shown["problem"] == "Pick items under a capacity."
    assert [p["name"] for p in shown["parameters"]] == ["items", "tightness"] and "presets" not in shown
    assert shown["scale"]["steps"] == [{"factor": 1, "set": {"items": 10}, "variables": 10, "constraints": 1,
                                        "nonzeros": 10, "pattern": True}]
    patterns = json.loads((tmp_path / "public" / shown["files"]["patterns"]).read_text())
    assert patterns["steps"][0]["pattern"]["cells"] == "4" * 10
    archive = tmp_path / "public" / shown["files"]["bundle"]
    with zipfile.ZipFile(archive) as bundle:
        assert sorted(bundle.namelist()) == ["knapsack/generate.py", "knapsack/generator.py", "knapsack/metadata.json",
                                             "knapsack/parameter_schema.json", "knapsack/scale.json"]
        assert "source_run" not in json.loads(bundle.read("knapsack/metadata.json"))  # where it was built stays home
        bundle.extractall(tmp_path / "unzipped")
    folder = tmp_path / "unzipped" / "knapsack"
    done = subprocess.run([sys.executable, "generate.py", "--scale", "3", "--seeds", "3", "--out", "out",
                           "--format", "data"], cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert len(json.loads((folder / "out/knapsack/seed_3/data.json").read_text())["weights"]) == 30
    described = subprocess.run([sys.executable, "generate.py", "--describe"], cwd=folder, capture_output=True, text=True)
    assert described.returncode == 0 and "items" in described.stdout
    assert (tmp_path / "public" / shown["files"]["generator"]).read_text() == GENERATOR


FIELDS = '''DATA_FIELDS = {
    "weights": "weights[i]: weight of item i, in kilograms",
    "values": "values[i]: value of item i, in dollars",
    "capacity": "the knapsack's capacity, in kilograms",
}
SOLUTION_FIELDS = {"take": "take[i]: 1 when item i goes in the knapsack, else 0"}
'''
CHECKER = '''import math

OBJECTIVE_SENSE = "maximize"


def check_solution(data, solution):
    if "feasibility_witness" in data:
        return ["The checker was given the planted solution."]
    take = solution.get("take")
    if not isinstance(take, list) or len(take) != len(data["weights"]):
        return ["take must hold one value per item."]
    issues = [f"Item {i} must be taken (1) or left (0)." for i, value in enumerate(take) if value not in (0, 1)]
    weight = sum(w for w, value in zip(data["weights"], take) if value == 1)
    if weight > data["capacity"]:
        issues.append(f"The items weigh {weight}, over the capacity {data['capacity']}.")
    return issues


def solution_objective(data, solution):
    return math.fsum(v for v, value in zip(data["values"], solution["take"]) if value == 1)


def random_solutions(data, seed, count):
    return [{"take": [0] * len(data["weights"])}]
'''


def set_generator(entry: Path, code: str) -> None:
    """Replace an entry's generator, keeping its metadata's hash in step."""
    (entry / "generator.py").write_text(code)
    meta = json.loads((entry / "metadata.json").read_text())
    (entry / "metadata.json").write_text(json.dumps({**meta, "generator_sha256": hashlib.sha256(code.encode()).hexdigest()}))


def test_the_export_lists_the_fields_of_the_data_and_of_a_solution_read_without_running_the_generator(tmp_path):
    from instance_factory import site

    lib = tmp_path / "library"
    plain = make_entry(lib / "milp")  # no DATA_FIELDS, no SOLUTION_FIELDS, no checker
    shown = site.summary(plain, "milp")
    assert (shown["data_fields"], shown["solution_fields"], shown["checker"]) == ([], [], False)
    # The fields in the dict's order (not sorted), read from the source: a generator that stops on import still exports.
    described = make_entry(lib / "milp", family="bins")
    set_generator(described, 'raise SystemExit("generator code must not run in the export")\n' + FIELDS + GENERATOR)
    shown = site.summary(described, "milp")
    assert shown["data_fields"] == [
        {"name": "weights", "description": "weights[i]: weight of item i, in kilograms"},
        {"name": "values", "description": "values[i]: value of item i, in dollars"},
        {"name": "capacity", "description": "the knapsack's capacity, in kilograms"}]
    assert shown["solution_fields"] == [{"name": "take", "description": "take[i]: 1 when item i goes in the knapsack, else 0"}]
    # A DATA_FIELDS that is not a literal dict gives no fields; SOLUTION_FIELDS missing from the generator comes from
    # the checker, which marks the entry as having one.
    computed = make_entry(lib / "milp", family="cutting")
    set_generator(computed, 'NAMES = ["weights", "values"]\nDATA_FIELDS = {name: name.upper() for name in NAMES}\n'
                            'SOLUTION_FIELDS = dict(take="computed")\n' + GENERATOR)
    (computed / "problem_checker.py").write_text('SOLUTION_FIELDS = {"pattern_count": "pattern_count[p]: rolls cut '
                                                 'with pattern p"}\n' + CHECKER)
    shown = site.summary(computed, "milp")
    assert shown["data_fields"] == [] and shown["checker"] is True
    assert shown["solution_fields"] == [{"name": "pattern_count", "description": "pattern_count[p]: rolls cut with pattern p"}]
    assert site.literal_fields(computed / "missing.py", "DATA_FIELDS") is None
    (computed / "broken.py").write_text("DATA_FIELDS = {\n")
    assert site.literal_fields(computed / "broken.py", "DATA_FIELDS") is None
    (computed / "listed.py").write_text('DATA_FIELDS = ["weights", "values"]\n')
    assert site.literal_fields(computed / "listed.py", "DATA_FIELDS") is None
    # The export carries them into index.json.
    spec = importlib.util.spec_from_file_location("export_library", ROOT / "scripts" / "export_library.py")
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    shutil.copy2(ROOT / "library" / "generate.py", lib / "generate.py")
    shutil.copy2(ROOT / "library" / "collections.json", lib / "collections.json")
    index = exporter.export(lib, tmp_path / "public" / "library")
    found = {item["family"]: item for item in index["entries"]}
    assert [field["name"] for field in found["bins"]["data_fields"]] == ["weights", "values", "capacity"]
    assert found["knapsack"]["data_fields"] == [] and found["cutting"]["checker"] is True


def test_the_download_holds_the_checker_and_generate_checks_a_solution_with_it(tmp_path, monkeypatch, capsys):
    import io
    import subprocess
    import sys
    import zipfile

    from instance_factory import site

    lib = tmp_path / "library"
    entry = make_entry(lib / "milp")
    set_generator(entry, FIELDS + GENERATOR)
    (entry / "problem_checker.py").write_text(CHECKER)
    with zipfile.ZipFile(io.BytesIO(site.bundle(entry, "knapsack", ROOT / "library" / "generate.py"))) as bundle:
        assert sorted(bundle.namelist()) == ["knapsack/generate.py", "knapsack/generator.py", "knapsack/metadata.json",
                                             "knapsack/parameter_schema.json", "knapsack/problem_checker.py"]
        bundle.extractall(tmp_path / "unzipped")
    folder = tmp_path / "unzipped" / "knapsack"
    done = subprocess.run([sys.executable, "generate.py", "--seeds", "1", "--out", "out", "--format", "data"], cwd=folder,
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    seed = folder / "out" / "knapsack" / "seed_1"
    data = json.loads((seed / "data.json").read_text())
    (seed / "data.json").write_text(json.dumps({**data, "feasibility_witness": {"take_0": 1}}))  # hidden from the checker
    light = min(range(len(data["weights"])), key=data["weights"].__getitem__)
    feasible = [int(i == light) for i in range(len(data["weights"]))]
    (folder / "feasible.json").write_text(json.dumps({"take": feasible}))
    (folder / "heavy.json").write_text(json.dumps({"take": [1] * len(data["weights"])}))

    def run(*arguments):
        return subprocess.run([sys.executable, "generate.py", *arguments], cwd=folder, capture_output=True, text=True)

    passed = run("--check", "out/knapsack/seed_1", "feasible.json")
    assert passed.returncode == 0, passed.stderr
    assert passed.stdout.splitlines() == ["Feasible: the solution meets every requirement of knapsack.",
                                          f"Objective (maximize): {float(data['values'][light])!r}"]
    failed = run("--check", "out/knapsack/seed_1/data.json", "heavy.json")  # a seed's folder or its data.json
    assert failed.returncode == 1
    assert failed.stdout.splitlines() == ["Infeasible: the solution breaks 1 requirement of knapsack.",
                                          f"  - The items weigh {sum(data['weights'])}, over the capacity {data['capacity']}."]
    (folder / "broken.json").write_text("{take: [1]")
    broken = run("--check", "out/knapsack/seed_1", "broken.json")
    assert broken.returncode == 1 and "is not valid JSON" in broken.stderr
    assert "No solution at" in run("--check", "out/knapsack/seed_1", "missing.json").stderr
    described = run("--describe")
    assert described.returncode == 0, described.stderr
    for line in ("Data fields (data.json):", f"  {'weights':<24} weights[i]: weight of item i, in kilograms",
                 "Solution fields:", f"  {'take':<24} take[i]: 1 when item i goes in the knapsack, else 0",
                 "Check a solution: python generate.py --check <instance folder> <solution.json>"):
        assert line in described.stdout.splitlines()
    # In the repository, name the problem; an entry without a checker says so.
    make = load_make()
    monkeypatch.setattr(make, "LIBRARY", lib)
    assert make.check("knapsack", seed, folder / "feasible.json") is True
    assert make.check("knapsack", seed, folder / "heavy.json") is False
    assert "Infeasible: the solution breaks 1 requirement" in capsys.readouterr().out
    # Up to 20 violations are listed, then their remaining number.
    large = tmp_path / "large"
    large.mkdir()
    (large / "data.json").write_text(json.dumps({"weights": [1] * 30, "values": [1] * 30, "capacity": 100}))
    (folder / "many.json").write_text(json.dumps({"take": [2] * 30}))
    assert make.check("knapsack", large, folder / "many.json") is False
    out = capsys.readouterr().out
    assert out.count("must be taken (1) or left (0)") == 20 and "  ... and 10 more" in out
    make_entry(lib / "milp", family="bins")
    with pytest.raises(SystemExit, match="bins has no problem checker"):
        make.check("bins", seed, folder / "feasible.json")
    make.describe("knapsack")
    assert "Check a solution: python library/generate.py knapsack --check" in capsys.readouterr().out


def collection(id_, acronym, title, form, model):
    return {"id": id_, "acronym": acronym, "title": title, "form": form,
            "formulation": {"objective": "c^\\top x", "constraints": [{"latex": "A x \\le b"}],
                            "domains": [{"latex": "x \\in \\mathbb{R}^n"}]},
            "files": [{"name": "data.json", "format": "JSON", "anchor": "data-json", "description": "The instance data"},
                      {"name": model[0], "format": model[1], "anchor": model[0].split(".", 1)[1],
                       "description": f"The model in {model[1]} format"}]}


def test_the_export_writes_every_collection_of_the_registry_in_its_order_with_or_without_entries(tmp_path):
    import shutil

    spec = importlib.util.spec_from_file_location("export_library", ROOT / "scripts" / "export_library.py")
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    lib = tmp_path / "library"
    registry = [collection("sdp", "SDP", "Semidefinite programs", "A linear objective over semidefinite matrices.",
                           ("model.dat-s", "SDPA sparse")),
                collection("milp", "MILP", "Mixed-integer linear programs", "A linear objective with integers.",
                           ("model.mps", "MPS")),
                collection("qp", "QP", "Quadratic programs", "A quadratic objective under linear constraints.",
                           ("model.qps", "QPS"))]
    make_entry(lib / "milp")
    make_entry(lib / "milp", family="bins")
    make_entry(lib / "qp", family="portfolio")
    make_entry(lib / "lp", family="transport")  # a folder the registry does not name
    (lib / "collections.json").write_text(json.dumps({"collections": registry}))
    shutil.copy2(ROOT / "library" / "generate.py", lib / "generate.py")
    public = tmp_path / "public"
    index = exporter.export(lib, public / "library")
    # sdp has no folder, and 0 problems; each collection carries its form and the files each seed writes.
    assert index["collections"] == [{**registry[0], "count": 0}, {**registry[1], "count": 2}, {**registry[2], "count": 1}]
    assert [(item["collection"], item["family"]) for item in index["entries"]] == [
        ("milp", "bins"), ("milp", "knapsack"), ("qp", "portfolio")]
    portfolio = index["entries"][2]
    assert portfolio["files"]["bundle"] == "library/qp/portfolio/portfolio.zip" and (public / portfolio["files"]["bundle"]).is_file()
    assert sorted(path.name for path in (public / "library").iterdir()) == ["index.json", "milp", "qp"]
    assert json.loads((public / "library" / "index.json").read_text()) == index


def test_the_registry_defines_each_collection_with_its_problem_form_formulation_and_files(tmp_path):
    from instance_factory import site

    found = {item["id"]: item for item in site.collections()}
    assert list(found) == ["milp", "convex-qp", "nonconvex-qp", "miqp", "qubo", "sdp"]
    assert {key: (item["acronym"], item["title"]) for key, item in found.items()} == {
        "milp": ("MILP", "Mixed-integer linear programming"), "convex-qp": ("Convex QP", "Convex quadratic optimization"),
        "nonconvex-qp": ("Nonconvex QP", "Nonconvex quadratic optimization"),
        "miqp": ("MIQP", "Mixed-integer quadratic programming"),
        "qubo": ("QUBO", "Quadratic unconstrained binary optimization"), "sdp": ("SDP", "Semidefinite optimization")}
    assert {key: [(file["name"], file["format"]) for file in item["files"]] for key, item in found.items()} == {
        "milp": [("data.json", "JSON"), ("model.mps", "MPS")],
        **{key: [("data.json", "JSON"), ("model.qps", "QPS")] for key in ("convex-qp", "nonconvex-qp", "miqp", "qubo")},
        "sdp": [("data.json", "JSON"), ("model.dat-s", "SDPA sparse")]}
    # Each file links to its section of the site's file formats page.
    assert {file["name"]: file["anchor"] for item in found.values() for file in item["files"]} == {
        "data.json": "data-json", "model.mps": "mps", "model.qps": "qps", "model.dat-s": "dat-s"}
    for item in found.values():  # the form is one sentence
        assert item["form"][0].isupper() and item["form"].endswith(".") and ". " not in item["form"]
    assert "convex quadratic objective under linear constraints" in found["convex-qp"]["form"]
    assert "nonconvex (indefinite or concave) quadratic objective" in found["nonconvex-qp"]["form"]
    found["qp"] = found["convex-qp"]
    assert "positive semidefinite matrix variables" in found["sdp"]["form"]
    # The form in mathematical notation: the objective to minimize, the constraints and the domains of the variables.
    formulations = {key: item["formulation"] for key, item in found.items() if key != "qp"}
    assert {key: item["objective"] for key, item in formulations.items()} == {
        "milp": "c^\\top x + c_0", **{key: "\\tfrac{1}{2} x^\\top Q x + c^\\top x + c_0"
                                     for key in ("convex-qp", "nonconvex-qp", "miqp", "qubo")},
        "sdp": "\\sum_{k=1}^{p} \\langle C_k, X_k \\rangle + c^\\top y + c_0"}
    assert {key: item.get("condition") for key, item in formulations.items()} == {
        "milp": None, "convex-qp": "Q = Q^\\top \\succeq 0", "nonconvex-qp": "Q = Q^\\top \\nsucceq 0",
        "miqp": "Q = Q^\\top", "qubo": "Q = Q^\\top", "sdp": None}
    assert {key: [row["latex"] for row in item["domains"]] for key, item in formulations.items()} == {
        "milp": ["x \\in \\mathbb{R}^n", "x_j \\in \\mathbb{Z}"], "convex-qp": ["x \\in \\mathbb{R}^n"],
        "nonconvex-qp": ["x \\in \\mathbb{R}^n"], "miqp": ["x \\in \\mathbb{R}^n", "x_j \\in \\mathbb{Z}"],
        "qubo": ["x \\in \\{0,1\\}^n"], "sdp": ["X_k \\succeq 0", "y \\in \\mathbb{R}^q_{+}"]}
    assert formulations["qubo"]["constraints"] == [] and all(len(item["constraints"]) == 2 for key, item in
                                                             formulations.items() if key not in ("qubo", "sdp"))
    lib = tmp_path / "library"
    lib.mkdir()
    broken_formulation = {**found["qp"]["formulation"], "domains": [{"forall": "j \\in I"}]}
    for broken, message in (([found["milp"], found["milp"]], "twice"), ([{**found["qp"], "form": ""}], "lacks form"),
                            ([{**found["qp"], "formulation": None}], "lacks formulation"),
                            ([{**found["qp"], "formulation": broken_formulation}], "formulation.domains rows with latex"),
                            ([{**found["qp"], "files": [{"name": "model.qps"}]}], "files.format"),
                            ([{**found["qp"], "files": [{**found["qp"]["files"][1], "anchor": ""}]}], "files.anchor"),
                            ([{**found["qp"], "files": [{**found["qp"]["files"][1], "anchor": "QPS format"}]}],
                             "anchor 'QPS format'"),
                            ([{**found["qp"], "id": "Quadratic programs"}], "lower-case")):
        (lib / "collections.json").write_text(json.dumps({"collections": broken}))
        with pytest.raises(ValueError, match=message):
            site.collections(lib)


def test_the_website_index_holds_every_collection_of_the_registry():
    from instance_factory import site

    index = json.loads((ROOT / "web" / "public" / "library" / "index.json").read_text())
    assert [{key: value for key, value in item.items() if key != "count"} for item in index["collections"]] == site.collections()
    for item in index["collections"]:
        assert item["count"] == sum(entry["collection"] == item["id"] for entry in index["entries"])


def test_a_collection_catalog_states_the_problem_form_and_files_of_the_registry(tmp_path):
    import shutil

    lib = tmp_path / "library"
    lib.mkdir()
    shutil.copy2(ROOT / "library" / "collections.json", lib / "collections.json")
    text = library.write_cards(lib / "sdp").read_text()
    flat = " ".join(text.split())
    assert text.startswith("# Semidefinite optimization (SDP)\n")
    assert ("The SDP collection of [OPTLIB](../README.md). Each problem has a linear objective over positive "
            "semidefinite matrix variables under linear constraints.") in flat
    assert "`data.json` (the instance data) and `model.dat-s` (the model in SDPA sparse format:" in flat
    assert "The collection has 0 entries." in text and "| Entry |" not in text and "generate.py" not in text
    make_entry(lib / "milp")
    flat = " ".join(library.write_cards(lib / "milp").read_text().split())
    assert flat.startswith("# Mixed-integer linear programming (MILP) The MILP collection of [OPTLIB]")
    assert "`data.json` (the instance data) and `model.mps` (the model in MPS format)." in flat
    assert "python library/generate.py knapsack --describe" in flat and "| [knapsack](knapsack/abc123/README.md) |" in flat


def test_source_links_take_one_form_and_drop_missing_pages_and_copies():
    from instance_factory import sources

    links = ["https://miplib.zib.de/?instance_details_knap.html", "https://miplib.zib.de/instance_details_gone.html",
             "http://dx.doi.org/10.1007/s12532-020-00194-3",
             "https://link.springer.com/article/10.1007/s12532-020-00194-3?error=cookies_not_supported&code=1",
             "https://link.springer.com/content/pdf/10.1007/s12532-020-00194-3.pdf?error=cookies_not_supported&code=2",
             "https://link.springer.com/article/10.1007/s10951-012-0282-0?error=cookies_not_supported",
             "https://miplib.zib.de/instance_details_knap.html"]
    assert sources.clean(links, {"https://miplib.zib.de/instance_details_gone.html"}) == [
        "https://miplib.zib.de/instance_details_knap.html", "https://doi.org/10.1007/s12532-020-00194-3",
        "https://link.springer.com/article/10.1007/s10951-012-0282-0"]
    # miplib.zib.de sends the page of an instance it does not have to its front page.
    assert sources.missing_miplib_page("https://miplib.zib.de/?instance_details_cutstock.html",
                                       "https://miplib.zib.de/") == "cutstock"
    assert sources.missing_miplib_page("https://miplib.zib.de/instance_details_air05.html",
                                       "https://miplib.zib.de/instance_details_air05.html") is None
    assert sources.missing_miplib_page("https://doi.org/10.1/x", "https://example.org/x") is None
    assert sources.citation({"authors": ["Ross", "Soland"], "year": 1975}) == "Ross and Soland (1975)"
    assert sources.citation({"authors": ["Weng", "Lu", "Ren"], "year": 2001}) == "Weng et al. (2001)"


def test_the_reference_of_a_problem_defined_from_a_source_is_that_source(tmp_path):
    from instance_factory import definition, publish

    entry = make_entry(tmp_path / "lib")
    meta = json.loads((entry / "metadata.json").read_text())
    defined = definition.record({"source": "https://example.org/tardiness.pdf", "relation": "problem_class",
                                 "citation": {"title": "An exact approach to weighted tardiness", "year": 2000,
                                              "authors": ["M. Selim Akturk", "Deniz Ozdemir"]}})
    (entry / "metadata.json").write_text(json.dumps({**meta, "definition": defined}))

    class Asked:
        def call(self, *args, **kwargs):
            raise AssertionError("no model is asked for a paper when the definition names its source")

    publisher = publish.Publisher.__new__(publish.Publisher)
    publisher.entry, publisher.run, publisher.client = entry, tmp_path, Asked()
    assert publisher.step_reference() == "Akturk and Ozdemir (2000)"
    cited = json.loads((entry / "citation.json").read_text())
    assert cited["url"] == "https://example.org/tardiness.pdf" and cited["verified"] == "definition"
    assert "[An exact approach to weighted tardiness](https://example.org/tardiness.pdf).\n" in library.card(entry) + "\n"


def test_a_reference_counts_only_when_crossref_records_the_same_work():
    from instance_factory import sources

    record = {"DOI": "10.1007/BF01580430", "title": ["A branch and bound algorithm for the generalized assignment problem"],
              "author": [{"family": "Ross"}, {"family": "Soland"}], "issued": {"date-parts": [[1975, 12]]},
              "container-title": ["Mathematical Programming"], "volume": "8", "page": "91-103"}
    asked = []

    def fetch(url):
        asked.append(url)
        if url.endswith("10.1007/BF01580430"):
            return json.dumps({"message": record}).encode()
        raise OSError("404")

    proposed = {"authors": ["Ross", "Soland"], "year": 1975, "doi": "https://doi.org/10.1007/BF01580430",
                "title": "A branch-and-bound algorithm for the generalized assignment problem"}
    verified, why = sources.verify(proposed, fetch)
    assert why == "" and verified == {"authors": ["Ross", "Soland"], "year": 1975, "title": record["title"][0],
                                      "venue": "Mathematical Programming 8, 91–103", "doi": "10.1007/BF01580430",
                                      "url": "https://doi.org/10.1007/BF01580430"}
    assert asked == ["https://api.crossref.org/works/10.1007/BF01580430"]
    assert "Crossref has no work" in sources.verify({**proposed, "doi": "10.1007/missing"}, fetch)[1]
    assert "titled" in sources.verify({**proposed, "title": "Generalized assignment by tabu search"}, fetch)[1]
    assert "authors" in sources.verify({**proposed, "authors": ["Martello", "Toth"]}, fetch)[1]
    assert "published in 1975" in sources.verify({**proposed, "year": 1990}, fetch)[1]
    assert "names no DOI" in sources.verify({**proposed, "doi": ""}, fetch)[1]


def test_a_wrong_doi_of_a_work_crossref_records_is_replaced_by_its_doi():
    from instance_factory import sources

    right = {"DOI": "10.1109/TPAMI.2003.1240111", "author": [{"family": "Keuchel"}, {"family": "Schnorr"}],
             "title": ["Binary partitioning, perceptual grouping, and restoration with semidefinite programming"],
             "issued": {"date-parts": [[2003, 11]]}, "container-title": ["IEEE Trans. Pattern Anal. Mach. Intell."],
             "volume": "25", "page": "1364-1379"}
    other = {"DOI": "10.1109/TPAMI.2003.1240113", "title": ["Generating discriminating cartoon faces using interacting snakes"],
             "author": [{"family": "Tominaga"}], "issued": {"date-parts": [[2003, 11]]}}
    near = {"DOI": "10.1007/3-540-45404-7_47", "title": ["Convex relaxations for binary image partitioning and perceptual "
                                                            "grouping"], "author": [{"family": "Keuchel"}], "issued": {"date-parts": [[2001]]}}

    def fetch(url):
        if url.endswith("1240113"):
            return json.dumps({"message": other}).encode()
        if "query.bibliographic=" in url:
            return json.dumps({"message": {"items": [near, right]}}).encode()
        raise OSError("404")

    proposed = {"authors": ["Keuchel", "Schnorr", "Schellewald", "Cremers"], "year": 2003, "doi": "10.1109/TPAMI.2003.1240113",
                "title": "Binary partitioning, perceptual grouping, and restoration with semidefinite programming"}
    verified, why = sources.verify(proposed, fetch)
    assert why == "" and verified["doi"] == "10.1109/TPAMI.2003.1240111" and verified["url"].endswith("1240111")
    assert verified["venue"] == "IEEE Trans. Pattern Anal. Mach. Intell. 25, 1364–1379"
    assert sources.verify({**proposed, "doi": ""}, fetch)[0]["doi"] == "10.1109/TPAMI.2003.1240111"
    # A search that finds no record of the same title, first author and year leaves the DOI's mismatch as the reason.
    verified, why = sources.verify({**proposed, "year": 1990}, fetch)
    assert verified is None and "cartoon faces" in why


def test_a_source_without_a_year_takes_the_year_of_its_published_work_and_a_citation_never_shows_none():
    from instance_factory import sources

    published = {"DOI": "10.1016/j.ejor.2016.08.012", "author": [{"family": "Uchoa"}, {"family": "Pecin"}],
                  "title": ["New benchmark instances for the Capacitated Vehicle Routing Problem"],
                  "issued": {"date-parts": [[2017, 3]]}, "container-title": ["European Journal of Operational Research"],
                  "volume": "257", "page": "845-858"}

    def fetch(url):
        assert "query.bibliographic=" in url
        return json.dumps({"message": {"items": [published]}}).encode()

    copy = {"authors": ["Uchoa", "Pecin", "Pessoa", "Poggi", "Subramanian", "Vidal"], "year": None, "venue": "",
            "title": "New Benchmark Instances for the Capacitated Vehicle Routing Problem",
            "url": "https://optimization-online.org/wp-content/uploads/2014/10/4597.pdf"}
    dated = sources.dated(copy, fetch)
    assert dated["year"] == 2017 and dated["doi"] == "10.1016/j.ejor.2016.08.012" and dated["url"] == copy["url"]
    assert dated["venue"] == "European Journal of Operational Research 257, 845–858"
    assert sources.citation(dated) == "Uchoa et al. (2017)"
    # A work Crossref does not record keeps its names alone.
    unknown = {**copy, "title": "Benchmark page of the X instances"}
    assert sources.dated(unknown, fetch) == unknown and sources.citation(unknown) == "Uchoa et al."


def test_the_export_cites_the_entry_paper_and_lists_curated_sources(tmp_path):
    spec = importlib.util.spec_from_file_location("export_library", ROOT / "scripts" / "export_library.py")
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    lib = tmp_path / "library"
    entry = make_entry(lib / "milp")
    (entry / "specification.json").write_text(json.dumps({
        "formulation_summary": "Pick items under a capacity.",
        "evidence_links": ["https://miplib.zib.de/?instance_details_gone.html", "https://example.org/knapsack"]}))
    reference = {"authors": ["Kellerer", "Pferschy", "Pisinger"], "year": 2004, "title": "Knapsack problems",
                 "venue": "Springer", "doi": "10.1007/978-3-540-24777-7", "url": "https://doi.org/10.1007/978-3-540-24777-7"}
    (entry / "citation.json").write_text(json.dumps(reference))
    (lib / "milp" / "sources.json").write_text(json.dumps({"unresolved": ["https://miplib.zib.de/instance_details_gone.html"]}))
    (lib / "generate.py").write_text((ROOT / "library" / "generate.py").read_text())
    (lib / "collections.json").write_text((ROOT / "library" / "collections.json").read_text())
    shown = exporter.export(lib, tmp_path / "public" / "library")["entries"][0]
    assert shown["reference"] == {"citation": "Kellerer et al. (2004)",
                                  **{key: reference[key] for key in ("authors", "year", "title", "venue", "url")}}
    assert shown["formulation"]["sources"] == [reference["url"], "https://example.org/knapsack"]
    (lib / "milp" / "sources.json").write_text(json.dumps({"sources": {"knapsack": ["https://doi.org/10.1/x"]}}))
    shown = exporter.export(lib, tmp_path / "public" / "library")["entries"][0]
    assert shown["formulation"]["sources"] == ["https://doi.org/10.1/x"]


class ScriptedClient:
    """Answers describe calls in order and keeps the prompts it was sent."""

    def __init__(self, answers):
        self.answers, self.prompts, self.model = list(answers), [], "m"

    def call(self, stage, system, prompt, max_tokens=None, thinking=False):
        self.prompts.append(prompt)
        return self.answers.pop(0)


def built_knapsack(entry: Path, tmp_path: Path) -> None:
    """The accepted run of an entry: one validation instance with its model snapshot."""
    instance = tmp_path / "run" / "instances" / "seed_1"
    instance.mkdir(parents=True)
    (instance / "model_structure.json").write_text(json.dumps({
        "sense": "maximize", "variables": [{"name": f"take_{i}", "type": "BINARY"} for i in range(10)],
        "rows": [{"name": "capacity"}]}))
    sha = json.loads((entry / "metadata.json").read_text())["generator_sha256"]
    (entry / "summary.json").write_text(json.dumps({"instances": [
        {"directory": str(instance), "manifest": {"generator_sha256": sha}}]}))


def test_the_described_formulation_must_match_the_built_model(tmp_path):
    from instance_factory import formulation

    entry = make_entry(tmp_path / "lib" / "milp")
    built_knapsack(entry, tmp_path)
    (entry / "specification.json").write_text(json.dumps({"formulation_summary": "Pick items under a capacity.",
                                                          "evidence_links": ["https://example.org/knapsack"]}))
    answer = {"title": "0-1 knapsack", "summary": "Choose items of most value that fit one capacity.",
              "formulation_summary": "Choose items of most value whose weight fits the capacity.",
              "objective": {"sense": "maximize", "expression": "sum_i v_i * take_i"},
              "variables": [{"name": "take", "indices": ["i"], "type": "binary", "description": "item i is taken"}],
              "constraints": [{"name": "capacity", "indices": [], "expression": "sum_i w_i * take_i <= C"}],
              "data_recipe": ["Draw n = items weights w_i in 1..20.", "Set C = tightness * sum_i w_i."],
              "changes": ["Values are weights plus 0..5."]}
    wrong = {**answer, "variables": [{"name": "x", "indices": ["i"], "type": "continuous", "description": "share"}]}
    client = ScriptedClient([wrong, answer])
    result = formulation.describe(entry, client)
    assert len(client.prompts) == 2 and "take_*: 10 (10 binary)" in client.prompts[0]
    assert "variable family x (continuous) has no variables" in client.prompts[1]
    assert "take_* (10)" in client.prompts[1]
    assert result["data_recipe"] == "1. Draw n = items weights w_i in 1..20. 2. Set C = tightness * sum_i w_i."
    assert formulation.current(entry)["changes"] == ["Values are weights plus 0..5."]
    card = library.card(entry).splitlines()
    assert card[0] == "# 0-1 knapsack" and card[2] == "Choose items of most value that fit one capacity."

    spec = importlib.util.spec_from_file_location("export_library", ROOT / "scripts" / "export_library.py")
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    shown = exporter.summary(entry, "milp")
    assert shown["problem"] == answer["formulation_summary"] and shown["summary"] == answer["summary"]
    assert shown["title"] == "0-1 knapsack"
    assert shown["formulation"]["variables"] == [{"name": "take", "indices": ["i"], "type": "binary",
                                                  "description": "item i is taken"}]
    assert shown["formulation"]["sources"] == ["https://example.org/knapsack"]

    meta = json.loads((entry / "metadata.json").read_text())
    (entry / "metadata.json").write_text(json.dumps({**meta, "generator_sha256": "changed"}))
    assert formulation.current(entry) is None and exporter.summary(entry, "milp")["problem"] == "Pick items under a capacity."


def test_a_description_that_never_matches_is_not_written(tmp_path):
    from instance_factory import formulation

    entry = make_entry(tmp_path / "lib" / "milp")
    built_knapsack(entry, tmp_path)
    loose = {"formulation_summary": "Knapsack.", "objective": {"sense": "maximize", "expression": "sum_i v_i * take_i"},
             "variables": [{"name": "take", "indices": ["i"], "type": "binary", "description": "taken"}],
             "constraints": [{"name": "budget", "indices": [], "expression": "sum_i w_i * take_i <= C",
                              "optional": True}], "data_recipe": "1. Draw weights."}
    with pytest.raises(ValueError, match="rows of the built model belong to no declared constraint family: capacity_"):
        formulation.describe(entry, ScriptedClient([loose] * 3))
    assert not (entry / "formulation.json").exists()


def test_scale_steps_grow_every_size_parameter_inside_its_range_and_record_built_sizes(tmp_path, monkeypatch):
    from instance_factory import compute, scale

    steps = scale.ladder(SCHEMA)
    # From the declared minimum (4) up to the declared maximum (80), then past it, marked, up to --scale 1024.
    assert [(step["factor"], step["set"]["items"]) for step in steps if not step.get("past_maxima")] == [
        (0.125, 4), (0.5, 5), (0.75, 8), (1, 10), (1.5, 15), (2, 20), (3, 30), (4, 40), (6, 60), (8, 80)]
    assert [step["set"]["items"] for step in steps if step.get("past_maxima")][:3] == [120, 160, 240]
    assert steps[-1] == {"factor": 1024, "set": {"items": 10240}, "past_maxima": True}
    make = load_make()
    assert make.scaled(SCHEMA[0], 64) == 640 and make.scaled(SCHEMA[0], 0.01) == 4
    entry = make_entry(tmp_path / "lib" / "milp")
    assert make.profile_of(entry, ["tightness=0.3"], 2) == {"items": 20, "tightness": 0.3}
    # --set takes a size parameter past its declared maximum, as --scale does; other parameters stay in range.
    assert make.profile_of(entry, ["items=500"])["items"] == 500
    with pytest.raises(SystemExit, match="tightness must lie in its validated range"):
        make.profile_of(entry, ["tightness=2"])
    with pytest.raises(SystemExit, match="items must be at least 4"):
        make.profile_of(entry, ["items=2"])

    monkeypatch.setattr(compute, "sandbox_script", lambda run, config: None)
    monkeypatch.setattr(scale, "SEEDS", (1,))
    monkeypatch.setattr(scale, "MAX_VARIABLES", 30)
    result = scale.measure_entry(entry, tmp_path / "scale")
    assert [(step["factor"], step["variables"], step["constraints"]) for step in result["steps"]] == [
        (0.125, 4, 1), (0.5, 5, 1), (0.75, 8, 1), (1, 10, 1), (1.5, 15, 1), (2, 20, 1), (3, 30, 1), (4, 40, 1)]
    assert result["stopped"] == "factor 4 passed 30 variables"
    assert scale.current(entry)["parameters"] == ["items"]
    assert "| 4 | `items=40` | 40 | 1 |" in library.card(entry)


def test_the_typeset_formulation_parses_and_names_the_described_families(tmp_path):
    from instance_factory import formulation

    entry = make_entry(tmp_path / "lib" / "milp")
    built_knapsack(entry, tmp_path)
    instance = Path(json.loads((entry / "summary.json").read_text())["instances"][0]["directory"])
    (instance / "data.json").write_text(json.dumps({"weights": [3], "values": [4], "capacity": 2}))
    sha = json.loads((entry / "metadata.json").read_text())["generator_sha256"]
    (entry / "formulation.json").write_text(json.dumps({
        "generator_sha256": sha, "formulation_summary": "Knapsack.", "objective": {"sense": "maximize", "expression": "sum_i v_i * take_i"},
        "variables": [{"name": "take", "indices": ["i"], "type": "binary", "description": "taken"}],
        "constraints": [{"name": "capacity", "indices": [], "expression": "sum_i w_i * take_i <= C", "optional": False}],
        "data_recipe": "1. Draw weights.", "changes": []}))
    good = {"objective": r"\sum_{i \in I} v_{i} x_{i}",
            "variables": [{"name": "take", "symbol": r"x_{i}", "domain": r"x_{i} \in \{0,1\}", "forall": r"i \in I"}],
            "constraints": [{"name": "capacity", "rows": [r"\sum_{i \in I} w_{i} x_{i} \le C"], "forall": "",
                             "condition": ""}],
            "symbols": [{"symbol": "I", "meaning": "items", "field": "weights"},
                        {"symbol": "v_{i}", "meaning": "value of item i", "field": "values"},
                        {"symbol": "w_{i}", "meaning": "weight of item i", "field": "weights"},
                        {"symbol": "C", "meaning": "capacity", "field": "capacity"}]}
    unescaped = {**good, "objective": "\text{value}", "constraints": [{**good["constraints"][0], "rows": [r"\badmacro"]}]}
    renamed = {**good, "variables": [{**good["variables"][0], "name": "x"}]}
    words = {**good, "objective": r"\sum_{i \in I} \mathit{value}_{i} x_{i} + u_{i} + x^{0}",
             "symbols": good["symbols"][:3] + [{"symbol": "C", "meaning": "capacity", "field": "cap"},
                                               {"symbol": "x^{0}", "meaning": "start", "field": ""}]}
    good = {**good, "symbols": good["symbols"] + [{"symbol": "x_{i}", "meaning": "taken", "field": ""}]}
    parse = lambda strings: ["Undefined control sequence: \\badmacro" if "badmacro" in text else None for text in strings]
    client = ScriptedClient([unescaped, renamed, words, good])
    result = formulation.typeset(entry, client, parse=parse, attempts=4)
    assert "DATA FIELDS: [\"capacity\", \"values\", \"weights\"]" in client.prompts[0]
    assert "holds a control character" in client.prompts[1] and "KaTeX cannot parse '\\\\badmacro'" in client.prompts[1]
    assert "variables must list exactly the families take" in client.prompts[2]
    assert "writes value as words" in client.prompts[3] and "the formulas use u without an entry in symbols" in client.prompts[3]
    assert "the field 'cap' of 'C' is not a key of the instance data" in client.prompts[3]
    assert "the sets and parameters x^{0} use the letter of a decision variable (x)" in client.prompts[3]
    assert result["latex"]["constraints"]["capacity"] == {"rows": [good["constraints"][0]["rows"][0]], "forall": "",
                                                          "condition": ""}
    assert result["latex"]["symbols"][1] == {"symbol": "v_{i}", "meaning": "value of item i", "field": "values"}
    spec = importlib.util.spec_from_file_location("export_library", ROOT / "scripts" / "export_library.py")
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    shown = exporter.summary(entry, "milp")["formulation"]
    assert shown["objective"]["latex"] == good["objective"]
    assert shown["variables"][0]["domain"] == r"x_{i} \in \{0,1\}"
    assert shown["constraints"][0]["rows"] == good["constraints"][0]["rows"]
    assert shown["symbols"] == good["symbols"][:4]


def test_typeset_names_and_words_must_not_be_bare_letters():
    from instance_factory import formulation

    assert formulation.bare_words(r"\sum_{j \in J} demand_j \cdot z_j + v_{var(i)} + x_{ij} + y_{ikl}") == ["demand", "var"]
    assert formulation.bare_words(r"\mathit{home\_requirement}_{t} \le \max_{i} c_i \text{ when it holds}") == []
    record = {"variables": [{"name": "x"}], "constraints": [{"name": "cap"}]}
    answer = {"objective": r"\sum_{j} demand_j x_j",
              "variables": [{"name": "x", "symbol": "x_{j}", "domain": r"x_{j} \in \{0,1\}", "forall": r"j \in J"}],
              "constraints": [{"name": "cap", "rows": [r"\sum_{j} w_j x_j \le C"], "forall": "", "condition": ""}],
              "symbols": [{"symbol": "J", "meaning": "jobs", "field": ""}, {"symbol": "w_j", "meaning": "weight", "field": ""}]}
    found = formulation.latex_problems(answer, record, lambda strings: [None] * len(strings))
    assert len(found) == 1 and "leaves demand as bare letters" in found[0]


def test_a_condition_keeps_its_formulas_between_dollar_signs():
    from instance_factory import formulation

    record = {"variables": [{"name": "x"}], "constraints": [{"name": "cap"}]}

    def answer(condition):
        return {"objective": r"\sum_{j} c_j x_j",
                "variables": [{"name": "x", "symbol": "x_{j}", "domain": r"x_{j} \in \{0,1\}", "forall": r"j \in J"}],
                "constraints": [{"name": "cap", "rows": [r"\sum_{j} w_j x_j \le C"], "forall": "", "condition": condition}],
                "symbols": [{"symbol": "c_j", "meaning": "cost", "field": ""}, {"symbol": "w_j", "meaning": "weight", "field": ""},
                            {"symbol": "J_i", "meaning": "set", "field": ""}, {"symbol": "d_j", "meaning": "demand", "field": ""}]}

    parse = lambda strings: ["Undefined control sequence" if "\\bad" in text else None for text in strings]
    check = lambda condition: formulation.latex_problems(answer(condition), record, parse)
    assert check("when break_constraints is true") == []
    assert check(r"for an empty $J_i$ the row reads $w_i \le 0$") == []
    assert "writes LaTeX outside" in check(r"if J_i is nonempty, or w_i \le 0")[0]
    assert "unmatched $" in check(r"when $J_i is empty")[0]
    assert "KaTeX cannot parse" in check(r"when $\bad$")[0]
    assert "leaves demand as bare letters" in check(r"when $demand_j > 0$")[0]
    assert "the formulas use u without an entry in symbols" in check(r"when $u_j > 0$")[0]


def test_a_size_formula_must_give_the_built_sizes(tmp_path):
    from instance_factory import scale, sizes

    entry = make_entry(tmp_path / "lib" / "milp")
    sha = json.loads((entry / "metadata.json").read_text())["generator_sha256"]
    steps = [{"factor": factor, "set": {"items": items}, "variables": 100 * items, "constraints": 1}
             for factor, items in ((0.5, 5), (1, 10), (2, 20), (8, 80))]
    (entry / "scale.json").write_text(json.dumps({"generator_sha256": sha, "parameters": ["items"], "seeds": [1, 2],
                                                  "steps": steps}))
    client = ScriptedClient([{"variables": "items * 200", "constraints": "1"},
                             {"variables": "100 * items", "constraints": "__import__('os')"},
                             {"variables": "100 * items if tightness < 1 else 0", "constraints": "1", "notes": "100 per item"}])
    result = sizes.write_formula(entry, client)
    assert "variables misses the built sizes by more than 10% (and more than 100): factor" in client.prompts[1]
    assert "uses Call, which a size expression does not allow" in client.prompts[2]
    assert "BUILT SIZES" in client.prompts[0] and '"factor": 8' in client.prompts[0]
    assert result["max_error"] == {"variables": 0.0, "constraints": 0.0}
    assert sizes.count(result["trees"]["variables"], {"items": 12345, "tightness": 0.5}) == 1234500
    assert scale.current(entry)["formula"]["constraints"] == "1"
    spec = importlib.util.spec_from_file_location("export_library", ROOT / "scripts" / "export_library.py")
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    shown = exporter.summary(entry, "milp")["scale"]["formula"]
    assert shown["variables"] == "100 * items if tightness < 1 else 0" and shown["trees"] == result["trees"]
    assert shown["max_error"] == result["max_error"]

    # With the nonzeros the ladder counted, the formula counts them too, within 15%.
    ladder = json.loads((entry / "scale.json").read_text())
    ladder["steps"] = [{**step, "nonzeros": 2 * step["variables"]} for step in ladder["steps"]]
    (entry / "scale.json").write_text(json.dumps(ladder))
    client = ScriptedClient([{"variables": "100 * items", "constraints": "1", "nonzeros": "100 * items"},
                             {"variables": "100 * items", "constraints": "1", "nonzeros": "200 * items + 100"}])
    result = sizes.write_formula(entry, client)
    assert "nonzeros misses the built sizes by more than 15% (and more than 100)" in client.prompts[1]
    assert result["nonzeros"] == "200 * items + 100" and result["max_error"]["nonzeros"] == 0.1
    assert '"nonzeros": 16000' in client.prompts[0]
    # A difference of at most 100 passes on a small step.
    assert sizes.problems({"variables": "100 * items + 90", "constraints": "1"}, SCHEMA, ladder["steps"])[0] == []


def test_a_data_revision_keeps_the_model_and_grounds_every_rule():
    from instance_factory import datarules

    revised = GENERATOR.replace("rng.randint(1, 20)", "rng.randint(5, 40)")
    sources = "Item weights are drawn uniformly from the integers between 5 and 40 in all test instances."
    good = {"python_code": revised, "parameter_defaults": {"items": 20}, "data_rules": [
        {"field": "weights", "rule": "uniform integers in [5, 40]", "basis": "source",
         "evidence": '"Item weights are drawn uniformly from the integers between 5 and 40" https://example.org/paper'},
        {"field": "values", "rule": "weight plus 0..5", "basis": "assumed", "evidence": "the sources give no values"}]}
    assert datarules.problems(good, GENERATOR, SCHEMA, sources, original=False) == []
    model_changed = {**good, "python_code": revised.replace("<= data[\"capacity\"]", "<= 2 * data[\"capacity\"]")}
    assert "build_model must stay as it is" in datarules.problems(model_changed, GENERATOR, SCHEMA, sources, False)[0]
    swapped = {**good, "data_rules": [{**good["data_rules"][0], "evidence": '"between 5 and 40 in all test instances ... '
                                                                          'Item weights are drawn uniformly" x'}]}
    assert "each in the retrieved sources, but in another order" in datarules.problems(swapped, GENERATOR, SCHEMA, sources,
                                                                                     False)[0]
    misquoted = {**good, "data_rules": [{**good["data_rules"][0], "evidence": '"Weights are drawn from a normal law with mean 20" x'}]}
    assert "not in the retrieved sources word for word" in datarules.problems(misquoted, GENERATOR, SCHEMA, sources, False)[0]
    fitted = {**good, "data_rules": [{**good["data_rules"][1], "basis": "fitted", "evidence": "matrix median 12"}]}
    assert "this task has no original instance to fit" in datarules.problems(fitted, GENERATOR, SCHEMA, sources, False)[0]
    assert datarules.problems(fitted, GENERATOR, SCHEMA, sources, True) == []
    escaped = {**good, "data_rules": [{**good["data_rules"][0], "evidence": '"Item weights are drawn\\nuniformly from the '
                                                                          'integers between 5 and 40" x'}]}
    assert datarules.problems(escaped, GENERATOR, SCHEMA, sources, False) == []
    sized = {**good, "data_rules": good["data_rules"] + [
        {"field": "n", "rule": "the parameter items", "basis": "parameter", "evidence": "items, no draw"}]}
    assert datarules.problems(sized, GENERATOR, SCHEMA, sources, False) == []
    unnamed = {**good, "data_rules": [{**sized["data_rules"][2], "rule": "a count", "evidence": "the size"}]}
    assert "names no parameter of the schema" in datarules.problems(unnamed, GENERATOR, SCHEMA, sources, False)[0]
    derived = {**good, "data_rules": good["data_rules"] + [
        {"field": "total_weight", "rule": "the sum of weights", "basis": "parameter", "evidence": "weights, no draw"}]}
    assert datarules.problems(derived, GENERATOR, SCHEMA, sources, False) == []  # computed from another data field
    outside = {**good, "parameter_defaults": {"items": 500}}
    assert "leaves its declared range 4–80" in datarules.problems(outside, GENERATOR, SCHEMA, sources, False)[0]


def test_the_default_search_keeps_the_smallest_slow_setting_and_rewrites_the_defaults(tmp_path, monkeypatch):
    from instance_factory import defaults, scale

    entry = make_entry(tmp_path / "lib" / "milp")
    assert defaults.candidate_problems({"items": 6, "tightness": 0.3}, SCHEMA, GENERATOR) == []
    assert defaults.candidate_problems({"items": 6.5, "tightness": 2, "size": 1}, SCHEMA, GENERATOR) == [
        "items must be an integer", "tightness=2 leaves its declared range 0.1–0.9", "size is not a parameter"]
    assert defaults._without_default_notes("Number of arcs; default 1250. The total stays small.") == \
        "Number of arcs. The total stays small."
    # One real probe: generated and built in a subprocess (no sandbox here), then solved on one thread.
    run = defaults._probe(entry, {"items": 6}, 1, tmp_path, [], "scip", 10)
    assert (run["variables"], run["constraints"], run["status"]) == (6, 1, "optimal")

    ladder = scale.ladder(SCHEMA)
    sha = json.loads((entry / "metadata.json").read_text())["generator_sha256"]
    (entry / "scale.json").write_text(json.dumps({"generator_sha256": sha, "steps": ladder,
                                                  "formula": {"variables": "items", "constraints": "1"}}))
    assert scale.current(entry) is not None

    class Agent:
        model = "m"
        prompts = []
        answers = iter([{"candidates": [{"set": {"items": 10}, "rationale": "the defaults again"}]},
                        {"candidates": [{"set": {"items": 6, "tightness": 0.2}, "rationale": "tight"},
                                        {"set": {"items": 40}, "rationale": "larger"}]}])

        def call(self, stage, system, prompt, thinking=False):
            self.prompts.append(prompt)
            return next(self.answers)

    def measure(entry, candidates, work, *, solver, limit, workers):
        results = []
        for candidate in candidates:
            values = defaults.profile(SCHEMA, candidate["set"])
            seconds = 40.0 if values["tightness"] == 0.2 else 2.0
            results.append(defaults.summarize(candidate, [
                {"seed": seed, "variables": values["items"], "constraints": 1, "status": "optimal", "seconds": seconds}
                for seed in defaults.SEEDS], limit))
        return results

    monkeypatch.setattr(defaults, "measure", measure)
    agent = Agent()
    record = defaults.search_entry(entry, agent, tmp_path / "defaults")
    assert "repeats a measured setting" in agent.prompts[1]
    assert record["chosen"] == {"set": {"items": 6, "tightness": 0.2}, "variables": 6, "constraints": 1,
                                "median_seconds": 40.0, "seconds": [40.0, 40.0, 40.0], "slow": True}
    assert record["previous"] == {"items": 10, "tightness": 0.5} and len(record["candidates"]) == 3
    assert [item["default"] for item in json.loads((entry / "parameter_schema.json").read_text())] == [6, 0.2]
    assert [item["default"] for item in json.loads((entry / "metadata.json").read_text())["parameter_schema"]] == [6, 0.2]
    assert defaults.current(entry) == record
    assert ("does not solve within 10 s: 6 variables, and the median solve over 3 seeds takes 40 s."
            in library.card(entry))
    # The ladder was measured from the old defaults: it is no longer the entry's, but its size formula carries over.
    assert scale.current(entry) is None and scale.earlier_formula(entry)["variables"] == "items"
    slow_but_unsolved = {"set": {"items": 4}, "variables": 4, "median_seconds": 120.0}
    solved_slow = {"set": {"items": 30}, "variables": 30, "median_seconds": 50.0}
    quick = {"set": {"items": 5}, "variables": 5, "median_seconds": 3.0}
    assert defaults.choose([slow_but_unsolved, solved_slow, quick], 120) == solved_slow
    assert defaults.choose([slow_but_unsolved, quick], 120) == slow_but_unsolved
    assert defaults.choose([quick, {**quick, "variables": 9, "median_seconds": 7.0}], 120)["variables"] == 9
    # Without a slow setting the current defaults (round 0) stay unless another takes twice as long.
    current = {**quick, "round": 0}
    assert defaults.choose([current, {**quick, "variables": 9, "median_seconds": 4.0}], 120) == current
    assert defaults.choose([current, {**quick, "variables": 9, "median_seconds": 6.0}], 120)["variables"] == 9
    # Unsolved defaults stay when every slow setting is unsolved: a smaller unsolved setting is no harder.
    unsolved_defaults = {"set": {}, "variables": 3102, "median_seconds": 120.0, "round": 0}
    smaller_unsolved = {"set": {"machines": 1}, "variables": 1109, "median_seconds": 120.0, "round": 1}
    assert defaults.choose([unsolved_defaults, smaller_unsolved], 120) == unsolved_defaults
    assert defaults.choose([unsolved_defaults, smaller_unsolved, solved_slow], 120) == solved_slow
    # Size alone does not make a default: a slow setting past the cap is ruled out.
    large_slow = {"set": {"items": 80}, "variables": 50_000, "median_seconds": 30.0}
    assert defaults.choose([quick, large_slow], 120, cap=10_000) == quick


def test_settings_proposed_again_are_not_measured_twice_and_never_fail_the_search(tmp_path):
    from instance_factory import defaults

    entry = make_entry(tmp_path / "lib" / "milp")
    measured = [{"set": {}, "round": 0, "variables": 10, "median_seconds": 2.0}]

    class Agent:
        model = "m"

        def call(self, stage, system, prompt, thinking=False):
            return {"candidates": [{"set": {"items": 10}, "rationale": "the defaults again"}]}

    assert defaults.propose(entry, Agent(), measured, 1, solver="scip", limit=10, quick=5, cap=1000) == []

    class Nothing(Agent):
        def call(self, stage, system, prompt, thinking=False):
            return {"candidates": [], "notes": ["Every parameter is fixed: the measured defaults are the only setting."]}

    assert defaults.propose(entry, Nothing(), measured, 1, solver="scip", limit=10, quick=5, cap=1000) == []


def test_an_imprecise_sdp_solve_counts_its_own_time_and_an_unfinished_one_the_limit():
    from instance_factory import defaults

    runs = [{"seed": seed, "variables": 10282, "constraints": 8463, "status": status, "seconds": seconds}
            for seed, status, seconds in ((1, "imprecise", 33.64), (2, "imprecise", 33.29), (3, "time_limit", 120.0))]
    summary = defaults.summarize({"set": {}, "round": 0}, runs, 120.0)
    assert summary["seconds"] == [33.64, 33.29, 120.0] and summary["median_seconds"] == 33.64 and summary["solved"] == 2


def test_a_revision_that_keeps_the_module_gives_the_entry_its_rules_in_place(tmp_path):
    from instance_factory import datarules

    entry = make_entry(tmp_path / "lib" / "milp")
    run = tmp_path / "run"
    run.mkdir()
    (run / "generator.py").write_text(GENERATOR)
    (run / "summary.json").write_text(json.dumps({"fidelity": {"numbers": {"matrix": None}}}))
    (run / "parameter_schema.json").write_text(json.dumps([{**SCHEMA[0], "default": 12}, SCHEMA[1]]))
    rules = [{"field": "weights", "rule": "uniform integers in [1, 20]", "basis": "assumed", "evidence": "no source"}]
    added = datarules.add(entry, run, {"answer": {"data_rules": rules}}, tmp_path / "lib" / "milp")
    assert added["id"] == "knapsack/abc123" and sorted(path.name for path in (tmp_path / "lib" / "milp" / "knapsack").iterdir()) == ["abc123"]
    meta = json.loads((entry / "metadata.json").read_text())
    assert meta["data_rules"] == rules and meta["data_fidelity"] == {"matrix": None}
    assert json.loads((entry / "parameter_schema.json").read_text())[0]["default"] == 12 == meta["parameter_schema"][0]["default"]


def test_a_revised_module_must_build_at_its_defaults_before_validation(tmp_path, monkeypatch):
    from instance_factory import compute, datarules

    monkeypatch.setattr(compute, "sandbox_script", lambda run, config: None)
    assert datarules.build_problems(GENERATOR, SCHEMA, {"items": 6}, tmp_path) == []
    broken = GENERATOR.replace('"capacity": int(sum(weights) * profile["tightness"])', '"capacity": None')
    found = datarules.build_problems(broken, SCHEMA, {}, tmp_path)
    assert found[0].startswith("the module fails at the defaults with seed 1: ") and "TypeError" in found[0]


def test_a_revision_gets_the_frozen_builder_back_however_the_agent_retyped_it(tmp_path, monkeypatch):
    from instance_factory import compute, datarules

    monkeypatch.setattr(compute, "sandbox_script", lambda run, config: None)
    run = tmp_path / "run"
    (run / "evidence").mkdir(parents=True)
    (run / "evidence" / "index.json").write_text("[]")
    (run / "specification.json").write_text("{}")
    (run / "problem.json").write_text(json.dumps({"title": "knapsack"}))
    (run / "summary.json").write_text(json.dumps({"instances": []}))
    entry = make_entry(tmp_path / "lib" / "milp")
    meta = json.loads((entry / "metadata.json").read_text())
    (entry / "metadata.json").write_text(json.dumps({**meta, "source_run": str(run)}))
    retyped = GENERATOR.replace("rng.randint(1, 20)", "rng.randint(5, 40)").replace(
        'name="capacity"', "name='cap' + 'acity'")
    assert datarules.problems({"python_code": retyped, "data_rules": [{}]}, GENERATOR, SCHEMA, "", False)[0].startswith(
        "build_model must stay as it is")

    class Agent:
        def call(self, stage, system, prompt, thinking=False):
            return {"python_code": retyped, "parameter_defaults": {}, "data_rules": [
                {"field": "weights", "rule": "uniform integers in [5, 40]", "basis": "assumed", "evidence": "no source"}]}

    revision = datarules.revise(entry, Agent(), work=tmp_path / "work")
    code = revision["answer"]["python_code"]
    assert 'name="capacity"' in code and "rng.randint(5, 40)" in code and "'cap' + 'acity'" not in code


def test_kept_data_rules_are_written_for_the_final_code_and_checked_against_it():
    from instance_factory import datarules, generic_prompts

    prompts = {}
    loose = [{"field": "weights", "rule": "uniform integers in [1, 20]", "basis": "source",
              "evidence": "\"weights are drawn uniformly between one and twenty\" https://example.org/paper"}]
    exact = [{"field": "weights", "rule": "one uniform integer in [1, 20] per item", "basis": "assumed",
              "evidence": "no source states the weights"},
             {"field": "capacity", "rule": "floor(tightness * sum of weights)", "basis": "parameter",
              "evidence": "tightness"}]

    class Agent:
        def call(self, stage, system, prompt, **kwargs):
            prompts[stage] = prompt
            if stage == "datarules_knapsack_rules_0":
                return {"data_rules": loose}
            if stage == "datarules_knapsack_rules_1":
                return {"data_rules": exact}
            assert stage == "datarules_knapsack_rules_check_1" and "L0001" in prompt
            return {"issues": [], "approved": True}

    described = datarules.describe(GENERATOR, SCHEMA, {"title": "knapsack"}, [], None, Agent(), stage="datarules_knapsack")
    assert described["data_rules"] == exact
    # The first answer quoted a sentence the retrieved sources lack and never reached the check: its problems went back.
    assert "datarules_knapsack_rules_check_0" not in prompts
    assert "not in the retrieved sources word for word" in prompts["datarules_knapsack_rules_1"]
    assert "draw whose bounds are parameters" in prompts["datarules_knapsack_rules_0"]
    assert generic_prompts.RULE_STEPS in prompts["datarules_knapsack_rules_0"]
    assert "YOUR PREVIOUS ANSWER HAS THESE PROBLEMS" not in prompts["datarules_knapsack_rules_0"]


def test_rules_the_check_rejects_go_back_with_its_findings():
    from instance_factory import datarules

    prompts = {}
    rules = [{"field": "weights", "rule": "uniform integers in [1, 20]", "basis": "assumed", "evidence": "no source"}]

    class Agent:
        def call(self, stage, system, prompt, **kwargs):
            prompts[stage] = prompt
            if "_check_" in stage:
                return {"issues": [{"where": "L0012", "wrong": "capacity: no rule covers it", "required": "a rule per field",
                                    "consequence": "the capacity is undocumented"}], "approved": False}
            return {"data_rules": rules}

    with pytest.raises(ValueError, match="no data rules matched the generator after 2 answers"):
        datarules.describe(GENERATOR, SCHEMA, {"title": "knapsack"}, [], None, Agent(), stage="d", attempts=2)
    assert "capacity: no rule covers it" in prompts["d_rules_1"]
    # The author gets its rules back and changes only those the findings name, so rules that stood stay.
    assert "YOUR PREVIOUS DATA RULES" in prompts["d_rules_1"] and "uniform integers in [1, 20]" in prompts["d_rules_1"]


RULES = [{"field": "weights", "rule": "uniform integers in [1, 20]", "basis": "assumed", "evidence": "no source"},
         {"field": "capacity", "rule": "floor(tightness * sum of weights)", "basis": "parameter", "evidence": "tightness"}]
PATTERN = {"kind": "packing pattern", "genuine": True, "conditions": "the items of a pattern fit the capacity"}
SYNTHETIC = {"level": 2, "reason": "Item weights are drawn at random.", "objects": [], "scenario": False}


@pytest.mark.parametrize("answer, problem", [
    (SYNTHETIC, None),
    ({**SYNTHETIC, "objects": [PATTERN]}, None),
    # An object that is not genuine makes an Imitation, whatever else holds.
    ({**SYNTHETIC, "objects": [{**PATTERN, "genuine": False, "conditions": "random sets of items"}]},
     "level 2 does not follow from objects and scenario, which give level 3"),
    ({**SYNTHETIC, "level": 3, "objects": [{**PATTERN, "genuine": False, "conditions": "random sets of items"}]}, None),
    # A scenario names the rules that build it and the data derived from it.
    ({**SYNTHETIC, "level": 1, "scenario": True, "application_rules": ["weights"], "derived_rules": ["capacity"]}, None),
    ({**SYNTHETIC, "level": 1, "scenario": True}, "a scenario names"),
    ({**SYNTHETIC, "level": 1}, "level 1 does not follow"),
    ({**SYNTHETIC, "objects": [{"kind": "pattern", "genuine": True}]}, "conditions must state, for pattern"),
    ({**SYNTHETIC, "objects": [{"kind": "pattern"}]}, "objects must list"),
    ({**SYNTHETIC, "scenario": "maybe"}, "scenario must be true or false"),
    ({**SYNTHETIC, "reason": "The basis of the weights is a draw."}, "without basis"),
    ({**SYNTHETIC, "level": 4}, "1, 2 or 3"),
])
def test_a_level_follows_from_its_objects_and_its_scenario(answer, problem):
    from instance_factory import levels

    found = levels.problems(answer, RULES)
    assert (found == []) if problem is None else any(problem in item for item in found), found


def test_the_object_check_decides_whether_the_defined_objects_are_genuine(tmp_path):
    from instance_factory import levels

    entry = make_entry(tmp_path / "lib" / "milp")
    assert levels.checked_objects(entry) == []
    (entry / "problem_definition.json").write_text(json.dumps({"objects": [{"kind": "crew pairing"}]}))
    (entry / "summary.json").write_text(json.dumps({"problem_check": {"objects": {"violations": [], "count": 0}}}))
    assert levels.checked_objects(entry) == ["crew pairing"]
    imitation = {**SYNTHETIC, "level": 3, "objects": [{"kind": "pairing", "genuine": False, "conditions": "random legs"}]}
    assert "the independent object check found every pairing genuine" in levels.problems(imitation, RULES, ["crew pairing"])[0]
    assert levels.problems(imitation, RULES) == []
    (entry / "summary.json").write_text(json.dumps({"problem_check": {"objects": {"violations": ["x"], "count": 1}}}))
    assert levels.checked_objects(entry) == []


def test_a_level_reads_a_named_rule_by_the_identifiers_of_its_field():
    from instance_factory import levels

    rules = [{"field": "min_cap1, min_cap2", "rule": "capacities of the plants", "basis": "parameter",
              "evidence": "plant sizes"}, {"field": "plant sizes", "rule": "drawn", "basis": "assumed", "evidence": "x"}]
    answer = {"level": 1, "reason": "Plants are laid out first.", "objects": [], "scenario": True,
              "application_rules": ["plant sizes"], "derived_rules": ["min_cap1 and min_cap2"]}
    assert levels.problems(answer, rules) == []
    assert "a scenario names" in levels.problems({**answer, "derived_rules": ["min_cap3"]}, rules)[0]


def test_a_level_is_read_from_the_checked_data_rules_and_kept_with_its_reason(tmp_path):
    from instance_factory import levels

    entry = make_entry(tmp_path / "lib" / "milp")
    meta = json.loads((entry / "metadata.json").read_text())
    prompts = []

    class Agent:
        def call(self, stage, system, prompt, **kwargs):
            prompts.append(prompt)
            if stage == "publish_level_0_0":
                return {**SYNTHETIC, "level": 1}
            return {**SYNTHETIC, "reason": "Item weights are drawn at random; the capacity is a share of their sum."}

    assert levels.assign(entry, {"title": "knapsack"}, Agent()) is None  # no data rules to read
    (entry / "metadata.json").write_text(json.dumps({**meta, "data_rules": RULES}))
    level = levels.assign(entry, {"title": "knapsack"}, Agent())
    assert level == {"level": 2, "reason": "Item weights are drawn at random; the capacity is a share of their sum."}
    assert "level 1 does not follow" in prompts[1] and "uniform integers in [1, 20]" in prompts[0]
    assert "GENERATE_DATA:\ndef generate_data" in prompts[0]  # the level reads the code that makes the instances
    assert len(prompts) == 3  # the first reading was refused once; the second reading agreed with it


def test_an_entry_is_placed_in_one_class_of_the_list_and_its_page_and_card_name_it(tmp_path):
    entry = make_entry(tmp_path / "lib" / "milp")
    client = ScriptedClient([{"class": "knapsacks"}, {"class": "packing"}])
    assert classes.choose(entry, client) == "packing"
    assert json.loads((entry / "metadata.json").read_text())["problem_class"] == "packing"
    assert "NAMES NO CLASS OF THE LIST" in client.prompts[1] and "- graphs: Graph problems." in client.prompts[0]
    assert "; class: Packing, cutting and knapsack" in library.card(entry)
    assert classes.label("packing_and_knapsack") is None  # a class outside the list is not shown


def test_the_website_names_every_class_as_the_library_does():
    import re

    text = (ROOT / "web" / "lib" / "library.ts").read_text()
    block = text[text.index("const CLASSES"):text.index("};", text.index("const CLASSES"))]
    assert dict(re.findall(r"(\w+):'([^']+)'", block)) == {key: name for key, (name, _) in classes.CLASSES.items()}


def test_a_level_stands_when_two_readings_agree(tmp_path):
    from instance_factory import levels

    entry = make_entry(tmp_path / "lib" / "milp")
    meta = json.loads((entry / "metadata.json").read_text())
    (entry / "metadata.json").write_text(json.dumps({**meta, "data_rules": RULES}))
    scenario = {"level": 1, "reason": "Items are built first.", "objects": [], "scenario": True,
                "application_rules": ["weights"], "derived_rules": ["capacity"]}
    # One reading says Scenario, the next two Synthetic: Synthetic stands.
    assert levels.assign(entry, {"title": "knapsack"}, ScriptedClient([scenario, SYNTHETIC, SYNTHETIC]))["level"] == 2
    # Two readings agree at once: no third is asked.
    client = ScriptedClient([scenario, scenario, SYNTHETIC])
    assert levels.assign(entry, {"title": "knapsack"}, client)["level"] == 1 and len(client.prompts) == 2


def test_a_problem_defined_by_the_task_alone_is_an_imitation_without_a_reading(tmp_path):
    from instance_factory import levels

    entry = make_entry(tmp_path / "lib" / "milp")
    meta = json.loads((entry / "metadata.json").read_text())
    (entry / "metadata.json").write_text(json.dumps({**meta, "data_rules": RULES, "definition": {
        "url": None, "relation": "task", "title": "Knapsack", "authors": [], "year": None}}))
    client = ScriptedClient([SYNTHETIC, SYNTHETIC])
    level = levels.assign(entry, {"title": "knapsack"}, client)
    assert level["level"] == 3 and "its own problem statement" in level["reason"] and client.prompts == []


def test_a_title_and_summary_use_the_symbols_of_the_typeset_formulation(tmp_path):
    from instance_factory import formulation

    entry = make_entry(tmp_path / "lib" / "milp")
    sha = json.loads((entry / "metadata.json").read_text())["generator_sha256"]
    described = {"generator_sha256": sha, "title": "0-1 knapsack", "summary": "Pick items.", "latex": {
        "objective": "\\sum_{i \\in I} v_{i} x_{i}",
        "variables": {"take": {"symbol": "x_{i}", "domain": "x_{i} \\in \\{0,1\\}", "forall": "i \\in I"}},
        "constraints": {"capacity": {"rows": ["\\sum_{i \\in I} w_{i} x_{i} \\le C"], "forall": "", "condition": ""}},
        "symbols": [{"symbol": "I", "meaning": "items", "field": "weights"},
                    {"symbol": "v_{i}", "meaning": "value", "field": "values"},
                    {"symbol": "w_{i}", "meaning": "weight", "field": "weights"},
                    {"symbol": "C", "meaning": "capacity", "field": "capacity"}]}}
    (entry / "formulation.json").write_text(json.dumps(described))
    parse = lambda strings: [None for _ in strings]
    good = {"title": "Binary knapsack",
            "summary": "Choose items $x_{i}$ to maximize $\\sum_{i \\in I} v_{i} x_{i}$ within the capacity $C$."}
    assert formulation.retitle_problems(good, described, parse) == []
    check = lambda **change: formulation.retitle_problems({**good, **change}, described, parse)[0]
    assert "which the formulation does not define" in check(summary="Choose items $y_{i}$.")
    assert "outside $...$" in check(summary="Choose items x_{i}.")
    assert "unmatched $" in check(summary="Choose items $x_{i}.")
    assert "at most 72 characters" in check(title="Knapsack (binary)")
    assert "has 80" in check(title="K" * 80)

    class Agent:
        def call(self, stage, system, prompt, thinking=False):
            return good

    formulation.retitle(entry, Agent(), parse=parse)
    written = json.loads((entry / "formulation.json").read_text())
    assert (written["title"], written["summary"], written["latex"]) == (good["title"], good["summary"], described["latex"])


def accepted_run(run: Path) -> Path:
    """An accepted workflow run of the knapsack generator, as the publish stage finds it."""
    (run / "evidence").mkdir(parents=True)
    (run / "evidence" / "index.json").write_text(json.dumps([{"url": "https://example.org/knapsack", "title": "Knapsack"}]))
    (run / "generator.py").write_text(GENERATOR)
    sha = hashlib.sha256(GENERATOR.encode()).hexdigest()
    (run / "summary.json").write_text(json.dumps({"success": True, "generator_sha256": sha, "instances": []}))
    (run / "parameter_schema.json").write_text(json.dumps(SCHEMA))
    (run / "specification.json").write_text(json.dumps({"formulation_summary": "Pick items under a capacity.",
                                                        "family": "packing_and_knapsack",
                                                        "evidence_links": ["https://example.org/knapsack"]}))
    problem = {"title": "Knapsack description", "description": "Pick items of most value under one capacity."}
    (run / "problem.json").write_text(json.dumps(problem))
    (run / "config.json").write_text(json.dumps({"instance": "custom", "problem": problem, "model": "m",
                                                 "compute": {"backend": "local", "max_cpus": 2}}))
    return run


def test_publishing_runs_each_step_sends_generated_code_to_jobs_and_writes_the_page(tmp_path, monkeypatch, real_publish):
    from instance_factory import datarules, defaults, formulation, publish, scale, sizes

    run = accepted_run(tmp_path / "run")
    events, jobs = [], []
    reference = {"DOI": "10.1007/978-3-540-24777-7", "title": ["Knapsack Problems"], "author": [{"family": "Kellerer"}],
                 "issued": {"date-parts": [[2004]]}, "publisher": "Springer"}

    class Client:
        model = "m"

        def call(self, stage, system, prompt, **kwargs):
            assert stage.startswith("publish_reference_") and "Pick items under a capacity." in prompt
            if stage == "publish_reference_0":
                return {"authors": ["Martello"], "year": 1990, "title": "Knapsack problems", "doi": "10.9999/none"}
            assert "Crossref has no work with DOI 10.9999/none" in prompt
            return {"authors": ["Kellerer", "Pferschy", "Pisinger"], "year": 2004, "title": "Knapsack problems",
                    "doi": "10.1007/978-3-540-24777-7", "why": "the 0-1 knapsack model"}

    def fetch(url):
        if url.endswith("10.1007/978-3-540-24777-7"):
            return json.dumps({"message": reference}).encode()
        raise OSError("404")

    def submit(directory, config, generator, timeout, *, module, module_args):
        # A compute job: here the task runs in-process, as the job would run it.
        jobs.append((directory.name, module, module_args[0], config["compute"]["max_cpus"]))
        assert module == "instance_factory.publish" and generator.name == "generator.py"
        task = module_args[0]
        if task == "defaults":
            measured = [{"set": candidate["set"], "variables": 10 * (1 + len(candidate["set"])), "constraints": 1,
                         "median_seconds": 20.0 if candidate["set"] else 0.1, "seconds": [0.1], "round": 0}
                        for candidate in json.loads(Path(module_args[module_args.index("--candidates") + 1]).read_text())]
            (directory / "results.json").write_text(json.dumps({"success": True, "measured": measured}))
        else:
            entry = Path(module_args[module_args.index("--entry") + 1])
            meta = json.loads((entry / "metadata.json").read_text())
            (entry / "scale.json").write_text(json.dumps({
                "generator_sha256": meta["generator_sha256"], "parameters": ["items"], "seeds": [1, 2], "steps": [
                    {"factor": 1, "set": {"items": 10}, "variables": 10, "constraints": 1, "nonzeros": 10,
                     "pattern": {"rows": 1, "columns": 10, "nonzeros": 10, "gridRows": 1, "gridColumns": 10, "cells": "4" * 10}},
                    {"factor": 2, "set": {"items": 20}, "variables": 20, "constraints": 1, "nonzeros": 20}]}))
            (directory / "results.json").write_text(json.dumps({"success": True, "steps": 2}))
        return {**json.loads((directory / "results.json").read_text()), "success": True}

    def revise(entry, client):
        raise AssertionError("publishing never revises an accepted generator")

    def describe(*args, **kwargs):
        raise ValueError("no data rules matched the generator after 3 answers")

    def search_entry(entry, client, work, *, solver, workers, measurer):
        measure = measurer
        measured = measure(entry, [{"set": {}, "round": 0}], work, solver=solver, limit=120.0, workers=workers)
        measured += measure(entry, [{"set": {"items": 40}, "round": 1}], work, solver=solver, limit=120.0, workers=workers)
        return {"chosen": {**measured[1], "slow": True}}

    def write_formula(entry, client):
        return {"variables": "items", "constraints": "1", "nonzeros": "items"}

    monkeypatch.setattr(datarules, "revise", revise)
    monkeypatch.setattr(datarules, "describe", describe)  # rules that do not stand for the generator as it is
    for name in ("describe", "typeset", "retitle"):
        monkeypatch.setattr(formulation, name, lambda entry, client: None)
    monkeypatch.setattr(defaults, "search_entry", search_entry)
    monkeypatch.setattr(sizes, "write_formula", write_formula)
    monkeypatch.setattr(classes, "choose", lambda entry, client: "packing")
    publisher = publish.Publisher(run, json.loads((run / "config.json").read_text()), Client(),
                                  credentials=tmp_path / "api.txt", submit=submit,
                                  event=lambda run, stage, **data: events.append((stage, data)), timeout=60, fetch=fetch)
    report = publisher.publish()
    status = {step["step"]: step["status"] for step in report["steps"]}
    assert list(status) == list(publish.STEPS)
    # The data-rules step failed on its own; every later step still ran on the entry as it was.
    assert status == {"entry": "done", "data_rules": "failed", "level": "skipped", "formulation": "done",
                      "defaults": "done", "scale": "done", "sizes": "done", "reference": "done", "class": "done",
                      "page": "done"}
    assert report["steps"][8]["detail"] == "Packing, cutting and knapsack"
    assert "no data rules matched the generator" in report["steps"][1]["detail"]
    assert [job[:3] for job in jobs] == [("defaults-0", "instance_factory.publish", "defaults"),
                                         ("defaults-1", "instance_factory.publish", "defaults"),
                                         ("scale", "instance_factory.publish", "scale")]
    assert "40" in report["steps"][4]["detail"] and report["steps"][7]["detail"] == "Kellerer (2004)"
    entry = run / report["entry"]
    assert json.loads((entry / "citation.json").read_text())["url"] == "https://doi.org/10.1007/978-3-540-24777-7"
    page = json.loads((run / "publish" / "site" / "entry.json").read_text())
    assert page["family"] == "knapsack-description" and page["reference"]["citation"] == "Kellerer (2004)"
    assert page["formulation"]["sources"] == ["https://doi.org/10.1007/978-3-540-24777-7", "https://example.org/knapsack"]
    assert page["files"]["patterns"] == "publish/site/patterns.json"
    assert {path.name for path in (run / "publish" / "site").iterdir()} == {
        "entry.json", "generator.py", "knapsack-description.zip", "patterns.json"}
    assert [stage for stage, _ in events][0] == "publish_started" and events[-1][0] == "published"
    assert events[-1][1]["failed"] == ["data_rules"]
    assert json.loads((run / "publish" / "report.json").read_text())["page"] is True
    # Publishing again from a step works on the entry the first publication made and keeps the earlier records.
    again = publish.Publisher(run, json.loads((run / "config.json").read_text()), Client(),
                              credentials=tmp_path / "api.txt", submit=submit,
                              event=lambda run, stage, **data: events.append((stage, data)), timeout=60, fetch=fetch)
    report = again.publish("page")
    assert [step["step"] for step in report["steps"]] == list(publish.STEPS)
    assert report["steps"][1]["status"] == "failed" and report["steps"][-1]["status"] == "done"
    assert again.entry == entry and events[-3] == ("publish_started", {"steps": ["page"]})
    # Only the failed steps and the page run again; the other steps keep their records, in step order.
    jobs.clear()
    report = again.publish(only={"data_rules", "page"})
    assert [step["step"] for step in report["steps"]] == list(publish.STEPS) and jobs == []
    assert events[-4] == ("publish_started", {"steps": ["data_rules", "page"]})
    assert report["steps"][4]["detail"] and report["steps"][1]["status"] == "failed"


def test_a_definition_quotes_how_its_sources_generate_the_data(tmp_path):
    from instance_factory import definition, generic_prompts

    paper = tmp_path / "paper.txt"
    paper.write_text("Each job is assigned to exactly one agent within its capacity. We minimize the total cost. "
                     "The costs are integers drawn uniformly from [10, 50] and the capacity of each agent is 80% of "
                     "the total weight divided by the number of agents.")
    library = tmp_path / "library.txt"
    library.write_text("The weights of the jobs are integers drawn uniformly from [5, 25] in every test instance.")
    records = [{"url": "https://doi.org/10.1/gap", "text_path": str(paper)},
               {"url": "https://example.org/orlib/gap", "text_path": str(library)}]
    texts = definition.sources(records)
    task = {"title": "Generalized assignment", "description": "GAP instances"}
    good = {"ready": True, "source": "https://doi.org/10.1/gap", "problem": "Generalized assignment",
            "relation": "problem_class", "citation": {"title": "The GAP", "authors": ["Ann Author"], "year": 1997},
            "data": {"costs": "cost of a job on an agent", "weights": "weight of a job on an agent",
                     "capacities": "capacity of each agent"},
            "solution": {"assign": "the agent of each job"},
            "requirements": [{"statement": "One agent per job.", "quote": "Each job is assigned to exactly one agent"}],
            "objective": {"sense": "minimize", "statement": "Total cost.", "quote": "We minimize the total cost"},
            "generation": [{"fields": ["costs"], "rule": "costs ~ U{10..50}",
                            "quote": "The costs are integers drawn uniformly from [10, 50]"},
                           {"fields": ["capacities"], "rule": "capacity = 0.8 * total weight / agents",
                            "quote": "the capacity of each agent is 80% of the total weight divided by the number of agents"}]}
    assert definition.problems(good, texts, task) == []
    # A rule quoted from another retrieved document is placed there by the harness.
    weights = {"fields": ["weights"], "rule": "weights ~ U{5..25}",
               "quote": "The weights of the jobs are integers drawn uniformly from [5, 25]"}
    placed = definition.attribute({**good, "generation": [*good["generation"], weights]}, texts)
    assert placed["generation"][-1]["source"] == "https://example.org/orlib/gap"
    assert definition.problems(placed, texts, task) == []
    # A rule names data fields of the definition and quotes its source word for word.
    stranger = {**good, "generation": [{**weights, "fields": ["profits"], "source": "https://example.org/orlib/gap"}]}
    assert "generation rule 1 must name the data fields it generates" in definition.problems(stranger, texts, task)[0]
    paraphrased = {**good, "generation": [{"fields": ["costs"], "rule": "U[10,50]",
                                           "quote": "costs are uniform integers between 10 and 50"}]}
    assert definition.problems(paraphrased, texts, task)[0].startswith("the quote for generation rule 1 is not in")
    assert definition.standing(paraphrased, texts, task) == ["requirement 1", "the objective"]
    assert "generation must be a list" in definition.problems({**good, "generation": "uniform"}, texts, task)[0]
    # A field follows one rule.
    twice = {**good, "generation": [*good["generation"], {**good["generation"][0], "rule": "costs ~ U[1, 5]"}]}
    assert "generation rule 3 generates costs, which generation rule 1 generates" in definition.problems(twice, texts, task)[0]
    assert definition.without_failing_rules(twice, texts, task)["generation"] == good["generation"]
    # A rule lists only the fields its rule or quote names.
    overclaimed = {**good, "generation": [{**good["generation"][0], "fields": ["costs", "weights"]}]}
    assert "generation rule 1 lists weights, which its quote does not name" in definition.problems(
        overclaimed, texts, task)[0]
    # A quote names a field by its symbol: the Greek letter of the source spells the identifier.
    from instance_factory.definition import _named, _names
    assert _names("rho", _named("with correlation ρ held constant")) and _names("sigma", _named("noise 𝜎"))
    assert not _names("rho", _named("with correlation r held constant"))
    # A rule text that names a field its quote does not state is no evidence.
    invented = {**good, "generation": [{**good["generation"][0], "fields": ["weights"], "rule": "weights ~ U{10..50}"}]}
    assert "lists weights, which its quote does not name" in definition.problems(invented, texts, task)[0]
    # A "rule" that only says the sources give none is no rule.
    empty = {**good, "generation": [{"fields": ["capacities"], "rule": "No explicit rule for capacities is given in the sources.",
                                     "quote": "We minimize the total cost"}]}
    assert any("generation rule 1 states that no rule is given" in item for item in definition.problems(empty, texts, task))
    assert definition.without_failing_rules(empty, texts, task)["generation"] == []
    # A rule the sources do not bear out is left out; the problem stays defined.
    mixed = {**good, "generation": [paraphrased["generation"][0], good["generation"][0]]}
    trimmed = definition.without_failing_rules(mixed, texts, task)
    assert trimmed["generation"] == [good["generation"][0]] and definition.problems(trimmed, texts, task) == []
    assert definition.without_failing_rules({**good, "generation": "uniform"}, texts, task)["generation"] == []
    # The rules reach every prompt that reads the definition, and the data rules take them as their source.
    assert '"generation"' in definition.block(good) and '"generation"' not in definition.block({**good, "generation": []})
    assert definition.generation_rules(good) == good["generation"] and definition.generation_rules({}) == []
    assert "GENERATION RULES OF THE PROBLEM DEFINITION" in generic_prompts.data_rules_describe_prompt(
        task, [], "", "", None, good["generation"])
    assert "GENERATION RULES" not in generic_prompts.data_rules_describe_prompt(task, [], "", "", None)
    assert "GENERATION RULES OF THE PROBLEM DEFINITION" in generic_prompts.data_rules_prompt(
        task, {}, [], "", "", None, None, None, good["generation"])
    assert "(6) generate_data ignores a generation rule" in generic_prompts.fidelity_prompt("", task, "", "")
    assert "generation (a list" in generic_prompts.definition_prompt(task, "")


def test_a_definition_states_the_conditions_of_its_composite_objects(tmp_path):
    from instance_factory import definition

    paper = tmp_path / "paper.txt"
    paper.write_text("Every flight must be covered by exactly one selected pairing. We minimize the total pairing cost. "
                     "A pairing is a sequence of flights that starts and ends at the same crew base. Consecutive flights "
                     "of a pairing connect at the same airport with at least 30 minutes between them. Each flight leg "
                     "flies from one airport to a different airport and arrives after it departs.")
    rules = tmp_path / "rules.txt"
    rules.write_text("A duty period may not exceed 14 hours of elapsed time in any pairing.")
    records = [{"url": "https://doi.org/10.1/crew", "text_path": str(paper)},
               {"url": "https://example.org/far117", "text_path": str(rules)}]
    texts = definition.sources(records)
    task = {"title": "Crew pairing", "description": "airline crew scheduling"}
    pairing = {"kind": "crew pairing", "field": "pairings", "made_of": "flights", "conditions": [
        {"statement": "Starts and ends at one base.", "quote": "A pairing is a sequence of flights that starts and ends at the same crew base"},
        {"statement": "Flights connect.", "quote": "Consecutive flights of a pairing connect at the same airport with at least 30 minutes"}]}
    good = {"ready": True, "source": "https://doi.org/10.1/crew", "problem": "Crew pairing", "relation": "problem_class",
            "citation": {"title": "Crew pairing", "authors": ["Ann Author"], "year": 2005},
            "data": {"flights": "flights with origin, destination, departure and arrival", "pairings": "candidate pairings"},
            "solution": {"selected": "the selected pairings"},
            "requirements": [{"statement": "Cover each flight once.", "quote": "Every flight must be covered by exactly one selected pairing"}],
            "objective": {"sense": "minimize", "statement": "Cost.", "quote": "We minimize the total pairing cost"},
            "objects": [pairing]}
    assert definition.problems(good, texts, task) == []
    assert definition.objects_of(good) == [pairing] and '"objects"' in definition.block(good)
    # A primitive object whose conditions the source states is listed too, made of nothing.
    leg = {"kind": "flight leg", "field": "flights", "made_of": [], "conditions": [
        {"statement": "Between two airports.", "quote": "Each flight leg flies from one airport to a different airport"}]}
    assert definition.problems({**good, "objects": [pairing, leg]}, texts, task) == []
    assert definition.objects_of({**good, "objects": [pairing, leg]})[1]["kind"] == "flight leg"
    assert '"objects"' not in definition.block({**good, "objects": []})
    # A condition another retrieved document states is quoted from it, and the harness names that document.
    duty = {"statement": "At most 14 hours.", "quote": "A duty period may not exceed 14 hours of elapsed time"}
    placed = definition.attribute({**good, "objects": [{**pairing, "conditions": [*pairing["conditions"], duty]}]}, texts)
    assert placed["objects"][0]["conditions"][-1]["source"] == "https://example.org/far117"
    assert definition.problems(placed, texts, task) == []
    # An object names a data field and its conditions; each condition is quoted word for word.
    assert "object 1 (crew pairing) must name the data field" in definition.problems(
        {**good, "objects": [{**pairing, "field": "columns"}]}, texts, task)[0]
    assert "object 1 (crew pairing) needs conditions" in definition.problems(
        {**good, "objects": [{**pairing, "conditions": []}]}, texts, task)[0]
    loose = {**good, "objects": [{**pairing, "conditions": [{"statement": "x", "quote": "pairings start at a base"},
                                                             pairing["conditions"][1]]}]}
    assert definition.problems(loose, texts, task)[0].startswith("the quote for object 1 condition 1 is not in")
    assert definition.standing(loose, texts, task) == ["requirement 1", "object 1 condition 2", "the objective"]
    # A condition that does not stand is left out; an object without conditions or field too.
    assert definition.without_failing_rules(loose, texts, task)["objects"] == [
        {**pairing, "conditions": [pairing["conditions"][1]]}]
    assert definition.without_failing_rules({**good, "objects": [{**pairing, "field": "columns"}]}, texts, task)["objects"] == []
    # The independent checker checks the objects too, and the adjudication of its finding reads the definition.
    from instance_factory import generic_prompts
    assert "check_objects(data)" in generic_prompts.checker_prompt(task, "", "", "", "", definition.block(good), objects=True)
    assert "checked from its own data" in generic_prompts.checker_prompt(task, "", "", "", "", "", objects=True)
    assert "check_objects" not in generic_prompts.checker_prompt(task, "", "", "", "", definition.block(good))
    assert "PROBLEM DEFINITION" in generic_prompts.problem_adjudication_prompt(
        task, "", "", "", {"kind": "objects_violate_definition"}, definition.block(good))


def test_an_accepted_run_gets_the_generation_rules_its_sources_state(tmp_path):
    from instance_factory import definition, generation

    run = tmp_path / "run"
    (run / "evidence").mkdir(parents=True)
    paper = tmp_path / "paper.txt"
    paper.write_text("Each job is assigned to exactly one agent within its capacity. We minimize the total cost.")
    (run / "evidence" / "index.json").write_text(json.dumps([{"url": "https://doi.org/10.1/gap",
                                                                      "resolved_url": "https://doi.org/10.1/gap",
                                                                      "text_path": str(paper)}]))
    (run / "problem.json").write_text(json.dumps({"title": "Generalized assignment", "description": "GAP"}))
    defined = {"ready": True, "source": "https://doi.org/10.1/gap", "problem": "Generalized assignment",
               "relation": "problem_class", "citation": {"title": "The GAP", "authors": ["Ann Author"], "year": 1997},
               "data": {"costs": "cost of a job on an agent", "capacities": "capacity of each agent"},
               "solution": {"assign": "the agent of each job"},
               "requirements": [{"statement": "One agent per job.", "quote": "Each job is assigned to exactly one agent"}],
               "objective": {"sense": "minimize", "statement": "Total cost.", "quote": "We minimize the total cost"}}
    (run / definition.FILE).write_text(json.dumps(defined))
    # The entry's newest version was built from the staged run of a data-rules revision.
    staged = run / "publish" / "data_rules" / "run"
    shutil.copytree(run, staged, ignore=shutil.ignore_patterns("publish"))
    for version, created, built in (("old", "2026-11-01", run), ("new", "2026-11-02", staged)):
        entry = run / "publish" / "library" / "milp" / "gap" / version
        entry.mkdir(parents=True)
        (entry / "metadata.json").write_text(json.dumps({"created_utc": created, "source_run": str(built)}))
    assert generation.source_run(run) == staged
    # No retrieved document states a rule: the answer's searches run once, and the rule the new document states stands.
    found = tmp_path / "orlib.txt"
    found.write_text("The costs are integers drawn uniformly from [10, 50] in every test instance.")
    searched = []

    def extend(problem, plan, source, records, web=None):
        searched.append(plan)
        return [*records, {"url": "https://example.org/orlib/gap", "resolved_url": "https://example.org/orlib/gap",
                           "text_path": str(found)}]

    rule = {"fields": ["costs"], "rule": "costs ~ U{10..50}", "quote": "The costs are integers drawn uniformly from [10, 50]"}
    client = ScriptedClient([{"generation": [], "search": {"queries": ["GAP test instances Chu"], "candidate_urls": []}},
                             {"generation": [{**rule, "quote": "costs are uniform between 10 and 50"}]},
                             {"generation": [rule]}])
    ruled, records, searches = generation.rules(staged, client, extend=extend)
    assert searched == [{"queries": ["GAP test instances Chu"], "candidate_urls": []}] and searches == 1
    assert ruled["generation"] == [{**rule, "source": "https://example.org/orlib/gap"}] and len(records) == 2
    assert "the quote for generation rule 1 is not in" in client.prompts[2]
    assert ruled["requirements"] == defined["requirements"]
    generation.write(staged, run, ruled)
    for folder in (staged, run):
        assert json.loads((folder / definition.FILE).read_text())["generation"] == ruled["generation"]
        assert json.loads((folder / generation.BACKUP).read_text()) == defined
    # A rule that never stands is left out.
    client = ScriptedClient([{"generation": [{**rule, "fields": ["profits"]}], "search": {}}] * generation.TRIES)
    assert generation.rules(staged, client, extend=extend)[0]["generation"] == []
    # Searches asked for beside a standing rule run too; a later round adds rules only for the fields still without one.
    stated = {"fields": ["costs"], "rule": "costs ~ U", "quote": "We minimize the total cost"}
    capacity = {"fields": ["capacities"], "rule": "capacity ~ U", "quote": "assigned to exactly one agent within its capacity"}
    client = ScriptedClient([{"generation": [stated], "search": {"queries": ["capacities of GAP instances"]}},
                             {"generation": [{**stated, "rule": "costs ~ other"}, capacity]}])
    ruled, _, searches = generation.rules(staged, client, extend=extend)
    assert searches == 1 and searched[-1]["queries"] == ["capacities of GAP instances"]
    assert ruled["generation"] == [stated, capacity] and "already have a rule: costs" in client.prompts[1]
    # A later round whose answers keep failing leaves the earlier round's rules as they were.
    client = ScriptedClient([{"generation": [stated], "search": {"queries": ["capacities of GAP instances"]}}]
                            + [{"generation": [{**capacity, "quote": "capacities drawn as we like"}]}] * generation.TRIES)
    assert generation.rules(staged, client, extend=extend)[0]["generation"] == [stated]


def test_rules_that_describe_the_accepted_generator_keep_it_unchanged(tmp_path, monkeypatch):
    from instance_factory import datarules, publish

    run = accepted_run(tmp_path / "run")
    rules = [{"field": "weights", "rule": "uniform integers from 1 to 100", "basis": "assumed", "evidence": "none stated"}]
    seen = {}

    def describe(code, schema, problem, records, original, client, *, stage, generation=None):
        seen.update(code=code, stage=stage)
        return {"data_rules": rules, "check": {"approved": True, "issues": []}}

    def revise(entry, client):
        raise AssertionError("an accepted generator whose rules stand is not revised")

    monkeypatch.setattr(datarules, "describe", describe)
    monkeypatch.setattr(datarules, "revise", revise)
    publisher = publish.Publisher(run, json.loads((run / "config.json").read_text()), None,
                                  credentials=tmp_path / "api.txt", submit=None, event=lambda *args, **kwargs: None,
                                  timeout=60)
    publisher.step_entry()
    before = (publisher.entry / "generator.py").read_text()
    assert publisher.step_data_rules() == "1 rules; generator unchanged"
    meta = json.loads((publisher.entry / "metadata.json").read_text())
    assert meta["data_rules"] == rules and seen["code"] == before and seen["stage"].endswith("_accepted")
    assert (publisher.entry / "generator.py").read_text() == before
    assert json.loads((run / "publish" / "data_rules" / "rules_check.json").read_text())["data_rules"] == rules


def test_publishing_failed_steps_again_runs_every_step_that_reads_them():
    from instance_factory import publish

    # A data-rules revision is a new version of the entry: every later step runs on it.
    assert publish.rerun({"data_rules"}) == set(publish.STEPS[1:])
    assert publish.rerun({"level"}) == {"level", "page"}
    assert publish.rerun({"defaults"}) == {"defaults", "scale", "sizes", "page"}
    assert publish.rerun({"scale", "reference"}) == {"scale", "sizes", "reference", "page"}
    assert publish.rerun({"level"}) == {"level", "page"}  # --steps level


def test_a_publish_job_measures_inside_the_job_and_reports_its_results(tmp_path, monkeypatch):
    from instance_factory import defaults, publish

    entry = make_entry(tmp_path / "lib")
    (tmp_path / "candidates.json").write_text(json.dumps([{"set": {}}]))
    def measure(entry, candidates, work, **options):
        assert work.is_dir()  # the solves write their models there
        return [{"set": candidate["set"], "options": options} for candidate in candidates]

    monkeypatch.setattr(defaults, "measure", measure)
    with pytest.raises(SystemExit) as stopped:
        publish._job(["defaults", "--run-dir", str(tmp_path / "job"), "--entry", str(entry), "--candidates",
                      str(tmp_path / "candidates.json"), "--solver", "scip", "--limit", "120", "--workers", "2"])
    assert stopped.value.code == 0
    assert json.loads((tmp_path / "job" / "results.json").read_text()) == {"success": True, "measured": [
        {"set": {}, "options": {"solver": "scip", "limit": 120.0, "workers": 2}}]}


def test_a_problem_definition_quotes_a_retrieved_source_that_is_not_an_instance_page(tmp_path):
    from instance_factory import definition

    paper = tmp_path / "paper.txt"
    paper.write_text("Each terminal must be connected to the root by the chosen edges. We minimize the total edge cost.")
    page = tmp_path / "page.txt"
    page.write_text("thor50dday: Steiner tree problem in graphs instance, consisting of a complete graph.")
    records = [{"url": "https://doi.org/10.1/steiner", "text_path": str(paper)},
               {"url": "https://miplib.zib.de/instance_details_thor50dday.html", "text_path": str(page)}]
    texts = definition.sources(records)
    good = {"ready": True, "source": "https://doi.org/10.1/steiner", "problem": "Steiner tree",
            "relation": "problem_class", "citation": {"title": "Steiner trees in graphs", "authors": ["Ann Author"],
                                                      "year": 2001},
            "data": {"edges": "edges [u, v] of the graph", "terminals": "the terminal vertices"},
            "solution": {"tree_edges": "the chosen edges"},
            "requirements": [{"statement": "Connect every terminal.", "quote": "Each terminal must be connected to the root"}],
            "objective": {"sense": "minimize", "statement": "Edge cost.", "quote": "We minimize the total edge cost"}}
    task = {"title": "Steiner tree", "description": "Steiner tree instances", "miplib_instance": "thor50dday"}
    assert definition.problems(good, texts, task) == []
    paraphrased = {**good, "objective": {**good["objective"], "quote": "we minimise the cost of all edges used"}}
    assert "not in the source word for word" in definition.problems(paraphrased, texts, task)[0]
    # The feedback shows the passage a paraphrase comes from, to be copied.
    assert "closest passage in that source reads: 'We minimize the total edge cost.'" in definition.problems(
        {**good, "objective": {**good["objective"], "quote": "We minimise the total cost of the edges"}}, texts, task)[0]
    page_only = {**good, "source": "https://miplib.zib.de/instance_details_thor50dday.html"}
    assert "reference for size and structure" in definition.problems(page_only, texts, task)[0]
    # The source's relation to the instance stands only when the instance page's references bear it out.
    assert definition.settle({**good, "relation": "mine"}, texts, task)["relation"] == "other"
    # A requirement only another retrieved document states is quoted from that document, named as its source.
    other = tmp_path / "other.txt"
    other.write_text("No terminal may be connected through more than three hops from the root.")
    texts = definition.sources([*records, {"url": "https://example.org/hops", "text_path": str(other)}])
    hops = {"statement": "At most three hops.", "quote": "connected through more than three hops"}
    assert "is not in the source word for word" in definition.problems(
        {**good, "requirements": [*good["requirements"], hops]}, texts, task)[0]
    # The harness finds which retrieved document holds such a quote and names it.
    placed = definition.attribute({**good, "requirements": [*good["requirements"], hops]}, texts)
    assert placed["requirements"][-1]["source"] == "https://example.org/hops" and "source" not in placed["requirements"][0]
    assert definition.problems(placed, texts, task) == []
    assert definition.problems({**good, "requirements": [*good["requirements"], {
        **hops, "source": "https://example.org/hops"}]}, texts, task) == []
    assert "not a retrieved document other than" in definition.problems({**good, "requirements": [
        {**hops, "source": "https://miplib.zib.de/instance_details_thor50dday.html"}]}, texts, task)[0]
    # Fields carry the identifiers the generator's data and solutions use, so DATA_FIELDS can name them.
    phrased = {**good, "data": {"directed graph": "the graph", "terminals": "the terminal vertices"}}
    assert "named by an identifier" in definition.problems(phrased, texts, task)[0]
    assert definition.problems({**good, "data": {**good["data"], "T": "the period length"}}, texts, task) == []
    assert "citation needs" in definition.problems({**good, "citation": {"title": ""}}, texts, task)[0]
    assert "citation needs" in definition.problems({**good, "citation": {"title": "x", "authors": "A and B"}}, texts, task)[0]
    # A source that states no author or year, such as a benchmark submission's description, can still define a problem.
    assert definition.problems({**good, "citation": {"title": "MINTB", "authors": [], "year": None}}, texts, task) == []
    # A page that cites nothing leaves the relation as answered (MIPLIB's papers may cite the source).
    assert definition.problems({**good, "relation": "cited"}, texts, task) == []
    assert definition.settle({**good, "relation": "cited"}, texts, task)["relation"] == "cited"
    page.write_text(page.read_text() + "\nReference\n@article{K01,\n author = {Koch, T. and A. Martin},\n"
                    " title = {Solving {Steiner} tree problems in graphs to optimality},\n year = {1998}}")
    texts = definition.sources(records)
    cited = {**good, "relation": "cited", "citation": {"title": "Solving Steiner tree problems in graphs to optimality",
                                                       "authors": ["Thorsten Koch", "Alexander Martin"], "year": 1998}}
    assert definition.problems(cited, texts, task) == []
    later = {**cited, "relation": "same_authors", "citation": {**cited["citation"], "title": "A later paper"}}
    assert definition.problems(later, texts, task) == []
    stranger = {**later, "citation": {**later["citation"], "authors": ["Ann Author"]}}
    # The page's references settle the relation, whatever the answer says.
    assert definition.settle({**cited, "relation": "other"}, texts, task)["relation"] == "cited"
    assert definition.settle({**later, "relation": "problem_class"}, texts, task)["relation"] == "same_authors"
    assert definition.settle({**later, "relation": "cited"}, texts, task)["relation"] == "same_authors"
    assert definition.settle({**later, "relation": "submitter"}, texts, task)["relation"] == "submitter"
    assert definition.settle({**stranger, "relation": "same_authors"}, texts, task)["relation"] == "other"
    assert definition.settle({**stranger, "relation": "cited"}, texts, task)["relation"] == "other"
    assert definition.settle({**stranger, "relation": "problem_class"}, texts, task)["relation"] == "problem_class"
    # Text extracted from a PDF keeps ligatures, breaks words at line ends and joins or splits them: a passage quoted
    # as it reads still matches, and spacing does not count toward the length.
    paper.write_text("Each term-\ninal must be con nected to the root by the chosen edges.We mini\u00admize the total\n2\n\n"
                     "[PDF PAGE 3]\nedge cost, a ﬁxed sum.")
    texts = definition.sources(records)
    assert definition.problems(good, texts, task) == []
    short = {**good, "objective": {**good["objective"], "quote": "a fixed sum, the cost"}}
    assert "not in the source word for word" in definition.problems(short, texts, task)[0]
    # A sentence running across a page matches without the page's running footer or header.
    paper.write_text(paper.read_text() + "\nIndividual games\n3NEMHAUSER AND TRICK /\n\n[PDF PAGE 4]\nare considered "
                     "either A games, B games, or neither.\nTable 1\n[PDF PAGE 5]\nJOURNAL OF SCHEDULING\nEach slot is "
                     "either an A-slot or a B-slot.")
    texts = definition.sources(records)
    for quote in ("Individual games are considered either A games, B games, or neither",
                  "or neither. Table 1 Each slot is either an A-slot"):
        assert definition.problems({**good, "objective": {**good["objective"], "quote": quote}}, texts, task) == []
    # A numbered formula shorter than a sentence counts where it marks one place in the source.
    paper.write_text(paper.read_text() + "\nye ≤ Mexe ∀e∈E (5)\nand x ≥ 0 and x ≥ 0")
    texts = definition.sources(records)
    assert definition.problems({**good, "objective": {**good["objective"], "quote": "ye ≤ Mexe ∀e∈E (5)"}}, texts,
                               task) == []
    assert "not in the source word for word" in definition.problems(
        {**good, "objective": {**good["objective"], "quote": "and x ≥ 0"}}, texts, task)[0]
    # The dots of a range stay part of a quote: it is read as one passage first.
    paper.write_text(paper.read_text() + "\nFor each job Ji, a processing time pi is drawn from a uniform distribution{1,..., 100}.")
    texts = definition.sources(records)
    ranged = {**good, "objective": {**good["objective"], "quote": "a processing time pi is drawn from a uniform distribution{1,..., 100}"}}
    assert definition.problems(ranged, texts, task) == []
    # Passages joined by an ellipsis stand when each is long enough and they appear in order.
    joined = {**good, "objective": {**good["objective"], "quote": "Each terminal must be ... minimize the total edge"}}
    assert definition.problems(joined, texts, task) == []
    swapped = {**good, "objective": {**good["objective"], "quote": "minimize the total edge ... Each terminal must be"}}
    assert "not in the source word for word" in definition.problems(swapped, texts, task)[0]
    assert "names a MIPLIB instance" in definition.problems({**good, "source": "task"}, texts, task)[0]
    assert definition.problems({"ready": False, "missing": ["no paper"]}, texts, task)[0].startswith(
        "no retrieved source defines")
    code = ("DATA_FIELDS = {'edges': 'graph edges'}\nSOLUTION_FIELDS = {'tree': 'edges'}\n\n"
            "def generate_data(seed, profile):\n    return {}\n")
    found = definition.conformance(code, good, solution=True)
    assert "lacks data fields the problem definition lists: terminals" in found[0] and "tree_edges" in found[1]
    assert definition.conformance(code.replace("'tree'", "'tree_edges'").replace("'edges': 'graph edges'",
                                                                                "'edges': 'e', 'terminals': 't'"),
                                  good, solution=True) == []


def test_a_quote_may_differ_from_garbled_pdf_text_by_one_character_in_fifteen():
    from instance_factory import definition

    # A PDF with its own font encoding extracts "In the upfront variant," as "wn the upfront variantV".
    raw = ("In our experiments we consider two variantsX wn the upfront variantV all budget is spent at time step "
           "zeroX In the other words, the purchase decisions are synchronized amongst the different scenarios but "
           "activity variables differ.")
    text = definition.source_text(raw)
    assert definition.in_source("in the upfront variant, all budget is spent at time step zero", text)  # corrected
    assert definition.in_source("wn the upfront variantV all budget is spent at time step", text)  # copied as extracted
    # Passages joined by an ellipsis: each may carry its own garbled character, and they stand in order.
    joined = "In the upfront variant, all budget is spent...the purchase decisions are synchronised amongst the"
    assert definition.in_source(joined, text)
    reversed_order = "the purchase decisions are synchronized amongst the...In the upfront variant, all budget is spent"
    assert not definition.in_source(reversed_order, text)
    # A paraphrase differs by far more than one character in fifteen and stays out, even with one word changed.
    assert not definition.in_source("in the upfront version, the whole budget is used at the first step", text)
    assert not definition.in_source("in the upfront variant, the budget is spent at time step zero", text)
    # A short quote (a formula with its number) still has to match exactly and once.
    assert not definition.in_source("budgte is", text)


def test_an_entry_card_names_the_solver_that_verified_it_and_the_site_does_not(tmp_path):
    from instance_factory import site

    entry = make_entry(tmp_path / "library" / "sdp", "theta")
    (entry / "summary.json").write_text(json.dumps({"instances": [{"manifest": {
        "audit": {"solver": {"name": "copt", "version": "8.0.6"}}, "software": {"pyscipopt": "6.3.0", "scip": "10.0.2"}}}]}))
    (entry / "defaults.json").write_text(json.dumps({
        "generator_sha256": json.loads((entry / "metadata.json").read_text())["generator_sha256"], "solver_name": "copt",
        "time_limit": 120, "quick_seconds": 10, "chosen": {"set": {}, "variables": 3081, "median_seconds": 12.97,
                                                           "seconds": [12.9, 13.0, 12.97], "slow": True}}))
    text = library.card(entry)
    assert "- Verified by COPT 8.0.6." in text and "copt" not in text.replace("COPT", "")
    assert "that the solver, on one thread, does not solve within 10 s" in text
    assert "solver_name" not in json.dumps(site.summary(entry, "sdp"))
    (entry / "summary.json").write_text(json.dumps({"instances": [{"manifest": {
        "audit": {"solver": {"name": "scip", "version": "6.3.0"}}, "software": {"pyscipopt": "6.3.0", "scip": "10.0.2"}}}]}))
    assert "- Verified by SCIP 10.0.2." in library.card(entry)  # SCIP's version, not PySCIPOpt's
