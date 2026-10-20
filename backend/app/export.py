"""Citation export: BibTeX, RIS, CSV.

The "cite" leg of a research loop. Without it the tool is a downloader and the
user's work leaves no trace.

Author names are emitted as the source provides them. Sources expose a display
name, not a structured given/family split, so names are NOT inverted -- guessing
"Family, Given" from a display string produces wrong bibliographies silently.
"""

from __future__ import annotations

import csv
import io
from typing import Iterable

from .models import Paper

_BIBTEX_ESCAPES = {
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def _escape_bibtex(text: str) -> str:
    out = []
    for ch in text:
        out.append(_BIBTEX_ESCAPES.get(ch, ch))
    return "".join(out)


def _wrap(value: str) -> str:
    return "{" + value + "}"


def _authors_bibtex(paper: Paper) -> str:
    names = [a.name for a in paper.authors if a.name]
    return " and ".join(names)


def _entry_type(paper: Paper) -> str:
    kind = (paper.venue.type if paper.venue else None) or paper.type or ""
    if "conference" in kind or "proceedings" in kind:
        return "inproceedings"
    if "book" in kind or "chapter" in kind:
        return "incollection"
    return "article"


def to_bibtex(papers: Iterable[Paper]) -> str:
    lines: list[str] = []
    for paper in papers:
        entry = _entry_type(paper)
        key = _bibtex_key(paper)

        fields: list[tuple[str, str]] = []
        authors = _authors_bibtex(paper)
        if authors:
            fields.append(("author", authors))
        if paper.title:
            fields.append(("title", _wrap(_escape_bibtex(paper.title))))
        if paper.venue and paper.venue.name:
            field = "booktitle" if entry == "inproceedings" else "journal"
            fields.append((field, _wrap(_escape_bibtex(paper.venue.name))))
        if paper.year:
            fields.append(("year", str(paper.year)))
        if paper.volume:
            fields.append(("volume", paper.volume))
        if paper.issue:
            fields.append(("number", paper.issue))
        if paper.first_page:
            fields.append(("pages", paper.first_page))
        if paper.doi:
            fields.append(("doi", paper.doi))
        landing = paper.oa_landing_page or paper.pdf_url
        if landing:
            fields.append(("url", landing))
        if paper.license:
            fields.append(("note", f"Open access: {paper.license}"))
        if paper.abstract:
            fields.append(("abstract", _wrap(_escape_bibtex(paper.abstract))))

        lines.append(f"@{entry}{{{key},")
        for i, (name, value) in enumerate(fields):
            comma = "," if i < len(fields) - 1 else ""
            lines.append(f"  {name} = {value}{comma}")
        lines.append("}")
        lines.append("")
    return "\n".join(lines)


def _bibtex_key(paper: Paper) -> str:
    """Stable, collision-resistant key. Falls back through real fields only."""
    import re
    import unicodedata

    seed = paper.doi or paper.id.rsplit("/", 1)[-1]
    if paper.doi:
        # 10.1234/foo.bar -> abcdef...
        slug = re.sub(r"[^0-9a-z]", "", paper.doi.lower().split("/", 1)[-1])[:14]
        if slug:
            return f"{slug}"
    author = paper.authors[0].name if paper.authors else ""
    family = re.sub(r"[^0-9a-z]", "", unicodedata.normalize("NFKD", author).encode("ascii", "ignore").decode().lower())
    year = paper.year or "nd"
    return f"{family or seed[:8]}{year}"


def to_ris(papers: Iterable[Paper]) -> str:
    lines: list[str] = []
    for paper in papers:
        kind = (paper.venue.type if paper.venue else None) or paper.type or ""
        ris_type = "CONF" if "conference" in kind else ("BOOK" if "book" in kind else "JOUR")
        lines.append(f"TY  - {ris_type}")
        for author in paper.authors:
            if author.name:
                lines.append(f"AU  - {author.name}")
        if paper.title:
            lines.append(f"TI  - {paper.title}")
        if paper.venue and paper.venue.name:
            lines.append(f"T2  - {paper.venue.name}")
        if paper.year:
            lines.append(f"PY  - {paper.year}")
        if paper.volume:
            lines.append(f"VL  - {paper.volume}")
        if paper.issue:
            lines.append(f"IS  - {paper.issue}")
        if paper.first_page:
            lines.append(f"SP  - {paper.first_page}")
        if paper.doi:
            lines.append(f"DO  - {paper.doi}")
        landing = paper.oa_landing_page or paper.pdf_url
        if landing:
            lines.append(f"UR  - {landing}")
        if paper.abstract:
            lines.append(f"AB  - {paper.abstract}")
        lines.append("ER  - ")
        lines.append("")
    return "\n".join(lines)


CSV_COLUMNS = [
    "title",
    "authors",
    "year",
    "venue",
    "venue_type",
    "venue_publisher",
    "cited_by_count",
    "doi",
    "subfield",
    "topics",
    "license",
    "oa_status",
    "oa_version",
    "is_retracted",
    "url",
    "pdf_url",
    "record_id",
]


def _csv_row(paper: Paper) -> dict[str, object]:
    venue = paper.venue
    return {
        "title": paper.title or "",
        "authors": "; ".join(a.name for a in paper.authors if a.name),
        "year": paper.year or "",
        "venue": (venue.name if venue else None) or "",
        "venue_type": (venue.type if venue else None) or "",
        "venue_publisher": (venue.publisher if venue else None) or "",
        "cited_by_count": paper.cited_by_count if paper.cited_by_count is not None else "",
        "doi": paper.doi or "",
        "subfield": paper.subfield or "",
        "topics": "; ".join(paper.topics) if paper.topics else "",
        "license": paper.license or "",
        "oa_status": paper.oa_status or "",
        "oa_version": paper.oa_version or "",
        "is_retracted": "yes" if paper.is_retracted else "no",
        "url": paper.oa_landing_page or "",
        "pdf_url": paper.pdf_url or "",
        "record_id": paper.id,
    }


def to_csv(papers: Iterable[Paper]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for paper in papers:
        writer.writerow(_csv_row(paper))
    return buffer.getvalue()


def markdown_note(papers: list[Paper], glance) -> str:
    """Human-readable set summary. Reads the same numbers the strip draws."""
    lines = [f"# {glance.paper_count} papers", ""]
    if glance.year_min and glance.year_max:
        span = str(glance.year_min) if glance.year_min == glance.year_max else f"{glance.year_min}-{glance.year_max}"
        lines.append(f"- **Span:** {span}")
    lines.append(f"- **Total citations:** {glance.total_citations:,}")
    if glance.median_citations is not None:
        lines.append(f"- **Median citations:** {glance.median_citations:g}")
    if glance.clusters:
        lines.append("")
        lines.append("## Subfields")
        lines.append("")
        lines.append("| Subfield | Papers | Citations | Span |")
        lines.append("| --- | ---: | ---: | --- |")
        for cluster in glance.clusters:
            span = (
                str(cluster.year_min)
                if cluster.year_min == cluster.year_max
                else f"{cluster.year_min}-{cluster.year_max}"
            )
            lines.append(f"| {cluster.name} | {cluster.count} | {cluster.citations:,} | {span} |")
    lines.append("")
    return "\n".join(lines)
