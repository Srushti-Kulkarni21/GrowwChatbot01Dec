# Architecture — GrowwChatbot

Facts-only RAG assistant for five official Groww pages covering HDFC Mutual
Fund and four of its schemes. The design optimises for **grounding,
transparency and demo reliability** rather than breadth.

---

## 1. System overview

```
Browser (web/)
   │  POST /api/chat  { message, history }
   ▼
FastAPI (api/main.py)
   ▼
ChatPipeline (groww_rag/pipeline.py)
   │
   ├─ 0. Guardrails ............ guards.py
   │     PII → about → advice → performance → greeting → scope
   │
   ├─ 1. Loading ............... stage1_loading.py   (at ingest time)
   ├─ 2. Chunking .............. stage2_chunking.py  (at ingest time)
   ├─ 3. Embedding ............. stage3_embedding.py (at ingest time)
   ├─ 4. Retrieval ............. stage4_retrieval.py (per question)
   └─ 5. Answer ................ stage5_generation.py
         Groq qwen/qwen3.8-27b, or deterministic extractive fallback
   ▼
{ answer, citation, last_updated, trace, retrieved, … }
```

Ingestion is offline and idempotent. Serving only needs the persisted ChromaDB
collection and the cached chunks.

---

## 2. Corpus and scope

`groww_rag/corpus.py` is the single source of truth:

| id | scheme | category | URL |
|----|--------|----------|-----|
| `amc` | HDFC Mutual Fund | AMC | `/mutual-funds/amc/hdfc-mutual-funds` |
| `large-cap` | HDFC Large Cap Fund Direct Growth | Large Cap | `/mutual-funds/hdfc-large-cap-fund-direct-growth` |
| `flexi-cap` | HDFC Flexi Cap Direct Plan Growth | Flexi Cap | `/mutual-funds/hdfc-equity-fund-direct-growth` |
| `elss` | HDFC ELSS Tax Saver Fund Direct Plan Growth | ELSS | `/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth` |
| `mid-cap` | HDFC Mid Cap Fund Direct Growth | Mid Cap | `/mutual-funds/hdfc-mid-cap-fund-direct-growth` |

Only these URLs are fetched. The loader never follows links. The AMC page is
used for fund-house facts and coverage; each scheme page supplies that scheme's
facts.

---

## 3. Stage 1 — Loading

Module: `groww_rag/stage1_loading.py`

1. Fetch with a browser user agent, redirects enabled, 35 s timeout, two retries.
2. Cache raw HTML in `data/raw/<id>.html`.
3. Parse with BeautifulSoup + lxml; remove `script`, `style`, `noscript`, `svg`,
   `iframe`, `form`, `nav`, `footer`, `aside`, `template`.
4. Extract visible text and slice away Groww's mega-menu and footer:
   - scheme pages: start at `<scheme name> Equity|ELSS`, end at
     `Home > Mutual Funds >`;
   - AMC page: start at `HDFC Mutual Fund AUM ₹`.
5. Write clean text to `data/processed/<id>.txt` and fetch metadata to
   `<id>.meta.json` + `manifest.json`.

Cached text is reused unless `--force` is passed. If a re-fetch fails, the
cached copy is used with a warning, so demos do not break on network hiccups.

Observed sizes: AMC ≈ 12.5k chars, scheme pages ≈ 8.7k–10.9k chars.

---

## 4. Stage 2 — Chunking

Module: `groww_rag/stage2_chunking.py`

### Why this strategy

Groww scheme pages are tabular and widget-heavy. Naive fixed-size chunking
splits a field label from its value and mixes in return tables. Instead, the
chunker mirrors the page's information architecture:

| Chunk type | Purpose | Example |
|------------|---------|---------|
| `fact` | One atomic field per chunk, used for most questions | `HDFC Flexi Cap … — Expense ratio: 0.74%.` |
| `section` | Multi-sentence blocks that must stay together | About, tax implication, minimum investments, contacts |
| `coverage_note` | Explicitly records what the indexed pages do not contain | statement walkthrough, non-ELSS lock-in |

Facts extracted per scheme: expense ratio, minimum SIP, minimum lumpsum, exit
load, lock-in (ELSS only), riskometer, benchmark, NAV, AUM, rating, launch date,
investment objective, fund manager.

Deliberately excluded: holdings, return tables, "compare similar funds",
manager bios, calculators, NAV history. This prevents performance leakage and
keeps embeddings focused.

Coverage notes are not hallucinations: they state an absence and then list
contact details that *are* on the page.

Current build: **81 chunks** — 51 facts, 22 sections, 8 coverage notes.

### Embedding text vs display text

Each chunk has:

- `text` — what the user sees and what is stored as the Chroma document;
- `embed_text` — `text` plus field synonyms (`TER`, `redemption charge`,
  `lock-in`, `capital gains statement`, …), scheme and category.

This improves recall for paraphrases without polluting the answer text.

### Metadata schema

```json
{
  "source_id": "flexi-cap",
  "url": "https://groww.in/...",
  "title": "HDFC Flexi Cap Direct Plan Growth",
  "scheme": "HDFC Flexi Cap Direct Plan Growth",
  "category": "Flexi Cap",
  "section": "Expense ratio",
  "field": "expense_ratio",
  "chunk_type": "fact",
  "fetched_at": "2026-11-29T05:19:00+00:00"
}
```

`fetched_at` drives the UI's **"Last updated from sources: …"** line.

---

## 5. Stage 3 — Embedding

Module: `groww_rag/stage3_embedding.py`

- Model: **all-MiniLM-L6-v2**, 384 dimensions.
- Implementation: Chroma's `ONNXMiniLM_L6_V2` embedding function. Same model,
  no PyTorch dependency.
- Store: persistent ChromaDB at `data/chroma`, collection `hdfc_mf_facts`,
  cosine space (`{"hnsw:space": "cosine"}`).
- On rebuild: delete and recreate the collection, add in batches of 64 with
  explicit embeddings, documents and metadata.
- Manifest: `data/processed/index_manifest.json` records count, dimension,
  model, build time and collection name.

`scripts/ingest --stage embedding` rebuilds only this stage.

---

## 6. Stage 4 — Retrieval

Module: `groww_rag/stage4_retrieval.py`

### Query understanding

- `detect_schemes(query)` checks aliases with word boundaries:
  `flexi cap`, `flexicap`, `elss`, `tax saver`, `mid cap`, `large cap`, `hdfc amc`, …
- `detect_field(query)` checks a synonym table. The longest matching keyword
  wins, so `capital gains statement` beats `capital gains tax`, and
  `riskometer` beats `risk`.

### Search

1. Embed the question with the same MiniLM model.
2. Query ChromaDB for `max(3k, 12)` candidates. If one scheme is named, filter
   with `where={"source_id": "<id>"}`; if that returns fewer than two rows,
   retry unfiltered.
3. Re-rank:

```
score = max(0, 1 − cosine_distance)
      + 0.25 × (|query_tokens ∩ chunk_tokens| / |query_tokens|)
      + 0.35 × exact_field_match
      + 0.10 × scheme_match
```

4. Deduplicate by chunk id and return top `k` (default 5).

The field bonus is what makes "What is the exit load?" reliably beat a generic
about chunk that happens to mention fees. The scheme bonus and filter prevent
cross-scheme contamination.

`scripts/retrieve.py` exposes this stage for inspection, including vector,
lexical and field-match components.

---

## 7. Guardrails

Module: `groww_rag/guards.py`

Runs **before** retrieval and generation. Order is intentional:

1. **Length** — over 600 characters gets a short request to narrow the question.
2. **PII** — email, PAN (`ABCDE1234F`), Aadhaar, OTP context, Indian phone
   numbers, 9–18 digit account numbers. The matched value is never echoed.
3. **About** — "what is this chatbot about?", "what can you do?", "who are
   you?", "how do you work?". A short introduction covering the five-page
   scope, example facts, how answers are sourced, and what is refused. Skipped
   when the message names a scheme or a fact field, so those still retrieve.
4. **Advice** — `should I`, `buy/sell/hold`, `recommend`, `best fund`,
   `better`, `portfolio`, `allocation`, `safe to invest`, `guarantee`, …
   Reply + SEBI Investor Education link.
5. **Performance** — `returns` (except "Total Return Index"), CAGR, XIRR,
   annualised, performance, profit, "how much will…". Reply + the relevant
   official scheme page.
6. **Greeting** — short welcome + AMC page.
7. **Scope** — another AMC name (SBI, ICICI, Axis, …) or no mutual-fund
   vocabulary at all. Reply + AMC page.

`kind` values returned by the API: `answer`, `advice`, `performance`, `pii`,
`greeting`, `about`, `out_of_scope`, `not_found`, `too_long`, `scope`.

---

## 8. Stage 5 — Answer generation

Module: `groww_rag/stage5_generation.py`

### LLM path

- Endpoint: Groq OpenAI-compatible chat completions.
- Model: `qwen/qwen3.8-27b`; fallbacks `qwen/qwen3-32b`,
  `llama-3.3-70b-versatile` (configurable in `.env`).
- System prompt enforces: source-only, ≤3 sentences, no advice, no performance,
  exactly one source URL, no PII, say when the answer is not in the excerpts.
- `thinking…` / ` thinking` blocks are stripped.
- Temperature 0.2, max 500 tokens.

### Extractive path

Used when `GROQ_API_KEY` is absent or every model call fails. The best matching
fact chunk is returned verbatim (or the best section/coverage note), capped at
three sentences. This makes the demo fully functional offline.

### Citation enforcement

1. Collect the allowed URLs from retrieved chunks.
2. Find URLs in the LLM output; use the first one that is in the allowed set.
3. If none, use the top chunk's URL.
4. Remove all URLs and `Source:` labels from the answer body.
5. Remove sentences that look like performance claims.
6. Reject advice-like output and fall back to the extractive answer.
7. Cap at three sentences, preserving `Rs.`, `No.`, `e.g.` abbreviations.

The API returns the citation as an object; the UI renders exactly one link card.

---

## 9. API and response contract

`api/main.py`:

| Route | Purpose |
|-------|---------|
| `GET /` | Serves `web/index.html` |
| `GET /static/*` | CSS, JS, favicon |
| `GET /api/health` | index readiness, chunk count, model, LLM configured |
| `GET /api/sources` | the five approved sources |
| `POST /api/chat` | `{ message, history }` → answer payload |

Response fields:

```json
{
  "answer": "…",
  "kind": "answer",
  "citation": {"title": "…", "url": "…", "domain": "groww.in", "label": "Official source"},
  "last_updated": "29 Nov 2026",
  "disclaimer": "Facts-only. No investment advice.",
  "model": "extractive | qwen/qwen3.8-27b | …",
  "used_fallback": true,
  "trace": [{"stage": "Loading", "detail": "…", "ms": 0}],
  "retrieved": [{"section": "…", "scheme": "…", "score": 1.46, "snippet": "…"}],
  "note": "GROQ_API_KEY is not set"
}
```

Errors: 503 when the index is missing, 400 for empty/oversized input, 500 with a
generic message. Exception logs never include user text.

CORS is open for the local demo so the static UI can also be opened from a
different local port; there are no credentials or cookies.

---

## 10. UI

`web/index.html`, `web/styles.css`, `web/app.js`.

- Two-column desktop layout: 292 px sidebar, chat column, sticky composer.
- Sidebar: Groww mark, five in-scope pages, facts-only note.
- Welcome: headline, explanation, three example cards, disclaimer line.
- Chat: user bubble right, assistant card left, source card, "Last updated from
  sources", copy button, collapsible **"How this answer was built"** with stage
  timings and retrieved snippets.
- Refusals get an amber treatment and a guardrail label.
- Mobile: sidebar becomes an off-canvas drawer with a scrim.
- Conversation history lives in memory and is sent only as short context for
  follow-ups; only the light/dark theme preference is saved in `localStorage`.
- All model-provided text is escaped before insertion; only a tiny markdown
  subset (`**bold**`, `` `code` ``, paragraphs) is rendered.

---

## 11. Reliability decisions

| Decision | Why |
|----------|-----|
| Fact-card chunks | One question → one field; avoids label/value splits and return-table noise. |
| Coverage notes | Lets the assistant say "not on the indexed page" without inventing steps. |
| Hybrid re-rank | Vector search alone confuses "exit load" with "expense ratio"; field bonus fixes it. |
| Single-scheme answers | Keeps one citation per answer and avoids comparisons. |
| Extractive fallback | Demo works without an API key or when Groq is rate-limited. |
| URL validation | The LLM cannot introduce a source that was not retrieved. |
| Guardrails before retrieval | PII never reaches embeddings, logs or the LLM. |
| Cached pages | Stable facts across demo runs; refresh explicitly with `--force`. |

---

## 12. Known limitations

- Facts are point-in-time (page fetch date), not live NAV or AUM.
- Only five pages and four schemes; no fund-manager bios, holdings or returns.
- Statement queries are answered with a coverage note + AMC/CAMS contacts, not a
  step-by-step Groww app walkthrough, because the indexed pages do not contain
  one.
- The Groq path is wired and guarded but was verified here in extractive mode
  (no API key present).
- No authentication or rate limiting; this is a local demo, not a production
  service.
