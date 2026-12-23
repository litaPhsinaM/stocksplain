"""Owner-run, one-off: post past days' cards (assets/social/<date>/, made with SOCIAL_BACKFILL=N) to Instagram + X.
Skips any day that already has a marker, so re-running never double-posts. Images must be live on stocksplain.app.

  .venv/bin/python scripts/post_backfill.py 2026-12-14 2026-12-15 ...
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import httpx  # noqa: E402
import psycopg  # noqa: E402
import migrate  # noqa: E402
from digest import instagram, social  # noqa: E402

SITE, MARKS = "https://stocksplain.app/", ROOT / "data" / "social"


def main(dates):
    with psycopg.connect(migrate.db_url(), autocommit=True) as conn:
        ig_token = instagram._vault(conn)
        client = social._client()
        refresh = social.vault_get(conn)
        tok = social.token_request({"grant_type": "refresh_token", "refresh_token": refresh, "client_id": client[0]}, client)
        if tok.get("refresh_token"):
            social.vault_put(conn, tok["refresh_token"])
    for i, d in enumerate(dates):
        b = ROOT / "assets" / "social" / d
        info, mv = json.loads((b / "post.json").read_text()), json.loads((b / "moves.json").read_text())
        slides = [SITE + s for s in info["ig_slides"]]
        igm, xm = MARKS / f"ig-{d}.json", MARKS / f"{d}.json"
        if not igm.exists():
            assert all(httpx.head(u, timeout=30).status_code == 200 for u in slides), f"{d}: slides not live yet"
            mid = (instagram.publish_carousel(slides, info["ig_caption"], ig_token) if len(slides) >= 2
                   else instagram.publish(SITE + info["ig_image"], info["ig_caption"], ig_token))
            igm.write_text(json.dumps({"date": d, "instagram_media_id": mid, "slides": len(slides), "backfill": True}, indent=1))
            print(f"{d} instagram {mid}", flush=True)
        else:
            print(f"{d} instagram: already posted", flush=True)
        if not xm.exists():
            card = b / f"xcard-{d}.jpg"
            social.card(mv, info["label"], card)
            pid = social.post_to_x(info["text"], card, tok["access_token"])
            xm.write_text(json.dumps({"date": d, "x_post_id": pid, "text": info["text"], "backfill": True}, indent=1))
            print(f"{d} x {pid}", flush=True)
        else:
            print(f"{d} x: already posted", flush=True)
        if i < len(dates) - 1:
            time.sleep(90)


if __name__ == "__main__":
    main(sys.argv[1:])
