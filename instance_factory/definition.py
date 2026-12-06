"""The problem's definition, written before any model from a retrieved source that states the problem.

A paper, a regulation or a data set's documentation defines the problem: its primitive inputs (``data``), what a
solution decides (``solution``), every requirement a solution meets and the objective, each requirement and the
objective quoted from that source. A MIPLIB instance page is a reference for size and structure, never the
definition; only a task that names no MIPLIB instance may be defined by its own description (``source: "task"``).
The definition also quotes how the sources generate the problem's data (``generation``: the distribution or range of a
field, the structure of a graph, a relation between fields), and generate_data follows those rules. The specification,
the generator, the reviews, the independent versions and the solution checker all follow the definition, so a misread
problem cannot pass through formats the candidate chose itself. When no retrieved source
defines the problem, the answer names the searches and URLs that would find one (``follow_up``); they are retrieved
once and the problem is defined again from all the evidence.
"""
from __future__ import annotations

import ast
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

from . import imitation, retrieval

FILE = "problem_definition.json"
QUOTE_CHARACTERS = 20
QUOTE_PART = 10  # letters and digits of each passage a quote joins with an ellipsis
QUOTE_SHORT = 8  # a shorter quote (a numbered formula) counts when it occurs exactly once in the source
QUOTE_TOLERANCE = 15  # characters per edit a quoted passage may differ by from the extracted text
SENSES = ("minimize", "maximize", "none")
REFERENCE_HOSTS = ("miplib.zib.de",)  # instance pages: a reference for size and structure, never a definition
# How the source that defines a problem relates to the task's instance, as the library states it.
RELATIONS = {
    "cited": "The publication MIPLIB cites for this instance.",
    "same_authors": "A publication by the authors of the publication MIPLIB cites, on the same application.",
    "submitter": "The instance submitter's own description or model of the problem.",
    "problem_class": "A definition of the problem class the instance belongs to.",
    "other": "A document that states the same problem.",
    "task": "Its own problem statement; no available source defines it.",
    "instance": "The original instance itself: no retrieved source states the problem, so its structure defines it.",
}


def _normal(text: str) -> str:
    """Text as its letters and digits alone, ligatures and other compatibility forms unfolded, in lower case. Text
    extracted from a PDF splits and joins words, breaks them with hyphens at line ends, keeps ligatures, turns symbols
    it cannot map into control characters, and puts a page break's marker and page number inside a sentence, so a
    passage quoted as it reads matches its extraction."""
    text = re.sub(r"\\[nrt]", " ", str(text))
    # A sentence can run across a page break: the extraction's page marker and a page number beside it go.
    text = re.sub(r"(?:\n[ \t]*\d{1,4}[ \t]*)?\n*\[PDF PAGE \d+\]\n*(?:[ \t]*\d{1,4}[ \t]*\n)?", " ", text)
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text)).lower()


IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")  # a data or solution field as the generator's dictionaries name it


def _fields(value) -> bool:
    return (isinstance(value, dict) and bool(value)
            and all(isinstance(key, str) and IDENTIFIER.fullmatch(key) and isinstance(text, str) and text.strip()
                    for key, text in value.items()))


def sources(records: list[dict]) -> dict[str, str]:
    """The text of each retrieved document by its URLs (requested and resolved), for quote checks."""
    texts = {}
    for record in records:
        path = Path(str(record.get("text_path") or ""))
        if not path.is_file():
            continue
        text = path.read_text(errors="replace")
        for key in ("url", "resolved_url"):
            if record.get(key):
                texts[str(record[key]).rstrip("/")] = text
    return texts


def _surnames(authors) -> set[str]:
    """Family names of an author list (``["Andreas Bley", ...]``) or a BibTeX author field (``Bley, A. and ...``)."""
    names = authors if isinstance(authors, list) else re.split(r"\s+and\s+", str(authors or ""))
    found = set()
    for name in names:
        name = str(name).strip()
        family = name.split(",")[0] if "," in name else (name.split() or [""])[-1]
        family = unicodedata.normalize("NFKD", family).encode("ascii", "ignore").decode().lower()
        if len(family) > 1:
            found.add(family)
    return found


def _cited(texts: dict[str, str], task: dict) -> list[dict]:
    """The publications the task's MIPLIB instance page cites (its BibTeX Reference block)."""
    instance = task.get("miplib_instance")
    pages = [text for url, text in texts.items() if instance and url.endswith(f"instance_details_{instance}.html")]
    return retrieval.references(pages[0]) if pages else []


def _relation(answer: dict, source: str, texts: dict[str, str], task: dict) -> list[str]:
    """What keeps the source's citation and its stated relation to the instance from standing. That the source is the
    cited publication, or one by its authors, is checked against the instance page's references."""
    relation = answer.get("relation")
    if source == "task":
        return [] if relation in (None, "task") else ["a task defined by its own description has relation \"task\""]
    found = []
    citation = answer.get("citation") if isinstance(answer.get("citation"), dict) else {}
    authors = citation.get("authors")
    # A source may state no author or year (a benchmark submission's description): only its title is required.
    if not str(citation.get("title") or "").strip() or not isinstance(authors if authors is not None else [], list):
        found.append("citation needs the source's title, and its authors as a list of names and its year where the "
                     "source states them")
    return found


def source_text(text: str) -> str:
    """A source's text for quote checks: as ``_normal`` gives it and, for each page break, its two pages again without
    the short line before the break (a running footer such as "3 NEMHAUSER AND TRICK"), without the one after it (a
    running header), and without both; the parts are joined by a separator no quote holds, so a sentence running across
    a page matches without its page furniture."""
    marker = re.compile(r"\[PDF PAGE \d+\]")
    breaks = list(marker.finditer(text))
    parts = [_normal(text)]
    bounds = [0, *(found.start() for found in breaks), len(text)]
    for index, found in enumerate(breaks):
        before, after = text[bounds[index]:found.start()], text[found.end():bounds[index + 2]]
        footless = re.sub(r"\n[^\n]{0,80}\n*$", "\n", before)
        headless = re.sub(r"^\n*[^\n]{0,80}\n", "\n", after)
        parts += [_normal(first + "\n" + second) for first, second in
                  ((footless, after), (before, headless), (footless, headless))]
    return "|".join(parts)


def _words_of(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKC", text).lower()))


def closest(quote: str, raw: str) -> str | None:
    """The sentence of a source's raw text that shares the most words with a quote that is not in it, when it shares
    enough to be the passage the quote paraphrases: the feedback shows it to be copied."""
    wanted = _words_of(quote)
    best, score = None, 0.3
    for sentence in re.split(r"(?<=[.;:!?])\s+|\n\s*\n", raw):
        sentence = " ".join(sentence.split())
        if 20 <= len(sentence) <= 600 and wanted:
            found = _words_of(sentence)
            overlap = len(wanted & found) / len(wanted | found)
            if overlap > score:
                best, score = sentence, overlap
    return best


def _match_end(part: str, text: str, budget: int) -> int | None:
    """Where in ``text`` the earliest substring within ``budget`` edits (a changed, missing or extra character) of
    ``part`` ends, or None: edit distance against any substring (Sellers)."""
    previous = [0] * (len(text) + 1)
    for row, char in enumerate(part, 1):
        current = [row] + [0] * len(text)
        for column, other in enumerate(text, 1):
            current[column] = min(previous[column - 1] + (char != other), previous[column] + 1, current[column - 1] + 1)
        if min(current) > budget:
            return None
        previous = current
    return next((column for column, cost in enumerate(previous) if cost <= budget), None)


def _locate(part: str, text: str, start: int = 0) -> int | None:
    """End of the first occurrence of ``part`` in ``text`` at or after ``start``, allowing one edit per
    QUOTE_TOLERANCE characters: text extracted from a PDF with its own font encoding turns some glyphs into others
    ("In the upfront variant," reads "wn the upfront variantV"), and a quote that corrects them, or copies them, is
    the same passage. Candidates come from the pigeonhole principle: with k edits, one of k + 1 disjoint pieces of
    ``part`` stands unchanged."""
    exact = text.find(part, start)
    if exact >= 0:
        return exact + len(part)
    budget = len(part) // QUOTE_TOLERANCE
    if not budget:
        return None
    size = len(part) // (budget + 1)
    origins = set()
    for index in range(budget + 1):
        piece = part[index * size:(index + 1) * size if index < budget else len(part)]
        position = text.find(piece, start)
        while position >= 0:
            origins.add(position - index * size)
            position = text.find(piece, position + 1)
    for origin in sorted(origins):
        low = max(start, origin - budget)
        end = _match_end(part, text[low:origin + len(part) + budget], budget)
        if end is not None:
            return low + end
    return None


def in_source(quote: str, text: str) -> bool:
    """Whether ``quote`` stands in ``text`` (as ``source_text`` gives it): one passage of at least QUOTE_CHARACTERS
    letters and digits; a shorter passage of at least QUOTE_SHORT (a numbered formula) that occurs exactly once; or
    passages joined by an ellipsis that appear in order, each of at least QUOTE_PART. A passage may differ from the
    extracted text by one character per QUOTE_TOLERANCE (see ``_locate``). A quote is read as one passage first, so
    the dots of a range such as {1,..., 100} stay part of it."""
    variants = text.split("|")
    whole = _normal(quote)
    if len(whole) >= QUOTE_CHARACTERS and any(_locate(whole, variant) is not None for variant in variants):
        return True
    if QUOTE_SHORT <= len(whole) < QUOTE_CHARACTERS and variants[0].count(whole) == 1:
        return True  # a short quote, such as a formula with its number, marks one place in the source
    parts = [part for part in (_normal(part) for part in re.split(r"\.\.\.|…", quote)) if part]
    if len(parts) < 2 or min(map(len, parts)) < QUOTE_PART or sum(map(len, parts)) < QUOTE_CHARACTERS:
        return False
    for variant in variants:  # the passages stand in order within one version of the text
        position = 0
        for part in parts:
            position = _locate(part, variant, position)
            if position is None:
                break
        else:
            return True
    return False


def settle(answer, texts: dict[str, str], task: dict):
    """The definition with the relation the instance page's references establish, where the page cites anything: a
    source with the title of a publication the page cites is ``cited``; one by the authors of a cited publication is
    ``same_authors`` (a submitter's own description stays ``submitter``); a source the references bear out neither
    way, answered as ``cited`` or ``same_authors``, is ``other``. Where a quote stands and how a source relates to the
    instance are facts the harness reads, not ones it asks for."""
    if not isinstance(answer, dict):
        return answer
    if answer.get("source") not in (None, "", "task") and answer.get("relation") not in set(RELATIONS) - {"task"}:
        answer = {**answer, "relation": "other"}  # a relation outside the list is recorded as another document
    citation = answer.get("citation") if isinstance(answer.get("citation"), dict) else {}
    cited = _cited(texts, task)
    if not citation or not cited or answer.get("source") == "task":
        return answer
    if any(retrieval.same_title(entry["title"], str(citation.get("title") or "")) for entry in cited):
        return {**answer, "relation": "cited"}
    if any(_surnames(citation.get("authors")) & _surnames(entry.get("author")) for entry in cited):
        return answer if answer.get("relation") == "submitter" else {**answer, "relation": "same_authors"}
    return {**answer, "relation": "other"} if answer.get("relation") in ("cited", "same_authors") else answer


def attribute(answer, texts: dict[str, str]):
    """The answer with each requirement, generation rule and the objective that names no source of its own and whose quote is not in
    the main source but in another retrieved document (never a MIPLIB instance page) given that document as its
    source: where a quote stands is a fact the harness reads, not one it asks for."""
    if not isinstance(answer, dict) or answer.get("ready") is not True:
        return answer
    source = str(answer.get("source") or "").strip().rstrip("/")
    if source not in texts:
        return answer
    prepared = {}

    def text_of(url):
        if url not in prepared:
            prepared[url] = source_text(texts[url])
        return prepared[url]

    others = [url for url in dict.fromkeys(texts) if url != source and texts[url] is not texts[source]
              and not any(host in (urlsplit(url).hostname or "") for host in REFERENCE_HOSTS)]

    def placed(item):
        if not isinstance(item, dict) or str(item.get("source") or "").strip().rstrip("/") not in ("", source):
            return item
        quote = str(item.get("quote") or "")
        if not quote or in_source(quote, text_of(source)):
            return item
        where = next((url for url in others if in_source(quote, text_of(url))), None)
        return {**item, "source": where} if where else item

    requirements, generation, objects = answer.get("requirements"), answer.get("generation"), answer.get("objects")
    return {**answer, **({"requirements": [placed(item) for item in requirements]} if isinstance(requirements, list) else {}),
            **({"generation": [placed(item) for item in generation]} if isinstance(generation, list) else {}),
            **({"objects": [{**item, "conditions": [placed(condition) for condition in item["conditions"]]}
                            if isinstance(item, dict) and isinstance(item.get("conditions"), list) else item
                            for item in objects]} if isinstance(objects, list) else {}),
            **({"objective": placed(answer["objective"])} if isinstance(answer.get("objective"), dict) else {})}


def record(answer) -> dict | None:
    """The source that defines the problem as the library records it: its address, its citation and its relation to
    the instance."""
    if not isinstance(answer, dict) or not answer.get("source"):
        return None
    citation = answer.get("citation") if isinstance(answer.get("citation"), dict) else {}
    task = answer["source"] == "task"
    return {"url": None if task else answer["source"], "relation": "task" if task else answer.get("relation"),
            **{key: citation.get(key) for key in ("title", "authors", "year")}}


def citation_label(record: dict) -> str | None:
    """Author-year label of a recorded source: one or two family names, else the first with "et al."."""
    authors = [name.split(",")[0] if "," in name else name.split()[-1]
               for name in record.get("authors") or [] if isinstance(name, str) and name.split()]
    if not authors:
        return None
    names = " and ".join(authors) if len(authors) <= 2 else f"{authors[0]} et al."
    return f"{names} ({record['year']})" if record.get("year") else names


def _spelled(character: str) -> str:
    """A Greek or mathematical letter spelled out (ρ and 𝜌: rho, 𝑥: x), so that a quote's symbol names the data field
    an identifier spells; any other character as it is."""
    if character.isascii() or not character.isalpha():
        return character
    name = unicodedata.name(character, "")
    if "GREEK" not in name and not name.startswith("MATHEMATICAL"):
        return character
    parts = name.split()
    return f" {(parts[-2] if parts[-1] == 'SYMBOL' and len(parts) > 1 else parts[-1]).lower()} "


def _named(text: str) -> set[str]:
    """The words of a text in lower case, a plural made singular; a Greek or mathematical letter is spelled out."""
    words = set()
    text = "".join(_spelled(character) for character in text)
    for word in re.findall(r"[A-Za-z][A-Za-z0-9]*", text.replace("_", " ")):
        word = word.lower()
        words.add(word[:-3] + "y" if word.endswith("ies") else word[:-1] if word.endswith("s") and not word.endswith("ss")
                  else word)
    return words


def _names(field: str, said: set[str]) -> bool:
    """Whether a text whose words are ``said`` names a data field: one of the field's words of three or more letters
    (processing_times by processing), or a short field (T, p) as a whole word."""
    words = _named(field)
    long = [word for word in words if len(word) >= 3]
    return bool(set(long) & said) if long else bool(words & said)


# The message of a rule for a field an earlier rule generates.
DUPLICATE = re.compile(r"generation rule \d+ generates .+, which generation rule \d+ generates")
# A "rule" that only says the sources give none.
NO_RULE = re.compile(r"\b(?:no|not|none|neither)\b[^.;]{0,60}\b(?:rule|specif\w*|mention\w*|stated?|given|"
                     r"describ\w*|provided)\b", re.I)


def problems(answer, texts: dict[str, str], task: dict) -> list[str]:
    """What keeps a definition from standing: its source, its relation to the instance, its parts and its quotes."""
    if not isinstance(answer, dict):
        return ["return a JSON object"]
    if not isinstance(answer.get("ready"), bool):
        return ["return the complete definition JSON object with ready, source and every other key"]
    if answer.get("ready") is not True:
        return ["no retrieved source defines the problem: " + json.dumps(answer.get("missing"), ensure_ascii=False)[:600]]
    found = []
    source = str(answer.get("source") or "").strip().rstrip("/")
    if source == "task":
        if task.get("miplib_instance"):
            found.append("a task that names a MIPLIB instance is defined by the publication or other source behind it, "
                         "not by its own description; give the URL of that retrieved source")
        text = _normal(" ".join(str(task.get(key) or "") for key in ("title", "description", "data_requirements")))
    elif source not in texts:
        found.append(f"source {source!r} is not a retrieved document; give the exact URL of the retrieved source that "
                     "defines the problem")
        text = ""
    elif any(host in (urlsplit(source).hostname or "") for host in REFERENCE_HOSTS):
        found.append("a MIPLIB instance page is a reference for size and structure, not a definition; define the problem "
                     "from the publication or other source that states it")
        text = ""
    else:
        text = source_text(texts[source])
    found += _relation(answer, source, texts, task)
    for key in ("data", "solution"):
        if not _fields(answer.get(key)):
            found.append(f"{key} must map each field, named by an identifier such as edge_costs or T, to a "
                         "one-line description")
    requirements = answer.get("requirements")
    if not isinstance(requirements, list) or not requirements:
        found.append("requirements must list every requirement a solution meets")
        requirements = []
    objective = answer.get("objective") if isinstance(answer.get("objective"), dict) else {}
    if objective.get("sense") not in SENSES or not str(objective.get("statement") or "").strip():
        found.append("objective needs a sense (minimize, maximize or none) and a statement")
    quoted = [(f"requirement {index + 1}", item) for index, item in enumerate(requirements)]
    if objective.get("sense") in ("minimize", "maximize"):
        quoted.append(("the objective", objective))
    generation = answer.get("generation") or []
    if not isinstance(generation, list):
        found.append("generation must be a list of {fields, rule, quote, source}")
        generation = []
    named = set(answer.get("data") or {}) if isinstance(answer.get("data"), dict) else set()
    ruled = {}  # the first rule of each field: a field follows one rule
    for index, item in enumerate(generation):
        name = f"generation rule {index + 1}"
        for field in (item.get("fields") if isinstance(item, dict) and isinstance(item.get("fields"), list) else []):
            if str(field) in ruled:
                found.append(f"{name} generates {field}, which generation rule {ruled[str(field)]} generates: a field "
                             "follows one rule; keep the rule of the source that generates this problem's instances")
            ruled.setdefault(str(field), index + 1)
        fields = item.get("fields") if isinstance(item, dict) else None
        if not isinstance(fields, list) or not fields or not {str(field) for field in fields} <= named:
            found.append(f"{name} must name the data fields it generates, among: " + ", ".join(sorted(named)))
        if isinstance(item, dict) and isinstance(fields, list):
            # The quote is the evidence: it names every field the rule generates.
            said = _named(str(item.get("quote") or ""))
            unnamed = [str(field) for field in fields if not _names(str(field), said)]
            if unnamed:
                found.append(f"{name} lists {', '.join(unnamed)}, which its quote does not name: quote the passage that "
                             "states how each listed field is generated, with the words that name it, and leave out a "
                             "field no passage states")
        if isinstance(item, dict) and NO_RULE.search(str(item.get("rule") or "")):
            found.append(f"{name} states that no rule is given: a generation rule states how its fields are generated; "
                         "leave out a field no retrieved source gives a rule for")
        quoted.append((name, {**item, "statement": item.get("rule")} if isinstance(item, dict) else item))
    objects = answer.get("objects") or []
    if not isinstance(objects, list):
        found.append("objects must be a list of {kind, field, made_of, conditions}")
        objects = []
    for index, item in enumerate(objects):
        name = f"object {index + 1}"
        if not isinstance(item, dict) or not str(item.get("kind") or "").strip():
            found.append(f"{name} needs a kind, such as crew pairing")
            continue
        if str(item.get("field") or "") not in named:
            found.append(f"{name} ({item['kind']}) must name the data field that holds these objects, among: "
                         + ", ".join(sorted(named)))
        conditions = item.get("conditions")
        if not isinstance(conditions, list) or not conditions:
            found.append(f"{name} ({item['kind']}) needs conditions, each {{statement, quote, source}}: what every "
                         f"{item['kind']} meets")
            conditions = []
        for number, condition in enumerate(conditions):
            quoted.append((f"{name} condition {number + 1}", condition))
    for name, item in quoted:
        quote = str(item.get("quote") or "") if isinstance(item, dict) else ""
        where = str(item.get("source") or "").strip().rstrip("/") if isinstance(item, dict) else ""
        stated, raw = text, (texts.get(source, "") if source != "task" else "")
        if where and where != source:
            # A requirement stated only in another retrieved document is quoted from that one.
            if where not in texts or any(host in (urlsplit(where).hostname or "") for host in REFERENCE_HOSTS):
                found.append(f"the source of {name}, {where!r}, is not a retrieved document other than a MIPLIB "
                             "instance page")
                continue
            stated, raw = source_text(texts[where]), texts[where]
        if not isinstance(item, dict) or not str(item.get("statement") or "").strip():
            found.append(f"{name} needs a {'rule' if name.startswith('generation') else 'statement'}")
        elif not in_source(quote, stated) if stated else len(_normal(quote)) < QUOTE_CHARACTERS:
            near = closest(quote, raw) if raw else None
            found.append(f"the quote for {name} is not in {'its' if where and where != source else 'the'} source "
                         f"word for word: {quote[:160]!r} (copy one contiguous passage of at least {QUOTE_CHARACTERS} "
                         f"letters and digits exactly, or a formula with its number that occurs once in the source and "
                         f"holds at least {QUOTE_SHORT}; quote the words that state a requirement rather than a "
                         "formula, or the sentence that introduces or explains the formula, put a decision's domain in "
                         "its solution field, and name the retrieved source of a requirement that only another "
                         "document states)"
                         + (f"; the closest passage in that source reads: {near[:300]!r}" if near else ""))
    return found


def without_failing_rules(answer, texts: dict[str, str], task: dict):
    """The answer without the generation rules and object conditions that do not stand. They add to the problem the
    sources define: one whose fields or quote the sources do not bear out is left out rather than ending the
    definition, and an object left without conditions too. Rules that fail on their own go first, so that of two rules
    for one field the one that stands is kept."""
    if not isinstance(answer, dict) or answer.get("ready") is not True:
        return answer
    if "generation" in answer:
        if not isinstance(answer["generation"], list):
            answer = {**answer, "generation": []}
        rules = list(answer["generation"])
        for duplicates in (False, True):
            failing = set()
            for item in problems({**answer, "generation": rules}, texts, task):
                found = re.match(r"(?:the quote for |the source of )?generation rule (\d+)", item)
                if found and bool(DUPLICATE.match(item)) == duplicates:
                    failing.add(int(found.group(1)) - 1)
            rules = [rule for index, rule in enumerate(rules) if index not in failing]
        answer = {**answer, "generation": rules}
    if "objects" in answer:
        objects = answer["objects"] if isinstance(answer["objects"], list) else []
        whole, conditions = set(), {}
        for item in problems({**answer, "objects": objects}, texts, task):
            found = re.match(r"(?:the quote for |the source of )?object (\d+) condition (\d+)", item)
            if found:
                conditions.setdefault(int(found.group(1)) - 1, set()).add(int(found.group(2)) - 1)
            elif re.match(r"object (\d+) ", item):
                whole.add(int(re.match(r"object (\d+) ", item).group(1)) - 1)
        kept = []
        for index, item in enumerate(objects):
            if index in whole or not isinstance(item, dict):
                continue
            stated = [condition for number, condition in enumerate(item.get("conditions") or [])
                      if number not in conditions.get(index, set())]
            if stated:
                kept.append({**item, "conditions": stated})
        answer = {**answer, "objects": kept}
    return answer


def standing(answer, texts: dict[str, str], task: dict) -> list[str]:
    """The requirements and the objective whose quotes stand, by name, for the feedback that keeps them unchanged."""
    if not isinstance(answer, dict) or answer.get("ready") is not True:
        return []
    failing = set()
    for item in problems(answer, texts, task):
        found = re.match(r"the quote for (requirement \d+|generation rule \d+|object \d+ condition \d+|the objective) ",
                         item) or re.match(r"the source of (requirement \d+|generation rule \d+|object \d+ condition \d+|"
                                           r"the objective),", item)
        if found:
            failing.add(found.group(1))
    requirements = answer.get("requirements") if isinstance(answer.get("requirements"), list) else []
    generation = answer.get("generation") if isinstance(answer.get("generation"), list) else []
    names = [f"requirement {index + 1}" for index in range(len(requirements))]
    names += [f"generation rule {index + 1}" for index in range(len(generation))]
    objects = answer.get("objects") if isinstance(answer.get("objects"), list) else []
    names += [f"object {index + 1} condition {number + 1}" for index, item in enumerate(objects) if isinstance(item, dict)
              for number in range(len(item.get("conditions") or []) if isinstance(item.get("conditions"), list) else 0)]
    if isinstance(answer.get("objective"), dict) and answer["objective"].get("sense") in ("minimize", "maximize"):
        names.append("the objective")
    return [name for name in names if name not in failing]


def unretrieved_source(answer, texts: dict[str, str]) -> bool:
    """Whether a definition answer names as its source an address that was not retrieved, such as a copy of the
    publication it found by a web search."""
    if not isinstance(answer, dict):
        return False
    source = str(answer.get("source") or "").strip().rstrip("/")
    return (source.startswith(("http://", "https://")) and source not in texts
            and not any(host in (urlsplit(source).hostname or "") for host in REFERENCE_HOSTS))


def follow_up(answer, texts: dict[str, str]) -> dict | None:
    """The searches and URLs a definition answer asks for when no retrieved source defines the problem (its ``search``),
    with a source it names that was not retrieved; None when it asks for nothing."""
    if not isinstance(answer, dict):
        return None
    wanted = answer.get("search") if isinstance(answer.get("search"), dict) else {}
    queries, urls = wanted.get("queries"), wanted.get("candidate_urls")
    queries = [item.strip() for item in queries if isinstance(item, str) and item.strip()] if isinstance(queries, list) else []
    urls = [item.strip() for item in urls if isinstance(item, str)] if isinstance(urls, list) else []
    citation = answer.get("citation") if isinstance(answer.get("citation"), dict) else {}
    authors = [str(name).split()[-1] for name in citation.get("authors") or [] if str(name).split()]
    if not queries and citation.get("title"):
        # The indexes find the open copies of a cited title, which an address alone does not.
        queries = [f"{citation['title']} {authors[0]}".strip() if authors else str(citation["title"])]
    source = str(answer.get("source") or "").strip().rstrip("/")
    urls.insert(0, source)
    urls = [url for url in dict.fromkeys(urls) if url.startswith(("http://", "https://")) and url.rstrip("/") not in texts
            and not any(host in (urlsplit(url).hostname or "") for host in REFERENCE_HOSTS)]
    return {"queries": queries[:3], "candidate_urls": urls[:3]} if queries or urls else None


def _literal(code: str, name: str):
    for node in ast.parse(code).body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        if any(isinstance(target, ast.Name) and target.id == name for target in targets):
            try:
                return ast.literal_eval(node.value)
            except (ValueError, TypeError):
                return None
    return None


def conformance(code: str, definition: dict, *, solution: bool) -> list[str]:
    """Where a generator departs from the definition's formats: DATA_FIELDS (when the module defines it) must describe
    every data field the definition lists, and with ``solution`` SOLUTION_FIELDS must list exactly its solution fields."""
    found = []
    data = _literal(code, "DATA_FIELDS")
    if isinstance(data, dict):
        missing = sorted(set(definition.get("data") or {}) - set(data))
        if missing:
            found.append("DATA_FIELDS lacks data fields the problem definition lists: " + ", ".join(missing))
    if solution:
        fields = _literal(code, "SOLUTION_FIELDS")
        wanted = set(definition.get("solution") or {})
        if isinstance(fields, dict) and set(fields) != wanted:
            found.append("SOLUTION_FIELDS must list exactly the problem definition's solution fields: "
                         + ", ".join(sorted(wanted)))
    return found


def block(definition: dict | None) -> str:
    """The definition for a prompt."""
    if not definition:
        return ""
    if imitation.is_imitation(definition):
        return imitation.block(definition)
    shown = {key: definition.get(key) for key in ("source", "problem", "data", "solution", "requirements", "objective",
                                                  "objects", "generation", "deterministic")
             if key not in ("generation", "objects", "deterministic") or definition.get(key)}
    return ("\nPROBLEM DEFINITION (from the source that states the problem; the model implements exactly this problem, "
            "DATA_FIELDS and SOLUTION_FIELDS use its data and solution fields, generate_data builds every object it lists "
            "so that each meets its conditions, a composite one from the objects it is made of, keeping in the data the "
            "attributes those conditions refer to, and generate_data follows its generation rules: each data field a "
            "rule names is generated as the rule states; when deterministic is true, the rules fix every datum from "
            "the sizes and generate_data makes the same data for every seed):\n"
            + json.dumps(shown, ensure_ascii=False))


def objects_of(definition) -> list[dict]:
    """The definition's objects with their conditions: the kinds of input built from other inputs (composite objects),
    and primitive inputs whose conditions the sources state."""
    found = definition.get("objects") if isinstance(definition, dict) else None
    return [item for item in found if isinstance(item, dict)] if isinstance(found, list) else []


def generation_rules(definition) -> list[dict]:
    """The definition's rules for generating the problem's data, as its sources state them."""
    rules = definition.get("generation") if isinstance(definition, dict) else None
    return [rule for rule in rules if isinstance(rule, dict)] if isinstance(rules, list) else []
