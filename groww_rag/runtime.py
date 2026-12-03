"""Runtime helpers for hosts with a read-only filesystem (Vercel, Lambda, ...).

The vector index and the embedding model are generated artifacts. They are
committed so a deployment can answer questions immediately, but a serverless
platform mounts the project read-only. In that case we copy the bundled index
into the platform's temp directory once per instance and let Chroma work there.
"""

from __future__ import annotations

import shutil
import sys
import tarfile
import tempfile
import urllib.request
from functools import lru_cache
from pathlib import Path

ONNX_FILES = (
    "config.json",
    "model.onnx",
    "special_tokens_map.json",
    "tokenizer_config.json",
    "tokenizer.json",
    "vocab.txt",
)
ONNX_URL = "https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz"
ONNX_MODEL_MIN_BYTES = 80_000_000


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


def _onnx_complete(onnx_dir: Path) -> bool:
    try:
        return all((onnx_dir / name).exists() for name in ONNX_FILES) and (
            onnx_dir / "model.onnx"
        ).stat().st_size >= ONNX_MODEL_MIN_BYTES
    except OSError:
        return False


def ensure_onnx_model(base: Path) -> Path:
    """Make sure all-MiniLM-L6-v2 is extracted under ``base``.

    Chroma's built-in downloader saves the 83 MB ``onnx.tar.gz`` and then
    extracts a 90 MB model next to it, which needs ~173 MB of scratch space.
    On a small ``/tmp`` that fails with ENOSPC and leaves a truncated
    ``model.onnx`` behind. Streaming the archive straight into the extractor
    keeps the peak at ~90 MB and clears any partial copy from earlier runs.
    """
    onnx_dir = base / "onnx"
    if _onnx_complete(onnx_dir):
        return base

    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(ONNX_URL, timeout=180) as response:
        with tarfile.open(fileobj=response, mode="r|gz") as archive:
            if sys.version_info >= (3, 12):
                archive.extractall(path=base, filter="data")
            else:  # pragma: no cover - Python < 3.12
                archive.extractall(path=base)

    if not _onnx_complete(onnx_dir):
        raise OSError("all-MiniLM-L6-v2 extraction did not complete")
    return base
