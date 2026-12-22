"""Instagram carousel for the day's biggest explained move: real data only, no AI images, no invented text.

Slides (1080×1350):
  1. Move of the day: company, giant % change, the news headline, its real 3-month price chart.
  2. What happened: the matched headline + first sentence, who reported it, and four numbers computed from prices.
  3. The lesson: the linked Stocksplain lesson, the key term that fits the news, and its takeaway.
  4. Also moving: up to four other explained moves with sparklines (skipped if there are fewer than three).
  5. Follow / save card.
Every sentence comes from checked data (digest/checks.py, the course) and every number from the price snapshot.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from digest.social import FONTS, TAGLINE, _DOWN, _DOWN_BG, _INK, _MUTED, _UP, _UP_BG, _canvas, _chip, _pct, _short, _sticker

ROOT = Path(__file__).resolve().parent.parent
W, H = 1080, 1350
WHITE, LINE = (255, 255, 255), (44, 44, 42)
_fc: dict = {}


def F(name: str, size: int):
    from PIL import ImageFont
    k = (name, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(str(FONTS / {"b": "inter-700.ttf", "m": "inter-500.ttf", "s": "fraunces-800.ttf"}[name]), size)
    return _fc[k]


def _lessons() -> dict:
    c = json.loads((ROOT / "data" / "learn" / "course.json").read_text())
    out = {}
    for n, l in enumerate((l for u in c["units"] for l in u["lessons"]), 1):
        out[l["id"]] = {**l, "n": n}
    return out


def _wrap(d, text: str, font, width: int, max_lines: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = f"{cur} {w}".strip()
        if d.textlength(t, font=font) <= width:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and d.textlength(lines[-1] + "…", font=font) > width:
            lines[-1] = lines[-1].rsplit(" ", 1)[0]
        lines[-1] = lines[-1].rstrip(",;:") + "…"
    return lines


def _text(d, xy, text, font, fill, width, max_lines, gap=1.22):
    x, y = xy
    for line in _wrap(d, text, font, width, max_lines):
        d.text((x, y), line, font=font, fill=fill, anchor="ls")
        y += int(font.size * gap)
    return y


def _counter(d, k: int, n: int, swipe: bool = False):
    t = f"{k}/{n}" + ("   SWIPE →" if swipe else "")
    d.text((W - 64, 72), t, font=F("b", 26), fill=_MUTED, anchor="rm")


def _footer(d, source: str):
    d.line([(64, H - 112), (W - 64, H - 112)], fill=LINE, width=2)
    _text(d, (64, H - 70), source, F("m", 22), _MUTED, W - 128 - 260, 2, gap=1.3)
    d.text((W - 64, H - 62), "stocksplain.app", font=F("b", 28), fill=_INK, anchor="rm")


def stats(m: dict) -> list[tuple[str, str, bool | None]]:
    """(label, value, is_up) tiles, all computed from the price history; tiles with missing data are left out."""
    out = [("Today", _pct(m["change_pct"]), m["change_pct"] >= 0)]
    if m.get("vs_market") is not None:
        v = m["vs_market"]
        out.append(("vs S&P 500", f"{'+' if v >= 0 else '−'}{abs(v):.1f} pts", v >= 0))
    h = [p for _, p in (m.get("hist3m") or [])]
    if len(h) >= 40 and h[0]:
        ch = (h[-1] / h[0] - 1) * 100
        out.append(("3 months", _pct(ch), ch >= 0))
    hi = m.get("hi52")
    if hi and m.get("price"):
        off = (m["price"] / hi - 1) * 100
        out.append(("From 1-yr high", "at the high" if off > -0.5 else _pct(off), None))
    return out[:4]


def chart(im, d, m: dict, box: tuple[int, int, int, int]):
    """The real 3-month closing-price line, today's point marked, first/last prices labelled."""
    from PIL import Image, ImageDraw
    pts = [(dt_, p) for dt_, p in (m.get("hist3m") or []) if p]
    if len(pts) < 10:
        return False
    x0, y0, x1, y1 = box
    ps = [p for _, p in pts]
    lo, hi = min(ps), max(ps)
    pad = (hi - lo) * 0.12 or 1
    lo, hi = lo - pad, hi + pad
    X = lambda i: x0 + (x1 - x0) * i / (len(ps) - 1)
    Y = lambda p: y1 - (y1 - y0) * (p - lo) / (hi - lo)
    up = m["change_pct"] >= 0
    col = _UP if up else _DOWN
    xy = [(X(i), Y(p)) for i, p in enumerate(ps)]
    # soft area under the line
    area = Image.new("L", im.size, 0)
    ImageDraw.Draw(area).polygon(xy + [(x1, y1), (x0, y1)], fill=46)
    im.paste(Image.new("RGB", im.size, col), (0, 0), area)
    for g in range(4):  # faint gridlines
        gy = y0 + (y1 - y0) * g / 3
        d.line([(x0, gy), (x1, gy)], fill=(36, 52, 46), width=1)
    d.line(xy, fill=col, width=6, joint="curve")
    lx, ly = xy[-1]
    d.ellipse([lx - 13, ly - 13, lx + 13, ly + 13], fill=col, outline=WHITE, width=4)
    f = F("b", 26)
    d.text((x0, y1 + 40), pts[0][0][5:].replace("-", "/"), font=F("m", 24), fill=_MUTED, anchor="ls")
    d.text((x1, y1 + 40), "Today", font=F("m", 24), fill=_MUTED, anchor="rs")
    d.text((x0, Y(ps[0]) - 22), f"${ps[0]:,.2f}", font=f, fill=_MUTED, anchor="ls")
    d.text((lx - 22, ly + (-24 if up else 50)), f"${ps[-1]:,.2f}", font=f, fill=WHITE, anchor="rs")
    return True


def _sources(r: dict) -> list[str]:
    s = [l.get("source") for l in r.get("links") or [] if l.get("source")]
    if r.get("source"):
        s.append(r["source"])
    return list(dict.fromkeys(s))


def _picture(m: dict, th: dict, size: tuple[int, int], seed: str):
    """The story's picture with the retro print filter: library art, else a Pexels photo, else the drawn motif."""
    from PIL import Image
    from digest import themes
    src = themes.art(th, seed)
    credit = "Illustration"
    if src is None:
        src, credit = themes.photo(th, seed, size)
    if src is not None:
        return themes.retro(src, th["accent"], size, seed), credit
    im = Image.new("RGB", size, (12, 26, 22))
    themes.motif(im, (0, 0) + size, th["motif"], th["accent"], seed, alpha=120)
    return im, None


def _fade_bottom(im, box, to=(17, 25, 22)):
    from PIL import Image
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    grad = Image.linear_gradient("L").resize((w, h)).point(lambda v: max(0, (v - 110) * 2))
    im.paste(Image.new("RGB", (w, h), to), (x0, y0), grad)


def _source_line(m: dict, label: str, credit: str | None = None) -> str:
    src = _sources(m["reason"])
    t = ("News: " + ", ".join(src[:3]) + " · " if src else "") + f"Prices: Yahoo Finance, close {label}"
    return t + (f" · {credit}" if credit else "")


def cover_chart(m, label, n, path, th, seed):
    im, d, M = _canvas(W, H)
    from digest import themes
    themes.motif(im, (0, 110, W, 560), th["motif"], th["accent"], seed, alpha=38)
    _counter(d, 1, n, swipe=True)
    up = m["change_pct"] >= 0
    w = _sticker(d, M, 170, "Move of the day", size=24, fill=_UP if up else _DOWN)
    d.text((M + w + 16, 170), label.upper(), font=F("b", 24), fill=_MUTED, anchor="lm")
    d.text((M, 290), _short(m["name"], 20), font=F("s", 92), fill=WHITE, anchor="ls")
    d.text((M, 340), m["symbol"], font=F("b", 30), fill=_MUTED, anchor="ls")
    d.text((M - 6, 530), _pct(m["change_pct"]), font=F("b", 190), fill=_UP if up else _DOWN, anchor="ls")
    y = _text(d, (M, 610), m["reason"]["title"], F("m", 40), _INK, W - 2 * M, 3, gap=1.28)
    chart(im, d, m, (M, max(y + 40, 780), W - M, 1150))
    _footer(d, _source_line(m, label))
    im.save(path, "JPEG", quality=90, optimize=True, progressive=True)


def cover_poster(m, label, n, path, th, seed):
    """Big picture on top, the number and the headline underneath, a small real chart at the bottom."""
    im, d, M = _canvas(W, H)
    pic, credit = _picture(m, th, (W, 640), seed)
    im.paste(pic, (0, 0))
    _fade_bottom(im, (0, 300, W, 640))
    d.rounded_rectangle([M - 14, 36, M + 250, 108], 16, fill=(12, 20, 18))
    d.rounded_rectangle([M, 48, M + 48, 96], 12, fill=(31, 111, 92))
    d.line([(M + 12, 81), (M + 22, 71), (M + 29, 78), (M + 37, 65)], fill=WHITE, width=6, joint="curve")
    d.text((M + 62, 72), "Stocksplain", font=F("b", 32), fill=_INK, anchor="lm")
    d.rounded_rectangle([W - 64 - 230, 44, W - 64 + 10, 100], 14, fill=(12, 20, 18))
    _counter(d, 1, n, swipe=True)
    up = m["change_pct"] >= 0
    w = _sticker(d, M, 600, th["name"] if th["name"] != "markets" else "Move of the day", size=24, fill=th["accent"])
    d.text((M + w + 16, 600), label.upper(), font=F("b", 24), fill=_INK, anchor="lm")
    d.text((M, 730), _short(m["name"], 18), font=F("s", 86), fill=WHITE, anchor="ls")
    nw = d.textlength(_short(m["name"], 18), font=F("s", 86))
    d.text((M + nw + 18, 730), m["symbol"], font=F("b", 30), fill=_MUTED, anchor="ls")
    d.text((M - 6, 900), _pct(m["change_pct"]), font=F("b", 168), fill=_UP if up else _DOWN, anchor="ls")
    y = _text(d, (M, 975), m["reason"]["title"], F("m", 38), _INK, W - 2 * M, 2, gap=1.28)
    _mini(d, m, (M, max(y + 20, 1060), W - M, 1190))
    _footer(d, _source_line(m, label, credit))
    im.save(path, "JPEG", quality=90, optimize=True, progressive=True)


def _mini(d, m, box):
    """Compact real 3-month line with its start and end prices."""
    pts = [p for _, p in (m.get("hist3m") or []) if p]
    if len(pts) < 10:
        return
    x0, y0, x1, y1 = box
    lo, hi = min(pts), max(pts)
    rng = (hi - lo) or 1
    xy = [(x0 + 170 + (x1 - x0 - 340) * i / (len(pts) - 1), y1 - (y1 - y0) * (p - lo) / rng) for i, p in enumerate(pts)]
    col = _UP if m["change_pct"] >= 0 else _DOWN
    d.line(xy, fill=col, width=5, joint="curve")
    d.ellipse([xy[-1][0] - 9, xy[-1][1] - 9, xy[-1][0] + 9, xy[-1][1] + 9], fill=col)
    d.text((x0, (y0 + y1) / 2 - 16), "3 MONTHS", font=F("b", 20), fill=_MUTED, anchor="lm")
    d.text((x0, (y0 + y1) / 2 + 16), f"${pts[0]:,.0f} → ${pts[-1]:,.0f}", font=F("b", 26), fill=_INK, anchor="lm")
    chg = (pts[-1] / pts[0] - 1) * 100
    d.text((x1, (y0 + y1) / 2), _pct(chg), font=F("b", 34), fill=_UP if chg >= 0 else _DOWN, anchor="rm")


def cover_frontpage(m, label, n, path, th, seed):
    """Newspaper front page: masthead, big serif headline, a printed picture with the move stamped on it."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, H), (236, 230, 214))  # warm newsprint
    d = ImageDraw.Draw(im)
    ink, soft = (20, 22, 20), (92, 88, 80)
    M = 64
    d.text((M, 70), "Stocksplain", font=F("b", 30), fill=ink, anchor="lm")
    d.text((W - M, 70), f"{1}/{n}   SWIPE →", font=F("b", 24), fill=soft, anchor="rm")
    d.line([(M, 110), (W - M, 110)], fill=ink, width=4)
    d.text((W // 2, 168), "The Market, Decoded", font=F("s", 64), fill=ink, anchor="mm")
    d.line([(M, 222), (W - M, 222)], fill=ink, width=2)
    d.text((M, 246), label.upper(), font=F("b", 22), fill=soft, anchor="lm")
    d.text((W - M, 246), f"{th['name'].upper()} · MOVE OF THE DAY", font=F("b", 22), fill=soft, anchor="rm")
    d.line([(M, 270), (W - M, 270)], fill=ink, width=2)
    y = _text(d, (M, 370), m["reason"]["title"], F("s", 66), ink, W - 2 * M, 4, gap=1.1)
    pic, credit = _picture(m, th, (W - 2 * M, 520), seed)
    py = y + 10
    ph = min(520, H - 150 - py - 20)
    if ph > 240:
        im.paste(pic.crop((0, 0, W - 2 * M, ph)), (M, py))
        # the move, stamped on the picture
        up = m["change_pct"] >= 0
        stamp = Image.new("RGBA", (380, 170), (0, 0, 0, 0))
        sd = ImageDraw.Draw(stamp)
        col = (30, 140, 70) if up else (200, 50, 45)
        sd.rounded_rectangle([4, 4, 375, 165], 18, fill=(236, 230, 214, 235), outline=col + (255,), width=7)
        sd.text((190, 58), m["symbol"], font=F("b", 40), fill=ink + (255,), anchor="mm")
        sd.text((190, 118), _pct(m["change_pct"]), font=F("b", 66), fill=col + (255,), anchor="mm")
        stamp = stamp.rotate(-5, expand=True, resample=Image.BICUBIC)
        im.paste(stamp, (W - M - stamp.width + 16, py + ph - stamp.height + 30), stamp)
    d.line([(M, H - 112), (W - M, H - 112)], fill=ink, width=2)
    _text(d, (M, H - 70), _source_line(m, label, credit), F("m", 22), soft, W - 2 * M - 260, 2, gap=1.3)
    d.text((W - M, H - 62), "stocksplain.app", font=F("b", 28), fill=ink, anchor="rm")
    im.save(path, "JPEG", quality=90, optimize=True, progressive=True)


def slide_move(m: dict, label: str, n: int, path: Path, layout: str | None = None):
    from digest import themes
    th = themes.theme_for(m)
    seed = f"{m.get('date')}-{m['symbol']}"
    layout = layout or themes.layout_for(m.get("date") or "2026-01-01")
    {"chart": cover_chart, "poster": cover_poster, "frontpage": cover_frontpage}[layout](m, label, n, path, th, seed)


def slide_what(m: dict, n: int, path: Path):
    im, d, M = _canvas(W, H)
    _counter(d, 2, n)
    from digest import themes
    th = themes.theme_for(m)
    themes.motif(im, (0, 110, W, 420), th["motif"], th["accent"], f"{m['symbol']}-2", alpha=30)
    _sticker(d, M, 170, "What happened", size=24, fill=th["accent"])
    r = m["reason"]
    y = _text(d, (M, 270), r["title"], F("s", 58), WHITE, W - 2 * M, 4, gap=1.15)
    if r.get("text") and r["text"].strip().rstrip(".") not in r["title"]:
        y = _text(d, (M, y + 30), r["text"], F("m", 34), _MUTED, W - 2 * M, 4, gap=1.35)
    if r.get("why"):
        y = _text(d, (M, y + 40), "Why it matters: " + r["why"], F("m", 32), _INK, W - 2 * M, 3, gap=1.35)
    # by the numbers: computed, not written
    tiles = stats(m)
    ty = max(y + 70, 860)
    d.text((M, ty), "BY THE NUMBERS", font=F("b", 24), fill=_MUTED, anchor="ls")
    tw = (W - 2 * M - 24) // 2
    for i, (lab, val, upv) in enumerate(tiles):
        x = M + (i % 2) * (tw + 24)
        yy = ty + 26 + (i // 2) * 150
        d.rounded_rectangle([x, yy, x + tw, yy + 126], 18, fill=(23, 34, 30))
        d.text((x + 26, yy + 40), lab, font=F("m", 26), fill=_MUTED, anchor="lm")
        col = _INK if upv is None else (_UP if upv else _DOWN)
        d.text((x + 26, yy + 90), val, font=F("b", 46), fill=col, anchor="lm")
    src = _sources(r)
    _footer(d, "Reported by " + ", ".join(src[:3]) + ". News around a move, not proof of its cause." if src
            else "News around a move, not proof of its cause.")
    im.save(path, "JPEG", quality=90, optimize=True, progressive=True)


# The key term to show when the news doesn't name one: the idea from that lesson that best explains a news-driven move.
TERM_FOR = {"l24": "Headline risk", "l09": "Expectations", "l18": "Guidance", "l13": "Yield", "l03": "Inflation",
            "l15": "Dividend", "l11": "ETF", "l28": "Event-driven"}


def _term(lesson: dict, m: dict) -> dict | None:
    terms = lesson.get("key_terms") or []
    text = f"{m['reason']['title']} {m['reason'].get('text', '')}".lower()
    for t in terms:
        if re.search(rf"\b{re.escape(t['term'].lower().split(' (')[0])}\b", text):
            return t
    want = TERM_FOR.get(lesson.get("id"))
    return next((t for t in terms if t["term"] == want), terms[0] if terms else None)


def slide_lesson(m: dict, lesson: dict, n: int, path: Path):
    im, d, M = _canvas(W, H)
    _counter(d, 3, n)
    from digest import themes
    th = themes.theme_for(m)
    w = _sticker(d, M, 170, "The lesson", size=24, fill=th["accent"])
    d.text((M + w + 16, 170), f"LESSON {lesson['n']} · {lesson.get('minutes', 5)} MIN", font=F("b", 24), fill=_MUTED, anchor="lm")
    y = _text(d, (M, 280), lesson["title"], F("s", 62), WHITE, W - 2 * M, 3, gap=1.12)
    y = _text(d, (M, y + 26), lesson.get("hook", ""), F("m", 34), _MUTED, W - 2 * M, 3, gap=1.35)
    t = _term(lesson, m)
    if t:
        y += 50
        box_top = y
        inner = _wrap(d, t["definition"], F("m", 36), W - 2 * M - 64, 4)
        bh = 110 + len(inner) * 48
        d.rounded_rectangle([M, box_top, W - M, box_top + bh], 22, fill=(23, 34, 30))
        d.rectangle([M, box_top, M + 8, box_top + bh], fill=(92, 192, 162))
        d.text((M + 36, box_top + 62), t["term"], font=F("b", 40), fill=WHITE, anchor="ls")
        yy = box_top + 116
        for line in inner:
            d.text((M + 36, yy), line, font=F("m", 36), fill=_INK, anchor="ls"); yy += 48
        y = box_top + bh
    if lesson.get("takeaway"):
        d.text((M, y + 80), "TAKEAWAY", font=F("b", 24), fill=(92, 192, 162), anchor="ls")
        y = _text(d, (M, y + 130), lesson["takeaway"], F("m", 36), WHITE, W - 2 * M, 4, gap=1.35)
    if y < H - 330:  # tie the idea to today's real move
        ey = max(y + 40, H - 330)
        d.text((M, ey), "TODAY'S EXAMPLE", font=F("b", 24), fill=_MUTED, anchor="ls")
        w = d.textlength(f"{m['symbol']} ", font=F("b", 34))
        d.text((M, ey + 56), m["symbol"], font=F("b", 34), fill=WHITE, anchor="ls")
        _chip(d, M + w + 6, ey + 44, m["change_pct"], size=26)
        _text(d, (M, ey + 112), m["reason"]["title"], F("m", 30), _MUTED, W - 2 * M, 2, gap=1.3)
    _footer(d, f"Free {lesson.get('minutes', 5)}-minute lesson with a quiz on stocksplain.app")
    im.save(path, "JPEG", quality=90, optimize=True, progressive=True)


def _spark(d, pts: list[float], box, col):
    if len(pts) < 5:
        return
    x0, y0, x1, y1 = box
    lo, hi = min(pts), max(pts)
    rng = (hi - lo) or 1
    d.line([(x0 + (x1 - x0) * i / (len(pts) - 1), y1 - (y1 - y0) * (p - lo) / rng) for i, p in enumerate(pts)],
           fill=col, width=4, joint="curve")


def slide_others(rows: list[dict], k: int, n: int, path: Path):
    im, d, M = _canvas(W, H)
    _counter(d, k, n)
    _sticker(d, M, 170, "Also moving today", size=24)
    top, step = 230, min(250, (H - 150 - 230) // len(rows))
    for i, m in enumerate(rows):
        y = top + i * step
        if i:
            d.line([(M, y), (W - M, y)], fill=LINE, width=2)
        up = m["change_pct"] >= 0
        name = _short(m["name"], 18)
        d.text((M, y + 66), name, font=F("s", 46), fill=WHITE, anchor="ls")
        d.text((M + d.textlength(name, font=F("s", 46)) + 14, y + 66), m["symbol"], font=F("m", 28), fill=_MUTED, anchor="ls")
        _chip(d, W - M, y + 52, m["change_pct"], size=30, anchor_right=True)
        _spark(d, m.get("spark") or [], (W - M - 380, y + 30, W - M - 210, y + 76), _UP if up else _DOWN)
        _text(d, (M, y + 122), m["reason"]["title"], F("m", 31), _MUTED, W - 2 * M, 2, gap=1.32)
    _footer(d, "News around each move, matched by company. Prices: Yahoo Finance.")
    im.save(path, "JPEG", quality=90, optimize=True, progressive=True)


def slide_end(k: int, n: int, path: Path, n_moves: int):
    im, d, M = _canvas(W, H)
    _counter(d, k, n)
    _sticker(d, M, 300, TAGLINE, size=30)
    d.text((M, 470), "Every move.", font=F("s", 104), fill=WHITE, anchor="ls")
    d.text((M, 590), "The news around it.", font=F("s", 104), fill=WHITE, anchor="ls")
    d.text((M, 710), "A lesson to go with it.", font=F("s", 104), fill=(92, 192, 162), anchor="ls")
    rows = [("📌", f"{n_moves} moves explained today, free"), ("⭐", "Follow a stock, get its moves by email"),
            ("🎓", "29 short lessons with quizzes")]
    y = 840
    for _, t in rows:
        d.ellipse([M, y - 9, M + 18, y + 9], fill=(92, 192, 162))
        d.text((M + 40, y), t, font=F("m", 40), fill=_INK, anchor="lm")
        y += 78
    d.rounded_rectangle([M, 1100, W - M, 1200], 50, fill=(92, 192, 162))
    d.text((W // 2, 1150), "Follow for tomorrow's movers  →", font=F("b", 40), fill=(17, 17, 16), anchor="mm")
    _footer(d, "Save this post to come back to the lesson.")
    im.save(path, "JPEG", quality=90, optimize=True, progressive=True)


def worth_it(m: dict) -> bool:
    """Enough real content for a carousel: a strong news match, more than a bare headline, and a price chart."""
    r = m.get("reason") or {}
    has_text = bool((r.get("text") or "").strip() and r["text"].strip().rstrip(".") not in r.get("title", "")) or bool(r.get("why"))
    return bool(r.get("strong", True)) and has_text and len(m.get("hist3m") or []) >= 40


def feature(moves: list[dict]) -> list[dict]:
    """Moves reordered so the biggest one worth a carousel leads; [] if none is (then post the single card)."""
    best = next((m for m in moves if worth_it(m)), None)
    return [best] + [m for m in moves if m is not best] if best else []


def build(moves: list[dict], label: str, out_dir: Path, stem: str) -> list[str]:
    """Write the slides as <out_dir>/<stem>-<k>.jpg; returns their file names (empty = not enough for a carousel)."""
    moves = feature(moves)
    if not moves:
        return []
    out_dir.mkdir(parents=True, exist_ok=True)
    m, others = moves[0], [o for o in moves[1:] if o.get("reason", {}).get("strong", True)][:4]
    lesson = _lessons().get(m.get("lesson") or "l09") or _lessons().get("l09")
    n = 3 + (1 if len(others) >= 3 else 0) + 1
    names = [f"{stem}-{k}.jpg" for k in range(1, n + 1)]
    slide_move(m, label, n, out_dir / names[0])
    slide_what(m, n, out_dir / names[1])
    slide_lesson(m, lesson, n, out_dir / names[2])
    if len(others) >= 3:
        slide_others(others, 4, n, out_dir / names[3])
    slide_end(n, n, out_dir / names[-1], len(moves))
    return names


def caption(moves: list[dict], label: str, when: str) -> str:
    """Carousel caption: the story in two lines, the other moves, the lesson, a save/follow nudge, a few tags."""
    from digest.social import hashtags
    moves = feature(moves) or moves
    m = moves[0]
    lesson = _lessons().get(m.get("lesson") or "l09") or {}
    verb = "jumped" if m["change_pct"] >= 0 else "fell"
    lines = [f"{m['name']} ({m['symbol']}) {verb} {abs(m['change_pct']):.1f}% {when}. Here's the news behind the move 👇", "",
             f"📰 {_short(m['reason']['title'], 160)}"]
    if lesson:
        lines += [f"🎓 The lesson: {lesson['title']}"]
    if len(moves) > 1:
        lines += ["", "Also moving:"] + [f"{'📈' if o['change_pct'] >= 0 else '📉'} {o['name']} {_pct(o['change_pct'])}"
                                          for o in moves[1:5]]
    tags = ["#stocks", "#stockmarket", "#investing", "#learninvesting", f"#{re.sub(r'[^A-Za-z0-9]', '', m['name']).lower()}"]
    tags += [t.lower() for t in hashtags(moves[:4], 2)]
    lines += ["", f"📰 {TAGLINE}. Save this for the lesson, follow for tomorrow's movers.",
              "Every move, free: stocksplain.app (link in bio) 🔗", "", " ".join(dict.fromkeys(tags))]
    return "\n".join(lines)[:2100]
