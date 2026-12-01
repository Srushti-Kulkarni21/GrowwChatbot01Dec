"""Build the corpus, chunks and vector index — one stage at a time.

    python -m scripts.ingest                 # all stages
    python -m scripts.ingest --stage loading
    python -m scripts.ingest --stage chunking
    python -m scripts.ingest --stage embedding
    python -m scripts.ingest --force         # re-fetch the five pages
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001 - not available in every terminal
    pass

from groww_rag.stage1_loading import load_corpus
from groww_rag.stage2_chunking import load_chunks, run_chunking
from groww_rag.stage3_embedding import build_index


def main() -> None:
    parser = argparse.ArgumentParser(description="GrowwChatbot ingestion pipeline")
    parser.add_argument(
        "--stage",
        choices=["all", "loading", "chunking", "embedding"],
        default="all",
        help="Run a single RAG stage (default: all)",
    )
    parser.add_argument("--force", action="store_true", help="Re-fetch the five official pages")
    args = parser.parse_args()

    print("GrowwChatbot ingestion — 5 official Groww pages, HDFC Mutual Fund")
    documents = None
    chunks = None

    if args.stage in ("all", "loading"):
        print("\n[1/3] LOADING")
        documents = load_corpus(force=args.force)

    if args.stage in ("all", "chunking"):
        print("\n[2/3] CHUNKING")
        if documents is None:
            documents = load_corpus(force=False)
        chunks = run_chunking(documents)

    if args.stage in ("all", "embedding"):
        print("\n[3/3] EMBEDDING")
        if chunks is None:
            chunks = load_chunks()
        build_index(chunks)

    print("\nDone.")


if __name__ == "__main__":
    main()
