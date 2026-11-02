"""OpenAIRE client — the reliable unmetered fallback.

Why OpenAIRE and not arXiv as the primary backstop: measured on the same
network, arXiv's `/api/query` returned `429 Rate exceeded` after a handful of
probes, while OpenAIRE returned 200 in 3.4s. arXiv's export endpoint is
genuinely flaky; OpenAIRE aggregates arXiv, Zenodo, HAL and institutional
repositories anyway, so it covers the same content more reliably.

OpenAIRE requires no API key and has no daily budget. Its own terms ask for
polite use at roughly one request per second.

The Graph response can include a citation indicator, but it is optional, so
Crossref fills missing DOI counts afterwards. That is the division of labour:
OpenAIRE for discovery, Crossref for impact.
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any

import httpx

from . import cache
from .models import Author, Paper, VenueSignals
from .sources import SourceResult

API_URL = "https://api.openaire.eu/graph/v3/research-products"

MIN_INTERVAL_SECONDS = 1.0
_last_request_at = 0.0
_lock = asyncio.Lock()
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


def _graph_text(value: Any) -> str | None:
    if isinstance(value, str):
        clean = " ".join(value.split()).strip()
        return clean or None
    if isinstance(value, dict):
        for key in ("value", "label", "fullName", "name", "surname", "url"):
            text = _graph_text(value.get(key))
            if text:
                return text
    return None


def _graph_pid(record: dict[str, Any], scheme: str) -> str | None:
    wanted = scheme.casefold()
    for pid in _as_list(record.get("pids")):
        if not isinstance(pid, dict):
            continue
        if str(pid.get("scheme") or "").casefold() == wanted:
            value = _graph_text(pid.get("value"))
            if value:
                return value
    for original in _as_list(record.get("originalIds")):
        value = _graph_text(original)
        if not value:
            continue
        if wanted == "doi" and value.lower().startswith("10."):
            return value
        if wanted == "arxiv" and (
            value.casefold().startswith("arxiv:")
            or "arxiv.org" in value.casefold()
        ):
            return value
    return None


def _graph_arxiv_id(value: str | None) -> str | None:
    if not value:
        return None
    clean = value.strip()
    clean = re.sub(r"^https?://arxiv\.org/(?:abs|pdf)/", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"^arxiv:", "", clean, flags=re.IGNORECASE)
    clean = clean.removesuffix(".pdf")
    clean = re.sub(r"v\d+$", "", clean, flags=re.IGNORECASE)
    return clean or None


def _graph_instances(record: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in _as_list(record.get("instances")) if isinstance(item, dict)]


def _graph_result_to_paper(entry: dict[str, Any], index: int) -> Paper | None:
    title = _graph_text(entry.get("mainTitle"))
    if not title:
        return None

    doi = _graph_pid(entry, "doi")
    arxiv_id = _graph_arxiv_id(_graph_pid(entry, "arxiv")) or _arxiv_id_from_doi(doi)
    instances = _graph_instances(entry)
    urls: list[str] = []
    for instance in instances:
        for url in _as_list(instance.get("urls")):
            text = _graph_text(url)
            if text and text.startswith(("http://", "https://")) and text not in urls:
                urls.append(text)
    pdf_url = next(
        (url for url in urls if url.casefold().split("?")[0].endswith(".pdf")),
        None,
    )
    landing = next((url for url in urls if url != pdf_url), None)
    if arxiv_id:
        landing = f"https://arxiv.org/abs/{arxiv_id}"
        pdf_url = pdf_url or f"https://arxiv.org/pdf/{arxiv_id}"

    authors: list[Author] = []
    for author in _as_list(entry.get("authors"))[:25]:
        if not isinstance(author, dict):
            continue
        name = _graph_text(author.get("fullName")) or _graph_text(author)
        if not name:
            continue
        pid = author.get("pid")
        orcid = None
        if isinstance(pid, dict):
            pid_id = pid.get("id")
            if isinstance(pid_id, dict) and str(pid_id.get("scheme") or "").casefold() == "orcid":
                orcid = _graph_text(pid_id.get("value"))
        authors.append(Author(name=name, orcid=orcid))

    venue = None
    container = entry.get("container")
    if isinstance(container, dict) and _graph_text(container.get("name")):
        venue = VenueSignals(
            name=_graph_text(container.get("name")),
            type="journal",
            issn_l=_graph_text(container.get("issnLinking")),
        )
    elif instances:
        hosted = instances[0].get("hostedby")
        hosted_name = _graph_text(hosted)
        if hosted_name:
            venue = VenueSignals(name=hosted_name, type="repository")
    if arxiv_id and venue is None:
        venue = VenueSignals(
            name="arXiv (Cornell University)",
            type="repository",
            is_preprint_repository=True,
        )
    if arxiv_id and venue is not None:
        venue.is_preprint_repository = True
    publisher = _graph_text(entry.get("publisher"))
    if venue is not None and publisher:
        venue.publisher = publisher

    subjects: list[str] = []
    field = None
    for item in _as_list(entry.get("subjects")):
        if not isinstance(item, dict):
            continue
        subject = item.get("subject") if isinstance(item.get("subject"), dict) else item
        scheme = str(subject.get("scheme") or "").casefold() if isinstance(subject, dict) else ""
        value = _graph_text(subject.get("value")) if isinstance(subject, dict) else None
        if not value:
            continue
        if scheme == "fos" and field is None:
            field = _clean_fos(value)
        elif scheme == "keyword":
            subjects.append(value)

    best_access = entry.get("bestAccessRight")
    access_label = _graph_text(best_access.get("label")) if isinstance(best_access, dict) else None
    is_oa: bool | None = None
    if access_label:
        is_oa = access_label.casefold() in {"open", "open source", "open postprint"}
    route = None
    license_text = None
    for instance in instances:
        access = instance.get("accessRight")
        if isinstance(access, dict):
            route = route or _graph_text(access.get("openAccessRoute"))
            instance_label = _graph_text(access.get("label"))
            if is_oa is None and instance_label:
                is_oa = instance_label.casefold() in {"open", "open source", "open postprint"}
        license_text = license_text or _graph_text(instance.get("license"))
    if is_oa is None and pdf_url:
        is_oa = True
    oa_status = route or (access_label.casefold() if access_label else None)

    publication_date = _graph_text(entry.get("publicationDate"))
    year = None
    if publication_date and len(publication_date) >= 4 and publication_date[:4].isdigit():
        year = int(publication_date[:4])

    cited_by_count = None
    indicators = entry.get("indicators")
    if isinstance(indicators, dict):
        impact = indicators.get("citationImpact")
        if isinstance(impact, dict) and isinstance(impact.get("citationCount"), int):
            cited_by_count = impact["citationCount"]

    language = entry.get("language")
    language_text = _graph_text(language.get("code")) if isinstance(language, dict) else _graph_text(language)
    instance = instances[0] if instances else {}
    instance_type = _graph_text(instance.get("type"))
    descriptions = _as_list(entry.get("descriptions"))
    abstract = _graph_text(descriptions[0]) if descriptions else None

    return Paper(
        id=f"openaire:{entry.get('id') or doi or index}",
        source="openaire",
        doi=doi,
        title=title,
        abstract=abstract,
        has_abstract=abstract is not None,
        year=year,
        publication_date=publication_date,
        type=(instance_type or "article").casefold(),
        language=language_text,
        venue=venue,
        cited_by_count=cited_by_count,
        citation_source="OpenAIRE" if cited_by_count is not None else None,
        authors=authors,
        author_count=len(authors) or None,
        field=field,
        subfield=field,
        topics=([field] if field else []) + subjects[:4],
        keywords=subjects[:8],
        is_oa=is_oa,
        oa_status=oa_status,
        license=license_text,
        oa_landing_page=landing,
        pdf_url=pdf_url,
        is_retracted=False,
        volume=_graph_text(container.get("vol")) if isinstance(container, dict) else None,
        issue=_graph_text(container.get("iss")) if isinstance(container, dict) else None,
        first_page=_graph_text(container.get("sp")) if isinstance(container, dict) else None,
        arxiv_id=arxiv_id,
        ar5iv_url=f"https://ar5iv.labs.arxiv.org/html/{arxiv_id}" if arxiv_id else None,
    )


def result_to_paper(entry: dict[str, Any], index: int) -> Paper | None:
    if not isinstance(entry, dict):
        return None
    if "mainTitle" in entry:
        return _graph_result_to_paper(entry, index)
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

    venue = _venue(result)
    if arxiv_id and venue is None:
        venue = VenueSignals(
            name="arXiv (Cornell University)",
            type="repository",
            is_preprint_repository=True,
        )
    if arxiv_id and venue is not None:
        venue.is_preprint_repository = True
    if arxiv_id and is_oa is None:
        is_oa = True
        oa_status = "green"

    publisher = _text(result.get("publisher"))
    if venue is not None and publisher and not venue.publisher:
        venue.publisher = publisher
    license_text = _text(result.get("license")) or _text(result.get("rights"))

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
        venue=venue,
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
        license=license_text,
        oa_version=None,
        oa_landing_page=landing,
        pdf_url=pdf_url,
        is_retracted=False,
        arxiv_id=arxiv_id,
    )


async def search_openaire(
    topic: str, *, per_page: int = 25, page: int = 1
) -> SourceResult:
    params = {
        "search": topic,
        "type": "publication",
        "pageSize": max(1, min(per_page, 100)),
        "page": max(1, page),
    }
    # Graph v3 uses relevance DESC by default. The old Search API accepted
    # ``keywords``/``size`` and is scheduled for removal, so use Graph's
    # supported parameter names.
    cache_key = cache.make_key("openaire:graph-query", params)
    served_from_cache = False
    hit = cache.get(cache_key)
    if hit is not None:
        payload, _ = hit
        served_from_cache = True
    else:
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
        cache.set(cache_key, payload, cache.WORKS_TTL, "openaire:graph-query")

    # Graph v3 returns ``header`` and ``results`` at the top level. Accept the
    # legacy wrapper while an older cached response is still around.
    header = (payload.get("header") or {}) if isinstance(payload, dict) else {}
    if not header and isinstance(payload, dict):
        header = ((payload.get("response") or {}).get("header") or {})
    total_raw = header.get("total")
    if total_raw is None:
        total_raw = header.get("numFound")
    try:
        total = int(total_raw.get("$")) if isinstance(total_raw, dict) else int(total_raw)
    except (TypeError, ValueError):
        total = None

    results = payload.get("results") if isinstance(payload, dict) else None
    if results is None and isinstance(payload, dict):
        container = (payload.get("response") or {}).get("results") or {}
        results = container.get("result") or []
    if isinstance(results, dict):
        results = [results]

    papers: list[Paper] = []
    for index, entry in enumerate(results):
        paper = result_to_paper(entry, index)
        if paper:
            papers.append(paper)
    return SourceResult(papers, total, served_from_cache)
