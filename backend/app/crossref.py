"""Crossref citation lookup — unmetered, keyless, polite-pool.

arXiv gives abstracts but no citation counts. Without citations the glance
strip has nothing to size its dots by, which makes the fallback source much
weaker than the primary one. Crossref publishes `is-referenced-by-count` for any
registered DOI, free, with no API key.

Crossref's polite pool asks for a `mailto` parameter. That is not a signup -- it
is a self-identifying contact address, the same courtesy arXiv and OpenAlex
both ask for.

Failure is always silent and non-fatal: a missing citation count is shown as
absent, never guessed.
"""

from __future__ import annotations

import asyncio
import re
import time
import unicodedata
from typing import Any

import httpx

from . import cache
from .models import VenueSignals

API_URL = "https://api.crossref.org/works"

MIN_INTERVAL_SECONDS = 0.5
_last_request_at = 0.0
_lock = asyncio.Lock()

# Crossref allows batches on a single /works call via repeated filter keys.
BATCH_SIZE = 20
TIMEOUT = httpx.Timeout(20.0, connect=8.0)


class CrossrefError(Exception):
    pass


async def _throttle() -> None:
    global _last_request_at
    async with _lock:
        wait = MIN_INTERVAL_SECONDS - (time.monotonic() - _last_request_at)
        if wait > 0:
            await asyncio.sleep(wait)
        _last_request_at = time.monotonic()


def _clean_doi(doi: Any) -> str | None:
    if not isinstance(doi, str) or not doi:
        return None
    value = doi.strip().lower()
    value = value.removeprefix("https://doi.org/").removeprefix("http://doi.org/")
    value = value.removeprefix("doi:")
    return value or None


def title_key(title: Any) -> str:
    """Normalize a title for an exact, accent-insensitive comparison."""
    if not isinstance(title, str):
        return ""
    decomposed = unicodedata.normalize("NFKD", title.casefold())
    asciiish = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", asciiish).split())


def _item_title(item: dict[str, Any]) -> str | None:
    raw = item.get("title")
    if isinstance(raw, list) and raw:
        raw = raw[0]
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def _venue_from(item: dict[str, Any]) -> VenueSignals | None:
    name = None
    if isinstance(item.get("container-title"), list) and item["container-title"]:
        name = item["container-title"][0]
    if not name:
        name = item.get("publisher") if isinstance(item.get("publisher"), str) else None
    if not name:
        return None

    kind = item.get("type")
    venue_type = None
    if kind == "journal-article":
        venue_type = "journal"
    elif kind in ("proceedings-article", "book-chapter"):
        venue_type = "conference"

    return VenueSignals(name=name, type=venue_type)


async def fetch_citations_and_venues(
    dois: list[str], mailto: str | None = None
) -> dict[str, dict[str, Any]]:
    """Map lowercased DOI -> {cited_by_count, venue, is_retracted}.

    Never raises. An unreachable Crossref simply yields an empty mapping.
    """
    clean = []
    for doi in dois:
        value = _clean_doi(doi)
        if value and value not in clean:
            clean.append(value)
    if not clean:
        return {}

    out: dict[str, dict[str, Any]] = {}

    for start in range(0, len(clean), BATCH_SIZE):
        batch = clean[start : start + BATCH_SIZE]
        params = {"filter": ",".join(f"doi:{d}" for d in batch), "rows": BATCH_SIZE,
                  "select": "DOI,is-referenced-by-count,container-title,publisher,type,update-to"}
        if mailto:
            params["mailto"] = mailto

        cache_key = cache.make_key("crossref", params)
        hit = cache.get(cache_key)
        if hit is None:
            await _throttle()
            try:
                async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as client:
                    response = await client.get(API_URL, params=params)
                if response.status_code != 200:
                    continue
                payload = response.json()
                cache.set(cache_key, payload, cache.SOURCES_TTL, "crossref")
            except (httpx.HTTPError, ValueError):
                continue
        else:
            payload, _ = hit

        for item in (payload.get("message") or {}).get("items") or []:
            doi = _clean_doi(item.get("DOI"))
            if not doi:
                continue
            count = item.get("is-referenced-by-count")
            venue = _venue_from(item)
            updates = item.get("update-to") or []
            retracted = any(
                isinstance(u, dict) and u.get("type") == "retraction" for u in updates
            )
            out[doi] = {
                "cited_by_count": int(count) if isinstance(count, (int, float)) else None,
                "venue": venue,
                "is_retracted": retracted or None,
            }

    return out


async def fetch_citations_by_title(
    titles: list[str], mailto: str | None = None
) -> dict[str, dict[str, Any]]:
    """Find a DOI and citation count by exact title.

    This is the keyless fallback for records from sources that publish no
    citation count and no DOI -- notably OpenReview and some arXiv preprints.
    A candidate is accepted only when its normalized title is identical to the
    input, so a vaguely related paper can never donate its citation count.

    Never raises. Returns a map of normalized title -> record.
    """
    wanted: list[tuple[str, str]] = []
    for title in titles:
        if not isinstance(title, str):
            continue
        key = title_key(title)
        if key and all(existing != key for existing, _ in wanted):
            wanted.append((key, title))
    if not wanted:
        return {}

    out: dict[str, dict[str, Any]] = {}
    for key, title in wanted:
        params: dict[str, Any] = {
            "query.bibliographic": title,
            "rows": 5,
            "select": (
                "DOI,title,is-referenced-by-count,container-title,publisher,"
                "type,update-to"
            ),
        }
        if mailto:
            params["mailto"] = mailto

        cache_key = cache.make_key("crossref:title", params)
        hit = cache.get(cache_key)
        if hit is not None:
            payload, _ = hit
        else:
            await _throttle()
            try:
                async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as client:
                    response = await client.get(API_URL, params=params)
                if response.status_code != 200:
                    continue
                payload = response.json()
                cache.set(cache_key, payload, cache.SOURCES_TTL, "crossref:title")
            except (httpx.HTTPError, ValueError):
                continue

        if not isinstance(payload, dict):
            continue

        matches: list[tuple[int, dict[str, Any]]] = []
        for item in (payload.get("message") or {}).get("items") or []:
            if title_key(_item_title(item)) != key:
                continue
            count = item.get("is-referenced-by-count")
            score = int(count) if isinstance(count, (int, float)) else 0
            matches.append((score, item))

        if not matches:
            continue
        matches.sort(key=lambda pair: pair[0], reverse=True)
        item = matches[0][1]
        updates = item.get("update-to") or []
        retracted = any(
            isinstance(update, dict) and update.get("type") == "retraction"
            for update in updates
        )
        out[key] = {
            "doi": _clean_doi(item.get("DOI")),
            "cited_by_count": (
                int(item.get("is-referenced-by-count"))
                if isinstance(item.get("is-referenced-by-count"), (int, float))
                else None
            ),
            "venue": _venue_from(item),
            "is_retracted": retracted or None,
        }

    return out


def apply_to_paper(paper, record: dict[str, Any]) -> None:
    """Fill gaps only. Never overwrite a real upstream number with a Crossref one."""
    if record.get("cited_by_count") is not None and paper.cited_by_count is None:
        paper.cited_by_count = record["cited_by_count"]
        paper.citation_source = "Crossref"
    if record.get("doi") and not paper.doi:
        paper.doi = record["doi"]
    venue = record.get("venue")
    if venue is not None:
        current = paper.venue
        if current is None or not current.name or current.name == "arXiv (Cornell University)":
            paper.venue = venue
    if record.get("is_retracted"):
        paper.is_retracted = True
