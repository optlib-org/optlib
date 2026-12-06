"""Finding the open copies of the publications that define a problem: index searches, cited references, DOIs."""
import json
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from instance_factory import definition, discovery, retrieval
from instance_factory.problem import validate_problem

PAGE = """Instance allcolor10
Description: prepack optimization from a fashion retailer.
Reference
@article{FMS16,
    Author = {Matteo Fischetti and Michele Monaci and Domenico Salvagnin},
    Journal = {Discrete Optimization},
    Pages = {195--205},
    Title = {Mixed-Integer Linear Programming Heuristics for the PrePack Optimization Problem},
    Volume = {22},
    Year = {2016}}

@techreport{LiebchenMoehring2003,
 author = {C. Liebchen and R. H. {M\\"ohring}},
 institution = {Technische {Universit\\"at} Berlin, Dept. of Mathematics},
 number = {2003/49},
 title = {Information on the {MIPLIB}'s timetab-instances},
 year = {2003}
}
Last Update 2026
"""
TITLE = "Mixed-integer linear programming heuristics for the prepack optimization problem"
DOI = "10.1016/j.disopt.2015.03.004"


class Refused(Exception):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.response = SimpleNamespace(status_code=status)


def openalex_work(title, landing, pdf=None, repository=None):
    locations = [{"is_oa": False, "landing_page_url": repository, "source": {"type": "repository"}}] if repository else []
    return {"display_name": title, "doi": f"https://doi.org/{DOI}", "publication_year": 2016,
            "open_access": {"oa_url": landing}, "best_oa_location": {"is_oa": True, "pdf_url": pdf,
                                                                    "landing_page_url": landing},
            "locations": locations}


EMPTY_FEED = b'<feed xmlns="http://www.w3.org/2005/Atom"><id>https://arxiv.org/api/x</id></feed>'


def index_answers(asked, *, openalex=None, s2=None, arxiv=EMPTY_FEED, online=b"<html></html>", opus=b"<html></html>"):
    """A fetch that answers the five indexes; ``s2`` is an answer or an HTTP status to refuse with."""
    def fetch(url, **kwargs):
        asked.append(url)
        if url.startswith("https://api.openalex.org/works?"):
            return json.dumps({"results": openalex or []}).encode(), url, "application/json"
        if url.startswith("https://api.semanticscholar.org/"):
            if isinstance(s2, int):
                raise Refused(s2)
            return json.dumps(s2 or {"data": []}).encode(), url, "application/json"
        if url.startswith("https://export.arxiv.org/"):
            return arxiv, url, "application/atom+xml"
        if url.startswith("https://optimization-online.org/"):
            return online, url, "text/html"
        if url.startswith("https://opus4.kobv.de/opus4-zib/solrsearch/"):
            return opus, url, "text/html"
        raise AssertionError(url)
    return fetch


def test_an_instance_page_s_bibtex_references_become_title_searches():
    entries = retrieval.references(PAGE)
    assert [entry["key"] for entry in entries] == ["FMS16", "LiebchenMoehring2003"]
    assert entries[0]["title"] == "Mixed-Integer Linear Programming Heuristics for the PrePack Optimization Problem"
    assert entries[0]["year"] == "2016" and entries[1]["author"] == "C. Liebchen and R. H. Mohring"
    assert entries[1]["institution"] == "Technische Universitat Berlin, Dept. of Mathematics"
    assert [retrieval.query(entry) for entry in entries] == [
        "Mixed-Integer Linear Programming Heuristics for the PrePack Optimization Problem Fischetti",
        "Information on the MIPLIB's timetab-instances Liebchen"]
    assert retrieval.references("No bibliographic information available") == []


def test_a_title_search_keeps_only_that_work_and_puts_open_pdfs_first(monkeypatch):
    monkeypatch.setattr(retrieval, "RETRY_PAUSES", (0, 0))
    asked = []
    arxiv = (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/1501.00001v2</id>'
             b'<title>Mixed-Integer Linear Programming Heuristics for the\n  PrePack Optimization Problem</title>'
             b'<published>2015-01-01T00:00:00Z</published></entry></feed>')
    online = (b'<html><h2 class="entry-title"><a href="https://optimization-online.org/2014/05/4321/">Mixed-integer '
              b'linear programming heuristics for the prepack optimization problem</a></h2></html>')
    fetch = index_answers(asked, openalex=[
        openalex_work(TITLE, f"https://doi.org/{DOI}", repository="http://hdl.handle.net/11577/3193042"),
        openalex_work("Particle Swarm Optimization Algorithm for the Prepack Optimization Problem",
                      "https://doi.org/10.24818/x")], s2=429, arxiv=arxiv, online=online)
    failures = []
    works, urls = retrieval.find("ignored", fetch, failures, title=TITLE)
    assert {work["index"] for work in works} == {"openalex", "arxiv", "optimization_online"}
    assert all("Particle" not in work["title"] for work in works)
    # A repository record OpenAlex does not mark open holds no file: it is no copy.
    assert urls == ["https://arxiv.org/pdf/1501.00001v2", "https://optimization-online.org/2014/05/4321/",
                    f"https://doi.org/{DOI}"]
    # Semantic Scholar refused under load every time: two retries, then the other indexes answer alone.
    assert sum("semanticscholar" in url for url in asked) == 3
    assert [failure["index"] for failure in failures] == ["semantic_scholar"]
    openalex_query = parse_qs(urlsplit(asked[0]).query)
    assert openalex_query["search"] == [f'"{TITLE}"']
    arxiv_query = parse_qs(urlsplit(next(url for url in asked if "arxiv" in url)).query)
    assert arxiv_query["search_query"] == [f'ti:"{TITLE}"']


def test_a_free_search_takes_the_top_works_and_a_doi_resolves_to_its_open_copies(monkeypatch):
    asked = []
    s2 = {"data": [{"title": "Berth allocation", "year": 2020, "externalIds": {"ArXiv": "2001.00002", "DOI": "10.1/b"},
                    "openAccessPdf": {"url": "https://repository.example.org/berth.pdf"}},
                   {"title": "Deep temporal clustering of time series", "year": 2018,
                    "externalIds": {"ArXiv": "1802.01059"}, "openAccessPdf": None}]}
    fetch = index_answers(asked, s2=s2)
    works, urls = retrieval.find("berth allocation quay cranes", fetch)
    # A hit whose title shares fewer than two of the search's words is about something else.
    assert urls == ["https://arxiv.org/pdf/2001.00002", "https://repository.example.org/berth.pdf"]
    assert [work["title"] for work in works] == ["Berth allocation"]
    assert retrieval.relevant("generalized assignment problem test instances Chu Beasley",
                              "A genetic algorithm for the generalized assignment problem")
    assert not retrieval.relevant("The generalized assignment problem Fisher",
                                  "The Complexity of Value Optimization in Sporadic Task Systems")
    assert not retrieval.relevant("generalized assignment problem test instances generation Chu Beasley",
                                  "Instance Generation for Patient-to-room Assignment and Admission Scheduling")
    arxiv_query = parse_qs(urlsplit(next(url for url in asked if "arxiv" in url)).query)
    assert arxiv_query["search_query"] == ["all:berth AND all:allocation AND all:quay AND all:cranes"]

    def by_doi(url, **kwargs):
        if url.startswith("https://api.openalex.org/works/doi:10.1016/j.disopt.2015.03.004?"):
            return json.dumps(openalex_work(TITLE, "https://repository.example.org/fms16",
                                            pdf="https://repository.example.org/fms16.pdf")).encode(), url, "json"
        raise Refused(404)
    failures = []
    assert retrieval.open_copies(f"https://doi.org/{DOI}", by_doi, failures) == [
        "https://repository.example.org/fms16.pdf", "https://repository.example.org/fms16"]
    assert [failure["index"] for failure in failures] == ["semantic_scholar"]


def test_the_model_provider_s_web_search_is_one_more_index(monkeypatch):
    asked, queries = [], []
    fetch = index_answers(asked)

    def web(query):
        queries.append(query)
        return [{"title": "Berth allocation with quay cranes", "url": "https://uni.example.edu/~a/berth.pdf#3#4",
                 "date": "2019-05-01T00:00:00Z", "snippet": ""},
                {"title": "Table 2: results", "url": "https://uni.example.edu/~b/thesis.pdf", "date": None,
                 "snippet": "the berth allocation problem with quay cranes is solved by"},
                {"title": "Deep temporal clustering", "url": "https://example.org/dtc", "date": None, "snippet": ""}]

    works, urls = retrieval.find("berth allocation quay cranes", fetch, web=web)
    # A result is judged by its title and snippet (a title can be a passage); a page's anchor is dropped.
    assert urls[:2] == ["https://uni.example.edu/~a/berth.pdf", "https://uni.example.edu/~b/thesis.pdf"]
    assert [(work["index"], work["year"]) for work in works] == [("provider_search", 2019), ("provider_search", None)]
    # A title search asks the provider for the exact title as a phrase, and keeps only that work.
    works, urls = retrieval.find("Berth allocation with quay cranes Smith", fetch, title="Berth allocation with quay cranes", web=web)
    assert queries[-1] == '"Berth allocation with quay cranes"' and "https://example.org/dtc" not in urls


def test_the_passages_on_instance_generation_are_found_in_every_document(tmp_path):
    long = tmp_path / "long.txt"
    long.write_text("Introduction. " * 3000 + "For each job, a processing time is drawn from a uniform distribution "
                    "{1,...,100}, as described in [DPS02]. " + "Conclusion. " * 400
                    + "References [DPS02] S. Dauzere-Peres and M. Sevaux. Using Lagrangean relaxation to minimize the "
                      "weighted number of late jobs. Naval Research Logistics, 2003. [Z09] Another paper.")
    other = tmp_path / "other.txt"
    other.write_text("Nothing about instances here.")
    records = [{"url": "https://example.org/paper", "text_path": str(long)},
               {"url": "https://example.org/other", "text_path": str(other)}]
    found = discovery.passages(records)
    assert found.startswith("PASSAGES OF https://example.org/paper") and "drawn from a uniform distribution" in found
    # The reference a passage cites comes with it, so a search can name its exact title.
    assert "REFERENCES CITED IN THESE PASSAGES:\n[DPS02] S. Dauzere-Peres and M. Sevaux. Using Lagrangean" in found
    assert "example.org/other" not in found and len(found) < 4000


def test_a_record_page_is_read_at_its_full_text_address():
    assert retrieval.full_text("https://hal.univ-brest.fr/hal-00069413v1/dcterms") == "https://hal.univ-brest.fr/hal-00069413/document"
    assert retrieval.full_text("https://hal.science/hal-01234567") == "https://hal.science/hal-01234567/document"
    assert retrieval.full_text("https://hal.science/hal-01234567/document") == "https://hal.science/hal-01234567/document"
    assert retrieval.full_text("http://arxiv.org/abs/2508.13703") == "https://arxiv.org/pdf/2508.13703"
    assert retrieval.full_text("https://arxiv.org/html/2508.13703v2") == "https://arxiv.org/pdf/2508.13703v2"
    assert retrieval.full_text("https://example.org/paper") == "https://example.org/paper"


def test_retrieval_skills_apply_to_their_tasks():
    assert set(retrieval.catalog()) == {"finding-sources", "miplib-instances"}
    assert "## miplib-instances" in retrieval.skills({"miplib_instance": "air05"})
    plain = retrieval.skills({"description": "berth allocation"})
    assert "## finding-sources" in plain and "## miplib-instances" not in plain
    assert "never compose a DOI" in plain


def _document(url):
    body = "<html><body><article>" + "The prepack problem chooses box configurations and their numbers. " * 4
    return (body + url + "</article></body></html>").encode()


def test_discovery_follows_the_instance_page_s_references_to_their_open_copies(tmp_path, monkeypatch):
    monkeypatch.setattr(retrieval, "RETRY_PAUSES", (0, 0))
    asked, fetched = [], []
    indexes = index_answers(asked, openalex=[openalex_work(TITLE, "https://repository.example.org/fms16")], s2=404)

    def fetch(url, **kwargs):
        if "api." in url or "export.arxiv" in url or "optimization-online.org/?" in url or "solrsearch" in url:
            return indexes(url)
        fetched.append(url)
        if "miplib.zib.de" in url:
            return f"<html><body><pre>{PAGE}</pre></body></html>".encode(), url, "text/html"
        if url.startswith("https://doi.org/"):
            raise AssertionError("an open copy is fetched in place of the publisher page")
        return _document(url), url, "text/html"

    monkeypatch.setattr(discovery, "fetch_public", fetch)
    task = validate_problem({"description": "Prepack optimization", "miplib_instance": "allcolor10"})
    records = discovery.collect(task, {}, tmp_path)
    assert [record["url"] for record in records] == ["https://miplib.zib.de/instance_details_allcolor10.html",
                                                     "https://repository.example.org/fms16"]
    report = json.loads((tmp_path / "discovery.json").read_text())
    assert [reference["key"] for reference in report["references"]] == ["FMS16", "LiebchenMoehring2003"]
    assert report["references"][0]["candidates"][0] == "https://repository.example.org/fms16"
    assert report["search_results"][0]["reference"] == "FMS16"


def test_a_doi_is_fetched_through_its_open_copy_first(tmp_path, monkeypatch):
    fetched = []

    def fetch(url, **kwargs):
        if url.startswith("https://api.openalex.org/works/doi:"):
            return json.dumps(openalex_work(TITLE, "https://repository.example.org/fms16")).encode(), url, "json"
        if url.startswith("https://api.semanticscholar.org/"):
            raise Refused(404)
        fetched.append(url)
        return _document(url), url, "text/html"

    monkeypatch.setattr(discovery, "fetch_public", fetch)
    task = validate_problem({"description": "Prepack optimization"})
    discovery.collect(task, {"candidate_urls": [f"https://dx.doi.org/{DOI}"]}, tmp_path)
    assert fetched == ["https://repository.example.org/fms16", f"https://doi.org/{DOI}"]
    report = json.loads((tmp_path / "discovery.json").read_text())
    assert report["open_copies"] == [{"doi": DOI, "urls": ["https://repository.example.org/fms16"]}]


def test_a_follow_up_round_keeps_the_evidence_and_adds_what_its_searches_find(tmp_path, monkeypatch):
    def fetch(url, **kwargs):
        return _document(url), url, "text/html"

    monkeypatch.setattr(discovery, "fetch_public", fetch)
    monkeypatch.setattr(discovery, "search", lambda query, **kwargs: ([{"title": query}], ["https://example.org/found"]))
    task = validate_problem({"description": "Prepack optimization", "source_urls": ["https://example.com/first"]})
    first = discovery.collect(task, {}, tmp_path)
    wanted = definition.follow_up({"ready": False, "source": "https://example.com/named",
                                   "search": {"queries": ["the defining title Author"], "candidate_urls": []}},
                                  definition.sources(first))
    assert wanted == {"queries": ["the defining title Author"], "candidate_urls": ["https://example.com/named"]}
    records = discovery.extend(task, wanted, tmp_path, first)
    assert [record["url"] for record in records] == ["https://example.com/first", "https://example.com/named",
                                                     "https://example.org/found"]
    assert records[2]["text_path"].endswith("source_02.txt")
    report = json.loads((tmp_path / "discovery.json").read_text())
    assert report["followups"][0]["retrieved"] == ["https://example.com/named", "https://example.org/found"]
    assert len(json.loads((tmp_path / "evidence/index.json").read_text())) == 3
    # A source already retrieved, or a MIPLIB page, is no follow-up.
    assert definition.follow_up({"ready": False, "source": "https://example.com/first"}, definition.sources(first)) is None
    assert definition.follow_up({"ready": False, "search": {"candidate_urls": [
        "https://miplib.zib.de/instance_details_air05.html"]}}, {}) is None


def test_a_landing_page_leads_to_its_declared_full_text_and_only_full_texts_count(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "FOUND_RECORDS", 1)
    fetched = []
    landing = ('<html><head><meta name="citation_pdf_url" content="/files/paper.pdf"></head><body><article>'
               + "The abstract of the paper. " * 10 + '<a href="/files/supplement.pdf">supplement</a></article>'
               '<footer><a href="https://example.org/guide.pdf">repository guide</a></footer></body></html>')

    def fetch(url, **kwargs):
        fetched.append(url)
        if url.endswith("/abstract"):
            return landing.encode(), url, "text/html"
        return ("<html><body><article>" + "The paper states the problem. " * 600 + url
                + "</article></body></html>").encode(), url, "text/html"

    monkeypatch.setattr(discovery, "fetch_public", fetch)
    task = validate_problem({"description": "Prepack optimization"})
    records = discovery.collect(task, {"candidate_urls": ["https://repository.example.org/abstract"]}, tmp_path)
    # The abstract page costs an attempt; its full text is fetched next and is the one document found. The
    # supplement waits behind it and the footer's guide is never a candidate.
    assert fetched == ["https://repository.example.org/abstract", "https://repository.example.org/files/paper.pdf"]
    assert [record["url"] for record in records] == fetched


def test_a_zib_report_is_found_through_zib_opus_by_its_title():
    asked = []
    title = "Integer programming approaches to access and backbone IP-network planning"
    opus = ('<html><a href="/opus4-zib/frontdoor/index/index/searchtype/simple/query/x/rows/5/docId/708/start/0">'
            + title + '</a><a href="/opus4-zib/frontdoor/index/index/searchtype/simple/query/x/rows/5/docId/779/start/1">'
            'Large-scale hierarchical networks: How to compute an optimal architecture?</a></html>').encode()
    works, urls = retrieval.find("ignored", index_answers(asked, s2=404, opus=opus), title=title)
    assert urls == ["https://opus4.kobv.de/opus4-zib/frontdoor/index/index/docId/708"]
    assert [work["index"] for work in works] == ["zib_opus"]
    assert any(url.endswith("/query/Integer%20programming%20approaches%20to%20access%20and%20backbone%20IP-network"
                            "%20planning/rows/5") for url in asked)


def test_a_reset_connection_is_tried_again(monkeypatch):
    import socket

    import requests

    monkeypatch.setattr(discovery, "FETCH_RETRY_PAUSES", (0, 0))
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [(2, 1, 6, "", ("93.184.216.34", 443))])
    calls = []

    class Response:
        status_code = 200
        headers = {"Content-Type": "application/pdf"}
        def raise_for_status(self):
            pass
        def iter_content(self, size):
            return [b"%PDF-1.4 paper"]
        def close(self):
            pass

    def get(url, **kwargs):
        calls.append(url)
        if len(calls) < 3:
            raise requests.ConnectionError("Connection reset by peer")
        return Response()

    monkeypatch.setattr(discovery.requests, "get", get)
    assert discovery.fetch_public("https://example.org/paper.pdf")[0] == b"%PDF-1.4 paper"
    assert len(calls) == 3



def test_untyped_model_files_and_full_text_xml_are_read_as_text():
    model = "# Wachplan für das Segeln\nsubto watch: forall <t> in T: sum <c> in C: x[c,t] <= 2;\n".encode("latin-1")
    assert discovery._textual(model, "") and not discovery._textual(b"\x1f\x8b\x08" + bytes(range(1, 31)) * 40, "")
    text, links, full_text = discovery._extract(model, "https://example.org/wachplan.zpl", "")
    assert "forall <t> in T" in text and "für" in text and links == [] and full_text == []
    article = (b'<?xml version="1.0"?><article><front><article-title>Ward rostering</article-title></front>'
               b"<body><p>Every nurse works at most five shifts.</p></body></article>")
    assert discovery._textual(article, "application/xml")
    assert "Every nurse works at most five shifts." in discovery._extract(article, "https://example.org/x",
                                                                          "application/xml")[0]


def test_a_named_source_is_fetched_even_when_a_search_also_found_it(tmp_path, monkeypatch):
    fetched = []

    def fetch(url, **kwargs):
        fetched.append(url)
        return b"%PDF-1.4", url, "application/pdf"

    monkeypatch.setattr(discovery, "fetch_public", fetch)
    monkeypatch.setattr(discovery, "_extract", lambda blob, url, kind="": ("The paper states the problem. " * 10, [], []))
    monkeypatch.setattr(discovery, "search", lambda query, **kwargs: ([], ["https://arxiv.org/pdf/2004.12619",
                                                                           "https://example.org/other.pdf"]))
    task = validate_problem({"description": "Bin packing with contiguity", "source_urls": [
        "https://example.org/first.pdf", "https://arxiv.org/pdf/2004.12619"]})
    discovery.collect(task, {"queries": ["bin packing contiguity"]}, tmp_path)
    # The first PDF ends the free search's hits, but not the sources the task names.
    assert fetched == ["https://example.org/first.pdf", "https://arxiv.org/pdf/2004.12619"]


def test_free_searches_reach_the_indexes_without_operators():
    asked = []
    retrieval.find("Bin packing P||Cmax: contiguity", index_answers(asked))
    query = parse_qs(urlsplit(asked[0]).query)
    assert query["search"] == ["Bin packing P Cmax contiguity"]


def test_requests_to_a_keyless_index_are_spaced_across_the_runs_of_a_machine(tmp_path, monkeypatch):
    import time

    monkeypatch.setattr(retrieval, "INDEX_SPACING", {"api.openalex.org": 0.3})
    monkeypatch.setattr(retrieval, "THROTTLE_DIRECTORY", tmp_path / "throttle")
    times = []

    def fetch(url):
        times.append(time.time())
        return b"{}", url, "application/json"

    for _ in range(3):
        retrieval._get(fetch, "https://api.openalex.org/works?search=x")
    retrieval._get(fetch, "https://export.arxiv.org/api/query?search_query=x")  # an index without spacing
    gaps = [later - earlier for earlier, later in zip(times, times[1:])]
    assert all(gap >= 0.29 for gap in gaps[:2]) and gaps[2] < 0.2
    assert (tmp_path / "throttle" / "api.openalex.org").is_file()
