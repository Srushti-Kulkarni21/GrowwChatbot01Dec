# GrowwChatbot — HDFC Mutual Fund Facts Assistant

A facts-only RAG FAQ assistant for **HDFC Mutual Fund** schemes, built from five
official Groww pages. Ask about expense ratio, exit load, minimum SIP, ELSS
lock-in, riskometer, benchmark or statements. Every answer carries **one clear
source link**, a **"Last updated from sources"** date and at most **three
sentences**. No investment advice, no performance claims, no PII.

The UI is a dark-first, Groww-inspired chat with a light theme toggle: a welcome
headline, three example questions, the note **"Facts-only. No investment advice."**,
answers above and the composer pinned to the bottom. Every answer renders one
source card, the "Last updated from sources" date and an expandable trace of the
five RAG stages.

---

## Setup

**Prerequisites:** Python 3.12, disk space for ChromaDB plus the ~90 MB ONNX
embedding model, and optionally a Groq API key. No Node.js or separate frontend
build is needed — FastAPI serves the static UI from `web/`.

The project was set up with a local Python 3.12 virtual environment. From
`growwchatbot/`:

```powershell
# 1. Add your Groq key (optional — see "Extractive mode" below)
Copy-Item .env.example .env
notepad .env

# 2. Install dependencies (only needed on a fresh checkout)
#    With uv:
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
#    Or with a normal Python 3.12 install:
# python -m venv .venv
# .venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Build the corpus, chunks and vector index
$env:PYTHONIOENCODING="utf-8"
.venv\Scripts\python.exe -m scripts.ingest

# 4. Run the app
.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Open **http://localhost:8000**.

On macOS/Linux the same commands use `.venv/bin/python`.

### Interface

- **Dark by default, light on one click.** The theme toggle lives in the top bar
  and the choice persists in `localStorage`; with no saved choice the UI follows
  `prefers-color-scheme`.
- **Self-hosted type.** Inter (variable, SIL OFL 1.1) is served from
  `web/fonts/`, so the UI needs no network font request. See
  `web/fonts/LICENSE.txt`.
- **Left rail** — new chat, official sources and the five in-scope schemes. It
  collapses into a drawer below 1120 px.
- **Thread** — user bubbles on the right; assistant replies as text blocks with a
  brand avatar, a single source card, the fetch date, a copy action and a
  collapsible "How this answer was built" trace.
- **Sources drawer** — the five indexed Groww URLs, plus the SEBI education link
  used by refusals.
- **Composer** — character-limited input, quick topic chips, Enter to send,
  Shift+Enter for a new line, and the standing disclaimer underneath.

All motion respects `prefers-reduced-motion`, every control has a visible focus
ring, and the layout is verified at 1280 px, 1024 px and 390 px.

### Extractive mode (no API key)

If `GROQ_API_KEY` is empty, the app still works: answers are composed directly
from the retrieved source chunks by `groww_rag/stage5_generation.py`. This is the
verified demo mode in this repository. Add a key from
<https://console.groq.com/keys> to enable LLM-written answers with the same
guardrails and citation enforcement.

### Deploying

The built index (`data/processed/`, `data/chroma/`) is committed, so a host needs
no ingest step — clone, install and start the FastAPI app. On a read-only
filesystem (Vercel, Lambda) `groww_rag/runtime.py` copies the Chroma index to the
platform temp directory on first use and points the ONNX cache there too. The very
first query on a fresh instance may take ~20 s while all-MiniLM-L6-v2 (~90 MB)
downloads; after that it is cached for the instance. The model is streamed
straight out of the archive during extraction, so the peak footprint is ~90 MB
instead of ~173 MB — Vercel's `/tmp` has only ~120 MB free once its own
dependency cache is mounted, and the two-pass download used to fail with
`ENOSPC`. Hosts with a normal disk (Render, Fly, a VPS) skip both copies.

---

## Scope — exactly five pages

| # | Page | URL |
|---|------|-----|
| 1 | AMC overview — HDFC Mutual Fund | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| 2 | Large Cap — HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 3 | Flexi Cap — HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 4 | ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| 5 | Mid Cap — HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

Internal links are **not** followed. The loader fetches only these five URLs,
then caches the HTML and cleaned text under `data/`.

---

## RAG stages — one module per phase

| Stage | Module | What it does |
|-------|--------|--------------|
| 1. Loading | `groww_rag/stage1_loading.py` | Fetches the five approved pages, caches raw HTML, strips Groww's mega-menu/footer, saves clean text. |
| 2. Chunking | `groww_rag/stage2_chunking.py` | Builds structure-aware **fact cards**, **section chunks** and **coverage notes**. Skips holdings and return tables. |
| 3. Embedding | `groww_rag/stage3_embedding.py` | Embeds every chunk with **all-MiniLM-L6-v2** (384-dim, Chroma's ONNX build) into a persistent **ChromaDB** collection. |
| 4. Retrieval | `groww_rag/stage4_retrieval.py` | Detects scheme + field, embeds the question, queries ChromaDB, then hybrid re-ranks with keyword overlap, field bonus and scheme bonus. |
| 5. Answer | `groww_rag/stage5_generation.py` | Calls Groq (`qwen/qwen3.8-27b`) or composes an extractive answer, enforces ≤3 sentences, one URL, no performance claims. |

Each stage can be run on its own:

```powershell
.venv\Scripts\python.exe -m scripts.ingest --stage loading
.venv\Scripts\python.exe -m scripts.ingest --stage chunking
.venv\Scripts\python.exe -m scripts.ingest --stage embedding
.venv\Scripts\python.exe -m scripts.retrieve "ELSS lock-in" --k 5
```

`--force` re-fetches the five pages; without it the cached text is reused.

---

## Chunking strategy

Most questions target one field, so the chunker emits **atomic fact cards**:

```
HDFC Flexi Cap Direct Plan Growth — Expense ratio: 0.74%.
HDFC ELSS Tax Saver Fund Direct Plan Growth — Lock-in: 3 years (ELSS tax saver).
HDFC Large Cap Fund Direct Growth — Exit load: 1% if redeemed within 1 year.
```

It also emits:

- **Section chunks** for about, tax implication, minimum investments, exit load
  + stamp duty, and fund-house/support details.
- **Coverage notes** where the indexed pages are silent, e.g. a capital-gains
  statement walkthrough is not present; the pages list AMC and CAMS contacts.
- **No** holdings tables, return tables, manager bios or "compare funds" widgets.

Current build: **81 chunks** — 51 facts, 22 sections, 8 coverage notes.

---

## Retrieval and answer rules

Retrieval is deliberately transparent:

```
final_score = vector_similarity
            + 0.25 × query_keyword_overlap
            + 0.35 × exact_field_match
            + 0.10 × scheme_match
```

- The scheme is detected from aliases such as `flexi cap`, `elss`, `mid cap`.
- The field is detected from synonyms such as `TER`, `lock-in`, `minimum SIP`.
- For a named scheme, ChromaDB filters to that scheme's chunks first.

Before retrieval, guardrails run in this order:

1. **PII** — PAN, Aadhaar, account numbers, OTPs, emails, phone numbers are
   rejected and never echoed back.
2. **About** — questions about the assistant itself ("what is this chatbot
   about?", "what can you do?", "who are you?") get a short introduction: the
   five-page scope, what it can answer, how sources are cited, and what it
   refuses. Named schemes or fields always go through retrieval instead.
3. **Advice** — "Should I buy/sell?", "best fund", "portfolio", "safe?" get a
   polite facts-only reply plus SEBI Investor Education.
4. **Performance** — returns/CAGR/XIRR/performance questions are refused and
   pointed to the official scheme page.
5. **Greeting** — a short welcome with suggested facts.
6. **Scope** — other AMCs and unrelated topics are declined; the five-page
   scope is stated.

Answers are capped at three sentences. The LLM's URL is validated against the
retrieved chunks; if it is missing or invalid, the best retrieved chunk's URL is
used. The API returns the citation separately so the UI can render exactly one
link card.

---

## API

```http
GET  /api/health
GET  /api/sources
POST /api/chat
```

Example request:

```json
{
  "message": "What is the expense ratio of HDFC Flexi Cap Fund?",
  "history": []
}
```

Example response (abridged):

```json
{
  "answer": "HDFC Flexi Cap Direct Plan Growth — Expense ratio: 0.74%.",
  "kind": "answer",
  "citation": {
    "title": "HDFC Flexi Cap Direct Plan Growth",
    "url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    "domain": "groww.in",
    "label": "Official source"
  },
  "last_updated": "29 Nov 2026",
  "disclaimer": "Facts-only. No investment advice.",
  "model": "extractive",
  "used_fallback": true,
  "trace": [
    {"stage": "Loading", "detail": "5 official Groww pages (cached at ingest)", "ms": 0},
    {"stage": "Chunking", "detail": "81 fact and section chunks", "ms": 0},
    {"stage": "Embedding", "detail": "all-MiniLM-L6-v2 · 384-dim", "ms": 0},
    {"stage": "Retrieval", "detail": "ChromaDB cosine · top 5", "ms": 12},
    {"stage": "Answer", "detail": "extractive", "ms": 1}
  ],
  "retrieved": [],
  "note": "GROQ_API_KEY is not set"
}
```

---

## Verification

```powershell
$env:PYTHONIOENCODING="utf-8"
.venv\Scripts\python.exe -m scripts.smoke_test
```

The smoke test covers 18 end-to-end checks: five factual fields, statement
coverage, advice refusal, performance refusal, PII refusal, out-of-scope AMC,
greeting, five questions about the assistant itself, and one check that a
scheme question phrased as a meta question still retrieves the fact. Expected
result: **18/18 checks passed**.

Useful demo questions:

- What is the expense ratio of HDFC Flexi Cap Fund?
- What is the lock-in period for HDFC ELSS Tax Saver Fund?
- Minimum SIP for HDFC Mid Cap Fund?
- Exit load of HDFC Large Cap Fund?
- What is the benchmark of HDFC ELSS?
- How do I download my capital gains statement?
- Should I buy HDFC Mid Cap Fund? *(refused, SEBI education link)*
- What returns will I get from ELSS? *(refused, official page link)*

---

## Project structure

```
growwchatbot/
├─ api/main.py                  FastAPI routes + static hosting
├─ groww_rag/
│  ├─ config.py                 paths, env, settings
│  ├─ corpus.py                 the five sources + field vocabulary
│  ├─ models.py                 Source / LoadedDocument / Chunk / RetrievedChunk
│  ├─ stage1_loading.py         fetch + clean
│  ├─ stage2_chunking.py        fact cards, sections, coverage notes
│  ├─ stage3_embedding.py       all-MiniLM-L6-v2 + ChromaDB
│  ├─ stage4_retrieval.py       scheme/field detection + hybrid search
│  ├─ guards.py                 PII, advice, performance, intro, scope
│  ├─ stage5_generation.py      Groq + extractive fallback + citation rules
│  └─ pipeline.py               orchestration, trace, response shape
├─ scripts/
│  ├─ ingest.py                 run stages individually or all
│  ├─ retrieve.py               inspect retrieval without an LLM
│  └─ smoke_test.py             18 end-to-end checks
├─ web/                         index.html, styles.css, app.js, favicon.svg, fonts/
├─ docs/                        problem statement + architecture
├─ data/                        raw HTML, cleaned text, chunks, ChromaDB
├─ requirements.txt
└─ .env.example
```

---

## Privacy

- **No PII.** PAN, Aadhaar, account numbers, OTPs, emails and phone numbers are
  rejected before retrieval and the matched value is never echoed back. The API
  does not log message text.
- **No conversation storage.** History lives in the browser for follow-up
  context and is sent only with the current request; nothing is persisted
  server-side.
- **No performance claims.** Return tables are intentionally excluded at
  chunking time, so the assistant cannot quote or compare returns.

## Known limits

- **Five pages only.** The assistant covers the HDFC Mutual Fund AMC overview
  and the Direct Growth pages for Large Cap, Flexi Cap, ELSS Tax Saver and Mid
  Cap. Other AMCs, other HDFC schemes and unrelated topics are declined rather
  than answered from outside knowledge.
- **Point-in-time data.** Facts reflect the pages as fetched on **29 Nov 2026**
  (81 chunks). There is no live NAV, AUM or return feed; re-run
  `.venv\Scripts\python.exe -m scripts.ingest --force` to refresh, then re-run
  the smoke test.
- **Statements are partial.** The indexed pages list AMC/RTA contacts but do not
  contain a step-by-step capital-gains statement download guide, so the
  assistant returns the contacts and says the walkthrough is not on the page.
- **One scheme per answer.** Multi-scheme questions are split into separate
  questions so every answer stays tied to a single official page; comparisons
  are not produced.
- **Extractive demo mode by default.** With `GROQ_API_KEY` empty, answers are
  composed directly from retrieved chunks and read tersely. The Groq path is
  optional and uses the same guardrails and citation checks.
- **English and typed questions only.** There is no voice input, translation or
  multilingual retrieval.
- **Serverless cold start.** The first query on a fresh Vercel instance can take
  ~20 s while the ~90 MB ONNX model downloads to `/tmp`; later queries on that
  instance are fast.
- **Public demo.** There is no authentication, per-user quota or rate limiting;
  it is intended for evaluation, not production traffic.
- **Parsing depends on page structure.** Groww markup changes can drop a fact or
  a coverage note; re-ingest and run the smoke test after any refresh.

## Documentation

- [Sample Q&A](docs/sample-qa.md) — ten real questions with the assistant's
  verbatim answers and source links.
- [Disclaimer snippet](docs/disclaimer.md) — the exact facts-only / no-advice
  wording used in the UI and API.
- [Architecture](docs/architecture.md) — detailed design, retrieval scoring and
  deployment notes.
