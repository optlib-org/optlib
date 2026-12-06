"""The level of a library entry: how its instances are made (``site.LEVELS``).

Two judgments decide it. Are the instance's objects genuine: does every composite object (a crew pairing, a route, a
cutting pattern), built from primitive objects (flights, customers, items), meet the conditions that define it, on the
instance's own data? Is the instance derived from a simulated real-world scenario, whose rules produce the model's
objects and numbers? 3 Imitation when some composite object is not genuine (pairings formed from random sets of flight
legs that carry no airports or times); otherwise 1 Scenario when it is derived from a scenario (flights between airports
at times, pairings assembled by the duty rules, costs by the pay rules), and 2 Synthetic when it comes from a random
model or a mathematical construction.

A model call reads the entry's task, model summary, checked data rules and generate_data and answers both judgments,
the level and a reason for the problem's page; the level must follow from the judgments, and a scenario names the data
rules that build it and the data derived from it. The objects the problem definition lists are judged by the
independent object check (``generic_worker._problem_check``), when the validated instances passed it. A level stands
when two readings agree.

``python -m instance_factory levels --library DIR [family ...]`` assigns the level of installed entries again.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import json
import re
from pathlib import Path

from . import generic_prompts, machine
from .llm import TruncatedOutput

ATTEMPTS = 3
VOTES = 3  # readings of the level, until two agree
REASON_CHARACTERS = 700
CODE_CHARACTERS = 40000  # of generate_data, shown to the level call


def problems(answer: dict, rules: list[dict], checked: list[str] | None = None) -> list[str]:
    """What keeps a proposed level from standing, given the entry's data rules and the kinds of objects an independent
    check found genuine on the validated instances (``checked``)."""
    if not isinstance(answer, dict):
        return ["return a JSON object"]
    found, level = [], answer.get("level")
    if level not in (1, 2, 3):
        found.append("level must be 1, 2 or 3")
    reason = str(answer.get("reason") or "").strip()
    if not reason or len(reason) > REASON_CHARACTERS:
        found.append(f"reason must be one or two sentences, at most {REASON_CHARACTERS} characters")
    words = [word for word in generic_prompts.LEVEL_WORDS if re.search(rf"\b{word}\b", reason, re.I)]
    if words:
        found.append("reason must be plain words for a reader, without " + ", ".join(words))
    bases = {str(rule.get("field")): rule.get("basis") for rule in rules if isinstance(rule, dict)}
    identifiers = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")

    def parts(text: str) -> set[str]:
        """The identifiers of a text, a dotted one also by each part (feasibility_witness.x_1 by feasibility_witness)."""
        found_parts = set()
        for token in identifiers.findall(text):
            found_parts |= {token, *token.split(".")}
        return found_parts - {"and", "or", ""}

    def rule_of(name: str) -> str | None:
        """The data rule a named field belongs to: the rule of that name, or the one whose field names every
        identifier the name holds ("min_cap1 and min_cap2" belongs to the rule of "min_cap1, min_cap2")."""
        if name in bases:
            return name
        tokens = set(identifiers.findall(name)) - {"and", "or"}
        return next((field for field in bases if tokens and tokens <= parts(field)), None)

    def named(key: str) -> tuple[list[str], list[str]]:
        """The rules an answer key names, and the names without a rule."""
        listed = answer.get(key) or []
        names = [str(item.get("field") if isinstance(item, dict) else item)
                 for item in (listed if isinstance(listed, list) else [listed])]
        return ([rule_of(name) for name in names if rule_of(name) is not None],
                [name for name in names if rule_of(name) is None])

    # The level follows from the answer's two judgments: a composite object that is not genuine makes an Imitation;
    # otherwise a simulated real-world scenario makes a Scenario, anything else a Synthetic instance.
    objects = answer.get("objects")
    if not isinstance(objects, list) or not all(isinstance(item, dict) and str(item.get("kind") or "").strip()
                                                 and isinstance(item.get("genuine"), bool) for item in objects):
        found.append("objects must list each composite object kind as {kind, genuine: boolean, conditions}")
        objects = []
    unexplained = [str(item["kind"]) for item in objects if not str(item.get("conditions") or "").strip()]
    if unexplained:
        found.append("conditions must state, for " + ", ".join(unexplained) + ", the defining conditions generate_data "
                     "enforces or why it does not")
    scenario = answer.get("scenario")
    if not isinstance(scenario, bool):
        found.append("scenario must be true or false")
    # What the independent object check verified on the validated instances is a fact, not a judgment.
    overruled = [str(item["kind"]) for item in objects if item.get("genuine") is False and any(
        kind.lower() in str(item["kind"]).lower() or str(item["kind"]).lower() in kind.lower() for kind in checked or [])]
    if overruled:
        found.append("the independent object check found every " + ", ".join(overruled) + " genuine on the validated "
                     "instances: they meet the conditions the problem definition states")
    follows = 3 if any(item.get("genuine") is False for item in objects) else 1 if scenario is True else 2
    if level in (1, 2, 3) and isinstance(scenario, bool) and level != follows:
        found.append(f"level {level} does not follow from objects and scenario, which give level {follows}")
    application, _ = named("application_rules")
    derived, _ = named("derived_rules")
    if scenario is True and not (application and derived):
        found.append("a scenario names, by the fields of their data rules, the rules that build it (application_rules) "
                     "and the data of the model derived from it (derived_rules)")
    return found


def _generate_data(entry: Path) -> str:
    """The generator's generate_data function, as the level call reads it."""
    code = (entry / "generator.py").read_text() if (entry / "generator.py").is_file() else ""
    start = code.find("def generate_data")
    if start < 0:
        return code[:CODE_CHARACTERS]
    end = code.find("\ndef build_model", start)
    return code[start:end if end > start else None][:CODE_CHARACTERS]


def _answer(prompt: str, rules: list[dict], client, attempts: int, stage: str, checked: list[str] | None = None) -> dict:
    """One level that passes the checks, asked up to ``attempts`` times."""
    feedback, found = "", []
    for attempt in range(attempts):
        try:
            answer = client.call(f"{stage}{attempt}", generic_prompts.SYSTEM, prompt + feedback)
        except TruncatedOutput:
            feedback = generic_prompts.COMPACT_RETRY
            continue
        found = problems(answer, rules, checked)
        if not found:
            return {"level": answer["level"], "reason": str(answer["reason"]).strip()}
        feedback = generic_prompts.MISMATCH.format(problems="; ".join(found)[:3000])
    raise ValueError(f"no level passed the checks after {attempts} answers"
                     + (": " + "; ".join(found)[:600] if found else " (output cut off)"))


def checked_objects(entry: Path) -> list[str]:
    """The kinds of the definition's objects that the independent check found genuine on every validated instance."""
    defined = entry / "problem_definition.json"
    summary = entry / "summary.json"
    if not (defined.is_file() and summary.is_file()):
        return []
    kinds = [str(item.get("kind")) for item in (json.loads(defined.read_text()).get("objects") or [])
             if isinstance(item, dict) and item.get("kind")]
    check = (json.loads(summary.read_text()).get("problem_check") or {}).get("objects")
    return kinds if kinds and isinstance(check, dict) and check.get("count") == 0 else []


# A problem no retrieved document defines is defined by the task's own description: level Imitation.
TASK_DEFINED = {"level": 3, "reason": "No available source defines this problem; its own problem statement does."}


def assign(entry: Path, problem: dict, client, *, attempts: int = ATTEMPTS, votes: int = VOTES) -> dict | None:
    """The entry's level and the reason its page shows, as ``metadata.json`` keeps them under ``level``; None when the
    entry has no data rules to read. A level is a judgment that can differ between two readings: it is asked until two
    readings agree, at most ``votes`` times, and the most common level stands (Synthetic when all differ). A problem
    the task's own description defines is Imitation without a reading."""
    meta = json.loads((entry / "metadata.json").read_text())
    rules = meta.get("data_rules") or []
    if not rules:
        return None
    if (meta.get("definition") or {}).get("relation") == "task":
        return dict(TASK_DEFINED)  # no source states the conditions its objects meet
    checked = checked_objects(entry)
    prompt = generic_prompts.level_prompt(problem, str(meta.get("formulation_summary") or ""), rules,
                                          _generate_data(entry), checked)
    answers, errors = [], []
    for vote in range(votes):
        try:
            answers.append(_answer(prompt, rules, client, attempts, f"publish_level_{vote}_", checked))
        except ValueError as exc:
            errors.append(str(exc))
        counts = collections.Counter(answer["level"] for answer in answers)
        if counts and counts.most_common(1)[0][1] >= 2:
            break
    if not answers:
        raise ValueError(errors[-1] if errors else "no level")
    counts = collections.Counter(answer["level"] for answer in answers)
    level, count = counts.most_common(1)[0]
    if count == 1 and len(answers) > 1:
        level = 2 if 2 in counts else answers[0]["level"]
    return next(answer for answer in answers if answer["level"] == level)


def main(argv: list[str]) -> None:
    """``python -m instance_factory levels``: assign the level of installed library entries again."""
    from . import library
    from .llm import Client

    parser = argparse.ArgumentParser(prog="python -m instance_factory levels", description=main.__doc__)
    parser.add_argument("--library", type=Path, required=True, help="A collection directory, such as library/milp")
    parser.add_argument("families", nargs="*", help="Families to assign (default: every family)")
    parser.add_argument("--credentials", type=Path, help=machine.CREDENTIALS_HELP)
    parser.add_argument("--trace", type=Path, required=True, help="Directory for the model calls' traces")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)
    entries = sorted(path.parent for path in args.library.glob("*/*/metadata.json")
                     if not args.families or path.parent.parent.name in args.families)

    def one(entry: Path) -> str:
        meta = json.loads((entry / "metadata.json").read_text())
        config = json.loads((entry / "config.json").read_text()) if (entry / "config.json").is_file() else {}
        problem = json.loads((entry / "problem.json").read_text()) if (entry / "problem.json").is_file() else {}
        client = Client(args.credentials, config.get("model") or meta.get("model") or "", args.trace / meta["family_id"])
        try:
            level = assign(entry, problem, client)
        except ValueError as exc:
            return f"{meta['family_id']}: failed: {exc}"[:300]
        if level is None:
            return f"{meta['family_id']}: no data rules"
        before = (meta.get("level") or {}).get("level")
        meta["level"] = level
        (entry / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
        return f"{meta['family_id']}: {before} -> {level['level']}: {level['reason'][:160]}"

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for line in pool.map(one, entries):
            print(line, flush=True)
    library.rebuild_index(args.library)
    library.write_cards(args.library)
