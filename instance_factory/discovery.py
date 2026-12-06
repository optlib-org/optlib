"""Runtime public-source discovery with recorded retrieval, not invented citations.

A round of discovery fetches, in order: the sources the task names (its MIPLIB instance page, its source URLs and the
URLs in its description), the open copies of the publications an instance page cites, the papers the fetched pages
link to, the URLs the research plan proposes, and the open copies the scholarly indexes return for its searches
(``retrieval``). A DOI is replaced by its open copies when the indexes record any. Every named source is fetched; the
workflow keeps at most FOUND_RECORDS full documents it found itself (a PDF, or a web page of at least FULL_TEXT
characters that names no other full text), in at most FOUND_TRIES attempts. When no retrieved
source defines the problem, the definition step's searches start a second round (``extend``) that keeps the evidence
already retrieved.
"""

from __future__ import annotations

import hashlib
import io
import ipaddress
import json
import re
import socket
import time
import warnings
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
from pypdf import PdfReader

from . import retrieval, sources
from .problem import public_url

MAX_BYTES = 10_000_000
FETCH_RETRY_PAUSES = (2.0, 5.0)  # seconds before each new try of a reset or timed-out connection
API_BYTES = 2_000_000  # an index's answer
FOUND_RECORDS, FOUND_TRIES = 5, 10  # full documents the workflow finds itself, and attempts, per round
FULL_TEXT = 15_000  # characters of a web page that holds a document's text, not its abstract
QUERIES = 3  # searches a research plan runs
CITED = 3  # references of an instance page searched
SCOPE = ("The task's named sources, the open copies of the publications an instance page cites, linked papers, "
         "proposed URLs, and open copies from OpenAlex, Semantic Scholar, arXiv, Optimization Online and ZIB-Opus "
         "searches and from the model provider's web search when it has one")


def fetch_public(url: str, *, max_bytes: int = MAX_BYTES) -> tuple[bytes, str, str]:
    """Bound a public document fetch and check every redirect destination. A connection that is reset or times out
    is tried again after each of FETCH_RETRY_PAUSES."""
    for pause in (*FETCH_RETRY_PAUSES, None):
        try:
            return _fetch_once(url, max_bytes)
        except (requests.ConnectionError, requests.Timeout):
            if pause is None:
                raise
            time.sleep(pause)
    raise AssertionError("unreachable")


def _fetch_once(url: str, max_bytes: int) -> tuple[bytes, str, str]:
    current = public_url(url)
    started = time.monotonic()
    for _ in range(6):
        parsed = urlsplit(current)
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
            raise ValueError("Source host resolves to a private or reserved address")
        response = requests.get(current, stream=True, allow_redirects=False, timeout=(10, 25),
                                headers={"User-Agent": "OPTLIB-Instance-Workflow/0.4"})
        try:
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("Location")
                if not location:
                    raise ValueError("Source redirect has no destination")
                current = public_url(urljoin(current, location))
                continue
            response.raise_for_status()
            length = response.headers.get("Content-Length")
            if length and int(length) > max_bytes:
                raise ValueError("Source exceeds document byte limit")
            chunks, size = [], 0
            for chunk in response.iter_content(65536):
                size += len(chunk)
                if size > max_bytes or time.monotonic() - started > 90:
                    raise ValueError("Source exceeds byte or time limit")
                chunks.append(chunk)
            return b"".join(chunks), current, response.headers.get("Content-Type", "")
        finally:
            response.close()
    raise ValueError("Too many source redirects")


def _api(url: str) -> tuple[bytes, str, str]:
    return fetch_public(url, max_bytes=API_BYTES)


def search(query: str, *, title: str | None = None, failures: list | None = None,
           web=None) -> tuple[list[dict], list[str]]:
    """The works the scholarly indexes and the model provider's web search (``web``, when it has one) return for a
    search (with ``title``, one publication's exact title) and the addresses of their open copies, best first."""
    return retrieval.find(query, _api, failures, title=title, web=web)


def open_copies(doi: str, failures: list | None = None) -> list[str]:
    """The open copies the scholarly indexes record for a DOI, best first."""
    return retrieval.open_copies(doi, _api, failures)


def _doi(url: str) -> str | None:
    parts = urlsplit(url)
    path = unquote(parts.path).strip("/")
    return path if parts.hostname in ("doi.org", "dx.doi.org") and path.startswith("10.") else None


def _kind(content_type: str) -> str:
    return content_type.split(";")[0].strip().lower()


def _decode(blob: bytes) -> str:
    try:
        return blob.decode("utf-8")
    except UnicodeDecodeError:
        return blob.decode("latin-1")


# A thesis that defines a problem runs to a few hundred pages (Keuchel's, which states the Potts labelling SDP, has
# 170); its text is still cut at 600,000 characters.
MAX_PDF_PAGES = 400


def _textual(blob: bytes, content_type: str) -> bool:
    """Whether a document that is not a PDF can be read: an HTML, XML or text type, or untyped bytes that are text in
    UTF-8 or Latin-1 (a note or a model file a server sends without a type)."""
    kind = _kind(content_type)
    if any(word in kind for word in ("html", "xml", "text")):
        return True
    sample = blob[:8192]
    if kind not in ("", "application/octet-stream") or not sample or b"\x00" in sample:
        return False
    text = _decode(sample)
    return sum(ord(char) < 32 and char not in "\t\n\r\f" for char in text) <= len(text) // 100


def _paper_urls(text: str) -> list[str]:
    links = []
    for candidate in re.findall(r"https?://[^\s<>\"{}]+", text):
        if any(host in candidate for host in ("optimization-online.org", "doi.org", "arxiv.org")):
            try:
                links.append(public_url(candidate.rstrip(".,);")))
            except ValueError:
                pass
    return links


def _extract(blob: bytes, resolved_url: str, content_type: str = "") -> tuple[str, list[str], list[str]]:
    """A document's text, the paper links it holds (its declared full text first) and its declared full text: the
    ``citation_pdf_url`` a repository or journal landing page names for the indexes. Plain text, typed or untyped, is
    read as it is, so a model file's ``<`` and ``>`` stay."""
    if blob.startswith(b"%PDF"):
        reader = PdfReader(io.BytesIO(blob))
        if len(reader.pages) > MAX_PDF_PAGES:
            raise ValueError(f"Source exceeds {MAX_PDF_PAGES}-page extraction limit")
        pages, total = [], 0
        for number, page in enumerate(reader.pages, 1):
            text = f"[PDF PAGE {number}]\n{page.extract_text() or ''}"
            total += len(text)
            if total > 600_000:
                break
            pages.append(text)
        return "\n\n".join(pages), [], []
    kind = _kind(content_type)
    if kind == "text/plain" or (kind in ("", "application/octet-stream")
                                and not re.search(rb"<(?:!doctype|html|head|body)\b", blob[:4096], re.I)):
        text = _decode(blob)
        return text[:600_000], list(dict.fromkeys(_paper_urls(text)))[:8], []
    with warnings.catch_warnings():
        # Full-text XML (JATS from Europe PMC, for one) reads well enough through the HTML parser.
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        soup = BeautifulSoup(blob, "html.parser")
    full_text = []
    for tag in soup.find_all("meta", attrs={"name": "citation_pdf_url"}):
        try:
            full_text.append(public_url(urljoin(resolved_url, tag.get("content") or "")))
        except ValueError:
            continue
    full_text = [url for url in dict.fromkeys(full_text) if url != resolved_url]
    # Navigation, headers and footers link to site pages and guides, not to the document's papers.
    for tag in soup(["script", "style", "nav", "footer", "aside", "header"]):
        tag.decompose()
    links = list(full_text)
    for item in soup.find_all("a", href=True):
        target = urljoin(resolved_url, item["href"])
        if re.search(r"\.pdf(?:$|\?)|doi\.org/|arxiv\.org/(?:abs|pdf)/", target, re.I):
            try:
                links.append(public_url(target))
            except ValueError:
                continue
    links += _paper_urls(soup.get_text(" "))
    article = soup.find("article") or soup.find("main") or soup
    return article.get_text("\n", strip=True)[:600_000], list(dict.fromkeys(links))[:8], full_text


def _searched(queries, report: dict, web=None) -> list[str]:
    """The open copies the indexes return for a research plan's searches, recorded in ``report``."""
    urls = []
    for query in (queries if isinstance(queries, list) else [])[:QUERIES]:
        if not isinstance(query, str) or not query.strip():
            continue
        try:
            works, found = search(query, failures=report["failures"], web=web)
            report["search_results"].append({"query": query, "results": works})
            urls += found
        except (OSError, ValueError, requests.RequestException) as exc:
            report["failures"].append({"query": query, "error": type(exc).__name__})
    return urls


def _cited(text: str, report: dict, web=None) -> list[str]:
    """Candidates for the publications an instance page cites (its BibTeX Reference block): a cited DOI, or the open
    copies of the work with the cited title."""
    urls = []
    for entry in retrieval.references(text)[:CITED]:
        doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", entry.get("doi", ""), flags=re.I).strip()
        if doi.startswith("10."):
            found = [f"https://doi.org/{doi}"]
        else:
            query = retrieval.query(entry)
            works, found = search(query, title=entry["title"], failures=report["failures"], web=web)
            report["search_results"].append({"query": query, "reference": entry.get("key"), "results": works})
        report["references"].append({"key": entry.get("key"), "title": entry["title"], "author": entry.get("author"),
                                     "year": entry.get("year"), "candidates": found})
        urls += found
    return urls


def _retrieve(candidates: list[str], supplied: set[str], records: list[dict], report: dict, destination: Path,
              searched: set[str] = frozenset(), web=None) -> list[dict]:
    """``records`` and the candidates fetched after them, in order: every supplied source, and the ones found until
    the limits. A free search's hit (``searched``) that the task does not name is skipped once this round has
    retrieved a PDF."""
    records = list(records)
    seen = {record["url"] for record in records}
    content_hashes = {record["sha256"] for record in records}
    resolved_dois, found, tried, pdf = set(), 0, 0, False
    while candidates:
        url = candidates.pop(0)
        try:
            # A record page whose full text sits at a known address (a HAL record, an arXiv abstract) is read there.
            original = sources.canonical(public_url(url))
            url = sources.canonical(public_url(retrieval.full_text(original)))
            named = original in supplied or url in supplied
            if not named and (found >= FOUND_RECORDS or tried >= FOUND_TRIES):
                continue
            if (original in searched or url in searched) and pdf and not named:
                continue
            if url in seen:
                continue
            doi = _doi(url)
            if doi and url not in resolved_dois:
                # A DOI usually leads to a publisher's abstract: its open copies are fetched first.
                resolved_dois.add(url)
                copies = []
                for copy in open_copies(doi, report["failures"]):
                    try:
                        if sources.canonical(public_url(copy)) != url:
                            copies.append(copy)
                    except ValueError:
                        continue
                if copies:
                    report["open_copies"].append({"doi": doi, "urls": copies})
                    candidates[:0] = [*copies, url]
                    continue
            seen.add(url)
            if not named:
                tried += 1
            blob, resolved, content_type = fetch_public(url)
            missing = sources.missing_miplib_page(url, resolved)
            if missing:
                raise ValueError(f"MIPLIB 2017 has no instance {missing}: the page redirects to {resolved}")
            blob_hash = hashlib.sha256(blob).hexdigest()
            if blob_hash in content_hashes:
                report.setdefault("duplicate_documents", []).append({"url": url, "resolved_url": resolved, "sha256": blob_hash})
                continue
            if not blob.startswith(b"%PDF") and not _textual(blob, content_type):
                raise ValueError("Source is not a text or PDF document")
            text, linked, full_text = _extract(blob, resolved, content_type)
            if len(text.strip()) < 100:
                raise ValueError("Source has insufficient extractable text")
            number = len(records)
            suffix = ".pdf" if blob.startswith(b"%PDF") else ".html"
            raw_path = destination / f"source_{number:02d}{suffix}"
            text_path = destination / f"source_{number:02d}.txt"
            raw_path.write_bytes(blob)
            text_path.write_text(text)
            records.append({"url": url, "resolved_url": resolved, "kind": suffix[1:],
                            "title": text.splitlines()[0][:200], "sha256": blob_hash,
                            "bytes": len(blob), "raw_path": str(raw_path), "text_path": str(text_path)})
            content_hashes.add(blob_hash)
            pdf = pdf or suffix == ".pdf"
            if not named and (suffix == ".pdf" or (len(text) >= FULL_TEXT and not full_text)):
                found += 1  # an abstract or a landing page costs an attempt; its full text counts when fetched
            # An instance page's cited publications and paper links come before unrelated search hits.
            if "miplib.zib.de" in (urlsplit(resolved).hostname or ""):
                candidates[:0] = _cited(text, report, web) + linked[:4]
            else:
                candidates[:0] = linked[:2]
        except Exception as exc:
            report["failures"].append({"url": str(url)[:2048], "error": type(exc).__name__,
                                       "reason": str(exc)[:300]})
    return records


def _write(run: Path, records: list[dict], report: dict) -> None:
    report["retrieved_count"] = len(records)
    report["grounding_status"] = "documents_retrieved" if records else "user_description_only"
    for path, value in ((run / "evidence" / "index.json", records), (run / "discovery.json", report),
                        (run / "source_registry.json", {"sources": [{k: r[k] for k in ("url", "title", "kind", "sha256")} for r in records],
                                                       "grounding_status": report["grounding_status"]})):
        path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def _round(research_plan: dict) -> dict:
    return {"research_plan": research_plan, "search_results": [], "references": [], "open_copies": [], "failures": []}


def collect(problem: dict, research_plan: dict, run: Path, web=None) -> list[dict]:
    """The evidence for a task: the sources it names, the publications its instance page cites, and what the research
    plan's searches find, in the scholarly indexes and the model provider's web search (``web``, when it has one)."""
    destination = run / "evidence"
    destination.mkdir(parents=True, exist_ok=True)
    report = {**_round(research_plan), "retrieval_scope": SCOPE}
    candidates = list(problem.get("source_urls", []))
    instance = problem.get("miplib_instance")
    if instance:
        candidates.insert(0, f"https://miplib.zib.de/instance_details_{instance}.html")
    for url in re.findall(r"https?://[^\s<>]+", problem["description"]):
        candidates.append(url.rstrip(".,)"))
    supplied = set()
    for url in candidates:
        try:
            supplied.add(sources.canonical(public_url(url)))
        except ValueError:
            pass
    proposed = research_plan.get("candidate_urls", [])
    if isinstance(proposed, list):
        candidates.extend(url for url in proposed[:3] if isinstance(url, str))
    queries = research_plan.get("queries", [])
    if not candidates and not queries:
        queries = [problem["description"][:300]]
    # The indexes identify candidates; only fetched text becomes evidence.
    hits = _searched(queries, report, web)
    searched = set()
    for url in hits:
        try:
            searched.add(sources.canonical(public_url(url)))
        except ValueError:
            pass
    # Every source the task names is fetched; the limits bound only the sources the workflow finds itself.
    records = _retrieve(candidates + hits, supplied, [], report, destination, searched, web)
    _write(run, records, report)
    return records


def extend(problem: dict, research_plan: dict, run: Path, records: list[dict], web=None) -> list[dict]:
    """A second round of discovery from the searches and URLs the definition step asks for when no retrieved source
    defines the problem: the evidence retrieved so far is kept, and the limits on found sources apply anew."""
    path = run / "discovery.json"
    report = json.loads(path.read_text()) if path.is_file() else {**_round({}), "retrieval_scope": SCOPE}
    followup = _round(research_plan)
    proposed = research_plan.get("candidate_urls")
    candidates = [url for url in proposed[:3] if isinstance(url, str)] if isinstance(proposed, list) else []
    candidates += _searched(research_plan.get("queries"), followup, web)
    extended = _retrieve(candidates, set(), records, followup, run / "evidence", web=web)
    followup["retrieved"] = [record["url"] for record in extended[len(records):]]
    report.setdefault("followups", []).append(followup)
    _write(run, extended, report)
    return extended


def _excerpts(text: str, allocation: int) -> str:
    if len(text) <= allocation:
        return text
    ranges = [(0, min(5000, allocation // 4))]
    used = ranges[0][1]
    # Cover distinct topics across the document before filling early passages.
    topics = (r"MIPLIB", r"computational experiments|numerical experiments|instance generation",
              r"randomly generated|uniformly distributed|drawn (?:uniformly|at random|from)|generated as follows|"
              r"test instances|data sets? (?:are|were)|instances (?:are|were) generated",
              r"additional restrictions|coupling|capacity constraints", r"boundary|initial|terminal",
              r"mathematical model|subject to|objective function|formulation")
    for pattern in topics:
        hits = list(re.finditer(pattern, text, re.I))
        for hit in hits[:2] + hits[-1:]:
            if used >= allocation:
                break
            start = max(0, hit.start() - 2500)
            end = min(len(text), start + min(6000, allocation - used))
            if any(start < b and end > a for a, b in ranges):
                continue
            ranges.append((start, end))
            used += end - start
    # Use the remaining context for contiguous formulation text, avoiding duplicates.
    for start in range(0, len(text), 1000):
        if used >= allocation:
            break
        end = min(len(text), start + min(1000, allocation - used))
        if any(start < b and end > a for a, b in ranges):
            continue
        ranges.append((start, end))
        used += end - start
    merged = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    excerpts = []
    for start, end in merged:
        page = text.rfind("[PDF PAGE ", 0, start)
        label = text[page:text.find("]", page) + 1] if page >= 0 else ""
        excerpts.append(f"[EXCERPT characters {start}-{end}] {label}\n{text[start:end]}")
    return "\n\n".join(excerpts)


# Where a document says how its test instances are generated.
GENERATION = re.compile(r"randomly generated|uniformly distributed|uniform distribution|drawn (?:uniformly|at random|from)|"
                        r"generated (?:as follows|randomly|according|as described|by|using)|instances (?:are|were) "
                        r"(?:randomly )?generated|test (?:instances|problems|bed)|instance generat\w+|generator", re.I)


def passages(records: list[dict], pattern=GENERATION, budget: int = 24000, window: int = 1500,
             per_document: int = 6000) -> str:
    """The passages of the retrieved documents that match ``pattern`` (by default, where they say how test instances
    are generated), each with the text around it, document by document, within ``budget`` characters: what a
    question about them must see, whatever the general excerpts leave out."""
    blocks, used, seen = [], 0, set()
    for record in records:
        path = record.get("text_path")
        if not path or not Path(path).is_file():
            continue
        text = Path(path).read_text(errors="replace")
        fingerprint = record.get("sha256") or hashlib.sha256(text.encode()).hexdigest()
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        spans = []
        for hit in pattern.finditer(text):
            start, end = max(0, hit.start() - window // 2), min(len(text), hit.end() + window)
            if spans and start <= spans[-1][1]:
                spans[-1] = (spans[-1][0], max(spans[-1][1], end))
            else:
                spans.append((start, end))
        excerpt = "\n[...]\n".join(text[start:end] for start, end in spans)[:min(per_document, budget - used)]
        # A passage that cites a reference ("as described in [DPS02]") comes with that reference's entry.
        cited = []
        # The references cited nearest to where the passages speak of generation come first.
        anchors = [hit.start() for hit in pattern.finditer(excerpt)]
        nearest = {}
        for mark in re.finditer(r"\[([A-Za-z][A-Za-z+]{0,7}\d{2,4}[a-z]?|\d{1,3})\]", excerpt):
            distance = min((abs(mark.start() - anchor) for anchor in anchors), default=len(excerpt))
            nearest[mark.group(1)] = min(distance, nearest.get(mark.group(1), distance))
        for key in sorted(nearest, key=nearest.get):
            entry = text.rfind(f"[{key}]")
            line = re.sub(r"\s+", " ", text[entry:entry + 300]).strip() if entry >= 0 else ""
            if line and re.sub(r"\s+", " ", text[entry:entry + 80]).strip() not in re.sub(r"\s+", " ", excerpt):
                cited.append(line)
        if cited:
            excerpt += "\nREFERENCES CITED IN THESE PASSAGES:\n" + "\n".join(cited[:6])
        if excerpt.strip():
            blocks.append(f"PASSAGES OF {record['url']}\n{excerpt}")
            used += len(excerpt)
        if used >= budget:
            break
    return "\n\n".join(blocks)


def context(records: list[dict], budget: int = 60000) -> str:
    unique, seen = [], set()
    for record in records:
        text = Path(record["text_path"]).read_text()
        fingerprint = record.get("sha256") or hashlib.sha256(text.encode()).hexdigest()
        if fingerprint not in seen:
            seen.add(fingerprint)
            unique.append((record, text))
    if not unique:
        return "No public documents were retrieved. Base the model on the user description and label inferred model details explicitly."
    weights = [4 if record.get("kind") == "pdf" else 1 for record, _ in unique]
    allocations = [min(len(text), budget * weight // sum(weights)) for (_, text), weight in zip(unique, weights)]
    remaining = budget - sum(allocations)
    for index in sorted(range(len(unique)), key=lambda i: weights[i], reverse=True):
        extra = min(remaining, len(unique[index][1]) - allocations[index])
        allocations[index] += extra
        remaining -= extra
    blocks = []
    for (record, text), allocation in zip(unique, allocations):
        excerpt = _excerpts(text, allocation)
        blocks.append(f"RETRIEVED SOURCE {record['url']}\nRESOLVED URL {record['resolved_url']}\n{excerpt}")
    return "\n\n".join(blocks)
