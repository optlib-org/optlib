"""Finding openly readable copies of the publications that define a problem.

Five public indexes answer a search without a key: OpenAlex, Semantic Scholar, arXiv, Optimization Online and ZIB-Opus
(the Zuse Institute Berlin's reports, where many MIPLIB instances are described). A search returns the works that match
and the addresses of their open copies (an arXiv or repository PDF, an open-access journal page, an Optimization Online
or ZIB-Opus entry), PDFs first. A search for one publication's exact title keeps only the works with
that title. A DOI is resolved to its open copies through OpenAlex and Semantic Scholar. The BibTeX entries an instance
page cites become title searches. Requests carry the workflow's generic client name and no personal detail.

The retrieval skills (``retrieval_skills/*.md``) hold the know-how the discovery and definition calls use to propose
searches and addresses: where defining sources are published and how to search for them. Each file has a front matter
with ``name``, ``description`` and ``applies`` (``always``, or ``miplib`` for tasks that name a MIPLIB instance).
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import time
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

from bs4 import BeautifulSoup

DIRECTORY = Path(__file__).with_name("retrieval_skills")
APPLIES = ("always", "miplib")
PER_SEARCH = 4  # open copies taken from one search
RESULTS = 5  # works asked of each index
RETRY_PAUSES = (5.0, 15.0, 45.0)  # seconds before each retry of a request an index refused under load (HTTP 429 or 503)
# Seconds between two requests to a keyless index from all the runs on this machine: runs side by side otherwise reach
# it at once, and every one of their searches is refused (HTTP 429).
INDEX_SPACING = {"api.openalex.org": 1.0, "api.semanticscholar.org": 3.0}
THROTTLE_DIRECTORY = Path(f"/tmp/optlib-index-throttle-{os.getuid()}")
SAME_TITLE = 0.8  # share of title words two titles have in common when they name the same work
OPENALEX_FIELDS = "display_name,doi,publication_year,open_access,best_oa_location,locations"
SEMANTIC_SCHOLAR_FIELDS = "title,year,externalIds,openAccessPdf"
_FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.S)
_FIELD = re.compile(r"\s*(\w+)\s*=\s*")
_STOP = frozenset("a an and as at by for from in into is of on or the to with".split())
_ATOM = "{http://www.w3.org/2005/Atom}"


def catalog() -> dict[str, dict]:
    """name -> {description, applies, body} for every retrieval skill."""
    entries = {}
    for path in sorted(DIRECTORY.glob("*.md")):
        text = path.read_text()
        match = _FRONT.match(text)
        if not match:
            raise ValueError(f"{path.name} has no front matter")
        fields = {key.strip(): value.strip() for key, value in
                  (line.split(":", 1) for line in match.group(1).splitlines() if ":" in line)}
        if fields.get("name") != path.stem or not fields.get("description") or fields.get("applies") not in APPLIES:
            raise ValueError(f"{path.name} needs name: {path.stem}, a description and applies: always or miplib")
        entries[path.stem] = {"description": fields["description"], "applies": fields["applies"],
                              "body": text[match.end():].strip()}
    return entries


def skills(problem: dict) -> str:
    """The retrieval skills that apply to a task, for the discovery and definition prompts."""
    bodies = [f"## {name}\n{entry['body']}" for name, entry in catalog().items()
              if entry["applies"] == "always" or problem.get("miplib_instance")]
    return ("\nFINDING SOURCES (where the sources that define problems are published and how to search for them):\n"
            + "\n\n".join(bodies) + "\n") if bodies else ""


def _clean(text: str) -> str:
    """BibTeX text as words: accent commands, other commands and braces dropped."""
    text = re.sub(r"\\[\"'`^~=.]", "", text)
    text = re.sub(r"\\[a-zA-Z]+\s*", " ", text)
    return re.sub(r"\s+", " ", text.replace("{", "").replace("}", "")).strip()


def _value(text: str, start: int) -> tuple[str, int]:
    """A BibTeX field value at ``start`` (braced, quoted or bare) and the position after it."""
    if text.startswith("{", start):
        depth = 0
        for end in range(start, len(text)):
            depth += {"{": 1, "}": -1}.get(text[end], 0)
            if depth == 0:
                return text[start + 1:end], end + 1
        return text[start + 1:], len(text)
    if text.startswith('"', start):
        end = text.find('"', start + 1)
        end = len(text) if end < 0 else end
        return text[start + 1:end], end + 1
    match = re.compile(r"[^,}\n]*").match(text, start)
    return match.group(0), match.end()


def references(text: str) -> list[dict]:
    """The BibTeX entries in a page's text (a MIPLIB instance page's Reference block), fields lowercased and cleaned;
    entries without a title are left out."""
    entries = []
    for match in re.finditer(r"@(\w+)\s*\{\s*([^,\s{}]+)\s*,", text):
        fields, position = {}, match.end()
        while field := _FIELD.match(text, position):
            value, position = _value(text, field.end())
            fields[field.group(1).lower()] = _clean(value)
            position = re.compile(r"\s*,?").match(text, position).end()
        if fields.get("title"):
            entries.append({"type": match.group(1).lower(), "key": match.group(2), **fields})
    return entries


def query(entry: dict) -> str:
    """The search for a reference: its title and its first author's surname."""
    author = re.split(r"\s+and\s+", entry.get("author", ""))[0].strip()
    surname = author.split(",")[0].strip() if "," in author else (author.split() or [""])[-1]
    return f"{entry['title']} {surname}".strip()


def _words(text) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9]+", str(text).lower()) if word not in _STOP}


def same_title(first, second) -> bool:
    """Whether two titles name the same work: they share at least SAME_TITLE of their words."""
    one, two = _words(first), _words(second)
    return bool(one and two) and len(one & two) / max(len(one), len(two)) >= SAME_TITLE


def relevant(search: str, title) -> bool:
    """Whether a free search's hit is about what the search asks: its title shares at least two of the search's
    words and a third of them (all of them for a search of one word). An index ranks a work that mentions the words
    anywhere, and a hit about something else costs one of the round's attempts."""
    words = _words(search)
    return bool(words) and len(words & _words(title)) >= min(max(2, -(-len(words) // 3)), len(words))


def full_text(url: str) -> str:
    """The address of a work's full text when ``url`` is a record page whose full text sits at a known address: a HAL
    record's /document, an arXiv abstract or HTML page's PDF; any other address as it is."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host in ("arxiv.org", "www.arxiv.org", "export.arxiv.org"):
        found = re.match(r"^/(?:abs|html)/(.+?)/?$", parts.path)
        if found:
            return f"https://arxiv.org/pdf/{found.group(1)}"
    if re.search(r"(?:^|\.)hal\.|(?:^|\.)hal\.science$|archives-ouvertes\.fr$", host):
        found = re.match(r"^/([a-z0-9]+-\d{6,9})(?:v\d+)?(?:/(?!document$|file/)[^?]*)?/?$", parts.path)
        if found:
            return f"{parts.scheme}://{parts.netloc}/{found.group(1)}/document"
    return url


def _phrase(title: str) -> str:
    """A title as a search phrase: letters, digits, spaces and hyphens, without possessive endings."""
    title = re.sub(r"['’]s\b", "", title)
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s-]", " ", title)).strip()


def _status(exc: Exception):
    return getattr(getattr(exc, "response", None), "status_code", None)


def _wait_turn(url: str) -> None:
    """Wait until INDEX_SPACING has passed since this machine's last request to the url's index."""
    host = urlsplit(url).hostname or ""
    spacing = INDEX_SPACING.get(host)
    if not spacing:
        return
    THROTTLE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    with open(THROTTLE_DIRECTORY / host, "a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)  # held while waiting, so the runs take turns
        handle.seek(0)
        try:
            last = float(handle.read().strip() or 0.0)
        except ValueError:
            last = 0.0
        delay = last + spacing - time.time()
        if delay > 0:
            time.sleep(min(delay, spacing))
        handle.seek(0)
        handle.truncate()
        handle.write(f"{time.time():.3f}")


def _get(fetch, url: str) -> bytes:
    """An index's answer to ``url``, in turn with the other runs on this machine; a request refused under load is
    retried after each of RETRY_PAUSES."""
    for pause in (*RETRY_PAUSES, None):
        try:
            _wait_turn(url)
            body, _, _ = fetch(url)
            return body
        except Exception as exc:
            if pause is None or _status(exc) not in (429, 503):
                raise
            time.sleep(pause)
    raise AssertionError("unreachable")


def _distinct(urls) -> list[str]:
    return list(dict.fromkeys(url for url in urls if isinstance(url, str) and url.startswith(("http://", "https://"))))


def _openalex_work(work: dict) -> dict:
    """An OpenAlex work with the addresses of its open copies (a repository record without a file is not one)."""
    urls = []
    for location in [work.get("best_oa_location") or {}, *(work.get("locations") or [])]:
        if location.get("is_oa"):
            urls += [location.get("pdf_url"), location.get("landing_page_url")]
    urls.append((work.get("open_access") or {}).get("oa_url"))
    return {"title": work.get("display_name") or work.get("title") or "", "year": work.get("publication_year"),
            "doi": work.get("doi"), "urls": _distinct(urls), "index": "openalex"}


def openalex(search: str, fetch, title: str | None = None) -> list[dict]:
    url = "https://api.openalex.org/works?" + urlencode({
        "search": f'"{_phrase(title)}"' if title else _phrase(search[:300]), "per_page": RESULTS,
        "select": OPENALEX_FIELDS})
    return [_openalex_work(work) for work in json.loads(_get(fetch, url)).get("results") or []]


def _semantic_scholar_paper(paper: dict) -> dict:
    ids = paper.get("externalIds") or {}
    urls = [(paper.get("openAccessPdf") or {}).get("url")]
    if ids.get("ArXiv"):
        urls.insert(0, f"https://arxiv.org/pdf/{ids['ArXiv']}")
    return {"title": paper.get("title") or "", "year": paper.get("year"),
            "doi": f"https://doi.org/{ids['DOI']}" if ids.get("DOI") else None, "urls": _distinct(urls),
            "index": "semantic_scholar"}


def semantic_scholar(search: str, fetch, title: str | None = None) -> list[dict]:
    base = "https://api.semanticscholar.org/graph/v1/paper/search"
    url = (base + "/match?" + urlencode({"query": _phrase(title), "fields": SEMANTIC_SCHOLAR_FIELDS}) if title else
           base + "?" + urlencode({"query": _phrase(search[:300]), "limit": RESULTS, "fields": SEMANTIC_SCHOLAR_FIELDS}))
    try:
        body = _get(fetch, url)
    except Exception as exc:
        if title and _status(exc) == 404:  # no paper has this title
            return []
        raise
    return [_semantic_scholar_paper(paper) for paper in json.loads(body).get("data") or []]


def arxiv(search: str, fetch, title: str | None = None) -> list[dict]:
    if title:
        expression = f'ti:"{_phrase(title)}"'
    else:
        words = [word for word in re.findall(r"[A-Za-z0-9]+", search) if len(word) > 2 and word.lower() not in _STOP]
        expression = " AND ".join(f"all:{word}" for word in words[:6])
    if not expression:
        return []
    url = "https://export.arxiv.org/api/query?" + urlencode({"search_query": expression, "start": 0,
                                                              "max_results": RESULTS})
    found = []
    for entry in ElementTree.fromstring(_get(fetch, url)).iter(_ATOM + "entry"):
        identifier = (entry.findtext(_ATOM + "id") or "").rsplit("/abs/", 1)[-1].strip()
        if identifier and "/api/" not in identifier:
            found.append({"title": re.sub(r"\s+", " ", entry.findtext(_ATOM + "title") or "").strip(),
                          "year": (entry.findtext(_ATOM + "published") or "")[:4] or None, "doi": None,
                          "urls": [f"https://arxiv.org/pdf/{identifier}"], "index": "arxiv"})
    return found


def optimization_online(search: str, fetch, title: str | None = None) -> list[dict]:
    url = "https://optimization-online.org/?" + urlencode({"s": _phrase(title or search[:200])})
    found = []
    for heading in BeautifulSoup(_get(fetch, url), "html.parser").select(".entry-title"):
        link = heading.find("a", href=True)
        if link and link["href"].startswith("https://optimization-online.org/"):
            year = re.search(r"optimization-online\.org/(\d{4})/", link["href"])
            found.append({"title": link.get_text(" ", strip=True), "year": int(year.group(1)) if year else None,
                          "doi": None, "urls": [link["href"]], "index": "optimization_online"})
    return found[:RESULTS]


def zib_opus(search: str, fetch, title: str | None = None) -> list[dict]:
    url = ("https://opus4.kobv.de/opus4-zib/solrsearch/index/search/searchtype/simple/query/"
           + quote(_phrase(title or search[:200]), safe="") + f"/rows/{RESULTS}")
    found, seen = [], set()
    for link in BeautifulSoup(_get(fetch, url), "html.parser").find_all("a", href=True):
        number = re.search(r"/frontdoor/.*?/docId/(\d+)", link["href"])
        text = link.get_text(" ", strip=True)
        if number and text and number.group(1) not in seen:
            seen.add(number.group(1))
            found.append({"title": text, "year": None, "doi": None, "index": "zib_opus",
                          "urls": [f"https://opus4.kobv.de/opus4-zib/frontdoor/index/index/docId/{number.group(1)}"]})
    return found[:RESULTS]


INDEXES = (openalex, semantic_scholar, arxiv, optimization_online, zib_opus)


def _rank(url: str) -> int:
    """PDFs first, then landing pages, then DOI addresses (usually a publisher's abstract page)."""
    if re.search(r"arxiv\.org/pdf/|\.pdf(?:$|[?#])", url, re.I):
        return 0
    return 2 if re.match(r"https?://(?:dx\.)?doi\.org/", url, re.I) else 1


def _best(urls) -> list[str]:
    return sorted(_distinct(urls), key=_rank)


def web_index(web):
    """The model provider's web search as an index: a title search asks for the exact title as a phrase. A web result
    is a page, often a passage of one; its snippet is kept to judge whether it is about the search."""
    def provider_search(search: str, fetch, title: str | None = None) -> list[dict]:
        query = f'"{_phrase(title)}"' if title else search
        return [{"title": hit["title"] or hit.get("snippet", "")[:200],
                 "year": int(hit["date"][:4]) if str(hit.get("date") or "")[:4].isdigit() else None, "doi": None,
                 "urls": [hit["url"].split("#", 1)[0]], "index": "provider_search", "snippet": hit.get("snippet", "")}
                for hit in web(query)]
    return provider_search


def find(search: str, fetch, failures: list | None = None, *, title: str | None = None,
         web=None) -> tuple[list[dict], list[str]]:
    """The works the indexes return for ``search`` (with ``title``, only the works that have that title) and the
    addresses of their open copies, best first, at most PER_SEARCH. ``web`` is the model provider's web search, when
    it has one: one more index. An index that fails is recorded in ``failures`` and the others answer."""
    works, urls = [], []
    for index in (*INDEXES, *((web_index(web),) if web else ())):
        try:
            hits = index(search, fetch, title)
        except Exception as exc:  # an index that is down or refuses the request leaves the others
            if failures is not None:
                failures.append({"query": search, "index": index.__name__, "error": type(exc).__name__,
                                 "reason": str(exc)[:200]})
            continue
        hits = [hit for hit in hits if (same_title(title, hit["title"]) if title
                                        else relevant(search, f"{hit['title']} {hit.get('snippet', '')}"))]
        works += hits
        for hit in hits[:3]:
            urls += hit["urls"]
    return works, _best(urls)[:PER_SEARCH]


def open_copies(doi: str, fetch, failures: list | None = None) -> list[str]:
    """The open copies OpenAlex and Semantic Scholar record for a DOI, best first, at most PER_SEARCH."""
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", doi.strip(), flags=re.I)
    path = quote(doi, safe="/:()")
    lookups = (("openalex", "https://api.openalex.org/works/doi:" + path + "?" + urlencode({"select": OPENALEX_FIELDS}),
                _openalex_work),
               ("semantic_scholar", "https://api.semanticscholar.org/graph/v1/paper/DOI:" + path + "?"
                + urlencode({"fields": SEMANTIC_SCHOLAR_FIELDS}), _semantic_scholar_paper))
    urls = []
    for name, url, read in lookups:
        try:
            urls += read(json.loads(_get(fetch, url)))["urls"]
        except Exception as exc:
            if failures is not None:
                failures.append({"doi": doi, "index": name, "error": type(exc).__name__, "reason": str(exc)[:200]})
    return _best(urls)[:PER_SEARCH]
