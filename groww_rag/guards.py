"""Guardrails that run before retrieval.

Order matters: PII is checked first and is never echoed back. Then questions
about the assistant itself, advice, performance, greetings and finally scope.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .config import Settings
from .corpus import AMC_SOURCE, EDUCATION_TITLE, EDUCATION_URL, Source

EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.I)
AADHAAR_RE = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
ACCOUNT_RE = re.compile(r"(?<!\d)\d{9,18}(?!\d)")
OTP_CONTEXT_RE = re.compile(r"\b(otp|one[-\s]?time\s?password|verification\s?code)\b", re.I)
OTP_RE = re.compile(r"(?<!\d)\d{4,8}(?!\d)")

ADVICE_PATTERNS = (
    r"\bshould\s+i\b",
    r"\b(buy|sell|hold|switch|redeem|exit|invest)\b[^.?!]{0,30}\b(or|vs\.?|versus)\b",
    r"\brecommend\w*\b",
    r"\bsuggest\w*\b",
    r"\badvice\b|\badvis(e|able|ed)\b",
    r"\bbest\b[^.?!]{0,30}\b(fund|scheme|plan|option)\b",
    r"\b(fund|scheme|plan)\b[^.?!]{0,30}\bbest\b",
    r"\bwhich\b[^.?!]{0,40}\b(better|best|choose|pick)\b",
    r"\bbetter\b",
    r"\bworth\s+it\b",
    r"\bgood\s+(investment|time|buy)\b",
    r"\bis\s+it\s+safe\b|\bsafe\s+to\s+invest\b",
    r"\bguarantee\w*\b",
    r"\bportfolio\b",
    r"\ballocation\b",
    r"\bwhere\s+should\s+i\b",
    r"\bhow\s+much\s+should\s+i\b",
    r"\bwill\s+it\s+(go\s+up|rise|fall|double|give|grow)\b",
    r"\bmultiply\b",
    r"\bmake\s+money\b|\bearn\s+money\b",
    r"\bhold\s+or\s+sell\b|\bbuy\s+or\s+sell\b",
)

PERF_PATTERNS = (
    r"\breturns?\b(?!\s+(?:index|of\s+the\s+index))",
    r"\bcagr\b",
    r"\bxirr\b",
    r"\bannuali[sz]ed\b",
    r"\bpast\s+performance\b",
    r"\bperformance\b",
    r"\bprofit\b",
    r"\bhow\s+much\s+(?:will|would|can)\s+(?:i\s+)?(?:get|earn|make|gain|receive|grow)\b",
    r"\bdouble\s+my\b",
    r"\bmultiply\b",
)

OTHER_AMC_RE = re.compile(
    r"\b(sbi|icici|axis|kotak|nippon|mirae|parag\s+parikh|quant|dsp|uti|"
    r"aditya\s+birla|franklin|tata|bandhan|motilal|canara|hsbc|edelweiss|"
    r"invesco|sundaram|pgim|zerodha|navi|bajaj)\b",
    re.I,
)

MF_VOCAB = {
    "fund", "funds", "mutual", "scheme", "schemes", "sip", "nav", "expense",
    "ratio", "exit", "load", "lock", "lockin", "elss", "tax", "benchmark",
    "risk", "riskometer", "statement", "amc", "hdfc", "invest", "investment",
    "redemption", "lumpsum", "aum", "rating", "capital", "gains", "folio",
    "registrar", "cams", "factsheet", "direct", "growth", "plan", "minimum",
    "fees", "fee", "charges", "download", "returns", "return", "performance",
    "maturity", "units", "assets", "management", "objective", "manager",
}

GREETING_RE = re.compile(
    r"^\s*(hi|hello|hey|namaste|good\s+(morning|afternoon|evening)|"
    r"thanks|thank\s+you|ok|okay)\b[\s!.,]*$",
    re.I,
)

# Questions about the assistant itself ("what is this bot about?", "what can
# you do?"). They are deliberately narrow: anything that names a scheme or a
# fact field goes through retrieval instead.
ABOUT_PATTERNS = (
    r"\bwhat\s+(is|are)\s+(this|the)\s+(chat\s?bot|bot|assistant|app|application|"
    r"site|website|tool|service)\b",
    r"\bwhat\s+(is|are)\s+(this|the)\s+(groww\s+)?(facts\s+)?(chat\s?bot|bot|assistant)\b",
    r"\bwhat\s+is\s+groww\s*chat\s?bot\b",
    r"\bwhat\s+does\s+groww\s*chat\s?bot\s+do\b",
    r"\bwhat\s+(is|are)\s+you\b",
    r"\bwho\s+(are|r)\s+you\b",
    r"\bwho\s+(made|built|created)\s+you\b",
    r"\bwhat\s+can\s+you\s+do\b",
    r"\bwhat\s+(can|does)\s+(this|the)\s+(chat\s?bot|bot|assistant|app|tool)\s+do\b",
    r"\bwhat\s+(can|should|could)\s+i\s+ask\b",
    r"\bhow\s+(do|does)\s+(you|this\s+(chat\s?bot|bot|assistant|app|tool))\s+work\b",
    r"\btell\s+me\s+about\s+(this|the|your)\s+(chat\s?bot|bot|assistant|app|service|tool)\b",
)

PII_REPLY = (
    "For your privacy, I can't accept or store PAN, Aadhaar, account numbers, "
    "OTPs, emails or phone numbers. Please remove those details and ask your "
    "scheme question again."
)
ADVICE_REPLY = (
    "I can only share facts from the official HDFC Mutual Fund pages, so I "
    "can't say whether to buy, sell or hold a scheme. For general investor "
    "education, see SEBI's Investor Education portal."
)
PERFORMANCE_REPLY = (
    "I don't state or compare returns or performance; my answers are limited "
    "to scheme facts such as fees, minimums, lock-in, risk and benchmarks. "
    "The official scheme page publishes NAV and return data if you want to check it."
)
SCOPE_REPLY = (
    "I only cover five official Groww pages: the HDFC Mutual Fund AMC overview "
    "and the Direct Growth pages for HDFC Large Cap, Flexi Cap, ELSS Tax Saver "
    "and Mid Cap funds. Ask me about expense ratio, exit load, minimum SIP, "
    "lock-in, riskometer, benchmark or statements for those."
)
GREETING_REPLY = (
    "Hi! I answer facts-only questions about HDFC Mutual Fund schemes using "
    "official Groww pages. Try asking about expense ratio, exit load, minimum "
    "SIP, ELSS lock-in or a scheme's benchmark."
)
ABOUT_REPLY = (
    "I'm a facts-only assistant for HDFC Mutual Fund, built on five official "
    "Groww pages: the AMC overview and the Direct Growth pages for Large Cap, "
    "Flexi Cap, ELSS Tax Saver and Mid Cap. Ask me about expense ratio, exit "
    "load, minimum SIP, lock-in, riskometer, benchmark or statements — I "
    "retrieve the relevant passage and answer with one official source and its "
    "last-updated date. I don't give investment advice, discuss returns, or "
    "accept personal data."
)


@dataclass
class GuardResult:
    kind: str  # ok | pii | advice | performance | out_of_scope | greeting | about | too_long
    reply: str | None = None
    citation_url: str | None = None
    citation_title: str | None = None


def detect_pii(text: str) -> str | None:
    if EMAIL_RE.search(text):
        return "email"
    if PAN_RE.search(text):
        return "PAN"
    if AADHAAR_RE.search(text):
        return "Aadhaar"
    if OTP_CONTEXT_RE.search(text) and OTP_RE.search(text):
        return "OTP"
    if PHONE_RE.search(text):
        return "phone number"
    if ACCOUNT_RE.search(text):
        return "account number"
    return None


def _matches(patterns: tuple[str, ...], text: str) -> bool:
    return any(re.search(pattern, text, re.I) for pattern in patterns)


def is_advice(text: str) -> bool:
    return _matches(ADVICE_PATTERNS, text)


def is_performance(text: str) -> bool:
    return _matches(PERF_PATTERNS, text)


def is_greeting(text: str) -> bool:
    return bool(GREETING_RE.match(text))


def is_about(text: str) -> bool:
    return _matches(ABOUT_PATTERNS, text)


def is_out_of_scope(text: str, scheme: Source | None, field: str | None) -> bool:
    # Another AMC is out of scope even when the question names a valid field
    # (e.g. "expense ratio of SBI Bluechip Fund").
    if OTHER_AMC_RE.search(text) and not re.search(r"\bhdfc\b", text, re.I):
        return True
    if scheme or field:
        return False
    tokens = set(re.findall(r"[a-z0-9]+", text.lower()))
    return not (tokens & MF_VOCAB)


def _amc() -> tuple[str, str]:
    return AMC_SOURCE.url, AMC_SOURCE.title


def check(message: str, scheme: Source | None, field: str | None, settings: Settings) -> GuardResult:
    if len(message) > settings.max_question_chars:
        url, title = _amc()
        return GuardResult(
            "too_long",
            f"Please keep the question under {settings.max_question_chars} characters "
            "so I can find the right fact. Try a specific question such as "
            "\"What is the exit load of HDFC Flexi Cap Fund?\"",
            url,
            title,
        )

    if detect_pii(message):
        url, title = _amc()
        return GuardResult("pii", PII_REPLY, url, title)

    # Meta questions come before advice so "what should I ask you?" gets an
    # introduction. They only fire when no scheme or fact field is named, so
    # "should I buy HDFC Mid Cap?" still reaches the advice guardrail.
    if scheme is None and field is None and is_about(message):
        url, title = _amc()
        return GuardResult("about", ABOUT_REPLY, url, title)

    if is_advice(message):
        return GuardResult("advice", ADVICE_REPLY, EDUCATION_URL, EDUCATION_TITLE)

    if is_performance(message):
        url, title = (scheme.url, scheme.title) if scheme else _amc()
        return GuardResult("performance", PERFORMANCE_REPLY, url, title)

    if is_greeting(message):
        url, title = _amc()
        return GuardResult("greeting", GREETING_REPLY, url, title)

    if is_out_of_scope(message, scheme, field):
        url, title = _amc()
        return GuardResult("out_of_scope", SCOPE_REPLY, url, title)

    return GuardResult("ok")
