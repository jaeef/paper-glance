"""Response schemas.

Design rule carried over from the review: every optional field is genuinely
optional and serialises as null. No default-valued scientific fields, ever. A
missing abstract renders as absent, not as "Unknown" or a fabricated string.
"""

from __future__ import annotations

import html
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


def clean_markup(text: str | None) -> str | None:
    """Strip XML/HTML markup (such as JATS tags like <jats:title>Abstract</jats:title>,
    <jats:p>, </jats:p>) and unescape HTML entities.
    """
    if not text or not isinstance(text, str):
        return None
    # 1. Remove redundant abstract section headings
    clean = re.sub(r"(?i)<jats:title>\s*abstract\s*</jats:title>", "", text)
    clean = re.sub(r"(?i)<title>\s*abstract\s*</title>", "", clean)
    # 2. Convert block boundaries to single spaces to prevent mashed words
    clean = re.sub(r"(?i)</?(?:p|div|sec|jats:sec|jats:p|br|h\d|jats:title)[^>]*>", " ", clean)
    # 3. Strip all remaining XML/HTML tags
    clean = re.sub(r"<[^>]+>", "", clean)
    # 4. Decode HTML entities (&amp;, &lt;, &gt;, &quot;, &#x..., etc.)
    clean = html.unescape(clean)
    # 5. Normalize whitespace
    clean = " ".join(clean.split()).strip()
    return clean or None


class Author(BaseModel):
    id: str | None = None
    name: str
    orcid: str | None = None
    institutions: list[str] = Field(default_factory=list)


class VenueSignals(BaseModel):
    """Venue metadata.

    There are deliberately no quartile, impact-factor or SJR fields here. Those
    come from JCR (licensed per seat, no API) or Scimago (robots.txt forbids the
    queries a scraper would need). OpenAlex, the richest free source, was removed
    from this product, so nothing left to populate them. The fields that do exist
    come straight from the source record.
    """

    id: str | None = None
    name: str | None = None
    type: str | None = None  # journal | conference | repository | book
    issn_l: str | None = None
    country: str | None = None
    publisher: str | None = None
    is_in_doaj: bool | None = None
    is_preprint_repository: bool | None = None


class Paper(BaseModel):
    id: str
    doi: str | None = None
    title: str | None = None
    abstract: str | None = None
    has_abstract: bool = False

    @field_validator("title", "abstract", mode="before")
    @classmethod
    def clean_text_fields(cls, v: Any) -> Any:
        if isinstance(v, str):
            return clean_markup(v)
        return v

    year: int | None = None
    publication_date: str | None = None
    type: str | None = None
    language: str | None = None

    venue: VenueSignals | None = None

    cited_by_count: int | None = None
    # Which free index reported cited_by_count. Citation counts legitimately
    # differ between indexes, so provenance is part of the data, not decoration.
    citation_source: str | None = None

    authors: list[Author] = Field(default_factory=list)
    author_count: int | None = None

    domain: str | None = None
    field: str | None = None
    subfield: str | None = None
    topics: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)

    is_oa: bool | None = None
    oa_status: str | None = None
    license: str | None = None
    oa_version: str | None = None
    oa_landing_page: str | None = None
    pdf_url: str | None = None  # Direct PDF link reported by the source.
    is_retracted: bool = False

    volume: str | None = None
    issue: str | None = None
    first_page: str | None = None

    # Which upstream produced this record. Never inferred.
    source: Literal[
        "openaire", "openreview", "hal", "arxiv", "inspire", "epmc", "doaj"
    ] = "openaire"
    arxiv_id: str | None = None
    arxiv_comment: str | None = None
    # ar5iv renders arXiv papers as free HTML. No download, no key, no cost.
    ar5iv_url: str | None = None


class SearchMeta(BaseModel):
    topic: str
    total_available: int | None = None
    returned: int
    page: int
    per_page: int
    sort: str
    took_ms: int | None = None
    source: str = "openaire"
    served_from_cache: bool = False
    fallback_reason: str | None = None
    citations_resolved: int = 0
    retractions_found: int = 0


class SavedSetSummary(BaseModel):
    id: str
    name: str
    query: str | None = None
    created_at: str
    paper_count: int
    clusters: int = 0
    year_min: int | None = None
    year_max: int | None = None


class SavedSet(BaseModel):
    id: str
    name: str
    query: str | None = None
    created_at: str
    papers: list[Paper]


class SaveSetRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    query: str | None = None
    papers: list[dict[str, Any]]


class GlanceCluster(BaseModel):
    name: str
    count: int
    citations: int
    year_min: int | None = None
    year_max: int | None = None


class Glance(BaseModel):
    """Server-computed set-level summary. This is the 'at a glance' payload."""

    paper_count: int
    year_min: int | None = None
    year_max: int | None = None
    total_citations: int = 0
    median_citations: float | None = None
    # How many records actually had a citation count. When this is low the dots
    # in the glance strip are all the same size, and the UI must say so rather
    # than implying the papers are equally uncited.
    papers_with_citations: int = 0
    top_cited: Paper | None = None
    clusters: list[GlanceCluster] = Field(default_factory=list)
    unclassified_count: int = 0
    oa_count: int = 0
    with_pdf_count: int = 0
    venue_types: dict[str, int] = Field(default_factory=dict)
    year_histogram: dict[str, int] = Field(default_factory=dict)


# Declared once, after Glance so it can reference it. An earlier version had a
# second declaration further down the file that shadowed the first and carried
# the `glance` field -- which is why imports worked but the definition was
# duplicated. One declaration, one shape.
class SearchResponse(BaseModel):
    papers: list[Paper]
    meta: SearchMeta
    glance: Glance | None = None
    # The visible page stays small, while the glance chart can describe the
    # entire deduplicated snapshot accumulated for this query.
    glance_papers: list[Paper] = Field(default_factory=list)


class GlanceRequest(BaseModel):
    papers: list[dict[str, Any]]
