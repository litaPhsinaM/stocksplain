"""Render today's short video (1080×1920, 30 fps, ~15 s) to site/social/clip-<date>.mp4 + clip-<date>.jpg (cover).

    .venv/bin/python scripts/make_clip.py                  # live moves.json, else the local build's
    .venv/bin/python scripts/make_clip.py --local          # skip the network
    .venv/bin/python scripts/make_clip.py --music song.mp3 --duration 12 --out /tmp/x.mp4
    .venv/bin/python scripts/make_clip.py --data some/moves.json --symbol ORCL

Data: the same list build.py writes to site/social/moves.json (symbol, name, change_pct, vs_market, reason, hist3m,
lesson). Nothing is posted anywhere.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

LIVE = "https://stocksplain.app/social/moves.json"
LOCAL = ROOT / "site" / "social" / "moves.json"


def load(data: str | None, local: bool) -> tuple[list[dict], str]:
    if data:
        return json.loads(Path(data).read_text()), data
    if not local:
        try:
            req = urllib.request.Request(LIVE, headers={"User-Agent": "stocksplain-clip/1.0"})
            with urllib.request.urlopen(req, timeout=10) as r:
                moves = json.loads(r.read())
            if isinstance(moves, list) and moves:
                return moves, LIVE
        except Exception as e:
            print(f"  live moves.json unavailable ({type(e).__name__}); using the local build")
    if LOCAL.exists():
        return json.loads(LOCAL.read_text()), str(LOCAL)
    sys.exit("no moves data: run the build first (python run.py --build-only) or pass --data")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", help="moves.json path (default: live site, then site/social/moves.json)")
    ap.add_argument("--local", action="store_true", help="don't fetch the live moves.json")
    ap.add_argument("--symbol", help="feature this ticker instead of the automatic pick")
    ap.add_argument("--duration", type=float, default=15.0, help="seconds (the storyboard is scaled to fit)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--music", help="optional audio file, looped/trimmed to the clip and faded out")
    ap.add_argument("--out", help="output .mp4 (default site/social/clip-<date>.mp4)")
    ap.add_argument("--no-cover", action="store_true")
    a = ap.parse_args()

    from digest import clips
    moves, src = load(a.data, a.local)
    if a.symbol:
        m = next((x for x in moves if x.get("symbol", "").upper() == a.symbol.upper() and x.get("reason")), None)
    else:
        m = clips.pick(moves)
    if not m:
        sys.exit("no explained move to feature today")
    date = str(m.get("date") or dt.date.today().isoformat())[:10]
    label = dt.date.fromisoformat(date).strftime("%a, %b %-d")
    out = Path(a.out) if a.out else ROOT / "site" / "social" / f"clip-{date}.mp4"
    cover = None if a.no_cover else out.with_suffix(".jpg")
    print(f"  {m['symbol']} {m['change_pct']:+.2f}% from {src}")
    t = time.time()
    clips.render(m, label, out, duration=a.duration, fps=a.fps, music=Path(a.music) if a.music else None, cover=cover)
    print(f"  wrote {out}" + (f" + {cover.name}" if cover else "") + f" in {time.time() - t:.1f}s")


if __name__ == "__main__":
    main()
