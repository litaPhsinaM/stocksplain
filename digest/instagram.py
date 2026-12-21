"""Daily "Why stocks moved" post to Instagram (@stocksplain.app), through the official Instagram API with Instagram
Login (free; up to 50 posts a day; Business account).

- build.py writes the portrait card site/social/ig-<date>.jpg and its caption (latest.json "ig_caption").
- prices.yml runs `python -m digest.instagram` after each price update. It posts once per trading day, after the
  close, and only once the live site serves exactly today's final card (Instagram downloads the image from our URL,
  so it must be published first and match). A marker data/social/ig-<date>.json stops double posts.
- The token is an Instagram User token (lasts 60 days) kept in the Supabase Vault as `instagram_token`; each post
  refreshes it, so it never expires while posting daily. Set it once with `.venv/bin/python -m digest.instagram --save-token`
  (reads INSTAGRAM_TOKEN from .env, checks it, stores it, never prints it).

Every skip is quiet and never blocks the price job. Education, never advice: the caption repeats the card's facts.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKS = ROOT / "data" / "social"
SITE = "https://stocksplain.app/"
API = "https://graph.instagram.com"
VAULT_NAME = "instagram_token"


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
    r = httpx.request(method, f"{API}/{path}", params={**params, "access_token": token}, timeout=60)
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code >= 400 or "error" in body:
        err = body.get("error", {})
        raise RuntimeError(f"Instagram {path} {r.status_code}: {err.get('message') or r.text[:200]}")
    return body


def refresh(token: str) -> str:
    """A token at least a day old can be swapped for a fresh 60-day one; a younger one is kept as it is."""
    try:
        return _call("GET", "refresh_access_token", token, grant_type="ig_refresh_token").get("access_token") or token
    except RuntimeError:
        return token


def publish(image_url: str, caption: str, token: str) -> str:
    """Create the media container, wait until Instagram has fetched the image, then publish. Returns the media id."""
    cid = _call("POST", "me/media", token, image_url=image_url, caption=caption)["id"]
    for _ in range(20):
        status = _call("GET", cid, token, fields="status_code").get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram couldn't process the image ({status})")
        time.sleep(3)
    return _call("POST", "me/media_publish", token, creation_id=cid)["id"]


def _live_matches(url: str, local: Path) -> bool:
    import httpx
    try:
        r = httpx.get(url, timeout=30, follow_redirects=True)
        return r.status_code == 200 and hashlib.sha256(r.content).digest() == hashlib.sha256(local.read_bytes()).digest()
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
    local, url = ROOT / "site" / info["ig_image"], SITE + info["ig_image"]
    if dry_run:
        return f"dry run: would post {url}\n{info['ig_caption']}"
    if not _live_matches(url, local):
        return "skip: waiting for the site to publish today's final card (next price update tries again)"
    db = os.environ.get("SUPABASE_DB_URL")
    if not db:
        return "skip: no SUPABASE_DB_URL"
    import psycopg
    with psycopg.connect(db, autocommit=True) as conn:
        token = _vault(conn)
        if not token:
            return "skip: Instagram not connected yet (python -m digest.instagram --save-token)"
        fresh = refresh(token)
        if fresh != token:
            _vault(conn, fresh)
    media_id = publish(url, info["ig_caption"], fresh)
    MARKS.mkdir(parents=True, exist_ok=True)
    mark.write_text(json.dumps({"date": day, "instagram_media_id": media_id, "caption": info["ig_caption"]}, indent=1))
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
    me = _call("GET", "me", token, fields="user_id,username,account_type")
    print(f"Token works for @{me.get('username')} ({me.get('account_type')})")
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
