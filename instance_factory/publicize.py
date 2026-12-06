"""The public form of a library entry, and this machine's record of where the entry was built.

An entry's JSON files come from the run that built it, and the run's records name the machine that ran it: its
directories, the compute node and job, the scheduler account and the Python environment. The public form of each file
keeps everything a reader of the library uses and leaves those out (``public_record``):

- ``metadata.json``: without ``source_run`` and ``selected_from.run``, the run directories.
- ``config.json``: without ``slurm`` and ``compute``, the machine's scheduler account, partition, modules and Python
  environment (the jobs' time, CPUs and memory there fill in what ``resources`` leaves out), and without ``reference.path``,
  the run's copy of the original instance.
- ``summary.json``: without ``host``, ``slurm_job_id`` and ``job_id``, also in each instance's manifest.
- ``final_recipe.json``: ``reuse_command`` generates with the entry's own configuration and generator.
- ``reference.json``: without ``path``, the run's copy of the original instance; its ``url`` and ``sha256`` stay.
- ``evidence/index.json``: without ``raw_path`` and ``text_path``, the run's snapshots of the sources.
- every file: a path inside the run relative to the run (the instance directories and the modules of the crosscheck
  and the problem check in ``summary.json``: ``attempt_1/instances/seed_7``), any other absolute path by its name.

``publicize`` rewrites an entry's files to their public form and adds what it left out to this machine's record of the
entry, kept outside the library (``machine.provenance_dir()``, one file per entry). ``restored`` reads a file of an
entry with those values back in place and ``source_run`` names the run, so the publish steps and ``library``
commands that read the run work on a public entry as before. ``library add`` publicizes every entry it adds and
``library publicize`` the entries already installed.
"""
from __future__ import annotations

import copy
import json
import os
import re
import uuid
from pathlib import Path, PurePosixPath

from . import machine

KEYS = ("collection", "family_id", "version")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
JOB_KEYS = ("host", "slurm_job_id", "job_id")
RESOURCE_KEYS = ("cpus", "memory", "time")
# A whole string that is an absolute path of two or more parts, and an absolute path of three or more parts in text.
WHOLE_PATH = re.compile(r"/[^\s/]+(?:/[^\s/]+)+/?")
EMBEDDED_PATH = re.compile(r"(?<![\w.:/~-])(?:/[\w.+-]+){3,}/?")


def _metadata(entry: Path) -> dict:
    path = entry / "metadata.json"
    try:
        data = json.loads(path.read_text()) if path.is_file() else {}
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def place(entry: Path, meta: dict | None = None) -> str:
    """The entry's place in the library: ``<collection>/<family>/<version>``, as in ``library/milp/air05/12f65bb3ea7d``."""
    meta = _metadata(entry) if meta is None else meta
    parts = [str(meta.get("collection") or entry.parent.parent.name), str(meta.get("family_id") or entry.parent.name),
             str(meta.get("version") or entry.name)]
    if not all(NAME.fullmatch(part) for part in parts):
        parts = [entry.parent.parent.name, entry.parent.name, entry.name]
    return "/".join(parts)


def record_file(entry: Path, meta: dict | None = None) -> Path:
    """This machine's record of where the entry was built."""
    return machine.provenance_dir() / f"{place(entry, meta)}.json"


def record(entry: Path) -> dict:
    """This machine's record of the entry: its ``source_run`` and the values its public files leave out (``removed``,
    by file); empty for a directory that is not an entry, or an entry built elsewhere."""
    if not (entry / "metadata.json").is_file():
        return {}
    path = record_file(entry)
    try:
        data = json.loads(path.read_text()) if path.is_file() else {}
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def source_run(entry: Path) -> Path | None:
    """The run that built the entry, as this machine recorded it or as an entry not yet publicized names it."""
    value = record(entry).get("source_run") or _metadata(entry).get("source_run")
    return Path(value) if value else None


def _put(data, path: list, item: dict):
    """``data`` with one recorded value back at ``path`` (``absent``: a key the public form added)."""
    if not path:
        return data if item.get("absent") else item.get("value")
    container = data
    for key in path[:-1]:
        if isinstance(container, dict):
            container = container.setdefault(key, {})
        elif isinstance(container, list) and isinstance(key, int) and 0 <= key < len(container):
            container = container[key]
        else:
            return data
    last = path[-1]
    if isinstance(container, dict):
        if item.get("absent"):
            container.pop(last, None)
        else:
            container[last] = item.get("value")
    elif isinstance(container, list) and isinstance(last, int) and 0 <= last < len(container) and not item.get("absent"):
        container[last] = item.get("value")
    return data


def restored(directory: Path, name: str):
    """A JSON file of a run or an entry (``name``, relative to it), with the values its public form left out back in
    place where this machine recorded them."""
    data = json.loads((directory / name).read_text())
    for item in (record(directory).get("removed") or {}).get(name) or []:
        data = _put(data, list(item["path"]), item)
    return data


def _public_text(text: str, run: str | None) -> str:
    """A string without this machine's paths: one inside the run relative to it, any other absolute path by its
    name."""
    if run:
        if text == run:
            return "."
        if text.startswith(run + "/"):
            return text[len(run) + 1:]
        text = text.replace(run + "/", "")
    if WHOLE_PATH.fullmatch(text):
        return PurePosixPath(text).name
    return EMBEDDED_PATH.sub(lambda found: PurePosixPath(found.group(0)).name
                             if machine.local_path(found.group(0)) else found.group(0), text)


def public_record(name: str, data, *, run: str | Path | None = None, entry: str | None = None) -> tuple:
    """The public form of one JSON file of an entry (``name`` relative to the entry, such as ``summary.json`` or
    ``evidence/index.json``) and what it leaves out: a list of ``{"path", "value"}`` (``{"path", "absent"}`` for a key
    it adds). ``run`` is the run that built the entry; ``entry`` its place in the library, for ``reuse_command``."""
    public, removed = copy.deepcopy(data), []
    run = str(run).rstrip("/") if run else None

    def drop(container, key, path: list) -> None:
        if isinstance(container, dict) and key in container:
            removed.append({"path": path + [key], "value": container.pop(key)})

    base = PurePosixPath(name).name
    if isinstance(public, dict) and base == "metadata.json":
        drop(public, "source_run", [])
        drop(public.get("selected_from"), "run", ["selected_from"])
    elif isinstance(public, dict) and base == "config.json":
        slurm, resources = public.get("slurm"), public.get("resources")
        if isinstance(slurm, dict):  # the jobs' size, which ``resources`` overrides key by key (compute.resources)
            merged = {**{key: slurm[key] for key in RESOURCE_KEYS if key in slurm},
                      **(resources if isinstance(resources, dict) else {})}
            if merged and merged != resources:
                removed.append({"path": ["resources"], **({"value": resources} if "resources" in public
                                                          else {"absent": True})})
                public["resources"] = merged
        drop(public, "slurm", [])
        drop(public, "compute", [])
        drop(public.get("reference"), "path", ["reference"])
    elif isinstance(public, dict) and base == "summary.json":
        for key in JOB_KEYS:
            drop(public, key, [])
        for index, item in enumerate(public.get("instances") or []):
            for key in JOB_KEYS:
                drop((item or {}).get("manifest") if isinstance(item, dict) else None, key, ["instances", index, "manifest"])
    elif isinstance(public, dict) and base == "final_recipe.json" and entry and "reuse_command" in public:
        command = (f"python run.py generate --config library/{entry}/config.json --generator "
                   f"library/{entry}/generator.py --run-dir NEW_RUN_DIRECTORY")
        if public["reuse_command"] != command:
            removed.append({"path": ["reuse_command"], "value": public["reuse_command"]})
            public["reuse_command"] = command
    elif isinstance(public, dict) and base == "reference.json":
        drop(public, "path", [])
    elif isinstance(public, list) and name == "evidence/index.json":
        for index, item in enumerate(public):
            for key in ("raw_path", "text_path"):
                drop(item, key, [index])

    def walk(value, path: list):
        if isinstance(value, dict):
            for key in list(value):
                value[key] = walk(value[key], path + [key])
        elif isinstance(value, list):
            for index, item in enumerate(value):
                value[index] = walk(item, path + [index])
        elif isinstance(value, str):
            text = _public_text(value, run)
            if text != value:
                removed.append({"path": path, "value": value})
                return text
        return value

    return walk(public, []), removed


def _dump(data, like: str) -> str:
    """JSON text in the layout of the file it replaces: its indentation, its escaping of non-ASCII characters and its
    final newline."""
    lines = like.lstrip().split("\n", 2)
    indent = len(lines[1]) - len(lines[1].lstrip(" ")) if len(lines) > 1 else None
    text = json.dumps(data, indent=indent or None, ensure_ascii=like.isascii(),
                      separators=(",", ":") if indent is None and '": ' not in like and '":' in like else None)
    return text + ("\n" if like.endswith("\n") else "")


def _write(path: Path, text: str) -> None:
    """Write whole or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(text)
    os.replace(temporary, path)


def publicize(entry: Path, *, write: bool = True) -> dict[str, list]:
    """Rewrite the entry's JSON files to their public form, first adding what they leave out to this machine's record
    of the entry (with ``write`` False, change nothing). What each changed file leaves out, by file; empty for a public
    entry."""
    meta = _metadata(entry)
    if not meta:
        raise ValueError(f"{entry} is not a library entry (no metadata.json)")
    kept = record(entry)
    run = kept.get("source_run") or meta.get("source_run")
    where = place(entry, meta)
    changed, texts = {}, {}
    for path in sorted(entry.rglob("*.json")):
        name = path.relative_to(entry).as_posix()
        text = path.read_text()
        public, removed = public_record(name, json.loads(text), run=run, entry=where)
        if removed:
            changed[name], texts[path] = removed, _dump(public, text)
    if not changed or not write:
        return changed
    merged = {name: {json.dumps(item["path"]): item for item in items}
              for name, items in (kept.get("removed") or {}).items()}
    for name, items in changed.items():
        merged.setdefault(name, {}).update({json.dumps(item["path"]): item for item in items})
    _write(record_file(entry, meta), json.dumps({
        "id": where, "generator_sha256": meta.get("generator_sha256"), "source_run": run,
        "removed": {name: list(items.values()) for name, items in sorted(merged.items())}}, indent=1) + "\n")
    for path, text in texts.items():
        _write(path, text)
    return changed
