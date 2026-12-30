"""A. FRENCHIE — the Stocksplain host. French bulldog NY trader drawn in code (flat vector, no AI art).

    draw(mood, viseme, blink, pose, size) -> RGBA bust (head to mid-torso), width = 0.8 * size
    lipsync(audio) -> [(t_start, viseme), ...]            Rhubarb (phonetic), RMS fallback
    frames(audio, mood, duration, fps, poses, size) -> iterator of RGBA frames (blinks, breathing, head bob)
    clip(audio, out_mp4, ...)                             convenience: frames over a background -> mp4

mood:   'up' (smug, one brow up, green badge) | 'down' (heavy lids, flat brows, red badge) | 'neutral'
viseme: Rhubarb mouth shapes 'X' rest, 'A' M/B/P, 'B' K/S/T/EE, 'C' EH/AE, 'D' AA, 'E' AO/ER, 'F' UW/OO,
        'G' F/V, 'H' L
blink:  0 open .. 1 closed (drawn in steps of 0.5; cached)
pose:   'idle' (paws on the desk) | 'point' (points up-right, eyes follow) | 'shrug' | 'facepalm'

Drawing is layered — body (mood), arms (pose), head (mood, viseme, blink, pose) — each drawn once at 3x
supersampling, downscaled and cached, so a 40 s clip only composites a handful of cached layers per frame.
Logical canvas is 800 x 1000; everything below is in those units.
"""
from __future__ import annotations

import json
import math
import random
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw

SS = 3
CW, CH = 800, 1000
OUT = 8                                   # outline width (logical px)
INK = (20, 18, 20)

# Same green/red as the clips and social cards (digest/social.py _UP/_DOWN/_ACCENT).
UP, DOWN, NEUTRAL = (76, 201, 76), (240, 112, 112), (92, 192, 162)

FUR, FUR_SH, FUR_LT = (224, 182, 130), (194, 148, 100), (240, 210, 166)
MASK, MASK_SH = (104, 78, 64), (82, 60, 50)
EAR_IN, EAR_IN_SH = (238, 170, 160), (214, 140, 134)
BROW = (66, 44, 32)
WRINKLE = (164, 120, 80)
SHIRT, SHIRT_SH, SHIRT_LT = (196, 212, 234), (160, 180, 210), (226, 234, 246)
VEST, VEST_SH, VEST_LT = (58, 64, 74), (42, 46, 54), (78, 86, 98)
TORT, TORT_DK, TORT_LT = (128, 74, 38), (70, 38, 20), (190, 122, 58)
MOUTH_IN, TONGUE, TEETH = (62, 18, 26), (226, 106, 116), (250, 248, 242)
BEAN = (214, 120, 128)
SCLERA, PUPIL = (252, 250, 244), (36, 26, 22)

VISEMES = "XABCDEFGH"
POSES = ("idle", "point", "shrug", "facepalm")


def accent(mood):
    return {"up": UP, "down": DOWN}.get(mood, NEUTRAL)


# ───────────────────────────── geometry helpers ─────────────────────────────
def spline(pts, n=10, closed=True):
    """Catmull-Rom through pts -> dense polygon (smooth organic shapes)."""
    P = list(pts)
    m = len(P)
    out = []
    rng = range(m) if closed else range(m - 1)
    for i in rng:
        p0 = P[(i - 1) % m] if closed or i > 0 else P[0]
        p1, p2 = P[i], P[(i + 1) % m]
        p3 = P[(i + 2) % m] if closed or i + 2 < m else P[-1]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    if not closed:
        out.append(P[-1])
    return out


def mirror(pts):
    return [(CW - x, y) for x, y in pts]


def ellipse_pts(cx, cy, rx, ry, n=48, a0=0, a1=360):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


class Pen:
    """Supersampled drawing with fills, outlines and flat 'crescent' shading clipped to each shape."""

    def __init__(self):
        self.img = Image.new("RGBA", (CW * SS, CH * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    @staticmethod
    def s(pts):
        return [(x * SS, y * SS) for x, y in pts]

    def mask(self, pts=None, ell=None, rr=None, line=None, width=0):
        m = Image.new("L", self.img.size, 0)
        md = ImageDraw.Draw(m)
        if pts is not None:
            md.polygon(self.s(pts), fill=255)
        if ell is not None:
            md.ellipse([v * SS for v in ell], fill=255)
        if rr is not None:
            box, r = rr
            md.rounded_rectangle([v * SS for v in box], radius=r * SS, fill=255)
        if line is not None:
            P = self.s(line)
            md.line(P, fill=255, width=int(width * SS), joint="curve")
            for x, y in (P[0], P[-1]):
                rad = width * SS / 2
                md.ellipse([x - rad, y - rad, x + rad, y + rad], fill=255)
        return m

    def fillm(self, m, fill, shade=None, sd=(14, -16), light=None, ld=(-8, 10), alpha=255):
        """Fill a mask; shade = crescent where the mask shifted by sd doesn't cover (lower-left by default)."""
        self.img.paste(fill + (alpha,), mask=m) if alpha == 255 else self.img.alpha_composite(
            Image.composite(Image.new("RGBA", m.size, fill + (alpha,)), Image.new("RGBA", m.size, (0, 0, 0, 0)), m))
        for col, (dx, dy) in ((shade, sd), (light, ld)):
            if col:
                sh = Image.new("L", m.size, 0)
                sh.paste(m, (int(dx * SS), int(dy * SS)))
                self.img.paste(col + (255,), mask=ImageChops.subtract(m, sh))

    def clip(self, m, layer):
        """Composite an RGBA layer only inside mask m."""
        a = ImageChops.multiply(layer.getchannel("A"), m)
        layer.putalpha(a)
        self.img.alpha_composite(layer)

    def layer(self):
        L = Image.new("RGBA", self.img.size, (0, 0, 0, 0))
        return L, ImageDraw.Draw(L)

    def shape(self, pts, fill, shade=None, sd=(14, -16), light=None, ld=(-8, 10), w=OUT):
        self.fillm(self.mask(pts=pts), fill, shade, sd, light, ld)
        if w:
            self.outline(pts, w)

    def outline(self, pts, w=OUT, col=INK):
        P = self.s(pts)
        self.d.line(P + [P[0], P[1]], fill=col, width=int(w * SS), joint="curve")

    def ell(self, box, fill, shade=None, sd=(10, -12), w=OUT):
        self.fillm(self.mask(ell=box), fill, shade, sd)
        if w:
            self.d.ellipse([v * SS for v in box], outline=INK, width=int(w * SS))

    def line(self, pts, col=INK, w=OUT, caps=True):
        P = self.s(pts)
        self.d.line(P, fill=col, width=int(w * SS), joint="curve")
        if caps:
            for x, y in (P[0], P[-1]):
                r = w * SS / 2
                self.d.ellipse([x - r, y - r, x + r, y + r], fill=col)

    def curve(self, pts, col=INK, w=OUT):
        self.line(spline(pts, 12, closed=False), col, w)

    def tube(self, pts, width, fill, shade=None, sd=(12, -12)):
        """Thick outlined stroke (sleeves, digits)."""
        self.line(pts, INK, width + 2 * OUT)
        self.fillm(self.mask(line=pts, width=width), fill, shade, sd)


# ───────────────────────────── body (mood) ─────────────────────────────
def _body(p: Pen, mood):
    torso = spline([(92, 1030), (104, 870), (140, 760), (220, 680), (320, 646), (480, 646), (580, 680),
                    (660, 760), (696, 870), (708, 1030)], 8)
    p.shape(torso, SHIRT, SHIRT_SH, (18, -10))
    # fleece vest panels (shirt shows at the shoulders / armholes and in the V at the neck)
    vl = spline([(128, 1030), (140, 900), (168, 790), (214, 722), (282, 676), (346, 660), (378, 712), (396, 790),
                 (400, 1030)], 8)
    p.shape(vl, VEST, VEST_SH, (16, -8), VEST_LT, (-6, 8))
    p.shape(mirror(vl), VEST, VEST_SH, (-16, -8), VEST_LT, (6, 8))
    # quilted yoke seam + chest pocket zip
    p.curve([(158, 820), (250, 790), (370, 784)], VEST_SH, 5)
    p.curve([(430, 784), (550, 790), (642, 820)], VEST_SH, 5)
    p.line([(220, 860), (318, 846)], VEST_SH, 6)
    p.line([(318, 846), (322, 866)], (170, 174, 182), 5)
    # zipper
    p.line([(400, 712), (400, 1010)], INK, 6)
    for y in range(724, 1000, 14):
        p.line([(395, y), (405, y)], (110, 116, 126), 3, caps=False)
    # shirt collar points in the V
    for s in (1, -1):
        pts = [(400 - s * 6, 704), (400 - s * 58, 640), (400 - s * 22, 640)]
        p.shape(pts, SHIRT_LT, None, w=6)
    # stand-up fleece collar
    cl = spline([(268, 690), (276, 640), (330, 612), (370, 622), (384, 680), (350, 704), (300, 704)], 8)
    p.shape(cl, VEST_LT, VEST, (10, -8))
    p.shape(mirror(cl), VEST_LT, VEST, (-10, -8))
    p.d.rounded_rectangle([392 * SS, 690 * SS, 408 * SS, 728 * SS], radius=4 * SS, fill=(190, 194, 202),
                          outline=INK, width=4 * SS)
    # mood badge
    a = accent(mood)
    bx, by, br = 534, 820, 34
    p.ell((bx - br, by - br, bx + br, by + br), a, tuple(int(v * .8) for v in a), (6, -8), w=7)
    if mood == "up":
        p.shape([(bx, by - 17), (bx + 17, by + 12), (bx - 17, by + 12)], (255, 255, 255), w=0)
    elif mood == "down":
        p.shape([(bx, by + 17), (bx + 17, by - 12), (bx - 17, by - 12)], (255, 255, 255), w=0)
    else:
        p.line([(bx - 15, by), (bx + 15, by)], (255, 255, 255), 9)


# ───────────────────────────── arms (pose) ─────────────────────────────
def _norm(dx, dy):
    L = math.hypot(dx, dy) or 1
    return dx / L, dy / L


def _arm(p: Pen, shoulder, elbow, wrist, hand="rest", hand_dir=None, r=44):
    p.tube([shoulder, elbow, wrist], 76, SHIRT, SHIRT_SH)
    # cuff
    ux, uy = _norm(wrist[0] - elbow[0], wrist[1] - elbow[1])
    c0 = (wrist[0] - ux * 30, wrist[1] - uy * 30)
    c1 = (wrist[0] - ux * 6, wrist[1] - uy * 6)
    p.tube([c0, c1], 84, SHIRT_LT, SHIRT, (6, -6))
    hd = hand_dir or (ux, uy)
    cx, cy = wrist[0] + hd[0] * r * .7, wrist[1] + hd[1] * r * .7
    _paw(p, cx, cy, r, hand, hd)


def _paw(p: Pen, cx, cy, r, kind, d):
    dx, dy = d
    px, py = -dy, dx                                       # perpendicular
    if kind == "point":                                    # index digit along d from the leading edge, thumb nub
        bx, by = cx + dx * r * .2 - px * r * .45, cy + dy * r * .2 - py * r * .45
        p.tube([(bx, by), (bx + dx * r * 1.7, by + dy * r * 1.7)], 30, FUR, FUR_SH, (6, -6))
    p.ell((cx - r, cy - r, cx + r, cy + r), FUR, FUR_SH, (10, -12))
    if kind == "palm":                                     # palm up: pad + toe beans
        p.ell((cx - r * .45, cy - r * .05, cx + r * .45, cy + r * .6), BEAN, None, w=0)
        for k in (-1, 0, 1):
            bx, by = cx + k * r * .5, cy - r * .42 - (0 if k else r * .1)
            p.ell((bx - r * .18, by - r * .2, bx + r * .18, by + r * .2), BEAN, None, w=0)
        return
    # back of paw: toe grooves toward the fingertips
    n = 2 if kind == "point" else 3
    for k in range(n):
        o = (k - (n - 1) / 2) * r * .42
        a = (cx + dx * r * .95 + px * o, cy + dy * r * .95 + py * o)
        b = (cx + dx * r * .45 + px * o, cy + dy * r * .45 + py * o)
        if kind == "point":
            a = (a[0] + px * r * .3, a[1] + py * r * .3)
            b = (b[0] + px * r * .3, b[1] + py * r * .3)
        p.line([a, b], INK, 5)


def _arms(p: Pen, pose):
    L_SH, R_SH = (176, 772), (624, 772)
    idle_l = lambda: _arm(p, L_SH, (150, 912), (282, 958), "rest", _norm(0.6, -0.8))
    idle_r = lambda: _arm(p, R_SH, (650, 912), (518, 958), "rest", _norm(-0.6, -0.8))
    if pose == "point":
        idle_l()
        _arm(p, R_SH, (718, 730), (706, 606), "point", _norm(0.8, -0.6))
    elif pose == "shrug":
        _arm(p, L_SH, (86, 858), (96, 728), "palm", _norm(-0.2, -1))
        _arm(p, R_SH, (714, 858), (704, 728), "palm", _norm(0.2, -1))
    elif pose == "facepalm":
        idle_r()
        _arm(p, L_SH, (112, 640), (226, 420), "rest", _norm(0.42, -0.9), r=72)
    else:
        idle_l()
        idle_r()


# ───────────────────────────── head (mood, viseme, blink, pose) ─────────────────────────────
HEAD = spline([(400, 172), (526, 182), (612, 236), (650, 330), (650, 436), (626, 524), (564, 590), (474, 622),
               (400, 628), (326, 622), (236, 590), (174, 524), (150, 436), (150, 330), (188, 236), (274, 182)], 8)
EAR = spline([(206, 300), (160, 214), (136, 116), (150, 50), (206, 30), (272, 70), (330, 150), (362, 214)], 8, closed=False)
EAR_INNER = spline([(226, 262), (188, 186), (172, 112), (186, 70), (230, 64), (282, 112), (318, 180), (296, 238)], 8)
MUZZLE = spline([(400, 404), (474, 414), (528, 456), (544, 520), (512, 582), (452, 610), (400, 616),
                 (348, 610), (288, 582), (256, 520), (272, 456), (326, 414)], 8)
NOSE = spline([(358, 438), (400, 426), (442, 438), (456, 458), (432, 480), (400, 486), (368, 480), (344, 458)], 8)
EYES = ((296, 340), (504, 340))
LENS = ((204, 262, 386, 412), (414, 262, 596, 412))


def _eye(p: Pen, cx, cy, top, low, look):
    rx, ry = 46, 44
    box = (cx - rx, cy - ry, cx + rx, cy + ry)
    em = p.mask(ell=box)
    if top >= 0.97:                                        # closed: lashes-down arc
        p.curve([(cx - rx + 4, cy + 2), (cx, cy + 16), (cx + rx - 4, cy + 2)], INK, 7)
        return
    p.fillm(em, SCLERA)
    pr = 25
    px, py = cx + look[0], cy + 4 + look[1]
    p.ell((px - pr, py - pr, px + pr, py + pr), PUPIL, None, w=0)
    p.ell((px - pr * .55 - 2, py - pr * .7, px - pr * .55 + 12, py - pr * .7 + 14), (255, 255, 255), None, w=0)
    L, ld = p.layer()
    yl = cy - ry + top * 2 * ry
    if top > 0.02:
        ld.rectangle([0, 0, L.width, yl * SS], fill=FUR_SH + (255,))
    if low > 0.02:
        ld.rectangle([0, (cy + ry - low * 2 * ry) * SS, L.width, L.height], fill=FUR_SH + (255,))
    p.clip(em, L)
    if top > 0.02:
        half = rx * math.sqrt(max(0.0, 1 - ((yl - cy) / ry) ** 2))
        p.line([(cx - half, yl), (cx + half, yl)], INK, 6)
    if low > 0.02:
        yb = cy + ry - low * 2 * ry
        half = rx * math.sqrt(max(0.0, 1 - ((yb - cy) / ry) ** 2))
        p.curve([(cx - half, yb), (cx, yb - 5), (cx + half, yb)], INK, 5)
    p.d.ellipse([v * SS for v in box], outline=INK, width=6 * SS)


def _glasses(p: Pen):
    T = 15
    ring = Image.new("L", p.img.size, 0)
    inner = Image.new("L", p.img.size, 0)
    for box in LENS:
        x0, y0, x1, y1 = box
        ring = ImageChops.lighter(ring, p.mask(rr=((x0 - T, y0 - T, x1 + T, y1 + T), 66 + T)))
        inner = ImageChops.lighter(inner, p.mask(rr=(box, 60)))
    # lens tint + gloss
    L, ld = p.layer()
    ld.rectangle([0, 0, L.width, L.height], fill=(214, 232, 246, 46))
    for x0, y0, x1, y1 in LENS:
        w = x1 - x0
        ld.polygon(p.s([(x0 + w * .55, y0), (x0 + w * .75, y0), (x0 + w * .35, y1), (x0 + w * .15, y1)]),
                   fill=(255, 255, 255, 56))
        ld.polygon(p.s([(x0 + w * .82, y0), (x0 + w * .88, y0), (x0 + w * .48, y1), (x0 + w * .42, y1)]),
                   fill=(255, 255, 255, 40))
    p.clip(inner, L)
    # tortoiseshell frame
    frame = ImageChops.subtract(ring, inner)
    p.fillm(frame, TORT)
    L, ld = p.layer()
    rnd = random.Random(7)
    for _ in range(120):
        x, y = rnd.uniform(180, 620), rnd.uniform(240, 430)
        rx, ry = rnd.uniform(5, 14), rnd.uniform(3, 8)
        col = TORT_DK if rnd.random() < .6 else TORT_LT
        ld.ellipse(p.s([(x - rx, y - ry), (x + rx, y + ry)]), fill=col + (255,))
    p.clip(frame, L)
    for x0, y0, x1, y1 in LENS:
        p.d.rounded_rectangle([(x0 - T) * SS, (y0 - T) * SS, (x1 + T) * SS, (y1 + T) * SS], radius=(66 + T) * SS,
                              outline=INK, width=6 * SS)
        p.d.rounded_rectangle([x0 * SS, y0 * SS, x1 * SS, y1 * SS], radius=60 * SS, outline=INK, width=5 * SS)
    # bridge + temples
    p.d.rounded_rectangle([382 * SS, 300 * SS, 418 * SS, 322 * SS], radius=8 * SS, fill=TORT, outline=INK, width=5 * SS)
    for x0, x1 in ((150, 189), (611, 650)):
        p.d.rectangle([x0 * SS, 302 * SS, x1 * SS, 318 * SS], fill=TORT, outline=INK, width=4 * SS)


def _brows(p: Pen, mood, lift):
    def brow(pts):
        pts = [(x, y - lift) for x, y in pts]
        p.line(spline(pts, 10, closed=False), INK, 30)
        p.line(spline(pts, 10, closed=False), BROW, 22)
    if mood == "up":                                       # smug: right brow cocked
        brow([(352, 226), (300, 214), (246, 222)])
        brow([(448, 216), (506, 188), (560, 200)])
    elif mood == "down":                                   # unimpressed: low, flat, pinched
        brow([(356, 250), (300, 244), (244, 238)])
        brow([(444, 250), (500, 244), (556, 238)])
    else:
        brow([(352, 230), (300, 218), (246, 226)])
        brow([(448, 230), (500, 218), (554, 226)])


def _mouth(p: Pen, v, mood):
    cx, top = 400, 506
    p.line([(cx, 484), (cx, top)], INK, 6)                 # philtrum
    if v == "X" or v == "A":
        if v == "A":                                       # lips pressed
            p.curve([(cx - 50, top + 6), (cx - 24, top + 12), (cx, top + 2), (cx + 24, top + 12), (cx + 50, top + 6)], INK, 8)
            p.line([(cx - 14, top + 22), (cx + 14, top + 22)], MASK_SH, 5)
        elif mood == "up":                                 # smirk, right corner up
            p.curve([(cx - 52, top + 10), (cx - 24, top + 16), (cx, top + 4), (cx + 30, top + 10), (cx + 60, top - 8)], INK, 7)
            p.line([(cx + 54, top - 12), (cx + 64, top - 2)], INK, 6)
        elif mood == "down":                               # flat, corners down
            p.curve([(cx - 56, top + 22), (cx - 28, top + 10), (cx, top + 4), (cx + 28, top + 10), (cx + 56, top + 22)], INK, 7)
        else:                                              # classic dog 'w'
            p.curve([(cx - 54, top + 4), (cx - 26, top + 18), (cx, top + 2), (cx + 26, top + 18), (cx + 54, top + 4)], INK, 7)
        return
    sizes = {"B": (84, 24), "C": (90, 44), "D": (100, 70), "E": (66, 56), "F": (40, 38), "G": (80, 30), "H": (84, 50)}
    w, h = sizes[v]
    y0 = top - 2
    box = (cx - w / 2, y0, cx + w / 2, y0 + h)
    if v in ("E", "F"):
        pts = ellipse_pts(cx, y0 + h / 2, w / 2, h / 2)
    else:                                                  # flat-ish top lip, rounded jaw
        pts = spline([(cx - w / 2, y0 + 4), (cx - w / 4, y0), (cx, y0 + 2), (cx + w / 4, y0), (cx + w / 2, y0 + 4),
                      (cx + w * .36, y0 + h * .8), (cx, y0 + h), (cx - w * .36, y0 + h * .8)], 8)
    m = p.mask(pts=pts)
    p.fillm(m, MOUTH_IN)
    L, ld = p.layer()
    S = lambda b: [v_ * SS for v_ in b]
    if v in ("B", "C", "D", "G", "H"):                     # upper teeth
        ld.rectangle(S((box[0], y0 - 4, box[2], y0 + min(14, h * .32))), fill=TEETH + (255,))
    if v == "B":                                           # clenched: lower teeth too
        ld.rectangle(S((box[0], y0 + h - 10, box[2], y0 + h + 4)), fill=TEETH + (255,))
    if v in ("C", "D", "E"):                               # tongue low
        ld.ellipse(S((cx - w * .32, y0 + h * .58, cx + w * .32, y0 + h * 1.25)), fill=TONGUE + (255,))
    if v == "H":                                           # tongue up behind teeth
        ld.ellipse(S((cx - w * .26, y0 + h * .18, cx + w * .26, y0 + h * .9)), fill=TONGUE + (255,))
    if v == "G":                                           # lower lip tucked under teeth
        ld.rectangle(S((box[0], y0 + h * .62, box[2], y0 + h + 4)), fill=MASK_SH + (255,))
    p.clip(m, L)
    p.outline(pts, 7)
    if v == "F":                                           # puckered lips
        p.d.ellipse([(cx - w / 2 - 8) * SS, (y0 - 8) * SS, (cx + w / 2 + 8) * SS, (y0 + h + 8) * SS],
                    outline=MASK_SH, width=6 * SS)
        p.d.ellipse([(cx - w / 2 - 12) * SS, (y0 - 12) * SS, (cx + w / 2 + 12) * SS, (y0 + h + 12) * SS],
                    outline=INK, width=4 * SS)


def _head(p: Pen, mood, viseme, blink, pose):
    # bat ears (behind the head)
    for side in (1, -1):
        ear = EAR if side == 1 else mirror(EAR)
        pts = ear + [(400, 260)]
        p.shape(pts, FUR, FUR_SH, (14 * side, -10))
        inner = EAR_INNER if side == 1 else mirror(EAR_INNER)
        p.shape(inner, EAR_IN, EAR_IN_SH, (10 * side, 8), w=0)
    # head
    hm = p.mask(pts=HEAD)
    p.fillm(hm, FUR, FUR_SH, (16, -20), FUR_LT, (-10, 12))
    # dark muzzle mask
    p.fillm(p.mask(pts=MUZZLE), MASK, MASK_SH, (10, -14))
    p.outline(HEAD, 9)
    # forehead wrinkles + nose rope
    p.curve([(368, 206), (400, 196), (432, 206)], WRINKLE, 6)
    p.curve([(380, 182), (400, 176), (420, 182)], WRINKLE, 5)
    p.curve([(330, 418), (366, 400), (400, 396), (434, 400), (470, 418)], WRINKLE, 7)
    # nose
    p.shape(NOSE, (30, 26, 28), None, w=6)
    p.ell((374, 434, 404, 446), (128, 124, 130), None, w=0)
    p.curve([(376, 466), (384, 472), (392, 470)], (70, 66, 70), 5)
    p.curve([(408, 470), (416, 472), (424, 466)], (70, 66, 70), 5)
    _mouth(p, viseme, mood)
    # eyes
    base_top = {"up": 0.12, "down": 0.5}.get(mood, 0.06)
    low = 0.2 if mood == "up" else 0.0
    top = max(base_top, blink, 0.62 if pose == "facepalm" else 0)
    if blink >= 0.97:
        low = 0
    look = {"point": (10, -8), "shrug": (0, -4), "facepalm": (-6, 6)}.get(pose, (4, 0))
    for i, (ex, ey) in enumerate(EYES):
        _eye(p, ex, ey, top, low, (look[0] + (4 if i == 0 else -4), look[1]))
    _glasses(p)
    lift = {"shrug": 12, "point": 4}.get(pose, 0)
    _brows(p, mood, lift)
    # AirPod (viewer's right)
    p.ell((634, 338, 670, 374), (250, 250, 250), (214, 216, 222), (6, -6), w=5)
    p.d.rounded_rectangle([642 * SS, 364 * SS, 658 * SS, 410 * SS], radius=8 * SS, fill=(244, 244, 246),
                          outline=INK, width=5 * SS)


# ───────────────────────────── cached layers ─────────────────────────────
def _fin(img, size):
    return img.resize((round(CW * size / CH), size), Image.LANCZOS)


@lru_cache(maxsize=64)
def _body_layer(mood, size):
    p = Pen(); _body(p, mood); return _fin(p.img, size)


@lru_cache(maxsize=64)
def _arms_layer(pose, size):
    p = Pen(); _arms(p, pose); return _fin(p.img, size)


@lru_cache(maxsize=512)
def _head_layer(mood, viseme, blink, pose, size):
    p = Pen(); _head(p, mood, viseme, blink, pose); return _fin(p.img, size)


def _bstep(blink):
    return min(1.0, round(float(blink) * 2) / 2)


def _compose(mood, viseme, blink, pose, size, head_dy=0, body_dy=0):
    mood = mood if mood in ("up", "down") else "neutral"
    viseme = viseme if viseme in VISEMES else "X"
    pose = pose if pose in POSES else "idle"
    b = _body_layer(mood, size)
    out = Image.new("RGBA", b.size, (0, 0, 0, 0))
    out.alpha_composite(b, (0, int(body_dy)))
    out.alpha_composite(_head_layer(mood, viseme, _bstep(blink), pose, size), (0, int(head_dy)))
    arm_dy = head_dy if pose == "facepalm" else body_dy   # the facepalm paw travels with the head
    out.alpha_composite(_arms_layer(pose, size), (0, int(arm_dy)))
    return out


def draw(mood="neutral", viseme="X", blink=0.0, pose="idle", size=1000):
    """One RGBA frame of A. FRENCHIE, `size` px tall (width 0.8 * size). Transparent background."""
    return _compose(mood, viseme, blink, pose, size)


# ───────────────────────────── audio / lip sync ─────────────────────────────
RHUBARB = Path.home() / "yhcet/tools/rhubarb/Rhubarb-Lip-Sync-1.14.0-macOS/rhubarb"


def _pcm(audio, rate=16000):
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype="<f4"), rate


def duration_of(audio):
    x, r = _pcm(audio)
    return len(x) / r


def _rms_track(audio, fps=30):
    x, r = _pcm(audio)
    hop = r // fps
    n = max(1, len(x) // hop)
    env = np.sqrt(np.array([np.mean(x[i * hop:(i + 1) * hop] ** 2) for i in range(n)]) + 1e-12)
    peak = np.percentile(env, 95) or 1.0
    return np.clip(env / peak, 0, 1)


def _rms_lipsync(audio, fps=30):
    env = _rms_track(audio, fps)
    rnd = random.Random(3)
    cues, last = [], None
    for i, e in enumerate(env):
        if e < 0.08:
            v = "X"
        elif e < 0.25:
            v = rnd.choice("ABF")
        elif e < 0.5:
            v = rnd.choice("BCG")
        elif e < 0.75:
            v = rnd.choice("CEH")
        else:
            v = "D"
        if v != last:
            cues.append((i / fps, v)); last = v
    return cues


def lipsync(wav_path, text=None):
    """[(t_start_seconds, viseme), ...] from Rhubarb (phonetic recognizer); RMS fallback if it fails.
    Any audio ffmpeg reads is fine (converted to 16 kHz mono WAV first). `text` (optional) helps Rhubarb."""
    try:
        if not RHUBARB.exists():
            raise FileNotFoundError(RHUBARB)
        with tempfile.TemporaryDirectory() as tmp:
            wav, js = Path(tmp) / "a.wav", Path(tmp) / "a.json"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav_path), "-ac", "1", "-ar", "16000",
                            "-c:a", "pcm_s16le", str(wav)], check=True)
            cmd = [str(RHUBARB), "-q", "-r", "phonetic", "-f", "json", "--extendedShapes", "GHX", "-o", str(js)]
            if text:
                (Path(tmp) / "d.txt").write_text(text)
                cmd += ["-d", str(Path(tmp) / "d.txt")]
            subprocess.run(cmd + [str(wav)], check=True, capture_output=True, timeout=300)
            cues = [(float(c["start"]), c["value"]) for c in json.loads(js.read_text())["mouthCues"]]
            if cues:
                return cues
    except Exception:
        pass
    return _rms_lipsync(wav_path)


# ───────────────────────────── animation ─────────────────────────────
def _at(track, t, default):
    v = default
    for t0, val in track:
        if t0 <= t:
            v = val
        else:
            break
    return v


def _blinks(duration, fps, seed):
    """Frame index -> lid closure for natural blinks every 2–5 s (occasional double blink)."""
    rnd = random.Random(seed)
    lids, t = {}, rnd.uniform(1.0, 3.0)
    shape = (0.5, 1.0, 1.0, 0.5)
    while t < duration:
        starts = [t] + ([t + 0.32] if rnd.random() < 0.15 else [])
        for s in starts:
            f0 = int(s * fps)
            for k, v in enumerate(shape):
                lids[f0 + k] = max(lids.get(f0 + k, 0), v)
        t += rnd.uniform(2.0, 5.0)
    return lids


def frames(wav_path=None, mood="neutral", duration=None, fps=30, poses=None, size=1000, text=None, seed=1,
           cues=None):
    """Yield one RGBA frame per 1/fps: lip-synced visemes, random blinks, breathing, speech head-bob.
    poses: [(t_seconds, pose), ...] (pose holds until the next entry; default idle).
    cues: precomputed lipsync() output (otherwise computed from wav_path). No audio -> silent idle."""
    if wav_path is not None:
        cues = cues if cues is not None else lipsync(wav_path, text)
        env = _rms_track(wav_path, fps)
        duration = duration or len(env) / fps
    else:
        cues, env = cues or [], np.zeros(1)
        duration = duration or 5.0
    poses = sorted(poses or [(0, "idle")])
    n = int(round(duration * fps))
    lids = _blinks(duration, fps, seed)
    k = size / CH
    sm = 0.0
    for i in range(n):
        t = i / fps
        e = float(env[i]) if i < len(env) else 0.0
        sm = sm * 0.7 + e * 0.3                               # smoothed speech energy
        breath = math.sin(2 * math.pi * t / 4.2)
        body_dy = round(-2.5 * k * (breath + 1) / 2)
        head_dy = round(k * (3.0 * math.sin(2 * math.pi * t / 3.1 + .7) + 7.0 * sm) + body_dy)
        yield _compose(mood, _at(cues, t, "X"), lids.get(i, 0.0), _at(poses, t, "idle"), size, head_dy, body_dy)


def clip(wav_path, out_mp4, mood="neutral", poses=None, size=900, canvas=(1080, 1920), pos=None, bg=(13, 20, 17),
         fps=30, text=None, duration=None):
    """Render frames() over a solid background (or an RGB(A) PIL image as bg) to an H.264 mp4 with the audio.
    duration: seconds (default = audio length; longer pads with silence, the mascot keeps idling)."""
    duration = duration or duration_of(wav_path)
    W, H = canvas
    if isinstance(bg, Image.Image):
        base = bg.convert("RGBA").resize(canvas)
    else:
        base = Image.new("RGBA", canvas, tuple(bg) + (255,))
    mw = round(CW * size / CH)
    pos = pos or ((W - mw) // 2, H - size)
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(fps), "-i", "-", "-i", str(wav_path), "-map", "0:v", "-map", "1:a",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                           "-af", "apad", "-c:a", "aac", "-b:a", "160k", "-t", f"{duration:.3f}", str(out_mp4)], stdin=subprocess.PIPE)
    for fr in frames(wav_path, mood, duration, fps=fps, poses=poses, size=size, text=text):
        f = base.copy()
        f.alpha_composite(fr, pos)
        ff.stdin.write(f.convert("RGB").tobytes())
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg failed")
    return Path(out_mp4)
