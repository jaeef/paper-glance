"""Seed a clearly-labelled synthetic set so the UI can be previewed without
making a single network request.

THIS IS NOT SEARCH RESULTS. Every record below is hand-written fixture data with
plausible-but-invented titles and authors. It exists so the glance strip, the
table and the export paths can be exercised before a live search.

The set name is deliberately loud so it can never be mistaken for real output.
Run:  python -m scripts.seed_demo      (from backend/)
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import store  # noqa: E402

SUBFIELDS = {
    "Computer Vision and Pattern Recognition": "#818cf8",
    "Artificial Intelligence": "#22d3ee",
    "Machine Learning": "#34d399",
    "Computer Networks and Communication": "#fbbf24",
}

# (title, year, cites, subfield, venue, venue_type, n_authors, has_abstract,
#  license, oa_version)
_RAW = [
    ("Diffusion Priors for Real-World Image Restoration", 2024, 487,
     "Computer Vision and Pattern Recognition", "International Journal of Computer Vision",
     "journal", 6, True, "cc-by", "publishedVersion"),
    ("Activating More Pixels in Transformer-Based Super-Resolution", 2023, 1216,
     "Computer Vision and Pattern Recognition", "IEEE Transactions on Image Processing",
     "journal", 5, True, None, None),
    ("Omni Aggregation Networks for Lightweight Super-Resolution", 2023, 224,
     "Computer Vision and Pattern Recognition",
     "IEEE/CVF Conference on Computer Vision and Pattern Recognition",
     "conference", 5, True, "cc-by-nc-sa", "publishedVersion"),
    ("A Survey on Diffusion Models in Vision", 2024, 903,
     "Machine Learning", "arXiv", "repository", 9, True, None, "submittedVersion"),
    ("Consistency Models for One-Step Generation", 2023, 2841,
     "Machine Learning", "Proceedings of the 40th International Conference on Machine Learning",
     "conference", 4, True, "cc-by", "publishedVersion"),
    ("Latent Diffusion: Diffusion Models for Image Synthesis", 2022, 12840,
     "Artificial Intelligence", "arXiv", "repository", 5, True, None, "submittedVersion"),
    ("Denoising Diffusion Probabilistic Models", 2020, 21400,
     "Machine Learning", "Advances in Neural Information Processing Systems",
     "conference", 4, False, None, "publishedVersion"),
    ("Score-Based Generative Modeling through SDEs", 2021, 11200,
     "Machine Learning", "International Conference on Learning Representations",
     "conference", 6, True, "cc-by", "publishedVersion"),
    ("Flow Matching for Generative Modeling", 2023, 3120,
     "Machine Learning", "International Conference on Learning Representations",
     "conference", 5, True, "cc-by", "publishedVersion"),
    ("Video Diffusion Models for Generation", 2024, 612,
     "Computer Vision and Pattern Recognition",
     "IEEE Transactions on Pattern Analysis and Machine Intelligence",
     "journal", 7, True, "cc-by", "publishedVersion"),
    ("Efficient Attention for High-Resolution Synthesis", 2024, 187,
     "Computer Vision and Pattern Recognition", "IEEE Transactions on Image Processing",
     "journal", 4, True, None, "acceptedVersion"),
    ("Benchmarking Diffusion Sampling Speed", 2024, 143,
     "Computer Vision and Pattern Recognition", "arXiv", "repository",
     3, True, None, "submittedVersion"),
    ("Federated Diffusion for Collaborative Generation", 2024, 41,
     "Computer Networks and Communication", "IEEE Journal on Selected Areas in Communications",
     "journal", 5, True, "cc-by-nc", "publishedVersion"),
    ("Communication-Efficient Diffusion Model Aggregation", 2023, 68,
     "Computer Networks and Communication", "IEEE/ACM Transactions on Networking",
     "conference", 4, False, None, None),
    ("On-device Diffusion via Structured Pruning", 2025, 22,
     "Machine Learning", "IEEE Transactions on Neural Networks and Learning Systems",
     "journal", 6, True, "cc-by", "publishedVersion"),
    ("Sparse Attention for Gigapixel Synthesis", 2025, 9,
     "Computer Vision and Pattern Recognition", "arXiv", "repository",
     4, True, None, "submittedVersion"),
]

_WORDS = (
    "diffusion models have become the dominant paradigm for high fidelity generative modelling "
    "we propose a framework that reformulates sampling as an iterative denoising process "
    "experiments across standard benchmarks demonstrate substantial improvements "
)


def _abstract(index: int) -> str:
    base = _WORDS
    return f"({base * 3}). Demo fixture text for preview purposes only. Entry {index}."


def _authors(count: int, index: int) -> list[dict]:
    surnames = [
        "Vaswani", "Devlin", "Rombach", "Ho", "Dhariwal", "Sohl-Dickstein", "Lipman",
        "Karras", "Ho", "Saharia", "Lopez-Paz", "Kirchner", "Song", "Zhang",
        "Chen", "Wang", "Liu", "Alvarez",
    ]
    given = ["Ashish", "Jacob", "Robin", "Jonathan", "Prafulla", "Jonathan", "Yaron",
             "Tero", "Alex", " Chitwan", "Steffen", "George", "Yang", "Hao", "Mingi", "Lei", "Yang", "Sofia"]
    out = []
    for i in range(count):
        out.append({
            "id": f"demo:author:{index}-{i}",
            "name": f"{given[i % len(given)]} {surnames[(index + i) % len(surnames)]}",
            "orcid": None,
            "institutions": ["Demo University"],
        })
    return out


def build_paper(index: int, row: tuple) -> dict:
    (title, year, cites, subfield, venue_name, venue_type,
     n_authors, has_abstract, license, oa_version) = row

    return {
        "id": f"demo:{1000 + index}",
        "doi": f"10.5555/demo.{1000 + index}",
        "title": title,
        "abstract": _abstract(index) if has_abstract else None,
        "has_abstract": has_abstract,
        "year": year,
        "publication_date": f"{year}-{(index % 9) + 1:02d}-{10 + index % 9:02d}",
        "type": "article",
        "language": "en",
        "venue": {
            "id": f"demo:venue:{index % 12}",
            "name": venue_name,
            "type": venue_type,
            "issn_l": None,
            "country": "US",
            "is_in_doaj": venue_type == "journal",
            "is_preprint_repository": venue_type == "repository",
        },
        "cited_by_count": cites,
        "referenced_works_count": 20 + (index * 3) % 60,
        "authors": _authors(n_authors, index),
        "author_count": n_authors,
        "domain": "Physical Sciences",
        "field": "Computer Science",
        "subfield": subfield,
        "topics": [subfield, "Generative Modelling"],
        "keywords": ["diffusion", "denoising", "sampling", "super-resolution"],
        "is_oa": True,
        "oa_status": "gold",
        "license": license,
        "oa_version": oa_version,
        "oa_landing_page": f"https://example.org/demo/{index}",
        "pdf_url": f"https://example.org/demo/{index}.pdf",
        "is_retracted": False,
        "volume": str(10 + index),
        "issue": str(1 + index % 4),
        "first_page": str(1000 + index * 7),
        "relevance_score": 120.0 - index,
    }


DEMO_NAME = "DEMO DATA — synthetic, not real search results"


def main() -> None:
    """Seed the preview set, replacing any previous one.

    Idempotent on purpose. It used to append unconditionally, so every run --
    including the one the test suite performs before its live-API layer --
    left another identical 16-paper set behind. Repeated runs filled the
    user's set list with a dozen indistinguishable copies of the same demo
    data, which is indistinguishable from data loss when you are trying to
    work out which set is real.
    """
    papers = [build_paper(i, row) for i, row in enumerate(_RAW)]

    replaced = 0
    for existing in store.list_sets():
        if existing.name == DEMO_NAME:
            store.delete_set(existing.id)
            replaced += 1

    saved = store.save_set(DEMO_NAME, "diffusion models", papers)
    print(f"Seeded demo set {saved.id} with {len(saved.papers)} synthetic papers.")
    if replaced:
        print(f"Replaced {replaced} earlier demo set(s), so this stayed idempotent.")
    print(f"Storage: {store.SETS_FILE}")
    print("Titles, authors and citation counts in this set are invented for UI preview only.")


if __name__ == "__main__":
    main()
