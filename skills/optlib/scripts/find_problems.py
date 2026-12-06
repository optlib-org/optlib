#!/usr/bin/env python3
"""Search the OPTLIB catalog and show one problem in full.

    python find_problems.py vehicle routing
    python find_problems.py --collection milp --class scheduling --level scenario
    python find_problems.py --show air05

Words match the family name, title, summary and problem statement of an entry; every word must match. The catalog is
the website's library/index.json: the copy in an OPTLIB clone when the script runs inside one (or --index names a
file), otherwise the published copy. Needs only the Python standard library.
"""
from __future__ import annotations

import argparse
import json
import sys
import textwrap
import urllib.request
from pathlib import Path

SITE = "https://optlib.org"
CATALOG = Path("web/public/library/index.json")
COLLECTIONS = ["milp", "convex-qp", "nonconvex-qp", "miqp", "qubo", "sdp"]
LEVELS = ["scenario", "synthetic", "imitation"]


def load(index: Path | None) -> dict:
    """The catalog: the named file, the copy in an enclosing OPTLIB clone, or the website's."""
    if index is None:
        for folder in [Path.cwd(), *Path.cwd().parents]:
            if (folder / CATALOG).is_file() and (folder / "library" / "generate.py").is_file():
                index = folder / CATALOG
                break
    if index is not None:
        return json.loads(index.read_text())
    request = urllib.request.Request(f"{SITE}/library/index.json", headers={"User-Agent": "optlib-skill"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def text_of(entry: dict) -> str:
    return " ".join(str(entry.get(key) or "") for key in ("family", "title", "summary", "problem")).lower()


def size_of(entry: dict) -> str:
    defaults = entry.get("defaults") or {}
    if defaults.get("variables"):
        return f"{defaults['variables']} variables, {defaults['constraints']} constraints at the defaults"
    steps = (entry.get("scale") or {}).get("steps") or []
    return f"{steps[0]['variables']} variables at scale {steps[0]['factor']}" if steps else "size not recorded"


def download(entry: dict) -> str:
    bundle = (entry.get("files") or {}).get("bundle")
    return f"{SITE}/{bundle}" if bundle else f"{SITE}/library/{entry['collection']}/{entry['family']}"


def summary_line(entry: dict) -> str:
    level = (entry.get("level") or {}).get("name", "?")
    checker = "checker" if entry.get("checker") else "no checker"
    return (f"{entry['collection']}/{entry['family']}  [{entry.get('problem_class')}, {level}, {checker}]\n"
            f"    {entry.get('title')}\n    {size_of(entry)}")


def wrap(text: str, indent: str = "  ") -> str:
    return textwrap.fill(" ".join(str(text).split()), width=110, initial_indent=indent, subsequent_indent=indent)


def show(entry: dict) -> None:
    level = entry.get("level") or {}
    print(f"{entry['collection']}/{entry['family']}: {entry.get('title')}")
    print(f"class: {entry.get('problem_class')}    level: {level.get('name')} ({level.get('meaning')})")
    print(f"page: {SITE}/library/{entry['collection']}/{entry['family']}")
    print(f"download: {download(entry)}\n")
    for heading, key in (("Summary", "summary"), ("Problem", "problem")):
        if entry.get(key):
            print(f"{heading}:\n{wrap(entry[key])}\n")
    if level.get("reason"):
        print(f"Why this level:\n{wrap(level['reason'])}\n")
    defaults = entry.get("defaults") or {}
    if defaults.get("variables"):
        print(f"Defaults: {defaults['variables']} variables, {defaults['constraints']} constraints; median solve time "
              f"{defaults.get('median_seconds')} s with a {defaults.get('time_limit')} s limit\n")
    scale = entry.get("scale") or {}
    if scale.get("steps"):
        print(f"Scale (--scale F grows {', '.join(scale.get('parameters') or [])}):")
        for step in scale["steps"]:
            print(f"  F={step['factor']:<7} {step.get('variables')} variables, {step.get('constraints')} constraints, "
                  f"{step.get('nonzeros')} nonzeros")
        print()
    if entry.get("parameters"):
        print("Parameters (--set NAME=VALUE):")
        for item in entry["parameters"]:
            span = f"{item.get('minimum')}..{item.get('maximum')}" if item.get("minimum") is not None else ""
            print(f"  {item['name']} [{item.get('role')}, {item.get('type')}, default {item.get('default')}"
                  f"{', ' + span if span else ''}]")
            print(wrap(item.get("description", ""), "      "))
        print()
    for heading, key in (("Data fields (data.json)", "data_fields"), ("Solution fields (solution.json)", "solution_fields")):
        if entry.get(key):
            print(f"{heading}:")
            for item in entry[key]:
                print(f"  {item['name']}")
                print(wrap(item.get("description", ""), "      "))
            print()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("words", nargs="*", help="words that must all appear in an entry")
    parser.add_argument("--collection", choices=COLLECTIONS)
    parser.add_argument("--class", dest="problem_class", help="application class, such as scheduling or energy")
    parser.add_argument("--level", choices=LEVELS, help="how the instances are made")
    parser.add_argument("--checker", action="store_true", help="only entries with a solution checker")
    parser.add_argument("--show", metavar="FAMILY", help="print one entry in full")
    parser.add_argument("--json", action="store_true", help="print the matching catalog entries as JSON")
    parser.add_argument("--index", type=Path, help="a local copy of library/index.json")
    args = parser.parse_args(argv)
    catalog = load(args.index)
    entries = catalog["entries"]
    if args.show:
        name = args.show.strip("/").split("/")[-1]
        found = [entry for entry in entries if entry["family"] == name]
        if not found:
            print(f"No entry {args.show!r}. Search with words, for example: find_problems.py {name}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(found[0], indent=2))
        else:
            show(found[0])
        return 0
    words = [word.lower() for word in args.words]
    matches = [entry for entry in entries
               if all(word in text_of(entry) for word in words)
               and (not args.collection or entry["collection"] == args.collection)
               and (not args.problem_class or entry.get("problem_class") == args.problem_class.lower())
               and (not args.level or (entry.get("level") or {}).get("name", "").lower() == args.level)
               and (not args.checker or entry.get("checker"))]
    if args.json:
        print(json.dumps(matches, indent=2))
        return 0
    for entry in matches:
        print(summary_line(entry))
    classes = sorted({entry.get("problem_class") for entry in entries if entry.get("problem_class")})
    print(f"\n{len(matches)} of {len(entries)} problems. Classes: {', '.join(classes)}.")
    return 0 if matches else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
