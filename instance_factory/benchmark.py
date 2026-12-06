"""Benchmark the workflow itself across many problems, repeats and models.

  python -m instance_factory benchmark plan   --suite benchmarks/miplib-suite.json --root DIR --repeats 2
  python -m instance_factory benchmark run    --suite ... --root DIR --repeats 2 --credentials provider.json [--concurrency 4]
  python -m instance_factory benchmark report --root DIR [--runs RUN ...] [--price-in USD --price-out USD]
  python -m instance_factory benchmark run    --suite ... --root DIR --arms configs/ab-families.json --credentials provider.json

``run`` starts one ordinary ``run`` workflow per task and repeat under
``DIR/<task>/rep_<k>`` and skips runs that already exist, so an interrupted
benchmark resumes. ``report`` reads only recorded artifacts: success rates,
repairs, a failure taxonomy per attempt, tokens, compute time, and the
usefulness, fidelity and crosscheck results of accepted generators.

``--arms FILE`` compares workflow variants in one benchmark: FILE maps each arm name to settings
that override ``--config``. Runs go under ``DIR/<arm>/<task>/rep_<k>`` and start interleaved, every
arm of a task and repeat next to each other, so the arms meet the same model provider at the same
time. ``report`` then pairs the arms' runs by task and repeat: per-arm metrics, the paired
differences against the first arm with 95% intervals from resampling tasks, and the discordant
pairs with an exact sign test.

``evaluate`` scores what every run ended with, the same way for every arm: its accepted generator, or
else its last candidate, is validated once more on new seeds (``agent: evaluate``, no model writes or
repairs code) with two independent ``build_model`` versions written from the task alone. ``report``
then adds per arm the share of runs whose final code builds valid MILPs, also non-trivial ones, and
also agreeing with an independent version; a run that ended without code counts as failing each.
Arms ``{"agent": "direct"}`` and ``{"agent": "self_debug"}`` are the baselines.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

from . import compute

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = (
    ("api_truncated", r"LLM output truncated|TruncatedOutput"),
    ("api_failure", r"API call .* failed|API HTTP|provider"),
    ("spec_not_ready", r"specification is not ready"),
    ("spec_incomplete", r"specification is missing"),
    ("uncited_source", r"cites a source that was not actually retrieved"),
    ("data_repair_changed_model", r"data-recipe repair must not change build_model"),
    ("unsafe_expression_update", r"Unsafe in-place expression update"),
    ("invalid_data", r"plain JSON values|nonfinite number|keys must be strings"),
    ("static_audit", r"Disallowed generated|SyntaxError|Generated module (needs|may only)|Top-level generated|must not execute"),
    ("review_rejected", r"Agent review rejected"),
    ("invalid_witness", r"InvalidFeasibilityWitness|Invalid feasibility_witness"),
    ("unlinked_variables", r"UnlinkedVariables"),
    ("family_mismatch", r"FamilyMismatch"),
    ("infeasible_instance", r"InfeasibleInstance|proved this generated instance infeasible"),
    ("no_incumbent", r"inconclusive|No incumbent"),
    ("trivial_instances", r"TrivialInstances|trivial for the solver"),
    ("crosscheck_disagreement", r"CrosscheckDisagreement"),
    ("validation_profile", r"ValidationProfileFailure|Validation profile \S+ .* failed"),
    ("not_reproducible", r"not reproducible"),
    ("duplicate_instances", r"identical mathematical matrix|DuplicateAcrossChunks"),
    ("unsupported_model", r"Only explicit linear|pure LP|Unsupported variable type|exceeds|must have 1"),
    ("generation_error", r"Traceback|Error:|Exception"),
    ("scheduler", r"TimeoutError|sbatch|squeue|Slurm"),
)


ERROR_TYPES = {"InvalidFeasibilityWitness": "invalid_witness", "InfeasibleInstance": "infeasible_instance",
               "CrosscheckDisagreement": "crosscheck_disagreement", "TrivialInstances": "trivial_instances",
               "ValidationProfileFailure": "validation_profile", "DuplicateAcrossChunks": "duplicate_instances",
               "FamilyMismatch": "family_mismatch"}


def categorize(text: str) -> str:
    for name, pattern in CATEGORIES:
        if re.search(pattern, text or "", re.IGNORECASE):
            return name
    return "other"


def categorize_attempt(attempt: Path, text: str) -> str:
    """Category of a failed attempt from its structure, not from words inside review or result bodies."""
    if re.match(r"ValueError: Agent review rejected", text):
        return "review_rejected"
    result_path = attempt / "results.json"
    if result_path.is_file():
        try:
            result = json.loads(result_path.read_text())
        except ValueError:
            result = None
        if isinstance(result, dict) and not result.get("success"):
            error = result.get("error") if isinstance(result.get("error"), dict) else {}
            if error.get("type") in ERROR_TYPES:
                return ERROR_TYPES[error["type"]]
            if result.get("status") == "inconclusive":
                return "no_incumbent"
            return categorize(f"{error.get('type', '')}: {error.get('message', '')}") if error else categorize(text)
    return categorize(text)


def load_suite(path: Path) -> list[dict]:
    suite = json.loads(path.read_text())
    tasks = suite["tasks"] if isinstance(suite, dict) else suite
    ids = [task["id"] for task in tasks]
    if len(ids) != len(set(ids)) or any(not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", i) for i in ids):
        raise ValueError("Task ids must be unique lowercase identifiers")
    return tasks


def plan(tasks: list[dict], root: Path, repeats: int, arms: dict | None = None) -> list[dict]:
    if not arms:
        return [{"task": task, "repeat": repeat, "arm": None, "run_dir": root / task["id"] / f"rep_{repeat}"}
                for task in tasks for repeat in range(repeats)]
    return [{"task": task, "repeat": repeat, "arm": arm, "run_dir": root / arm / task["id"] / f"rep_{repeat}"}
            for task in tasks for repeat in range(repeats) for arm in arms]


def load_arms(path: Path) -> dict:
    arms = json.loads(path.read_text())
    if (not isinstance(arms, dict) or len(arms) < 2 or not all(isinstance(value, dict) for value in arms.values())
            or any(not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", name) for name in arms)):
        raise ValueError("Arms must map at least two lowercase names to objects of config settings")
    return arms


def _problem(task: dict) -> dict:
    keys = ("title", "description", "miplib_instance", "source_urls", "data_requirements", "allow_synthetic_data", "parameters")
    return {key: task[key] for key in keys if key in task}


def run(tasks: list[dict], root: Path, repeats: int, *, config: Path, credentials: Path, concurrency: int,
        model: str | None, extra: list[str], arms: dict | None = None) -> list[dict]:
    root.mkdir(parents=True, exist_ok=True)
    configs = {None: config}
    for arm, settings in (arms or {}).items():
        # Each arm runs the base configuration with its own settings on top.
        (root / arm).mkdir(exist_ok=True)
        configs[arm] = root / arm / "arm-config.json"
        configs[arm].write_text(json.dumps({**json.loads(config.read_text()), **settings}, indent=2))
    pending = [item for item in plan(tasks, root, repeats, arms) if not (item["run_dir"] / "config.json").exists()]
    (root / "benchmark.json").write_text(json.dumps({"tasks": [t["id"] for t in tasks], "repeats": repeats,
                                                     "config": str(config), "model": model, "arms": arms,
                                                     "started_utc": dt.datetime.now(dt.timezone.utc).isoformat()}, indent=2))
    jobs = []
    for item in pending:
        item["run_dir"].parent.mkdir(parents=True, exist_ok=True)
        task_file = item["run_dir"].parent / f"rep_{item['repeat']}.task.json"
        task_file.write_text(json.dumps(_problem(item["task"]), indent=2))
        command = [sys.executable, "-m", "instance_factory", "run", "--config", str(configs[item["arm"]]), "--problem-file", str(task_file),
                   "--credentials", str(credentials), "--run-dir", str(item["run_dir"]), *extra]
        if model:
            command += ["--model", model]
        jobs.append((command, item["run_dir"].parent / f"rep_{item['repeat']}.log",
                     f"{item['arm'] + ' ' if item['arm'] else ''}{item['task']['id']} rep {item['repeat']}"))
    _execute(jobs, concurrency)
    return pending


EVALUATION_SEEDS = [20261301, 20261302, 20261303]


def _execute(jobs: list[tuple[list[str], Path, str]], concurrency: int) -> None:
    """Run (command, log file, label) jobs, at most ``concurrency`` at a time."""
    pending, active = list(jobs), []
    while pending or active:
        while pending and len(active) < concurrency:
            command, log_path, label = pending.pop(0)
            log = log_path.open("w")
            active.append((subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT), label))
            print(f"started {label}", flush=True)
        time.sleep(5)
        for process, label in list(active):
            if process.poll() is not None:
                active.remove((process, label))
                print(f"finished {label} exit={process.returncode}", flush=True)


def final_code(run_dir: Path) -> Path | None:
    """The code a run ended with: its accepted generator, otherwise its last candidate."""
    if (run_dir / "generator.py").is_file():
        return run_dir / "generator.py"
    attempts = [path for path in run_dir.glob("attempt_*")
                if path.name.split("_")[1].isdigit() and (path / "generator.py").is_file()]
    return max(attempts, key=lambda path: int(path.name.split("_")[1])) / "generator.py" if attempts else None


def finished(run_dir: Path) -> bool:
    return any(e.get("stage") in {"complete", "failed"} for e in _events(run_dir))


def evaluate(items: list[dict], *, config: Path, credentials: Path, concurrency: int, extra: list[str],
             seeds: list[int]) -> list[dict]:
    """Validate the final code of every finished run in ``RUN/evaluation``; existing evaluations are kept."""
    jobs, chosen = [], []
    for item in items:
        run_dir = item["run_dir"]
        target, code = run_dir / "evaluation", final_code(run_dir)
        if not finished(run_dir) or code is None or (target / "config.json").exists():
            continue
        run_config = json.loads((run_dir / "config.json").read_text())
        settings = {**json.loads(config.read_text()), "model": run_config.get("model"), "seeds": seeds,
                    "agent": "evaluate", "evaluate": {"code": str(code), "run": str(run_dir)},
                    "skills": "off", "family_check": "off", "max_repairs": 0}
        settings_file = run_dir.parent / f"rep_{item['repeat']}.evaluation.json"
        settings_file.write_text(json.dumps(settings, indent=2))
        task_file = run_dir.parent / f"rep_{item['repeat']}.task.json"
        task_file.write_text(json.dumps(_problem(item["task"]), indent=2))
        command = [sys.executable, "-m", "instance_factory", "run", "--config", str(settings_file), "--problem-file",
                   str(task_file), "--credentials", str(credentials), "--run-dir", str(target), *extra]
        label = f"evaluation {item['arm'] + ' ' if item['arm'] else ''}{item['task']['id']} rep {item['repeat']}"
        jobs.append((command, run_dir.parent / f"rep_{item['repeat']}.evaluation.log", label))
        chosen.append(item)
    _execute(jobs, concurrency)
    return chosen


def evaluation(run_dir: Path) -> dict | None:
    """The scorecard of a run's final code, or None when it was not evaluated (and has code to evaluate)."""
    target = run_dir / "evaluation"
    if not (target / "config.json").is_file():
        return {"code": False, "valid": False, "nontrivial": False, "agree": False, "status": "no_code"} if (
            finished(run_dir) and final_code(run_dir) is None) else None
    path = target / "attempt_0" / "results.json"
    try:
        result = json.loads(path.read_text()) if path.is_file() else {}
    except ValueError:
        result = {}
    if not result:
        failure = target / "attempt_0" / "failure.json"
        if not failure.is_file():
            return None  # still running, or the evaluation itself could not start
        return {"code": True, "valid": False, "nontrivial": False, "agree": False, "status": "static_failure"}
    if result.get("status") == "infrastructure_failure":
        return None
    valid = result.get("success") is True
    crosscheck = result.get("crosscheck") or {}
    constant = (result.get("objective_check") or {}).get("status") == "constant"
    return {"code": True, "valid": valid, "status": result.get("status"),
            # A constant objective makes every feasible solution optimal: such instances rank nothing.
            "nontrivial": valid and (result.get("usefulness") or {}).get("status") == "passed" and not constant,
            "constant_objective": valid and constant,
            "agree": valid and crosscheck.get("status") == "agree",
            # The independent versions agree with each other and not with the candidate: a consensus against it.
            "contradicted": valid and crosscheck.get("status") == "disagree" and crosscheck.get("independents_agree") is True,
            "crosscheck": crosscheck.get("status"),
            "fidelity": (result.get("fidelity") or {}).get("structure_score") if valid else None}


def _events(run_dir: Path) -> list[dict]:
    path = run_dir / "events.jsonl"
    events = []
    for line in path.read_text().splitlines() if path.exists() else []:
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
    return events


def _seconds(elapsed: str) -> float:
    days, _, clock = elapsed.rpartition("-")
    parts = [float(p) for p in clock.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0.0)
    return (float(days) if days else 0.0) * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]


def inspect(run_dir: Path) -> dict:
    events = _events(run_dir)
    config = json.loads((run_dir / "config.json").read_text()) if (run_dir / "config.json").is_file() else {}
    terminal = next((e for e in reversed(events) if e.get("stage") in {"complete", "failed"}), None)
    state = terminal["stage"] if terminal else ("running_or_interrupted" if events else "not_started")
    attempts = []
    for attempt in sorted(run_dir.glob("attempt_*"), key=lambda p: int(p.name.split("_")[1]) if p.name.split("_")[1].isdigit() else 0):
        failure = attempt / "failure.json"
        text = failure.read_text() if failure.exists() else ""
        try:
            stored = json.loads(text) if text else None
        except ValueError:
            stored = None
        if isinstance(stored, dict) and isinstance(stored.get("error"), str):
            text = stored["error"]  # the failure message, not the JSON around it
        result_path = attempt / "results.json"
        attempts.append({"attempt": attempt.name, "failed": failure.exists(),
                         "category": categorize_attempt(attempt, text) if text else None})
        nested = sorted({path.parent for path in attempt.rglob("accounting.txt")} - {attempt})  # difficulty calibration
        for fields in [row for directory in (attempt, *nested) for row in compute.accounting_rows(directory)]:
            if len(fields) >= 4 and "." not in fields[0] and fields[3]:
                try:
                    attempts[-1]["compute_seconds"] = attempts[-1].get("compute_seconds", 0.0) + _seconds(fields[3])
                except ValueError:
                    pass
        if result_path.exists():
            try:
                attempts[-1]["worker_status"] = json.loads(result_path.read_text()).get("status")
            except ValueError:
                pass
    tokens = {"input": 0, "output": 0, "calls": 0}
    for trace in list((run_dir / "agent_trace").glob("*.response.json")) + list((run_dir / "agent_trace").glob("*.truncated.json")):
        try:
            usage = json.loads(trace.read_text()).get("usage") or {}
        except ValueError:
            continue
        tokens["calls"] += 1
        tokens["input"] += int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
        tokens["output"] += int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
    times = [e.get("time_utc") for e in events if e.get("time_utc")]
    wall = None
    if len(times) >= 2:
        end = terminal.get("time_utc") if terminal and terminal.get("time_utc") else times[-1]
        wall = (dt.datetime.fromisoformat(end) - dt.datetime.fromisoformat(times[0])).total_seconds()
    summary = json.loads((run_dir / "summary.json").read_text()) if (run_dir / "summary.json").is_file() else {}
    error = terminal.get("error") if terminal and terminal["stage"] == "failed" else None
    category = None
    if state == "failed":
        last_failure = next((a["category"] for a in reversed(attempts) if a["category"]), None)
        category = categorize(error) if not attempts or categorize(error) in {"api_truncated", "api_failure", "spec_not_ready",
                                                                               "spec_incomplete", "uncited_source", "scheduler"} else last_failure or categorize(error)
    accepted = summary.get("accepted_attempt") if state == "complete" else None
    return {"run_dir": str(run_dir), "state": state, "success": state == "complete", "model": config.get("model"),
            "accepted_attempt": accepted, "attempts": attempts, "failure_category": category,
            # Candidates built and checked; an accepted earlier candidate does not undo the later attempts.
            "attempts_run": max(len(attempts), (accepted or 0) + 1),
            "error": (error or "")[:400] or None, "tokens": tokens, "wall_seconds": wall,
            "compute_seconds": sum(a.get("compute_seconds", 0.0) for a in attempts),
            "usefulness": (summary.get("usefulness") or {}).get("status"), "tiers": (summary.get("usefulness") or {}).get("tiers"),
            "fidelity": (summary.get("fidelity") or {}).get("structure_score"),
            "fidelity_label": (summary.get("fidelity") or {}).get("label"),
            "crosscheck": (summary.get("crosscheck") or {}).get("status"),
            "diversity": (summary.get("diversity") or {}).get("status"),
            "dimensions": [i["manifest"]["dimensions"] for i in summary.get("instances", [])[:1]],
            "evaluation": evaluation(run_dir)}


def _rate(items, predicate):
    return round(sum(1 for item in items if predicate(item)) / len(items), 4) if items else None


def aggregate(records: list[dict], price_in: float | None, price_out: float | None) -> dict:
    finished = [r for r in records if r["state"] in {"complete", "failed"}]
    successes = [r for r in finished if r["success"]]
    failure_counts, attempt_counts = {}, {}
    for record in finished:
        if record["failure_category"]:
            failure_counts[record["failure_category"]] = failure_counts.get(record["failure_category"], 0) + 1
        for attempt in record["attempts"]:
            if attempt["category"]:
                attempt_counts[attempt["category"]] = attempt_counts.get(attempt["category"], 0) + 1
    tokens_in = sum(r["tokens"]["input"] for r in finished)
    tokens_out = sum(r["tokens"]["output"] for r in finished)
    cost = None
    if price_in is not None and price_out is not None:
        cost = round(tokens_in / 1e6 * price_in + tokens_out / 1e6 * price_out, 4)
    return {
        "runs": len(records), "finished": len(finished), "successes": len(successes),
        "success_rate": _rate(finished, lambda r: r["success"]),
        "first_attempt_success_rate": _rate(finished, lambda r: r["success"] and r["attempts_run"] == 1),
        "mean_attempts_per_run": round(statistics.fmean(r["attempts_run"] for r in finished), 3) if finished else None,
        "mean_attempts_when_successful": round(statistics.fmean(r["attempts_run"] for r in successes), 3) if successes else None,
        "earlier_candidate_acceptances": sum(1 for r in successes if r["accepted_attempt"] is not None
                                             and r["accepted_attempt"] + 1 < r["attempts_run"]),
        "terminal_failure_categories": dict(sorted(failure_counts.items(), key=lambda kv: -kv[1])),
        "attempt_failure_categories": dict(sorted(attempt_counts.items(), key=lambda kv: -kv[1])),
        "tokens": {"input": tokens_in, "output": tokens_out, "calls": sum(r["tokens"]["calls"] for r in finished),
                   "input_per_success": round(tokens_in / len(successes)) if successes else None,
                   "output_per_success": round(tokens_out / len(successes)) if successes else None},
        "estimated_cost_usd": cost,
        "median_wall_minutes": round(statistics.median(r["wall_seconds"] for r in finished if r["wall_seconds"]) / 60, 2)
        if any(r["wall_seconds"] for r in finished) else None,
        "compute_hours": round(sum(r["compute_seconds"] for r in finished) / 3600, 3),
        "useful_rate_among_successes": _rate([r for r in successes if r["usefulness"] is not None], lambda r: r["usefulness"] == "passed"),
        "crosscheck_agreement_among_successes": _rate([r for r in successes if r["crosscheck"] not in (None, "not_requested")],
                                                      lambda r: r["crosscheck"] == "agree"),
        "mean_fidelity_score": round(statistics.fmean(r["fidelity"] for r in successes if r["fidelity"] is not None), 4)
        if any(r["fidelity"] is not None for r in successes) else None,
        "evaluation": _evaluation_rates([r["evaluation"] for r in finished if r.get("evaluation") is not None]),
    }


def _evaluation_rates(cards: list[dict]) -> dict | None:
    """Shares of evaluated runs whose final code passed, over every evaluated run (runs without code count)."""
    if not cards:
        return None
    fidelity = [c["fidelity"] for c in cards if c.get("fidelity") is not None]
    return {"runs": len(cards), "valid": _rate(cards, lambda c: c["valid"]),
            "valid_nontrivial": _rate(cards, lambda c: c["nontrivial"]),
            "valid_agreeing": _rate(cards, lambda c: c["agree"]),
            "valid_nontrivial_agreeing": _rate(cards, lambda c: c["nontrivial"] and c["agree"]),
            "contradicted_by_consensus": _rate(cards, lambda c: bool(c.get("contradicted"))),
            "constant_objective": _rate(cards, lambda c: bool(c.get("constant_objective"))),
            "mean_fidelity_of_valid": round(statistics.fmean(fidelity), 4) if fidelity else None}


def report(records: list[dict], tasks: dict[str, dict], price_in=None, price_out=None) -> dict:
    by_task, by_class, by_model = {}, {}, {}
    for record in records:
        task = tasks.get(record.get("task"), {})
        by_task.setdefault(record.get("task") or record["run_dir"], []).append(record)
        by_class.setdefault(task.get("problem_class", "unclassified"), []).append(record)
        by_model.setdefault(record.get("model") or "unknown", []).append(record)
    return {"generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "overall": aggregate(records, price_in, price_out),
            "by_model": {key: aggregate(value, price_in, price_out) for key, value in sorted(by_model.items())},
            "by_class": {key: aggregate(value, None, None) for key, value in sorted(by_class.items())},
            "by_task": {key: {**aggregate(value, None, None), "runs_detail": [
                {k: r[k] for k in ("run_dir", "state", "accepted_attempt", "attempts_run", "failure_category", "usefulness", "fidelity", "crosscheck", "error")}
                for r in value]} for key, value in sorted(by_task.items())},
            "scope": "Categories come from failure messages; run directories hold the details."}


# Per-run values compared between arms; rates are means of 0/1 values.
PAIRED_METRICS = (
    ("success", "Success", True, lambda r: float(r["success"])),
    ("first_attempt", "First-attempt success", True, lambda r: float(r["success"] and r["attempts_run"] == 1)),
    ("nontrivial", "Accepted with non-trivial instances", True, lambda r: float(r["success"] and r["usefulness"] == "passed")),
    ("attempts", "Candidate attempts per run", False, lambda r: float(r["attempts_run"])),
    ("tokens", "Tokens per run (thousands)", False, lambda r: (r["tokens"]["input"] + r["tokens"]["output"]) / 1000),
    ("wall_minutes", "Wall time per run (min)", False, lambda r: (r["wall_seconds"] or 0) / 60),
    ("compute_minutes", "Compute per run (min)", False, lambda r: r["compute_seconds"] / 60),
    # Evaluation of the final code on new seeds (benchmark evaluate); None where a run was not evaluated.
    ("eval_valid", "Evaluation: valid MILPs", True, lambda r: _card(r, "valid")),
    ("eval_nontrivial", "Evaluation: valid and non-trivial", True, lambda r: _card(r, "nontrivial")),
    ("eval_agree", "Evaluation: valid and agreeing with an independent model", True, lambda r: _card(r, "agree")),
    ("eval_all", "Evaluation: valid, non-trivial and agreeing", True,
     lambda r: None if r.get("evaluation") is None else float(r["evaluation"]["nontrivial"] and r["evaluation"]["agree"])),
)


def _card(record: dict, key: str) -> float | None:
    return None if record.get("evaluation") is None else float(record["evaluation"][key])


def sign_test(better: int, worse: int) -> float:
    """Exact two-sided sign test on discordant pairs."""
    n = better + worse
    if not n:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(min(better, worse) + 1)) / 2 ** n)


def paired(by_arm: dict[str, list[dict]], resamples: int = 2000, seed: int = 0) -> dict:
    """Each arm against the first, over the runs both finished for the same task and repeat.

    Intervals resample tasks (with both repeats of a drawn task), since runs of one task are correlated.
    """
    names = list(by_arm)
    finished = {arm: {(r["task"], r["repeat"]): r for r in records if r["state"] in {"complete", "failed"}}
                for arm, records in by_arm.items()}
    base = names[0]
    comparisons = {}
    for arm in names[1:]:
        keys = sorted(set(finished[base]) & set(finished[arm]))
        pairs = [(finished[base][key], finished[arm][key]) for key in keys]
        tasks = sorted({task for task, _ in keys})
        metrics = {}
        for key, label, rate, value in PAIRED_METRICS:
            # Pairs where both runs have the value (evaluation metrics exist only for evaluated runs).
            usable = [(task, value(x), value(y)) for (task, _), (x, y) in zip(keys, pairs)
                      if value(x) is not None and value(y) is not None]
            if not usable and key.startswith("eval_"):
                continue
            covered = sorted({task for task, _, _ in usable})
            per_task = {task: [0.0, 0] for task in covered}
            for task, left, right in usable:
                per_task[task][0] += right - left
                per_task[task][1] += 1
            rng = random.Random(seed)
            samples = [[rng.choice(covered) for _ in covered] for _ in range(resamples)] if covered else []
            boot = sorted(sum(per_task[t][0] for t in sample) / sum(per_task[t][1] for t in sample) for sample in samples)
            left = statistics.fmean(x for _, x, _ in usable) if usable else None
            right = statistics.fmean(y for _, _, y in usable) if usable else None
            metrics[key] = {"label": label, "rate": rate, "base": left, "arm": right, "pairs": len(usable),
                            "difference": None if left is None else right - left,
                            "interval": [boot[int(0.025 * len(boot))], boot[int(0.975 * len(boot))]] if boot else None}
        discordant = {}
        for key, _, _, value in [m for m in PAIRED_METRICS if m[0] in ("success", "first_attempt", "eval_all")]:
            scored = [(value(x), value(y)) for x, y in pairs if value(x) is not None and value(y) is not None]
            if not scored:
                continue
            better = sum(1 for x, y in scored if y > x)
            worse = sum(1 for x, y in scored if y < x)
            discordant[key] = {"arm_better": better, "base_better": worse, "p_value": sign_test(better, worse)}
        by_task = []
        for task in tasks:
            group = [(x, y) for (t, _), (x, y) in zip(keys, pairs) if t == task]
            by_task.append({"task": task, "pairs": len(group),
                            "base_successes": sum(x["success"] for x, _ in group), "arm_successes": sum(y["success"] for _, y in group),
                            "base_attempts": statistics.fmean(x["attempts_run"] for x, _ in group),
                            "arm_attempts": statistics.fmean(y["attempts_run"] for _, y in group)})
        comparisons[arm] = {"base": base, "pairs": len(pairs), "tasks": len(tasks), "metrics": metrics,
                            "discordant": discordant, "by_task": by_task}
    return {"base": base, "comparisons": comparisons, "resamples": resamples}


def summary_lines(overall: dict) -> list[str]:
    pct = lambda value: "–" if value is None else f"{value:.0%}"
    return [f"- Runs: {overall['runs']} ({overall['finished']} finished, {overall['successes']} accepted)",
             f"- Success rate: {pct(overall['success_rate'])}; first-attempt success: {pct(overall['first_attempt_success_rate'])}",
             f"- Mean candidate attempts: {overall['mean_attempts_per_run']} per run, {overall['mean_attempts_when_successful']} "
             f"when accepted; {overall['earlier_candidate_acceptances']} runs accepted an earlier candidate after later repairs failed",
             f"- Accepted generators with non-trivial instances: {pct(overall['useful_rate_among_successes'])}",
             f"- Crosscheck agreement (accepted, where compared): {pct(overall['crosscheck_agreement_among_successes'])}",
             f"- Mean structural fidelity score: {overall['mean_fidelity_score']}",
             f"- Tokens: {overall['tokens']['input']:,} in / {overall['tokens']['output']:,} out over {overall['tokens']['calls']} calls"
             + (f"; estimated cost ${overall['estimated_cost_usd']}" if overall["estimated_cost_usd"] is not None else ""),
             f"- Median wall time: {overall['median_wall_minutes']} min; compute: {overall['compute_hours']} h"] + (
        [f"- Evaluation of final code on new seeds ({overall['evaluation']['runs']} runs): valid "
         f"{pct(overall['evaluation']['valid'])}, also non-trivial {pct(overall['evaluation']['valid_nontrivial'])}, "
         f"agreeing with an independent model {pct(overall['evaluation']['valid_agreeing'])}, all three "
         f"{pct(overall['evaluation']['valid_nontrivial_agreeing'])}; contradicted by agreeing independent models "
         f"{pct(overall['evaluation']['contradicted_by_consensus'])}; fidelity of valid code "
         f"{overall['evaluation']['mean_fidelity_of_valid']}"] if overall.get("evaluation") else [])


def markdown(result: dict) -> str:
    overall = result["overall"]
    pct = lambda value: "–" if value is None else f"{value:.0%}"
    lines = ["# Workflow benchmark report", "", f"Generated {result['generated_utc']}.", "", *summary_lines(overall), "",
             "## Failure taxonomy", "", "| Category | Terminal failures | Failed attempts |", "| --- | --- | --- |"]
    names = sorted(set(overall["terminal_failure_categories"]) | set(overall["attempt_failure_categories"]))
    for name in names:
        lines.append(f"| {name} | {overall['terminal_failure_categories'].get(name, 0)} | {overall['attempt_failure_categories'].get(name, 0)} |")
    for title, key in (("By model", "by_model"), ("By problem class", "by_class")):
        lines += ["", f"## {title}", "", "| Group | Runs | Success | First attempt | Non-trivial | Fidelity |", "| --- | --- | --- | --- | --- | --- |"]
        for group, values in result[key].items():
            lines.append(f"| {group} | {values['runs']} | {pct(values['success_rate'])} | {pct(values['first_attempt_success_rate'])} | "
                         f"{pct(values['useful_rate_among_successes'])} | {values['mean_fidelity_score'] or '–'} |")
    lines += ["", "## By task", "", "| Task | Runs | Success | Terminal failures |", "| --- | --- | --- | --- |"]
    for task, values in result["by_task"].items():
        failures = ", ".join(f"{k} ×{v}" for k, v in values["terminal_failure_categories"].items()) or "–"
        lines.append(f"| {task} | {values['runs']} | {pct(values['success_rate'])} | {failures} |")
    lines += ["", result["scope"], ""]
    return "\n".join(lines)


def ab_markdown(result: dict) -> str:
    def shown(metric, value, signed=False):
        if value is None:
            return "–"
        if metric["rate"]:
            return f"{value * 100:+.0f} pts" if signed else f"{value:.0%}"
        return f"{value:+.2f}" if signed else f"{value:.2f}"

    paired_result = result["paired"]
    lines = ["# Workflow A/B benchmark report", "", f"Generated {result['generated_utc']}.", "",
             "Arms, each the base configuration with these settings:", ""]
    lines += [f"- `{arm}`: `{json.dumps(settings)}`" for arm, settings in result["arms"].items()]
    for arm, comparison in paired_result["comparisons"].items():
        base = comparison["base"]
        lines += ["", f"## {arm} against {base}", "",
                  f"{comparison['pairs']} pairs of runs, matched by task and repeat, over {comparison['tasks']} tasks. "
                  f"Intervals: 95%, from {paired_result['resamples']} resamples of the tasks.", "",
                  f"| Metric | {base} | {arm} | Difference | 95% interval |", "| --- | --- | --- | --- | --- |"]
        for metric in comparison["metrics"].values():
            interval = metric["interval"]
            lines.append(f"| {metric['label']} | {shown(metric, metric['base'])} | {shown(metric, metric['arm'])} | "
                         f"{shown(metric, metric['difference'], True)} | "
                         + (f"{shown(metric, interval[0], True)} to {shown(metric, interval[1], True)}" if interval else "–") + " |")
        for key, label in (("success", "Success"), ("first_attempt", "First-attempt success"),
                           ("eval_all", "Evaluation (valid, non-trivial and agreeing)")):
            if key not in comparison["discordant"]:
                continue
            counts = comparison["discordant"][key]
            lines.append(f"\n{label}: {arm} better in {counts['arm_better']} pairs, {base} better in {counts['base_better']} "
                         f"(exact sign test p = {counts['p_value']:.2g}).")
        lines += ["", f"| Task | {base} success | {arm} success | {base} attempts | {arm} attempts |",
                  "| --- | --- | --- | --- | --- |"]
        for row in comparison["by_task"]:
            lines.append(f"| {row['task']} | {row['base_successes']}/{row['pairs']} | {row['arm_successes']}/{row['pairs']} | "
                         f"{row['base_attempts']:.1f} | {row['arm_attempts']:.1f} |")
    for arm, overall in result["summaries"].items():
        lines += ["", f"## Arm {arm}", "", *summary_lines(overall), "", f"Full report: `{arm}/report.md`."]
    return "\n".join(lines + [""])


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="instance_factory benchmark", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["plan", "run", "evaluate", "report"])
    parser.add_argument("--suite", type=Path, default=ROOT / "benchmarks/miplib-suite.json")
    parser.add_argument("--root", type=Path, help="Benchmark directory (one subdirectory per task)")
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--task", action="append", help="Restrict to these task ids")
    parser.add_argument("--config", type=Path, default=ROOT / "configs/benchmark.json")
    parser.add_argument("--credentials", type=Path)
    parser.add_argument("--model")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--crosscheck", choices=["off", "report", "gate"])
    compute.add_arguments(parser)  # passed to every run; local runs share one CPU cap
    parser.add_argument("--review-credentials", type=Path)
    parser.add_argument("--runs", type=Path, nargs="*", default=[], help="report: additional run directories outside --root")
    parser.add_argument("--arms", type=Path, help="JSON mapping arm names to config settings; runs every arm, paired by task and repeat")
    parser.add_argument("--price-in", type=float, help="USD per million input tokens")
    parser.add_argument("--price-out", type=float, help="USD per million output tokens")
    parser.add_argument("--seeds", default=",".join(map(str, EVALUATION_SEEDS)),
                        help="evaluate: comma-separated seeds, distinct from the runs' own")
    args = parser.parse_args(argv)
    try:
        tasks = load_suite(args.suite)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(f"Invalid suite: {exc}")
    if args.task:
        unknown = set(args.task) - {t["id"] for t in tasks}
        if unknown:
            parser.error(f"Unknown tasks: {', '.join(sorted(unknown))}")
        tasks = [t for t in tasks if t["id"] in args.task]
    if args.command in {"plan", "run", "evaluate"} and not args.root:
        parser.error(f"{args.command} needs --root")
    try:
        arms = load_arms(args.arms) if args.arms else None
    except (OSError, ValueError) as exc:
        parser.error(f"Invalid arms: {exc}")
    if arms is None and args.root and (args.root / "benchmark.json").is_file():
        arms = json.loads((args.root / "benchmark.json").read_text()).get("arms") or None
    if arms and args.runs:
        parser.error("--runs does not combine with arms")
    if args.command == "plan":
        for item in plan(tasks, args.root.resolve(), args.repeats, arms):
            exists = (item["run_dir"] / "config.json").exists()
            print(f"{item['arm'] or '':<10} {item['task']['id']:<28} rep {item['repeat']}  {'exists' if exists else 'pending'}  {item['run_dir']}")
        return
    if args.command == "run":
        if not args.credentials:
            parser.error("run needs --credentials")
        extra = (["--crosscheck", args.crosscheck] if args.crosscheck else []) + \
                (["--review-credentials", str(args.review_credentials)] if args.review_credentials else []) + \
                compute.passthrough(args)
        run(tasks, args.root.resolve(), args.repeats, config=args.config.resolve(), credentials=args.credentials.resolve(),
            concurrency=max(1, args.concurrency), model=args.model, extra=extra, arms=arms)
    if args.command == "evaluate":
        if not args.credentials:
            parser.error("evaluate needs --credentials")
        try:
            seeds = [int(item) for item in args.seeds.split(",") if item.strip()]
        except ValueError:
            parser.error("--seeds must be comma-separated integers")
        extra = (["--review-credentials", str(args.review_credentials)] if args.review_credentials else []) + \
                compute.passthrough(args)
        items = [item for item in plan(tasks, args.root.resolve(), args.repeats, arms) if (item["run_dir"] / "config.json").exists()]
        evaluate(items, config=args.config.resolve(), credentials=args.credentials.resolve(),
                 concurrency=max(1, args.concurrency), extra=extra, seeds=seeds)
    records = []
    if args.root:
        for item in plan(tasks, args.root.resolve(), args.repeats, arms):
            if (item["run_dir"] / "config.json").exists():
                records.append({**inspect(item["run_dir"]), "task": item["task"]["id"], "repeat": item["repeat"],
                                "arm": item["arm"]})
    for run_dir in args.runs:
        records.append({**inspect(run_dir.resolve()), "task": run_dir.resolve().name})
    if not records:
        parser.error("No benchmark runs found")
    output = (args.root or Path.cwd()).resolve()
    output.mkdir(parents=True, exist_ok=True)
    if arms:
        by_arm = {arm: [record for record in records if record["arm"] == arm] for arm in arms}
        summaries = {}
        for arm, group in by_arm.items():
            if group:
                arm_result = report(group, {t["id"]: t for t in tasks}, args.price_in, args.price_out)
                (output / arm / "report.json").write_text(json.dumps(arm_result, indent=2))
                (output / arm / "report.md").write_text(markdown(arm_result))
                summaries[arm] = arm_result["overall"]
        result = {"generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "arms": arms, "summaries": summaries,
                  "paired": paired(by_arm)}
        (output / "report.json").write_text(json.dumps(result, indent=2))
        (output / "report.md").write_text(ab_markdown(result))
        print(ab_markdown(result))
        print(f"Wrote {output / 'report.json'} and {output / 'report.md'}")
        return
    result = report(records, {t["id"]: t for t in tasks}, args.price_in, args.price_out)
    (output / "report.json").write_text(json.dumps(result, indent=2))
    (output / "report.md").write_text(markdown(result))
    print(markdown(result))
    print(f"Wrote {output / 'report.json'} and {output / 'report.md'}")


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
