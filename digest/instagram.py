"""Daily "Why stocks moved" post to Instagram (@stocksplain.app), through the official Instagram API with Instagram
Login (free; up to 50 posts a day; Business account).

- build.py writes the portrait card site/social/ig-<date>.jpg and its caption (latest.json "ig_caption").
- prices.yml runs `python -m digest.instagram` after each price update. It posts once per trading day, after the
  close, and only once the live site serves exactly today's final card (Instagram downloads the image from our URL,
  so it must be published first and match). A marker data/social/ig-<date>.json stops double posts.
- The token lives in the Supabase Vault as `instagram_token`. Our app (Meta "Stocksplain poster", unified login) issues
  a system-user token "EAA…" that never expires (graph.facebook.com + the account id IG_USER_ID); an Instagram-login
  token "IGAA…" (60 days, refreshed on each post) also works. Set it once with `.venv/bin/python -m digest.instagram --save-token`
  (reads INSTAGRAM_TOKEN from .env, checks it, stores it, never prints it).

Every skip is quiet and never blocks the price job. Education, never advice: the caption repeats the card's facts.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKS = ROOT / "data" / "social"
SITE = "https://stocksplain.app/"
VAULT_NAME = "instagram_token"
IG_USER_ID = os.environ.get("IG_USER_ID", "17841456961866086")  # @stocksplain.app (public id, not a secret)


def _api(token: str) -> tuple[str, str]:
    """(base URL, account path). Unified-login apps get a Facebook system-user token ("EAA…", never expires) used on
    graph.facebook.com with the Instagram account id; an Instagram-login token ("IGAA…") uses graph.instagram.com/me."""
    if token.startswith("EAA"):
        return "https://graph.facebook.com/v27.0", IG_USER_ID
    return "https://graph.instagram.com", "me"


def _vault(conn, value: str | None = None) -> str | None:
    if value is None:
        row = conn.execute("select decrypted_secret from vault.decrypted_secrets where name = %s", (VAULT_NAME,)).fetchone()
        return row[0] if row else None
    row = conn.execute("select id from vault.secrets where name = %s", (VAULT_NAME,)).fetchone()
    if row:
        conn.execute("select vault.update_secret(%s, %s)", (row[0], value))
    else:
        conn.execute("select vault.create_secret(%s, %s, %s)", (value, VAULT_NAME, "Instagram user token for daily posts"))
    return value


def _call(method: str, path: str, token: str, **params) -> dict:
    import httpx
    for attempt in range(4):   # ride out brief network drops (DNS/connection), not API errors
        try:
            r = httpx.request(method, f"{_api(token)[0]}/{path}", params={**params, "access_token": token}, timeout=60)
            break
        except (httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError):
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code >= 400 or "error" in body:
        err = body.get("error", {})
        raise RuntimeError(f"Instagram {path} {r.status_code}: {err.get('message') or r.text[:200]}")
    return body


def refresh(token: str) -> str:
    """An Instagram-login token at least a day old can be swapped for a fresh 60-day one; a younger one is kept as it
    is. System-user tokens (EAA…) never expire and aren't refreshed."""
    if token.startswith("EAA"):
        return token
    try:
        return _call("GET", "refresh_access_token", token, grant_type="ig_refresh_token").get("access_token") or token
    except RuntimeError:
        return token


def publish(image_url: str, caption: str, token: str) -> str:
    """Create the media container, wait until Instagram has fetched the image, then publish. Returns the media id."""
    acct = _api(token)[1]
    cid = _call("POST", f"{acct}/media", token, image_url=image_url, caption=caption)["id"]
    for _ in range(20):
        status = _call("GET", cid, token, fields="status_code").get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram couldn't process the image ({status})")
        time.sleep(3)
    return _call("POST", f"{acct}/media_publish", token, creation_id=cid)["id"]


# Post the multi-slide carousel (digest/carousel.py) instead of the single card (owner approved Dec 22, 2026).
USE_CAROUSEL = True


def _wait(cid: str, token: str):
    for _ in range(20):
        status = _call("GET", cid, token, fields="status_code").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram couldn't process the image ({status})")
        time.sleep(3)


def publish_carousel(image_urls: list[str], caption: str, token: str) -> str:
    """One container per slide (is_carousel_item), then the CAROUSEL container with the caption, then publish."""
    acct = _api(token)[1]
    kids = []
    for u in image_urls:
        cid = _call("POST", f"{acct}/media", token, image_url=u, is_carousel_item="true")["id"]
        _wait(cid, token)
        kids.append(cid)
    parent = _call("POST", f"{acct}/media", token, media_type="CAROUSEL", children=",".join(kids), caption=caption)["id"]
    _wait(parent, token)
    return _call("POST", f"{acct}/media_publish", token, creation_id=parent)["id"]


def publish_reel(video: Path, caption: str, token: str, share_to_feed: bool = True) -> str:
    """Upload a local MP4 as a Reel (resumable upload: no public URL needed), wait for processing, publish."""
    import httpx
    acct = _api(token)[1]
    c = _call("POST", f"{acct}/media", token, media_type="REELS", upload_type="resumable", caption=caption,
              share_to_feed="true" if share_to_feed else "false")
    data = Path(video).read_bytes()
    up = httpx.post(c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v27.0/{c['id']}",
                    headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(data))},
                    content=data, timeout=300)
    if up.status_code >= 400:
        raise RuntimeError(f"Reel upload {up.status_code}: {up.text[:200]}")
    for _ in range(60):   # video processing takes longer than an image
        st = _call("GET", c["id"], token, fields="status_code,status")
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram couldn't process the video: {st.get('status')}")
        time.sleep(5)
    return _call("POST", f"{acct}/media_publish", token, creation_id=c["id"])["id"]


def post_reel_now(video: Path, caption: str) -> str:
    """Owner-run: post one Reel from this Mac with the Vault token (never printed)."""
    import psycopg
    sys.path.insert(0, str(ROOT))
    import migrate
    with psycopg.connect(migrate.db_url(), autocommit=True) as conn:
        token = _vault(conn)
    if not token:
        raise RuntimeError("Instagram not connected")
    return publish_reel(video, caption, token)


def _live_matches(url: str, info: dict) -> bool:
    """The live site serves today's card: its latest.json has the same date, image name and caption, and the image loads.
    (Not a byte compare: the build on GitHub can encode the same JPEG slightly differently.)"""
    import httpx
    try:
        live = httpx.get(SITE + "social/latest.json", timeout=30, follow_redirects=True).json()
        same = all(live.get(k) == info.get(k) for k in ("date", "ig_image", "ig_caption"))
        return same and httpx.head(url, timeout=30, follow_redirects=True).status_code == 200
    except Exception:
        return False


def run_post(dry_run: bool = False) -> str:
    from digest import hours
    now = dt.datetime.now(hours.NY)
    sess = hours.session(now.date()) if hasattr(hours, "session") else None
    if not sess or now < sess[1]:
        return "skip: not after today's close"
    day = now.date().isoformat()
    mark = MARKS / f"ig-{day}.json"
    if mark.exists():
        return "skip: already posted to Instagram today"
    latest = ROOT / "site" / "social" / "latest.json"
    info = json.loads(latest.read_text()) if latest.exists() else {}
    if info.get("date") != day or not info.get("ig_image") or not info.get("ig_caption"):
        return "skip: today's Instagram card isn't ready"
    url = SITE + info["ig_image"]
    slides = [SITE + p for p in info.get("ig_slides") or []] if USE_CAROUSEL else []
    caption = info.get("ig_carousel_caption") if slides else info["ig_caption"]
    if dry_run:
        return f"dry run: would post {slides or url}\n{caption}"
    if not _live_matches(url, info):
        return "skip: waiting for the site to publish today's final card (next price update tries again)"
    db = os.environ.get("SUPABASE_DB_URL")
    if not db:
        return "skip: no SUPABASE_DB_URL"
    import psycopg
    sys.path.insert(0, str(ROOT))
    import migrate  # percent-encodes special characters in the password (a raw "@" broke the host)
    with psycopg.connect(migrate.db_url(), autocommit=True) as conn:
        token = _vault(conn)
        if not token:
            return "skip: Instagram not connected yet (python -m digest.instagram --save-token)"
        fresh = refresh(token)
        if fresh != token:
            _vault(conn, fresh)
    media_id = publish_carousel(slides, caption, fresh) if len(slides) >= 2 else publish(url, info["ig_caption"], fresh)
    MARKS.mkdir(parents=True, exist_ok=True)
    mark.write_text(json.dumps({"date": day, "instagram_media_id": media_id, "caption": caption,
                                "slides": len(slides) if len(slides) >= 2 else 1}, indent=1))
    return f"posted to Instagram: {media_id}"


def save_token():
    """One-time setup on the owner's Mac: INSTAGRAM_TOKEN from .env → checked → Supabase Vault. Never printed."""
    sys.path.insert(0, str(ROOT))
    import migrate
    import psycopg
    env = dict(l.split("=", 1) for l in (ROOT / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
    token = env.get("INSTAGRAM_TOKEN", "").strip()
    if not token:
        sys.exit("Paste the token after INSTAGRAM_TOKEN= in .env first.")
    acct = _api(token)[1]
    me = _call("GET", acct, token, fields="username" if acct != "me" else "user_id,username,account_type")
    print(f"Token works for @{me.get('username')}" + (f" ({me['account_type']})" if me.get("account_type") else ""))
    if acct != "me":
        lim = _call("GET", f"{acct}/content_publishing_limit", token)
        print(f"Publishing allowed (used today: {(lim.get('data') or [{}])[0].get('quota_usage', 0)} of 50)")
    with psycopg.connect(migrate.db_url(), autocommit=True) as conn:
        _vault(conn, refresh(token))
    print("Saved to the Supabase Vault. You can now delete INSTAGRAM_TOKEN from .env.")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    if "--save-token" in sys.argv:
        save_token()
    else:
        try:
            print(run_post(dry_run="--dry-run" in sys.argv))
        except Exception as e:  # never fail the price job over a social post
            print(f"! Instagram post failed: {type(e).__name__}: {str(e)[:200]}")
