"""Workflow observability and repair routing without API or scheduler access."""

import hashlib
import json
import time
import sys

import pytest

from instance_factory import flow, workflow


VALID_CODE = """def generate_data(seed, profile):
    return {}

def build_model(data):
    return None
"""


def violation(text):
    """A review issue that shows a violation: the harness counts only these."""
    return {"where": "L0004", "wrong": text, "required": "the specification", "consequence": "a solution the task forbids"}


def read_events(directory):
    return [json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines()]


def test_every_event_the_code_emits_is_declared():
    """An undeclared stage raises at emit time, so a rare branch that emits one ends the run."""
    import re
    from pathlib import Path
    package = Path(flow.__file__).parent
    emitted = set()
    for module in package.glob("*.py"):
        emitted |= set(re.findall(r"\bevent\(\s*[\w.]+,\s*\"([a-z_]+)\"", module.read_text()))
    assert len(emitted) > 30
    declared = flow.definition()["events"]
    assert sorted(emitted - declared.keys()) == []
    staged = {stage for item in flow.definition()["stages"] for stage in item.get("events", [])}
    assert sorted(emitted - staged) == []


def test_emitted_events_have_declared_envelopes_and_unique_ids(tmp_path):
    first = flow.emit(tmp_path, "start", instance="custom", action="run")
    second = flow.emit(tmp_path, "job_submitted", job_id="123")
    assert read_events(tmp_path) == [first, second]
    assert first["event_id"] != second["event_id"]
    assert first["scope"] == "run"
    assert second["scope"] == "attempt"
    assert set(flow.definition()["event_envelope"]["required"]) <= first.keys()


@pytest.mark.parametrize("stage,fields,reason", [
    ("undeclared_stage", {}, "Undeclared"),
    ("start", {"instance": "custom"}, "missing fields: action"),
    ("fetch_evidence", {"scope": "attempt"}, "must not override"),
    ("fetch_evidence", {"event_id": "forged"}, "must not override"),
])
def test_invalid_event_contract_does_not_append_a_record(tmp_path, stage, fields, reason):
    with pytest.raises(ValueError, match=reason):
        flow.emit(tmp_path, stage, **fields)
    assert not (tmp_path / "events.jsonl").exists()


def test_status_merges_legacy_and_current_streams_and_tolerates_partial_line(tmp_path):
    # Historical streams did not carry schema_version, event_id, or scope.
    (tmp_path / "events.jsonl").write_text(json.dumps({
        "time_utc": "2020-01-01T00:00:00+00:00", "stage": "start",
        "instance": "custom", "action": "run",
    }) + "\n")
    attempt = tmp_path / "attempt_0"
    attempt.mkdir()
    flow.emit(tmp_path, "compute_validation", attempt=0)
    flow.emit(attempt, "job_submitted", job_id="123")
    flow.emit(attempt, "job_state", job_id="123", state="RUNNING|node")
    with (attempt / "events.jsonl").open("a") as stream:
        stream.write('{"stage":')
    status = flow.snapshot(tmp_path)
    assert status["state"] == "compute_validation"
    assert status["action"] == "run"
    assert status["instance"] == "custom"
    assert status["event_count"] == 4
    assert status["jobs"] == {"123": "RUNNING|node"}
    assert status["last_event"]["stream"] == "attempt_0/events.jsonl"
    assert len(status["warnings"]) == 1
    assert "does not query the compute backend" in status["observation"]


def test_success_summary_recovers_status_if_complete_event_was_not_written(tmp_path):
    flow.emit(tmp_path, "start", instance="custom", action="generate")
    attempt = tmp_path / "attempt_0"
    attempt.mkdir()
    workflow.write_json(attempt / "results.json", {"success": True, "slurm_success": True})
    workflow.write_json(tmp_path / "summary.json", {"success": True, "accepted_attempt": 0})
    status = flow.snapshot(tmp_path)
    assert status["state"] == "complete"
    assert status["accepted_attempt"] == 0
    assert status["attempts"] == [{"directory": "attempt_0", "success": True, "slurm_success": True}]


def test_status_tolerates_partially_written_artifact_json(tmp_path):
    flow.emit(tmp_path, "start", instance="custom", action="run")
    attempt = tmp_path / "attempt_0"
    attempt.mkdir()
    (attempt / "results.json").write_text('{"success":')
    (tmp_path / "summary.json").write_text('{"accepted_attempt":')
    status = flow.snapshot(tmp_path)
    assert status["state"] == "start"
    assert status["accepted_attempt"] is None
    assert len(status["warnings"]) == 2
    assert any("summary.json" in warning for warning in status["warnings"])
    assert any("results.json" in warning for warning in status["warnings"])


def test_status_reports_final_recorded_accounting_state(tmp_path):
    flow.emit(tmp_path, "start", instance="custom", action="generate")
    attempt = tmp_path / "attempt_0"
    attempt.mkdir()
    flow.emit(attempt, "job_submitted", job_id="123")
    flow.emit(attempt, "job_state", job_id="123", state="left_queue_check_accounting")
    flow.emit(attempt, "job_state", job_id="123", state="COMPLETED", exit_code="0:0")
    flow.emit(tmp_path, "complete", accepted_attempt=0, job_id="123")
    status = flow.snapshot(tmp_path)
    assert status["state"] == "complete"
    assert status["jobs"] == {"123": "COMPLETED"}


@pytest.mark.parametrize("action", ["flow", "status"])
def test_inspection_commands_need_no_config_credentials_api_or_scheduler(tmp_path, monkeypatch, capsys, action):
    def forbidden(*args, **kwargs):
        pytest.fail("Inspection commands must not call an API or scheduler")

    monkeypatch.setattr(workflow, "Client", forbidden)
    monkeypatch.setattr(workflow, "submit_and_wait", forbidden)
    monkeypatch.setattr(workflow, "command", forbidden)
    monkeypatch.setattr(workflow.discovery, "collect", forbidden)
    if action == "status":
        flow.emit(tmp_path, "start", instance="custom", action="run")
        capsys.readouterr()
    monkeypatch.setattr(sys, "argv", ["instance-factory", action, "--json",
        "--config", str(tmp_path / "missing-config.json"),
        "--credentials", str(tmp_path / "missing-credentials.txt"),
        "--run-dir", str(tmp_path)])
    workflow.main()
    result = json.loads(capsys.readouterr().out)
    if action == "flow":
        assert result["workflow_id"] == "miplib_source_to_instance"
    else:
        assert result["state"] == "start"


@pytest.fixture
def scripted_run(tmp_path, monkeypatch):
    """Keep real orchestration, event writing, and static auditing; fake external actors."""

    def configure(failure_mode, *, always_fail=False, terminal_error=False):
        run = tmp_path / "run"
        config_path = tmp_path / "config.json"
        workflow.write_json(config_path, {
            "instance": "custom", "model": "fake-model", "max_repairs": 1, "skills": "off", "family_check": "off",
            "crosscheck": "off", "problem_check": "off",
            "problem": {"description": "A new scheduling application", "parameters": {}}})
        calls = {"api": [], "compute": [], "repair_prompts": [], "clients": []}

        def collect(problem, plan, directory, web=None):
            workflow.write_json(directory / "evidence/index.json", [])
            workflow.write_json(directory / "source_registry.json", {"sources": []})
            return []

        class FakeClient:
            def __init__(self, *args, **kwargs):
                calls["clients"].append(args)

            def call(self, stage, system, prompt, **kwargs):
                calls["api"].append(stage)
                if stage == "00_discovery":
                    return {"queries": []}
                if stage == "01_specification":
                    return {"ready": True, "variables": ["start"], "objective": "minimize makespan",
                            "constraints": ["precedence"], "data_recipe": "Synthetic test data.", "evidence_links": []}
                if stage == "02_implementation" or stage.startswith("02_static_fix_"):
                    # A static fix that keeps the audit error leaves the candidate failed: it goes to repair.
                    return {"python_code": "import os\n" + VALID_CODE if failure_mode == "static" else VALID_CODE}
                if stage.startswith("03_review_"):
                    if terminal_error:
                        raise RuntimeError("API output truncated")
                    reject = failure_mode == "review" and (always_fail or stage.endswith("_0"))
                    return {"issues": [violation("Test rejection")] if reject else []}
                if stage.startswith(("03_fidelity_", "03_recipe_")):
                    return {"issues": []}
                if stage.startswith("04_repair_"):
                    calls["repair_prompts"].append(prompt)
                    return {"python_code": VALID_CODE}
                raise AssertionError(f"Unexpected API stage: {stage}")

        def compute(candidate, config, generator, timeout):
            calls["compute"].append(candidate.name)
            job_id = str(100 + len(calls["compute"]))
            workflow.event(candidate, "job_submitted", job_id=job_id)
            failed = failure_mode == "compute" and (always_fail or len(calls["compute"]) == 1)
            result = {"success": not failed, "slurm_success": True, "job_id": job_id}
            workflow.write_json(candidate / "results.json", result)
            return result

        monkeypatch.setattr(workflow, "Client", FakeClient)
        monkeypatch.setattr(workflow.discovery, "collect", collect)
        monkeypatch.setattr(workflow, "submit_and_wait", compute)
        monkeypatch.setattr(sys, "argv", ["instance-factory", "run", "--config", str(config_path),
            "--credentials", str(tmp_path / "credentials-do-not-exist.txt"), "--run-dir", str(run)])
        return run, calls

    return configure


def test_a_run_without_credentials_takes_the_default_provider(scripted_run, monkeypatch):
    # No --credentials: the client resolves the default provider (the environment, else OPTLIB_CREDENTIALS).
    run, calls = scripted_run("review")
    named = sys.argv.index("--credentials")
    monkeypatch.setattr(sys, "argv", sys.argv[:named] + sys.argv[named + 2:])
    workflow.main()
    assert json.loads((run / "summary.json").read_text())["success"] is True
    assert calls["clients"] and all(arguments[0] is None for arguments in calls["clients"])


def test_the_provider_command_shows_the_default_provider_without_its_key(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(workflow, "Client", lambda *args, **kwargs: pytest.fail("The provider command makes no model call"))
    command = ["instance-factory", "provider", "--json", "--config", str(tmp_path / "missing-config.json")]
    monkeypatch.setattr(sys, "argv", command)
    with pytest.raises(SystemExit):
        workflow.main()
    assert "No model provider: set OPTLIB_BASE_URL, OPTLIB_MODEL and OPTLIB_API_KEY" in capsys.readouterr().err
    for name, value in {"OPTLIB_BASE_URL": "https://your-provider.example/v1", "OPTLIB_MODEL": "model-a",
                        "OPTLIB_API_KEY": "environment-secret"}.items():
        monkeypatch.setenv(name, value)
    workflow.main()
    output = capsys.readouterr().out
    shown = json.loads(output)
    assert shown["source"] == "environment variables" and shown["model"] == "model-a" and shown["has_api_key"] is True
    assert shown["protocol"] == "chat_completions" and shown["web_search"] is False
    assert "environment-secret" not in output
    monkeypatch.setattr(sys, "argv", [*command, "--model", "model-b"])
    assert json.loads((workflow.main(), capsys.readouterr().out)[1])["model"] == "model-b"
    monkeypatch.setenv("OPTLIB_BASE_URL", "http://your-provider.example/v1")
    with pytest.raises(SystemExit):
        workflow.main()
    error = capsys.readouterr().err
    assert "OPTLIB_BASE_URL: Base URL must use HTTPS" in error and "environment-secret" not in error


@pytest.mark.parametrize("failure_mode", ["static", "review", "compute"])
def test_rejected_candidates_follow_repair_route_and_preserve_accepted_code(scripted_run, failure_mode):
    run, calls = scripted_run(failure_mode)
    workflow.main()
    summary = json.loads((run / "summary.json").read_text())
    assert summary["success"] is True
    assert summary["accepted_attempt"] == 1
    assert summary["generator_sha256"] == hashlib.sha256(VALID_CODE.encode()).hexdigest()
    assert (run / "generator.py").read_text() == VALID_CODE
    assert (run / "attempt_0/failure.json").exists()
    assert calls["api"].count("04_repair_1") == 1
    assert "VALIDATION FEEDBACK:" in calls["repair_prompts"][0]
    stages = [event["stage"] for event in read_events(run)]
    assert stages.index("validation_failed") < stages.index("agent_repair") < len(stages) - 1
    assert stages[-1] == "complete"
    assert "failed" not in stages
    for directory in [run, *run.glob("attempt_*")]:
        if not (directory / "events.jsonl").exists():
            continue
        for record in read_events(directory):
            contract = flow.definition()["events"][record["stage"]]
            assert set(contract["required"]) <= record.keys()
            assert record["scope"] == ("run" if directory == run else "attempt")


def test_repair_budget_exhaustion_records_terminal_failure(scripted_run):
    run, calls = scripted_run("review", always_fail=True)
    with pytest.raises(RuntimeError, match="Validation failed after 2 attempts"):
        workflow.main()
    assert calls["compute"] == ["attempt_0", "attempt_1"]  # each job starts with its review
    assert [stage for stage in calls["api"] if stage.startswith("04_")] == ["04_repair_1"]
    assert not (run / "attempt_2").exists()
    assert not (run / "summary.json").exists()
    assert read_events(run)[-1]["stage"] == "failed"
    assert flow.snapshot(run)["state"] == "failed"


def test_terminal_api_failure_does_not_trigger_code_repair(scripted_run):
    run, calls = scripted_run("review", terminal_error=True)
    with pytest.raises(RuntimeError, match="API output truncated"):
        workflow.main()
    assert calls["compute"] == ["attempt_0"]
    assert calls["repair_prompts"] == []
    assert not (run / "attempt_1").exists()
    last = read_events(run)[-1]
    assert last["stage"] == "failed"
    assert "API output truncated" in last["error"]


def test_negative_repair_budget_is_rejected_before_run_creation(scripted_run):
    run, calls = scripted_run("review")
    config_path = run.parent / "config.json"
    config = json.loads(config_path.read_text())
    config["max_repairs"] = -1
    workflow.write_json(config_path, config)
    with pytest.raises(SystemExit) as error:
        workflow.main()
    assert error.value.code == 2
    assert not run.exists()
    assert calls["api"] == []
    assert calls["compute"] == []


def test_a_miplib_identifier_as_instance_becomes_a_custom_problem(tmp_path, monkeypatch):
    config_path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(config_path, {"instance": "reblock115", "model": "fake-model", "profile": {"periods": 8}})

    class StopAtDiscovery:
        def __init__(self, *args, **kwargs):
            pass

        def call(self, stage, system, prompt, **kwargs):
            raise RuntimeError("stop after intake")

    monkeypatch.setattr(workflow, "Client", StopAtDiscovery)
    monkeypatch.setattr(sys, "argv", ["instance-factory", "run", "--config", str(config_path),
        "--credentials", str(tmp_path / "credentials-do-not-exist.txt"), "--run-dir", str(run)])
    with pytest.raises(RuntimeError, match="stop after intake"):
        workflow.main()
    problem = json.loads((run / "problem.json").read_text())
    assert problem["miplib_instance"] == "reblock115" and "reblock115" in problem["description"]
    assert problem["parameters"] == {"periods": 8}
    config = json.loads((run / "config.json").read_text())
    assert (config["instance"], config["family"], config["profile"]) == ("custom", "custom_milp", {"periods": 8})
    assert read_events(run)[0]["instance"] == "custom"


def test_a_run_without_a_problem_stops_before_creating_its_directory(tmp_path, monkeypatch):
    config_path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(config_path, {"model": "fake-model", "seeds": [1]})
    monkeypatch.setattr(sys, "argv", ["instance-factory", "run", "--config", str(config_path),
        "--credentials", str(tmp_path / "credentials-do-not-exist.txt"), "--run-dir", str(run)])
    with pytest.raises(SystemExit) as error:
        workflow.main()
    assert error.value.code == 2 and not run.exists()


@pytest.mark.parametrize("override", [None, "cli-selected-model"])
def test_provider_model_and_cli_override_match_recorded_provenance(scripted_run, monkeypatch, override):
    run, _ = scripted_run("none")
    original = workflow.Client
    requested_models = []

    class ConfiguredClient(original):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.model = "provider-selected-model"

        def call(self, *args, **kwargs):
            requested_models.append(self.model)
            return super().call(*args, **kwargs)

    monkeypatch.setattr(workflow, "Client", ConfiguredClient)
    if override:
        monkeypatch.setattr(sys, "argv", [*sys.argv, "--model", override])
    workflow.main()
    expected = override or "provider-selected-model"
    assert requested_models and set(requested_models) == {expected}
    assert json.loads((run / "config.json").read_text())["model"] == expected
    specification_event = next(e for e in read_events(run) if e["stage"] == "agent_specification")
    assert specification_event["model"] == expected and specification_event["agent"] == "OPTLIB agent"


def test_a_rejected_review_stops_the_compute_job_that_started_with_it(scripted_run, monkeypatch):
    run, calls = scripted_run("review")
    stopped = []

    def compute(candidate, config, generator, timeout):
        calls["compute"].append(candidate.name)
        if candidate.name == "attempt_0":
            deadline = time.monotonic() + 30
            while not workflow.compute.cancel_requested(candidate):
                assert time.monotonic() < deadline, "the job of the rejected candidate was not stopped"
                time.sleep(0.05)
            stopped.append(candidate.name)
            return {"success": False, "status": "cancelled", "job_id": "101"}
        result = {"success": True, "slurm_success": True, "job_id": "102"}
        workflow.write_json(candidate / "results.json", result)
        return result

    monkeypatch.setattr(workflow, "submit_and_wait", compute)
    workflow.main()
    assert stopped == ["attempt_0"] and calls["compute"] == ["attempt_0", "attempt_1"]
    assert json.loads((run / "summary.json").read_text())["accepted_attempt"] == 1
