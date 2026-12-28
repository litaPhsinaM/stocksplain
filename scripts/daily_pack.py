"""Today's video pack in one command: what to post on TikTok / Reels / Shorts, ready to upload.

  .venv/bin/python scripts/daily_pack.py            # today's moves from the live site
  .venv/bin/python scripts/daily_pack.py --date 2026-12-18 --data assets/social/2026-12-18/moves.json

Writes ~/Desktop/Stocksplain Daily/<date>/:
  short.mp4   lead story, ~20–25 s (TikTok / Reels / Shorts)
  long.mp4    up to 3 stories, 30–60 s, only when there are 2+ strong stories (YouTube Shorts / Reels / TikTok)
  cover-*.jpg, captions.txt (paste-ready per platform), script.txt (what the voice says), sheet.jpg (review stills)
Prints ~6 lines. Read-only for the repo; posts nothing.
"""
import argparse
import datetime as dt
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from digest import clips, social  # noqa: E402

LIVE = "https://stocksplain.app/social/moves.json"
BASE_TAGS = ["#stocks", "#stockmarket", "#investing", "#learninvesting"]


def caption(sm: list[dict], when: str, platform: str = "ig") -> str:
    """Post caption: hook, what happened (checked text), the move list, a question, the follow line."""
    lead = sm[0]
    up = lead["change_pct"] >= 0
    verb = ("just jumped" if up else "just dropped") if when == "today" else ("jumped" if up else "dropped")
    lines = [f"{lead['name']} {verb} {abs(lead['change_pct']):.1f}%{'' if when == 'today' else ' ' + when}. Here's the news around it 📰", ""]
    det = clips._detail(lead.get("reason") or {})
    if det:
        lines += [det + ".", ""]
    for m in sm:
        lines.append(f"{'📈' if m['change_pct'] >= 0 else '📉'} {m['symbol']} {m['change_pct']:+.1f}%: {m['reason']['title']}")
    if lead.get("next_earnings"):
        lines.append(f"👀 What to watch: {lead['name']} earnings, expected ~{clips._when_spoken(lead['next_earnings'])}")
    site = "https://stocksplain.app" if platform == "yt" else "stocksplain.app (link in bio)"
    lines += ["", f"Did you see this one coming? Which stock should we decode next? 👇",
              "Follow @stocksplainapp for tomorrow's biggest move.", "",
              "Context, not proof of the cause. Not investment advice.",
              f"The market, decoded: every move + the news around it, daily email and lessons at {site}"]
    tags = list(dict.fromkeys([f"#{m['symbol']}" for m in sm] + list(social.hashtags(sm)) + BASE_TAGS))[:7]
    if platform == "tiktok":
        tags = tags[:5] + ["#learnontiktok"]
    return "\n".join(lines) + "\n\n" + " ".join(tags)


def stills(mp4: Path, out: Path, n: int = 6):
    from PIL import Image
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)],
                               capture_output=True, text=True).stdout)
    ims = []
    for k in range(n):
        t = dur * (k + 0.6) / n
        p = out.parent / f".s{k}.jpg"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", str(mp4), "-frames:v", "1",
                        "-vf", "scale=216:-1", str(p)], check=True)
        ims.append(Image.open(p).copy())
        p.unlink()
    return ims


def add_next_earnings(moves: list[dict], date: str) -> None:
    """'What to watch': the lead stories' next earnings date (Yahoo's estimate), only if it's ahead and within ~4 months."""
    try:
        import yfinance as yf
    except Exception:
        return
    d0 = dt.date.fromisoformat(date)
    for m in clips.story_moves(moves, 4):
        if m.get("next_earnings"):
            continue
        try:
            ds = [d for d in (yf.Ticker(m["symbol"]).calendar or {}).get("Earnings Date") or [] if d0 < d <= d0 + dt.timedelta(days=125)]
            if ds:
                m["next_earnings"] = min(ds).isoformat()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    ap.add_argument("--date")
    ap.add_argument("--music", default="auto", help="track name in assets/music, 'auto' (by topic) or 'none'")
    a = ap.parse_args()
    if a.data:
        moves = json.loads(Path(a.data).read_text())
    else:
        with urllib.request.urlopen(urllib.request.Request(LIVE, headers={"User-Agent": "stocksplain-pack"}), timeout=20) as r:
            moves = json.loads(r.read())
    if not moves:
        sys.exit("no moves today: nothing to make")
    date = a.date or str(moves[0].get("date"))[:10]
    label = dt.date.fromisoformat(date).strftime("%a, %b %-d")
    out = Path.home() / "Desktop" / "Stocksplain Daily" / date
    out.mkdir(parents=True, exist_ok=True)
    music = None if a.music == "none" else a.music
    t0 = time.time()
    made, sheets, scripts = [], [], []
    add_next_earnings(moves, date)
    sm_long = clips.story_moves(moves, 3)
    jobs = [("short", True)] + ([("long", False)] if len(sm_long) >= 2 else [])
    for name, short in jobs:
        r = clips.render_story(moves, label, out / f"{name}.mp4", music=music, cover=out / f"cover-{name}.jpg", short=short)
        made.append(f"{name}.mp4 {r['seconds']}s ({', '.join(r['stories'])}; music: {r['music']})")
        from digest.say import lint, spoken
        said = [spoken(x) for x in r["script"]]
        issues = [f"  ⚠ {name}: {i}  ← {x}" for x in r["script"] for i in lint(x)]
        if issues:
            print("Pronunciation check: fix in digest/say.py before posting\n" + "\n".join(issues))
        scripts.append(f"--- {name} ({r['seconds']} s, as spoken)\n" + "\n".join(said))
        sheets.append(stills(out / f"{name}.mp4", out / "sheet.jpg"))
    when = clips.when_label(sm_long[0])
    title = f"{clips.hook_text(sm_long[0], when)[:80]} What was in the news #shorts"
    def yt_tags(ms):
        """YouTube tags box (≤500 chars): the tickers and names, then evergreen learner searches."""
        t = []
        for m in ms:
            t += [m["symbol"], f"{m['symbol']} stock", m["name"]]
        t += ["stock market news", "why stocks moved", "stocks today", "stock market today", "investing for beginners",
              "learn investing", "stock market explained", "Stocksplain"]
        out = ""
        for x in dict.fromkeys(t):
            if len(out) + len(x) + 2 > 480:
                break
            out += (", " if out else "") + x
        return out

    txt = f"SHORT VIDEO (short.mp4): TikTok / Reels / Shorts\n\n{caption(sm_long[:1], when)}\n\nYouTube title: {title}\nYouTube tags: {yt_tags(sm_long[:1])}\n"
    if len(jobs) > 1:
        txt += f"\n\n{'=' * 40}\nLONG VIDEO (long.mp4)\n\n{caption(sm_long, when)}\n\nYouTube title: {title}\nYouTube tags: {yt_tags(sm_long)}\n"
    (out / "captions.txt").write_text(txt)
    lead = sm_long[0]
    yt_title = f"{clips.hook_text(lead, when).rstrip('.')}: {lead['reason']['title']}"
    yt_title = (yt_title if len(yt_title) <= 88 else clips.hook_text(lead, when).rstrip('.') + ": what was in the news") + " #shorts"
    (out / "post.json").write_text(json.dumps({
        "date": date, "video": "short.mp4", "upload": "short-upload.mp4", "cover": "cover-short.jpg",
        "ig": caption(sm_long[:1], when, "ig"), "tiktok": caption(sm_long[:1], when, "tiktok"),
        "yt_title": yt_title[:100], "yt_description": caption(sm_long[:1], when, "yt"),
        "yt_tags": [t.strip() for t in yt_tags(sm_long[:1]).split(",")],
    }, ensure_ascii=False, indent=1))
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(out / "short.mp4")], capture_output=True, text=True).stdout or 30)
    vk = max(1200, min(2900, int(9.2 * 8192 / dur) - 140))    # stay under the 10 MB browser-upload limit
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(out / "short.mp4"), "-c:v", "libx264", "-preset", "slow",
                    "-b:v", f"{vk}k", "-maxrate", f"{int(vk * 1.1)}k", "-bufsize", f"{vk * 2}k", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-b:a", "128k", "-movflags", "+faststart", str(out / "short-upload.mp4")], check=False)
    (out / "script.txt").write_text("\n\n".join(scripts) + "\n")
    from PIL import Image
    w, h = sheets[0][0].size
    sheet = Image.new("RGB", (w * 6, h * len(sheets)))
    for r_, row in enumerate(sheets):
        for c, im in enumerate(row):
            sheet.paste(im, (c * w, r_ * h))
    sheet.save(out / "sheet.jpg", quality=80)
    print(f"Video pack {date} in {time.time() - t0:.0f}s → {out}")
    for line in made:
        print("  " + line)
    print(f"  captions.txt, script.txt, sheet.jpg (review stills: {out / 'sheet.jpg'})")


if __name__ == "__main__":
    main()
