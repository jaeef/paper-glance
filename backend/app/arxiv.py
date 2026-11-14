"""arXiv client — the genuinely unmetered fallback.

Why this exists: keyword-search APIs can exhaust a shared daily quota, and on a
campus or shared connection that pool can be gone before you finish a cup of
coffee. arXiv has no budget, no API key, no signup and no daily allowance — only
a politeness rule: at most one request every three seconds, one connection at a
time, per arXiv's terms of use.

What arXiv does and does not give:
  gives     title, abstract, authors, dates, DOI, categories, direct PDF link
  does NOT  citation counts, journal venue, impact factors

So citation fields are left as None. Nothing is invented to fill them. The
arXiv category (cs.CV, cs.LG, ...) is mapped to a readable subfield label so the
glance strip still has real rows to draw.
"""

from __future__ import annotations

import asyncio
import re
import time
import xml.etree.ElementTree as ET
from typing import Any

import httpx

from . import cache
from .models import Author, Paper, VenueSignals
from .sources import SourceResult

API_URL = "http://export.arxiv.org/api/query"

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
}

# arXiv terms: no more than one request every three seconds.
MIN_INTERVAL_SECONDS = 3.0
_last_request_at = 0.0
_lock = asyncio.Lock()
# Human-readable labels for arXiv categories. Used as the glance strip's row
# label so preprints cluster by discipline instead of all landing in "unknown".
CATEGORY_LABELS = {
    "cs.CV": "Computer Vision",
    "cs.LG": "Machine Learning",
    "cs.AI": "Artificial Intelligence",
    "cs.CL": "Computation and Language",
    "cs.RO": "Robotics",
    "cs.MM": "Multimedia",
    "cs.SE": "Software Engineering",
    "cs.CR": "Security",
    "cs.DC": "Distributed Computing",
    "cs.NI": "Networking",
    "cs.DS": "Data Structures and Algorithms",
    "cs.IR": "Information Retrieval",
    "cs.HC": "Human-Computer Interaction",
    "cs.SY": "Systems and Control",
    "cs.PL": "Programming Languages",
    "cs.IT": "Information Theory",
    "cs.PF": "Performance",
    "stat.ML": "Machine Learning (Statistics)",
    "eess.IV": "Image and Video Processing",
    "eess.SP": "Signal Processing",
    "eess.AS": "Audio and Speech Processing",
    "math.OC": "Optimization and Control",
    "physics.optics": "Optics",
    "q-bio.BM": "Biomolecules",
    "q-bio.GN": "Genomics",
    "q-fin.ST": "Statistical Finance",
}

# Archive-level fallback so an unmapped category such as q-bio.QM reads as a
# discipline instead of leaking the raw code into the chart.
ARCHIVE_LABELS = {
    "cs": "Computer Science", "stat": "Statistics", "math": "Mathematics",
    "math-ph": "Mathematical Physics", "eess": "Electrical Engineering",
    "econ": "Economics", "q-bio": "Quantitative Biology",
    "q-fin": "Quantitative Finance", "physics": "Physics",
    "astro-ph": "Astrophysics", "cond-mat": "Condensed Matter",
    "gr-qc": "General Relativity", "hep-ex": "High Energy Physics",
    "hep-lat": "High Energy Physics", "hep-ph": "High Energy Physics",
    "hep-th": "High Energy Physics", "nucl-ex": "Nuclear Physics",
    "nucl-th": "Nuclear Physics", "quant-ph": "Quantum Physics",
    "nlin": "Nonlinear Sciences",
}

ARXIV_SOURCE = VenueSignals(
    name="arXiv (Cornell University)",
    type="repository",
    is_preprint_repository=True,
    is_in_doaj=False,
)


class ArxivError(Exception):
    def __init__(self, kind: str, message: str, status: int = 502):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status


def _text(node: ET.Element | None) -> str | None:
    if node is None:
        return None
    value = " ".join((node.text or "").split())
    return value or None


def _label_for_category(raw: str | None) -> str | None:
    if not raw:
        return None
    head = raw.split()[0] if raw.split() else raw
    if head in CATEGORY_LABELS:
        return CATEGORY_LABELS[head]
    # cs.CV, cs.CV, stat.ML -> take the most specific known prefix
    for part in raw.split():
        if part in CATEGORY_LABELS:
            return CATEGORY_LABELS[part]
    return ARCHIVE_LABELS.get(head.split(".", 1)[0]) if head else None


def _venue_for_category(primary_term: str | None) -> tuple[str | None, VenueSignals]:
    """arXiv has no venue. It has categories. Report a repository honestly and
    expose the primary category as the discipline."""
    return _label_for_category(primary_term), ARXIV_SOURCE.model_copy(deep=True)


def entry_to_paper(entry: ET.Element, index: int) -> Paper | None:
    raw_id = _text(entry.find("atom:id", NS))
    if not raw_id:
        return None
    arxiv_id = raw_id.rsplit("/abs/", 1)[-1]
    # 2301.01234v2 -> 2301.01234
    versionless = re.sub(r"v\d+$", "", arxiv_id)

    title = _text(entry.find("atom:title", NS))
    abstract = _text(entry.find("atom:summary", NS))
    published = _text(entry.find("atom:published", NS))
    updated = _text(entry.find("atom:updated", NS))
    doi = _text(entry.find("arxiv:doi", NS))
    journal_ref = _text(entry.find("arxiv:journal_ref", NS))
    comment = _text(entry.find("arxiv:comment", NS))

    year = None
    if published:
        match = re.match(r"(\d{4})", published)
        if match:
            year = int(match.group(1))

    authors: list[Author] = []
    for node in entry.findall("atom:author", NS):
        name = _text(node.find("atom:name", NS))
        if name:
            authors.append(Author(name=name))

    primary = entry.find("arxiv:primary_category", NS)
    primary_term = primary.get("term") if primary is not None else None
    subfield = _label_for_category(primary_term)
    keywords = [_label_for_category(c.get("term")) for c in entry.findall("atom:category", NS)]
    keywords = [k for k in dict.fromkeys(keywords) if k and k != subfield]

    pdf_url = None
    for link in entry.findall("atom:link", NS):
        if link.get("title") == "pdf" or link.get("type") == "application/pdf":
            pdf_url = link.get("href")
            break

    venue = ARXIV_SOURCE.model_copy(deep=True)
    if journal_ref:
        # The paper WAS published somewhere. Say so, without pretending to know
        # the quartile.
        venue.name = journal_ref
        venue.type = "journal"

    # Citation fields are intentionally None. arXiv has no citation data and
    # inventing a number would be the exact failure mode this project rejects.
    return Paper(
        id=f"arxiv:{versionless}",
        source="arxiv",
        ar5iv_url=f"https://ar5iv.labs.arxiv.org/html/{versionless}",
        doi=doi,
        title=title,
        abstract=abstract,
        has_abstract=abstract is not None,
        year=year,
        publication_date=(published or "")[:10] or None,
        type="preprint",
        language="en",
        venue=venue,
        cited_by_count=None,
        authors=authors,
        author_count=len(authors) or None,
        domain="Physical Sciences" if (primary_term or "").startswith(("cs.", "stat.")) else None,
        field="Computer Science" if (primary_term or "").startswith(("cs.", "stat.")) else None,
        subfield=subfield,
        topics=([subfield] if subfield else []) + keywords,
        keywords=keywords,
        is_oa=True,
        oa_status="green",
        license=None,
        oa_version="submittedVersion",
        oa_landing_page=f"https://arxiv.org/abs/{versionless}",
        pdf_url=pdf_url,
        is_retracted=False,
        arxiv_id=versionless,
        arxiv_comment=comment,
    )


async def _throttle() -> None:
    """arXiv terms: one request every three seconds, single connection."""
    global _last_request_at
    async with _lock:
        wait = MIN_INTERVAL_SECONDS - (time.monotonic() - _last_request_at)
        if wait > 0:
            await asyncio.sleep(wait)
        _last_request_at = time.monotonic()


async def search_arxiv(
    topic: str, *, per_page: int = 25, page: int = 1, sort: str = "relevance"
) -> SourceResult:
    sort_map = {
        "relevance": "relevance",
        "citations": "relevance",  # arXiv has no citation data to sort by
        "recent": "submittedDate",
    }
    start = max(0, (max(1, page) - 1) * max(1, per_page))
    params = {
        "search_query": f"all:{topic}",
        "start": start,
        "max_results": max(1, min(per_page, 100)),
        "sortBy": sort_map.get(sort, "relevance"),
        "sortOrder": "descending",
    }

    cache_key = cache.make_key("arxiv:query", params)
    served_from_cache = False
    hit = cache.get(cache_key)
    if hit is None:
        # Measured: export.arxiv.org frequently returns `429 Rate exceeded`
        # after a handful of rapid requests, and can hang for well past 30s.
        # Back off hard rather than surfacing a failure to the user.
        last_reason = "arXiv did not respond"
        # One attempt only. A second would double the worst-case wait, and the
        # caller already bounds the whole call with a deadline.
        #
        # payload_text is resolved AFTER the loop, never inside it. An earlier
        # version assigned it at the end of the loop body and used for/else for
        # the failure path -- but `break` on 429/5xx skipped that else, so the
        # name was read unbound and raised UnboundLocalError, which escaped
        # run()'s except clauses and sank the entire /api/search response
        # because of one rate-limited source.
        payload_text: str | None = None
        for _attempt in range(1):
            await _throttle()
            try:
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(12.0, connect=6.0),
                    follow_redirects=True,
                    headers={"User-Agent": "paper-glance/1.0 (respects arXiv 3s rate limit)"},
                ) as client:
                    response = await client.get(API_URL, params=params)
            except httpx.HTTPError as exc:
                last_reason = f"arXiv unreachable: {type(exc).__name__}"
                await asyncio.sleep(2.0)
                continue

            if response.status_code == 429:
                last_reason = "arXiv rate limited this client (429)"
                break
            if response.status_code >= 500:
                last_reason = f"arXiv returned {response.status_code} (overloaded)"
                break
            if response.status_code >= 400:
                raise ArxivError("upstream", f"arXiv returned {response.status_code}.", status=502)

            cache.set(cache_key, response.text, cache.WORKS_TTL, "arxiv:query")
            payload_text = response.text
            break

        if payload_text is None:
            # Serve a stale copy rather than nothing: a rate-limited arXiv
            # should degrade to slightly old results, not to no results.
            stale = cache.get_stale(cache_key)
            if stale is not None:
                payload_text, _ = stale
            else:
                raise ArxivError("rate_limited", last_reason, status=429)
    else:
        served_from_cache = True
        payload_text, _ = hit

    try:
        root = ET.fromstring(payload_text)
    except ET.ParseError as exc:
        raise ArxivError("parse", f"Could not parse the arXiv response: {exc}", status=502) from exc

    total_node = root.find("opensearch:totalResults", NS)
    total = int(total_node.text) if total_node is not None and (total_node.text or "").isdigit() else None

    papers: list[Paper] = []
    for index, entry in enumerate(root.findall("atom:entry", NS)):
        paper = entry_to_paper(entry, index)
        if paper:
            papers.append(paper)
    return SourceResult(papers, total, served_from_cache)
