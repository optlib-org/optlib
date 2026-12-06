"""Problem-class knowledge for the calls that write the specification and the generator.

Each file in ``skills/`` covers one class of problems: a front matter with ``name`` and ``description``
(when the entry applies), then the body: standard formulations, data recipes that keep instances hard,
ways to plant a feasible solution, and common mistakes. The discovery call picks the entries that fit the
task; their bodies go into the specification, implementation and repair prompts. The review and the
crosscheck never see them, so the checks stay independent of this knowledge.
"""
from __future__ import annotations

import re
from pathlib import Path

DIRECTORY = Path(__file__).with_name("skills")
MAX_SELECTED = 2
_FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def catalog() -> dict[str, dict]:
    """name -> {description, body} for every skill file."""
    entries = {}
    for path in sorted(DIRECTORY.glob("*.md")):
        text = path.read_text()
        match = _FRONT.match(text)
        if not match:
            raise ValueError(f"{path.name} has no front matter")
        fields = dict(line.split(":", 1) for line in match.group(1).splitlines() if ":" in line)
        name, description = fields.get("name", "").strip(), fields.get("description", "").strip()
        if name != path.stem or not description:
            raise ValueError(f"{path.name} needs name: {path.stem} and a description")
        entries[name] = {"description": description, "body": text[match.end():].strip()}
    return entries


def index() -> str:
    """The catalog as the discovery call sees it: one line per skill."""
    return "\n".join(f"- {name}: {entry['description']}" for name, entry in catalog().items())


def select(answer) -> list[str]:
    """The known skill names in a model answer's ``skills`` list, in order, at most MAX_SELECTED."""
    names = answer.get("skills") if isinstance(answer, dict) else None
    known = catalog()
    chosen = []
    for name in names if isinstance(names, list) else []:
        if isinstance(name, str) and name.strip() in known and name.strip() not in chosen:
            chosen.append(name.strip())
    return chosen[:MAX_SELECTED]


def block(names: list[str]) -> str:
    """Prompt text for the selected skills; empty when none was selected."""
    known = catalog()
    bodies = [f"## {name}\n{known[name]['body']}" for name in names if name in known]
    if not bodies:
        return ""
    return ("\nCLASS KNOWLEDGE (selected for this task from the skill catalog). The task, its sources and the "
            "CONTRACT take precedence; use what fits this task and ignore the rest:\n" + "\n\n".join(bodies) + "\n")
