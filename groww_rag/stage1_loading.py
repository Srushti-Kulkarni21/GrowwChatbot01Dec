"""Stage 1 — LOADING.

Fetches exactly the five approved Groww pages, caches the raw HTML, and
extracts clean, readable text. No links inside the pages are followed.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

from .config import MANIFEST_PATH, PROCESSED_DIR, RAW_DIR
from .corpus import SOURCES
from .models import LoadedDocument, Source

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 GrowwFactsDemo/0.1"
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fetch_html(url: str, retries: int = 2) -> str:
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-IN,en;q=0.9"}
    last_error: Exception | None = None
    with httpx.Client(follow_redirects=True, timeout=35, headers=headers) as client:
        for attempt in range(retries + 1):
            try:
                response = client.get(url)
                response.raise_for_status()
                return response.text
            except Exception as exc:  # noqa: BLE001 - retried below
                last_error = exc
                if attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Could not fetch {url}: {last_error}")


def extract_text(html: str, source: Source) -> tuple[str, str]:
    soup = BeautifulSoup(html, "lxml")
    page_title = soup.title.get_text(strip=True) if soup.title else source.title

    for tag in soup(
        ["script", "style", "noscript", "svg", "iframe", "form", "nav",
         "footer", "aside", "template"]
    ):
        tag.decompose()

    def text_of(node) -> str:
        return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()

    main = soup.find("main")
    text = text_of(main) if main else ""
    if not text or (source.kind == "scheme" and "Expense" not in text):
        text = text_of(soup.body or soup)
    return _slice_content(text, source), page_title


def _slice_content(text: str, source: Source) -> str:
    """Drop Groww's mega-menu before the page body and the footer after it."""
    if source.kind == "amc":
        match = re.search(r"HDFC Mutual Fund\s+AUM\s*₹", text)
    else:
        match = re.search(re.escape(source.scheme) + r"\s*(?:Equity|ELSS)", text)
        if not match:
            match = re.search(re.escape(source.scheme), text)

    start = match.start() if match else 0
    end_match = re.search(r"Home\s*>\s*Mutual Funds\s*>", text)
    end = end_match.start() if end_match else len(text)
    if end <= start:
        return text.strip()
    return text[start:end].strip()


def _paths(source: Source) -> tuple[Path, Path, Path]:
    return (
        RAW_DIR / f"{source.id}.html",
        PROCESSED_DIR / f"{source.id}.txt",
        PROCESSED_DIR / f"{source.id}.meta.json",
    )


def load_source(source: Source, force: bool = False) -> LoadedDocument:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    html_path, text_path, meta_path = _paths(source)

    if not force and text_path.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return LoadedDocument(
            source=source,
            text=text_path.read_text(encoding="utf-8"),
            page_title=meta.get("page_title", source.title),
            fetched_at=meta["fetched_at"],
        )

    try:
        html = fetch_html(source.url)
    except Exception:
        if text_path.exists() and meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            print(f"  ! fetch failed, using cached text for {source.id}")
            return LoadedDocument(
                source=source,
                text=text_path.read_text(encoding="utf-8"),
                page_title=meta.get("page_title", source.title),
                fetched_at=meta["fetched_at"],
            )
        raise

    html_path.write_text(html, encoding="utf-8")
    text, page_title = extract_text(html, source)
    text_path.write_text(text, encoding="utf-8")
    fetched_at = _now()
    meta_path.write_text(
        json.dumps(
            {
                "source_id": source.id,
                "url": source.url,
                "page_title": page_title,
                "fetched_at": fetched_at,
                "char_count": len(text),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return LoadedDocument(
        source=source,
        text=text,
        page_title=page_title,
        fetched_at=fetched_at,
    )


def load_corpus(force: bool = False) -> list[LoadedDocument]:
    documents: list[LoadedDocument] = []
    for index, source in enumerate(SOURCES):
        if index and force:
            time.sleep(0.6)
        doc = load_source(source, force=force)
        documents.append(doc)
        print(f"  loaded {source.id:<10} {doc.char_count:>6} chars  {source.url}")

    MANIFEST_PATH.write_text(
        json.dumps(
            {
                "built_at": _now(),
                "sources": [
                    {
                        "source_id": d.source.id,
                        "url": d.source.url,
                        "page_title": d.page_title,
                        "fetched_at": d.fetched_at,
                        "char_count": d.char_count,
                    }
                    for d in documents
                ],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return documents
