"""Runtime helpers for hosts with a read-only filesystem (Vercel, Lambda, ...).

The vector index and the embedding model are generated artifacts. They are
committed so a deployment can answer questions immediately, but a serverless
platform mounts the project read-only. In that case we copy the bundled index
into the platform's temp directory once per instance and let Chroma work there.
"""

from __future__ import annotations

import shutil
import tempfile
from functools import lru_cache
from pathlib import Path


def is_writable(path: Path) -> bool:
    """Return True when we can create files inside ``path``."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".groww-write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


@lru_cache(maxsize=4)
def writable_chroma_dir(bundled: Path) -> Path:
    """Return a writable directory holding the Chroma index.

    If the bundled directory is writable (local dev, a VPS, Render) it is used
    as-is. On a read-only host the index is copied to the temp directory first,
    because Chroma needs to write its SQLite journal and HNSW files.
    """
    if is_writable(bundled):
        return bundled

    target = Path(tempfile.gettempdir()) / "growwchatbot-chroma"
    if not target.exists():
        if bundled.exists():
            shutil.copytree(bundled, target)
        else:
            target.mkdir(parents=True, exist_ok=True)
    return target


@lru_cache(maxsize=4)
def writable_embedder_cache(default: Path) -> Path | None:
    """Return a writable cache path for the ONNX model, or None to keep default.

    Chroma downloads all-MiniLM-L6-v2 (~90 MB) on first use. On a read-only
    host that download would fail, so we point it at the temp directory.
    """
    if is_writable(default):
        return None

    fallback = Path(tempfile.gettempdir()) / "growwchatbot-onnx" / default.name
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback
