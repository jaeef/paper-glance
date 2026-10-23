# Paper Glance

<p align="center">
  <img src="frontend/public/logo.svg" alt="Paper Glance logo" width="64" height="64" />
</p>

Search academic papers you can read for free, then see at a glance which fields they belong to and when they appeared.

No account. No API key. No cost. Seven free sources queried at once.

![7 keyless sources](https://img.shields.io/badge/sources-7_keyless-34d399) ![107 backend tests passing](https://img.shields.io/badge/backend%20tests-107%20passing-818cf8)

## Contents

- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Features](#features)
- [Sources](#sources)
- [Data rules](#data-rules)
- [Project structure](#project-structure)
- [Design](#design)
- [Testing](#testing)
- [Constraints](#constraints)
- [Troubleshooting](#troubleshooting)
- [License](#license)

## Requirements

- Python 3.10+
- Node.js 18+ and npm
- Windows, macOS, or Linux. `start.bat` is a Windows convenience.
- No account, API key, or paid service is required.

## Quick start

Windows:

```bash
start.bat
```

Any platform:

```bash
# Backend
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000

# Frontend
cd frontend
npm install
npm run dev
```

Open http://localhost:5173, type a topic, press Search.

For a single-server setup, run `npm run build`; uvicorn will also serve `frontend/dist/`.

## Configuration

Optional. Copy the example file and edit it:

```bash
cp backend/.env.example backend/.env       # macOS / Linux
copy backend\.env.example backend\.env     # Windows
```

`CONTACT_EMAIL` is the only setting. It adds a real contact address to upstream request headers. It is not an account or key, and the app works without it. `backend/.env` is ignored by git.

All runtime state, including saved sets and the response cache, lives under `backend/data/` and is ignored by git.

## Features

- **Find** — topic search across seven sources at once. Year range, paper type, sort, 10-100 results per page. One toggle for papers with a downloadable PDF.
- **Glance** — cluster timeline chart: one row per research field, x-axis is publication year, dot size is citation count.
- **Triage** — sortable table or card view: title, authors, abstract, venue, year, citations.
- **Keep** — save result sets from the header drawer, reopen them, export BibTeX, RIS, CSV, or Markdown.
- **Read** — direct free PDF links, free ar5iv HTML for arXiv papers, publisher pages for open-access journals. Copy DOI or abstract.
- **Keyboard** — `/` search, `j`/`k` move, `Enter` open, `Esc` close, `?` help.

## Sources

All seven are free, keyless, and unmetered. Queried in parallel and merged.

| # | Source | Direct PDFs | Good for |
| --- | --- | --- | --- |
| 1 | OpenAIRE | mostly | Broadest aggregator |
| 2 | OpenReview | yes | ML conference and workshop papers; ICLR, NeurIPS, ICML |
| 3 | HAL | yes | Author-deposited PDFs; CS/ML, European research |
| 4 | arXiv | yes | Preprints; every paper has a free PDF |
| 5 | INSPIRE-HEP | yes | Physics and astronomy; native citation counts and arXiv PDFs |
| 6 | Europe PMC | yes | Life sciences and biomedical ML; native citation counts |
| 7 | DOAJ | yes | Open-access journals only |

Enrichment: Crossref fills citation counts from DOIs and exact-title matches; Semantic Scholar fills counts for any row with an arXiv ID; Europe PMC and INSPIRE-HEP contribute native counts. The count carries the index that supplied it. Saved sets keep a permanent snapshot of the count and source at save time, so later searches cannot rewrite a saved record. If no free source has a count, the field stays null rather than showing a fake zero.

Repeat searches come from disk cache in under a second.

## Data rules

- Optional fields serialize as `null`. No placeholders or invented values.
- No quartile or ranking badges: no free API provides them.
- Citation counts only fill gaps; real counts are never overwritten.
- Missing citation data is reported, not hidden.
- Upstream failures are visible in `/api/health` and `fallback_reason`.

## Project structure

```text
backend/
  app/       FastAPI routes, source clients, enrichment, cache, storage, export
  tests/     unit and regression tests
  scripts/   seed_demo.py, verify_api.py
frontend/
  src/       React app, components, styles
  scripts/   smoke, click, screenshot helpers
scripts/
  test.mjs   one-command test harness
docs/
  idea.md, PLAN.md
```

## Design

- Tailwind CSS v4 with a token-based component layer. No hardcoded colours, radii, or durations.
- Three hues plus neutrals; shape before colour.
- Keyboard accessible, with focus trapping, `aria-live` announcements, reduced-motion support, and print styles.
- Table view by default; cards available for visual scanning.
- Density is one token (`--row-h`) shared by CSS and the virtualizer.

## Testing

One command runs everything:

```bash
test.bat              # Windows
node scripts/test.mjs # any platform
```

It starts its own uvicorn and Vite on ports 8811/8812, then shuts them down.

| Layer | What it proves | Cost |
| --- | --- | --- |
| encodings | No UTF-8 BOMs | instant |
| pytest | 107 unit and regression tests, offline | ~6s |
| build | Production bundle compiles | ~10s |
| live API | 59 end-to-end checks plus one real upstream search | ~15s |
| browser | Headless Chrome mount and click-through | ~40s |

```bash
test.bat --fast       # layers 1-3 only
test.bat --offline    # skip live upstream calls
```

Individual commands:

```bash
cd backend
python -m pytest -q
python scripts/verify_api.py   # needs :8000

cd frontend
npm run verify
```

## Constraints

- Localhost only. Bind to `127.0.0.1`. Do not expose publicly without reviewing upstream terms.
- `CONTACT_EMAIL` in `backend/.env` is optional and only improves rate-limit pools.
- Runtime data under `backend/data/` is ignored by git.

## Troubleshooting

| Symptom | Cause |
| --- | --- |
| "citation data for 0/8 only" | arXiv preprints have no DOI, so no count can be looked up |
| Few results | Pin a source under Filters, or clear "Only papers with a downloadable PDF" |
| No direct PDF button | DOAJ returns publisher HTML links; still free |
| Search takes ~20-30s | First search runs all seven sources plus enrichment; the next page is prefetched in the background, and repeats are under a second |
| `Cannot reach the backend` | Start uvicorn from `backend/` |
| `Unknown config option: asyncio_mode` | `pip install pytest-asyncio` |

## License

No license has been selected yet. Add a `LICENSE` file before publishing or distributing.
