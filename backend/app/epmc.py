"""Europe PMC client — free, keyless, and unusually complete.

Europe PMC indexes PubMed/PMC plus preprints and Agricola, and it is the only
free source that publishes citation counts *along with* free full-text URLs.

Free, no API key, no daily budget, no signup. Polite practice: roughly one
request per second.

Strength: life sciences and biomedical, including a large slice of
computational biology and medical imaging ML.

What it gives: title, abstract, author list, journal with volume and issue,
citedByCount, DOI, PMCID, licence, MeSH headings, keywords, and a
fullTextUrlList containing direct PDF links for open-access records.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from . import cache
from .models import Author, Paper, VenueSignals
from .sources import SourceResult

API_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"

MIN_INTERVAL_SECONDS = 1.0
_last_request_at = 0.0
_lock = asyncio.Lock()
TIMEOUT = httpx.Timeout(30.0, connect=10.0)


class EpmcError(Exception):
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


def _full_text_urls(record: dict[str, Any]) -> tuple[str | None, str | None]:
    """Pick the open-access PDF first, then any landing page."""
    container = record.get("fullTextUrlList") or {}
    entries = container.get("fullTextUrl") if isinstance(container, dict) else None
    if isinstance(entries, dict):
        entries = [entries]

    pdf = None
    landing = None
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        url = entry.get("url")
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            continue
        style = str(entry.get("documentStyle") or "").lower()
        code = str(entry.get("availabilityCode") or "").upper()
        if style == "pdf" and code == "OA" and pdf is None:
            pdf = url
        elif style == "html" and code == "OA" and landing is None:
            landing = url
        elif landing is None:
            landing = url

    # A PMC ID is enough to build a free PDF link even when fullTextUrlList is absent.
    pmcid = record.get("pmcid")
    if pdf is None and isinstance(pmcid, str) and pmcid and record.get("hasPDF") == "Y":
        pdf = f"https://europepmc.org/articles/{pmcid}/pdf"
    return pdf, landing


def _authors(record: dict[str, Any]) -> list[Author]:
    container = record.get("authorList") or {}
    entries = container.get("author") if isinstance(container, dict) else None
    if isinstance(entries, dict):
        entries = [entries]
    out: list[Author] = []
    for entry in (entries or [])[:25]:
        if not isinstance(entry, dict):
            continue
        name = entry.get("fullName") or " ".join(
            part for part in (entry.get("firstName"), entry.get("lastName")) if part
        )
        if isinstance(name, str) and name.strip():
            out.append(Author(name=name.strip()))
    return out


def _keywords(record: dict[str, Any]) -> tuple[str | None, list[str]]:
    subfield = None
    topics: list[str] = []

    container = record.get("keywordList") or {}
    entries = container.get("keyword") if isinstance(container, dict) else None
    if isinstance(entries, dict):
        entries = [entries]
    for entry in entries or []:
        if isinstance(entry, str) and entry:
            topics.append(entry)

    mesh = record.get("meshHeadingList") or {}
    descriptors = mesh.get("meshHeading") if isinstance(mesh, dict) else None
    if isinstance(descriptors, dict):
        descriptors = [descriptors]
    for entry in descriptors or []:
        if isinstance(entry, dict):
            term = entry.get("descriptorName")
            if isinstance(term, str) and term:
                topics.append(term)
            # Europe PMC flags the paper's main subjects with majorTopic_YN.
            if subfield is None and entry.get("majorTopic_YN") == "Y" and isinstance(term, str):
                subfield = term
        elif isinstance(entry, str):
            topics.append(entry)

    return subfield, list(dict.fromkeys(topics))[:8]


def result_to_paper(record: dict[str, Any], index: int) -> Paper | None:
    if not isinstance(record, dict):
        return None
    title = record.get("title")
    if not isinstance(title, str) or not title.strip():
        return None
    title = " ".join(title.split())

    journal_info = record.get("journalInfo") or {}
    journal = journal_info.get("journal") or {} if isinstance(journal_info, dict) else {}

    venue = None
    if isinstance(journal, dict) and isinstance(journal.get("title"), str) and journal["title"]:
        venue = VenueSignals(name=journal["title"], type="journal", issn_l=journal.get("issn"))

    abstract = record.get("abstractText")
    if isinstance(abstract, str):
        abstract = " ".join(abstract.split())
        if not abstract:
            abstract = None
    else:
        abstract = None

    pdf_url, landing = _full_text_urls(record)
    subfield, topics = _keywords(record)
    authors = _authors(record)

    year = record.get("pubYear")
    try:
        year = int(year) if year is not None else None
    except (TypeError, ValueError):
        year = None

    cited = record.get("citedByCount")
    try:
        cited = int(cited) if cited is not None else None
    except (TypeError, ValueError):
        cited = None

    pmcid = record.get("pmcid")
    ar5iv = None

    return Paper(
        id=f"epmc:{record.get('pmid') or record.get('id') or pmcid or index}",
        source="epmc",
        doi=record.get("doi"),
        title=title,
        abstract=abstract,
        has_abstract=abstract is not None,
        year=year,
        publication_date=record.get("firstPublicationDate"),
        type="article",
        language=(record.get("language") or None),
        venue=venue,
        # Europe PMC publishes citation counts natively. Unlike OpenAIRE or
        # arXiv, this is a real number from the source itself.
        cited_by_count=cited,
        citation_source="Europe PMC" if cited is not None else None,
        authors=authors,
        author_count=(record.get("authorString") or "").count(",") + 1 if record.get("authorString") else None,
        subfield=subfield,
        topics=topics,
        keywords=topics[:4],
        is_oa=(record.get("isOpenAccess") == "Y"),
        oa_status="gold" if record.get("inEPMC") == "Y" else ("green" if record.get("isOpenAccess") == "Y" else None),
        license=record.get("license"),
        oa_version=None,
        oa_landing_page=landing,
        pdf_url=pdf_url,
        is_retracted=False,
        volume=journal_info.get("volume") if isinstance(journal_info, dict) else None,
        issue=journal_info.get("issue") if isinstance(journal_info, dict) else None,
        ar5iv_url=ar5iv,
    )


async def search_epmc(topic: str, *, per_page: int = 25, page: int = 1) -> SourceResult:
    served_from_cache = False
    params = {
        "query": topic,
        "format": "json",
        "resultType": "core",
        "pageSize": max(1, min(per_page, 100)),
    }
    if page > 1:
        params["page"] = page

    cache_key = cache.make_key("epmc:query", params)
    hit = cache.get(cache_key)
    if hit is not None:
        payload, _ = hit
        served_from_cache = True
    else:
        await _throttle()
        try:
            async with httpx.AsyncClient(
                timeout=TIMEOUT, follow_redirects=True,
                headers={"User-Agent": "paper-glance/1.0 (free-tier researcher tool)"},
            ) as client:
                response = await client.get(API_URL, params=params)
        except httpx.HTTPError as exc:
            raise EpmcError("network", f"Could not reach Europe PMC: {exc}", status=502) from exc

        if response.status_code >= 400:
            raise EpmcError("upstream", f"Europe PMC returned {response.status_code}.", status=502)
        try:
            payload = response.json()
        except ValueError as exc:
            raise EpmcError("parse", f"Europe PMC returned invalid JSON: {exc}", status=502) from exc
        cache.set(cache_key, payload, cache.WORKS_TTL, "epmc:query")

    try:
        total = int(payload.get("hitCount"))
    except (TypeError, ValueError):
        total = None

    container = payload.get("resultList") or {}
    records = container.get("result") if isinstance(container, dict) else None
    if isinstance(records, dict):
        records = [records]

    papers = []
    for index, record in enumerate(records or []):
        paper = result_to_paper(record, index)
        if paper:
            papers.append(paper)
    return SourceResult(papers, total, served_from_cache)
