"""Inspectable workflow contract and read-only event-stream status."""

from __future__ import annotations

import datetime as dt
import json
import sys
import threading
import uuid
from functools import lru_cache
from pathlib import Path

_EMIT_LOCK = threading.Lock()


@lru_cache(maxsize=1)
def definition() -> dict:
    return json.loads(Path(__file__).with_name("flow.json").read_text())


def emit(directory: Path, stage: str, **fields) -> dict:
    spec = definition()
    if stage not in spec["events"]:
        raise ValueError(f"Undeclared workflow event: {stage}")
    contract = spec["events"][stage]
    missing = set(contract["required"]) - fields.keys()
    if missing:
        raise ValueError(f"Event {stage} is missing fields: {', '.join(sorted(missing))}")
    reserved = {"schema_version", "event_id", "time_utc", "stage", "scope"}
    if reserved & fields.keys():
        raise ValueError("Event-specific fields must not override the event envelope")
    record = {"schema_version": spec["schema_version"], "event_id": uuid.uuid4().hex,
              "time_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "stage": stage,
              "scope": contract["scope"], **fields}
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with _EMIT_LOCK:  # the compute job and the model calls of an attempt report from different threads
        with (directory / "events.jsonl").open("a") as stream:
            stream.write(line)
        sys.stdout.write(line)
        sys.stdout.flush()
    return record


def describe() -> str:
    spec = definition()
    lines = [spec["title"], f"Entry point: {spec['entrypoint']}",
             f"Orchestrator: {spec['orchestrator']}", f"Prompts: {spec['generic_prompts']}", "",
             spec["execution_model"], "", "Routes:"]
    for route, stages in spec["routes"].items():
        lines.append(f"  {route}: " + " -> ".join(stages))
    lines.extend(["", "Stage responsibilities:"])
    for stage in spec["stages"]:
        lines.extend([f"  {stage['id']} [{stage['actor']}]",
                      "    Input: " + ", ".join(stage["inputs"]),
                      "    Output: " + ", ".join(stage["outputs"])])
    lines.extend(["", "Failure routes:"])
    for branch in spec["branches"]:
        lines.append(f"  {branch['from']} -> {branch['to']}: {branch['condition']}")
    lines.extend(["", "Default repair budget: 2 repairs (3 candidate attempts).",
                  "Read AGENT_FLOW.md for the full contract and the files to upload.",
                  "Current scope: " + spec["scope"]])
    return "\n".join(lines)


def snapshot(directory: Path) -> dict:
    if not directory.is_dir():
        raise ValueError(f"Run directory does not exist: {directory}")
    events = []
    warnings = []
    paths = [directory / "events.jsonl", *sorted(directory.glob("attempt_*/events.jsonl"))]
    for path in paths:
        if not path.exists():
            continue
        lines = path.read_text().splitlines()
        for number, line in enumerate(lines, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                if not isinstance(record, dict) or "stage" not in record:
                    raise ValueError("event is missing its stage")
                events.append({**record, "stream": str(path.relative_to(directory))})
            except ValueError:
                warnings.append(f"Unreadable event at {path.name}:{number}; an active writer may not have finished the line")
    events.sort(key=lambda item: item.get("time_utc", ""))
    if not events:
        raise ValueError("No readable workflow events found in this directory")
    root_events = [e for e in events if e["stream"] == "events.jsonl"]
    last_root = root_events[-1] if root_events else events[-1]
    state = last_root["stage"]
    summary_path = directory / "summary.json"
    def read_artifact(path: Path) -> dict:
        if not path.exists():
            return {}
        try:
            value = json.loads(path.read_text())
            if not isinstance(value, dict):
                raise ValueError("artifact must be an object")
            return value
        except (ValueError, OSError):
            warnings.append(f"Unreadable artifact {path.relative_to(directory)}; an active writer may not have finished it")
            return {}

    summary = read_artifact(summary_path)
    if summary and summary.get("success"):
        state = "complete"
    jobs = {}
    for record in events:
        if record["stage"] in {"job_submitted", "job_state"}:
            jobs[str(record["job_id"])] = record.get("state", "submitted")
    attempts = []
    for path in sorted(directory.glob("attempt_*")):
        if not path.is_dir():
            continue
        result_path = path / "results.json"
        item = {"directory": path.name}
        if result_path.exists():
            result = read_artifact(result_path)
            item.update({"success": result.get("success"), "slurm_success": result.get("slurm_success")})
        # Older runs did not emit a final accounting event. Saved accounting is
        # authoritative for completed jobs and keeps their status inspectable.
        for name in ("accounting.txt", "sacct.txt"):  # any backend; sacct.txt in older runs
            accounting = path / name
            if accounting.exists():
                for row in accounting.read_text().splitlines():
                    fields = row.split("|")
                    if len(fields) >= 3 and fields[0] in jobs:
                        jobs[fields[0]] = fields[1]
                break
        if (path / "failure.json").exists():
            item["failure_file"] = str((path / "failure.json").relative_to(directory))
        attempts.append(item)
    start = next((e for e in root_events if e["stage"] == "start"), {})
    return {"run_directory": str(directory), "state": state, "action": start.get("action"),
            "instance": start.get("instance"), "last_event": events[-1], "jobs": jobs,
            "attempts": attempts, "event_count": len(events), "warnings": warnings,
            "accepted_attempt": summary.get("accepted_attempt") if summary else None,
            "summary_file": str(summary_path) if summary else None,
            "observation": "Recorded event snapshot; this command does not query the compute backend or call the API."}


def format_snapshot(status: dict) -> str:
    lines = [f"Run: {status['run_directory']}", f"State: {status['state']}",
             f"Action: {status['action']}", f"Instance: {status['instance']}",
             f"Events: {status['event_count']}", f"Last event: {status['last_event']['stage']}"]
    for job, state in status["jobs"].items():
        lines.append(f"Job {job}: {state}")
    if status["accepted_attempt"] is not None:
        lines.append(f"Accepted attempt: {status['accepted_attempt']}")
    if status["summary_file"]:
        lines.append(f"Summary: {status['summary_file']}")
    lines.extend(status["warnings"])
    lines.append(status["observation"])
    return "\n".join(lines)
