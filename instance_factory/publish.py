"""Publishing: an accepted run of the workflow as a library entry, with the page the website shows of it.

After acceptance the workflow publishes the generator in these steps (``STEPS``):

- entry: the run as a library entry in ``publish/library/<collection>/<family>/<version>`` (``library.add``).
- data_rules: the rules of the accepted ``generate_data``, each value with its basis: a rule the sources state, else a
  fit to the original instance, else an assumption, written for the code and checked against it
  (``datarules.describe``, ``datarules.keep``). Publishing never rewrites a generator its run validated.
- level: how the entry's instances are made, Scenario, Synthetic or Imitation, with the reason its page shows, read
  from the checked data rules (``levels.assign``).
- formulation: the formulation as built, typeset, with a title and a summary (``formulation.describe``, ``typeset``,
  ``retitle``). Typesetting checks every formula with the website's KaTeX, through Node.js.
- defaults: small defaults that the solver does not solve quickly (``defaults.search_entry``), with the run's solver.
- scale: the sizes and nonzero patterns of the models along the scale factor (``scale.measure_entry``).
- sizes: expressions of the variables, constraints and nonzeros in the parameters (``sizes.write_formula``).
- reference: for a task without a MIPLIB instance, the paper that states the model: the source its problem was defined
  from, else a paper the model names, as Crossref records it.
- page: the entry's README, and in ``publish/site`` the record the website shows (``entry.json``) with
  ``generator.py``, ``<family>.zip`` and ``patterns.json``.

Model calls run in the orchestrator; generated code runs only in compute jobs (the defaults' builds and solves, and
the scale's builds). A step that fails leaves the entry as the earlier steps
made it; ``publish/report.json`` records every step. ``python -m instance_factory publish --run-dir RUN`` publishes an
accepted run again from a step (by default its first failed one), on the newest version of its entry; with
``--failed`` it runs the failed steps and the steps that read what they make (``READERS``), and with ``--steps`` the
steps it names and their readers.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import traceback
from pathlib import Path
from typing import Callable

from . import (classes, compute, datarules, defaults, definition, discovery, formulation, generic_prompts, imitation,
               levels, library, machine, publicize, scale, site, sizes, solvers, sources)
from .llm import TruncatedOutput

DIRECTORY = "publish"
STEPS = ("entry", "data_rules", "level", "formulation", "defaults", "scale", "sizes", "reference", "class", "page")
# The steps that read what a step makes. A data-rules revision is a new version of the entry, which no later step has
# seen yet; new defaults change the models the scale builds, and a new scale the size formula.
READERS = {"entry": STEPS[1:], "data_rules": STEPS[2:], "formulation": ("class",), "defaults": ("scale", "sizes"),
           "scale": ("sizes",)}


def rerun(failed: set[str]) -> set[str]:
    """The steps a publication runs again for its failed steps: those, every step that reads what they make, and the
    page."""
    chosen = set(failed) | {"page"}
    for name in failed:
        chosen |= set(READERS.get(name, ()))
    return chosen
JOB_CPUS = 4
REFERENCE_ATTEMPTS = 2


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _clock(seconds: float) -> str:
    minutes = max(10, math.ceil(seconds / 60))
    return f"{minutes // 60:02d}:{minutes % 60:02d}:00"


class Publisher:
    """The publish steps of one accepted run. ``submit`` runs a module in a compute job and returns its results
    (``workflow.submit_and_wait``); ``event`` records progress in the run's events."""

    def __init__(self, run: Path, config: dict, client, *, credentials: Path | None, submit: Callable[..., dict],
                 event: Callable[..., None], timeout: int, options: list[str] | None = None,
                 fetch: Callable[[str], bytes] | None = None):
        self.run, self.config, self.client = run, config, client
        self.credentials, self.submit, self.event, self.timeout = credentials, submit, event, timeout
        self.options = options or []
        self.fetch = fetch or (lambda url: discovery.fetch_public(url, max_bytes=2_000_000)[0])
        self.root = run / DIRECTORY
        self.collection = config.get("collection", "milp")
        self.library = self.root / "library" / self.collection
        generic_prompts.use_collection(self.collection)  # the formulation's prompts name the collection's form
        self.entry: Path | None = None
        self.measured = 0  # defaults jobs so far
        # An SDP's SDPA files are solved by BRISK, or by COPT when the run names it (``solvers.SDP_SOLVERS``).
        named = (config.get("solver") or {}).get("name")
        self.solver = (named if named in solvers.SDP_SOLVERS else "brisk") if self.collection == "sdp" else named or "scip"

    # ------------------------------------------------------------------ compute jobs
    def cpus(self) -> int:
        return max(1, min(JOB_CPUS, compute.settings(self.config)["max_cpus"]))

    def job(self, name: str, task: list[str], *, cpus: int, memory: str, seconds: float) -> dict:
        """Run ``python -m instance_factory.publish TASK`` in a compute job; its results."""
        directory = self.root / "jobs" / name
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir(parents=True)
        job_config = dict(self.config)
        compute.set_resources(job_config, cpus=cpus, memory=memory, time=_clock(seconds))
        _write(directory / "config.json", job_config)
        result = self.submit(directory, job_config, self.entry / "generator.py", max(self.timeout, int(seconds) + 3600),
                             module="instance_factory.publish",
                             module_args=[*task, "--run-dir", str(directory), "--entry", str(self.entry)])
        if not result.get("success"):
            error = result.get("error")
            raise RuntimeError(f"the {name} job failed: "
                               + (json.dumps(error)[:600] if error else str(result.get("compute_log_tail", ""))[-600:]))
        return result

    def measure(self, entry: Path, candidates: list[dict], work: Path, *, solver: str, limit: float,
                workers: int) -> list[dict]:
        """``defaults.measure`` in a compute job."""
        number, self.measured = self.measured, self.measured + 1
        path = self.root / "jobs" / f"defaults-{number}-candidates.json"
        _write(path, candidates)
        waves = math.ceil(len(candidates) * len(defaults.SEEDS) / workers)
        result = self.job(f"defaults-{number}", ["defaults", "--candidates", str(path), "--solver", solver,
                                                 "--limit", str(limit), "--workers", str(workers)],
                          cpus=workers, memory=f"{4 * workers}G",
                          seconds=waves * (limit + defaults.BUILD_SECONDS + 60) + 900)
        return result["measured"]

    # ------------------------------------------------------------------ steps
    def step_entry(self) -> str:
        meta = library.add(self.run, self.library)
        self.entry = self.library / meta["id"]
        return f"{meta['id']}"

    def step_data_rules(self) -> str:
        """The rules of the accepted generator as it is, written and checked against its code. Publishing never
        rewrites a generator its run validated; ``library datarules`` revises an entry on purpose."""
        meta = json.loads((self.entry / "metadata.json").read_text())
        source_run = publicize.source_run(self.entry) or self.run
        described = datarules.describe((self.entry / "generator.py").read_text(),
                                       json.loads((self.entry / "parameter_schema.json").read_text()),
                                       json.loads((source_run / "problem.json").read_text()),
                                       json.loads((source_run / "evidence" / "index.json").read_text()),
                                       datarules.numbers_of(source_run, meta)[0], self.client,
                                       stage="datarules_" + meta["family_id"][:60] + "_accepted",
                                       generation=datarules.generation_of(source_run))
        work = self.root / "data_rules"
        work.mkdir(parents=True, exist_ok=True)
        _write(work / "rules_check.json", described)
        datarules.keep(self.entry, described["data_rules"])
        return f"{len(described['data_rules'])} rules; generator unchanged"

    def imitated(self) -> dict | None:
        """The run's problem definition when the original instance's structure defines the problem."""
        path = self.run / definition.FILE
        defined = json.loads(path.read_text()) if path.is_file() else None
        return defined if imitation.is_imitation(defined) else None

    def step_level(self) -> str | None:
        problem = (json.loads((self.run / "problem.json").read_text()) if (self.run / "problem.json").is_file()
                   else self.config.get("problem") or {})
        imitated = self.imitated()
        # No available source defines the problem: its instances follow the original's structure, which is level Imitation.
        level = imitation.level(imitated) if imitated else levels.assign(self.entry, problem, self.client)
        if level is None:
            return None  # an entry without data rules has nothing to read a level from
        meta = json.loads((self.entry / "metadata.json").read_text())
        meta["level"] = level
        (self.entry / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
        return f"{site.LEVELS[level['level']][0]}: {level['reason'][:200]}"

    def step_formulation(self) -> str:
        formulation.describe(self.entry, self.client)
        formulation.typeset(self.entry, self.client)
        formulation.retitle(self.entry, self.client)
        return (formulation.current(self.entry) or {}).get("title") or "described"

    def step_defaults(self) -> str:
        if self.imitated():
            # An imitation keeps the defaults the reference fit gave it: the original instance's size.
            meta = json.loads((self.entry / "metadata.json").read_text())
            _write(self.entry / defaults.FILE, {"generator_sha256": meta["generator_sha256"], "chosen": None,
                                                "kept": "the original instance's size"})
            return "defaults kept at the original instance's size"
        workers = self.cpus()
        record = defaults.search_entry(self.entry, self.client, self.root / "defaults", solver=self.solver,
                                       workers=workers, measurer=self.measure)
        chosen = record["chosen"]
        return (f"{chosen['variables']:,} variables, median {chosen['median_seconds']:g} s with {self.solver}"
                + (f"; set {json.dumps(chosen['set'])}" if chosen["set"] else "; defaults kept"))

    def step_scale(self) -> str:
        self.job("scale", ["scale"], cpus=1, memory="32G", seconds=4 * 3600)
        ladder = json.loads((self.entry / scale.FILE).read_text())
        steps = ladder.get("steps") or []
        if not steps:
            raise RuntimeError("no step of the scale built: " + str(ladder.get("stopped")))
        return f"{len(steps)} steps up to x{steps[-1]['factor']:g}" + (f"; {ladder['stopped']}" if ladder.get("stopped") else "")

    def step_sizes(self) -> str:
        formula = sizes.write_formula(self.entry, self.client)
        return ", ".join(f"{key} {formula.get(key)}" for key in sizes.KEYS if formula.get(key))[:300]

    def step_reference(self) -> str | None:
        meta = json.loads((self.entry / "metadata.json").read_text())
        if meta.get("miplib_instance"):
            return None  # the MIPLIB instance page is the source
        # The source the problem was defined from, retrieved and quoted before any model, is the paper that states it.
        defined = meta.get("definition") or (definition.record(json.loads((self.run / definition.FILE).read_text()))
                                             if (self.run / definition.FILE).is_file() else None) or {}
        if defined.get("url") and defined.get("title") and defined.get("authors"):
            reference = {"authors": [name.split(",")[0] if "," in name else name.split()[-1]
                                     for name in defined["authors"] if isinstance(name, str) and name.split()],
                         "year": defined.get("year"), "title": defined["title"], "venue": "", "url": defined["url"],
                         "verified": "definition"}
            if not reference["year"]:
                reference = sources.dated(reference, self.fetch)  # a preprint or page: the published work's year
            _write(self.entry / "citation.json", reference)
            return sources.citation(reference)
        described = formulation.current(self.entry) or {}
        records = json.loads((self.entry / "evidence" / "index.json").read_text()) \
            if (self.entry / "evidence" / "index.json").is_file() else []
        prompt = generic_prompts.reference_prompt(
            json.loads((self.run / "problem.json").read_text()) if (self.run / "problem.json").is_file()
            else self.config.get("problem") or {},
            described.get("formulation_summary") or meta.get("formulation_summary") or "", records)
        feedback, why = "", ""
        for attempt in range(REFERENCE_ATTEMPTS):
            try:
                answer = self.client.call(f"publish_reference_{attempt}", generic_prompts.SYSTEM, prompt + feedback)
            except TruncatedOutput:
                continue
            verified, why = sources.verify(answer if isinstance(answer, dict) else {}, self.fetch)
            if verified:
                _write(self.entry / "citation.json", {**verified, "verified": "crossref",
                                                      "why": str(answer.get("why") or "")[:500]})
                return sources.citation(verified)
            feedback = generic_prompts.REFERENCE_MISMATCH.format(why=why)
        raise RuntimeError(f"no paper matched its Crossref record: {why}")

    def step_class(self) -> str:
        return classes.label(classes.choose(self.entry, self.client))

    def step_page(self) -> str:
        (self.entry / "README.md").write_text(library.card(self.entry))
        meta = json.loads((self.entry / "metadata.json").read_text())
        target = self.root / "site"
        if target.exists():
            shutil.rmtree(target)
        record = site.summary(self.entry, self.collection, base=f"{DIRECTORY}/site")
        site.write_files(self.entry, target, meta["family_id"])
        _write(target / "entry.json", record)
        return f"{DIRECTORY}/site/entry.json"

    # ------------------------------------------------------------------ all steps
    def newest_entry(self) -> Path | None:
        """The newest version of the run's entry (a data-rules revision adds one)."""
        versions = [path.parent for path in self.library.glob("*/*/metadata.json")]
        return max(versions, key=lambda path: json.loads((path / "metadata.json").read_text())["created_utc"],
                   default=None)

    def publish(self, start: str = STEPS[0], only: set[str] | None = None) -> dict:
        """Run the steps from ``start`` on, or only the steps in ``only``; an earlier publication's entry and report
        carry the steps it does not run."""
        earlier = json.loads((self.root / "report.json").read_text()) if (self.root / "report.json").is_file() else {}
        chosen = [name for name in STEPS if name in only] if only else list(STEPS[STEPS.index(start):])
        report = {"steps": [step for step in earlier.get("steps") or [] if step["step"] not in chosen]}
        if chosen[0] != "entry":
            self.entry = self.newest_entry()
        self.event(self.run, "publish_started", steps=chosen)
        for name in chosen:
            if self.entry is None and name != "entry":
                status, detail = "skipped", "no entry"
            else:
                try:
                    detail = getattr(self, f"step_{name}")()
                    status = "done" if detail is not None else "skipped"
                except Exception as exc:  # each step stands alone: the entry keeps what the earlier steps made
                    status, detail = "failed", f"{type(exc).__name__}: {exc}"[:1200]
                    (self.root / "errors").mkdir(parents=True, exist_ok=True)
                    (self.root / "errors" / f"{name}.txt").write_text(traceback.format_exc())
            report["steps"].append({"step": name, "status": status, "detail": detail})
            report["steps"].sort(key=lambda step: STEPS.index(step["step"]))
            _write(self.root / "report.json", report)
            self.event(self.run, "publish_step", step=name, status=status, detail=detail)
        report["entry"] = str(self.entry.relative_to(self.run)) if self.entry else None
        report["page"] = (self.root / "site" / "entry.json").is_file()
        _write(self.root / "report.json", report)
        self.event(self.run, "published", entry=report["entry"],
                   failed=[step["step"] for step in report["steps"] if step["status"] == "failed"])
        return report


# ---------------------------------------------------------------------- publishing a run again
def main(argv: list[str]) -> None:
    """``python -m instance_factory publish``: publish an accepted run again from a step."""
    from . import workflow
    from .llm import Client

    parser = argparse.ArgumentParser(prog="python -m instance_factory publish", description=main.__doc__)
    parser.add_argument("--run-dir", type=Path, required=True, help="An accepted workflow run")
    parser.add_argument("--from", dest="start", choices=STEPS,
                        help="First step to run (default: the first failed step of the last publication, else entry)")
    parser.add_argument("--failed", action="store_true",
                        help="Run only the steps that failed in the last publication and the steps that read what "
                             "they make (every later step after the data rules), then the page")
    parser.add_argument("--steps", help="Comma-separated steps to run, with the steps that read what they make and the "
                                         "page (for example level, after the level rules change)")
    parser.add_argument("--credentials", type=Path, help=machine.CREDENTIALS_HELP)
    parser.add_argument("--review-credentials", type=Path)
    parser.add_argument("--wait-timeout", type=int, default=3600)
    args = parser.parse_args(argv)
    run = args.run_dir.resolve()
    if not json.loads((run / "summary.json").read_text()).get("success"):
        parser.error(f"{run} is not an accepted run")
    report = json.loads((run / DIRECTORY / "report.json").read_text()) if (run / DIRECTORY / "report.json").is_file() else {}
    failed = {step["step"] for step in report.get("steps") or [] if step["status"] == "failed"}
    if args.failed and not failed:
        parser.error("no step of the last publication failed")
    named = {item.strip() for item in (args.steps or "").split(",") if item.strip()}
    if named - set(STEPS):
        parser.error("unknown steps: " + ", ".join(sorted(named - set(STEPS))))
    only = rerun(failed) if args.failed else rerun(named) if named else None
    start = args.start or next((step["step"] for step in report.get("steps") or [] if step["status"] == "failed"),
                               None) or ("entry" if not report else None)
    if start is None and only is None:
        parser.error("every step of the last publication succeeded; name a step with --from")
    compute.SANDBOX_MASKS[:] = [path.resolve() for path in (args.credentials, args.review_credentials) if path]
    config = json.loads((run / "config.json").read_text())
    client = Client(args.credentials, config.get("model") or "", run / "agent_trace")
    options = ["--wait-timeout", str(args.wait_timeout)] + (
        ["--review-credentials", str(args.review_credentials)] if args.review_credentials else [])
    report = Publisher(run, config, client, credentials=args.credentials, submit=workflow.submit_and_wait,
                       event=workflow.event, timeout=args.wait_timeout, options=options).publish(start or STEPS[0], only)
    for step in report["steps"]:
        print(f"{step['step']:<12} {step['status']:<8} {step.get('detail') or ''}")


# ---------------------------------------------------------------------- inside a compute job
def _job(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="python -m instance_factory.publish")
    parser.add_argument("task", choices=["defaults", "scale"])
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--entry", type=Path, required=True)
    parser.add_argument("--candidates", type=Path)
    parser.add_argument("--solver")
    parser.add_argument("--limit", type=float)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args(argv)
    (args.run_dir / "work").mkdir(parents=True, exist_ok=True)
    try:
        if args.task == "defaults":
            measured = defaults.measure(args.entry, json.loads(args.candidates.read_text()), args.run_dir / "work",
                                        solver=args.solver, limit=args.limit, workers=args.workers)
            result = {"success": True, "measured": measured}
        else:
            ladder = scale.measure_entry(args.entry, args.run_dir / "work")
            result = {"success": True, "steps": len(ladder["steps"]), "stopped": ladder.get("stopped")}
    except Exception as exc:
        result = {"success": False, "error": {"type": type(exc).__name__, "message": str(exc)[:2000]},
                  "traceback": traceback.format_exc()[-6000:]}
    _write(args.run_dir / "results.json", result)
    raise SystemExit(0 if result["success"] else 1)


if __name__ == "__main__":
    _job(sys.argv[1:])
