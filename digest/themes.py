"""Visual variety for social posts, with no AI images: each story gets a look from its sector/topic (accent colour,
a drawn motif, a photo search phrase), and the cover layout rotates by date so the grid never repeats.

Photos are optional: with PEXELS_API_KEY set, build fetches a topic photo from Pexels (free licence, commercial use,
no attribution required; we credit the photographer anyway). Without it, the drawn motif is used."""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import math
import os
import re

# Brand accents (CLAUDE.md): never red/green, which mean down/up.
BLUE, AMBER, PURPLE, CYAN, TEAL = (106, 160, 255), (224, 163, 59), (180, 140, 255), (79, 195, 217), (92, 192, 162)

# (name, keyword regex over headline + sector, accent, motif, photo query)
THEMES = [
    ("chips", r"chip|semiconductor|nvidia|gpu|wafer|foundry|memory|tsmc|micron", CYAN, "circuit", "semiconductor wafer"),
    ("ai", r"\bai\b|artificial intelligence|openai|model|data center|datacenter|cloud", PURPLE, "circuit", "data center servers"),
    ("energy", r"oil|crude|opec|gas|energy|refin|drill|solar|nuclear|utility|utilities", AMBER, "flow", "oil refinery night"),
    ("crypto", r"bitcoin|crypto|coinbase|ether|blockchain|stablecoin", AMBER, "candles", "bitcoin"),
    ("banks", r"bank|financial services|lender|loan|credit|insur|fed\b|rates?\b|yield", BLUE, "candles", "stock exchange trading floor"),
    ("health", r"health|pharma|drug|biotech|fda|trial|vaccine|weight-loss|medical", TEAL, "molecule", "laboratory research"),
    ("policy", r"congress|tariff|export|sanction|lawsuit|court|antitrust|regulat|government|election|ban", BLUE, "grid", "capitol building"),
    ("cars", r"tesla|\bev\b|electric vehicle|auto|car maker|deliveries", CYAN, "flow", "electric car factory"),
    ("consumer", r"consumer|retail|store|shopping|restaurant|apparel|holiday sales", PURPLE, "dots", "shopping street"),
    ("industry", r"industrial|aerospace|defen[cs]e|airline|rail|shipping|construction", BLUE, "grid", "factory industrial"),
]
DEFAULT = ("markets", "", TEAL, "dots", "stock market screen")
LAYOUTS = ("chart", "poster", "frontpage")


def theme_for(m: dict) -> dict:
    text = f"{m['reason']['title']} {m['reason'].get('text', '')} {m.get('sector') or ''} {m.get('name', '')}".lower()
    for name, pat, acc, motif, q in THEMES:
        if re.search(pat, text):
            return {"name": name, "accent": acc, "motif": motif, "query": q}
    name, _, acc, motif, q = DEFAULT
    return {"name": name, "accent": acc, "motif": motif, "query": q}


def layout_for(date: str) -> str:
    """Rotate covers by trading day, so neighbouring posts on the grid always differ."""
    return LAYOUTS[dt.date.fromisoformat(date).toordinal() % len(LAYOUTS)]


def _rng(seed: str):
    import random
    return random.Random(int(hashlib.md5(seed.encode()).hexdigest()[:8], 16))


def motif(im, box, kind: str, accent, seed: str, alpha: int = 70):
    """Draw a subtle, data-flavoured pattern in box (x0, y0, x1, y1) onto im."""
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    r = _rng(seed)
    c = accent + (alpha,)
    c2 = accent + (alpha * 2 // 3,)
    if kind == "circuit":
        step = 48
        for _ in range(42):
            x, y = r.randrange(0, w // step) * step, r.randrange(0, h // step) * step
            pts = [(x, y)]
            for _ in range(r.randint(2, 5)):
                if r.random() < .5:
                    x += r.choice((-1, 1)) * step * r.randint(1, 3)
                else:
                    y += r.choice((-1, 1)) * step * r.randint(1, 3)
                pts.append((x, y))
            d.line(pts, fill=c, width=3)
            ex, ey = pts[-1]
            d.ellipse([ex - 7, ey - 7, ex + 7, ey + 7], outline=c, width=3)
        for _ in range(6):
            cx, cy = r.randrange(80, w - 80), r.randrange(60, h - 60)
            d.rounded_rectangle([cx - 46, cy - 46, cx + 46, cy + 46], 8, outline=c, width=3)
            for k in range(-30, 31, 20):
                d.line([(cx + k, cy - 46), (cx + k, cy - 62)], fill=c2, width=3)
                d.line([(cx + k, cy + 46), (cx + k, cy + 62)], fill=c2, width=3)
    elif kind == "flow":
        for k in range(18):
            ph, amp, yy = r.random() * 6, 20 + r.random() * 50, h * (k + 1) / 19
            d.line([(x, yy + amp * math.sin(x / (90 + k * 6) + ph)) for x in range(0, w + 12, 12)], fill=c, width=3)
    elif kind == "candles":
        n, p = 28, h / 2
        cw = w / n
        for i in range(n):
            o = p; p = max(h * .15, min(h * .85, p + r.gauss(0, h * .06)))
            hi_, lo_ = min(o, p) - r.random() * h * .05, max(o, p) + r.random() * h * .05
            cx = cw * i + cw / 2
            d.line([(cx, hi_), (cx, lo_)], fill=c2, width=3)
            d.rectangle([cx - cw * .3, min(o, p), cx + cw * .3, max(o, p) + 2], outline=c, width=3)
    elif kind == "molecule":
        R = 54
        for row in range(-1, int(h / (R * 1.5)) + 2):
            for col in range(-1, int(w / (R * 1.73)) + 2):
                if r.random() < .45:
                    continue
                cx = col * R * 1.73 + (row % 2) * R * .87
                cy = row * R * 1.5
                pts = [(cx + R * math.cos(math.pi / 3 * k + math.pi / 6), cy + R * math.sin(math.pi / 3 * k + math.pi / 6)) for k in range(7)]
                d.line(pts, fill=c, width=3)
                for px, py in pts[:6:2]:
                    d.ellipse([px - 6, py - 6, px + 6, py + 6], fill=c2)
    elif kind == "grid":
        for gx in range(0, w, 60):
            d.line([(gx, 0), (gx, h)], fill=accent + (alpha // 3,), width=1)
        for gy in range(0, h, 60):
            d.line([(0, gy), (w, gy)], fill=accent + (alpha // 3,), width=1)
        for _ in range(3):  # a few "bars" like a printed chart
            bx = r.randrange(0, w - 200)
            for k in range(6):
                bh = r.randint(40, int(h * .6))
                d.rectangle([bx + k * 34, h - bh, bx + k * 34 + 20, h], fill=accent + (alpha // 2,))
    else:  # dots
        for gy in range(20, h, 34):
            for gx in range(20, w, 34):
                v = (math.sin(gx / 140 + r.random() * .3) + math.cos(gy / 110)) / 2
                if v > -.2:
                    rad = 2 + 3 * (v + .2)
                    d.ellipse([gx - rad, gy - rad, gx + rad, gy + rad], fill=accent + (int(alpha * (v + .4)),))
    # fade the pattern out toward the bottom of the box so text over it stays readable
    fade = Image.linear_gradient("L").resize((w, h)).point(lambda v: 255 - v)
    lay.putalpha(Image.composite(lay.getchannel("A"), Image.new("L", (w, h), 0), fade))
    im.paste(lay, (x0, y0), lay)


def photo(theme: dict, seed: str, size: tuple[int, int]):
    """A topic photo from Pexels (needs PEXELS_API_KEY), cropped to size. Returns (Image, credit) or (None, None)."""
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None, None
    try:
        import httpx
        from PIL import Image, ImageOps
        r = httpx.get("https://api.pexels.com/v1/search", params={"query": theme["query"], "per_page": 30,
                      "orientation": "landscape"}, headers={"Authorization": key}, timeout=20)
        photos = r.json().get("photos") or []
        if not photos:
            return None, None
        ph = photos[_rng(seed).randrange(len(photos))]
        img = Image.open(io.BytesIO(httpx.get(ph["src"]["large2x"], timeout=30).content)).convert("RGB")
        return ImageOps.fit(img, size, Image.LANCZOS), f"Photo: {ph.get('photographer', 'Pexels')} / Pexels"
    except Exception as e:  # a photo must never block a post
        print(f"! Pexels photo skipped: {e}")
        return None, None


ART = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "art")


def art(theme: dict, seed: str):
    """A picture from the pre-made library (assets/art/<theme>/*.jpg, see scripts/make_art.py), or None."""
    from PIL import Image
    for name in (theme["name"], "markets"):
        folder = os.path.join(ART, name)
        files = sorted(f for f in os.listdir(folder) if f.endswith(".jpg")) if os.path.isdir(folder) else []
        if files:
            return Image.open(os.path.join(folder, files[_rng(seed).randrange(len(files))])).convert("RGB")
    return None


def retro(img, accent, size: tuple[int, int], seed: str = "x"):
    """Old-school print look so nothing passes for a real photo: duotone (dark green → warm paper tinted with the
    accent), halftone dots, a touch of blur, film grain and a vignette."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
    g = ImageOps.fit(img, size, Image.LANCZOS).convert("L")
    g = ImageOps.autocontrast(g, cutoff=2).point(lambda v: int(255 * (v / 255) ** 0.62)).filter(ImageFilter.GaussianBlur(1.2))
    hi = tuple(int(0.55 * a + 0.45 * b) for a, b in zip(accent, (240, 232, 210)))
    duo = ImageOps.colorize(g, black=(12, 26, 22), white=hi, mid=tuple(int(0.5 * a + 0.5 * b) for a, b in zip(accent, (12, 26, 22))))
    # halftone: dots sized by darkness, printed over the image at low strength
    w, h = size
    dots = Image.new("L", size, 255)
    dd = ImageDraw.Draw(dots)
    small = g.resize((w // 9, h // 9))
    for y in range(small.height):
        for x in range(small.width):
            r = (255 - small.getpixel((x, y))) / 255 * 4.6
            if r > .6:
                cx, cy = x * 9 + 4.5 + (4.5 if y % 2 else 0), y * 9 + 4.5
                dd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=0)
    duo = Image.composite(duo, ImageChops.multiply(duo, Image.merge("RGB", [dots] * 3)), Image.new("L", size, 175))
    noise = Image.effect_noise(size, 28).convert("RGB")
    duo = Image.blend(duo, ImageChops.overlay(duo, noise), 0.35)
    vig = Image.radial_gradient("L").resize(size).point(lambda v: int(max(0, v - 120) * 1.6))
    return Image.composite(Image.new("RGB", size, (12, 26, 22)), duo, vig)
