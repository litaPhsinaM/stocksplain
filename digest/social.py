"""Social posts for "Why stocks moved": an image card + post text each day, and an optional automatic X post.

- build.py calls card()/stock_card()/post_text() so every build has site/social/latest.jpg + latest.json (the admin page
  shows them with Copy / Download for posting by hand, free) and each stock page gets its own preview image.
- `python -m digest.social --post` (run by prices.yml after the close) posts the day's card to X **only if** the four
  X_CLIENT_ID/X_CLIENT_SECRET secrets exist and the owner has approved the app once (python -m digest.x_auth),
  once per trading day (marker in data/social/<date>.json). X charges per post (no free tier since
  Feb 2026): ~$0.015 for a post without a link, ~$0.20 with one, so the text carries no URL; the address is in the image.

Education, never advice: the text states what moved and the news around it, with no calls to buy or sell.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "templates" / "fonts"
MARKS = ROOT / "data" / "social"
_INK, _MUTED, _ACCENT = (240, 239, 236), (195, 194, 183), (92, 192, 162)
_UP, _DOWN, _UP_BG, _DOWN_BG = (76, 201, 76), (240, 112, 112), (23, 48, 26), (58, 28, 28)


def _short(text: str, n: int) -> str:
    """Cut at a word boundary, without a dangling 'and'/'of'."""
    text = " ".join((text or "").split())
    if len(text) <= n:
        return text
    cut = text[: n - 1].rsplit(" ", 1)[0].rstrip(" ,.;:–-")
    for w in (" and", " of", " to", " the", " a", " in", " on", " for", " with", " as"):
        if cut.endswith(w):
            cut = cut[: -len(w)]
    # Never end on a number: "$300 million" cut to "$300…" would state a wrong figure.
    while " " in cut and any(ch.isdigit() for ch in cut.rsplit(" ", 1)[1]):
        cut = cut.rsplit(" ", 1)[0].rstrip(" ,.;:–-")
        for w in (" and", " of", " to", " the", " a", " in", " on", " for", " with", " as", " after", " by"):
            if cut.endswith(w):
                cut = cut[: -len(w)]
    return cut + "…"


def _pct(x: float) -> str:
    return f"{'+' if x >= 0 else '−'}{abs(x):.1f}%"


def _canvas(W: int, H: int):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(H):  # the app's dark green-to-black wash (same as story previews)
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(15 + 2 * t), int(42 - 25 * t), int(35 - 19 * t)))
    M = 64
    d.rounded_rectangle([M, 48, M + 48, 96], 12, fill=(31, 111, 92))
    d.line([(M + 12, 81), (M + 22, 71), (M + 29, 78), (M + 37, 65)], fill=(255, 255, 255), width=6, joint="curve")
    d.text((M + 62, 72), "Stocksplain", font=ImageFont.truetype(str(FONTS / "inter-700.ttf"), 32), fill=_INK, anchor="lm")
    return im, d, M


def _chip(d, x, y, pct, size=26, anchor_right=False):
    from PIL import ImageFont
    f = ImageFont.truetype(str(FONTS / "inter-700.ttf"), size)
    label = ("▲ " if pct >= 0 else "▼ ") + _pct(pct)
    w = d.textlength(label, font=f) + 26
    x0 = x - w if anchor_right else x
    d.rounded_rectangle([x0, y - size * .85, x0 + w, y + size * .85], 18, fill=_UP_BG if pct >= 0 else _DOWN_BG)
    d.text((x0 + 13, y), label, font=f, fill=_UP if pct >= 0 else _DOWN, anchor="lm")
    return w


TAGLINE = "The market, decoded"


def _sticker(d, x, y, text, size=22, fill=None, ink=(17, 17, 16), anchor_right=False, tilt=False):
    """Newsroom-style label: solid pill, caps, tight. Returns its width."""
    from PIL import ImageFont
    f = ImageFont.truetype(str(FONTS / "inter-700.ttf"), size)
    t = text.upper()
    w = d.textlength(t, font=f) + size * 1.2
    h = size * 1.7
    x0 = x - w if anchor_right else x
    d.rounded_rectangle([x0, y - h / 2, x0 + w, y + h / 2], 6, fill=fill or _ACCENT)
    d.text((x0 + size * .6, y), t, font=f, fill=ink, anchor="lm")
    return w


def _footer(d, W, H, M, y, size=24):
    """Bottom strip on every card: DECODED sticker + tagline, site on the right."""
    from PIL import ImageFont
    _sticker(d, M, y, TAGLINE, size=size - 4)
    d.text((W - M, y), "stocksplain.app", font=ImageFont.truetype(str(FONTS / "inter-700.ttf"), size + 6), fill=_INK, anchor="rm")


def card(moves: list[dict], label: str, path: Path, n: int = 3) -> bool:
    """The daily 'Why stocks moved' card, 1200×675 (X's 16:9), top n moves with their one-line reason."""
    if not moves:
        return False
    from PIL import ImageFont
    W, H = 1200, 675
    im, d, M = _canvas(W, H)
    bold, med = FONTS / "inter-700.ttf", FONTS / "inter-500.ttf"
    w = _sticker(d, M, 142, "Market movers", size=22, fill=_DOWN if moves[0]["change_pct"] < 0 else _UP)
    d.text((M + w + 16, 142), label.upper(), font=ImageFont.truetype(str(bold), 22), fill=_MUTED, anchor="lm")
    name_f, why_f = ImageFont.truetype(str(FONTS / "fraunces-800.ttf"), 40), ImageFont.truetype(str(med), 26)
    rows = moves[:n]
    top, step = 190, (H - 190 - 90) // max(1, len(rows))
    for i, m in enumerate(rows):
        y = top + i * step
        if i:
            d.line([(M, y - 14), (W - M, y - 14)], fill=(44, 44, 42), width=2)
        d.text((M, y + 26), _short(f"{m['name']}", 30), font=name_f, fill=(255, 255, 255), anchor="ls")
        d.text((M + d.textlength(_short(m["name"], 30), font=name_f) + 14, y + 26), m["symbol"],
               font=ImageFont.truetype(str(med), 26), fill=_MUTED, anchor="ls")
        _chip(d, W - M, y + 12, m["change_pct"], anchor_right=True)
        d.text((M, y + 70), _short(m["reason"]["title"], 72), font=why_f, fill=_MUTED, anchor="ls")
    d.line([(M, H - 78), (W - M, H - 78)], fill=(44, 44, 42), width=2)
    _footer(d, W, H, M, H - 40, size=22)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, "JPEG", quality=84, optimize=True, progressive=True)
    return True


def ig_card(moves: list[dict], label: str, path: Path, n: int = 4) -> bool:
    """The same daily card for Instagram: 1080×1350 portrait (4:5, the biggest a feed post can be), up to n moves,
    each reason on up to two lines."""
    if not moves:
        return False
    import textwrap
    from PIL import ImageFont
    W, H = 1080, 1350
    im, d, M = _canvas(W, H)
    bold, med = FONTS / "inter-700.ttf", FONTS / "inter-500.ttf"
    w = _sticker(d, M, 162, "Market movers", size=24, fill=_DOWN if moves[0]["change_pct"] < 0 else _UP)
    d.text((M + w + 16, 162), label.upper(), font=ImageFont.truetype(str(bold), 24), fill=_MUTED, anchor="lm")
    d.text((M, 250), "Why stocks moved", font=ImageFont.truetype(str(FONTS / "fraunces-800.ttf"), 76), fill=(255, 255, 255), anchor="ls")
    name_f, why_f, sym_f = (ImageFont.truetype(str(FONTS / "fraunces-800.ttf"), 46), ImageFont.truetype(str(med), 30),
                            ImageFont.truetype(str(med), 28))
    rows = moves[:n]
    top, bottom = 310, H - 130
    step = (bottom - top) // max(1, len(rows))
    for i, m in enumerate(rows):
        y = top + i * step
        if i:
            d.line([(M, y), (W - M, y)], fill=(44, 44, 42), width=2)
        name = _short(m["name"], 24)
        if i == 0 and len(rows) > 1:
            _sticker(d, W - M, y + 104, "Biggest move", size=18, fill=(44, 44, 42), ink=_INK, anchor_right=True)
        d.text((M, y + 70), name, font=name_f, fill=(255, 255, 255), anchor="ls")
        d.text((M + d.textlength(name, font=name_f) + 14, y + 70), m["symbol"], font=sym_f, fill=_MUTED, anchor="ls")
        _chip(d, W - M, y + 56, m["change_pct"], size=30, anchor_right=True)
        n_chars = 104
        while len(textwrap.wrap(_short(m["reason"]["title"], n_chars), 50)) > 2:  # end on "…", never mid-thought
            n_chars -= 6
        for j, line in enumerate(textwrap.wrap(_short(m["reason"]["title"], n_chars), 50)):
            d.text((M, y + 122 + j * 42), line, font=why_f, fill=_MUTED, anchor="ls")
    d.line([(M, H - 110), (W - M, H - 110)], fill=(44, 44, 42), width=2)
    _footer(d, W, H, M, H - 60, size=26)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, "JPEG", quality=86, optimize=True, progressive=True)
    return True


def ig_caption(moves: list[dict], label: str, n: int = 4) -> str:
    """Instagram caption: links don't work in captions, so 'link in bio'; company names instead of cashtags; a few
    broad tags plus the day's topics. Same facts as the card, no tips."""
    rows = moves[:n]
    lines = [hook(rows[0], label, rows).replace(f"${rows[0]['symbol']}", rows[0]["name"]), ""]
    for m in rows:
        lines.append(f"{'📈' if m['change_pct'] >= 0 else '📉'} {m['name']} ({m['symbol']}) {_pct(m['change_pct'])}: {_short(m['reason']['title'], 120)}")
    tags = ["#stocks", "#stockmarket", "#investing", "#investingforbeginners"] + [t.lower() for t in hashtags(rows, 3)]
    lines += ["", f"📰 {TAGLINE}. Every move + the news around it, free on stocksplain.app (link in bio) 🔗",
              "", " ".join(dict.fromkeys(tags))]
    return "\n".join(lines)[:2100]


def stock_card(m: dict, path: Path):
    """Link-preview image for a stock's page (1200×630): 'Why did Micron stock fall?' + the move + the news."""
    from PIL import ImageFont
    from digest.share import _fit
    W, H = 1200, 630
    im, d, M = _canvas(W, H)
    up = m["change_pct"] >= 0
    w = _sticker(d, M, 150, "Why it moved", size=22, fill=_UP if up else _DOWN)
    d.text((M + w + 16, 150), m["symbol"], font=ImageFont.truetype(str(FONTS / "inter-700.ttf"), 24), fill=_MUTED, anchor="lm")
    font, lines = _fit(d, f"Why did {m['name']} stock {'rise' if up else 'fall'}?", FONTS / "fraunces-800.ttf", W - 2 * M, 2, (64, 58, 52))
    y = 190
    for l in lines:
        d.text((M, y), l, font=font, fill=(255, 255, 255))
        y += int(font.size * 1.16)
    sub, slines = _fit(d, m["reason"]["title"], FONTS / "inter-500.ttf", W - 2 * M, 2, (30, 27))
    y += 16
    for l in slines:
        d.text((M, y), l, font=sub, fill=_MUTED)
        y += int(sub.size * 1.4)
    d.line([(M, H - 92), (W - M, H - 92)], fill=(44, 44, 42), width=2)
    _chip(d, M, H - 46, m["change_pct"])
    d.text((W - M, H - 46), "Decoded on stocksplain.app →", font=ImageFont.truetype(str(FONTS / "inter-500.ttf"), 26), fill=_INK, anchor="rm")
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, "JPEG", quality=82, optimize=True, progressive=True)


# Topic hashtags, matched to the news behind the day's moves (first match per rule; at most 2 per post).
# X shows hashtag-stuffed posts to fewer people, and tagging unrelated trends breaks its rules, so: few, relevant only.
HASHTAGS = [
    (r"earnings|guidance|outlook|quarter|results|revenue|profit", "#Earnings"),
    (r"\bfed\b|federal reserve|rate (cut|hike)|interest rate|powell|fomc", "#Fed"),
    (r"inflation|\bcpi\b|prices rose", "#Inflation"),
    (r"chip|semiconductor|nvidia|micron|tsmc|broadcom|memory", "#Semiconductors"),
    (r"\bai\b|artificial intelligence|openai|anthropic|gemini|data cent", "#AI"),
    (r"\boil\b|crude|opec|energy|gas prices", "#Oil"),
    (r"bitcoin|crypto|coinbase|ethereum", "#Bitcoin"),
    (r"drug|fda|trial|pharma|biotech|weight.loss", "#Biotech"),
    (r"tariff|trade war|export control|sanction", "#Tariffs"),
    (r"bank|lender|jpmorgan|citigroup|wells fargo", "#Banks"),
    (r"merger|acquire|acquisition|takeover|deal to buy", "#MergersAndAcquisitions"),
]


def hashtags(moves: list[dict], limit: int = 2) -> list[str]:
    import re
    found = []
    for m in moves:
        text = f"{m['name']} {m['reason']['title']} {m['reason'].get('text', '')}".lower()
        for pat, tag in HASHTAGS:
            if tag not in found and re.search(pat, text):
                found.append(tag)
                break  # one theme per stock, so two stocks can bring two different topics
    return (found or ["#StockMarket"])[:limit]


def hook(m: dict, label: str, moves: list[dict] | None = None) -> str:
    """First line. Catchy but always true: curiosity about a real number, never promises or tips.
    Rotates by date (same line in the admin preview and the real post) so the feed doesn't repeat itself."""
    moves = moves or [m]
    pct = abs(m["change_pct"])
    big = pct >= 5
    verb = ("jump" if big else "rise") if m["change_pct"] >= 0 else ("drop" if big else "fall")
    past = ("jumped" if big else "rose") if m["change_pct"] >= 0 else ("dropped" if big else "fell")
    when = "today" if label == "today" else label
    spx = None if m.get("vs_market") is None else m["change_pct"] - m["vs_market"]
    options = [
        f"{m['name']} {past} {pct:.0f}% {when}. Here's what was in the news 👇",
        f"{m['name']} {past} {pct:.0f}% {when}. The headlines that day 👇",
        f"${m['symbol']} {_pct(m['change_pct'])} {when}. No hype, just the news around it 👇",
    ]
    if len(moves) >= 3:
        options.append(f"The biggest stock moves {when}, and the news around each 👇")
    if spx is not None and abs(m["change_pct"]) - abs(spx) >= 3:
        options.append(f"The S&P 500 moved {_pct(spx)} {when}. These stocks moved way more 👇")
    key = sum(map(ord, str(m.get("date") or label)))
    return options[key % len(options)]


def _one_cashtag(text: str) -> str:
    """X rejects posts with more than one cashtag: keep the first $SYM, write the rest as plain tickers."""
    import re
    seen = []
    def keep(m):
        seen.append(m)
        return m.group(0) if len(seen) == 1 else m.group(1)
    return re.sub(r"\$([A-Z]{1,6})\b", keep, text)


def x_len(text: str) -> int:
    """Length as X counts it: most Latin text and punctuation weigh 1, everything else (emoji, CJK…) weighs 2."""
    import unicodedata
    light = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))
    return sum(1 if any(a <= ord(c) <= b for a, b in light) else 2 for c in unicodedata.normalize("NFC", text))


def post_text(moves: list[dict], label: str, n: int = 3) -> str:
    """≤280 characters, no URL (a link makes an X post cost ~13× more). Hook question + cashtags + 1–2 topic hashtags."""
    rows = moves[:n]
    tags = " ".join(hashtags(moves[:n]))
    width = 70
    while True:
        lines = [hook(rows[0], label, rows), ""]
        for m in rows:
            lines.append(f"{'📈' if m['change_pct'] >= 0 else '📉'} ${m['symbol']} {_pct(m['change_pct'])}: {_short(m['reason']['title'], width)}")
        lines += ["", f"{TAGLINE}. {tags}"]
        text = _one_cashtag("\n".join(lines))
        if x_len(text) <= 280:
            return text
        if width > 48:      # first shorten the reasons a little, then drop the smallest move
            width -= 11
        elif len(rows) > 1:
            rows, width = rows[:-1], 70
        else:
            while x_len(text) > 279:
                text = text[:-1]
            return text + "…"


def reddit_reply(m: dict, url: str, date_label: str) -> str:
    """A helpful, paste-ready reply for a 'why is X down?' thread. Value first; the link is a footnote."""
    up = m["change_pct"] >= 0
    vs = m.get("vs_market")
    rel = "" if vs is None or abs(vs) < .5 else f" ({abs(vs):.1f} points {'better' if vs > 0 else 'worse'} than the S&P 500)"
    r = m["reason"]
    lines = [f"{m['name']} {'rose' if up else 'fell'} {abs(m['change_pct']):.1f}% on {date_label}{rel}.",
             "", f"The main news around the move: {r['title']}" + (f". {r['text']}" if r.get("text") and r["text"] != r["title"] else "")]
    if r.get("why"):
        lines += ["", f"Why it matters: {r['why']}"]
    srcs = [h.get("source") for h in r.get("links", []) if h.get("source")]
    if srcs:
        lines += ["", "Sources: " + ", ".join(srcs[:3])]
    lines += ["", f"I keep a log of every {m['symbol']} move and the news around it here: {url}", "(Context, not advice.)"]
    return "\n".join(lines)


# ---------- X (Twitter) API: OAuth 2.0 user context ----------
# Apps created after Dec 1, 2026 can't use OAuth 1.0a user keys. The owner approves the app once (python -m digest.x_auth),
# which stores a refresh token in the Supabase Vault ("x_refresh_token"). Each post trades it for a short-lived access
# token; X rotates the refresh token every time, so the new one is saved back to the Vault before anything is posted.
TOKEN_URL = "https://api.x.com/2/oauth2/token"
SCOPES = "tweet.read tweet.write users.read media.write offline.access"
VAULT_NAME = "x_refresh_token"


def _client() -> tuple[str, str] | None:
    cid, sec = (os.environ.get("X_CLIENT_ID") or "").strip(), (os.environ.get("X_CLIENT_SECRET") or "").strip()
    return (cid, sec) if cid and sec else None


def vault_get(conn) -> str | None:
    row = conn.execute("select decrypted_secret from vault.decrypted_secrets where name = %s", (VAULT_NAME,)).fetchone()
    return row[0] if row else None


def vault_put(conn, token: str):
    row = conn.execute("select id from vault.secrets where name = %s", (VAULT_NAME,)).fetchone()
    if row:
        conn.execute("select vault.update_secret(%s, %s)", (row[0], token))
    else:
        conn.execute("select vault.create_secret(%s, %s, %s)", (token, VAULT_NAME, "X (Twitter) OAuth 2.0 refresh token for daily posts"))


def token_request(data: dict, client: tuple[str, str]) -> dict:
    import httpx
    r = httpx.post(TOKEN_URL, data=data, auth=client, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"X token endpoint {r.status_code}: {r.text[:200]}")
    return r.json()


def post_to_x(text: str, image: Path, access_token: str) -> str:
    """Upload the image, then post. Returns the new post's id. Raises on any API error."""
    import httpx
    auth = {"Authorization": f"Bearer {access_token}"}
    r = httpx.post("https://api.x.com/2/media/upload", headers=auth, timeout=60,
                   files={"media": (image.name, image.read_bytes(), "image/jpeg")}, data={"media_category": "tweet_image"})
    if r.status_code >= 400:
        raise RuntimeError(f"X media upload {r.status_code}: {r.text[:200]}")
    body = r.json()
    media_id = (body.get("data") or {}).get("id") or body.get("media_id_string")
    r = httpx.post("https://api.x.com/2/tweets", headers=auth, timeout=60,
                   json={"text": text, **({"media": {"media_ids": [str(media_id)]}} if media_id else {})})
    if r.status_code >= 400:
        raise RuntimeError(f"X post {r.status_code}: {r.text[:200]}")
    return r.json()["data"]["id"]


def run_post(dry_run: bool = False) -> str:
    """Post today's card once, after the close. Every 'skip' is quiet and safe; it never blocks the price job."""
    from digest import hours
    now = dt.datetime.now(hours.NY)
    sess = hours.session(now.date()) if hasattr(hours, "session") else None
    if not sess or now < sess[1]:
        return "skip: not after today's close"
    day = now.date().isoformat()
    mark = MARKS / f"{day}.json"
    if mark.exists():
        return "skip: already posted today"
    latest = ROOT / "site" / "social" / "latest.json"
    if not latest.exists():
        return "skip: no card built"
    info = json.loads(latest.read_text())
    if info.get("date") != day or not info.get("text"):
        return "skip: today's card isn't ready"
    client, db = _client(), os.environ.get("SUPABASE_DB_URL")
    if not client or not db:
        return "skip: no X_CLIENT_ID/X_CLIENT_SECRET (post by hand from the admin page)"
    if dry_run:
        return "dry run: would post\n" + info["text"]
    import sys
    import psycopg
    sys.path.insert(0, str(ROOT))
    import migrate
    with psycopg.connect(migrate.db_url(), autocommit=True) as conn:
        refresh = vault_get(conn)
        if not refresh:
            return "skip: X not authorized yet (run: python -m digest.x_auth)"
        tok = token_request({"grant_type": "refresh_token", "refresh_token": refresh, "client_id": client[0]}, client)
        if tok.get("refresh_token"):
            vault_put(conn, tok["refresh_token"])  # X rotates it: save the new one before posting
    post_id = post_to_x(info["text"], ROOT / "site" / "social" / "latest.jpg", tok["access_token"])
    MARKS.mkdir(parents=True, exist_ok=True)
    mark.write_text(json.dumps({"date": day, "x_post_id": post_id, "text": info["text"]}, indent=1))
    return f"posted to X: {post_id}"


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT))
    try:
        print(run_post(dry_run="--dry-run" in sys.argv))
    except Exception as e:  # never fail the price job over a social post
        print(f"! X post failed: {type(e).__name__}: {str(e)[:200]}")
