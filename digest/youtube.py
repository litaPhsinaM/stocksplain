"""YouTube Shorts upload (YouTube Data API v3). Owner setup, once:

  1. Google Cloud console (signed in as the channel's Google account): create a project, enable
     "YouTube Data API v3", create an OAuth client of type "Desktop app". Put YT_CLIENT_ID and YT_CLIENT_SECRET in .env.
  2. .venv/bin/python -m digest.youtube auth   → opens Google's consent page; the refresh token goes to the Supabase
     Vault (name: yt_refresh_token). Nothing is printed.

Note: Google keeps uploads from an unaudited API project private until the project passes YouTube's API audit
(form: https://support.google.com/youtube/contact/yt_api_form). Until then `upload()` reports privacy "private" and
the owner flips it to Public in Studio (one click), or the browser flow is used.
Quota: an upload costs 1,600 of the default 10,000 daily units (≈6 uploads/day).
"""
from __future__ import annotations

import http.server
import json
import secrets
import sys
import urllib.parse
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VAULT = "yt_refresh_token"
REDIRECT = "http://127.0.0.1:8766/callback"
SCOPE = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"


def _env():
    from digest.x_auth import _env as load
    load()


def _client() -> tuple[str, str] | None:
    import os
    cid, sec = (os.environ.get("YT_CLIENT_ID") or "").strip(), (os.environ.get("YT_CLIENT_SECRET") or "").strip()
    return (cid, sec) if cid and sec else None


def _vault(conn, value: str | None = None) -> str | None:
    if value is None:
        row = conn.execute("select decrypted_secret from vault.decrypted_secrets where name = %s", (VAULT,)).fetchone()
        return row[0] if row else None
    row = conn.execute("select id from vault.secrets where name = %s", (VAULT,)).fetchone()
    if row:
        conn.execute("select vault.update_secret(%s, %s)", (row[0], value))
    else:
        conn.execute("select vault.create_secret(%s, %s, %s)", (value, VAULT, "YouTube upload refresh token"))
    return value


def _conn():
    import psycopg
    sys.path.insert(0, str(ROOT))
    import migrate
    return psycopg.connect(migrate.db_url(), autocommit=True)


def configured() -> bool:
    _env()
    if not _client():
        return False
    try:
        with _conn() as c:
            return bool(_vault(c))
    except Exception:
        return False


def access_token() -> str:
    import requests
    _env()
    client = _client()
    if not client:
        raise RuntimeError("YT_CLIENT_ID / YT_CLIENT_SECRET missing in .env")
    with _conn() as c:
        rt = _vault(c)
    if not rt:
        raise RuntimeError("YouTube not connected: run  .venv/bin/python -m digest.youtube auth")
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": client[0], "client_secret": client[1], "refresh_token": rt, "grant_type": "refresh_token"}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"YouTube token refresh failed ({r.status_code}): run the auth step again")
    return r.json()["access_token"]


def upload(video: Path, title: str, description: str, tags: list[str], public: bool = True) -> dict:
    """Resumable upload. Returns {"id", "privacy"}; not made for kids, category Education."""
    import requests
    tok = access_token()
    meta = {"snippet": {"title": title[:100], "description": description[:4900], "tags": tags, "categoryId": "27",
                        "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": {"privacyStatus": "public" if public else "private", "selfDeclaredMadeForKids": False}}
    size = video.stat().st_size
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                      headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                               "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
                      data=json.dumps(meta), timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"YouTube upload start failed ({r.status_code}): {r.text[:300]}")
    with open(video, "rb") as f:
        r = requests.put(r.headers["Location"], headers={"Content-Type": "video/mp4"}, data=f, timeout=900)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"YouTube upload failed ({r.status_code}): {r.text[:300]}")
    v = r.json()
    return {"id": v["id"], "privacy": v.get("status", {}).get("privacyStatus")}


def auth():
    import requests
    _env()
    client = _client()
    if not client:
        sys.exit("Add YT_CLIENT_ID and YT_CLIENT_SECRET to .env first (see the top of digest/youtube.py).")
    state = secrets.token_urlsafe(24)
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client[0], "redirect_uri": REDIRECT, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "state": state})
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<h2>Stocksplain: YouTube connected. You can close this tab.</h2>")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 8766), H)
    print("Opening Google's consent page in your browser (pick the Stocksplain channel)...")
    webbrowser.open(url)
    while "code" not in got and "error" not in got:
        srv.handle_request()
    if got.get("state") != state or "code" not in got:
        sys.exit(f"Not connected: {got.get('error', 'state mismatch')}")
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": client[0], "client_secret": client[1], "code": got["code"], "grant_type": "authorization_code",
        "redirect_uri": REDIRECT}, timeout=30)
    rt = r.json().get("refresh_token")
    if not rt:
        sys.exit(f"Google returned no refresh token ({r.status_code}).")
    with _conn() as c:
        _vault(c, rt)
    print("YouTube connected: refresh token saved to the Vault (yt_refresh_token).")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    if sys.argv[1:] == ["auth"]:
        auth()
    else:
        print(__doc__)
