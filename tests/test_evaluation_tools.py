"""Library, dataset export, benchmark reports, calibration search and compute orchestration."""
import copy
import gzip
import hashlib
import json
import shutil
import time
import threading
import os
import subprocess
import sys
from pathlib import Path

import pytest

from instance_factory import benchmark, calibrate, compute, dataset, generic_prompts, library, lint, machine, workflow
from instance_factory.llm import TruncatedOutput


PARAMETER_FINDINGS = lint.parameter_findings


@pytest.fixture(autouse=True)
def toy_generators_ignore_their_parameters(monkeypatch):
    """The toy generators here ignore their declared parameters; the parameter rule has its own tests."""
    monkeypatch.setattr(lint, "parameter_findings", lambda tree, schema: [])

CODE = "def generate_data(seed, profile):\n    return {'seed': seed}\n\ndef build_model(data):\n    return None\n"
MPS = "NAME m\nROWS\n N obj\n L c\nCOLUMNS\n    x obj 1 c 1\nRHS\n    RHS c {rhs}\nBOUNDS\n UP BND x 4\nENDATA\n"


def accepted_run(root: Path, title="Lot sizing", miplib="lotsize", seeds=(1, 2), tier="easy") -> Path:
    run = root / title.replace(" ", "_")
    (run / "evidence").mkdir(parents=True)
    (run / "generator.py").write_text(CODE)
    instances = []
    for seed in seeds:
        directory = run / "attempt_0/instances" / f"seed_{seed}"
        directory.mkdir(parents=True)
        (directory / "model.mps").write_text(MPS.format(rhs=seed))
        manifest = {"seed": seed, "generator_sha256": hashlib.sha256(CODE.encode()).hexdigest(), "profile": {"items": 4},
                    "model_matrix_sha256": f"{title}-{seed}", "dimensions": {"variables": 1, "constraints": 1, "nonzeros": 1},
                    "features": {"variable_types": {"binary": 0, "integer": 0, "continuous": 1}, "sense": "minimize",
                                 "constraint_classes": {"singleton": 1}},
                    "difficulty": {"tier": tier, "solve_seconds": 2.0, "nodes": 5},
                    "audit": {"objective": 0.0, "dual_bound": 0.0, "gap": 0.0}, "optimality_proven": True}
        (directory / "manifest.json").write_text(json.dumps(manifest))
        (directory / "solution.json").write_text(json.dumps({"objective": 0.0, "solver_status": "optimal", "values": {"x": 0.0}}))
        instances.append({"seed": seed, "directory": str(directory), "manifest": manifest})
    summary = {"success": True, "generator_sha256": hashlib.sha256(CODE.encode()).hexdigest(), "instances": instances,
               "accepted_attempt": 0, "usefulness": {"status": "passed", "tiers": {tier: len(seeds)}},
               "fidelity": {"structure_score": 0.9, "label": "close"}, "crosscheck": {"status": "agree"}}
    files = {"summary.json": summary, "config.json": {"instance": "custom", "model": "m", "seeds": list(seeds), "profile": {"items": 4},
                                                       "problem": {"title": title, "miplib_instance": miplib, "parameters": {"items": 4}},
                                                       "slurm": {"environment": "/env"}},
             "specification.json": {"family": "lot_sizing"}, "source_registry.json": {"sources": []},
             "parameter_schema.json": [{"name": "items", "type": "integer", "default": 4, "minimum": 2, "maximum": 40,
                                        "role": "size", "adjustable": True}],
             "evidence/index.json": [{"url": "https://example.org/p.pdf", "raw_path": "/x/raw", "text_path": "/x/text", "sha256": "abc"}]}
    for name, value in files.items():
        (run / name).write_text(json.dumps(value))
    return run


def test_library_entry_is_self_contained_and_indexed(tmp_path):
    run = accepted_run(tmp_path)
    calibration = tmp_path / "cal"
    calibration.mkdir()
    (calibration / "calibration.json").write_text(json.dumps({
        "generator_sha256": hashlib.sha256(CODE.encode()).hexdigest(), "parameter": "items", "status": "calibrated",
        "target_seconds": [10, 60], "recommended": {"value": 16}, "curve": [{"value": 4, "seconds": 1, "outcome": "too_easy"}]}))
    metadata = library.add(run, tmp_path / "lib", tags=["lot-sizing"], calibration=calibration)
    entry = tmp_path / "lib" / metadata["id"]
    assert metadata["family_id"] == "lotsize" and metadata["difficulty_curve"]["recommended"] == {"value": 16}
    for name in ("generator.py", "summary.json", "specification.json", "source_registry.json", "config.json", "parameter_schema.json"):
        assert (entry / name).is_file()
    evidence = json.loads((entry / "evidence/index.json").read_text())
    assert evidence[0]["snapshot_included"] is False and "raw_path" not in evidence[0]
    assert json.loads((tmp_path / "lib/index.json").read_text())["count"] == 1
    with pytest.raises(ValueError, match="already exists"):
        library.add(run, tmp_path / "lib")
    (run / "generator.py").write_text(CODE + "# edited\n")
    with pytest.raises(ValueError, match="matching generator"):
        library.add(run, tmp_path / "other")


def machine_records(run: Path) -> None:
    """What a run on a cluster records of the machine: the scheduler account and environment, node and job ids, the
    run's own paths, and a copy of the original instance."""
    config = json.loads((run / "config.json").read_text())
    config.update(slurm={"account": "example-account", "partition": "example-partition", "time": "00:05:00", "cpus": 2,
                         "memory": "2G", "python_module": "python/3.12.10", "environment": "/opt/example/env"},
                  compute={"max_cpus": 4}, reference={"name": "lotsize", "path": str(run / "reference/lotsize.mps.gz"),
                                                      "dimensions": {"variables": 1}})
    config["problem"]["source_urls"] = ["https://git.example.org/api/v4/groups/925/repository/files/model.stp/raw"]
    (run / "config.json").write_text(json.dumps(config))
    summary = json.loads((run / "summary.json").read_text())
    for item in summary["instances"]:
        item["manifest"]["slurm_job_id"] = "4242"
        (Path(item["directory"]) / "model_structure.json").write_text(json.dumps({"seed": item["seed"]}))
    summary.update(host="node017", slurm_job_id="4242", job_id="4242",
                   crosscheck={"status": "agree", "modules": [str(run / "attempt_0/independent_build_model.py")]},
                   problem_check={"status": "agree", "module": str(run / "attempt_0/problem_checker.py")},
                   note=f"logs in {run}/attempt_0/logs and /tmp/example-cache/job/output.log")
    (run / "summary.json").write_text(json.dumps(summary))
    (run / "final_recipe.json").write_text(json.dumps({"reuse_command": f"python run.py generate --config {run}/config.json "
                                                                         f"--generator {run}/generator.py --run-dir NEW"}))
    (run / "reference.json").write_text(json.dumps({"instance": "lotsize", "status": "retrieved", "sha256": "abc",
                                                    "url": "https://miplib.zib.de/WebData/instances/lotsize.mps.gz",
                                                    "path": str(run / "reference/lotsize.mps.gz")}))
    (run / "reference").mkdir()
    (run / "reference/lotsize.mps.gz").write_bytes(b"x")


def strings(value) -> list[str]:
    if isinstance(value, dict):
        return [text for key, item in value.items() for text in [str(key), *strings(item)]]
    if isinstance(value, list):
        return [text for item in value for text in strings(item)]
    return [value] if isinstance(value, str) else []


def test_an_added_entry_is_public_and_this_machine_keeps_where_it_was_built(tmp_path, monkeypatch):
    from instance_factory import datarules, formulation, publicize

    run = accepted_run(tmp_path)
    machine_records(run)
    metadata = library.add(run, tmp_path / "lib", extra={"selected_from": {"arm": "a", "run": str(run)}})
    entry = tmp_path / "lib" / metadata["id"]
    files = {path.relative_to(entry).as_posix(): json.loads(path.read_text()) for path in entry.rglob("*.json")}
    index = json.loads((tmp_path / "lib/index.json").read_text())
    for name, value in [*files.items(), ("index.json", index), ("returned", metadata)]:
        leaked = [text for text in strings(value)
                  if str(tmp_path) in text or text in ("node017", "4242", "example-account", "/opt/example/env")]
        assert not leaked, (name, leaked)
    assert "source_run" not in metadata and metadata["selected_from"] == {"arm": "a"}
    config, summary = files["config.json"], files["summary.json"]
    assert "slurm" not in config and "compute" not in config and config["reference"] == {
        "name": "lotsize", "dimensions": {"variables": 1}}
    assert config["resources"] == {"cpus": 2, "memory": "2G", "time": "00:05:00"}  # the jobs' size stays
    assert config["problem"]["source_urls"] == ["https://git.example.org/api/v4/groups/925/repository/files/model.stp/raw"]
    assert [item["directory"] for item in summary["instances"]] == ["attempt_0/instances/seed_1", "attempt_0/instances/seed_2"]
    assert summary["crosscheck"]["modules"] == ["attempt_0/independent_build_model.py"]
    assert summary["problem_check"]["module"] == "attempt_0/problem_checker.py"
    assert summary["note"] == "logs in attempt_0/logs and output.log"
    assert not {"host", "slurm_job_id", "job_id"} & set(summary) and "slurm_job_id" not in summary["instances"][0]["manifest"]
    assert files["final_recipe.json"]["reuse_command"] == (
        f"python run.py generate --config library/lib/lotsize/{metadata['version']}/config.json --generator "
        f"library/lib/lotsize/{metadata['version']}/generator.py --run-dir NEW_RUN_DIRECTORY")
    assert "path" not in files["reference.json"] and files["reference.json"]["sha256"] == "abc"
    # This machine still finds the run: the publish steps and library commands read it as before.
    assert publicize.source_run(entry) == run and datarules.source_of(entry) == run
    assert publicize.restored(entry, "summary.json") == json.loads((run / "summary.json").read_text())
    assert publicize.restored(entry, "config.json")["slurm"]["account"] == "example-account"
    assert publicize.restored(entry, "reference.json")["path"] == str(run / "reference/lotsize.mps.gz")
    assert formulation.built_models(entry, metadata["generator_sha256"]) == [{"seed": 1}, {"seed": 2}]
    assert publicize.publicize(entry) == {}  # already public
    # Another machine has the public entry only.
    monkeypatch.setenv("OPTLIB_PROVENANCE_DIR", str(tmp_path / "elsewhere"))
    assert publicize.source_run(entry) is None
    assert publicize.restored(entry, "summary.json") == summary
    with pytest.raises(ValueError, match="no record of the run"):
        datarules.source_of(entry)
    with pytest.raises(ValueError, match="no model built"):
        formulation.built_models(entry, metadata["generator_sha256"])


def test_publicize_rewrites_installed_entries_and_their_index(tmp_path, capsys):
    from instance_factory import publicize

    run = accepted_run(tmp_path)
    machine_records(run)
    library.add(run, tmp_path / "staging" / "milp")
    staged = next((tmp_path / "staging" / "milp").glob("*/*/metadata.json")).parent
    # An entry installed before entries were public: the run's files as they were, metadata naming the run.
    library_dir = tmp_path / "library"
    entry = library_dir / "milp" / staged.parent.name / staged.name
    shutil.copytree(staged, entry)
    for name in ("config.json", "summary.json", "final_recipe.json", "reference.json"):
        shutil.copy2(run / name, entry / name)
    meta = json.loads((entry / "metadata.json").read_text())
    (entry / "metadata.json").write_text(json.dumps({**meta, "source_run": str(run)}, indent=2) + "\n")
    (library_dir / "collections.json").write_text(json.dumps({"collections": [
        {"id": "milp", "acronym": "MILP", "title": "Mixed-integer linear programs", "form": "Linear.",
         "formulation": {"objective": "c^\\top x", "constraints": [], "domains": [{"latex": "x \\in \\mathbb{Z}^n"}]},
         "files": [{"name": "model.mps", "format": "MPS", "anchor": "mps", "description": "The model."}]},
        {"id": "sdp", "acronym": "SDP", "title": "Semidefinite programs", "form": "Semidefinite.",
         "formulation": {"objective": "\\langle C, X \\rangle", "constraints": [], "domains": [{"latex": "X \\succeq 0"}]},
         "files": [{"name": "model.dat-s", "format": "SDPA", "anchor": "dat-s", "description": "The model."}]}]}))
    publicize.record_file(entry).unlink()  # this machine knows the run from the entry's own metadata
    before = {path.relative_to(entry).as_posix(): json.loads(path.read_text()) for path in entry.rglob("*.json")}

    library.main(["publicize", "--all", "--library", str(library_dir), "--dry-run"])
    assert "would rewrite config.json, final_recipe.json, metadata.json, reference.json, summary.json" in capsys.readouterr().out
    assert json.loads((entry / "metadata.json").read_text())["source_run"] == str(run)  # a dry run writes nothing
    library.main(["publicize", "--all", "--library", str(library_dir)])
    assert "milp: 1 of 1 entries made public" in capsys.readouterr().out
    for path in [*entry.rglob("*.json"), library_dir / "milp/index.json"]:
        assert str(tmp_path) not in path.read_text() and "node017" not in path.read_text(), path
    assert json.loads((library_dir / "milp/index.json").read_text())["count"] == 1
    assert {name: publicize.restored(entry, name) for name in before} == before
    library.main(["publicize", staged.parent.name, "--library", str(library_dir / "milp")])
    assert "milp: 0 of 1 entries made public" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        library.main(["publicize", "--library", str(library_dir / "milp")])  # neither entries nor --all


def test_the_index_lists_public_metadata(tmp_path):
    run = accepted_run(tmp_path)
    metadata = library.add(run, tmp_path / "lib")
    entry = tmp_path / "lib" / metadata["id"]
    (entry / "metadata.json").write_text(json.dumps({**metadata, "source_run": str(run)}))  # written by an older version
    library.rebuild_index(tmp_path / "lib")
    assert [item.get("source_run") for item in json.loads((tmp_path / "lib/index.json").read_text())["entries"]] == [None]


def test_machine_settings_come_from_the_environment(tmp_path, monkeypatch):
    assert machine.credentials() is None and machine.scratch() == machine.ROOT / "cache"
    monkeypatch.setenv("OPTLIB_CREDENTIALS", str(tmp_path / "provider.json"))
    monkeypatch.setenv("OPTLIB_SCRATCH", str(tmp_path / "scratch"))
    assert machine.credentials() == tmp_path / "provider.json" and machine.scratch() == tmp_path / "scratch"
    config = {"slurm": {"time": "00:05:00", "cpus": 2}}
    assert compute.apply_profile(copy.deepcopy(config), {}) == config  # nothing set: nothing added
    monkeypatch.setenv("SBATCH_ACCOUNT", "example-account")
    monkeypatch.setenv("SBATCH_PARTITION", "example-partition")
    monkeypatch.setenv("OPTLIB_ENVIRONMENT", "/opt/example/env")
    filled = compute.apply_profile(copy.deepcopy(config), {})
    assert filled["slurm"] == {**config["slurm"], "account": "example-account", "partition": "example-partition"}
    assert compute.settings(filled)["environment"] == "/opt/example/env"
    named = compute.apply_profile({"slurm": {"account": "own", "partition": "own-partition"}}, {"environment": "/opt/own"})
    assert named["slurm"] == {"account": "own", "partition": "own-partition"}
    assert compute.settings(named)["environment"] == "/opt/own"  # the configuration and the profile come first


def test_machine_settings_fall_back_to_their_earlier_names(tmp_path, monkeypatch):
    # A machine set up before the rename exports STRATUM_ variables; an OPTLIB_ variable wins over its earlier name.
    monkeypatch.setenv("STRATUM_CREDENTIALS", str(tmp_path / "earlier.json"))
    monkeypatch.setenv("STRATUM_LOGIN_HOSTS", "gateway")
    assert machine.credentials() == tmp_path / "earlier.json" and machine.setting("LOGIN_HOSTS") == "gateway"
    monkeypatch.setenv("OPTLIB_CREDENTIALS", str(tmp_path / "provider.json"))
    assert machine.credentials() == tmp_path / "provider.json"
    assert machine.setting("UNSET_EXAMPLE", "default") == "default"


def test_dataset_export_splits_by_family_uses_labels_and_can_withhold_seeds(tmp_path):
    first = accepted_run(tmp_path, "Lot sizing", "lotsize", seeds=(1, 2))
    second = accepted_run(tmp_path, "Air crew", "air05", seeds=(3,), tier="trivial")
    labels = tmp_path / "labels"
    labels.mkdir()
    sha = hashlib.sha256(MPS.format(rhs=1).encode()).hexdigest()
    (labels / "labels.json").write_text(json.dumps({"labels": {"1": {"mps_sha256": sha, "best_known_objective": -3.0,
        "best_dual_bound": -3.0, "gap": 0.0, "optimality_proven": True, "sense": "minimize", "agreement": {"status": "agree"}}}}))
    summary = dataset.export([first, second], tmp_path / "out", labels=[labels], test_families=["air05"], release="r1")
    out = tmp_path / "out"
    rows = [json.loads(line) for line in (out / "metadata.jsonl").read_text().splitlines()]
    assert summary["instances"] == 3 and summary["labeled"] == 1 and summary["splits"] == {"train": 2, "test": 1}
    by_id = {row["id"]: row for row in rows}
    assert by_id["lotsize-s1"]["best_known_objective"] == -3.0 and by_id["lotsize-s1"]["solver_agreement"] == "agree"
    assert by_id["air05-s3"]["split"] == "test" and by_id["air05-s3"]["difficulty_tier"] == "trivial"
    with gzip.open(out / by_id["lotsize-s2"]["file"], "rt") as handle:
        assert "RHS c 2" in handle.read()
    for line in (out / "checksums.sha256").read_text().splitlines():
        digest, name = line.split("  ")
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    assert "different generator families" in (out / "DATASET_CARD.md").read_text()
    hidden = dataset.export([first], tmp_path / "hidden", withhold_seeds=True, test_fraction=0)
    rows = [json.loads(line) for line in (tmp_path / "hidden/metadata.jsonl").read_text().splitlines()]
    assert hidden["instances"] == 2 and all(row["seed"] is None and "-s" not in row["id"] for row in rows)
    assert json.loads((tmp_path / "hidden/splits.json").read_text())["seed_disclosure"] == "withheld"


@pytest.mark.parametrize("message, category", [
    ("RuntimeError: LLM output truncated; increase max_tokens", "api_truncated"),
    ("ValueError: Task specification is not ready: []", "spec_not_ready"),
    ("ValueError: Agent review rejected implementation: {}", "review_rejected"),
    ("FamilyMismatch: constraint family cover has no rows", "family_mismatch"),
    ('{"error": {"type": "InfeasibleInstance", "message": "SCIP proved"}}', "infeasible_instance"),
    ('{"status": "inconclusive", "errors": ["No incumbent is available."]}', "no_incumbent"),
    ("ValueError: Disallowed generated import: os", "static_audit"),
    ("Distinct seeds produced an identical mathematical matrix: 3", "duplicate_instances"),
    ("something unexpected", "other"),
])
def test_failure_taxonomy(message, category):
    assert benchmark.categorize(message) == category


def write_events(run: Path, stages):
    lines = [json.dumps({"stage": stage, "time_utc": f"2026-11-08T10:{minute:02d}:00+00:00", **extra})
             for minute, (stage, extra) in enumerate(stages)]
    (run / "events.jsonl").write_text("\n".join(lines) + "\n")


def test_benchmark_report_counts_success_failures_tokens_and_quality(tmp_path):
    root = tmp_path / "bench"
    good = accepted_run(root / "lotsize", "rep_0")
    write_events(good, [("start", {}), ("validation_failed", {}), ("complete", {})])
    (good / "attempt_0/failure.json").write_text(json.dumps({"error": "ValueError: Agent review rejected implementation: "
                                                                      '{"approved": false, "issues": ["the planted '
                                                                      'feasibility witness is infeasible"]}',
                                                             "repair_scope": "full"}))
    (good / "attempt_0/sacct.txt").write_text("101|COMPLETED|0:0|00:02:30|1|10K|node\n101.batch|COMPLETED|0:0|00:02:30|1|10K|node\n")
    (good / "agent_trace").mkdir()
    (good / "agent_trace/01_specification.response.json").write_text(json.dumps({"usage": {"prompt_tokens": 1000, "completion_tokens": 200}}))
    summary = json.loads((good / "summary.json").read_text())
    summary["accepted_attempt"] = 1
    (good / "summary.json").write_text(json.dumps(summary))
    bad = root / "air05" / "rep_0"
    (bad / "attempt_0").mkdir(parents=True)
    (bad / "config.json").write_text(json.dumps({"model": "m"}))
    (bad / "attempt_0/failure.json").write_text(json.dumps({"error": '{"error": {"type": "InfeasibleInstance"}}'}))
    write_events(bad, [("start", {}), ("failed", {"error": "RuntimeError: Validation failed after 1 attempts"})])
    records = [{**benchmark.inspect(good), "task": "lotsize"}, {**benchmark.inspect(bad), "task": "air05"}]
    assert records[0]["compute_seconds"] == 150 and records[0]["tokens"]["input"] == 1000
    assert records[1]["failure_category"] == "infeasible_instance"
    result = benchmark.report(records, {"lotsize": {"problem_class": "production"}, "air05": {"problem_class": "covering"}},
                              price_in=1.0, price_out=2.0)
    overall = result["overall"]
    assert overall["success_rate"] == 0.5 and overall["first_attempt_success_rate"] == 0.0
    assert overall["mean_attempts_when_successful"] == 2 and overall["estimated_cost_usd"] == 0.0014
    assert overall["attempt_failure_categories"] == {"review_rejected": 1, "infeasible_instance": 1}
    assert result["by_class"]["production"]["useful_rate_among_successes"] == 1.0
    text = benchmark.markdown(result)
    assert "| infeasible_instance | 1 | 1 |" in text and "| lotsize | 1 | 100% |" in text


def test_attempt_counts_include_attempts_after_an_accepted_earlier_candidate(tmp_path):
    root = tmp_path / "bench"
    single = accepted_run(root / "lotsize", "rep_0")
    write_events(single, [("start", {}), ("complete", {})])
    fallback = accepted_run(root / "air05", "rep_0")
    write_events(fallback, [("start", {}), ("validation_failed", {}), ("validation_failed", {}), ("complete", {})])
    for name in ("attempt_0", "attempt_1", "attempt_2"):
        (fallback / name).mkdir(exist_ok=True)
        (fallback / name / "failure.json").write_text(json.dumps({"error": "ValueError: Agent review rejected implementation"}))
    records = [{**benchmark.inspect(run), "task": task} for run, task in ((single, "lotsize"), (fallback, "air05"))]
    assert [r["attempts_run"] for r in records] == [1, 3] and records[1]["accepted_attempt"] == 0
    overall = benchmark.report(records, {}, price_in=None, price_out=None)["overall"]
    assert overall["first_attempt_success_rate"] == 0.5 and overall["mean_attempts_per_run"] == 2
    assert overall["mean_attempts_when_successful"] == 2 and overall["earlier_candidate_acceptances"] == 1


def test_arms_are_planned_side_by_side_and_run_with_their_settings(tmp_path, monkeypatch):
    arms = {"base": {}, "families": {"family_check": "on"}}
    items = benchmark.plan([{"id": "lotsize"}, {"id": "air05"}], tmp_path, 2, arms)
    assert [(i["task"]["id"], i["repeat"], i["arm"]) for i in items[:4]] == [
        ("lotsize", 0, "base"), ("lotsize", 0, "families"), ("lotsize", 1, "base"), ("lotsize", 1, "families")]
    assert items[1]["run_dir"] == tmp_path / "families/lotsize/rep_0"
    base = tmp_path / "base.json"
    base.write_text(json.dumps({"model": "m", "max_repairs": 4}))
    commands = []

    class Process:
        returncode = 0
        def __init__(self, command, **kwargs):
            commands.append(command)
        def poll(self):
            return 0

    monkeypatch.setattr(benchmark.subprocess, "Popen", Process)
    monkeypatch.setattr(benchmark.time, "sleep", lambda seconds: None)
    benchmark.run([{"id": "lotsize", "title": "Lot sizing"}], tmp_path / "bench", 1, config=base,
                  credentials=tmp_path / "api.txt", concurrency=4, model=None, extra=[], arms=arms)
    assert [json.loads(Path(c[c.index("--config") + 1]).read_text()) for c in commands] == [
        {"model": "m", "max_repairs": 4}, {"model": "m", "max_repairs": 4, "family_check": "on"}]
    assert [c[c.index("--run-dir") + 1] for c in commands] == [str(tmp_path / "bench/base/lotsize/rep_0"),
                                                                str(tmp_path / "bench/families/lotsize/rep_0")]
    assert json.loads((tmp_path / "bench/benchmark.json").read_text())["arms"] == arms


def paired_record(task, repeat, success, attempts, tokens=1000):
    return {"task": task, "repeat": repeat, "state": "complete" if success else "failed", "success": success,
            "attempts_run": attempts, "usefulness": "passed" if success else None, "tokens": {"input": tokens, "output": 0},
            "wall_seconds": 60.0, "compute_seconds": 30.0}


def test_paired_comparison_counts_discordant_pairs_and_resamples_tasks():
    base = [paired_record("a", 0, True, 1), paired_record("a", 1, False, 5), paired_record("b", 0, True, 2),
            paired_record("b", 1, True, 3)]
    new = [paired_record("a", 0, True, 1), paired_record("a", 1, True, 2), paired_record("b", 0, True, 1),
           paired_record("b", 1, True, 1, tokens=3000)]
    result = benchmark.paired({"base": base, "new": new})
    comparison = result["comparisons"]["new"]
    assert comparison["pairs"] == 4 and comparison["tasks"] == 2
    success = comparison["metrics"]["success"]
    assert (success["base"], success["arm"], success["difference"]) == (0.75, 1.0, 0.25)
    assert 0 <= success["interval"][0] <= success["interval"][1] <= 0.5
    assert comparison["discordant"]["success"] == {"arm_better": 1, "base_better": 0, "p_value": 1.0}
    assert comparison["discordant"]["first_attempt"]["arm_better"] == 2
    assert comparison["metrics"]["attempts"]["difference"] == -1.5 and comparison["metrics"]["tokens"]["difference"] == 0.5
    text = benchmark.ab_markdown({"generated_utc": "now", "arms": {"base": {}, "new": {"family_check": "on"}},
                                  "summaries": {}, "paired": result})
    assert "| Success | 75% | 100% | +25 pts |" in text and "| a | 1/2 | 2/2 | 3.0 | 1.5 |" in text
    assert benchmark.sign_test(9, 1) == pytest.approx(0.0215, abs=1e-4) and benchmark.sign_test(0, 0) == 1.0


def card(valid, nontrivial=None, agree=None):
    nontrivial = valid if nontrivial is None else nontrivial
    agree = valid if agree is None else agree
    return {"code": True, "valid": valid, "nontrivial": valid and nontrivial, "agree": valid and agree}


def test_evaluate_scores_the_final_code_of_every_finished_run(tmp_path, monkeypatch):
    root = tmp_path / "bench"
    arms = {"base": {"agent": "direct"}, "full": {}}
    tasks = [{"id": "lotsize", "title": "Lot sizing", "description": "d"}, {"id": "air05", "title": "Air", "description": "d"}]
    items = benchmark.plan(tasks, root, 1, arms)
    accepted, failed, without, running = (item["run_dir"] for item in items)
    for run_dir, model in ((accepted, "m1"), (failed, "m2"), (without, "m3"), (running, "m4")):
        run_dir.mkdir(parents=True)
        (run_dir / "config.json").write_text(json.dumps({"model": model}))
    (accepted / "generator.py").write_text(CODE)
    write_events(accepted, [("start", {}), ("complete", {})])
    for name in ("attempt_0", "attempt_1"):
        (failed / name).mkdir()
        (failed / name / "generator.py").write_text(CODE + f"# {name}\n")
    write_events(failed, [("start", {}), ("failed", {"error": "RuntimeError: Validation failed after 2 attempts"})])
    write_events(without, [("start", {}), ("failed", {"error": "ValueError: Task specification is not ready"})])
    (running / "generator.py").write_text(CODE)
    write_events(running, [("start", {})])
    base = tmp_path / "base.json"
    base.write_text(json.dumps({"model": "default", "seeds": [1, 2], "crosscheck": "gate"}))
    jobs = []
    monkeypatch.setattr(benchmark, "_execute", lambda batch, concurrency: jobs.extend(batch))
    chosen = benchmark.evaluate(items, config=base, credentials=tmp_path / "api.txt", concurrency=2, extra=[], seeds=[7, 8, 9])
    assert [item["run_dir"] for item in chosen] == [accepted, failed]
    settings = [json.loads(Path(command[command.index("--config") + 1]).read_text()) for command, _, _ in jobs]
    assert [s["evaluate"]["code"] for s in settings] == [str(accepted / "generator.py"), str(failed / "attempt_1/generator.py")]
    assert all(s["agent"] == "evaluate" and s["seeds"] == [7, 8, 9] and s["max_repairs"] == 0 for s in settings)
    assert [s["model"] for s in settings] == ["m1", "m2"]
    assert [command[command.index("--run-dir") + 1] for command, _, _ in jobs] == [str(accepted / "evaluation"),
                                                                                  str(failed / "evaluation")]
    assert benchmark.evaluation(without) == {"code": False, "valid": False, "nontrivial": False, "agree": False,
                                             "status": "no_code"}
    assert benchmark.evaluation(running) is None and benchmark.evaluation(accepted) is None
    (accepted / "evaluation/attempt_0").mkdir(parents=True)
    (accepted / "evaluation/config.json").write_text("{}")
    (accepted / "evaluation/attempt_0/results.json").write_text(json.dumps({
        "success": True, "status": "passed", "usefulness": {"status": "passed"}, "crosscheck": {"status": "agree"},
        "fidelity": {"structure_score": 0.8}}))
    assert benchmark.evaluation(accepted) == {"code": True, "valid": True, "status": "passed", "nontrivial": True,
                                              "constant_objective": False, "agree": True, "contradicted": False,
                                              "crosscheck": "agree", "fidelity": 0.8}
    # A constant objective ranks nothing, so its instances do not count as non-trivial.
    (accepted / "evaluation/attempt_0/results.json").write_text(json.dumps({
        "success": True, "status": "passed", "usefulness": {"status": "passed"}, "crosscheck": {"status": "agree"},
        "objective_check": {"status": "constant"}}))
    assert benchmark.evaluation(accepted)["nontrivial"] is False and benchmark.evaluation(accepted)["constant_objective"]
    (accepted / "evaluation/attempt_0/results.json").write_text(json.dumps({
        "success": True, "status": "passed", "crosscheck": {"status": "disagree", "independents_agree": True}}))
    assert benchmark.evaluation(accepted)["contradicted"] is True
    (failed / "evaluation/attempt_0").mkdir(parents=True)
    (failed / "evaluation/config.json").write_text("{}")
    (failed / "evaluation/attempt_0/failure.json").write_text(json.dumps({"error": "SyntaxError: bad"}))
    assert benchmark.evaluation(failed)["status"] == "static_failure" and not benchmark.evaluation(failed)["valid"]


def test_paired_evaluation_metrics_use_the_runs_both_arms_had_evaluated():
    base = [{**paired_record("a", 0, False, 5), "evaluation": card(False)},
            {**paired_record("a", 1, True, 1), "evaluation": card(True, nontrivial=False)},
            {**paired_record("b", 0, True, 1), "evaluation": None}]
    new = [{**paired_record("a", 0, True, 2), "evaluation": card(True)},
           {**paired_record("a", 1, True, 1), "evaluation": card(True)},
           {**paired_record("b", 0, True, 1), "evaluation": card(True)}]
    comparison = benchmark.paired({"base": base, "new": new})["comparisons"]["new"]
    strict = comparison["metrics"]["eval_all"]
    assert strict["pairs"] == 2 and (strict["base"], strict["arm"]) == (0.0, 1.0)
    assert comparison["metrics"]["eval_valid"]["base"] == 0.5
    assert comparison["discordant"]["eval_all"] == {"arm_better": 2, "base_better": 0, "p_value": 0.5}
    assert comparison["metrics"]["success"]["pairs"] == 3
    plain = benchmark.paired({"base": [paired_record("a", 0, True, 1)], "new": [paired_record("a", 0, True, 1)]})
    assert not any(key.startswith("eval_") for key in plain["comparisons"]["new"]["metrics"])
    rates = benchmark._evaluation_rates([card(True), {**card(True, agree=False), "contradicted": True}, {**card(False), "code": False}])
    assert (rates["valid"], rates["valid_agreeing"], rates["valid_nontrivial_agreeing"]) == (0.6667, 0.3333, 0.3333)
    assert rates["contradicted_by_consensus"] == 0.3333


def test_the_heldout_suite_shares_no_task_or_problem_group_with_the_development_suite():
    development = benchmark.load_suite(Path(workflow.ROOT) / "benchmarks/miplib-suite.json")
    heldout = benchmark.load_suite(Path(workflow.ROOT) / "benchmarks/heldout-suite.json")
    assert len(heldout) == 30 and not {t["id"] for t in development} & {t["id"] for t in heldout}
    assert not {t.get("miplib_instance") for t in development} & {t.get("miplib_instance") for t in heldout} - {None}
    assert sum(t["problem_class"] == "other_without_skill" for t in heldout) == 9
    from instance_factory.problem import validate_problem
    for task in heldout:
        validate_problem(benchmark._problem(task))


def test_suite_file_is_valid_and_spans_classes():
    tasks = benchmark.load_suite(Path(workflow.ROOT) / "benchmarks/miplib-suite.json")
    assert len(tasks) >= 20 and len({t["problem_class"] for t in tasks}) >= 6
    assert any("miplib_instance" not in t for t in tasks)
    for task in tasks:
        from instance_factory.problem import validate_problem
        validate_problem(benchmark._problem(task))


def test_calibration_search_doubles_then_bisects_into_band():
    entry = {"type": "integer", "minimum": 2, "maximum": 400}
    seconds = lambda value: value ** 2 / 100

    def probe(value):
        time = seconds(value)
        return {"value": value, "outcome": "too_easy" if time < 10 else "in_band" if time <= 60 else "too_hard"}

    records = calibrate.search(probe, entry, 4, 10, 60, 10)
    assert [r["value"] for r in records][:4] == [4, 8, 16, 32] and records[-1]["outcome"] == "in_band"
    hard = calibrate.search(lambda v: {"value": v, "outcome": "too_hard"}, entry, 64, 10, 60, 10)
    assert [r["value"] for r in hard] == [64, 32, 16, 8, 4, 2]


def slurm_config():
    return {"instance": "custom", "compute": {"backend": "slurm"},
            "slurm": {"account": "example-account", "partition": "short", "time": "00:05:00", "memory": "2G",
                      "python_module": "python/3.12.10", "cpus": 1, "environment": "/opt/example/env"}}


def test_compute_script_sandboxes_generated_code_and_supports_arrays(tmp_path, monkeypatch):
    secret = tmp_path / "secret-api.txt"
    secret.write_text("key")
    monkeypatch.setattr(compute, "SANDBOX_MASKS", [secret])
    script = workflow.compute_script(tmp_path, slurm_config(), tmp_path / "generator.py", array_size=3).read_text()
    assert "#SBATCH --array=0-2" in script and '--chunk-index ${OPTLIB_TASK_INDEX}' in script
    assert 'OPTLIB_TASK_INDEX="${SLURM_ARRAY_TASK_ID:-' in script and "trap finish EXIT" in script
    assert script.index("trap finish EXIT") < script.index("module load python/3.12.10")  # failed setup still reports
    assert "srun unshare --user --map-root-user --net --mount --fork bash" in script
    wrapper = (tmp_path / "sandbox.sh").read_text()
    assert str(secret) in wrapper and "mount -t tmpfs" in wrapper and str(workflow.ROOT / ".factory") in wrapper
    config = {**slurm_config(), "sandbox": "none", "compute": {"backend": "local"}}
    local = workflow.compute_script(tmp_path, config, tmp_path / "generator.py").read_text()
    assert "srun" not in local and "module load" not in local and "#SBATCH" not in local and "unshare" not in local


def test_compute_jobs_never_see_the_provider_key_or_file(tmp_path, monkeypatch):
    # The provider of the environment: the job script unsets its key before anything else runs; the file
    # OPTLIB_CREDENTIALS names is masked in the sandbox.
    named = tmp_path / "provider.json"
    named.write_text("{}")
    monkeypatch.setenv("OPTLIB_CREDENTIALS", str(named))
    monkeypatch.setenv("OPTLIB_API_KEY", "environment-secret")
    script = workflow.compute_script(tmp_path, slurm_config(), tmp_path / "generator.py").read_text()
    assert "environment-secret" not in script and str(named.resolve()) in (tmp_path / "sandbox.sh").read_text()
    unset = next(line for line in script.splitlines() if "_API_KEY) unset" in line)
    assert script.index(unset) < script.index("python -m instance_factory.generic_worker")
    shown = subprocess.run(["bash", "-c", unset + '\nprintf "%s|%s" "${OPTLIB_API_KEY-unset}" "${OPTLIB_MODEL-unset}"'],
                           env={"PATH": os.environ["PATH"], "OPTLIB_API_KEY": "environment-secret", "OPTLIB_MODEL": "model-a"},
                           capture_output=True, text=True, check=True).stdout
    assert shown == "unset|model-a"


@pytest.mark.parametrize("harness_ready, error_type", [(False, "InfrastructureFailure"), (True, None)])
def test_failures_before_generated_code_runs_are_not_sent_to_repair(tmp_path, monkeypatch, harness_ready, error_type):
    config = {**slurm_config(), "sandbox": "none", "compute": {"backend": "local"}}
    script = workflow.compute_script(tmp_path, config, tmp_path / "generator.py").read_text()
    ready = script.index("touch " + str(tmp_path / workflow.READY_MARKER))
    assert script.index("pytest") < ready < script.index("python -m instance_factory.generic_worker")
    assert script.index("python -m instance_factory.selftest") < ready

    def job(self, run, script, config, array_size, timeout):
        (run / "logs").mkdir(exist_ok=True)
        (run / "logs" / "job.err").write_text("FAILED tests/test_x.py" if not harness_ready else "Traceback: worker crashed")
        if harness_ready:
            (run / workflow.READY_MARKER).touch()
        compute.write_json(run / "status/task_0.json", {"task": 0, "exit": 1, "start": "2026-01-01T00:00:00Z",
                                                         "end": "2026-01-01T00:00:09Z", "host": "node"})
        return "local-1", [{"task": 0, "state": "FAILED", "exit": 1}]
    monkeypatch.setattr(compute.LocalBackend, "run", job)
    result = workflow.submit_and_wait(tmp_path, config, tmp_path / "generator.py", 10)
    assert result["success"] is False
    if error_type:
        assert result["error"]["type"] == error_type and result["repairable"] is False
        assert result["status"] == "infrastructure_failure"
    else:
        assert result["error"] == "Worker produced no results.json" and "repairable" not in result


def test_local_backend_refuses_login_nodes(tmp_path, monkeypatch):
    monkeypatch.setattr(compute.socket, "gethostname", lambda: "login01")
    monkeypatch.delenv("OPTLIB_ALLOW_LOCAL_COMPUTE", raising=False)
    with pytest.raises(RuntimeError, match="login node"):
        compute.backend({"compute": {"backend": "local"}}).check()


def test_login_nodes_are_named_by_the_machine_or_found_outside_a_slurm_job(monkeypatch):
    monkeypatch.setattr(machine.shutil, "which", lambda command: None)  # no Slurm here
    assert machine.login_node("login3") and not machine.login_node("gateway2") and not machine.login_node("node7")
    monkeypatch.setenv("OPTLIB_LOGIN_HOSTS", "gateway|edge")
    assert machine.login_node("gateway2") and not machine.login_node("node7")
    monkeypatch.setattr(machine.shutil, "which", lambda command: "/usr/bin/" + command)  # a Slurm cluster
    monkeypatch.delenv("SLURM_JOB_ID", raising=False)
    assert machine.login_node("node7")  # outside any job: a host where jobs are submitted, not run
    monkeypatch.setenv("SLURM_JOB_ID", "4242")
    assert not machine.login_node("node7")


def test_chunk_merge_rejects_duplicates_across_chunks(tmp_path):
    for index, (seed, fingerprint) in enumerate(((1, "a"), (2, "a"))):
        path = tmp_path / "chunks" / f"chunk_{index}" / "results.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"success": True, "chunk": index, "instances": [
            {"seed": seed, "manifest": {"model_matrix_sha256": fingerprint, "difficulty": {"tier": "easy"}}}]}))
    merged = workflow._merge_chunks(tmp_path, 2)
    assert not merged["success"] and merged["error"]["type"] == "DuplicateAcrossChunks"
    (tmp_path / "chunks/chunk_1/results.json").write_text(json.dumps({"success": True, "chunk": 1, "instances": [
        {"seed": 2, "manifest": {"model_matrix_sha256": "b", "difficulty": {"tier": "hard"}}}]}))
    merged = workflow._merge_chunks(tmp_path, 2)
    assert merged["success"] and len(merged["instances"]) == 2 and merged["usefulness"]["tiers"] == {"easy": 1, "hard": 1}


@pytest.mark.parametrize("tiers, accepted", [((["trivial", "easy"], ["hard", "medium"]), True),
                                             ((["trivial", "trivial"], ["trivial", "easy"]), False)])
def test_usefulness_gate_applies_to_the_merged_batch(tmp_path, tiers, accepted):
    policy = {"status": "passed", "policy": "require_nontrivial", "max_trivial_fraction": 0.5}
    seed = 0
    for index, chunk in enumerate(tiers):
        path = tmp_path / "chunks" / f"chunk_{index}" / "results.json"
        path.parent.mkdir(parents=True)
        instances = []
        for tier in chunk:
            seed += 1
            instances.append({"seed": seed, "manifest": {"model_matrix_sha256": str(seed), "difficulty": {"tier": tier}}})
        # A chunk alone may look trivial (chunk 0 is 50%); only the batch decides.
        path.write_text(json.dumps({"success": True, "chunk": index, "usefulness": policy, "instances": instances}))
    merged = workflow._merge_chunks(tmp_path, len(tiers))
    assert merged["success"] is accepted and merged["usefulness"]["policy"] == "require_nontrivial"
    if not accepted:
        assert merged["status"] == "not_useful" and merged["error"]["type"] == "TrivialInstances"
        assert merged["repairable"] == "data_only" and "75% of the solved instances are trivial" in merged["error"]["message"]


def test_witness_summary_and_many_zero_extras_are_cheap():
    import time
    from instance_factory.generic_validation import check_solution
    from instance_factory.generic_worker import witness_summary
    assert witness_summary([{"feasibility_witness": "passed"}] * 2) == "passed"
    assert witness_summary([{"feasibility_witness": "passed"}, {"feasibility_witness": "not_provided"}]) == "partial"
    assert witness_summary([{"feasibility_witness": "not_provided"}]) == "not_provided"
    model = {"variables": [{"name": "x", "type": "BINARY", "lower": 0.0, "upper": 1.0, "objective": 1.0}],
             "rows": [{"name": "r", "lower": 1.0, "upper": None, "coefficients": {"x": 1.0}}], "objective_offset": 0.0}
    witness = {"x": 1, **{f"unused_{i}": 0 for i in range(200_000)}}
    start = time.perf_counter()
    result = check_solution(model, witness, allow_zero_extras=True)
    assert result["valid"] and result["ignored_zero_entries"] == 200_000 and time.perf_counter() - start < 5


def test_waiting_processes_share_one_queue_snapshot_and_survive_transient_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    clock, calls = FakeClock(), []
    clock.now = 1000.0

    def flaky(args, cwd=None):
        calls.append(args)
        if len(calls) < 3:
            raise RuntimeError("Command failed: squeue\nslurm_load_jobs error: Socket timed out on send/recv operation")
        return "123|RUNNING|cnode1\n124|PENDING|(Priority)\n124|RUNNING|cnode2"
    monkeypatch.setattr(compute, "command", flaky)
    monkeypatch.setattr(compute.time, "sleep", clock.sleep)
    monkeypatch.setattr(compute.time, "time", clock.monotonic)
    assert compute.queue_state("123", submitted=900.0) == "RUNNING|cnode1" and len(calls) == 3
    assert calls[-1][:4] == ["squeue", "-h", "-u", compute.getpass.getuser()]
    clock.now += 60
    # Within the refresh interval every job is answered from the same snapshot, without asking the scheduler.
    assert compute.queue_state("124", submitted=900.0) == "PENDING|(Priority)\nRUNNING|cnode2"
    assert compute.queue_state("125", submitted=900.0) == ""
    assert compute.queue_state("126", submitted=clock.now) is None  # submitted after the snapshot was taken
    assert len(calls) == 3
    clock.now += compute.QUEUE_REFRESH
    monkeypatch.setattr(compute, "command", lambda args, cwd=None: (_ for _ in ()).throw(RuntimeError("down")))
    with pytest.raises(RuntimeError, match="down"):
        compute.queue_state("123", submitted=900.0)


@pytest.mark.parametrize("queued", [True, False])
def test_transient_slurm_errors_are_retried_without_submitting_a_job_twice(tmp_path, monkeypatch, queued):
    calls = []
    timeout = RuntimeError("Command failed: sbatch\nallocation failure: Socket timed out on send/recv operation")

    def command(args, cwd=None):
        calls.append(" ".join(args[:2]))
        if args[:2] == ["sbatch", "--test-only"] and calls.count("sbatch --test-only") == 1:
            raise timeout
        if args[:2] == ["sbatch", "--parsable"] and calls.count("sbatch --parsable") == 1:
            raise timeout  # the controller may have queued the job before the reply was lost
        if args[0] == "squeue":
            return f"4242|{tmp_path}\n77|/elsewhere" if queued else "77|/elsewhere"
        return "" if "--test-only" in args else "4343"

    monkeypatch.setattr(compute, "command", command)
    monkeypatch.setattr(compute.time, "sleep", lambda seconds: None)
    assert compute.slurm_command(["sbatch", "--test-only", "job.sh"]) == ""
    assert compute.submit_job(tmp_path, tmp_path / "job.sh") == ("4242" if queued else "4343")
    assert calls.count("sbatch --parsable") == (1 if queued else 2)
    monkeypatch.setattr(compute, "command", lambda args, cwd=None: (_ for _ in ()).throw(
        RuntimeError("Command failed: sbatch\nInvalid account or account/partition combination")))
    with pytest.raises(RuntimeError, match="Invalid account"):
        compute.submit_job(tmp_path, tmp_path / "job.sh")


def test_truncated_answers_are_retried_once_with_a_compact_instruction():
    calls = []

    class Client:
        def call(self, stage, system, prompt, max_tokens=None):
            calls.append((stage, prompt))
            if len(calls) == 1:
                raise TruncatedOutput("LLM output truncated")
            return {"python_code": "ok"}

    assert workflow.call_compact(Client(), "02_implementation", "sys", "prompt") == {"python_code": "ok"}
    assert calls[1][0] == "02_implementation_compact" and generic_prompts.COMPACT_RETRY in calls[1][1]


@pytest.mark.parametrize("scenario", ["data_and_model", "model_only", "released", "trivial"])
def test_infeasible_instances_get_data_only_repairs_with_a_frozen_builder(tmp_path, monkeypatch, scenario):
    original = ("def generate_data(seed, profile):\n    return {'cap': 1}\n\n"
                "def build_model(data):\n    return data['cap'] + 0\n")
    data_fix = original.replace("{'cap': 1}", "{'cap': 5}")
    # The harness puts the frozen build_model back over a repair's model change, at no model call.
    responses = {"data_and_model": {"04_repair_1": data_fix.replace("+ 0", "+ 1")},
                 "model_only": {"04_repair_1": original.replace("+ 0", "+ 1"), "04_repair_1_unchanged": data_fix},
                 "released": {"04_repair_1": data_fix, "04_repair_2": data_fix.replace("+ 0", "+ 2")},
                 "trivial": {"04_repair_1": data_fix.replace("+ 0", "+ 1")}}[scenario]
    prompts, computes = {}, []

    class Client:
        def __init__(self, *args):
            self.model = "mock"

        def call(self, stage, system, prompt, **kwargs):
            if stage == "00_skills":
                return {"problem": "p", "skills": []}
            if stage == "00_discovery":
                return {"queries": []}
            if stage == "01_specification":
                return {"ready": True, "variables": ["x"], "objective": "min", "constraints": ["c"], "data_recipe": "d",
                        "parameter_schema": [{"name": "n", "type": "integer", "default": 8, "minimum": 2, "maximum": 40, "role": "size"},
                                             {"name": "rho", "type": "number", "default": 0.5, "minimum": 0.1, "maximum": 0.9, "role": "difficulty"}]}
            if stage == "02_implementation":
                return {"python_code": original}
            if stage.startswith(("03_review_", "03_fidelity_", "03_recipe_")):
                return {"approved": True}
            if stage in responses:
                prompts[stage] = prompt
                return {"python_code": responses[stage]}
            raise AssertionError(stage)

    def compute(candidate, config, generator, timeout):
        assert config["profile"] == {"n": 8, "rho": 0.5}
        assert config["validation_profiles"] == [{"name": "small", "profile": {"n": 4, "rho": 0.5}}]
        computes.append(generator.read_text())
        if len(computes) == 1 and scenario == "trivial":
            # Easy data: the measurements reach the repair, which may change only the data recipe.
            return {"success": False, "repairable": "data_only", "status": "not_useful", "job_id": "1", "slurm_success": True,
                    "error": {"type": "TrivialInstances", "message": "100% of the solved instances are trivial; seed 1: "
                              "trivial, 0.01 s, 0 nodes, presolve removed 100% of the variables"}}
        if len(computes) == 1:
            return {"success": False, "repairable": "data_only", "status": "infeasible", "job_id": "1", "slurm_success": True}
        if scenario == "released" and len(computes) == 2:
            return {"success": False, "repairable": True, "status": "crosscheck_failed", "job_id": "2", "slurm_success": True,
                    "error": {"type": "CrosscheckDisagreement", "message": "independent versions differ"}}
        return {"success": True, "job_id": "3", "slurm_success": True, "validation": {}}

    config = {"model": "mock", "family_check": "off", "max_repairs": 2, "crosscheck": "off", "seeds": [1],
              "problem": {"description": "A new task", "parameters": {}}, "slurm": {"memory": "1G", "time": "00:05:00"}}
    path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(path, config)
    monkeypatch.setattr(workflow, "Client", Client)
    monkeypatch.setattr(workflow.discovery, "collect", lambda problem, plan, directory, web=None: (
        workflow.write_json(directory / "evidence/index.json", []), workflow.write_json(directory / "source_registry.json", {}), [])[-1])
    monkeypatch.setattr(workflow, "submit_and_wait", compute)
    monkeypatch.setattr(sys, "argv", ["run.py", "run", "--config", str(path), "--run-dir", str(run)])
    workflow.main()
    if scenario == "trivial":
        assert generic_prompts.TRIVIAL_REPAIR in prompts["04_repair_1"] and generic_prompts.DATA_REPAIR not in prompts["04_repair_1"]
        assert "presolve removed 100% of the variables" in prompts["04_repair_1"]
    else:
        assert generic_prompts.DATA_REPAIR in prompts["04_repair_1"]
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    stages = [item["stage"] for item in events]
    summary = json.loads((run / "summary.json").read_text())
    if scenario == "released":
        # A crosscheck disagreement is about the model: the next repair may change build_model again.
        assert generic_prompts.DATA_REPAIR not in prompts["04_repair_2"] and "frozen_model_released" in stages
        assert computes == [original, data_fix, data_fix.replace("+ 0", "+ 2")] and summary["accepted_attempt"] == 2
    else:
        assert computes == [original, data_fix] and summary["accepted_attempt"] == 1
        assert "frozen_model_restored" in stages and "04_frozen_fix_1" not in prompts


@pytest.mark.parametrize("module", ["calibrate", "labels", "library", "dataset", "seeds", "benchmark", "sample"])
def test_compute_and_tool_modules_run_as_scripts(module):
    import subprocess
    result = subprocess.run([sys.executable, "-m", f"instance_factory.{module}", "--help"], cwd=workflow.ROOT,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0 and "usage:" in result.stdout


def test_escaped_module_strings_are_restored():
    assert workflow.code_of({"python_code": "def f():\\n    return 1\\n"}) == "def f():\n    return 1\n"
    assert workflow.code_of({"python_code": "x = '\\\\n'\ny = 1\n"}) == "x = '\\\\n'\ny = 1\n"


def test_attempt_category_uses_structure_not_words_in_bodies(tmp_path):
    from instance_factory import benchmark
    review = 'ValueError: Agent review rejected implementation: {"issues": ["the loop truncates routes; inconclusive"]}'
    assert benchmark.categorize_attempt(tmp_path, review) == "review_rejected"
    (tmp_path / "results.json").write_text(json.dumps({
        "success": False, "status": "failed",
        "usefulness": {"reason": "100% of solved instances are trivial for the solver"},
        "error": {"type": "ValueError", "message": "Validation profile small {\"n\": 1} (seed 1) failed: pure LP"}}))
    assert benchmark.categorize_attempt(tmp_path, '..."trivial for the solver"...') == "validation_profile"
    (tmp_path / "results.json").write_text(json.dumps({"success": False, "status": "crosscheck_failed",
                                                       "error": {"type": "CrosscheckDisagreement", "message": "x"}}))
    assert benchmark.categorize_attempt(tmp_path, "tail without the type") == "crosscheck_disagreement"
    assert benchmark.categorize("RuntimeError: LLM output truncated; increase max_tokens") == "api_truncated"
    assert benchmark.categorize("the review says the loop truncates routes") != "api_truncated"


def test_calibration_scan_helpers_find_effects_and_non_monotone_knobs():
    size = {"type": "integer", "minimum": 2, "maximum": 400}
    assert calibrate.grid_values(size, 5) == [2, 8, 28, 106, 400]  # geometric over a wide range
    assert calibrate.grid_values({"type": "number", "minimum": 0.2, "maximum": 1.0}, 5) == pytest.approx([0.2, 0.4, 0.6, 0.8, 1.0])
    assert calibrate.classify(5, 10, 60) == "too_easy" and calibrate.classify(30, 10, 60) == "in_band"
    assert calibrate.classify(None, 10, 60) == "error"
    # Tightness peaks in the middle; the label parameter does nothing.
    peak = {0.2: 2.0, 0.5: 80.0, 0.8: 3.0}
    records = [{"values": {"tightness": t, "label": l}, "metric_value": peak[t]} for t in peak for l in (1, 2)]
    found = calibrate.effects(records, ["tightness", "label"], "seconds")
    assert found["tightness"]["trend"] == "non_monotone" and found["tightness"]["ineffective"] is False
    assert found["tightness"]["spread"] == pytest.approx(40.0)
    assert found["label"]["ineffective"] is True
    gaps = calibrate.effects([{"values": {"m": 1}, "metric_value": 0.30}, {"values": {"m": 9}, "metric_value": 0.02}],
                             ["m"], "integrality_gap")
    assert gaps["m"]["trend"] == "decreasing" and gaps["m"]["spread"] == pytest.approx(0.28)
    # Two seeds differ 20x at every value (as for a real generator): seeds, not the knob, set difficulty.
    noisy = [{"values": {"t": t}, "metric_value": 7.0, "seeds": [{"metric_value": 14.0}, {"metric_value": 0.7}]} for t in (1, 5)]
    assert calibrate.seed_spread(noisy, "seconds") == pytest.approx(20.0)
    assert calibrate.effects(noisy, ["t"], "seconds", 20.0)["t"]["below_seed_variation"] is True
    assert calibrate._measure({"status": "time_limit", "seconds": 61.0, "nodes": 9}, "seconds", 60) == 60
    assert calibrate._measure({"has_solution": False}, "first_solution_seconds", 60) == 60
    with pytest.raises(ValueError):
        calibrate._target("0.1:2", "integrality_gap")
    assert calibrate._target("0.05:0.4", "integrality_gap") == [0.05, 0.4]


def test_sample_keeps_certified_instances_in_target_tiers_and_stops_early(tmp_path, monkeypatch):
    from instance_factory import labels, sample
    source = accepted_run(tmp_path, seeds=(1, 2))
    tiers = ["trivial", "medium", "hard", "easy"]
    commands = []

    def fake_generate(command, cwd, stdout, stderr, text):
        commands.append(command)
        directory = Path(command[command.index("--run-dir") + 1])
        seeds = [int(seed) for seed in command[command.index("--seeds") + 1].split(",")]
        instances = []
        for seed in seeds:
            folder = directory / "attempt_0/instances" / f"seed_{seed}"
            folder.mkdir(parents=True)
            (folder / "model.mps").write_text(MPS.format(rhs=seed))
            manifest = {"seed": seed, "difficulty": {"tier": tiers[seed % 4], "solve_seconds": float(seed)},
                        "feasibility": {"certified": seed != 5, "basis": ["incumbent"] if seed != 5 else []}}
            instances.append({"seed": seed, "directory": str(folder), "manifest": manifest})
        (directory / "summary.json").write_text(json.dumps({"success": True, "instances": instances}))
        return __import__("subprocess").CompletedProcess(command, 0)

    monkeypatch.setattr(sample.subprocess, "run", fake_generate)
    run = tmp_path / "sampled"
    with pytest.raises(SystemExit) as code:
        sample.main(["--source-run", str(source), "--run-dir", str(run), "--tiers", "medium,hard", "--count", "3",
                     "--batch", "4", "--max-batches", "5", "--set", "items=8"])
    assert code.value.code == 0
    # Seeds continue after the source seeds (1, 2): batch 0 = 3..6, batch 1 = 7..10. Seed 5 is medium but unverified.
    assert len(commands) == 2 and "--set" in commands[0] and "items=8" in commands[0]
    selection = json.loads((run / "selection.json").read_text())
    assert selection["status"] == "complete" and selection["selected"] == 3 and selection["considered"] == 8
    assert selection["tier_histogram"] == {"trivial": 2, "easy": 2, "medium": 2, "hard": 2}
    summary = json.loads((run / "summary.json").read_text())
    assert [item["seed"] for item in summary["instances"]] == [6, 9, 10]
    assert [item["seed"] for item in labels.instances_of(run)] == [6, 9, 10]
    assert sample.batch_seeds([1, 2], 2, 2, holdout=[2, 50, 60, 70]) == [[50, 60], [70]]
    assert not sample.matches({"difficulty": {"tier": "hard", "solve_seconds": 70.0}, "feasibility": {"certified": True}},
                              {"tiers": ["hard"], "max_seconds": 60})


def test_full_suite_runs_once_per_code_and_environment_fingerprint(tmp_path, monkeypatch):
    config = slurm_config()
    first = workflow.harness_fingerprint(config)
    assert first == workflow.harness_fingerprint(config)
    assert first != workflow.harness_fingerprint({**config, "slurm": {**config["slurm"], "modules": ["gurobi/11.0.1"]}})
    environment = tmp_path / "env"
    (environment / "lib/python3.12/site-packages/highspy-1.11.0.dist-info").mkdir(parents=True)
    with_package = {**config, "slurm": {**config["slurm"], "environment": str(environment)}}
    before = workflow.harness_fingerprint(with_package)
    (environment / "lib/python3.12/site-packages/gurobipy-11.0.1.dist-info").mkdir()
    assert workflow.harness_fingerprint(with_package) != before  # installing a solver reruns the full suite
    monkeypatch.setattr(compute, "HARNESS_STAMPS", tmp_path / "stamps")
    script = workflow.compute_script(tmp_path, config, tmp_path / "generator.py").read_text()
    stamp = str(tmp_path / "stamps" / first)
    assert f"if [ -f {stamp} ]" in script and f"touch {stamp}" in script


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


@pytest.mark.parametrize("ending", ["status_file", "killed"])
def test_slurm_jobs_end_with_their_status_file_or_are_found_dead(tmp_path, monkeypatch, ending):
    clock, calls = FakeClock(), []
    polls = iter(["4242|PENDING|(Priority)", "4242|RUNNING|cnode1", "4242|COMPLETING|cnode1", "", "", "", "", "", ""])

    def command(args, cwd=None):
        calls.append(args[0])
        if args[0] == "sbatch":
            return "" if "--test-only" in args else "4242"
        if args[0] == "squeue":
            state = next(polls)
            if "COMPLETING" in state and ending == "status_file":
                compute.write_json(tmp_path / "status/task_0.json", {"task": 0, "exit": 0, "start": "2026-01-01T00:00:00Z",
                                                                     "end": "2026-01-01T00:01:05Z", "host": "cnode1"})
            return state
        if args[0] == "sacct":
            state = "COMPLETED|0:0" if ending == "status_file" else "TIMEOUT|0:15"
            return f"4242|{state}|00:01:05|1||cnode1\n4242.batch|{state}|00:01:05|1|1K|cnode1"
        raise AssertionError(args)

    monkeypatch.setattr(compute, "command", command)
    monkeypatch.setattr(compute.time, "sleep", clock.sleep)
    monkeypatch.setattr(compute.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(compute.time, "time", clock.monotonic)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(compute.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": "seff"})())
    monkeypatch.setattr(compute.shutil, "which", lambda name: "/bin/" + name)
    config = {**slurm_config(), "sandbox": "none"}
    if ending == "status_file":
        (tmp_path / "results.json").write_text(json.dumps({"success": True}))
    else:
        (tmp_path / workflow.READY_MARKER).touch()
    result = workflow.submit_and_wait(tmp_path, config, tmp_path / "generator.py", 600)
    rows = (tmp_path / "accounting.txt").read_text().split("|")
    if ending == "status_file":
        # Read as soon as the status file exists: no waiting for the epilog or for accounting.
        assert result["success"] and result["compute_success"] and calls.count("squeue") == 3 and calls.count("sacct") == 1
        assert rows[:4] == ["4242", "COMPLETED", "0:0", "00:01:05"]
    else:
        assert not result["success"] and result["error"]["type"] == "ComputeTimeLimit" and rows[1] == "TIMEOUT"


def test_backend_selection_profiles_and_resources(tmp_path, monkeypatch):
    monkeypatch.setattr(compute.shutil, "which", lambda name: None)
    legacy = slurm_config()
    del legacy["compute"]
    assert compute.settings(legacy)["backend"] == "local"  # no scheduler here
    monkeypatch.setattr(compute.shutil, "which", lambda name: "/bin/" + name)
    resolved = compute.settings(legacy)
    assert resolved["backend"] == "slurm" and resolved["modules"] == ["python/3.12.10"]
    assert compute.resources(legacy) == {"cpus": 1, "memory": "2G", "time": "00:05:00"}  # older keys still read
    compute.set_resources(legacy, time="00:20:00")
    assert compute.resources(legacy)["time"] == "00:20:00" and compute.seconds("1-00:00:10") == 86410
    job = dict(legacy)  # a job config shallow-copied from the run's keeps its resources to itself
    compute.set_resources(job, cpus=1, memory="4G")
    assert compute.resources(legacy)["memory"] == "2G" and compute.resources(job)["memory"] == "4G"
    workflow.scale_memory(legacy, {"nonzeros": 13_566_426})  # square41: models up to 1.5 times its nonzeros
    assert compute.resources(legacy)["memory"] == "41G"
    workflow.scale_memory(legacy, {"nonzeros": 100_000})
    assert compute.resources(legacy)["memory"] == "41G"  # only raised
    small = slurm_config()
    workflow.scale_memory(small, None)
    assert compute.resources(small)["memory"] == "2G"
    workflow.scale_memory(small, {"nonzeros": 10**9})
    assert compute.resources(small)["memory"] == f"{workflow.MEMORY_CAP_GB}G"
    profile = tmp_path / "compute.local.json"
    profile.write_text(json.dumps({"backend": "local", "max_cpus": 6, "environment": "/opt/env",
                                   "setup": ["export FOO=1"], "sandbox": "none"}))
    args = type("Args", (), {"compute_profile": profile, "compute_backend": None, "max_cpus": 3})()
    config = compute.apply_arguments(slurm_config(), args)
    resolved = compute.settings(config)
    assert (resolved["backend"], resolved["max_cpus"], resolved["environment"], config["sandbox"]) == ("local", 3, "/opt/env", "none")
    assert resolved["modules"] == [] and compute.passthrough(args) == ["--compute-profile", str(profile), "--max-cpus", "3"]
    script = workflow.compute_script(tmp_path, config, tmp_path / "generator.py").read_text()
    assert "source /opt/env/bin/activate" in script and "export FOO=1" in script and "#SBATCH" not in script
    profile.write_text(json.dumps({"backend": "local", "gpus": 2}))
    with pytest.raises(ValueError, match="unknown keys: gpus"):
        compute.load_profile(profile)
    with pytest.raises(ValueError, match="max_cpus"):
        compute.settings({"compute": {"backend": "local", "max_cpus": 0}})


def test_cpu_slots_cap_concurrent_tasks_across_holders(tmp_path):
    import threading
    import time as clock
    running, peak, lock = [0], [0], threading.Lock()

    def task():
        with compute.cpu_slots(tmp_path / "slots", 1, 2, poll=0.05):
            with lock:
                running[0] += 1
                peak[0] = max(peak[0], running[0])
            clock.sleep(0.2)
            with lock:
                running[0] -= 1

    threads = [threading.Thread(target=task) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert peak[0] == 2
    with pytest.raises(ValueError, match="max_cpus is 2"):
        with compute.cpu_slots(tmp_path / "slots", 3, 2):
            pass


requires_compute = pytest.mark.skipif(not (os.environ.get("SLURM_JOB_ID") or os.environ.get("OPTLIB_JOB_ID")),
                                       reason="Runs real jobs; only inside a compute allocation")


@requires_compute
def test_local_backend_runs_real_jobs_within_the_cpu_cap_and_compute_check_passes(tmp_path, monkeypatch):
    config = {"instance": "custom", "sandbox": "none", "harness_selftest": "quick",
              "compute": {"backend": "local", "max_cpus": 2, "slots_dir": str(tmp_path / "slots"), "environment": sys.prefix}}
    compute.set_resources(config, cpus=1, memory="1G", time="00:05:00")
    run = tmp_path / "array"
    run.mkdir()
    script = compute.job_script(run, config, run / "unused", module="instance_factory.compute",
                                module_args=["--probe", "--run-dir", str(run)], array_size=3)
    outcome = compute.run_job(run, config, script, 300, 3)
    assert outcome["success"] and [task["state"] for task in outcome["tasks"]] == ["COMPLETED"] * 3
    assert all((run / f"status/task_{index}.json").is_file() and (run / f"chunks/chunk_{index}/results.json").is_file()
               for index in range(3))
    assert len((run / "accounting.txt").read_text().splitlines()) == 3 and (run / workflow.READY_MARKER).exists()
    report = compute.check(config, tmp_path / "check")
    assert report["ok"], report["steps"]
    assert [step["step"] for step in report["steps"]] == ["backend", "launch here", "job", "environment and harness self-test",
                                                          "results read back", "sandbox"]


def test_a_cancel_request_stops_a_local_job_or_keeps_it_from_starting(tmp_path, monkeypatch):
    monkeypatch.setenv("OPTLIB_ALLOW_LOCAL_COMPUTE", "1")
    config = {"sandbox": "none", "compute": {"backend": "local", "max_cpus": 1, "slots_dir": str(tmp_path / "slots")}}
    compute.set_resources(config, cpus=1, memory="1G", time="00:05:00")
    run = tmp_path / "job"
    (run / "logs").mkdir(parents=True)
    script = run / "job.sh"
    script.write_text("#!/bin/bash\nsleep 60\n")
    backend = compute.backend(config)
    threading.Timer(0.5, compute.request_cancel, args=(run,)).start()
    started = time.monotonic()
    _, outcomes = backend.run(run, script, config, None, 120)
    assert outcomes[0]["state"] == "CANCELLED" and time.monotonic() - started < 15
    job_id, outcomes = backend.run(run, script, config, None, 120)  # requested before submission
    assert job_id == "not_submitted" and outcomes[0]["state"] == "CANCELLED"


def test_a_machine_without_the_sandbox_is_refused_before_any_model_call(tmp_path, monkeypatch):
    monkeypatch.setattr(compute, "unshare_works", lambda: False)
    config = {"compute": {"backend": "local"}}
    with pytest.raises(RuntimeError, match="unshare sandbox is not permitted"):
        compute.preflight(config)
    assert compute.availability(config)["available"] is False
    compute.preflight({**config, "sandbox": "none"})  # explicit opt-out
    report = compute.check(config, tmp_path / "check")
    assert not report["ok"] and report["steps"][1]["step"] == "launch here" and "sandbox" in report["steps"][1]["detail"]
    # A sandbox that fails inside a job is an infrastructure failure, never sent to model repair.
    run = tmp_path / "attempt"
    run.mkdir()

    def job(self, run_dir, script, config, array_size, timeout):
        (run_dir / "logs").mkdir(exist_ok=True)
        (run_dir / "logs/local-0.err").write_text("unshare: write failed /proc/self/uid_map: Operation not permitted")
        (run_dir / workflow.READY_MARKER).touch()
        compute.write_json(run_dir / "status/task_0.json", {"task": 0, "exit": 1, "start": "", "end": "", "host": "n"})
        return "local-1", [{"task": 0, "state": "FAILED", "exit": 1}]

    monkeypatch.setattr(compute.LocalBackend, "run", job)
    result = workflow.submit_and_wait(run, {"instance": "custom", "compute": {"backend": "local"}, "sandbox": "unshare"},
                                      run / "generator.py", 60)
    assert result["status"] == "infrastructure_failure" and result["repairable"] is False


def test_witness_only_review_rejections_become_notes():
    rejected = {"approved": False, "issues": ["The feasibility_witness omits y variables", "Witness violates cap at t=3"]}
    downgraded = workflow.downgrade_harness_issues(rejected)
    assert downgraded["approved"] is True and downgraded["issues"] == [] and len(downgraded["harness_checked_notes"]) == 2
    mixed = {"approved": False, "issues": ["Witness omits y", "The capacity constraint uses <= instead of >="]}
    assert workflow.downgrade_harness_issues(mixed) is mixed


def test_size_issues_never_block_a_review():
    size = "Default n_gen=75000 gives about 12,000,000 variables, which exceeds the stated limit of 10,000,000 variables"
    alone = workflow.downgrade_harness_issues({"approved": False, "issues": [size, "The witness may break precedence"]})
    assert alone["approved"] is True and alone["issues"] == [] and size in alone["harness_checked_notes"]
    model = "The capacity constraint uses <= instead of >="
    trimmed = workflow.downgrade_harness_issues({"approved": False, "issues": [size, model],
                                                 "harness_checked_notes": ["seeds are reproducible"]})
    assert trimmed["approved"] is False and trimmed["issues"] == [model]
    assert trimmed["harness_checked_notes"] == ["seeds are reproducible", size] and trimmed["downgraded_issues"] == [size]
    # A coefficient that happens to equal a limit is a model issue.
    big_m = {"approved": False, "issues": ["The big-M of 100000 is far looser than the capacity bound"]}
    assert workflow.downgrade_harness_issues(big_m) is big_m
