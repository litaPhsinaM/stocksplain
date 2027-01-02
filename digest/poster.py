"""Posters: the cover image for every video (TikTok/Reels/Shorts), 1080×1920.

A cover has one job: make a scroller in the profile grid or search results tap. So it is louder than any video
frame: 3 short words of headline, one giant number, the fox's face, nothing else. Everything important sits in the
centre 3:4 band (y 240–1680), because Instagram and TikTok crop covers to 3:4 in the profile grid.

    poster(out, tag="Fed decision: Jan 27", title="Rates going UP again?", big="90%", tone="down",
           series=[...], mood="down", note="Comment YES or NO")
"""
from __future__ import annotations

from pathlib import Path

from digest.carousel import F
from digest.social import _ACCENT, _DOWN, _INK, _UP, _sticker

W, H = 1080, 1920
BAND = (240, 1680)          # 3:4 centre crop of a 9:16 frame
M = 70


def _fit(d, text, sizes, width, max_lines):
    for s in sizes:
        f = F("s", s)
        words, lines, cur = text.split(), [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if d.textlength(t, font=f) <= width:
                cur = t
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
        if len(lines) <= max_lines and all(d.textlength(l, font=f) <= width for l in lines):
            return f, lines
    return f, lines


def poster(out: Path, title: str, big: str, tag: str = "", tone: str = "up", series: list[float] | None = None,
           mood: str | None = None, note: str = "", tag_fill=None) -> Path:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    col = _UP if tone == "up" else _DOWN if tone == "down" else _ACCENT
    # background: the app's green-black wash + a soft glow of the story's colour behind the number
    t = np.linspace(0, 1, H)[:, None]
    base = np.stack([14 + 3 * t, 40 - 24 * t, 33 - 18 * t], axis=-1) * np.ones((1, W, 1))
    yy, xx = np.mgrid[0:H, 0:W]
    glow = np.exp(-(((xx - W / 2) / 520) ** 2 + ((yy - 1020) / 360) ** 2))[..., None]
    base = base * (1 - 0.25 * glow) + np.array(col)[None, None, :] * 0.22 * glow
    im = Image.fromarray(np.clip(base, 0, 255).astype("uint8")).convert("RGBA")
    d = ImageDraw.Draw(im)

    # brand row
    x, y = M, 300
    d.rounded_rectangle([x, y - 26, x + 52, y + 26], 13, fill=(31, 111, 92))
    d.line([(x + 13, y + 10), (x + 24, y - 1), (x + 32, y + 7), (x + 40, y - 9)], fill=(255, 255, 255), width=6, joint="curve")
    d.text((x + 68, y), "Stocksplain", font=F("b", 36), fill=_INK, anchor="lm")
    if tag:
        _sticker(d, M, 410, tag, size=40, fill=tag_fill or col)

    # headline: big serif, max 3 lines
    f, lines = _fit(d, title, (150, 136, 122, 110, 98), W - 2 * M, 3)
    ty = 480 + f.size
    for line in lines:
        d.text((M + 5, ty + 6), line, font=f, fill=(0, 0, 0, 150), anchor="ls")
        d.text((M, ty), line, font=f, fill=(255, 255, 255), anchor="ls")
        ty += int(f.size * 1.05)

    # the story's line, faded, behind the number
    top = ty + 20
    if series and len(series) >= 5:
        ps = series[-60:]
        lo, hi = min(ps), max(ps)
        x0, x1, y0, y1 = M, W - M, top + 40, top + 420
        pts = [(x0 + (x1 - x0) * i / (len(ps) - 1), y1 - (y1 - y0) * (p - lo) / ((hi - lo) or 1)) for i, p in enumerate(ps)]
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        ld.polygon(pts + [(x1, y1), (x0, y1)], fill=col + (38,))
        ld.line(pts, fill=col + (150,), width=9, joint="curve")
        im.alpha_composite(lay)

    # giant number with a hard shadow
    bf = next((F("b", z) for z in (340, 300, 260, 220, 180) if d.textlength(big, font=F("b", z)) <= W - 2 * M), F("b", 160))
    ny = top + 230
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((W // 2 + 12, ny + 14), big, font=bf, fill=(0, 0, 0, 170), anchor="mm")
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
    d = ImageDraw.Draw(im)
    d.text((W // 2, ny), big, font=bf, fill=col, anchor="mm", stroke_width=4, stroke_fill=(10, 24, 19))

    # the fox, bottom right, peeking into the band
    try:
        from digest import fox
        nb = ny + int(bf.size * 0.58)                 # bottom of the number: the fox sits under it, never over it
        size = max(380, min(560, BAND[1] + 90 - nb))
        fx = fox._compose("red" if (mood or tone) == "down" else "smile", "X", "", size)
        im.alpha_composite(fx, (W - fx.width + 30, max(nb - 10, BAND[1] - fx.height + 90)))
    except Exception:
        pass
    if note:                                  # a call to action pill, bottom left (e.g. "Comment YES or NO")
        nf = F("b", 44)
        w = d.textlength(note, font=nf)
        y = BAND[1] - 150
        d.rounded_rectangle([M, y - 50, M + w + 60, y + 50], 50, fill=(23, 34, 30), outline=_ACCENT, width=5)
        d.text((M + 30, y), note, font=nf, fill=_ACCENT, anchor="lm")
    out.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out, "JPEG", quality=92)
    return out
