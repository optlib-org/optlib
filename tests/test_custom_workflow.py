"""Custom tasks use runtime contracts and preserve honest failure/provenance states."""

import collections
import json
from pathlib import Path
import re
import socket
import sys
import threading
import time

import pytest

from instance_factory import discovery, generic_prompts, lint, skills, workflow
from instance_factory.problem import public_url, validate_problem


PARAMETER_FINDINGS = lint.parameter_findings


@pytest.fixture(autouse=True)
def toy_generators_ignore_their_parameters(monkeypatch):
    """The toy generators here ignore their declared parameters; the parameter rule has its own tests."""
    monkeypatch.setattr(lint, "parameter_findings", lambda tree, schema: [])


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://127.0.0.1/x", "http://localhost/x",
    "http://169.254.169.254/latest", "http://[::1]/", "https://user:secret@example.com", "https://example.com:8765"])
def test_intake_rejects_nonpublic_source_urls(url):
    with pytest.raises(ValueError):
        public_url(url)



def violation(text, where="L0004"):
    """A review issue that shows a violation: the harness counts only these."""
    return {"where": where, "wrong": text, "required": "the specification", "consequence": "a solution the task forbids"}

def test_task_parameters_are_kept_as_given():
    task = validate_problem({"description": "New rolling-horizon batch scheduling", "parameters": {
        "machines": 4, "setup_matrix": [[0, 3], [4, 0]], "host": "equipment", "error": 0.01}})
    assert task["parameters"]["host"] == "equipment"
    assert task["allow_synthetic_data"] is True
    with pytest.raises(ValueError, match="finite JSON"):
        validate_problem({"description": "Problem", "parameters": {"x": float("nan")}})


def test_fetch_rejects_private_redirect_before_second_request(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [(2, 1, 6, "", ("93.184.216.34", 443))])
    calls = []

    class Response:
        status_code = 302
        headers = {"Location": "http://127.0.0.1/private"}
        def close(self):
            pass

    def request(url, **kwargs):
        calls.append(url)
        return Response()

    monkeypatch.setattr(discovery.requests, "get", request)
    with pytest.raises(ValueError, match="private|public"):
        discovery.fetch_public("https://example.com/paper")
    assert calls == ["https://example.com/paper"]


def test_failed_discovery_records_description_only_without_fake_sources(tmp_path, monkeypatch):
    def unavailable(*args, **kwargs):
        raise OSError("Test network unavailable")
    monkeypatch.setattr(discovery, "search", unavailable)
    monkeypatch.setattr(discovery, "fetch_public", unavailable)
    task = validate_problem({"description": "Unregistered setup scheduling problem", "source_urls": ["https://example.com/paper"]})
    records = discovery.collect(task, {"queries": ["scheduling formulation"]}, tmp_path)
    assert records == []
    assert json.loads((tmp_path / "source_registry.json").read_text())["sources"] == []
    assert json.loads((tmp_path / "discovery.json").read_text())["grounding_status"] == "user_description_only"
    assert "No public documents" in discovery.context(records)


def test_discovery_drops_missing_miplib_pages_and_fetches_links_in_one_form(tmp_path, monkeypatch):
    fetched = []
    page = b"<html><body>" + b"A formulation of the cutting stock problem with patterns and rolls. " * 4 + b"</body></html>"

    def fetch(url):
        fetched.append(url)
        if "miplib.zib.de/instance_details_cutstock" in url:
            return page, "https://miplib.zib.de/", "text/html"  # miplib.zib.de sends unknown instances to its front page
        return page + url.encode(), url, "text/html"

    monkeypatch.setattr(discovery, "fetch_public", fetch)
    task = validate_problem({"description": "Cutting stock", "source_urls": [
        "https://link.springer.com/article/10.1007/s12532-020-00194-3?error=cookies_not_supported&code=1"]})
    records = discovery.collect(task, {"candidate_urls": ["https://miplib.zib.de/?instance_details_cutstock.html"]}, tmp_path)
    assert fetched == ["https://link.springer.com/article/10.1007/s12532-020-00194-3",
                       "https://miplib.zib.de/instance_details_cutstock.html"]
    assert [record["url"] for record in records] == ["https://link.springer.com/article/10.1007/s12532-020-00194-3"]
    failures = json.loads((tmp_path / "discovery.json").read_text())["failures"]
    assert any("MIPLIB 2017 has no instance cutstock" in failure.get("reason", "") for failure in failures)


def test_discovery_fetches_every_named_source_and_bounds_only_found_ones(tmp_path, monkeypatch):
    fetched = []

    def fetch(url):
        fetched.append(url)
        name = url.rstrip("/").rsplit("/", 1)[1]
        links = "".join(f'<a href="https://example.org/{name}-{index}.pdf">paper</a>' for index in range(2))
        body = "Crew pairing rules, rest limits and pay guarantees. " * 300 + url + links  # full texts
        return f"<html><body>{body}</body></html>".encode(), url, "text/html"

    monkeypatch.setattr(discovery, "fetch_public", fetch)
    named = [f"https://example.com/source{index}" for index in range(8)]
    task = validate_problem({"description": "Crew pairing", "source_urls": named, "miplib_instance": "air05"})
    records = discovery.collect(task, {}, tmp_path)
    urls = [record["url"] for record in records]
    page = "https://miplib.zib.de/instance_details_air05.html"
    assert set(named) | {page} <= set(urls)
    assert len(urls) == len(fetched) == len(named) + 1 + 5
    assert json.loads((tmp_path / "discovery.json").read_text())["failures"] == []


@pytest.mark.parametrize("preceding_distance", [1350, 2100])
def test_source_context_deduplicates_mirrors_and_keeps_late_benchmark_formulation(tmp_path, preceding_distance):
    # The benchmark equation precedes its MIPLIB mention. Do not put a search
    # keyword in the equation itself: that would let the old 1,200-character
    # lookbehind pass despite omitting the actual benchmark restriction.
    restriction = "For every period: sum_i setup[i,t] <= 1. (48)"
    marker = "One of these benchmark instances also appears in MIPLIB."
    intervening = ("Experimental detail. " * 150)[:preceding_distance]
    text = ("[PDF PAGE 1] General model\n" + "Background. " * 6000
            + "\n[PDF PAGE 9]\n2.3. Computations.\n" + restriction + "\n"
            + intervening + "\n" + marker + "\n" + "References. " * 1000)
    assert text.index(marker) - text.index(restriction) > 1200
    paper = tmp_path / "paper.txt"
    paper.write_text(text)
    record = {"url": "https://example.com/paper", "resolved_url": "https://example.com/paper.pdf",
              "kind": "pdf", "sha256": "same-document", "text_path": str(paper)}
    budget = 12000
    context = discovery.context([record, {**record, "url": "https://example.com/mirror"}], budget=budget)
    assert context.count("RETRIEVED SOURCE") == 1
    assert context.count(restriction) == 1
    assert marker in context
    assert "[PDF PAGE 9]" in context
    assert "https://example.com/mirror" not in context
    ranges = [(int(start), int(end)) for start, end in re.findall(r"\[EXCERPT characters (\d+)-(\d+)\]", context)]
    assert ranges
    assert sum(end - start for start, end in ranges) <= budget
    assert all(end <= next_start for (_, end), (next_start, _) in zip(ranges, ranges[1:]))
    # Source budget excludes citation and excerpt labels; allow bounded overhead.
    assert len(context) < budget + 1000


@pytest.mark.parametrize("case", ["passed", "inconclusive", "review_rejection"])
def test_unregistered_task_runs_generic_pipeline_and_never_repairs_no_incumbent(tmp_path, monkeypatch, case):
    inconclusive = case == "inconclusive"
    calls, computes = [], []
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    config = {"instance": "custom", "family": "custom_milp", "model": "mock", "family_check": "off", "problem_check": "off", "max_repairs": 2,
              "problem": {"description": "An entirely new scheduling application", "parameters": {"jobs": 8}},
              "seeds": [42], "slurm": {"memory": "1G", "time": "00:05:00"}}
    path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(path, config)

    class Client:
        def __init__(self, *args):
            self.model = "mock"
        def call(self, stage, system, prompt, **kwargs):
            calls.append(stage)
            assert system == generic_prompts.SYSTEM
            if stage == "00_skills":
                return {"problem": "p", "skills": []}
            if stage == "00_discovery":
                return {"queries": []}
            if stage == "01_specification":
                return {"ready": True, "family": "new_scheduling", "variables": ["assignment"], "objective": "minimize cost",
                        "constraints": ["resource capacity"], "data_recipe": "Synthetic durations", "evidence_links": []}
            if stage == "02_implementation":
                return {"python_code": code}
            if stage == "03_review_0" and case == "review_rejection":
                # One code review, in the adversarial stance.
                assert "adversarial semantic audit" in prompt
                return {"approved": False, "issues": [violation("Missing a required terminal condition")]}
            if stage.startswith(("03_review_", "03_fidelity_", "03_recipe_")):
                return {"approved": True}
            if stage.startswith("03_crosscheck_"):
                assert "def generate_data" in prompt and "return None" not in prompt.split("DATA GENERATOR")[1]
                # The first version reads the specification, the second the task and its sources instead.
                assert ("SPECIFICATION:" in prompt) is not stage.endswith("_v2")
                assert ("RETRIEVED EVIDENCE:" in prompt) is stage.endswith("_v2")
                return {"python_code": "def build_model(data):\n    return None\n"}
            if stage == "04_repair_1" and case == "review_rejection":
                assert "Missing a required terminal condition" in prompt
                return {"python_code": code}
            pytest.fail("Unexpected API call: " + stage)

    def collect(problem, plan, directory, web=None):
        workflow.write_json(directory / "evidence/index.json", [])
        workflow.write_json(directory / "source_registry.json", {"sources": []})
        return []

    def compute(candidate, current, generator, timeout):
        computes.append(json.loads(json.dumps(current)))  # the settings the job starts with
        return {"success": not inconclusive, "repairable": not inconclusive, "job_id": "42", "slurm_success": not inconclusive,
                "validation": {"domain_validation": "not_available"}}

    monkeypatch.setattr(workflow, "Client", Client)
    monkeypatch.setattr(discovery, "collect", collect)
    monkeypatch.setattr(workflow, "submit_and_wait", compute)
    monkeypatch.setattr(sys, "argv", ["run.py", "run", "--config", str(path), "--run-dir", str(run)])
    if inconclusive:
        with pytest.raises(RuntimeError, match="inconclusive"):
            workflow.main()
        assert not (run / "summary.json").exists()
    else:
        workflow.main()
        assert json.loads((run / "summary.json").read_text())["validation"]["domain_validation"] == "not_available"
        assert (run / "final_recipe.json").exists()
    assert computes[0]["profile"] == {"jobs": 8}
    # The job starts with the reviews and reads the independent versions once the orchestrator writes them.
    assert computes[0]["crosscheck"] == {"mode": "gate", "pending": "crosscheck_modules.json"}
    last = run / f"attempt_{len(computes) - 1}"
    published = json.loads((last / "crosscheck_modules.json").read_text())
    assert [Path(m).name for m in published["modules"]] == ["independent_build_model.py", "independent_build_model_2.py"]
    assert published["bases"] == ["specification", "task"]
    assert json.loads((last / "config.json").read_text())["crosscheck"] == published  # resolved for later jobs
    assert json.loads((run / "parameter_schema.json").read_text())[0]["adjustable"] is False
    # The code review, the fidelity and data-recipe reviews, independent versions and the compute job run concurrently.
    def review_phase(attempt):
        return [f"03_review_{attempt}", f"03_fidelity_{attempt}", f"03_recipe_{attempt}",
                f"03_crosscheck_{attempt}", f"03_crosscheck_{attempt}_v2"]

    assert calls[:4] == ["00_discovery", "00_skills", "01_specification", "02_implementation"]
    if case == "review_rejection":
        # The rejected candidate's job also ran; the accepted repair ran its own.
        assert len(computes) == 2 and len(calls) == 15
        assert collections.Counter(calls[4:]) == collections.Counter([*review_phase(0), "04_repair_1", *review_phase(1)])
        assert calls.index("04_repair_1") > calls.index("03_review_0")
        assert json.loads((run / "attempt_0/review.json").read_text())["approved"] is False
    else:
        assert len(computes) == 1 and sorted(calls[4:]) == sorted(review_phase(0))


def test_compute_script_runs_the_generic_worker_in_the_sandbox(tmp_path):
    config = {"instance": "custom", "compute": {"backend": "slurm"},  # explicit: auto depends on whether sbatch exists
              "slurm": {"account": "example-account", "partition": "short", "time": "00:05:00",
              "memory": "2G", "python_module": "python/3.12.10", "cpus": 1, "environment": "/opt/example/env"}}
    script = workflow.compute_script(tmp_path, config, tmp_path / "generator.py").read_text()
    assert "--net --mount --fork bash" in script and "python -m instance_factory.generic_worker" in script
    assert "#SBATCH --account=example-account" in script


def test_resume_preserves_latest_repair_instead_of_original_draft(tmp_path):
    for index in (1, 2, 10):
        path = tmp_path / f"attempt_{index}/generator.py"
        path.parent.mkdir()
        path.write_text(f"candidate_{index}")
    code, path = workflow.resume_implementation(tmp_path)
    assert code == "candidate_10"
    assert path.parent.name == "attempt_10"


def test_static_fix_and_missing_verdict_do_not_consume_repair_attempts(tmp_path, monkeypatch):
    calls, computes = [], []
    good = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    broken = "try:\n    import math\nexcept ImportError:\n    math = None\n\n" + good
    config = {"instance": "custom", "family": "custom_milp", "model": "mock", "family_check": "off", "problem_check": "off", "max_repairs": 0,
              "problem": {"description": "A new routing application", "parameters": {"stops": 6}},
              "seeds": [42], "slurm": {"memory": "1G", "time": "00:05:00"}}
    path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(path, config)

    class Client:
        def __init__(self, *args):
            self.model = "mock"
        def call(self, stage, system, prompt, **kwargs):
            calls.append(stage)
            if stage == "00_skills":
                return {"problem": "p", "skills": []}
            if stage == "00_discovery":
                return {"queries": []}
            if stage == "01_specification":
                return {"ready": True, "variables": ["route"], "objective": "minimize distance",
                        "constraints": ["visit once"], "data_recipe": "Synthetic points", "evidence_links": []}
            if stage == "02_implementation":
                return {"python_code": broken}
            if stage == "02_static_fix_0_1":
                assert "line 1 `try:`" in prompt and "STATIC AUDIT FIX" in prompt
                return {"python_code": good}
            if stage == "03_review_0":
                return {"semantic_checks": ["looks fine"], "notes": "no verdict given"}
            if stage == "03_review_0_verdict":
                assert prompt.endswith(generic_prompts.MISSING_VERDICT)
                return {"semantic_checks": ["still fine"], "issues": []}  # verdict omitted again, no issues
            if stage.startswith(("03_fidelity_", "03_recipe_")):
                return {"issues": [], "approved": True}
            if stage.startswith("03_crosscheck_"):
                return {"python_code": "def build_model(data):\n    return None\n"}
            pytest.fail("Unexpected API call: " + stage)

    def collect(problem, plan, directory, web=None):
        workflow.write_json(directory / "evidence/index.json", [])
        workflow.write_json(directory / "source_registry.json", {"sources": []})
        return []

    def compute(candidate, current, generator, timeout):
        computes.append(generator.read_text())
        return {"success": True, "job_id": "7", "slurm_success": True, "validation": {}}

    monkeypatch.setattr(workflow, "Client", Client)
    monkeypatch.setattr(discovery, "collect", collect)
    monkeypatch.setattr(workflow, "submit_and_wait", compute)
    monkeypatch.setattr(sys, "argv", ["run.py", "run", "--config", str(path), "--run-dir", str(run)])
    workflow.main()
    assert computes == [good] and (run / "generator.py").read_text() == good
    assert calls[:5] == ["00_discovery", "00_skills", "01_specification", "02_implementation", "02_static_fix_0_1"]
    review_calls = [stage for stage in calls if stage.startswith("03_review_")]  # crosscheck calls run concurrently
    assert review_calls[:2] == ["03_review_0", "03_review_0_verdict"]
    events = [json.loads(line)["stage"] for line in (run / "events.jsonl").read_text().splitlines()]
    assert "agent_static_fix" in events and "agent_repair" not in events
    review = json.loads((run / "attempt_0/review.json").read_text())
    # The second answer shows no violation, so the review approves.
    assert review["approved"] is True and review["issues"] == []


@pytest.mark.parametrize("first, second, expected", [
    ({"python_code": "code", "fixes": ["f"]}, None, ["04_repair_2"]),
    ({"fixes": ["f"]}, {"python_code": "code"}, ["04_repair_2", "04_repair_2_compact"]),
    ({}, {}, ["04_repair_2", "04_repair_2_compact"]),
])
def test_truncated_code_answers_use_complete_code_before_a_compact_retry(first, second, expected):
    from instance_factory.llm import TruncatedOutput
    calls = []

    class Client:
        def call(self, stage, system, prompt, **kwargs):
            calls.append(stage)
            raise TruncatedOutput("cut", partial=first if stage == "04_repair_2" else second)

    if "python_code" in {**first, **(second or {})}:
        assert workflow.call_compact(Client(), "04_repair_2", "system", "prompt")["python_code"] == "code"
    else:
        with pytest.raises(TruncatedOutput):
            workflow.call_compact(Client(), "04_repair_2", "system", "prompt")
    assert calls == expected


def test_unchanged_repair_is_asked_again_and_truncated_review_retried_compactly(tmp_path, monkeypatch):
    from instance_factory.llm import TruncatedOutput
    calls, computes = [], []
    first = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    fixed = first.replace("return {}", "return {'fixed': 1}")
    config = {"instance": "custom", "family": "custom_milp", "model": "mock", "family_check": "off", "problem_check": "off", "max_repairs": 1,
              "problem": {"description": "A new routing application", "parameters": {"stops": 6}},
              "seeds": [42], "slurm": {"memory": "1G", "time": "00:05:00"}}
    path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(path, config)

    class Client:
        def __init__(self, *args):
            self.model = "mock"
        def call(self, stage, system, prompt, **kwargs):
            calls.append(stage)
            if stage == "00_skills":
                return {"problem": "p", "skills": []}
            if stage == "00_discovery":
                return {"queries": []}
            if stage == "01_specification":
                return {"ready": True, "variables": ["route"], "objective": "minimize distance",
                        "constraints": ["visit once"], "data_recipe": "Synthetic points", "evidence_links": []}
            if stage == "02_implementation":
                return {"python_code": first}
            if stage == "03_review_0":
                raise TruncatedOutput("cut")
            if stage.startswith(("03_fidelity_", "03_recipe_")):
                return {"issues": [], "approved": True}
            if stage.startswith("03_review_"):
                if stage == "03_review_0_compact":
                    assert prompt.endswith(generic_prompts.COMPACT_RETRY)
                assert "never put these in issues: the feasibility_witness" in prompt
                return {"issues": [], "approved": True, "harness_checked_notes": ["witness sets z=0 on descending edges"]}
            if stage.startswith("03_crosscheck_"):
                return {"python_code": "def build_model(data):\n    return None\n"}
            if stage == "04_repair_1":
                assert "REVIEWER NOTES ON HARNESS-CHECKED ITEMS" in prompt and "z=0 on descending edges" in prompt
                return {"python_code": first, "fixes": ["flattened the witness"]}
            if stage == "04_repair_1_unchanged":
                assert "REPAIR NOT APPLIED" in prompt and "flattened the witness" in prompt
                return {"python_code": fixed, "fixes": ["flattened the witness"]}
            pytest.fail("Unexpected API call: " + stage)

    def collect(problem, plan, directory, web=None):
        workflow.write_json(directory / "evidence/index.json", [])
        workflow.write_json(directory / "source_registry.json", {"sources": []})
        return []

    def compute(candidate, current, generator, timeout):
        computes.append(generator.read_text())
        if len(computes) == 1:
            return {"success": False, "status": "failed", "repairable": True,
                    "error": {"type": "InvalidFeasibilityWitness", "message": "names x, y"}}
        return {"success": True, "job_id": "7", "slurm_success": True, "validation": {}}

    monkeypatch.setattr(workflow, "Client", Client)
    monkeypatch.setattr(discovery, "collect", collect)
    monkeypatch.setattr(workflow, "submit_and_wait", compute)
    monkeypatch.setattr(sys, "argv", ["run.py", "run", "--config", str(path), "--run-dir", str(run)])
    workflow.main()
    assert computes == [first, fixed]
    assert "03_review_0_compact" in calls and calls.index("04_repair_1_unchanged") == calls.index("04_repair_1") + 1


@pytest.mark.parametrize("repair_outcome", ["fixed", "broken", "call_fails", "compute_fails"])
def test_invalid_witness_goes_to_repair_first_and_falls_back_to_the_certified_candidate(tmp_path, monkeypatch, repair_outcome):
    computes = []
    first = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    repaired = first.replace("return {}", "return {'repaired': 1}")
    config = {"instance": "custom", "family": "custom_milp", "model": "mock", "family_check": "off", "problem_check": "off", "max_repairs": 1,
              "problem": {"description": "A new routing application", "parameters": {"stops": 6}},
              "seeds": [42], "slurm": {"memory": "1G", "time": "00:05:00"}}
    path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(path, config)

    class Client:
        def __init__(self, *args):
            self.model = "mock"
        def call(self, stage, system, prompt, **kwargs):
            if stage == "00_skills":
                return {"problem": "p", "skills": []}
            if stage == "00_discovery":
                return {"queries": []}
            if stage == "01_specification":
                return {"ready": True, "variables": ["route"], "objective": "minimize distance",
                        "constraints": ["visit once"], "data_recipe": "Synthetic points", "evidence_links": []}
            if stage == "02_implementation":
                return {"python_code": first}
            if stage.startswith(("03_review_", "03_fidelity_", "03_recipe_")):
                return {"issues": [], "approved": True}
            if stage.startswith("03_crosscheck_"):
                return {"python_code": "def build_model(data):\n    return None\n"}
            if stage.startswith("04_repair_1") and repair_outcome == "call_fails":
                from instance_factory.llm import TruncatedOutput
                raise TruncatedOutput("LLM output truncated")
            if stage == "04_repair_1":
                assert "planted feasibility_witness violates the model" in prompt and "solver activity" in prompt
                return {"python_code": repaired}
            pytest.fail("Unexpected API call: " + stage)

    def collect(problem, plan, directory, web=None):
        workflow.write_json(directory / "evidence/index.json", [])
        workflow.write_json(directory / "source_registry.json", {"sources": []})
        return []

    def compute(candidate, current, generator, timeout):
        computes.append(generator.read_text())
        if len(computes) == 1:
            return {"success": True, "job_id": "7", "slurm_success": True, "validation": {},
                    "feasibility": {"witness_invalid": 1},
                    "witness_warning": {"seed": 42, "instances": 1, "message": "row cap violated; cap: solver activity 3"}}
        if repair_outcome == "fixed":
            return {"success": True, "job_id": "8", "slurm_success": True, "validation": {}}
        if repair_outcome == "compute_fails":
            raise RuntimeError("Command failed: sbatch --test-only job.sh\nallocation failure: Socket timed out")
        return {"success": False, "status": "failed", "repairable": True, "error": {"type": "KeyError", "message": "x"}}

    monkeypatch.setattr(workflow, "Client", Client)
    monkeypatch.setattr(discovery, "collect", collect)
    monkeypatch.setattr(workflow, "submit_and_wait", compute)
    monkeypatch.setattr(sys, "argv", ["run.py", "run", "--config", str(path), "--run-dir", str(run)])
    workflow.main()
    summary = json.loads((run / "summary.json").read_text())
    if repair_outcome == "call_fails":
        assert computes == [first] and summary["accepted_attempt"] == 0
        assert "repair call failed (TruncatedOutput)" in summary["acceptance_note"]
        return
    assert computes == [first, repaired]
    if repair_outcome == "compute_fails":
        # The scheduler failed on the repaired candidate: the certified candidate still stands.
        assert summary["accepted_attempt"] == 0 and "Attempt 1 could not be validated (RuntimeError)" in summary["acceptance_note"]
        assert (run / "generator.py").read_text() == first
        return
    if repair_outcome == "fixed":
        assert summary["accepted_attempt"] == 1 and "acceptance_note" not in summary
        assert (run / "generator.py").read_text() == repaired
    else:
        assert summary["accepted_attempt"] == 0 and "modeling error" in summary["acceptance_note"]
        assert (run / "generator.py").read_text() == first


def test_failure_feedback_keeps_status_and_error_first_and_drops_manifests():
    result = {"success": False, "status": "failed", "repairable": True, "host": "node017",
              "instances": [{"manifest": {"bulk": "x" * 50000}}],
              "generation_checks": [{"seed": 1}, {"seed": 2, "witness_check": {"errors": ["row r1 violated"]}}],
              "error": {"type": "ValueError", "message": "Validation profile small failed: pure LP"},
              "compute_log_tail": "y" * 10000}
    text = workflow.failure_feedback(result, limit=4000)
    assert text.startswith('{"status": "failed", "repairable": true, "error": {"type": "ValueError"')
    assert "bulk" not in text and "node017" not in text and '"seed": 1}' not in text and "row r1 violated" in text
    assert len(text) < 4200


def test_citation_check_ignores_scheme_query_and_trailing_slash():
    cited = workflow.normal_url("https://link.springer.com/content/pdf/10.1007/BF02568529.pdf")
    assert cited == workflow.normal_url("http://link.springer.com/content/pdf/10.1007/BF02568529.pdf")
    assert cited == workflow.normal_url("https://link.springer.com/content/pdf/10.1007/BF02568529.pdf?error=cookies_not_supported")
    assert workflow.normal_url("https://www.miplib.zib.de/a/") == workflow.normal_url("https://miplib.zib.de/a")
    assert workflow.normal_url("https://example.org/other.pdf") != cited and workflow.normal_url(None) == ""


def test_size_limit_failure_lets_the_repair_lower_size_defaults(tmp_path, monkeypatch):
    profiles = []
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    config = {"instance": "custom", "family": "custom_milp", "model": "mock", "family_check": "off", "max_repairs": 1, "crosscheck": "off",
              "problem": {"description": "A new covering application", "parameters": {"rows": 50}},
              "seeds": [42], "slurm": {"memory": "1G", "time": "00:05:00"}}
    path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(path, config)

    class Client:
        def __init__(self, *args):
            self.model = "mock"
        def call(self, stage, system, prompt, **kwargs):
            if stage == "00_skills":
                return {"problem": "p", "skills": []}
            if stage == "00_discovery":
                return {"queries": []}
            if stage == "01_specification":
                return {"ready": True, "variables": ["x"], "objective": "minimize cost", "constraints": ["cover"],
                        "data_recipe": "Synthetic", "evidence_links": [],
                        "parameter_schema": [
                            # A default above the declared maximum moves inside the range.
                            {"name": "cols", "type": "integer", "default": 63009, "minimum": 100, "maximum": 30000, "role": "size"},
                            {"name": "rows", "type": "integer", "default": 50, "minimum": 10, "maximum": 500, "role": "size"}]}
            if stage == "02_implementation":
                return {"python_code": code}
            if stage.startswith(("03_review_", "03_fidelity_", "03_recipe_")):
                return {"issues": [], "approved": True}
            if stage == "04_repair_1":
                assert "SIZE LIMIT" in prompt and "cols=30000 [100, 30000]" in prompt and "rows=" not in prompt.split("SIZE LIMIT")[1].split("\n")[0]
                return {"python_code": code, "fixes": ["smaller default"], "parameter_defaults": {"cols": 15000, "rows": 20}}
            pytest.fail("Unexpected API call: " + stage)

    def collect(problem, plan, directory, web=None):
        workflow.write_json(directory / "evidence/index.json", [])
        workflow.write_json(directory / "source_registry.json", {"sources": []})
        return []

    def compute(candidate, current, generator, timeout):
        profiles.append(dict(current["profile"]))
        if len(profiles) == 1:
            return {"success": False, "status": "failed", "repairable": True, "error": {
                "type": "ValueError", "message": "Model must have 1–20,000 variables but has 30,000 (x_*: 30,000)"}}
        return {"success": True, "job_id": "8", "slurm_success": True, "validation": {}}

    monkeypatch.setattr(workflow, "Client", Client)
    monkeypatch.setattr(discovery, "collect", collect)
    monkeypatch.setattr(workflow, "submit_and_wait", compute)
    monkeypatch.setattr(sys, "argv", ["run.py", "run", "--config", str(path), "--run-dir", str(run)])
    workflow.main()
    # Unchanged code is accepted as a repair here because the defaults changed; the task's rows stay fixed.
    assert profiles == [{"cols": 30000, "rows": 50}, {"cols": 15000, "rows": 50}]
    schema = {entry["name"]: entry for entry in json.loads((run / "parameter_schema.json").read_text())}
    assert schema["cols"]["default"] == 15000 and schema["cols"]["maximum"] == 30000
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    resized = next(e for e in events if e["stage"] == "parameter_defaults")
    assert resized["applied"] == {"cols": 15000} and resized["rejected"] == {"rows": "set by the task"}


def test_dns_answers_are_cached_but_failures_are_not(monkeypatch):
    from instance_factory import netcache
    lookups = []

    def resolver(host, port, family=0, type=0, proto=0, flags=0):
        lookups.append(host)
        if host == "missing.example":
            raise socket.gaierror("not found")
        return [(2, 1, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(netcache, "_system_getaddrinfo", resolver)
    netcache.clear()
    for _ in range(3):
        assert netcache.cached_getaddrinfo("example.com", 443, type=socket.SOCK_STREAM)[0][4] == ("93.184.216.34", 443)
    for _ in range(2):
        with pytest.raises(socket.gaierror):
            netcache.cached_getaddrinfo("missing.example", 443)
    assert lookups == ["example.com", "missing.example", "missing.example"]
    netcache.clear()


@pytest.mark.parametrize("publishing", ["auto", "off"])
def test_trivial_instances_are_accepted_without_calibration_or_a_difficulty_repair(tmp_path, monkeypatch, publishing,
                                                                                   workflow_runs_stop_at_acceptance):
    calls, computes = [], []
    code = ("import random\n\ndef generate_data(seed, profile):\n    return {'cols': profile['cols']}\n\n"
            "def build_model(data):\n    return None\n")
    config = {"instance": "custom", "family": "custom_milp", "model": "mock", "family_check": "off", "max_repairs": 1, "crosscheck": "off",
              "problem": {"description": "A new covering application", "parameters": {}},
              "seeds": [42, 43], "slurm": {"memory": "1G", "time": "00:05:00"}}
    path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(path, config)

    class Client:
        def __init__(self, *args):
            self.model = "mock"
        def call(self, stage, system, prompt, **kwargs):
            calls.append(stage)
            if stage == "00_skills":
                return {"problem": "p", "skills": []}
            if stage == "00_discovery":
                return {"queries": []}
            if stage == "01_specification":
                return {"ready": True, "variables": ["x"], "objective": "minimize cost", "constraints": ["cover"],
                        "data_recipe": "Synthetic", "evidence_links": [], "parameter_schema": [
                            {"name": "cols", "type": "integer", "default": 30, "minimum": 10, "maximum": 400, "role": "size"}]}
            if stage == "02_implementation":
                return {"python_code": code}
            if stage.startswith(("03_review_", "03_fidelity_", "03_recipe_")):
                return {"issues": [], "approved": True}
            pytest.fail("Unexpected API call: " + stage)

    def collect(problem, plan, directory, web=None):
        workflow.write_json(directory / "evidence/index.json", [])
        workflow.write_json(directory / "source_registry.json", {"sources": []})
        return []

    def compute(candidate, current, generator, timeout, module=None, module_args=None, array_size=None):
        computes.append(module or dict(current["profile"]))
        return {"success": True, "job_id": "8", "slurm_success": True, "validation": {},
                "instances": [{"seed": seed, "manifest": {"difficulty": {"tier": "trivial"}}} for seed in (42, 43)],
                "usefulness": {"status": "flagged", "tiers": {"trivial": 2}, "trivial_fraction": 1.0}}

    monkeypatch.setattr(workflow, "Client", Client)
    monkeypatch.setattr(discovery, "collect", collect)
    monkeypatch.setattr(workflow, "submit_and_wait", compute)
    monkeypatch.setattr(sys, "argv", ["run.py", "run", "--config", str(path), "--run-dir", str(run), "--publish", publishing])
    workflow.main()
    summary = json.loads((run / "summary.json").read_text())
    # The defaults search of the publish stage chooses instances that are not quick to solve; acceptance only reports.
    assert computes == [{"cols": 30}] and not any(stage.startswith("04_repair") for stage in calls)
    assert summary["accepted_attempt"] == 0 and summary["usefulness"]["status"] == "flagged"
    assert (run / "generator.py").read_text() == code
    # The accepted run is published unless publishing is off.
    assert workflow_runs_stop_at_acceptance == ([run] if publishing == "auto" else [])


@pytest.mark.parametrize("scenario", ["fits", "fails_again"])
def test_measured_size_fit_lowers_the_defaults_and_validates_the_same_candidate_again(tmp_path, monkeypatch, scenario):
    calls, computes = [], []
    code = ("import random\n\ndef generate_data(seed, profile):\n    return {'cols': profile['cols']}\n\n"
            "def build_model(data):\n    return None\n")
    config = {"instance": "custom", "family": "custom_milp", "model": "mock", "family_check": "off", "max_repairs": 1, "crosscheck": "off",
              "problem": {"description": "A new covering application", "parameters": {"rows": 7}},
              "seeds": [42, 43], "slurm": {"memory": "1G", "time": "00:05:00"}}
    path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(path, config)

    class Client:
        def __init__(self, *args):
            self.model = "mock"
        def call(self, stage, system, prompt, **kwargs):
            calls.append(stage)
            if stage == "00_skills":
                return {"problem": "p", "skills": []}
            if stage == "00_discovery":
                return {"queries": []}
            if stage == "01_specification":
                return {"ready": True, "variables": ["x"], "objective": "minimize cost", "constraints": ["cover"],
                        "data_recipe": "Synthetic", "evidence_links": [], "parameter_schema": [
                            {"name": "cols", "type": "integer", "default": 300, "minimum": 10, "maximum": 400, "role": "size"},
                            {"name": "rows", "type": "integer", "default": 7, "minimum": 2, "maximum": 50, "role": "size"}]}
            if stage == "02_implementation":
                return {"python_code": code}
            if stage.startswith(("03_review_", "03_fidelity_", "03_recipe_")):
                return {"issues": [], "approved": True}
            if stage == "04_repair_1":
                assert "InvalidFeasibilityWitness" in prompt and "Model must have" not in prompt
                # The review approved the model, so a witness repair changes the data recipe.
                return {"python_code": code.replace("profile['cols']}", "profile['cols'], 'planted': 1}"), "fixes": ["witness"]}
            pytest.fail("Unexpected API call: " + stage)

    def collect(problem, plan, directory, web=None):
        workflow.write_json(directory / "evidence/index.json", [])
        workflow.write_json(directory / "source_registry.json", {"sources": []})
        return []

    def compute(candidate, current, generator, timeout, module=None, module_args=None, array_size=None):
        computes.append((candidate.relative_to(run).as_posix(), dict(current["profile"])))
        if current["profile"]["cols"] == 300:
            return {"success": False, "status": "failed", "repairable": True, "job_id": "1",
                    "error": {"type": "ValueError", "message": "Model must have 1–20,000 variables but has 90,000 (x_*: 90,000)"},
                    "size_fit": {"status": "fits", "factor": 0.25, "profile": {"cols": 75, "rows": 2}, "probes": []}}
        if scenario == "fails_again" and "'planted': 1" not in generator.read_text():
            return {"success": False, "status": "failed", "repairable": True, "job_id": "2",
                    "error": {"type": "InvalidFeasibilityWitness", "message": "Invalid feasibility_witness: cover"}}
        return {"success": True, "job_id": "3", "slurm_success": True, "validation": {},
                "instances": [{"seed": 42, "manifest": {"difficulty": {"tier": "easy"}}}],
                "usefulness": {"status": "passed", "tiers": {"easy": 2}, "trivial_fraction": 0.0}}

    monkeypatch.setattr(workflow, "Client", Client)
    monkeypatch.setattr(discovery, "collect", collect)
    monkeypatch.setattr(workflow, "submit_and_wait", compute)
    monkeypatch.setattr(sys, "argv", ["run.py", "run", "--config", str(path), "--run-dir", str(run)])
    workflow.main()
    summary = json.loads((run / "summary.json").read_text())
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    resize = next(e for e in events if e["stage"] == "parameter_defaults")
    # The task-supplied rows stays at 7; only the agent-declared size moves.
    assert resize["source"] == "measured" and resize["applied"] == {"cols": 75} and resize["rejected"] == {"rows": "set by the task"}
    assert json.loads((run / "parameter_schema.json").read_text())[0]["default"] == 75
    if scenario == "fits":
        assert computes == [("attempt_0", {"cols": 300, "rows": 7}), ("attempt_0/resized", {"cols": 75, "rows": 7})]
        assert summary["accepted_attempt"] == 0 and not any(stage.startswith("04_repair") for stage in calls)
        assert summary["instances"] and (run / "generator.py").read_text() == code
    else:
        assert computes == [("attempt_0", {"cols": 300, "rows": 7}), ("attempt_0/resized", {"cols": 75, "rows": 7}),
                            ("attempt_1", {"cols": 75, "rows": 7})]
        assert summary["accepted_attempt"] == 1 and "04_repair_1" in calls


@pytest.mark.parametrize("scenario", ["fits", "fails_there"])
def test_reference_fit_moves_the_defaults_to_the_original_size_and_validates_again(tmp_path, monkeypatch, scenario):
    calls, computes = [], []
    code = ("import random\n\ndef generate_data(seed, profile):\n    return {'cols': profile['cols']}\n\n"
            "def build_model(data):\n    return None\n")
    config = {"instance": "custom", "family": "custom_milp", "model": "mock", "family_check": "off", "max_repairs": 1,
              "crosscheck": "off", "problem": {"description": "A new covering application", "parameters": {"rows": 7}},
              "seeds": [42, 43], "slurm": {"memory": "1G", "time": "00:05:00"}}
    path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(path, config)

    class Client:
        def __init__(self, *args):
            self.model = "mock"
        def call(self, stage, system, prompt, **kwargs):
            calls.append(stage)
            if stage == "00_skills":
                return {"problem": "p", "skills": []}
            if stage == "00_discovery":
                return {"queries": []}
            if stage == "01_specification":
                return {"ready": True, "variables": ["x"], "objective": "minimize cost", "constraints": ["cover"],
                        "data_recipe": "Synthetic", "evidence_links": [], "parameter_schema": [
                            {"name": "cols", "type": "integer", "default": 30, "minimum": 10, "maximum": 400, "role": "size"}]}
            if stage == "02_implementation":
                return {"python_code": code}
            if stage.startswith(("03_review_", "03_fidelity_", "03_recipe_")):
                return {"issues": [], "approved": True}
            pytest.fail("Unexpected API call: " + stage)

    def collect(problem, plan, directory, web=None):
        workflow.write_json(directory / "evidence/index.json", [])
        workflow.write_json(directory / "source_registry.json", {"sources": []})
        return []

    def compute(candidate, current, generator, timeout, module=None, module_args=None, array_size=None):
        computes.append((candidate.relative_to(run).as_posix(), current["profile"]["cols"]))
        passed = {"success": True, "job_id": "1", "slurm_success": True, "validation": {},
                  "instances": [{"seed": 42, "manifest": {"difficulty": {"tier": "easy"}}}],
                  "usefulness": {"status": "passed", "tiers": {"easy": 2}, "trivial_fraction": 0.0}}
        if current["profile"]["cols"] == 30:
            return {**passed, "reference_fit": {
                "status": "fits", "reference_variables": 6000, "reference_constraints": 7, "default_variables": 300,
                "default_constraints": 7, "ratio": 0.05, "profile": {"cols": 600}, "variables": 6000, "constraints": 7,
                "outside_range": ["cols"], "probes": []}}
        if scenario == "fails_there":
            return {"success": False, "status": "failed", "repairable": True, "job_id": "2",
                    "error": {"type": "InvalidFeasibilityWitness", "message": "Invalid feasibility_witness: cover"}}
        return passed

    monkeypatch.setattr(workflow, "Client", Client)
    monkeypatch.setattr(discovery, "collect", collect)
    monkeypatch.setattr(workflow, "submit_and_wait", compute)
    monkeypatch.setattr(sys, "argv", ["run.py", "run", "--config", str(path), "--run-dir", str(run)])
    workflow.main()
    summary = json.loads((run / "summary.json").read_text())
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    moved = next(e for e in events if e["stage"] == "parameter_defaults")
    assert moved["source"] == "reference_fit" and moved["applied"] == {"cols": 600} and moved["widened"] == ["cols"]
    # The same candidate, validated again; no model call either way.
    assert computes == [("attempt_0", 30), ("attempt_0/rescaled", 600)]
    assert summary["accepted_attempt"] == 0 and not any(stage.startswith("04_") for stage in calls)
    schema = json.loads((run / "parameter_schema.json").read_text())
    if scenario == "fits":
        # The fitted default lies above the declared maximum of 400, so the range grows to include it.
        assert (schema[0]["default"], schema[0]["maximum"]) == (600, 600) and summary["reference_fit"]["variables"] == 6000
        assert summary["acceptance_note"].startswith("The specified defaults gave 300 variables and 7 constraints against "
                                                     "6000 and 7 in the original instance")
        assert "The declared ranges of cols were widened to include them." in summary["acceptance_note"]
    else:
        # The candidate passed at its own defaults, so they come back and it is accepted there.
        assert (schema[0]["default"], schema[0]["maximum"]) == (30, 400) and "acceptance_note" not in summary
        assert summary["reference_fit"]["revalidation"] == {"status": "failed", "error": "InvalidFeasibilityWitness"}
        assert any(e["stage"] == "parameter_defaults_restored" for e in events)


def _mock_task(tmp_path, monkeypatch, responses, compute, max_repairs=1, schema=None, thinking_provider=False,
               problem=None, **settings):
    """Run a custom task whose model calls answer from ``responses`` (stage -> answer or callable)."""
    calls = []
    config = {"instance": "custom", "family": "custom_milp", "model": "mock", "family_check": "off", "skills": "off",
              "max_repairs": max_repairs, **settings, "crosscheck": "off",
              "problem": problem or {"description": "A new covering application", "parameters": {"rows": 7}},
              "seeds": [42], "slurm": {"memory": "1G", "time": "00:05:00"}}
    tmp_path.mkdir(parents=True, exist_ok=True)
    path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(path, config)

    class Client:
        supports_thinking = thinking_provider

        def __init__(self, *args):
            self.model = "mock"
        def call(self, stage, system, prompt, **kwargs):
            calls.append(stage)
            if kwargs.get("thinking"):
                calls.append("thinking:" + stage)
            if stage in responses:
                answer = responses[stage]
                return answer(prompt) if callable(answer) else answer
            if stage == "00_skills":
                return {"problem": "p", "skills": []}
            if stage == "00_discovery":
                return {"queries": []}
            if stage == "01_specification":
                return {"ready": True, "variables": ["x"], "objective": "minimize cost", "constraints": ["cover"],
                        "data_recipe": "Synthetic", "evidence_links": [], "parameter_schema": schema or [
                            {"name": "cols", "type": "integer", "default": 30, "minimum": 10, "maximum": 400,
                             "role": "size", "description": "number of candidate columns"}]}
            if stage.startswith(("03_review_", "03_fidelity_", "03_recipe_")):
                return {"issues": [], "approved": True}
            pytest.fail("Unexpected API call: " + stage)

    def collect(problem, plan, directory, web=None):
        workflow.write_json(directory / "evidence/index.json", [])
        workflow.write_json(directory / "source_registry.json", {"sources": []})
        return []

    monkeypatch.setattr(workflow, "Client", Client)
    monkeypatch.setattr(discovery, "collect", collect)
    monkeypatch.setattr(workflow, "submit_and_wait", compute)
    monkeypatch.setattr(sys, "argv", ["run.py", "run", "--config", str(path), "--run-dir", str(run)])
    workflow.main()
    return calls, json.loads((run / "summary.json").read_text()), run


PASSED = {"success": True, "job_id": "3", "slurm_success": True, "validation": {},
          "instances": [{"seed": 42, "manifest": {"difficulty": {"tier": "easy"}}}],
          "usefulness": {"status": "passed", "tiers": {"easy": 1}, "trivial_fraction": 0.0}}


@pytest.mark.parametrize("scenario", ["fixed", "left_to_review"])
def test_declared_parameters_without_effect_get_a_static_fix_and_never_stop_the_attempt(tmp_path, monkeypatch, scenario):
    monkeypatch.setattr(lint, "parameter_findings", PARAMETER_FINDINGS)
    ignored = ("def generate_data(seed, profile):\n    cols = profile['cols']\n"
               "    return {'n': profile.get('parameters', {}).get('rows', 3)}\n\ndef build_model(data):\n    return None\n")
    good = ("def generate_data(seed, profile):\n    return {'n': profile['cols'] * profile['rows']}\n\n"
            "def build_model(data):\n    return None\n")
    computes = []

    def first_fix(prompt):
        assert ("never reads rows from its profile and reads cols but never uses the value" in prompt
                and "('parameters')" in prompt and "cols: number of candidate columns" in prompt)
        return {"python_code": good if scenario == "fixed" else ignored}

    responses = {"02_implementation": {"python_code": ignored}, "02_static_fix_0_1": first_fix,
                 **({"02_static_fix_0_2": {"python_code": ignored}} if scenario == "left_to_review" else {})}
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses,
                                     lambda candidate, *args, **kwargs: computes.append(args[1].read_text()) or dict(PASSED))
    fixes = [stage for stage in calls if stage.startswith("02_static_fix")]
    assert fixes == (["02_static_fix_0_1"] if scenario == "fixed" else ["02_static_fix_0_1", "02_static_fix_0_2"])
    assert computes == [good if scenario == "fixed" else ignored] and summary["accepted_attempt"] == 0
    assert not any(stage.startswith("04_repair") for stage in calls)


def test_a_few_forced_columns_in_no_constraint_are_reported_without_a_repair(tmp_path, monkeypatch):
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    few = {"count": 2, "of": 4480, "families": {"x#": 2}, "seed": 42,
           "examples": [{"name": "x7", "objective": 3.0, "lower": 0.0, "upper": 1.0}]}
    calls, summary, run = _mock_task(tmp_path, monkeypatch, {"02_implementation": {"python_code": code}},
                                     lambda *args, **kwargs: {**PASSED, "unlinked_variables": few}, max_repairs=3)
    assert summary["accepted_attempt"] == 0 and summary["unlinked_variables"] == few
    assert not any(stage.startswith("04_repair") for stage in calls)


@pytest.mark.parametrize("readable", [True, False])
def test_declared_families_are_read_from_the_specification_and_checked(tmp_path, monkeypatch, readable):
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    prompts, configs = {}, []

    def answer(stage, value):
        def respond(prompt):
            prompts[stage] = prompt
            return value
        return respond

    fixed = ({"objective": {"sense": "minimize", "expression": "cost"},
              "variables": [{"name": "x", "indices": ["j"], "type": "binary"}],
              "constraints": [{"name": "cover", "indices": ["i"], "expression": "sum_j x_j >= 1"}]} if readable
             else {"variables": ["x"]})

    def compute(candidate, current, generator, timeout, **kwargs):
        configs.append(current.get("families"))
        if candidate.name == "attempt_0":
            return {"success": False, "status": "family_mismatch", "repairable": True, "job_id": "1",
                    "error": {"type": "FamilyMismatch", "message": "The built model does not match the families the "
                              "specification declares: constraint family cover has no rows"}}
        return dict(PASSED)

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "01_specification_families": answer("01_specification_families", fixed),
        "02_implementation": answer("02_implementation", {"python_code": code}),
        "04_repair_1": answer("04_repair_1", {"python_code": code.replace("None", "1")})}, compute, max_repairs=2,
        family_check="on")
    # The mock specification lists bare strings, so one call asks for readable families.
    assert generic_prompts.SPEC_FAMILIES in prompts["01_specification_families"]
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    declared = next(item for item in events if item["stage"] == "declared_families")
    if readable:
        assert declared["status"] == "ready" and declared["variables"] == 1 and declared["constraints"] == 1
        assert configs == [{"sense": "minimize", "variables": [{"name": "x", "type": "binary"}],
                            "constraints": [{"name": "cover", "optional": False}]}] * 2
        assert generic_prompts.FAMILY_NAMING in prompts["02_implementation"] and generic_prompts.FAMILY_NAMING in prompts["04_repair_1"]
        assert json.loads((run / "specification.json").read_text())["constraints"][0]["name"] == "cover"
    else:
        assert declared["status"] == "unreadable" and configs == [None, None]
        assert generic_prompts.FAMILY_NAMING not in prompts["02_implementation"]
    assert "cover has no rows" in prompts["04_repair_1"] and summary["accepted_attempt"] == 1


@pytest.mark.parametrize("model_failure", ["crosscheck", "model_fault"])
def test_an_approved_model_keeps_its_review_until_a_failure_points_at_the_model(tmp_path, monkeypatch, model_failure):
    code = "def generate_data(seed, profile):\n    return {'v': 0}\n\ndef build_model(data):\n    return None\n"
    data_fix = code.replace("'v': 0", "'v': 1")
    model_fix = data_fix.replace("return None", "return 2")
    prompts = {}

    def answer(stage, python_code):
        def respond(prompt):
            prompts[stage] = prompt
            return {"python_code": python_code, "fixes": [stage]}
        return respond

    def compute(candidate, current, generator, timeout, **kwargs):
        if candidate.name == "attempt_0":  # a data-side failure: the planted solution is wrong
            return {"success": False, "status": "failed", "repairable": True, "job_id": "1",
                    "error": {"type": "InvalidFeasibilityWitness", "message": "Invalid feasibility_witness: row c"}}
        if candidate.name == "attempt_1":  # now the failure points at the model
            if model_failure == "crosscheck":
                return {"success": False, "status": "crosscheck_failed", "repairable": True, "job_id": "2",
                        "error": {"type": "CrosscheckDisagreement", "message": "independent versions differ"}}
            return {"success": False, "status": "failed", "repairable": True, "job_id": "2", "fault": {"side": "model"},
                    "error": {"type": "InvalidFeasibilityWitness", "message": "Diagnosis: 2 of 2 ... more restrictive"}}
        return dict(PASSED)

    # The first repair also edits build_model; the frozen, approved model is put back.
    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "02_implementation": {"python_code": code},
        "04_repair_1": answer("04_repair_1", model_fix), "04_repair_2": answer("04_repair_2", model_fix)},
        compute, max_repairs=3)
    assert generic_prompts.APPROVED_MODEL in prompts["04_repair_1"]
    assert "return None" in (run / "attempt_1/generator.py").read_text() and "'v': 1" in (run / "attempt_1/generator.py").read_text()
    review = json.loads((run / "attempt_1/review.json").read_text())
    assert review["approved"] is True and review["reused_from_attempt"] == 0
    assert "03_review_0" in calls and "03_review_1" not in calls and "03_review_2" in calls
    # generate_data changed in attempt 1, so the fidelity review reads it again while the code review's verdict stands.
    assert "03_fidelity_1" in calls and review["fidelity_review"]["approved"] is True
    assert generic_prompts.APPROVED_MODEL not in prompts["04_repair_2"]
    stages = [json.loads(line)["stage"] for line in (run / "events.jsonl").read_text().splitlines()]
    assert "review_reused" in stages and "frozen_model_released" in stages
    assert summary["accepted_attempt"] == 2 and "return 2" in (run / "generator.py").read_text()


@pytest.mark.parametrize("scenario", ["linked", "repair_fails"])
def test_objective_variables_in_no_constraint_get_one_repair_and_the_candidate_is_kept(tmp_path, monkeypatch, scenario):
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    computes = []
    unlinked = {"count": 2, "of": 5, "families": {"pen_#": 2}, "seed": 42,
                "examples": [{"name": "pen_0", "objective": 3.0, "lower": 0.0, "upper": None}]}

    def repair(prompt):
        assert "UnlinkedVariables" in prompt and "pen_# (2)" in prompt and "pen_0 (objective 3, bounds [0, inf])" in prompt
        return {"python_code": code.replace("return None", "return 1"), "fixes": ["link penalties"]}

    def compute(candidate, current, generator, timeout, **kwargs):
        computes.append(candidate.name)
        if candidate.name == "attempt_0":
            return {**PASSED, "unlinked_variables": unlinked}
        if scenario == "repair_fails":
            return {"success": False, "status": "failed", "repairable": True, "job_id": "4",
                    "error": {"type": "KeyError", "message": "x"}}
        return dict(PASSED)

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {"02_implementation": {"python_code": code},
                                                             "04_repair_1": repair}, compute, max_repairs=3)
    assert computes == ["attempt_0", "attempt_1"] and "04_repair_2" not in calls
    if scenario == "linked":
        assert summary["accepted_attempt"] == 1
    else:
        assert summary["accepted_attempt"] == 0 and "unlinked_variables" in summary
        assert summary["acceptance_note"].startswith("The repair of variables that appear in no constraint failed")
    failure = json.loads((run / "attempt_0/failure.json").read_text())["error"]
    assert "UnlinkedVariables" in failure and "appear in no constraint" in failure


def _crosscheck_with_dissent(candidate: Path, specification_matches: bool) -> dict:
    """Crosscheck results whose version written from the task disagrees with the candidate."""
    for name in ("independent_build_model.py", "independent_build_model_2.py"):
        (candidate / name).write_text("def build_model(data):\n    return None\n")
    return {"status": "agree" if specification_matches else "disagree", "data_profile": "small",
            "candidate": {"sense": "minimize", "status": "optimal", "objective": 5.0},
            "independents": [
                {"module": str(candidate / "independent_build_model.py"), "basis": "specification", "status": "optimal",
                 "objective": 5.0 if specification_matches else 6.0, "matches": specification_matches},
                {"module": str(candidate / "independent_build_model_2.py"), "basis": "task", "status": "optimal",
                 "objective": 7.0, "matches": False}]}


@pytest.mark.parametrize("ruling", ["must_change", "upheld", "repair_fails"])
def test_a_version_written_from_the_task_that_disagrees_is_adjudicated(tmp_path, monkeypatch, ruling):
    code = "def generate_data(seed, profile):\n    return {'w': 2}\n\ndef build_model(data):\n    return None\n"
    prompts = {}
    must = ruling != "upheld"

    def adjudication(prompt):
        prompts["adjudication"] = prompt
        return {"differences": [{"difference": "flow cost counted twice", "candidate": "W * W * f", "independent": "W * f",
                                 "supported": "independent" if must else "either", "reason": "cost per unit of flow"}],
                "corrections": ["Charge each unit of flow once"] if must else [],
                "unclear_data_fields": [], "candidate_must_change": must}

    def repair(prompt):
        prompts["repair"] = prompt
        return {"python_code": code.replace("return None", "return 1"), "fixes": ["charge flow once"]}

    def compute(candidate, current, generator, timeout, **kwargs):
        if candidate.name == "attempt_0":
            return {**PASSED, "crosscheck": _crosscheck_with_dissent(candidate, specification_matches=True)}
        if ruling == "repair_fails":
            return {"success": False, "status": "failed", "repairable": True, "job_id": "4",
                    "error": {"type": "KeyError", "message": "x"}}
        return dict(PASSED)

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {"02_implementation": {"python_code": code},
                                                             "03_adjudication_0": adjudication, "04_repair_1": repair}, compute)
    assert "written from the task and its sources" in prompts["adjudication"] and "CANDIDATE build_model" in prompts["adjudication"]
    assert "SPECIFICATION:" not in prompts["adjudication"]  # the ruling rests on the task and its sources only
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    assert [item["must_change"] for item in events if item["stage"] == "crosscheck_adjudicated"] == [must]
    assert json.loads((run / "attempt_0/adjudication.json").read_text())["candidate_must_change"] is must
    if ruling == "upheld":
        assert summary["accepted_attempt"] == 0 and summary["adjudication"]["candidate_must_change"] is False
        assert "04_repair_1" not in calls and "amendments" not in json.loads((run / "specification.json").read_text())
        return
    # The repair changes the model where the ruling sides with the task, and reads the amended specification.
    assert generic_prompts.CROSSCHECK_REPAIR in prompts["repair"] and "flow cost counted twice" in prompts["repair"]
    assert "Charge each unit of flow once" in prompts["repair"].split("SPECIFICATION:")[1]
    assert "independent_build_model_2.py, written from the task and its sources" in prompts["repair"]
    assert json.loads((run / "specification.json").read_text())["amendments"] == ["Charge each unit of flow once"]
    if ruling == "must_change":
        assert summary["accepted_attempt"] == 1
    else:  # the candidate stays the fallback when the repair fails
        assert summary["accepted_attempt"] == 0 and "adjudication found" in summary["acceptance_note"]


def test_a_model_the_adjudication_upholds_stays_frozen_while_its_data_fields_are_clarified(tmp_path, monkeypatch):
    code = "def generate_data(seed, profile):\n    return {'w': 2}\n\ndef build_model(data):\n    return None\n"
    prompts = {}

    def repair(prompt):
        prompts["repair"] = prompt
        # This repair also edits build_model; the upheld model is put back.
        return {"python_code": "DATA_FIELDS = {'w': 'flow volume per period'}\n\n"
                + code.replace("'w': 2", "'w': 3").replace("return None", "return 1"), "fixes": ["describe w"]}

    def compute(candidate, current, generator, timeout, **kwargs):
        if candidate.name == "attempt_0":  # every independent version disagrees
            return {"success": False, "status": "crosscheck_failed", "repairable": True, "job_id": "2",
                    "crosscheck": _crosscheck_with_dissent(candidate, specification_matches=False),
                    "error": {"type": "CrosscheckDisagreement", "message": "Independently written versions all differ"}}
        return dict(PASSED)

    ruling = {"differences": [{"difference": "w read as total instead of per period", "supported": "candidate"}],
              "corrections": [], "unclear_data_fields": ["w"], "candidate_must_change": False}
    calls, summary, run = _mock_task(tmp_path, monkeypatch, {"02_implementation": {"python_code": code},
                                                             "03_adjudication_0": ruling, "04_repair_1": repair}, compute)
    assert generic_prompts.ADJUDICATED_MODEL in prompts["repair"] and "w read as total" in prompts["repair"]
    accepted = (run / "attempt_1/generator.py").read_text()
    assert "return None" in accepted and "'w': 3" in accepted and "DATA_FIELDS" in accepted
    stages = [json.loads(line)["stage"] for line in (run / "events.jsonl").read_text().splitlines()]
    assert "frozen_model_restored" in stages and "frozen_model_released" not in stages
    assert summary["accepted_attempt"] == 1


SOLVED_CODE = ("SOLUTION_FIELDS = {'pick': 'the chosen columns'}\n\ndef generate_data(seed, profile):\n    return {}\n\n"
               "def build_model(data):\n    return None\n\ndef solution_from_model(data, values):\n    return {}\n\n"
               "def model_from_solution(data, solution):\n    return {}\n")
CHECKER_CODE = ("OBJECTIVE_SENSE = 'minimize'\n\ndef check_solution(data, solution):\n    return []\n\n"
                "def solution_objective(data, solution):\n    return 0.0\n\n"
                "def random_solutions(data, seed, count):\n    return []\n")


def _checker_settings(candidate):
    """The checker settings the orchestrator writes for the job, which a compute job waits for."""
    deadline = time.monotonic() + 10
    while not (candidate / workflow.PROBLEM_CHECKER).is_file():
        assert time.monotonic() < deadline, "the checker settings were not written"
        time.sleep(0.05)
    return json.loads((candidate / workflow.PROBLEM_CHECKER).read_text())


@pytest.mark.parametrize("scenario", ["model_wrong", "checker_wrong", "checker_failed", "built_nothing"])
def test_a_disagreement_with_the_independent_checker_is_adjudicated_on_its_counterexample(tmp_path, monkeypatch,
                                                                                         scenario):
    prompts = {}

    def checker(stage):
        def answer(prompt):
            prompts[stage] = prompt
            return {"python_code": CHECKER_CODE}
        return answer

    def repair(prompt):
        prompts["repair"] = prompt
        return {"python_code": SOLVED_CODE.replace("return None", "return 1"), "fixes": ["require every terminal"]}

    def adjudication(prompt):
        prompts["adjudication"] = prompt
        return {"reason": "A Steiner tree connects every terminal.", "corrections": ["connect terminal 7"],
                "candidate_must_change": scenario == "model_wrong"}

    def compute(candidate, current, generator, timeout, **kwargs):
        settings = _checker_settings(candidate)
        assert current["problem_check"] == {"mode": "gate", "pending": workflow.PROBLEM_CHECKER}
        if candidate.name != "attempt_0":
            return {**PASSED, "problem_check": {"status": "agree", "module": settings["module"], "distinct_solutions": 3}}
        if scenario == "built_nothing":
            return {**PASSED, "problem_check": {"status": "agree", "module": settings["module"], "distinct_solutions": 1}}
        if scenario == "checker_failed":
            return {**PASSED, "problem_check": {"status": "checker_failed", "module": settings["module"],
                                                "error": "check_solution failed: KeyError: 'tree'"}}
        found = {"status": "disagree", "mode": "gate", "module": settings["module"], "finding": {
            "kind": "model_solution_violates_problem", "solution": {"tree_edges": [[0, 1]]},
            "violations": ["terminal 7 is not connected to the root"]}}
        return {"success": False, "status": "problem_check_failed", "repairable": True, "job_id": "5",
                "problem_check": found, "error": {"type": "ProblemCheckFailure",
                                                  "message": "An independent checker ... terminal 7 is not connected"}}

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "02_implementation": {"python_code": SOLVED_CODE}, "03_checker_0": checker("03_checker_0"),
        "03_checker_1": checker("03_checker_1"), "03_problem_adjudication_0": adjudication, "04_repair_1": repair},
        compute, max_repairs=2, problem_check="gate")
    assert "SOLUTION_FIELDS" in prompts["03_checker_0"] and "def build_model" not in prompts["03_checker_0"]
    assert summary["accepted_attempt"] == 1 and (run / "problem_checker.py").read_text() == CHECKER_CODE
    if scenario == "model_wrong":
        assert "terminal 7 is not connected" in prompts["adjudication"]
        assert prompts["repair"].startswith(generic_prompts.PROBLEM_REPAIR.strip()[:40]) or \
            generic_prompts.PROBLEM_REPAIR in prompts["repair"]
        assert "connect terminal 7" in prompts["repair"]
        assert "03_checker_1" not in calls  # the formats are unchanged, so the checker is reused
    else:
        # The checker, not the candidate, was wrong: the same code is validated again with a new checker.
        assert "04_repair_1" not in calls and "03_checker_1" in calls
        assert generic_prompts.CHECKER_RULED_WRONG in prompts["03_checker_1"]
        if scenario == "built_nothing":
            assert "fewer than two different solutions" in prompts["03_checker_1"]
        assert (run / "attempt_1/generator.py").read_text() == (run / "attempt_0/generator.py").read_text()
        events = [json.loads(line)["stage"] for line in (run / "events.jsonl").read_text().splitlines()]
        assert "problem_recheck" in events


DEFINED = {"ready": True, "source": "task", "problem": "Cover the rows with chosen columns at least cost.",
           "data": {"rows": "number of rows to cover"}, "solution": {"pick": "the chosen columns"},
           "requirements": [{"statement": "Every row is covered.", "quote": "A new covering application"}],
           "objective": {"sense": "minimize", "statement": "Total cost.", "quote": "A new covering application"}}


@pytest.mark.parametrize("scenario", ["defined", "undefined"])
def test_a_problem_is_defined_from_its_source_before_any_model(tmp_path, monkeypatch, scenario):
    prompts = {}

    def define(prompt):
        prompts.setdefault("definition", []).append(prompt)
        if scenario == "defined":
            return DEFINED
        return {**DEFINED, "requirements": [{"statement": "Every row is covered.", "quote": "words the task never says"}]}

    def specify(prompt):
        prompts["specification"] = prompt
        return {"ready": True, "variables": ["x"], "objective": "minimize cost", "constraints": ["cover"],
                "data_recipe": "Synthetic", "evidence_links": [], "parameter_schema": [
                    {"name": "cols", "type": "integer", "default": 30, "minimum": 10, "maximum": 400, "role": "size",
                     "description": "number of candidate columns"}]}

    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    responses = {"01_definition": define, **{f"01_definition_{n}": define for n in range(1, workflow.DEFINITION_TRIES)},
                 "01_specification": specify, "02_implementation": {"python_code": code}}
    if scenario == "undefined":
        with pytest.raises(RuntimeError, match="No retrieved source defines the problem"):
            _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED), definition="on")
        assert len(prompts["definition"]) == workflow.DEFINITION_TRIES
        assert "is not in the source word for word" in prompts["definition"][1]
        # The feedback keeps the items whose quotes stand.
        assert "The quotes of the objective stand" in prompts["definition"][1]
        assert "specification" not in prompts  # no model is written for an undefined problem
        return
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED),
                                     definition="on")
    assert calls.index("01_definition") < calls.index("01_specification")
    assert "PROBLEM DEFINITION" in prompts["specification"] and "Every row is covered." in prompts["specification"]
    assert json.loads((run / "problem_definition.json").read_text())["source"] == "task"
    assert summary["accepted_attempt"] == 0


def test_a_definition_retry_carries_the_definition_it_corrects_and_survives_an_answer_that_is_none(tmp_path,
                                                                                                       monkeypatch):
    prompts = []
    wrong = {**DEFINED, "requirements": [{"statement": "Every row is covered.", "quote": "words the task never says"}]}

    def define(prompt):
        prompts.append(prompt)
        # The first answer misquotes; the second is no definition at all; the third corrects the first.
        return [wrong, {"request": "Please paste the previous JSON object."}, DEFINED][min(len(prompts), 3) - 1]

    def specify(prompt):
        return {"ready": True, "variables": ["x"], "objective": "minimize cost", "constraints": ["cover"],
                "data_recipe": "Synthetic", "evidence_links": [], "parameter_schema": [
                    {"name": "cols", "type": "integer", "default": 30, "minimum": 10, "maximum": 400, "role": "size",
                     "description": "number of candidate columns"}]}

    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    responses = {"01_definition": define, **{f"01_definition_{n}": define for n in range(1, workflow.DEFINITION_TRIES)},
                 "01_specification": specify, "02_implementation": {"python_code": code}}
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED),
                                     definition="on")
    assert len(prompts) == 3 and "01_specification" in calls
    # Both retries show the misquoting definition, the one a retry corrects.
    for prompt in prompts[1:]:
        assert "YOUR PREVIOUS ANSWER, which you correct:" in prompt and "words the task never says" in prompt
    assert "with ready, source and every other key" in prompts[2]
    assert json.loads((run / "problem_definition.json").read_text())["requirements"] == DEFINED["requirements"]


TOY_MPS = """NAME toy
ROWS
 N obj
 E assign1
 E assign2
 L link11
 L link12
 L link21
 L link22
COLUMNS
 MARKER 'MARKER' 'INTORG'
 open1 obj 10 link11 -1
 open1 link12 -1
 open2 obj 12 link21 -1
 open2 link22 -1
 MARKER 'MARKER' 'INTEND'
 serve11 obj 1 assign1 1
 serve11 link11 1
 serve12 obj 2 assign2 1
 serve12 link12 1
 serve21 obj 3 assign1 1
 serve21 link21 1
 serve22 obj 4 assign2 1
 serve22 link22 1
RHS
 rhs assign1 1 assign2 1
BOUNDS
 UP bnd open1 1
 UP bnd open2 1
ENDATA
"""


def test_a_problem_no_source_defines_is_defined_by_its_instance_structure_when_imitation_is_on(tmp_path, monkeypatch):
    import gzip
    from instance_factory import reference
    prompts, configs = {}, []

    def fetch(name, run):
        path = run / "reference" / f"{name}.mps.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(TOY_MPS.encode()))
        return {"instance": name, "status": "retrieved", "path": str(path), "url": "https://miplib.zib.de/x"}

    def define(prompt):
        return {"ready": False, "missing": "the instance page names the application only",
                "search": {"queries": [], "candidate_urls": []}}

    def specify(prompt):
        prompts["specification"] = prompt
        return {"ready": True, "variables": ["open", "serve"], "objective": "minimize cost", "constraints": ["assign"],
                "data_recipe": "Synthetic", "evidence_links": [], "parameter_schema": [
                    {"name": "sites", "type": "integer", "default": 2, "minimum": 1, "maximum": 40, "role": "size",
                     "description": "number of sites"}]}

    def compute(directory, config, *args, **kwargs):
        configs.append(config)
        return dict(PASSED)

    monkeypatch.setattr(reference, "fetch", fetch)
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    responses = {"01_definition": define, "01_specification": specify, "02_implementation": {"python_code": code}}
    problem = {"title": "Toy location", "description": "Generate new instances of the problem behind MIPLIB instance toy.",
               "parameters": {}, "miplib_instance": "toy"}
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses, compute, definition="on", imitation="on",
                                     problem=problem, reference_fit="off")
    defined = json.loads((run / "problem_definition.json").read_text())
    assert defined["relation"] == "instance" and defined["structure"]["sizes"] == {"variables": 6, "constraints": 6,
                                                                                   "nonzeros": 12}
    assert "the instance page names the application only" in defined["missing"]
    assert "no retrieved source states this problem" in prompts["specification"]
    # Each validation compares the default instance with the original's structure; no solution checker runs.
    assert configs and all(item.get("imitation_target") == defined["profile"] for item in configs)
    assert all(item.get("problem_check") == "off" for item in configs)
    events = [json.loads(line)["stage"] for line in (run / "events.jsonl").read_text().splitlines()]
    assert "problem_imitated" in events and summary["accepted_attempt"] == 0
    assert "01_definition" in calls


def test_imitation_always_defines_a_problem_by_its_instance_structure_without_a_definition_call(tmp_path, monkeypatch):
    import gzip
    from instance_factory import reference
    prompts = {}

    def fetch(name, run):
        path = run / "reference" / f"{name}.mps.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(TOY_MPS.encode()))
        return {"instance": name, "status": "retrieved", "path": str(path), "url": "https://miplib.zib.de/x"}

    def specify(prompt):
        prompts["specification"] = prompt
        return {"ready": True, "variables": ["open", "serve"], "objective": "minimize cost", "constraints": ["assign"],
                "data_recipe": "Synthetic", "evidence_links": [], "parameter_schema": [
                    {"name": "sites", "type": "integer", "default": 2, "minimum": 1, "maximum": 40, "role": "size",
                     "description": "number of sites"}]}

    monkeypatch.setattr(reference, "fetch", fetch)
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    responses = {"01_specification": specify, "02_implementation": {"python_code": code}}
    problem = {"title": "Toy location", "description": "Generate new instances of the problem behind MIPLIB instance toy.",
               "parameters": {}, "miplib_instance": "toy"}
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED),
                                     definition="on", imitation="always", reference_fit="off", problem=problem,
                                     imitation_reason="No retrieved document states the toy model.")
    defined = json.loads((run / "problem_definition.json").read_text())
    assert not any(stage.startswith("01_definition") for stage in calls)
    assert defined["relation"] == "instance" and defined["missing"] == "No retrieved document states the toy model."
    assert "no retrieved source states this problem" in prompts["specification"]


def test_a_definition_whose_rules_fix_every_datum_lets_every_seed_make_the_same_instance(tmp_path, monkeypatch):
    configs, prompts = [], {}

    def specify(prompt):
        prompts["specification"] = prompt
        return {"ready": True, "variables": ["x"], "objective": "minimize cost", "constraints": ["cover"],
                "data_recipe": "Synthetic", "evidence_links": [], "parameter_schema": [
                    {"name": "cols", "type": "integer", "default": 30, "minimum": 10, "maximum": 400, "role": "size",
                     "description": "number of candidate columns"}]}

    def compute(directory, config, *args, **kwargs):
        configs.append(config)
        return dict(PASSED)

    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    responses = {"01_definition": {**DEFINED, "deterministic": True}, "01_specification": specify,
                 "02_implementation": {"python_code": code}}
    _mock_task(tmp_path, monkeypatch, responses, compute, definition="on")
    assert configs and all(item.get("deterministic") is True for item in configs)
    assert '"deterministic": true' in prompts["specification"]


FOUND_TEXT = "The covering paper. Every row is covered by a chosen column. The chosen columns have the least total cost."


@pytest.mark.parametrize("scenario", ["found", "nothing_found"])
def test_when_no_retrieved_source_defines_the_problem_its_searches_run_once_more(tmp_path, monkeypatch, scenario):
    prompts, rounds = [], []

    def define(prompt):
        prompts.append(prompt)
        if FOUND_TEXT[:20] in prompt:
            return {**DEFINED, "source": "https://example.org/paper", "relation": "other",
                    "citation": {"title": "The covering paper", "authors": ["Ann Author"], "year": 2020},
                    "requirements": [{"statement": "Every row is covered.",
                                      "quote": "Every row is covered by a chosen column"}],
                    "objective": {"sense": "minimize", "statement": "Total cost.",
                                  "quote": "The chosen columns have the least total cost"}}
        return {"ready": False, "missing": "the retrieved sources only name the application",
                "search": {"queries": ["The covering paper Author"], "candidate_urls": []}}

    def extend(problem, wanted, run, records, web=None):
        rounds.append(wanted)
        if scenario == "nothing_found":
            return records
        path = run / "evidence" / "source_00.txt"
        path.write_text(FOUND_TEXT)
        added = [*records, {"url": "https://example.org/paper", "resolved_url": "https://example.org/paper",
                            "kind": "html", "title": "paper", "sha256": "f0", "text_path": str(path)}]
        workflow.write_json(run / "evidence/index.json", added)
        return added

    monkeypatch.setattr(discovery, "extend", extend)
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    responses = {"01_definition": define, "01_definition_1": define, "01_definition_2": define,
                 "02_implementation": {"python_code": code}}
    if scenario == "nothing_found":
        with pytest.raises(RuntimeError, match="No retrieved source defines the problem"):
            _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED), definition="on")
        # A search that retrieves nothing new is named to the next round, which searches again, up to the last round.
        assert len(prompts) == workflow.DEFINITION_ROUNDS and len(rounds) == workflow.DEFINITION_ROUNDS - 1
        assert "RETRIEVED NOTHING NEW: query 'The covering paper Author'" in prompts[1]
        return
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED),
                                     definition="on")
    assert calls.index("01_definition_1") < calls.index("01_specification") and len(rounds) == 1
    assert "never compose a DOI" in prompts[0] and "search (when ready is false" in prompts[0]
    assert json.loads((run / "problem_definition.json").read_text())["source"] == "https://example.org/paper"
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    assert [item["retrieved"] for item in events if item["stage"] == "source_followup"] == [1]
    assert summary["accepted_attempt"] == 0


@pytest.mark.parametrize("scenario", ["found", "nothing_found"])
def test_a_definition_by_the_task_alone_stands_only_after_a_search_for_a_document_that_states_it(
        tmp_path, monkeypatch, scenario):
    prompts, rounds = [], []

    def define(prompt):
        prompts.append(prompt)
        if FOUND_TEXT[:20] in prompt:
            return {**DEFINED, "source": "https://example.org/paper", "relation": "other",
                    "citation": {"title": "The covering paper", "authors": ["Ann Author"], "year": 2020},
                    "requirements": [{"statement": "Every row is covered.",
                                      "quote": "Every row is covered by a chosen column"}],
                    "objective": {"sense": "minimize", "statement": "Total cost.",
                                  "quote": "The chosen columns have the least total cost"}}
        return {**DEFINED, "search": {"queries": ["The covering paper Author"], "candidate_urls": []}}

    def extend(problem, wanted, run, records, web=None):
        rounds.append(wanted)
        if scenario == "nothing_found":
            return records
        path = run / "evidence" / "source_00.txt"
        path.write_text(FOUND_TEXT)
        added = [*records, {"url": "https://example.org/paper", "resolved_url": "https://example.org/paper",
                            "kind": "html", "title": "paper", "sha256": "f0", "text_path": str(path)}]
        workflow.write_json(run / "evidence/index.json", added)
        return added

    monkeypatch.setattr(discovery, "extend", extend)
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    responses = {"01_definition": define, "01_definition_1": define, "01_definition_2": define,
                 "02_implementation": {"python_code": code}}
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED),
                                     definition="on")
    assert rounds[0] == {"queries": ["The covering paper Author"], "candidate_urls": []}
    assert "only when no retrieved document states the problem" in prompts[0]
    defined = json.loads((run / "problem_definition.json").read_text())
    # A retrieved document that states the problem replaces the task's description; without one, the task's stands
    # after a search in every round.
    assert defined["source"] == ("https://example.org/paper" if scenario == "found" else "task")
    assert len(prompts) == (2 if scenario == "found" else workflow.DEFINITION_ROUNDS)


@pytest.mark.parametrize("scenario", ["retrieved", "unreachable"])
def test_a_source_the_definition_names_but_was_not_retrieved_is_retrieved_before_it_is_asked_again(
        tmp_path, monkeypatch, scenario):
    prompts, rounds = [], []
    paper = {**DEFINED, "source": "https://example.org/paper", "relation": "other",
             "citation": {"title": "The covering paper", "authors": ["Ann Author"], "year": 2020},
             "requirements": [{"statement": "Every row is covered.", "quote": "Every row is covered by a chosen column"}],
             "objective": {"sense": "minimize", "statement": "Total cost.",
                           "quote": "The chosen columns have the least total cost"}}

    def define(prompt):
        prompts.append(prompt)
        # The first answer names a copy it found on the web; once it is not retrieved, the task's description.
        return paper if FOUND_TEXT[:20] in prompt or len(prompts) == 1 else DEFINED

    def extend(problem, wanted, run, records, web=None):
        rounds.append(wanted)
        if scenario == "unreachable":
            return records
        path = run / "evidence" / "source_00.txt"
        path.write_text(FOUND_TEXT)
        added = [*records, {"url": "https://example.org/paper", "resolved_url": "https://example.org/paper",
                            "kind": "html", "title": "paper", "sha256": "f0", "text_path": str(path)}]
        workflow.write_json(run / "evidence/index.json", added)
        return added

    monkeypatch.setattr(discovery, "extend", extend)
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    responses = {"01_definition": define, **{f"01_definition_{n}": define for n in range(1, 12)},
                 "02_implementation": {"python_code": code}}
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED),
                                     definition="on")
    # No correction is asked for before the source it named is retrieved.
    # The cited title is searched in the indexes as well, where open copies are found.
    assert rounds[0] == {"queries": ["The covering paper Author"], "candidate_urls": ["https://example.org/paper"]}
    assert "PROBLEMS" not in prompts[1]
    defined = json.loads((run / "problem_definition.json").read_text())
    assert defined["source"] == ("https://example.org/paper" if scenario == "retrieved" else "task")


def test_a_definition_whose_parts_the_task_supplies_searches_for_a_document_that_states_the_whole_problem(
        tmp_path, monkeypatch):
    abstract = "The covering abstract: a least cost covering of rows by columns, studied by Ann Author."
    prompts, rounds = [], []
    whole = {**DEFINED, "source": "https://example.org/paper", "relation": "other", "task_supplied": [],
             "citation": {"title": "The covering paper", "authors": ["Ann Author"], "year": 2020},
             "requirements": [{"statement": "Every row is covered.", "quote": "Every row is covered by a chosen column"}],
             "objective": {"sense": "minimize", "statement": "Total cost.",
                           "quote": "The chosen columns have the least total cost"}}
    partial = {**whole, "source": "https://example.org/abstract", "relation": "cited",
               "requirements": [{"statement": "Every row is covered.", "quote": "a least cost covering of rows by columns"}],
               "objective": {"sense": "minimize", "statement": "Total cost.",
                             "quote": "a least cost covering of rows by columns"},
               "task_supplied": ["the objective's cost of a column"],
               "search": {"queries": ["The covering paper Author"], "candidate_urls": []}}

    def define(prompt):
        prompts.append(prompt)
        if FOUND_TEXT[:20] in prompt:
            return whole
        if abstract[:20] in prompt:
            return partial
        return {**DEFINED, "search": {"queries": ["covering abstract Author"], "candidate_urls": []}}

    def extend(problem, wanted, run, records, web=None):
        rounds.append(wanted)
        url, text = (("https://example.org/abstract", abstract) if len(rounds) == 1
                     else ("https://example.org/paper", FOUND_TEXT))
        path = run / "evidence" / f"source_{len(rounds):02d}.txt"
        path.write_text(text)
        added = [*records, {"url": url, "resolved_url": url, "kind": "html", "title": "t", "sha256": f"f{len(rounds)}",
                            "text_path": str(path)}]
        workflow.write_json(run / "evidence/index.json", added)
        return added

    monkeypatch.setattr(discovery, "extend", extend)
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    responses = {"01_definition": define, **{f"01_definition_{n}": define for n in range(1, 12)},
                 "02_implementation": {"python_code": code}}
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED),
                                     definition="on")
    # The abstract leaves the objective to the task: the search for the paper runs, and the paper defines it.
    assert [item["queries"] for item in rounds] == [["covering abstract Author"], ["The covering paper Author"]]
    assert "task_supplied (a list naming each part" in prompts[0]
    assert "a document you read by a web search is not retrieved until the workflow retrieves it" in prompts[0]
    assert json.loads((run / "problem_definition.json").read_text())["source"] == "https://example.org/paper"


def test_the_fidelity_review_reads_the_task_not_the_specification_and_its_rejection_stands(tmp_path, monkeypatch):
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    prompts = {}

    def reject(prompt):
        prompts["fidelity"] = prompt
        # The issue names the witness; unlike other reviews, a fidelity issue is never downgraded for it.
        return {"issues": [violation("L0004 builds cut rows for sampled vertex sets only; the witness tree is not forced")],
                "approved": False}

    def repair(prompt):
        prompts["repair"] = prompt
        return {"python_code": code.replace("return None", "return 1"), "fixes": ["flows instead of cuts"]}

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "02_implementation": {"python_code": code}, "03_fidelity_0": reject,
        "03_fidelity_1": {"issues": [], "approved": True}, "04_repair_1": repair}, lambda *args, **kwargs: dict(PASSED))
    assert "SPECIFICATION" not in prompts["fidelity"] and "A new covering application" in prompts["fidelity"]
    assert "def build_model" in prompts["fidelity"] and "sampled vertex sets only" in prompts["repair"]
    review = json.loads((run / "attempt_0/review.json").read_text())
    assert review["approved"] is False and review["fidelity_review"]["approved"] is False
    assert summary["accepted_attempt"] == 1


def test_easy_instances_of_a_family_its_rules_fix_are_repaired_by_larger_size_defaults(tmp_path, monkeypatch):
    code = "def generate_data(seed, profile):\n    return {'n': profile['cols']}\n\ndef build_model(data):\n    return None\n"
    prompts, configs = {}, []
    results = iter([{"success": False, "repairable": "data_only", "status": "not_useful", "job_id": "1",
                     "slurm_success": True, "error": {"type": "TrivialInstances", "message": (
                         "100% of the solved instances are trivial; seed 42: trivial, 0.01 s, 1 nodes")}}])

    def compute(directory, config, *args, **kwargs):
        configs.append(json.loads(json.dumps(config)))
        return next(results, dict(PASSED))

    def repair(prompt):
        prompts["repair"] = prompt
        return {"python_code": code, "fixes": ["a larger board"], "parameter_defaults": {"cols": 120}}

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "01_definition": {**DEFINED, "deterministic": True}, "02_implementation": {"python_code": code},
        "04_repair_1": repair}, compute, definition="on")
    assert generic_prompts.DETERMINISTIC_TRIVIAL in prompts["repair"]
    assert generic_prompts.TRIVIAL_REPAIR not in prompts["repair"]
    assert configs[0]["profile"]["cols"] == 30 and configs[-1]["profile"]["cols"] == 120
    assert summary["accepted_attempt"] == 1


def test_a_repair_of_easy_data_may_amend_the_data_recipe_and_the_code_is_held_to_it(tmp_path, monkeypatch):
    code = "def generate_data(seed, profile):\n    return {'n': profile['cols']}\n\ndef build_model(data):\n    return None\n"
    richer = code.replace("profile['cols']", "2 * profile['cols']")
    prompts, results = {}, iter([{"success": False, "repairable": "data_only", "status": "not_useful", "job_id": "1",
                                  "slurm_success": True, "error": {"type": "TrivialInstances", "message": (
                                      "100% of the solved instances are trivial; seed 42: trivial, 0.01 s, 0 nodes")}}])

    def repair(prompt):
        prompts["repair"] = prompt
        return {"python_code": richer, "fixes": ["a hub-and-bank timetable"],
                "data_recipe": ["1. A timetable with connection banks at two hubs [assumed: real networks bank]"]}

    def recipe(prompt):
        prompts.setdefault("recipes", []).append(prompt)
        return {"issues": [], "approved": True}

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {"02_implementation": {"python_code": code},
                                                             "04_repair_1": repair, "03_recipe_0": recipe,
                                                             "03_recipe_1": recipe},
                                     lambda *args, **kwargs: next(results, dict(PASSED)))
    assert generic_prompts.TRIVIAL_REPAIR in prompts["repair"] and "return also data_recipe" in prompts["repair"]
    assert summary["accepted_attempt"] == 1
    plan = json.loads((run / "specification.json").read_text())
    assert plan["data_recipe"] == ["1. A timetable with connection banks at two hubs [assumed: real networks bank]"]
    assert plan["amendments"][0]["reason"] == "trivial"
    # The review of the repaired code reads the amended recipe.
    assert "connection banks at two hubs" in prompts["recipes"][1] and "connection banks" not in prompts["recipes"][0]
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    assert [item["reason"] for item in events if item["stage"] == "data_recipe_amended"] == ["trivial"]


@pytest.mark.parametrize("rejected_by", ["fidelity", "code_review", "variables", "none_changed"])
def test_a_review_rejection_lets_the_repair_correct_a_specification_the_sources_contradict(tmp_path, monkeypatch,
                                                                                            rejected_by):
    code = "def generate_data(seed, profile):\n    return {'d': 15}\n\ndef build_model(data):\n    return None\n"
    fixed = code.replace("'d': 15", "'d': 10")
    prompts = {}

    def review(stage):
        def answer(prompt):
            prompts.setdefault(stage, prompt)
            if stage == "03_fidelity_0" and rejected_by == "fidelity":
                return {"issues": [violation("stations at least 15 apart; the source says 10")], "approved": False}
            if stage == "03_review_0" and rejected_by in ("code_review", "variables", "none_changed"):
                return {"issues": [violation("terminal gaps cost (t-U) per the specification; the source says t")],
                        "approved": False}
            return {"issues": [], "approved": True}
        return answer

    def repair(prompt):
        prompts["repair"] = prompt
        changes = {"fidelity": {"data_recipe": ["1. Stations 10 to 50 units apart [source: the rule]"]},
                   "code_review": {"objective": "minimize t * weight for every terminal gap", "variables": "ignored"},
                   "variables": {"variables": ["x", "gap"]}, "none_changed": {}}[rejected_by]
        return {"python_code": fixed, "fixes": ["follow the source"], "specification_changes": changes}

    responses = {"02_implementation": {"python_code": code}, "04_repair_1": repair}
    for stage in ("03_review_0", "03_fidelity_0", "03_review_1", "03_fidelity_1"):
        responses[stage] = review(stage)
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED))
    plan = json.loads((run / "specification.json").read_text())
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    recipes = [item["reason"] for item in events if item["stage"] == "data_recipe_amended"]
    amended = [item["keys"] for item in events if item["stage"] == "specification_amended"]
    assert summary["accepted_attempt"] == 1 and generic_prompts.SPEC_CONFLICT in prompts["repair"]
    if rejected_by == "fidelity":
        # The recipe asked for data the source's rule forbids: the recipe gives way to the rule.
        assert plan["data_recipe"] == ["1. Stations 10 to 50 units apart [source: the rule]"]
        assert recipes == ["source_conflict"] and amended == []
    elif rejected_by == "code_review":
        # The specification's objective contradicted the source: the corrected objective is what the reviews read
        # next; a key whose value is not the kind it holds (variables, a list) is left alone.
        assert plan["objective"] == "minimize t * weight for every terminal gap" and plan["variables"] == ["x"]
        assert amended == [["objective"]] and recipes == []
        assert "minimize t * weight for every terminal gap" in prompts["03_review_1"]
        assert plan["amendments"][0]["reason"] == "source_conflict"
    elif rejected_by == "variables":
        # A variable family the code must add or drop (one the structure of an instance has) changes with it.
        assert plan["variables"] == ["x", "gap"] and amended == [["variables"]]
    else:
        assert plan["objective"] == "minimize cost" and amended == [] and recipes == [] and "amendments" not in plan


def test_a_review_rejection_lets_the_repair_declare_a_parameter_the_code_must_read(tmp_path, monkeypatch):
    code = ("def generate_data(seed, profile):\n    horizon = 104\n    return {'cols': profile['cols'], 'horizon': horizon}\n\n"
            "def build_model(data):\n    return None\n")
    fixed = code.replace("horizon = 104", "horizon = profile['horizon']")
    configs = []
    schema = [{"name": "cols", "type": "integer", "default": 30, "minimum": 10, "maximum": 400, "role": "size",
               "description": "number of candidate columns"},
              {"name": "horizon", "type": "integer", "default": 104, "minimum": 8, "maximum": 832, "role": "size",
               "description": "planning buckets"}]

    def review(prompt):
        if "horizon = 104" in prompt:
            return {"issues": [violation("the horizon is fixed at 104; the definition makes it a size")], "approved": False}
        return {"issues": [], "approved": True}

    def compute(candidate, current, generator, timeout, **kwargs):
        configs.append(dict(current))
        return dict(PASSED)

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "02_implementation": {"python_code": code}, "03_review_0": review, "03_review_1": review,
        "04_repair_1": {"python_code": fixed, "fixes": ["horizon parameter"],
                        "specification_changes": {"parameter_schema": schema}}}, compute)
    assert summary["accepted_attempt"] == 1
    # The new parameter is declared before the next candidate's static checks, and the profiles pass it.
    assert [entry["name"] for entry in json.loads((run / "parameter_schema.json").read_text())] == ["cols", "horizon", "rows"]
    assert configs[-1]["profile"]["horizon"] == 104
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    assert [item["parameters"] for item in events if item["stage"] == "parameter_schema_changed"] == [["cols", "horizon", "rows"]]
    assert [item["keys"] for item in events if item["stage"] == "specification_amended"] == []


def test_a_size_floor_above_the_original_gets_a_repair_that_declares_new_size_parameters(tmp_path, monkeypatch):
    code = "def generate_data(seed, profile):\n    return {'n': profile['cols']}\n\ndef build_model(data):\n    return None\n"
    scaled = code.replace("profile['cols']", "profile['cols'] * profile['stations']")
    prompts, configs = {}, []

    def repair(prompt):
        prompts["repair"] = prompt
        return {"python_code": scaled, "fixes": ["stations scale the network"], "parameter_schema": [
            {"name": "cols", "type": "integer", "default": 30, "minimum": 10, "maximum": 400, "role": "size",
             "description": "number of candidate columns"},
            {"name": "stations", "type": "integer", "default": 20, "minimum": 4, "maximum": 160, "role": "size",
             "description": "number of stations in the network"}]}

    def compute(candidate, config, generator, timeout):
        configs.append(config)
        if len(configs) == 1:
            return {"success": False, "repairable": True, "status": "size_floor_above_original", "job_id": "1",
                    "slurm_success": True, "error": {"type": "SizeFloorAboveOriginal", "message": (
                        "At the smallest sizes the declared ranges allow the instance has 2000 constraints, against the "
                        "original instance's 426 constraints")}}
        return dict(PASSED)

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {"02_implementation": {"python_code": code},
                                                             "04_repair_1": repair}, compute)
    assert generic_prompts.SIZE_FLOOR_REPAIR.strip() in prompts["repair"] and '"name": "cols"' in prompts["repair"]
    assert summary["accepted_attempt"] == 1 and configs[1]["profile"]["stations"] == 20
    # The task's fixed parameter (rows) stays in the schema next to the declared ones.
    names = ["cols", "rows", "stations"]
    assert [entry["name"] for entry in json.loads((run / "parameter_schema.json").read_text())] == names
    plan = json.loads((run / "specification.json").read_text())
    assert [entry["name"] for entry in plan["parameter_schema"]] == names
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    assert [item["parameters"] for item in events if item["stage"] == "parameter_schema_changed"] == [names]


@pytest.mark.parametrize("scenario", ["rejected", "model_only_repair"])
def test_the_data_recipe_is_reviewed_again_whenever_generate_data_changes(tmp_path, monkeypatch, scenario):
    code = "def generate_data(seed, profile):\n    return {'hubs': 2}\n\ndef build_model(data):\n    return None\n"
    prompts = {}

    def recipe(prompt):
        prompts.setdefault("recipe", prompt)
        if scenario == "rejected":
            return {"steps": [{"step": 1, "followed": False, "where": "every flight returns to its own base"}],
                    "issues": [violation("step 1 states hubs and spokes; the code flies every flight from a base to itself")],
                    "approved": False}
        return {"steps": [{"step": 1, "followed": True, "where": "L0002"}], "issues": [], "approved": True}

    def repair(prompt):
        prompts["repair"] = prompt
        changed = (code.replace("'hubs': 2", "'hubs': 3") if scenario == "rejected"
                   else code.replace("return None", "return 1"))
        return {"python_code": changed, "fixes": ["one change"]}

    results = iter([{"success": False, "repairable": True, "status": "failed", "job_id": "1", "slurm_success": True,
                     "error": {"type": "ConstructionError", "message": "the model failed"}}] if scenario != "rejected"
                   else [])

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "02_implementation": {"python_code": code}, "03_recipe_0": recipe, "04_repair_1": repair},
        lambda *args, **kwargs: next(results, dict(PASSED)))
    assert "data_recipe" in prompts["recipe"] and "L0002:     return {'hubs': 2}" in prompts["recipe"]
    assert "def build_model" not in prompts["recipe"]  # the data part only
    assert summary["accepted_attempt"] == 1
    if scenario == "rejected":
        # The rejection reaches the repair; the changed generate_data is reviewed again.
        assert "Data recipe review rejected implementation" in prompts["repair"]
        assert "flies every flight from a base to itself" in prompts["repair"]
        assert json.loads((run / "attempt_0/recipe_review.json").read_text())["approved"] is False
        assert "03_recipe_1" in calls
    else:
        # generate_data is unchanged, so its review stands.
        assert "03_recipe_1" not in calls and "03_review_1" in calls


@pytest.mark.parametrize("flag", ["constant", "trivial_solution"])
@pytest.mark.parametrize("scenario", ["belongs", "repaired", "never_removed"])
def test_an_objective_property_the_named_problem_lacks_must_be_repaired_and_is_no_fallback(tmp_path, monkeypatch,
                                                                                          flag, scenario):
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    measured = {"status": flag, "message": "The objective is degenerate on the small instance."}
    prompts = {}

    def question(prompt):
        prompts["question"] = prompt
        return {"reason": "A timetable objective ranks timetables.", "allowed": scenario == "belongs"}

    def repair(prompt):
        prompts.setdefault("repair", prompt)
        prompts["repairs"] = prompts.get("repairs", 0) + 1
        return {"python_code": code.replace("return None", f"return {prompts['repairs']}"), "fixes": ["count moves"]}

    def compute(candidate, current, generator, timeout, **kwargs):
        if candidate.name == "attempt_0" or scenario == "never_removed":
            return {**PASSED, "objective_check": measured}
        return {**PASSED, "objective_check": {"status": "varies"}}

    responses = {"02_implementation": {"python_code": code}, f"03_objective_{flag}": question,
                 **{f"04_repair_{number}": repair for number in (1, 2, 3)}}
    if scenario == "never_removed":
        with pytest.raises(RuntimeError, match="Validation failed after 3 attempts"):
            _mock_task(tmp_path, monkeypatch, responses, compute, max_repairs=2, objective_check="gate")
        return
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses, compute, max_repairs=2, objective_check="gate")
    assert generic_prompts.OBJECTIVE_DEFINITIONS[flag] in prompts["question"]
    assert calls.count(f"03_objective_{flag}") == 1  # asked once per run
    if scenario == "belongs":
        assert summary["accepted_attempt"] == 0 and "04_repair_1" not in calls
        assert summary["acceptance_note"] == workflow.OBJECTIVE_NOTES[flag]
    else:
        assert workflow.OBJECTIVE_ERRORS[flag] in prompts["repair"] and "A timetable objective" in prompts["repair"]
        assert summary["accepted_attempt"] == 1 and "acceptance_note" not in summary


def test_data_fields_reach_independent_authors_and_must_be_well_formed():
    from instance_factory import codeparts, llm

    code = ("DATA_FIELDS = {'w': 'W[i][j]: flow volume from i to j'}\n\ndef generate_data(seed, profile):\n"
            "    return {'w': [[1]]}\n\ndef build_model(data):\n    return None\n")
    shown = codeparts.data_reference(code)
    assert "DATA_FIELDS" in shown and "def generate_data" in shown and "build_model" not in shown
    llm.audit_code(code, data_fields=True)
    llm.audit_code(code.split("\n\n", 1)[1], data_fields=True)  # absent: the compute job reports it
    with pytest.raises(ValueError, match="DATA_FIELDS must be"):
        llm.audit_code(code.replace("'W[i][j]: flow volume from i to j'", "3"), data_fields=True)
    assert workflow.crosscheck_bases("optlib", 2) == ["specification", "task"]
    assert workflow.crosscheck_bases("optlib", 1) == ["specification"]
    assert workflow.crosscheck_bases("evaluate", 2) == ["task", "task"]


def test_a_review_rejection_carries_variables_in_no_constraint_from_a_finished_job(tmp_path, monkeypatch):
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    finished = threading.Event()
    unlinked = {"count": 2, "of": 5, "families": {"pen_#": 2}, "seed": 42,
                "examples": [{"name": "pen_0", "objective": 3.0, "lower": 0.0, "upper": None}]}

    def review(prompt):
        finished.wait(10)
        time.sleep(0.3)  # the job's future completes once compute returns
        return {"issues": [violation("Penalties are not tied to the cover rows")], "approved": False}

    def compute(candidate, current, generator, timeout, **kwargs):
        if candidate.name == "attempt_0":
            finished.set()
            return {**PASSED, "unlinked_variables": unlinked}
        return dict(PASSED)

    def repair(prompt):
        assert "Penalties are not tied" in prompt and "PASSED, BUT" in prompt and "pen_# (2)" in prompt
        return {"python_code": code.replace("return None", "return 1"), "fixes": ["link penalties"]}

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {"02_implementation": {"python_code": code},
                                                             "03_review_0": review, "04_repair_1": repair}, compute)
    assert summary["accepted_attempt"] == 1
    failure = json.loads((run / "attempt_0/failure.json").read_text())["error"]
    assert workflow.failure_summary(failure).startswith("review rejected: Penalties are not tied to the cover rows (L0004); compute: 2 of 5")


def test_a_review_counts_only_the_violations_it_shows():
    from instance_factory import reviews

    vague = reviews.shown_issues({"approved": False, "issues": ["The loop could be cleaner", {"where": "L0003"}]})
    assert vague["approved"] is True and vague["issues"] == [] and len(vague["unshown_issues"]) == 2
    shown = reviews.shown_issues({"approved": True, "issues": [violation("covers each row at least once")]})
    assert shown["approved"] is False and shown["issues"][0]["wrong"] == "covers each row at least once"
    assert reviews.shown_issues({"issues": []})["approved"] is True and "unshown_issues" not in reviews.shown_issues({})


def test_failure_summaries_and_lessons():
    first = json.dumps({"status": "failed", "error": {"type": "InvalidFeasibilityWitness",
                                                       "message": "Invalid feasibility_witness: Linear constraint violated: c13855; activity=1.0"}})
    assert workflow.failure_summary("ValueError: Agent review rejected implementation: " + json.dumps(
        {"approved": False, "issues": ["Missing cap", "Wrong sign"]})) == "review rejected: Missing cap | Wrong sign"
    assert workflow.failure_summary("ValueError: Agent review rejected implementation: " + json.dumps(
        {"approved": False, "issues": [violation("Missing cap", "L0012")]})) == "review rejected: Missing cap (L0012)"
    assert workflow.failure_summary(first).startswith("InvalidFeasibilityWitness: Invalid feasibility_witness")
    history = [{"attempt": 0, "summary": "a" * 50, "repair": "fixed a"}, {"attempt": 1, "summary": "b" * 50}]
    assert workflow.lessons(history) == "- attempt 1: " + "a" * 50 + "; repair: fixed a\n- attempt 2: " + "b" * 50
    assert workflow.lessons(history, limit=70).startswith("- attempt 2")


def test_a_repeated_failure_goes_to_another_repair_that_sees_the_history(tmp_path, monkeypatch):
    prompts, computes = {}, []
    versions = ["def generate_data(seed, profile):\n    return {'v': %d}\n\ndef build_model(data):\n    return None\n" % index
                for index in range(4)]
    config = {"instance": "custom", "family": "custom_milp", "model": "mock", "family_check": "off", "crosscheck": "off",
              "problem": {"description": "A new routing application", "parameters": {}},
              "seeds": [42], "slurm": {"memory": "1G", "time": "00:05:00"}}
    path, run = tmp_path / "config.json", tmp_path / "run"
    workflow.write_json(path, config)

    class Client:
        def __init__(self, *args):
            self.model = "mock"
        def call(self, stage, system, prompt, **kwargs):
            prompts[stage] = prompt
            if stage == "00_skills":
                return {"problem": "p", "skills": []}
            if stage == "00_discovery":
                return {"queries": []}
            if stage == "01_specification":
                return {"ready": True, "variables": ["route"], "objective": "minimize distance",
                        "constraints": ["visit once"], "data_recipe": "Synthetic points", "evidence_links": []}
            if stage == "02_implementation":
                return {"python_code": versions[0]}
            if stage.startswith(("03_review_", "03_fidelity_", "03_recipe_")):
                return {"issues": [], "approved": True}
            if stage == "04_repair_1":
                return {"python_code": versions[1], "fixes": ["placed every item first"]}
            if stage == "04_repair_2":
                return {"python_code": versions[2]}
            pytest.fail("Unexpected API call: " + stage)

    def collect(problem, plan, directory, web=None):
        workflow.write_json(directory / "evidence/index.json", [])
        workflow.write_json(directory / "source_registry.json", {"sources": []})
        return []

    def compute(candidate, current, generator, timeout):
        computes.append(generator.read_text())
        if len(computes) < 3:  # the same construction failure twice, with different numbers
            return {"success": False, "status": "failed", "repairable": True, "job_id": "1",
                    "error": {"type": "ValueError", "message": f"FFD failed to place item {len(computes) * 7}"}}
        return {"success": True, "job_id": "3", "slurm_success": True, "validation": {}}

    monkeypatch.setattr(workflow, "Client", Client)
    monkeypatch.setattr(discovery, "collect", collect)
    monkeypatch.setattr(workflow, "submit_and_wait", compute)
    monkeypatch.setattr(sys, "argv", ["run.py", "run", "--config", str(path), "--run-dir", str(run)])
    workflow.main()
    assert computes == versions[:3]
    assert "EARLIER ATTEMPTS" not in prompts["04_repair_1"]
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    stages = [item["stage"] for item in events]
    repair = prompts["04_repair_2"]
    assert "EARLIER ATTEMPTS" in repair and "- attempt 1: ValueError: FFD failed to place item 7; repair: placed every item first" in repair
    assert "FFD failed to place item 14" in repair.split("VALIDATION FEEDBACK:")[1]
    assert stages.count("agent_repair") == 2
    assert json.loads((run / "summary.json").read_text())["accepted_attempt"] == 2


FEASIBILITY_SCHEMA = [
    {"name": "cols", "type": "integer", "default": 30, "minimum": 10, "maximum": 400, "role": "size"},
    {"name": "slack", "type": "number", "default": 0.5, "minimum": 0.0, "maximum": 2.0, "role": "difficulty"}]


@pytest.mark.parametrize("scenario", ["loosened", "still_infeasible"])
def test_infeasible_instances_take_the_measured_difficulty_default_before_any_repair(tmp_path, monkeypatch, scenario):
    code = ("def generate_data(seed, profile):\n    return {'cols': profile['cols'], 'slack': profile['slack']}\n\n"
            "def build_model(data):\n    return None\n")
    repaired = code.replace("'slack': profile['slack']}", "'slack': profile['slack'], 'planted': 1}")
    infeasible = {"success": False, "status": "infeasible", "repairable": "data_only", "job_id": "1", "slurm_success": True,
                  "error": {"type": "InfeasibleInstance", "message": "SCIP proved this generated instance infeasible."}}
    computes = []

    def compute(candidate, current, generator, timeout, **kwargs):
        computes.append((candidate.name, current["profile"]["slack"]))
        if len(computes) == 1:
            return {**infeasible, "feasibility_fit": {"status": "fits", "parameter": "slack", "previous": 0.5,
                                                      "profile": {"slack": 1.25}, "probes": []}}
        if scenario == "still_infeasible" and len(computes) == 2:
            return dict(infeasible)
        return dict(PASSED)

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "02_implementation": {"python_code": code},
        "04_repair_1": {"python_code": repaired, "fixes": ["planted solution"]}}, compute, schema=FEASIBILITY_SCHEMA)
    schema = {entry["name"]: entry for entry in json.loads((run / "parameter_schema.json").read_text())}
    assert schema["slack"]["default"] == 1.25 and schema["cols"]["default"] == 30
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    change = next(item for item in events if item["stage"] == "parameter_defaults")
    assert change["source"] == "feasibility_fit" and change["applied"] == {"slack": 1.25} and change["previous"] == 0.5
    if scenario == "loosened":
        # The same candidate passes at the measured default: no repair and no further attempt.
        assert computes == [("attempt_0", 0.5), ("loosened", 1.25)] and "04_repair_1" not in calls
        assert summary["accepted_attempt"] == 0
        assert "default slack=0.5 were infeasible" in summary["acceptance_note"] and "slack=1.25" in summary["acceptance_note"]
    else:
        # Still infeasible there: a data repair follows, and its candidate runs at the measured default.
        assert computes == [("attempt_0", 0.5), ("loosened", 1.25), ("attempt_1", 1.25)] and "04_repair_1" in calls
        assert summary["accepted_attempt"] == 1


@pytest.mark.parametrize("constructed", [True, False])
def test_a_refused_specification_is_constructed_once_when_synthetic_data_are_permitted(tmp_path, monkeypatch, constructed):
    refused = {"ready": False, "missing_requirements": ["Full algebraic formulation not in the retrieved sources"]}
    specification = {"ready": True, "variables": ["x"], "objective": "minimize cost", "constraints": ["cover"],
                     "data_recipe": "Synthetic", "evidence_links": []}
    prompts = {}

    def construct(prompt):
        prompts["constructed"] = prompt
        return specification if constructed else refused

    responses = {"01_specification": refused, "01_specification_constructed": construct,
                 "02_implementation": {"python_code": "def generate_data(seed, profile):\n    return {'rows': profile['rows']}\n\n"
                                                      "def build_model(data):\n    return None\n"}}
    if not constructed:
        with pytest.raises(ValueError, match="Task specification is not ready"):
            _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED))
        assert prompts["constructed"].startswith(generic_prompts.CONSTRUCT_SPEC)
        return
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED))
    assert calls[:4] == ["00_discovery", "01_specification", "01_specification_constructed", "02_implementation"]
    assert prompts["constructed"].startswith(generic_prompts.CONSTRUCT_SPEC)
    assert "Full algebraic formulation not in the retrieved sources" in prompts["constructed"]
    assert "Recover or construct the MILP specification" in prompts["constructed"]
    assert json.loads((run / "specification.json").read_text())["ready"] is True and summary["accepted_attempt"] == 0


WITNESS_ONLY = {"success": True, "job_id": "7", "slurm_success": True, "validation": {}, "feasibility": {"witness_invalid": 1},
                "instances": [{"seed": 42, "manifest": {"difficulty": {"tier": "easy"}}}],
                "usefulness": {"status": "passed", "tiers": {"easy": 1}, "trivial_fraction": 0.0},
                "witness_warning": {"seed": 42, "instances": 1, "message": "row cap violated; cap: solver activity 3"}}


@pytest.mark.parametrize("scenario", ["witness_again", "other_failure", "two_witness_repairs"])
def test_a_planted_witness_gets_a_limited_number_of_repairs(tmp_path, monkeypatch, scenario):
    versions = [f"def generate_data(seed, profile):\n    return {{'v': {k}}}\n\ndef build_model(data):\n    return None\n"
                for k in range(4)]
    computes = []

    def compute(candidate, current, generator, timeout, **kwargs):
        computes.append(candidate.name)
        if len(computes) == 1 or (len(computes) == 2 and scenario != "other_failure"):
            return dict(WITNESS_ONLY)
        if len(computes) == 2:
            return {"success": False, "status": "failed", "repairable": True, "job_id": "8",
                    "error": {"type": "KeyError", "message": "'cap'"}}
        return dict(PASSED)

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "02_implementation": {"python_code": versions[0]},
        **{f"04_repair_{k}": {"python_code": versions[k], "fixes": ["witness"]} for k in (1, 2, 3)}},
        compute, max_repairs=3, **({"witness_repairs": 2} if scenario == "two_witness_repairs" else {}))
    if scenario == "witness_again":
        # One witness repair (the default): its candidate also passes with an invalid witness and is accepted.
        assert computes == ["attempt_0", "attempt_1"] and summary["accepted_attempt"] == 1
        assert "planted witnesses violate the model" in summary["acceptance_note"]
    elif scenario == "other_failure":
        # The witness repair fails in another way: the kept candidate is accepted although repairs remain.
        assert computes == ["attempt_0", "attempt_1"] and summary["accepted_attempt"] == 0
        assert summary["acceptance_note"].startswith("The repair of the planted witness failed; attempt 0 is accepted")
    else:
        assert computes == ["attempt_0", "attempt_1", "attempt_2"] and summary["accepted_attempt"] == 2
        assert "acceptance_note" not in summary
    assert "04_repair_3" not in calls


@pytest.mark.parametrize("hint", ["on", "off"])
def test_a_repair_that_leaves_the_failure_unchanged_is_named_to_the_next_repair(tmp_path, monkeypatch, hint):
    versions = [f"def generate_data(seed, profile):\n    return {{'v': {k}}}\n\ndef build_model(data):\n    return None\n"
                for k in range(3)]
    prompts, computes = {}, []

    def repair(k):
        def answer(prompt):
            prompts[k] = prompt
            return {"python_code": versions[k], "fixes": [f"moved the first period {k}"]}
        return answer

    def compute(candidate, current, generator, timeout, **kwargs):
        computes.append(candidate.name)
        if len(computes) < 3:
            return {"success": False, "status": "failed", "repairable": True, "job_id": "1",
                    "error": {"type": "ValueError", "message": "row flow_1_1 violated: activity=45.0, lower=170.0"}}
        return dict(PASSED)

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "02_implementation": {"python_code": versions[0]}, "04_repair_1": repair(1), "04_repair_2": repair(2)},
        compute, max_repairs=2, repeat_hint=hint)
    assert "SAME FAILURE AGAIN" not in prompts[1] and summary["accepted_attempt"] == 2
    if hint == "on":
        assert "SAME FAILURE AGAIN. Attempt 1 failed with exactly this validation feedback" in prompts[2]
        assert "after attempt 1: moved the first period 1" in prompts[2]
    else:
        assert "SAME FAILURE AGAIN" not in prompts[2]


@pytest.mark.parametrize("thinking, provider, used", [
    (None, True, "code"), (None, False, "off"), ("code", True, "code"), ("off", True, "off")])
def test_thinking_reaches_only_the_calls_that_write_the_generator(tmp_path, monkeypatch, thinking, provider, used):
    versions = [f"def generate_data(seed, profile):\n    return {{'v': {k}}}\n\ndef build_model(data):\n    return None\n"
                for k in range(2)]

    def compute(candidate, current, generator, timeout, **kwargs):
        if candidate.name == "attempt_0":
            return {"success": False, "status": "failed", "repairable": True, "job_id": "1",
                    "error": {"type": "ValueError", "message": "row flow_1_1 violated"}}
        return dict(PASSED)

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "02_implementation": {"python_code": versions[0]}, "04_repair_1": {"python_code": versions[1], "fixes": ["f"]}},
        compute, thinking_provider=provider, **({"thinking": thinking} if thinking else {}))
    assert summary["accepted_attempt"] == 1
    assert json.loads((run / "config.json").read_text())["thinking"] == used
    assert [stage for stage in calls if stage.startswith("thinking:")] == (
        ["thinking:02_implementation", "thinking:04_repair_1"] if used == "code" else [])



@pytest.mark.parametrize("mode", ["on", "off"])
def test_selected_skills_reach_the_authoring_calls_but_not_the_review(tmp_path, monkeypatch, mode):
    versions = [f"def generate_data(seed, profile):\n    return {{'v': {k}}}\n\ndef build_model(data):\n    return None\n"
                for k in range(2)]
    prompts = {}

    def answer(stage, value):
        def respond(prompt):
            prompts[stage] = prompt
            return value
        return respond

    def compute(candidate, current, generator, timeout, **kwargs):
        if candidate.name == "attempt_0":
            return {"success": False, "status": "failed", "repairable": True, "job_id": "1",
                    "error": {"type": "ValueError", "message": "row flow_1_1 violated"}}
        return dict(PASSED)

    specification = {"ready": True, "variables": ["x"], "objective": "minimize cost", "constraints": ["cover"],
                     "data_recipe": "Synthetic", "evidence_links": [], "parameter_schema": [
                         {"name": "cols", "type": "integer", "default": 30, "minimum": 10, "maximum": 400, "role": "size",
                          "description": "number of candidate columns"}]}
    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "00_skills": answer("00_skills", {"problem": "facility location", "skills": ["facility-location", "no-such-skill"]}),
        "01_specification": answer("01_specification", specification),
        "02_implementation": answer("02_implementation", {"python_code": versions[0]}),
        "03_review_0": answer("03_review_0", {"issues": [], "approved": True}),
        "04_repair_1": answer("04_repair_1", {"python_code": versions[1], "fixes": ["f"]})}, compute,
        skills=mode)
    assert summary["accepted_attempt"] == 1
    body = skills.catalog()["facility-location"]["body"]
    assert ("00_skills" in calls) == (mode == "on")
    for stage in ("01_specification", "02_implementation", "04_repair_1"):
        assert (body in prompts[stage]) == (mode == "on"), stage
    assert "CLASS KNOWLEDGE" not in prompts["03_review_0"]
    if mode == "on":
        assert json.loads((run / "skills.json").read_text()) == {
            "selected": ["facility-location"], "problem": "facility location", "skills": ["facility-location", "no-such-skill"]}
        events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
        assert [e["skills"] for e in events if e["stage"] == "skills_selected"] == [["facility-location"]]
    else:
        assert not (run / "skills.json").exists()


DIRECT_SCHEMA = [{"name": "cols", "type": "integer", "default": 30, "minimum": 10, "maximum": 400, "role": "size",
                  "description": "number of candidate columns"}]


def test_the_direct_baseline_writes_the_generator_in_one_call_and_nothing_else_runs(tmp_path, monkeypatch):
    code = "def generate_data(seed, profile):\n    return {'n': profile['cols']}\n\ndef build_model(data):\n    return None\n"
    prompts = {}

    def direct(prompt):
        prompts["02_direct"] = prompt
        return {"python_code": code, "parameter_schema": DIRECT_SCHEMA}

    configs = []
    calls, summary, run = _mock_task(tmp_path, monkeypatch, {"02_direct": direct},
                                     lambda candidate, current, *args, **kwargs: configs.append(current) or dict(PASSED),
                                     agent="direct", crosscheck="gate", family_check="on")
    assert calls == ["02_direct"] and summary["accepted_attempt"] == 0
    assert "TASK:" in prompts["02_direct"] and "KNOWLEDGE" not in prompts["02_direct"]
    assert configs[0]["profile"]["cols"] == 30 and "families" not in configs[0]
    assert json.loads((run / "config.json").read_text())["crosscheck"] == "off"
    assert json.loads((run / "specification.json").read_text())["parameter_schema"][0]["name"] == "cols"


def test_the_direct_baseline_stops_at_the_first_failure(tmp_path, monkeypatch):
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    failed = {"success": False, "status": "failed", "repairable": True, "job_id": "1",
              "error": {"type": "ValueError", "message": "row flow_1_1 violated"}}
    with pytest.raises(RuntimeError, match="Validation failed after 1 attempts"):
        _mock_task(tmp_path, monkeypatch, {"02_direct": {"python_code": code, "parameter_schema": DIRECT_SCHEMA}},
                   lambda *args, **kwargs: dict(failed), agent="direct", max_repairs=4)


def test_the_self_debug_baseline_repairs_from_the_harness_output_alone(tmp_path, monkeypatch):
    versions = [f"def generate_data(seed, profile):\n    return {{'v': {k}}}\n\ndef build_model(data):\n    return None\n"
                for k in range(2)]
    prompts = {}

    def debug(prompt):
        prompts["04_debug_1"] = prompt
        return {"python_code": versions[1], "fixes": ["f"], "parameter_schema": [{**DIRECT_SCHEMA[0], "default": 15}]}

    profiles = []

    def compute(candidate, current, generator, timeout, **kwargs):
        profiles.append(current["profile"]["cols"])
        if candidate.name == "attempt_0":
            return {"success": False, "status": "failed", "repairable": True, "job_id": "1",
                    "error": {"type": "ValueError", "message": "row flow_1_1 violated"}}
        return dict(PASSED)

    calls, summary, run = _mock_task(tmp_path, monkeypatch, {
        "02_direct": {"python_code": versions[0], "parameter_schema": DIRECT_SCHEMA}, "04_debug_1": debug},
        compute, agent="self_debug", max_repairs=4)
    assert calls == ["02_direct", "04_debug_1"] and summary["accepted_attempt"] == 1
    assert profiles == [30, 15] and json.loads((run / "parameter_schema.json").read_text())[0]["default"] == 15
    prompt = prompts["04_debug_1"]
    assert "row flow_1_1 violated" in prompt and versions[0] in prompt
    assert "EARLIER ATTEMPTS" not in prompt and "CLASS KNOWLEDGE" not in prompt and "SPECIFICATION:" not in prompt


def test_an_evaluation_validates_given_code_with_independent_versions_written_from_the_task(tmp_path, monkeypatch):
    origin = tmp_path / "origin"
    origin.mkdir()
    (origin / "parameter_schema.json").write_text(json.dumps([{**DIRECT_SCHEMA[0], "default": 60}]))
    code = "def generate_data(seed, profile):\n    return {'n': profile['cols']}\n\ndef build_model(data):\n    return None\n"
    (origin / "generator.py").write_text(code)
    prompts, configs = {}, []

    def independent(stage):
        def respond(prompt):
            prompts[stage] = prompt
            return {"python_code": "def build_model(data):\n    return None\n"}
        return respond

    calls, summary, run = _mock_task(tmp_path / "evaluation", monkeypatch, {
        "03_crosscheck_0": independent("03_crosscheck_0"), "03_crosscheck_0_v2": independent("03_crosscheck_0_v2")},
        lambda candidate, current, *args, **kwargs: configs.append(current) or dict(PASSED),
        agent="evaluate", evaluate={"code": str(origin / "generator.py"), "run": str(origin)}, max_repairs=4)
    assert sorted(calls) == ["03_crosscheck_0", "03_crosscheck_0_v2"] and summary["accepted_attempt"] == 0
    assert (run / "attempt_0/generator.py").read_text() == code and configs[0]["profile"]["cols"] == 60
    assert configs[0]["crosscheck"]["mode"] == "report"
    for prompt in prompts.values():
        assert "for this task" in prompt and "SPECIFICATION:" not in prompt
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    assert [e["origin"] for e in events if e["stage"] == "evaluate_generator"] == [str(origin)]


def test_the_agent_setting_is_checked(tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        _mock_task(tmp_path / "a", monkeypatch, {}, lambda *args, **kwargs: dict(PASSED), agent="oneshot")
    with pytest.raises(SystemExit):
        _mock_task(tmp_path / "b", monkeypatch, {}, lambda *args, **kwargs: dict(PASSED), agent="evaluate",
                   evaluate={"code": str(tmp_path / "missing.py"), "run": str(tmp_path)})


def test_skills_must_be_on_or_off(tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        _mock_task(tmp_path, monkeypatch, {}, lambda *args, **kwargs: dict(PASSED), skills="auto")


def test_thinking_needs_a_known_setting_and_a_provider_that_offers_it(tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        _mock_task(tmp_path / "a", monkeypatch, {}, lambda *args, **kwargs: dict(PASSED), thinking="on")
    with pytest.raises(ValueError, match="no thinking option"):
        _mock_task(tmp_path / "b", monkeypatch, {}, lambda *args, **kwargs: dict(PASSED), thinking="code",
                   thinking_provider=False)


def test_the_specification_keeps_only_the_keys_a_specification_has(tmp_path, monkeypatch):
    code = "def generate_data(seed, profile):\n    return {'cols': profile['cols']}\n\ndef build_model(data):\n    return None\n"
    prompts = {}

    def implementation(prompt):
        prompts["implementation"] = prompt
        return {"python_code": code}

    answer = {"ready": True, "variables": ["x"], "objective": "minimize cost", "constraints": ["cover"],
              "data_recipe": "Synthetic", "evidence_links": [], "parameter_schema": [
                  {"name": "cols", "type": "integer", "default": 30, "minimum": 10, "maximum": 400, "role": "size",
                   "description": "number of candidate columns"}],
              # A module written in advance and a note on a command the model tried: neither is a specification key.
              "python_module": "import os  # written ahead of the implementation", "test_log": "srun: launch denied"}
    calls, summary, run = _mock_task(tmp_path, monkeypatch, {"01_specification": answer, "02_implementation": implementation},
                                     lambda *args, **kwargs: dict(PASSED))
    plan = json.loads((run / "specification.json").read_text())
    assert "python_module" not in plan and "test_log" not in plan and plan["data_recipe"] == "Synthetic"
    assert "written ahead" not in prompts["implementation"] and "launch denied" not in prompts["implementation"]
    assert summary["accepted_attempt"] == 0


def test_every_review_accepts_a_model_whose_extra_solutions_a_solution_of_the_problem_beats():
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    review = generic_prompts.review_prompt(code, {"x": 1}, {"title": "t"}, "EVIDENCE", adversarial=True)
    fidelity = generic_prompts.fidelity_prompt(code, {"title": "t"}, "EVIDENCE", "")
    # A route marked used that ships nothing only pays its charge: the standard fixed-charge link keeps every optimum.
    for prompt in (review, fidelity):
        assert "a fixed charge paid on a route that ships nothing" in prompt


def test_a_repair_that_returns_no_module_is_asked_once_more_for_one(tmp_path, monkeypatch):
    code = "def generate_data(seed, profile):\n    return {'d': 15}\n\ndef build_model(data):\n    return None\n"
    fixed = code.replace("'d': 15", "'d': 10")
    prompts = {}

    def review(prompt):
        prompts.setdefault("reviews", []).append(prompt)
        if len(prompts["reviews"]) == 1:
            return {"issues": [{"where": "L1", "wrong": "d is 15", "required": "d is 10 per the source",
                                "consequence": "every instance differs"}], "approved": False}
        return {"issues": [], "approved": True}

    def blocked(prompt):
        return {"python_code": None, "status": "blocked", "reason": "the level's board is not in the sources"}

    def again(prompt):
        prompts["again"] = prompt
        return {"python_code": fixed, "fixes": ["synthetic board"]}

    responses = {"02_implementation": {"python_code": code}, "03_review_0": review, "03_review_1": review,
                 "04_repair_1": blocked, "04_repair_1_code": again}
    calls, summary, run = _mock_task(tmp_path, monkeypatch, responses, lambda *args, **kwargs: dict(PASSED))
    assert summary["accepted_attempt"] == 1 and "04_repair_1_code" in calls
    assert "RETURNED NO MODULE (the level's board is not in the sources)" in prompts["again"]
    assert generic_prompts.NO_CODE_REPAIR.split("(")[0] in prompts["again"]


def test_the_problem_adjudication_leaves_a_bound_that_cuts_off_only_dominated_solutions_to_the_checker():
    prompt = generic_prompts.problem_adjudication_prompt({"title": "t"}, "E", "candidate", "checker", {"kind": "x"})
    assert "a finding that rests on a solution it cuts off is the checker's to change" in prompt


def test_the_fidelity_review_keeps_an_objective_the_named_problem_makes_constant():
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    fidelity = generic_prompts.fidelity_prompt(code, {"title": "t"}, "EVIDENCE", "")
    assert "A problem whose definition fixes the optimum" in fidelity


def test_both_model_reviews_read_the_definition_and_let_it_decide_over_other_passages():
    defined = '\nPROBLEM DEFINITION (from the source):\n{"requirements": [{"statement": "at most one day in each window"}]}'
    code = "def generate_data(seed, profile):\n    return {}\n\ndef build_model(data):\n    return None\n"
    review = generic_prompts.review_prompt(code, {"x": 1}, {"title": "t"}, "EVIDENCE", adversarial=True, defined=defined)
    fidelity = generic_prompts.fidelity_prompt(code, {"title": "t"}, "EVIDENCE", defined)
    # One order for every review: an equation or summary elsewhere in the sources never outweighs a quoted requirement.
    for prompt in (review, fidelity):
        assert generic_prompts.DEFINITION_DECIDES in prompt and "at most one day in each window" in prompt
    # Without a definition (a task defined by its own description) there is nothing to defer to.
    assert generic_prompts.DEFINITION_DECIDES not in generic_prompts.review_prompt(code, {}, {"title": "t"}, "E")
    assert generic_prompts.DEFINITION_DECIDES not in generic_prompts.fidelity_prompt(code, {"title": "t"}, "E", "")
