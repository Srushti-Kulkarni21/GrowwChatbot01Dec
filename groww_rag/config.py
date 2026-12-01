"""Central configuration for the GrowwChatbot RAG pipeline."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", override=False)

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
DEFAULT_CHROMA_DIR = DATA_DIR / "chroma"
WEB_DIR = ROOT / "web"

CHUNKS_PATH = PROCESSED_DIR / "chunks.json"
MANIFEST_PATH = PROCESSED_DIR / "manifest.json"
INDEX_MANIFEST_PATH = PROCESSED_DIR / "index_manifest.json"

DEFAULT_MODEL = "qwen/qwen3.8-27b"


@dataclass(frozen=True)
class Settings:
    groq_api_key: str
    groq_model: str
    groq_fallback_models: tuple[str, ...]
    top_k: int
    max_sentences: int
    max_question_chars: int
    collection_name: str
    chroma_dir: Path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    fallbacks = os.getenv(
        "GROQ_FALLBACK_MODELS", "qwen/qwen3-32b,llama-3.3-70b-versatile"
    )
    return Settings(
        groq_api_key=(os.getenv("GROQ_API_KEY") or os.getenv("GROWW_GROQ_API_KEY") or "").strip(),
        groq_model=os.getenv("GROQ_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL,
        groq_fallback_models=tuple(x.strip() for x in fallbacks.split(",") if x.strip()),
        top_k=int(os.getenv("TOP_K", "5")),
        max_sentences=3,
        max_question_chars=int(os.getenv("MAX_QUESTION_CHARS", "600")),
        collection_name=os.getenv("CHROMA_COLLECTION", "hdfc_mf_facts"),
        chroma_dir=Path(os.getenv("CHROMA_DIR", str(DEFAULT_CHROMA_DIR))),
    )
