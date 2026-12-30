"""Build the fox host's frames from the Gemini art (owner-made, Dec 29 2026).

Inputs (Desktop/Stocksplain Daily/mascots/fox/):
  main.jpg  smiling bust (the reference frame)     mouths.jpg      3x3 smiling mouth close-ups
  red.jpg   unimpressed bust (red days)            mouths-red.jpg  3x3 unimpressed heads, mouth varies
  blink.jpg eyes closed     look.jpg eyes to the right     wave.jpg paw up (end card)
Gemini never redraws at exactly the same size or spot, so every image is first lined up on main.jpg by the nose
(scale = nose width, shift = nose position). Mouths are blended in with a soft muzzle mask, eyes with a soft
eye-band mask, then the dark background is keyed out.
Output: assets/mascot/fox/<set>/<viseme>.png (sets: smile, red, wave) + eyes_blink.png, eyes_look.png overlays.
Run: .venv/bin/python scripts/build_fox.py
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as ndi

SRC = Path.home() / "Desktop/Stocksplain Daily/mascots/fox"
OUT = Path(__file__).resolve().parent.parent / "assets/mascot/fox"
# mouth sheet order: closed, slightly open, teeth together, open, wide open, oh, oo, teeth-on-lip, open+tongue
VISEME_TILE = {"X": 0, "A": 0, "B": 2, "C": 3, "D": 4, "E": 5, "F": 6, "G": 7, "H": 8}
HEIGHT = 900


def nose(im, box=None):
    a = np.asarray(im.convert("RGB"), int)
    h, w = a.shape[:2]
    x0, y0, x1, y1 = box or (w // 4, h // 4, 3 * w // 4, 3 * h // 4)
    dark = ndi.binary_opening(a[y0:y1, x0:x1].sum(2) < 170, iterations=6)   # the filled nose, not thin strokes
    lab, n = ndi.label(dark)
    k = int(np.argmax(ndi.sum(dark, lab, range(1, n + 1)))) + 1
    ys, xs = np.where(lab == k)
    return {"cx": x0 + xs.mean(), "top": y0 + ys.min(), "bot": y0 + ys.max(), "w": xs.max() - xs.min() + 1}


def onto(ref_nose, img, canvas, box=None):
    """img scaled + shifted so its nose sits on ref_nose; returns an image the size of canvas (bg-filled)."""
    n = nose(img, box)
    k = ref_nose["w"] / n["w"]
    out = canvas.copy()
    out.paste(img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS),
              (round(ref_nose["cx"] - n["cx"] * k), round(ref_nose["top"] - n["top"] * k)))
    return out


def grid(path, n=3, gutter_split=True):
    s = Image.open(path).convert("RGB")
    a = np.asarray(s.convert("L"), int)

    def spans(v):
        on, out, i = v >= 30, [], 0
        while i < len(on):
            if on[i]:
                j = i
                while j < len(on) and on[j]:
                    j += 1
                if j - i > 100:
                    out.append((i, j))
                i = j
            else:
                i += 1
        return out
    cs, rs = spans(a.mean(0)), spans(a.mean(1))
    if gutter_split and len(cs) == n and len(rs) == n:
        return [s.crop((c0, r0, c1, r1)) for r0, r1 in rs for c0, c1 in cs]
    tw, th = s.width // n, s.height // n                                    # no clear gutters: even split
    return [s.crop((c * tw, r * th, (c + 1) * tw, (r + 1) * th)) for r in range(n) for c in range(n)]


def key(img):
    """Background = the near-bg-colour region connected to the image border (outlines inside stay)."""
    a = np.asarray(img, int)
    bg = np.median(np.concatenate([a[:20].reshape(-1, 3), a[-20:].reshape(-1, 3)]), 0)
    near = np.abs(a - bg).max(2) <= 10
    lab, _ = ndi.label(near)
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    fg = ndi.binary_opening(~np.isin(lab, list(edge)), iterations=2)
    return Image.fromarray((fg * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))


def soft(size, shape, box, feather, cut_above=None):
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    (d.ellipse if shape == "ellipse" else d.rectangle)(box, fill=255)
    if cut_above is not None:
        d.rectangle([0, 0, size[0], cut_above], fill=0)
    return m.filter(ImageFilter.GaussianBlur(feather))


def main():
    m = Image.open(SRC / "main.jpg").convert("RGB")
    NB = (650, 950, 1100, 1250)
    nm = nose(m, NB)
    bgc = tuple(int(v) for v in np.median(np.asarray(m)[:20].reshape(-1, 3), 0))
    canvas = Image.new("RGB", m.size, bgc)
    WIDE = NB                     # Gemini kept the head in place: the narrow nose box is the reliable one

    rx, ry = 175, 118
    cx, cy = nm["cx"], nm["bot"] + ry * 0.55
    mouth_mask = soft(m.size, "ellipse", [cx - rx, cy - ry, cx + rx, cy + ry], 12, cut_above=nm["bot"] - 6)
    # eyes + brows band (glasses stay from the base): from the brows down to just above the nose
    eye_mask = soft(m.size, "rect", [cx - 330, nm["top"] - 330, cx + 330, nm["top"] - 40], 18)

    bases = {"smile": m, "red": onto(nm, Image.open(SRC / "red.jpg").convert("RGB"), canvas, WIDE),
             "wave": onto(nm, Image.open(SRC / "wave.jpg").convert("RGB"), canvas, WIDE)}
    sheets = {"smile": grid(SRC / "mouths.jpg"), "red": grid(SRC / "mouths-red.jpg"), "wave": grid(SRC / "mouths.jpg")}
    alphas = {k: key(v) for k, v in bases.items()}
    # one crop box for every set, so switching sets never shifts the character
    boxes = [a.getbbox() for a in alphas.values()]
    crop = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    scale = HEIGHT / (crop[3] - crop[1])

    def save(img_rgb, alpha, path):
        f = img_rgb.convert("RGBA")
        f.putalpha(alpha)
        f = f.crop(crop)
        f.resize((round(f.width * scale), HEIGHT), Image.LANCZOS).save(path, optimize=True)

    for name, base in bases.items():
        (OUT / name).mkdir(parents=True, exist_ok=True)
        for vis, ti in VISEME_TILE.items():
            layer = onto(nm, sheets[name][ti], base)
            save(Image.composite(layer, base, mouth_mask), alphas[name], OUT / name / f"{vis}.png")
    for name in ("blink", "look"):          # eye overlays, drawn over any smile/wave frame
        eyes = onto(nm, Image.open(SRC / f"{name}.jpg").convert("RGB"), canvas, WIDE)
        a = Image.fromarray(np.minimum(np.asarray(eye_mask), np.asarray(alphas["smile"])))
        save(eyes, a, OUT / f"eyes_{name}.png")
    for old in OUT.glob("*.png"):           # frames from the first build (one set, no folders)
        if not old.name.startswith("eyes_"):
            old.unlink()
    print("wrote sets", list(bases), "+ eye overlays to", OUT, "size",
          (round((crop[2] - crop[0]) * scale), HEIGHT))


if __name__ == "__main__":
    main()
