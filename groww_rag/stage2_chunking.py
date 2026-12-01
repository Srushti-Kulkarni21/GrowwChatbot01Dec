"""Stage 2 — CHUNKING.

Structure-aware chunking chosen for this corpus:

* Every scheme page becomes atomic *fact cards* (one field per chunk, e.g.
  "Expense ratio: 0.99%") because most questions target a single field.
* Longer prose blocks become *section chunks* (about, taxes, contacts).
* Coverage notes record what the indexed pages do **not** contain (e.g. a
  statement-download walkthrough) so the assistant can be honest about gaps.

Return tables, holdings, manager bios and "compare funds" widgets are skipped:
they add noise and would tempt the assistant into performance claims.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .config import CHUNKS_PATH
from .corpus import FIELD_KEYWORDS, FIELDS
from .models import Chunk, LoadedDocument, Source


def _clean(value: str | None, limit: int = 340) -> str | None:
    if not value:
        return None
    value = re.sub(r"\s+", " ", value).strip(" .;:,-")
    value = re.sub(r"\s+([,.;:%])", r"\1", value)
    return value[:limit].strip() or None


def _grab(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text, re.I | re.S)
    return _clean(match.group(1)) if match else None


def _make_chunk(
    source: Source,
    fetched_at: str,
    *,
    chunk_id: str,
    section: str,
    text: str,
    field: str | None = None,
    chunk_type: str = "fact",
) -> Chunk:
    keywords = FIELD_KEYWORDS.get(field or "", "")
    embed_text = (
        f"{text} Keywords: {keywords}. Scheme: {source.scheme}. "
        f"Category: {source.category}. Mutual fund facts."
    )
    return Chunk(
        id=chunk_id,
        text=text,
        embed_text=embed_text,
        source_id=source.id,
        url=source.url,
        title=source.title,
        scheme=source.scheme,
        category=source.category,
        section=section,
        field=field,
        chunk_type=chunk_type,
        fetched_at=fetched_at,
    )


def _fact(source: Source, fetched_at: str, field: str, value: str | None) -> Chunk | None:
    if not value:
        return None
    label = str(FIELDS[field]["label"])
    if field in {"min_sip", "min_lumpsum", "aum"} and "₹" not in value:
        value = f"₹{value}"
    text = f"{source.scheme} — {label}: {value}."
    if field == "risk":
        text = f"{source.scheme} — Riskometer: {value} risk."
    if field == "lock_in":
        text = f"{source.scheme} — Lock-in: {value}."
    return _make_chunk(
        source,
        fetched_at,
        chunk_id=f"{source.id}:fact:{field}",
        section=label,
        text=text,
        field=field,
    )


# --------------------------------------------------------------------------
# Scheme pages
# --------------------------------------------------------------------------

def _scheme_chunks(doc: LoadedDocument) -> list[Chunk]:
    source, t, fetched = doc.source, doc.text, doc.fetched_at
    chunks: list[Chunk] = []

    # ---- atomic facts -----------------------------------------------------
    facts: dict[str, str | None] = {
        "expense_ratio": _grab(r"Expense\s*ratio\s*([0-9]+(?:\.[0-9]+)?\s*%)", t),
        "min_sip": _grab(r"Min\.?\s*for\s*SIP\s*₹\s*([0-9][0-9,]*)", t)
        or _grab(r"Minimum\s*SIP\s*Investment\s*is\s*set\s*to\s*₹\s*([0-9][0-9,]*)", t),
        "min_lumpsum": _grab(r"Min\.?\s*for\s*1st\s*investment\s*₹\s*([0-9][0-9,]*)", t)
        or _grab(r"Minimum\s*Lumpsum\s*Investment\s*is\s*₹\s*([0-9][0-9,]*)", t),
        "benchmark": _grab(
            r"Fund\s*benchmark\s*(.+?)\s*(?:Scheme\s*Information\s*Document|Fund\s*house|Launch\s*Date)", t
        ),
        "nav": _grab(
            r"NAV:\s*([0-9]{1,2}\s+[A-Za-z]{3}\s+'?[0-9]{2}\s*₹\s*[0-9][0-9,.]*)", t
        ),        "aum": _grab(r"Fund\s*size\s*\(AUM\)\s*₹\s*([0-9][0-9,.]*\s*Cr)", t),
        "rating": _grab(r"Rating\s*([1-5])\b", t),
        "launch": _grab(r"Launch\s*Date\s*([0-9]{1,2}\s+[A-Za-z]{3}\s+[0-9]{4})", t),
        "objective": _grab(
            r"Investment\s*Objective\s*(.+?)\s*(?:Fund\s*benchmark|Scheme\s*Information)", t
        ),
        "manager": _grab(
            r"([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){1,3})\s+is\s+the\s+Current\s+Fund\s*Manager", t
        ),
    }
    facts["risk"] = _grab(r"rated\s+(Low|Moderate|High|Very\s+High)\s+risk", t) or _grab(
        r"(Low|Moderate|High|Very\s+High)\s+Risk\b", t
    )
    if facts["risk"]:
        facts["risk"] = re.sub(r"\s+", " ", facts["risk"]).title()

    exit_load = _grab(
        r"Exit\s*load,?\s*stamp\s*duty\s*and\s*tax\s*Exit\s*load\s*(.+?)\s*Stamp\s*duty", t
    )
    if exit_load:
        exit_load = re.sub(r"^Exit\s*load\s*(of\s*)?", "", exit_load, flags=re.I)
        facts["exit_load"] = _clean(exit_load)

    if source.category == "ELSS":
        lock = _grab(r"ELSS\s*[•·]\s*([0-9]+)\s*Y\s*Lock-?in", t)
        facts["lock_in"] = f"{lock} years (ELSS tax saver)" if lock else None

    if facts["rating"]:
        facts["rating"] = f"{facts['rating']} out of 5"
    if facts["nav"]:
        nav_match = re.match(
            r"([0-9]{1,2}\s+[A-Za-z]{3}\s+'?[0-9]{2})\s*(₹\s*[0-9][0-9,.]*)",
            facts["nav"],
        )
        if nav_match:
            facts["nav"] = f"{nav_match.group(2).replace(' ', '')} (as of {nav_match.group(1)})"

    for field in ("expense_ratio", "min_sip", "min_lumpsum", "exit_load", "lock_in",
                  "risk", "benchmark", "nav", "aum", "rating", "launch", "objective", "manager"):
        chunk = _fact(source, fetched, field, facts.get(field))
        if chunk:
            chunks.append(chunk)

    # ---- about ------------------------------------------------------------
    about = _grab(
        rf"About\s+{re.escape(source.scheme)}\s*(.+?)\s*(?:Investment\s*Objective|;)", t
    )
    if about:
        sentences = re.split(r"(?<=[.!?])\s+", about)
        kept = [s for s in sentences if not re.search(r"asset under management|latest nav", s, re.I)]
        about_text = _clean(" ".join(kept[:3]))
        if about_text:
            chunks.append(
                _make_chunk(
                    source, fetched,
                    chunk_id=f"{source.id}:section:about",
                    section="About the scheme",
                    text=f"{source.scheme} — About: {about_text}",
                    chunk_type="section",
                )
            )

    # ---- exit load + stamp duty ------------------------------------------
    stamp = _grab(r"Stamp\s*duty\s*on\s*investment:\s*([0-9.]+%)", t)
    if facts.get("exit_load") or stamp:
        parts = []
        if facts.get("exit_load"):
            parts.append(f"Exit load {facts['exit_load']}.")
        if stamp:
            parts.append(f"Stamp duty on investment {stamp} (from July 1st, 2020).")
        chunks.append(
            _make_chunk(
                source, fetched,
                chunk_id=f"{source.id}:section:exit-load",
                section="Exit load and stamp duty",
                text=f"{source.scheme} — Exit load and stamp duty: {' '.join(parts)}",
                field="exit_load",
                chunk_type="section",
            )
        )

    # ---- tax --------------------------------------------------------------
    tax = _grab(
        r"Tax\s*implication\s*(.+?)\s*(?:Check\s*past\s*data|Fund\s*management|Compare\s*similar)", t
    )
    if tax:
        chunks.append(
            _make_chunk(
                source, fetched,
                chunk_id=f"{source.id}:section:tax",
                section="Tax implication",
                text=f"{source.scheme} — Tax implication: {tax}",
                field="tax",
                chunk_type="section",
            )
        )

    # ---- minimums ---------------------------------------------------------
    minimums = _grab(r"Minimum\s*investments\s*(.+?)\s*Understand\s*terms", t)
    if minimums:
        chunks.append(
            _make_chunk(
                source, fetched,
                chunk_id=f"{source.id}:section:minimums",
                section="Minimum investments",
                text=f"{source.scheme} — Minimum investments: {minimums}",
                field="min_sip",
                chunk_type="section",
            )
        )

    # ---- contacts / registrar --------------------------------------------
    phone = _grab(r"Phone\s*([0-9]{2,4}\s*[–-]\s*[0-9]{6,})", t)
    website = _grab(r"Website\s*(https?://[^\s]+)", t)
    rta = _grab(r"Registrar\s*&\s*Transfer\s*Agent\s*([A-Za-z][A-Za-z &.]*?)\s*Email", t)
    rta_block = t[t.find("Registrar & Transfer Agent"):] if "Registrar & Transfer Agent" in t else ""
    rta_site = _grab(r"Website\s*((?:www\.)?[a-z0-9.-]+\.[a-z]{2,})", rta_block) if rta_block else None

    contact_bits = ["Fund house HDFC Mutual Fund."]
    if phone:
        contact_bits.append(f"AMC phone {phone}.")
    if website:
        contact_bits.append(f"AMC website {website}.")
    if rta:
        contact_bits.append(f"Registrar & Transfer Agent {rta}" + (f", website {rta_site}." if rta_site else "."))
    chunks.append(
        _make_chunk(
            source, fetched,
            chunk_id=f"{source.id}:section:contacts",
            section="Fund house and support",
            text=f"{source.scheme} — Fund house and support: {' '.join(contact_bits)}",
            field="contact",
            chunk_type="section",
        )
    )

    # ---- coverage notes ---------------------------------------------------
    if source.category != "ELSS":
        chunks.append(
            _make_chunk(
                source, fetched,
                chunk_id=f"{source.id}:note:lock-in",
                section="Lock-in",
                text=(
                    f"{source.scheme} — Lock-in: The indexed Groww page does not list a "
                    "lock-in period for this scheme."
                ),
                field="lock_in",
                chunk_type="coverage_note",
            )
        )

    statement = (
        f"{source.scheme} — Statements: The indexed Groww page does not include a "
        "step-by-step capital-gains statement download guide. It lists the AMC phone "
        f"{phone or '022-66316333'} and website {website or 'hdfcfund.com'}, and the "
        f"Registrar & Transfer Agent {rta or 'CAMS'} at {rta_site or 'www.camsonline.com'}."
    )
    chunks.append(
        _make_chunk(
            source, fetched,
            chunk_id=f"{source.id}:note:statement",
            section="Statements and support",
            text=statement,
            field="statement",
            chunk_type="coverage_note",
        )
    )

    return chunks


# --------------------------------------------------------------------------
# AMC overview page
# --------------------------------------------------------------------------

def _amc_chunks(doc: LoadedDocument) -> list[Chunk]:
    source, t, fetched = doc.source, doc.text, doc.fetched_at
    chunks: list[Chunk] = []

    aum = _grab(r"AUM\s*₹\s*([0-9][0-9,.]*)\s*Cr", t)
    schemes = _grab(r"No\s*of\s*Schemes\s*([0-9]+)", t)
    age = _grab(r"AMC\s*Age\s*([0-9]+\s*years)", t)
    incorporation = _grab(r"AMC\s*Incorporation\s*Date\s*([0-9]{1,2}\s+[A-Za-z]{3}\s+[0-9]{4})", t)
    rank = _grab(r"Rank\s*\(total\s*assets\)\s*#\s*([0-9]+)", t)
    sponsor = _grab(r"Sponsor\s*name\s*(.+?)\s*Trustee\s*organisation", t)
    trustee = _grab(r"Trustee\s*organisation\s*(.+?)\s*Name\s*of\s*trustees", t)

    if aum:
        chunks.append(
            _make_chunk(
                source, fetched,
                chunk_id="amc:fact:aum",
                section="Total AUM",
                text=f"HDFC Mutual Fund — Total AUM: ₹{aum} Cr (as of end of last quarter).",
                field="aum",
            )
        )
    if schemes:
        chunks.append(
            _make_chunk(
                source, fetched,
                chunk_id="amc:fact:schemes",
                section="Number of schemes",
                text=f"HDFC Mutual Fund — Number of schemes: {schemes}.",
                field="scope",
            )
        )

    profile = []
    if age:
        profile.append(f"AMC age {age}.")
    if incorporation:
        profile.append(f"Incorporated {incorporation}.")
    if rank:
        profile.append(f"Rank (total assets) #{rank} in India.")
    if sponsor:
        profile.append(f"Sponsor {sponsor}.")
    if trustee:
        profile.append(f"Trustee organisation {trustee}.")
    if profile:
        chunks.append(
            _make_chunk(
                source, fetched,
                chunk_id="amc:section:profile",
                section="AMC profile",
                text=f"HDFC Mutual Fund — AMC profile: {' '.join(profile)}",
                chunk_type="section",
            )
        )

    about = _grab(
        r"HDFC Asset Management Company Ltd\.,?\s*or HDFC Mutual Fund,?\s*is\s*(.+?)\s*The\s*company", t
    )
    if about:
        chunks.append(
            _make_chunk(
                source, fetched,
                chunk_id="amc:section:about",
                section="About the AMC",
                text=f"HDFC Mutual Fund — About: HDFC Asset Management Company Ltd., or HDFC Mutual Fund, is {about}",
                chunk_type="section",
            )
        )

    chunks.append(
        _make_chunk(
            source, fetched,
            chunk_id="amc:note:scope",
            section="Coverage",
            text=(
                "HDFC Mutual Fund — Coverage: This assistant indexes five official Groww pages: "
                "the HDFC Mutual Fund AMC overview and the Direct Growth pages for HDFC Large Cap "
                "Fund, HDFC Flexi Cap Fund, HDFC ELSS Tax Saver Fund and HDFC Mid Cap Fund."
            ),
            field="scope",
            chunk_type="coverage_note",
        )
    )

    return chunks


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

def build_chunks(documents: list[LoadedDocument]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for doc in documents:
        if doc.source.kind == "amc":
            chunks.extend(_amc_chunks(doc))
        else:
            chunks.extend(_scheme_chunks(doc))
    return chunks


def save_chunks(chunks: list[Chunk], path: Path = CHUNKS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([c.to_dict() for c in chunks], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def load_chunks(path: Path = CHUNKS_PATH) -> list[Chunk]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [Chunk(**item) for item in payload]


def run_chunking(documents: list[LoadedDocument]) -> list[Chunk]:
    chunks = build_chunks(documents)
    save_chunks(chunks)
    counts: dict[str, int] = {}
    for chunk in chunks:
        counts[chunk.chunk_type] = counts.get(chunk.chunk_type, 0) + 1
    print(f"  built {len(chunks)} chunks: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    for source_id in sorted({c.source_id for c in chunks}):
        n = sum(1 for c in chunks if c.source_id == source_id)
        print(f"    {source_id:<10} {n:>3} chunks")
    return chunks
