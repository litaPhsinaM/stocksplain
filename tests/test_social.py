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


def test_oauth_signature_matches_x_docs_example():
    # The worked example from X's "Creating a signature" documentation
    keys = {"api_key": "xvz1evFS4wEEPTGEFPHBog", "api_secret": "kAcSOqF21Fu85e7zjz7ZN2U4ZRhfV3WpwPAoE3Z7kBw",
            "access_token": "370773112-GmHxMAgYyLbNEtIKZeRNFsMKPR9EyMZeS9weJAEb",
            "access_secret": "LswwdoUaIvS8ltyTt5jkRh4J50vUPVVHtR2YPi5kE"}
    h = social._oauth_header("POST", "https://api.twitter.com/1.1/statuses/update.json", keys,
                             {"include_entities": "true", "status": "Hello Ladies + Gentlemen, a signed OAuth request!"},
                             nonce="kYjzVBB8Y0ZFabxSWbWovY3uYSQ2pTgmZeNu2VS4cg", ts="1318622958")
    assert 'oauth_signature="hCtSmYh%2BiHYCEqBWrE7C7hYmtUk%3D"' in h


def test_no_keys_means_no_post(monkeypatch):
    for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET"):
        monkeypatch.delenv(k, raising=False)
    assert social._keys() is None
