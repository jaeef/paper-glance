<p align="center">
  <img src="frontend/public/logo.svg" alt="Paper Glance" width="56" height="56">
</p>

<h1 align="center">Paper Glance</h1>

<p align="center">
  <strong>Search seven scholarly indexes in one query, then see the shape of the set.</strong>
</p>

<p align="center">
  <code>arXiv</code> &nbsp; <code>HAL</code> &nbsp; <code>OpenAIRE</code> &nbsp;
  <code>OpenReview</code> &nbsp; <code>INSPIRE HEP</code> &nbsp;
  <code>Europe PMC</code> &nbsp; <code>DOAJ</code>
</p>

<p align="center">
  queried in parallel &nbsp;→&nbsp; duplicates collapsed &nbsp;→&nbsp;<br>
  one table you can sort, filter, save, and export
</p>

<p align="center">
  <img alt="0 API keys" src="https://img.shields.io/badge/API_keys-NO-A85620?style=for-the-badge">
  <img alt="Python 3.10 or newer" src="https://img.shields.io/badge/Python-3.10%2B-306998?style=for-the-badge&logo=python&logoColor=white">
  <img alt="Node 20.19 or newer" src="https://img.shields.io/badge/Node-20.19%2B-3C873A?style=for-the-badge&logo=nodedotjs&logoColor=white">
</p>


---

## Why this exists

Keyword search is the easy part. arXiv, PubMed, and Scholar all do it. The hard part starts when you have forty papers and need to know what you are holding: which subfields they cover, which years they cluster in, which five papers the rest of the field cites, and which ones are open access so you can actually read them.

That view is missing from the tools that already work: graph explorers are built for walking citations from one paper to the next, not for comparing a cohort you assembled. I could not find a free tool that builds a set across several indexes and then shows its shape without an account.

So Paper Glance does four things and stops:

- **Fetch once.** One query hits seven free indexes in parallel and merges the duplicates into single rows.
- **Show the set.** A sortable table, plus a timeline of subfields against years with citation weight, so the field's arc is visible before you read a single abstract.
- **Keep the shortlist.** Save a set, reopen it later, export it as BibTeX, RIS, CSV, or Markdown.
- **Stay on your machine.** No account, no key, no upload. Your reading history is a file on your disk.

It is built for one researcher on one laptop, not a team workspace.

## Quick start

Windows:

```bat
start.bat
```

Manual setup:

```bash
python -m pip install -r backend/requirements.txt
cd frontend && npm ci
```

Then start FastAPI from `backend/` with `python -m uvicorn app.main:app --port 8000`
and Vite from `frontend/` with `npm run dev`. Open http://localhost:5173.

## How it works

```text
browser
  └─ Vite dev server :5173 ──── /api proxy ────▶ FastAPI :8000
                                                  ├─ 7 source clients, queried in parallel
                                                  ├─ enrichment: Crossref, Semantic Scholar
                                                  ├─ disk cache    backend/data/cache
                                                  └─ JSON store    backend/data/sets
```

The frontend is a single page React app. Search requests fan out to all enabled sources with `httpx.AsyncClient`, results are deduplicated by DOI, arXiv ID, and normalized title, then merged so missing fields are filled from the duplicate record. The table shows one page from the snapshot; the glance summary and timeline use the merged snapshot accumulated for the query. A citation count that already exists is never overwritten.

Raw query snapshots are cached on disk for a day. A repeated search returns in under a second and does not touch the network; pagination slices the same globally deduplicated snapshot instead of repeating every source search. Background prefetch is opt-in with `PAPER_GLANCE_PREFETCH=1`.

If a source fails, the other sources still return. The failure is named in `meta.fallback_reason` instead of being silently dropped.

## Sources

All seven are free, keyless, and unmetered.

| # | Source | Direct PDF | Best for |
| --- | --- | --- | --- |
| 1 | OpenAIRE | mostly | Broadest aggregator |
| 2 | OpenReview | yes | ML conference and workshop papers: ICLR, NeurIPS, ICML |
| 3 | HAL | yes | Author deposited PDFs, European research |
| 4 | arXiv | yes | Preprints |
| 5 | INSPIRE HEP | yes | Physics and astronomy, native citation counts |
| 6 | Europe PMC | yes | Life sciences and biomedical work, native citation counts |
| 7 | DOAJ | yes | Open access journals |

Three helpers run after the search, never as search sources:

- **Crossref** fills citation counts from DOIs and exact title matches.
- **Semantic Scholar** fills counts for rows that carry an arXiv ID.
- **ar5iv** renders any arXiv paper as free HTML, linked from the paper detail.

Each count keeps the name of the index that supplied it. Saved sets snapshot the count and its source at save time. When no free source has a count, the field stays `null` rather than showing a zero.

## What a record carries

| Group | Fields |
| --- | --- |
| Identity | title, authors, year, venue, venue type |
| Access | free PDF, arXiv HTML on ar5iv, publisher landing page, license |
| Signal | citation count, cites per year, retraction flag when a source reports one |
| Linking | DOI, arXiv ID, source index |

## What it does not do

- **No full text.** It reads metadata, not the PDF. No extraction, no quotes from the body.
- **No summaries.** It will not write a literature review or claim what a paper concludes.
- **No citation graph.** It shows the shape of the set you assembled, not the papers that cite one of them.
- **No accounts or sharing.** One local store, one user, no sync.

## Search

Search parameters and their defaults:

| Field | Values | Default |
| --- | --- | --- |
| `topic` | 2 to 300 characters | required |
| `min_year`, `max_year` | 1800 to current year | none |
| `sort` | `relevance`, `citations`, `recent` | `relevance` |
| `per_page` | 1–100 (UI: 10, 25, 50, 100) | 25 |
| `page` | 1–400 | 1 |
| `oa_only` | boolean | `true` |
| `pdf_only` | boolean | `false` |
| `work_type` | `any`, `published`, `journal` | `any` |
| `source` | `all` or one of the seven | `all` |

Views: a sortable table by default, cards for scanning, a cluster timeline above both. Keyboard: `/` focuses search, `j` and `k` move between papers, `Enter` opens, `Esc` closes, `?` opens help.

## Configuration

Optional. Copy the example file:

```bash
cp backend/.env.example backend/.env        # macOS / Linux
copy backend\.env.example backend\.env      # Windows
```

`CONTACT_EMAIL` is the only setting. It puts a real address in upstream request headers so you join their polite pools. It is not an account or a key, and every feature works without it.

Runtime state lives under `backend/data/`: the response cache and the saved sets. Both are git ignored.

## Checks

```bash
python -m pytest -q backend/tests
npm --prefix frontend run test:fast
```

`npm run test:fast` runs the backend suite, encoding checks, and production build without live upstream or browser checks.

## Constraints

- **Localhost only.** Bind `127.0.0.1`. arXiv permits personal download but forbids serving its papers from a server, so this is architectural, not a default.
- **Single user.** No auth, one shared JSON store, one shared library. Do not expose `/api/cache/clear` or the sets endpoints to a network you do not control.
- **No PDF hosting.** Rows link to the copy the source offers. Nothing is rehosted or proxied.
- **No fabricated metadata.** Optional fields serialize as `null`. Missing data renders as absent. No quartile or ranking badges, because no free API provides them.

## Troubleshooting

| Symptom | Cause |
| --- | --- |
| `Cannot reach the backend` | Start uvicorn from `backend/`, not from the repository root |
| Few results | Pin a source under Filters, or clear "Only papers with a downloadable PDF" |
| Search takes 20 to 30 seconds | First search queries all seven sources and enriches citations. Repeats come from cache |
| `citation data for 0/8 only` | arXiv preprints have no DOI, so no count can be looked up until Semantic Scholar fills it |
| No direct PDF button | DOAJ returns publisher pages. Still free, one click further |
| `Unknown config option: asyncio_mode` | `pip install pytest-asyncio` |
| Port 5173 already in use | Close the other dev server, or set `PG_UI_PORT` and `PG_API_TARGET` |
