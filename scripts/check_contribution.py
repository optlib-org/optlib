"""Check the library entries that a pull request adds or changes, and audit the library for trivial instances.

    python scripts/check_contribution.py --base BASE_COMMIT
    python scripts/check_contribution.py --entries library/milp/<family>/<version> [library/<collection>/<family> ...]
    python scripts/check_contribution.py --audit [library/<collection>/<family> ...] --out DIR [--workers 16]

``--base`` takes the entries with a file changed between that commit and the checked-out one; ``--entries`` names
entries (or families, for every version) directly. Each entry goes through four checks:

1. Structure: the files an installed entry holds (``REQUIRED``; nothing besides them and ``OPTIONAL``), valid JSON,
   the metadata the website's export reads, consistent with the entry's place and its generator's hash, a level, at
   least one source, a well-formed ``contributor.json`` when there is one, and no absolute path of the machine that
   built it.
2. Generation: ``library/generate.py`` writes seeds 1 and 2 at the defaults into a temporary folder, and every file
   the collection's seeds write (``library/collections.json``) is there.
3. Witnesses: each instance's ``feasibility_witness`` satisfies its model, by the workflow's own check
   (``generic_worker.flatten_witness``, ``generic_validation.check_solution``; a partial witness is completed by SCIP
   and a witness whose continuous values are off is retried with its integer values fixed, as validation does). The
   SDP collection has no witness.
4. Triviality: the criteria of ``library/triviality.json`` (``load_criteria``), each measured on the generated seeds
   by the function registered under its id (``CRITERIA``). A met criterion whose action is "fail" fails the entry; a
   met criterion whose action is "warn" is reported for the reviewers. Instances are judged trivial by their
   structure (identical seeds, an infeasible or unbounded model, a model that splits into small independent parts, a
   model that presolve removes, an integer program solved at the root) and by a problem that stays easy at a larger
   factor of the entry's scale ladder (``generate.py --scale``); a default instance that is solved quickly is
   acceptable. The reference solver of each collection, named in the same file, solves each model on one thread
   within ``--time-limit`` seconds: HiGHS for a MILP or a convex QP (SCIP when HiGHS cannot read the model or ends with
   an error, and SCIP again to confirm a verdict of infeasible or unbounded), SCIP for a nonconvex QP, an MIQP or a
   QUBO, and BRISK for an SDP (through ``solve_sdp``; ``python -m instance_factory solvers install brisk`` builds it).
   A criterion whose solver is not installed is reported as not checked.

``--audit`` generates every installed entry (or the entries and families named) and measures the triviality criteria
on it, ``--workers`` entries at a time with every solver on one thread, and writes ``triviality-audit.json`` and
``triviality-audit.md`` into ``--out``. Each finished entry is appended to ``audit.jsonl`` there; a rerun into the same
folder skips the entries it holds.

Generation and solving are compute work: the script refuses to run them on a login node (``machine.login_node``), as
the local compute backend does. It prints a summary per entry, every criterion with its result (pass, fail, warn or
not checked) and what it measured, and exits with status 1 when any entry fails.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import copy
import datetime as dt
import functools
import hashlib
import importlib.util
import itertools
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True  # loading a generator leaves no __pycache__ in its entry

# The files every installed entry holds: what ``library add`` copies from every accepted run and writes, and what the
# publish steps write for the entry's page (``library.PUBLISHED``).
REQUIRED = ("metadata.json", "generator.py", "parameter_schema.json", "specification.json", "problem.json",
            "config.json", "summary.json", "source_registry.json", "final_recipe.json", "review.json",
            "evidence/index.json", "formulation.json", "defaults.json", "scale.json", "README.md")
# Files an entry may hold besides: the problem checker, the problem's definition and the sources' discovery, the
# original MIPLIB instance or the paper that states the model, a calibration, and the contributor's record.
OPTIONAL = ("problem_checker.py", "problem_definition.json", "discovery.json", "reference.json", "citation.json",
            "calibration.json", "contributor.json")
# The metadata the export, generate.py and the entry's page read. ``model``, the model that wrote the generator, is a
# name or null where the entry does not record one.
METADATA = ("id", "family_id", "version", "collection", "title", "description", "generator_sha256", "created_utc",
            "workflow_version", "parameter_schema", "validated", "level")
# JSON files that belong to the entry's generator: the page leaves out one made for another generator.
HASHED = ("formulation.json", "defaults.json", "scale.json")
# An absolute path of a user's machine: a home, scratch or project folder, a temporary or mounted folder, a folder of a
# Windows drive (written with one or two backslashes, or a slash), a file URL.
LOCAL_PATH = re.compile(r"(?<![\w.:/~-])/(?:home|Users|scratch|gpfs|projects|tmp|mnt|media|root|work|nfs|lustre|"
                        r"Volumes|private/var|var/folders)/[^\s\"'`)]*"
                        r"|(?<![\w\\])[A-Za-z]:(?:\\\\|\\|/)(?:Users|Documents and Settings|ProgramData|Windows|"
                        r"Program Files|home|projects|scratch|work|data|tmp|temp)\b[^\s\"'`]*"
                        r"|\bfile://[^\s\"'`)]+", re.IGNORECASE)
GENERATE_SECONDS = 900
WITNESS_SECONDS = 30.0  # the completion limit of validation (witness_completion_time_limit)
# The triviality criteria, the seeds, the time limit and the reference solver of each collection.
TRIVIALITY = ROOT / "library" / "triviality.json"
CRITERION_FIELDS = ("id", "name", "rule", "measure", "threshold", "action", "collections", "rationale")
ACTIONS = ("fail", "warn")
RESULTS = ("pass", "fail", "warn", "not checked")
# The message for a collection whose list of reference solvers in library/triviality.json is empty.
NO_SOLVER = "no reference solver"
SOLVER_NAMES = {"highs": "HiGHS", "scip": "SCIP", "copt": "COPT", "brisk": "BRISK", "gurobi": "Gurobi"}
UNSOLVABLE = ("infeasible", "unbounded", "infeasible_or_unbounded")
# SCIP's statuses after presolve that decide the model.
DECIDED = ("optimal", "infeasible", "unbounded", "inforunbd")
# The variable SCIP's MPS reader adds for a QUADOBJ section (formats.EPIGRAPH): not one of the model's variables.
EPIGRAPH = "qmatrixvar"
RESULT_MARK = "check_contribution result: "
AUDIT_LOG = "audit.jsonl"
AUDIT_JSON = "triviality-audit.json"
AUDIT_MARKDOWN = "triviality-audit.md"


# ---------------------------------------------------------------------------------------------------- which entries
def entry_folders(paths: list[str]) -> tuple[list[str], list[str]]:
    """The entries (``library/<collection>/<family>/<version>``) that changed paths fall in, and the changed paths
    under ``library/`` that are no entry's (a collection's index or catalog, the library's own scripts)."""
    entries, others = [], []
    for path in paths:
        parts = Path(path).parts
        if len(parts) >= 5 and parts[0] == "library":
            entries.append("/".join(parts[:4]))
        elif parts and parts[0] == "library":
            others.append(path)
    return sorted(set(entries)), sorted(set(others))


def changed_paths(base: str) -> list[str]:
    done = subprocess.run(["git", "diff", "--name-only", "--no-renames", base, "HEAD", "--", "library"], cwd=ROOT,
                          capture_output=True, text=True, check=True)
    return [line for line in done.stdout.splitlines() if line.strip()]


def named_entries(paths: list[str]) -> list[Path]:
    """Entries named on the command line: an entry's folder, or a family's folder for each of its versions."""
    found = []
    for name in paths:
        path = Path(name).resolve()
        if not path.is_dir():
            raise SystemExit(f"{name} does not exist")
        if (path / "metadata.json").is_file() or path.parent.parent.parent.joinpath("collections.json").is_file():
            found.append(path)
        else:
            versions = sorted(item.parent for item in path.glob("*/metadata.json"))
            if not versions:
                raise SystemExit(f"{name} is neither a library entry nor a family of entries")
            found += versions
    return found


# ---------------------------------------------------------------------------------------------------- structure
def _json(path: Path):
    def constant(name):
        raise ValueError(f"{name} is not a JSON number")

    return json.loads(path.read_text(encoding="utf-8"), parse_constant=constant)


def entry_files(entry: Path) -> list[str]:
    """The entry's files, relative to it, without what Git ignores of Python's own outputs (``__pycache__``, ``.pyc``)
    and of the operating system (``.DS_Store``), which never reach a commit."""
    return sorted(path.relative_to(entry).as_posix() for path in entry.rglob("*")
                  if path.is_file() and "__pycache__" not in path.relative_to(entry).parts
                  and path.suffix not in (".pyc", ".pyo", ".pyd") and path.name != ".DS_Store")


def local_paths(entry: Path) -> list[str]:
    """Absolute paths of a user's machine in the entry's text files: ``file: path`` for each, at most three a file."""
    found = []
    for name in entry_files(entry):
        path = entry / name
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        hits = list(dict.fromkeys(match.group(0)[:120] for match in LOCAL_PATH.finditer(text)))
        found += [f"{path.relative_to(entry).as_posix()}: {hit}" for hit in hits[:3]]
    return found


def sources_of(entry: Path, meta: dict) -> list[str]:
    """The entry's sources: the task's links, the source that defines the problem, the paper that states the model and
    the original MIPLIB instance's page."""
    links = []
    problem = _json(entry / "problem.json") if (entry / "problem.json").is_file() else {}
    links += [url for url in problem.get("source_urls") or [] if isinstance(url, str)] if isinstance(problem, dict) else []
    defined = meta.get("definition")
    if isinstance(defined, dict) and defined.get("relation") != "task" and isinstance(defined.get("url"), str):
        links.append(defined["url"])
    for name in ("citation.json", "reference.json"):
        record = _json(entry / name) if (entry / name).is_file() else {}
        if isinstance(record, dict) and isinstance(record.get("url"), str):
            links.append(record["url"])
    return list(dict.fromkeys(url for url in links if re.match(r"https?://\S+$", url)))


def contributor_problems(record) -> list[str]:
    from instance_factory import library

    if not isinstance(record, dict):
        return ["contributor.json must be a JSON object"]
    keys = ("github", "name", "contribution", "issue")
    unknown = sorted(set(record) - set(keys))
    try:
        expected = library.contributor_record(record.get("github"), record.get("contribution"), name=record.get("name"),
                                              issue=record.get("issue"))
    except (ValueError, TypeError, AttributeError) as exc:
        return [f"contributor.json: {exc}"]
    known = {key: value for key, value in record.items() if key in keys}
    return ([f"contributor.json holds unknown keys {unknown}"] if unknown else []) + \
        ([] if expected == known else ["contributor.json must hold the handle without '@' and no empty values"])


def check_structure(entry: Path) -> dict:
    """The structure of one entry: ``errors``, ``notes`` and what it is (``facts``)."""
    from instance_factory import site

    errors, notes, facts = [], [], {}
    library_root = entry.parents[2]
    collection, family, version = entry.parts[-3:]
    ids = [item["id"] for item in site.collections(library_root)] if (library_root / "collections.json").is_file() else []
    if collection not in ids:
        errors.append(f"{collection} is not a collection of {library_root / 'collections.json'}")
    files = entry_files(entry)
    facts["files"] = len(files)
    missing = [name for name in REQUIRED if name not in files]
    if missing:
        errors.append("missing files: " + ", ".join(missing))
    extra = [name for name in files if name not in REQUIRED and name not in OPTIONAL]
    if extra:
        errors.append("files an entry does not hold: " + ", ".join(extra[:12]) + (" ..." if len(extra) > 12 else ""))
    if "problem_checker.py" not in files:
        notes.append("no problem_checker.py: generate.py --check is not available for this entry")
    parsed = {}
    for name in files:
        if name.endswith(".json"):
            try:
                parsed[name] = _json(entry / name)
            except (ValueError, UnicodeDecodeError) as exc:
                errors.append(f"{name} is not valid JSON: {exc}")
    meta = parsed.get("metadata.json")
    if not isinstance(meta, dict):
        return {"errors": errors + (["metadata.json must be a JSON object"] if "metadata.json" in parsed else []),
                "notes": notes, "facts": facts}
    absent = [key for key in METADATA if meta.get(key) in (None, "", [], {})]
    if absent:
        errors.append("metadata.json lacks " + ", ".join(absent))
    if meta.get("model") is not None and not (isinstance(meta["model"], str) and meta["model"].strip()):
        errors.append("model in metadata.json must be a model name or null")
    if meta.get("id") != f"{family}/{version}" or meta.get("family_id") != family or meta.get("version") != version \
            or meta.get("collection") != collection:
        errors.append(f"metadata.json names {meta.get('collection')}/{meta.get('id')}, not its place "
                      f"{collection}/{family}/{version}")
    sha = meta.get("generator_sha256")
    if (entry / "generator.py").is_file() and hashlib.sha256((entry / "generator.py").read_bytes()).hexdigest() != sha:
        errors.append("generator.py does not match generator_sha256 in metadata.json")
    if isinstance(sha, str) and sha[:12] != version:
        errors.append(f"the version {version} is not the first 12 digits of generator_sha256")
    for name in HASHED:
        record = parsed.get(name)
        if isinstance(record, dict) and record.get("generator_sha256") != sha:
            errors.append(f"{name} was made for another generator (its generator_sha256 differs)")
    ladder = parsed.get("scale.json")
    if isinstance(ladder, dict) and not ladder.get("steps"):
        errors.append("scale.json has no measured step")
    try:
        dt.datetime.fromisoformat(str(meta.get("created_utc")))
    except ValueError:
        errors.append("created_utc in metadata.json is not an ISO date and time")
    level = meta.get("level")
    if not (isinstance(level, dict) and level.get("level") in site.LEVELS and isinstance(level.get("reason"), str)
            and level["reason"].strip()):
        errors.append("metadata.json has no level with its reason")
    else:
        facts["level"] = site.LEVELS[level["level"]][0]
    if meta.get("source_run") or (meta.get("selected_from") or {}).get("run"):
        errors.append("metadata.json names the run directory that built the entry (library publicize leaves it out)")
    if meta.get("withdrawn"):
        errors.append("the entry is withdrawn")
    if not meta.get("data_rules"):
        notes.append("metadata.json has no data rules")
    schema = parsed.get("parameter_schema.json")
    if "parameter_schema.json" in parsed and not (isinstance(schema, list) and all(
            isinstance(item, dict) and isinstance(item.get("name"), str) and "default" in item for item in schema)):
        errors.append("parameter_schema.json must list parameters, each with a name and a default")
    summary = parsed.get("summary.json")
    if isinstance(summary, dict) and summary.get("success") is not True:
        errors.append("summary.json does not record an accepted run")
    evidence = parsed.get("evidence/index.json")
    if "evidence/index.json" in parsed and not isinstance(evidence, list):
        errors.append("evidence/index.json must be a list")
    elif any(isinstance(item, dict) and ("raw_path" in item or "text_path" in item) for item in evidence or []):
        errors.append("evidence/index.json names the run's snapshots of the sources (raw_path, text_path)")
    try:
        sources = sources_of(entry, meta)
    except (ValueError, UnicodeDecodeError):
        sources = []
    facts["sources"] = len(sources)
    if not sources:
        errors.append("no source: problem.json source_urls, the defining source in metadata.json and citation.json "
                      "name no http(s) link")
    if "contributor.json" in parsed:
        errors += contributor_problems(parsed["contributor.json"])
        facts["contributor"] = (parsed["contributor.json"] or {}).get("github") if isinstance(
            parsed["contributor.json"], dict) else None
    else:
        notes.append("no contributor.json")
    paths = local_paths(entry)
    if paths:
        errors.append("absolute local paths: " + "; ".join(paths[:6]) + (" ..." if len(paths) > 6 else ""))
    facts["collection"] = collection
    return {"errors": errors, "notes": notes, "facts": facts}


# ---------------------------------------------------------------------------------------------------- generation
def make_module(library_root: Path):
    """The library's ``generate.py``, imported."""
    spec = importlib.util.spec_from_file_location("library_generate_check", library_root / "generate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def seed_files(library_root: Path, collection: str) -> list[str]:
    """The files each seed of the collection writes, and the record of the instance."""
    from instance_factory import site

    record = next(item for item in site.collections(library_root) if item["id"] == collection)
    return [item["name"] for item in record["files"]] + ["instance.json"]


def generate(entry: Path, out: Path, seeds: tuple[int, ...], scale: float | None = None) -> dict:
    """``generate.py`` on the entry's seeds at the defaults, or at a scale factor; each seed's folder, or the error."""
    library_root = entry.parents[2]
    collection, family, version = entry.parts[-3:]
    started = time.perf_counter()
    try:
        done = subprocess.run([sys.executable, "-B", str(library_root / "generate.py"), f"{collection}/{family}/{version}",
                               "--seeds", ",".join(map(str, seeds)), "--out", str(out),
                               *(["--scale", f"{scale:g}"] if scale is not None else [])],
                              capture_output=True, text=True, timeout=GENERATE_SECONDS)
    except subprocess.TimeoutExpired:
        return {"error": f"generate.py took longer than {GENERATE_SECONDS} s"}
    seconds = time.perf_counter() - started
    if done.returncode != 0:
        return {"error": "generate.py failed: " + ((done.stderr or done.stdout).strip().splitlines() or ["no output"])[-1][:600]}
    folders = {seed: out / family / f"seed_{seed}" for seed in seeds}
    wanted = seed_files(library_root, collection)
    missing = [f"seed_{seed}/{name}" for seed, folder in folders.items() for name in wanted
               if not (folder / name).is_file() or (folder / name).stat().st_size == 0]
    if missing:
        return {"error": "generate.py did not write " + ", ".join(missing), "seconds": seconds}
    return {"folders": folders, "files": wanted, "seconds": seconds}


def as_mps(folder: Path, collection: str) -> Path:
    """The seed's model under a name ending in .mps, which SCIP and HiGHS read: a QPS file is MPS with a QUADOBJ
    section."""
    path = folder / "model.mps"
    if collection != "milp" and not path.exists():
        path.symlink_to("model.qps")
    return path


def models_of(folders: dict[int, Path], collection: str) -> dict[int, Path]:
    """Each seed's model file, as the solvers read it: the SDPA file of an SDP, else ``as_mps``."""
    return {seed: folder / "model.dat-s" if collection == "sdp" else as_mps(folder, collection)
            for seed, folder in folders.items()}


# ---------------------------------------------------------------------------------------------------- witnesses
def check_witness(entry: Path, folder: Path, make) -> dict:
    """Whether the seed's feasibility witness satisfies its model, by validation's own check: ``status`` passed,
    failed or absent, with ``detail``."""
    from instance_factory.generic_validation import check_solution, complete_witness, extract_model
    from instance_factory.generic_worker import _integer_witness, flatten_witness

    meta = json.loads((entry / "metadata.json").read_text())
    data = json.loads((folder / "data.json").read_text())
    if not isinstance(data, dict) or "feasibility_witness" not in data:
        return {"status": "absent", "detail": "no feasibility_witness in data.json"}
    module = make.load(entry)
    model = module.build_model(copy.deepcopy(data))
    try:
        snapshot = extract_model(model, meta["collection"])
    finally:
        model.freeProb()
    witness, flattened = flatten_witness(data["feasibility_witness"])
    path = as_mps(folder, meta["collection"])
    check = check_solution(snapshot, witness, allow_zero_extras=True, allow_missing=True)
    if not check["valid"]:
        check = _integer_witness(snapshot, witness, check, path, WITNESS_SECONDS)
    elif check.get("omitted_variables"):
        completion = complete_witness(path, snapshot, witness, WITNESS_SECONDS)
        check = {**check, "valid": completion["valid"], "errors": completion["errors"], "completion": completion}
    if not check["valid"]:
        errors = (list(check.get("violation_patterns") or []) + list(check["errors"]))[:3]
        return {"status": "failed", "detail": "; ".join(str(item)[:300] for item in errors)}
    how = ("completed by SCIP" if check.get("completion") and not check.get("continuous_values_recomputed")
           else "continuous values recomputed by SCIP" if check.get("continuous_values_recomputed") else "exact")
    return {"status": "passed", "detail": how + (", nested names flattened" if flattened else "")}


# ---------------------------------------------------------------------------------------------------- criteria file
@functools.lru_cache(maxsize=None)
def formats():
    """The library's ``formats.py`` (the SDPA reader), imported."""
    spec = importlib.util.spec_from_file_location("library_formats_check", ROOT / "library" / "formats.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_criteria(path: Path = TRIVIALITY) -> dict:
    """The triviality criteria of ``library/triviality.json``, checked: each criterion holds the fields of
    ``CRITERION_FIELDS`` and a unique id that a function of ``CRITERIA`` measures, an action of ``ACTIONS``, "all" or a
    list of collection ids, a threshold that is null or an object of numbers, and text in its name, rule, measure and
    rationale; the file names the seeds, the time limit and each collection's reference solvers."""
    record = _json(path)
    if not isinstance(record, dict) or not isinstance(record.get("criteria"), list) or not record["criteria"]:
        raise ValueError(f"{path.name} must hold a non-empty list of criteria")
    problems, ids = [], []
    for item in record["criteria"]:
        if not isinstance(item, dict):
            problems.append("a criterion is not an object")
            continue
        name = item.get("id")
        problems += [f"{name}: lacks {key}" for key in CRITERION_FIELDS if key not in item]
        problems += [f"{name}: holds unknown keys {sorted(set(item) - set(CRITERION_FIELDS))}"] \
            if set(item) - set(CRITERION_FIELDS) else []
        problems += [f"{name}: {key} must be text" for key in ("id", "name", "rule", "measure", "rationale")
                     if key in item and not (isinstance(item[key], str) and item[key].strip())]
        if item.get("action") not in ACTIONS:
            problems.append(f"{name}: action must be one of {', '.join(ACTIONS)}")
        chosen = item.get("collections")
        if not (chosen == "all" or (isinstance(chosen, list) and chosen and all(isinstance(c, str) for c in chosen))):
            problems.append(f"{name}: collections must be \"all\" or a list of collection ids")
        threshold = item.get("threshold")
        if threshold is not None and not (isinstance(threshold, dict) and threshold and all(
                isinstance(value, (int, float)) and not isinstance(value, bool) for value in threshold.values())):
            problems.append(f"{name}: threshold must be null or an object of numbers")
        ids.append(name)
    problems += [f"{name}: the id appears more than once" for name, count in Counter(ids).items() if count > 1]
    problems += [f"{name}: no function of scripts/check_contribution.py measures it" for name in dict.fromkeys(ids)
                 if isinstance(name, str) and name not in CRITERIA]
    seeds = record.get("seeds")
    if not (isinstance(seeds, list) and seeds and all(isinstance(seed, int) for seed in seeds)):
        problems.append("seeds must be a list of integers")
    if not isinstance(record.get("time_limit_seconds"), (int, float)) or record["time_limit_seconds"] <= 0:
        problems.append("time_limit_seconds must be a positive number")
    solvers = record.get("reference_solvers")
    if not (isinstance(solvers, dict) and all(isinstance(names, list) for names in solvers.values())):
        problems.append("reference_solvers must map each collection to a list of solvers")
    if problems:
        raise ValueError(f"{path.name}: " + "; ".join(problems))
    return record


def applies(item: dict, collection: str) -> bool:
    return item["collections"] == "all" or collection in item["collections"]


def reference_solvers(collection: str, record: dict) -> list[str]:
    """The reference solvers of a collection in library/triviality.json, the fallback after the first."""
    return list(record["reference_solvers"].get(collection) or [])


# ---------------------------------------------------------------------------------------------------- solving
def solve_sdp(path: Path, solver: str, limit: float) -> dict:
    """One SDP model (an SDPA file) solved by ``solver`` (the SDP collection's reference solver, BRISK) on one thread,
    with the model's objective and Y's blocks (``instance_factory.sdp.solve_file``). The criteria solve an SDP through
    this function alone."""
    from instance_factory import solvers

    return solvers.solve(solver, path, limit, threads=1, with_values=True)


def presolve_file(path: Path, limit: float) -> dict:
    """SCIP's presolve of a model on one thread at default settings: its status, the model's variables (without the
    epigraph of a QUADOBJ section), how many of them stay active after presolve (SCIP names a variable's transformed
    copy ``t_<name>``), and the auxiliary variables presolve adds, as it does for the products of a quadratic
    objective."""
    import pyscipopt

    model = pyscipopt.Model()
    model.hideOutput()
    try:
        model.readProblem(str(path))
        model.setRealParam("limits/time", float(limit))
        model.setIntParam("parallel/maxnthreads", 1)
        model.setIntParam("lp/threads", 1)
        originals = {variable.name for variable in model.getVars(transformed=False)} - {EPIGRAPH}
        started = time.perf_counter()
        model.presolve()
        status = str(model.getStatus())
        active = [] if status in DECIDED else [variable.name for variable in model.getVars(transformed=True)]
        remaining = sum(1 for name in active if name.startswith("t_") and name[2:] in originals)
        return {"solver": "scip", "version": pyscipopt.__version__, "status": status,
                "seconds": time.perf_counter() - started, "variables": len(originals),
                "remaining_variables": remaining,
                "added_variables": sum(1 for name in active if not (name.startswith("t_") and name[2:] in originals)
                                       and name != "t_" + EPIGRAPH)}
    finally:
        model.freeProb()


def solve_file(path: Path, solver: str, limit: float) -> dict:
    """One solve on one thread: its status, time, bounds, nodes and the largest absolute value of the solution, without
    the variable SCIP adds for a QUADOBJ section. ``presolve`` runs SCIP's presolve alone; an SDPA file goes to
    ``solve_sdp``."""
    if solver == "presolve":
        return presolve_file(path, limit)
    if path.name.endswith(".dat-s"):
        result = solve_sdp(path, solver, limit)
    else:
        from instance_factory import solvers

        result = solvers.solve(solver, path, limit, threads=1, with_values=True)
    found = {key: result.get(key) for key in ("solver", "version", "status", "raw_status", "seconds", "objective",
                                              "dual_bound", "gap", "nodes")}
    values = result.get("values")
    if isinstance(values, dict) and isinstance(values.get("blocks"), list):  # an SDP's Y, block by block
        magnitudes = [abs(float(value)) for block in values["blocks"] for row in block
                      for value in (row if isinstance(row, list) else [row])]
    else:
        magnitudes = [abs(float(value)) for name, value in values.items() if name != EPIGRAPH] \
            if isinstance(values, dict) else []
    found["solution_size"] = len(magnitudes)
    found["largest_value"] = max(magnitudes) if magnitudes else None
    return found


def solve(path: Path, solver: str, limit: float) -> dict:
    """``solve_file`` in its own process, so that a solver that hangs or crashes ends with the process."""
    try:
        done = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--solve", str(path), solver, str(limit)],
                              capture_output=True, text=True, timeout=limit + 120)
    except subprocess.TimeoutExpired:
        return {"solver": solver, "status": "time_limit", "seconds": limit, "note": "the solver did not stop at the limit"}
    # The solver may print to the same output; the result is the line that starts with RESULT_MARK.
    found = [line[len(RESULT_MARK):] for line in done.stdout.splitlines() if line.startswith(RESULT_MARK)]
    if done.returncode != 0 or not found:
        last = ((done.stderr or done.stdout).strip().splitlines() or [""])[-1][:400]
        ending = (f"the solver's process was killed by signal {-done.returncode}" if done.returncode < 0
                  else f"the solver's process ended with exit code {done.returncode}")
        return {"solver": solver, "error": f"{ending}: {last}" if last else ending}
    return json.loads(found[-1])


def solver_name(result: dict) -> str:
    name = result.get("solver") or "the solver"
    return SOLVER_NAMES.get(name, name)


# ---------------------------------------------------------------------------------------------------- model structure
NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?$")


def model_signature(path: Path) -> dict:
    """Two digests of a model file: of its bytes, and of its content without blank and comment lines (``*`` in MPS and
    QPS, ``"`` or ``*`` in SDPA) and the NAME line, with each name replaced by the order of its first appearance, so
    that two models that differ only in their names and comments have the same ``content``."""
    data = path.read_bytes()
    names: dict[str, str] = {}
    content = hashlib.sha256()
    for line in data.decode("utf-8", errors="replace").splitlines():
        if not line.strip() or line.startswith(("*", '"', "NAME")):
            continue
        tokens = [token if NUMBER.match(token) else names.setdefault(token, f"#{len(names)}") for token in line.split()]
        content.update((" ".join(tokens) + "\n").encode())
    return {"bytes": hashlib.sha256(data).hexdigest(), "content": content.hexdigest()}


def components(count: int, links) -> list[int]:
    """The component of each of ``count`` nodes that ``links`` (pairs of node numbers) join: a representative node."""
    parent = list(range(count))

    def find(node: int) -> int:
        root = node
        while parent[root] != root:
            root = parent[root]
        while parent[node] != root:
            parent[node], node = root, parent[node]
        return root

    for first, second in links:
        first, second = find(first), find(second)
        if first != second:
            parent[first] = second
    return [find(node) for node in range(count)]


def mps_structure(path: Path) -> dict:
    """The structure of an MPS or QPS file in free format (as SCIP and ``formats.qps_text`` write it): its numbers of
    variables and constraints, the nonzero coefficients of its objective (the objective row, the first N row, and the
    quadratic section), and the connected components of the graph that joins each variable to the constraints it
    appears in and to the variables it shares an off-diagonal quadratic term with. ``largest_share`` is the share of
    the variables in the largest component."""
    section, objective = None, None
    rows: dict[str, int] = {}
    free: set[str] = set()
    columns: dict[str, int] = {}
    incidence: list[tuple[int, int]] = []
    pairs: list[tuple[int, int]] = []
    linear = quadratic = 0
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip() or line.startswith("*"):
                continue
            tokens = line.split()
            if not line[0].isspace():
                section = tokens[0].upper()
                continue
            if section == "ROWS":
                if tokens[0].upper() != "N":
                    rows[tokens[1]] = len(rows)
                elif objective is None:
                    objective = tokens[1]
                else:
                    free.add(tokens[1])
            elif section == "COLUMNS":
                if "'MARKER'" in tokens:
                    continue
                column = columns.setdefault(tokens[0], len(columns))
                for row, value in zip(tokens[1::2], tokens[2::2]):
                    if float(value) == 0:
                        continue
                    if row == objective:
                        linear += 1
                    elif row in rows:
                        incidence.append((column, rows[row]))
                    elif row not in free:
                        raise ValueError(f"column {tokens[0]} names the undeclared row {row}")
            elif section in ("QUADOBJ", "QMATRIX", "QSECTION"):
                first, second = columns.setdefault(tokens[0], len(columns)), columns.setdefault(tokens[1], len(columns))
                if float(tokens[2]) != 0:
                    quadratic += 1
                    if first != second:
                        pairs.append((first, second))
    n = len(columns)
    if not n:
        raise ValueError("the model has no variable")
    found = components(n + len(rows), itertools.chain(((column, n + row) for column, row in incidence), pairs))
    sizes = Counter(found[:n])
    return {"variables": n, "constraints": len(rows), "objective_nonzeros": linear + quadratic,
            "quadratic_nonzeros": quadratic, "components": len(sizes), "largest_component": max(sizes.values()),
            "largest_share": max(sizes.values()) / n}


def sdpa_structure(path: Path) -> dict:
    """The structure of an SDPA file. Each positive semidefinite block splits into parts, the connected components of
    its aggregate sparsity pattern (the off-diagonal entries nonzero in F0 or any Fi); a scalar entry of the diagonal
    block is a part of order 1. The parts are joined into components through the constraints that share them, and a
    part of order k holds k(k+1)/2 variables. Returns the variables and constraints, the nonzeros of F0, the
    components, the largest component's share of the variables, the largest block's order and the largest part's
    order among the semidefinite blocks."""
    data = formats().read_sdpa(path.read_text(encoding="utf-8"))
    blocks = data["blocks"]
    offsets = list(itertools.accumulate([0] + [abs(size) for size in blocks]))
    count = offsets[-1]
    if not count:
        raise ValueError("the model has no variable")

    def node(block: int, index: int) -> int:
        return offsets[block - 1] + index - 1

    pattern, touched, objective = [], defaultdict(list), 0
    for number, block, i, j, value in data["entries"]:
        if value == 0:
            continue
        if number == 0:
            objective += 1
        else:
            touched[number] += [node(block, i), node(block, j)]
        if i != j and blocks[block - 1] > 0:
            pattern.append((node(block, i), node(block, j)))
    part = components(count, pattern)
    order = Counter(part)
    joined = components(count, itertools.chain(pattern, ((nodes[0], other) for nodes in touched.values()
                                                         for other in nodes[1:])))
    variables: Counter = Counter()
    for representative, size in order.items():
        variables[joined[representative]] += size * (size + 1) // 2
    semidefinite = [index for index, size in enumerate(blocks) if size > 0]
    parts = [size for representative, size in order.items()
             if any(offsets[index] <= representative < offsets[index + 1] for index in semidefinite)]
    total = sum(variables.values())
    return {"variables": total, "constraints": len(data["c"]), "objective_nonzeros": objective,
            "blocks": len(blocks), "components": len(variables), "largest_component": max(variables.values()),
            "largest_share": max(variables.values()) / total,
            "largest_block": max((blocks[index] for index in semidefinite), default=0),
            "largest_part": max(parts, default=0), "parts": len(parts)}


# ---------------------------------------------------------------------------------------------------- criteria
CRITERIA: dict[str, dict] = {}


def criterion(name: str, *, needs: tuple[str, ...] = ()):
    """Register the function that measures the criterion ``name`` of ``library/triviality.json``. It takes the seeds'
    ``Case`` and the criterion's threshold and returns ``met`` (True, False, or None when it was not measured),
    ``value`` (what it measured, in words) and ``seeds`` (each seed's measurements). ``needs`` names the solves it
    reads (``Case.measure``), which run before the criteria."""
    def register(function):
        CRITERIA[name] = {"function": function, "needs": needs}
        return function
    return register


class Case:
    """The generated seeds of one entry, with what the criteria measure on them, each measured once: ``reference``
    (the collection's reference solve), ``scip`` (SCIP's solve), ``presolve`` (SCIP's presolve), each in a process of
    its own, ``structure`` (the model file read) and ``scaled`` (the first seed generated at a larger factor of the
    entry's scale ladder and solved by the reference solver)."""

    def __init__(self, collection: str, models: dict[int, Path], limit: float, record: dict, workers: int = 1,
                 entry: Path | None = None):
        self.collection, self.models, self.limit, self.record, self.entry = collection, models, limit, record, entry
        self.solvers = reference_solvers(collection, record)
        self.workers = max(1, workers)
        self.cache: dict[tuple[str, int], dict] = {}

    def measure(self, kind: str, seed: int) -> dict:
        if (kind, seed) not in self.cache:
            self.cache[(kind, seed)] = getattr(self, "_" + kind)(seed)
        return self.cache[(kind, seed)]

    def prefetch(self, kinds: set[str]) -> None:
        """The solves of ``kinds`` for every seed (the scaled one for the first seed), ``workers`` at a time; SCIP's
        solve after the reference solve, which it reuses when the reference solver is SCIP."""
        for phase in (("reference", "presolve"), ("scip", "scaled")):
            jobs = [(kind, seed) for kind in phase if kind in kinds
                    for seed in (sorted(self.models)[:1] if kind == "scaled" else self.models)]
            if self.workers == 1 or len(jobs) < 2:
                for kind, seed in jobs:
                    self.measure(kind, seed)
                continue
            with concurrent.futures.ThreadPoolExecutor(min(self.workers, len(jobs))) as pool:
                list(pool.map(lambda job: self.measure(*job), jobs))

    def _reference(self, seed: int) -> dict:
        return self.reference_solve(self.models[seed])

    def reference_solve(self, path: Path) -> dict:
        """A model solved by the collection's reference solver: the next solver when the first cannot read it or ends
        with an error, and the next solver's verdict beside a first verdict of infeasible or unbounded."""
        if not self.solvers:
            return {"unavailable": f"{NO_SOLVER} for the {self.collection} collection"}
        fallback = []
        for position, solver in enumerate(self.solvers):
            result = solve(path, solver, self.limit)
            following = self.solvers[position + 1:]
            if following and (result.get("error") or result.get("status") == "other"):
                # A model the first solver cannot read, or a solve it ends with an error, goes to the next.
                reason = result.get("error") or f"ended with {result.get('raw_status') or 'an error'}"
                fallback.append(f"{solver_name(result)} {reason[:200]}")
                continue
            if following and result.get("status") in UNSOLVABLE:
                # The next solver confirms or refutes a verdict that the model has no optimal solution.
                result = {**result, "confirmation": solve(path, following[0], self.limit)}
            return {**result, "fallback": fallback}
        raise AssertionError("unreachable")

    def _scip(self, seed: int) -> dict:
        reference = self.cache.get(("reference", seed)) or {}
        if reference.get("solver") == "scip" and not reference.get("error"):
            return reference
        return solve(self.models[seed], "scip", self.limit)

    def _presolve(self, seed: int) -> dict:
        return solve(self.models[seed], "presolve", self.limit)

    def _scaled(self, seed: int) -> dict:
        threshold = next((item["threshold"] for item in self.record["criteria"] if item["id"] == "easy-at-scale"), None)
        if self.entry is None or not threshold:
            return {"unavailable": "no entry and no threshold to scale"}
        step, reason = scale_step(self.entry, threshold)
        if step is None:
            return {"unavailable": reason}
        found = {"factor": step["factor"], "variables": step["variables"]}
        with tempfile.TemporaryDirectory(prefix="optlib-scale-") as work:
            made = generate(self.entry, Path(work), (seed,), scale=step["factor"])
            if "error" in made:
                return {**found, "error": made["error"]}
            found["generation_seconds"] = round(made["seconds"], 2)
            found["solve"] = self.reference_solve(models_of(made["folders"], self.collection)[seed])
        return found

    def _structure(self, seed: int) -> dict:
        try:
            path = self.models[seed]
            return sdpa_structure(path) if self.collection == "sdp" else mps_structure(path)
        except (ValueError, KeyError, IndexError, OSError, UnicodeDecodeError) as exc:
            return {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}


def over_seeds(case: Case, judge) -> dict:
    """``judge(seed)``, which gives (met, text, measurements), over every seed: met when a seed meets the criterion,
    not measured when none does and a seed was not measured."""
    found = {seed: judge(seed) for seed in case.models}
    flags = [met for met, _, _ in found.values()]
    met = True if True in flags else None if None in flags else False
    return {"met": met, "value": "; ".join(f"seed {seed}: {text}" for seed, (_, text, _) in found.items()),
            "seeds": {str(seed): measured for seed, (_, _, measured) in found.items()}}


def unavailable(case: Case, kind: str) -> str | None:
    """Why no seed has a result of ``kind`` (the SDP collection has no reference solver), or None."""
    return next((result["unavailable"] for seed in case.models
                 if (result := case.measure(kind, seed)).get("unavailable")), None)


def solve_text(result: dict) -> str:
    if result.get("error"):
        return f"{solver_name(result)} failed: {result['error']}"
    text = f"{solver_name(result)} {str(result.get('status')).replace('_', ' ')} in {float(result.get('seconds') or 0):.2f} s"
    if result.get("fallback"):
        text += f" ({'; '.join(result['fallback'])}; next solver instead)"
    return text


def solved(case: Case, kind: str, test) -> dict:
    """A criterion on each seed's solve of ``kind``: ``test(result)`` gives (met, extra text)."""
    reason = unavailable(case, kind)
    if reason:
        return {"met": None, "value": reason, "seeds": {}}

    def judge(seed):
        result = case.measure(kind, seed)
        if result.get("error"):
            return None, solve_text(result), result
        met, extra = test(result)
        return met, solve_text(result) + (f", {extra}" if extra else ""), result

    return over_seeds(case, judge)


@criterion("identical-seeds")
def identical_seeds(case: Case, threshold: dict) -> dict:
    signatures = {seed: model_signature(path) for seed, path in case.models.items()}
    if len(signatures) < 2:
        return {"met": None, "value": "one seed generated, nothing to compare", "seeds": {}}
    same = [(first, second) for first, second in itertools.combinations(sorted(signatures), 2)
            if signatures[first]["content"] == signatures[second]["content"]]
    seeds = {str(seed): signature for seed, signature in signatures.items()}
    if not same:
        return {"met": False, "value": "each seed writes a different model", "seeds": seeds}
    text = "; ".join(f"seeds {first} and {second} write the same model"
                     + (" (byte-identical files)" if signatures[first]["bytes"] == signatures[second]["bytes"] else
                        " (equal apart from comments and names)") for first, second in same)
    return {"met": True, "value": text, "seeds": seeds}


def refuted(result: dict) -> str | None:
    """How the confirming solve refutes the reference solver's verdict that the model is infeasible or unbounded (a
    feasible solution refutes infeasibility, a finite bound refutes unboundedness), or None."""
    other = result.get("confirmation")
    if not other or other.get("error") or other.get("status") in UNSOLVABLE:
        return None
    feasible, bounded = other.get("objective") is not None, other.get("dual_bound") is not None
    status = result["status"]
    if (status == "infeasible" and feasible) or (status == "unbounded" and bounded) or \
            (status == "infeasible_or_unbounded" and feasible and bounded):
        found = [f"objective {other['objective']:.6g}" if feasible else "", f"bound {other['dual_bound']:.6g}"
                 if bounded else ""]
        return (f"{solver_name(other)} {str(other.get('status')).replace('_', ' ')} in "
                f"{float(other.get('seconds') or 0):.2f} s with {' and '.join(item for item in found if item)}")
    return None


@criterion("infeasible-or-unbounded", needs=("reference",))
def infeasible_or_unbounded(case: Case, threshold: dict) -> dict:
    def test(result):
        if result.get("status") not in UNSOLVABLE:
            return False, ""
        other = result.get("confirmation")
        refutation = refuted(result)
        if refutation:
            return False, f"refuted by {refutation}"
        if other:
            return True, ("confirmed by " if other.get("status") in UNSOLVABLE else "not refuted by ") + solve_text(other)
        return True, ""

    return solved(case, "reference", test)


@criterion("fragmented")
def fragmented(case: Case, threshold: dict) -> dict:
    share, order = float(threshold["largest_component_share"]), int(threshold["psd_component_order"])

    def judge(seed):
        found = case.measure("structure", seed)
        if found.get("error"):
            return None, f"the model file could not be read: {found['error']}", found
        met = found["largest_share"] < share
        text = (f"one component holds the {found['variables']:,} variables" if found["components"] == 1 else
                f"the largest of {found['components']:,} components holds {found['largest_component']:,} of "
                f"{found['variables']:,} variables ({found['largest_share']:.1%})")
        if found.get("largest_block"):
            splits = found["largest_block"] > order and found["largest_part"] <= order
            met = met or splits
            text += (f"; semidefinite blocks of order up to {found['largest_block']:,} form {found['parts']:,} parts "
                     f"of order up to {found['largest_part']:,}")
        return met, text, found

    return over_seeds(case, judge)


@criterion("presolve-collapse", needs=("presolve",))
def presolve_collapse(case: Case, threshold: dict) -> dict:
    share = float(threshold["remaining_variable_share"])

    def judge(seed):
        found = case.measure("presolve", seed)
        if found.get("error"):
            return None, f"SCIP's presolve failed: {found['error']}", found
        if "variables" not in found:
            return None, "SCIP's presolve did not stop within the time limit", found
        if found["status"] in DECIDED:
            return True, f"SCIP's presolve ends {found['status']} in {found['seconds']:.2f} s", found
        left = found["remaining_variables"] / found["variables"] if found["variables"] else 1.0
        added = found.get("added_variables") or 0
        return (left < share, f"SCIP's presolve keeps {found['remaining_variables']:,} of {found['variables']:,} "
                              f"variables ({left:.1%})" + (f" and adds {added:,}" if added else "")
                + f" in {found['seconds']:.2f} s", found)

    return over_seeds(case, judge)


@criterion("root-solved", needs=("scip",))
def root_solved(case: Case, threshold: dict) -> dict:
    nodes = int(threshold["nodes"])

    def test(result):
        count = result.get("nodes")
        known = isinstance(count, int) and count >= 0
        return (result.get("status") == "optimal" and known and count <= nodes,
                f"{count:,} node{'' if count == 1 else 's'}" if known else "")

    return solved(case, "scip", test)


@criterion("zero-solution", needs=("reference",))
def zero_solution(case: Case, threshold: dict) -> dict:
    tolerance = float(threshold["tolerance"])

    def test(result):
        largest = result.get("largest_value")
        if result.get("status") != "optimal" or largest is None:
            return False, "no optimal solution to read" if result.get("status") != "optimal" else "no solution values"
        return largest <= tolerance, f"largest absolute value {largest:.3g}"

    return solved(case, "reference", test)


def step_nonzeros(step: dict) -> int:
    """The nonzeros of a scale step: its constraint matrix and the quadratic objective's terms."""
    return int(step.get("nonzeros") or 0) + int(step.get("quadratic_nonzeros") or 0)


def scale_step(entry: Path, threshold: dict) -> tuple[dict | None, str]:
    """The step of the entry's scale ladder (scale.json) that easy-at-scale measures: the largest factor above 1 whose
    recorded step has at most ``max_variables`` variables, ``max_nonzeros`` nonzeros and ``max_build_seconds`` of build
    time, among those of at least ``min_factor`` when one fits; or None and the reason."""
    path = entry / "scale.json"
    if not path.is_file():
        return None, "the entry has no scale ladder (scale.json)"
    try:
        steps = [step for step in _json(path).get("steps") or [] if isinstance(step, dict)
                 and isinstance(step.get("factor"), (int, float)) and isinstance(step.get("variables"), int)]
    except (ValueError, AttributeError):
        steps = []
    if not steps:
        return None, "the entry's scale ladder has no measured step"
    variables, nonzeros = int(threshold["max_variables"]), int(threshold["max_nonzeros"])
    seconds = float(threshold["max_build_seconds"])
    fitting = [step for step in steps if step["factor"] > 1 and step["variables"] <= variables
               and step_nonzeros(step) <= nonzeros and float(step.get("seconds") or 0.0) <= seconds]
    if not fitting:
        smallest = min((step for step in steps if step["factor"] > 1), key=lambda step: step["factor"], default=None)
        return None, (f"no step of the scale ladder above factor 1 has at most {variables:,} variables, {nonzeros:,} "
                      f"nonzeros and {seconds:g} s of build time"
                      + (f" (factor {smallest['factor']:g}: {smallest['variables']:,} variables, "
                         f"{step_nonzeros(smallest):,} nonzeros, {float(smallest.get('seconds') or 0):g} s)"
                         if smallest else ""))
    large = [step for step in fitting if step["factor"] >= float(threshold["min_factor"])]
    return max(large or fitting, key=lambda step: step["factor"]), ""


@criterion("easy-at-scale", needs=("scaled",))
def easy_at_scale(case: Case, threshold: dict) -> dict:
    seed = sorted(case.models)[0]
    found = case.measure("scaled", seed)
    if found.get("unavailable"):
        return {"met": None, "value": found["unavailable"], "seeds": {}}
    where = f"factor {found['factor']:g} ({found['variables']:,} variables), seed {seed}"
    if found.get("error"):
        return {"met": None, "value": f"{where}: generation failed: {found['error']}", "seeds": {str(seed): found}}
    result = found["solve"]
    if result.get("unavailable"):
        return {"met": None, "value": result["unavailable"], "seeds": {}}
    if result.get("error"):
        return {"met": None, "value": f"{where}: {solve_text(result)}", "seeds": {str(seed): found}}
    count = result.get("nodes")
    unit = "iteration" if case.collection == "sdp" else "node"  # BRISK reports iterations, SCIP and HiGHS nodes
    shown = f", {count:,} {unit}{'' if count == 1 else 's'}" if isinstance(count, int) and count >= 0 else ""
    met = result.get("status") == "optimal" and float(result.get("seconds") or 0.0) < float(threshold["seconds"])
    return {"met": met, "value": f"{where}: {solve_text(result)}{shown}", "seeds": {str(seed): found}}


def triviality(case: Case, record: dict) -> list[dict]:
    """Every criterion of ``record`` measured on the case: its id, action, result (``RESULTS``), what it measured
    (``value``) and each seed's measurements."""
    chosen = [item for item in record["criteria"] if applies(item, case.collection)]
    case.prefetch({kind for item in chosen for kind in CRITERIA[item["id"]]["needs"]})
    findings = []
    for item in record["criteria"]:
        if not applies(item, case.collection):
            found = {"met": None, "value": f"applies to {', '.join(item['collections'])}, not {case.collection}",
                     "seeds": {}}
        else:
            try:
                found = CRITERIA[item["id"]]["function"](case, item["threshold"] or {})
            except Exception as exc:  # a measurement that breaks leaves its criterion unmeasured
                found = {"met": None, "value": f"{type(exc).__name__}: {str(exc)[:300]}", "seeds": {}}
        result = item["action"] if found["met"] is True else "pass" if found["met"] is False else "not checked"
        findings.append({"id": item["id"], "action": item["action"], "result": result, "value": found["value"],
                         "seeds": found.get("seeds") or {}})
    return findings


def criteria_header(collection: str, record: dict, limit: float) -> str:
    names = [SOLVER_NAMES.get(name, name) for name in reference_solvers(collection, record)]
    if not names:
        return f"criteria of library/triviality.json; {NO_SOLVER}"
    solvers = names[0] + (f" (then {', '.join(names[1:])})" if names[1:] else "")
    return f"criteria of library/triviality.json; reference solver {solvers}, one thread, {limit:g} s per solve"


def criterion_line(finding: dict) -> str:
    value = finding["value"] if len(finding["value"]) <= 400 else finding["value"][:397] + "..."
    shown = {"fail": "FAIL", "warn": "warn"}.get(finding["result"], finding["result"])
    return f"{shown:<11} {finding['id']:<24} {value}"


# ---------------------------------------------------------------------------------------------------- one entry
def check_entry(entry: Path, *, structure_only: bool, limit: float, seeds: tuple[int, ...],
                record: dict | None = None) -> dict:
    report = {"entry": entry, "sections": [], "failed": False, "criteria": []}

    def section(name: str, errors: list[str], lines: list[str], notes: list[str] = (), warnings: list[str] = ()):
        report["sections"].append({"name": name, "errors": errors, "lines": lines, "notes": list(notes),
                                   "warnings": list(warnings)})
        report["failed"] |= bool(errors)

    shape = check_structure(entry)
    facts = shape["facts"]
    sources = facts.get("sources", 0)
    described = [f"{facts.get('files', 0)} files", f"{sources} source{'' if sources == 1 else 's'}"]
    described += [f"level {facts['level']}"] if facts.get("level") else []
    described += [f"contributor {facts['contributor']}"] if facts.get("contributor") else []
    section("structure", shape["errors"], [", ".join(described)], shape["notes"])
    if structure_only:
        return report
    if shape["errors"] and any(text.startswith(("missing files", "generator.py does not match", "metadata.json lacks"))
                               or "not valid JSON" in text for text in shape["errors"]):
        section("generation", ["not run: the structure check failed"], [])
        return report
    record = record or load_criteria()
    collection = facts["collection"]
    with tempfile.TemporaryDirectory(prefix="optlib-check-") as work:
        made = generate(entry, Path(work), seeds)
        if "error" in made:
            section("generation", [made["error"]], [])
            return report
        section("generation", [], [f"seeds {', '.join(map(str, seeds))} wrote {', '.join(made['files'])} "
                                   f"in {made['seconds']:.1f} s"])
        folders = made["folders"]
        if collection == "sdp":
            section("witness", [], [], ["the SDP collection has no feasibility witness"])
        else:
            make = make_module(entry.parents[2])
            errors, lines = [], []
            for seed, folder in folders.items():
                try:
                    outcome = check_witness(entry, folder, make)
                except Exception as exc:  # the model could not be built or read back
                    outcome = {"status": "not checked", "detail": f"{type(exc).__name__}: {str(exc)[:400]}"}
                lines.append(f"seed {seed}: {outcome['status']} ({outcome['detail']})")
                if outcome["status"] == "failed":
                    errors.append(f"seed {seed}: the feasibility witness violates the model: {outcome['detail']}")
                elif outcome["status"] == "not checked":
                    errors.append(f"seed {seed}: the model of data.json could not be built and read: {outcome['detail']}")
            section("witness", errors, lines)
        workers = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
        case = Case(collection, models_of(folders, collection), limit, record, workers=min(len(folders), workers),
                    entry=entry)
        findings = triviality(case, record)
        report["criteria"] = findings
        section("triviality", [f"{item['id']} is met, and its action is fail" for item in findings
                               if item["result"] == "fail"],
                [criteria_header(collection, record, limit)] + [criterion_line(item) for item in findings],
                warnings=[f"{item['id']} is met, for the reviewers" for item in findings if item["result"] == "warn"])
    return report


def format_report(report: dict) -> str:
    entry = report["entry"]
    try:
        shown = entry.relative_to(ROOT).as_posix()
    except ValueError:
        shown = entry.as_posix()
    lines = [shown]
    for part in report["sections"]:
        verdict = "FAILED" if part["errors"] else "skipped" if part["notes"] and not part["lines"] else \
            "passed with warnings" if part.get("warnings") else "passed"
        lines.append(f"  {part['name']:<11} {verdict}" + (f": {part['lines'][0]}" if part["lines"] else ""))
        lines += [f"  {'':<11} {line}" for line in part["lines"][1:]]
        lines += [f"  {'':<11} error: {error}" for error in part["errors"]]
        lines += [f"  {'':<11} warning: {warning}" for warning in part.get("warnings") or []]
        lines += [f"  {'':<11} note: {note}" for note in part["notes"]]
    lines.append(f"  {'result':<11} {'FAILED' if report['failed'] else 'PASSED'}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------------- audit
def installed_entries(library_root: Path = ROOT / "library") -> list[Path]:
    """Every installed entry of the library: each version folder with a metadata.json."""
    return sorted(path.parent for path in library_root.glob("*/*/*/metadata.json"))


def entry_name(entry: Path) -> str:
    return "/".join(Path(entry).parts[-3:])


def audit_entry(entry: str, limit: float, seeds: tuple[int, ...]) -> dict:
    """Generation and the triviality criteria of one entry, for ``--audit``, as a JSON record; every solver on one
    thread and the seeds one after another."""
    started = time.perf_counter()
    path = Path(entry)
    collection = path.parts[-3]
    found = {"entry": entry_name(path), "collection": collection, "generation": None, "criteria": []}
    try:
        meta = json.loads((path / "metadata.json").read_text())
        found["withdrawn"] = bool(meta.get("withdrawn"))
        record = load_criteria()
        with tempfile.TemporaryDirectory(prefix="optlib-audit-") as work:
            made = generate(path, Path(work), seeds)
            if "error" in made:
                found["generation"] = made["error"]
            else:
                found["generation_seconds"] = round(made["seconds"], 2)
                case = Case(collection, models_of(made["folders"], collection), limit, record, workers=1, entry=path)
                found["criteria"] = triviality(case, record)
    except Exception as exc:
        found["generation"] = found["generation"] or f"{type(exc).__name__}: {str(exc)[:400]}"
    found["seconds"] = round(time.perf_counter() - started, 1)
    return found


def audit_summary(records: list[dict], record: dict) -> dict:
    """Per criterion, the number of entries with each result and the entries that meet it, with what was measured."""
    summary = {}
    for item in record["criteria"]:
        counts = Counter()
        met = []
        for entry in records:
            finding = next((found for found in entry["criteria"] if found["id"] == item["id"]), None)
            result = finding["result"] if finding else "not checked"
            counts[result] += 1
            if result in ACTIONS:
                met.append({"entry": entry["entry"], "value": finding["value"]})
        summary[item["id"]] = {"action": item["action"], "counts": {result: counts.get(result, 0) for result in RESULTS},
                               "met": met}
    return summary


def solver_versions(records: list[dict]) -> dict:
    versions = {}
    for entry in records:
        for finding in entry["criteria"]:
            for measured in finding["seeds"].values():
                if isinstance(measured, dict) and measured.get("solver") and measured.get("version"):
                    versions.setdefault(SOLVER_NAMES.get(measured["solver"], measured["solver"]), measured["version"])
    return dict(sorted(versions.items()))


def write_audit(records: list[dict], out: Path, record: dict, limit: float, seeds: tuple[int, ...]) -> dict:
    """The audit's JSON and Markdown reports in ``out``."""
    summary = audit_summary(records, record)
    failing = [entry["entry"] for entry in records if any(found["result"] == "fail" for found in entry["criteria"])]
    warned = [entry["entry"] for entry in records if entry["entry"] not in failing
              and any(found["result"] == "warn" for found in entry["criteria"])]
    broken = [entry for entry in records if entry["generation"]]
    report = {"generated_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
              "criteria_file": "library/triviality.json", "entries_audited": len(records),
              "collections": dict(sorted(Counter(entry["collection"] for entry in records).items())),
              "seeds": list(seeds), "time_limit_seconds": limit, "threads": 1, "solvers": solver_versions(records),
              "criteria": [{key: item[key] for key in ("id", "name", "action", "threshold", "collections")}
                           for item in record["criteria"]],
              "entries_failing": failing, "entries_warned_only": warned,
              "generation_failures": [{"entry": entry["entry"], "error": entry["generation"]} for entry in broken],
              "summary": summary, "entries": records}
    (out / AUDIT_JSON).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")

    def cell(text: str) -> str:
        return str(text).replace("|", "\\|").replace("\n", " ")

    def threshold(item: dict) -> str:
        return ", ".join(f"{key} {value:g}" for key, value in (item["threshold"] or {}).items()) or "none"

    collections = ", ".join(f"{count} {name}" for name, count in report["collections"].items())
    lines = ["# Triviality audit of the OPTLIB library", "",
             f"{report['generated_utc']}: {len(records)} installed entries ({collections}), seeds "
             f"{', '.join(map(str, seeds))} at the defaults, {limit:g} s per solve on one thread. Criteria: "
             f"`library/triviality.json`. Solvers: "
             + (", ".join(f"{name} {version}" for name, version in report["solvers"].items()) or "none")
             + ".", "",
             f"{len(failing)} entries meet at least one fail criterion, {len(warned)} more meet only warn criteria, and "
             f"{len(broken)} could not be generated.", "",
             "| Criterion | Action | Threshold | fail | warn | pass | not checked |",
             "| --- | --- | --- | ---: | ---: | ---: | ---: |"]
    for item in record["criteria"]:
        counts = summary[item["id"]]["counts"]
        lines.append(f"| {item['id']} | {item['action']} | {threshold(item)} | {counts['fail']} | {counts['warn']} | "
                     f"{counts['pass']} | {counts['not checked']} |")
    for item in record["criteria"]:
        met = summary[item["id"]]["met"]
        lines += ["", f"## {item['id']} ({item['action']}): {len(met)} entr{'y' if len(met) == 1 else 'ies'}", "",
                  item["rule"]]
        if met:
            lines += ["", "| Entry | Measured |", "| --- | --- |"]
            lines += [f"| {cell(found['entry'])} | {cell(found['value'])} |" for found in met]
        unmeasured = [entry for entry in records if not entry["generation"] and any(
            found["id"] == item["id"] and found["result"] == "not checked" and applies(item, entry["collection"])
            and not found["value"].startswith(NO_SOLVER) for found in entry["criteria"])]
        if unmeasured:
            lines += ["", "Not measured:", ""]
            lines += [f"- {entry['entry']}: " + cell(next(found["value"] for found in entry["criteria"]
                                                          if found["id"] == item["id"])) for entry in unmeasured]
    if broken:
        lines += ["", f"## Generation failures: {len(broken)}", "", "| Entry | Error |", "| --- | --- |"]
        lines += [f"| {cell(entry['entry'])} | {cell(entry['generation'])} |" for entry in broken]
    marks = {"pass": ".", "fail": "F", "warn": "W", "not checked": "-"}
    ids = [item["id"] for item in record["criteria"]]
    lines += ["", "## Every entry", "", "F: fail, W: warn, .: pass, -: not checked.", "",
              "| Entry | " + " | ".join(ids) + " | Seconds |", "| --- | " + " | ".join(":---:" for _ in ids) + " | ---: |"]
    for entry in records:
        results = {found["id"]: marks[found["result"]] for found in entry["criteria"]}
        lines.append(f"| {cell(entry['entry'])}{' (withdrawn)' if entry.get('withdrawn') else ''} | "
                     + " | ".join(results.get(name, "-") for name in ids) + f" | {entry['seconds']:g} |")
    (out / AUDIT_MARKDOWN).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def audit(entries: list[Path], out: Path, *, workers: int, limit: float, seeds: tuple[int, ...]) -> dict:
    """The audit of ``entries``: ``workers`` entries at a time, each finished one appended to ``audit.jsonl`` (a rerun
    skips the entries it holds), then the reports."""
    record = load_criteria()
    out.mkdir(parents=True, exist_ok=True)
    log = out / AUDIT_LOG
    done = {}
    if log.is_file():
        for line in log.read_text(encoding="utf-8").splitlines():
            if line.strip():
                found = json.loads(line)
                done[found["entry"]] = found
    names = [entry_name(entry) for entry in entries]
    todo = [entry for entry, name in zip(entries, names) if name not in done]
    print(f"Auditing {len(todo)} entries ({len(done)} already in {log.name}) with {workers} workers.", flush=True)
    with concurrent.futures.ProcessPoolExecutor(max(1, workers)) as pool, open(log, "a", encoding="utf-8") as handle:
        futures = {pool.submit(audit_entry, str(entry), limit, seeds): entry for entry in todo}
        for count, future in enumerate(concurrent.futures.as_completed(futures), start=1):
            entry = futures[future]
            try:
                found = future.result()
            except Exception as exc:  # the worker itself broke
                found = {"entry": entry_name(entry), "collection": entry.parts[-3], "criteria": [], "seconds": 0,
                         "generation": f"the audit worker failed: {type(exc).__name__}: {str(exc)[:300]}"}
            done[found["entry"]] = found
            handle.write(json.dumps(found) + "\n")
            handle.flush()
            flags = [f"{item['id']} {item['result']}" for item in found["criteria"] if item["result"] in ACTIONS]
            print(f"[{count}/{len(todo)}] {found['entry']} {found['seconds']:g} s: "
                  + (found["generation"] or ", ".join(flags) or "no criterion met"), flush=True)
    records = [done[name] for name in names if name in done]
    report = write_audit(records, out, record, limit, seeds)
    print(f"Wrote {out / AUDIT_JSON} and {out / AUDIT_MARKDOWN}: {len(report['entries_failing'])} of {len(records)} "
          f"entries meet a fail criterion, {len(report['entries_warned_only'])} more only warn criteria.", flush=True)
    return report


# ---------------------------------------------------------------------------------------------------- command line
def refuse_login_node() -> None:
    from instance_factory import machine
    from instance_factory.generic_validation import compute_job_id

    if machine.login_node(socket.gethostname()) and not machine.setting("ALLOW_LOCAL_COMPUTE"):
        raise SystemExit(f"{socket.gethostname()} is a login node: run this check in a compute job, or pass "
                         "--structure-only")
    if not compute_job_id():
        os.environ["OPTLIB_JOB_ID"] = f"check-contribution-{os.getpid()}"  # this process is the compute job


def main(argv: list[str]) -> int:
    record = load_criteria()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    chosen = parser.add_mutually_exclusive_group(required=True)
    chosen.add_argument("--base", help="the commit the pull request is compared with")
    chosen.add_argument("--entries", nargs="+", metavar="PATH", help="entries or families to check")
    chosen.add_argument("--audit", nargs="*", metavar="PATH",
                        help="audit the triviality criteria on these entries or families (default: every installed entry)")
    chosen.add_argument("--solve", nargs=3, metavar=("MPS", "SOLVER", "LIMIT"), help=argparse.SUPPRESS)
    parser.add_argument("--structure-only", action="store_true", help="check the structure only, without generating")
    parser.add_argument("--time-limit", type=float, default=float(record["time_limit_seconds"]),
                        help=f"seconds per solve (default {record['time_limit_seconds']:g})")
    parser.add_argument("--seeds", default=",".join(map(str, record["seeds"])),
                        help=f"seeds to generate (default {','.join(map(str, record['seeds']))})")
    parser.add_argument("--out", type=Path, help="the folder of the audit's reports")
    parser.add_argument("--workers", type=int, default=None, help="entries audited at a time (default: the CPUs)")
    args = parser.parse_args(argv)
    if args.solve:
        path, solver, limit = args.solve
        print(RESULT_MARK + json.dumps(solve_file(Path(path), solver, float(limit))), flush=True)
        return 0
    seeds = tuple(int(item) for item in args.seeds.split(","))
    if args.audit is not None:
        if not args.out:
            parser.error("--audit needs --out")
        entries = named_entries(args.audit) if args.audit else installed_entries()
        refuse_login_node()
        workers = args.workers or (len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity")
                                   else os.cpu_count() or 1)
        audit(entries, args.out.resolve(), workers=workers, limit=args.time_limit, seeds=seeds)
        return 0
    others = []
    if args.base:
        names, others = entry_folders(changed_paths(args.base))
        entries = [ROOT / name for name in names]
        deleted = [entry for entry in entries if not entry.exists()]
        entries = [entry for entry in entries if entry.exists()]
        for entry in deleted:
            print(f"{entry.relative_to(ROOT).as_posix()}: removed")
    else:
        entries = named_entries(args.entries)
    for path in others:
        print(f"{path}: changed, not an entry's file; the maintainers rebuild the collections' index and catalog")
    if not entries:
        print("No library entry was added or changed.")
        return 0
    if not args.structure_only:
        refuse_login_node()
    reports = []
    for entry in entries:
        started = time.perf_counter()
        report = check_entry(entry, structure_only=args.structure_only, limit=args.time_limit, seeds=seeds,
                             record=record)
        text = format_report(report) + f"\n  {'time':<11} {time.perf_counter() - started:.1f} s"
        print(text + "\n", flush=True)
        reports.append((report, text))
    failed = [report for report, _ in reports if report["failed"]]
    warned = sum(1 for report, _ in reports for part in report["sections"] if part.get("warnings"))
    print(f"{len(reports) - len(failed)} of {len(reports)} entries passed."
          + (f" {warned} entr{'y has' if warned == 1 else 'ies have'} warnings for the reviewers." if warned else ""))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
            handle.write("## Contributed entries\n\n```\n" + "\n\n".join(text for _, text in reports)
                         + f"\n```\n\n{len(reports) - len(failed)} of {len(reports)} entries passed. A criterion of "
                         "library/triviality.json whose action is fail fails the check; the warnings are for the "
                         "reviewers.\n")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
