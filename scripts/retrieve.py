"""Inspect Stage 4 retrieval without calling an LLM.

    python -m scripts.retrieve "exit load of flexi cap"
    python -m scripts.retrieve "ELSS lock-in" --k 3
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
except Exception:  # noqa: BLE001
    pass

from groww_rag.stage4_retrieval import detect_field, detect_schemes, retrieve


def main() -> None:
    parser = argparse.ArgumentParser(description="Query the ChromaDB index")
    parser.add_argument("query", help="Question or keywords")
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()

    schemes = detect_schemes(args.query)
    field = detect_field(args.query)
    scheme = schemes[0] if len(schemes) == 1 else None
    print(f"query      : {args.query}")
    print(f"scheme     : {scheme.id if scheme else '-'}")
    print(f"field      : {field or '-'}")
    print()

    for rank, item in enumerate(retrieve(args.query, k=args.k, scheme=scheme, field=field), 1):
        chunk = item.chunk
        print(f"{rank}. score={item.score:.3f} vector={item.vector_score:.3f} "
              f"lexical={item.lexical_score:.2f} field_match={item.field_match}")
        print(f"   {chunk.source_id} · {chunk.section} · {chunk.chunk_type}")
        print(f"   {chunk.text[:180]}")
        print()


if __name__ == "__main__":
    main()
