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
