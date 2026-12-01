"""The approved corpus and the fact vocabulary.

Only the five URLs below may be loaded. No internal links are followed.
"""

from __future__ import annotations

from .models import Source

AMC_SOURCE = Source(
    id="amc",
    title="HDFC Mutual Fund — AMC overview",
    url="https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
    kind="amc",
    scheme="HDFC Mutual Fund",
    category="AMC",
    aliases=("hdfc mutual fund", "hdfc amc", "hdfc mf", "amc overview", "fund house"),
)

LARGE_CAP_SOURCE = Source(
    id="large-cap",
    title="HDFC Large Cap Fund Direct Growth",
    url="https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    kind="scheme",
    scheme="HDFC Large Cap Fund Direct Growth",
    category="Large Cap",
    aliases=("hdfc large cap", "large cap fund", "large cap", "largecap"),
)

FLEXI_CAP_SOURCE = Source(
    id="flexi-cap",
    title="HDFC Flexi Cap Direct Plan Growth",
    url="https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    kind="scheme",
    scheme="HDFC Flexi Cap Direct Plan Growth",
    category="Flexi Cap",
    aliases=("hdfc flexi cap", "flexi cap fund", "flexi cap", "flexicap", "flexi"),
)

ELSS_SOURCE = Source(
    id="elss",
    title="HDFC ELSS Tax Saver Fund Direct Plan Growth",
    url="https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    kind="scheme",
    scheme="HDFC ELSS Tax Saver Fund Direct Plan Growth",
    category="ELSS",
    aliases=("hdfc elss", "elss tax saver", "tax saver", "elss"),
)

MID_CAP_SOURCE = Source(
    id="mid-cap",
    title="HDFC Mid Cap Fund Direct Growth",
    url="https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    kind="scheme",
    scheme="HDFC Mid Cap Fund Direct Growth",
    category="Mid Cap",
    aliases=("hdfc mid cap", "mid cap fund", "mid cap", "midcap"),
)

SOURCES: tuple[Source, ...] = (
    AMC_SOURCE,
    LARGE_CAP_SOURCE,
    FLEXI_CAP_SOURCE,
    ELSS_SOURCE,
    MID_CAP_SOURCE,
)

SCHEME_SOURCES: tuple[Source, ...] = tuple(s for s in SOURCES if s.kind == "scheme")
SOURCE_BY_ID = {s.id: s for s in SOURCES}
SOURCE_BY_URL = {s.url: s for s in SOURCES}

EDUCATION_URL = "https://investor.sebi.gov.in/"
EDUCATION_TITLE = "SEBI Investor Education (official)"

# Facts we can answer from the pages, with synonyms used by the retriever.
FIELDS: dict[str, dict[str, object]] = {
    "expense_ratio": {
        "label": "Expense ratio",
        "keywords": ("expense ratio", "expense", "ter", "total expense ratio", "annual charges", "fees"),
    },
    "exit_load": {
        "label": "Exit load",
        "keywords": ("exit load", "exit-load", "redemption charge", "redemption fee", "early exit"),
    },
    "min_sip": {
        "label": "Minimum SIP",
        "keywords": (
            "minimum sip", "min sip", "sip amount", "minimum investment", "min investment",
            "minimum amount", "sip",
        ),
    },
    "min_lumpsum": {
        "label": "Minimum lumpsum",
        "keywords": ("minimum lumpsum", "min lumpsum", "lumpsum minimum", "one time investment", "lumpsum"),
    },
    "lock_in": {
        "label": "Lock-in",
        "keywords": ("lock-in", "lock in", "lockin", "lock in period", "lock-in period", "elss lock"),
    },
    "risk": {
        "label": "Riskometer",
        "keywords": ("riskometer", "risk level", "risk", "very high risk", "high risk", "moderate risk"),
    },
    "benchmark": {
        "label": "Benchmark",
        "keywords": ("benchmark", "index", "tracking index"),
    },
    "statement": {
        "label": "Statement download",
        "keywords": (
            "capital gains statement", "capital gain statement", "account statement",
            "download statement", "statement download", "statement", "capital gains",
        ),
    },
    "nav": {"label": "NAV", "keywords": ("nav", "net asset value")},
    "aum": {"label": "Fund size (AUM)", "keywords": ("aum", "fund size", "assets under management", "corpus")},
    "rating": {"label": "Rating", "keywords": ("rating", "star rating", "stars")},
    "launch": {"label": "Launch date", "keywords": ("launch date", "inception", "launched", "when was")},
    "tax": {
        "label": "Tax implication",
        "keywords": ("tax implication", "tax", "ltcg", "stcg", "capital gains tax", "taxation"),
    },
    "objective": {
        "label": "Investment objective",
        "keywords": ("investment objective", "objective", "what does the fund do"),
    },
    "manager": {"label": "Fund manager", "keywords": ("fund manager", "manager", "who manages")},
    "contact": {
        "label": "Contact details",
        "keywords": ("contact", "phone", "email", "customer care", "registrar", "rta", "cams", "address", "website"),
    },
    "scope": {
        "label": "Coverage",
        "keywords": ("which schemes", "what do you cover", "scope", "supported schemes", "covered"),
    },
}

# Extra terms appended to the embedding text of each fact chunk.
FIELD_KEYWORDS: dict[str, str] = {
    "expense_ratio": "TER total expense ratio annual fee charges",
    "exit_load": "exit load redemption charge early withdrawal penalty",
    "min_sip": "minimum SIP minimum investment amount first instalment",
    "min_lumpsum": "minimum lumpsum one time investment amount",
    "lock_in": "lock-in lock in lockin ELSS three years tax saver",
    "risk": "riskometer risk level very high risk",
    "benchmark": "benchmark index tracking total return index",
    "statement": "capital gains statement download account statement folio",
    "nav": "NAV net asset value per unit",
    "aum": "AUM fund size assets under management",
    "rating": "rating stars",
    "launch": "launch date inception when launched",
    "tax": "tax LTCG STCG capital gains tax",
    "objective": "investment objective mandate",
    "manager": "fund manager who manages",
    "contact": "contact phone email registrar RTA CAMS customer care",
    "scope": "coverage which schemes supported",
}
