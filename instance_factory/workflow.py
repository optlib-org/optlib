"""Credentialed orchestration stays on login; generation and solving run in compute jobs."""

from __future__ import annotations

import argparse
import ast
import concurrent.futures
import datetime as dt
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import uuid
from pathlib import Path

from . import codeparts, compute, definition, discovery, families, features, flow, generic_prompts, generic_worker, imitation, machine, mps, netcache, parameters, providers, publicize, publish, reference, skills, solvers
from .llm import CHECKER_FUNCTIONS, Client, TruncatedOutput, audit_code
from .generic_validation import (COLLECTIONS, form_of, MAX_CONSTRAINTS, MAX_DATA_VALUES, MAX_VARIABLES, SIZE_LIMIT_FAILURE,
                                 describe_unlinked)
from .problem import validate_problem
from .reviews import shown_issues

ROOT = Path(__file__).resolve().parents[1]
SEEDS_PER_JOB = 8
AGENTS = ("optlib", "direct", "self_debug", "evaluate")
MAX_BATCH_SEEDS = 512
# Credential files named on the command line are hidden from compute jobs as well.
SANDBOX_MASKS = compute.SANDBOX_MASKS  # credential files hidden from compute jobs
DELEGATED = {"calibrate", "label", "library", "dataset", "seeds", "benchmark", "sample", "solvers", "compute", "publish",
             "generation", "levels"}


def write_json(path: Path, data) -> None:
    """Write whole or not at all: a running job may read the file while the orchestrator replaces it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    os.replace(temporary, path)


# The specification keys a repair may correct when a review shows that they contradict the task or its sources.
SPEC_CHANGEABLE = ("variables", "objective", "constraints", "boundary_conditions", "data_recipe", "parameter_schema")


def specification_keys(plan) -> dict:
    """A specification answer with the keys a specification has (``generic_prompts.SPEC_KEYS``) and no others."""
    return {key: value for key, value in plan.items() if key in generic_prompts.SPEC_KEYS} if isinstance(plan, dict) else plan


def event(run: Path, stage: str, **data) -> None:
    flow.emit(run, stage, **data)


def copy_evidence(origin: Path, destination: Path) -> None:
    shutil.copytree(origin, destination)
    index = destination / "index.json"
    records = json.loads(index.read_text())
    for record in records:
        # A compact bundle retains citations and source hashes, not paper snapshots.
        if record.get("snapshot_included") is False:
            continue
        for field in ("raw_path", "text_path"):
            record[field] = str(destination / Path(record[field]).name)
    write_json(index, records)


def resume_implementation(previous: Path) -> tuple[str, Path]:
    """Resume the latest repair candidate instead of silently restoring the first draft."""
    summary_file = previous / "summary.json"
    summary = json.loads(summary_file.read_text()) if summary_file.exists() else {}
    if summary.get("success") and (previous / "generator.py").is_file():
        path = previous / "generator.py"
        return path.read_text(), path
    candidates = [path for path in previous.glob("attempt_*/generator.py")
                  if re.fullmatch(r"attempt_[0-9]+", path.parent.name)]
    if candidates:
        path = max(candidates, key=lambda candidate: int(candidate.parent.name.split("_")[1]))
        return path.read_text(), path
    path = previous / "agent_trace/02_implementation.response.json"
    return json.loads(path.read_text())["answer"]["python_code"], path


def command(args: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(args, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode:
        raise RuntimeError(f"Command failed: {shlex.join(args)}\n{proc.stdout[-3000:]}\n{proc.stderr[-3000:]}")
    return proc.stdout.strip()


# Every nonzero of a built model is held several times over in a validation job: in the generator's data, the model,
# its MPS roundtrip and the snapshots compared.
MEMORY_PER_NONZERO = 2048  # bytes
MEMORY_CAP_GB = 64
MEMORY_MODEL_SCALE = 1.5  # the largest model a job is sized for, in multiples of the original instance


def scale_memory(config: dict, dimensions: dict | None) -> None:
    """Raise a job's memory to what models up to one and a half times the original instance's size need."""
    nonzeros = (dimensions or {}).get("nonzeros") or 0
    needed = min(MEMORY_CAP_GB, 2 + math.ceil(MEMORY_PER_NONZERO * MEMORY_MODEL_SCALE * nonzeros / 2**30))
    number, unit = re.fullmatch(r"([0-9]+)([KMGT]?)", compute.resources(config)["memory"]).groups()
    if needed > int(number) * {"K": 2**-20, "M": 2**-10, "": 2**-10, "G": 1, "T": 1024}[unit]:
        compute.set_resources(config, memory=f"{needed}G")


# Written into the attempt directory once the independent build_model versions exist; the compute job,
# which starts with the reviews, reads it at its crosscheck step.
CROSSCHECK_MODULES = "crosscheck_modules.json"
# Every new problem is defined from a retrieved source before any model ("definition": "on"); tests may turn it off.
DEFINITION_DEFAULT = "on"
# Definition answers on the same evidence, and evidence rounds: the retrieved sources, then those its searches find.
DEFINITION_TRIES, DEFINITION_ROUNDS = 5, 3
PROBLEM_CHECKER = "problem_checker.json"  # the independent checker of the problem's solutions, for the compute job
CHECKER_RECHECKS = 2  # validations of the same candidate with a new checker when its checker could not run
# Joins a review rejection and the failure of the compute job that ran alongside the review.
COMPUTE_ALSO_FAILED = "\nCOMPUTE VALIDATION OF THIS CODE ALSO FAILED: "
COMPUTE_FOUND = "\nCOMPUTE VALIDATION OF THIS CODE PASSED, BUT: "
# Objective variables in no constraint with another variable call for a repair from this share of all variables on;
# below it they are single forced columns of the data (a row covered once) and are only reported.
UNLINKED_SHARE = 0.01
CONSTANT_NOTE = ("Its objective is constant on the feasible set: every feasible solution of an instance is "
                 "optimal.")
TRIVIAL_NOTE = "The solution with every variable at zero is optimal, as the task's problem defines it."
OBJECTIVE_NOTES = {"constant": CONSTANT_NOTE, "trivial_solution": TRIVIAL_NOTE}
OBJECTIVE_ERRORS = {"constant": "ConstantObjective", "trivial_solution": "TrivialSolution"}
# Failures that point at build_model itself: they lift a frozen model and its review approval.
RECIPE_REJECTED = ("Data recipe review rejected implementation: generate_data does not build the data the specification's "
                   "data_recipe states; follow each step named below as it states it: ")
MODEL_SIDE = frozenset({"review", "crosscheck", "unlinked", "model_fault", "size", "families", "objective", "problem"})


def crosscheck_bases(agent: str, count: int) -> list[str]:
    """What each independent author reads: in an evaluation the task alone; during a run the specification, except
    the last of two or more versions, which reads the task and its sources."""
    if agent == "evaluate":
        return ["task"] * count
    return ["specification"] * (count - 1) + ["task"] if count > 1 else ["specification"]


def task_dissent(result: dict) -> bool:
    """The candidate matched an independent version, but one written from the task and its sources disagrees."""
    check = result.get("crosscheck") or {}
    return check.get("status") == "agree" and any(
        entry.get("basis") == "task" and entry.get("matches") is False for entry in check.get("independents") or [])


def adjudication_text(ruling: dict) -> str:
    return "\nADJUDICATION (from the task and its sources; follow it):\n" + json.dumps(
        {key: ruling.get(key) for key in ("differences", "corrections", "unclear_data_fields",
                                          "candidate_must_change")}, ensure_ascii=False)[:12000]


def material_unlinked(result: dict) -> dict | None:
    found = result.get("unlinked_variables") if result.get("success") else None
    return found if found and found["count"] >= UNLINKED_SHARE * found["of"] else None


# Compute backends (local processes with a CPU cap, Slurm, ...) live in ``compute``.
READY_MARKER = compute.READY_MARKER


def compute_script(run: Path, config: dict, generator: Path, *, module: str | None = None,
                   module_args: list[str] | None = None, array_size: int | None = None) -> Path:
    return compute.job_script(run, config, generator, module=module, module_args=module_args, array_size=array_size)


def harness_fingerprint(config: dict) -> str:
    return compute.harness_fingerprint(config)


def _merge_chunks(run: Path, count: int) -> dict:
    """Combine per-chunk worker reports; fingerprints must stay unique across chunks."""
    chunks, instances, fingerprints, duplicates = [], [], set(), []
    for index in range(count):
        path = run / "chunks" / f"chunk_{index}" / "results.json"
        report = json.loads(path.read_text()) if path.exists() else {"success": False, "error": f"Chunk {index} produced no results.json"}
        chunks.append(report)
        for item in report.get("instances", []):
            instances.append(item)
            manifest = item.get("manifest", {})
            fingerprint = manifest.get("model_matrix_sha256")
            if fingerprint in fingerprints:
                duplicates.append(item.get("seed"))
            fingerprints.add(fingerprint)
    tiers = [item.get("manifest", {}).get("difficulty", {}).get("tier") for item in instances]
    first = chunks[0] if chunks else {}
    success = bool(chunks) and all(report.get("success") for report in chunks) and not duplicates
    merged = {key: first.get(key) for key in ("software", "trusted_code_sha256", "generator_sha256", "config_sha256",
                                              "domain_validation", "source_alignment", "fidelity", "profile_checks",
                                              "crosscheck", "synthetic_data_permitted")}
    from .features import usefulness
    from .generic_worker import feasibility_summary
    merged.update({"success": success, "status": "passed" if success else "failed",
                   "repairable": all(report.get("repairable", True) for report in chunks if not report.get("success")),
                   "chunks": [{key: report.get(key) for key in ("chunk", "success", "status", "error", "usefulness", "diversity")}
                              for report in chunks],
                   "instances": instances, "usefulness": usefulness([tier for tier in tiers if tier]),
                   "feasibility": feasibility_summary([item.get("manifest", {}).get("feasibility") or {} for item in instances],
                                                      (first.get("feasibility") or {}).get("policy", "certified")),
                   "validation": first.get("validation")})
    # Chunks only report usefulness; the policy applies to the whole batch.
    policy = {key: (first.get("usefulness") or {}).get(key) for key in ("policy", "max_trivial_fraction")}
    merged["usefulness"] = usefulness([tier for tier in tiers if tier], {k: v for k, v in policy.items() if v is not None})
    if duplicates:
        merged["error"] = {"type": "DuplicateAcrossChunks", "message": f"Seeds {duplicates} reproduce a matrix from another chunk"}
    elif success and merged["usefulness"]["status"] == "failed":
        from .features import trivial_feedback
        merged.update(success=False, status="not_useful", repairable="data_only",
                      error={"type": "TrivialInstances", "message": trivial_feedback(instances, merged["usefulness"])})
    elif not success:
        failed = next((report for report in chunks if not report.get("success")), {})
        merged["error"] = failed.get("error")
        merged["status"] = failed.get("status", "failed")
    return merged


def submit_and_wait(run: Path, config: dict, generator: Path, timeout: int, *, module: str | None = None,
                    module_args: list[str] | None = None, array_size: int | None = None) -> dict:
    script = compute_script(run, config, generator, module=module, module_args=module_args, array_size=array_size)
    outcome = compute.run_job(run, config, script, timeout, array_size)
    result_file = run / "results.json"
    if array_size:
        results = _merge_chunks(run, array_size)
    else:
        results = json.loads(result_file.read_text()) if result_file.exists() else {"success": False, "error": "Worker produced no results.json"}
    results["compute_success"] = outcome["success"]
    results["slurm_success"] = outcome["success"]  # name kept for older readers; true for any backend
    results["compute_backend"] = outcome["backend"]
    results["job_id"] = outcome["job_id"]
    results["success"] = bool(results.get("success") and outcome["success"])
    if not results["success"]:
        results["compute_log_tail"] = "\n".join(p.read_text()[-10000:] for p in sorted((run / "logs").glob("*")))
        if not (run / READY_MARKER).exists():
            # Environment loading or the harness self-test failed before any generated code ran:
            # not a generator defect, so no model repair.
            results.update(status="infrastructure_failure", repairable=False, error={"type": "InfrastructureFailure", "message": (
                "The compute job failed before running the generated code (environment setup or the harness self-test). "
                "This is not a generator defect; inspect compute_log_tail.")})
        elif results.get("error") == "Worker produced no results.json" and "unshare:" in results["compute_log_tail"]:
            # The sandbox could not start on the compute node: not a generator defect either.
            results.update(status="infrastructure_failure", repairable=False, error={
                "type": "InfrastructureFailure", "message": compute.SANDBOX_UNAVAILABLE})
        elif results.get("error") == "Worker produced no results.json" and any(t["state"] == "TIMEOUT" for t in outcome["tasks"]):
            # Say why, so a repair does not guess: usually generated code that loops or is far too slow.
            results["error"] = {"type": "ComputeTimeLimit", "message": (
                f"The compute job reached its time limit ({compute.resources(config)['time']}) before the worker wrote "
                "results. Generated code that runs too long (for example a retry loop in generate_data whose condition "
                "can never hold) is the usual cause; make every loop bounded and every construction succeed directly.")}
    write_json(result_file, results)
    return results


def call_compact(client, stage: str, system: str, prompt: str, max_tokens: int | None = None,
                 thinking: bool = False) -> dict:
    """Retry once with a compactness instruction when the provider truncates the answer.

    A truncated answer whose python_code was complete before the cut (the model kept writing in a later field such
    as fixes or notes) is used as it is. With thinking, the model reasons before it answers."""
    options = {"max_tokens": max_tokens, **({"thinking": True} if thinking else {})}
    try:
        return client.call(stage, system, prompt, **options)
    except TruncatedOutput as cut:
        if isinstance(getattr(cut, "partial", {}).get("python_code"), str):
            return cut.partial
    try:
        return client.call(stage + "_compact", system, prompt + generic_prompts.COMPACT_RETRY, **options)
    except TruncatedOutput as cut:
        if isinstance(getattr(cut, "partial", {}).get("python_code"), str):
            return cut.partial
        raise


def code_of(answer: dict) -> str:
    """Module source from a model answer; repairs a whole-module string sent with escaped newlines."""
    code = answer["python_code"]
    if not isinstance(code, str):
        raise ValueError("python_code must be a string")
    if "\n" not in code and "\\n" in code:
        code = code.encode("utf-8").decode("unicode_escape")
    return code


WITNESS_ISSUE = re.compile(r"witness", re.I)
# An issue quoting one of the harness size limits (variables, rows, JSON values) as a
# limit, not as a coefficient such as a big-M of 100000.
_LIMITS = r"\b(?:" + "|".join(f"{limit:,}|{limit}" for limit in (MAX_VARIABLES, MAX_CONSTRAINTS, MAX_DATA_VALUES)) + r")\b"
SIZE_ISSUE = re.compile(_LIMITS + r"(?:\W+\w+)??\W+(?:variables?|rows?|constraints?|JSON|limit)"
                        r"|(?:exceed\w*|limit)\W+(?:\w+\W+){0,3}?" + _LIMITS, re.I)


def downgrade_harness_issues(answer: dict) -> dict:
    """Review issues that the harness checks itself become notes.

    Size issues always do: the compute job measures every model, and a size failure is measured and lowered
    to fit without a model call, while a rejection cancels that job and its repair tends to clamp profile
    values in code. A rejection whose remaining issues all concern the planted witness becomes an approval:
    the harness checks every witness exactly on every generated instance, and a failing witness goes to
    repair with the solver's verdict. Reviewers are told such findings never block approval.
    """
    issues = answer.get("issues")
    if answer.get("approved") is True or not isinstance(issues, list) or not issues:
        return answer
    size = [issue for issue in issues if SIZE_ISSUE.search(str(issue))]
    rest = [issue for issue in issues if not SIZE_ISSUE.search(str(issue))]
    notes = answer.get("harness_checked_notes") if isinstance(answer.get("harness_checked_notes"), list) else []
    if all(WITNESS_ISSUE.search(str(issue)) for issue in rest):
        return {**answer, "approved": True, "issues": [], "harness_checked_notes": [*notes, *map(str, issues)],
                "downgraded_issues": issues}
    if size:
        return {**answer, "issues": rest, "harness_checked_notes": [*notes, *map(str, size)], "downgraded_issues": size}
    return answer


def harness_notes(candidate: Path, limit: int = 3000) -> list[str]:
    """Reviewer observations on witness and data robustness: non-blocking, but hints for a compute repair."""
    path = candidate / "review.json"
    if not path.is_file():
        return []
    review = json.loads(path.read_text())
    notes = []
    for part in (review, review.get("primary_review"), review.get("adversarial_review")):
        if isinstance(part, dict) and isinstance(part.get("harness_checked_notes"), list):
            notes += [str(note)[:600] for note in part["harness_checked_notes"] if note]
    kept, used = [], 0
    for note in dict.fromkeys(notes):
        if used + len(note) > limit:
            break
        kept.append(note)
        used += len(note)
    return kept


FEEDBACK_SKIP = {"instances", "software", "trusted_code_sha256", "started_at", "finished_at", "host", "config_sha256",
                 "generator_sha256", "domain_validation", "source_alignment", "synthetic_data_permitted", "chunk", "size_fit",
                 "feasibility_fit", "reference_fit", "fault"}  # the fault diagnosis and a failed feasibility fit are part of the error message


def failure_feedback(result: dict, limit: int = 20000) -> str:
    """Head-first compact worker feedback: status and error first, then the checks that explain them.

    Per-instance manifests stay in results.json; cutting the serialized result from the end
    used to drop the status and error of large reports.
    """
    ordered = {key: result[key] for key in ("status", "repairable", "error") if key in result}
    for key, value in result.items():
        if key not in ordered and key not in FEEDBACK_SKIP:
            ordered[key] = value
    if isinstance(ordered.get("generation_checks"), list):
        ordered["generation_checks"] = ordered["generation_checks"][-1:]
    if isinstance(ordered.get("compute_log_tail"), str):
        ordered["compute_log_tail"] = ordered["compute_log_tail"][-3000:]
    text = json.dumps(ordered, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + " ...[feedback cut at the size limit; full record in results.json]"


def _failure_parts(failure: str) -> tuple[str, str, str]:
    """(status, error type, message) of a failure text: worker feedback JSON or an orchestrator exception."""
    text = str(failure)
    try:
        record = json.loads(text.split("\nREVIEWER NOTES")[0].split("\nINDEPENDENT build_model")[0])
        error = record.get("error")
        if isinstance(error, dict):
            return str(record.get("status", "")), str(error.get("type", "")), str(error.get("message", ""))
        return str(record.get("status", "")), "", str(error or "")
    except (ValueError, AttributeError):
        pass
    match = re.search(r'"type": "(\w+)", "message": "([^"]*)', text)
    if match:
        return "", match.group(1), match.group(2)
    kind, _, message = text.partition(": ")
    return "", kind if re.fullmatch(r"\w+", kind) else "", message if message else text


def failure_summary(failure: str, limit: int = 260) -> str:
    """One line for the attempt history shown to later repairs."""
    text = str(failure)
    if text.startswith("ValueError: Agent review rejected"):
        text, _, computed = text.partition(COMPUTE_ALSO_FAILED)
        text, _, found = text.partition(COMPUTE_FOUND)
        computed = computed or found
        try:
            review = json.loads(text.split("implementation: ", 1)[1])
            issues = review.get("issues") or []
            summary = "review rejected: " + " | ".join(
                (f"{issue.get('wrong')} ({issue.get('where')})" if isinstance(issue, dict) else str(issue))[:160]
                for issue in issues[:3])
        except (IndexError, ValueError, AttributeError):
            summary = text
        return (summary + (f"; compute: {computed}" if computed else ""))[:limit]
    _, kind, message = _failure_parts(text)
    return (f"{kind}: {message}" if kind else message)[:limit]


def lessons(history: list[dict], limit: int = 3000) -> str:
    """Earlier failures and what each repair changed, newest last, within ``limit`` characters."""
    lines = [f"- attempt {item['attempt'] + 1}: {item['summary']}" + (f"; repair: {item['repair']}" if item.get("repair") else "")
             for item in history]
    while lines and sum(len(line) + 1 for line in lines) > limit:
        lines.pop(0)
    return "\n".join(lines)


def normal_url(url) -> str:
    """Scheme-, query- and trailing-slash-insensitive URL key for citation checks."""
    if not isinstance(url, str) or not url.strip():
        return ""
    parts = urllib.parse.urlsplit(url.strip())
    host = parts.netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    return host + parts.path.rstrip("/")


def _parse_settings(items: list[str]) -> dict:
    values = {}
    for item in items:
        name, separator, raw = item.partition("=")
        if not separator or not name:
            raise ValueError(f"Use --set name=value, not {item!r}")
        try:
            values[name] = json.loads(raw)
        except json.JSONDecodeError:
            values[name] = raw
    return values


def _provider_record(args, parser) -> dict:
    """The provider a run with these arguments would use, without its key: where it comes from and its public
    settings. An invalid or missing provider stops the command with the reason, which names no secret."""
    config = json.loads(args.config.read_text()) if args.config.is_file() else {}
    source = providers.provider_source(args.credentials)
    try:
        provider = providers.resolve_provider(args.credentials, args.model or config.get("model") or "")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    record = {"source": "environment variables" if source == providers.FROM_ENVIRONMENT else str(source),
              **providers.public_provider("default", provider), "web_search": bool(provider.get("search_endpoint"))}
    record.pop("id")
    if args.model:
        record["model"] = args.model
    return record


def main() -> None:
    netcache.install()  # one resolver wait per host instead of one per model call or source fetch
    if len(sys.argv) > 1 and sys.argv[1] in DELEGATED:
        import importlib
        importlib.import_module(f".{'labels' if sys.argv[1] == 'label' else sys.argv[1]}", __package__).main(sys.argv[2:])
        return
    parser = argparse.ArgumentParser(description=__doc__, epilog="Also: " + ", ".join(sorted(DELEGATED)) + " (each has --help)")
    parser.add_argument("action", choices=["run", "generate", "flow", "status", "serve", "provider"],
                        help="provider: show the model provider a run would use, without its key or a model call")
    parser.add_argument("--config", type=Path, default=ROOT / "configs/default.json")
    parser.add_argument("--credentials", type=Path, help=machine.CREDENTIALS_HELP)
    parser.add_argument("--review-credentials", type=Path, help="Separate provider for review and crosscheck calls")
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--generator", type=Path, help="For generate: reuse an audited generator; no API call")
    parser.add_argument("--model", help="Override API model")
    parser.add_argument("--problem-file", type=Path, help="JSON task description for any new MILP problem family")
    parser.add_argument("--description", help="Custom optimization problem, instance name, or paper description")
    parser.add_argument("--source-url", action="append", default=[], help="Public paper or instance URL; may be repeated")
    parser.add_argument("--miplib-instance", help="Discover a MIPLIB instance and its source references")
    parser.add_argument("--data-requirements", help="Requested synthetic data, sizes, distributions, and variations")
    parser.add_argument("--review-feedback-file", type=Path, help="External semantic review feedback for a full run or resume")
    parser.add_argument("--resume-from", type=Path, help="Reuse specification and implementation from a prior API run; start new review and compute")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                        help="generate: change a declared parameter within its validated range")
    parser.add_argument("--seeds", help="Comma-separated seeds; generate accepts up to 512 (8 per array task)")
    parser.add_argument("--solve-every", type=int, help="generate: solve every Nth instance per task; others get structural and MPS checks")
    parser.add_argument("--crosscheck", choices=["off", "report", "gate"], help="Independent build_model comparison (default gate)")
    parser.add_argument("--usefulness-policy", choices=["report", "require_nontrivial"], help="Treatment of trivial instances (default report)")
    parser.add_argument("--feasibility-policy", choices=["certified", "allow_unverified"],
                        help="certified (default): every instance needs a checked witness or a checked solver incumbent, so "
                             "--solve-every skips only witnessed instances; allow_unverified also skips unwitnessed ones")
    parser.add_argument("--publish", choices=["auto", "off"], default="auto",
                        help="auto (default for run): after acceptance, publish the generator as a library entry with its "
                             "data rules, typeset formulation, defaults search, scale, size formula, reference and page "
                             "(publish/); off: stop at acceptance")
    parser.add_argument("--witness-policy", choices=["prefer", "require"],
                        help="prefer (default): a failing planted witness first goes to repair; if repairs cannot fix it, "
                             "instances certified by a checked solver incumbent are accepted and flagged witness_invalid. "
                             "require: a failing witness always rejects the candidate")
    parser.add_argument("--solve-time-limit", type=float, help="generate: per-instance solver time limit in seconds (difficulty tiers are relative to it)")
    solvers.add_arguments(parser)
    compute.add_arguments(parser)
    parser.add_argument("--sandbox", choices=["unshare", "none"], help="Isolation for generated code (default unshare)")
    parser.add_argument("--wait-timeout", type=int, default=3600)
    parser.add_argument("--json", action="store_true", help="Machine-readable output for flow/status")
    parser.add_argument("--port", type=int, default=8765, help="Local web dashboard port for serve")
    parser.add_argument("--web-dir", type=Path, help="Override the built dashboard directory for serve")
    args = parser.parse_args()
    if args.action == "serve":
        from .server import serve
        serve(port=args.port, web_dir=args.web_dir or ROOT / "web/dist/local", root=ROOT, credentials=args.credentials)
        return
    if args.action == "flow":
        print(json.dumps(flow.definition(), indent=2) if args.json else flow.describe())
        return
    if args.action == "provider":
        record = _provider_record(args, parser)
        print(json.dumps(record, indent=2) if args.json else "\n".join(f"{key:<18} {value}" for key, value in record.items()))
        return
    if not args.run_dir:
        parser.error(f"{args.action} requires --run-dir")
    if args.action == "status":
        try:
            status = flow.snapshot(args.run_dir.resolve())
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(json.dumps(status, indent=2) if args.json else flow.format_snapshot(status))
        return
    if args.action == "generate" and not args.generator:
        parser.error("generate requires --generator")
    SANDBOX_MASKS[:] = [path.resolve() for path in (args.credentials, args.review_credentials) if path]
    config = json.loads(args.config.read_text())
    if args.review_feedback_file:
        feedback = args.review_feedback_file.read_text().strip()
        if args.action != "run" or not feedback or len(feedback) > 16000:
            parser.error("Review feedback requires action run and 1–16000 characters")
        config["review_feedback"] = feedback
    if args.problem_file or args.description or args.miplib_instance or args.source_url or args.data_requirements:
        task = json.loads(args.problem_file.read_text()) if args.problem_file else {}
        if args.description:
            task["description"] = args.description
        if args.miplib_instance:
            task["miplib_instance"] = args.miplib_instance
            task.setdefault("description", f"Generate new instances of MIPLIB {args.miplib_instance} using its source model.")
        if args.source_url:
            task["source_urls"] = args.source_url
            task.setdefault("description", "Recover the optimization problem from the provided source documents and generate new instances.")
        if args.data_requirements:
            task["data_requirements"] = args.data_requirements
        config["problem"] = task
    try:
        overrides = _parse_settings(args.set)
    except ValueError as exc:
        parser.error(str(exc))
    if overrides and args.action != "generate":
        parser.error("--set changes parameters of an accepted generator; use it with generate")
    if overrides:
        config.setdefault("problem", {}).setdefault("parameters", {}).update(overrides)
    if "problem" not in config and config.get("instance") not in (None, "custom"):
        # A MIPLIB or other identifier as instance starts source discovery like any described problem.
        identifier = config["instance"]
        config["problem"] = {"description": f"Generate new instances of optimization problem {identifier}.",
                             "miplib_instance": identifier, "parameters": config.get("profile", {})}
    if "problem" not in config and config.get("instance") is None:
        parser.error("Name the problem with --problem-file, --description, --miplib-instance or --source-url, or "
                     "use a configuration that holds one (for generate, the accepted run's config.json)")
    try:
        config["problem"] = validate_problem(config.get("problem"))
    except ValueError as exc:
        parser.error(str(exc))
    config.update(instance="custom", family="custom_milp", profile=config["problem"]["parameters"])
    # The collection the generator joins: its models are MILPs (the default), QPs with a quadratic objective, or SDPs.
    collection = config.setdefault("collection", "milp")
    if collection not in COLLECTIONS:
        parser.error("collection must be one of " + ", ".join(COLLECTIONS))
    generic_prompts.use_collection(collection)
    if form_of(collection) in ("qp", "sdp"):
        # COPT verifies QPs (its barrier solves them in a fraction of SCIP's time) and BRISK SDPs, unless a solver is
        # named; COPT stays selectable for SDPs as a cross-check.
        config["solver"] = {**(config.get("solver") or {}), "name": (config.get("solver") or {}).get("name")
                            or ("brisk" if collection == "sdp" else "copt")}
        # The objective check solves relaxations of the model's file with SCIP in both directions: a quadratic objective
        # is not constant, and SCIP's relaxation of a QPS epigraph can fail in its LP solver.
        config["objective_check"] = "off"
        # Validation records how hard the instances are for COPT but does not require them to be hard: a QP or SDP whose
        # benchmark instance separates solvers is often easy for COPT's barrier, and growing it until COPT needs a second
        # outgrew the 120 s build limit. The defaults search sizes the published defaults.
        config["usefulness"] = {**(config.get("usefulness") or {}), "policy": "report"}
    if collection == "sdp":
        # An SDP's model is plain data: no PySCIPOpt names to hold declared families, no solution functions for an
        # independent checker of the problem, and no SCIP solves of its file (the objective check, the feasibility fit),
        # whatever a configuration made for MILPs sets.
        config.update(family_check="off", problem_check="off", feasibility_fit="off", objective_check="off")
    configured_repairs = config.get("max_repairs", 4)
    if type(configured_repairs) is not int or configured_repairs < 0:
        parser.error("max_repairs must be a nonnegative integer")
    witness_repair_limit = config.get("witness_repairs", 1)
    if type(witness_repair_limit) is not int or witness_repair_limit < 0:
        parser.error("witness_repairs must be a nonnegative integer")
    repeat_hint = config.get("repeat_hint", "on")
    if repeat_hint not in ("on", "off"):
        parser.error("repeat_hint must be on or off")
    # "code": the implementation and repair calls reason before answering; unset means "code" when the provider has a
    # thinking option and "off" otherwise.
    thinking = config.get("thinking")
    if thinking not in (None, "off", "code"):
        parser.error("thinking must be off or code")
    family_check = config.get("family_check", "on")
    if family_check not in ("on", "off"):
        parser.error("family_check must be on or off")
    # "on": the discovery call picks problem-class skills, which the specification, implementation and repair calls read.
    skill_mode = config.get("skills", "on")
    if skill_mode not in ("on", "off"):
        parser.error("skills must be on or off")
    # "optlib" is the workflow ("stratum", its earlier name, reads as it). Baselines for benchmarks: "direct" (one call
    # writes the generator from the task) and "self_debug" (the same, then repairs that see only the harness output).
    # "evaluate" validates the code of an earlier run once, with independent build_model versions written from the task
    # alone.
    agent = config.get("agent", "optlib")
    agent = "optlib" if agent == "stratum" else agent
    if agent not in AGENTS:
        parser.error("agent must be one of " + ", ".join(AGENTS))
    if agent == "evaluate":
        target = config.get("evaluate") if isinstance(config.get("evaluate"), dict) else {}
        if not (Path(str(target.get("code", ""))).is_file() and Path(str(target.get("run", ""))).is_dir()):
            parser.error("agent evaluate needs evaluate.code (a generator file) and evaluate.run (its run directory)")
    if config.get("feasibility_fit", "on") not in ("on", "off"):
        parser.error("feasibility_fit must be on or off")
    config.pop("families", None)  # read from the specification below
    if args.model:
        config["model"] = args.model
    try:
        compute.apply_arguments(config, args)  # machine profile, then --compute-backend / --max-cpus
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    for option, key in ((args.crosscheck, "crosscheck"), (args.sandbox, "sandbox")):
        if option:
            config[key] = option
    if args.action in {"run", "generate"}:
        try:
            compute.preflight(config)  # no scheduler, a login node or no sandbox: stop before any model call
        except RuntimeError as exc:
            parser.error(str(exc))
    if args.usefulness_policy:
        config["usefulness"] = {**config.get("usefulness", {}), "policy": args.usefulness_policy}
    if args.feasibility_policy:
        config["feasibility"] = {**config.get("feasibility", {}), "policy": args.feasibility_policy}
    if args.witness_policy:
        config["feasibility"] = {**config.get("feasibility", {}), "witness": args.witness_policy}
    try:
        solvers.apply_arguments(config, args)
    except ValueError as exc:
        parser.error(str(exc))
    if args.solve_time_limit is not None:
        if args.action != "generate" or not 0 < args.solve_time_limit <= 600:
            parser.error("--solve-time-limit is a positive number of seconds (at most 600) for generate")
        config["solve_time_limit"] = args.solve_time_limit
    if args.solve_every:
        if args.action != "generate" or args.solve_every < 1:
            parser.error("--solve-every is a positive integer for generate")
        config["solve_policy"] = {"every": args.solve_every}
    if args.seeds:
        try:
            config["seeds"] = [int(seed) for seed in args.seeds.split(",") if seed.strip()]
        except ValueError:
            parser.error("--seeds must be comma-separated integers")
    if agent != "optlib" and (args.action != "run" or args.resume_from):
        parser.error(f"agent {agent} needs a new run of a custom problem")
    seeds = config.get("seeds", [0])
    if (not isinstance(seeds, list) or not seeds or len(seeds) != len(set(seeds))
            or len(seeds) > (MAX_BATCH_SEEDS if args.action == "generate" else SEEDS_PER_JOB)):
        parser.error(f"Use 1–{SEEDS_PER_JOB} distinct seeds ({MAX_BATCH_SEEDS} for generate batches)")
    array_size = None
    if len(seeds) > SEEDS_PER_JOB:
        config["chunks"] = [seeds[index:index + SEEDS_PER_JOB] for index in range(0, len(seeds), SEEDS_PER_JOB)]
        array_size = len(config["chunks"])
    config.setdefault("crosscheck", "gate")
    # A new generator must have an objective that ranks solutions; reused generators are only generated from.
    # A quadratic objective is not constant; the check solves LP relaxations in both directions.
    config.setdefault("objective_check", "gate" if args.action == "run" and collection == "milp" else "off")
    # A new generator's default size is moved toward the original instance's; reused generators keep theirs.
    config.setdefault("reference_fit", "auto" if args.action == "run" and agent == "optlib" else "off")
    # resources.cpus > 1 lets the worker solve that many seeds, and the independent crosscheck versions, at
    # once (each solve stays single-threaded); the shipped configurations use 2.
    cpus = compute.resources(config)["cpus"]
    compute.set_resources(config, cpus=cpus, memory=f"{2 + 2 * cpus}G",
                          time=compute.time_budget(min(len(seeds), SEEDS_PER_JOB), config.get("solve_time_limit", 60), extra_solves=6,
                                                   extra_seconds=generic_worker.REFERENCE_FIT_SECONDS))
    system_prompt = generic_prompts.SYSTEM
    run = args.run_dir.resolve()
    run.mkdir(parents=True, exist_ok=True)
    if (run / "config.json").exists():
        parser.error("Use a fresh run directory so prior artifacts cannot be overwritten")
    write_json(run / "config.json", config)
    write_json(run / "problem.json", config["problem"])
    if config.get("review_feedback"):
        write_json(run / "review_feedback.json", {"origin": "operator_provided", "feedback": config["review_feedback"]})
    event(run, "start", instance="custom", action=args.action)

    def model_client():
        nonlocal thinking
        client = Client(args.credentials, config.get("model") or "", run / "agent_trace")
        supported = getattr(client, "supports_thinking", False)
        if thinking == "code" and not supported:
            raise ValueError("thinking is code, but the provider has no thinking option")
        thinking = config["thinking"] = thinking or ("code" if supported else "off")
        if args.model:
            client.model = args.model
        # JSON provider files can select a model independently of the family
        # defaults. Record the model actually used, with CLI overrides last.
        config["model"] = getattr(client, "model", config.get("model"))
        write_json(run / "config.json", config)
        return client

    def reviewer(client):
        if not args.review_credentials:
            return client
        other = Client(args.review_credentials, config.get("model") or "", run / "agent_trace")
        config["review_model"] = getattr(other, "model", None)
        write_json(run / "config.json", config)
        return other

    def adopt_reference(origin: Path):
        record_path = origin / "reference.json"
        if not record_path.is_file():
            return
        record = publicize.restored(origin, "reference.json")  # a library entry's file path, where this machine has it
        if record.get("status") == "retrieved" and record.get("path") and Path(record["path"]).is_file():
            target = run / "reference" / Path(record["path"]).name
            target.parent.mkdir(exist_ok=True)
            shutil.copy2(record["path"], target)
            record["path"] = str(target)
            config["reference"] = {"name": record["instance"], "path": str(target)}
        if (origin / "config.json").is_file():
            scale_memory(config, (json.loads((origin / "config.json").read_text()).get("reference") or {}).get("dimensions"))
        write_json(run / "reference.json", record)

    def fetch_reference() -> None:
        """Download the task's MIPLIB instance for the fidelity report and record its size."""
        if not config["problem"].get("miplib_instance"):
            return
        record = reference.fetch(config["problem"]["miplib_instance"], run)
        event(run, "fetch_reference", instance=record["instance"], status=record["status"])
        if record["status"] == "retrieved":
            config["reference"] = {"name": record["instance"], "path": record["path"]}
            try:
                # Tells the model how large the original is; tiny defaults give trivial instances.
                config["reference"]["dimensions"] = mps.dimensions(Path(record["path"]))
            except (OSError, EOFError, ValueError, IndexError) as exc:
                config["reference"]["dimensions_error"] = f"{type(exc).__name__}: {exc}"[:300]
            try:
                # Its numbers, for data distributions fitted where the sources state no generation rule; an original
                # past the limit is never read into memory.
                nonzeros = (config["reference"].get("dimensions") or {}).get("nonzeros") or 0
                if nonzeros > features.STATISTICS_MAX_NONZEROS:
                    raise ValueError(f"MPS file exceeds {features.STATISTICS_MAX_NONZEROS} nonzeros")
                write_json(run / "reference_statistics.json",
                           features.coefficient_statistics(mps.read_mps(
                               Path(record["path"]), max_nonzeros=features.STATISTICS_MAX_NONZEROS)))
            except (OSError, EOFError, ValueError, IndexError, KeyError) as exc:
                event(run, "reference_statistics", status="not_available", error=f"{type(exc).__name__}: {exc}"[:300])
            scale_memory(config, config["reference"].get("dimensions"))

    def start_without_agent() -> tuple[str, dict]:
        """Code and specification of a baseline or evaluation run: no discovery, specification, skills or evidence."""
        (run / "evidence").mkdir(exist_ok=True)
        write_json(run / "evidence/index.json", [])
        write_json(run / "source_registry.json", {"sources": []})
        fixed = config["problem"]["parameters"]
        if agent == "evaluate":
            origin = Path(config["evaluate"]["run"]).resolve()
            event(run, "evaluate_generator", generator=str(Path(config["evaluate"]["code"]).resolve()), origin=str(origin))
            adopt_reference(origin)
            schema = adopt_schema(origin, {}, fixed)
            code = Path(config["evaluate"]["code"]).read_text()
            specification = {"parameter_schema": schema}
        else:
            fetch_reference()
            event(run, "agent_implementation")
            answer = call_compact(client, "02_direct", system_prompt, generic_prompts.direct_prompt(
                config["problem"], (config.get("reference") or {}).get("dimensions")), thinking=thinking == "code")
            code = code_of(answer)
            specification = {"parameter_schema": answer.get("parameter_schema") or []}
            schema = adopt_schema(None, specification, fixed)
        config["profile"] = parameters.base_profile(schema, fixed)
        config["validation_profiles"] = parameters.validation_profiles(schema, config["profile"])
        write_json(run / "specification.json", specification)
        return code, specification

    def adopt_schema(origin_dir: Path | None, specification: dict, defaults: dict) -> list[dict]:
        source = origin_dir / "parameter_schema.json" if origin_dir else None
        schema = (json.loads(source.read_text()) if source and source.is_file()
                  else parameters.normalize(specification.get("parameter_schema"), defaults))
        write_json(run / "parameter_schema.json", schema)
        config["parameter_schema"] = schema
        return schema

    def read_families(specification: dict, fix: bool) -> dict:
        """The declared families the compute job checks; one fix call when the specification does not declare them readably."""
        declared, problems = families.from_specification(specification)
        if declared is None and fix and client:
            try:
                answer = call_compact(client, "01_specification_families", system_prompt, generic_prompts.FAMILY_FIX
                                      + "PROBLEMS:\n- " + "\n- ".join(problems) + "\nSPECIFICATION:\n" + json.dumps(specification))
            except (RuntimeError, ValueError):
                answer = None
            if isinstance(answer, dict):
                specification = {**specification, **{key: answer[key] for key in ("variables", "constraints", "objective")
                                                     if answer.get(key)}}
                write_json(run / "specification.json", specification)
                declared, problems = families.from_specification(specification)
        if declared is None:
            event(run, "declared_families", status="unreadable", problems=problems[:8])
        else:
            config["families"] = declared
            event(run, "declared_families", status="ready", variables=len(declared["variables"]),
                  constraints=len(declared["constraints"]))
        return specification

    try:
        origin = None
        knowledge = ""  # text of the selected skills
        problem_definition = None  # the problem as the source that states it defines it (definition.FILE)
        if args.action == "generate":
            event(run, "reuse_generator", generator=str(args.generator.resolve()))
            code = args.generator.read_text()
            audit_code(code)
            origin = args.generator.resolve().parent
            if not (origin / "evidence").exists() and (origin.parent / "evidence").exists():
                origin = origin.parent
            required = [origin / "specification.json", origin / "source_registry.json", origin / "evidence"]
            if not all(p.exists() for p in required):
                raise ValueError("Reused generator must have its accepted-run specification, source registry and evidence")
            accepted = json.loads((origin / "summary.json").read_text())
            if not accepted.get("success") or accepted.get("generator_sha256") != hashlib.sha256(code.encode()).hexdigest():
                raise ValueError("Generator must match the hash of a successfully accepted run")
            plan = json.loads((origin / "specification.json").read_text())
            original_config = json.loads((origin / "config.json").read_text())
            current_task = {k: v for k, v in config["problem"].items() if k != "parameters"}
            original_task = {k: v for k, v in original_config.get("problem", {}).items() if k != "parameters"}
            if original_config.get("instance") != "custom" or current_task != original_task:
                raise ValueError("Reuse must preserve the accepted problem description and assumptions; start a full workflow for a different task")
            schema = adopt_schema(origin, plan, original_config.get("problem", {}).get("parameters", {}))
            parameters.validate_profile(schema, config["profile"])
            config["profile"] = parameters.base_profile(schema, config["profile"])
            config["validation_profiles"] = []
            adopt_reference(origin)
            if isinstance(original_config.get("families"), dict):
                config["families"] = original_config["families"]
            for optional in ("discovery.json",):
                if (origin / optional).is_file():
                    shutil.copy2(origin / optional, run / optional)
            shutil.copy2(origin / "specification.json", run / "specification.json")
            shutil.copy2(origin / "source_registry.json", run / "source_registry.json")
            copy_evidence(origin / "evidence", run / "evidence")
            write_json(run / "reuse.json", {"generator": str(args.generator.resolve()),
                                           "origin": str(origin), "no_api_calls": True, "profile": config.get("profile")})
            client = None
        elif args.resume_from:
            previous = args.resume_from.resolve()
            previous_config = json.loads((previous / "config.json").read_text())
            if previous_config.get("instance") != "custom" or previous_config.get("problem") != config.get("problem"):
                raise ValueError("Resume requires a run of the same problem")
            for name in ("source_registry.json", "specification.json"):
                shutil.copy2(previous / name, run / name)
            if (previous / definition.FILE).is_file():
                shutil.copy2(previous / definition.FILE, run / definition.FILE)
                problem_definition = json.loads((run / definition.FILE).read_text())
            copy_evidence(previous / "evidence", run / "evidence")
            if (previous / "discovery.json").is_file():
                shutil.copy2(previous / "discovery.json", run / "discovery.json")
            if skill_mode == "on" and (previous / "skills.json").is_file():
                shutil.copy2(previous / "skills.json", run / "skills.json")
                knowledge = skills.block(json.loads((run / "skills.json").read_text()).get("selected") or [])
            (run / "upstream_agent_trace").mkdir()
            for name in ("01_specification", "02_implementation"):
                for suffix in ("request", "response"):
                    trace = previous / "agent_trace" / f"{name}.{suffix}.json"
                    if not trace.is_file():
                        trace = previous / "upstream_agent_trace" / trace.name
                    if trace.is_file():
                        shutil.copy2(trace, run / "upstream_agent_trace" / trace.name)
            plan = json.loads((run / "specification.json").read_text())
            schema = adopt_schema(previous, plan, config["problem"]["parameters"])
            config["profile"] = parameters.base_profile(schema, config["problem"]["parameters"])
            config["validation_profiles"] = parameters.validation_profiles(schema, config["profile"])
            adopt_reference(previous)
            if family_check == "on":
                plan = read_families(plan, fix=False)
            code, resumed_code_path = resume_implementation(previous)
            (run / "upstream_agent_trace/resumed_generator.py").write_text(code)
            client = model_client()
            write_json(run / "resumed_from.json", {"run": str(previous), "implementation": str(resumed_code_path),
                                                   "reused": ["evidence", "specification", "latest implementation"]})
            event(run, "resumed_before_review", previous_run=str(previous))
        elif agent != "optlib":
            client = model_client()
            code, plan = start_without_agent()
        else:
            client = model_client()
            event(run, "source_discovery", description=config["problem"]["title"])
            research_plan = client.call("00_discovery", system_prompt,
                                        generic_prompts.discovery_prompt(config["problem"]), max_tokens=2000)
            if skill_mode == "on":
                choice = client.call("00_skills", system_prompt, generic_prompts.skills_prompt(
                    config["problem"], skills.index()), max_tokens=600)
                selected = skills.select(choice)
                write_json(run / "skills.json", {"selected": selected, **{key: choice.get(key) for key in ("problem", "skills")}}
                           if isinstance(choice, dict) else {"selected": selected})
                event(run, "skills_selected", skills=selected)
                knowledge = skills.block(selected)
            event(run, "fetch_evidence")
            # The model provider's own web search, when its API has one, under the connection's key.
            web = client.web_search if getattr(client, "can_search", False) else None
            records = discovery.collect(config["problem"], research_plan, run, web=web)
            context = discovery.context(records)
            fetch_reference()
            if config.get("definition", DEFINITION_DEFAULT) == "on":
                # The problem is defined from the source that states it before any model; a MIPLIB instance page
                # is a reference only. Without such a source the run ends: no problem is invented.
                event(run, "problem_definition")
                found, answer, calls = [], {}, 0
                imitating = config.get("imitation", "off")
                # "always": an earlier run found that no retrieved source defines the problem (its reason in
                # imitation_reason), so its instance's structure defines it without another definition call.
                imitated = imitating == "always" and bool((config.get("reference") or {}).get("path"))
                if imitated:
                    found = ["the instance's structure defines the problem (imitation always)"]
                    answer = {"ready": False, "missing": config.get("imitation_reason") or ""}
                unreachable = []  # the searches and addresses of follow-ups that retrieved nothing new
                for round_ in range(0 if imitated else DEFINITION_ROUNDS):
                    texts = definition.sources(records)
                    asked = generic_prompts.definition_prompt(config["problem"], context) + (
                        generic_prompts.DEFINITION_UNREACHABLE.format(searched="; ".join(unreachable)[:1500])
                        if unreachable else "")
                    feedback, best, chased = "", None, False
                    for _ in range(DEFINITION_TRIES):
                        answer = call_compact(client, "01_definition" + (f"_{calls}" if calls else ""),
                                              system_prompt, asked + feedback, max_tokens=8000)
                        answer = definition.settle(definition.attribute(answer, texts), texts, config["problem"])
                        calls += 1
                        found = definition.problems(answer, texts, config["problem"])
                        if not found or (isinstance(answer, dict) and answer.get("ready") is False):
                            break  # defined, or these sources do not define it: asking again changes nothing
                        if round_ + 1 < DEFINITION_ROUNDS and definition.unretrieved_source(answer, texts):
                            chased = True
                            break  # a source it found and names is retrieved before anything else is asked
                        if isinstance(answer, dict) and answer.get("ready") is True:
                            best = answer
                        # Each call starts afresh: the feedback carries the definition it corrects.
                        kept = definition.standing(best, texts, config["problem"]) if best else []
                        feedback = generic_prompts.DEFINITION_MISMATCH.format(problems="; ".join(found)[:3000]) + (
                            generic_prompts.DEFINITION_KEPT.format(kept=", ".join(kept)) if kept else "") + (
                            generic_prompts.DEFINITION_PREVIOUS.format(previous=json.dumps(best, ensure_ascii=False))
                            if best else "")
                    if found and best is not None and not (isinstance(answer, dict)
                                                           and isinstance(answer.get("ready"), bool)):
                        # An answer that is no definition at all leaves the last definition given.
                        answer = best
                        found = definition.problems(answer, texts, config["problem"])
                    if found and not chased and isinstance(answer, dict) and answer.get("ready") is True:
                        # A generation rule the sources do not bear out is left out; the problem stays defined.
                        trimmed = definition.without_failing_rules(answer, texts, config["problem"])
                        if trimmed is not answer:
                            left_out = len(answer.get("generation") or []) - len(trimmed.get("generation") or [])
                            if left_out:
                                event(run, "generation_rules_left_out", count=left_out)
                            answer = trimmed
                            found = definition.problems(answer, texts, config["problem"])
                    # A definition by the task's own description, or one whose parts the task supplies, stands only
                    # once the searches for a document that states the whole problem have found nothing more.
                    by_task = isinstance(answer, dict) and (answer.get("source") == "task"
                                                            or bool(answer.get("task_supplied")))
                    wanted = (definition.follow_up(answer, texts) if (found or by_task) and round_ + 1 < DEFINITION_ROUNDS
                              else None)
                    if not wanted:
                        break
                    # The searches and URLs the answer asks for: a second discovery round keeping the evidence.
                    extended = discovery.extend(config["problem"], wanted, run, records, web=web)
                    event(run, "source_followup", queries=wanted["queries"], candidate_urls=wanted["candidate_urls"],
                          retrieved=len(extended) - len(records))
                    if len(extended) == len(records):
                        # Nothing new: the next round is told so and searches for an alternative.
                        unreachable += [*wanted["candidate_urls"], *(f"query {query!r}" for query in wanted["queries"])]
                        continue
                    records = extended
                    context = discovery.context(records)
                if found and imitating in ("on", "always") and (config.get("reference") or {}).get("path"):
                    # No retrieved source defines the problem: the original instance's structure does, and the
                    # entry imitates that instance (level Imitation).
                    event(run, "problem_undefined", reason="; ".join(found)[:600])
                    write_json(run / "problem_definition.undefined.json", answer if isinstance(answer, dict) else {})
                    missing = (answer.get("missing") if isinstance(answer, dict) and answer.get("ready") is False
                               else None) or ("" if imitated else "; ".join(found))
                    try:
                        if ((config["reference"].get("dimensions") or {}).get("nonzeros") or 0) > mps.DEFAULT_MAX_NONZEROS:
                            raise ValueError(f"MPS file exceeds {mps.DEFAULT_MAX_NONZEROS} nonzeros")
                        structure = imitation.structure(mps.read_mps(Path(config["reference"]["path"])))
                    except (OSError, EOFError, ValueError) as exc:
                        structure = None  # an original too large to read stays undefined
                        found = found + [f"the original instance cannot be read for its structure: {exc}"[:300]]
                    if structure is not None:
                        answer, found = imitation.definition(config["problem"], config["reference"], structure,
                                                             str(missing)[:600]), []
                        event(run, "problem_imitated", variable_groups=len(structure["variable_groups"]),
                              row_groups=len(structure["row_groups"]), sizes=structure["sizes"])
                write_json(run / definition.FILE, answer if isinstance(answer, dict) else {})
                if found:
                    event(run, "problem_undefined", reason="; ".join(found)[:600])
                    raise RuntimeError("No retrieved source defines the problem: " + "; ".join(found)[:1500])
                problem_definition = answer
            event(run, "agent_specification", agent="OPTLIB agent", model=config["model"])
            statistics = (json.loads((run / "reference_statistics.json").read_text())
                          if (run / "reference_statistics.json").is_file() else None)
            analysis = generic_prompts.analysis_prompt(config["problem"], context, (config.get("reference") or {}).get("dimensions"),
                                                       families=family_check == "on", knowledge=knowledge,
                                                       statistics=statistics, defined=definition.block(problem_definition))
            # Only the keys the prompt asks for: anything else (a module written in advance, notes on commands the
            # model tried) never reaches the later calls.
            plan = specification_keys(call_compact(client, "01_specification", system_prompt, analysis, max_tokens=9000))
            write_json(run / "specification.json", plan)
            if plan.get("ready") is not True and config["problem"].get("allow_synthetic_data", True):
                # Permitted synthetic data and inferred model details cover what the sources lack: one more call.
                missing = json.dumps(plan.get("missing_requirements") or plan.get("limitations") or [], ensure_ascii=False)
                plan = specification_keys(call_compact(client, "01_specification_constructed", system_prompt,
                                                       generic_prompts.CONSTRUCT_SPEC + missing[:3000] + "\n\n" + analysis,
                                                       max_tokens=9000))
                write_json(run / "specification.json", plan)
            if plan.get("ready") is not True:
                raise ValueError("Task specification is not ready: " + json.dumps(plan.get("missing_requirements", plan.get("limitations", []))))
            for key in ("variables", "objective", "constraints", "data_recipe"):
                # An empty constraint list is a problem with only variable bounds (a box-constrained QP, a QUBO).
                if not plan.get(key) and not (key == "constraints" and plan.get(key) == []):
                    raise ValueError(f"Task specification is missing {key}")
            allowed_sources = {normal_url(r.get(k)) for r in records for k in ("url", "resolved_url")} - {""}
            for link in plan.get("evidence_links", []):
                url = link.get("url") if isinstance(link, dict) else link
                if normal_url(url) not in allowed_sources:
                    raise ValueError(f"Specification cites a source that was not actually retrieved: {url}")
            schema = adopt_schema(None, plan, config["problem"]["parameters"])
            config["profile"] = parameters.base_profile(schema, config["problem"]["parameters"])
            config["validation_profiles"] = parameters.validation_profiles(schema, config["profile"])
            if family_check == "on":
                plan = read_families(plan, fix=True)
            event(run, "agent_implementation")
            coding = generic_prompts.coding_prompt(plan, context, config["problem"], families="families" in config,
                                                   knowledge=knowledge, defined=definition.block(problem_definition))
            implementation = call_compact(client, "02_implementation", system_prompt, coding, thinking=thinking == "code")
            code = code_of(implementation)
        write_json(run / "config.json", config)
        records = json.loads((run / "evidence/index.json").read_text())
        # Reused compact bundles may retain citations without full source snapshots.
        available = [record for record in records if record.get("snapshot_included") is not False and Path(record.get("text_path", "")).is_file()]
        context = discovery.context(available)
        if isinstance(problem_definition, dict) and problem_definition.get("deterministic") is True:
            # The sources fix every datum from the sizes: instances of one size are the same, whatever the seed.
            config["deterministic"] = True
        if imitation.is_imitation(problem_definition):
            # The original instance's structure defines the problem: each generated default instance is compared with
            # it, and no independent checker of solutions has a statement of the problem to check them against.
            config["imitation_target"] = problem_definition["profile"]
            config["problem_check"] = "off"
        max_repairs = configured_repairs if client and agent in ("optlib", "self_debug") else 0
        review_client = reviewer(client) if client else None
        crosscheck_mode = config.get("crosscheck", "off") if client else "off"
        # The independent checker of the problem's solutions runs where independent versions do, unless set apart.
        problem_mode = config.get("problem_check", crosscheck_mode) if client and agent == "optlib" else "off"
        problem_mode = problem_mode if problem_mode in ("gate", "report") else "off"
        if client:
            config["problem_check"] = problem_mode
            write_json(run / "config.json", config)
        if agent != "optlib":
            # Baselines are not checked by independent versions while they run; an evaluation records them.
            crosscheck_mode = config["crosscheck"] = "report" if agent == "evaluate" else "off"
            if agent == "evaluate":
                config["objective_check"] = "report"
            write_json(run / "config.json", config)
        frozen_builder = None
        # why build_model is frozen: "infeasible", "approved" by the review, or "adjudicated" (upheld by a crosscheck
        # adjudication)
        frozen_reason = None
        # Best valid candidate kept while repairs try to improve it: rank 1 passed everything except its planted
        # witness or a variable link; rank 2 lost an adjudication.
        fallback = None
        unlinked_repair = None  # the attempt whose unlinked variables a repair is fixing
        objective_answers: dict[str, dict] = {}  # per measured objective property: whether the task's problem has it
        witness_repair, witness_repairs = None, 0  # the latest candidate kept while a repair fixes its witness; how many
        history: list[dict] = []  # each failed attempt: its failure summary and what its repair changed

        def keep(rank: int, index: int, directory: Path, result: dict, accepted_code: str, reason: str) -> None:
            nonlocal fallback
            if fallback is None or rank < fallback["rank"]:
                fallback = {"rank": rank, "attempt": index, "directory": directory, "result": result,
                            "code": accepted_code, "reason": reason}

        def accept_fallback(context: str) -> bool:
            if fallback is None:
                return False
            accept(fallback["attempt"], fallback["directory"], fallback["result"], fallback["code"],
                   note=f"{context}; attempt {fallback['attempt']} is accepted: {fallback['reason']}")
            return True

        def refit(index: int, candidate: Path, candidate_config: dict, fit: dict, role: str = "size"):
            """Move the defaults to the profile the worker measured to work, and validate the same candidate again
            there: no model call and no new attempt. ``size``: smaller size defaults after a size-limit failure, in
            ``resized``; ``difficulty``: one difficulty default at which every instance has a solution, in
            ``loosened``; ``reference``: size defaults scaled to about the original instance's size, in ``rescaled``.
            Returns (directory, config, result), or None."""
            fixed = (config.get("problem") or {}).get("parameters") or {}
            schema, applied, rejected = parameters.adjust_defaults(
                config["parameter_schema"], fit.get("profile"), fixed, roles=("difficulty",) if role == "difficulty" else ("size",),
                lower_only=role == "size", widen=role == "reference")
            event(run, "parameter_defaults", attempt=index, applied=applied, rejected=rejected,
                  source={"size": "measured", "difficulty": "feasibility_fit", "reference": "reference_fit"}[role],
                  **{"size": {"factor": fit.get("factor")}, "difficulty": {"previous": fit.get("previous")},
                     "reference": {"widened": fit.get("outside_range") or []}}[role])
            if not applied:
                return None
            config["parameter_schema"], config["profile"] = schema, parameters.base_profile(schema, fixed)
            config["validation_profiles"] = parameters.validation_profiles(schema, config["profile"])
            write_json(run / "parameter_schema.json", schema)
            write_json(run / "config.json", config)
            directory = candidate / {"size": "resized", "difficulty": "loosened", "reference": "rescaled"}[role]
            directory.mkdir(exist_ok=True)
            for name in ("generator.py", "review.json", "specification.json", "source_registry.json"):
                if (candidate / name).is_file():
                    shutil.copy2(candidate / name, directory / name)
            resized_config = {**config, "crosscheck": candidate_config.get("crosscheck", config.get("crosscheck")),
                              "problem_check": candidate_config.get("problem_check", config.get("problem_check"))}
            write_json(directory / "config.json", resized_config)
            event(run, "compute_validation", attempt=index)
            return directory, resized_config, submit_and_wait(directory, resized_config, directory / "generator.py",
                                                              args.wait_timeout)

        def rescale(index: int, candidate: Path, candidate_config: dict, fit: dict, result: dict):
            """Validate the candidate again with its size defaults scaled to about the original instance's size.

            Returns (directory, config, result) when that validation passes, or when the candidate had failed at its
            own defaults anyway; otherwise None, with the defaults restored and the attempt recorded on ``result``.
            """
            previous = (config["parameter_schema"], config["profile"], config.get("validation_profiles"))
            rescaled = refit(index, candidate, candidate_config, fit, role="reference")
            if rescaled is None:
                return None
            change = (f"The specified defaults gave {fit['default_variables']} variables and {fit['default_constraints']} "
                      f"constraints against {fit['reference_variables']} and {fit['reference_constraints']} in the original "
                      f"instance; the harness moved the size defaults to {json.dumps(fit['profile'])}, which give "
                      f"{fit['variables']} variables and {fit['constraints']} constraints, and validated the same "
                      "generator again with them."
                      + (f" The declared ranges of {', '.join(fit['outside_range'])} were widened to include them."
                         if fit.get("outside_range") else ""))
            if rescaled[2].get("success") or not result.get("success"):
                rescaled[2]["parameter_change"] = change
                rescaled[2]["reference_fit"] = fit
                return rescaled
            config["parameter_schema"], config["profile"], config["validation_profiles"] = previous
            write_json(run / "parameter_schema.json", previous[0])
            write_json(run / "config.json", config)
            error = rescaled[2].get("error")
            fit["revalidation"] = {"status": rescaled[2].get("status"),
                                   "error": (error.get("type") if isinstance(error, dict) else error)}
            event(run, "parameter_defaults_restored", attempt=index, status=rescaled[2].get("status"))
            return None

        witness_policy = (config.get("feasibility") or {}).get("witness", "prefer")

        def accept(index: int, accepted: Path, result: dict, accepted_code: str, note: str | None = None) -> None:
            shutil.copy2(accepted / "generator.py", run / "generator.py")
            if (accepted / "problem_checker.py").is_file():
                shutil.copy2(accepted / "problem_checker.py", run / "problem_checker.py")
            result["accepted_attempt"] = index
            result["generator_sha256"] = hashlib.sha256(accepted_code.encode()).hexdigest()
            result["synthetic_data"] = None
            result["synthetic_data_permitted"] = config["problem"]["allow_synthetic_data"]
            result["source_instance"] = "custom"
            if result.get("parameter_change"):
                note = result["parameter_change"] + (" " + note if note else "")
            if note:
                result["acceptance_note"] = note
            write_json(run / "summary.json", result)
            if (accepted / "review.json").is_file():
                shutil.copy2(accepted / "review.json", run / "review.json")
            elif args.action == "generate" and (origin / "review.json").is_file():
                shutil.copy2(origin / "review.json", run / "review.json")
            recipe = next((ast.get_docstring(node) for node in ast.parse(accepted_code).body
                           if isinstance(node, ast.FunctionDef) and node.name == "generate_data"), None)
            write_json(run / "final_recipe.json", {"problem": config["problem"], "specification": plan,
                       "parameter_schema": config.get("parameter_schema"),
                       "generator_sha256": result["generator_sha256"], "validation": result.get("validation"),
                       "implementation_recipe": recipe, "source_of_truth": "generator.py and per-instance data.json",
                       "note": "Specification is the initial plan; accepted code, its docstrings and review record final implementation details.",
                       "reuse_command": f"python run.py generate --config {run / 'config.json'} --generator {run / 'generator.py'} --run-dir NEW_RUN_DIRECTORY"})
            event(run, "complete", accepted_attempt=index, job_id=result["job_id"])
            if client and agent == "optlib" and args.action == "run" and args.publish == "auto":
                options = ["--wait-timeout", str(args.wait_timeout)] + (
                    ["--review-credentials", str(args.review_credentials)] if args.review_credentials else [])
                publish.Publisher(run, config, client, credentials=args.credentials, submit=submit_and_wait, event=event,
                                  timeout=args.wait_timeout, options=options).publish()

        def restored(source: str, attempt: int) -> str:
            """A data-recipe repair keeps the frozen build_model: changes to it are put back, at no model call."""
            if frozen_builder is None:
                return source
            try:
                changed = codeparts.frozen_changes(frozen_builder, source)
                fixed = codeparts.restore(frozen_builder, source) if changed else source
            except (SyntaxError, ValueError):
                return source  # unparsable code goes to the static fix first
            if changed:
                event(run, "frozen_model_restored", attempt=attempt, changed=changed[:20])
            return fixed

        def static_fixed(source: str, attempt: int) -> str:
            """Fix static-audit failures in place; they do not consume a compute attempt or a repair.

            Declared parameters that change nothing, and declared families no created name matches, are asked to be
            fixed too, but do not stop the attempt: after the last fix the audit leaves them to the review and the
            compute job.
            """
            strict = bool(client and args.action == "run" and agent == "optlib")
            schema = config.get("parameter_schema") if strict else None
            declared = config.get("families") if client else None
            for trial in range(3):
                try:
                    audit_code(source, schema=schema if trial < 2 else None, families=declared if trial < 2 else None,
                               data_fields=strict and trial < 2, solution=problem_mode != "off")
                    departures = definition.conformance(source, problem_definition, solution=problem_mode != "off") \
                        if problem_definition and trial < 2 else []
                    if departures:
                        raise ValueError("The generator departs from the problem definition: " + " ".join(departures))
                    return source
                except (ValueError, SyntaxError) as exc:
                    if not (client and agent == "optlib") or trial == 2:
                        raise
                    problem = f"{type(exc).__name__}: {exc}"
                    event(run, "agent_static_fix", attempt=attempt, error=problem[:500])
                    keep = (" build_model and every function and constant it uses must stay exactly as they are."
                            if frozen_builder is not None else "")
                    answer = call_compact(client, f"02_static_fix_{attempt}_{trial + 1}", system_prompt,
                                          generic_prompts.STATIC_FIX + "AUDIT ERROR: " + problem[:3000] + keep + "\n"
                                          + generic_prompts.CONTRACT + "\nCURRENT CODE:\n" + source)
                    source = code_of(answer)
            return source

        def verdict(stage: str, prompt: str, harness: bool = True) -> dict:
            """A review's verdict: approved exactly when it shows no violation (``shown_issues``); ask once more when
            the answer has neither issues nor a verdict. With ``harness``, issues the harness checks itself become
            notes; a fidelity issue may name the witness and still stands."""
            answer = call_compact(review_client, stage, system_prompt, prompt)
            if not isinstance(answer.get("issues"), list) and type(answer.get("approved")) is not bool:
                answer = review_client.call(stage + "_verdict", system_prompt, prompt + generic_prompts.MISSING_VERDICT,
                                            max_tokens=None)
            answer = shown_issues(answer)
            return downgrade_harness_issues(answer) if harness else answer

        checker_cache = {"key": None, "code": None, "ruling": ""}  # the last checker and what it was written under
        checker_rechecks = 0  # validations of an unchanged candidate with a new checker

        def problem_checker(attempt: int, candidate: Path, source: str) -> dict:
            """The independent checker of the problem's solutions, written from the task, its sources, DATA_FIELDS and
            SOLUTION_FIELDS (never the model), and reused while those and the ruling it was written under stay the same.
            Its settings are written for the compute job, which waits for them."""
            try:
                fields = codeparts.constant(source, "SOLUTION_FIELDS") or ""
                data_code = codeparts.data_reference(source)
                key = hashlib.sha256("\n".join((data_code, fields, checker_cache["ruling"],
                                                  definition.block(problem_definition))).encode()).hexdigest()
                code = checker_cache["code"] if key == checker_cache["key"] else None
                reused, problems = code is not None, []
                if code is None:
                    objects = bool(definition.objects_of(problem_definition))
                    prompt = generic_prompts.checker_prompt(config["problem"], data_code, fields, context,
                                                            checker_cache["ruling"], definition.block(problem_definition),
                                                            objects=objects)
                    for trial in range(2):
                        try:
                            code = code_of(call_compact(review_client, f"03_checker_{attempt}" + (f"_retry{trial}" if trial else ""),
                                                        system_prompt, prompt))
                            audit_code(code, required=CHECKER_FUNCTIONS + (("check_objects",) if objects else ()))
                            checker_cache.update(key=key, code=code)
                            break
                        except (ValueError, KeyError, SyntaxError) as exc:
                            code = None
                            problems.append(f"{type(exc).__name__}: {exc}"[:1000])
                            prompt += ("\nYOUR PREVIOUS CODE WAS REJECTED: " + f"{type(exc).__name__}: {exc}"[:2000]
                                       + "\nReturn corrected complete code.")
                if code is None:
                    settings = {"mode": "unavailable", "error": "; ".join(problems)[:2000] or "no checker was written"}
                else:
                    path = candidate / "problem_checker.py"
                    path.write_text(code)
                    settings = {"mode": problem_mode, "module": str(path)}
                    event(run, "problem_checker", attempt=attempt, reused=reused)
            except Exception as exc:  # the job waits for these settings; any failure leaves the check unavailable
                settings = {"mode": "unavailable", "error": f"{type(exc).__name__}: {exc}"[:2000]}
            write_json(candidate / PROBLEM_CHECKER, settings)
            return settings

        def checker_shortfall(found: dict) -> str:
            """Why the independent checker could not test the candidate fully ("" when it could): it failed to run,
            or it built no solution of the problem, so no solution was tried in the model."""
            if found.get("status") in ("checker_failed", "unavailable"):
                return "it failed to run: " + str(found.get("error"))[:1500]
            if found.get("status") == "agree" and (found.get("distinct_solutions") or 0) < 2:
                return ("its random_solutions built fewer than two different solutions of the problem, so the model was "
                        "barely tested; build several different feasible solutions with constructive heuristics from the "
                        "problem's definition")
            return ""

        def adjudicate_problem(index: int, candidate: Path, found: dict, source: str) -> dict | None:
            """The reviewer decides from the task and its sources whether the candidate or the checker misreads the
            problem, on the concrete solution they disagree on. None when the call fails."""
            path = Path(str(found.get("module", "")))
            if not path.is_file():
                return None
            event(run, "problem_check_adjudication", attempt=index)
            try:
                ruling = call_compact(review_client, f"03_problem_adjudication_{index}", system_prompt,
                                      generic_prompts.problem_adjudication_prompt(config["problem"], context, source,
                                                                                  path.read_text()[:12000],
                                                                                  found.get("finding") or {},
                                                                                  definition.block(problem_definition)))
            except (RuntimeError, ValueError, KeyError, SyntaxError):
                return None
            if not isinstance(ruling, dict) or type(ruling.get("candidate_must_change")) is not bool:
                return None
            write_json(candidate / "problem_adjudication.json", ruling)
            event(run, "problem_check_adjudicated", attempt=index, must_change=ruling["candidate_must_change"])
            return ruling

        def independent_version(base_prompt: str, attempt: int, index: int, candidate: Path) -> tuple[str | None, list[str]]:
            """One independently written build_model; its author gets one chance to fix a static-audit error."""
            prompt, problems = base_prompt, []
            name = f"03_crosscheck_{attempt}" + (f"_v{index + 1}" if index else "")
            for trial in range(2):
                try:
                    independent = code_of(call_compact(review_client, name + (f"_retry{trial}" if trial else ""),
                                                       system_prompt, prompt))
                    audit_code(independent, required=("build_model",))
                    path = candidate / ("independent_build_model.py" if index == 0 else f"independent_build_model_{index + 1}.py")
                    path.write_text(independent)
                    return str(path), problems
                except (ValueError, KeyError, SyntaxError) as exc:
                    problems.append(f"{type(exc).__name__}: {exc}"[:1000])
                    prompt += "\nYOUR PREVIOUS CODE WAS REJECTED: " + f"{type(exc).__name__}: {exc}"[:2000] + "\nReturn corrected complete code."
                except RuntimeError as exc:
                    problems.append(f"{type(exc).__name__}: {exc}"[:1000])
                    break
            return None, problems

        def adjudicate(index: int, candidate: Path, result: dict, source: str) -> dict | None:
            """The reviewer decides from the task and its sources which side of a crosscheck disagreement is right.

            The adjudication sees the task, its sources, the data recipe and the models, never the specification. When
            the candidate must change, its corrections amend the plan, which the repair, the reviews and later
            independent versions read. None when no independent version can be shown or the call fails."""
            check = result.get("crosscheck") or {}
            versions = []
            for entry in check.get("independents") or []:
                path = candidate / Path(str(entry.get("module", ""))).name
                if entry.get("status") != "failed" and path.is_file():
                    versions.append({"basis": "task and its sources" if entry.get("basis") == "task" else "specification",
                                     "objective": entry.get("objective"), "status": entry.get("status"),
                                     "code": path.read_text()[:9000]})
            if not versions:
                return None
            event(run, "crosscheck_adjudication", attempt=index)
            try:
                ruling = call_compact(review_client, f"03_adjudication_{index}", system_prompt,
                                      generic_prompts.adjudication_prompt(
                                          config["problem"], context, codeparts.extract(source, "build_model"),
                                          codeparts.data_reference(source), check.get("candidate") or {}, versions))
            except (RuntimeError, ValueError, KeyError, SyntaxError):
                return None
            if not isinstance(ruling, dict):
                return None
            differences = [item for item in ruling.get("differences") or [] if isinstance(item, dict)]
            must = ruling.get("candidate_must_change")
            if type(must) is not bool:
                must = any(item.get("supported") == "independent" for item in differences)
            ruling = {**ruling, "differences": differences, "candidate_must_change": must}
            write_json(candidate / "adjudication.json", ruling)
            event(run, "crosscheck_adjudicated", attempt=index, must_change=must, differences=len(differences))
            amendments = [str(item) for item in ruling.get("corrections") or [] if str(item).strip()]
            if must and amendments and isinstance(plan, dict):
                plan.setdefault("amendments", []).extend(amendments)
                plan["amendments_note"] = ("Corrections from crosscheck adjudication against the task and its sources; "
                                           "they supersede the specification where they conflict.")
                write_json(run / "specification.json", plan)
            return ruling

        approved = None  # {"code", "review", "attempt"}: a model the review approved; its verdict holds while it is unchanged
        recipe_passed = None  # the last code whose generate_data the data-recipe review found to follow the specification
        fidelity_passed = None  # the last code the fidelity review approved
        started = 0  # attempts started so far

        def room() -> bool:
            return started <= max_repairs

        def validate(attempt: int, source: str) -> dict:
            """Static checks, reviews, independent versions and the compute job of one candidate."""
            nonlocal recipe_passed, fidelity_passed
            candidate = run / f"attempt_{attempt}"
            candidate.mkdir()
            candidate_config = dict(config)
            write_json(candidate / "config.json", candidate_config)
            write_json(candidate / "specification.json", plan)
            if (run / "source_registry.json").exists():
                shutil.copy2(run / "source_registry.json", candidate / "source_registry.json")
            generator = candidate / "generator.py"
            generator.write_text(source)
            outcome = {"attempt": attempt, "directory": candidate, "validated": candidate, "config": candidate_config,
                       "code": source, "result": None, "computed": False, "review": None, "error": None}
            try:
                event(run, "static_validation", attempt=attempt)
                source = restored(source, attempt)
                source = static_fixed(source, attempt)
                generator.write_text(source)
                outcome["code"] = source
                if frozen_builder is not None and codeparts.frozen_changes(frozen_builder, source):
                    source = restored(source, attempt)  # a static fix touched the frozen model
                    audit_code(source)
                    generator.write_text(source)
                    outcome["code"] = source
                    changed = codeparts.frozen_changes(frozen_builder, source)
                    if changed:
                        raise ValueError("A data-recipe repair must not change build_model or what it uses; changed: "
                                         + ", ".join(changed))
                # The compute job, the reviews and the independent versions all start now: the job's queue wait
                # and solves overlap the model calls, and the worker waits for the independent versions only at
                # its crosscheck step. A rejected review, or any error here, stops the job.
                pool = concurrent.futures.ThreadPoolExecutor(max_workers=8)
                computing = None
                try:
                    crosscheck_jobs, published, primary, fidelity, checking = [], None, None, None, None
                    reused = bool(client) and approved is not None and not codeparts.frozen_changes(approved["code"], source)
                    # The model review's verdict holds while the model is unchanged, but the data recipe is reviewed
                    # again whenever generate_data changed: a repair must not trade the specified data for easier data.
                    recipe = (pool.submit(verdict, f"03_recipe_{attempt}",
                                          generic_prompts.recipe_prompt(source, plan, config["problem"],
                                                                        definition.block(problem_definition)), False)
                              if client and agent == "optlib" and (
                                  recipe_passed is None or codeparts.frozen_changes(recipe_passed, source, "generate_data"))
                              else None)
                    if reused:
                        # The approved model is unchanged, so the code review's verdict stands. The fidelity review
                        # runs again when generate_data changed: derived bounds hold over the data's ranges, and the
                        # data follow the definition's generation rules.
                        event(run, "review_reused", attempt=attempt, approved_attempt=approved["attempt"])
                        if agent == "optlib" and (fidelity_passed is None
                                                   or codeparts.frozen_changes(fidelity_passed, source, "generate_data")):
                            fidelity = pool.submit(verdict, f"03_fidelity_{attempt}", generic_prompts.fidelity_prompt(
                                source, config["problem"], context, definition.block(problem_definition)), False)
                    elif client and agent == "optlib":
                        event(run, "agent_review", attempt=attempt)
                        # One code review, in the adversarial stance: it looks for a solution the code admits and the
                        # problem forbids, or the reverse.
                        review_prompt = generic_prompts.review_prompt(source, plan, config["problem"], context, adversarial=True,
                                                                      defined=definition.block(problem_definition))
                        if config.get("review_feedback"):
                            review_prompt = ("HISTORICAL OPERATOR FEEDBACK: the current candidate may already fix these points. "
                                             "Verify each against current executable code; do not repeat an obsolete verdict.\n"
                                             + config["review_feedback"] + "\n\n" + review_prompt)
                        primary = pool.submit(verdict, f"03_review_{attempt}", review_prompt)
                        # The fidelity review reads the task, its sources and the code, never the specification,
                        # and decides last: is the model built the problem the task names?
                        fidelity = pool.submit(verdict, f"03_fidelity_{attempt}", generic_prompts.fidelity_prompt(
                            source, config["problem"], context, definition.block(problem_definition)), False)
                    if crosscheck_mode != "off":
                        event(run, "agent_crosscheck", attempt=attempt)
                        data_code = codeparts.data_reference(source)
                        # Two independent versions by default in gate mode and in evaluations: one faulty independent
                        # author must not decide alone (see generic_worker._crosscheck).
                        count = max(1, min(int(config.get("crosscheck_independents",
                                                          2 if crosscheck_mode == "gate" or agent == "evaluate" else 1)), 3))
                        bases = crosscheck_bases(agent, count)
                        # An evaluation judges code from any arm, so its independent versions see only the task. During
                        # a run, one version reads the task and its sources instead of the specification, so a
                        # specification that misreads the task cannot mislead every independent author.
                        defined = definition.block(problem_definition)
                        base_prompts = {"specification": generic_prompts.crosscheck_prompt(plan, config["problem"], data_code,
                                                                                           defined=defined),
                                        "task": generic_prompts.crosscheck_prompt(
                                            None, config["problem"], data_code, "" if agent == "evaluate" else context,
                                            defined=defined)}
                        crosscheck_jobs = [pool.submit(independent_version, base_prompts[basis], attempt, index, candidate)
                                           for index, basis in enumerate(bases)]
                        candidate_config["crosscheck"] = {"mode": crosscheck_mode, "pending": CROSSCHECK_MODULES}
                        write_json(candidate / "config.json", candidate_config)

                        def publish() -> dict:
                            modules, written, problems = [], [], []
                            for job, basis in zip(crosscheck_jobs, bases):
                                path, issues = job.result()
                                problems += issues
                                if path:
                                    modules.append(path)
                                    written.append(basis)
                            settings = ({"mode": crosscheck_mode, "modules": modules, "bases": written} if modules
                                        else {"mode": "unavailable", "error": "; ".join(problems)[:2000]})
                            write_json(candidate / CROSSCHECK_MODULES, settings)
                            return settings

                        published = pool.submit(publish)
                    if problem_mode != "off":
                        checking = pool.submit(problem_checker, attempt, candidate, source)
                        candidate_config["problem_check"] = {"mode": problem_mode, "pending": PROBLEM_CHECKER}
                        write_json(candidate / "config.json", candidate_config)
                    event(run, "compute_validation", attempt=attempt)
                    # The job starts with the settings as they stand; the resolved crosscheck reaches it on disk.
                    computing = pool.submit(submit_and_wait, candidate, dict(candidate_config), generator, args.wait_timeout,
                                            **({"array_size": array_size} if array_size else {}))
                    if client and agent == "optlib":
                        if reused:
                            review = {**approved["review"], "reused_from_attempt": approved["attempt"]}
                        else:
                            review = primary.result()
                        if fidelity is not None and review.get("approved") is True:
                            checked = fidelity.result()
                            review = {**review, "approved": checked.get("approved") is True,
                                      "fidelity_review": checked, "issues": checked.get("issues", [])}
                            if checked.get("approved") is True:
                                fidelity_passed = source
                        write_json(candidate / "review.json", review)
                        outcome["review"] = review
                        if review.get("approved") is not True:
                            rejection = "Agent review rejected implementation: " + json.dumps(review, ensure_ascii=False)
                            if computing.done() and not computing.exception():
                                # The job finished first; its outcome is extra feedback for the repair.
                                finished = computing.result()
                                if not finished.get("success"):
                                    rejection += COMPUTE_ALSO_FAILED + failure_summary(failure_feedback(finished), 600)
                                elif material_unlinked(finished):
                                    rejection += COMPUTE_FOUND + describe_unlinked(finished["unlinked_variables"])
                            raise ValueError(rejection)
                        if recipe is not None:
                            followed = recipe.result()
                            write_json(candidate / "recipe_review.json", followed)
                            if followed.get("approved") is not True:
                                raise ValueError(RECIPE_REJECTED + json.dumps(
                                    {key: followed.get(key) for key in ("issues", "steps")}, ensure_ascii=False)[:8000])
                            recipe_passed = source
                    if published is not None:
                        # Later jobs of this attempt (difficulty calibration) read the resolved settings.
                        candidate_config["crosscheck"] = published.result()
                        write_json(candidate / "config.json", candidate_config)
                    if checking is not None:
                        # So do the revalidations at moved defaults: they test the same checker.
                        candidate_config["problem_check"] = checking.result()
                        write_json(candidate / "config.json", candidate_config)
                    outcome["computed"] = True
                    result = computing.result()
                except BaseException:
                    if computing is not None and not computing.done():
                        compute.request_cancel(candidate)
                        concurrent.futures.wait([computing], timeout=120)
                    raise
                finally:
                    # A rejected candidate does not wait for its independent versions or adversarial review.
                    pool.shutdown(wait=False, cancel_futures=True)
                fit = result.get("size_fit") or {}
                loosen = result.get("feasibility_fit") or {}
                if args.action == "run" and agent == "optlib" and not result["success"] and fit.get("status") == "fits":
                    resized = refit(attempt, candidate, candidate_config, fit)
                    if resized is not None:
                        outcome["validated"], outcome["config"], result = resized
                elif (args.action == "run" and agent == "optlib" and not result["success"]
                      and loosen.get("status") == "fits"):
                    loosened = refit(attempt, candidate, candidate_config, loosen, role="difficulty")
                    if loosened is not None:
                        outcome["validated"], outcome["config"], result = loosened
                        name = loosen.get("parameter")
                        result["parameter_change"] = (
                            f"Instances at the specified default {name}={loosen.get('previous')} were infeasible; "
                            f"the harness measured that {name}={loosen['profile'].get(name)} gives every seed a solution "
                            "and validated the same generator again with that default.")
                scale = result.get("reference_fit") or {}
                if args.action == "run" and agent == "optlib" and scale.get("status") == "fits":
                    rescaled = rescale(attempt, candidate, candidate_config, scale, result)
                    if rescaled is not None:
                        outcome["validated"], outcome["config"], result = rescaled
                outcome["result"] = result
            except (ValueError, SyntaxError, KeyError) as exc:
                outcome["error"] = f"{type(exc).__name__}: {exc}"
            return outcome

        def failure_kind(outcome: dict) -> str:
            """What a failed candidate got wrong, coarsely: the next step depends on whether it is the model."""
            if str(outcome["error"]).startswith("ValueError: Agent review rejected"):
                return "review"
            if str(outcome["error"]).startswith("ValueError: " + RECIPE_REJECTED):
                return "recipe"
            result = outcome["result"]
            if result is None:
                return "static"
            error = result.get("error") if isinstance(result.get("error"), dict) else {}
            kind = error.get("type")
            if kind == "InvalidFeasibilityWitness":
                return "model_fault" if (result.get("fault") or {}).get("side") == "model" else "witness"
            if SIZE_LIMIT_FAILURE.search(str(error.get("message", ""))):
                return "size"
            return {"CrosscheckDisagreement": "crosscheck", "UnlinkedVariables": "unlinked", "TrivialInstances": "trivial",
                    "SizeFloorAboveOriginal": "size_floor", "ImitationMismatch": "imitation",
                    "FamilyMismatch": "families", "ConstantObjective": "objective", "TrivialSolution": "objective",
                    "ProblemCheckFailure": "problem",
                    "ValidationProfileFailure": "infeasible", "InfeasibleInstance": "infeasible"}.get(kind, "construction")

        def objective_belongs(flag: str, measured: str) -> bool:
            """Whether the problem the task names has the objective property the harness measured (a feasibility
            problem's constant objective, say); asked once per run and property."""
            if flag not in objective_answers:
                answer = review_client.call(f"03_objective_{flag}", system_prompt,
                                            generic_prompts.objective_question(config["problem"], flag, measured),
                                            max_tokens=2000)
                objective_answers[flag] = answer if isinstance(answer, dict) else {}
                event(run, "objective_question", property=flag, allowed=objective_answers[flag].get("allowed") is True)
            return objective_answers[flag].get("allowed") is True

        def decide(outcome: dict) -> dict | None:
            """Accept a candidate that passed (returns None), or record why it failed and what the next step may change."""
            nonlocal unlinked_repair, witness_repair, witness_repairs
            index, candidate, source = outcome["attempt"], outcome["directory"], outcome["code"]
            failure, result = outcome["error"], outcome["result"]
            data_only = False
            ruling = adjudication = None
            adjudicating = client and agent == "optlib" and args.action == "run"
            crosscheck = (result or {}).get("crosscheck") or {}
            if failure is None:
                validated = outcome["validated"]
                warning = result.get("witness_warning") if result["success"] else None
                unlinked = material_unlinked(result)
                check = result.get("objective_check") if result["success"] else None
                flag = check.get("status") if isinstance(check, dict) and check.get("status") in OBJECTIVE_NOTES else None
                if adjudicating and room() and result.get("success") and task_dissent(result):
                    # The version written from the specification agrees, the one written from the task does not: the
                    # specification may misread the task. An adjudication decides before anything else builds on it.
                    ruling = adjudicate(index, candidate, result, source)
                    if ruling is not None and not ruling["candidate_must_change"]:
                        result["adjudication"] = {"candidate_must_change": False, "differences": len(ruling["differences"]),
                                                  "file": "adjudication.json"}
                if ruling is not None and ruling["candidate_must_change"]:
                    keep(2, index, validated, result, source,
                         "it matches the independent version written from the specification, but the version written from "
                         "the task differs and an adjudication found the task supports that version on some point")
                    result = {"success": False, "status": "crosscheck_failed", "repairable": True,
                              "error": {"type": "CrosscheckDisagreement", "message": (
                                  "The candidate matches the independent version written from the specification, but the "
                                  "version written from the task and its sources gives a different optimum, and an "
                                  "adjudication found that the task supports that version on at least one point: "
                                  + json.dumps({key: crosscheck.get(key) for key in ("data_profile", "candidate", "independents")}))}}
                elif (warning and client and agent == "optlib" and room() and witness_policy == "prefer"
                        and witness_repairs < witness_repair_limit):
                    witness_repair, witness_repairs = index, witness_repairs + 1
                    # Witness first: keep this candidate as the fallback and give the repair a chance to fix the
                    # construction; a failing witness can also reveal a modeling error.
                    keep(1, index, validated, result, source,
                         "every instance is certified by a checked solver incumbent although its planted witness is "
                         "invalid. An invalid witness can indicate a modeling error: review the model before relying on these instances")
                    result = {"success": False, "status": "witness_invalid", "repairable": True,
                              "error": {"type": "InvalidFeasibilityWitness", "message": (
                                  f"{warning.get('instances', 1)} instance(s) are feasible by a checked solver incumbent, "
                                  "but the planted feasibility_witness violates the model. Fix the construction so the "
                                  "witness holds; if it follows the specification, check whether the model encodes a "
                                  "constraint differently from it. Details (seed " + str(warning.get("seed")) + "): "
                                  + warning["message"] + (" Also: " + describe_unlinked(unlinked) if unlinked else ""))}}
                elif (unlinked and client and agent == "optlib" and args.action == "run" and room()
                      and unlinked_repair is None):
                    # One repair to link them; this candidate stays the fallback if that repair fails.
                    unlinked_repair = index
                    keep(1, index, validated, result, source,
                         f"every check passed, but {unlinked['count']} variables with an objective coefficient appear in "
                         "no constraint, so their objective terms are constants")
                    result = {"success": False, "status": "unlinked_variables", "repairable": True,
                              "error": {"type": "UnlinkedVariables",
                                        "message": "Every check passed, but " + describe_unlinked(unlinked)}}
                elif (flag and config.get("objective_check") == "gate" and client and agent == "optlib"
                      and args.action == "run" and not objective_belongs(flag, check["message"])):
                    # The task's problem does not have this property, so the model must change: the candidate is no
                    # fallback, and the run fails when no repair removes the property.
                    measured = check["message"]
                    result = {"success": False, "status": "constant_objective" if flag == "constant" else flag,
                              "repairable": True, "error": {"type": OBJECTIVE_ERRORS[flag], "message": (
                                  "Every check passed, but " + measured[0].lower() + measured[1:] + " The problem the "
                                  "task names does not make it so: " + str(objective_answers[flag].get("reason") or "")[:600])}}
                elif (result["success"] and problem_mode == "gate" and checker_rechecks < CHECKER_RECHECKS and room()
                      and checker_shortfall(result.get("problem_check") or {})):
                    # The checker, not the candidate, fell short: the candidate stays the fallback while a new checker
                    # tests the same code.
                    keep(1, index, validated, result, source,
                         "every check passed, but the independent checker of the problem " + (
                             "built fewer than two different solutions" if result["problem_check"].get("status") == "agree"
                             else "could not run"))
                    checker_cache.update(key=None, ruling=generic_prompts.CHECKER_RULED_WRONG
                                         + checker_shortfall(result["problem_check"]))
                    return {"attempt": index, "failure": "", "terminal": None, "data_only": False, "kind": "recheck"}
                elif result["success"]:
                    notes = ([OBJECTIVE_NOTES[flag]] if flag else []) + (
                        ["Some planted witnesses violate the model; those instances are certified by checked solver "
                         "incumbents. This can indicate a modeling error."] if warning else [])
                    accept(index, validated, result, source, note=" ".join(notes) or None)
                    return None
                outcome["result"] = result
                failure = failure_feedback(result)
                notes = harness_notes(candidate)
                if notes:
                    failure += ("\nREVIEWER NOTES ON HARNESS-CHECKED ITEMS (unverified hints; the validation feedback above "
                                "is authoritative):\n- " + "\n- ".join(notes))
                independents = sorted(candidate.glob("independent_build_model*.py"))
                if result.get("status") == "crosscheck_failed" and independents:
                    if ruling is None and adjudicating and room():
                        ruling = adjudicate(index, candidate, result, source)
                    if ruling is not None:
                        adjudication = "must_change" if ruling["candidate_must_change"] else "upheld"
                        failure += adjudication_text(ruling)
                    bases = {Path(str(entry.get("module", ""))).name: entry.get("basis")
                             for entry in crosscheck.get("independents") or []}
                    failure += ("\nINDEPENDENT build_model versions (each may itself be wrong; they are not a reference to "
                                "copy" + ("" if ruling is not None else "; decide from the task and its sources which model "
                                          "is right, and change the candidate only where they support the independent "
                                          "reading") + "):")
                    for path in independents:
                        basis = {"task": "the task and its sources", "specification": "the specification"}.get(
                            bases.get(path.name), "")
                        failure += (f"\n--- {path.name}" + (f", written from {basis}" if basis else "") + " ---\n"
                                    + path.read_text()[:9000])
                found = result.get("problem_check") or {}
                if result.get("status") == "problem_check_failed" and found.get("status") == "disagree" and adjudicating:
                    ruled = adjudicate_problem(index, candidate, found, source)
                    if ruled is not None and not ruled["candidate_must_change"]:
                        # The checker misread the problem: a new one, written under this ruling, tests the same code.
                        checker_cache.update(key=None, ruling=generic_prompts.CHECKER_RULED_WRONG + json.dumps(
                            {key: ruled.get(key) for key in ("reason", "corrections")}, ensure_ascii=False)[:3000])
                        write_json(candidate / "failure.json", {"error": failure, "adjudication": "checker_wrong"})
                        return {"attempt": index, "failure": failure, "terminal": None, "data_only": False,
                                "kind": "recheck"}
                    if ruled is not None:
                        failure = (generic_prompts.PROBLEM_REPAIR + failure + "\nADJUDICATION (from the task and its "
                                   "sources; follow it):\n" + json.dumps({key: ruled.get(key) for key in
                                                                         ("reason", "corrections")}, ensure_ascii=False)[:6000])
                if result.get("repairable") == "data_only" and client:
                    data_only = True
                elif result.get("repairable") in (False, "data_only"):
                    write_json(candidate / "failure.json", {"error": failure, "repairable": False})
                    event(run, "validation_failed", attempt=index, failure_file=str((candidate / "failure.json").relative_to(run)))
                    terminal = ("The compute job failed before running the generated code (environment setup or the harness "
                                "self-test); no model repair was attempted. Inspect results.json."
                                if result.get("status") == "infrastructure_failure" else
                                "Generated instances are trivial for the solver under the require_nontrivial policy. Calibrate "
                                "a larger profile with `python -m instance_factory calibrate`. Inspect results.json."
                                if result.get("status") == "not_useful" else
                                "Compute result is inconclusive or infeasible; automatic model-changing repair is disabled. "
                                "Inspect results.json.")
                    return {"attempt": index, "failure": failure, "kind": "terminal", "terminal": terminal,
                            "data_only": False}
            write_json(candidate / "failure.json", {"error": failure, "repair_scope": "data_only" if data_only else "full"})
            event(run, "validation_failed", attempt=index, failure_file=str((candidate / "failure.json").relative_to(run)))
            error = result.get("error") if outcome["computed"] and isinstance(result, dict) else None
            # The worker's exact error: equal keys mean a repair left the failure as it was.
            key = " ".join(f"{error.get('type')}: {error.get('message')}".split())[:2000] if isinstance(error, dict) else None
            history.append({"attempt": index, "summary": failure_summary(failure), "key": key})
            # A model the adjudication upheld stays frozen: only the data recipe and DATA_FIELDS may change.
            return {"attempt": index, "failure": failure, "terminal": None, "data_only": data_only,
                    "kind": "crosscheck_upheld" if adjudication == "upheld" else failure_kind(outcome),
                    "adjudication": adjudication}

        candidate_code = code
        built_on = None  # the attempt the current candidate was built from
        while True:
            try:
                outcome = validate(started, candidate_code)
            except (RuntimeError, OSError) as exc:
                # The scheduler, the file system or a review call failed: a kept candidate still stands.
                if accept_fallback(f"Attempt {started} could not be validated ({type(exc).__name__})"):
                    return
                raise
            started += 1
            recorded = decide(outcome)
            if recorded is None:
                return
            if (witness_repair is not None and built_on == witness_repair and witness_repairs >= witness_repair_limit
                    and accept_fallback("The repair of the planted witness failed")):
                return
            if (unlinked_repair is not None and built_on == unlinked_repair and fallback is not None
                    and fallback["attempt"] == unlinked_repair
                    and accept_fallback("The repair of variables that appear in no constraint failed")):
                return
            if recorded["terminal"] is not None:
                if accept_fallback("A later repair failed without a further repair path"):
                    return
                raise RuntimeError(recorded["terminal"])
            if not client or started > max_repairs:
                if accept_fallback("Repairs could not improve on an earlier candidate"):
                    return
                raise RuntimeError(f"Validation failed after {started} attempts. See {run / f'attempt_{started - 1}'}")
            source, failure, kind = outcome["code"], recorded["failure"], recorded["kind"]
            built_on = outcome["attempt"]
            if kind == "recheck":
                checker_rechecks += 1
                if (outcome["review"] or {}).get("approved") is True:
                    approved = {"code": source, "review": outcome["review"], "attempt": outcome["attempt"]}
                event(run, "problem_recheck", attempt=started)
                candidate_code = source
                continue
            if agent == "self_debug":
                # The baseline repairs from the harness output alone: no review, history, frozen model or hints.
                event(run, "agent_repair", attempt=started)
                answer = call_compact(client, f"04_debug_{started}", system_prompt, generic_prompts.debug_prompt(
                    config["problem"], source, str(failure), config.get("parameter_schema") or []), thinking=thinking == "code")
                candidate_code = code_of(answer)
                if isinstance(answer.get("parameter_schema"), list) and answer["parameter_schema"]:
                    # Like any author, the baseline may change its own parameters and defaults.
                    fixed = config["problem"]["parameters"]
                    schema = adopt_schema(None, {"parameter_schema": answer["parameter_schema"]}, fixed)
                    config["profile"] = parameters.base_profile(schema, fixed)
                    config["validation_profiles"] = parameters.validation_profiles(schema, config["profile"])
                    write_json(run / "config.json", config)
                continue
            # The model the review approved is frozen for data-side failures; a failure that points at the model
            # lifts the freeze, so the next candidate may change build_model and is reviewed again.
            review_passed = (outcome["review"] or {}).get("approved") is True
            if kind in MODEL_SIDE:
                if frozen_builder is not None:
                    event(run, "frozen_model_released", attempt=started)
                frozen_builder = frozen_reason = approved = None
            else:
                if review_passed and (approved is None or codeparts.frozen_changes(approved["code"], source)):
                    approved = {"code": source, "review": outcome["review"], "attempt": outcome["attempt"]}
                if recorded["data_only"] and frozen_builder is None:
                    frozen_builder, frozen_reason = source, "trivial" if kind == "trivial" else "infeasible"
                elif recorded.get("adjudication") == "upheld" and frozen_builder is None:
                    frozen_builder, frozen_reason = source, "adjudicated"
                elif review_passed and frozen_builder is None and kind == "witness":
                    # A construction error may sit in either part, so only a failing planted solution freezes the model.
                    frozen_builder, frozen_reason = source, "approved"
            try:
                event(run, "agent_repair", attempt=started)
                fixed = (config.get("problem") or {}).get("parameters") or {}
                sizes = (parameters.size_summary(config.get("parameter_schema") or [], fixed)
                         if SIZE_LIMIT_FAILURE.search(str(failure)) else "")
                preamble = (generic_prompts.CROSSCHECK_REPAIR if recorded.get("adjudication") == "must_change"
                            else generic_prompts.ADJUDICATED_MODEL if frozen_builder is not None and recorded.get("adjudication") == "upheld"
                            else generic_prompts.DETERMINISTIC_TRIVIAL if kind == "trivial" and config.get("deterministic")
                            else generic_prompts.CONTINUOUS_TRIVIAL if kind == "trivial" and form_of(collection) in ("qp", "sdp")
                            else generic_prompts.TRIVIAL_REPAIR if frozen_builder is not None and kind == "trivial"
                            else generic_prompts.DATA_REPAIR if frozen_builder is not None and frozen_reason == "infeasible"
                            else generic_prompts.APPROVED_MODEL if frozen_builder is not None and frozen_reason == "approved"
                            else generic_prompts.FROZEN_MODEL if frozen_builder is not None else "")
                earlier = [item for item in history if item["attempt"] != built_on]
                current = next((item for item in history if item["attempt"] == built_on), {})
                repeated = [item for item in earlier if current.get("key") and item.get("key") == current["key"]
                            ] if repeat_hint == "on" else []
                asked = (
                    preamble
                    + "Repair this implementation using concrete validation feedback. Return JSON with python_code "
                    "(COMPLETE module) and fixes. Preserve source formulation and data contract.\n" + generic_prompts.CONTRACT
                    + (generic_prompts.FAMILY_NAMING if "families" in config else "")
                    + "\nTASK:\n" + json.dumps(config["problem"]) + definition.block(problem_definition)
                    + "\nSPECIFICATION:\n" + json.dumps(plan) + knowledge
                    + (generic_prompts.SIZE_REPAIR + sizes if sizes else "")
                    + (generic_prompts.SIZE_FLOOR_REPAIR + json.dumps(config.get("parameter_schema") or [])
                       if kind == "size_floor" else "")
                    + (generic_prompts.SPEC_CONFLICT if kind in ("review", "imitation") else "")
                    + ("\nOPERATOR FEEDBACK (retain fixes already present):\n" + config["review_feedback"] if config.get("review_feedback") else "")
                    + generic_prompts.history_block(lessons(earlier))
                    + (generic_prompts.repeated_block(repeated) if repeated else "")
                    + "\nCURRENT CODE:\n" + source + "\nVALIDATION FEEDBACK:\n" + str(failure))
                repaired = call_compact(client, f"04_repair_{started}", system_prompt, asked, thinking=thinking == "code")
                if not (isinstance(repaired, dict) and isinstance(repaired.get("python_code"), str)):
                    # An answer without a module (one that asks for data the sources lack) is asked once more.
                    why = (repaired.get("reason") or repaired.get("needed_input") or "") if isinstance(repaired, dict) else ""
                    event(run, "repair_without_code", attempt=started)
                    repaired = call_compact(client, f"04_repair_{started}_code", system_prompt,
                                            asked + generic_prompts.NO_CODE_REPAIR.format(reason=str(why)[:600]),
                                            thinking=thinking == "code")
                fixes = repaired.get("fixes") if isinstance(repaired, dict) else None
                entry = next((item for item in reversed(history) if item["attempt"] == built_on), None)
                if entry is not None and fixes:
                    entry["repair"] = ("; ".join(map(str, fixes)) if isinstance(fixes, list) else str(fixes))[:300]
                resized = False
                if (kind in ("trivial", "size_floor") and isinstance(repaired, dict)
                        and isinstance(repaired.get("data_recipe"), list) and repaired["data_recipe"]):
                    # When the recipe itself makes easy or oversized data, the repair amends it, and the code is held to
                    # the amended recipe from now on.
                    plan["data_recipe"] = repaired["data_recipe"]
                    plan.setdefault("amendments", []).append({"attempt": started, "reason": kind,
                                                              "data_recipe": repaired["data_recipe"]})
                    write_json(run / "specification.json", plan)
                    recipe_passed = None
                    event(run, "data_recipe_amended", attempt=started, reason=kind)
                if kind in ("review", "imitation") and isinstance(repaired, dict):
                    # A review can show that the specification itself contradicts the task, the definition or a source,
                    # and the structure check that it builds other groups than the original instance has; the code
                    # cannot follow both, so the specification gives way and the reviews read the corrected one.
                    changes = repaired.get("specification_changes")
                    changes = dict(changes) if isinstance(changes, dict) else {}
                    if isinstance(repaired.get("data_recipe"), list) and repaired["data_recipe"]:
                        changes.setdefault("data_recipe", repaired["data_recipe"])
                    changed = {key: value for key, value in changes.items() if key in SPEC_CHANGEABLE and value}
                    for key in ("variables", "parameter_schema"):
                        if not isinstance(changed.get(key, []), list):
                            changed.pop(key)  # these keys hold lists
                    if changed.get("parameter_schema"):
                        # A quantity the reviews require as a parameter (a horizon the code fixes) is declared, and the
                        # profiles follow, so the static checks pass the code that reads it.
                        try:
                            schema = parameters.normalize(changed["parameter_schema"], fixed)
                        except ValueError:
                            schema = None  # an unreadable list leaves the parameters as they are
                    if changed.get("parameter_schema") and schema:
                        schema = adopt_schema(None, {"parameter_schema": changed["parameter_schema"]}, fixed)
                        changed["parameter_schema"] = schema
                        config["profile"] = parameters.base_profile(schema, fixed)
                        config["validation_profiles"] = parameters.validation_profiles(schema, config["profile"])
                        write_json(run / "config.json", config)
                        event(run, "parameter_schema_changed", attempt=started, parameters=[item["name"] for item in schema])
                    elif "parameter_schema" in changed:
                        changed.pop("parameter_schema")
                    if changed:
                        plan.update(changed)
                        plan.setdefault("amendments", []).append({"attempt": started, "reason": "source_conflict",
                                                                  **changed})
                        write_json(run / "specification.json", plan)
                        if "data_recipe" in changed:
                            recipe_passed = None
                            event(run, "data_recipe_amended", attempt=started, reason="source_conflict")
                        model_keys = sorted(set(changed) - {"data_recipe", "parameter_schema"})
                        if model_keys:
                            event(run, "specification_amended", attempt=started, keys=model_keys)
                            if family_check == "on" and {"variables", "constraints", "objective"} & set(model_keys):
                                plan = read_families(plan, fix=False)
                if (kind == "size_floor" and isinstance(repaired, dict) and isinstance(repaired.get("parameter_schema"), list)
                        and repaired["parameter_schema"]):
                    # Sizes that cannot reach the original's size need parameters that scale the scenario itself: the
                    # repair declares them, and the specification and the profiles follow.
                    schema = adopt_schema(None, {"parameter_schema": repaired["parameter_schema"]}, fixed)
                    plan["parameter_schema"] = schema
                    write_json(run / "specification.json", plan)
                    config["profile"] = parameters.base_profile(schema, fixed)
                    config["validation_profiles"] = parameters.validation_profiles(schema, config["profile"])
                    write_json(run / "config.json", config)
                    event(run, "parameter_schema_changed", attempt=started, parameters=[entry["name"] for entry in schema])
                # Easy instances of a family its rules fix, or of a QP or an SDP, whose difficulty is its size, grow it.
                grown = kind == "trivial" and (config.get("deterministic") or form_of(collection) in ("qp", "sdp"))
                if (sizes or grown) and isinstance(repaired, dict) and repaired.get("parameter_defaults"):
                    # A size-limit repair may only lower sizes; easy instances of a family its rules fix grow them.
                    schema, applied, rejected = parameters.adjust_defaults(
                        config["parameter_schema"], repaired["parameter_defaults"], fixed, roles=("size",),
                        lower_only=not grown, widen=bool(grown))
                    event(run, "parameter_defaults", attempt=started, applied=applied, rejected=rejected)
                    if applied:
                        # The default profile comes from the schema, so the next attempt generates models of the
                        # new sizes.
                        resized = True
                        config["parameter_schema"] = schema
                        write_json(run / "parameter_schema.json", schema)
                        config["profile"] = parameters.base_profile(schema, fixed)
                        config["validation_profiles"] = parameters.validation_profiles(schema, config["profile"])
                        write_json(run / "config.json", config)
                repaired_code = restored(code_of(repaired), started)
                if outcome["computed"] and not resized and repaired_code.strip() == source.strip():
                    # Unchanged code would fail the same deterministic compute checks; ask once more.
                    # (After a review rejection, unchanged code may still pass a fresh review.)
                    repaired = call_compact(client, f"04_repair_{started}_unchanged", system_prompt,
                        generic_prompts.UNCHANGED_REPAIR + json.dumps(repaired.get("fixes"))[:2000] + "\n"
                        + generic_prompts.CONTRACT + (generic_prompts.FAMILY_NAMING if "families" in config else "")
                        + "\nVALIDATION FEEDBACK:\n" + str(failure)[:12000]
                        + "\nCURRENT CODE:\n" + repaired_code, thinking=thinking == "code")
                    repaired_code = code_of(repaired)
                candidate_code = repaired_code
            except (RuntimeError, ValueError, KeyError) as exc:
                # The repair call itself failed (provider error, output truncated twice, no code):
                # a candidate certified by checked solver incumbents is still better than nothing.
                if accept_fallback(f"The repair call failed ({type(exc).__name__})"):
                    return
                raise
    except Exception as exc:
        event(run, "failed", error=f"{type(exc).__name__}: {exc}")
        raise


if __name__ == "__main__":
    main()
