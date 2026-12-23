"""One-shot health check, so a "how are we doing?" costs one command instead of ten.

  .venv/bin/python scripts/status.py            # quick (~10 s)
  .venv/bin/python scripts/status.py --tests    # also run the test suite
  .venv/bin/python scripts/status.py --logs     # also scan the last after-close run for post errors

Prints ~20 lines: market state, cloud runs, today's posts (X, Instagram), headlines, live site, repo state.
Read-only: it never posts, pushes or changes anything (it does `git fetch`).
"""
import datetime as dt
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from digest import hours  # noqa: E402

SITE = "https://stocksplain.app/"
OK, BAD, WAIT = "✅", "❌", "⏳"


def sh(*cmd, timeout=40) -> str:
    try:
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception as e:
        return f"ERR {e}"


def get_json(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "stocksplain-status"}), timeout=20) as r:
            return json.loads(r.read())
    except Exception:
        return None


def runs(workflow, n):
    out = sh("gh", "run", "list", "--workflow", workflow, "-L", str(n), "--json", "createdAt,conclusion,status,databaseId,event")
    try:
        return json.loads(out)
    except Exception:
        return []


def main():
    now = dt.datetime.now(hours.NY)
    today = now.date().isoformat()
    sess = hours.session(now.date())
    if not sess:
        mkt = "closed today (weekend/holiday)"
    elif now < sess[0]:
        mkt = f"opens {sess[0]:%H:%M} ET"
    elif now < sess[1]:
        mkt = f"OPEN, closes {sess[1]:%H:%M} ET"
    else:
        mkt = f"closed at {sess[1]:%H:%M} ET"
    after_close = bool(sess) and now >= sess[1]
    print(f"Stocksplain status · {now:%a %b %d %H:%M} ET · market {mkt}")

    # repo: fetch so markers committed by the bot are visible without pulling
    sh("git", "fetch", "-q", "origin", "main")
    behind = sh("git", "rev-list", "--count", "HEAD..origin/main")
    dirty = len([l for l in sh("git", "status", "--porcelain").splitlines() if l.strip()])
    print(f"Repo: {behind} commits behind origin, {dirty} uncommitted files")

    # cloud runs
    p = runs("prices.yml", 30)
    if p:
        last = p[0]
        bad = [r for r in p if r.get("conclusion") not in ("success", None, "")]
        age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(last["createdAt"].replace("Z", "+00:00"))).total_seconds() / 60
        print(f"{OK if not bad else BAD} Price job: last run {age:.0f} min ago ({last.get('conclusion') or last.get('status')}), "
              f"{len(bad)} failed of last {len(p)}" + (f" → ids {[r['databaseId'] for r in bad[:3]]}" if bad else ""))
    d = runs("daily.yml", 6)
    morning = next((r for r in d if r["createdAt"][11:13] in ("10", "11")), None)
    if morning:
        print(f"{OK if morning.get('conclusion') == 'success' else BAD} Morning AI run {morning['createdAt'][:10]}: {morning.get('conclusion')}")

    # today's posts (markers are committed by the bot after posting)
    def marker(name):
        raw = sh("git", "show", f"origin/main:data/social/{name}")
        try:
            return json.loads(raw)
        except Exception:
            return None
    x, ig = marker(f"{today}.json"), marker(f"ig-{today}.json")
    pending = WAIT if not after_close or now < sess[1] + dt.timedelta(minutes=50) else BAD
    if not sess:
        print("Posts: no trading today")
    else:
        print(f"{OK if x else pending} X post today" + (f": {str(x.get('text', ''))[:70]!r}" if x else " not yet"))
        print(f"{OK if ig else pending} Instagram today" + (f": {ig.get('slides', 1)} slide(s), id {ig.get('instagram_media_id')}" if ig else " not yet"))
    last_x = sorted(f for f in sh("git", "ls-tree", "--name-only", "origin/main", "data/social/").split() if not f.split("/")[-1].startswith("ig-"))
    last_ig = sorted(f for f in sh("git", "ls-tree", "--name-only", "origin/main", "data/social/").split() if f.split("/")[-1].startswith("ig-"))
    print(f"   last X marker: {last_x[-1].split('/')[-1] if last_x else 'none'} · last IG marker: {last_ig[-1].split('/')[-1] if last_ig else 'none'}")

    # headlines + live site
    raw = sh("git", "show", f"origin/main:data/headlines/{today}.json")
    try:
        h = json.loads(raw)
        n = len(h.get("items", h)) if isinstance(h, dict) else len(h)
        print(f"{OK} Hourly headlines today: {n}")
    except Exception:
        print(f"{WAIT if sess else OK} Hourly headlines today: none yet")
    live = get_json(SITE + "social/latest.json")
    if live:
        slides = len(live.get("ig_slides") or [])
        moves = ", ".join(f"{m['symbol']} {m['change_pct']:+.1f}%" for m in live.get("moves", [])[:3])
        print(f"{OK if live.get('date') == today or not sess else WAIT} Live site card {live.get('date')}: {moves} · "
              f"carousel {'%d slides' % slides if slides else 'off (single card)'}")
    else:
        print(f"{BAD} Live site: latest.json unreachable")

    # art library
    art = ROOT / "assets" / "art"
    counts = {t.name: len(list(t.glob('*.jpg'))) for t in sorted(art.iterdir())} if art.exists() else {}
    empty = [t for t, c in counts.items() if not c]
    print(f"Art library: {sum(counts.values())} pictures in {len(counts)} topics" + (f" (empty: {', '.join(empty)})" if empty else ""))

    # visitors (site's own events table): unique devices today vs the last 7 days, and where they came from
    try:
        import psycopg
        sys.path.insert(0, str(ROOT))
        import migrate
        with psycopg.connect(migrate.db_url(), connect_timeout=10) as c:
            q = "select count(distinct device) from public.events where event='open' and day {}"
            t = c.execute(q.format("= %s"), (today,)).fetchone()[0]
            wk = c.execute("select round(avg(n)) from (select count(distinct device) n from public.events where event='open'"
                           " and day >= %s::date - 7 and day < %s::date group by day) x", (today, today)).fetchone()[0]
            src = c.execute("select coalesce(props->>'from', props->>'src', 'direct/unknown') s, count(distinct device) from public.events"
                            " where event='open' and day = %s group by 1 order by 2 desc limit 4", (today,)).fetchall()
        print(f"Visitors today: {t} (7-day avg {wk or 0}/day) · from: " + (", ".join(f"{a} {b}" for a, b in src) or "none yet"))
    except Exception as e:
        print(f"Visitors: unavailable ({type(e).__name__})")

    pack = Path.home() / "Desktop" / "Stocksplain Daily" / today
    vids = sorted(x.name for x in pack.glob("*.mp4")) if pack.exists() else []
    print(f"{OK if vids else WAIT} Video pack today: {', '.join(vids) if vids else 'not made (scripts/daily_pack.py)'}")

    if "--logs" in sys.argv and p:
        tail = [r for r in p if r["createdAt"][11:13] in ("20", "21", "22")][:4]
        errs = set()
        for r in tail:
            for line in sh("gh", "run", "view", str(r["databaseId"]), "--log", timeout=90).splitlines():
                if "failed" in line.lower() and ("instagram" in line.lower() or "x post" in line.lower()):
                    errs.add(line.split("Z ", 1)[-1][:160])
        print(f"{BAD if errs else OK} Post errors in after-close runs: " + ("; ".join(sorted(errs)) if errs else "none"))
    if "--tests" in sys.argv:
        out = sh(str(ROOT / ".venv" / "bin" / "python"), "-m", "pytest", "-q", "tests", timeout=300).splitlines()
        print(f"Tests: {out[-1] if out else 'no output'}")


if __name__ == "__main__":
    main()
