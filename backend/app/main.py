"""Paper Glance API.

Local-first, single user, bound to localhost. See README for why that
constraint is architectural rather than a preference.

Every endpoint is plain REST. No SSE: the original blueprint streamed progress
because it was downloading PDFs, and bulk PDF download was cut after measuring a
25% success rate. There is nothing left to stream.
"""

from __future__ import annotations

import asyncio
import re
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import arxiv as arxiv_mod
from . import cache
from . import crossref as crossref_mod
from . import doaj as doaj_mod
from . import epmc as epmc_mod
from . import hal as hal_mod
from . import export as export_mod
from . import inspire as inspire_mod
from . import openaire as openaire_mod
from . import openreview as openreview_mod
from . import store
from .insights import compute_glance
from .models import (
    Glance,
    GlanceRequest,
    Paper,
    SaveSetRequest,
    SavedSet,
    SearchMeta,
    SearchResponse,
)
from .hal import HalError
from .s2 import enrich_arxiv_papers
from .sources import FREE_CHAIN, SOURCE_DEADLINES, SOURCE_NAMES, SOURCE_SPECS

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

app = FastAPI(
    title="Paper Glance API",
    version="2.0.0",
    description="Search free scholarly literature and understand a set at a glance.",
)

# Source ids, display names and hard deadlines live in sources.py. Every entry
# there is free, keyless and unmetered.
#
# Deadlines are deliberately tight. arXiv is tightest because, when its shared
# pool is exhausted, it can burn internal retries for 60s+ before giving up. A
# fast "no" beats a slow "yes"; the other sources still contribute.
#
# Citation enrichment is a nice-to-have. It must never be the reason a search
# feels slow, so it gets a small slice of the budget and whatever it misses is
# simply reported as missing.
ENRICH_DEADLINE = 8.0


def _identity_keys(paper: Paper) -> set[str]:
    """Every key this record can be matched on.

    DOI is the only identifier all sources agree on, but a preprint frequently
    arrives from OpenAIRE with a DOI and from arXiv without one. Comparing on
    title whenever either side lacks a DOI is what collapses those into one row.
    """
    keys: set[str] = set()
    doi = (paper.doi or "").strip().lower()
    doi = doi.removeprefix("https://doi.org/").removeprefix("http://doi.org/").removeprefix("doi:")
    if doi.startswith("10."):
        keys.add("doi:" + doi)
    title = re.sub(r"[^a-z0-9]+", " ", (paper.title or "").lower()).strip()
    if title:
        keys.add("title:" + title[:120])
    if not keys:
        keys.add("id:" + paper.id)
    return keys


def _merge_duplicate(existing: Paper, incoming: Paper) -> None:
    """Fill gaps on the copy already kept, never overwrite real data.

    Sources disagree about which fields they publish. OpenAIRE may know the DOI
    but not the PDF; OpenReview may have the conference venue and direct PDF;
    arXiv may have the arXiv identifier. Keeping the first record's title and
    source, then filling only missing fields, preserves provenance while making
    the merged row more useful.
    """
    if incoming.pdf_url and not existing.pdf_url:
        existing.pdf_url = incoming.pdf_url
    if incoming.cited_by_count is not None and existing.cited_by_count is None:
        existing.cited_by_count = incoming.cited_by_count
        existing.citation_source = incoming.citation_source
    elif existing.cited_by_count is not None and existing.citation_source is None:
        # Provenance can arrive on the duplicate even when the number did not.
        existing.citation_source = incoming.citation_source
    if incoming.arxiv_id and not existing.arxiv_id:
        existing.arxiv_id = incoming.arxiv_id
        existing.ar5iv_url = incoming.ar5iv_url
    if incoming.doi and not existing.doi:
        existing.doi = incoming.doi
    if incoming.abstract and not existing.abstract:
        existing.abstract = incoming.abstract
        existing.has_abstract = True
    if incoming.authors and not existing.authors:
        existing.authors = incoming.authors
    if incoming.author_count and not existing.author_count:
        existing.author_count = incoming.author_count
    if incoming.year is not None and existing.year is None:
        existing.year = incoming.year
    if incoming.publication_date and not existing.publication_date:
        existing.publication_date = incoming.publication_date

    # A repository stub is weaker than a real journal or conference venue.
    if incoming.venue and (
        existing.venue is None
        or (existing.venue.type == "repository" and incoming.venue.type != "repository")
    ):
        existing.venue = incoming.venue

    if incoming.oa_landing_page and not existing.oa_landing_page:
        existing.oa_landing_page = incoming.oa_landing_page
    if incoming.license and not existing.license:
        existing.license = incoming.license
    if existing.is_oa is None and incoming.is_oa is not None:
        existing.is_oa = incoming.is_oa
    if incoming.oa_status and not existing.oa_status:
        existing.oa_status = incoming.oa_status
    if incoming.oa_version and not existing.oa_version:
        existing.oa_version = incoming.oa_version
    if incoming.keywords and not existing.keywords:
        existing.keywords = incoming.keywords
    if incoming.topics and not existing.topics:
        existing.topics = incoming.topics
    if incoming.subfield and not existing.subfield:
        existing.subfield = incoming.subfield
    if incoming.field and not existing.field:
        existing.field = incoming.field
    if incoming.domain and not existing.domain:
        existing.domain = incoming.domain
    if incoming.volume and not existing.volume:
        existing.volume = incoming.volume
    if incoming.issue and not existing.issue:
        existing.issue = incoming.issue
    if incoming.first_page and not existing.first_page:
        existing.first_page = incoming.first_page
    if incoming.is_retracted:
        existing.is_retracted = True


def _interleave_by_source(papers: list[Paper]) -> list[Paper]:
    """Round-robin the sources so one broad aggregator cannot fill the page.

    Each source already ranks its own results. There is no honest way to
    compare relevance scores across unrelated APIs, but taking one result from
    each source before taking a second from any of them is a fair, predictable
    compromise. The alternative -- concatenating source by source -- means the
    first source can hide every new source on page one.
    """
    buckets: dict[str, list[Paper]] = {}
    for paper in papers:
        buckets.setdefault(paper.source, []).append(paper)

    order = [source for source in FREE_CHAIN if source in buckets]
    order.extend(source for source in buckets if source not in order)

    out: list[Paper] = []
    rank = 0
    while len(out) < len(papers):
        added = False
        for source in order:
            bucket = buckets[source]
            if rank < len(bucket):
                out.append(bucket[rank])
                added = True
        if not added:
            break
        rank += 1
    return out


def _order_papers(papers: list[Paper], sort: str) -> list[Paper]:
    """Apply the requested order across all sources, not inside each one."""
    if sort == "citations":
        # Known citation counts first, highest first. Null is not zero.
        return sorted(
            papers,
            key=lambda paper: (
                paper.cited_by_count is not None,
                paper.cited_by_count or 0,
            ),
            reverse=True,
        )
    if sort == "recent":
        return sorted(
            papers,
            key=lambda paper: (
                paper.year is not None,
                paper.year or 0,
                paper.publication_date or "",
            ),
            reverse=True,
        )
    return _interleave_by_source(papers)


# Optional contact address for the polite pools. Not a key, not an account.
CONTACT = os.getenv("CONTACT_EMAIL") or None

# The blueprint used allow_origins=["*"] together with allow_credentials=True.
# Starlette resolves that combination by reflecting the request Origin and
# sending Access-Control-Allow-Credentials, which lets any site the user visits
# read this API. Credentials are not needed here, so both are tightened.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)

# Derived, not hardcoded. The frontend computes this from the browser clock; if
# the backend pinned a literal year the two would disagree and a search for
# "2027" would be rejected on the server and accepted on the client.
CURRENT_YEAR = datetime.now(timezone.utc).year


@app.exception_handler(HalError)
async def hal_error_handler(_: Request, exc: HalError) -> JSONResponse:
    status = exc.status if exc.status < 500 else 502
    return JSONResponse(
        status_code=status,
        content={"error": {"kind": exc.kind, "message": exc.message, "detail": None}},
    )


@app.exception_handler(arxiv_mod.ArxivError)
async def arxiv_error_handler(_: Request, exc: arxiv_mod.ArxivError) -> JSONResponse:
    status = exc.status if exc.status < 500 else 502
    return JSONResponse(
        status_code=status,
        content={"error": {"kind": exc.kind, "message": exc.message, "detail": None}},
    )


@app.exception_handler(openaire_mod.OpenaireError)
async def openaire_error_handler(_: Request, exc: openaire_mod.OpenaireError) -> JSONResponse:
    status = exc.status if exc.status < 500 else 502
    return JSONResponse(
        status_code=status,
        content={"error": {"kind": exc.kind, "message": exc.message, "detail": None}},
    )


@app.exception_handler(epmc_mod.EpmcError)
async def epmc_error_handler(_: Request, exc: epmc_mod.EpmcError) -> JSONResponse:
    status = exc.status if exc.status < 500 else 502
    return JSONResponse(
        status_code=status,
        content={"error": {"kind": exc.kind, "message": exc.message, "detail": None}},
    )


@app.exception_handler(doaj_mod.DoajError)
async def doaj_error_handler(_: Request, exc: doaj_mod.DoajError) -> JSONResponse:
    status = exc.status if exc.status < 500 else 502
    return JSONResponse(
        status_code=status,
        content={"error": {"kind": exc.kind, "message": exc.message, "detail": None}},
    )


@app.exception_handler(openreview_mod.OpenReviewError)
async def openreview_error_handler(
    _: Request, exc: openreview_mod.OpenReviewError
) -> JSONResponse:
    status = exc.status if exc.status < 500 else 502
    return JSONResponse(
        status_code=status,
        content={"error": {"kind": exc.kind, "message": exc.message, "detail": None}},
    )


@app.exception_handler(inspire_mod.InspireError)
async def inspire_error_handler(_: Request, exc: inspire_mod.InspireError) -> JSONResponse:
    status = exc.status if exc.status < 500 else 502
    return JSONResponse(
        status_code=status,
        content={"error": {"kind": exc.kind, "message": exc.message, "detail": None}},
    )


def _papers_from_payload(raw: list[dict]) -> list[Paper]:
    out: list[Paper] = []
    for item in raw:
        try:
            out.append(Paper.model_validate(item))
        except Exception:
            continue  # Skip malformed records rather than failing the whole set.
    return out


async def _enrich_papers(
    papers: list[Paper], limit: int | None = None
) -> tuple[int, int]:
    """Fill gaps from sources that lack them. Returns (citations_added, retractions_found).

    Never fails a search, and never dominates its response time. Semantic Scholar
    was measured taking ~7s per arXiv paper, so a 10-paper result set could add
    70 seconds. It is capped twice: a global deadline here, and a per-request
    timeout inside the client.

    `limit` matters. A seven-source merge can produce ~175 rows; trying to
    enrich all of them under a six-second deadline meant the DOI batch timed out
    and even visible papers were left with no count. The caller passes a small
    multiple of per_page, in interleaved order, so the rows the user will see
    are enriched first.

    Every addition is gap-filling only: a real citation count is never overwritten.
    """
    candidates = _interleave_by_source(papers)
    if limit is not None:
        candidates = candidates[:max(1, limit)]

    citations_added = 0
    retractions_found = 0

    try:
        # 1. Crossref, for any paper with a DOI. Cheap and reliable.
        dois = [p.doi for p in candidates if p.doi]
        if dois:
            records = await asyncio.wait_for(
                crossref_mod.fetch_citations_and_venues(dois, CONTACT), timeout=6.0
            )
            for paper in candidates:
                if not paper.doi:
                    continue
                key = paper.doi.strip().lower()
                key = key.removeprefix("https://doi.org/").removeprefix("http://doi.org/")
                record = records.get(key)
                if not record:
                    continue
                if paper.cited_by_count is None and record.get("cited_by_count") is not None:
                    paper.cited_by_count = record["cited_by_count"]
                    paper.citation_source = "Crossref"
                    citations_added += 1
                venue = record.get("venue")
                if venue is not None and (
                    paper.venue is None
                    or not paper.venue.name
                    or paper.venue.name == "arXiv (Cornell University)"
                ):
                    paper.venue = venue
                # Crossref reports a retraction in `update-to`. Without this the
                # flag is dead code and the retraction banner can never fire.
                if record.get("is_retracted"):
                    paper.is_retracted = True
                    retractions_found += 1
    except (asyncio.TimeoutError, Exception):
        pass  # enrichment is optional, never fatal

    # 2. Crossref by exact title, for records with no DOI (OpenReview, some
    #    arXiv) or a DOI Crossref did not return. This is keyless and finds the
    #    published version, which is often where the citation count lives.
    #
    #    Interleave first so one source cannot consume the whole fallback budget.
    try:
        missing_titles = [
            paper for paper in candidates
            if paper.cited_by_count is None and paper.title
        ][:8]
        if missing_titles:
            title_records = await asyncio.wait_for(
                crossref_mod.fetch_citations_by_title(
                    [paper.title for paper in missing_titles], CONTACT
                ),
                timeout=5.0,
            )
            for paper in missing_titles:
                record = title_records.get(crossref_mod.title_key(paper.title))
                if not record:
                    continue
                before_count = paper.cited_by_count
                was_retracted = paper.is_retracted
                crossref_mod.apply_to_paper(paper, record)
                if before_count is None and paper.cited_by_count is not None:
                    citations_added += 1
                if not was_retracted and paper.is_retracted:
                    retractions_found += 1
    except (asyncio.TimeoutError, Exception):
        pass  # enrichment is optional, never fatal

    # 3. Semantic Scholar by arXiv ID. Many arXiv preprints have no DOI, so
    #    Crossref cannot help them. This is what puts a citation count on them.
    #    Interleave so a merged OpenAIRE row with an arXiv ID is not skipped.
    try:
        citations_added += await asyncio.wait_for(
            enrich_arxiv_papers(candidates),
            timeout=ENRICH_DEADLINE,
        )
    except Exception:
        pass  # a partial or missing enrichment is fine; the data is optional

    return citations_added, retractions_found


@app.get("/api/health")
async def health() -> dict:
    cache_stats = cache.stats()
    return {
        "status": "ok",
        "contact_configured": bool(CONTACT),
        "cost": "none — every source is keyless and unmetered",
        "cache": cache_stats,
        "sources": [
            {
                "id": spec.id,
                "name": spec.name,
                "position": position,
                "pdfs": spec.pdfs,
                "note": spec.note,
                "metered": spec.metered,
            }
            for position, spec in enumerate(SOURCE_SPECS, start=1)
        ],
        "helpers": [
            {"name": "Crossref", "note": "Fills citation counts from DOIs"},
            {"name": "Semantic Scholar", "note": "Fills citation counts and PDFs for arXiv papers, which have no DOI"},
            {"name": "ar5iv", "note": "Free HTML of any arXiv paper"},
        ],
        "storage": store.stats(),
    }


@app.post("/api/cache/clear")
async def clear_cache() -> dict:
    return {"removed": cache.clear()}


@app.get("/api/search", response_model=SearchResponse)
async def search(
    topic: str = Query(..., min_length=2, max_length=300, description="Research topic"),
    min_year: int | None = Query(None, ge=1800, le=CURRENT_YEAR),
    max_year: int | None = Query(None, ge=1800, le=CURRENT_YEAR),
    sort: str = Query("relevance", pattern="^(relevance|citations|recent)$"),
    per_page: int = Query(25, ge=1, le=100),
    page: int = Query(1, ge=1, le=400),
    oa_only: bool = Query(True),
    pdf_only: bool = Query(False, description="Only papers with a directly downloadable PDF"),
    work_type: str = Query("any", pattern="^(any|published|journal)$",
                           description="any | published (excludes preprints) | journal articles only"),
    source: str = Query(
        "all",
        pattern="^(all|openaire|openreview|hal|arxiv|inspire|epmc|doaj)$",
        description="all walks the chain; the rest pin one source.",
    ),
) -> SearchResponse:
    if min_year and max_year and min_year > max_year:
        raise HTTPException(status_code=400, detail="min_year cannot exceed max_year")

    started = time.perf_counter()

    # Search cache: return previously fetched page results instantly
    search_params = {
        "topic": " ".join(topic.strip().lower().split()),
        "min_year": min_year,
        "max_year": max_year,
        "sort": sort,
        "per_page": per_page,
        "page": page,
        "oa_only": oa_only,
        "pdf_only": pdf_only,
        "work_type": work_type,
        "source": source,
        # Changing the source registry or cross-source ordering must invalidate
        # old merged responses, otherwise a cached page can outlive the code.
        "sources": FREE_CHAIN,
        "ordering": "source-interleave-v1",
    }
    # v3 invalidates search responses cached before citation provenance was
    # complete. Source caches remain warm.
    search_cache_key = cache.make_key("api:search:v3", search_params)
    cached_search = cache.get(search_cache_key)
    if cached_search is not None:
        payload, _ = cached_search
        if isinstance(payload, dict):
            if "meta" in payload and isinstance(payload["meta"], dict):
                payload["meta"]["served_from_cache"] = True
                payload["meta"]["took_ms"] = int((time.perf_counter() - started) * 1000)
            return SearchResponse.model_validate(payload)

    papers: list[Paper] = []
    total: int | None = None
    used_source = FREE_CHAIN[0]
    fallback_reason: str | None = None
    citations_resolved = 0

    def _filter_generic(found: list[Paper]) -> list[Paper]:
        if min_year:
            found = [p for p in found if p.year is None or p.year >= min_year]
        if max_year:
            found = [p for p in found if p.year is None or p.year <= max_year]
        if work_type == "published":
            found = [p for p in found if (p.venue.type if p.venue else None) != "repository"]
        if work_type == "journal":
            found = [p for p in found if p.venue and p.venue.type == "journal"]
        return found

    async def query_openaire() -> tuple[list[Paper], int | None]:
        found, found_total = await openaire_mod.search_openaire(
            topic.strip(), per_page=per_page, page=page
        )
        if oa_only:
            found = [p for p in found if p.is_oa is not False]
        return _filter_generic(found), found_total

    async def query_hal() -> tuple[list[Paper], int | None]:
        found, found_total = await hal_mod.search_hal(
            topic.strip(), per_page=per_page, page=page
        )
        return _filter_generic(found), found_total

    async def query_arxiv() -> tuple[list[Paper], int | None]:
        found, found_total = await arxiv_mod.search_arxiv(
            topic.strip(), per_page=per_page, page=page, sort=sort
        )
        return _filter_generic(found), found_total

    async def query_epmc() -> tuple[list[Paper], int | None]:
        found, found_total = await epmc_mod.search_epmc(
            topic.strip(), per_page=per_page, page=page
        )
        if oa_only:
            found = [p for p in found if p.is_oa is not False]
        return _filter_generic(found), found_total

    async def query_doaj() -> tuple[list[Paper], int | None]:
        found, found_total = await doaj_mod.search_doaj(
            topic.strip(), per_page=per_page, page=page
        )
        return _filter_generic(found), found_total

    async def query_openreview() -> tuple[list[Paper], int | None]:
        found, found_total = await openreview_mod.search_openreview(
            topic.strip(), per_page=per_page, page=page, sort=sort
        )
        return _filter_generic(found), found_total

    async def query_inspire() -> tuple[list[Paper], int | None]:
        found, found_total = await inspire_mod.search_inspire(
            topic.strip(), per_page=per_page, page=page, sort=sort
        )
        if oa_only:
            found = [p for p in found if p.is_oa is not False]
        return _filter_generic(found), found_total

    runners = {
        "openaire": query_openaire,
        "openreview": query_openreview,
        "hal": query_hal,
        "arxiv": query_arxiv,
        "inspire": query_inspire,
        "epmc": query_epmc,
        "doaj": query_doaj,
    }
    error_types = (
        openaire_mod.OpenaireError,
        openreview_mod.OpenReviewError,
        hal_mod.HalError,
        arxiv_mod.ArxivError,
        inspire_mod.InspireError,
        epmc_mod.EpmcError,
        doaj_mod.DoajError,
    )
    cache_flags = {
        "openaire": lambda: openaire_mod.last_served_from_cache,
        "openreview": lambda: openreview_mod.last_served_from_cache,
        "hal": lambda: hal_mod.last_served_from_cache,
        "epmc": lambda: epmc_mod.last_served_from_cache,
        "doaj": lambda: doaj_mod.last_served_from_cache,
        "arxiv": lambda: arxiv_mod.last_served_from_cache,
        "inspire": lambda: inspire_mod.last_served_from_cache,
    }

    plan = [source] if source in runners else list(FREE_CHAIN)

    attempts: list[str] = []

    if len(plan) == 1:
        # One source pinned: report its own failure honestly.
        name = plan[0]
        try:
            papers, total = await asyncio.wait_for(
                runners[name](), timeout=SOURCE_DEADLINES.get(name, 25.0)
            )
            used_source = name
        except asyncio.TimeoutError:
            raise HTTPException(
                status_code=504,
                detail=f"{SOURCE_NAMES.get(name, name)} did not respond in time.",
            )
        except error_types as exc:
            raise exc
        except HTTPException:
            raise
        except Exception as exc:
            # A pinned source is asked to fail honestly rather than silently
            # return someone else's results, so this does raise. But it raises a
            # clean 502 naming the cause instead of letting an adapter's
            # AttributeError or JSONDecodeError escape as an opaque 500 with a
            # traceback the user cannot act on.
            raise HTTPException(
                status_code=502,
                detail=(
                    f"{SOURCE_NAMES.get(name, name)} returned something this app "
                    f"could not read ({type(exc).__name__})."
                ),
            ) from exc
    else:
        # Query every source at once and merge. Two reasons:
        #   * wall time is the slowest source, not the sum of them
        #   * the sources are complementary -- OpenAIRE is broadest but has the
        #     weakest direct PDFs, while HAL, arXiv and DOAJ hand out PDFs
        #     directly. First-wins was returning the broadest set and the
        #     fewest downloadable papers, which is the opposite of useful.
        async def run(name: str):
            try:
                found, found_total = await asyncio.wait_for(
                    runners[name](), timeout=SOURCE_DEADLINES.get(name, 25.0)
                )
                return name, found, found_total, None
            except asyncio.TimeoutError:
                return name, [], None, f"{name}: timed out"
            except error_types as exc:
                return name, [], None, f"{name}: {getattr(exc, 'kind', 'error')}"
            except Exception as exc:
                # Catch-all, and it is load-bearing. Without it, any exception an
                # adapter raises that is NOT one of the typed source errors --
                # a json.JSONDecodeError on a truncated body, an AttributeError
                # on a field an upstream quietly renamed, an IndexError in a
                # parser -- escapes run(), escapes asyncio.gather, and surfaces
                # as an opaque HTTP 500 that sinks the whole search. One flaky
                # field name at one upstream took down every source at once.
                #
                # The failure is still reported, in meta.fallback_reason, so this
                # degrades instead of hiding: the user sees which source failed
                # and gets results from the other four.
                return name, [], None, f"{name}: {type(exc).__name__} while reading the response"

        results = await asyncio.gather(*(run(name) for name in plan))

        merged: list[Paper] = []
        seen: set[str] = set()
        contributing: list[str] = []

        for name, found, found_total, problem in results:
            if problem:
                attempts.append(problem)
                continue
            if not found:
                continue
            contributing.append(name)
            total = max(total or 0, found_total or 0)
            for paper in found:
                keys = _identity_keys(paper)
                if keys & seen:
                    # Same paper from another source. Keep the first record
                    # (its provenance and title), but fill missing fields from
                    # the duplicate so a PDF or venue from one source is not
                    # lost because another source answered first.
                    for existing in merged:
                        if _identity_keys(existing) & keys:
                            _merge_duplicate(existing, paper)
                            break
                    continue
                seen |= keys
                merged.append(paper)

        papers = merged
        used_source = "+".join(contributing) if contributing else (plan[0] if plan else "openaire")
        if not papers and attempts:
            fallback_reason = "; ".join(attempts)

    if papers and attempts:
        fallback_reason = "; ".join(attempts)

    for paper in papers:
        if paper.source not in SOURCE_NAMES:
            paper.source = used_source.split("+")[0]

    citations_resolved, retractions_found = await _enrich_papers(
        papers, limit=min(max(per_page * 2, 20), 100)
    )

    # Applied after enrichment, so a PDF found by Semantic Scholar counts.
    if pdf_only:
        papers = [p for p in papers if p.pdf_url]

    # Order across sources before slicing. Without this, the first source in the
    # chain fills the page and the new sources are invisible in all-source mode.
    papers = _order_papers(papers, sort)

    # Enforce per_page so the response strictly respects the requested page size
    papers = papers[:per_page]

    search_response = SearchResponse(
        papers=papers,
        meta=SearchMeta(
            topic=topic.strip(),
            total_available=total,
            returned=len(papers),
            page=page,
            per_page=per_page,
            sort=sort,
            took_ms=int((time.perf_counter() - started) * 1000),
            source=used_source,
            served_from_cache=any(
                cache_flags.get(n, lambda: False)() for n in contributing
            ) if len(plan) > 1 else cache_flags.get(used_source, lambda: False)(),
            fallback_reason=fallback_reason,
            citations_resolved=citations_resolved,
            retractions_found=retractions_found,
        ),
        glance=compute_glance(papers) if papers else None,
    )
    cache.set(search_cache_key, search_response.model_dump(), ttl=cache.WORKS_TTL, namespace="api:search:v3")
    return search_response

@app.post("/api/glance", response_model=Glance)
async def glance(payload: GlanceRequest) -> Glance:
    """Compute set-level insight for an arbitrary paper list, saved or not."""
    return compute_glance(_papers_from_payload(payload.papers))


@app.get("/api/sets")
async def list_sets() -> dict:
    return {"sets": store.list_sets()}


@app.post("/api/sets", response_model=SavedSet, status_code=201)
async def create_set(payload: SaveSetRequest) -> SavedSet:
    papers = _papers_from_payload(payload.papers)
    if not papers:
        raise HTTPException(status_code=400, detail="No valid papers in payload.")
    return store.save_set(payload.name, payload.query, [p.model_dump() for p in papers])


@app.get("/api/sets/{set_id}")
async def get_set(set_id: str) -> dict:
    found = store.get_set(set_id)
    if not found:
        raise HTTPException(status_code=404, detail="Set not found.")
    return {
        "id": found.id,
        "name": found.name,
        "query": found.query,
        "created_at": found.created_at,
        "papers": [p.model_dump() for p in found.papers],
        "glance": compute_glance(found.papers).model_dump(),
    }


@app.patch("/api/sets/{set_id}", response_model=SavedSet)
async def rename_set(set_id: str, payload: dict) -> SavedSet:
    updated = store.update_set(set_id, payload.get("name"))
    if not updated:
        raise HTTPException(status_code=404, detail="Set not found.")
    return updated


@app.delete("/api/sets/{set_id}")
async def delete_set(set_id: str) -> dict:
    if not store.delete_set(set_id):
        raise HTTPException(status_code=404, detail="Set not found.")
    return {"deleted": set_id}


@app.get("/api/sets/{set_id}/export")
async def export_set(set_id: str, format: str = Query("bibtex", pattern="^(bibtex|ris|csv|md)$")):
    found = store.get_set(set_id)
    if not found:
        raise HTTPException(status_code=404, detail="Set not found.")
    papers = found.papers
    safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in found.name).strip("_") or "papers"

    if format == "bibtex":
        return Response(
            export_mod.to_bibtex(papers),
            media_type="application/x-bibtex",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}.bib"'},
        )
    if format == "ris":
        return Response(
            export_mod.to_ris(papers),
            media_type="application/x-research-info-systems",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}.ris"'},
        )
    if format == "csv":
        return Response(
            export_mod.to_csv(papers),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}.csv"'},
        )
    return Response(
        export_mod.markdown_note(papers, compute_glance(papers)),
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.md"'},
    )


# PDFs are served straight from the source that hosts them, so there is no
# proxy endpoint and therefore no path-traversal surface. The original blueprint
# had /api/pdf/{filename} joining a user string onto a directory -- removed.


# Serve the built frontend when it exists, so `uvicorn` alone can host the app.
_DIST = BASE_DIR.parent / "frontend" / "dist"
if _DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found.")
        candidate = _DIST / full_path
        if full_path and candidate.is_file() and _DIST in candidate.resolve().parents:
            return FileResponse(candidate)
        return FileResponse(_DIST / "index.html")
