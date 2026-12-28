"""After the close, on this Mac (launchd runs it weekdays): make today's video pack, then post the short to
Instagram (Reel, API) and YouTube (Shorts, API, once connected). TikTok stays manual: the Mac notification says
what to upload. Safe to run again: each platform posts at most once per day (markers in the day's folder).

  .venv/bin/python scripts/auto_post.py            # normal run (waits up to 75 min for today's final moves)
  .venv/bin/python scripts/auto_post.py --dry-run  # make the pack, post nothing
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from digest import hours  # noqa: E402

NY = ZoneInfo("America/New_York")
LIVE = "https://stocksplain.app/social/moves.json"
PY = str(ROOT / ".venv" / "bin" / "python")


def notify(msg: str):
    print(msg)
    subprocess.run(["osascript", "-e", f'display notification {json.dumps(msg)} with title "Stocksplain"'], check=False)


def live_moves() -> list[dict]:
    req = urllib.request.Request(LIVE + f"?t={int(time.time())}", headers={"User-Agent": "stocksplain-auto"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    now = dt.datetime.now(NY)
    today = now.date()
    ses = hours.session(today)
    if not ses:
        return print(f"{today}: market closed, nothing to post")
    if now < ses[1] + dt.timedelta(minutes=55):
        return print("too early: the final moves publish ~50 min after the close")
    moves, deadline = [], time.time() + 75 * 60
    while True:
        try:
            moves = live_moves()
        except Exception as e:
            print("moves fetch failed:", e)
        if moves and str(moves[0].get("date"))[:10] == today.isoformat():
            break
        if time.time() > deadline:
            return notify(f"No moves for {today} on the live site yet: no video today (quiet day or site lag).")
        time.sleep(300)
    try:                                   # insider trades for the daily session's story list (no AI, ~2 min)
        from digest import insiders
        insiders.main()
    except Exception as e:
        print("insiders skipped:", e)
    out = Path.home() / "Desktop" / "Stocksplain Daily" / today.isoformat()
    data = out / "moves.json"
    out.mkdir(parents=True, exist_ok=True)
    data.write_text(json.dumps(moves))
    if not (out / "post.json").exists():
        r = subprocess.run([PY, str(ROOT / "scripts" / "daily_pack.py"), "--data", str(data), "--date", today.isoformat()],
                           cwd=ROOT, capture_output=True, text=True)
        print(r.stdout[-3000:], r.stderr[-2000:])
        if r.returncode or not (out / "post.json").exists():
            return notify("Video pack failed: run scripts/daily_pack.py by hand.")
        if "Pronunciation check" in r.stdout:
            return notify("Pronunciation check flagged a line: fix digest/say.py, then re-run auto_post.py. Nothing posted.")
    post = json.loads((out / "post.json").read_text())
    if a.dry_run:
        return print(f"dry run: pack ready in {out}")
    done = []
    m = out / ".posted-ig"
    if not m.exists():
        try:
            from digest import instagram
            rid = instagram.post_reel_now(out / post["video"], post["ig"])
            m.write_text(rid)
            done.append("Instagram ✓")
        except Exception as e:
            done.append(f"Instagram ✗ ({str(e)[:80]})")
    m = out / ".posted-yt"
    if not m.exists():
        from digest import youtube
        if youtube.configured():
            try:
                v = youtube.upload(out / post["video"], post["yt_title"], post["yt_description"], post["yt_tags"])
                m.write_text(json.dumps(v))
                done.append("YouTube ✓" + (" (private: flip to Public in Studio)" if v.get("privacy") != "public" else ""))
            except Exception as e:
                done.append(f"YouTube ✗ ({str(e)[:80]})")
        else:
            done.append("YouTube: upload by hand (API not connected)")
    done.append("TikTok: upload short-upload.mp4 with the caption in post.json")
    notify(f"{today} video: " + " · ".join(done))


if __name__ == "__main__":
    main()
