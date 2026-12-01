"""Dataclasses shared across the RAG stages."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Source:
    id: str
    title: str
    url: str
    kind: str  # "amc" | "scheme"
    scheme: str
    category: str
    aliases: tuple[str, ...]


@dataclass
class LoadedDocument:
    """Stage 1 output: one cleaned official page."""

    source: Source
    text: str
    page_title: str
    fetched_at: str

    @property
    def char_count(self) -> int:
        return len(self.text)


@dataclass
class Chunk:
    """Stage 2 output: one embeddable unit."""

    id: str
    text: str
    embed_text: str
    source_id: str
    url: str
    title: str
    scheme: str
    category: str
    section: str
    field: str | None
    chunk_type: str  # fact | section | coverage_note
    fetched_at: str

    def metadata(self) -> dict[str, Any]:
        """Chroma metadata must be flat and JSON-serialisable."""
        return {
            "source_id": self.source_id,
            "url": self.url,
            "title": self.title,
            "scheme": self.scheme,
            "category": self.category,
            "section": self.section,
            "field": self.field or "",
            "chunk_type": self.chunk_type,
            "fetched_at": self.fetched_at,
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RetrievedChunk:
    """Stage 4 output."""

    chunk: Chunk
    score: float
    vector_score: float
    lexical_score: float
    field_match: bool

    def to_dict(self) -> dict[str, Any]:
        snippet = self.chunk.text
        if len(snippet) > 220:
            snippet = snippet[:217].rstrip() + "..."
        return {
            "section": self.chunk.section,
            "scheme": self.chunk.scheme,
            "chunk_type": self.chunk.chunk_type,
            "field": self.chunk.field,
            "score": round(self.score, 3),
            "url": self.chunk.url,
            "snippet": snippet,
        }
