"""Orchestrates the five stages and applies the pre-retrieval guardrails."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from urllib.parse import urlparse

from .config import CHUNKS_PATH, Settings, get_settings
from .corpus import AMC_SOURCE, EDUCATION_URL
from .guards import GuardResult, check
from .stage3_embedding import index_stats
from .stage4_retrieval import detect_field, detect_schemes, retrieve
from .stage5_generation import GeneratedAnswer, generate_answer

DISCLAIMER = "Facts-only. No investment advice."
MIN_SCORE = 0.15


class IndexNotReady(RuntimeError):
    pass


def _citation(url: str, title: str) -> dict[str, str]:
    domain = urlparse(url).netloc.replace("www.", "")
    return {
        "title": title,
        "url": url,
        "domain": domain,
        "label": "Educational source" if url == EDUCATION_URL else "Official source",
    }


class ChatPipeline:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._chunk_count = 0
        self._last_updated = ""
        self._read_corpus_meta()

    def _read_corpus_meta(self) -> None:
        if not CHUNKS_PATH.exists():
            return
        try:
            payload = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return
        self._chunk_count = len(payload)
        dates = [item.get("fetched_at", "") for item in payload if item.get("fetched_at")]
        if dates:
            try:
                self._last_updated = datetime.fromisoformat(max(dates)).strftime("%d %b %Y")
            except ValueError:
                self._last_updated = ""

    def last_updated(self) -> str:
        return self._last_updated or datetime.now().strftime("%d %b %Y")

    def health(self) -> dict:
        stats = index_stats(self.settings)
        return {
            "status": "ok" if stats.get("ready") else "index_missing",
            "index_ready": bool(stats.get("ready")),
            "chunks": stats.get("chunks", self._chunk_count),
            "embedding_model": stats.get("embedding_model", "all-MiniLM-L6-v2"),
            "llm_model": self.settings.groq_model,
            "llm_configured": bool(self.settings.groq_api_key),
            "last_updated": self.last_updated(),
        }

    def _resolve_query(self, message: str, history: list[dict] | None) -> str:
        previous = [
            h.get("content", "")
            for h in (history or [])
            if h.get("role") == "user" and h.get("content")
        ]
        if previous and (
            len(message.split()) <= 4 or re.search(r"\b(it|that|this|same|there)\b", message, re.I)
        ):
            return f"{previous[-1]} {message}"
        return message

    def _respond(
        self,
        answer: str,
        kind: str,
        url: str,
        title: str,
        *,
        retrieved: list | None = None,
        trace: list[dict] | None = None,
        model: str = "extractive",
        used_fallback: bool = True,
        note: str | None = None,
    ) -> dict:
        return {
            "answer": answer,
            "kind": kind,
            "citation": _citation(url, title),
            "last_updated": self.last_updated(),
            "disclaimer": DISCLAIMER,
            "model": model,
            "used_fallback": used_fallback,
            "trace": trace or self._static_trace(),
            "retrieved": [item.to_dict() for item in (retrieved or [])],
            "note": note,
        }

    def _static_trace(self) -> list[dict]:
        return [
            {"stage": "Loading", "detail": "5 official Groww pages (cached at ingest)", "ms": 0},
            {"stage": "Chunking", "detail": f"{self._chunk_count} fact and section chunks", "ms": 0},
            {"stage": "Embedding", "detail": "all-MiniLM-L6-v2 · 384-dim", "ms": 0},
            {"stage": "Retrieval", "detail": "ChromaDB cosine similarity", "ms": 0},
            {"stage": "Answer", "detail": "Guardrail response", "ms": 0},
        ]

    def _guard_response(self, guard: GuardResult) -> dict:
        trace = None
        if guard.kind == "about":
            trace = self._static_trace()
            trace[-1] = {"stage": "Answer", "detail": "Built-in introduction", "ms": 0}
        return self._respond(
            guard.reply or "",
            guard.kind,
            guard.citation_url or AMC_SOURCE.url,
            guard.citation_title or AMC_SOURCE.title,
            trace=trace,
        )

    def answer(self, message: str, history: list[dict] | None = None) -> dict:
        message = (message or "").strip()
        if not message:
            raise ValueError("Empty question")

        schemes = detect_schemes(message)
        field = detect_field(message)
        scheme_matches = [item for item in schemes if item.kind == "scheme"]

        if len(scheme_matches) > 1:
            names = " and ".join(item.title for item in scheme_matches[:2])
            return self._respond(
                "I answer one scheme at a time so each answer stays tied to a single "
                f"official page. Ask me about {names} separately.",
                "scope",
                AMC_SOURCE.url,
                AMC_SOURCE.title,
            )

        scheme = (
            scheme_matches[0]
            if scheme_matches
            else (schemes[0] if len(schemes) == 1 else None)
        )

        guard = check(message, scheme, field, self.settings)
        if guard.kind != "ok":
            return self._guard_response(guard)

        if not index_stats(self.settings).get("ready"):
            raise IndexNotReady("Run `python -m scripts.ingest` first.")

        query = self._resolve_query(message, history)
        retrieval_start = time.perf_counter()
        retrieved = retrieve(
            query, k=self.settings.top_k, settings=self.settings, scheme=scheme, field=field
        )
        retrieval_ms = int((time.perf_counter() - retrieval_start) * 1000)

        if not retrieved or retrieved[0].score < MIN_SCORE:
            return self._respond(
                "I couldn't find that in the five indexed Groww pages. I can answer "
                "facts about expense ratio, exit load, minimum SIP, lock-in, riskometer, "
                "benchmark and statements for the HDFC schemes listed in scope.",
                "not_found",
                AMC_SOURCE.url,
                AMC_SOURCE.title,
            )

        generation_start = time.perf_counter()
        generated: GeneratedAnswer = generate_answer(
            message, retrieved, field, self.settings, history
        )
        generation_ms = int((time.perf_counter() - generation_start) * 1000)

        trace = [
            {"stage": "Loading", "detail": "5 official Groww pages (cached at ingest)", "ms": 0},
            {"stage": "Chunking", "detail": f"{self._chunk_count} fact and section chunks", "ms": 0},
            {"stage": "Embedding", "detail": "all-MiniLM-L6-v2 · 384-dim", "ms": 0},
            {"stage": "Retrieval", "detail": f"ChromaDB cosine · top {len(retrieved)}", "ms": retrieval_ms},
            {"stage": "Answer", "detail": generated.model, "ms": generation_ms},
        ]
        return self._respond(
            generated.body,
            "answer",
            generated.citation_url,
            generated.citation_title,
            retrieved=retrieved,
            trace=trace,
            model=generated.model,
            used_fallback=generated.used_fallback,
            note=generated.note,
        )
