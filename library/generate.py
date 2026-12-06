"""Generate instances of a library problem: the instance data (data.json) and the model (model.mps for a MILP,
model.qps for a QP, model.dat-s in SDPA sparse format for an SDP) for given seeds.

In a downloaded problem folder, next to its generator:

    python generate.py --seeds 1-10 --out instances/
    python generate.py --scale 4 --seeds 1-10 --out instances/ [--set name=value] [--format both|data|model]
    python generate.py --describe
    python generate.py --check instances/<family>/seed_1 solution.json

In the repository, where problems live in collections (library/milp/<family>/<version>/), name the problem:

    python library/generate.py --list
    python library/generate.py lotsize --scale 4 --seeds 1-10 --out instances/
    python library/generate.py lotsize --describe
    python library/generate.py lotsize --check instances/lotsize/seed_1 solution.json

The defaults are a small instance that is not quick to solve. --scale multiplies every adjustable size parameter's
default by the factor, up to 1024 (rounded for integers, at least its declared minimum, past its declared maximum when
the factor takes it there); --set then changes any parameter inside its declared range.

--describe lists the parameters, the fields of data.json and the fields of a solution. --check reads a seed's
data.json and a solution, a JSON object with those solution fields, and runs the problem's checker
(problem_checker.py): it prints whether the solution meets every requirement of the problem, each violation it
finds, and the objective value of a feasible solution. It exits with status 0 when the solution is feasible, 1
otherwise.

Needs Python 3.10+ and what the generator imports (PySCIPOpt, and NumPy for some problems); not the OPTLIB harness. A QP
or SDP problem's folder holds formats.py, which writes its QPS or SDPA file.
"""
from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIBRARY = HERE
# A downloaded problem folder holds one problem next to this script.
SINGLE = (HERE / "metadata.json").is_file()


def entries() -> list[dict]:
    """Every problem, with its directory: this folder's, or every entry of every collection."""
    if SINGLE:
        return [{**json.loads((HERE / "metadata.json").read_text()), "collection": "", "path": HERE}]
    found = []
    for path in sorted(LIBRARY.glob("*/*/*/metadata.json")):
        item = json.loads(path.read_text())
        found.append({**item, "collection": path.parents[2].name, "path": path.parent})
    return found


def entry_dir(name: str | None) -> Path:
    """This folder's problem, or ``family`` (its newest version), ``family/version``, or either prefixed by its
    collection (``milp/...``)."""
    if SINGLE:
        meta = json.loads((HERE / "metadata.json").read_text())
        if name and name.strip("/").split("/")[0] not in (meta["family_id"], ""):
            raise SystemExit(f"This folder holds {meta['family_id']}, not {name}")
        return HERE
    if not name:
        raise SystemExit(f"Name a problem; see `python {Path(__file__).name} --list`")
    parts = name.strip("/").split("/")
    matches = [item for item in entries() if (
        parts == [item["family_id"]] or parts == [item["family_id"], item["version"]]
        or parts == [item["collection"], item["family_id"]] or parts == [item["collection"], item["family_id"], item["version"]])]
    if not matches:
        raise SystemExit(f"No library entry {name!r}; see `python {Path(__file__).name} --list`")
    if len({item["collection"] for item in matches}) > 1:
        raise SystemExit(f"{name!r} exists in several collections; prefix it, for example milp/{name}")
    return max(matches, key=lambda item: item["created_utc"])["path"]


def seeds_of(text: str) -> list[int]:
    """``1-20``, ``3,7,9`` or a mix (``1-5,10``)."""
    seeds = []
    for part in text.split(","):
        first, _, last = part.strip().partition("-")
        seeds += list(range(int(first), int(last) + 1)) if last else [int(first)]
    if not seeds or len(seeds) != len(set(seeds)):
        raise SystemExit("--seeds needs distinct integers, for example 1-20")
    return seeds


SCALES = (0.125, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192, 256, 384, 512, 768, 1024)


def size_parameters(schema: list[dict]) -> list[dict]:
    """The parameters --scale moves: adjustable size parameters with a positive numeric default."""
    return [item for item in schema if item.get("role") == "size" and item.get("adjustable") is not False
            and item.get("type") in ("integer", "number") and isinstance(item.get("default"), (int, float))
            and not isinstance(item.get("default"), bool) and item["default"] > 0]


def scaled(item: dict, factor: float):
    """A size parameter at factor times its default: rounded for integers, at least its declared minimum. The scale
    goes past the declared maximum; scale.json records the factors that build."""
    if factor == 1:
        return item["default"]
    low = item.get("minimum")
    if item.get("type") == "integer":
        value = int(round(item["default"] * factor))
        low = None if low is None else math.ceil(low)
    else:
        value = float(f"{item['default'] * factor:.4g}")
    return value if low is None else max(low, value)


def profile_of(path: Path, settings: list[str], scale: float | None = None) -> dict:
    """Declared defaults, then the scale factor, then --set values; checked against the declared ranges, where a size
    parameter, as --scale moves it, may pass its declared maximum."""
    schema = json.loads((path / "parameter_schema.json").read_text())
    entries_by_name = {item["name"]: item for item in schema}
    profile = {item["name"]: item["default"] for item in schema if "default" in item}
    if scale is not None:
        if not 0 < scale <= max(SCALES):
            raise SystemExit(f"--scale must lie in (0, {max(SCALES):g}]")
        profile.update({item["name"]: scaled(item, scale) for item in size_parameters(schema)})
    for item in settings:
        name, separator, raw = item.partition("=")
        if not separator or name not in entries_by_name:
            raise SystemExit(f"--set needs a declared parameter: {', '.join(entries_by_name)}")
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            value = raw
        entry = entries_by_name[name]
        if entry.get("type") == "integer" and not (isinstance(value, int) and not isinstance(value, bool)):
            raise SystemExit(f"{name} must be an integer")
        if entry.get("type") == "number" and not (isinstance(value, (int, float)) and not isinstance(value, bool)):
            raise SystemExit(f"{name} must be a number")
        if entry.get("adjustable") is False and value != entry.get("default"):
            raise SystemExit(f"{name} is fixed at {entry.get('default')} in this generator")
        low, high = entry.get("minimum"), entry.get("maximum")
        if entry in size_parameters(schema):  # --scale takes a size parameter past its declared maximum; so does --set
            high = None
        if isinstance(value, (int, float)) and (low is not None and value < low or high is not None and value > high):
            raise SystemExit(f"{name} must lie in its validated range {low}–{high}" if high is not None
                             else f"{name} must be at least {low}")
        profile[name] = value
    return profile


def load(path: Path):
    code = (path / "generator.py").read_bytes()
    expected = json.loads((path / "metadata.json").read_text())["generator_sha256"]
    if hashlib.sha256(code).hexdigest() != expected:
        raise SystemExit(f"{path / 'generator.py'} does not match the hash in its metadata")
    spec = importlib.util.spec_from_file_location(f"library_{path.parent.name}_{path.name}", path / "generator.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The model file a seed of each collection writes; generate.py's --format model (or its old name mps) writes it.
MODEL_FILES = {"milp": "model.mps", "qp": "model.qps", "sdp": "model.dat-s"}


def collection_of(path: Path) -> str:
    """The form of the entry's models: milp, qp (the QP collections: convex, nonconvex, MIQP, QUBO) or sdp."""
    collection = json.loads((path / "metadata.json").read_text()).get("collection") or "milp"
    return "qp" if collection in ("convex-qp", "nonconvex-qp", "miqp", "qubo") else collection


def formats():
    """``formats.py`` beside this script: the QPS writer of the QP collection and the SDPA writer of the SDP one."""
    spec = importlib.util.spec_from_file_location("library_formats", HERE / "formats.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_model(model, collection: str, path: Path) -> dict:
    """Write a built model in its collection's format; its numbers of variables and constraints (a QP's objective
    epigraph is not counted: the QPS file holds the objective in its QUADOBJ section). An SDP's build_model returns
    its model as plain data, written in SDPA sparse format."""
    if collection == "sdp":
        formats().write_sdpa(model, path)
        return formats().sdp_sizes(model)
    if collection == "qp":
        form = formats().qp_form(model)
        formats().write_qps(form, path)
        return {"variables": len(form["variables"]), "constraints": len(form["rows"])}
    model.hideOutput()
    model.writeProblem(str(path), trans=False)
    return {"variables": model.getNVars(transformed=False), "constraints": model.getNConss(transformed=False)}


def model_sizes(model, collection: str) -> dict:
    """A built model's numbers of variables and constraints, as ``write_model`` counts them."""
    if collection == "sdp":
        return formats().sdp_sizes(model)
    if collection == "qp":
        form = formats().qp_form(model)
        return {"variables": len(form["variables"]), "constraints": len(form["rows"])}
    return {"variables": model.getNVars(transformed=False), "constraints": model.getNConss(transformed=False)}


def generate(name: str | None, seeds: list[int], out: Path, settings: list[str], fmt: str,
             scale: float | None = None) -> list[Path]:
    path = entry_dir(name)
    meta = json.loads((path / "metadata.json").read_text())
    profile = profile_of(path, settings, scale)
    module = load(path)
    collection = collection_of(path)
    written = []
    for seed in seeds:
        target = out / meta["family_id"] / f"seed_{seed}"
        target.mkdir(parents=True, exist_ok=True)
        data = module.generate_data(seed, copy.deepcopy(profile))
        if fmt in ("both", "data"):
            (target / "data.json").write_text(json.dumps(data))
        if fmt in ("both", "model", "mps"):
            write_model(module.build_model(copy.deepcopy(data)), collection, target / MODEL_FILES[collection])
        (target / "instance.json").write_text(json.dumps({
            "entry": meta["id"], "generator_sha256": meta["generator_sha256"], "seed": seed, "scale": scale,
            "profile": profile}, indent=2))
        written.append(target)
        print(f"{target}", flush=True)
    return written


def literal(path: Path, name: str):
    """The module-level literal ``name`` of a Python file, read without running the file; None when the file or the
    constant is missing or the constant is not a literal."""
    if not path.is_file():
        return None
    for node in ast.parse(path.read_text()).body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        if any(isinstance(target, ast.Name) and target.id == name for target in targets) and node.value is not None:
            try:
                return ast.literal_eval(node.value)
            except (ValueError, TypeError, SyntaxError):
                return None
    return None


def fields(path: Path, name: str) -> dict:
    """DATA_FIELDS or SOLUTION_FIELDS of an entry: the generator's, else (for the solution fields) its checker's."""
    for module in ("generator.py", "problem_checker.py") if name == "SOLUTION_FIELDS" else ("generator.py",):
        found = literal(path / module, name)
        if isinstance(found, dict) and found:
            return found
    return {}


def read_json(path: Path, what: str):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        raise SystemExit(f"No {what} at {path}")
    except json.JSONDecodeError as error:
        raise SystemExit(f"The {what} at {path} is not valid JSON: {error}")


def check(name: str | None, instance: Path, solution_path: Path) -> bool:
    """Check a solution of an instance with the entry's problem checker (problem_checker.py), which reads the problem's
    data and the solution and tests the problem's own requirements. ``instance`` is a seed's folder or its data.json;
    the solution is a JSON object with the problem's solution fields. Prints the verdict, the violations and the
    objective value; True when the solution is feasible."""
    path = entry_dir(name)
    meta = json.loads((path / "metadata.json").read_text())
    if not (path / "problem_checker.py").is_file():
        raise SystemExit(f"{meta['family_id']} has no problem checker")
    data = read_json(instance / "data.json" if instance.is_dir() else instance, "instance data")
    solution = read_json(solution_path, "solution")
    if not isinstance(data, dict) or not isinstance(solution, dict):
        raise SystemExit("The instance data and the solution must each be a JSON object")
    # The checker reads the problem's data only, not the feasible solution the generator planted.
    public = {key: value for key, value in data.items() if key != "feasibility_witness"}
    spec = importlib.util.spec_from_file_location(f"library_checker_{path.parent.name}_{path.name}",
                                                  path / "problem_checker.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    try:
        violations = [str(item) for item in checker.check_solution(copy.deepcopy(public), copy.deepcopy(solution))]
    except Exception as error:
        raise SystemExit(f"The checker could not read the solution: {type(error).__name__}: {error}")
    if violations:
        print(f"Infeasible: the solution breaks {len(violations)} requirement{'s' if len(violations) > 1 else ''} "
              f"of {meta['family_id']}.")
        for item in violations[:20]:
            print(f"  - {item}")
        if len(violations) > 20:
            print(f"  ... and {len(violations) - 20} more")
        return False
    print(f"Feasible: the solution meets every requirement of {meta['family_id']}.")
    sense = getattr(checker, "OBJECTIVE_SENSE", None)
    if sense:
        try:
            value = float(checker.solution_objective(copy.deepcopy(public), copy.deepcopy(solution)))
        except Exception as error:
            raise SystemExit(f"The checker could not compute the objective: {type(error).__name__}: {error}")
        print(f"Objective ({sense}): {value!r}")
    return True


def describe(name: str | None) -> None:
    path = entry_dir(name)
    meta = json.loads((path / "metadata.json").read_text())
    built = json.loads((path / "formulation.json").read_text()) if (path / "formulation.json").is_file() else {}
    current = built.get("generator_sha256") == meta["generator_sha256"]
    summary = (built.get("summary") or built.get("formulation_summary") if current else None) \
        or meta.get("formulation_summary") or meta.get("description") or ""
    print(f"{meta['family_id']}: {(built.get('title') if current else None) or meta.get('title')}\n{summary}\n\nParameters:")
    for item in json.loads((path / "parameter_schema.json").read_text()):
        print(f"  {item['name']:<24} {item.get('role', ''):<10} default {item.get('default')!s:<8} "
              f"range {item.get('minimum')}–{item.get('maximum')}  {item.get('description', '')}")
    ladder = json.loads((path / "scale.json").read_text()) if (path / "scale.json").is_file() else {}
    if ladder.get("generator_sha256") == meta["generator_sha256"] and ladder.get("steps"):
        print("\nScale (--scale FACTOR; sizes are medians over seeds):")
        for step in ladder["steps"]:
            print(f"  {step['factor']:<6g} {step['variables']:>10,} variables {step['constraints']:>10,} constraints  "
                  f"{json.dumps(step['set'])}")
    for title, constant in (("Data fields (data.json)", "DATA_FIELDS"), ("Solution fields", "SOLUTION_FIELDS")):
        found = fields(path, constant)
        if found:
            print(f"\n{title}:")
            for key, text in found.items():
                print(f"  {key:<24} {text}")
    if (path / "problem_checker.py").is_file():
        command = "python generate.py" if SINGLE else f"python library/generate.py {meta['family_id']}"
        print(f"\nCheck a solution: {command} --check <instance folder> <solution.json>")


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="generate.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("entry", nargs="?", help="the problem (family or family/version); omit it in a problem folder")
    parser.add_argument("--list", action="store_true", help="list the problems")
    parser.add_argument("--describe", action="store_true",
                        help="describe the problem, its parameters, its scale and the fields of its data and solutions")
    parser.add_argument("--check", nargs=2, type=Path, metavar=("INSTANCE", "SOLUTION"),
                        help="check a solution with the problem's checker: INSTANCE is a seed's folder (or its "
                             "data.json), SOLUTION a JSON file with the solution fields --describe lists")
    parser.add_argument("--scale", type=float, help="multiply every size parameter's default by this factor")
    parser.add_argument("--seeds", default="1-5")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE")
    parser.add_argument("--out", type=Path, default=Path("instances"))
    parser.add_argument("--format", choices=["both", "data", "model", "mps"], default="both",
                        help="both, data (data.json only) or model (the model file only; mps is its old name)")
    args = parser.parse_args(argv)
    if args.list:
        newest = {}
        for item in entries():
            if item["created_utc"] > newest.get(item["family_id"], {}).get("created_utc", ""):
                newest[item["family_id"]] = item
        for family, item in sorted(newest.items()):
            print(f"{family:<36} {str(item.get('title'))[:60]}")
    elif args.describe:
        describe(args.entry)
    elif args.check:
        if not check(args.entry, *args.check):
            raise SystemExit(1)
    else:
        generate(args.entry, seeds_of(args.seeds), args.out, args.set, args.format, args.scale)


if __name__ == "__main__":
    main(sys.argv[1:])
