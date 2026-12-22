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


def test_roundups_and_passing_mentions_are_ignored():
    m = _mkt([{"symbol": "META", "name": "Meta Platforms, Inc.", "change_pct": 3, "price": 1},
              {"symbol": "LEN", "name": "Lennar Corporation", "change_pct": 4, "price": 1},
              {"symbol": "CENT", "name": "Central Garden & Pet Company", "change_pct": 3, "price": 1}])
    heads = [{"title": "Google launches Gemini agent to compete with Meta, OpenAI", "source": "A", "url": "u1"},
             {"title": "Stocks making the biggest moves Thursday: Lennar, Nvidia & more", "source": "B", "url": "u2"},
             {"title": "Pablo Hernández de Cos set to lead European Central Bank", "source": "C", "url": "u3"}]
    assert why_moved(m, [{"topics": [], "headlines": {}, "latest": heads}], []) == []


def test_tagged_story_belongs_to_its_tickers():
    hot = {"topics": [{"title": "Micron secures supply deal with Apple", "explanation": "x.", "why_it_matters": "",
                       "tickers": ["MU"], "headline_ids": []}], "headlines": {}}
    m = _mkt([{"symbol": "AAPL", "name": "Apple Inc.", "change_pct": 3, "price": 1}])
    assert why_moved(m, [hot], []) == []


def test_bare_ticker_words_and_employers_do_not_match():
    m = _mkt([{"symbol": "LNG", "name": "Cheniere Energy, Inc.", "change_pct": 3, "price": 1},
              {"symbol": "DB", "name": "Deutsche Bank AG", "change_pct": -3, "price": 1}])
    item = {"id": "e", "source_name": "P", "summary": {"key_points": [
        {"point": "US LNG suppliers are benefiting from disruptions.", "why_it_matters": "x"},
        {"point": "Binky Chadha of Deutsche Bank set a 9,000 target.", "why_it_matters": "x"}]}}
    assert why_moved(m, [None], [item]) == []
    hot = {"topics": [], "headlines": {}, "latest": [{"title": "Cheniere (LNG) jumps on export deal", "source": "A", "url": "u"}]}
    assert why_moved(m, [hot], [])[0]["symbol"] == "LNG"


def test_works_with_no_ai_output_at_all():
    """Gemini down all day: no hot topics, no podcast summaries, only the hourly RSS headlines."""
    m = _mkt([{"symbol": "MU", "name": "Micron Technology, Inc.", "change_pct": -6.2, "price": 1}])
    fresh = {"topics": [], "headlines": {}, "latest": [{"title": "Micron slides after weak outlook", "source": "X", "url": "u"}]}
    out = why_moved(m, [None, fresh, None], [])
    assert out and out[0]["reason"]["kind"] == "headline"


def test_headline_against_the_move_is_skipped():
    """Dec 16: NVDA +3.4% was paired with 'Nvidia stock plunges…' (another day's news)."""
    from digest.moves import _contradicts
    assert _contradicts("Nvidia stock plunges amid CEO scandal", 3.4)
    assert not _contradicts("Nvidia stock plunges amid CEO scandal", -3.4)
    assert _contradicts("Oracle shares gain after strong cloud sales", -2.0)
    assert not _contradicts("Micron secures $8.5 billion memory supply deal with Apple", -6.0)  # no direction word
