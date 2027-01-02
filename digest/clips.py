"""Daily short video (TikTok / Reels / Shorts): the day's biggest explained move in ~15 s, 1080×1920 at 30 fps.

Storyboard (base timeline, seconds; scaled when a shorter --duration is asked for):
  0–2   hook: "NVIDIA fell 4.4% today." + MARKET MOVERS sticker, zooms in over the retro-filtered theme art
  2–6   the real 3-month closing-price line draws in, ends on today's dot, then the day's % is stamped on it
  6–10  IN THE NEWS: the matched headline, who reported it, "Context, not proof of the cause."
  10–13 LEARN THE TERM: the key term from the linked lesson (carousel._term) and its definition
  13–15 end card: Stocksplain, the tagline, stocksplain.app

Same rules as the cards and the carousel: every number and sentence comes from the day's data (moves.json, the course),
nothing is invented, no AI photos (the library art only appears through themes.retro). Silent by default; music is
added on-platform, or with music= (an audio file, faded out at the end).

Frames are drawn with Pillow and piped to ffmpeg as raw RGB. Each scene's text is pre-drawn once as RGBA sprites, so a
frame is just a background copy + a few pastes + film grain (numpy).
"""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo
import math
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from digest.carousel import F, TERM_FOR, _lessons, _sources, _term, _wrap  # noqa: F401  (TERM_FOR: see _term)
from digest.social import TAGLINE, _ACCENT, _DOWN, _DOWN_BG, _INK, _MUTED, _UP, _UP_BG, _pct, _short, _sticker

W, H = 1080, 1920
BASE = 15.0                                   # storyboard length in seconds; everything below is in base seconds
SAFE = (64, 250, W - 120, H - 400)            # x0, y0, x1, y1: clear of the platforms' top bar, buttons and caption
SCENES = [("hook", 0, 2), ("chart", 2, 6), ("why", 6, 10), ("term", 10, 13), ("end", 13, 15)]
WHITE, LINE, PANEL = (255, 255, 255), (44, 44, 42), (23, 34, 30)
FADE_OUT = 0.28


def ease_out(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def ease_in_out(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2


@dataclass
class Sprite:
    img: object                  # RGBA, cropped to its content
    box: tuple                   # where it sits on the 1080×1920 frame when fully in
    t0: float = 0.0              # scene-relative start (base seconds)
    kind: str = "up"             # up | left | zoom | pop | none
    dur: float = 0.5


@dataclass
class Scene:
    name: str
    start: float
    end: float
    sprites: list = field(default_factory=list)
    draw: object = None          # optional per-frame callback(frame, local_t, alpha)


def _layer(fn) -> Sprite | None:
    """Draw fn(d) on a transparent full frame and keep only the drawn part."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fn(ImageDraw.Draw(im), im)
    box = im.getbbox()
    return Sprite(im.crop(box), box) if box else None


def _fit_lines(d, text, font_key, sizes, width, max_lines):
    for s in sizes:
        f = F(font_key, s)
        lines = _wrap(d, text, f, width, 99)
        if len(lines) <= max_lines:
            return f, lines
    f = F(font_key, sizes[-1])
    return f, _wrap(d, text, f, width, max_lines)


# ---------- data ----------

def pick(moves: list[dict]) -> dict | None:
    """The move to feature: the carousel's choice (strong match, real text, a chart), else the biggest with a reason."""
    from digest.carousel import feature
    ok = [m for m in moves if m.get("reason") and m["reason"].get("title")]
    f = feature(ok)
    return (f or ok or [None])[0]


def when_label(m: dict, today: str | None = None) -> str:
    from zoneinfo import ZoneInfo
    today = today or dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    d = str(m.get("date") or today)[:10]
    return "today" if d == today else "on " + dt.date.fromisoformat(d).strftime("%b %-d")


def hook_text(m: dict, when: str) -> str:
    """The first frame's headline: who, which way, how much. Short enough to read before the thumb moves."""
    verb = ("just jumped" if m["change_pct"] >= 0 else "just dropped") if when == "today" else (
        "jumped" if m["change_pct"] >= 0 else "dropped")
    return f"{m['name']} {verb} {abs(m['change_pct']):.1f}%."


# ---------- scenes ----------

def _header(label: str) -> Sprite:
    def fn(d, im):
        x, y = SAFE[0], 300
        d.rounded_rectangle([x, y - 22, x + 44, y + 22], 11, fill=(31, 111, 92))
        d.line([(x + 11, y + 8), (x + 20, y - 1), (x + 27, y + 6), (x + 34, y - 7)], fill=WHITE, width=5, joint="curve")
        d.text((x + 58, y), "Stocksplain", font=F("b", 30), fill=_INK, anchor="lm")
        d.text((SAFE[2], y), label.upper(), font=F("b", 24), fill=_MUTED, anchor="rm")
    s = _layer(fn)
    s.kind = "none"
    return s


def scene_hook(m: dict, when: str, label: str) -> Scene:
    up = m["change_pct"] >= 0
    col = _UP if up else _DOWN
    sc = Scene("hook", 0, 2)
    sc.sprites.append(_layer(lambda d, im: _sticker(d, SAFE[0], 600, "Market movers", size=34, fill=col)))
    sc.sprites[-1].kind, sc.sprites[-1].t0 = "none", 0.0
    text = m.get("_hook_title") or hook_text(m, when)     # themed videos set their own headline
    pct_word = f"{abs(m['change_pct']):.1f}%"

    def head(d, im):
        f, lines = _fit_lines(d, text, "s", (132, 120, 108, 96, 86), SAFE[2] - SAFE[0], 4)
        y = 700 + f.size
        for line in lines:
            x = SAFE[0]
            for i, wd in enumerate(line.split(" ")):
                piece = wd + (" " if i < len(line.split(" ")) - 1 else "")
                d.text((x, y), piece, font=f, fill=col if wd.startswith(pct_word) else WHITE, anchor="ls")
                x += d.textlength(piece, font=f)
            y += int(f.size * 1.08)
    s = _layer(head)
    s.kind, s.t0 = "none", 0.0
    sc.sprites.append(s)
    hy = s.box[3] + 70

    def sub(d, im):
        if m.get("_hook_sub"):
            return d.text((SAFE[0], hy), m["_hook_sub"], font=F("m", 38), fill=_MUTED, anchor="ls")
        bits = [m["symbol"]] + ([when[3:]] if when.startswith("on ") else [])
        if m.get("vs_market") is not None:
            v = m["vs_market"]
            bits.append(f"{abs(v):.1f} pts {'better' if v >= 0 else 'worse'} than the S&P 500")
        d.text((SAFE[0], hy), "  ·  ".join(bits), font=F("m", 38), fill=_MUTED, anchor="ls")
    s = _layer(sub)
    if s:                      # a blank _hook_sub draws nothing (the host covers that spot)
        s.kind, s.t0 = "none", 0.0
        sc.sprites.append(s)
    return sc


# ---------- v2 opener + closer (Jan 2027): motion in the first half-second, one hook, an open loop ----------
# Analytics (Jan 1): ~88% swiped away within 1-2 s of a still, text-heavy first frame. So frame 0 now moves:
# a giant % slams in while the price line races up behind it. _quiz hides the name until the chart scene.

def scene_punch(m: dict, when: str, label: str) -> Scene:
    from PIL import Image, ImageDraw
    up = m["change_pct"] >= 0
    col = _UP if up else _DOWN
    quiz = bool(m.get("_quiz"))
    sc = Scene("hook", 0, 2)
    tag = m.get("_punch_tag") or ("Guess the stock" if quiz else "Market movers")
    s = _layer(lambda d, im: _sticker(d, SAFE[0], 430, tag, size=34, fill=_ACCENT if quiz else col))
    s.kind, s.t0, s.dur = "left", 0.05, 0.3
    sc.sprites.append(s)
    text = m.get("_hook_title") or (f"Which stock {'jumped' if up else 'dropped'} {abs(m['change_pct']):.1f}% in a day?" if quiz
                                    else hook_text(m, when))

    def head(d, im):
        f, lines = _fit_lines(d, text, "s", (92, 84, 76, 68), SAFE[2] - SAFE[0], 3)
        y = 500 + f.size
        for line in lines:
            d.text((SAFE[0], y), line, font=f, fill=WHITE, anchor="ls")
            y += int(f.size * 1.1)
    s = _layer(head)
    s.kind, s.t0, s.dur = "up", 0.1, 0.35
    sc.sprites.append(s)
    top = s.box[3] + 30
    bottom = min(HOST_XY[1] - 40, CONTENT_Y1 - 40) if CONTENT_Y1 < 9999 else 1300
    if quiz:
        bottom -= 120
    # the giant number, pre-drawn once
    big = m.get("_punch_big") or _pct(m["change_pct"])
    bf = next((F("b", z) for z in (300, 260, 220, 180) if ImageDraw.Draw(Image.new("L", (1, 1))).textlength(big, font=F("b", z)) <= SAFE[2] - SAFE[0]), F("b", 160))
    num = Image.new("RGBA", (W, bf.size + 60), (0, 0, 0, 0))
    nd = ImageDraw.Draw(num)
    nd.text((W // 2 + 8, num.height // 2 + 10), big, font=bf, fill=(0, 0, 0, 120), anchor="mm")
    nd.text((W // 2, num.height // 2), big, font=bf, fill=col + (255,), anchor="mm")
    num = num.crop(num.getbbox())
    ny = (top + bottom) // 2 - num.height // 2
    ps, _ = _series(m)
    ps = ps[-40:] if ps else []
    mask_t = "?  ?  ?  ?" if quiz else ""

    def draw(frame, lt, alpha):
        # 1) the price line races across behind the number (0-0.7 s)
        if len(ps) >= 5:
            x0, x1, y0, y1 = SAFE[0], SAFE[2], top + 20, bottom - 20
            lo, hi = min(ps), max(ps)
            pts = [(x0 + (x1 - x0) * i / (len(ps) - 1), y1 - (y1 - y0) * (p - lo) / ((hi - lo) or 1)) for i, p in enumerate(ps)]
            k = max(2, int(len(pts) * min(1, ease_out(lt / 0.7))))
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ld = ImageDraw.Draw(lay)
            ld.polygon(pts[:k] + [(pts[k - 1][0], y1), (x0, y1)], fill=col + (28,))
            ld.line(pts[:k], fill=col + (110,), width=7, joint="curve")
            _paste(frame, lay, (0, 0), alpha)
        # 2) the number slams in (overshoots, settles) and keeps a slow breathe so the frame never freezes
        q = ease_out(lt / 0.28)
        k = (1.9 - 0.9 * q) if q < 1 else 1 + 0.025 * math.sin((lt - 0.28) * 4)
        im2 = num.resize((max(1, int(num.width * k)), max(1, int(num.height * k))), Image.BILINEAR)
        shake = int(10 * math.sin(lt * 90) * max(0, 1 - (lt - 0.28) / 0.18)) if 0.28 <= lt < 0.46 else 0
        _paste(frame, im2, ((W - im2.width) // 2 + shake, ny - (im2.height - num.height) // 2), alpha)  # visible from frame 0 (it is the default cover)
        if lt < 0.12:                                    # a single soft flash on the first frames
            fl = Image.new("RGBA", (W, H), WHITE + (int(40 * (1 - lt / 0.12)),))
            _paste(frame, fl, (0, 0), alpha)
        # 3) quiz: the name is a locked pill until the chart scene says it
        if mask_t:
            pl = Image.new("RGBA", (560, 110), (0, 0, 0, 0))
            pd = ImageDraw.Draw(pl)
            pd.rounded_rectangle([0, 0, 559, 109], 55, fill=(36, 52, 46, 255), outline=_ACCENT + (255,), width=5)
            pd.text((280, 55), mask_t, font=F("b", 52), fill=_ACCENT + (255,), anchor="mm")
            wob = 4 * math.sin(lt * 7)
            _paste(frame, pl, ((W - 560) // 2, ny + num.height + 40 + wob), alpha * ease_out((lt - 0.35) / 0.3))
    sc.draw = draw
    return sc


def scene_cta(m: dict, question: str | None = None, options: tuple = ("Up", "Down")) -> Scene:
    """Closer that asks for a comment (the platforms rank comments highly). A question about the audience's guess,
    never a recommendation. Replaces the logo card: the brand is already in the header and the caption."""
    sc = Scene("end", 13, 15)
    q = question or "Your guess for Monday?"

    def head(d, im):
        f, lines = _fit_lines(d, q, "s", (110, 96, 86, 76), SAFE[2] - SAFE[0], 3)
        y = 560 + f.size
        for line in lines:
            d.text((W // 2, y), line, font=f, fill=WHITE, anchor="ms")
            y += int(f.size * 1.1)
    s = _layer(head)
    s.kind = "pop"
    sc.sprites.append(s)
    by = s.box[3] + 80
    cols = [(_UP, _UP_BG), (_DOWN, _DOWN_BG)] + [(_ACCENT, (36, 52, 46))] * 4
    bw, gap = 380, 40
    x = W // 2 - (len(options) * bw + (len(options) - 1) * gap) // 2
    for i, (opt, (c, bg)) in enumerate(zip(options, cols)):
        def pill(d, im, x=x, opt=opt, c=c, bg=bg):
            d.rounded_rectangle([x, by, x + bw, by + 150], 40, fill=bg, outline=c, width=7)
            d.text((x + bw // 2, by + 75), opt.upper(), font=F("b", 64), fill=c, anchor="mm")
        s = _layer(pill)
        s.kind, s.t0 = "pop", 0.25 + 0.15 * i
        sc.sprites.append(s)
        x += bw + gap
    s = _layer(lambda d, im: d.text((W // 2, by + 260), "Comment below", font=F("b", 48), fill=_INK, anchor="ms"))
    s.t0 = 0.6
    sc.sprites.append(s)
    return sc


def _series(m: dict) -> tuple[list[float], str | None]:
    pts = [(d, p) for d, p in (m.get("hist3m") or []) if p]
    if len(pts) >= 10:
        return [p for _, p in pts], pts[0][0]
    sp = [p for p in (m.get("spark") or []) if p]
    return (sp, None) if len(sp) >= 5 else ([], None)


def scene_chart(m: dict) -> Scene:
    from PIL import Image, ImageDraw
    sc = Scene("chart", 2, 6)
    up = m["change_pct"] >= 0
    col = _UP if up else _DOWN
    ps, first = _series(m)
    months = first is not None
    sc.sprites.append(_layer(lambda d, im: _sticker(d, SAFE[0], 440, m.get("_chart_label") or ("3 months" if months else "Recent days"), size=30,
                                                    fill=(44, 44, 42), ink=_INK)))
    sc.sprites[-1].kind = "left"

    def title(d, im):
        t = m.get("_chart_title") or f"{_short(m['name'], 22)} stock"
        size = next((s for s in (84, 76, 68, 60, 54) if d.textlength(t, font=F("s", s)) <= SAFE[2] - SAFE[0]), 48)
        d.text((SAFE[0], 570), t, font=F("s", size), fill=WHITE, anchor="ls")
        if ps:
            pct_unit = m.get("_unit") == "%"       # a rate/yield chart: 4.16% → 5.20%  +1.04 pts
            ch = (ps[-1] - ps[0]) if pct_unit else (ps[-1] / ps[0] - 1) * 100
            span = f"{ps[0]:.2f}% → {ps[-1]:.2f}%" if pct_unit else f"${ps[0]:,.2f} → ${ps[-1]:,.2f}"
            d.text((SAFE[0], 640), span, font=F("b", 40), fill=_INK, anchor="ls")
            w = d.textlength(span + "   ", font=F("b", 40))
            d.text((SAFE[0] + w, 640), f"{ch:+.2f} pts" if pct_unit else _pct(ch),
                   font=F("b", 40), fill=col if pct_unit else (_UP if ch >= 0 else _DOWN), anchor="ls")
    s = _layer(title)
    s.t0 = 0.08
    if m.get("_quiz"):            # the reveal: the name the opener hid pops in
        s.kind, s.dur = "pop", 0.45
    sc.sprites.append(s)

    x0, y0, x1, y1 = SAFE[0], 730, SAFE[2] - 26, min(1300, CONTENT_Y1 - 70)  # room for today's dot (and the host)
    if ps:
        def axes(d, im):
            for g in range(5):
                gy = y0 + (y1 - y0) * g / 4
                d.line([(x0, gy), (x1, gy)], fill=(36, 52, 46), width=2)
            lab = dt.date.fromisoformat(first).strftime("%b %-d") if months else ""
            d.text((x0, y1 + 50), lab, font=F("m", 30), fill=_MUTED, anchor="ls")
            end = "" if not months else ("Today" if str(m.get("date")) == dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
                                         else dt.date.fromisoformat(str(m["date"])[:10]).strftime("%b %-d"))
            d.text((x1, y1 + 50), end, font=F("m", 30), fill=_MUTED, anchor="rs")
        s = _layer(axes)
        s.kind, s.t0 = "none", 0.0
        sc.sprites.insert(0, s)
        lo, hi = min(ps), max(ps)
        pad = (hi - lo) * 0.12 or 1
        lo, hi = lo - pad, hi + pad
        cw, ch = x1 - x0, y1 - y0
        xy = [(cw * i / (len(ps) - 1), ch - ch * (p - lo) / (hi - lo)) for i, p in enumerate(ps)]
        T0, T1 = 0.45, 2.75                       # line draws in between these scene times
        price_f, stamp_f, stamp_s = F("b", 40), F("b", 92), F("b", 30)
        # the stamp: today's move, pre-drawn, popped onto the chart once the line lands
        st = Image.new("RGBA", (440, 210), (0, 0, 0, 0))
        sd = ImageDraw.Draw(st)
        sd.rounded_rectangle([6, 6, 434, 204], 22, fill=(_UP_BG if up else _DOWN_BG) + (240,), outline=col + (255,), width=7)
        sd.text((220, 62), f"{m['symbol']} " + ("TODAY" if when_label(m) == "today" else
                                                     dt.date.fromisoformat(str(m["date"])[:10]).strftime("%b %-d").upper()), font=stamp_s, fill=_INK + (255,), anchor="mm")
        sd.text((220, 138), _pct(m["change_pct"]), font=stamp_f, fill=col + (255,), anchor="mm")
        stamp = st.rotate(-6, expand=True, resample=Image.BICUBIC)
        # put the stamp in the emptier half of the chart
        stamp_x, stamp_y = _clear_spot(xy, (x0, y0), (cw, ch), stamp.size)

        def draw(frame, lt, alpha):
            p = ease_in_out((lt - T0) / (T1 - T0))
            if p <= 0:
                return
            n = p * (len(xy) - 1)
            k = int(n)
            line = xy[:k + 1]
            if k < len(xy) - 1:
                fr = n - k
                line = line + [(xy[k][0] + (xy[k + 1][0] - xy[k][0]) * fr, xy[k][1] + (xy[k + 1][1] - xy[k][1]) * fr)]
            lay = Image.new("RGBA", (cw + 80, ch + 80), (0, 0, 0, 0))
            ld = ImageDraw.Draw(lay)
            off = [(a + 40, b + 40) for a, b in line]
            if len(off) >= 2:
                ld.polygon(off + [(off[-1][0], ch + 40), (40, ch + 40)], fill=col + (46,))
                ld.line(off, fill=col + (255,), width=8, joint="curve")
            hx, hy = off[-1]
            r = 11
            if p >= 1:                             # landed: today's dot pulses once
                r = 16
            ld.ellipse([hx - r, hy - r, hx + r, hy + r], fill=col + (255,), outline=WHITE + (255,), width=4)
            _paste(frame, lay, (x0 - 40, y0 - 40), alpha)
            if p >= 1 and lt - T1 < 0.5:           # today's dot pulses once (own layer, so it can't cut the fill)
                q = ease_out((lt - T1) / 0.5)
                ring = 12 + 40 * q
                rl = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
                ImageDraw.Draw(rl).ellipse([60 - ring, 60 - ring, 60 + ring, 60 + ring], outline=col + (255,), width=5)
                _paste(frame, rl, (x0 - 40 + hx - 60, y0 - 40 + hy - 60), alpha * (1 - q))
            if p >= 1:
                q = ease_out((lt - T1) / 0.35)
                tl = Image.new("RGBA", (360, 70), (0, 0, 0, 0))
                ImageDraw.Draw(tl).text((350, 35), f"{ps[-1]:.2f}%" if m.get("_unit") == "%" else f"${ps[-1]:,.2f}",
                                        font=price_f, fill=WHITE + (255,), anchor="rm")
                ty = y0 + xy[-1][1] + (-60 if up else 30)
                _paste(frame, tl, (int(x0 + xy[-1][0] - 390), int(min(max(ty, y0 - 30), y1 - 40))), alpha * q)
                qs = ease_out((lt - T1 - 0.25) / 0.4)
                if qs > 0 and not m.get("_no_stamp"):
                    sc_ = 1.5 - 0.5 * qs
                    im2 = stamp.resize((int(stamp.width * sc_), int(stamp.height * sc_)), Image.BILINEAR)
                    _paste(frame, im2, (stamp_x - (im2.width - stamp.width) // 2,
                                        stamp_y - (im2.height - stamp.height) // 2), alpha * min(1, qs * 1.6))
        sc.draw = draw
    return sc


def _clear_spot(xy, origin, size, box):
    """Top-left corner (frame coords) for a box of size `box` inside the chart that covers the least of the line."""
    cw, ch = size
    bw, bh = box
    pts = []
    for (ax, ay), (bx, by) in zip(xy, xy[1:]):      # sample along each segment, so long steep lines count too
        n = max(1, int(abs(bx - ax) + abs(by - ay)) // 12)
        pts += [(ax + (bx - ax) * k / n, ay + (by - ay) * k / n) for k in range(n)]
    best = None
    for x in range(10, max(11, cw - bw - 10), 24):
        for y in range(0, max(1, ch - bh), 24):
            hit = sum(1 for px, py in pts if x - 24 <= px <= x + bw + 24 and y - 24 <= py <= y + bh + 24)
            score = (hit, abs(x + bw / 2 - cw * .45) + abs(y + bh / 2 - ch / 2) * .5)
            if best is None or score < best[0]:
                best = (score, x, y)
    return origin[0] + best[1], origin[1] + best[2]


def scene_why(m: dict, accent) -> Scene:
    sc = Scene("why", 6, 10)
    r = m["reason"]
    sc.sprites.append(_layer(lambda d, im: _sticker(d, SAFE[0], 440, "In the news", size=34, fill=accent)))
    sc.sprites[-1].kind = "left"
    state = {}

    def head(d, im):
        f, lines = _fit_lines(d, r["title"], "s", (84, 76, 68, 62), SAFE[2] - SAFE[0], 6)
        y = 540 + f.size
        for line in lines:
            d.text((SAFE[0], y), line, font=f, fill=WHITE, anchor="ls")
            y += int(f.size * 1.14)
        state["y"] = y
    s = _layer(head)
    s.t0 = 0.12
    sc.sprites.append(s)
    y = state["y"] + 30
    src = _sources(r)
    if src and y + 90 + 40 + 76 > min(SAFE[3], CONTENT_Y1):   # no room for both lines: the source joins the note
        src, note_src = [], "Reported by " + ", ".join(_sources(r)[:2]) + ". "
    else:
        note_src = ""
    if src:
        def source(d, im):
            d.text((SAFE[0], y + 40), "Reported by " + ", ".join(src[:2]), font=F("b", 38), fill=_MUTED, anchor="ls")
        s = _layer(source)
        s.t0 = 0.5
        sc.sprites.append(s)
        y += 90

    def note(d, im):
        t = note_src + "Context, not proof of the cause."
        f = F("m", 34 if not note_src else 28)
        w = d.textlength(t, font=f)
        top = min(y + 40, SAFE[3] - 90, CONTENT_Y1 - 90)
        d.rounded_rectangle([SAFE[0], top, SAFE[0] + w + 60, top + 76], 38, fill=PANEL, outline=LINE, width=2)
        d.text((SAFE[0] + 30, top + 38), t, font=f, fill=_INK, anchor="lm")
    s = _layer(note)
    s.t0 = 0.85
    sc.sprites.append(s)
    return sc


def _detail(r: dict) -> str:
    """The checked sentence that says what actually happened (hot topic text, else the first outlet's blurb)."""
    t = (r.get("text") or "").strip()
    if not t:
        t = next((l.get("blurb", "").strip() for l in r.get("links") or [] if l.get("blurb")), "")
    t = t.split(". ")[0].rstrip(".") if len(t) > 230 else t.rstrip(".")
    return t if len(t) >= 25 else ""


def _when_spoken(iso: str) -> str:
    import datetime as dt
    d = dt.date.fromisoformat(iso)
    return f"{d.strftime('%B')} {d.day}"


def scene_matters(m: dict, accent) -> Scene | None:
    """'Why it matters' (the checked explainer) + 'What to watch' (next earnings date) when we have them."""
    r = m.get("reason") or {}
    why, nxt = (r.get("why") or "").strip(), m.get("_watch") or m.get("next_earnings")
    if not why and not nxt:
        return None
    sc = Scene("matters", 0, 4)
    state = {"y": 440}
    if why:
        sc.sprites.append(_layer(lambda d, im: _sticker(d, SAFE[0], 440, m.get("_matters_label") or "Why it matters", size=34, fill=accent)))
        sc.sprites[-1].kind = "left"

        def body(d, im):
            f, lines = _fit_lines(d, why, "s", (72, 66, 60, 54), SAFE[2] - SAFE[0], 6)
            y = 540 + f.size
            for line in lines:
                d.text((SAFE[0], y), line, font=f, fill=WHITE, anchor="ls")
                y += int(f.size * 1.16)
            state["y"] = y
        s = _layer(body)
        s.t0 = 0.12
        sc.sprites.append(s)
    if nxt:
        def watch(d, im):
            top = min(state["y"] + 50, SAFE[3] - 170, CONTENT_Y1 - 170)
            d.rounded_rectangle([SAFE[0], top, SAFE[2], top + 150], 28, fill=PANEL, outline=LINE, width=2)
            d.text((SAFE[0] + 36, top + 52), "WHAT TO WATCH", font=F("b", 28), fill=_MUTED, anchor="ls")
            d.text((SAFE[0] + 36, top + 112), m["_watch"] if m.get("_watch") else f"Next earnings: ~{_when_spoken(nxt)}", font=F("b", 46), fill=_INK, anchor="ls")
        s = _layer(watch)
        s.kind, s.t0 = "up", 0.6 if why else 0.1
        sc.sprites.append(s)
    return sc


def _biggest_in_3m(m: dict) -> bool:
    ps, _ = _series(m)
    if len(ps) < 40:
        return False
    rets = [abs(b / a - 1) * 100 for a, b in zip(ps[:-2], ps[1:-1]) if a]
    return bool(rets) and abs(m["change_pct"]) > max(rets)


def scene_term(m: dict, lesson: dict | None) -> Scene:
    sc = Scene("term", 10, 13)
    sc.sprites.append(_layer(lambda d, im: _sticker(d, SAFE[0], 440, "Learn the term", size=34, fill=_ACCENT)))
    sc.sprites[-1].kind = "left"
    t = _term(lesson, m) if lesson else None
    state = {"y": 520}
    if t:
        def term(d, im):
            f, lines = _fit_lines(d, t["term"], "s", (124, 108, 92, 80), SAFE[2] - SAFE[0], 2)
            y = 520 + f.size
            for line in lines:
                d.text((SAFE[0], y), line, font=f, fill=_ACCENT, anchor="ls")
                y += int(f.size * 1.08)
            state["y"] = y
        s = _layer(term)
        s.kind, s.t0 = "zoom", 0.1
        sc.sprites.append(s)

        def defin(d, im):
            f = F("m", 50)
            lines = _wrap(d, t["definition"], f, SAFE[2] - SAFE[0] - 50, 5)
            top = state["y"] - 10
            d.rectangle([SAFE[0], top, SAFE[0] + 8, top + len(lines) * 66 + 10], fill=_ACCENT)
            yy = top + 52
            for line in lines:
                d.text((SAFE[0] + 40, yy), line, font=f, fill=_INK, anchor="ls")
                yy += 66
            state["y"] = yy
        s = _layer(defin)
        s.t0 = 0.45
        sc.sprites.append(s)
    if lesson:
        def from_lesson(d, im):
            y = state["y"] + 90
            d.text((SAFE[0], y), f"LESSON {lesson['n']}", font=F("b", 28), fill=_MUTED, anchor="ls")
            for i, line in enumerate(_wrap(d, lesson["title"], F("s", 52), SAFE[2] - SAFE[0], 2)):
                d.text((SAFE[0], y + 70 + i * 62), line, font=F("s", 52), fill=WHITE, anchor="ls")
        s = _layer(from_lesson)
        s.t0 = 0.8
        sc.sprites.append(s)
    return sc


def scene_end() -> Scene:
    sc = Scene("end", 13, 15)
    cx = (SAFE[0] + SAFE[2]) // 2

    def logo(d, im):
        x, y, s = cx - 80, 640, 160
        d.rounded_rectangle([x, y, x + s, y + s], 40, fill=(31, 111, 92))
        d.line([(x + 40, y + 108), (x + 72, y + 76), (x + 96, y + 100), (x + 124, y + 56)], fill=WHITE, width=18, joint="curve")
    s = _layer(logo)
    s.kind = "pop"
    sc.sprites.append(s)
    s = _layer(lambda d, im: d.text((cx, 960), "Stocksplain", font=F("s", 120), fill=WHITE, anchor="ms"))
    s.t0 = 0.15
    sc.sprites.append(s)

    def tag(d, im):
        f = F("b", 36)
        w = d.textlength(TAGLINE.upper(), font=f) + 36 * 1.2
        _sticker(d, cx - w / 2, 1050, TAGLINE, size=36)
    s = _layer(tag)
    s.t0 = 0.3
    sc.sprites.append(s)
    s = _layer(lambda d, im: d.text((cx, 1250), "stocksplain.app", font=F("b", 64), fill=_INK, anchor="ms"))
    s.t0 = 0.45
    sc.sprites.append(s)
    s = _layer(lambda d, im: d.text((cx, 1330), "Follow for tomorrow's biggest move", font=F("m", 36), fill=_MUTED, anchor="ms"))
    s.t0 = 0.6
    sc.sprites.append(s)
    return sc


# ---------- compositing ----------

def _paste(frame, img, xy, alpha: float = 1.0):
    if alpha <= 0.004:
        return
    mask = img.getchannel("A")
    if alpha < 0.996:
        mask = mask.point(lambda v, a=alpha: int(v * a))
    frame.paste(img.convert("RGB") if img.mode != "RGB" else img, (int(xy[0]), int(xy[1])), mask)


def _place(frame, s: Sprite, lt: float, out: float):
    from PIL import Image
    a = ease_out((lt - s.t0) / s.dur) if s.kind != "none" else 1.0
    alpha = a * out
    if alpha <= 0.004:
        return
    x, y = s.box[0], s.box[1]
    img = s.img
    if s.kind == "up":
        y += (1 - a) * 70
    elif s.kind == "left":
        x -= (1 - a) * 90
    elif s.kind in ("zoom", "pop") and a < 0.999:
        k = (1.18 - 0.18 * a) if s.kind == "zoom" else (0.6 + 0.4 * a + 0.12 * math.sin(a * math.pi))
        img = s.img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))), Image.BILINEAR)
        x -= (img.width - s.img.width) / 2
        y -= (img.height - s.img.height) / 2
    _paste(frame, img, (x, y), alpha)


def background(m: dict, th: dict, seed: str):
    """Dark green-to-black wash (the app's), a vignette, and the theme art through the retro print filter, faded."""
    import numpy as np
    from PIL import Image
    t = np.linspace(0, 1, H)[:, None]
    base = np.stack([15 + 2 * t, 42 - 25 * t, 35 - 19 * t], axis=-1) * np.ones((1, W, 1))
    yy, xx = np.mgrid[0:H, 0:W]
    v = ((xx - W / 2) / (W * .75)) ** 2 + ((yy - H / 2) / (H * .7)) ** 2
    base *= (1 - 0.45 * np.clip(v, 0, 1))[..., None]
    bg = Image.fromarray(base.astype("uint8"))
    art = None
    try:
        from digest import themes
        src = themes.art(th, seed)
        if src is not None:
            art = themes.retro(src, th["accent"], (W, 1100), seed)
    except Exception:
        art = None
    return bg, art


def build_scenes(m: dict, label: str, when: str) -> tuple[list[Scene], Sprite]:
    from digest import themes
    th = themes.theme_for(m)
    lessons = {}
    try:
        lessons = _lessons()
    except Exception:
        pass
    lesson = lessons.get(m.get("lesson") or "l09") or lessons.get("l09")
    return [scene_hook(m, when, label), scene_chart(m), scene_why(m, th["accent"]), scene_term(m, lesson),
            scene_end()], _header(label)


def safe_violations(scenes: list[Scene], header: Sprite) -> list[str]:
    """Names of sprites whose final position leaves the safe area (tested)."""
    bad = []
    for sc in scenes:
        for i, s in enumerate(sc.sprites + ([header] if sc.name != "end" else [])):
            x0, y0, x1, y1 = s.box
            if x0 < SAFE[0] - 2 or y0 < SAFE[1] or x1 > SAFE[2] + 2 or y1 > SAFE[3]:
                bad.append(f"{sc.name}[{i}] {s.box}")
    return bad


# ---------- captions (most people watch muted: every spoken word is on screen, current word highlighted) ----------
CONTENT_Y1 = 9999    # lowest y scene content may reach; render_story lowers it while the host sits bottom-left
WHISPER = "mlx-community/whisper-small-mlx"   # word timestamps for captions (Mac only; elsewhere: estimated)
CAP_Y = 1420          # lower third: fills the empty bottom of the frame, above the platforms' caption/buttons zone
CAP_WORDS = 4


def caption_text(line: str) -> str:
    """Spoken script back to readable text for the screen."""
    return line.replace("S and P", "S&P").replace("stocksplain dot app", "stocksplain.app").replace(" percent", "%")


def _tok(w: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]", "", w.lower())


def word_times(audio: Path, words: list[str]) -> list[tuple[float, float]] | None:
    """When each script word is spoken, from Whisper word timestamps (local mlx-whisper). Script words are matched
    to transcript words by text (difflib), so "25%" vs "25" + "%" or a misheard name doesn't shift the rest;
    unmatched words get times interpolated between their matched neighbours. None without Whisper (callers estimate)."""
    import difflib
    try:
        import mlx_whisper
        r = mlx_whisper.transcribe(str(audio), path_or_hf_repo=WHISPER, word_timestamps=True,
                                   condition_on_previous_text=False)   # else it can stop early on long takes
    except Exception:
        return None
    ws = [(w["start"], w["end"], _tok(w["word"])) for seg in r.get("segments", []) for w in seg.get("words", [])]
    ws = [w for w in ws if w[2]]
    if not ws or not words:
        return None
    st = [_tok(w) for w in words]
    got: list = [None] * len(words)
    for a, b, size in difflib.SequenceMatcher(None, st, [w[2] for w in ws], autojunk=False).get_matching_blocks():
        for k in range(size):
            got[a + k] = (ws[b + k][0], ws[b + k][1])
    known = [i for i, g in enumerate(got) if g]
    if not known:
        return None
    for i, g in enumerate(got):            # fill gaps: between the previous word's end and the next word's start
        if g:
            continue
        lo = max((j for j in known if j < i), default=None)
        hi = min((j for j in known if j > i), default=None)
        t0 = got[lo][1] if lo is not None else ws[0][0]
        t1 = got[hi][0] if hi is not None else ws[-1][1]
        a_, b_ = (lo if lo is not None else -1), (hi if hi is not None else len(words))
        f0, f1 = (i - a_) / (b_ - a_), (i - a_ + 1) / (b_ - a_)
        got[i] = (t0 + (t1 - t0) * f0, t0 + (t1 - t0) * f1)
    return got


def split_recording(audio: Path, lines: list[str], tmp: Path, tempo: float = 1.0) -> list[tuple[Path, float]]:
    """One recorded take of the whole script (e.g. ElevenLabs) → one clip per script line, like _voice() returns.
    Lines are found by matching the script's words to Whisper's transcript; each clip runs from the line's first
    word to its last (+ a short tail), so the dead air between lines is dropped (the scene beat adds it back)."""
    import difflib
    import mlx_whisper
    r = mlx_whisper.transcribe(str(audio), path_or_hf_repo=WHISPER, word_timestamps=True,
                                   condition_on_previous_text=False)   # else it can stop early on long takes
    ws = [(w["start"], w["end"], _tok(w["word"])) for seg in r.get("segments", []) for w in seg.get("words", [])]
    ws = [w for w in ws if w[2]]
    script = [(i, _tok(w)) for i, line in enumerate(lines) for w in caption_text(line).split() if _tok(w)]
    hit: dict[int, list[int]] = {}
    sm = difflib.SequenceMatcher(None, [t for _, t in script], [w[2] for w in ws], autojunk=False)
    for a, b, size in sm.get_matching_blocks():
        for k in range(size):
            hit.setdefault(script[a + k][0], []).append(b + k)
    out, total = [], (ws[-1][1] if ws else 0)
    for i in range(len(lines)):
        if not hit.get(i):
            raise ValueError(f"line {i + 1} not found in the recording: {lines[i][:60]!r}")
        t0 = max(0.0, ws[min(hit[i])][0] - 0.06)
        nxt = min((ws[min(hit[j])][0] for j in range(i + 1, len(lines)) if hit.get(j)), default=total + 0.5)
        t1 = min(ws[max(hit[i])][1] + 0.18, nxt - 0.02)
        p = tmp / f"rec{i}.wav"
        af = f"atempo={tempo}," if tempo != 1.0 else ""
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}", "-i", str(audio),
                        "-af", f"{af}afade=t=in:d=0.02,afade=t=out:st={max(0, (t1 - t0) / tempo - 0.05):.3f}:d=0.05",
                        "-ac", "1", "-ar", "24000", str(p)], check=True)
        out.append((p, (t1 - t0) / tempo))
    return out


def caption_chunks(lines: list, words_per: int | None = None) -> list[dict]:
    """[(start, seconds, line[, audio])] → caption chunks with per-word times.
    With the line's audio, times come from Whisper (in sync with the voice); otherwise proportional to word length."""
    out = []
    for item in lines:
        start, dur, line = item[:3]
        audio = item[3] if len(item) > 3 else None
        words = caption_text(line).split()
        if not words or dur <= 0:
            continue
        wt = word_times(audio, words) if audio else None
        if wt:
            times = [(start + a, start + max(b, a + 0.08), w) for (a, b), w in zip(wt, words)]
        else:
            weights = [len(w) + 2 for w in words]
            tot, t, times = sum(weights), start, []
            for w, x in zip(words, weights):
                times.append((t, t + dur * x / tot, w))
                t += dur * x / tot
        k = words_per or CAP_WORDS
        for i in range(0, len(times), k):
            part = times[i:i + k]
            out.append({"t0": part[0][0], "t1": part[-1][1], "words": part})
    if out:
        out[0]["t0"] = 0.0      # words on screen from the very first frame
    return out


def draw_caption(f, chunks: list[dict], tb: float, cx: int | None = None):
    from PIL import ImageDraw
    c = next((c for c in chunks if c["t0"] <= tb < c["t1"] + 0.15), None)
    if not c:
        return
    d = ImageDraw.Draw(f)
    font = F("b", 66 if cx is None else 58)
    span = SAFE[2] - SAFE[0] - 40 if cx is None else 2 * (SAFE[2] - cx) - 20
    cx = W / 2 if cx is None else cx
    words = [w for _, _, w in c["words"]]
    space = d.textlength(" ", font=font)
    widths = [d.textlength(w, font=font) for w in words]
    total = sum(widths) + space * (len(words) - 1)
    lines = [list(range(len(words)))]
    if total > span and len(words) > 1:      # wrap long chunks onto two lines, split where both halves fit best
        cut = min(range(1, len(words)), key=lambda k: max(sum(widths[:k]) + space * (k - 1),
                                                          sum(widths[k:]) + space * (len(words) - k - 1)))
        lines = [list(range(cut)), list(range(cut, len(words)))]
        widest = max(sum(widths[i] for i in l) + space * (len(l) - 1) for l in lines)
        if widest > span:                    # a long name ("Freeport-McMoRan,"): shrink this chunk to fit
            font = F("b", max(40, int(font.size * span / widest)))
            space = d.textlength(" ", font=font)
            widths = [d.textlength(w, font=font) for w in words]
    for li, idx in enumerate(lines):
        lw = sum(widths[i] for i in idx) + space * (len(idx) - 1)
        x, y = cx - lw / 2, CAP_Y - (len(lines) - 1) * 42 + li * 84
        for i in idx:
            t0, t1, w = c["words"][i]
            on = t0 <= tb < t1
            if on:
                d.rounded_rectangle([x - 10, y - 6, x + widths[i] + 10, y + 78], 14, fill=_ACCENT)
            d.text((x + 3, y + 4), w, font=font, fill=(0, 0, 0, 140) if not on else _ACCENT)   # soft shadow
            d.text((x, y), w, font=font, fill=(12, 28, 22) if on else WHITE)
            x += widths[i] + space


class Renderer:
    def __init__(self, m: dict, label: str, when: str, seed: str):
        import numpy as np
        from digest import themes
        self.m = m
        self.scenes, self.header = build_scenes(m, label, when)
        self.bg, self.art = background(m, themes.theme_for(m), seed)
        if self.art is not None:   # faded into the wash: a texture, not a photo
            from PIL import Image
            grad = Image.linear_gradient("L").resize((W, 1100)).point(lambda v: int(min(255, (255 - v) * 0.42)))
            self.art_mask = grad
        rng = np.random.default_rng(7)
        self.grain = [rng.normal(0, 4.0, (H // 2, W // 2, 1)).astype(np.int16).repeat(2, 0).repeat(2, 1) for _ in range(6)]

    def frame(self, tb: float, i: int = 0, grain: bool = True):
        """The frame at base time tb as an RGB PIL image."""
        import numpy as np
        from PIL import Image
        f = self.bg.copy()
        if self.art is not None and tb < 2.4:   # art drifts slowly behind the hook, then fades
            a = 1 - ease_out((tb - 1.75) / 0.5)
            dy = int(60 * tb / 2)
            crop = self.art.crop((0, dy, W, 1100))
            m = self.art_mask.crop((0, 0, W, 1100 - dy))
            if a < 1:
                m = m.point(lambda v, a=a: int(v * a))
            f.paste(crop, (0, 0), m)
        sc = next((s for s in self.scenes if s.start <= tb < s.end), self.scenes[-1])
        lt = tb - sc.start
        out = 1.0 if sc is self.scenes[-1] else 1 - ease_out((tb - (sc.end - FADE_OUT)) / FADE_OUT)
        if sc.name != "end":
            _place(f, self.header, lt, 1.0)
        for s in sc.sprites:
            _place(f, s, lt, out)
        if sc.draw:
            sc.draw(f, lt, out)
        host = getattr(self, "host", None)
        if host and (sc.name != "end" or getattr(self, "host_end", False)):
            hf = host.at(i)
            if hf is not None:      # on the end card the host waves from the centre, under the logo and tagline
                f.paste(hf, HOST_XY if sc.name != "end" else ((W - hf.width) // 2, 1380), hf)
        if getattr(self, "captions", None) and sc.name != "end":
            draw_caption(f, self.captions, tb, CAP_X if host else None)
        # progress line along the top of the safe area
        from PIL import ImageDraw
        d = ImageDraw.Draw(f)
        x1 = SAFE[0] + (SAFE[2] - SAFE[0]) * min(1, tb / getattr(self, 'total', BASE))
        d.rounded_rectangle([SAFE[0], 254, SAFE[2], 264], 5, fill=(36, 52, 46))
        d.rounded_rectangle([SAFE[0], 254, max(SAFE[0] + 10, x1), 264], 5, fill=_ACCENT)
        if not grain:
            return f
        arr = np.asarray(f, dtype=np.int16) + self.grain[(i // 3) % len(self.grain)]
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def render(m: dict, label: str, out: Path, duration: float = BASE, fps: int = 30, music: Path | None = None,
           when: str | None = None, cover: Path | None = None) -> Path:
    """Render the clip to out (mp4). Returns out. Raises on ffmpeg failure."""
    when = when or when_label(m)
    r = Renderer(m, label, when, f"{m.get('date')}-{m['symbol']}")
    n = max(1, round(duration * fps))
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-"]
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "160k",
                "-af", f"afade=t=in:d=0.3,afade=t=out:st={max(0, duration - 1.2):.2f}:d=1.2", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-t", f"{duration:.3f}", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(n):
            tb = (i / fps) * BASE / duration
            p.stdin.write(r.frame(tb, i).tobytes())
    finally:
        p.stdin.close()
        rc = p.wait()
    if rc:
        raise RuntimeError(f"ffmpeg exited {rc}")
    if cover:
        cover.parent.mkdir(parents=True, exist_ok=True)
        r.frame(1.6, 0).save(cover, "JPEG", quality=90, optimize=True, progressive=True)
    return out


# ---------- the mascot host (optional) ----------

# the Frenchie's voice: Kokoro blend, a touch faster, pitched down + warmed (mascots/voices/VOICES.txt, option 01)
HOST_VOICE = {"voice": "am_fenrir,am_fenrir,am_onyx", "speed": 1.18,
              "fx": "rubberband=pitch=0.94,bass=g=3:f=160,equalizer=f=3000:t=q:w=1:g=2,"
                    "acompressor=threshold=-18dB:ratio=3:attack=8:release=120:makeup=2"}
# the fox (owner's pick, Dec 29): the same voice family, lighter and slyer (mascots/voices option 02)
FOX_VOICE = {"voice": "am_fenrir,am_puck", "speed": 1.18,
             "fx": "rubberband=pitch=0.97,bass=g=2:f=180,equalizer=f=3200:t=q:w=1:g=2,"
                   "acompressor=threshold=-18dB:ratio=2.5:attack=10:release=150:makeup=2"}
HOST_SIZE, HOST_XY = 420, (20, 1165)          # bottom-left: under the content, above the platforms' caption zone
CAP_X = (HOST_XY[0] + int(HOST_SIZE * 0.8) + SAFE[2]) // 2   # captions centre between the host and the safe edge


def _host_frames(host, lead, pairs, vo, lead_in, total, fps, tmp, _unused=None):
    """Pre-rendered list of RGBA host frames (one per video frame), lip-synced per line."""
    from digest import mascot
    if host.get("kind") == "fox":
        from digest import fox as anim
    else:
        anim = mascot
    mood = host.get("mood") or ("up" if lead["change_pct"] >= 0 else "down")
    cues, poses = [], []
    for (sc, line), (p, _) in zip(pairs, vo):
        t0 = sc.start + lead_in
        cues += [(t0 + t, v) for t, v in mascot.lipsync(p, line)]
        cues.append((t0 + _ + 0.02, "X"))
        poses.append((sc.start, (host.get("poses") or {}).get(sc.name, "idle")))
    cues.sort()
    # one speech track for the head bob: every line placed at its start
    wav = tmp / "host.wav"
    ins, parts = [], []
    for i, ((sc, _), (p, _)) in enumerate(zip(pairs, vo)):
        ms = int((sc.start + lead_in) * 1000)
        ins += ["-i", str(p)]
        parts.append(f"[{i}:a]adelay={ms}|{ms}[h{i}]")
    fc = ";".join(parts) + ";" + "".join(f"[h{i}]" for i in range(len(vo))) + f"amix=inputs={len(vo)}:normalize=0,apad"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *ins, "-filter_complex", fc, "-t", f"{total:.3f}",
                    "-ac", "1", "-ar", "16000", str(wav)], check=True)
    return _HostTrack(anim.frames(wav, mood, duration=total, fps=fps, poses=poses, size=HOST_SIZE, cues=cues))


class _HostTrack:
    """Frames are made on demand in order (a 40 s clip held in memory would be ~1 GB); repeats hold the last one."""
    def __init__(self, gen):
        self.gen, self.i, self.last = gen, -1, None

    def at(self, i):
        while self.i < i:
            nxt = next(self.gen, None)
            if nxt is None:
                break
            self.last, self.i = nxt, self.i + 1
        return self.last


# ---------- story mode: voiced, 1–3 moves, length follows the content ----------

MUSIC_DIR = Path(__file__).resolve().parent.parent / "assets" / "music"
# track → genre feel; picked by the lead story's theme so a chip selloff and a burger stock don't sound the same
MUSIC_FOR = {"chips": "future-tech", "ai": "future-tech", "energy": "noir-breakbeat", "banks": "noir-breakbeat",
             "policy": "noir-breakbeat", "crypto": "trap-short", "consumer": "funk", "cars": "synthwave",
             "health": "synthwave", "industry": "trap-short"}


def _say_pct(x: float) -> str:
    return f"{abs(x):.1f}".rstrip("0").rstrip(".") + " percent"


def _3m(m: dict) -> float | None:
    ps, _ = _series(m)
    return (ps[-1] / ps[0] - 1) * 100 if len(ps) >= 40 and ps[0] else None


def story_moves(moves: list[dict], cap: int = 3) -> list[dict]:
    """Lead (the carousel's pick) + up to 2 more strong, distinct stories of ≥2%. Fewer good stories = shorter clip."""
    lead = pick(moves)
    if not lead:
        return []
    out, titles = [lead], {lead["reason"]["title"]}
    for m in moves:
        r = m.get("reason") or {}
        if len(out) >= cap or m is lead or not r.get("strong") or abs(m["change_pct"]) < 2 or r.get("title") in titles:
            continue
        out.append(m)
        titles.add(r["title"])
    return out


def story(moves: list[dict], label: str, when: str, ordered: bool = False) -> tuple[list[tuple[Scene, str]], Sprite]:
    """(scene, voice line) pairs. Every spoken number and headline comes from the data."""
    from digest import themes
    lessons = {}
    try:
        lessons = _lessons()
    except Exception:
        pass
    sm = moves if ordered else story_moves(moves, cap=3)
    lead = sm[0]
    up = lead["change_pct"] >= 0
    vs = lead.get("vs_market")
    hook = (f"{lead['name']} just {'jumped' if up else 'dropped'} {_say_pct(lead['change_pct'])}." if when == "today" else
            f"{lead['name']} {'jumped' if up else 'dropped'} {_say_pct(lead['change_pct'])} {when}.") + " Here's the news around it."
    brief = len(sm) == 1           # the short cut: fewer spoken extras (they stay on screen)
    if vs is not None and abs(vs) >= 2 and not brief:
        hook += f" That's {abs(vs):.0f} points {'better' if vs > 0 else 'worse'} than the S and P 500."
    pairs = [(scene_hook(lead, when, label), hook)]
    for i, m in enumerate(sm):
        th = themes.theme_for(m)
        chg = _3m(m)
        if i == 0:
            big = _biggest_in_3m(m)
            if chg is None:
                line = "Here's the recent trend."
            elif big and (chg >= 0) != up:
                line = f"Its biggest one-day move in three months, and it {'comes after' if not up else 'cuts into'} a run: {'down' if chg < 0 else 'up'} {_say_pct(chg)} over that stretch."
            elif big:
                line = f"Its biggest one-day move in three months. Zoom out, and it's {'up' if chg >= 0 else 'down'} {_say_pct(chg)} over that stretch."
            else:
                line = (f"{'Still' if (chg >= 0) != up else 'Now'} {'up' if chg >= 0 else 'down'} {_say_pct(chg)} over three months."
                        if brief else f"Zoom out: over three months it's {'up' if chg >= 0 else 'down'} {_say_pct(chg)}.")
        else:
            line = f"{'Also moving' if i == 1 else 'And'}: {m['name']}, {'up' if m['change_pct'] >= 0 else 'down'} {_say_pct(m['change_pct'])}."
            if chg is not None:
                line += f" Over three months, {'up' if chg >= 0 else 'down'} {_say_pct(chg)}."
        pairs.append((scene_chart(m), line))
        det = _detail(m["reason"])
        news = (f"{det}." if i == 0 and det else f"In the news: {m['reason']['title'].rstrip('.')}.")
        if i == 0 and not brief:     # the short shows it on screen (scene_why) instead of saying it
            news += " That's context, not proof of the cause."
        pairs.append((scene_why(m, th["accent"]), news))
        if i == 0:
            mt = scene_matters(m, th["accent"])
            if mt:
                why = (m["reason"].get("why") or "").strip().rstrip(".")
                vo = f"Why it matters: {why[0].lower() + why[1:]}." if why else ""
                if m.get("next_earnings"):
                    vo += f" What to watch: {lead['name']}'s next earnings, expected around {_when_spoken(m['next_earnings'])}."
                pairs.append((mt, vo.strip()))
    lesson = lessons.get(lead.get("lesson") or "l09") or lessons.get("l09")
    t = _term(lesson, lead) if lesson else None
    term_line = (f"Today's term: {t['term']}." + ("" if brief else f" {t.get('definition') or t.get('def') or ''}").rstrip() if t
                 else f"Today's lesson: {lesson['title']}." if lesson else "")
    if term_line and lesson and not brief:
        term_line += f" It's in today's lesson: {lesson['title'].rstrip('.')}."
    if term_line and not brief and not lead.get("_no_term"):      # the short spends its time on the story; the term lives in the long cut
        pairs.append((scene_term(lead, lesson), term_line))
    pairs.append((scene_end(), "Follow for tomorrow's biggest move. The market, decoded." if brief else
                  "Follow for tomorrow's biggest move, or get it every morning by email at stocksplain dot app."))
    return pairs, _header(label)


def _voice(lines: list[str], tmp: Path, style: dict | None = None) -> list[tuple[Path, float]]:
    from digest import voice
    out = []
    for i, line in enumerate(lines):
        p = voice.speak(line, tmp / f"vo{i}.mp3", **(style or {}))
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                   capture_output=True, text=True).stdout or 0)
        out.append((p, dur))
    return out


LONG_MIN = 61.5     # seconds: TikTok rewards + YouTube watch time count videos of 1 min+
LONG_PAD_MAX = 12   # spread at most this much extra time across scenes (~1.5 s each); shorter days stay shorter


def render_story(moves: list[dict], label: str, out: Path, music: str | None = "auto", fps: int = 30,
                 when: str | None = None, cover: Path | None = None, short: bool = False,
                 voice: list[str] | None = None, ordered: bool = False, host: dict | None = None,
                 recording: Path | None = None, tempo: float = 1.0) -> dict:
    """Voiced clip; each scene lasts as long as its line (+ a beat). short=True: lead story only (~20 s).
    Music (assets/music, git-ignored) sits ~26 dB under the voice and ducks while it speaks.
    host: the mascot presents (digest/mascot.py), e.g. {"poses": {"chart": "point", "why": "shrug"}, "mood": "up"};
    it speaks in HOST_VOICE and sits bottom-left, lip-synced; captions move to its right."""
    import shutil
    import tempfile
    from digest import themes
    sm = moves if ordered else story_moves(moves, cap=1 if short else 4)
    if not sm:
        raise ValueError("no explained move")
    lead = sm[0]
    when = when or when_label(lead)
    global CONTENT_Y1
    CONTENT_Y1 = HOST_XY[1] if host else 9999
    try:
        pairs, header = story(sm, label, when, ordered)
    finally:
        CONTENT_Y1 = 9999
    if voice:                      # hand-written / AI-written lines, one per scene (same order as story() builds them)
        if len(voice) != len(pairs):
            raise ValueError(f"voice has {len(voice)} lines, the scenes need {len(pairs)}: {[sc.name for sc, _ in pairs]}")
        pairs = [(sc, v) for (sc, _), v in zip(pairs, voice)]
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        if recording:              # the owner's own take of the script (ElevenLabs), split per line
            vo = split_recording(Path(recording), [l for _, l in pairs], tmp, tempo)
        else:
            vo = _voice([l for _, l in pairs], tmp, (host.get("voice") or HOST_VOICE) if host else None)
        # every scene lasts its line + a beat, but never less than its animation needs: nothing gets cut mid-move
        MIN = {"hook": 2.4, "chart": 3.8, "why": 3.6, "matters": 3.6, "term": 2.8, "end": 2.6}
        t, PAD, LEAD = 0.0, 0.5, 0.25
        need = [max(MIN.get(sc.name, 3.0), LEAD + d + PAD) for (sc, _), (_, d) in zip(pairs, vo)]
        gap = LONG_MIN - (sum(need) + 1.4)
        if not short and 0 < gap <= LONG_PAD_MAX:
            # reach the 1-minute mark by giving every scene a little more room, never by freezing the end card
            need = [n + gap / len(need) for n in need]
        for (sc, _), n in zip(pairs, need):
            sc.start, sc.end = t, t + n
            t = sc.end
        total = t + 1.4            # the end card holds while the music fades: a finish, not a stop
        pairs[-1][0].end = total
        # voice track: each line placed at its scene start
        inputs, parts = [], []
        for i, ((sc, _), (p, _)) in enumerate(zip(pairs, vo)):
            inputs += ["-i", str(p)]
            ms = int((sc.start + LEAD) * 1000)
            parts.append(f"[{i}:a]adelay={ms}|{ms}[v{i}]")
        n = len(vo)
        fc = ";".join(parts) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0,apad[vo]"
        track = None
        if music:
            name = music if music != "auto" else MUSIC_FOR.get(themes.theme_for(lead).get("name", ""), "noir-breakbeat")
            cand = MUSIC_DIR / f"{name}.mp3"
            track = cand if cand.exists() else next(iter(sorted(MUSIC_DIR.glob("*.mp3"))), None)
        if track:
            inputs += ["-ss", "6", "-stream_loop", "-1", "-i", str(track)]
            # music: quiet bed (~-26 dB under the voice), ducked hard while the voice speaks; voice cleaned + evened out
            fc += (f";[{n}:a]volume=0.03,afade=t=in:d=0.6,afade=t=out:st={total - 2.6:.2f}:d=2.6[bg]"
                   f";[vo]highpass=f=90,acompressor=threshold=0.1:ratio=3:attack=5:release=120,volume=1.4,asplit[vo1][sc]"
                   f";[bg][sc]sidechaincompress=threshold=0.015:ratio=12:attack=10:release=350[duck]"
                   f";[vo1][duck]amix=inputs=2:normalize=0,volume=2.3,alimiter=limit=0.89[a]")   # fixed gain: no pumping music up in pauses
        else:
            fc += ";[vo]loudnorm=I=-14:TP=-1.5[a]"
        audio = tmp / "mix.m4a"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", fc, "-map", "[a]",
                        "-t", f"{total:.3f}", "-c:a", "aac", "-b:a", "160k", str(audio)], check=True)
        # video
        r = Renderer.__new__(Renderer)
        Renderer.__init__(r, lead, label, when, f"{lead.get('date')}-{lead['symbol']}")
        r.scenes, r.header = [sc for sc, _ in pairs], header
        r.grain = r.grain[:1]      # one still grain texture: a cycling pattern flickered every card border ~10x/s
        r.total = total
        r.captions = caption_chunks([(sc.start + LEAD, d, line, p) for (sc, line), (p, d) in zip(pairs, vo)],
                                    words_per=6 if host else None)   # host layout: two full lines, fewer flips
        if host:
            r.host = _host_frames(host, lead, pairs, vo, LEAD, total, fps, tmp)
            r.host_end = (host.get("poses") or {}).get("end") == "wave"
        silent = tmp / "v.mp4"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
               "-t", f"{total:.3f}", str(silent)]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        try:
            for i in range(max(1, round(total * fps))):
                p.stdin.write(r.frame(i / fps, i).tobytes())
        finally:
            p.stdin.close()
            if p.wait():
                raise RuntimeError("ffmpeg (video) failed")
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(audio), "-map", "0:v",
                        "-map", "1:a", "-c", "copy", "-movflags", "+faststart", "-shortest", str(out)], check=True)
        if cover:
            r.frame(pairs[0][0].start + 1.6, 0).save(cover, "JPEG", quality=90)
    return {"path": str(out), "seconds": round(total, 1), "stories": [m["symbol"] for m in sm],
            "music": track.stem if track else None, "script": [l for _, l in pairs]}
