"""What the website shows of a library entry, and the files a visitor downloads.

``summary`` is the record of one entry on the site: its formulation, data rules, the fields of its data and of its
solutions, parameters, scale, defaults, source and provenance. ``write_files`` writes beside it ``generator.py``;
``<family>.zip``, a folder named after the family holding ``generate.py`` and the entry's files (its problem checker
among them), so that ``python generate.py`` runs in it after unzipping; and ``patterns.json``, the nonzero patterns of
the models built along the scale. ``scripts/export_library.py`` writes them for every entry of the library, the
workflow's publish stage for the entry of one run.

The library's collections are defined in ``library/collections.json`` (``collections``): each one's id, acronym and
title, the form of its problems in words and as a formulation in LaTeX, and the files each seed writes, each with the
section of the site's file formats page (``/formats#<anchor>``) that describes it. An entry's ``citation.json`` names
the paper that states its model. A collection's ``sources.json`` gives curated source lists, keyed by family, and source links whose
pages do not exist (``unresolved``).
"""

from __future__ import annotations

import ast
import io
import json
import re
import shutil
import zipfile
from pathlib import Path

from . import definition, scale as ladders, sources

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "library"
GENERATE = LIBRARY / "generate.py"
ENTRY_FILES = ("generator.py", "problem_checker.py", "parameter_schema.json", "metadata.json", "formulation.json",
               "scale.json", "README.md")
# What the registry states of each collection, and of each file a seed writes.
COLLECTION_FIELDS = ("id", "acronym", "title", "form", "formulation", "files")
FILE_FIELDS = ("name", "format", "anchor", "description")


def formulation_errors(formulation) -> list[str]:
    """What a collection's formulation lacks: the LaTeX of the objective to minimize, and lists of constraints and of
    variable domains, each row with its LaTeX (``latex``) and, optionally, its index range (``forall``). The condition
    on the objective's data (``condition``) and a note on the symbols (``note``) are optional strings."""
    if not isinstance(formulation, dict):
        return ["formulation as an object"]
    errors = [] if isinstance(formulation.get("objective"), str) and formulation["objective"].strip() \
        else ["formulation.objective"]
    for key in ("condition", "note"):
        if key in formulation and not isinstance(formulation[key], str):
            errors.append(f"formulation.{key} as a string")
    for key in ("constraints", "domains"):
        rows = formulation.get(key)
        if not isinstance(rows, list) or key == "domains" and not rows:
            errors.append(f"formulation.{key}")
            continue
        for row in rows:
            if not (isinstance(row, dict) and isinstance(row.get("latex"), str) and row["latex"].strip()
                    and isinstance(row.get("forall", ""), str)):
                errors.append(f"formulation.{key} rows with latex")
                break
    return errors


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def collections(library: Path = LIBRARY) -> list[dict]:
    """The collections of a library in the order of its registry, ``<library>/collections.json``: each with its id
    (the folder of its entries and its address on the site), acronym and title, the form of its problems in one
    sentence and in mathematical notation (``formulation_errors``), and the files each seed writes (name, format, the
    anchor of its section on the file formats page, description)."""
    found = read_json(library / "collections.json")["collections"]
    for item in found:
        missing = [key for key in COLLECTION_FIELDS if not item.get(key)]
        missing += formulation_errors(item["formulation"]) if item.get("formulation") else []
        missing += [f"files.{key}" for record in item.get("files") or [] for key in FILE_FIELDS if not record.get(key)]
        if missing:
            raise ValueError(f"Collection {item.get('id')!r} in {library / 'collections.json'} lacks {', '.join(missing)}")
        if not re.fullmatch(r"[a-z0-9_-]+", item["id"]):
            raise ValueError(f"Collection id {item['id']!r} must be lower-case letters, digits, '_' or '-'")
        for record in item["files"]:
            if not re.fullmatch(r"[a-z0-9-]+", record["anchor"]):
                raise ValueError(f"The anchor {record['anchor']!r} of {record['name']} must be lower-case letters, "
                                 "digits or '-'")
    ids = [item["id"] for item in found]
    if len(set(ids)) < len(ids):
        raise ValueError(f"{library / 'collections.json'} names a collection twice: {ids}")
    return found


def current(path: Path, meta: dict) -> dict:
    """A JSON file of the entry, when it belongs to the entry's generator; else empty."""
    record = read_json(path) if path.is_file() else {}
    return record if record.get("generator_sha256") == meta["generator_sha256"] else {}


def reference_of(entry: Path) -> dict | None:
    """The paper that states the entry's model, with its author-year citation."""
    path = entry / "citation.json"
    if not path.is_file():
        return None
    reference = read_json(path)
    return {"citation": sources.citation(reference),
            **{key: reference[key] for key in ("authors", "year", "title", "venue", "url")}}


def links_of(spec: dict, family: str, curated: dict, reference: dict | None, defining: str | None = None) -> list[str]:
    """The entry's source links, the one that defines the problem first: the curated list where one is recorded, else
    the reference and the evidence links in canonical form without pages that do not resolve, repeats, or a Springer
    copy of a paper also linked by its DOI."""
    first = [defining] if defining else []
    if family in curated.get("sources", {}):
        return list(dict.fromkeys(first + curated["sources"][family]))
    links = first + ([reference["url"]] if reference else []) + list(spec.get("evidence_links") or [])
    return sources.clean(links, set(curated.get("unresolved", [])))


# How an entry's instances are made (metadata "level", see levels.py): the name and meaning the site shows.
LEVELS = {
    1: ("Scenario", "Instances are built from a simulated application, following its rules."),
    2: ("Synthetic", "Instances are drawn from a random model or a mathematical construction."),
    3: ("Imitation", "Instances copy the structure and statistics of an existing instance, or the problem has no available source."),
}


def definition_of(meta: dict) -> dict | None:
    """The source that defines the entry's problem as the site shows it: its address, title, authors and year, an
    author-year label, and its relation to the instance (``definition.RELATIONS``)."""
    record = meta.get("definition")
    if not isinstance(record, dict) or record.get("relation") not in definition.RELATIONS:
        return None
    return {**{key: record.get(key) for key in ("title", "authors", "year", "relation")},
            "url": sources.canonical(record["url"]) if record.get("url") else None,
            "citation": definition.citation_label(record), "relation_label": definition.RELATIONS[record["relation"]]}


def level_of(meta: dict) -> dict | None:
    """The entry's level as the site shows it: rank, name, meaning and the reason recorded for this entry."""
    record = meta.get("level")
    if not isinstance(record, dict) or record.get("level") not in LEVELS:
        return None
    name, meaning = LEVELS[record["level"]]
    return {"rank": record["level"], "name": name, "meaning": meaning, "reason": record.get("reason")}


def literal_fields(path: Path, name: str) -> list[dict] | None:
    """The module-level dict ``name`` (DATA_FIELDS, SOLUTION_FIELDS) of a Python file as [{name, description}] in the
    dict's order, read with ast.literal_eval and never run; None when the file or the constant is missing, or the
    constant is not a literal dict."""
    if not path.is_file():
        return None
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, ValueError):
        return None
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        if any(isinstance(target, ast.Name) and target.id == name for target in targets) and node.value is not None:
            try:
                value = ast.literal_eval(node.value)
            except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                return None
            if not isinstance(value, dict):
                return None
            return [{"name": str(key), "description": text if isinstance(text, str) else json.dumps(text)}
                    for key, text in value.items()]
    return None


def summary(entry: Path, collection: str, curated: dict | None = None, base: str | None = None) -> dict:
    """What the site shows of one entry; ``base`` is the folder of its files on the site. The fields of its data
    (DATA_FIELDS) come from generator.py, the fields of its solutions (SOLUTION_FIELDS) from generator.py or else from
    problem_checker.py; ``checker`` tells whether the entry has a problem checker."""
    meta = read_json(entry / "metadata.json")
    curated = curated or {}
    family = meta["family_id"]
    base = f"library/{collection}/{family}" if base is None else base
    reference = reference_of(entry)
    defining = (definition_of(meta) or {}).get("url")
    schema = read_json(entry / "parameter_schema.json") if (entry / "parameter_schema.json").is_file() \
        else meta.get("parameter_schema") or []
    parameters = [{key: item.get(key) for key in ("name", "role", "type", "default", "minimum", "maximum", "description")}
                  | {"adjustable": item.get("adjustable", True)} for item in schema]
    spec = read_json(entry / "specification.json") if (entry / "specification.json").is_file() else {}
    built = current(entry / "formulation.json", meta)
    model = built or spec  # the formulation as built, else the specification
    latex = built.get("latex") or {}  # from library typeset: merged into the objective and each family
    formulation = {"objective": model.get("objective") and {**model["objective"], **(
                       {"latex": latex["objective"]} if latex else {})},
                   "variables": [{key: item.get(key) for key in ("name", "indices", "type", "description")}
                                 | (latex.get("variables") or {}).get(item.get("name"), {})
                                 for item in model.get("variables") or [] if isinstance(item, dict)],
                   "constraints": [{key: item.get(key) for key in ("name", "indices", "expression", "optional")}
                                   | (latex.get("constraints") or {}).get(item.get("name"), {})
                                   for item in model.get("constraints") or [] if isinstance(item, dict)],
                   "symbols": latex.get("symbols") or [],
                   "data": model.get("data_recipe"), "data_rules": meta.get("data_rules") or spec.get("data_rules") or [],
                   "sources": links_of(spec, family, curated, reference, defining)} if model else None
    ladder = ladders.current(entry) or {}
    formula = ladder.get("formula")
    scale = {"parameters": ladder["parameters"],
             "steps": [{key: step.get(key) for key in ("factor", "set", "variables", "constraints", "nonzeros")}
                       | {"pattern": "pattern" in step}
                       | {key: step[key] for key in ("quadratic_nonzeros", "objective_nonzeros") if key in step}
                       for step in ladder["steps"]],
             "formula": {key: formula[key] for key in ("variables", "constraints", "nonzeros", "trees", "max_error")
                         if key in formula} if formula else None
             } if ladder.get("steps") else None
    search = current(entry / "defaults.json", meta)
    validated = meta.get("validated") or {}
    return {"collection": collection, "family": family, "version": meta["version"],
            "title": built.get("title") or meta.get("title"),
            "summary": built.get("summary") or built.get("formulation_summary") or meta.get("formulation_summary"),
            "problem": built.get("formulation_summary") or meta.get("formulation_summary") or meta.get("description"),
            "formulation": formulation,
            "data_fields": literal_fields(entry / "generator.py", "DATA_FIELDS") or [],
            "solution_fields": literal_fields(entry / "generator.py", "SOLUTION_FIELDS")
            or literal_fields(entry / "problem_checker.py", "SOLUTION_FIELDS") or [],
            "checker": (entry / "problem_checker.py").is_file(),
            "problem_class": meta.get("problem_class"), "miplib_instance": meta.get("miplib_instance"),
            "level": level_of(meta), "reference": reference, "definition": definition_of(meta),
            "parameters": parameters, "scale": scale,
            "defaults": {key: search.get(key) for key in ("time_limit", "quick_seconds")}
            | {key: search["chosen"].get(key) for key in ("variables", "constraints", "median_seconds", "seconds")}
            if search.get("chosen") else None,
            "data_fidelity": meta.get("data_fidelity"),
            "validation": {"tiers": validated.get("tiers"), "crosscheck": validated.get("crosscheck"),
                           "fidelity": (validated.get("fidelity") or {}).get("structure_score"),
                           "dimensions": (validated.get("dimensions") or [None])[0],
                           "evaluation": meta.get("evaluation")},
            "provenance": {"model": meta.get("model"), "workflow_version": meta.get("workflow_version"),
                           "generator_sha256": meta["generator_sha256"], "created": meta["created_utc"][:10]},
            "files": {"generator": f"{base}/generator.py", "bundle": f"{base}/{family}.zip",
                      "patterns": f"{base}/patterns.json"
                      if any("pattern" in step for step in ladder.get("steps") or []) else None}}


# Where an entry was built on the machines that made it: kept in the library, left out of the download.
BUILD_KEYS = ("source_run", "selected_from")


def _download(source: Path) -> bytes:
    """A file as the download holds it: metadata.json without the keys that record where the entry was built."""
    if source.name != "metadata.json":
        return source.read_bytes()
    meta = read_json(source)
    return (json.dumps({key: value for key, value in meta.items() if key not in BUILD_KEYS}, indent=2) + "\n").encode()


def bundle(entry: Path, family: str, generate: Path = GENERATE) -> bytes:
    """A deterministic zip: the folder <family>/ with generate.py, the model writer formats.py for a QP or an SDP, and
    the entry's files, its problem checker among them when it has one."""
    buffer = io.BytesIO()
    members = [(generate, f"{family}/generate.py")]
    if (read_json(entry / "metadata.json").get("collection") or "milp") in ("qp", "convex-qp", "nonconvex-qp", "miqp", "qubo", "sdp"):
        members.append((generate.with_name("formats.py"), f"{family}/formats.py"))
    members += [(entry / name, f"{family}/{name}") for name in ENTRY_FILES if (entry / name).is_file()]
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for source, name in members:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, _download(source))
    return buffer.getvalue()


def write_files(entry: Path, target: Path, family: str, generate: Path = GENERATE) -> None:
    """``generator.py``, ``<family>.zip`` and, when the scale drew them, ``patterns.json`` in ``target``."""
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(entry / "generator.py", target / "generator.py")
    (target / f"{family}.zip").write_bytes(bundle(entry, family, generate))
    ladder = read_json(entry / "scale.json") if (entry / "scale.json").is_file() else {}
    steps = [{"factor": step["factor"], "pattern": step["pattern"]} for step in ladder.get("steps") or [] if "pattern" in step]
    if steps:
        (target / "patterns.json").write_text(json.dumps({"steps": steps}, separators=(",", ":")) + "\n", encoding="utf-8")
