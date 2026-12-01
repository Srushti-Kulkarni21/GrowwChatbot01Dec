"""Stage 4 — RETRIEVAL.

Embeds the question with the same all-MiniLM-L6-v2 model, asks ChromaDB for
the nearest chunks, then applies a light hybrid re-rank: vector similarity +
keyword overlap + an exact-field bonus + a scheme bonus.
"""

from __future__ import annotations

import re
from typing import Iterable

from .config import Settings, get_settings
from .corpus import FIELDS, SOURCES
from .models import Chunk, RetrievedChunk, Source
from .stage3_embedding import embed_texts, get_collection

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "of", "for", "to", "in", "on",
    "at", "by", "with", "about", "and", "or", "do", "does", "did", "what", "which",
    "who", "how", "much", "many", "me", "my", "i", "you", "it", "this", "that",
    "these", "those", "please", "tell", "give", "show", "can", "could", "would",
    "should", "there", "their", "its", "be", "have", "has", "any", "there",
}


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", text.lower())
        if token not in STOPWORDS and len(token) > 1
    }


def detect_schemes(query: str) -> list[Source]:
    haystack = f" {query.lower()} "
    matches: list[Source] = []
    for source in SOURCES:
        for alias in source.aliases:
            if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", haystack):
                matches.append(source)
                break
    return matches


def detect_field(query: str) -> str | None:
    haystack = query.lower()
    best: str | None = None
    best_len = 0
    for field, meta in FIELDS.items():
        for keyword in meta["keywords"]:  # type: ignore[union-attr]
            if len(keyword) > best_len and re.search(
                rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])", haystack
            ):
                best, best_len = field, len(keyword)
    return best


def _chunk_from_row(chunk_id: str, document: str, meta: dict) -> Chunk:
    return Chunk(
        id=chunk_id,
        text=document,
        embed_text=document,
        source_id=str(meta.get("source_id", "")),
        url=str(meta.get("url", "")),
        title=str(meta.get("title", "")),
        scheme=str(meta.get("scheme", "")),
        category=str(meta.get("category", "")),
        section=str(meta.get("section", "")),
        field=str(meta.get("field") or "") or None,
        chunk_type=str(meta.get("chunk_type", "fact")),
        fetched_at=str(meta.get("fetched_at", "")),
    )


def _query(
    collection,
    embedding: list[float],
    n_results: int,
    where: dict | None,
) -> list[tuple[str, str, dict, float]]:
    kwargs: dict = {
        "query_embeddings": [embedding],
        "n_results": n_results,
        "include": ["documents", "metadatas", "distances"],
    }
    if where:
        kwargs["where"] = where
    result = collection.query(**kwargs)

    ids: Iterable[str] = result.get("ids", [[]])[0]
    documents: Iterable[str] = result.get("documents", [[]])[0]
    metadatas: Iterable[dict] = result.get("metadatas", [[]])[0]
    distances: Iterable[float] = result.get("distances", [[]])[0]
    return list(zip(ids, documents, metadatas, distances))


def retrieve(
    query: str,
    k: int | None = None,
    settings: Settings | None = None,
    scheme: Source | None = None,
    field: str | None = None,
) -> list[RetrievedChunk]:
    cfg = settings or get_settings()
    top_k = k or cfg.top_k
    collection = get_collection(cfg)
    query_tokens = _tokens(query)
    embedding = embed_texts([query])[0]

    where = {"source_id": scheme.id} if scheme and scheme.kind == "scheme" else None
    rows = _query(collection, embedding, max(top_k * 3, 12), where)
    if where and len(rows) < 2:
        rows = _query(collection, embedding, max(top_k * 3, 12), None)

    scored: list[RetrievedChunk] = []
    for chunk_id, document, meta, distance in rows:
        chunk = _chunk_from_row(chunk_id, document, meta)
        vector_score = max(0.0, 1.0 - float(distance))
        doc_tokens = _tokens(document)
        lexical = (
            len(query_tokens & doc_tokens) / len(query_tokens) if query_tokens else 0.0
        )
        field_match = bool(field and chunk.field == field)
        score = vector_score + 0.25 * lexical
        if field_match:
            score += 0.35
        if scheme and chunk.scheme == scheme.scheme:
            score += 0.10
        scored.append(
            RetrievedChunk(
                chunk=chunk,
                score=score,
                vector_score=vector_score,
                lexical_score=lexical,
                field_match=field_match,
            )
        )

    scored.sort(key=lambda item: item.score, reverse=True)
    seen: set[str] = set()
    unique: list[RetrievedChunk] = []
    for item in scored:
        if item.chunk.id in seen:
            continue
        seen.add(item.chunk.id)
        unique.append(item)
    return unique[:top_k]
