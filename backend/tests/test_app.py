"""Test suite.

Everything here is offline. No test spends money or hits a network, so the
suite is safe to run as often as you like.

Two rules are enforced by tests, not just convention:
  1. No field is ever fabricated. Absent data serialises as null.
  2. No test depends on a network response. Every upstream shape is a fixture
     captured from a real API, so a provider can change without breaking CI.
"""

from __future__ import annotations

import asyncio
import inspect
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# --------------------------------------------------------------------------
# Fixtures captured from live APIs
# --------------------------------------------------------------------------

ARXIV_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:arxiv="http://arxiv.org/schemas/atom"
      xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
  <opensearch:totalResults>12345</opensearch:totalResults>
  <entry>
    <id>http://arxiv.org/abs/2301.01234v2</id>
    <published>2023-01-03T10:00:00Z</published>
    <updated>2023-06-01T10:00:00Z</updated>
    <title>A Diffusion Model
  For Super Resolution</title>
    <summary>We propose a diffusion based method.</summary>
    <author><name>Ada Lovelace</name></author>
    <author><name>Alan Turing</name></author>
    <arxiv:doi>10.1234/abcd</arxiv:doi>
    <arxiv:primary_category term="cs.CV" />
    <category term="cs.CV" />
    <category term="cs.LG" />
    <link href="http://arxiv.org/pdf/2301.01234v2" rel="related" type="application/pdf" title="pdf" />
  </entry>
</feed>"""

HAL_DOC = {
    "title_s": ["GLUS: Guidance Loss Diffusion for Ultrasound Super-Resolution"],
    "abstract_s": ["This paper introduces a training-free framework."],
    "authFullName_s": ["Ada Lovelace", "Alan Turing"],
    "producedDateY_i": 2026,
    "producedDate_s": "2026-04-02",
    "uri_s": "https://hal.science/hal-05388086v1",
    "halId_s": "hal-05388086",
    "fileMain_s": "https://hal.science/hal-05388086/document",
    "files_s": ["https://hal.science/hal-05388086/file/paper.pdf"],
    "doiId_s": "10.1000/halpaper",
    "journalTitle_s": "Medical Image Analysis",
    "labStructName_s": ["IRIT Toulouse", "CNRS"],
    "keyword_s": ["FOS Computer and information sciences", "super-resolution",
                  "FOS Electrical engineering"],
    "docType_s": "ART",
    "volume_s": "42",
    "issue_s": "3",
    "page_s": "114987",
}

DOAJ_ITEM = {
    "id": "abc123",
    "bibjson": {
        "title": "  A   Free   OA   Paper  ",
        "abstract": "Everything here is open access by policy.",
        "year": "2024",
        "start_page": "n/a",
        "identifier": [
            {"type": "eissn", "id": "2993-5210"},
            {"type": "doi", "id": "10.1029/2024JH000375"},
        ],
        "journal": {"title": "JGR: ML and Computation", "volume": "1",
                    "number": "4", "publisher": "Wiley", "country": "US",
                    "issns": ["2993-5210"], "language": ["EN"]},
        "subject": [{"code": "QC801", "scheme": "LCC", "term": "Geophysics. Cosmic physics"}],
        "author": [{"name": "Joseph Lockwood", "affiliation": "Columbia University, USA"}],
        "link": [{"content_type": "HTML", "type": "fulltext",
                  "url": "https://doi.org/10.1029/2024JH000375"}],
    },
}

EPMC_RECORD = {
    "id": "42100556", "pmid": "42100556", "pmcid": "PMC13148435",
    "doi": "10.1000/example",
    "title": "Orientation-Aware Diffusion Super-Resolution",
    "abstractText": "Fetal MRI plays a central role in assessing brain development.",
    "authorList": {"author": [{"fullName": "Ada Lovelace"}, {"fullName": "Alan Turing"}]},
    "authorString": "Lovelace A, Turing A",
    "citedByCount": 17, "pubYear": "2026",
    "firstPublicationDate": "2026-07-01",
    "isOpenAccess": "Y", "inEPMC": "Y", "hasPDF": "Y", "license": "CC BY",
    "journalInfo": {"volume": "315", "issue": "1",
                    "journal": {"title": "Medical Image Analysis", "issn": "0958-1119"}},
    "keywordList": {"keyword": ["super-resolution", "diffusion"]},
    "meshHeadingList": {"meshHeading": [
        {"descriptorName": "Humans", "majorTopic_YN": "N"},
        {"descriptorName": "Artificial Intelligence", "majorTopic_YN": "Y"}]},
    "fullTextUrlList": {"fullTextUrl": [
        {"availability": "Open access", "availabilityCode": "OA", "documentStyle": "html",
         "url": "https://europepmc.org/articles/PMC13148435"},
        {"availability": "Open access", "availabilityCode": "OA", "documentStyle": "pdf",
         "url": "https://europepmc.org/articles/PMC13148435/pdf"}]},
}

OPENREVIEW_NOTE = {
    "id": "abc123",
    "forum": "abc123",
    "pdate": 1740000000000,
    "cdate": 1739000000000,
    "license": "CC BY 4.0",
    "content": {
        "title": {"value": "Diffusion Models for Scientific Imaging"},
        "abstract": {"value": "We propose a diffusion model for imaging."},
        "authors": {"value": ["Ada Lovelace", "Alan Turing"]},
        "venue": {"value": "ICLR 2025 Poster"},
        "venueid": {"value": "ICLR.cc/2025/Conference"},
        "pdf": {"value": "/pdf/abc123.pdf"},
        "keywords": {"value": ["diffusion", "generative models"]},
        "primary_area": {"value": "generative models"},
        "doi": {"value": "10.1000/openreview"},
    },
}

OPENREVIEW_ARCHIVE_NOTE = {
    "id": "archive1",
    "forum": "archive1",
    "pdate": 1761300000000,
    "content": {
        "title": {"value": "A Direct Upload"},
        "abstract": {"value": "An archived paper."},
        "authors": {"value": ["Grace Hopper"]},
        "venue": {"value": "watermarking, diffusion models"},
        "venueid": {"value": "OpenReview.net/Archive"},
        "html": {"value": "https://example.org/camera-ready.pdf"},
    },
}

INSPIRE_RECORD = {
    "control_number": 123456,
    "titles": [{"title": "Quantum Diffusion Models"}],
    "abstracts": [{"value": "A quantum diffusion model."}],
    "authors": [
        {"full_name": "Ada Lovelace",
         "ids": [{"schema": "ORCID", "value": "0000-0001-2345-6789"}],
         "affiliations": [{"value": "CERN"}]},
        {"full_name": "Alan Turing"},
    ],
    "author_count": 2,
    "publication_info": [{
        "journal_title": "Phys. Rev. D", "journal_volume": "110",
        "year": 2024, "page_start": "1", "page_end": "10",
    }],
    "dois": [{"value": "10.1103/PhysRevD.110.1"}],
    "arxiv_eprints": [{"value": "2401.01234", "categories": ["hep-th"]}],
    "preprint_date": "2024-01",
    "imprints": [{"date": "2024-06-01"}],
    "citation_count": 42,
    "document_type": ["article"],
    "inspire_categories": [{"term": "Phenomenology-HEP"}],
    "keywords": [{"value": "diffusion"}],
    "license": [{"license": "CC-BY-4.0"}],
    "documents": [{"filename": "paper.pdf", "url": "https://inspirehep.net/files/abc"}],
}

OPENAIRE_ENTRY = {
    "metadata": {"oaf:entity": {"oaf:result": {
        "title": [{"@classid": "main title", "$": "A Diffusion Super-Resolution Method"},
                  {"@classid": "subtitle", "$": "ignored"}],
        "description": {"$": "We propose a diffusion based method."},
        "creator": [{"@rank": "1", "$": "Ada Lovelace", "@orcid": "0000-1"},
                    {"@rank": "2", "$": "Alan Turing"}],
        "dateofacceptance": {"$": "2025-08-01"},
        "pid": [{"@classid": "doi", "$": "10.1016/j.neunet.2025.107435"}],
        "bestaccessright": {"@classid": "OPEN"},
        "journal": {"$": "Neural Networks", "@issn": "0893-6080", "@vol": "188"},
        "subject": [{"@classid": "FOS", "$": "0202 electrical engineering"},
                    {"@classid": "keyword", "$": "Diffusion"}],
        "children": {"result": [{"instance": {"webresource": {"url": [
            {"$": "https://example.org/landing"},
            {"$": "https://example.org/paper.pdf"}]}}}]},
    }}}
}


def _paper(pid: str, **kw) -> "Paper":  # noqa: F821
    from app.models import Paper

    base = {"id": f"rec:{pid}", "title": pid}
    base.update(kw)
    return Paper.model_validate(base)


from app.main import FREE_CHAIN


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    """Keep every test out of the real cache and the user's saved sets."""
    from app import cache, store
    from app import main as main_mod

    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    # (the OpenAlex budget ledger was removed along with OpenAlex)
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(store, "SETS_FILE", tmp_path / "data" / "sets.json")
    # Prefetch is tested directly; do not let API tests fan out a second page.
    monkeypatch.setattr(main_mod, "PREFETCH_ENABLED", False)
    yield


# --------------------------------------------------------------------------
# arXiv
# --------------------------------------------------------------------------


def _arxiv_entry():
    import xml.etree.ElementTree as ET

    from app.arxiv import entry_to_paper

    root = ET.fromstring(ARXIV_ATOM)
    return entry_to_paper(root.find("{http://www.w3.org/2005/Atom}entry"), 0)


def test_arxiv_parses_title_authors_doi():
    paper = _arxiv_entry()
    assert paper.title == "A Diffusion Model For Super Resolution", "whitespace collapsed"
    assert paper.year == 2023
    assert paper.publication_date == "2023-01-03"
    assert paper.arxiv_id == "2301.01234", "version suffix stripped"
    assert [a.name for a in paper.authors] == ["Ada Lovelace", "Alan Turing"]
    assert paper.doi == "10.1234/abcd"
    assert paper.has_abstract is True
    assert paper.source == "arxiv"


def test_arxiv_categories_become_readable_disciplines():
    paper = _arxiv_entry()
    assert paper.subfield == "Computer Vision", "cs.CV maps to a readable label"
    assert "Machine Learning" in paper.keywords


def test_arxiv_links_are_free():
    paper = _arxiv_entry()
    assert paper.pdf_url and paper.pdf_url.endswith("2301.01234v2")
    assert paper.ar5iv_url == "https://ar5iv.labs.arxiv.org/html/2301.01234"
    assert paper.oa_landing_page == "https://arxiv.org/abs/2301.01234"


def test_arxiv_never_invents_citations():
    paper = _arxiv_entry()
    assert paper.cited_by_count is None
    assert paper.is_oa is True
    assert paper.venue.type == "repository"
    assert paper.oa_version == "submittedVersion"


# --------------------------------------------------------------------------
# arXiv failure modes. One rate-limited source must never sink a whole search.
# --------------------------------------------------------------------------


async def _arxiv_with_status(status: int, body: str = "", monkeypatch=None):
    """Drive arxiv.search() against a stubbed transport returning `status`."""
    from app import arxiv as arxiv_mod

    class _Resp:
        def __init__(self):
            self.status_code = status
            self.text = body

    class _Client:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, params=None):
            return _Resp()

    monkeypatch.setattr(arxiv_mod.httpx, "AsyncClient", _Client)

    async def _no_throttle():
        return None

    monkeypatch.setattr(arxiv_mod, "_throttle", _no_throttle)
    # Ensure no cache hit short-circuits the transport.
    monkeypatch.setattr(arxiv_mod.cache, "get", lambda key: None)
    monkeypatch.setattr(arxiv_mod.cache, "get_stale", lambda key: None)
    return arxiv_mod


@pytest.mark.parametrize("status", [429, 500, 503])
async def test_arxiv_rate_limit_does_not_crash_the_search(status, monkeypatch):
    """Regression: 429/5xx used to raise UnboundLocalError.

    The old loop assigned payload_text at the end of the loop body and used
    for/else for the failure path. `break` on a rate limit skipped that else,
    so payload_text was read unbound -- and since run() only catches
    TimeoutError and the typed source errors, UnboundLocalError escaped and
    took the entire /api/search response with it. arXiv returns 429 after a
    handful of probes, so this was reachable in normal use, not an edge case.
    """
    from app import arxiv as arxiv_mod

    arxiv_mod = await _arxiv_with_status(status, monkeypatch=monkeypatch)

    with pytest.raises(arxiv_mod.ArxivError) as excinfo:
        await arxiv_mod.search_arxiv("diffusion", per_page=5)
    assert excinfo.value.status == 429


async def test_arxiv_serves_stale_cache_when_rate_limited(monkeypatch):
    """A rate-limited arXiv should degrade to slightly old results, not none."""
    from app import arxiv as arxiv_mod

    arxiv_mod = await _arxiv_with_status(429, monkeypatch=monkeypatch)
    monkeypatch.setattr(arxiv_mod.cache, "get_stale", lambda key: (ARXIV_ATOM, 0))

    papers, total = await arxiv_mod.search_arxiv("diffusion", per_page=5)
    assert total == 12345
    assert papers and papers[0].title == "A Diffusion Model For Super Resolution"


# --------------------------------------------------------------------------
# HAL — the direct-PDF source
# --------------------------------------------------------------------------


def test_hal_parses_a_direct_pdf_deposit():
    from app.hal import result_to_paper

    paper = result_to_paper(HAL_DOC, 0)
    assert paper.title.startswith("GLUS")
    assert paper.year == 2026
    assert paper.doi == "10.1000/halpaper"
    assert paper.pdf_url == "https://hal.science/hal-05388086/document"
    assert paper.oa_landing_page == "https://hal.science/hal-05388086v1"
    assert paper.is_oa is True
    assert paper.venue.name == "Medical Image Analysis"
    assert [a.name for a in paper.authors] == ["Ada Lovelace", "Alan Turing"]
    assert paper.authors[0].institutions == ["IRIT Toulouse", "CNRS"]


def test_hal_fos_keywords_become_a_discipline():
    from app.hal import result_to_paper

    paper = result_to_paper(HAL_DOC, 0)
    assert paper.subfield == "Computer Science"
    assert "super-resolution" in paper.keywords


def test_hal_falls_back_to_a_file_when_file_main_is_absent():
    from app.hal import result_to_paper

    doc = dict(HAL_DOC)
    doc.pop("fileMain_s")
    paper = result_to_paper(doc, 0)
    assert paper.pdf_url == "https://hal.science/hal-05388086/file/paper.pdf"


def test_hal_never_invents_a_pdf_when_there_is_none():
    from app.hal import result_to_paper

    doc = dict(HAL_DOC)
    doc.pop("fileMain_s")
    doc.pop("files_s")
    paper = result_to_paper(doc, 0)
    assert paper.pdf_url is None


def test_hal_repository_venue_when_no_journal():
    from app.hal import result_to_paper

    doc = dict(HAL_DOC)
    doc.pop("journalTitle_s")
    paper = result_to_paper(doc, 0)
    assert paper.venue.type == "repository"


def test_hal_skips_malformed_and_non_papers():
    from app.hal import _is_paper, result_to_paper

    assert result_to_paper({}, 0) is None
    assert result_to_paper({"title_s": []}, 0) is None
    assert result_to_paper("nope", 0) is None
    assert _is_paper({"docType_s": "ART"}) is True
    assert _is_paper({"docType_s": "FILE"}) is False, "HAL FILE records are data, not papers"


# --------------------------------------------------------------------------
# DOAJ — open access by policy
# --------------------------------------------------------------------------


def test_doaj_parses_a_record():
    from app.doaj import result_to_paper

    paper = result_to_paper(DOAJ_ITEM, 0)
    assert paper.title == "A Free OA Paper"
    assert paper.doi == "10.1029/2024JH000375"
    assert paper.year == 2024
    assert paper.is_oa is True
    assert paper.venue.name.startswith("JGR")
    assert paper.subfield == "Geophysics"
    assert paper.first_page is None, "'n/a' becomes null, not the string 'n/a'"


def test_doaj_prefers_a_pdf_link_when_present():
    from app.doaj import result_to_paper

    item = {"bibjson": dict(DOAJ_ITEM["bibjson"])}
    item["bibjson"]["link"] = [
        {"content_type": "HTML", "type": "fulltext", "url": "https://example.org/l"},
        {"content_type": "PDF", "type": "fulltext", "url": "https://example.org/p.pdf"},
    ]
    paper = result_to_paper(item, 0)
    assert paper.pdf_url == "https://example.org/p.pdf"
    assert paper.oa_landing_page == "https://example.org/l"


def test_doaj_never_invents_citations():
    from app.doaj import result_to_paper

    assert result_to_paper(DOAJ_ITEM, 0).cited_by_count is None


def test_doaj_skips_malformed():
    from app.doaj import result_to_paper

    assert result_to_paper({}, 0) is None
    assert result_to_paper({"bibjson": {"title": "   "}}, 0) is None


# --------------------------------------------------------------------------
# Europe PMC
# --------------------------------------------------------------------------


def test_epmc_parses_a_record():
    from app.epmc import result_to_paper

    paper = result_to_paper(EPMC_RECORD, 0)
    assert paper.title.startswith("Orientation-Aware")
    assert paper.year == 2026
    assert paper.cited_by_count == 17, "native citation count, not a guess"
    assert paper.citation_source == "Europe PMC"
    assert paper.pdf_url.endswith("/pdf")
    assert paper.oa_landing_page.endswith("PMC13148435")
    assert paper.venue.name == "Medical Image Analysis"
    assert paper.subfield == "Artificial Intelligence"
    assert paper.license == "CC BY"


def test_epmc_builds_a_pdf_from_the_pmcid():
    from app.epmc import result_to_paper

    record = dict(EPMC_RECORD)
    record.pop("fullTextUrlList")
    assert result_to_paper(record, 0).pdf_url.endswith("PMC13148435/pdf")


def test_epmc_never_claims_a_pdf_for_a_closed_record():
    from app.epmc import result_to_paper

    record = dict(EPMC_RECORD, isOpenAccess="N", inEPMC="N", hasPDF="N", pmcid=None)
    record["fullTextUrlList"] = {"fullTextUrl": [
        {"availability": "Subscription required", "availabilityCode": "S",
         "documentStyle": "doi", "url": "https://doi.org/10.1000/example"}]}
    paper = result_to_paper(record, 0)
    assert paper.pdf_url is None
    assert paper.is_oa is False


def test_epmc_skips_malformed():
    from app.epmc import result_to_paper

    assert result_to_paper({}, 0) is None
    assert result_to_paper({"title": "  "}, 0) is None


# --------------------------------------------------------------------------
# OpenReview - free ML conference papers
# --------------------------------------------------------------------------


def test_openreview_parses_a_conference_paper():
    from app.openreview import result_to_paper

    paper = result_to_paper(OPENREVIEW_NOTE, 0)
    assert paper.title == "Diffusion Models for Scientific Imaging"
    assert paper.year == 2025
    assert paper.doi == "10.1000/openreview"
    assert paper.venue.name == "ICLR 2025 Poster"
    assert paper.venue.type == "conference"
    assert paper.pdf_url == "https://openreview.net/pdf/abc123.pdf"
    assert paper.oa_landing_page == "https://openreview.net/forum?id=abc123"
    assert paper.license == "CC BY 4.0"
    assert paper.subfield == "Generative models"
    assert [a.name for a in paper.authors] == ["Ada Lovelace", "Alan Turing"]
    assert paper.cited_by_count is None, "OpenReview publishes no citation counts"


def test_openreview_archive_upload_is_a_repository_not_a_venue():
    from app.openreview import result_to_paper

    paper = result_to_paper(OPENREVIEW_ARCHIVE_NOTE, 0)
    assert paper.venue.type == "repository"
    assert paper.pdf_url == "https://example.org/camera-ready.pdf"


def test_openreview_skips_malformed_notes():
    from app.openreview import result_to_paper

    assert result_to_paper({}, 0) is None
    assert result_to_paper({"content": {}}, 0) is None
    assert result_to_paper({"content": {"title": {"value": "  "}}}, 0) is None
    assert result_to_paper("nope", 0) is None


async def _openreview_with_response(payload, monkeypatch, status=200):
    from app import openreview as openreview_mod

    class _Resp:
        status_code = status
        text = ""

        def json(self):
            return payload

    class _Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None):
            return _Resp()

    monkeypatch.setattr(openreview_mod.httpx, "AsyncClient", _Client)

    async def _no_throttle():
        return None

    monkeypatch.setattr(openreview_mod, "_throttle", _no_throttle)
    monkeypatch.setattr(openreview_mod.cache, "get", lambda key: None)
    return openreview_mod


async def test_openreview_empty_response(monkeypatch):
    mod = await _openreview_with_response({"notes": [], "count": 0}, monkeypatch)
    papers, total = await mod.search_openreview("nothing")
    assert papers == []
    assert total == 0


async def test_openreview_rate_limit_is_typed(monkeypatch):
    mod = await _openreview_with_response({}, monkeypatch, status=429)
    with pytest.raises(mod.OpenReviewError) as excinfo:
        await mod.search_openreview("diffusion")
    assert excinfo.value.kind == "rate_limited"
    assert excinfo.value.status == 429


# --------------------------------------------------------------------------
# INSPIRE-HEP - free physics and astronomy
# --------------------------------------------------------------------------


def test_inspire_parses_a_physics_record():
    from app.inspire import result_to_paper

    paper = result_to_paper(INSPIRE_RECORD, 0)
    assert paper.title == "Quantum Diffusion Models"
    assert paper.year == 2024
    assert paper.publication_date == "2024-06-01"
    assert paper.cited_by_count == 42, "native citation count"
    assert paper.citation_source == "INSPIRE-HEP"
    assert paper.doi == "10.1103/PhysRevD.110.1"
    assert paper.arxiv_id == "2401.01234"
    assert paper.pdf_url == "https://arxiv.org/pdf/2401.01234"
    assert paper.venue.name == "Phys. Rev. D"
    assert paper.venue.type == "journal"
    assert paper.subfield == "Phenomenology-HEP"
    assert paper.license == "CC-BY-4.0"
    assert paper.authors[0].orcid == "0000-0001-2345-6789"
    assert paper.authors[0].institutions == ["CERN"]
    assert paper.author_count == 2


def test_inspire_uses_a_pdf_document_when_there_is_no_arxiv_id():
    from app.inspire import result_to_paper

    record = dict(INSPIRE_RECORD)
    record.pop("arxiv_eprints")
    paper = result_to_paper(record, 0)
    assert paper.arxiv_id is None
    assert paper.pdf_url == "https://inspirehep.net/files/abc"
    assert paper.is_oa is True


def test_inspire_never_invents_a_pdf_or_citation():
    from app.inspire import result_to_paper

    record = dict(INSPIRE_RECORD)
    record.pop("arxiv_eprints")
    record.pop("documents")
    record.pop("citation_count")
    record.pop("license")
    paper = result_to_paper(record, 0)
    assert paper.pdf_url is None
    assert paper.cited_by_count is None
    assert paper.is_oa is None


def test_inspire_skips_malformed_records():
    from app.inspire import result_to_paper

    assert result_to_paper({}, 0) is None
    assert result_to_paper({"titles": []}, 0) is None
    assert result_to_paper("nope", 0) is None


async def _inspire_with_response(payload, monkeypatch, status=200):
    from app import inspire as inspire_mod

    class _Resp:
        status_code = status
        text = ""

        def json(self):
            return payload

    class _Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None):
            return _Resp()

    monkeypatch.setattr(inspire_mod.httpx, "AsyncClient", _Client)

    async def _no_throttle():
        return None

    monkeypatch.setattr(inspire_mod, "_throttle", _no_throttle)
    monkeypatch.setattr(inspire_mod.cache, "get", lambda key: None)
    return inspire_mod


async def test_inspire_empty_response(monkeypatch):
    mod = await _inspire_with_response({"hits": {"hits": [], "total": 0}}, monkeypatch)
    papers, total = await mod.search_inspire("nothing")
    assert papers == []
    assert total == 0


async def test_inspire_rate_limit_is_typed(monkeypatch):
    mod = await _inspire_with_response({}, monkeypatch, status=429)
    with pytest.raises(mod.InspireError) as excinfo:
        await mod.search_inspire("diffusion")
    assert excinfo.value.kind == "rate_limited"
    assert excinfo.value.status == 429


# --------------------------------------------------------------------------
# OpenAIRE
# --------------------------------------------------------------------------


def test_openaire_parses_a_record():
    from app.openaire import result_to_paper

    paper = result_to_paper(OPENAIRE_ENTRY, 0)
    assert paper.title == "A Diffusion Super-Resolution Method"
    assert "subtitle" not in paper.title
    assert paper.year == 2025
    assert paper.doi == "10.1016/j.neunet.2025.107435"
    assert paper.venue.name == "Neural Networks"
    assert paper.subfield == "Electrical Engineering", "FOS code stripped"
    assert paper.is_oa is True
    assert paper.authors[0].orcid == "0000-1"


def test_openaire_reads_urls_from_children():
    """Live records nest webresource under children[].result[].instance."""
    from app.openaire import result_to_paper

    paper = result_to_paper(OPENAIRE_ENTRY, 0)
    assert paper.pdf_url == "https://example.org/paper.pdf"
    assert paper.oa_landing_page == "https://example.org/landing"


def test_openaire_recovers_arxiv_from_a_datacite_doi():
    from app.openaire import result_to_paper

    entry = {"metadata": {"oaf:entity": {"oaf:result": {
        "title": [{"@classid": "main title", "$": "An arXiv paper"}],
        "pid": [{"@classid": "doi", "$": "10.48550/arxiv.2411.16792"}]}}}}
    paper = result_to_paper(entry, 0)
    assert paper.arxiv_id == "2411.16792"
    assert paper.oa_landing_page == "https://arxiv.org/abs/2411.16792"
    assert paper.pdf_url == "https://arxiv.org/pdf/2411.16792"
    assert paper.venue.type == "repository"


def test_openaire_does_not_mislabel_publisher_as_license():
    from app.openaire import result_to_paper

    entry = {"metadata": {"oaf:entity": {"oaf:result": {
        "title": [{"@classid": "main title", "$": "An arXiv paper"}],
        "publisher": {"$": "Example Publisher"},
        "pid": [{"@classid": "doi", "$": "10.48550/arxiv.2411.16792"}],
    }}}}
    paper = result_to_paper(entry, 0)
    assert paper.license is None
    assert paper.venue.publisher == "Example Publisher"


def test_openaire_graph_record_maps_the_current_api_shape():
    from app.openaire import result_to_paper

    record = {
        "id": "doi_dedup___::graph-paper",
        "type": "publication",
        "mainTitle": "A Graph API Paper",
        "descriptions": ["An abstract from the current Graph endpoint."],
        "publicationDate": "2025-04-02",
        "publisher": "Example Press",
        "pids": [
            {"scheme": "doi", "value": "10.1000/graph-paper"},
            {"scheme": "arxiv", "value": "arXiv:2501.00001"},
        ],
        "authors": [{
            "fullName": "Ada Lovelace",
            "pid": {"id": {"scheme": "orcid", "value": "0000-0001"}},
        }],
        "bestAccessRight": {"label": "OPEN"},
        "subjects": [{"subject": {"scheme": "FOS", "value": "0202 electrical engineering"}}],
        "container": {"name": "Journal of Graph Papers", "issnLinking": "1234-5678"},
        "instances": [{
            "type": "Article",
            "license": "CC BY 4.0",
            "urls": ["https://example.org/graph-paper.pdf"],
            "accessRight": {"openAccessRoute": "gold", "label": "OPEN"},
        }],
    }

    paper = result_to_paper(record, 0)
    assert paper.id == "openaire:doi_dedup___::graph-paper"
    assert paper.doi == "10.1000/graph-paper"
    assert paper.arxiv_id == "2501.00001"
    assert paper.pdf_url.endswith("graph-paper.pdf")
    assert paper.venue.name == "Journal of Graph Papers"
    assert paper.venue.publisher == "Example Press"
    assert paper.license == "CC BY 4.0"
    assert paper.subfield == "Electrical Engineering"
    assert paper.authors[0].orcid == "0000-0001"


def test_arxiv_doi_detection_is_narrow():
    from app.openaire import _arxiv_id_from_doi

    assert _arxiv_id_from_doi("10.48550/arxiv.2411.16792v2") == "2411.16792"
    assert _arxiv_id_from_doi("10.1016/j.neunet.2025.107435") is None
    assert _arxiv_id_from_doi(None) is None


def test_openaire_never_invents_citations():
    from app.openaire import result_to_paper

    assert result_to_paper(OPENAIRE_ENTRY, 0).cited_by_count is None


def test_openaire_handles_a_single_author_as_an_object():
    """OpenAIRE returns a bare dict, not a one-element list, when there is
    exactly one author. Slicing that dict raises KeyError and 500s the search."""
    from app.openaire import result_to_paper

    entry = {"metadata": {"oaf:entity": {"oaf:result": {
        "title": {"@classid": "main title", "$": "A Single Author Paper"},
        "creator": {"@rank": "1", "$": "Ada Lovelace"},
        "pid": {"@classid": "doi", "$": "10.1000/single"},
        "subject": {"@classid": "FOS", "$": "computer science"},
        "collectedfrom": {"@name": "HAL"},
    }}}}
    paper = result_to_paper(entry, 0)
    assert paper is not None
    assert paper.title == "A Single Author Paper"
    assert [a.name for a in paper.authors] == ["Ada Lovelace"]
    assert paper.doi == "10.1000/single"
    assert paper.subfield == "Computer Science"
    assert paper.venue.type == "repository"


def test_openaire_handles_a_single_url_as_an_object():
    from app.openaire import result_to_paper

    entry = {"metadata": {"oaf:entity": {"oaf:result": {
        "title": [{"@classid": "main title", "$": "One URL"}],
        "children": {"result": {"instance": {"webresource": {"url": {
            "$": "https://example.org/paper.pdf"}}}}},
    }}}}
    paper = result_to_paper(entry, 0)
    assert paper.pdf_url == "https://example.org/paper.pdf"


def test_openaire_skips_malformed():
    from app.openaire import result_to_paper

    assert result_to_paper({}, 0) is None
    assert result_to_paper({"metadata": {}}, 0) is None
    assert result_to_paper("nope", 0) is None


# --------------------------------------------------------------------------
# Crossref — citation counts from DOIs
# --------------------------------------------------------------------------


def test_crossref_doi_cleaning():
    from app.crossref import _clean_doi

    assert _clean_doi("https://doi.org/10.1234/ABC") == "10.1234/abc"
    assert _clean_doi("doi:10.1234/abc") == "10.1234/abc"
    assert _clean_doi("") is None
    assert _clean_doi(None) is None


def test_crossref_fills_gaps_only():
    """A real citation count must never be overwritten."""
    from app.crossref import apply_to_paper

    paper = _paper("A", cited_by_count=None)
    apply_to_paper(paper, {"cited_by_count": 42, "venue": None})
    assert paper.cited_by_count == 42
    assert paper.citation_source == "Crossref"

    existing = _paper("B", cited_by_count=7)
    apply_to_paper(existing, {"cited_by_count": 999, "venue": None})
    assert existing.cited_by_count == 7


def test_crossref_replaces_a_repository_venue():
    from app.crossref import apply_to_paper
    from app.models import VenueSignals

    paper = _paper("C", venue={"name": "arXiv (Cornell University)", "type": "repository"})
    apply_to_paper(paper, {"venue": VenueSignals(name="Nature", type="journal")})
    assert paper.venue.name == "Nature"


def test_crossref_title_matching_is_exact_only():
    from app.crossref import title_key

    assert title_key("Neighborhood Attention Transformer") == "neighborhood attention transformer"
    assert title_key("Neighbourhood  Attention-Transformer") != title_key(
        "Neighborhood Attention Transformer"
    )
    assert title_key("Café Society") == "cafe society"


async def test_crossref_title_lookup_fills_a_missing_doi_and_count(monkeypatch):
    from app import crossref as crossref_mod

    payload = {
        "message": {
            "items": [
                {
                    "title": ["Neighborhood Attention Transformer Multiple Instance Learning"],
                    "DOI": "10.9999/wrong",
                    "is-referenced-by-count": 999,
                },
                {
                    "title": ["Neighborhood Attention Transformer"],
                    "DOI": "10.1109/cvpr52729.2023.00599",
                    "is-referenced-by-count": 477,
                    "container-title": ["CVPR"],
                    "type": "proceedings-article",
                },
            ]
        }
    }

    class _Resp:
        status_code = 200

        def json(self):
            return payload

    class _Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None):
            return _Resp()

    async def _no_throttle():
        return None

    monkeypatch.setattr(crossref_mod.httpx, "AsyncClient", _Client)
    monkeypatch.setattr(crossref_mod, "_throttle", _no_throttle)
    monkeypatch.setattr(crossref_mod.cache, "get", lambda key: None)

    records = await crossref_mod.fetch_citations_by_title(
        ["Neighborhood Attention Transformer"]
    )
    record = records[crossref_mod.title_key("Neighborhood Attention Transformer")]
    assert record["doi"] == "10.1109/cvpr52729.2023.00599"
    assert record["cited_by_count"] == 477

    paper = _paper("title-match", title="Neighborhood Attention Transformer")
    crossref_mod.apply_to_paper(paper, record)
    assert paper.doi == "10.1109/cvpr52729.2023.00599"
    assert paper.cited_by_count == 477


async def test_the_enrichment_loop_actually_sets_the_retraction_flag(monkeypatch):
    """Regression: is_retracted was dead code in the running app.

    crossref.apply_to_paper sets the flag, but _enrich_papers inlined its own
    narrower copy of the citation and venue logic and never applied the
    retraction branch. So the flag stayed False forever and the retraction
    banner in PaperDetail could never fire from a real search.

    Verified live: Crossref's update-type:retraction filter returns 76,290
    results, so real retractions exist and are detectable.
    """
    from app import crossref as crossref_mod
    from app import main as main_mod
    from app.models import Paper

    async def _fake_fetch(dois, contact):
        return {
            "10.1234/retracted": {
                "cited_by_count": 3,
                "venue": None,
                "is_retracted": True,
            }
        }

    monkeypatch.setattr(crossref_mod, "fetch_citations_and_venues", _fake_fetch)

    papers = [Paper(id="openaire:x", doi="10.1234/retracted", title="Withdrawn")]
    citations_added, retractions_found = await main_mod._enrich_papers(papers)

    assert papers[0].is_retracted is True, "flag must survive the real code path"
    assert retractions_found == 1
    assert citations_added == 1, "the citation gap-fill must still work"
    assert papers[0].citation_source == "Crossref"


def test_the_paper_schema_has_no_phantom_impact_fields():
    """Guard: the UI once rendered an 'Impact' column from fields that
    do not exist on Paper.

    The paper table read paper.fwci and paper.citation_percentile, and
    GlanceCharts read venue.two_year_mean_citedness. All three came from
    OpenAlex. OpenAlex was removed when its keyless pool ended, so every one
    of those reads was undefined and the column rendered a permanent em-dash
    that looked like a measured zero.

    This test is the tripwire: if anyone re-adds one of these names, it fails
    and the frontend is forced to catch up in the same change.
    """
    from app.models import Paper, VenueSignals

    phantom = {
        "fwci", "citation_percentile", "two_year_mean_citedness",
        "h_index", "listed_in", "impact_factor", "sjr", "quartile",
    }
    assert not (phantom & set(Paper.model_fields)), (
        f"Paper gained OpenAlex-only fields again: {phantom & set(Paper.model_fields)}"
    )
    assert not (phantom & set(VenueSignals.model_fields)), (
        f"VenueSignals gained OpenAlex-only fields again: {phantom & set(VenueSignals.model_fields)}"
    )


# --------------------------------------------------------------------------
# Semantic Scholar — the arXiv citation gap
# --------------------------------------------------------------------------


def test_s2_fills_citations_and_pdfs_for_arxiv():
    from app.s2 import apply_to_paper

    paper = _paper("X", source="arxiv", arxiv_id="2411.16792", venue={
        "name": "arXiv (Cornell University)", "type": "repository"})
    changed = apply_to_paper(paper, {
        "title": "From Diffusion to Resolution",
        "citationCount": 1,
        "openAccessPdf": {"url": "http://arxiv.org/pdf/2411.16792"},
        "venue": "arXiv.org",
    })
    assert changed is True
    assert paper.cited_by_count == 1
    assert paper.citation_source == "Semantic Scholar"
    assert paper.pdf_url == "http://arxiv.org/pdf/2411.16792"


def test_s2_adopts_a_real_journal_over_arxiv():
    from app.s2 import apply_to_paper

    paper = _paper("Y", source="arxiv", venue={
        "name": "arXiv (Cornell University)", "type": "repository"})
    apply_to_paper(paper, {"venue": "Science of Computer Programming"})
    assert paper.venue.name == "Science of Computer Programming"
    assert paper.venue.type == "journal"


def test_s2_never_overwrites_an_existing_count():
    from app.s2 import apply_to_paper

    paper = _paper("Z", source="arxiv", cited_by_count=500)
    apply_to_paper(paper, {"citationCount": 1})
    assert paper.cited_by_count == 500


def test_s2_ignores_a_missing_or_empty_record():
    from app.s2 import apply_to_paper

    paper = _paper("W", source="arxiv", cited_by_count=3)
    assert apply_to_paper(paper, {}) is False
    assert paper.cited_by_count == 3


@pytest.mark.asyncio
async def test_s2_never_raises_when_the_pool_is_dry(monkeypatch):
    """Semantic Scholar 429s constantly without a key. That must be a no-op."""
    from app import s2

    async def rate_limited(clean_id):
        return None

    monkeypatch.setattr(s2, "_fetch_uncached", rate_limited)
    assert await s2.fetch_by_arxiv_id("2411.16792") is None


@pytest.mark.asyncio
async def test_s2_negative_results_are_cached(monkeypatch):
    from app import s2

    calls = 0

    async def missing(clean_id):
        nonlocal calls
        calls += 1
        return None

    monkeypatch.setattr(s2, "_fetch_uncached", missing)
    assert await s2.fetch_by_arxiv_id("2411.16792") is None
    assert await s2.fetch_by_arxiv_id("2411.16792") is None
    assert calls == 1


@pytest.mark.asyncio
async def test_s2_expired_negative_records_can_retry(monkeypatch):
    from app import s2

    calls = 0

    async def missing(clean_id):
        nonlocal calls
        calls += 1
        return None

    monkeypatch.setattr(s2, "_fetch_uncached", missing)
    assert await s2.fetch_by_arxiv_id("2411.16792") is None
    monkeypatch.setattr(s2.cache, "get", lambda key: None)
    monkeypatch.setattr(s2.cache, "get_stale", lambda key: (s2._NEGATIVE, 999))
    assert await s2.fetch_by_arxiv_id("2411.16792") is None
    assert calls == 2


def test_s2_enrichment_is_capped_per_search():
    """25 arXiv papers must not become 25 sequential lookups."""
    from app.s2 import MAX_PAPERS_PER_SEARCH, enrich_arxiv_papers

    assert 1 <= MAX_PAPERS_PER_SEARCH <= 12
    assert inspect.iscoroutinefunction(enrich_arxiv_papers)


async def test_s2_enriches_an_arxiv_id_from_another_source(monkeypatch):
    """OpenAIRE/HAL/INSPIRE rows often carry an arXiv ID; do not skip them."""
    from app import s2

    seen = []

    async def fake_fetch(arxiv_id):
        seen.append(arxiv_id)
        return {"citationCount": 9}

    monkeypatch.setattr(s2, "fetch_by_arxiv_id", fake_fetch)
    paper = _paper("merged", source="openaire", arxiv_id="2401.01234")

    resolved = await s2.enrich_arxiv_papers([paper])
    assert resolved == 1
    assert paper.cited_by_count == 9
    assert seen == ["2401.01234"]


# --------------------------------------------------------------------------
# Cache
# --------------------------------------------------------------------------


def test_cache_roundtrip():
    from app import cache

    key = cache.make_key("hal:query", {"q": "x"})
    cache.set(key, {"results": [1, 2]}, ttl=cache.WORKS_TTL, namespace="hal:query")
    hit = cache.get(key)
    assert hit is not None
    assert hit[0] == {"results": [1, 2]}


def test_cache_pruning_does_not_reenter_its_lock(monkeypatch):
    from app import cache

    monkeypatch.setattr(cache, "_PRUNE_EVERY", 1)
    cache.set("prune-lock", {"ok": True})
    assert cache.get("prune-lock")[0] == {"ok": True}


def test_cache_expires_but_stale_reads_survive():
    from app import cache

    key = cache.make_key("t", {})
    cache.set(key, {"a": 1}, ttl=-1)
    assert cache.get(key) is None
    assert cache.get_stale(key) is not None


def test_cache_keys_are_order_independent():
    from app import cache

    assert cache.make_key("n", {"a": 1, "b": 2}) == cache.make_key("n", {"b": 2, "a": 1})
    assert cache.make_key("n", {"a": 1}) != cache.make_key("other", {"a": 1})


def test_corrupt_cache_entry_does_not_crash():
    from app import cache

    cache.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (cache.CACHE_DIR / "broken.json").write_text("{not json", encoding="utf-8")
    assert cache.get("broken") is None
    assert cache.get_stale("broken") is None


# --------------------------------------------------------------------------
# Insight computation
# --------------------------------------------------------------------------


def test_glance_on_empty_set():
    from app.insights import compute_glance

    glance = compute_glance([])
    assert glance.paper_count == 0
    assert glance.clusters == []


def test_glance_clusters_and_totals():
    from app.insights import compute_glance

    papers = [
        _paper("A", subfield="Vision", year=2020, cited_by_count=100),
        _paper("B", subfield="Vision", year=2022, cited_by_count=50),
        _paper("C", subfield="NLP", year=2021, cited_by_count=10),
        _paper("D", cited_by_count=1),
    ]
    glance = compute_glance(papers)
    assert glance.paper_count == 4
    assert glance.total_citations == 161
    assert glance.unclassified_count == 1
    assert [c.name for c in glance.clusters] == ["Vision", "NLP"]
    assert glance.top_cited.id == "rec:A"


def test_glance_reports_citation_coverage():
    """A set with no citation data must not claim a most-cited paper."""
    from app.insights import compute_glance

    glance = compute_glance([
        _paper("A", cited_by_count=None, year=2024),
        _paper("B", cited_by_count=None, year=2023),
    ])
    assert glance.papers_with_citations == 0
    assert glance.top_cited is None
    assert glance.total_citations == 0
    assert glance.median_citations is None


def test_glance_median():
    from app.insights import compute_glance

    papers = [_paper(str(i), cited_by_count=i) for i in (1, 2, 100)]
    assert compute_glance(papers).median_citations == 2


# --------------------------------------------------------------------------
# No fabricated data, anywhere
# --------------------------------------------------------------------------


def test_absent_values_serialise_as_null():
    paper = _paper("Q")
    dumped = paper.model_dump()
    assert dumped["abstract"] is None
    assert dumped["cited_by_count"] is None
    assert dumped["subfield"] is None
    assert "Unknown" not in str(dumped)
    assert "Standard reconstruction" not in str(dumped)


def test_venue_signals_have_no_quartile_field():
    """A Q1 badge must be impossible to construct, not merely unused."""
    from app.models import VenueSignals

    fields = set(VenueSignals.model_fields)
    for banned in ("quartile", "q1", "impact_factor", "sjr", "h_index",
                   "two_year_mean_citedness", "listed_in"):
        assert banned not in fields, f"{banned} must not exist on VenueSignals"


def test_paper_clean_jats_markup():
    from app.models import Paper

    raw_abstract = "<jats:title>Abstract</jats:title><jats:p>Diffusion models &amp; materials science.</jats:p>"
    paper = Paper(id="test:1", title="<i>Title</i> &amp; Subtitle", abstract=raw_abstract)
    assert paper.title == "Title & Subtitle"
    assert paper.abstract == "Diffusion models & materials science."
    assert "<jats" not in paper.abstract
    assert "&amp;" not in paper.abstract


# --------------------------------------------------------------------------
# Storage
# --------------------------------------------------------------------------


def test_set_roundtrip():
    from app import store

    saved = store.save_set("My set", "diffusion", [{"id": "rec:1", "title": "A"}])
    assert len(saved.papers) == 1
    assert store.get_set(saved.id).name == "My set"
    assert len(store.list_sets()) == 1
    assert store.delete_set(saved.id) is True
    assert store.get_set(saved.id) is None


def test_set_dedupes_on_id():
    from app import store

    saved = store.save_set("Dupes", None, [
        {"id": "rec:1", "title": "A"},
        {"id": "rec:1", "title": "A again"},
        {"id": "rec:2", "title": "B"},
    ])
    assert len(saved.papers) == 2


def test_corrupt_store_is_preserved_not_fatal():
    from app import store

    store.DATA_DIR.mkdir(parents=True, exist_ok=True)
    store.SETS_FILE.write_text("{not json", encoding="utf-8")
    assert store.list_sets() == []


def test_set_rename_and_summary_fields():
    from app import store

    saved = store.save_set("Name", None, [
        {"id": "rec:1", "title": "A", "year": 2020, "subfield": "Vision"},
        {"id": "rec:2", "title": "B", "year": 2024, "subfield": "NLP"},
    ])
    summary = store.list_sets()[0]
    assert summary.paper_count == 2
    assert summary.year_min == 2020 and summary.year_max == 2024
    assert summary.clusters == 2
    assert store.update_set(saved.id, "Renamed").name == "Renamed"


# --------------------------------------------------------------------------
# Export
# --------------------------------------------------------------------------


def test_bibtex_escapes_special_characters():
    from app.export import to_bibtex

    paper = _paper("X", title="A & B: 100% of C_d", year=2023)
    out = to_bibtex([paper])
    assert r"\&" in out and r"\%" in out and r"\_" in out
    assert "100% of" not in out


def test_bibtex_entry_type_follows_the_venue():
    from app.export import to_bibtex

    conference = _paper("Y", title="Conf Paper",
                        venue={"name": "CVPR", "type": "conference"},
                        authors=[{"name": "Ada Lovelace"}])
    out = to_bibtex([conference])
    assert out.startswith("@inproceedings")
    assert "booktitle" in out

    journal = _paper("Z", title="Journal Paper",
                     venue={"name": "TPAMI", "type": "journal"})
    assert to_bibtex([journal]).startswith("@article")


def test_ris_has_the_required_fields():
    from app.export import to_ris

    paper = _paper("Z", title="T", year=2021, doi="10.1/x", authors=[{"name": "A B"}])
    out = to_ris([paper])
    assert "TY  - JOUR" in out and "AU  - A B" in out and "DO  - 10.1/x" in out
    assert out.count("ER  - ") == 1


def test_csv_has_a_header_and_one_row_per_paper():
    from app.export import CSV_COLUMNS, to_csv

    rows = to_csv([_paper("A", title="T", year=2020, cited_by_count=7)]).strip().split("\n")
    assert rows[0].split(",") == CSV_COLUMNS
    assert len(rows) == 2


def test_export_of_an_empty_set_is_still_valid():
    from app.export import to_bibtex, to_csv, to_ris

    assert to_bibtex([]).strip() == ""
    assert to_ris([]).strip() == ""
    assert to_csv([]).strip().startswith("title,")


# --------------------------------------------------------------------------
# API surface
# --------------------------------------------------------------------------


def test_health_declares_a_keyless_product():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        body = client.get("/api/health").json()

    assert body["status"] == "ok"
    assert "none" in body["cost"].lower()
    names = {s["id"] for s in body["sources"]}
    assert names == {
        "openaire", "openreview", "hal", "arxiv", "inspire", "epmc", "doaj"
    }
    assert all(not s.get("metered", False) for s in body["sources"])


def test_no_metered_or_account_gated_provider_remains():
    """OpenAlex is removed. Nothing may reintroduce a paid provider by accident.

    Semantic Scholar appears in the helper list and is keyless, so only the
    metered provider name is banned here.
    """
    import json

    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        body = client.get("/api/health").json()

    assert "openalex" not in json.dumps(body).lower()
    assert "openalex" not in json.dumps(FREE_CHAIN).lower()
    for entry in body["sources"]:
        assert entry.get("metered", False) is False, f"{entry['id']} must not be metered"


def test_search_rejects_an_inverted_year_range():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        response = client.get("/api/search",
                              params={"topic": "diffusion", "min_year": 2024, "max_year": 2020})
    assert response.status_code == 400


def test_search_rejects_an_unknown_source():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        response = client.get("/api/search", params={"topic": "diffusion", "source": "nope"})
    assert response.status_code == 422


def test_search_rejects_a_short_topic():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        response = client.get("/api/search", params={"topic": "a"})
    assert response.status_code == 422


async def test_concurrent_page_requests_share_one_search():
    """A click that races the prefetch must not fan out to seven sources twice."""
    from app import main as main_mod

    calls = 0
    sentinel = object()

    async def factory():
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.01)
        return sentinel

    results = await asyncio.gather(
        main_mod._run_shared_search("test:shared-search", factory),
        main_mod._run_shared_search("test:shared-search", factory),
    )
    assert results == [sentinel, sentinel]
    assert calls == 1


async def test_prefetch_fetches_exactly_the_next_page(monkeypatch):
    from app import main as main_mod
    from app.models import SearchMeta, SearchResponse

    monkeypatch.setattr(main_mod, "PREFETCH_ENABLED", True)
    calls: list[int] = []

    async def fake_impl(**kwargs):
        calls.append(kwargs["page"])
        return SearchResponse(
            papers=[],
            meta=SearchMeta(
                topic="x", returned=0, page=kwargs["page"],
                per_page=kwargs["per_page"], sort=kwargs["sort"],
            ),
        )

    monkeypatch.setattr(main_mod, "_search_page_impl", fake_impl)
    response = SearchResponse(
        papers=[_paper("first")],
        meta=SearchMeta(
            topic="x", total_available=100, returned=1,
            page=1, per_page=1, sort="relevance",
        ),
    )

    main_mod._schedule_prefetch(
        response=response, topic="x", min_year=None, max_year=None,
        sort="relevance", per_page=1, page=1, oa_only=True,
        pdf_only=False, work_type="any", source="all",
    )
    tasks = list(main_mod._prefetch_tasks)
    assert tasks, "a next page should have been scheduled"
    await asyncio.gather(*tasks)
    assert calls == [2], "only page 2, never a deep chain"


def test_the_chain_has_no_metered_member():
    from app.main import FREE_CHAIN

    assert FREE_CHAIN == [
        "openaire", "openreview", "hal", "arxiv", "inspire", "epmc", "doaj"
    ]
    assert len(set(FREE_CHAIN)) == len(FREE_CHAIN), "no duplicates"
    for name in FREE_CHAIN:
        assert name in {
            "openaire", "openreview", "hal", "arxiv", "inspire", "epmc", "doaj"
        }


def _mock_sources(monkeypatch, **per_source):
    """Replace every source in the chain with the given coroutine function.

    Unlisted sources return nothing. Required for any default-mode test: the
    chain queries all seven concurrently, so an unmocked source would make a
    real network call.
    """
    from app import main as main_mod

    modules = {
        "openaire": (main_mod.openaire_mod, "search_openaire"),
        "openreview": (main_mod.openreview_mod, "search_openreview"),
        "hal": (main_mod.hal_mod, "search_hal"),
        "arxiv": (main_mod.arxiv_mod, "search_arxiv"),
        "inspire": (main_mod.inspire_mod, "search_inspire"),
        "epmc": (main_mod.epmc_mod, "search_epmc"),
        "doaj": (main_mod.doaj_mod, "search_doaj"),
    }

    async def empty(*args, **kwargs):
        return ([], 0)

    def wrap(fn):
        async def runner(topic, **kw):
            return await fn(topic, **kw)
        return runner

    for name, (module, attr) in modules.items():
        fn = per_source.get(name, empty)
        monkeypatch.setattr(module, attr, wrap(fn))

    # These API-surface tests are about dispatch, merging and dedupe. Keep the
    # citation enrichment offline too; otherwise a missing count triggers a
    # real Crossref title search and the unit suite stops being offline.
    async def no_citations(*args, **kwargs):
        return {}

    async def no_s2(*args, **kwargs):
        return 0

    monkeypatch.setattr(main_mod.crossref_mod, "fetch_citations_and_venues", no_citations)
    monkeypatch.setattr(main_mod.crossref_mod, "fetch_citations_by_title", no_citations)
    monkeypatch.setattr(main_mod, "enrich_arxiv_papers", no_s2)


def test_all_sources_are_queried(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.models import Paper

    called: list[str] = []

    async def openaire(topic, **kw):
        called.append("openaire")
        return ([Paper(id="openaire:1", source="openaire", title="Broad hit",
                       year=2024, doi="10.1/a", is_oa=True)], 100)

    async def hal(topic, **kw):
        called.append("hal")
        return ([Paper(id="hal:1", source="hal", title="PDF hit",
                       year=2024, is_oa=True,
                       pdf_url="https://hal.science/x/document")], 50)

    _mock_sources(monkeypatch, openaire=openaire, hal=hal)

    with TestClient(app) as client:
        body = client.get("/api/search", params={"topic": "test topic"}).json()

    assert set(called) == {"openaire", "hal"}
    titles = [p["title"] for p in body["papers"]]
    assert "Broad hit" in titles and "PDF hit" in titles
    assert body["meta"]["source"] == "openaire+hal"
    assert body["meta"]["total_available"] == 2


def test_snapshot_deduplicates_across_source_pages(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.models import Paper

    first = Paper(
        id="openaire:first", source="openaire", title="Shared paper",
        year=2024, doi="10.1/shared-page", is_oa=True,
    )
    second = Paper(
        id="openaire:second", source="openaire", title="Second paper",
        year=2024, doi="10.1/second-page", is_oa=True,
    )
    duplicate = Paper(
        id="arxiv:shared", source="arxiv", title="Shared paper",
        year=2024, doi="10.1/shared-page", is_oa=True,
        pdf_url="https://arxiv.org/pdf/shared",
    )

    async def openaire(topic, **kwargs):
        return ([first] if kwargs["page"] == 1 else [second], 100)

    async def arxiv(topic, **kwargs):
        return ([] if kwargs["page"] == 1 else [duplicate], 100)

    _mock_sources(monkeypatch, openaire=openaire, arxiv=arxiv)

    with TestClient(app) as client:
        page_one = client.get(
            "/api/search", params={"topic": "test topic", "per_page": 1}
        ).json()
        page_two = client.get(
            "/api/search", params={"topic": "test topic", "per_page": 1, "page": 2}
        ).json()

    assert [paper["title"] for paper in page_one["papers"]] == ["Shared paper"]
    assert [paper["title"] for paper in page_two["papers"]] == ["Second paper"]
    assert page_one["papers"][0]["id"] != page_two["papers"][0]["id"]


def test_snapshot_does_not_fetch_pages_after_a_source_is_exhausted(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.models import Paper

    calls: list[tuple[str, int]] = []

    async def openaire(topic, **kwargs):
        calls.append(("openaire", kwargs["page"]))
        return ([Paper(
            id="openaire:only", source="openaire", title="Only paper",
            year=2024, is_oa=True,
        )], 1)

    async def hal(topic, **kwargs):
        calls.append(("hal", kwargs["page"]))
        title = "First HAL paper" if kwargs["page"] == 1 else "Second HAL paper"
        return ([Paper(
            id=f"hal:{kwargs['page']}", source="hal", title=title,
            year=2024, is_oa=True,
        )], 100)

    _mock_sources(monkeypatch, openaire=openaire, hal=hal)

    with TestClient(app) as client:
        response = client.get(
            "/api/search", params={"topic": "test topic", "per_page": 1, "page": 3}
        )

    assert response.status_code == 200
    assert ("openaire", 1) in calls
    assert ("openaire", 2) not in calls
    assert ("hal", 1) in calls and ("hal", 2) in calls


def test_search_filters_unknown_oa_and_year_values(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.models import Paper

    async def hal(topic, **kwargs):
        return ([
            Paper(id="hal:known", source="hal", title="Known", year=2024, is_oa=True),
            Paper(id="hal:unknown", source="hal", title="Unknown", year=2024),
            Paper(id="hal:old", source="hal", title="Old", year=2020, is_oa=True),
        ], 3)

    _mock_sources(monkeypatch, hal=hal)

    with TestClient(app) as client:
        response = client.get(
            "/api/search",
            params={"topic": "test topic", "source": "hal", "min_year": 2024},
        )

    assert response.status_code == 200
    body = response.json()
    assert [paper["title"] for paper in body["papers"]] == ["Known"]
    assert body["meta"]["total_available"] == 1


def test_merged_results_are_deduplicated(monkeypatch):
    """The same preprint arrives from two sources. One row, best PDF wins."""
    from fastapi.testclient import TestClient

    from app.main import app
    from app.models import Paper

    async def openaire(topic, **kw):
        return ([Paper(id="openaire:1", source="openaire",
                       title="Attention Is All You Need", year=2020,
                       doi="10.1/attn", is_oa=True)], 1)

    async def arxiv(topic, **kw):
        return ([Paper(id="arxiv:1", source="arxiv",
                       title="Attention is all   you need", year=2020,
                       is_oa=True, pdf_url="https://arxiv.org/pdf/1")], 1)

    _mock_sources(monkeypatch, openaire=openaire, arxiv=arxiv)

    with TestClient(app) as client:
        body = client.get("/api/search", params={"topic": "test topic"}).json()

    assert len(body["papers"]) == 1, "same DOI must collapse to one row"
    assert body["papers"][0]["pdf_url"] == "https://arxiv.org/pdf/1", "PDF is kept"


def test_a_duplicate_may_upgrade_a_missing_pdf(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.models import Paper

    async def openaire(topic, **kw):
        return ([Paper(id="openaire:1", source="openaire", title="Shared",
                       doi="10.1/shared", is_oa=True)], 1)

    async def arxiv(topic, **kw):
        return ([Paper(id="arxiv:1", source="arxiv", title="Shared",
                       doi="10.1/shared", is_oa=True,
                       pdf_url="https://arxiv.org/pdf/9")], 1)

    _mock_sources(monkeypatch, openaire=openaire, arxiv=arxiv)

    with TestClient(app) as client:
        body = client.get("/api/search", params={"topic": "test topic"}).json()

    assert len(body["papers"]) == 1
    assert body["papers"][0]["pdf_url"] == "https://arxiv.org/pdf/9"


def test_a_failing_source_does_not_sink_the_search(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.models import Paper
    from app.openaire import OpenaireError

    async def dead(*a, **kw):
        raise OpenaireError("network", "down", status=502)

    async def hal(topic, **kw):
        return ([Paper(id="hal:1", source="hal", title="Survivor", year=2024,
                       is_oa=True)], 1)

    _mock_sources(monkeypatch, openaire=dead, hal=hal)

    with TestClient(app) as client:
        response = client.get("/api/search", params={"topic": "test topic"})

    assert response.status_code == 200
    body = response.json()
    assert [p["title"] for p in body["papers"]] == ["Survivor"]
    assert "openaire: network" in body["meta"]["fallback_reason"]


def test_an_untyped_source_exception_does_not_sink_the_search(monkeypatch):
    """Regression: only typed source errors were caught.

    run() caught asyncio.TimeoutError and the declared source errors.
    Anything else an adapter raised -- a JSONDecodeError on a truncated body,
    an AttributeError on a field an upstream quietly renamed, an IndexError in
    a parser -- escaped run(), escaped asyncio.gather, and surfaced as an
    opaque HTTP 500 that lost the other four sources' results too.

    The sibling test above uses a *typed* OpenaireError, so it passed while
    this hole was wide open. Real upstreams raise untyped exceptions; that is
    the whole reason the typed errors exist, not a replacement for them.
    """
    from fastapi.testclient import TestClient

    from app.main import app
    from app.models import Paper

    async def explodes(*a, **kw):
        # What an adapter really does when a field moves upstream.
        raise AttributeError("'dict' object has no attribute 'metadata'")

    async def hal(topic, **kw):
        return ([Paper(id="hal:1", source="hal", title="Survivor", year=2024,
                       is_oa=True)], 1)

    _mock_sources(monkeypatch, openaire=explodes, hal=hal)

    with TestClient(app) as client:
        response = client.get("/api/search", params={"topic": "test topic"})

    assert response.status_code == 200, "one adapter bug must not 500 the search"
    body = response.json()
    assert [p["title"] for p in body["papers"]] == ["Survivor"]
    # Still reported, not silently swallowed.
    assert "openaire: AttributeError" in body["meta"]["fallback_reason"]


def test_a_pinned_source_with_an_untyped_error_reports_502_not_500(monkeypatch):
    """A pinned source must fail loudly, but with a status the client can read.

    Pinning a source is a request to report that source's failure honestly
    rather than quietly substituting another one, so this raises -- but as a
    clean 502 naming the cause, not as an unhandled 500 with a traceback.
    """
    from fastapi.testclient import TestClient

    from app.main import app

    async def explodes(*a, **kw):
        raise AttributeError("'NoneType' object has no attribute 'get'")

    _mock_sources(monkeypatch, openaire=explodes)

    with TestClient(app) as client:
        response = client.get(
            "/api/search", params={"topic": "test topic", "source": "openaire"}
        )

    assert response.status_code == 502
    assert "could not read" in response.json()["detail"]
    assert "AttributeError" in response.json()["detail"]


def test_dedupe_keys_prefer_doi_then_title():
    from app.main import _identity_keys

    with_doi = _paper("A", doi="https://doi.org/10.1/ABC", title="T")
    keys = _identity_keys(with_doi)
    assert "doi:10.1/abc" in keys
    assert "title:t" in keys, "title is always a fallback key"

    by_title_a = _paper("A", title="Attention Is All You Need")
    by_title_b = _paper("B", title="attention  is all   you need")
    assert _identity_keys(by_title_a) & _identity_keys(by_title_b)

    assert _identity_keys(_paper("C", title="")) == {"id:rec:C"}


def test_a_doi_record_matches_a_doi_less_one_by_title():
    """The common case: OpenAIRE has the DOI, arXiv does not. One row."""
    from app.main import _identity_keys

    with_doi = _paper("A", doi="10.1/x", title="Shared Title Here")
    without_doi = _paper("B", title="Shared title here")
    assert _identity_keys(with_doi) & _identity_keys(without_doi)


def test_same_title_is_not_enough_when_records_disagree():
    """A blog post and a paper can share a title without being the same work."""
    from app.main import _can_merge

    legal_blog = _paper(
        "blog",
        title="Attention Is All You Need",
        year=2023,
        doi="10.17176/20230414-190229-0",
        authors=[{"name": "Krönke, Christoph"}],
    )
    canonical = _paper(
        "paper",
        title="Attention Is All You Need",
        year=2017,
        arxiv_id="1706.03762",
        authors=[
            {"name": "Vaswani, Ashish"},
            {"name": "Shazeer, Noam"},
        ],
    )
    assert not _can_merge(legal_blog, canonical)
    assert not _can_merge(canonical, legal_blog)


def test_conflicting_dois_are_never_merged():
    from app.main import _can_merge

    a = _paper("a", title="Same Title", doi="10.1/a", year=2020)
    b = _paper("b", title="Same Title", doi="10.1/b", year=2020)
    assert not _can_merge(a, b)


def test_a_doi_less_preprint_still_merges_with_its_published_copy():
    from app.main import _can_merge

    preprint = _paper(
        "preprint", title="Shared Title", year=2019,
        authors=[{"name": "Ada Lovelace"}],
    )
    published = _paper(
        "published", title="Shared title", year=2020, doi="10.1/published",
        authors=[{"name": "Lovelace, Ada"}],
    )
    assert _can_merge(preprint, published)


def test_exact_title_matches_beat_source_interleaving():
    """INSPIRE's fifth-ranked hit must not be buried by source round-robin."""
    from app.main import _order_papers

    papers = [
        _paper("open1", source="openaire", title="Broad hit"),
        _paper("open2", source="openaire", title="Attention Is All You Need",
               year=2023, doi="10.17176/20230414-190229-0"),
        *[
            _paper(f"insp{i}", source="inspire", title=f"Other attention hit {i}")
            for i in range(1, 5)
        ],
        _paper(
            "canonical", source="inspire", title="Attention Is All You Need",
            year=2017, arxiv_id="1706.03762", cited_by_count=662,
            authors=[
                {"name": "Vaswani, Ashish"},
                {"name": "Shazeer, Noam"},
            ],
        ),
    ]

    ordered = _order_papers(papers, "relevance", "Attention Is All You Need")
    assert [p.id for p in ordered[:2]] == ["rec:canonical", "rec:open2"]


def test_false_title_merge_keeps_both_papers(monkeypatch):
    """The real Google Brain record survives an unrelated same-title record."""
    from fastapi.testclient import TestClient

    from app.main import app
    from app.models import Paper

    async def openaire(topic, **kw):
        return ([Paper(
            id="openaire:blog", source="openaire",
            title="Attention Is All You Need", year=2023,
            doi="10.17176/20230414-190229-0",
            is_oa=True,
            authors=[{"name": "Krönke, Christoph"}],
        )], 1)

    async def inspire(topic, **kw):
        return ([Paper(
            id="inspire:paper", source="inspire",
            title="Attention Is All You Need", year=2017,
            arxiv_id="1706.03762", cited_by_count=662,
            is_oa=True,
            citation_source="INSPIRE-HEP",
            authors=[
                {"name": "Vaswani, Ashish"},
                {"name": "Shazeer, Noam"},
            ],
        )], 1)

    _mock_sources(monkeypatch, openaire=openaire, inspire=inspire)

    with TestClient(app) as client:
        body = client.get(
            "/api/search",
            params={"topic": "Attention Is All You Need"},
        ).json()

    assert len(body["papers"]) == 2
    first = body["papers"][0]
    assert first["id"] == "inspire:paper"
    assert first["arxiv_id"] == "1706.03762"
    assert first["cited_by_count"] == 662
    blog = next(p for p in body["papers"] if p["id"] == "openaire:blog")
    assert blog["arxiv_id"] is None
    assert blog["cited_by_count"] is None


def test_relevance_order_interleaves_sources():
    """A broad first source must not hide every specialist source on page one."""
    from app.main import _interleave_by_source

    papers = [
        _paper("a1", source="openaire"),
        _paper("a2", source="openaire"),
        _paper("b1", source="openreview"),
        _paper("c1", source="inspire"),
    ]
    assert [p.id for p in _interleave_by_source(papers)] == [
        "rec:a1", "rec:b1", "rec:c1", "rec:a2"
    ]


def test_citation_order_is_global_and_keeps_unknown_counts_last():
    from app.main import _order_papers

    papers = [
        _paper("unknown", cited_by_count=None),
        _paper("five", cited_by_count=5),
        _paper("zero", cited_by_count=0),
        _paper("nine", cited_by_count=9),
    ]
    assert [p.id for p in _order_papers(papers, "citations")] == [
        "rec:nine", "rec:five", "rec:zero", "rec:unknown"
    ]


def test_the_chain_is_time_bounded(monkeypatch):
    """A hung upstream must not hang the search."""
    import asyncio

    from fastapi.testclient import TestClient

    from app import main as main_mod
    from app.main import app
    from app.openaire import OpenaireError

    monkeypatch.setattr(main_mod, "SOURCE_DEADLINES",
                        {k: 0.2 for k in main_mod.FREE_CHAIN})

    async def dry(*a, **kw):
        raise OpenaireError("network", "down", status=502)

    async def hangs(*a, **kw):
        await asyncio.sleep(120)
        return ([], 0)

    for module, attr in (
        (main_mod.openaire_mod, "search_openaire"),
        (main_mod.openreview_mod, "search_openreview"),
        (main_mod.hal_mod, "search_hal"),
        (main_mod.arxiv_mod, "search_arxiv"),
        (main_mod.inspire_mod, "search_inspire"),
        (main_mod.epmc_mod, "search_epmc"),
        (main_mod.doaj_mod, "search_doaj"),
    ):
        monkeypatch.setattr(module, attr, hangs)

    with TestClient(app) as client:
        response = client.get("/api/search", params={"topic": "test topic"})

    assert response.status_code == 200
    assert "timed out" in (response.json()["meta"]["fallback_reason"] or "")
    assert dry


def test_an_explicit_source_surfaces_its_own_failure(monkeypatch):
    from fastapi.testclient import TestClient

    from app import main as main_mod
    from app.main import app
    from app.hal import HalError

    async def down(*a, **kw):
        raise HalError("network", "HAL unreachable", status=502)

    monkeypatch.setattr(main_mod.hal_mod, "search_hal", down)

    with TestClient(app) as client:
        response = client.get("/api/search", params={"topic": "test topic", "source": "hal"})

    assert response.status_code == 502
    assert response.json()["error"]["kind"] == "network"


def test_pdf_only_filter_runs_after_enrichment(monkeypatch):
    """A PDF discovered by Semantic Scholar must still be able to satisfy it."""
    from fastapi.testclient import TestClient

    from app import main as main_mod
    from app.main import app
    from app.models import Paper

    async def ok_hal(topic, **kwargs):
        return ([
            Paper(id="hal:1", source="hal", title="With PDF", year=2024,
                  is_oa=True, pdf_url="https://hal.science/x/document"),
            Paper(id="hal:2", source="hal", title="No PDF", year=2024,
                  is_oa=True),
        ], 2)

    monkeypatch.setattr(main_mod.hal_mod, "search_hal", ok_hal)

    async def enrich(papers, limit=None):
        return (0, 0)

    monkeypatch.setattr(main_mod, "_enrich_papers", enrich)

    with TestClient(app) as client:
        response = client.get("/api/search",
                              params={"topic": "test topic", "source": "hal", "pdf_only": "true"})

    assert response.status_code == 200
    titles = [p["title"] for p in response.json()["papers"]]
    assert titles == ["With PDF"]


def test_glance_endpoint_computes_for_an_arbitrary_set():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        response = client.post("/api/glance", json={"papers": [
            {"id": "rec:1", "title": "A", "year": 2024, "cited_by_count": 3,
             "subfield": "Vision"},
            {"id": "rec:2", "title": "B", "year": 2022, "cited_by_count": 9,
             "subfield": "Vision"},
        ]})

    assert response.status_code == 200
    body = response.json()
    assert body["paper_count"] == 2
    assert body["total_citations"] == 12
    assert body["clusters"][0]["count"] == 2


def test_saved_set_endpoints_round_trip():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        created = client.post("/api/sets", json={
            "name": "Temp", "query": "x",
            "papers": [{"id": "rec:1", "title": "A", "year": 2024}]})
        assert created.status_code == 201
        set_id = created.json()["id"]

        assert client.get(f"/api/sets/{set_id}").json()["papers"][0]["title"] == "A"
        assert any(s["id"] == set_id for s in client.get("/api/sets").json()["sets"])
        assert client.patch(f"/api/sets/{set_id}", json={"name": "Renamed"}).json()["name"] == "Renamed"

        for fmt, needle in (("bibtex", "@"), ("ris", "TY  -"),
                            ("csv", "title,"), ("md", "#")):
            response = client.get(f"/api/sets/{set_id}/export", params={"format": fmt})
            assert response.status_code == 200, fmt
            assert needle in response.text, fmt
            assert "attachment" in response.headers.get("content-disposition", "")

        assert client.delete(f"/api/sets/{set_id}").status_code == 200
        assert client.get(f"/api/sets/{set_id}").status_code == 404


def test_saved_set_keeps_its_citation_snapshot():
    """A saved set is a record: later searches must not rewrite its count."""
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        created = client.post("/api/sets", json={
            "name": "Frozen citations",
            "query": "graph learning",
            "papers": [{
                "id": "rec:frozen",
                "title": "A paper with a known count",
                "cited_by_count": 17,
                "citation_source": "Europe PMC",
            }],
        })
        assert created.status_code == 201
        set_id = created.json()["id"]

        loaded = client.get(f"/api/sets/{set_id}").json()["papers"][0]
        assert loaded["cited_by_count"] == 17
        assert loaded["citation_source"] == "Europe PMC"


def test_missing_set_is_404():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        assert client.get("/api/sets/does-not-exist").status_code == 404


def test_cors_allows_localhost_only():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        local = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        foreign = client.get("/api/health", headers={"Origin": "https://evil.example.com"})

    assert local.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert foreign.headers.get("access-control-allow-origin") is None


def test_there_is_no_path_traversal_surface():
    """The original blueprint had /api/pdf/{filename} joining user input to a path."""
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        for attempt in ("/api/pdf/..%2F..%2FWindows%2Fwin.ini",
                        "/api/works/..%2F..%2Fetc%2Fpasswd/pdf",
                        "/api/works/anything/pdf"):
            response = client.get(attempt, follow_redirects=False)
            assert response.status_code == 404, f"{attempt} -> {response.status_code}"


def test_subfield_fallbacks_use_each_sources_own_taxonomy():
    from app import arxiv, hal

    # HAL deposits without an FOS keyword fall back to the top-level domain.
    assert hal._domain(["1.info.info-ai", "0.info"]) == "Computer Science"
    assert hal._domain(["0.unknown"]) is None
    # Unmapped arXiv categories read as a discipline, never as a raw code.
    assert arxiv._label_for_category("q-bio.QM") == "Quantitative Biology"
    assert arxiv._label_for_category("cs.CV") == "Computer Vision"
