"""HAL client — French open archive. Keyless, and serves direct PDFs.

Added because it answers the question "where can I actually download this PDF"
better than the aggregators do. HAL's `fileMain_s` field is a direct link to the
author-deposited file, and `files_s` lists every attachment. No key, no budget,
no signup.

Strongest source in the chain for French and European CS/ML research, which
includes a large volume of image-processing and machine-learning work.

Free, keyless. One request per second is plenty polite.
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

API_URL = "https://api.archives-ouvertes.fr/search/"

FIELDS = ",".join([
    "title_s", "abstract_s", "authFullName_s", "producedDateY_i", "uri_s",
    "fileMain_s", "files_s", "doiId_s", "citationFull_s", "labStructName_s",
    "journalTitle_s", "keyword_s", "docType_s", "halId_s", "linkExtUrl_s",
    "domain_s", "producedDate_s", "page_s", "volume_s", "issue_s",
])

MIN_INTERVAL_SECONDS = 1.0
_last_request_at = 0.0
_lock = asyncio.Lock()
TIMEOUT = httpx.Timeout(30.0, connect=10.0)

# HAL document types that are papers, as opposed to reports, books or software.
PAPER_TYPES = {"ART", "COMM", "CONF", "THSE", "PREPRINT", "OUV", "COUV", "ARTPRE"}

# HAL ships FOS (Fields of Science) terms in keyword_s prefixed "FOS ".
_FOS_PREFIX = re.compile(r"^FOS\s+", re.IGNORECASE)
_FOS_LABELS = {
    "computer and information sciences": "Computer Science",
    "computer science": "Computer Science",
    "electrical engineering": "Electrical Engineering",
    "engineering": "Engineering",
    "information engineering": "Information Engineering",
    "image processing": "Image Processing",
    "computer vision": "Computer Vision",
    "artificial intelligence": "Artificial Intelligence",
    "machine learning": "Machine Learning",
    "physics": "Physics",
    "mathematics": "Mathematics",
    "biology": "Biology",
    "chemistry": "Chemistry",
    "materials science": "Materials Science",
    "medicine": "Medicine",
}

# HAL's own discipline tree (domain_s like "0.info" / "1.info.info-ai"). Most
# deposits carry no FOS keyword, so the top-level domain is the fallback row.
_DOMAIN_LABELS = {
    "info": "Computer Science", "math": "Mathematics", "phys": "Physics",
    "spi": "Engineering Sciences", "sdv": "Life Sciences", "chim": "Chemistry",
    "sde": "Environmental Sciences", "sdu": "Earth and Planetary Sciences",
    "shs": "Humanities and Social Sciences", "stat": "Statistics",
    "scco": "Cognitive Science", "qfin": "Quantitative Finance",
    "nlin": "Nonlinear Sciences", "stic": "Information Sciences",
}


def _domain(values: Any) -> str | None:
    for raw in values if isinstance(values, list) else []:
        if isinstance(raw, str) and raw.startswith("0."):
            label = _DOMAIN_LABELS.get(raw[2:])
            if label:
                return label
    return None


class HalError(Exception):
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


def _first(value: Any) -> Any:
    if isinstance(value, list):
        return value[0] if value else None
    return value


def _text(value: Any) -> str | None:
    value = _first(value)
    if isinstance(value, str) and value.strip():
        return " ".join(value.split())
    return None


def _clean_fos(term: str) -> str:
    stripped = _FOS_PREFIX.sub("", term).strip()
    key = stripped.lower()
    if key in _FOS_LABELS:
        return _FOS_LABELS[key]
    return stripped[:1].upper() + stripped[1:] if stripped else term


def _keywords(values: Any) -> tuple[str | None, list[str]]:
    if not isinstance(values, list):
        return None, []
    subfield = None
    plain: list[str] = []
    for raw in values:
        if not isinstance(raw, str) or not raw.strip():
            continue
        if _FOS_PREFIX.match(raw):
            label = _clean_fos(raw)
            if subfield is None:
                subfield = label
        else:
            plain.append(raw.strip())
    return subfield, plain[:8]


def _pdf_url(doc: dict[str, Any]) -> str | None:
    """fileMain_s is HAL's direct link to the deposited document."""
    main = doc.get("fileMain_s")
    if isinstance(main, str) and main.startswith("http"):
        return main
    files = doc.get("files_s")
    if isinstance(files, list):
        for url in files:
            if isinstance(url, str) and url.lower().endswith(".pdf"):
                return url
    if isinstance(files, str) and files.startswith("http"):
        return files
    return None


def result_to_paper(doc: dict[str, Any], index: int) -> Paper | None:
    if not isinstance(doc, dict):
        return None
    title = _text(doc.get("title_s"))
    if not title:
        return None

    authors: list[Author] = []
    raw_authors = doc.get("authFullName_s")
    if isinstance(raw_authors, list):
        for name in raw_authors[:25]:
            if isinstance(name, str) and name.strip():
                authors.append(Author(name=name.strip()))
    elif isinstance(raw_authors, str) and raw_authors.strip():
        authors.append(Author(name=raw_authors.strip()))

    institutions = [
        s for s in (doc.get("labStructName_s") or []) if isinstance(s, str)
    ][:3]
    for author in authors:
        author.institutions = institutions

    journal = _text(doc.get("journalTitle_s"))
    venue = None
    if journal:
        venue = VenueSignals(name=journal, type="journal")
    elif _text(doc.get("uri_s")):
        # No journal: deposited in a repository, so a preprint or report.
        venue = VenueSignals(name="HAL (open archive)", type="repository", is_oa=True)

    subfield, keywords = _keywords(doc.get("keyword_s"))
    subfield = subfield or _domain(doc.get("domain_s"))
    doc_type = _text(doc.get("docType_s"))

    abstract = _text(doc.get("abstract_s"))

    year = doc.get("producedDateY_i")
    try:
        year = int(year) if year is not None else None
    except (TypeError, ValueError):
        year = None

    # HAL does not publish citation counts. Crossref fills them from the DOI.
    return Paper(
        id=f"hal:{_text(doc.get('halId_s')) or _text(doc.get('uri_s')) or index}",
        source="hal",
        doi=_text(doc.get("doiId_s")),
        title=title,
        abstract=abstract,
        has_abstract=abstract is not None,
        year=year,
        publication_date=_text(doc.get("producedDate_s")),
        type="article" if doc_type == "ART" else (doc_type or "article"),
        language=None,
        venue=venue,
        cited_by_count=None,
        authors=authors,
        author_count=len(authors) or None,
        subfield=subfield,
        topics=([subfield] if subfield else []) + keywords[:3],
        keywords=keywords,
        is_oa=True,
        oa_status="green",
        license=None,
        oa_version="acceptedVersion" if doc_type in ("ART", "COMM", "CONF") else None,
        oa_landing_page=_text(doc.get("uri_s")),
        pdf_url=_pdf_url(doc),
        is_retracted=False,
        volume=_text(doc.get("volume_s")),
        issue=_text(doc.get("issue_s")),
        first_page=_text(doc.get("page_s")),
    )


def _is_paper(doc: dict[str, Any]) -> bool:
    doc_type = doc.get("docType_s")
    if isinstance(doc_type, str):
        return doc_type in PAPER_TYPES
    return True


async def search_hal(topic: str, *, per_page: int = 25, page: int = 1) -> SourceResult:
    served_from_cache = False
    rows = max(10, min(per_page * 2, 100))  # over-fetch, then drop non-papers
    params = {
        "q": topic,
        "rows": rows,
        "start": max(0, (page - 1) * per_page),
        "fl": FIELDS,
        "wt": "json",
        "sort": "producedDateY_i desc",
    }
    cache_key = cache.make_key("hal:query", params)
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
            raise HalError("network", f"Could not reach HAL: {exc}", status=502) from exc

        if response.status_code >= 400:
            raise HalError("upstream", f"HAL returned {response.status_code}.", status=502)
        try:
            payload = response.json()
        except ValueError as exc:
            raise HalError("parse", f"HAL returned invalid JSON: {exc}", status=502) from exc
        cache.set(cache_key, payload, cache.WORKS_TTL, "hal:query")

    response_block = payload.get("response") or {}
    try:
        total = int(response_block.get("numFound"))
    except (TypeError, ValueError):
        total = None

    papers = []
    for index, doc in enumerate(response_block.get("docs") or []):
        if not _is_paper(doc):
            continue
        paper = result_to_paper(doc, index)
        if paper:
            papers.append(paper)
        if len(papers) >= per_page:
            break
    return SourceResult(papers, total, served_from_cache)
