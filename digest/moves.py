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
            "financial", "check", "palo", "eli", "trump", "coca", "goldman", "morgan", "wells", "principal", "apollo"}

# Lesson to open next to a move, picked from words in its reason. First match wins; l09 is the fallback.
LESSON_RULES = [
    (r"earnings|guidance|outlook|forecast|quarter|results|revenue|profit|sales", "l18"),
    (r"dividend|buyback", "l15"),
    (r"inflation|prices rose|cpi", "l03"),
    (r"rates?\b|fed\b|federal reserve|yield|bond|central bank", "l13"),
    (r"tariff|export|sanction|regulat|fine|lawsuit|court|antitrust|ban|war|oil|election|government|congress", "l28"),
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


def _hits(text: str, names: list[str], symbol: str) -> bool:
    for n in names:
        flags = 0 if n == symbol else re.I
        if re.search(rf"(?<![\w$-]){re.escape(n)}(?![\w-])", text or "", flags):
            return True
    return False


def _first_sentence(text: str) -> str:
    m = re.match(r"(.{30,}?[.!?])(\s|$)", (text or "").strip())
    return (m.group(1) if m else (text or "")).strip()


def lesson_for(text: str) -> str:
    low = (text or "").lower()
    for pat, lid in LESSON_RULES:
        if re.search(pat, low):
            return lid
    return "l09"


def _reason(symbol: str, names: list[str], hots: list[dict], items: list[dict]) -> dict | None:
    """The best news we have for one company, newest day first: hot topic > headline > podcast point."""
    for hot in hots:
        for n, t in enumerate(hot.get("topics", []), 1):
            if symbol in (t.get("tickers") or []) or _hits(t.get("title", ""), names, symbol):
                links = [hot["headlines"][i] for i in t.get("headline_ids", []) if i in hot.get("headlines", {})]
                return {"kind": "topic", "title": t["title"], "text": _first_sentence(t.get("explanation", "")),
                        "why": t.get("why_it_matters", ""), "anchor": f"hot-{n}" if hot is hots[0] else None,
                        "links": _one_per_source(links)[:3]}
    for hot in hots:
        heads = list(hot.get("headlines", {}).values()) + list(hot.get("latest") or [])
        found = [h for h in heads if _hits(h.get("title", ""), names, symbol)]
        if found:
            h = found[0]
            return {"kind": "headline", "title": h["title"], "text": _first_sentence(h.get("blurb", "")),
                    "why": "", "anchor": None, "links": _one_per_source(found)[:3]}
    for it in items:
        for kp in (it.get("summary") or {}).get("key_points", []):
            # the company must be the subject (named near the start), not one of a list in passing
            if _hits(kp.get("point", "")[:40], names, symbol):
                return {"kind": "podcast", "title": kp["point"], "text": "", "why": kp.get("why_it_matters", ""),
                        "anchor": it["id"], "source": it.get("source_name"), "links": []}
    return None


def _one_per_source(heads: list[dict]) -> list[dict]:
    seen, out = set(), []
    for h in heads:
        if h.get("source") not in seen and h.get("url"):
            seen.add(h.get("source"))
            out.append(h)
    return out


def why_moved(market: dict | None, hots: list[dict], items: list[dict], limit: int = MAX_ITEMS) -> list[dict]:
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
        if not s or s in seen or pct is None:
            continue
        seen.add(s)
        rel = pct - spx if spx is not None else None
        if abs(pct) < MIN_MOVE and (rel is None or abs(rel) < MIN_MOVE):
            continue
        names = names_for(s, c.get("name", ""))
        why = _reason(s, names, [h for h in hots if h], items)
        if not why:
            continue
        hist = [p for _, p in (c.get("history") or [])][-22:]
        pool.append({"symbol": s, "name": names[1] if len(names) > 1 and names[0] == s else (names[0] if names else s),
                     "price": c.get("price"), "change_pct": pct, "vs_market": rel, "date": c.get("date"),
                     "spark": hist, "lesson": lesson_for(f"{why['title']} {why['text']}"), **{"reason": why}})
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
