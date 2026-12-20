"""One-time: let Stocksplain post to its X account (OAuth 2.0 with PKCE). Run by the owner on their Mac:

    .venv/bin/python -m digest.x_auth

Needs X_CLIENT_ID, X_CLIENT_SECRET and SUPABASE_DB_URL in .env, and the app's callback URL set to
http://127.0.0.1:8765/callback in the X developer console. It opens X's "Authorize" page in the browser; after you
approve, it stores the refresh token in the Supabase Vault (name: x_refresh_token) for the daily post in prices.yml.
No token is ever printed. Run it again any time the daily post says it isn't authorized.
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import os
import secrets
import sys
import urllib.parse
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REDIRECT = "http://127.0.0.1:8765/callback"


def _env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


def main():
    sys.path.insert(0, str(ROOT))
    _env()
    import httpx
    import psycopg

    import migrate
    from digest import social
    client = social._client()
    if not client:
        sys.exit("Add X_CLIENT_ID and X_CLIENT_SECRET to .env first.")
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(24)
    url = "https://x.com/i/oauth2/authorize?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": client[0], "redirect_uri": REDIRECT, "scope": social.SCOPES,
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256"})
    got: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            ok = got.get("state") == state and "code" in got
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(("<h2>✓ Stocksplain can now post to X. You can close this tab.</h2>" if ok else
                              "<h2>Something went wrong. Check the terminal.</h2>").encode())

        def log_message(self, *a):
            pass

    print("Opening X in your browser. Approve “Stocksplain”, then come back here.")
    print("If it doesn't open, paste this link into the browser:\n" + url)
    webbrowser.open(url)
    srv = http.server.HTTPServer(("127.0.0.1", 8765), Handler)
    while "code" not in got and "error" not in got:
        srv.handle_request()
    if got.get("error") or got.get("state") != state:
        sys.exit(f"Not authorized: {got.get('error', 'state mismatch')}")
    tok = social.token_request({"grant_type": "authorization_code", "code": got["code"], "redirect_uri": REDIRECT,
                                "code_verifier": verifier, "client_id": client[0]}, client)
    if not tok.get("refresh_token"):
        sys.exit("X didn't return a refresh token (is offline.access allowed for the app?).")
    me = httpx.get("https://api.x.com/2/users/me", headers={"Authorization": f"Bearer {tok['access_token']}"}, timeout=30)
    who = me.json().get("data", {}).get("username", "?") if me.status_code == 200 else "?"
    with psycopg.connect(migrate.db_url(), autocommit=True) as conn:
        social.vault_put(conn, tok["refresh_token"])
    print(f"✓ Authorized as @{who}. Saved to the Supabase Vault; the daily post will use it.")


if __name__ == "__main__":
    main()
