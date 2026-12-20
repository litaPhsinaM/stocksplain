from digest.moves import lesson_for, names_for, spark_path, why_moved


def _mkt(companies, spx=1.0):
    return {"indices": [{"symbol": "^GSPC", "change_pct": spx}], "companies": companies, "movers": {}}


def test_names_strip_suffixes():
    assert names_for("MU", "Micron Technology, Inc.") == ["Micron"]  # 2-letter tickers are too ambiguous to match
    assert "Amazon" in names_for("AMZN", "Amazon.com, Inc.")
    assert "JPMorgan" in names_for("JPM", "JP Morgan Chase & Co.")


def test_topic_beats_headline_and_small_moves_skipped():
    hot = {"topics": [{"title": "Micron outlook disappoints", "explanation": "Micron guided lower. More text here.",
                       "why_it_matters": "Bellwether.", "tickers": ["MU"], "headline_ids": []}], "headlines": {}}
    m = _mkt([{"symbol": "MU", "name": "Micron Technology, Inc.", "change_pct": -6.2, "price": 1},
              {"symbol": "KO", "name": "Coca-Cola Company (The)", "change_pct": 0.6, "price": 1}])
    out = why_moved(m, [hot], [])
    assert [x["symbol"] for x in out] == ["MU"]
    assert out[0]["reason"]["kind"] == "topic" and out[0]["lesson"] == "l18"
    assert round(out[0]["vs_market"], 1) == -7.2


def test_no_news_means_no_card():
    m = _mkt([{"symbol": "TSLA", "name": "Tesla, Inc.", "change_pct": 4.6, "price": 1}])
    assert why_moved(m, [{"topics": [], "headlines": {}}], []) == []


def test_podcast_point_needs_company_as_subject():
    item = {"id": "ep1", "source_name": "Pod", "summary": {"key_points": [
        {"point": "Major banks including JP Morgan Chase and Citigroup face AI cyberattacks.", "why_it_matters": "x"}]}}
    m = _mkt([{"symbol": "C", "name": "Citigroup, Inc.", "change_pct": 2.1, "price": 1}])
    assert why_moved(m, [None], [item]) == []
    item["summary"]["key_points"][0]["point"] = "Citigroup said it will cut 5% of jobs."
    assert why_moved(m, [None], [item])[0]["reason"]["kind"] == "podcast"


def test_ticker_match_is_case_sensitive():
    hot = {"topics": [], "headlines": {"h1": {"title": "A meta-analysis of diets", "source": "X", "url": "u"}}}
    m = _mkt([{"symbol": "META", "name": "Meta Platforms, Inc.", "change_pct": 3, "price": 1}])
    # 'Meta' (the cleaned name) still matches case-insensitively, but not inside 'meta-analysis'
    assert why_moved(m, [hot], []) == []


def test_lesson_rules_and_spark():
    assert lesson_for("Fed signals rate cut") == "l13"
    assert lesson_for("Company wins a big contract") == "l09"
    assert spark_path([1]) == "" and spark_path([1, 2, 3]).startswith("M0.0,")
