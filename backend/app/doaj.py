"""DOAJ client — free by definition.

The Directory of Open Access Journals only indexes journals that commit to free
open access. That makes it the one source where you can promise the user a
readable paper in advance: there is no paywall to hit, because a paywalled
journal cannot be listed here.

Free, no API key, no daily budget, no signup.

What it gives: title, abstract, authors with affiliations, journal title/ISSN/
publisher, year, Library of Congress subject terms, and a fulltext link that is
open by policy.

What it does not give: citation counts. Crossref fills those where a DOI exists.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any
from urllib.parse import quote

import httpx

from . import cache
from .models import Author, Paper, VenueSignals

API_URL = "https://doaj.org/api/search/articles/"

MIN_INTERVAL_SECONDS = 1.0
_last_request_at = 0.0
_lock = asyncio.Lock()
last_served_from_cache = False

TIMEOUT = httpx.Timeout(30.0, connect=10.0)


class DoajError(Exception):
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


def _identifier(bibjson: dict[str, Any], kind: str) -> str | None:
    for entry in bibjson.get("identifier") or []:
        if isinstance(entry, dict) and entry.get("type") == kind:
            value = entry.get("id")
            if isinstance(value, str) and value:
                return value
    return None


def _subjects(bibjson: dict[str, Any]) -> tuple[str | None, list[str]]:
    terms = []
    for entry in bibjson.get("subject") or []:
        if isinstance(entry, dict):
            term = entry.get("term")
            if isinstance(term, str) and term:
                terms.append(term)
    if not terms:
        return None, []
    # LCC terms read like "Geophysics. Cosmic physics". The leading facet is the
    # useful part.
    head = terms[0].split(".")[0].strip()
    return head, terms[:8]


def _links(bibjson: dict[str, Any]) -> tuple[str | None, str | None]:
    pdf_url = None
    landing = None
    for link in bibjson.get("link") or []:
        if not isinstance(link, dict):
            continue
        url = link.get("url")
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            continue
        content_type = str(link.get("content_type") or "").upper()
        if content_type == "PDF" and pdf_url is None:
            pdf_url = url
        elif landing is None:
            landing = url
    return pdf_url, landing


def _year(bibjson: dict[str, Any]) -> int | None:
    value = bibjson.get("year")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value[:4].isdigit():
        return int(value[:4])
    return None


def result_to_paper(item: dict[str, Any], index: int) -> Paper | None:
    if not isinstance(item, dict):
        return None
    bibjson = item.get("bibjson") or {}
    if not isinstance(bibjson, dict):
        return None

    title = bibjson.get("title")
    if not isinstance(title, str) or not title.strip():
        return None
    title = " ".join(title.split())

    journal = bibjson.get("journal") or {}
    if not isinstance(journal, dict):
        journal = {}

    authors: list[Author] = []
    for entry in (bibjson.get("author") or [])[:25]:
        if isinstance(entry, dict) and isinstance(entry.get("name"), str):
            affiliation = entry.get("affiliation")
            # DOAJ affiliations are often several institutions run together.
            orgs = [a.strip() for a in str(affiliation or "").split(",") if a.strip()]
            authors.append(Author(name=entry["name"].strip(), institutions=orgs[:2]))

    doi = _identifier(bibjson, "doi")
    issn = None
    for entry in (bibjson.get("identifier") or []):
        if isinstance(entry, dict) and entry.get("type") in ("eissn", "pissn"):
            issn = entry.get("id")
            break

    subfield, topics = _subjects(bibjson)
    pdf_url, landing = _links(bibjson)

    venue = None
    if isinstance(journal.get("title"), str) and journal["title"]:
        venue = VenueSignals(
            name=journal["title"],
            type="journal",
            issn_l=issn,
            country=journal.get("country"),
        )

    languages = journal.get("language")
    language = None
    if isinstance(languages, list) and languages:
        language = str(languages[0]).lower()[:2] or None

    abstract = bibjson.get("abstract")
    abstract = " ".join(abstract.split()) if isinstance(abstract, str) and abstract.strip() else None

    # DOAJ lists only open-access journals, so free full text is guaranteed.
    # That is the whole reason this source exists.
    return Paper(
        id=f"doaj:{doi or issn or item.get('id') or index}",
        source="doaj",
        doi=doi,
        title=title,
        abstract=abstract,
        has_abstract=abstract is not None,
        year=_year(bibjson),
        publication_date=None,
        type="article",
        language=language,
        venue=venue,
        # DOAJ publishes no citation counts. Null, never zero.
        cited_by_count=None,
        authors=authors,
        author_count=len(authors) or None,
        subfield=subfield,
        topics=topics,
        keywords=[],
        is_oa=True,
        oa_status="gold",
        license=None,
        oa_version=None,
        oa_landing_page=landing,
        pdf_url=pdf_url,
        is_retracted=False,
        volume=journal.get("volume"),
        issue=journal.get("number"),
        first_page=bibjson.get("start_page") if bibjson.get("start_page") != "n/a" else None,
    )


async def search_doaj(topic: str, *, per_page: int = 25, page: int = 1) -> tuple[list[Paper], int | None]:
    global last_served_from_cache
    params = {"pageSize": max(1, min(per_page, 100))}
    if page > 1:
        params["page"] = page

    url = API_URL + quote(topic, safe="")
    cache_key = cache.make_key("doaj:query", {"url": url, "params": params})
    hit = cache.get(cache_key)
    if hit is not None:
        payload, _ = hit
        last_served_from_cache = True
    else:
        last_served_from_cache = False
        await _throttle()
        try:
            async with httpx.AsyncClient(
                timeout=TIMEOUT, follow_redirects=True,
                headers={"User-Agent": "paper-glance/1.0 (free-tier researcher tool)"},
            ) as client:
                response = await client.get(url, params=params)
        except httpx.HTTPError as exc:
            raise DoajError("network", f"Could not reach DOAJ: {exc}", status=502) from exc

        if response.status_code >= 400:
            raise DoajError("upstream", f"DOAJ returned {response.status_code}.", status=502)
        try:
            payload = response.json()
        except ValueError as exc:
            raise DoajError("parse", f"DOAJ returned invalid JSON: {exc}", status=502) from exc
        cache.set(cache_key, payload, cache.WORKS_TTL, "doaj:query")

    try:
        total = int(payload.get("total"))
    except (TypeError, ValueError):
        total = None

    papers = []
    for index, item in enumerate(payload.get("results") or []):
        paper = result_to_paper(item, index)
        if paper:
            papers.append(paper)
    return papers, total
