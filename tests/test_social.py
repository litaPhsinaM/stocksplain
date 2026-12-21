from digest import social

MOVES = [{"symbol": "MU", "name": "Micron", "change_pct": -6.2, "vs_market": -7.7, "date": "2026-12-18",
          "reason": {"title": "Micron earnings and outlook weigh on AI-driven tech rally", "text": "Strong revenue, weak outlook.",
                     "why": "Micron is a bellwether for AI chips.", "links": [{"source": "CNBC", "url": "u"}]}}] * 4


def test_post_fits_and_has_no_link():
    t = social.post_text(MOVES, "today")
    assert len(t) <= 280 and "http" not in t and ".app" not in t and "$MU −6.2%" in t


def test_reddit_reply_answers_first_and_says_not_advice():
    r = social.reddit_reply(MOVES[0], "https://stocksplain.app/stocks/MU.html", "Dec 18")
    assert r.startswith("Micron fell 6.2% on Dec 18 (7.7 points worse than the S&P 500).")
    assert r.index("Why it matters") < r.index("https://") and "not advice" in r


def test_no_client_keys_means_no_post(monkeypatch):
    monkeypatch.delenv("X_CLIENT_ID", raising=False)
    monkeypatch.delenv("X_CLIENT_SECRET", raising=False)
    assert social._client() is None


def test_refresh_token_is_saved_before_posting(monkeypatch, tmp_path):
    """X rotates refresh tokens on every use: losing the new one would lock the app out."""
    calls = []

    class Conn:
        def execute(self, sql, args=()):
            calls.append(sql.split()[1] if sql.startswith("select vault") else sql[:30])
            class R:
                def fetchone(self_inner):
                    return ("old-token",) if "decrypted_secret" in sql else ("id-1",)
            return R()
    social.vault_put(Conn(), "new-token")
    assert calls[-1].startswith("vault.update_secret")


def test_hook_and_relevant_hashtags():
    t = social.post_text(MOVES, "today")
    assert "6" in t.splitlines()[0] and t.splitlines()[0].endswith("👇")
    assert "#Earnings" in t and t.count("#") <= 2 and len(t) <= 280


def test_fallback_hashtag_when_no_theme():
    m = [{**MOVES[0], "name": "Acme", "symbol": "ACME", "reason": {"title": "Acme names a new chief", "text": ""}}]
    assert social.hashtags(m) == ["#StockMarket"]


def test_hooks_rotate_by_day_and_stay_factual():
    seen = set()
    for d in ("2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"):
        line = social.hook({**MOVES[0], "date": d}, "today", MOVES[:3])
        seen.add(line)
        assert "guarantee" not in line.lower() and "money" not in line.lower()
    assert len(seen) >= 3
