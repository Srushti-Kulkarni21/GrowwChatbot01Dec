"""Stage 3 — EMBEDDING.

Embeds every chunk with all-MiniLM-L6-v2 (384 dimensions) and writes the
vectors into a persistent ChromaDB collection. The embedding function is
Chroma's ONNX build of the same MiniLM model, so no PyTorch is required.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

from .config import INDEX_MANIFEST_PATH, ROOT, Settings, get_settings
from .models import Chunk
from .runtime import writable_chroma_dir, writable_embedder_cache, ensure_onnx_model

EMBEDDING_MODEL = "all-MiniLM-L6-v2"
EMBEDDING_DIM = 384


def _display_path(path) -> str:
    """Store project-relative paths in the manifest so it stays portable."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


@lru_cache(maxsize=1)
def get_embedder():
    """Return the all-MiniLM-L6-v2 embedding function (downloaded once)."""
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

    cache = writable_embedder_cache(ONNXMiniLM_L6_V2.DOWNLOAD_PATH)
    if cache is not None:
        ensure_onnx_model(cache)
        ONNXMiniLM_L6_V2.DOWNLOAD_PATH = cache
    return ONNXMiniLM_L6_V2()


def embed_texts(texts: list[str]) -> list[list[float]]:
    vectors = get_embedder()(texts)
    return [[float(value) for value in vector] for vector in vectors]


def get_client(settings: Settings | None = None):
    import chromadb
    from chromadb.config import Settings as ChromaSettings

    cfg = settings or get_settings()
    path = writable_chroma_dir(cfg.chroma_dir)
    return chromadb.PersistentClient(
        path=str(path),
        settings=ChromaSettings(anonymized_telemetry=False),
    )


def get_collection(settings: Settings | None = None):
    cfg = settings or get_settings()
    return get_client(cfg).get_collection(cfg.collection_name)


def build_index(
    chunks: list[Chunk],
    settings: Settings | None = None,
    batch_size: int = 64,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    client = get_client(cfg)

    try:
        client.delete_collection(cfg.collection_name)
    except Exception:  # noqa: BLE001 - collection may not exist yet
        pass

    collection = client.create_collection(
        name=cfg.collection_name,
        embedding_function=None,
        metadata={"hnsw:space": "cosine"},
    )

    dimension = 0
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        vectors = embed_texts([chunk.embed_text for chunk in batch])
        if vectors:
            dimension = len(vectors[0])
        collection.add(
            ids=[chunk.id for chunk in batch],
            embeddings=vectors,
            documents=[chunk.text for chunk in batch],
            metadatas=[chunk.metadata() for chunk in batch],
        )

    manifest = {
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "chunks": len(chunks),
        "dimension": dimension or EMBEDDING_DIM,
        "embedding_model": EMBEDDING_MODEL,
        "collection": cfg.collection_name,
        "chroma_dir": _display_path(cfg.chroma_dir),
    }
    INDEX_MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"  indexed {manifest['chunks']} chunks · {manifest['dimension']}-dim "
        f"· {EMBEDDING_MODEL} · chroma at {cfg.chroma_dir}"
    )
    return manifest


def index_stats(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    if not INDEX_MANIFEST_PATH.exists():
        return {"ready": False, "collection": cfg.collection_name}
    try:
        manifest = json.loads(INDEX_MANIFEST_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"ready": False, "collection": cfg.collection_name}
    manifest["ready"] = True
    return manifest
