"""The formulation a library entry shows: the model its accepted generator builds, described by the agent.

The specification is the agent's plan before any code. Repairs during validation change the generator (most often how
``generate_data`` draws the data) without rewriting the plan, so ``library describe`` gives the agent the accepted
generator, the specification with its amendments and a model the generator built, and asks for the formulation as
built. The answer is checked by family (``families.py``) against the models of the accepted run: the objective sense,
every declared family present with its declared type, and every variable and row in a declared family. An answer that
fails goes back to the agent with the problems found. The passing answer is written to ``formulation.json`` beside the
generator, with the generator's hash; the site and the entry's README show it in place of the specification.

``library typeset`` (and ``describe``, after its answer passes) asks the agent for the formulation in LaTeX: the
objective, each variable family's symbol, domain and index domain, and each constraint family's rows, index domain
and the condition under which it exists. Every string must parse with KaTeX as the site renders it
(``web/scripts/check-latex.mjs``), and the families must be the described ones, by name; an answer that fails goes
back with the problems. The LaTeX is kept under ``latex`` in ``formulation.json``.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from . import families, generic_prompts, publicize
from .llm import TruncatedOutput

ROOT = Path(__file__).resolve().parents[1]
FILE = "formulation.json"
ATTEMPTS = 3
MODELS = 2  # validation models of the accepted run checked against an answer
MAX_TOKENS = 12000
TITLE_CHARACTERS = 72


def current(entry: Path) -> dict | None:
    """The entry's formulation, when it describes the entry's generator."""
    path = entry / FILE
    if not path.is_file():
        return None
    record = json.loads(path.read_text())
    meta = json.loads((entry / "metadata.json").read_text())
    return record if record.get("generator_sha256") == meta["generator_sha256"] else None


def built_models(entry: Path, generator_sha256: str) -> list[dict]:
    """Snapshots of models the accepted generator built: the validation instances of its accepted run (their
    directories as this machine recorded them, ``publicize.restored``)."""
    summary = publicize.restored(entry, "summary.json")
    models = []
    for item in summary.get("instances") or []:
        path = Path(item["directory"]) / "model_structure.json"
        if (item.get("manifest") or {}).get("generator_sha256") == generator_sha256 and path.is_file():
            models.append(json.loads(path.read_text()))
        if len(models) == MODELS:
            break
    if not models:
        raise ValueError(f"{entry} has no model built by its generator in the accepted run")
    return models


def _prefix(name: str) -> str:
    """A name's alphabetic tokens before its first index: linearization_12_0 -> linearization."""
    tokens = []
    for token in str(name).split("_"):
        if not token.isalpha():
            break
        tokens.append(token)
    return "_".join(tokens) or str(name)[:1]


def outline(model: dict) -> str:
    """The built model by name prefix: counts, variable types and an example name."""
    def groups(items, typed):
        found = {}
        for item in items:
            group = found.setdefault(_prefix(item["name"]), {"count": 0, "types": {}, "example": item["name"]})
            group["count"] += 1
            if typed:
                group["types"][item["type"].lower()] = group["types"].get(item["type"].lower(), 0) + 1
        return [f"  {name}_*: {group['count']:,}" + (" (" + ", ".join(f"{count:,} {kind}" for kind, count in
                                                                     group["types"].items()) + ")" if typed else "")
                + f", e.g. {group['example']}" for name, group in sorted(found.items(), key=lambda item: -item[1]["count"])]

    if model.get("form") == "sdp":
        # An SDP: its positive semidefinite matrix variables with their sizes, its scalars and its constraints.
        return "\n".join([f"Objective: {model['sense']}", f"Matrix variables, positive semidefinite ({len(model['matrices']):,}):",
                          *(f"  {item['name']}: {item['size']:,} by {item['size']:,}" for item in model["matrices"]),
                          f"Scalar variables ({len(model['scalars']):,}):", *groups(model["scalars"], False),
                          f"Constraints ({len(model['constraints']):,}):", *groups(model["constraints"], False)])
    return "\n".join([f"Objective: {model['sense']}", f"Variables ({len(model['variables']):,}):",
                      *groups(model["variables"], True), f"Rows ({len(model['rows']):,}):", *groups(model["rows"], False)])


def problems(answer: dict, models: list[dict]) -> list[str]:
    """What keeps an answer from describing the built models."""
    declared, found = families.from_specification(answer)
    for key in ("title", "summary", "formulation_summary", "data_recipe"):
        value = answer.get(key)
        if not (isinstance(value, str) or key == "data_recipe" and isinstance(value, list)) or not _steps(value):
            found.append(f"{key} must be nonempty text")
    title, summary = str(answer.get("title") or ""), str(answer.get("summary") or "")
    if len(title) > TITLE_CHARACTERS or re.search(r"[;()]", title):
        found.append(f"title must be at most {TITLE_CHARACTERS} characters without semicolons or parentheses; "
                     f"{title[:90]!r} has {len(title)}")
    if len(summary.split()) > 70:
        found.append(f"summary must be at most 70 words; it has {len(summary.split())}")
    objective = answer.get("objective")
    if not isinstance(objective, dict) or not str(objective.get("expression") or "").strip():
        found.append("objective needs an expression")
    if declared is None or any(model.get("form") == "sdp" for model in models):
        # The declared families name an SDP's matrix variables and constraint families, which carry no names by entry.
        return found
    found += families.check(models, declared)
    for key, kind, items in (("variables", "variable", declared["variables"]), ("rows", "constraint", declared["constraints"])):
        names = [family["name"] for family in items]
        loose = {}
        for model in models:
            for item in model[key]:
                if families.family_of(item["name"], names) is None:
                    loose[_prefix(item["name"])] = loose.get(_prefix(item["name"]), 0) + 1
        if loose:
            found.append(f"{key} of the built model belong to no declared {kind} family: "
                         + ", ".join(f"{name}_* ({count:,})" for name, count in sorted(loose.items(), key=lambda item: -item[1])[:8]))
    return found


def _steps(recipe) -> str:
    if isinstance(recipe, list):
        return " ".join(f"{index}. {str(step).strip()}" for index, step in enumerate(recipe, 1))
    return str(recipe).strip()


def record(answer: dict, generator_sha256: str, model: str | None, checked: int) -> dict:
    """What ``formulation.json`` keeps of a passing answer, in the specification's shape."""
    def items(key, fields):
        return [{field: item.get(field) for field in fields} for item in answer.get(key) or [] if isinstance(item, dict)]

    changes = answer.get("changes")
    return {"generator_sha256": generator_sha256, "model": model,
            "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "title": answer["title"].strip(), "summary": answer["summary"].strip(),
            "formulation_summary": answer["formulation_summary"].strip(),
            "objective": {"sense": answer["objective"].get("sense"), "expression": answer["objective"].get("expression")},
            "variables": items("variables", ("name", "indices", "type", "description")),
            "constraints": items("constraints", ("name", "indices", "expression", "optional")),
            "data_recipe": _steps(answer["data_recipe"]),
            "changes": [str(item) for item in changes] if isinstance(changes, list) else [str(changes)] if changes else [],
            "checked_models": checked}


def describe(entry: Path, client, *, attempts: int = ATTEMPTS) -> dict:
    """Ask the agent for the entry's formulation as built, check it and write ``formulation.json``."""
    meta = json.loads((entry / "metadata.json").read_text())
    code = (entry / "generator.py").read_text()
    if hashlib.sha256(code.encode()).hexdigest() != meta["generator_sha256"]:
        raise ValueError(f"{entry} holds a generator other than the one its metadata names")
    read = lambda name, default: json.loads((entry / name).read_text()) if (entry / name).is_file() else default
    problem = read("problem.json", {"title": meta.get("title"), "description": meta.get("description")})
    schema = meta.get("parameter_schema") or read("parameter_schema.json", [])
    models = built_models(entry, meta["generator_sha256"])
    prompt = generic_prompts.describe_prompt(problem, read("specification.json", {}), schema, outline(models[0]), code)
    thinking = getattr(client, "supports_thinking", False)
    stage = "describe_" + meta["family_id"][:80]
    feedback, found = "", []
    for attempt in range(attempts):
        try:
            answer = client.call(f"{stage}_{attempt}", generic_prompts.SYSTEM, prompt + feedback,
                                 max_tokens=None if thinking else MAX_TOKENS, thinking=thinking)
        except TruncatedOutput:
            feedback = generic_prompts.COMPACT_RETRY
            continue
        found = problems(answer, models)
        if not found:
            result = record(answer, meta["generator_sha256"], getattr(client, "model", None), len(models))
            (entry / FILE).write_text(json.dumps(result, indent=2) + "\n")
            return result
        feedback = generic_prompts.DESCRIBE_MISMATCH.format(problems="; ".join(found)[:4000])
    raise ValueError(f"{meta['id']}: no description matched the built model after {attempts} answers"
                     + (": " + "; ".join(found)[:600] if found else " (output cut off)"))


def katex_errors(strings: list[str]) -> list[str | None]:
    """KaTeX's parse error for each string, or None: ``web/scripts/check-latex.mjs`` with the site's KaTeX."""
    node = shutil.which("node")
    if node is None:
        raise ValueError("library typeset needs Node.js and the website's dependencies (npm install in web/)")
    done = subprocess.run([node, "scripts/check-latex.mjs"], cwd=ROOT / "web", input=json.dumps(strings),
                          capture_output=True, text=True, timeout=120)
    if done.returncode != 0:
        raise ValueError("The KaTeX check failed: " + (done.stderr.strip().splitlines() or ["no output"])[-1][:300])
    return json.loads(done.stdout)


# Commands whose braced argument is text or a name, not a product of variables.
ARGUMENT_COMMANDS = {"text", "textit", "textbf", "textrm", "textsf", "texttt", "mathit", "mathrm", "mathbf", "mathsf",
                     "mathtt", "mathbb", "mathcal", "mathfrak", "boldsymbol", "operatorname", "mbox", "begin", "end"}
INDEX_RUN = re.compile(r"[i-np-z]+")  # letters written together as one subscript (x_{ij}, x_{ikl})


def bare_words(tex: str) -> list[str]:
    """Letters KaTeX would set as a product of italic variables: a run of two or more letters in the formula; in a sub-
    or superscript group, a run of four or more, or of letters that are not index letters (var, out). Command names
    and the arguments of text and font commands are skipped. The site's Tex.tsx wraps the same runs in \\text."""
    found, scripts, index = [], [], 0
    while index < len(tex):
        char = tex[index]
        if char == "\\":
            match = re.match(r"\\([A-Za-z]+)\*?", tex[index:])
            if not match:
                index += 2
                continue
            index += match.end()
            if match.group(1) in ARGUMENT_COMMANDS:
                probe = index
                while probe < len(tex) and tex[probe] == " ":
                    probe += 1
                if probe < len(tex) and tex[probe] == "{":
                    depth = 0
                    while probe < len(tex):
                        if tex[probe] == "\\":
                            probe += 2
                            continue
                        depth += {"{": 1, "}": -1}.get(tex[probe], 0)
                        probe += 1
                        if depth == 0:
                            break
                    index = probe
            continue
        if char == "{":
            scripts.append(index > 0 and tex[index - 1] in "_^" or bool(scripts and scripts[-1]))
        elif char == "}":
            if scripts:
                scripts.pop()
        elif char.isascii() and char.isalpha():
            if index > 0 and tex[index - 1] in "_^":  # a bare script is one letter
                index += 1
                continue
            run = re.match(r"[A-Za-z]+", tex[index:]).group(0)
            script = bool(scripts and scripts[-1])
            if len(run) >= 4 or len(run) >= 2 and not (script and INDEX_RUN.fullmatch(run)):
                found.append(run)
            index += len(run)
            continue
        index += 1
    return found


GREEK = {"alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta", "theta", "vartheta", "iota", "kappa",
         "lambda", "mu", "nu", "xi", "pi", "varpi", "rho", "sigma", "tau", "upsilon", "phi", "varphi", "chi", "psi", "omega",
         "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Upsilon", "Phi", "Psi", "Omega"}
DECORATIONS = {"mathcal", "mathbb", "mathbf", "mathscr", "boldsymbol", "bar", "hat", "tilde", "overline", "underline",
               "check"}
NAME_COMMANDS = {"mathit", "mathrm", "text", "textrm", "textit"}


def _argument_end(tex: str, index: int) -> int:
    """Where the braced argument at or after ``index`` ends; ``index`` when none follows."""
    probe = index
    while probe < len(tex) and tex[probe] == " ":
        probe += 1
    if probe >= len(tex) or tex[probe] != "{":
        return index
    depth = 0
    while probe < len(tex):
        if tex[probe] == "\\":
            probe += 2
            continue
        depth += {"{": 1, "}": -1}.get(tex[probe], 0)
        probe += 1
        if depth == 0:
            return probe
    return len(tex)


def _tokens(tex: str):
    """(token, start, end, in a script) for every symbol of a formula: a lone letter, a Greek letter, a decorated
    symbol (\\mathcal{A}, \\bar{x}) or a name command with its argument (\\mathit{cap}); other commands are skipped
    with the arguments of the text and font commands."""
    scripts, index = [], 0
    while index < len(tex):
        char, script = tex[index], bool(scripts and scripts[-1])
        if char == "\\":
            match = re.match(r"\\([A-Za-z]+)\*?", tex[index:])
            if not match:
                index += 2
                continue
            name, end = match.group(1), index + match.end()
            if name in GREEK:
                yield tex[index:end], index, end, script
            elif name in DECORATIONS or name in NAME_COMMANDS:
                end = _argument_end(tex, end)
                yield tex[index:end], index, end, script
            elif name in ARGUMENT_COMMANDS:
                end = _argument_end(tex, end)
            index = end
            continue
        if char == "{":
            scripts.append(index > 0 and tex[index - 1] in "_^" or script)
        elif char == "}":
            if scripts:
                scripts.pop()
        elif char.isascii() and char.isalpha():
            run = re.match(r"[A-Za-z]+", tex[index:]).group(0)
            if len(run) == 1 or index > 0 and tex[index - 1] in "_^":
                yield char, index, index + 1, script or (index > 0 and tex[index - 1] in "_^")
                index += 1
                continue
            index += len(run)
            continue
        index += 1


def symbol_head(tex: str) -> str | None:
    """The symbol a table entry or variable family names: the first token of its LaTeX (c of c^{\\mathrm{setup}}_{i})."""
    return next((token for token, *_ in _tokens(tex.strip())), None)


def used_symbols(tex: str) -> set[str]:
    """The symbols a formula uses as sets, parameters or variables: tokens outside scripts that carry a sub- or
    superscript, and the token after \\in."""
    used = set()
    for token, start, end, script in _tokens(tex):
        if script or re.match(r"\\(mathit|mathrm|text|textrm|textit|mathbb)\b", token):  # words; number sets (Z, R)
            continue
        if re.match(r"_(\d|\{\d+\})", tex[end:]):  # numbered indices: j_1, o_{2}
            continue
        if tex[end:end + 1] in ("_", "^") or re.search(r"\\in\s*$", tex[:start]):
            used.add(token)
    return used


def word_names(tex: str) -> list[str]:
    """Names written as words outside sub- and superscripts: any \\mathit or \\mathrm name (\\mathit{cap}), and text
    that carries a sub- or superscript (\\text{demand}_{t}); text such as \\text{ if } is words, not a name."""
    names = []
    for token, start, end, script in _tokens(tex):
        match = re.fullmatch(r"\\(mathit|mathrm|text|textrm|textit)\s*\{(.*)\}", token, re.S)
        if not match or script or len(re.sub(r"[^A-Za-z]", "", match.group(2))) < 2:
            continue
        if match.group(1) in ("mathit", "mathrm") or tex[end:end + 1] in ("_", "^"):
            names.append(match.group(2).replace("\\_", "_"))
    return names


def parameter_symbols(answer: dict) -> list[dict]:
    """The answer's table of symbols without the entries that repeat a decision variable's symbol."""
    variables = {re.sub(r"\\s+", "", item.get("symbol") or "") for item in answer.get("variables") or []
                 if isinstance(item, dict)}
    return [item for item in answer.get("symbols") or [] if isinstance(item, dict)
            and re.sub(r"\\s+", "", str(item.get("symbol") or "")) not in variables]


def data_fields(entry: Path) -> list[str] | None:
    """The top-level keys of an instance the accepted generator built (its data.json)."""
    meta = json.loads((entry / "metadata.json").read_text())
    summary = publicize.restored(entry, "summary.json") if (entry / "summary.json").is_file() else {}
    for item in summary.get("instances") or []:
        path = Path(item["directory"]) / "data.json"
        if (item.get("manifest") or {}).get("generator_sha256") == meta["generator_sha256"] and path.is_file():
            return sorted(json.loads(path.read_text()))
    return None


LATEX_IN_TEXT = re.compile(r"[\\{}^]")  # LaTeX in the words of a condition, outside its $...$ formulas
CONTROL = re.compile(r"[\x00-\x1f]")  # \t, \f, \b, \n, \r: what an unescaped \text, \frac, \beta, \neq, \rvert become


def latex_problems(answer: dict, record: dict, parse: Callable[[list[str]], list[str | None]],
                   data_keys: list[str] | None = None) -> list[str]:
    """What keeps a typeset answer from standing for the described formulation: its families, KaTeX, bare letters,
    names written as words, and a table of symbols that ties every set and parameter the formulas use to a field of
    the instance data (``data_keys``, when known)."""
    found, strings, formulas = [], [], []  # formulas: the strings where a name must be a one-letter symbol
    if isinstance(answer.get("objective"), str) and answer["objective"].strip():
        strings.append(answer["objective"])
        formulas.append(answer["objective"])
    else:
        found.append("objective must be a nonempty LaTeX string")
    for key, fields in (("variables", ("symbol", "domain", "forall")), ("constraints", ("forall",))):
        items = [item for item in answer.get(key) or [] if isinstance(item, dict)]
        given = [item["name"] for item in record[key]]
        if sorted(str(item.get("name")) for item in items) != sorted(given):
            found.append(f"{key} must list exactly the families {', '.join(given)}, under those names")
        for item in items:
            for field in fields:
                value = item.get(field)
                if not isinstance(value, str) or (field != "forall" and not value.strip()):
                    found.append(f"{key} entry {item.get('name')} needs {field} as a LaTeX string")
                elif value.strip():
                    strings.append(value)
                    if field != "forall":
                        formulas.append(value)
            if key == "constraints":
                rows = item.get("rows")
                if not isinstance(rows, list) or not rows or not all(isinstance(row, str) and row.strip() for row in rows):
                    found.append(f"constraint family {item.get('name')} needs rows: a nonempty list of LaTeX relations")
                else:
                    strings += rows
                    formulas += rows
                condition = item.get("condition") or ""
                if not isinstance(condition, str):
                    found.append(f"constraint family {item.get('name')} needs condition as text")
                    continue
                pieces = condition.split("$")
                if len(pieces) % 2 == 0:
                    found.append(f"the condition of {item.get('name')} has an unmatched $")
                elif any(LATEX_IN_TEXT.search(text) for text in pieces[::2]):
                    found.append(f"the condition of {item.get('name')} writes LaTeX outside $...$: {condition[:120]!r}")
                else:
                    strings += [formula for formula in pieces[1::2] if formula.strip()]
                    formulas += [formula for formula in pieces[1::2] if formula.strip()]
    table = answer.get("symbols")
    if not isinstance(table, list) or not all(isinstance(item, dict) for item in table):
        found.append("symbols must be a list of {symbol, meaning, field} objects")
        table = []
    table = parameter_symbols(answer)
    for item in table:
        symbol, meaning, field = item.get("symbol"), item.get("meaning"), item.get("field") or ""
        if not isinstance(symbol, str) or not symbol.strip() or not isinstance(meaning, str) or not meaning.strip():
            found.append(f"symbols entry {item!r:.80} needs a symbol and a meaning")
            continue
        strings.append(symbol)
        formulas.append(symbol)
        if not isinstance(field, str) or field and data_keys is not None and field not in data_keys:
            found.append(f"the field {field!r} of {symbol!r} is not a key of the instance data; the keys are "
                         + ", ".join(data_keys or []))
    found += [f"{text[:80]!r} writes {', '.join(dict.fromkeys(names))} as words: write each set and parameter as one "
              "letter with its indices and list it in symbols" for text in formulas if (names := word_names(text))]
    variables = {symbol_head(item.get("symbol") or "") for item in answer.get("variables") or [] if isinstance(item, dict)}
    listed = {symbol_head(item.get("symbol") or "") for item in table if isinstance(item.get("symbol"), str)}
    used = set().union(*(used_symbols(text) for text in strings if isinstance(text, str)))
    missing = sorted(used - variables - listed - {None})
    if missing:
        found.append("the formulas use " + ", ".join(missing) + " without an entry in symbols")
    shared = sorted((listed & variables) - {None})
    if shared:
        found.append("the sets and parameters " + ", ".join(item["symbol"] for item in table
                                                             if symbol_head(item["symbol"]) in shared)
                     + " use the letter of a decision variable (" + ", ".join(shared) + "): give them letters no variable "
                     "uses, such as an accented letter or a capital for a bound or a datum of a variable (\\bar{q}_{i} "
                     "or Q_{i} for the most q_{i} may take); a superscript does not tell them apart")
    found += [f"{text[:60]!r} holds a control character: a backslash command was not escaped in the JSON answer"
              for text in strings if CONTROL.search(text)]
    found += [f"KaTeX cannot parse {text[:80]!r}: {error[:200]}" for text, error in zip(strings, parse(strings)) if error]
    found += [f"{text[:80]!r} leaves {', '.join(dict.fromkeys(words))} as bare letters, which KaTeX sets as a product of "
              "italic variables: write each set and parameter as one letter listed in symbols (n^{\\mathrm{bin}} for "
              "n_bin), and English words in \\text{...}"
              for text in strings if (words := bare_words(text))]
    return found


def retitle_problems(answer: dict, described: dict, parse: Callable[[list[str]], list[str | None]]) -> list[str]:
    """What keeps a name and description from standing: the title's form, the summary's length, and its formulas,
    which must parse and use the typeset formulation's symbols."""
    found = []
    title, summary = answer.get("title"), answer.get("summary")
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > TITLE_CHARACTERS or re.search(r"[;()]", title):
        found.append(f"title must be at most {TITLE_CHARACTERS} characters without semicolons or parentheses; "
                     f"{str(title)[:90]!r} has {len(str(title).strip())}")
    if not isinstance(summary, str) or not summary.strip():
        return found + ["summary must be nonempty text"]
    if len(summary.split()) > 70:
        found.append(f"summary must be at most 70 words; it has {len(summary.split())}")
    pieces = summary.split("$")
    if len(pieces) % 2 == 0:
        return found + ["the summary has an unmatched $"]
    if any(LATEX_IN_TEXT.search(text) for text in pieces[::2]):
        found.append("the summary writes LaTeX outside $...$")
    formulas = [formula for formula in pieces[1::2] if formula.strip()]
    latex = described.get("latex") or {}
    known = ({symbol_head(item.get("symbol") or "") for item in (latex.get("variables") or {}).values()}
             | {symbol_head(item.get("symbol") or "") for item in latex.get("symbols") or []})
    unknown = sorted(set().union(*(used_symbols(formula) for formula in formulas)) - known - {None}) if formulas else []
    if unknown:
        found.append("the summary uses " + ", ".join(unknown) + ", which the formulation does not define: use its symbols")
    found += [f"{formula[:60]!r} writes {', '.join(dict.fromkeys(names))} as words: use the formulation's symbols"
              for formula in formulas if (names := word_names(formula))]
    found += [f"{formula[:60]!r} leaves {', '.join(dict.fromkeys(words))} as bare letters: use the formulation's "
              "symbols, and English words outside $...$" for formula in formulas if (words := bare_words(formula))]
    found += [f"KaTeX cannot parse {formula[:80]!r}: {error[:200]}"
              for formula, error in zip(formulas, parse(formulas) if formulas else []) if error]
    return found


def retitle(entry: Path, client, *, parse: Callable[[list[str]], list[str | None]] = katex_errors,
            attempts: int = ATTEMPTS) -> dict:
    """Ask the agent for the entry's title and summary, the summary in the notation of its typeset formulation, check
    them and keep them in ``formulation.json``."""
    described = current(entry)
    if described is None or not described.get("latex"):
        raise ValueError(f"{entry} has no typeset formulation of its generator; run library describe first")
    meta = json.loads((entry / "metadata.json").read_text())
    problem = {"title": meta.get("title"), "description": meta.get("description"),
               "problem_class": meta.get("problem_class"), "miplib_instance": meta.get("miplib_instance")}
    prompt = generic_prompts.retitle_prompt(problem, described)
    stage = "retitle_" + entry.parent.name[:80]
    feedback, found = "", []
    for attempt in range(attempts):
        try:
            answer = client.call(f"{stage}_{attempt}", generic_prompts.SYSTEM, prompt + feedback)
        except TruncatedOutput:
            feedback = generic_prompts.COMPACT_RETRY
            continue
        found = retitle_problems(answer, described, parse)
        if not found:
            described.update(title=answer["title"].strip(), summary=answer["summary"].strip())
            (entry / FILE).write_text(json.dumps(described, indent=2) + "\n")
            return described
        feedback = generic_prompts.MISMATCH.format(problems="; ".join(found)[:3000])
    raise ValueError(f"{entry.parent.name}: no title and summary passed the checks after {attempts} answers"
                     + (": " + "; ".join(found)[:600] if found else " (output cut off)"))


def typeset(entry: Path, client, *, parse: Callable[[list[str]], list[str | None]] = katex_errors,
            attempts: int = ATTEMPTS) -> dict:
    """Ask the agent for the entry's described formulation in LaTeX, check it and keep it in ``formulation.json``."""
    described = current(entry)
    if described is None:
        raise ValueError(f"{entry} has no formulation of its generator; run library describe first")
    fields = data_fields(entry)
    prompt = generic_prompts.typeset_prompt(described, fields)
    stage = "typeset_" + entry.parent.name[:80]
    feedback, found = "", []
    for attempt in range(attempts):
        try:
            answer = client.call(f"{stage}_{attempt}", generic_prompts.SYSTEM, prompt + feedback, max_tokens=MAX_TOKENS)
        except TruncatedOutput:
            feedback = generic_prompts.COMPACT_RETRY
            continue
        found = latex_problems(answer, described, parse, fields)
        if not found:
            def text(value):
                return value.strip() if isinstance(value, str) else ""

            described["latex"] = {
                "objective": answer["objective"].strip(),
                "variables": {item["name"]: {field: text(item.get(field)) for field in ("symbol", "domain", "forall")}
                              for item in answer["variables"]},
                "constraints": {item["name"]: {"rows": [row.strip() for row in item["rows"]], "forall": text(item.get("forall")),
                                               "condition": text(item.get("condition"))}
                                for item in answer["constraints"]},
                "symbols": [{"symbol": item["symbol"].strip(), "meaning": item["meaning"].strip(),
                             "field": text(item.get("field"))} for item in parameter_symbols(answer)]}
            (entry / FILE).write_text(json.dumps(described, indent=2) + "\n")
            return described
        feedback = generic_prompts.MISMATCH.format(problems="; ".join(found)[:4000])
    raise ValueError(f"{entry.parent.name}: no LaTeX passed the checks after {attempts} answers"
                     + (": " + "; ".join(found)[:600] if found else " (output cut off)"))
