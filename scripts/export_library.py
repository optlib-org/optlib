"""Export the problem library for the website.

Writes ``web/public/library/index.json``: every collection of the library's registry (``library/collections.json``),
in its order, with its problem form and formulation, the files each seed writes and its number of problems, a
collection without entries among them; and, per family, its newest entry with the fields the site shows. Beside it, per
entry, the files a visitor downloads (see ``instance_factory/site.py``), and a copy of the library's triviality criteria
(``library/triviality.json``). Reads only the library; it runs no generator and calls no API.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from instance_factory.site import collections as registry, read_json, summary, write_files  # noqa: E402,F401  (summary: used by tests)
from instance_factory.sources import citation  # noqa: E402,F401


def newest(collection: Path) -> list[Path]:
    """The newest version of every family in a collection, leaving out a family whose newest version is withdrawn
    (its model does not solve the problem it names)."""
    chosen: dict[str, tuple[str, Path]] = {}
    for path in sorted(collection.glob("*/*/metadata.json")):
        meta = read_json(path)
        if meta["family_id"] not in chosen or meta["created_utc"] > chosen[meta["family_id"]][0]:
            chosen[meta["family_id"]] = (meta["created_utc"], path.parent)
    return [chosen[family][1] for family in sorted(chosen)
            if not read_json(chosen[family][1] / "metadata.json").get("withdrawn")]


def export(library: Path, output: Path) -> dict:
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    collections, entries = [], []
    for record in registry(library):
        collection = library / record["id"]
        chosen = newest(collection) if collection.is_dir() else []
        curated = read_json(collection / "sources.json") if (collection / "sources.json").is_file() else {}
        collections.append({**record, "count": len(chosen)})
        for entry in chosen:
            item = summary(entry, record["id"], curated)
            write_files(entry, output / record["id"] / item["family"], item["family"], library / "generate.py")
            entries.append(item)
    index = {"collections": collections, "entries": entries}
    (output / "index.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
    if (library / "triviality.json").is_file():
        shutil.copy2(library / "triviality.json", output / "triviality.json")
    return index


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=ROOT / "library")
    parser.add_argument("--output", type=Path, default=ROOT / "web/public/library")
    args = parser.parse_args()
    index = export(args.library.resolve(), args.output.resolve())
    print(f"Exported {len(index['entries'])} entries in {len(index['collections'])} collections to {args.output}")


if __name__ == "__main__":
    main()
