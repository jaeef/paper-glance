"""OpenReview client - free, keyless ML conference papers.

OpenReview hosts public submissions and camera-ready papers for ICLR, NeurIPS,
ICML workshops and many other machine-learning venues. The v2 search endpoint is
public and needs no account, API key or payment.

What it gives:
  title, abstract, authors, venue, publication date, keywords, licence and a
  direct PDF link for forum notes.

What it does not give:
  citation counts. They stay null and Crossref/Semantic Scholar may fill them.

Politeness: one request per second. Search results are cached on disk by the
shared cache module, so a repeated query costs nothing.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from . import cache
from .models import Author, Paper, VenueSignals
from .sources import SourceResult

API_URL = "https://api2.openreview.net/notes/search"

MIN_INTERVAL_SECONDS = 1.0
_last_request_at = 0.0
_lock = asyncio.Lock()
TIMEOUT = httpx.Timeout(30.0, connect=10.0)


class OpenReviewError(Exception):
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


def _content(note: dict[str, Any], key: str) -> Any:
    """Read an OpenReview content field.

    v2 wraps values as {"value": ...}. A few archive records use a bare value,
    so both shapes are accepted.
    """
    content = note.get("content")
    if not isinstance(content, dict):
        return None
    node = content.get(key)
    if isinstance(node, dict):
        return node.get("value")
    return node


def _text(value: Any) -> str | None:
    if isinstance(value, str):
        value = " ".join(value.split())
        return value or None
    if isinstance(value, (int, float)):
        return str(value)
    return None


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        text = _text(item)
        if text:
            out.append(text)
    return out


def _date_parts(note: dict[str, Any]) -> tuple[str | None, int | None]:
    """OpenReview timestamps are milliseconds since epoch."""
    for key in ("pdate", "cdate", "tcdate", "mdate"):
        raw = note.get(key)
        try:
            milliseconds = float(raw)
        except (TypeError, ValueError):
            continue
        if milliseconds <= 0:
            continue
        try:
            moment = datetime.fromtimestamp(milliseconds / 1000.0, tz=timezone.utc)
        except (OSError, OverflowError, ValueError):
            continue
        return moment.date().isoformat(), moment.year
    return None, None


def _venue(note: dict[str, Any]) -> VenueSignals | None:
    name = _text(_content(note, "venue"))
    venue_id = _text(_content(note, "venueid"))

    if venue_id and "OpenReview.net/Archive" in venue_id:
        return VenueSignals(
            id=venue_id,
            name="OpenReview (direct upload)",
            type="repository",
            is_preprint_repository=True,
        )

    if not name and not venue_id:
        return None

    label = name or venue_id
    kind = "conference"
    lowered = f"{name or ''} {venue_id or ''}".lower()
    if "tmlr" in lowered or "journal" in lowered:
        kind = "journal"
    elif "archive" in lowered:
        kind = "repository"

    return VenueSignals(id=venue_id or None, name=label, type=kind)


def _pdf_url(note: dict[str, Any]) -> str | None:
    """Only report a direct PDF when the record actually carries one."""
    pdf = _text(_content(note, "pdf"))
    if pdf:
        if pdf.startswith(("http://", "https://")):
            return pdf
        if pdf.startswith("/"):
            return "https://openreview.net" + pdf
        return "https://openreview.net/" + pdf

    # Direct uploads sometimes carry an external camera-ready PDF in `html`.
    html = _text(_content(note, "html"))
    if html and html.startswith(("http://", "https://")):
        if html.lower().split("?")[0].endswith(".pdf"):
            return html
    return None


def _subfield(note: dict[str, Any]) -> str:
    # Only the venue's curated primary area is a field. Author keywords are
    # free text ("Steering Vectors", "LLM") and turned every paper into its own
    # one-paper row on the chart.
    primary = _text(_content(note, "primary_area"))
    if primary:
        primary = primary.replace("_", " ")
        return primary[:1].upper() + primary[1:]
    # OpenReview hosts ML venues; the paper's domain is the honest fallback.
    return "Computer Science"


def result_to_paper(note: dict[str, Any], index: int) -> Paper | None:
    if not isinstance(note, dict):
        return None
    if not isinstance(note.get("content"), dict):
        return None

    title = _text(_content(note, "title"))
    if not title:
        return None

    forum = _text(note.get("forum")) or _text(note.get("id"))
    note_id = _text(note.get("id")) or forum
    if not forum and not note_id:
        return None

    authors = [
        Author(name=name)
        for name in _string_list(_content(note, "authors"))[:25]
    ]
    keywords = _string_list(_content(note, "keywords"))[:8]
    subfield = _subfield(note)
    publication_date, year = _date_parts(note)
    venue = _venue(note)
    pdf_url = _pdf_url(note)

    landing = f"https://openreview.net/forum?id={forum}" if forum else None
    license_text = _text(note.get("license")) or _text(_content(note, "license"))

    return Paper(
        id=f"openreview:{note_id}",
        source="openreview",
        doi=_text(_content(note, "doi")),
        title=title,
        abstract=_text(_content(note, "abstract")),
        has_abstract=_text(_content(note, "abstract")) is not None,
        year=year,
        publication_date=publication_date,
        type="article",
        language=None,
        venue=venue,
        # OpenReview publishes no citation count. Never substitute zero.
        cited_by_count=None,
        authors=authors,
        author_count=len(authors) or None,
        domain="Computer Science",
        field="Computer Science",
        subfield=subfield,
        topics=([subfield] if subfield else []) + keywords[:4],
        keywords=keywords,
        is_oa=True,
        oa_status="gold",
        license=license_text,
        oa_version=None,
        oa_landing_page=landing,
        pdf_url=pdf_url,
        is_retracted=False,
    )


async def search_openreview(
    topic: str, *, per_page: int = 25, page: int = 1, sort: str = "relevance"
) -> SourceResult:
    served_from_cache = False

    limit = max(1, min(per_page, 100))
    offset = max(0, (max(1, page) - 1) * limit)
    params: dict[str, Any] = {
        "term": topic,
        "type": "terms",
        "content": "all",
        "group": "all",
        "source": "forum",
        "limit": limit,
        "offset": offset,
    }
    # OpenReview has no citation data, so asking it to sort by citations would
    # be a lie. Relevance is the honest fallback; recent is a real sort.
    if sort == "recent":
        params["sort"] = "cdate:desc"

    cache_key = cache.make_key("openreview:query", params)
    hit = cache.get(cache_key)
    if hit is not None:
        payload, _ = hit
        served_from_cache = True
    else:
        await _throttle()
        try:
            async with httpx.AsyncClient(
                timeout=TIMEOUT,
                follow_redirects=True,
                headers={"User-Agent": "paper-glance/1.0 (free, keyless researcher tool)"},
            ) as client:
                response = await client.get(API_URL, params=params)
        except httpx.HTTPError as exc:
            raise OpenReviewError(
                "network", f"Could not reach OpenReview: {exc}", status=502
            ) from exc

        if response.status_code == 429:
            raise OpenReviewError(
                "rate_limited", "OpenReview rate limited this client.", status=429
            )
        if response.status_code >= 400:
            raise OpenReviewError(
                "upstream", f"OpenReview returned {response.status_code}.", status=502
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise OpenReviewError(
                "parse", f"OpenReview returned invalid JSON: {exc}", status=502
            ) from exc
        cache.set(cache_key, payload, cache.WORKS_TTL, "openreview:query")

    try:
        total = int(payload.get("count"))
    except (TypeError, ValueError):
        total = None

    notes = payload.get("notes")
    if isinstance(notes, dict):
        notes = [notes]
    if not isinstance(notes, list):
        notes = []

    papers: list[Paper] = []
    for index, note in enumerate(notes):
        paper = result_to_paper(note, index)
        if paper:
            papers.append(paper)
    return SourceResult(papers, total, served_from_cache)
