"""One-time (or occasional) art library for social posts, made on the owner's Mac with a local image model:
Z-Image-Turbo 4-bit via mflux (Apache-2.0), reusing ~/yhcet/.venv-img. No tokens, no API.

  .venv/bin/python scripts/make_art.py            # fill every theme up to N images
  .venv/bin/python scripts/make_art.py chips 6    # one theme, up to 6

Images are generic and simple (no logos, no real people or products) and saved plain; digest/themes.py gives them the
retro print filter at build time, so they read as illustrations, never as photos of real events."""
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "art"
EXE = Path.home() / "yhcet" / ".venv-img" / "bin" / "mflux-generate-z-image-turbo"
MODEL = "filipstrand/Z-Image-Turbo-mflux-4bit"
STYLE = (", simple minimal composition, vintage editorial illustration, soft lighting, plenty of empty space, "
         "muted colors, no text, no letters, no numbers, no logos, no people")
PROMPTS = {
    "chips": ["a single computer chip on a circuit board, close up", "a silicon wafer reflecting light",
              "rows of server racks in a quiet data center"],
    "ai": ["an abstract glowing neural network of dots and lines", "a computer screen glowing in a dark room",
           "a robot hand resting on a desk"],
    "energy": ["an oil refinery at dusk with tall towers", "an oil pump jack in a flat field at sunset",
               "a row of solar panels under a wide sky"],
    "crypto": ["a stack of shiny gold coins on a table", "a small physical bitcoin-style coin with no symbol",
               "a digital wallet on a phone screen, blurred"],
    "banks": ["a classic bank building with columns", "a vintage stock ticker tape machine",
              "a calculator and paper ledger on a desk"],
    "health": ["glass lab flasks with colored liquid", "a pill bottle and capsules on a clean table",
               "a microscope in a bright laboratory"],
    "policy": ["a government building with a dome at dusk", "a wooden judge gavel on a desk",
               "stacked shipping containers at a port"],
    "cars": ["an electric car charging at a station at night", "a car factory assembly line, empty",
             "a road at night with light trails"],
    "consumer": ["shopping bags on a store counter", "a small cafe storefront on a street",
                 "a delivery box on a doorstep"],
    "industry": ["a large factory hall with machines", "an airplane on a runway at sunrise",
                 "a freight train crossing a bridge"],
    "markets": ["a candlestick chart printed on old paper", "a city financial district skyline at dusk",
                "a newspaper folded on a table next to coffee"],
}


def make(theme: str, n: int):
    d = OUT / theme
    d.mkdir(parents=True, exist_ok=True)
    have = len(list(d.glob("*.jpg")))
    prompts = PROMPTS[theme]
    for k in range(have, n):
        out = d / f"{k + 1}.jpg"
        tmp = d / f".{k + 1}.png"
        prompt = prompts[k % len(prompts)] + STYLE
        subprocess.run([str(EXE), "--model", MODEL, "--base-model", "z-image-turbo", "--prompt", prompt, "--width", "1088",
                        "--height", "832", "--steps", "9", "--seed", str(100 + k), "--output", str(tmp)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ImageOps.fit(Image.open(tmp).convert("RGB"), (1080, 810)).save(out, "JPEG", quality=82, optimize=True)
        tmp.unlink()
        print(f"{theme}/{out.name}", flush=True)


if __name__ == "__main__":
    themes = [sys.argv[1]] if len(sys.argv) > 1 else list(PROMPTS)
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    for t in themes:
        make(t, n)
