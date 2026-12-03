"""FastAPI entry point. Serves the chat API and the static UI."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from groww_rag.config import WEB_DIR
from groww_rag.corpus import SOURCES
from groww_rag.pipeline import ChatPipeline, IndexNotReady

logger = logging.getLogger("growwchatbot")
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

app = FastAPI(title="GrowwChatbot", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

pipeline = ChatPipeline()


class ChatTurn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=2000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=800)
    history: list[ChatTurn] = Field(default_factory=list, max_length=8)


@app.get("/api/health")
def health() -> dict:
    return pipeline.health()


@app.get("/api/diagnose")
def diagnose() -> dict:
    """Temporary deployment self-test: reports which retrieval stage fails."""
    import os
    import platform

    from groww_rag.runtime import writable_chroma_dir
    from groww_rag.stage3_embedding import get_collection, get_embedder

    out: dict = {
        "python": sys.version.split()[0],
        "platform": platform.platform()[:100],
        "cwd": os.getcwd(),
        "home": os.environ.get("HOME", ""),
    }
    for label, path in (("tmp", "/tmp"), ("home", os.path.expanduser("~"))):
        try:
            import shutil

            usage = shutil.disk_usage(path)
            out[f"{label}_free_mb"] = usage.free // (1024 * 1024)
            out[f"{label}_total_mb"] = usage.total // (1024 * 1024)
        except Exception as exc:  # noqa: BLE001 - diagnostic only
            out[f"{label}_error"] = f"{type(exc).__name__}: {exc}"[:160]
    try:
        entries = []
        for name in os.listdir("/tmp")[:200]:
            item = Path("/tmp") / name
            try:
                if item.is_dir():
                    size = sum(f.stat().st_size for f in item.rglob("*") if f.is_file())
                else:
                    size = item.stat().st_size
            except OSError:
                size = 0
            entries.append([name, size // (1024 * 1024)])
        out["tmp_entries"] = sorted(entries, key=lambda entry: -entry[1])[:6]
    except Exception as exc:  # noqa: BLE001 - diagnostic only
        out["tmp_entries_error"] = f"{type(exc).__name__}: {exc}"[:160]
    try:
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

        from groww_rag.runtime import writable_embedder_cache

        cache = writable_embedder_cache(ONNXMiniLM_L6_V2.DOWNLOAD_PATH)
        out["onnx_cache"] = str(cache or ONNXMiniLM_L6_V2.DOWNLOAD_PATH)
        out["onnx_model_present"] = (
            (cache or ONNXMiniLM_L6_V2.DOWNLOAD_PATH) / "onnx" / "model.onnx"
        ).exists()
    except Exception as exc:  # noqa: BLE001 - diagnostic only
        out["onnx_cache_error"] = f"{type(exc).__name__}: {exc}"[:160]
    try:
        out["chroma_dir"] = str(writable_chroma_dir(pipeline.settings.chroma_dir))
    except Exception as exc:  # noqa: BLE001 - diagnostic only
        out["chroma_dir_error"] = f"{type(exc).__name__}: {exc}"[:300]
    try:
        out["collection_count"] = get_collection().count()
    except Exception as exc:  # noqa: BLE001 - diagnostic only
        out["chroma_error"] = f"{type(exc).__name__}: {exc}"[:300]
    try:
        vectors = get_embedder()(["diagnostic"])
        out["embedding_dim"] = len(vectors[0])
    except Exception as exc:  # noqa: BLE001 - diagnostic only
        out["embedding_error"] = f"{type(exc).__name__}: {exc}"[:300]
    return out


@app.get("/api/sources")
def sources() -> dict:
    return {
        "sources": [
            {
                "id": source.id,
                "title": source.title,
                "url": source.url,
                "category": source.category,
                "kind": source.kind,
            }
            for source in SOURCES
        ]
    }


@app.post("/api/chat")
def chat(request: ChatRequest) -> dict:
    try:
        return pipeline.answer(
            request.message,
            [turn.model_dump() for turn in request.history],
        )
    except IndexNotReady as exc:
        raise HTTPException(
            status_code=503,
            detail="The vector index is not built yet. Run `python -m scripts.ingest` and retry.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:  # noqa: BLE001 - never leak internals or user text
        logger.exception("chat request failed")
        raise HTTPException(
            status_code=500,
            detail="Something went wrong while answering. Please try again.",
        ) from None


app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/favicon.ico")
def favicon() -> FileResponse:
    return FileResponse(WEB_DIR / "favicon.svg", media_type="image/svg+xml")
