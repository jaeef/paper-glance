"""Registry of the free, keyless sources this app queries.

One source of truth for source ids, display names, deadlines and the health
payload. Adding a source here is not enough on its own -- it still needs a
client module and a runner in main.py -- but it stops the same metadata being
edited in five unrelated places.

Every entry must stay free, keyless and unmetered. This product has no paid or
account-gated provider, and the tests enforce that.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterator


@dataclass(frozen=True)
class SourceResult:
    """One source response, including request-local cache provenance.

    ``__iter__`` keeps the old ``papers, total = search(...)`` adapter contract
    working while the orchestrator can read ``served_from_cache`` without using
    a process-global flag that races concurrent searches.
    """

    papers: list[Any]
    total: int | None
    served_from_cache: bool = False

    def __iter__(self) -> Iterator[Any]:
        yield self.papers
        yield self.total


@dataclass(frozen=True)
class SourceSpec:
    id: str
    name: str
    deadline: float
    pdfs: str
    note: str
    metered: bool = False


SOURCE_SPECS: tuple[SourceSpec, ...] = (
    SourceSpec(
        "openaire",
        "OpenAIRE",
        25.0,
        "mostly",
        "Broadest. Aggregates arXiv, Zenodo, HAL and institutional repositories",
    ),
    SourceSpec(
        "openreview",
        "OpenReview",
        18.0,
        "yes",
        "ML conference and workshop papers. Public notes, direct PDFs, no key",
    ),
    SourceSpec(
        "hal",
        "HAL",
        20.0,
        "yes",
        "Direct author-deposited PDFs. Strong for CS and ML",
    ),
    SourceSpec(
        "arxiv",
        "arXiv",
        14.0,
        "yes",
        "Free PDFs for every paper. Rate limited to 1 request / 3 s",
    ),
    SourceSpec(
        "inspire",
        "INSPIRE-HEP",
        20.0,
        "yes",
        "Physics and astronomy. Native citation counts and arXiv PDFs",
    ),
    SourceSpec(
        "epmc",
        "Europe PMC",
        20.0,
        "yes",
        "Life sciences and biomedical. Native citation counts",
    ),
    SourceSpec(
        "doaj",
        "DOAJ",
        18.0,
        "yes",
        "Open-access journals only, so free full text is guaranteed",
    ),
)

SOURCE_NAMES = {source.id: source.name for source in SOURCE_SPECS}
SOURCE_DEADLINES = {source.id: source.deadline for source in SOURCE_SPECS}
FREE_CHAIN = [source.id for source in SOURCE_SPECS]
