import json
import re
from pathlib import Path

from instance_factory import generic_prompts, skills

ROOT = Path(__file__).resolve().parents[1]


def test_every_skill_file_names_itself_and_says_when_it_applies():
    catalog = skills.catalog()
    assert len(catalog) >= 8
    for name, entry in catalog.items():
        assert (skills.DIRECTORY / f"{name}.md").is_file()
        assert entry["description"] and entry["body"]
        assert len(entry["body"].split()) <= 700, name
    assert skills.index().count("\n- ") == len(catalog) - 1


def test_no_skill_names_an_instance_of_either_benchmark_suite():
    # Skills carry class knowledge; naming a benchmark instance would leak it into the measured runs.
    text = "\n".join(entry["description"] + "\n" + entry["body"] for entry in skills.catalog().values()).lower()
    for suite in ("miplib-suite.json", "heldout-suite.json"):
        for task in json.loads((ROOT / "benchmarks" / suite).read_text())["tasks"]:
            for name in filter(None, (task.get("miplib_instance"), task["id"])):
                assert not re.search(r"(?<![\w-])" + re.escape(name.lower()) + r"(?![\w-])", text), (suite, name)


def test_selection_keeps_known_names_once_and_at_most_two():
    known = sorted(skills.catalog())
    assert skills.select({"skills": [known[0], "no-such-skill", known[0], known[1], known[2]]}) == known[:2]
    assert skills.select({"skills": f" {known[3]} "}) == []
    assert skills.select({"skills": [f" {known[3]} "]}) == [known[3]]
    assert skills.select(None) == skills.select({}) == skills.select({"skills": None}) == []


def test_the_block_holds_the_selected_bodies_and_is_empty_without_a_selection():
    catalog = skills.catalog()
    name = sorted(catalog)[0]
    text = skills.block([name, "no-such-skill"])
    assert "CLASS KNOWLEDGE" in text and f"## {name}\n" in text and catalog[name]["body"] in text
    assert skills.block([]) == skills.block(["no-such-skill"]) == ""


def test_the_selection_prompt_lists_the_catalog_and_the_task():
    problem = {"title": "Fixed charge transportation", "description": "d"}
    offered = generic_prompts.skills_prompt(problem, skills.index())
    assert all(f"- {name}:" in offered for name in skills.catalog()) and "Fixed charge transportation" in offered
    assert "CATALOG" not in generic_prompts.discovery_prompt(problem)
