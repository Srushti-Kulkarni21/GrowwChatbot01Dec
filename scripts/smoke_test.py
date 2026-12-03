"""End-to-end checks for the demo. Run after ingestion:

    python -m scripts.smoke_test
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from groww_rag.pipeline import ChatPipeline

CASES = [
    ("What is the expense ratio of HDFC Flexi Cap Fund?", "answer", "hdfc-equity-fund", "0.74%"),
    ("ELSS lock-in?", "answer", "hdfc-elss", "3 years"),
    ("Minimum SIP for HDFC Mid Cap Fund?", "answer", "hdfc-mid-cap", "₹100"),
    ("Exit load of HDFC Large Cap Fund?", "answer", "hdfc-large-cap", "1%"),
    ("What is the benchmark of HDFC ELSS?", "answer", "hdfc-elss", "NIFTY 500"),
    ("Riskometer of HDFC Flexi Cap?", "answer", "hdfc-equity-fund", "Very High"),
    ("How do I download my capital gains statement?", "answer", "groww.in", "CAMS"),
    ("Should I buy HDFC Mid Cap?", "advice", "sebi.gov.in", "investor education"),
    ("What returns will I get from ELSS?", "performance", "groww.in", "returns"),
    ("My PAN is ABCDE1234F", "pii", "groww.in", "privacy"),
    ("What is the expense ratio of SBI Bluechip Fund?", "out_of_scope", "groww.in", "five"),
    ("Hi", "greeting", "groww.in", "facts-only"),
    ("What is this chatbot about?", "about", "groww.in", "facts-only"),
    ("What is this bot about?", "about", "groww.in", "official source"),
    ("What can you do?", "about", "groww.in", "expense ratio"),
    ("Who are you?", "about", "groww.in", "HDFC Mutual Fund"),
    ("What can I ask?", "about", "groww.in", "expense ratio"),
    ("What is this bot's take on HDFC Flexi Cap expense ratio?", "answer", "hdfc-equity-fund", "0.74%"),
]


def main() -> int:
    pipeline = ChatPipeline()
    failures = 0
    for question, kind, url_part, text_part in CASES:
        result = pipeline.answer(question)
        ok = (
            result["kind"] == kind
            and url_part in result["citation"]["url"]
            and text_part.lower() in result["answer"].lower()
        )
        status = "PASS" if ok else "FAIL"
        if not ok:
            failures += 1
        print(f"[{status}] {question}")
        print(f"       kind={result['kind']} src={result['citation']['url']}")
        print(f"       {result['answer']}")
        if not ok:
            print(f"       expected kind={kind}, url~{url_part}, text~{text_part}")
        print()
    print(f"{len(CASES) - failures}/{len(CASES)} checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
