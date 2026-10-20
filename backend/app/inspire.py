"""INSPIRE-HEP client - free, keyless physics and astronomy.

INSPIRE-HEP is the literature database for high-energy physics, astroparticle
physics, cosmology and related fields. Its public API is free, requires no
account or API key, and returns native citation counts plus arXiv identifiers.

What it gives:
  title, abstract, authors, journal venue, DOI, arXiv ID, citation count,
  licence, preprint date and a direct arXiv PDF link when one exists.

What it does not give:
  a PDF for every published record. Direct PDFs are only reported when the
  record carries a PDF document or an arXiv eprint; nothing is invented.

Politeness: one request per second. Results are cached by the shared cache.
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any

import httpx

from . import cache
from .models import Author, Paper, VenueSignals

API_URL = "https://inspirehep.net/api/literature"

MIN_INTERVAL_SECONDS = 1.0
_last_request_at = 0.0
_lock = asyncio.Lock()
last_served_from_cache = False

TIMEOUT = httpx.Timeout(30.0, connect=10.0)

# Keep the payload small. INSPIRE records can contain references, figures and
# full author affiliation trees that this UI does not display.
FIELDS = ",".join((
    "titles",
    "abstracts",
    "authors",
    "author_count",
    "publication_info",
    "dois",
    "arxiv_eprints",
    "preprint_date",
    "earliest_date",
    "imprints",
    "citation_count",
    "document_type",
    "urls",
    "documents",
    "keywords",
    "inspire_categories",
    "primary_arxiv_category",
    "license",
    "control_number",
))

# A few arXiv categories need a readable label. INSPIRE already supplies
# inspire_categories for most records; this is only the fallback.
ARXIV_LABELS = {
    "hep-th": "High Energy Physics - Theory",
    "hep-ph": "High Energy Physics - Phenomenology",
    "hep-ex": "High Energy Physics - Experiment",
    "hep-lat": "High Energy Physics - Lattice",
    "astro-ph": "Astrophysics",
    "astro-ph.CO": "Cosmology",
    "gr-qc": "General Relativity and Quantum Cosmology",
    "quant-ph": "Quantum Physics",
    "cond-mat": "Condensed Matter",
    "nucl-th": "Nuclear Theory",
    "nucl-ex": "Nuclear Experiment",
    "physics": "Physics",
}


class InspireError(Exception):
    def __init__(self, kind: str, message: str, status: int = 502):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status


async def _throttle() -> None:
    global _last_request_at
    async with _lock:
        wait = MIN_INTERVAL_SECONDS - (time.monotonic() - _last_request_at)
        if wait > 0:
            await asyncio.sleep(wait)
        _last_request_at = time.monotonic()


def _text(value: Any) -> str | None:
    if isinstance(value, str):
        value = " ".join(value.split())
        return value or None
    if isinstance(value, (int, float)):
        return str(value)
    return None


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _first_text(entries: Any, key: str) -> str | None:
    for entry in _as_list(entries):
        if isinstance(entry, dict):
            text = _text(entry.get(key))
            if text:
                return text
    return None


def _doi(metadata: dict[str, Any]) -> str | None:
    for entry in _as_list(metadata.get("dois")):
        if isinstance(entry, dict):
            value = _text(entry.get("value"))
            if value:
                return value
    return None


def _arxiv_id(metadata: dict[str, Any]) -> str | None:
    for entry in _as_list(metadata.get("arxiv_eprints")):
        if isinstance(entry, dict):
            value = _text(entry.get("value"))
            if value:
                return re.sub(r"v\d+$", "", value.removeprefix("arXiv:").strip())
    return None


def _date_and_year(metadata: dict[str, Any]) -> tuple[str | None, int | None]:
    for entry in _as_list(metadata.get("imprints")):
        if isinstance(entry, dict):
            date = _text(entry.get("date"))
            if date:
                year = int(date[:4]) if date[:4].isdigit() else None
                return date, year

    for entry in _as_list(metadata.get("publication_info")):
        if isinstance(entry, dict):
            year_raw = entry.get("year")
            try:
                year = int(year_raw) if year_raw is not None else None
            except (TypeError, ValueError):
                year = None
            if year:
                return None, year

    for key in ("preprint_date", "earliest_date"):
        date = _text(metadata.get(key))
        if date:
            year = int(date[:4]) if date[:4].isdigit() else None
            return date, year

    return None, None


def _publication_info(metadata: dict[str, Any]) -> dict[str, Any]:
    for entry in _as_list(metadata.get("publication_info")):
        if isinstance(entry, dict) and _text(entry.get("journal_title")):
            return entry
    return {}


def _authors(metadata: dict[str, Any]) -> list[Author]:
    out: list[Author] = []
    for entry in _as_list(metadata.get("authors"))[:25]:
        if not isinstance(entry, dict):
            continue
        name = _text(entry.get("full_name"))
        if not name:
            continue
        orcid = None
        for identifier in _as_list(entry.get("ids")):
            if isinstance(identifier, dict) and identifier.get("schema") == "ORCID":
                orcid = _text(identifier.get("value"))
                if orcid:
                    break
        institutions = [
            value
            for value in (
                _text(affiliation.get("value"))
                for affiliation in _as_list(entry.get("affiliations"))
                if isinstance(affiliation, dict)
            )
            if value
        ][:3]
        out.append(Author(name=name, orcid=orcid, institutions=institutions))
    return out


def _keywords(metadata: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for entry in _as_list(metadata.get("keywords")):
        if isinstance(entry, dict):
            value = _text(entry.get("value")) or _text(entry.get("term"))
        else:
            value = _text(entry)
        if value and value not in out:
            out.append(value)
    return out[:8]


def _categories(metadata: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for entry in _as_list(metadata.get("inspire_categories")):
        if isinstance(entry, dict):
            value = _text(entry.get("term"))
        else:
            value = _text(entry)
        if value and value not in out:
            out.append(value)

    if not out:
        for entry in _as_list(metadata.get("primary_arxiv_category")):
            value = _text(entry)
            if value:
                out.append(ARXIV_LABELS.get(value, value))

    for entry in _as_list(metadata.get("arxiv_eprints")):
        if not isinstance(entry, dict):
            continue
        for value in _as_list(entry.get("categories"))[:3]:
            label = _text(value)
            if label and label not in out:
                out.append(ARXIV_LABELS.get(label, label))
    return out


def _license(metadata: dict[str, Any]) -> str | None:
    for entry in _as_list(metadata.get("license")):
        if not isinstance(entry, dict):
            continue
        label = _text(entry.get("license"))
        if label:
            return label
        url = _text(entry.get("url"))
        if url and "creativecommons.org" in url:
            return url
    return None


def _pdf_url(metadata: dict[str, Any], arxiv_id: str | None) -> str | None:
    if arxiv_id:
        return f"https://arxiv.org/pdf/{arxiv_id}"

    for entry in _as_list(metadata.get("documents")):
        if not isinstance(entry, dict):
            continue
        url = _text(entry.get("url"))
        filename = _text(entry.get("filename")) or ""
        if not url or not url.startswith(("http://", "https://")):
            continue
        if filename.lower().endswith(".pdf") or url.lower().split("?")[0].endswith(".pdf"):
            return url

    for entry in _as_list(metadata.get("urls")):
        if isinstance(entry, dict):
            url = _text(entry.get("value"))
            if url and url.lower().split("?")[0].endswith(".pdf"):
                return url
    return None


def result_to_paper(metadata: dict[str, Any], index: int) -> Paper | None:
    if not isinstance(metadata, dict):
        return None

    title = _first_text(metadata.get("titles"), "title")
    if not title:
        return None

    abstract = _first_text(metadata.get("abstracts"), "value")
    arxiv_id = _arxiv_id(metadata)
    pdf_url = _pdf_url(metadata, arxiv_id)
    authors = _authors(metadata)
    publication_date, year = _date_and_year(metadata)

    pub_info = _publication_info(metadata)
    journal = _text(pub_info.get("journal_title"))
    venue = None
    if journal:
        venue = VenueSignals(name=journal, type="journal")
    elif arxiv_id:
        venue = VenueSignals(
            name="arXiv (Cornell University)",
            type="repository",
            is_preprint_repository=True,
        )

    categories = _categories(metadata)
    keywords_list = _keywords(metadata)
    subfield = categories[0] if categories else None
    document_types = [
        _text(value) for value in _as_list(metadata.get("document_type"))
        if _text(value)
    ]
    work_type = "article"
    if "conference paper" in document_types:
        work_type = "conference paper"
    elif document_types:
        work_type = document_types[0]

    control_number = _text(metadata.get("control_number"))
    landing = (
        f"https://arxiv.org/abs/{arxiv_id}"
        if arxiv_id
        else (f"https://inspirehep.net/literature/{control_number}" if control_number else None)
    )

    try:
        cited_by_count = int(metadata.get("citation_count"))
    except (TypeError, ValueError):
        cited_by_count = None
    try:
        author_count = int(metadata.get("author_count"))
    except (TypeError, ValueError):
        author_count = len(authors) or None

    license_text = _license(metadata)
    is_oa = True if (arxiv_id or pdf_url or license_text) else None
    oa_status = "green" if arxiv_id else ("gold" if pdf_url and license_text else None)

    return Paper(
        id=f"inspire:{control_number or index}",
        source="inspire",
        doi=_doi(metadata),
        title=title,
        abstract=abstract,
        has_abstract=abstract is not None,
        year=year,
        publication_date=publication_date,
        type=work_type,
        language=None,
        venue=venue,
        cited_by_count=cited_by_count,
        citation_source="INSPIRE-HEP" if cited_by_count is not None else None,
        authors=authors,
        author_count=author_count,
        domain="Physical Sciences",
        field="Physics",
        subfield=subfield,
        topics=([subfield] if subfield else []) + keywords_list[:4],
        keywords=keywords_list,
        is_oa=is_oa,
        oa_status=oa_status,
        license=license_text,
        oa_version="submittedVersion" if arxiv_id else None,
        oa_landing_page=landing,
        pdf_url=pdf_url,
        is_retracted=False,
        volume=_text(pub_info.get("journal_volume")),
        issue=_text(pub_info.get("journal_issue")),
        first_page=_text(pub_info.get("page_start")) or _text(pub_info.get("artid")),
        arxiv_id=arxiv_id,
        ar5iv_url=f"https://ar5iv.labs.arxiv.org/html/{arxiv_id}" if arxiv_id else None,
    )


async def search_inspire(
    topic: str, *, per_page: int = 25, page: int = 1, sort: str = "relevance"
) -> tuple[list[Paper], int | None]:
    global last_served_from_cache

    sort_map = {
        "relevance": "relevance",
        "citations": "mostcited",
        "recent": "mostrecent",
    }
    params: dict[str, Any] = {
        "q": topic,
        "size": max(1, min(per_page, 100)),
        "page": max(1, page),
        "sort": sort_map.get(sort, "relevance"),
        "fields": FIELDS,
    }

    cache_key = cache.make_key("inspire:query", params)
    hit = cache.get(cache_key)
    if hit is not None:
        payload, _ = hit
        last_served_from_cache = True
    else:
        last_served_from_cache = False
        await _throttle()
        try:
            async with httpx.AsyncClient(
                timeout=TIMEOUT,
                follow_redirects=True,
                headers={"User-Agent": "paper-glance/1.0 (free, keyless researcher tool)"},
            ) as client:
                response = await client.get(API_URL, params=params)
        except httpx.HTTPError as exc:
            raise InspireError(
                "network", f"Could not reach INSPIRE-HEP: {exc}", status=502
            ) from exc

        if response.status_code == 429:
            raise InspireError(
                "rate_limited", "INSPIRE-HEP rate limited this client.", status=429
            )
        if response.status_code >= 400:
            raise InspireError(
                "upstream", f"INSPIRE-HEP returned {response.status_code}.", status=502
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise InspireError(
                "parse", f"INSPIRE-HEP returned invalid JSON: {exc}", status=502
            ) from exc
        cache.set(cache_key, payload, cache.WORKS_TTL, "inspire:query")

    hits = payload.get("hits") if isinstance(payload, dict) else None
    if not isinstance(hits, dict):
        hits = {}

    try:
        total = int(hits.get("total"))
    except (TypeError, ValueError):
        total = None

    records = hits.get("hits")
    if isinstance(records, dict):
        records = [records]
    if not isinstance(records, list):
        records = []

    papers: list[Paper] = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            continue
        paper = result_to_paper(record.get("metadata"), index)
        if paper:
            papers.append(paper)
    return papers, total
