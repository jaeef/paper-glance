"""OpenAIRE client — the reliable unmetered fallback.

Why OpenAIRE and not arXiv as the primary backstop: measured on the same
network, arXiv's `/api/query` returned `429 Rate exceeded` after a handful of
probes, while OpenAIRE returned 200 in 3.4s. arXiv's export endpoint is
genuinely flaky; OpenAIRE aggregates arXiv, Zenodo, HAL and institutional
repositories anyway, so it covers the same content more reliably.

OpenAIRE requires no API key and has no daily budget. Its own terms ask for
polite use at roughly one request per second.

It publishes no citation counts, so Crossref fills them in afterwards. That is
the division of labour: OpenAIRE for discovery, Crossref for impact.
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any

import httpx

from . import cache
from .models import Author, Paper, VenueSignals

API_URL = "https://api.openaire.eu/search/publications"

MIN_INTERVAL_SECONDS = 1.0
_last_request_at = 0.0
_lock = asyncio.Lock()
# Set when the last query came from disk rather than the network.
last_served_from_cache = False

TIMEOUT = httpx.Timeout(40.0, connect=10.0)

# OpenAIRE's FOS (Fields of Science) taxonomy maps cleanly onto the subfield
# label the glance strip rows on. Values arrive as "0202 electrical
# engineering" -- numeric FOS code prefix included -- so they are normalised.
FOS_LABELS = {
    "computer science": "Computer Science",
    "information science": "Information Science",
    "engineering": "Engineering",
    "electrical engineering": "Electrical Engineering",
    "mathematics": "Mathematics",
    "physics": "Physics",
    "chemistry": "Chemistry",
    "biology": "Biology",
    "life sciences": "Life Sciences",
    "medical science": "Medical Sciences",
    "materials science": "Materials Science",
}

_FOS_CODE = re.compile(r"^\s*\d{2,4}\s+")
# DataCite mints a DOI for every arXiv deposit: 10.48550/arXiv.2411.16792
ARXIV_DOI = re.compile(r"^10\.48550/arxiv\.(\d{4}\.\d{4,5})(v\d+)?$", re.IGNORECASE)


def _clean_fos(value: str) -> str:
    stripped = _FOS_CODE.sub("", value.strip())
    key = stripped.lower()
    return FOS_LABELS.get(key, stripped[:1].upper() + stripped[1:] if stripped else value)


def _arxiv_id_from_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    match = ARXIV_DOI.match(doi.strip())
    return match.group(1) if match else None


class OpenaireError(Exception):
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


def _text(node: Any) -> str | None:
    """OpenAIRE scalars are {"$": "value"}; some are bare strings."""
    if node is None:
        return None
    if isinstance(node, str):
        value = node.strip()
        return value or None
    if isinstance(node, list):
        for item in node:
            found = _text(item)
            if found:
                return found
        return None
    if isinstance(node, dict):
        value = node.get("$")
        if isinstance(value, str) and value.strip():
            return " ".join(value.split())
    return None


def _as_list(value: Any) -> list:
    """OpenAIRE returns a bare object instead of a one-element list when there is
    exactly one author, pid, subject or link. Slicing that dict raises KeyError,
    so every list access goes through here."""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _main_title(result: dict[str, Any]) -> str | None:
    titles = _as_list(result.get("title"))
    for item in titles:
        if isinstance(item, dict) and item.get("@classid") == "main title":
            return _text(item)
    return _text(titles)


def _doi(result: dict[str, Any]) -> str | None:
    for pid in _as_list(result.get("pid")):
        if isinstance(pid, dict) and pid.get("@classid") == "doi":
            value = _text(pid)
            if value:
                return value if value.startswith("10.") else None
    return None


def _year(result: dict[str, Any]) -> int | None:
    for key in ("dateofacceptance", "relevantdate"):
        value = _text(result.get(key))
        if value and len(value) >= 4 and value[:4].isdigit():
            return int(value[:4])
    return None


def _venue(result: dict[str, Any]) -> VenueSignals | None:
    journal = result.get("journal")
    if isinstance(journal, dict):
        name = _text(journal)
        if name:
            return VenueSignals(name=name, type="journal", issn_l=journal.get("@issn") or None)

    # No journal: it came from a repository. Report that honestly.
    for node in _as_list(result.get("collectedfrom")):
        if isinstance(node, dict):
            name = _text(node.get("@name")) or _text(node)
            if name:
                return VenueSignals(name=name, type="repository")
        elif isinstance(node, str):
            return VenueSignals(name=node, type="repository")
    return None


def _access_right(result: dict[str, Any]) -> tuple[bool | None, str | None]:
    node = result.get("bestaccessright")
    code = node.get("@classid") if isinstance(node, dict) else None
    if not code:
        return None, None
    is_oa = str(code).upper() in {"OPEN", "OPEN SOURCE", "OPEN POSTPRINT"}
    labels = {
        "OPEN": "open access",
        "OPEN SOURCE": "open source",
        "OPEN POSTPRINT": "open postprint",
        "CLOSED": "closed access",
        "EMERGING": "under embargo",
        "RESTRICTED": "restricted",
    }
    return is_oa, labels.get(str(code).upper(), str(code).lower())


def _subjects(result: dict[str, Any]) -> tuple[str | None, list[str], list[str]]:
    """Returns (field, subfield, topics). FOS codes carry the discipline."""
    field: str | None = None
    keywords: list[str] = []
    for entry in _as_list(result.get("subject")):
        if not isinstance(entry, dict):
            continue
        classid = entry.get("@classid")
        value = _text(entry)
        if not value:
            continue
        if classid == "FOS":
            if field is None:
                field = _clean_fos(value)
        elif classid == "keyword" and value not in keywords:
            keywords.append(value)
    subfield = field
    return field, subfield, keywords[:8]


def _instance_urls(result: dict[str, Any]) -> list[str]:
    """Collect every URL attached to a record.

    OpenAIRE nests the web resources under `children[].result[].instance`, not
    at the top level, so a naive `result["instance"]` read always yields null.
    """
    urls: list[str] = []

    def harvest(node: Any) -> None:
        if not isinstance(node, dict):
            return
        instance = node.get("instance")
        candidates = instance if isinstance(instance, list) else [instance]
        for entry in candidates:
            if not isinstance(entry, dict):
                continue
            webresource = entry.get("webresource")
            links = webresource.get("url") if isinstance(webresource, dict) else None
            if links is None:
                links = entry.get("url")
            for link in _as_list(links):
                value = _text(link)
                if value and value.startswith(("http://", "https://")) and value not in urls:
                    urls.append(value)

    harvest(result)

    children = result.get("children")
    if isinstance(children, dict):
        for child in _as_list(children.get("result")):
            harvest(child)

    return urls


def result_to_paper(entry: dict[str, Any], index: int) -> Paper | None:
    if not isinstance(entry, dict):
        return None
    metadata = entry.get("metadata") or {}
    entity = metadata.get("oaf:entity") or {}
    result = entity.get("oaf:result") or {}
    if not isinstance(result, dict) or not result:
        return None

    title = _main_title(result)
    if not title:
        return None

    doi = _doi(result)
    authors: list[Author] = []
    for creator in _as_list(result.get("creator"))[:25]:
        if not isinstance(creator, dict):
            continue
        name = _text(creator)
        if name:
            authors.append(Author(name=name, orcid=creator.get("@orcid") or None))

    abstract = _text(result.get("description"))
    is_oa, oa_status = _access_right(result)
    field, subfield, keywords = _subjects(result)

    pid_any = None
    for pid in _as_list(result.get("pid")):
        if isinstance(pid, dict):
            pid_any = _text(pid)
            if pid_any:
                break

    urls = _instance_urls(result)
    pdf_url = next((u for u in urls if u.lower().split("?")[0].endswith(".pdf")), None)
    landing = next((u for u in urls if u != pdf_url), None)

    # arXiv deposits carry a DataCite DOI. That is enough to build a real arXiv
    # link, which beats a repository landing page the user has to hunt through.
    arxiv_id = _arxiv_id_from_doi(doi)
    if arxiv_id:
        landing = f"https://arxiv.org/abs/{arxiv_id}"
        pdf_url = pdf_url or f"https://arxiv.org/pdf/{arxiv_id}"

    if doi and doi.startswith("10.48550/arxiv."):
        venue_type = "repository"

    return Paper(
        id=f"openaire:{pid_any or doi or index}",
        source="openaire",
        doi=doi,
        title=title,
        abstract=abstract,
        has_abstract=abstract is not None,
        year=_year(result),
        publication_date=_text(result.get("dateofacceptance")),
        type="article",
        language=_text(result.get("language")),
        venue=_venue(result),
        # OpenAIRE publishes no citation count here. Left null on purpose;
        # Crossref fills what it can. Never substituted with zero.
        cited_by_count=None,
        authors=authors,
        author_count=len(authors) or None,
        field=field,
        subfield=subfield,
        topics=([subfield] if subfield else []) + keywords[:4],
        keywords=keywords,
        is_oa=is_oa,
        oa_status=oa_status,
        license=_text(result.get("publisher")),
        oa_version=None,
        oa_landing_page=landing,
        pdf_url=pdf_url,
        is_retracted=False,
        arxiv_id=arxiv_id,
    )


async def search_openaire(
    topic: str, *, per_page: int = 25, page: int = 1
) -> tuple[list[Paper], int | None]:
    params = {
        "keywords": topic,
        "format": "json",
        "size": max(1, min(per_page, 100)),
        "page": max(1, page),
    }
    # NOTE: do not add sortBy. Verified live -- the publications endpoint
    # rejects it outright with "'<field>' is not a sortable field" (400) for
    # score, relevance and bestaccessright alike. Results are relevance-ranked
    # by default, which is what we want.
    cache_key = cache.make_key("openaire:query", params)
    global last_served_from_cache
    hit = cache.get(cache_key)
    if hit is not None:
        payload, age = hit
        last_served_from_cache = True
    else:
        last_served_from_cache = False
        await _throttle()
        try:
            async with httpx.AsyncClient(
                timeout=TIMEOUT, follow_redirects=True,
                headers={"User-Agent": "paper-glance/1.0 (polite OpenAIRE client)"},
            ) as client:
                response = await client.get(API_URL, params=params)
        except httpx.HTTPError as exc:
            raise OpenaireError("network", f"Could not reach OpenAIRE: {exc}", status=502) from exc

        if response.status_code == 429:
            raise OpenaireError("rate_limited", "OpenAIRE rate limited this client.", status=429)
        if response.status_code >= 400:
            raise OpenaireError("upstream", f"OpenAIRE returned {response.status_code}.", status=502)
        try:
            payload = response.json()
        except ValueError as exc:
            raise OpenaireError("parse", f"OpenAIRE returned invalid JSON: {exc}", status=502) from exc
        cache.set(cache_key, payload, cache.WORKS_TTL, "openaire:query")

    header = ((payload.get("response") or {}).get("header") or {})
    total_raw = header.get("total")
    try:
        total = int(total_raw.get("$")) if isinstance(total_raw, dict) else int(total_raw)
    except (TypeError, ValueError):
        total = None

    container = (payload.get("response") or {}).get("results") or {}
    results = container.get("result") or []
    if isinstance(results, dict):
        results = [results]

    papers = []
    for index, entry in enumerate(results):
        paper = result_to_paper(entry, index)
        if paper:
            papers.append(paper)
    return papers, total
