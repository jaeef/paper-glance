"""Set-level insight computation.

This is the "at a glance" layer, and it is the part the original blueprint did
not have at all. A grid of cards is not a picture of a literature; this is.

Everything here is derived from metadata the seven free sources already return.
No PDFs are downloaded, no text is scraped, and nothing is inferred beyond
arithmetic.
"""

from __future__ import annotations

from statistics import median

from .models import Glance, GlanceCluster, Paper

# Beyond this the strip stops being readable and the tail goes to "Other".
MAX_CLUSTERS = 8

def compute_glance(papers: list[Paper]) -> Glance:
    if not papers:
        return Glance(paper_count=0)

    years = [p.year for p in papers if p.year is not None]
    citations = [p.cited_by_count for p in papers if p.cited_by_count is not None]

    # Cluster on OpenAlex subfield -- a real, human-meaningful taxonomy that
    # OpenAlex assigns from the reference graph. Not an invented clustering.
    buckets: dict[str, list[Paper]] = {}
    unclassified = 0
    for paper in papers:
        key = (paper.subfield or "").strip()
        if key:
            buckets.setdefault(key, []).append(paper)
        else:
            unclassified += 1

    clusters = [
        GlanceCluster(
            name=name,
            count=len(group),
            citations=sum(
                p.cited_by_count for p in group if p.cited_by_count is not None
            ),
            year_min=min((p.year for p in group if p.year is not None), default=None),
            year_max=max((p.year for p in group if p.year is not None), default=None),
        )
        for name, group in buckets.items()
    ]
    clusters.sort(key=lambda c: (c.count, c.citations), reverse=True)

    venue_types: dict[str, int] = {}
    for paper in papers:
        kind = (paper.venue.type if paper.venue else None) or "unknown"
        venue_types[kind] = venue_types.get(kind, 0) + 1

    histogram: dict[str, int] = {}
    for paper in papers:
        if paper.year is not None:
            key = str(paper.year)
            histogram[key] = histogram.get(key, 0) + 1

    # Only rank "most cited" among records that actually have a count. An
    # all-null set has no most-cited paper, and claiming one would be a lie.
    # (An earlier version computed `max(papers, ...)` above this line and threw
    # it away -- ranking across null counts would pick an arbitrary paper.)
    has_citations = [p for p in papers if p.cited_by_count is not None]

    return Glance(
        paper_count=len(papers),
        year_min=min(years) if years else None,
        year_max=max(years) if years else None,
        total_citations=sum(citations),
        median_citations=float(median(citations)) if citations else None,
        papers_with_citations=len(has_citations),
        top_cited=max(has_citations, key=lambda p: p.cited_by_count or 0)
        if has_citations
        else None,
        clusters=clusters[:MAX_CLUSTERS],
        unclassified_count=unclassified,
        oa_count=sum(1 for p in papers if p.is_oa),
        with_pdf_count=sum(1 for p in papers if p.pdf_url),
        venue_types=venue_types,
        year_histogram=dict(sorted(histogram.items())),
    )
