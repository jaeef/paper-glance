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
from . import openaire as openaire_mod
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

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

app = FastAPI(
    title="Paper Glance API",
    version="2.0.0",
    description="Search free scholarly literature and understand a set at a glance.",
)

# Hard per-source deadlines, in seconds. A search must never hang because one
# upstream is slow.
#
# arXiv is tight on purpose. Measured: when its shared pool is exhausted it burns
# its internal retries for 60s+ before giving up, which is far too long to make
# someone wait. Cutting it short loses arXiv results in that situation, which is
# the correct trade -- a fast "no" beats a slow "yes". Its 3s politeness rule
# also means a cold arXiv request often needs 5-10s on its own.
SOURCE_DEADLINES = {
    "openaire": 25.0, "hal": 20.0, "arxiv": 14.0, "epmc": 20.0, "doaj": 18.0,
}

# Citation enrichment is a nice-to-have. It must never be the reason a search
# feels slow, so it gets a small slice of the budget and whatever it misses is
# simply reported as missing.
ENRICH_DEADLINE = 8.0

# The chain. Every source is keyless and unmetered -- there is no paid or
# account-gated provider in this product.
#
# Order matters, and it is not alphabetical:
#   openaire  broadest and most reliable; aggregates arXiv, Zenodo, HAL
#   hal       direct author-deposited PDFs, strongest for CS/ML
#   arxiv     free PDFs everywhere, but rate-limited and no citation counts
#   epmc      life sciences, and the only source with native citation counts
#   doaj      open-access journals only, so free full text is guaranteed
FREE_CHAIN = ["openaire", "hal", "arxiv", "epmc", "doaj"]

SOURCE_NAMES = {
    "openaire": "OpenAIRE",
    "hal": "HAL",
    "arxiv": "arXiv",
    "epmc": "Europe PMC",
    "doaj": "DOAJ",
}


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


def _papers_from_payload(raw: list[dict]) -> list[Paper]:
    out: list[Paper] = []
    for item in raw:
        try:
            out.append(Paper.model_validate(item))
        except Exception:
            continue  # Skip malformed records rather than failing the whole set.
    return out


async def _enrich_papers(papers: list[Paper]) -> tuple[int, int]:
    """Fill gaps from sources that lack them. Returns (citations_added, retractions_found).

    Never fails a search, and never dominates its response time. Semantic Scholar
    was measured taking ~7s per arXiv paper, so a 10-paper result set could add
    70 seconds. It is capped twice: a global deadline here, and a per-request
    timeout inside the client.

    Every addition is gap-filling only: a real citation count is never overwritten.
    """
    citations_added = 0
    retractions_found = 0

    try:
        # 1. Crossref, for any paper with a DOI. Cheap and reliable.
        dois = [p.doi for p in papers if p.doi]
        if dois:
            records = await asyncio.wait_for(
                crossref_mod.fetch_citations_and_venues(dois, CONTACT), timeout=6.0
            )
            for paper in papers:
                if not paper.doi:
                    continue
                key = paper.doi.strip().lower()
                key = key.removeprefix("https://doi.org/").removeprefix("http://doi.org/")
                record = records.get(key)
                if not record:
                    continue
                if paper.cited_by_count is None and record.get("cited_by_count") is not None:
                    paper.cited_by_count = record["cited_by_count"]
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

    # 2. Semantic Scholar by arXiv ID. Most arXiv preprints have no DOI, so
    #    Crossref cannot help them. This is what puts a citation count on them.
    try:
        citations_added += await asyncio.wait_for(
            enrich_arxiv_papers(papers), timeout=ENRICH_DEADLINE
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
            {"id": "openaire", "name": "OpenAIRE", "position": 1, "pdfs": "mostly",
             "note": "Broadest. Aggregates arXiv, Zenodo, HAL and institutional repositories"},
            {"id": "hal", "name": "HAL", "position": 2, "pdfs": "yes",
             "note": "Direct author-deposited PDFs. Strong for CS and ML"},
            {"id": "arxiv", "name": "arXiv", "position": 3, "pdfs": "yes",
             "note": "Free PDFs for every paper. Rate limited to 1 request / 3 s"},
            {"id": "epmc", "name": "Europe PMC", "position": 4, "pdfs": "yes",
             "note": "Life sciences and biomedical. Native citation counts"},
            {"id": "doaj", "name": "DOAJ", "position": 5, "pdfs": "yes",
             "note": "Open-access journals only, so free full text is guaranteed"},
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
    source: str = Query("all", pattern="^(all|openaire|hal|arxiv|epmc|doaj)$",
                        description="all walks the chain; the rest pin one source."),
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
    }
    search_cache_key = cache.make_key("api:search", search_params)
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

    runners = {
        "openaire": query_openaire,
        "hal": query_hal,
        "arxiv": query_arxiv,
        "epmc": query_epmc,
        "doaj": query_doaj,
    }
    error_types = (
        openaire_mod.OpenaireError,
        hal_mod.HalError,
        arxiv_mod.ArxivError,
        epmc_mod.EpmcError,
        doaj_mod.DoajError,
    )
    cache_flags = {
        "openaire": lambda: openaire_mod.last_served_from_cache,
        "hal": lambda: hal_mod.last_served_from_cache,
        "epmc": lambda: epmc_mod.last_served_from_cache,
        "doaj": lambda: doaj_mod.last_served_from_cache,
        "arxiv": lambda: arxiv_mod.last_served_from_cache,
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
                # field name at one upstream took down all five sources at once.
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
                    # Same paper from another source. Keep the copy that already
                    # has a PDF, since that is what the user came for.
                    for existing in merged:
                        if _identity_keys(existing) & keys:
                            if paper.pdf_url and not existing.pdf_url:
                                existing.pdf_url = paper.pdf_url
                            if paper.cited_by_count is not None and existing.cited_by_count is None:
                                existing.cited_by_count = paper.cited_by_count
                            if paper.arxiv_id and not existing.arxiv_id:
                                existing.arxiv_id = paper.arxiv_id
                                existing.ar5iv_url = paper.ar5iv_url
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

    citations_resolved, retractions_found = await _enrich_papers(papers)

    # Applied after enrichment, so a PDF found by Semantic Scholar counts.
    if pdf_only:
        papers = [p for p in papers if p.pdf_url]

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
    cache.set(search_cache_key, search_response.model_dump(), ttl=cache.WORKS_TTL, namespace="api:search")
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
