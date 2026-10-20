# Paper Glance — Build Plan

Derived from a 4-agent adversarial review of `idea.md`. Nothing in `idea.md` is
implemented. This file supersedes it.

## Goal (the only thing that matters)

> Help me find papers and view the overall picture at a glance.

Two legs, and they compose:

1. **Find** — search scholarly literature, return real metadata fast.
2. **Glance** — show the *shape of a set*: what the literature is about, when it
   happened, what got influential, how the papers relate.

Leg 1 is not throwaway. Leg 2 runs entirely on leg 1's output. That is why these
are one product and not two.

---

## License resolution

Solo, localhost-only, private GitHub repo.

- AGPL §13 triggers only on **remote network interaction**. None here.
- Publishing to a private repo conveys to yourself only. No distribution.
- **PyMuPDF (AGPL-3.0) is legally fine in this setup.**

We still drop it — because it is *unneeded*, not because of licensing. Its only
consumer was the `loss_formulation` extractor, which is a fabrication generator.
Cut the feature, cut the dependency. Re-add freely if set-level synthesis ever
needs full text.

**Load-bearing assumption:** this repo stays private and stays on localhost. If it
goes public, forks, or is used at work, that assumption breaks. Document it in the
README.

**Hard constraint:** arXiv permits personal download but forbids *serving* their
e-prints from a server. Bind `127.0.0.1`. Local-only is architectural, not
preference.

---

## Stack (locked)

| Layer | Choice | Rejected |
|---|---|---|
| Backend | FastAPI + uvicorn, single file initially | service/repository layering (premature at this size) |
| Frontend | Vite + React 18 | Next.js 14 — doc's own tree is Vite/CRA layout; SSR + hydration buys nothing on a localhost SPA |
| HTTP | `httpx.AsyncClient` | `urllib.request` — blocking, no async, no pooling |
| CSS | Vanilla tokens from `idea.md` lines 62-92, verbatim | Tailwind |
| Storage | JSON index file → SQLite later | Redis, SQLAlchemy |
| PDF text | none yet | PyMuPDF (unneeded), pdf.js (no PDFs yet) |
| Transport | plain `fetch` JSON | SSE — existed only to report download progress; downloads cut |

No auth. No Docker. No tests until P2. No desktop packaging.

---

## Cut ledger

**Cut — fabricated data (the important cuts)**

- **Q1/Q2 badge system.** OpenAlex source objects contain zero quartile/IF/SJR
  fields. All 61 OpenAlex source-lists are DOAJ/CCF/ABDC/FT50 — none is a
  quartile. JCR is paywalled with no API. Scimago robots.txt disallows the
  combined-filter queries a scraper would need. Line 273
  `quartile = "Q1" if is_q1 else "Q2"` labelled 38/38 venues "Q2" in a live test,
  including arXiv, which is not a journal.
- **`loss_formulation` extractor + its `"Standard reconstruction loss"` fallback.**
  PyMuPDF emits layout-preserving text, so equations never co-occur with
  "loss function" on one line. Returns column fragments or bibliography entries.
  Then truncates to 120 chars. The fallback is an invented scientific claim
  rendered as an extracted fact.
- **`"Unknown"` fallbacks** for title and venue (lines 266, 268).
- **`"Searching OpenAlex & arXiv"`** (line 244) — arXiv was never queried. No
  import exists.
- **"PSNR / SSIM" card** (line 55) — not an OpenAlex field, and it anchors the
  whole product to image restoration.

**Rule, enforced in review: every fallback returns `None` and renders as absent.
No default-valued scientific fields, ever.**

**Cut — unjustified infrastructure**

Redis · python-docx · Markdown synthesis · Next.js 14 · SSE streaming · `services/`
+ `models/` layering · Lucide icons · `PaperRecord.biblio` / `.metrics` fields ·
auth · multi-user · Docker · Tauri/Electron · `background-attachment: fixed` with
dual radial gradients · `backdrop-filter` on result cards · spoofed Chrome
`Mozilla/5.0` UA (ineffective — CDNs fingerprint TLS — and a ToS violation).

**Cut — features whose inputs were fabricated**

MatrixModal (filename only) · ProgressStream live-progress UI · bulk PDF download
in the search loop · `%PDF` validation (re-adds with downloads).

**Deferred — 2-2 split, resolve after P1 ships**

SQLite vs JSON index · arXiv client · BibTeX/CSV export · virtualized grid · PDF
on-demand · `pypdf` full-text extraction.

---

## Keep ledger

Carried over from `idea.md`, verified working:

- OpenAlex client — the one component that works live
- CSS design tokens, lines 62-92 — genuinely good, verbatim
- `.glass-card` / `.badge-q1` rules — applied to ≤10 surfaces, never per-card
- `is_oa` filter, `min_year`, `target_count` — correct premise and shape
- FastAPI + `/api/pdf` FileResponse — tiny and correct, after a traversal guard
- local `downloads/` convention

Added by vote, absent from `idea.md`:

- **abstract + citations + authors + DOI** — lines 314-328 already fetch
  `abstract_inverted_index` and `cited_by_count` and discard both. Zero extra API
  cost. Highest ROI line in the entire document.
- **honest signals** replacing quartiles — see below
- **citation-count sort** — free, already correct at line 252
- **set-level glance view** — the literal answer to the goal, 0% present
- **list/table view as default triage surface** — a grid gives every paper equal
  visual weight, the opposite of triage
- **cancel/abort + partial-result preservation** — only once async jobs exist
- **a11y** — line 397 sets `outline: none` with no `:focus-visible` replacement,
  which currently makes accessibility *worse* than doing nothing
- **license + attribution display** — ~33% of OA is NC or ND; the user must see
  what they legally have

---

## Honest signals (quartile replacement)

All verified present on OpenAlex `/works` and `/sources`. Free, no key, no
scraping.

| Display | Field |
|---|---|
| Venue type | `primary_location.source.type` → journal / conference / repository |
| 2-yr mean citedness | `primary_location.source.summary_stats["2yr_mean_citedness"].value` |
| h-index | `primary_location.source.h_index` |
| Citations | `cited_by_count` |
| Field-normalized impact | `fwci`, `citation_normalized_percentile` |
| Peer-reviewed index | `is_in_doaj`, `is_core`, `is_preprint_repository` |
| Curated ranking | `listed_in` → CCF-A, ABDC-A, FT50, CWTS-Core |

Measured 2-yr mean citedness, for calibration: IEEE TPAMI 16.20 · IEEE TIP 10.02
· CVPR 23.78 · Scientific Reports 5.26 · PLoS ONE 3.43 · arXiv 0.23.

This is honest, comparable, and free — and it separates arXiv from IEEE the way
"Q2" never could.

---

## Bugs in `idea.md` not inherited

Documented so nobody re-introduces them:

1. **Line 268 crashes on request 3 of every real page.** `.get(k, {})` returns
   `{}` only when the key is *absent*. OpenAlex sends `null`, a present key.
   `AttributeError` → stream dies with no terminal event → spinner forever.
   Fix: `(x or {})`.
2. **Line 252 destroys search relevance.** `default.search` is full-text search,
   then re-sorted by `cited_by_count:desc`. Searching "image super-resolution"
   returned a fatty-liver Delphi consensus statement and zero super-resolution
   papers. Also `type:article` deletes CVPR/ICCV/NeurIPS/ICML entirely.
3. **Lines 256/287/306 block the event loop.** `urlopen` + `fitz.open` +
   `get_text` sync-pinned inside `async def`. Client disconnect unobservable, so
   cancel is impossible. `fitz.open` outside `try` — one truncated PDF killed
   the whole stream.
4. **Line 337 path traversal.** Starlette's path regex is `[^/]+`, which permits
   backslashes on Windows. Any readable file on disk served as
   `application/pdf`. Plus CORS `allow_origins=["*"]` *with*
   `allow_credentials=True` → Starlette reflects any Origin.
5. **OpenAlex meters USD now.** Keyless = $0.10/day shared per IP. Free key =
   $1/day, 30 rps. `meta.cost_usd` and `X-RateLimit-*` exist; the code ignored
   both. Unhandled 429 surfaces as a mid-stream crash.
6. **`import fitz` is deprecated** (verified warning on install).
7. **`per-page` and `is_oa` were actually fine** — hyphen is an accepted alias.
   Don't "fix" these.

---

## Phases

### P0 — Prove the data (0.5 day)

One script. Query OpenAlex, print `venue / year / abstract[:200] /
cited_by_count` for one topic. Nothing else.

**Gate:** 20 real rows on screen. If this fails, stop and re-plan.

### P1 — Find (1.5 days)

```
backend/app/main.py                    # ~120  single file
backend/.env                          #   OPENALEX_API_KEY, OPENALEX_MAILTO
frontend/package.json
frontend/vite.config.js
frontend/index.html
frontend/src/main.jsx                 #   8
frontend/src/App.jsx                  #  70  search + year + sort + fetch + table
frontend/src/components/PaperTable.jsx#  50  sortable rows: title/venue/year/cites/abstract
frontend/src/components/EmptyState.jsx
frontend/src/lib/abstract.js          #  25  reconstruct abstract_inverted_index
frontend/src/styles/glass.css         #  70  tokens verbatim, chrome-only blur
```

One endpoint:

```
GET /api/search?topic=&min_year=&sort=relevance_score:desc&per_page=25
  → [{ id, title, abstract, venue, venue_type, year, publication_date,
       cited_by_count, fwci, percentile, authors[], doi, oa_status,
       license, topics[], is_preprint, two_year_mean_citedness, h_index }]
```

Correct query construction, fixing bugs 2 and 5:

```
filter=from_publication_date:{min_year}-01-01,is_oa:true
search=title_and_abstract.search:{topic}     # not deprecated default.search
sort=relevance_score:desc                    # not cited_by_count:desc
select=  # shrink payload
mailto= & api_key=
```

Abstract reconstruction is required and non-obvious: `abstract_inverted_index`
is a `{word: [positions]}` map and must be reassembled by position order.

**Gate:** search a topic, scan 20 papers, sort by citations. Screenshot-able.

### P2 — Glance (2 days)

The set-level view. This is the differentiator and the reason to keep going.

- **Cluster × timeline strip.** x = publication date, dot size = citations, colour
  = topic cluster. ~150px, above the table. Shows the field's arc, its frontier,
  and its citation gravity at 10 papers or 500.
- **Persistence** so a set survives: JSON index first, SQLite when saved searches
  are actually wanted.
- **BibTeX + CSV + copy-DOI.** The cite leg of the loop, currently 0%.
- **Card/table toggle**, keyboard layer (`/` focus, `j`/`k`, Enter, Esc).
- **States:** loading, empty, no-OA, duplicate, error.
- **2 pytest tests** — `/api/search` response shape, and null-venue handling.
  Blocker 1 dies permanently.

**Gate:** you can save a set, come back, and see its shape.

### P3 — Only if P2 is demoed

PDF on-demand per paper (`best_oa_location.pdf_url` → `has_content.pdf:true` →
`content.openalex.org`, never bulk) · arXiv client (1 req/3s, single connection) ·
`pypdf` full-text for cited synthesis · saved searches with "6 new since last
run" · virtualized grid above ~200 rows.

---

## Honest competitive position

Unbeatable commodities, all free, all indexed better elsewhere: keyword search,
citation counts, venue/year, abstracts, author lists, related papers, PDF fetch.
One OpenAlex call gets every one. This will not beat Google Scholar at Google
Scholar.

**The niche is the set.** Google Scholar has no concept of "the 34 papers I
deliberately assembled on one topic, compared." Connected Papers and Litmaps give
a graph to traverse, not a cohort to compare. The real competitor for set-level
synthesis is Elicit.

So the product is: assemble a set, then understand its shape. Everything that
does not serve that is cut above.
