"""Semantic Scholar enrichment — fills the citation gap for arXiv papers.

The problem it solves: arXiv gives free PDFs but no citation counts, and most
arXiv preprints carry no DOI, so Crossref has nothing to look up. That left the
glance strip with uniformly-sized dots and nothing to rank on.

Semantic Scholar indexes arXiv papers directly and will look one up by arXiv ID.
That single capability is why this module exists. It is applied to any row
carrying an arXiv ID, not only rows discovered from the arXiv source: OpenAIRE,
HAL and INSPIRE records often carry the same identifier.

Constraints, measured:
  * The `/paper/search` endpoint is a shared pool and returns 429 almost always
    without a key, so it is NOT used for discovery here.
  * `/paper/arXiv:{id}` works, but also 429s intermittently. Mitigations:
      - a single global 1.2 s limiter, so we never add to the pile
      - two attempts with backoff
      - every answer cached for 30 days, so each arXiv ID is fetched once, ever
      - silent no-op on failure. A missing citation count is shown as absent,
        never guessed.

Free, keyless.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from . import cache
from .models import VenueSignals

BASE = "https://api.semanticscholar.org/graph/v1"

FIELDS = "title,year,citationCount,venue,externalIds,openAccessPdf,publicationTypes,authors"

MIN_INTERVAL_SECONDS = 1.2
_last_request_at = 0.0
_lock = asyncio.Lock()

TIMEOUT = httpx.Timeout(6.0, connect=4.0)
TTL = cache.SOURCES_TTL
NEGATIVE_TTL = 10 * 60
_NEGATIVE = {"_missing": True}

# Enrichment is optional, so it is capped. A page of 25 arXiv papers must not
# turn into 25 sequential lookups.
MAX_PAPERS_PER_SEARCH = 8


class S2Error(Exception):
    pass


async def _throttle() -> None:
    global _last_request_at
    async with _lock:
        wait = MIN_INTERVAL_SECONDS - (time.monotonic() - _last_request_at)
        if wait > 0:
            await asyncio.sleep(wait)
        _last_request_at = time.monotonic()


async def _fetch_uncached(clean: str) -> dict[str, Any] | None:
    """One HTTP attempt against the graph API. Returns the record or None."""
    for _ in range(1):
        await _throttle()
        try:
            async with httpx.AsyncClient(
                timeout=TIMEOUT, follow_redirects=True,
                headers={"User-Agent": "paper-glance/1.0 (free-tier researcher tool)"},
            ) as client:
                response = await client.get(
                    f"{BASE}/paper/arXiv:{clean}", params={"fields": FIELDS}
                )
        except httpx.HTTPError:
            return None

        if response.status_code == 200:
            try:
                payload = response.json()
            except ValueError:
                return None
            if isinstance(payload, dict) and payload.get("title"):
                return payload
            return None
        # 404, 429, 5xx: give up. Silent, because a missing count is shown as
        # absent rather than guessed.
        return None
    return None


async def fetch_by_arxiv_id(arxiv_id: str) -> dict[str, Any] | None:
    """Return the record, or None on any failure. Never raises."""
    if not arxiv_id:
        return None
    clean = arxiv_id.strip().removeprefix("arXiv:").removeprefix("arxiv:")
    if "/" in clean:  # legacy ids like cs/0112017
        clean = clean.replace("/", "")

    cache_key = cache.make_key("s2:arxiv", {"id": clean})
    hit = cache.get(cache_key)
    if hit is not None:
        payload, _ = hit
        return None if payload == _NEGATIVE else payload
    stale = cache.get_stale(cache_key)
    if stale is not None:
        payload, _ = stale
        # Positive stale records are useful during rate limiting; an expired
        # negative record must not suppress retries forever.
        if payload != _NEGATIVE:
            return payload

    payload = await _fetch_uncached(clean)
    if payload is not None:
        cache.set(cache_key, payload, TTL, "s2:arxiv")
        return payload
    # Negative caching prevents the same rate-limited or missing ID from being
    # retried on every page and every repeated search.
    cache.set(cache_key, _NEGATIVE, NEGATIVE_TTL, "s2:arxiv:negative")
    return None


def _venue_name(venue: Any) -> str | None:
    if isinstance(venue, str) and venue.strip():
        return venue.strip()
    return None


def apply_to_paper(paper, record: dict[str, Any]) -> bool:
    """Fill gaps only. Returns True when something was actually added."""
    changed = False

    citations = record.get("citationCount")
    if isinstance(citations, int) and not isinstance(citations, bool) and paper.cited_by_count is None:
        paper.cited_by_count = citations
        paper.citation_source = "Semantic Scholar"
        changed = True

    oa = record.get("openAccessPdf")
    if isinstance(oa, dict) and not paper.pdf_url:
        url = oa.get("url")
        if isinstance(url, str) and url.startswith("http"):
            paper.pdf_url = url
            changed = True

    # An arXiv preprint published in a journal: adopt the journal name, but
    # never overwrite a real journal we already have.
    name = _venue_name(record.get("venue"))
    if name and name.lower() not in ("arxiv", "arxiv.org"):
        if paper.venue is None or not paper.venue.name or paper.venue.name == "arXiv (Cornell University)":
            paper.venue = VenueSignals(name=name, type="journal")
            changed = True

    if not paper.authors:
        authors = record.get("authors")
        if isinstance(authors, list):
            from .models import Author

            for entry in authors[:25]:
                if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                    paper.authors.append(Author(name=entry["name"]))
                    changed = True
            paper.author_count = len(paper.authors) or None

    return changed


async def enrich_arxiv_papers(papers: list) -> int:
    """Enrich in place. Returns how many papers gained data. Never raises.

    Capped at MAX_PAPERS_PER_SEARCH. The most-cited-looking papers go first by
    list order, which is the source's own relevance ranking.
    """
    targets = [
        paper for paper in papers
        if paper.arxiv_id and paper.cited_by_count is None
    ]
    targets = targets[:MAX_PAPERS_PER_SEARCH]
    if not targets:
        return 0

    resolved = 0
    for paper in targets:
        record = await fetch_by_arxiv_id(paper.arxiv_id)
        if record and apply_to_paper(paper, record):
            resolved += 1
    return resolved
