"""Source links and literature references.

``canonical`` writes a link in one form per page: a MIPLIB 2017 instance page as ``instance_details_NAME.html`` and a
Springer link without its session query. ``missing_miplib_page`` tells a MIPLIB instance page that does not exist:
miplib.zib.de redirects those to its front page. ``clean`` gives the links an entry shows. ``verify`` checks a proposed
reference against Crossref and returns it with the bibliographic data Crossref records.
"""

from __future__ import annotations

import difflib
import json
import re
import unicodedata
from typing import Callable
from urllib.parse import quote

MIPLIB_PAGE = re.compile(r"https?://miplib\.zib\.de/\??(?:miplib2017/)?instance_details[_/]([^/?#]+?)\.html")
SPRINGER = "https://link.springer.com/"
DOI_URL = "https://doi.org/"
TITLE_SIMILARITY = 0.85


def miplib_page(name: str) -> str:
    return f"https://miplib.zib.de/instance_details_{name}.html"


def canonical(url: str) -> str:
    """One spelling per page: MIPLIB instance pages in their canonical form, Springer links without session queries,
    DOI links through doi.org."""
    page = MIPLIB_PAGE.match(url)
    if page:
        return miplib_page(page.group(1))
    if url.startswith(SPRINGER):
        return url.split("?", 1)[0]
    if re.match(r"https?://(?:dx\.)?doi\.org/", url):
        return DOI_URL + url.split("doi.org/", 1)[1]
    return url


def missing_miplib_page(requested: str, resolved: str) -> str | None:
    """The instance name when ``requested`` is a MIPLIB instance page that redirected away from itself."""
    page = MIPLIB_PAGE.match(canonical(requested))
    if not page:
        return None
    landed = MIPLIB_PAGE.match(canonical(resolved))
    return None if landed and landed.group(1) == page.group(1) else page.group(1)


def clean(links: list[str], unresolved: set[str] | frozenset[str] = frozenset()) -> list[str]:
    """Links in canonical form without pages that do not resolve, repeats, or a Springer copy of a paper also linked by
    its DOI."""
    kept = list(dict.fromkeys(link for link in map(canonical, links) if link not in unresolved))
    dois = {link.removeprefix(DOI_URL) for link in kept if link.startswith(DOI_URL)}
    copy = re.compile(r"https://link\.springer\.com/(?:article|content/pdf)/(10\.[^?#]+?)(?:\.pdf)?$")
    return [link for link in kept if not ((match := copy.match(link)) and match.group(1) in dois)]


def citation(reference: dict) -> str:
    """Author-year citation: one or two family names, else the first with "et al."; the names alone when no year is
    known."""
    authors = reference["authors"]
    names = " and ".join(authors) if len(authors) <= 2 else f"{authors[0]} et al."
    return f"{names} ({reference['year']})" if reference.get("year") else names


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", re.sub(r"<[^>]+>", " ", text or ""))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.encode("ascii", "ignore").decode().lower()).split())


def _doi(value: str) -> str | None:
    match = re.search(r"10\.\d{4,9}/\S+", value or "")
    return match.group(0).rstrip(".,;)") if match else None


def crossref_record(doi: str, fetch: Callable[[str], bytes]) -> dict | None:
    """Crossref's record of a DOI, or None when Crossref has none."""
    try:
        body = fetch("https://api.crossref.org/works/" + quote(doi, safe="/:()"))
        return json.loads(body).get("message")
    except (OSError, ValueError):
        return None


def _mismatch(record: dict, proposed: dict) -> str:
    """Why Crossref's record is not the proposed work (its title, first author and year), or "" when it is."""
    doi = record.get("DOI") or ""
    title = " ".join(record.get("title") or [])
    if difflib.SequenceMatcher(None, _plain(title), _plain(str(proposed.get("title") or ""))).ratio() < TITLE_SIMILARITY:
        return f"DOI {doi} is the work titled {title!r}, not {proposed.get('title')!r}"
    authors = [item.get("family") or item.get("name") or "" for item in record.get("author") or []]
    named = [str(name) for name in proposed.get("authors") or []]
    first, given = (_plain(authors[0]) if authors else ""), (_plain(named[0]) if named else "")
    if not first or not given or (first not in given and given not in first):
        return f"DOI {doi} lists the authors {', '.join(authors) or 'none'}, not {', '.join(named) or 'none'}"
    year = ((record.get("issued") or {}).get("date-parts") or [[None]])[0][0]
    if year is None or (proposed.get("year") and abs(int(year) - int(proposed["year"])) > 1):
        return f"DOI {doi} was published in {year}, not {proposed.get('year')}"
    return ""  # a proposed work without a year is matched by its title and first author


def _reference(record: dict) -> dict:
    authors = [item.get("family") or item.get("name") or "" for item in record.get("author") or []]
    pages = record.get("page") or ""
    venue = " ".join(record.get("container-title") or []) or record.get("publisher") or ""
    if record.get("volume"):
        venue += f" {record['volume']}"
    if pages:
        venue += f", {pages.replace('-', '–')}"
    doi = record["DOI"]
    return {"authors": [name for name in authors if name], "year": int(record["issued"]["date-parts"][0][0]),
            "title": " ".join(record.get("title") or []), "venue": venue.strip(), "doi": doi, "url": DOI_URL + doi}


def crossref_search(proposed: dict, fetch: Callable[[str], bytes]) -> list[dict]:
    """Crossref's closest records to the proposed work's title and first author."""
    query = " ".join([str(proposed.get("title") or ""), *[str(name) for name in (proposed.get("authors") or [])[:1]]]).strip()
    if not query:
        return []
    try:
        body = fetch("https://api.crossref.org/works?rows=5&query.bibliographic=" + quote(query, safe=""))
        return list((json.loads(body).get("message") or {}).get("items") or [])
    except (OSError, ValueError):
        return []


def dated(reference: dict, fetch: Callable[[str], bytes]) -> dict:
    """A reference whose source states no year (a preprint, a benchmark page) with the year, venue and DOI of the work
    Crossref records under its title and first author; the reference as it is when Crossref records none. Its address
    stays the copy that was read."""
    if reference.get("year"):
        return reference
    found = next((item for item in crossref_search(reference, fetch) if item.get("DOI") and not _mismatch(item, reference)),
                 None)
    if found is None:
        return reference
    published = _reference(found)
    return {**reference, "year": published["year"], "venue": reference.get("venue") or published["venue"],
            "doi": published["doi"]}


def verify(proposed: dict, fetch: Callable[[str], bytes]) -> tuple[dict | None, str]:
    """The proposed reference ({authors, year, title, doi}) as Crossref records it, when its DOI resolves to a work with
    the same title, first author and year; else None and why. A wrong or missing DOI of a work whose title, first author
    and year Crossref records (a DOI off by a digit is common) is replaced by the DOI of that record."""
    doi = _doi(str(proposed.get("doi") or ""))
    record = crossref_record(doi, fetch) if doi else None
    why = (_mismatch({**record, "DOI": record.get("DOI") or doi}, proposed) if record
           else f"Crossref has no work with DOI {doi}" if doi else "the reference names no DOI")
    if record and not why:
        return _reference({**record, "DOI": record.get("DOI") or doi}), ""
    found = next((item for item in crossref_search(proposed, fetch) if item.get("DOI") and not _mismatch(item, proposed)), None)
    if found:
        return _reference(found), ""
    return None, why

