"""Pronunciation rules for the voiceover: turn on-screen text into words the TTS voice says correctly.

`spoken(text)` is applied to every line right before it is voiced (digest/voice.py), so new copy
gets the rules for free. `lint(text)` lists anything still risky after `spoken()`; daily_pack prints
it and tests/test_say.py fails on it, so a bad read is caught before a video is finalized.

Add a rule here (and a test case) whenever a video mispronounces something.
"""
from __future__ import annotations

import re

MONTHS = {"jan": "January", "feb": "February", "mar": "March", "apr": "April", "may": "May", "jun": "June",
          "jul": "July", "aug": "August", "sep": "September", "sept": "September", "oct": "October",
          "nov": "November", "dec": "December"}
_MONTH_RE = "|".join(sorted({*MONTHS, *[v.lower() for v in MONTHS.values()]}, key=len, reverse=True))

# Spoken as words or already read correctly by the voice; anything else ALL-CAPS gets flagged by lint().
SAFE_CAPS = {"AI", "CEO", "CFO", "IPO", "FTC", "SEC", "FDA", "EU", "UK", "US", "GDP", "CPI", "PCE", "ETF", "EV",
             "NASA", "OPEC", "NATO", "IRS", "DOJ", "FBI", "TV", "PC", "OK", "A", "I", "AM", "PM", "NBA", "NFL",
             "CNBC", "BBC", "CNN", "WSJ", "AMD", "IBM", "HP", "TSMC", "ASML", "BP", "GE", "GM", "UPS", "LVMH"}

# Whole-word replacements (case-sensitive): things the voice reads wrong.
WORDS = {
    "S&P": "es-and-pee", "S&P 500": "es-and-pee 500", "S and P": "es-and-pee",  # "S and P" left a 0.3 s gap after "S"
    "Nasdaq-100": "Nasdaq 100", "U.S.": "U S", "U.K.": "U K",
    "vs.": "versus", "vs": "versus", "Inc.": "", "Corp.": "", "Co.": "", "Ltd.": "", "M&A": "M and A",
    "AT&T": "A T and T", "Q1": "first quarter", "Q2": "second quarter", "Q3": "third quarter",
    "Q4": "fourth quarter", "YoY": "year over year", "EPS": "earnings per share", "stocksplain.app": "stocksplain dot app",
    "NVDA": "Nvidia", "NVIDIA": "Nvidia", "e.g.": "for example", "i.e.": "that is", "approx.": "about",
    "Fed's": "Fed's", "&": "and", "w/": "with", "AAPL": "Apple", "COMPASS": "Compass", "TSLA": "Tesla", "MSFT": "Microsoft",
}

_SCALE = {"k": "thousand", "K": "thousand", "m": "million", "M": "million", "mn": "million", "b": "billion",
          "B": "billion", "bn": "billion", "t": "trillion", "T": "trillion", "tn": "trillion"}


def ordinal(n: int) -> str:
    """23 → 23rd, 11 → 11th, 1 → 1st (Kokoro reads '23rd' as 'twenty-third')."""
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def _date(m: re.Match) -> str:
    month = MONTHS.get(m.group(1).lower().rstrip("."), m.group(1).capitalize())
    return f"{month} {ordinal(int(m.group(2)))}"


def _money(m: re.Match) -> str:
    num, scale = m.group(1).replace(",", ""), m.group(2)
    if scale:
        return f"{num} {_SCALE[scale]} dollars"
    if "." in num:                                   # $1,365.01 → "1,365 dollars" (cents are noise in a voiceover)
        num = num.split(".")[0]
    return f"{int(num):,} dollars"


_ADJ_SCALE = {"k": "thousand", "m": "million", "b": "billion", "t": "trillion"}
_AN = re.compile(r"8|11(?!\d)|18(?!\d)")


def _money_adj(g) -> str:
    """'a $8.5B deal' → 'an 8.5 billion dollar deal' (money used as an adjective, article fixed)."""
    art = g[1] + ("n" if _AN.match(g[2]) else "")
    scale = g[3].lower().rstrip("n") if len(g[3]) <= 2 else g[3]
    return f"{art} {g[2]} {_ADJ_SCALE.get(scale, scale)} dollar"


def spoken(text: str) -> str:
    s = text
    # Dates: "Dec 23", "Dec. 23", "December 23" → "December 23rd" (not "deck twenty-three").
    s = re.sub(rf"\b({_MONTH_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*(?:%|percent|,\d))", _date, s, flags=re.I)
    # Money: "$1.2B" → "1.2 billion dollars", "$1,365.01" → "1,365 dollars".
    s = re.sub(r"\b([Aa])n?\s+\$(\d[\d,]*(?:\.\d+)?)\s*(thousand|million|billion|trillion|[kKmMbBtT]n?)\b", _money_adj, s)
    s = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)\s+(thousand|million|billion|trillion)\b", r"\1 \2 dollars", s)
    s = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)(?:\s?(bn|mn|tn|[kKmMbBtT])\b)?", _money, s)
    # Percent: "3.1%" → "3.1 percent"; "+3%" / "−3%" → "up/down 3 percent" is left to copy, sign dropped.
    s = re.sub(r"[+−-]?(\d+(?:\.\d+)?)\s?%", r"\1 percent", s)
    # Ranges and arrows: "10-20" → "10 to 20", "→" → "to".
    s = re.sub(r"(\d)\s?[–-]\s?(\d)", r"\1 to \2", s).replace("→", " to ")
    for k in sorted(WORDS, key=len, reverse=True):
        s = re.sub(rf"(?<![\w&]){re.escape(k)}(?![\w&])", WORDS[k], s)
    # Unknown 2–3 letter acronyms are spelled out ("TAE" → "T A E", not "tay"); known ones stay as words.
    s = re.sub(r"\b[A-Z]{2,3}\b", lambda m: m.group(0) if m.group(0) in SAFE_CAPS else " ".join(m.group(0)), s)
    s = s.replace("’", "'").replace("“", '"').replace("”", '"').replace("—", ", ").replace("–", ", ")
    s = re.sub(r"\s+([,.!?])", r"\1", re.sub(r"\s{2,}", " ", s)).strip()
    return s


def lint(text: str) -> list[str]:
    """What still looks risky after spoken(): abbreviated months, bare symbols, unknown ALL-CAPS tokens."""
    s = spoken(text)
    issues = []
    if m := re.search(r"\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\.?\s+\d", s):
        issues.append(f"abbreviated date: {m.group(0)!r}")
    for sym in "$%#@/\\|~^*_=<>{}[]":
        if sym in s:
            issues.append(f"symbol {sym!r}")
    for tok in re.findall(r"\b[A-Z][A-Z0-9.]{1,6}\b", s):
        t = tok.rstrip(".")
        if t not in SAFE_CAPS and not t.isdigit():
            issues.append(f"spell-out check: {t!r} (add to SAFE_CAPS if the voice reads it right, or to WORDS)")
    return issues
