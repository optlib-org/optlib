"""Versioned library of accepted generators: the agent-generated optimization problem library.

``python -m instance_factory library add RUN [--calibration CAL_RUN] [--tag ...]``
copies an accepted generator with its specification, parameter schema,
validation summary and provenance into ``<collection>/<family>/<version>/``. ``library/collections.json`` defines
the collections (``site.collections``); the workflow's generators go to the MILP collection, ``library/milp``. An
entry is self-contained for ``generate --generator <entry>/generator.py`` and for
``library/generate.py``. Source snapshots and API traces are not copied; citations and hashes are. The entry's files
are public from the start: what names the machine that built it (run directories, compute node and job, scheduler
account and Python environment) stays in this machine's record of the entry, outside the library (``publicize.py``),
and ``index.json`` lists the public metadata. ``library publicize ENTRY`` (or ``--all``) rewrites installed entries the
same way.

``library install RUN [--contributor HANDLE]`` installs the entry an accepted run published (``publish/report.json``)
into ``library/<collection>/<family>/<version>``, in the collection its validated model measures, with
``contributor.json`` when the entry comes from a contributor (see ``install``).

``library select --root BENCH [--root ...] [--add]`` picks, for every task of finished benchmarks,
the accepted run whose final code scored best in ``benchmark evaluate`` (agreeing with an independent
model, non-trivial, then structural fidelity), and adds it. ``library describe ENTRY`` (or ``--all``) has the agent
describe the model the accepted generator builds, checked against the built model (see ``formulation.py``).
``library typeset`` writes the described formulation in LaTeX (``describe`` does too, after describing);
``library retitle`` writes the entry's title and summary in the notation of that LaTeX.
``library scale ENTRY`` (or ``--all``) builds the models along ``generate.py --scale`` and records their sizes (see
``scale.py``); ``library sizes`` has the agent write the sizes as functions of the parameters, checked against them
(see ``sizes.py``). ``library datarules`` revises each generator's data generation so every value
follows a source's rule, a distribution fitted to the original instance or a stated assumption, and validates the
revision as a new version (see ``datarules.py``). ``library defaults`` has the agent propose small settings that a
solver does not solve quickly and makes the smallest slow one the defaults (see ``defaults.py``). ``library cards``
writes each entry's README and the collection's catalog in ``<collection>/README.md``.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
from pathlib import Path

from . import classes, definition, formulation, publicize, scale, site, version

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LIBRARY = ROOT / "library" / "milp"
WORKFLOW_VERSION = version.release()["version"]  # the release that makes an entry (version.json)
COPIED = ("generator.py", "specification.json", "parameter_schema.json", "final_recipe.json", "source_registry.json",
          "problem.json", "config.json", "summary.json", "review.json", "discovery.json", "reference.json",
          "problem_definition.json", "problem_checker.py")


def slug(text: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:60]
    if not value:
        raise ValueError("Cannot derive a family identifier; pass --family")
    return value


def _summary_of(run: Path) -> dict:
    summary = json.loads((run / "summary.json").read_text())
    code = (run / "generator.py").read_text()
    if not summary.get("success") or summary.get("generator_sha256") != hashlib.sha256(code.encode()).hexdigest():
        raise ValueError(f"{run} is not an accepted run with a matching generator")
    return summary


def suite_classes() -> dict[str, str]:
    """The class of every task of the benchmark suites, by its MIPLIB instance and by its id."""
    found = {}
    for path in sorted((ROOT / "benchmarks").glob("*.json")):
        data = json.loads(path.read_text())
        for task in (data.get("tasks") if isinstance(data, dict) else data) or []:
            if isinstance(task, dict) and task.get("problem_class"):
                for key in (task.get("miplib_instance"), task.get("id")):
                    if key:
                        found.setdefault(str(key), task["problem_class"])
    return found


def problem_class(problem: dict, specification: dict) -> str | None:
    """The class an entry is listed under: the task's own, else the class the benchmark suites give its MIPLIB
    instance, else the problem family its specification names."""
    known = suite_classes()
    return (problem.get("problem_class") or known.get(str(problem.get("miplib_instance") or ""))
            or specification.get("family"))


def add(run: Path, library: Path = DEFAULT_LIBRARY, *, family: str | None = None, tags: list[str] | None = None,
        calibration: Path | None = None, extra: dict | None = None) -> dict:
    run = run.resolve()
    summary = _summary_of(run)
    config = json.loads((run / "config.json").read_text())
    if config.get("instance") != "custom":
        raise ValueError("The library stores generic generators; this run is not one of a custom task")
    problem = config.get("problem", {})
    family_id = slug(family or problem.get("miplib_instance") or problem.get("title"))
    version = summary["generator_sha256"][:12]
    entry = library / family_id / version
    if entry.exists():
        raise ValueError(f"Library entry {family_id}/{version} already exists")
    entry.mkdir(parents=True)
    for name in COPIED:
        if (run / name).is_file():
            shutil.copy2(run / name, entry / name)
    records = json.loads((run / "evidence/index.json").read_text()) if (run / "evidence/index.json").is_file() else []
    for record in records:
        record.pop("raw_path", None)
        record.pop("text_path", None)
        record["snapshot_included"] = False
    (entry / "evidence").mkdir()
    (entry / "evidence/index.json").write_text(json.dumps(records, indent=2))
    curve = None
    if calibration:
        result = json.loads((calibration.resolve() / "calibration.json").read_text())
        if result.get("generator_sha256") not in (None, summary["generator_sha256"]):
            raise ValueError("Calibration belongs to a different generator")
        shutil.copy2(calibration.resolve() / "calibration.json", entry / "calibration.json")
        curve = {"parameter": result.get("parameter"), "target_seconds": result.get("target_seconds"),
                 "status": result.get("status"), "recommended": result.get("recommended"),
                 "points": [{k: point.get(k) for k in ("value", "seconds", "status", "outcome", "dimensions")}
                            for point in result.get("curve", [])]}
    specification = json.loads((run / "specification.json").read_text()) if (run / "specification.json").is_file() else {}
    tiers = summary.get("usefulness", {}).get("tiers")
    metadata = {
        "id": f"{family_id}/{version}", "family_id": family_id, "version": version, "collection": library.name,
        "title": problem.get("title"), "miplib_instance": problem.get("miplib_instance"),
        "description": problem.get("description"), "formulation_summary": specification.get("formulation_summary"),
        "problem_class": problem_class(problem, specification), "tags": sorted(set(tags or [])),
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "workflow_version": WORKFLOW_VERSION,
        "source_run": str(run), "generator_sha256": summary["generator_sha256"],
        "model": config.get("model"), "review_model": config.get("review_model"),
        "parameter_schema": json.loads((run / "parameter_schema.json").read_text()) if (run / "parameter_schema.json").is_file() else None,
        "validated": {"seeds": config.get("seeds"), "profile": config.get("profile"),
                      "usefulness": summary.get("usefulness", {}).get("status"), "tiers": tiers,
                      "diversity": summary.get("diversity", {}).get("status"),
                      "fidelity": {k: summary.get("fidelity", {}).get(k) for k in ("structure_score", "label")} if summary.get("fidelity") else None,
                      "crosscheck": summary.get("crosscheck", {}).get("status"),
                      "dimensions": [item["manifest"]["dimensions"] for item in summary.get("instances", [])[:1]]},
        "difficulty_curve": curve,
        # The source that defines the problem, its citation and its relation to the instance (problem_definition.json).
        "definition": definition.record(json.loads((run / definition.FILE).read_text()))
        if (run / definition.FILE).is_file() else None,
        "scope": "Accepted by structural and numerical checks; source alignment agent-reviewed",
        **(extra or {}),
    }
    (entry / "metadata.json").write_text(json.dumps(metadata, indent=2))
    publicize.publicize(entry)  # the run's directory, node, job and account stay in this machine's record
    rebuild_index(library)
    return json.loads((entry / "metadata.json").read_text())


def _rank(record: dict) -> tuple:
    """Order accepted runs of one task: final code agreeing with an independent model, non-trivial, then fidelity."""
    card = record.get("evaluation") or {}
    agree = 0.5 if not card else float(bool(card.get("agree")))  # not evaluated ranks between agreeing and not
    return (agree, float(bool(card.get("nontrivial", record.get("usefulness") == "passed"))),
            float(record.get("usefulness") == "passed"), float(record.get("crosscheck") == "agree"),
            float(card.get("fidelity") or record.get("fidelity") or 0.0))


def select(roots: list[Path], suite: list[dict]) -> list[dict]:
    """The best accepted run of every task in finished benchmarks (see ``_rank``); code that failed evaluation is out."""
    from . import benchmark

    tasks = {task["id"]: task for task in suite}
    best: dict[str, dict] = {}
    for root in roots:
        info = json.loads((root / "benchmark.json").read_text())
        chosen = [tasks[name] for name in info.get("tasks", []) if name in tasks]
        for item in benchmark.plan(chosen, root, int(info.get("repeats", 1)), info.get("arms") or None):
            if not (item["run_dir"] / "summary.json").is_file():
                continue
            record = {**benchmark.inspect(item["run_dir"]), "task": item["task"]["id"], "arm": item["arm"]}
            card = record.get("evaluation")
            if not record["success"] or (card is not None and not card.get("valid")):
                continue
            current = best.get(record["task"])
            if current is None or _rank(record) > _rank(current):
                best[record["task"]] = record
    return [{"task": name, "problem_class": tasks[name].get("problem_class"), "run_dir": record["run_dir"],
             "arm": record["arm"], "evaluation": record.get("evaluation"), "usefulness": record.get("usefulness"),
             "crosscheck": record.get("crosscheck"), "fidelity": record.get("fidelity")}
            for name, record in sorted(best.items())]


def entries(library: Path = DEFAULT_LIBRARY) -> list[dict]:
    return [json.loads(path.read_text()) for path in sorted(library.glob("*/*/metadata.json"))]


def rebuild_index(library: Path) -> None:
    """``<library>/index.json``: the public metadata of every entry (``publicize.public_record``)."""
    items = [publicize.public_record("metadata.json", item, run=item.get("source_run"))[0] for item in entries(library)]
    (library / "index.json").write_text(json.dumps({"entries": items, "count": len(items)}, indent=2))


def publicize_entries(chosen: list[Path], *, write: bool = True) -> dict[str, list[str]]:
    """Rewrite each entry's files to their public form (``publicize.publicize``): the files that changed, by entry."""
    return {publicize.place(entry): sorted(publicize.publicize(entry, write=write)) for entry in chosen}


# What the publish steps after the entry write, which the entry's page and README read.
PUBLISHED = ("formulation.json", "defaults.json", "scale.json", "README.md")
# Who contributed an entry and how (``contributor_record``); the website does not read it.
CONTRIBUTOR = "contributor.json"
CONTRIBUTIONS = ("pull request", "issue request")
GITHUB_HANDLE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}")


def contributor_record(github: str | None = None, contribution: str = "pull request", *, name: str | None = None,
                       issue: int | None = None) -> dict:
    """The record of an entry's contributor: the GitHub handle (or a name, for an issue request that gives no handle),
    how the problem came (``pull request`` or ``issue request``) and, for an issue request, the issue's number."""
    github = (github or "").strip().removeprefix("@") or None
    name = (name or "").strip() or None
    if github is not None and not GITHUB_HANDLE.fullmatch(github):
        raise ValueError(f"{github!r} is not a GitHub handle")
    if github is None and name is None:
        raise ValueError("A contributor needs a GitHub handle or a name")
    if contribution not in CONTRIBUTIONS:
        raise ValueError(f"The contribution is one of {', '.join(CONTRIBUTIONS)}, not {contribution!r}")
    if issue is not None and (isinstance(issue, bool) or not isinstance(issue, int) or issue < 1):
        raise ValueError("The issue is a positive number")
    return {**({"github": github} if github else {}), **({"name": name} if name else {}), "contribution": contribution,
            **({"issue": issue} if issue is not None else {})}


def install(run: Path, library: Path | None = None, *, family: str | None = None, contributor: dict | None = None,
            catalog: bool = False) -> Path:
    """Install the entry an accepted run published (``publish/report.json`` names it, in
    ``publish/library/<collection>/<family>/<version>``) into ``library/<collection>/<family>/<version>``: in the
    collection its validated model measures (a QP run's ``qp_collection``), under ``family`` when given, publicized,
    with its README written for its place and, with ``contributor`` (``contributor_record``), its ``contributor.json``.
    ``library`` is the collection's folder (default: the measured collection's folder in this repository's library); a
    folder of another collection is refused. Refuses an entry that lacks what the publish steps write for its page
    (``PUBLISHED`` and the level); ``python -m instance_factory publish --run-dir RUN --failed`` runs those steps
    again. With ``catalog``, rebuilds the collection's ``index.json`` and catalog (``rebuild_index``, ``write_cards``);
    a pull request leaves them to the merge. Returns the installed entry."""
    run = run.resolve()
    summary = _summary_of(run)
    path = run / "publish" / "report.json"
    report = json.loads(path.read_text()) if path.is_file() else {}
    if not report.get("entry") or not (run / report["entry"] / "metadata.json").is_file():
        raise ValueError(f"{run} has no published entry; publish it with "
                         f"python -m instance_factory publish --run-dir {run}")
    source = run / report["entry"]
    meta = json.loads((source / "metadata.json").read_text())
    if meta.get("generator_sha256") != summary["generator_sha256"] or \
            hashlib.sha256((source / "generator.py").read_bytes()).hexdigest() != meta["generator_sha256"]:
        raise ValueError(f"The published entry {source} does not hold the run's accepted generator")
    failed = [step["step"] for step in report.get("steps") or [] if step.get("status") == "failed"]
    missing = [name for name in PUBLISHED if not (source / name).is_file()]
    missing += [] if isinstance(meta.get("level"), dict) and meta["level"].get("level") in site.LEVELS else \
        ["its level (metadata.json)"]
    if missing:
        raise ValueError(f"The published entry lacks {', '.join(missing)}"
                         + (f"; the publish steps {', '.join(failed)} failed" if failed else "")
                         + f". Run them again: python -m instance_factory publish --run-dir {run} --failed")
    collection = summary.get("qp_collection") or meta.get("collection") or "milp"
    if library is None:
        library = ROOT / "library" / collection
    library = library.resolve()
    if library.name != collection:
        raise ValueError(f"The run's model belongs to the {collection} collection, not {library.name}")
    if (library.parent / "collections.json").is_file() and \
            collection not in {item["id"] for item in site.collections(library.parent)}:
        raise ValueError(f"{library.parent / 'collections.json'} defines no collection {collection}")
    family_id = slug(family) if family else meta["family_id"]
    target = library / family_id / meta["version"]
    if target.exists():
        raise ValueError(f"Library entry {collection}/{family_id}/{meta['version']} already exists")
    shutil.copytree(source, target)
    meta.update({"id": f"{family_id}/{meta['version']}", "family_id": family_id, "collection": collection})
    (target / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    kept = publicize.record(source)
    if kept and publicize.record_file(target) != publicize.record_file(source):
        # This machine's record of where the entry was built follows it to its place.
        record = publicize.record_file(target)
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps({**kept, "id": publicize.place(target)}, indent=1) + "\n")
    publicize.publicize(target)
    (target / "README.md").write_text(card(target))
    if contributor is not None:
        (target / CONTRIBUTOR).write_text(json.dumps(contributor, indent=2) + "\n")
    if catalog:
        rebuild_index(library)
        write_cards(library)
    return target


def current(library: Path, family: str) -> Path:
    """The newest entry of a family (``family`` or ``family/version``)."""
    if "/" in family:
        path = library / family
        if not (path / "metadata.json").is_file():
            raise ValueError(f"No library entry {family}")
        return path
    if not (library / family).is_dir() and (library / slug(family)).is_dir():
        family = slug(family)  # a task id names its entry by its slug (markshare_4_0 -> markshare-4-0)
    versions = [json.loads(path.read_text()) for path in (library / family).glob("*/metadata.json")]
    if not versions:
        raise ValueError(f"No library entry for {family}")
    return library / max(versions, key=lambda item: item["created_utc"])["id"]


def _range(item: dict) -> str:
    return f"{item.get('minimum')}–{item.get('maximum')}" if item.get("minimum") is not None else "fixed"


def _citation(entry: Path) -> dict | None:
    """The paper that states the entry's model (``citation.json``)."""
    path = entry / "citation.json"
    return json.loads(path.read_text()) if path.is_file() else None


def _defined_by(defined: dict) -> str:
    """The source that defines the problem, for the README: its citation, linked, and its relation to the instance."""
    if defined["relation"] == "task":
        return defined["relation_label"]
    title = defined.get("title") or defined["url"]
    named = f"{defined['citation']}, " if defined.get("citation") else ""
    return f"{named}[{title}]({defined['url']}). {defined['relation_label']}"


def card(entry: Path) -> str:
    """The README of one entry: the problem, its parameters, its scale, how to generate instances, validation and
    provenance (the model that wrote the generator, where the entry records one)."""
    meta = json.loads((entry / "metadata.json").read_text())
    schema = (json.loads((entry / "parameter_schema.json").read_text()) if (entry / "parameter_schema.json").is_file()
              else meta.get("parameter_schema") or [])
    built = formulation.current(entry) or {}
    lines = [f"# {built.get('title') or meta.get('title') or meta['family_id']}", "",
             built.get("summary") or built.get("formulation_summary") or meta.get("formulation_summary")
             or meta.get("description") or "",
             "", f"- Entry: `{meta['id']}`" + (f"; class: {named}" if (named := classes.label(meta.get("problem_class")))
                                               else ""),
             *([f"- Level: {level['name']}. {level['meaning']}" + (f" {level['reason']}" if level.get("reason") else "")]
               if (level := site.level_of(meta)) else []),
             *([f"- MIPLIB instance: [{meta['miplib_instance']}](https://miplib.zib.de/instance_details_"
                f"{meta['miplib_instance']}.html)"] if meta.get("miplib_instance") else []),
             *([f"- Reference: {', '.join(cited['authors'])}" + (f" ({cited['year']})" if cited.get("year") else "")
                + f". [{cited['title']}]({cited['url']})."
                + (f" {cited['venue']}." if cited.get("venue") else "")] if (cited := _citation(entry)) else []),
             *([f"- Defined by: {_defined_by(defined)}"] if (defined := site.definition_of(meta)) else []), "",
             "## Parameters", "", "| Parameter | Role | Default | Range | Description |", "| --- | --- | --- | --- | --- |"]
    lines += [f"| `{item['name']}` | {item.get('role')} | {item.get('default')} | {_range(item)} | "
              f"{(item.get('description') or '').replace('|', '/')} |" for item in schema]
    search = json.loads((entry / "defaults.json").read_text()) if (entry / "defaults.json").is_file() else {}
    if search.get("generator_sha256") == meta["generator_sha256"] and search.get("chosen"):
        chosen = search["chosen"]
        median = (f"reaches the {search['time_limit']:g} s limit"
                  if search.get("time_limit") is not None and chosen["median_seconds"] >= search["time_limit"]
                  else f"takes {chosen['median_seconds']:g} s")
        lines += ["", (f"The defaults are the smallest measured setting that the solver, on one thread, does not solve "
                       f"within {search['quick_seconds']:g} s" if chosen.get("slow", True) else
                       f"No measured setting takes the solver {search['quick_seconds']:g} s on one thread, so the "
                       "defaults are the slowest one")
                  + f": {chosen['variables']:,} variables, and the median solve over {len(chosen['seconds'])} seeds "
                  + f"{median}."]
    ladder = scale.current(entry) or {}
    if ladder.get("steps"):
        lines += ["", "## Scale", "", "`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to "
                  "1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared "
                  "maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians "
                  f"over {len(ladder['seeds'])} seeds:", "", "| Factor | Settings | Variables | Constraints |",
                  "| --- | --- | --- | --- |"]
        lines += [f"| {step['factor']:g} | " + ", ".join(f"`{k}={v}`" for k, v in step["set"].items())
                  + f" | {step['variables']:,} | {step['constraints']:,} |" for step in ladder["steps"]]
    lines += ["", "## Generate instances", "", "```bash",
              f"python library/generate.py {meta['family_id']} --seeds 1-10 --out instances/",
              f"python library/generate.py {meta['family_id']} --scale 4 --seeds 1-10 --out instances/", "```", "",
              "Each seed writes `data.json` (the instance data) and "
              + ("`model.qps` (QPS)" if meta.get("collection") in ("qp", "convex-qp", "nonconvex-qp", "miqp", "qubo")
                 else "`model.dat-s` (SDPA sparse)" if meta.get("collection") == "sdp" else "`model.mps`")
              + ". `--set name=value` sets a parameter "
              "within its range. In a downloaded folder, run `python generate.py` with the same options.", "",
              "## Validation", ""]
    validated = meta.get("validated") or {}
    evaluation = meta.get("evaluation") or {}
    verifier = verified_by(entry)
    lines += [*([f"- Verified by {verifier}."] if verifier else []),
              f"- Instance tiers {validated.get('tiers')}, crosscheck {validated.get('crosscheck')}, "
              f"structural fidelity {(validated.get('fidelity') or {}).get('structure_score')}.",
              *([f"- Evaluation on new seeds: valid {evaluation.get('valid')}, non-trivial {evaluation.get('nontrivial')}, "
                 f"agrees with an independent model {evaluation.get('agree')}."] if evaluation else []),
              "", "## Provenance", "",
              f"- Written {'by ' + meta['model'] + ' ' if meta.get('model') else ''}with the OPTLIB workflow "
              f"{meta.get('workflow_version')}.",
              f"- Added {meta['created_utc'][:10]}.", ""]
    return "\n".join(lines)


SOLVER_NAMES = {"scip": "SCIP", "copt": "COPT", "brisk": "BRISK", "clarabel": "Clarabel", "gurobi": "Gurobi",
                "highs": "HiGHS"}


def verified_by(entry: Path) -> str | None:
    """The solver, with its version, that solved and checked the accepted run's instances: SCIP 10.0.2, COPT 8.0.6;
    None when the run records none."""
    path = entry / "summary.json"
    instances = json.loads(path.read_text()).get("instances") or [] if path.is_file() else []
    manifest = (instances[0].get("manifest") or {}) if instances else {}
    solver = (manifest.get("audit") or {}).get("solver") or {}
    name = solver.get("name")
    if not name:
        return None
    # PySCIPOpt reports its own version; the run records SCIP's.
    version = (manifest.get("software") or {}).get("scip") if name == "scip" else solver.get("version")
    return " ".join(part for part in (SOLVER_NAMES.get(name, name), version) if part)


ENTRY_TEXT = ("Each entry is a generator written and validated by the OPTLIB workflow, with its declared parameters, "
              "defaults that give a small instance that is not quick to solve, and a scale that grows every size "
              "parameter together; its README describes the problem, the parameters and the sizes along the scale, and "
              "its `citation.json` the paper that states the model of a problem written from a description.")
SOURCES_TEXT = ("[`sources.json`](sources.json) gives the source lists the website shows for those problems and source "
                "links of other entries whose pages do not exist.")


def _wrap(text: str) -> str:
    import textwrap

    return textwrap.fill(text, 118, break_long_words=False, break_on_hyphens=False)


def _files(record: dict) -> str:
    """The files each seed writes, as a phrase: `data.json` (the instance data) and `model.mps` (...)."""
    named = [f"`{item['name']}` ({item['description'][0].lower()}{item['description'][1:]})" for item in record["files"]]
    return named[0] if len(named) == 1 else ", ".join(named[:-1]) + " and " + named[-1]


def catalog_head(library: Path, families: list[str]) -> str:
    """The head of a collection's catalog: its title, the form of its problems and the files each seed writes, from
    the registry beside it (``collections.json``); what an entry holds; and, when it has entries, how to generate
    instances of one (``families``: its families)."""
    registry = library.parent / "collections.json"
    record = next((item for item in site.collections(library.parent) if item["id"] == library.name), None) \
        if registry.is_file() else None
    if record:
        lines = [f"# {record['title']} ({record['acronym']})", "",
                 _wrap(f"The {record['acronym']} collection of [OPTLIB](../README.md). Each problem has "
                       f"{record['form'][0].lower()}{record['form'][1:].rstrip('.')}. For each seed, a generator of this "
                       f"collection writes {_files(record)}."), ""]
    else:
        lines = [f"# {library.name}", "", f"The {library.name} collection of [OPTLIB](../README.md).", ""]
    lines += [_wrap(ENTRY_TEXT + (" " + SOURCES_TEXT if (library / "sources.json").is_file() else "")), ""]
    if families:
        example = "reblock115" if "reblock115" in families else families[0]
        lines += ["```bash", "python library/generate.py --list", f"python library/generate.py {example} --describe",
                  f"python library/generate.py {example} --scale 4 --seeds 1-20 --out instances/", "```", ""]
    return "\n".join(lines) + "\n"


def write_cards(library: Path = DEFAULT_LIBRARY) -> Path:
    """Every entry's README and the collection's catalog in ``<library>/README.md``."""
    library.mkdir(parents=True, exist_ok=True)
    rows = []
    items = entries(library)
    for item in items:
        entry = library / item["id"]
        (entry / "README.md").write_text(card(entry))
        ladder = scale.current(entry) or {}
        defaults = next((step for step in ladder.get("steps") or [] if step["factor"] == 1), None)
        built = formulation.current(entry) or {}
        evaluation = item.get("evaluation") or {}
        variables = f"{defaults['variables']:,}" if defaults else "–"
        level = site.level_of(item)
        rows.append(f"| [{item['family_id']}]({item['id']}/README.md) | {built.get('title') or item.get('title') or ''} | "
                    f"{classes.label(item.get('problem_class')) or '–'} | "
                    f"{'withdrawn' if item.get('withdrawn') else level['name'] if level else '–'} | "
                    f"{len(item.get('parameter_schema') or [])} | {variables} | "
                    f"{'yes' if evaluation.get('agree') else 'no' if evaluation else '–'} | "
                    f"{(item['validated'].get('fidelity') or {}).get('structure_score') or '–'} |")
    catalog = library / "README.md"
    levels = "".join(f"- {name}: {meaning}\n" for name, meaning in site.LEVELS.values())
    head = catalog_head(library, sorted({item["family_id"] for item in items}))
    catalog.write_text(head + "An entry's level says how its instances are made ([levels](../README.md#levels)):\n\n"
                       + levels + "\n"
                       + ("| Entry | Problem | Class | Level | Parameters | Variables at the defaults | Agrees "
                          "with an independent model | Fidelity |\n| --- | --- | --- | --- | --- | --- | --- | --- |\n"
                          + "\n".join(rows) if rows else "The collection has 0 entries.") + "\n")
    return catalog


def size_entries(chosen: list[Path], credentials: Path | None, run_dir: Path, *, concurrency: int = 6) -> list[str]:
    """Write each entry's size formula (``sizes.write_formula``); the ids of the entries that failed."""
    import concurrent.futures

    from . import sizes
    from .llm import Client

    failed = []

    def one(entry: Path) -> None:
        meta = json.loads((entry / "metadata.json").read_text())
        client = Client(credentials, meta.get("model") or "", run_dir.resolve() / meta["family_id"])
        try:
            result = sizes.write_formula(entry, client)
            print(f"{meta['id']}: sizes within {max(result['max_error'].values()):.1%} of the built steps", flush=True)
        except (ValueError, RuntimeError, OSError, KeyError) as exc:
            failed.append(meta["id"])
            print(f"{meta['id']}: no size formula: {exc}", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max(1, concurrency)) as pool:
        list(pool.map(one, chosen))
    return sorted(failed)


def retitle_entries(chosen: list[Path], credentials: Path | None, run_dir: Path, *, concurrency: int = 6) -> list[str]:
    """Name and describe each entry in the notation of its typeset formulation (``formulation.retitle``); the ids of
    the entries that failed."""
    import concurrent.futures

    from .llm import Client

    failed = []

    def one(entry: Path) -> None:
        meta = json.loads((entry / "metadata.json").read_text())
        client = Client(credentials, meta.get("model") or "", run_dir.resolve() / meta["family_id"])
        try:
            result = formulation.retitle(entry, client)
            print(f"{meta['id']}: {result['title']}", flush=True)
        except (ValueError, RuntimeError, OSError, KeyError) as exc:
            failed.append(meta["id"])
            print(f"{meta['id']}: not retitled: {exc}", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max(1, concurrency)) as pool:
        list(pool.map(one, chosen))
    return sorted(failed)


def describe_entries(chosen: list[Path], credentials: Path | None, run_dir: Path, *, concurrency: int = 6,
                     describe: bool = True) -> list[str]:
    """Describe each entry's formulation as built and typeset it (``formulation.describe`` and ``typeset``; with
    describe False, typeset the current description only); the ids of the entries that failed."""
    import concurrent.futures

    from .llm import Client

    failed = []

    def one(entry: Path) -> None:
        meta = json.loads((entry / "metadata.json").read_text())
        client = Client(credentials, meta.get("model") or "", run_dir.resolve() / meta["family_id"])
        try:
            if describe:
                result = formulation.describe(entry, client)
                print(f"{meta['id']}: described; {len(result['changes'])} changes from the specification", flush=True)
            formulation.typeset(entry, client)
            print(f"{meta['id']}: typeset", flush=True)
        except (ValueError, RuntimeError, OSError, KeyError) as exc:
            failed.append(meta["id"])
            print(f"{meta['id']}: not described: {exc}", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max(1, concurrency)) as pool:
        list(pool.map(one, chosen))
    return sorted(failed)


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="instance_factory library", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["add", "install", "list", "show", "select", "describe", "typeset", "retitle",
                                            "scale", "sizes", "datarules", "defaults", "cards", "publicize"])
    parser.add_argument("target", nargs="*",
                        help="add, install: accepted run directory; show, map: entry family or family/version; describe, "
                        "typeset, scale, publicize: one or more entries")
    parser.add_argument("--root", type=Path, action="append", default=[], help="select: finished benchmark root")
    parser.add_argument("--suite", type=Path, action="append", default=[],
                        help="select: suite files of the benchmarks (default: both shipped suites)")
    parser.add_argument("--add", action="store_true", help="select: add the chosen runs")
    parser.add_argument("--task", action="append", default=[], help="select: only these task ids")
    parser.add_argument("--run-dir", type=Path, help="map: directory for the sweep, grid and preset jobs; "
                        "describe, typeset: directory for the agent traces; scale: directory for the sandbox and logs")
    parser.add_argument("--all", action="store_true", help="describe, typeset, scale: the newest entry of every family; "
                        "publicize: every entry, of every collection when --library is the library's root")
    parser.add_argument("--dry-run", action="store_true", help="publicize: list the files that would change")
    parser.add_argument("--credentials", type=Path,
                        help="describe, typeset, sizes: the model provider file (default: the provider of the OPTLIB_ "
                        "environment variables, else the file $OPTLIB_CREDENTIALS names)")
    parser.add_argument("--time-limit", type=float, help="map, defaults: solve limit per probe (default 120 s)")
    parser.add_argument("--concurrency", type=int, default=6, help="map: compute jobs at once; describe: agent calls at once")
    parser.add_argument("--solver", help="map: solver that measures difficulty (default: the entry's validation solver); "
                        "defaults: the solver of the search (default gurobi)")
    parser.add_argument("--module", action="append", default=[], metavar="MODULE",
                        help="map: environment module for its compute jobs, e.g. gurobi/11.0.1 (the Gurobi license)")
    parser.add_argument("--library", type=Path, help="The collection's folder (default library/milp; install: the "
                        "collection the run's model measures)")
    parser.add_argument("--family", help="Family identifier (default: MIPLIB name or task title; install: the published "
                        "entry's)")
    parser.add_argument("--tag", action="append", default=[])
    parser.add_argument("--calibration", type=Path, help="Calibration run to attach as the difficulty curve")
    parser.add_argument("--contributor", help="install: the contributor's GitHub handle, recorded in contributor.json")
    parser.add_argument("--contributor-name", help="install: the contributor's name, for an issue request without a handle")
    parser.add_argument("--contribution", choices=CONTRIBUTIONS, default="pull request",
                        help="install: how the problem came to the library (default: pull request)")
    parser.add_argument("--issue", type=int, help="install: the number of the issue that requested the problem")
    parser.add_argument("--catalog", action="store_true",
                        help="install: also rebuild the collection's index.json and README.md catalog")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--patterns", action="store_true",
                        help="scale: draw the nonzero patterns of the measured ladders again, keeping their sizes")
    args = parser.parse_args(argv)
    named_library, args.library = args.library, args.library or DEFAULT_LIBRARY
    targets, args.target = args.target, (args.target[0] if args.target else None)
    if len(targets) > 1 and args.command not in ("describe", "typeset", "retitle", "scale", "sizes", "datarules",
                                                 "defaults", "publicize"):
        parser.error(f"{args.command} takes one target")
    try:
        if args.command == "add":
            if not args.target:
                parser.error("add needs an accepted run directory")
            result = add(Path(args.target), args.library.resolve(), family=args.family, tags=args.tag, calibration=args.calibration)
            print(json.dumps(result, indent=2) if args.json else f"Added {result['id']} to {args.library}")
        elif args.command == "install":
            if not args.target:
                parser.error("install needs an accepted run directory")
            contributor = (contributor_record(args.contributor, args.contribution, name=args.contributor_name,
                                              issue=args.issue)
                           if args.contributor or args.contributor_name else None)
            if contributor is None and (args.issue or args.contribution != "pull request"):
                parser.error("--contribution and --issue describe a contributor: pass --contributor or --contributor-name")
            entry = install(Path(args.target), named_library, family=args.family, contributor=contributor,
                            catalog=args.catalog)
            try:
                shown = entry.relative_to(Path.cwd().resolve())
            except ValueError:
                shown = entry
            print(f"Installed {shown}")
        elif args.command == "select":
            from . import benchmark
            if not args.root:
                parser.error("select needs --root")
            suite = [task for path in (args.suite or [ROOT / "benchmarks/miplib-suite.json", ROOT / "benchmarks/heldout-suite.json"])
                     for task in benchmark.load_suite(path)]
            if args.task:
                suite = [task for task in suite if task["id"] in args.task]
            for choice in select([root.resolve() for root in args.root], suite):
                line = (f"{choice['task']:<32} {choice['arm'] or '':<12} evaluation={json.dumps(choice['evaluation'])} "
                        f"{choice['run_dir']}")
                if args.add:
                    try:
                        added = add(Path(choice["run_dir"]), args.library.resolve(), family=choice["task"], extra={
                            "problem_class": choice["problem_class"], "evaluation": choice["evaluation"],
                            "selected_from": {"arm": choice["arm"], "run": choice["run_dir"]}})
                        line += f"  added {added['id']}"
                    except ValueError as exc:
                        line += f"  not added: {exc}"
                print(line)
            write_cards(args.library.resolve())
        elif args.command in ("describe", "typeset", "retitle", "scale", "sizes", "datarules", "defaults"):
            if not args.run_dir or bool(targets) == args.all:
                parser.error(f"{args.command} needs --run-dir and either entries or --all")
            library = args.library.resolve()
            chosen = ([current(library, family) for family in sorted({item["family_id"] for item in entries(library)})]
                      if args.all else [current(library, target) for target in targets])
            if args.command in ("describe", "typeset"):
                failed = describe_entries(chosen, args.credentials, args.run_dir, concurrency=args.concurrency,
                                          describe=args.command == "describe")
            elif args.command == "retitle":
                failed = retitle_entries(chosen, args.credentials, args.run_dir, concurrency=args.concurrency)
            elif args.command == "sizes":
                if args.all:  # a ladder whose formula counts the nonzeros too keeps it
                    chosen = [entry for entry in chosen
                              if not ((scale.current(entry) or {}).get("formula") or {}).get("nonzeros")]
                failed = size_entries(chosen, args.credentials, args.run_dir, concurrency=args.concurrency)
            elif args.command == "defaults":
                from . import defaults
                if args.all:  # an entry with a current search keeps it
                    chosen = [entry for entry in chosen if defaults.current(entry) is None]
                failed = defaults.search_entries(chosen, args.credentials, args.run_dir, concurrency=args.concurrency,
                                                 solver=args.solver or defaults.SOLVER,
                                                 limit=args.time_limit or defaults.TIME_LIMIT)
            elif args.command == "datarules":
                from . import datarules
                if args.all:  # a revised version carries its rules; revise the others
                    chosen = [entry for entry in chosen
                              if not json.loads((entry / "metadata.json").read_text()).get("data_rules")]
                failed = datarules.revise_entries(chosen, args.credentials, args.run_dir, library,
                                                  concurrency=args.concurrency)
            elif args.patterns:  # the patterns of the measured ladders, drawn again
                failed = scale.repattern_entries(chosen, args.run_dir, concurrency=args.concurrency)
            else:
                if args.all:  # a current ladder measured past the maxima stays
                    chosen = [entry for entry in chosen if not ((ladder := scale.current(entry)) and ladder.get("steps")
                                                                and "past_maxima_variables" in ladder)]
                failed = scale.measure_entries(chosen, args.run_dir, concurrency=args.concurrency)
            write_cards(library)
            if failed:
                raise SystemExit(f"{len(failed)} of {len(chosen)} entries failed: " + ", ".join(failed))
        elif args.command == "publicize":
            if bool(targets) == args.all:
                parser.error("publicize needs either entries or --all")
            library = args.library.resolve()
            collections = ([library / item["id"] for item in site.collections(library) if (library / item["id"]).is_dir()]
                           if (library / "collections.json").is_file() else [library])
            if targets and len(collections) > 1:
                parser.error("publicize names entries of one collection: pass --library library/<collection>")
            for collection in collections:
                chosen = (sorted(path.parent for path in collection.glob("*/*/metadata.json")) if args.all
                          else [current(collection, target) for target in targets])
                changed = publicize_entries(chosen, write=not args.dry_run)
                for name, files in changed.items():
                    if files:
                        print(f"{name}: {'would rewrite' if args.dry_run else 'rewrote'} {', '.join(files)}")
                if not args.dry_run:
                    rebuild_index(collection)
                print(f"{collection.name}: {sum(bool(files) for files in changed.values())} of {len(changed)} entries "
                      + ("would change" if args.dry_run else "made public"))
        elif args.command == "cards":
            print(f"Wrote {write_cards(args.library.resolve())}")
        elif args.command == "list":
            items = entries(args.library)
            if args.json:
                print(json.dumps(items, indent=2))
            for item in items if not args.json else []:
                validated = item["validated"]
                print(f"{item['id']:<40} {str(item.get('title'))[:40]:<40} usefulness={validated.get('usefulness')} "
                      f"fidelity={(validated.get('fidelity') or {}).get('label')} curve={'yes' if item.get('difficulty_curve') else 'no'}")
        else:
            path = args.library / str(args.target) / "metadata.json"
            print(path.read_text() if path.is_file() else parser.error(f"No entry {args.target}"))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
