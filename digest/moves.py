"""'Why it moved': pair each notable stock move with the news reported around it.

No AI writing happens here. Every reason is text that already passed digest/checks.py: a hot-topic explanation, a
newsroom headline, or a podcast key point, matched to the company by ticker or name. A move with no matching news is
left out rather than guessed at. Prices move for many reasons, so the page calls this "news around the move", not
"the cause".
"""
from __future__ import annotations

import re

MIN_MOVE = 1.5        # % move (or % vs the S&P 500) worth explaining
MAX_ITEMS = 8

_SUFFIX = re.compile(
    r"\b(inc|corp|corporation|company|co|plc|ltd|limited|holdings?|group|a/s|ag|sa|nv|se|the|incorporated|"
    r"technologies|technology|platforms|enterprises|international)\b\.?|[,.()&]|\s+de\s+nemours", re.I)
_GENERIC = {"general", "bank", "american", "first", "united", "global", "national", "new", "royal", "capital",
            "financial", "check", "palo", "eli", "trump", "coca", "goldman", "morgan", "wells", "principal", "apollo",
            "central", "charter", "fidelity", "best", "target", "booking", "match", "block", "state", "first", "american",
            "legend", "live", "life", "energy", "digital", "pure", "summit", "frontier", "pioneer", "liberty", "freedom"}
# Roundups name many stocks without explaining any of them ("Stocks making the biggest moves midday: ...").
_ROUNDUP = re.compile(r"biggest moves|stocks? (to watch|making)|movers|live updates|market talk|roundup|premarket|what to watch", re.I)

# Lesson to open next to a move, picked from words in its reason. First match wins; l09 is the fallback.
LESSON_RULES = [
    (r"earnings|guidance|outlook|forecast|quarter|results|revenue|profit|sales", "l18"),
    (r"dividend|buyback", "l15"),
    (r"inflation|prices rose|cpi", "l03"),
    (r"rates?\b|fed\b|federal reserve|yield|bond|central bank", "l13"),
    (r"downgrade|upgrade|price target|analyst", "l09"),
    (r"tariff|export|sanction|regulat|fine|lawsuit|court|antitrust|ban|war|oil|election|government|congress", "l24"),
    (r"etf|index", "l11"),
]


def names_for(symbol: str, name: str) -> list[str]:
    """Ways the news might refer to a company: 'Micron Technology, Inc.' -> ['MU', 'Micron Technology', 'Micron']."""
    out = []
    if len(symbol) >= 3 and symbol.isalpha():
        out.append(symbol)  # matched case-sensitively, so 'META' doesn't hit 'meta-analysis'
    clean = re.sub(r"\s+", " ", _SUFFIX.sub(" ", re.sub(r"\.com\b", "", name or "", flags=re.I))).strip()
    if clean:
        out.append(clean)
        first = clean.split()[0]
        if len(first) >= 4 and first.lower() not in _GENERIC and first != clean:
            out.append(first)
    if clean.replace(" ", "") != clean:      # 'JP Morgan Chase' -> also 'JPMorgan'
        out.append(clean.split()[0] + (clean.split()[1] if len(clean.split()) > 1 else ""))
    return out


def _short_alias(names: list[str]) -> str | None:
    """The one-word short name names_for() adds ('Micron' for 'Micron Technology'), if any."""
    full = [n for n in names if " " in n]
    return next((n for n in names if " " not in n and full and full[0].startswith(n + " ")), None)


def _hits(text: str, names: list[str], symbol: str) -> bool:
    for n in names:
        if n == symbol:  # a bare ticker is often a word too (LNG the fuel, not Cheniere): only "(LNG)" or "$LNG" count
            pat, flags = rf"(?:\(|\$){re.escape(n)}(?![\w-])", 0
        else:
            pat, flags = rf"(?<![\w$-]){re.escape(n)}(?![\w-])", re.I
        for m in re.finditer(pat, text or "", flags):
            # "Binky Chadha of Deutsche Bank" is a person's employer, not news about the company
            if re.search(r"\b(of|at|from)\s+$", text[:m.start()], re.I):
                continue
            # a short name followed by "of" is a different proper noun: "Legend of Zelda" isn't Legend Biotech
            if " " not in n and n != symbol and re.match(r"\s+of\b", text[m.end():], re.I):
                continue
            return True
    return False


def _lead(text: str, words: int) -> str:
    """The first few words: the company has to be the subject of the news, not a name in passing."""
    return " ".join((text or "").split()[:words])


def _first_sentence(text: str) -> str:
    m = re.match(r"(.{30,}?[.!?])(\s|$)", (text or "").strip())
    return (m.group(1) if m else (text or "")).strip()


def lesson_for(text: str) -> str:
    low = (text or "").lower()
    for pat, lid in LESSON_RULES:
        if re.search(pat, low):
            return lid
    return "l09"


_UPW = re.compile(r"\b(soar|surge|jump|rall(y|ies)|climb|spike|rocket|skyrocket|gain|rise|rises|rose|pop)s?\b", re.I)
_DOWNW = re.compile(r"\b(plunge|plummet|tumble|sink|sank|slump|crash|drop|fall|falls|fell|slide|slid|sink|dive|tank)s?\b", re.I)


def clean_name(nm: str) -> str:
    """Display name without listing/legal suffixes: "ASML N V - New York Re…" → "ASML", "BP p l c" → "BP"."""
    nm = re.sub(r"\s+-\s+(?:New York Re|American|Ordinary|Sponsored).*$|\s+\(ADR\)$|\s+ADR$", "", nm or "")
    return re.sub(r"\s+(N\.?\s?V\.?|S\.?\s?A\.?|p\.?\s?l\.?\s?c\.?|PLC|PBC|AG|SE)$", "", nm)


def _contradicts(title: str, pct: float | None) -> bool:
    """A headline about the stock going the other way ("Nvidia stock plunges" on a +3% day) is a different day's news."""
    if pct is None or "stock" not in title.lower() and "share" not in title.lower():
        return False
    up, down = bool(_UPW.search(title)), bool(_DOWNW.search(title))
    return (pct > 0 and down and not up) or (pct < 0 and up and not down)


def _reason(symbol: str, names: list[str], hots: list[dict], items: list[dict], pct: float | None = None) -> dict | None:
    """The best news we have for one company, newest day first: hot topic > headline > podcast point."""
    for hot in hots:
        for n, t in enumerate(hot.get("topics", []), 1):
            tickers = t.get("tickers") or []
            # tagged with this stock, or untagged and naming it up front (a story tagged MU that mentions Apple is about MU)
            if _contradicts(t.get("title", ""), pct):
                continue
            if symbol in tickers or (not tickers and _hits(_lead(t.get("title", ""), 6), names, symbol)):
                links = [hot["headlines"][i] for i in t.get("headline_ids", []) if i in hot.get("headlines", {})]
                return {"kind": "topic", "title": t["title"], "text": _first_sentence(t.get("explanation", "")),
                        "why": t.get("why_it_matters", ""), "anchor": f"hot-{n}" if hot is hots[0] else None,
                        "links": _one_per_source(links)[:3], "strong": True}
    for hot in hots:
        heads = list(hot.get("headlines", {}).values()) + list(hot.get("latest") or [])
        found = [h for h in heads if not _ROUNDUP.search(h.get("title", "")) and not _contradicts(h.get("title", ""), pct) and _hits(_lead(h.get("title", ""), 6), names, symbol)]
        if found:
            h = found[0]
            full = _hits(_lead(h.get("title", ""), 8), [n for n in names if n != _short_alias(names)], symbol)
            return {"kind": "headline", "title": h["title"], "text": _first_sentence(h.get("blurb", "")),
                    "why": "", "anchor": None, "links": _one_per_source(found)[:3], "strong": full}
    for it in items:
        for kp in (it.get("summary") or {}).get("key_points", []):
            # the company must be the subject (its name opens the point), not an analyst's employer or a list in passing
            if _hits(_lead(kp.get("point", ""), 4), names, symbol):
                return {"kind": "podcast", "title": kp["point"], "text": "", "why": kp.get("why_it_matters", ""),
                        "anchor": it["id"], "source": it.get("source_name"), "links": [], "strong": True}
    return None


def _one_per_source(heads: list[dict]) -> list[dict]:
    seen, out = set(), []
    for h in heads:
        if h.get("source") not in seen and h.get("url"):
            seen.add(h.get("source"))
            out.append(h)
    return out


def why_moved(market: dict | None, hots: list[dict], items: list[dict], limit: int = MAX_ITEMS,
              only: set[str] | None = None, min_move: float = MIN_MOVE) -> list[dict]:
    """Notable moves with a news reason, biggest first.

    market: one data/market snapshot. hots: hot-topic days, newest first (today, then the day before).
    items: the day's podcast episodes (with summaries)."""
    if not market:
        return []
    spx = next((i.get("change_pct") for i in market.get("indices", []) if i.get("symbol") == "^GSPC"), None)
    pool, seen = [], set()
    movers = market.get("movers") or {}
    for c in list(market.get("companies", [])) + movers.get("day_gainers", []) + movers.get("day_losers", []):
        s, pct = c.get("symbol"), c.get("change_pct")
        if not s or s in seen or pct is None or (only is not None and s not in only):
            continue
        seen.add(s)
        rel = pct - spx if spx is not None else None
        if abs(pct) < min_move and (rel is None or abs(rel) < min_move):
            continue
        names = names_for(s, c.get("name", ""))
        why = _reason(s, names, [h for h in hots if h], items, pct)
        if not why:
            continue
        full = [(d_, p) for d_, p in (c.get("history") or []) if p]
        hist = [p for _, p in full][-22:]
        nm = names[1] if len(names) > 1 and names[0] == s else (names[0] if names else s)
        nm = clean_name(nm)
        pool.append({"symbol": s, "name": nm,
                     "price": c.get("price"), "change_pct": pct, "vs_market": rel, "date": c.get("date"),
                     "spark": hist, "hist3m": full[-63:], "sector": c.get("sector"), "hi52": max((p for _, p in full[-252:]), default=None), "lesson": lesson_for(f"{why['title']} {why['text']}"), **{"reason": why}})
    pool.sort(key=lambda m: -abs(m["change_pct"]))
    return pool[:limit]


def spark_path(points: list[float], w: int = 64, h: int = 22) -> str:
    """SVG path for a tiny price line (empty string if there's too little data)."""
    pts = [p for p in points if p is not None]
    if len(pts) < 2:
        return ""
    lo, hi = min(pts), max(pts)
    span = (hi - lo) or 1
    step = w / (len(pts) - 1)
    return "M" + " L".join(f"{i * step:.1f},{h - (p - lo) / span * h:.1f}" for i, p in enumerate(pts))
