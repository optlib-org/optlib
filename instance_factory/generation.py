"""Generation rules for an accepted run: how its sources generate the problem's data, added to the problem definition
that its data-rules revision reads.

``python -m instance_factory generation --run-dir RUN`` asks which rules the retrieved sources state for the data of
the problem's test instances, for the newest version of the run's entry, and checks their fields and quotes as the
definition step does (``definition.problems``). When the answer names searches, because the evidence states no rule
for some data field, they run once as a discovery round that keeps the evidence, and rules are asked for the fields
still without one; a later round never replaces an earlier round's rule. The rules go into the definition the
entry was built from (the original kept as ``problem_definition.before-generation.json``). ``publish --run-dir RUN
--from data_rules`` then revises generate_data to follow them, with the accepted model unchanged.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

from . import definition, discovery, generic_prompts, machine, publicize
from .llm import TruncatedOutput

TRIES, ROUNDS = 5, 2
BACKUP = "problem_definition.before-generation.json"
_RULE = re.compile(r"(?:the quote for |the source of )?generation(?: rule \d+| must)")


def _problems(answer: dict, texts: dict[str, str], task: dict) -> list[str]:
    """What keeps the answer's generation rules from standing (the rest of the definition was accepted before)."""
    return [item for item in definition.problems(answer, texts, task) if _RULE.match(item)]


def source_run(run: Path) -> Path:
    """The run whose definition and evidence the newest version of the run's entry was built from: the staged run of
    its data-rules revision, or the run itself."""
    versions = [path.parent for path in (run / "publish" / "library").glob("*/*/*/metadata.json")]
    newest = max(versions, key=lambda path: json.loads((path / "metadata.json").read_text())["created_utc"],
                 default=None)
    built = (publicize.source_run(newest) or run) if newest else run
    return built if (built / definition.FILE).is_file() else run


def rules(source: Path, client, *, extend=discovery.extend) -> tuple[dict, list[dict], int]:
    """The definition in ``source`` with the generation rules that stand, the evidence (with what a search added) and
    the number of searches run."""
    problem = json.loads((source / "problem.json").read_text())
    defined = json.loads((source / definition.FILE).read_text())
    records = json.loads((source / "evidence" / "index.json").read_text())
    kept, searched, calls = [], 0, 0
    for round_ in range(ROUNDS):
        texts = definition.sources(records)
        covered = sorted({str(field) for rule in kept for field in rule.get("fields") or []})
        # The passages on instance generation come first: general excerpts of many documents can leave them out.
        found = discovery.passages(records)
        evidence = ("PASSAGES ON HOW THE DOCUMENTS GENERATE INSTANCES:\n" + found + "\n\nEXCERPTS:\n" if found else "") \
            + discovery.context(records, 60000 - len(found))
        prompt = generic_prompts.generation_prompt(problem, defined, evidence, covered)
        feedback, answer, merged = "", {}, {**defined, "ready": True, "generation": []}
        for _ in range(TRIES):
            try:
                answer = client.call(f"05_generation_{calls}", generic_prompts.SYSTEM, prompt + feedback, max_tokens=8000)
            except TruncatedOutput:
                feedback = generic_prompts.COMPACT_RETRY
                continue
            finally:
                calls += 1
            found = answer.get("generation") if isinstance(answer, dict) else None
            merged = definition.attribute({**defined, "ready": True, "generation": found if isinstance(found, list) else []},
                                          texts)
            wrong = _problems(merged, texts, problem)
            if not wrong:
                break
            standing = [name for name in definition.standing(merged, texts, problem) if name.startswith("generation")]
            feedback = generic_prompts.DEFINITION_MISMATCH.format(problems="; ".join(wrong)[:3000]) + (
                generic_prompts.DEFINITION_KEPT.format(kept=", ".join(standing)) if standing else "")
        merged = definition.without_failing_rules(merged, texts, problem)
        # A later round adds rules for the fields still without one; it never replaces an earlier round's rule.
        kept += [rule for rule in merged["generation"] if not {str(field) for field in rule.get("fields") or []} & set(covered)]
        wanted = answer.get("search") if isinstance(answer, dict) and isinstance(answer.get("search"), dict) else {}
        plan = {"queries": [item for item in wanted.get("queries") or [] if isinstance(item, str)][:3],
                "candidate_urls": [item for item in wanted.get("candidate_urls") or [] if isinstance(item, str)][:3]}
        # The answer asks for searches when the evidence states no rule for some data field: they run once, also
        # when other fields have rules (a paper that generates its instances "as in [12]" leaves some to [12]).
        if round_ + 1 == ROUNDS or not (plan["queries"] or plan["candidate_urls"]):
            break
        extended = extend(problem, plan, source, records,
                          web=client.web_search if getattr(client, "can_search", False) else None)
        searched += 1
        if len(extended) == len(records):
            break
        records = extended
    return {**defined, "generation": kept}, records, searched


def write(source: Path, run: Path, defined: dict) -> None:
    """The definition with its rules, in the run the entry was built from and in the accepted run; the first original
    is kept beside each."""
    for folder in dict.fromkeys([source, run]):
        path = folder / definition.FILE
        if path.is_file() and not (folder / BACKUP).is_file():
            shutil.copy2(path, folder / BACKUP)
        path.write_text(json.dumps(defined, indent=2, ensure_ascii=False))


def main(argv: list[str]) -> None:
    """``python -m instance_factory generation``: add the sources' generation rules to an accepted run's definition."""
    from .llm import Client

    parser = argparse.ArgumentParser(prog="python -m instance_factory generation", description=main.__doc__)
    parser.add_argument("--run-dir", type=Path, required=True, help="An accepted and published workflow run")
    parser.add_argument("--credentials", type=Path, help=machine.CREDENTIALS_HELP)
    args = parser.parse_args(argv)
    run = args.run_dir.resolve()
    source = source_run(run)
    if not (source / definition.FILE).is_file():
        parser.error(f"{run} has no problem definition")
    config = json.loads((run / "config.json").read_text())
    client = Client(args.credentials, config.get("model") or "", run / "agent_trace")
    defined, records, searched = rules(source, client)
    write(source, run, defined)
    fields = sorted({str(field) for rule in defined["generation"] for field in rule.get("fields") or []})
    print(json.dumps({"rules": len(defined["generation"]), "fields": fields, "searches": searched,
                      "evidence": len(records), "definition": str(source / definition.FILE)}))
