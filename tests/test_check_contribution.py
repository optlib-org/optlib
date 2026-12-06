"""The contribution path: installing a published entry with its contributor, the pull request's check of it and the
triviality criteria of library/triviality.json."""
import copy
import hashlib
import importlib.util
import json
import shutil
import zipfile
from pathlib import Path

import pytest

from instance_factory import library, publicize, site

ROOT = Path(__file__).resolve().parents[1]


def load_check():
    spec = importlib.util.spec_from_file_location("check_contribution", ROOT / "scripts" / "check_contribution.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check = load_check()


def real_entry(collection: str = "milp") -> Path:
    """An entry of the repository's library: reblock115's newest version, else the collection's first entry."""
    found = sorted((ROOT / "library" / collection).glob("reblock115/*/metadata.json")) or \
        sorted((ROOT / "library" / collection).glob("*/*/metadata.json"))
    return found[0].parent


def copied(tmp_path: Path, collection: str = "milp") -> Path:
    """A copy of a real entry in a library of its own, with the registry of collections and generate.py."""
    source = real_entry(collection)
    root = tmp_path / "library"
    entry = root / collection / source.parent.name / source.name
    shutil.copytree(source, entry)
    for name in ("collections.json", "generate.py", "formats.py"):
        shutil.copy2(ROOT / "library" / name, root / name)
    return entry


def edit_json(path: Path, change) -> None:
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data, indent=2) + "\n")


def test_an_installed_entry_of_the_library_passes_the_structure_check(tmp_path):
    entry = copied(tmp_path)
    found = check.check_structure(entry)
    assert found["errors"] == []
    assert found["facts"]["level"] in ("Scenario", "Synthetic", "Imitation") and found["facts"]["sources"] >= 1
    assert found["notes"] == ["no contributor.json"]
    # The required files are those every installed entry holds, and the files the page reads among them.
    assert set(library.PUBLISHED) <= set(check.REQUIRED)
    assert {name for name in site.ENTRY_FILES if name != "problem_checker.py"} <= set(check.REQUIRED)
    assert set(library.COPIED) <= set(check.REQUIRED) | set(check.OPTIONAL)


def test_missing_unexpected_and_broken_files_fail_the_structure_check(tmp_path):
    entry = copied(tmp_path)
    (entry / "scale.json").unlink()
    (entry / "run.log").write_text("job 123 finished\n")
    (entry / "review.json").write_text("{")
    edit_json(entry / "summary.json", lambda data: data.update(success=False))
    (entry / "generator.py").write_text((entry / "generator.py").read_text() + "\n# edited\n")
    errors = check.check_structure(entry)["errors"]
    assert "missing files: scale.json" in errors
    assert "files an entry does not hold: run.log" in errors
    assert any(error.startswith("review.json is not valid JSON") for error in errors)
    assert "summary.json does not record an accepted run" in errors
    assert "generator.py does not match generator_sha256 in metadata.json" in errors
    (entry / "summary.json").write_text('{"success": true, "objective": NaN}')
    assert any(error.startswith("summary.json is not valid JSON") for error in check.check_structure(entry)["errors"])


def test_absolute_local_paths_are_found_and_links_and_formulas_are_not(tmp_path):
    entry = copied(tmp_path)
    edit_json(entry / "summary.json", lambda data: data.update(
        home="/home/alice/optlib/runs/knapsack", mac="see /Users/bob/runs/x.log", cluster="/scratch/carol/run/attempt_1",
        windows="C:\\Users\\dan\\optlib\\runs", windows_slash="D:/projects/optlib", url="file:///tmp/run/summary.json"))
    found = check.local_paths(entry)
    assert [hit.split(": ", 1)[0] for hit in found] == ["summary.json"] * 3
    every = check.LOCAL_PATH.findall((entry / "summary.json").read_text())
    assert len(every) == 6
    errors = check.check_structure(entry)["errors"]
    assert any(error.startswith("absolute local paths: summary.json: /home/alice/optlib/runs/knapsack")
               for error in errors)
    clean = copied(tmp_path / "clean")
    (clean / "README.md").write_text(
        "# Problem\n\nSee https://example.org/home/page and https://host.org/projects/x/tmp/y; the API serves /api/runs. "
        "$\\{x_i : i:\\in S\\}$, $f: \\mathbb{R}^n$ and attempt_1/instances/seed_7 are not paths.\n")
    edit_json(clean / "formulation.json", lambda data: data.update(note="$j:\\sigma(j)$ and $k:\\in K$"))
    assert check.local_paths(clean) == []


def test_the_metadata_must_match_the_place_and_name_a_level_and_a_source(tmp_path):
    entry = copied(tmp_path)
    edit_json(entry / "metadata.json", lambda data: data.update(id="other/123", level=None, source_run="/runs/x"))
    errors = check.check_structure(entry)["errors"]
    assert any("not its place" in error for error in errors)
    assert "metadata.json has no level with its reason" in errors and "metadata.json lacks level" in errors
    assert any(error.startswith("metadata.json names the run directory") for error in errors)
    sourceless = copied(tmp_path / "sourceless")
    edit_json(sourceless / "problem.json", lambda data: data.update(source_urls=[]))
    edit_json(sourceless / "metadata.json", lambda data: data.update(definition=None))
    for name in ("citation.json", "reference.json"):
        (sourceless / name).unlink(missing_ok=True)
    assert any(error.startswith("no source") for error in check.check_structure(sourceless)["errors"])
    stale = copied(tmp_path / "stale")
    edit_json(stale / "formulation.json", lambda data: data.update(generator_sha256="0" * 64))
    assert "formulation.json was made for another generator (its generator_sha256 differs)" in \
        check.check_structure(stale)["errors"]


def test_an_entry_that_records_no_model_passes_and_its_card_names_none(tmp_path):
    entry = copied(tmp_path)
    for name in ("metadata.json", "config.json", "formulation.json"):
        edit_json(entry / name, lambda data: data.update(model=None))
    assert check.check_structure(entry)["errors"] == []
    version = json.loads((entry / "metadata.json").read_text())["workflow_version"]
    assert [line for line in library.card(entry).splitlines() if line.startswith("- Written")] == [
        f"- Written with the OPTLIB workflow {version}."]
    assert site.summary(entry, "milp")["provenance"]["model"] is None
    edit_json(entry / "metadata.json", lambda data: data.update(model=""))
    assert "model in metadata.json must be a model name or null" in check.check_structure(entry)["errors"]


def test_the_contributor_record_is_checked_and_named(tmp_path):
    entry = copied(tmp_path)
    record = library.contributor_record("@octocat")
    assert record == {"github": "octocat", "contribution": "pull request"}
    (entry / "contributor.json").write_text(json.dumps(record))
    found = check.check_structure(entry)
    assert found["errors"] == [] and found["facts"]["contributor"] == "octocat" and found["notes"] == []
    requested = library.contributor_record(name="Jane Doe", contribution="issue request", issue=12)
    assert check.contributor_problems(requested) == []
    assert check.contributor_problems({"github": "@octocat", "contribution": "pull request"})
    assert check.contributor_problems({"github": "not a handle", "contribution": "pull request"})
    assert check.contributor_problems({"github": "octocat", "contribution": "email"})
    assert check.contributor_problems({"github": "octocat", "contribution": "pull request", "email": "a@b.c"}) == [
        "contributor.json holds unknown keys ['email']"]
    with pytest.raises(ValueError, match="GitHub handle or a name"):
        library.contributor_record()
    with pytest.raises(ValueError, match="positive number"):
        library.contributor_record("octocat", "issue request", issue=0)


def test_changed_paths_name_the_entries_they_fall_in():
    entries, others = check.entry_folders([
        "library/milp/knapsack/abc123def456/generator.py", "library/milp/knapsack/abc123def456/evidence/index.json",
        "library/miqp/qap/0123456789ab/contributor.json", "library/milp/index.json", "library/milp/README.md",
        "library/generate.py", "README.md"])
    assert entries == ["library/milp/knapsack/abc123def456", "library/miqp/qap/0123456789ab"]
    assert others == ["library/generate.py", "library/milp/README.md", "library/milp/index.json"]


def test_every_criterion_of_the_file_has_an_implementation_and_every_implementation_is_in_the_file():
    record = check.load_criteria()
    listed = [item["id"] for item in record["criteria"]]
    assert sorted(listed) == sorted(check.CRITERIA) and len(listed) == len(set(listed))
    ids = {item["id"] for item in site.collections(ROOT / "library")}
    assert set(record["reference_solvers"]) == ids and record["reference_solvers"]["sdp"] == ["brisk"]
    for item in record["criteria"]:
        assert set(item) == set(check.CRITERION_FIELDS) and item["action"] in check.ACTIONS
        assert item["collections"] == "all" or set(item["collections"]) <= ids
        assert {need for need in check.CRITERIA[item["id"]]["needs"]} <= {"reference", "scip", "presolve", "scaled"}
    # The file is the single source of the check's defaults.
    assert record["seeds"] == [1, 2] and record["time_limit_seconds"] == 60
    # Solve time at the defaults and a constant objective are no criteria; an integer program solved at the root and a
    # problem that stays easy at a larger scale fail.
    actions = {item["id"]: item["action"] for item in record["criteria"]}
    assert actions == {"identical-seeds": "fail", "infeasible-or-unbounded": "fail", "fragmented": "fail",
                       "presolve-collapse": "fail", "root-solved": "fail", "easy-at-scale": "fail",
                       "zero-solution": "warn"}


def test_a_malformed_criteria_file_is_refused(tmp_path):
    record = json.loads(check.TRIVIALITY.read_text())
    broken = copy.deepcopy(record)
    broken["criteria"][0]["action"] = "block"
    broken["criteria"][1].pop("rationale")
    broken["criteria"][2]["threshold"] = {"share": "10%"}
    broken["criteria"].append(copy.deepcopy(record["criteria"][0]))
    broken["criteria"].append({**copy.deepcopy(record["criteria"][-1]), "id": "slow-solve"})
    path = tmp_path / "triviality.json"
    path.write_text(json.dumps(broken))
    with pytest.raises(ValueError) as error:
        check.load_criteria(path)
    message = str(error.value)
    assert "identical-seeds: action must be one of fail, warn" in message
    assert "infeasible-or-unbounded: lacks rationale" in message
    assert "fragmented: threshold must be null or an object of numbers" in message
    assert "identical-seeds: the id appears more than once" in message
    assert "slow-solve: no function of scripts/check_contribution.py measures it" in message


def mps_blocks(path: Path, blocks: int, size: int = 2, quadratic: tuple = ()) -> Path:
    """A MILP in free MPS made of ``blocks`` independent knapsack rows over ``size`` variables each, with optional
    QUADOBJ terms (pairs of variable names)."""
    rows = [f" L  cap{block}" for block in range(blocks)]
    columns = [f"    x{block}_{item}  obj  {item + 1}  cap{block}  {item + 2}"
               for block in range(blocks) for item in range(size)]
    lines = ["NAME          blocks", "ROWS", " N  obj", *rows, "COLUMNS", "    MARKER    'MARKER'  'INTORG'", *columns,
             "    MARKER    'MARKER'  'INTEND'", "RHS", *[f"    RHS  cap{block}  3" for block in range(blocks)], "BOUNDS",
             *[f" UP BND  x{block}_{item}  1" for block in range(blocks) for item in range(size)]]
    if quadratic:
        lines += ["QUADOBJ", *[f"    {first}  {second}  1.5" for first, second in quadratic]]
    path.write_text("\n".join(lines + ["ENDATA"]) + "\n")
    return path


def sdpa_file(path: Path, order: int, objective: list, constraints: list) -> Path:
    """An SDPA file with one block of the given order: the objective's entries (i, j, value) and each constraint's."""
    lines = ['"a test model', str(len(constraints)), "1", str(order), " ".join("1" for _ in constraints)]
    lines += [f"0 1 {i} {j} {value}" for i, j, value in objective]
    lines += [f"{number} 1 {i} {j} {value}" for number, entries in enumerate(constraints, start=1)
              for i, j, value in entries]
    path.write_text("\n".join(lines) + "\n")
    return path


def case_of(collection: str, models: dict, **options):
    return check.Case(collection, models, 60.0, check.load_criteria(), **options)


def finding(findings: list, name: str) -> dict:
    return next(item for item in findings if item["id"] == name)


def test_the_fragmented_criterion_finds_independent_blocks_of_an_mps_file(tmp_path):
    two = check.mps_structure(mps_blocks(tmp_path / "two.mps", 2))
    assert two["variables"] == 4 and two["constraints"] == 2 and two["components"] == 2
    assert two["largest_share"] == 0.5 and two["objective_nonzeros"] == 4
    threshold = check.load_criteria()["criteria"][2]["threshold"]
    assert check.fragmented(case_of("milp", {1: tmp_path / "two.mps"}), threshold)["met"] is False
    many = mps_blocks(tmp_path / "many.mps", 20)  # 20 parts of 2 of 40 variables: the largest holds 5%
    found = check.fragmented(case_of("milp", {1: many}), threshold)
    assert found["met"] is True and found["value"] == "seed 1: the largest of 20 components holds 2 of 40 variables (5.0%)"
    # Off-diagonal terms of the quadratic objective join the parts they link; a diagonal term joins nothing.
    chain = [(f"x{block}_1", f"x{block + 1}_0") for block in range(19)] + [("x0_0", "x0_0")]
    joined = check.mps_structure(mps_blocks(tmp_path / "joined.qps", 20, quadratic=chain))
    assert joined["components"] == 1 and joined["largest_share"] == 1.0 and joined["quadratic_nonzeros"] == 20
    assert check.fragmented(case_of("miqp", {1: tmp_path / "joined.qps"}), threshold)["met"] is False


def test_the_fragmented_criterion_splits_an_sdpa_block_by_its_sparsity_pattern(tmp_path):
    threshold = check.load_criteria()["criteria"][2]["threshold"]
    diagonal = [[(i, i, 1.0)] for i in range(1, 9)]
    # An 8 by 8 block whose objective links 1-2, 3-4, 5-6 and 7-8: four parts of order 2, three variables each.
    pairs = [(1, 2, 1.0), (3, 4, 1.0), (5, 6, 1.0), (7, 8, 1.0)]
    split = check.sdpa_structure(sdpa_file(tmp_path / "split.dat-s", 8, pairs, diagonal))
    assert (split["parts"], split["largest_part"], split["largest_block"]) == (4, 2, 8)
    assert split["components"] == 4 and split["variables"] == 12 and split["largest_share"] == 0.25
    found = check.fragmented(case_of("sdp", {1: tmp_path / "split.dat-s"}), threshold)
    assert found["met"] is True and "semidefinite blocks of order up to 8 form 4 parts of order up to 2" in found["value"]
    # A trace constraint joins the parts into one component, but the block still falls apart into parts of order 2.
    trace = check.sdpa_structure(sdpa_file(tmp_path / "trace.dat-s", 8, pairs, [[(i, i, 1.0) for i in range(1, 9)]]))
    assert trace["components"] == 1 and trace["largest_share"] == 1.0 and trace["largest_part"] == 2
    assert check.fragmented(case_of("sdp", {1: tmp_path / "trace.dat-s"}), threshold)["met"] is True
    # A dense objective keeps the block whole.
    dense = [(i, j, 1.0) for i in range(1, 9) for j in range(i + 1, 9)]
    whole = sdpa_file(tmp_path / "whole.dat-s", 8, dense, diagonal)
    assert check.sdpa_structure(whole)["largest_part"] == 8
    assert check.fragmented(case_of("sdp", {1: whole}), threshold)["met"] is False


def test_the_identical_seeds_criterion_compares_the_models_without_comments_and_names(tmp_path):
    first = mps_blocks(tmp_path / "1.mps", 3)
    second = tmp_path / "2.mps"
    second.write_bytes(first.read_bytes())
    found = check.identical_seeds(case_of("milp", {1: first, 2: second}), {})
    assert found["met"] is True and found["value"] == "seeds 1 and 2 write the same model (byte-identical files)"
    # Another NAME line, a comment and other names: the same model.
    renamed = first.read_text().replace("NAME          blocks", "NAME          seed2").replace("cap", "row_")
    second.write_text("* written for seed 2\n" + renamed)
    found = check.identical_seeds(case_of("milp", {1: first, 2: second}), {})
    assert found["met"] is True and found["value"].endswith("(equal apart from comments and names)")
    second.write_text(first.read_text().replace("cap1  3", "cap1  4"))
    assert check.identical_seeds(case_of("milp", {1: first, 2: second}), {})["met"] is False
    # SDPA comment lines differ between seeds; the numbers decide.
    one = sdpa_file(tmp_path / "1.dat-s", 3, [(1, 2, 1.0)], [[(1, 1, 1.0)]])
    two = tmp_path / "2.dat-s"
    two.write_text(one.read_text().replace('"a test model', '"seed 2'))
    assert check.identical_seeds(case_of("sdp", {1: one, 2: two}), {})["met"] is True
    two.write_text(one.read_text().replace("0 1 1 2 1.0", "0 1 1 2 2.0"))
    assert check.identical_seeds(case_of("sdp", {1: one, 2: two}), {})["met"] is False


def test_the_solve_criteria_read_the_reference_solve_and_fall_back_to_scip(monkeypatch, tmp_path):
    results, calls = {}, []

    def fake(path, solver, limit):
        calls.append((path.name, solver))
        return {"solver": "scip" if solver == "presolve" else solver, "version": "1",
                **results.get((path.name, solver), results.get(path.name, {}))}

    monkeypatch.setattr(check, "solve", fake)
    models = {1: mps_blocks(tmp_path / "1.mps", 2), 2: mps_blocks(tmp_path / "2.mps", 3)}
    results.update({
        "1.mps": {"status": "optimal", "seconds": 0.4, "nodes": 1, "largest_value": 1.0},
        "2.mps": {"status": "time_limit", "seconds": 60.0, "nodes": 900, "largest_value": 1.0},
        ("1.mps", "presolve"): {"status": "unknown", "seconds": 0.1, "variables": 4, "remaining_variables": 4},
        ("2.mps", "presolve"): {"status": "unknown", "seconds": 0.1, "variables": 6, "remaining_variables": 6}})
    findings = check.triviality(case_of("milp", models), check.load_criteria())
    assert [item["id"] for item in findings] == [item["id"] for item in check.load_criteria()["criteria"]]
    results_of = {item["id"]: item["result"] for item in findings}
    # A MILP that SCIP closes at the root fails; a quick solve at the defaults is no criterion; a case without its
    # entry has no scale ladder to measure.
    assert results_of == {"identical-seeds": "pass", "infeasible-or-unbounded": "pass", "fragmented": "pass",
                          "presolve-collapse": "pass", "root-solved": "fail", "easy-at-scale": "not checked",
                          "zero-solution": "pass"}
    assert finding(findings, "root-solved")["value"].startswith("seed 1: SCIP optimal in 0.40 s, 1 node;")
    # HiGHS solves the reference, SCIP the root-node criterion of a MILP, SCIP's presolve each seed: once each.
    assert sorted(calls) == sorted((name, solver) for name in ("1.mps", "2.mps")
                                   for solver in ("highs", "scip", "presolve"))
    # An infeasible seed that SCIP confirms fails; a presolve that decides the model or keeps under 5% of the variables
    # fails.
    results["2.mps"] = {"status": "infeasible", "seconds": 0.1}
    results[("1.mps", "presolve")] = {"status": "unknown", "seconds": 0.1, "variables": 100, "remaining_variables": 4}
    findings = check.triviality(case_of("milp", models), check.load_criteria())
    assert finding(findings, "infeasible-or-unbounded")["result"] == "fail"
    assert finding(findings, "infeasible-or-unbounded")["value"].endswith(
        "seed 2: HiGHS infeasible in 0.10 s, confirmed by SCIP infeasible in 0.10 s")
    assert finding(findings, "presolve-collapse")["result"] == "fail"
    # A verdict that SCIP refutes does not count: a finite bound refutes unboundedness, a solution infeasibility.
    results["2.mps"] = {"status": "unbounded", "seconds": 16.4}
    results[("2.mps", "scip")] = {"status": "time_limit", "seconds": 60.0, "objective": 0.0764, "dual_bound": -0.2236}
    found = finding(check.triviality(case_of("milp", models), check.load_criteria()), "infeasible-or-unbounded")
    assert found["result"] == "pass" and found["value"].endswith(
        "seed 2: HiGHS unbounded in 16.40 s, refuted by SCIP time limit in 60.00 s with objective 0.0764 and bound -0.2236")
    results[("2.mps", "scip")] = {"status": "time_limit", "seconds": 60.0, "objective": None, "dual_bound": None}
    found = finding(check.triviality(case_of("milp", models), check.load_criteria()), "infeasible-or-unbounded")
    assert found["result"] == "fail" and found["value"].endswith("not refuted by SCIP time limit in 60.00 s")
    results["2.mps"] = {"status": "infeasible", "seconds": 0.1}
    del results[("2.mps", "scip")]
    assert "keeps 4 of 100 variables (4.0%)" in finding(findings, "presolve-collapse")["value"]
    results[("1.mps", "presolve")] = {"status": "optimal", "seconds": 0.1, "variables": 100, "remaining_variables": 0}
    assert finding(check.triviality(case_of("milp", models), check.load_criteria()),
                   "presolve-collapse")["value"].startswith("seed 1: SCIP's presolve ends optimal")
    # A solve HiGHS ends with an error goes to SCIP; an all-zero optimum warns; an MIQP's SCIP solve is reused.
    calls.clear()
    results["1.mps"] = {"status": "other", "raw_status": "Solve error", "seconds": 4.0}
    results[("1.mps", "scip")] = {"status": "optimal", "seconds": 3.0, "nodes": 12, "largest_value": 0.0}
    findings = check.triviality(case_of("convex-qp", {1: models[1]}), check.load_criteria())
    assert finding(findings, "zero-solution")["result"] == "warn"
    assert "(HiGHS ended with Solve error; next solver instead)" in finding(findings, "zero-solution")["value"]
    assert finding(findings, "root-solved")["value"] == "applies to milp, miqp, not convex-qp"
    findings = check.triviality(case_of("miqp", {1: models[1]}), check.load_criteria())
    assert finding(findings, "root-solved")["result"] == "pass" and ("1.mps", "highs") not in calls[2:]
    assert calls.count(("1.mps", "scip")) == 2  # once for convex-qp's fallback, once for the MIQP, reused by root-solved
    # A solve that fails leaves its criteria unmeasured.
    results[("1.mps", "scip")] = {"error": "SCIP could not read the model"}
    found = finding(check.triviality(case_of("miqp", {1: models[1]}), check.load_criteria()), "zero-solution")
    assert found["result"] == "not checked" and found["value"] == "seed 1: SCIP failed: SCIP could not read the model"


def test_brisk_solves_the_sdp_collection_s_models_for_the_criteria(monkeypatch, tmp_path):
    calls = []

    def fake(path, solver, limit):
        calls.append((path.name, solver))
        return {"solver": solver, "version": "1.7", "status": "optimal", "seconds": 0.4, "largest_value": 0.5}

    monkeypatch.setattr(check, "solve", fake)
    record = check.load_criteria()
    assert check.reference_solvers("sdp", record) == ["brisk"]
    models = {seed: sdpa_file(tmp_path / f"{seed}.dat-s", 3, [(1, 2, float(seed))], [[(1, 1, 1.0)], [(2, 3, 1.0)]])
              for seed in (1, 2)}
    findings = check.triviality(case_of("sdp", models), record)
    shown = {item["id"]: (item["result"], item["value"]) for item in findings}
    assert shown["identical-seeds"] == ("pass", "each seed writes a different model")
    assert shown["fragmented"][0] == "pass" and "constant-objective" not in shown and "quick-solve" not in shown
    assert shown["infeasible-or-unbounded"] == ("pass", "seed 1: BRISK optimal in 0.40 s; seed 2: BRISK optimal in 0.40 s")
    assert shown["zero-solution"][0] == "pass"
    assert shown["presolve-collapse"] == ("not checked", "applies to milp, convex-qp, nonconvex-qp, miqp, qubo, not sdp")
    assert sorted(calls) == [("1.dat-s", "brisk"), ("2.dat-s", "brisk")]  # one solve a seed, read by every criterion
    # The summary of the entry lists every criterion with its result and what it measured.
    lines = [check.criterion_line(item) for item in findings]
    assert len(lines) == len(record["criteria"])
    assert lines[1] == "pass        infeasible-or-unbounded  seed 1: BRISK optimal in 0.40 s; seed 2: BRISK optimal in 0.40 s"
    assert check.criteria_header("sdp", record, 60) == \
        "criteria of library/triviality.json; reference solver BRISK, one thread, 60 s per solve"
    # An infeasible SDP fails; with no second solver nothing confirms or refutes it.
    monkeypatch.setattr(check, "solve", lambda path, solver, limit: {"solver": solver, "status": "infeasible",
                                                                      "seconds": 25.3})
    found = finding(check.triviality(case_of("sdp", models), record), "infeasible-or-unbounded")
    assert found["result"] == "fail" and found["value"].startswith("seed 1: BRISK infeasible in 25.30 s")
    # A collection without a reference solver runs the solver-free criteria alone.
    monkeypatch.setattr(check, "solve", lambda *args: pytest.fail("nothing is solved"))
    bare = {**record, "reference_solvers": {**record["reference_solvers"], "sdp": []}}
    shown = {item["id"]: (item["result"], item["value"]) for item in check.triviality(
        check.Case("sdp", models, 60.0, bare), bare)}
    for name in ("infeasible-or-unbounded", "zero-solution"):
        assert shown[name] == ("not checked", "no reference solver for the sdp collection")
    assert check.criteria_header("sdp", bare, 60) == "criteria of library/triviality.json; no reference solver"


def test_the_largest_value_of_an_sdp_solution_reads_every_block(monkeypatch, tmp_path):
    path = tmp_path / "model.dat-s"
    monkeypatch.setattr(check, "solve_sdp", lambda path, solver, limit: {
        "solver": solver, "status": "optimal", "seconds": 0.1, "values": {"blocks": [[[0.5, -2.0], [-2.0, 1.0]], [0.0, 3.0]]}})
    found = check.solve_file(path, "brisk", 60.0)
    assert found["largest_value"] == 3.0 and found["solution_size"] == 6


def ladder(entry: Path, steps: list) -> Path:
    """An entry folder whose scale.json holds the steps (factor, variables[, nonzeros, quadratic nonzeros, build
    seconds])."""
    entry.mkdir(parents=True, exist_ok=True)
    keys = ("factor", "variables", "nonzeros", "quadratic_nonzeros", "seconds")
    (entry / "scale.json").write_text(json.dumps({"steps": [dict(zip(keys, step)) for step in steps]}))
    return entry


def test_easy_at_scale_takes_the_largest_step_of_the_ladder_within_the_bound(tmp_path):
    threshold = next(item for item in check.load_criteria()["criteria"] if item["id"] == "easy-at-scale")["threshold"]
    assert threshold == {"max_variables": 50000, "max_nonzeros": 1000000, "max_build_seconds": 60, "min_factor": 4,
                         "seconds": 1.0}
    entry = ladder(tmp_path / "a", [(0.5, 500), (1, 1000), (2, 2000), (4, 4000), (8, 8000), (16, 16000), (32, 64000)])
    assert check.scale_step(entry, threshold)[0]["factor"] == 16  # 32 has more than 50,000 variables
    # Defaults of 20,000 variables leave factors 1.5 and 2 within the bound: the largest of them.
    entry = ladder(tmp_path / "b", [(1, 20000), (1.5, 30000), (2, 40000), (3, 60000), (4, 80000)])
    assert check.scale_step(entry, threshold)[0]["factor"] == 2
    # A dense quadratic objective past a million nonzeros, or a build past a minute, leaves a step out.
    entry = ladder(tmp_path / "q", [(1, 48, 0, 1128, 0.01), (24, 1152, 0, 662976, 4.2), (32, 1536, 0, 1178880, 16.6),
                                    (48, 2304, 900, 0, 75.0)])
    assert check.scale_step(entry, threshold)[0]["factor"] == 24
    entry = ladder(tmp_path / "c", [(0.5, 30000), (1, 60000), (2, 120000, 500000, 0, 3.0)])
    step, reason = check.scale_step(entry, threshold)
    assert step is None and reason == "no step of the scale ladder above factor 1 has at most 50,000 variables, " \
                                      "1,000,000 nonzeros and 60 s of build time (factor 2: 120,000 variables, " \
                                      "500,000 nonzeros, 3 s)"
    assert check.scale_step(tmp_path / "none", threshold) == (None, "the entry has no scale ladder (scale.json)")


def test_easy_at_scale_solves_seed_1_at_the_chosen_factor_with_the_reference_solver(monkeypatch, tmp_path):
    entry = ladder(tmp_path / "library" / "milp" / "knap" / "abc", [(1, 100), (4, 400), (8, 800), (64, 64000)])
    made, solved = [], {}

    def fake_generate(entry, out, seeds, scale=None):
        made.append((seeds, scale))
        folder = out / "knap" / f"seed_{seeds[0]}"
        folder.mkdir(parents=True)
        mps_blocks(folder / "model.mps", 2)
        return {"folders": {seeds[0]: folder}, "seconds": 0.5, "files": ["model.mps"]}

    monkeypatch.setattr(check, "generate", fake_generate)
    monkeypatch.setattr(check, "solve", lambda path, solver, limit: {"solver": solver, "version": "1",
                                                                      **solved.get(solver, {})})
    models = {seed: mps_blocks(tmp_path / f"{seed}.mps", 2 + seed) for seed in (1, 2)}
    record = check.load_criteria()
    solved["highs"] = {"status": "optimal", "seconds": 0.3, "nodes": 1}
    found = check.easy_at_scale(check.Case("milp", models, 60.0, record, entry=entry), {"seconds": 1.0})
    assert found["met"] is True and made == [((1,), 8)]
    assert found["value"] == "factor 8 (800 variables), seed 1: HiGHS optimal in 0.30 s, 1 node"
    assert found["seeds"]["1"]["factor"] == 8 and found["seeds"]["1"]["solve"]["solver"] == "highs"
    solved["highs"] = {"status": "optimal", "seconds": 7.5, "nodes": 4210}
    found = check.easy_at_scale(check.Case("milp", models, 60.0, record, entry=entry), {"seconds": 1.0})
    assert found["met"] is False and found["value"].endswith("HiGHS optimal in 7.50 s, 4,210 nodes")
    # HiGHS ending with an error goes to SCIP, as at the defaults.
    solved.update(highs={"status": "other", "raw_status": "Solve error"}, scip={"status": "time_limit", "seconds": 60.0,
                                                                              "nodes": 99})
    found = check.easy_at_scale(check.Case("milp", models, 60.0, record, entry=entry), {"seconds": 1.0})
    assert found["met"] is False and "SCIP time limit in 60.00 s (HiGHS ended with Solve error" in found["value"]
    # Without a ladder the criterion is not checked; the summary names the reason.
    found = finding(check.triviality(check.Case("milp", models, 60.0, record, entry=tmp_path / "bare"), record),
                    "easy-at-scale")
    assert found == {"id": "easy-at-scale", "action": "fail", "result": "not checked", "seeds": {},
                     "value": "the entry has no scale ladder (scale.json)"}


def test_the_audit_writes_its_reports_and_resumes(monkeypatch, tmp_path):
    record = check.load_criteria()
    entries = [tmp_path / "library" / "milp" / "a" / "111", tmp_path / "library" / "sdp" / "b" / "222"]

    def audited(entry, limit, seeds):
        collection = Path(entry).parts[-3]
        findings = [{"id": item["id"], "action": item["action"], "seeds": {},
                     "result": item["action"] if item["id"] == "fragmented" and collection == "sdp" else "pass",
                     "value": "measured"} for item in record["criteria"]]
        return {"entry": check.entry_name(Path(entry)), "collection": collection, "generation": None,
                "criteria": findings, "seconds": 1.0}

    monkeypatch.setattr(check, "audit_entry", audited)
    monkeypatch.setattr(check.concurrent.futures, "ProcessPoolExecutor", check.concurrent.futures.ThreadPoolExecutor)
    report = check.audit(entries, tmp_path / "out", workers=2, limit=60.0, seeds=(1, 2))
    assert report["entries_failing"] == ["sdp/b/222"] and report["summary"]["fragmented"]["counts"]["fail"] == 1
    markdown = (tmp_path / "out" / check.AUDIT_MARKDOWN).read_text()
    assert "| fragmented | fail | largest_component_share 0.1, psd_component_order 4 | 1 | 0 | 1 | 0 |" in markdown
    assert "| sdp/b/222 | . | . | F | . | . | . | . | 1 |" in markdown
    assert json.loads((tmp_path / "out" / check.AUDIT_JSON).read_text())["entries_audited"] == 2
    monkeypatch.setattr(check, "audit_entry", lambda *args: pytest.fail("a finished entry is not audited again"))
    assert check.audit(entries, tmp_path / "out", workers=2, limit=60.0, seeds=(1, 2))["entries_audited"] == 2


def test_the_check_reads_its_defaults_from_the_criteria_file_and_installs_the_pinned_solvers():
    from instance_factory import solvers

    workflow = (ROOT / ".github" / "workflows" / "check-contribution.yml").read_text()
    assert solvers.OPTIONAL["highs"]["requirement"] in workflow and "requirements.lock" in workflow
    assert "pull_request_target" not in workflow and "${{ secrets" not in workflow
    assert "on:\n  pull_request:\n    paths: ['library/**']\n\npermissions:\n  contents: read\n" in workflow
    assert "scripts/check_contribution.py" in workflow
    record = check.load_criteria()
    used = {name for names in record["reference_solvers"].values() for name in names}
    # HiGHS from the workflow's pin, SCIP from requirements.lock, BRISK built at its pinned commit.
    assert used == {"highs", "scip", "brisk"}
    assert solvers.BRISK_COMMIT in workflow and "actions/cache@" in workflow and "solvers install brisk" in workflow
    assert "-march=native" not in workflow and "OPTLIB_BRISK" in workflow


def published_run(tmp_path: Path, entry: Path, *, collection: str | None = None, drop: tuple = ()) -> Path:
    """An accepted run whose publish stage made ``entry`` (copied into publish/library)."""
    run = tmp_path / "run"
    meta = json.loads((entry / "metadata.json").read_text())
    published = run / "publish" / "library" / meta["collection"] / meta["family_id"] / meta["version"]
    shutil.copytree(entry, published)
    for name in drop:
        (published / name).unlink()
    shutil.copy2(entry / "generator.py", run / "generator.py")
    (run / "summary.json").write_text(json.dumps({"success": True, "generator_sha256": meta["generator_sha256"],
                                                  **({"qp_collection": collection} if collection else {})}))
    (run / "publish" / "report.json").write_text(json.dumps({
        "entry": published.relative_to(run).as_posix(),
        "steps": [{"step": "entry", "status": "done"}, {"step": "scale", "status": "failed" if drop else "done"}]}))
    return run


def test_install_puts_the_published_entry_in_its_collection_with_its_contributor(tmp_path, capsys):
    entry = copied(tmp_path / "source")
    meta = json.loads((entry / "metadata.json").read_text())
    run = published_run(tmp_path, entry)
    collection = tmp_path / "library" / "milp"
    collection.mkdir(parents=True)
    shutil.copy2(ROOT / "library" / "collections.json", collection.parent / "collections.json")
    shutil.copy2(ROOT / "library" / "generate.py", collection.parent / "generate.py")
    library.main(["install", str(run), "--library", str(collection), "--contributor", "octocat"])
    assert capsys.readouterr().out.startswith("Installed ")
    target = collection / meta["family_id"] / meta["version"]
    assert json.loads((target / "contributor.json").read_text()) == {"github": "octocat", "contribution": "pull request"}
    assert json.loads((target / "metadata.json").read_text()) == meta
    assert (target / "README.md").read_text() == library.card(target)
    found = check.check_structure(target)
    assert found["errors"] == [] and found["facts"]["contributor"] == "octocat"
    assert not (collection / "index.json").exists()  # a pull request leaves the index and the catalog to the merge
    with pytest.raises(ValueError, match="already exists"):
        library.install(run, collection)
    # Under another family name: the metadata and the README name it.
    renamed = library.install(run, collection, family="Renamed problem", catalog=True)
    assert renamed == collection / "renamed-problem" / meta["version"]
    assert json.loads((renamed / "metadata.json").read_text())["id"] == f"renamed-problem/{meta['version']}"
    assert "python library/generate.py renamed-problem" in (renamed / "README.md").read_text()
    assert json.loads((collection / "index.json").read_text())["count"] == 2 and (collection / "README.md").is_file()
    assert check.check_structure(renamed)["errors"] == []


def test_install_refuses_an_incomplete_page_and_follows_the_measured_collection(tmp_path):
    entry = copied(tmp_path / "source")
    meta = json.loads((entry / "metadata.json").read_text())
    incomplete = published_run(tmp_path / "incomplete", entry, drop=("scale.json",))
    with pytest.raises(ValueError, match=r"lacks scale.json; the publish steps scale failed\. Run them again: "
                                         r"python -m instance_factory publish --run-dir .* --failed"):
        library.install(incomplete, tmp_path / "library" / "milp")
    # A QP run made for one collection whose validated model measures another is installed in the measured one.
    measured = published_run(tmp_path / "measured", entry, collection="miqp")
    with pytest.raises(ValueError, match="belongs to the miqp collection, not milp"):
        library.install(measured, tmp_path / "library" / "milp")
    target = library.install(measured, tmp_path / "library" / "miqp")
    assert json.loads((target / "metadata.json").read_text())["collection"] == "miqp"
    assert target == tmp_path / "library" / "miqp" / meta["family_id"] / meta["version"]
    unpublished = published_run(tmp_path / "unpublished", entry)
    (unpublished / "publish" / "report.json").unlink()
    with pytest.raises(ValueError, match="has no published entry; publish it with"):
        library.install(unpublished, tmp_path / "library" / "milp")


def test_the_website_the_download_and_publicize_ignore_the_contributor_record(tmp_path):
    entry = copied(tmp_path)
    record = {"github": "octocat", "contribution": "pull request"}
    (entry / "contributor.json").write_text(json.dumps(record, indent=2) + "\n")
    assert publicize.publicize(entry) == {}
    assert json.loads((entry / "contributor.json").read_text()) == record
    spec = importlib.util.spec_from_file_location("export_library", ROOT / "scripts" / "export_library.py")
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    index = exporter.export(entry.parents[2], tmp_path / "public")
    shown = next(item for item in index["entries"] if item["family"] == entry.parent.name)
    assert "octocat" not in json.dumps(shown) and "contributor" not in json.dumps(shown)
    with zipfile.ZipFile(tmp_path / "public" / "milp" / shown["family"] / f"{shown['family']}.zip") as bundle:
        assert not any(name.endswith("contributor.json") for name in bundle.namelist())
    library.rebuild_index(entry.parents[1])
    assert "octocat" not in (entry.parents[1] / "index.json").read_text()
    assert "octocat" not in library.card(entry)
    assert hashlib.sha256((entry / "generator.py").read_bytes()).hexdigest() == \
        json.loads((entry / "metadata.json").read_text())["generator_sha256"]


def test_the_website_export_copies_the_criteria_file(tmp_path):
    entry = copied(tmp_path)
    shutil.copy2(ROOT / "library" / "triviality.json", entry.parents[2] / "triviality.json")
    spec = importlib.util.spec_from_file_location("export_library", ROOT / "scripts" / "export_library.py")
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    exporter.export(entry.parents[2], tmp_path / "public")
    assert (tmp_path / "public" / "triviality.json").read_bytes() == (ROOT / "library" / "triviality.json").read_bytes()
