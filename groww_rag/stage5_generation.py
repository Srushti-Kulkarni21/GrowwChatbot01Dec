"""Stage 5 — GENERATION.

Builds a grounded, ≤3-sentence answer with exactly one citation. Uses Groq
when GROQ_API_KEY is set; otherwise (or on any failure) falls back to a
deterministic extractive answer built from the retrieved chunks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

from .config import Settings, get_settings
from .corpus import SOURCE_BY_URL
from .models import RetrievedChunk

SYSTEM_PROMPT = """You are the Groww Mutual Fund Facts Assistant, a facts-only FAQ assistant for HDFC Mutual Fund schemes.

Rules:
- Answer only from the SOURCE EXCERPTS. Never use outside knowledge.
- Answer in at most 3 sentences. No preamble, no headings, no tables.
- Never give investment advice or opinions. Never say buy, sell, hold, recommend or rank.
- Never state, estimate or compare investment returns or performance. Tax-treatment facts copied from the excerpts (for example, "returns are taxed at 20%") are allowed.
- Include exactly one URL copied verbatim from the excerpts, at the end, as: Source: <url>
- Never ask for or repeat PAN, Aadhaar, account numbers, OTPs, emails or phone numbers.
- If the excerpts do not contain the answer, say it is not in the indexed pages and cite the most relevant URL.
- Be precise with numbers and scheme names."""

URL_RE = re.compile(r"https?://[^\s<>\)\]\"']+")
ABBREV_RE = re.compile(r"\b(Rs|Mr|Mrs|Ms|Dr|No|vs|e\.g|i\.e|etc)\.", re.I)
PERF_SENT_RE = re.compile(
    r"\b(cagr|xirr|annuali[sz]ed|past performance|fund returns|category average|historic returns)\b"
    r"|\breturns?\b[^.]{0,25}\b(of|were|was|have been|gave|generated|delivered)\b",
    re.I,
)
BAD_ADVICE_RE = re.compile(r"\b(you should|i recommend|i suggest|buy this|sell this|hold this)\b", re.I)


@dataclass
class GeneratedAnswer:
    body: str
    citation_url: str
    citation_title: str
    model: str
    used_fallback: bool
    note: str | None = None


def _title_for(url: str, retrieved: list[RetrievedChunk]) -> str:
    if url in SOURCE_BY_URL:
        return SOURCE_BY_URL[url].title
    for item in retrieved:
        if item.chunk.url == url:
            return item.chunk.title
    return "Official source"


def _allowed_urls(retrieved: list[RetrievedChunk]) -> list[str]:
    urls: list[str] = []
    for item in retrieved:
        if item.chunk.url not in urls:
            urls.append(item.chunk.url)
    return urls


def build_context(retrieved: list[RetrievedChunk], limit: int = 6000) -> str:
    blocks: list[str] = []
    used = 0
    for index, item in enumerate(retrieved, start=1):
        block = (
            f"[S{index}] {item.chunk.title} | {item.chunk.section} | {item.chunk.url}\n"
            f"{item.chunk.text}"
        )
        if used + len(block) > limit:
            break
        blocks.append(block)
        used += len(block)
    return "\n\n".join(blocks)


def _limit_sentences(text: str, limit: int) -> str:
    protected = ABBREV_RE.sub(lambda m: m.group(0)[:-1] + "<DOT>", text)
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9₹\"'(])", protected) if p.strip()]
    if not parts:
        return text.strip()
    joined = " ".join(parts[:limit]).replace("<DOT>", ".")
    if not joined.endswith((".", "!", "?")):
        joined += "."
    return joined


def _strip_performance(text: str) -> str:
    parts = re.split(r"(?<=[.!?])\s+", text)
    kept = [p for p in parts if not PERF_SENT_RE.search(p)]
    return " ".join(kept).strip()


def _clean_body(raw: str, allowed: list[str]) -> str:
    raw = re.sub(r"(?is)source\s*:\s*https?://\S+", "", raw)
    raw = re.sub(r"(?is)^\s*answer\s*:\s*", "", raw)
    for url in URL_RE.findall(raw):
        raw = raw.replace(url, "")
    raw = re.sub(r"[ \t]+", " ", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return raw.strip(" \n:;-")


def _pick_citation(raw: str, allowed: list[str], fallback: str) -> str:
    found = [url.rstrip(".,;)") for url in URL_RE.findall(raw)]
    for url in found:
        if url in allowed:
            return url
    return fallback


def _extractive(question: str, retrieved: list[RetrievedChunk], field: str | None, limit: int) -> str:
    best = retrieved[0]
    if field:
        for item in retrieved:
            if item.chunk.field == field and item.chunk.chunk_type == "fact":
                best = item
                break
    text = best.chunk.text
    text = _strip_performance(text)
    return _limit_sentences(text, limit)


def _groq_call(model: str, messages: list[dict], api_key: str) -> str:
    response = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 500,
            "top_p": 0.9,
        },
        timeout=40,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Groq HTTP {response.status_code}: {response.text[:200]}")
    payload = response.json()
    return payload["choices"][0]["message"]["content"] or ""


def _strip_think(text: str) -> str:
    text = re.sub(r"(?is)thinking.*? response", "", text)
    text = re.sub(r"(?is)</?think>", "", text)
    return text.strip()


def generate_answer(
    question: str,
    retrieved: list[RetrievedChunk],
    field: str | None,
    settings: Settings | None = None,
    history: list[dict] | None = None,
) -> GeneratedAnswer:
    cfg = settings or get_settings()
    best = retrieved[0]
    allowed = _allowed_urls(retrieved)
    fallback_body = _extractive(question, retrieved, field, cfg.max_sentences)

    if not cfg.groq_api_key:
        return GeneratedAnswer(
            fallback_body, best.chunk.url, _title_for(best.chunk.url, retrieved),
            "extractive", True, "GROQ_API_KEY is not set",
        )

    recent = [
        re.sub(r"https?://\S+", "", h.get("content", ""))[:200]
        for h in (history or [])
        if h.get("role") == "user"
    ][-2:]
    history_note = (
        f"\nRecent user questions (context only): {' | '.join(recent)}" if recent else ""
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Question: {question}{history_note}\n\nSOURCE EXCERPTS:\n"
                f"{build_context(retrieved)}\n\n"
                "Answer in at most 3 sentences and end with exactly one Source URL from the excerpts."
            ),
        },
    ]

    models = [cfg.groq_model, *cfg.groq_fallback_models]
    seen: set[str] = set()
    raw = ""
    model_used = ""
    last_error = ""
    for model in models:
        if model in seen:
            continue
        seen.add(model)
        try:
            raw = _strip_think(_groq_call(model, messages, cfg.groq_api_key))
            if raw:
                model_used = model
                break
        except Exception as exc:  # noqa: BLE001 - try the next model
            last_error = str(exc)

    if not raw:
        return GeneratedAnswer(
            fallback_body, best.chunk.url, _title_for(best.chunk.url, retrieved),
            "extractive", True, f"LLM unavailable: {last_error[:160]}",
        )

    citation = _pick_citation(raw, allowed, best.chunk.url)
    body = _clean_body(raw, allowed)
    body = _strip_performance(body)
    used_fallback = False
    if not body or BAD_ADVICE_RE.search(body):
        body = fallback_body
        model_used = "extractive"
        used_fallback = True
    body = _limit_sentences(body, cfg.max_sentences)
    return GeneratedAnswer(body, citation, _title_for(citation, retrieved), model_used, used_fallback)
