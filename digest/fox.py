"""The fox host: owner-picked art (Gemini, Dec 29 2026), animated by swapping frames.

Frames come from scripts/build_fox.py → assets/mascot/fox/:
  smile/<viseme>.png  green/neutral days      red/<viseme>.png  red days (unimpressed)
  wave/<viseme>.png   the end-card wave        eyes_blink.png, eyes_look.png  eye overlays (smile + wave sets)
Same interface as digest/mascot.frames(), so digest/clips.py can use either host.
Poses (from clips' host["poses"]): "wave" uses the wave set; "point"/"look" glance at the screen content;
anything else is the plain bust. Life: lip sync, random blinks, a slow breath, a small head bob on speech.
"""
import math
import random
from functools import lru_cache
from pathlib import Path

from PIL import Image

from digest.mascot import _at, _rms_track, lipsync  # noqa: F401  (same lip sync as the Frenchie)

DIR = Path(__file__).resolve().parent.parent / "assets" / "mascot" / "fox"
VISEMES = "XABCDEFGH"


def available() -> bool:
    return all((DIR / s / f"{v}.png").exists() for s in ("smile", "red", "wave") for v in VISEMES)


@lru_cache(maxsize=64)
def _img(rel: str, size: int) -> Image.Image:
    im = Image.open(DIR / rel).convert("RGBA")
    return im.resize((round(im.width * size / im.height), size), Image.LANCZOS)


@lru_cache(maxsize=128)
def _compose(st: str, vis: str, eyes: str, size: int) -> Image.Image:
    f = _img(f"{st}/{vis if vis in VISEMES else 'X'}.png", size).copy()
    if eyes and st != "red":
        f.alpha_composite(_img(f"eyes_{eyes}.png", size))
    return f


def _blinks(duration: float, seed: int) -> list[tuple[float, float]]:
    rng, t, out = random.Random(seed), rng_start(seed), []
    while t < duration:
        out.append((t, t + 0.13))
        if rng.random() < 0.15:                    # an occasional double blink
            out.append((t + 0.3, t + 0.43))
        t += rng.uniform(2.2, 5.0)
    return out


def rng_start(seed: int) -> float:
    return 1.2 + (seed % 7) * 0.2


def frames(wav_path=None, mood="neutral", duration=None, fps=30, poses=None, size=900, text=None, seed=1, cues=None):
    """Yield one RGBA frame per 1/fps (canvas a little taller than size, so the bob never clips)."""
    import numpy as np
    if wav_path is not None:
        cues = cues if cues is not None else lipsync(wav_path, text)
        env = _rms_track(wav_path, fps)
        duration = duration or len(env) / fps
    else:
        cues, env = cues or [], np.zeros(1)
        duration = duration or 5.0
    poses = sorted(poses or [(0, "idle")])
    blinks = _blinks(duration, seed)
    base = _img("smile/X.png", size)
    pad = max(6, size // 40)
    W, H = base.width, size + pad
    sm = 0.0
    for i in range(int(round(duration * fps))):
        t = i / fps
        e = float(env[i]) if i < len(env) else 0.0
        sm = sm * 0.7 + e * 0.3
        pose = _at(poses, t, "idle")
        st = "wave" if pose == "wave" else ("red" if mood == "down" else "smile")
        eyes = "blink" if any(a <= t < b for a, b in blinks) else ("look" if pose in ("point", "look") else "")
        dy = round(pad / 2 + (pad / 2) * 0.35 * math.sin(2 * math.pi * t / 4.2) - pad * 0.5 * min(1.0, sm * 1.6))
        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        canvas.alpha_composite(_compose(st, _at(cues, t, "X"), eyes, size), (0, max(0, min(pad, dy))))
        yield canvas
