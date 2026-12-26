"""Social + site insights in one go (read-only; token values never printed).

  .venv/bin/python scripts/insights.py          # Instagram + X + site
  .venv/bin/python scripts/insights.py --no-x   # skip X (each X read costs a fraction of a cent)

Instagram: followers, 7-day account reach/views, per-post views/reach/likes/saves/shares (Graph API, Vault token).
X: followers + per-post impressions/likes/reposts for the posts in data/social/<date>.json (rotates and saves the
refresh token exactly like the daily poster). Site: unique visitors per day from public.events.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for line in (ROOT / ".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"'))

import psycopg  # noqa: E402

import migrate  # noqa: E402
from digest import instagram as ig  # noqa: E402
from digest import social  # noqa: E402

SOCIAL = ROOT / "data" / "social"


def instagram(conn):
    tok = ig._vault(conn)
    uid = ig._api(tok)[1]
    acct = ig._call("GET", uid, tok, fields="username,followers_count,follows_count,media_count")
    print(f"\n📸 Instagram @{acct.get('username')}: {acct.get('followers_count')} followers · {acct.get('media_count')} posts")
    try:
        ins = ig._call("GET", f"{uid}/insights", tok, metric="reach,views,profile_views,accounts_engaged,total_interactions",
                       period="day", metric_type="total_value",
                       since=int(__import__("time").time()) - 7 * 86400, until=int(__import__("time").time()))
        print("  last 7 days: " + " · ".join(f"{d['name'].replace('_', ' ')} {d['total_value']['value']}" for d in ins["data"]))
    except RuntimeError as e:
        print(f"  (account insights unavailable: {str(e)[:120]})")
    media = ig._call("GET", f"{uid}/media", tok, fields="id,media_type,timestamp,like_count,comments_count,caption", limit=25)["data"]
    print(f"  {'date':<11}{'type':<9}{'views':>7}{'reach':>7}{'likes':>6}{'cmts':>5}{'saves':>6}{'shares':>7}  caption")
    for m in media:
        v = {}
        try:
            r = ig._call("GET", f"{m['id']}/insights", tok, metric="views,reach,saved,shares")
            v = {d["name"]: d["values"][0]["value"] for d in r["data"]}
        except RuntimeError:
            pass
        cap = (m.get("caption") or "").split("\n")[0][:38]
        print(f"  {m['timestamp'][:10]:<11}{m['media_type'][:8]:<9}{v.get('views', '–'):>7}{v.get('reach', '–'):>7}"
              f"{m.get('like_count', 0):>6}{m.get('comments_count', 0):>5}{v.get('saved', '–'):>6}{v.get('shares', '–'):>7}  {cap}")


def x(conn):
    import httpx
    client = social._client()
    if not client:
        print("\n𝕏 X: skipped (X_CLIENT_ID/X_CLIENT_SECRET not in .env)")
        return
    tok = social.token_request({"grant_type": "refresh_token", "refresh_token": social.vault_get(conn),
                                "client_id": client[0]}, client)
    if tok.get("refresh_token"):
        social.vault_put(conn, tok["refresh_token"])   # X rotates it: save before anything else
        conn.commit()
    h = {"Authorization": f"Bearer {tok['access_token']}"}
    me = httpx.get("https://api.x.com/2/users/me", headers=h, params={"user.fields": "public_metrics"}, timeout=30).json()["data"]
    pm = me["public_metrics"]
    print(f"\n𝕏 X @{me['username']}: {pm['followers_count']} followers · {pm['tweet_count']} posts")
    posts = {}
    for f in sorted(SOCIAL.glob("20*.json")):
        d = json.loads(f.read_text())
        pid = d.get("x_post_id") or d.get("id") or d.get("post_id")
        if pid:
            posts[str(pid)] = f.stem
    if not posts:
        return
    r = httpx.get("https://api.x.com/2/tweets", headers=h, timeout=30,
                  params={"ids": ",".join(posts), "tweet.fields": "public_metrics,non_public_metrics"})
    if r.status_code >= 400 or "data" not in r.json():   # non_public needs recent posts; fall back to public only
        r = httpx.get("https://api.x.com/2/tweets", headers=h, timeout=30, params={"ids": ",".join(posts), "tweet.fields": "public_metrics"})
    print(f"  {'day':<11}{'views':>7}{'likes':>6}{'reposts':>8}{'replies':>8}{'clicks':>7}")
    for t in sorted(r.json().get("data", []), key=lambda t: posts[t["id"]]):
        p, n = t["public_metrics"], t.get("non_public_metrics", {})
        print(f"  {posts[t['id']]:<11}{p.get('impression_count', '–'):>7}{p['like_count']:>6}{p['retweet_count']:>8}"
              f"{p['reply_count']:>8}{n.get('user_profile_clicks', '–'):>7}")


def site(conn):
    rows = conn.execute("""select day, count(distinct device), count(distinct device) filter (where props->>'from' is not null)
                           from public.events where event = 'open' and day >= current_date - 10 group by 1 order by 1""").fetchall()
    print("\n🌐 Site (unique visitors/day): " + " · ".join(f"{d:%b %-d} {n}" for d, n, _ in rows))
    src = conn.execute("""select coalesce(props->>'from', props->>'src'), count(distinct device) from public.events
                          where event = 'open' and day >= current_date - 10 and coalesce(props->>'from', props->>'src') is not null
                          group by 1 order by 2 desc limit 8""").fetchall()
    print("  sources: " + (", ".join(f"{s} {n}" for s, n in src) or "none recorded yet"))


if __name__ == "__main__":
    with psycopg.connect(migrate.db_url()) as conn:
        for fn in (instagram, *(() if "--no-x" in sys.argv else (x,)), site):
            try:
                fn(conn)
            except Exception as e:  # one platform failing shouldn't hide the others
                print(f"\n{fn.__name__}: error {str(e)[:200]}")
