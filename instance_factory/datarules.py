"""Data rules of library entries: generate_data revised so every value has a basis.

``python -m instance_factory library datarules ENTRY... | --all --run-dir DIR`` revises each entry's accepted
generator and validates the revision as a new run. The agent gets the accepted run's task, specification, retrieved
sources (excerpts that favor data generation passages), the original MIPLIB instance's statistics beside those of the
generated instances (``features.coefficient_statistics``) and the generator. It returns generate_data revised so every
value follows, in this order, a generation rule the sources state, a distribution fitted to the original instance, or
a stated assumption, with build_model and everything it uses unchanged, and a list of the data rules with their
bases. The answer is checked: the module passes the static audit, build_model's closure is unchanged, every rule
names its basis, a quoted source sentence appears in the retrieved text, a fitted rule needs the original instance,
and changed defaults stay in their declared ranges. An answer that fails goes back with the problems.

The revision is staged as a run that ``workflow run --resume-from`` continues, so the usual review, crosscheck and
compute validation, with repairs, decide its acceptance. An accepted run is added to the library as the family's new
version, carrying its data rules and, when build_model is unchanged, the evaluation and the described formulation of
the version it revises.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import copy
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import codeparts, compute, definition, discovery, features, formulation, generic_prompts, library, publicize
from .llm import Client, TruncatedOutput, audit_code
from .mps import read_mps
from .reviews import shown_issues

ROOT = Path(__file__).resolve().parents[1]
ATTEMPTS = 3
EVIDENCE_BUDGET = 40000
BASES = ("parameter", "source", "fitted", "assumed")
QUOTE_CHARACTERS = 20  # the shortest quoted sentence checked against the sources, in letters and digits
CHECK_SEEDS = (1, 2)  # seeds the revised module must generate and build at its defaults before validation
BUILD_SECONDS = 300
DERIVED = ("problem", "instance", "family", "profile", "reference", "parameter_schema", "validation_profiles", "families")


# Quotes are compared as the problem definition compares them: by their letters and digits, ligatures unfolded and
# page breaks dropped (text extracted from a PDF splits, joins and hyphenates words and loses symbols).
_normal = definition._normal


def source_of(entry: Path) -> Path:
    """The run that built the entry, which holds its evidence and original instance (``publicize.source_run``)."""
    run = publicize.source_run(entry)
    if run is None:
        raise ValueError(f"{entry}: this machine has no record of the run that built it")
    return run


def numbers_of(run: Path, meta: dict) -> tuple[dict | None, dict | None, dict | None]:
    """The original instance's statistics, the accepted generator's (its first validation instance) and their
    distance; Nones where the run has no original instance or no instance."""
    references = sorted((run / "reference").glob("*.mps*"))
    original = None
    if references:
        try:
            original = features.coefficient_statistics(
                read_mps(references[0], max_nonzeros=features.STATISTICS_MAX_NONZEROS))
        except ValueError:  # an original past the limit: its numbers stay unknown
            original = None
    summary = json.loads((run / "summary.json").read_text())
    generated = None
    for item in summary.get("instances") or []:
        path = Path(item["directory"]) / "model_structure.json"
        if (item.get("manifest") or {}).get("generator_sha256") == meta["generator_sha256"] and path.is_file():
            generated = features.coefficient_statistics(json.loads(path.read_text()))
            break
    distance = features.coefficient_distance(original, [generated]) if original and generated else None
    return original, generated, distance


def problems(answer: dict, before: str, schema: list[dict], sources: str, original: bool) -> list[str]:
    """What keeps a revision from standing: the code, the frozen model, the rules' bases and the defaults."""
    found = []
    code = answer.get("python_code")
    if not isinstance(code, str) or "def generate_data" not in code:
        return ["python_code must be the complete module"]
    try:
        audit_code(code, schema=schema, data_fields="DATA_FIELDS" in before)
    except (ValueError, SyntaxError) as error:
        found.append(f"the static audit rejects the module: {str(error)[:400]}")
        return found
    changed = codeparts.frozen_changes(before, code)
    if changed:
        found.append("build_model must stay as it is, but these of its definitions changed: " + ", ".join(changed[:12]))
    rules = answer.get("data_rules")
    if not isinstance(rules, list) or not rules or not all(isinstance(rule, dict) for rule in rules):
        found.append("data_rules must be a nonempty list of {field, rule, basis, evidence}")
        rules = []
    text = definition.source_text(sources)
    identifier = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
    fields = {token for rule in rules for token in identifier.findall(str(rule.get("field") or ""))}
    for rule in rules:
        basis, evidence = rule.get("basis"), str(rule.get("evidence") or "")
        name = str(rule.get("field") or "?")
        if basis not in BASES or not str(rule.get("rule") or "").strip() or not evidence.strip():
            found.append(f"the rule for {name} needs rule, evidence and a basis among {', '.join(BASES)}")
        elif basis == "parameter":
            # A parameter rule computes its field without a random draw from parameters or from other data fields.
            inputs = [item["name"] for item in schema] + sorted(fields - set(identifier.findall(name)))
            if not any(re.search(rf"\b{re.escape(item)}\b", f"{rule.get('rule')} {evidence}") for item in inputs):
                found.append(f"the rule for {name} has basis parameter but names no parameter of the schema and no "
                             "other data field it is computed from; a constant written in the code is no parameter: "
                             "its basis is source, quoting the sentence that gives it, or assumed")
        elif basis == "source":
            quoted = re.findall(r"[\"“]([^\"”]+)[\"”]", evidence) or [re.split(r"\s+https?://", evidence)[0]]
            quote = max(quoted, key=len)
            parts = [part for part in re.split(r"\s*(?:\.\.\.|…)\s*", quote) if part.strip()]
            if not definition.in_source(quote, text) and len(parts) > 1 and all(definition.in_source(part, text)
                                                                                 for part in parts):
                found.append(f"the passages the quote for {name} joins by an ellipsis are each in the retrieved "
                             f"sources, but in another order: {quote[:160]!r}; quote them in the order the source gives, "
                             "or quote one of them")
            elif not definition.in_source(quote, text):
                near = definition.closest(quote, sources)
                found.append(f"the quoted source sentence for {name} is not in the retrieved sources word for word: "
                             f"{quote[:160]!r} (quote one contiguous passage of the evidence exactly; a value read from "
                             "the original instance's statistics is fitted, and a parameter's value is parameter)"
                             + (f"; the closest passage in the sources reads: {near[:300]!r}" if near else ""))
        elif basis == "fitted" and not original:
            found.append(f"the rule for {name} is fitted, but this task has no original instance to fit; use a source "
                         "rule or an assumption")
    defaults = answer.get("parameter_defaults") or {}
    entries = {item["name"]: item for item in schema}
    for name, value in defaults.items() if isinstance(defaults, dict) else []:
        item = entries.get(name)
        if item is None:
            found.append(f"parameter_defaults names {name}, which is not a parameter")
        elif isinstance(value, (int, float)) and not isinstance(value, bool) and (
                item.get("minimum") is not None and value < item["minimum"]
                or item.get("maximum") is not None and value > item["maximum"]):
            found.append(f"the default {name}={value} leaves its declared range {item.get('minimum')}–{item.get('maximum')}")
    return found


def _check(path: Path, profile: dict, seed: int) -> dict:
    """Inside the sandbox: generate and build one model with a module; its size."""
    spec = importlib.util.spec_from_file_location("revised_generator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    model = module.build_model(module.generate_data(seed, copy.deepcopy(profile)))
    return {"variables": model.getNVars(), "constraints": model.getNConss()}


def build_problems(code: str, schema: list[dict], defaults: dict, work: Path) -> list[str]:
    """Whether the revised module generates and builds at its defaults for CHECK_SEEDS, in the sandbox: the error of
    the first seed that fails, with the end of its traceback."""
    folder = work / "check"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "generator.py").write_text(code)
    profile = {item["name"]: item.get("default") for item in schema} | defaults
    wrapper = compute.sandbox_script(folder, {})
    sandbox = ["unshare", "--user", "--map-root-user", "--net", "--mount", "--fork", "bash", str(wrapper)] if wrapper else []
    for seed in CHECK_SEEDS:
        command = [*sandbox, sys.executable, "-m", "instance_factory.datarules", "--check", str(folder / "generator.py"),
                   json.dumps(profile), str(seed)]
        try:
            done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=BUILD_SECONDS)
        except subprocess.TimeoutExpired:
            return [f"generate_data and build_model take longer than {BUILD_SECONDS} s at the defaults (seed {seed})"]
        if done.returncode != 0:
            lines = [line.strip() for line in done.stderr.strip().splitlines() if line.strip()] or ["no output"]
            return [f"the module fails at the defaults with seed {seed}: " + " / ".join(lines[-3:])[:600]]
    return []


def revise(entry: Path, client, *, attempts: int = ATTEMPTS, work: Path | None = None) -> dict:
    """The agent's revision of an entry's generate_data that passes the checks (with ``work``, also the build at the
    defaults): the answer, with the statistics."""
    meta = json.loads((entry / "metadata.json").read_text())
    run = source_of(entry)
    before = (entry / "generator.py").read_text()
    schema = json.loads((entry / "parameter_schema.json").read_text())
    plan = json.loads((run / "specification.json").read_text())
    records = json.loads((run / "evidence/index.json").read_text())
    sources = "\n".join(Path(record["text_path"]).read_text(errors="replace") for record in records
                        if record.get("text_path") and Path(record["text_path"]).is_file())
    original, generated, distance = numbers_of(run, meta)
    prompt = generic_prompts.data_rules_prompt(json.loads((run / "problem.json").read_text()), plan, schema, before,
                                               discovery.context(records, EVIDENCE_BUDGET), original, generated, distance,
                                               generation_of(run))
    thinking = getattr(client, "supports_thinking", False)
    stage = "datarules_" + meta["family_id"][:80]
    feedback, found = "", []
    for attempt in range(attempts):
        try:
            answer = client.call(f"{stage}_{attempt}", generic_prompts.SYSTEM, prompt + feedback, thinking=thinking)
        except TruncatedOutput:
            feedback = generic_prompts.COMPACT_RETRY
            continue
        code = answer.get("python_code") if isinstance(answer, dict) else None
        if isinstance(code, str) and "def build_model" in code:
            try:  # build_model as the agent retyped it gives way to the frozen one, exactly as it was
                answer["python_code"] = codeparts.restore(before, code)
            except (SyntaxError, ValueError):
                pass  # problems() reports the module
        found = problems(answer, before, schema, sources, original is not None)
        if not found and work is not None:
            found = build_problems(answer["python_code"], schema, answer.get("parameter_defaults") or {}, work)
        if not found:
            return {"answer": answer, "original": original, "generated": generated, "distance": distance}
        feedback = generic_prompts.MISMATCH.format(problems="; ".join(found)[:4000])
    raise ValueError(f"{meta['id']}: no revision passed the checks after {attempts} answers"
                     + (": " + "; ".join(found)[:600] if found else " (output cut off)"))


def generation_of(run: Path) -> list[dict]:
    """The generation rules of a run's problem definition: how its sources generate the problem's data."""
    path = run / "problem_definition.json"
    return definition.generation_rules(json.loads(path.read_text())) if path.is_file() else []


def describe(code: str, schema: list[dict], problem: dict, records: list[dict], original: dict | None, client, *,
             stage: str, attempts: int = ATTEMPTS, generation: list | None = None) -> dict:
    """Data rules written for a final generator and checked against its code by a second reading: the rules, with the
    check that approved them. Validation repairs may change generate_data after a revision's rules were written, and an
    author misreads its own code, so the rules an entry keeps come from here."""
    sources = "\n".join(Path(record["text_path"]).read_text(errors="replace") for record in records
                        if record.get("text_path") and Path(record["text_path"]).is_file())
    prompt = generic_prompts.data_rules_describe_prompt(problem, schema, code, discovery.context(records, EVIDENCE_BUDGET),
                                                        original, generation)
    feedback, found = "", []
    for attempt in range(attempts):
        try:
            answer = client.call(f"{stage}_rules_{attempt}", generic_prompts.SYSTEM, prompt + feedback)
        except TruncatedOutput:
            feedback = generic_prompts.COMPACT_RETRY
            continue
        rules = answer.get("data_rules") if isinstance(answer, dict) else None
        found = problems({"python_code": code, "data_rules": rules}, code, schema, sources, original is not None)
        if not found:
            check = client.call(f"{stage}_rules_check_{attempt}", generic_prompts.SYSTEM,
                                generic_prompts.rules_review_prompt(code, schema, rules))
            check = shown_issues(check if isinstance(check, dict) else {})
            if check["approved"]:
                return {"data_rules": rules, "check": check}
            found = [json.dumps(issue, ensure_ascii=False) for issue in check["issues"]]
        feedback = generic_prompts.MISMATCH.format(problems="; ".join(found)[:12000]) + (
            generic_prompts.RULES_KEPT.format(rules=json.dumps(rules, ensure_ascii=False)[:20000])
            if isinstance(rules, list) and rules else "")
    raise ValueError(f"no data rules matched the generator after {attempts} answers"
                     + (": " + "; ".join(found)[:600] if found else " (output cut off)"))


def stage(entry: Path, revision: dict, work: Path) -> Path:
    """A run directory holding the revised module as its latest attempt, for ``workflow run --resume-from``, with the
    accepted run's task, configuration, evidence and reference, and the specification's data recipe replaced by the
    data rules."""
    run, answer = source_of(entry), revision["answer"]
    staged = work / "staged"
    if staged.exists():
        shutil.rmtree(staged)
    (staged / "attempt_0").mkdir(parents=True)
    (staged / "attempt_0/generator.py").write_text(answer["python_code"])
    for name in ("config.json", "problem.json", "source_registry.json", "discovery.json", "skills.json", "reference.json",
                 "problem_definition.json"):
        if (run / name).is_file():
            shutil.copy2(run / name, staged / name)
    shutil.copytree(run / "evidence", staged / "evidence")
    schema = json.loads((entry / "parameter_schema.json").read_text())
    defaults = answer.get("parameter_defaults") or {}
    schema = [{**item, "default": defaults[item["name"]]} if item["name"] in defaults else item for item in schema]
    (staged / "parameter_schema.json").write_text(json.dumps(schema, indent=2))
    plan = json.loads((run / "specification.json").read_text())
    plan["data_recipe"] = [f"{rule['field']}: {rule['rule']} [{rule['basis']}: {rule['evidence']}]" for rule in answer["data_rules"]]
    plan["data_rules"] = answer["data_rules"]
    (staged / "specification.json").write_text(json.dumps(plan, indent=2))
    config = json.loads((run / "config.json").read_text())
    (work / "base-config.json").write_text(json.dumps({key: value for key, value in config.items() if key not in DERIVED},
                                                      indent=2))
    (work / "problem.json").write_text(json.dumps(config["problem"], indent=2))
    (work / "revision.json").write_text(json.dumps({**revision, "answer": {key: value for key, value in answer.items()
                                                                          if key != "python_code"}}, indent=2))
    return staged


def validate(work: Path, credentials: Path | None, options: list[str] | None = None) -> Path:
    """The staged revision continued by the workflow (review, crosscheck, compute validation, repairs), with further
    workflow ``options``: its run. The run of an earlier attempt stays beside it as ``run-1``, ``run-2``, ... with its
    log. Without ``credentials`` the run takes the default provider, as this process does."""
    target = work / "run"
    if target.exists():
        number = 1
        while (work / f"run-{number}").exists():
            number += 1
        target.rename(work / f"run-{number}")
        if (work / "run.log").exists():
            (work / "run.log").rename(work / f"run-{number}.log")
    command = [sys.executable, "-m", "instance_factory", "run", "--config", str(work / "base-config.json"),
               "--problem-file", str(work / "problem.json"), *(["--credentials", str(credentials)] if credentials else []),
               "--run-dir", str(target),
               "--resume-from", str(work / "staged"), *(options or [])]
    with (work / "run.log").open("w") as log:
        subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    return target


def keep(entry: Path, rules: list[dict]) -> dict:
    """Rules written for an entry's accepted generator and checked against it, given to the entry in place, with the
    distance of its numbers from the original instance's that its run measured."""
    meta = json.loads((entry / "metadata.json").read_text())
    run = publicize.source_run(entry)
    summary_path = (run if run else entry) / "summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.is_file() else {}
    meta.update(data_rules=rules, data_fidelity=(summary.get("fidelity") or {}).get("numbers"))
    (entry / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def add(entry: Path, run: Path, revision: dict, library_dir: Path) -> dict:
    """The accepted revision as the family's new version, with its data rules and, while build_model is unchanged, the
    evaluation of the version it revises. A revision that kept the module as it was gives the entry its rules (and the
    run's defaults) in place."""
    meta = json.loads((entry / "metadata.json").read_text())
    code = (run / "generator.py").read_text()
    same_model = not codeparts.frozen_changes((entry / "generator.py").read_text(), code)
    summary = json.loads((run / "summary.json").read_text())
    rules = {"data_rules": revision["answer"]["data_rules"],
             "data_fidelity": (summary.get("fidelity") or {}).get("numbers")}
    if hashlib.sha256(code.encode()).hexdigest() == meta["generator_sha256"]:
        schema = json.loads((run / "parameter_schema.json").read_text())
        (entry / "parameter_schema.json").write_text(json.dumps(schema, indent=2) + "\n")
        meta.update(rules, parameter_schema=schema)
        (entry / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
        return meta
    extra = {"problem_class": meta.get("problem_class"), "revises": meta["id"], **rules}
    if same_model and meta.get("evaluation"):
        extra["evaluation"] = meta["evaluation"]
    added = library.add(run, library_dir, family=meta["family_id"], extra=extra)
    if same_model:
        carry_formulation(formulation.current(entry), library_dir / added["id"], rules["data_rules"])
    return added


def carry_formulation(described: dict | None, entry: Path, rules: list[dict]) -> bool:
    """The described and typeset formulation of the version a revision keeps build_model from, for the new version:
    the same model in the same notation, with the revision's rules as its data recipe."""
    if not described:
        return False
    sha = json.loads((entry / "metadata.json").read_text())["generator_sha256"]
    record = {**described, "generator_sha256": sha, "data_recipe": [f"{rule['field']}: {rule['rule']}" for rule in rules]}
    (entry / "formulation.json").write_text(json.dumps(record, indent=2) + "\n")
    return True


def revise_entries(chosen: list[Path], credentials: Path | None, run_dir: Path, library_dir: Path, *,
                   concurrency: int = 4) -> list[str]:
    """Revise, validate and add each entry; the ids of the entries without an accepted revision."""
    failed = []

    def one(entry: Path) -> None:
        meta = json.loads((entry / "metadata.json").read_text())
        work = run_dir.resolve() / meta["family_id"]
        work.mkdir(parents=True, exist_ok=True)
        try:
            client = Client(credentials, meta.get("model") or "", work / "agent_trace")
            revision = revise(entry, client, work=work)
            stage(entry, revision, work)
            run = validate(work, credentials)
            summary = json.loads((run / "summary.json").read_text()) if (run / "summary.json").is_file() else {}
            if not summary.get("success"):
                raise ValueError(f"the revised run was not accepted ({summary.get('status') or 'no summary'}); see {run}")
            added = add(entry, run, revision, library_dir)
            print(f"{meta['id']}: " + ("data rules added; the module stays as it was" if added["id"] == meta["id"]
                                       else f"revised as {added['id']}"), flush=True)
        except (ValueError, RuntimeError, OSError, KeyError) as exc:
            failed.append(meta["id"])
            print(f"{meta['id']}: not revised: {exc}", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max(1, concurrency)) as pool:
        list(pool.map(one, chosen))
    return sorted(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", nargs=3, metavar=("MODULE", "PROFILE", "SEED"), required=True)
    args = parser.parse_args()
    path, profile, seed = args.check
    print(json.dumps(_check(Path(path), json.loads(profile), int(seed))))
