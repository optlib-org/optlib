"""Retain a completed scratch run under durable project storage."""
import argparse
import ast
import json
import shutil
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("run", type=Path)
parser.add_argument("destination", type=Path)
args = parser.parse_args()
source, destination = args.run.resolve(), args.destination.resolve()
summary = json.loads((source / "summary.json").read_text())
if not summary.get("success") or not summary.get("slurm_success"):
    parser.error("Only independently validated, Slurm-completed runs may be published")
if destination.exists():
    parser.error("Destination already exists; use a new version")
shutil.copytree(source, destination)
# Replace artifact paths in structured records; keep raw logs as historical evidence.
for path in destination.rglob("*.json"):
    if path.name in {"data.json", "solution.json", "config.json", "problem.json", "model_structure.json"}:
        # These are mathematical inputs/outputs or fingerprinted configuration.
        continue
    text = path.read_text()
    if str(source) in text:
        path.write_text(text.replace(str(source), str(destination)))
# Resumed/reused runs may retain their upstream scratch paths in the copied index.
# Each evidence file is present locally in the archive, so make those links self-contained.
for index in destination.rglob("evidence/index.json"):
    records = json.loads(index.read_text())
    for record in records:
        if record.get("snapshot_included") is False:
            continue
        for field in ("raw_path", "text_path"):
            local = index.parent / Path(record[field]).name
            if not local.is_file():
                raise RuntimeError(f"Missing archived evidence: {local}")
            record[field] = str(local)
    index.write_text(json.dumps(records, ensure_ascii=False, indent=2))
# Keep final synthesis assumptions beside the accepted code, including changes made by repairs.
module = ast.parse((destination / "generator.py").read_text())
recipe_doc = next((ast.get_docstring(node) for node in module.body
                   if isinstance(node, ast.FunctionDef) and node.name == "generate_data"), None)
recipe_path = destination / "final_recipe.json"
recipe = json.loads(recipe_path.read_text()) if recipe_path.exists() else {}
recipe.update({
    "generator_sha256": summary["generator_sha256"],
    "synthetic_data": summary.get("synthetic_data"),
    "synthetic_data_permitted": summary.get("synthetic_data_permitted"),
    "implementation_recipe": recipe_doc,
    "source_of_truth": "generator.py and per-instance data.json",
    "note": "specification.json is the initial agent plan; final code and repair traces record implementation changes.",
})
recipe_path.write_text(json.dumps(recipe, ensure_ascii=False, indent=2))
print(destination)
