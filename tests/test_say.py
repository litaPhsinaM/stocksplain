import pytest
from digest.say import lint, ordinal, spoken

@pytest.mark.parametrize("src,want", [
    ("ASML fell 3.1 percent on Dec 23.", "ASML fell 3.1 percent on December 23rd."),
    ("on Dec. 1", "on December 1st"), ("Nov 22", "November 22nd"), ("Dec 11", "December 11th"),
    ("on December 3", "on December 3rd"), ("Sep 30", "September 30th"),
    ("up 3.1%", "up 3.1 percent"), ("−2%", "2 percent"),
    ("$1,365.01", "1,365 dollars"), ("a $8.5 billion deal", "an 8.5 billion dollar deal"), ("a $2B buyback", "a 2 billion dollar buyback"),
    ("$300 million", "300 million dollars"), ("$40", "40 dollars"), ("a $2.5B deal", "a 2.5 billion dollar deal"),
    ("worse than the S&P 500", "worse than the es-and-pee 500"), ("the S and P 500 this year", "the es-and-pee 500 this year"), ("U.S. tariffs", "U S tariffs"),
    ("Q3 earnings", "third quarter earnings"), ("Apple vs. Samsung", "Apple versus Samsung"),
    ("On stocksplain.app", "On stocksplain dot app"), ("NVIDIA rose", "Nvidia rose"),
    ("merger with TAE Technologies", "merger with T A E Technologies"), ("KSM approval", "K S M approval"),
    ("the FTC sues", "the FTC sues"),
    ("$1,720 → $1,365", "1,720 dollars to 1,365 dollars"),
])
def test_spoken(src, want):
    assert spoken(src) == want

def test_ordinals():
    assert [ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 31)] == \
        ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "23rd", "31st"]

def test_may_and_march_words_untouched():
    assert spoken("Stocks may 2 percent") == "Stocks may 2 percent"   # 'may' only becomes a date as 'May 2'? keep words
    assert spoken("prices march higher") == "prices march higher"

def test_lint_flags_unknown_caps_and_passes_clean_lines():
    assert lint("ASML fell 3.1 percent on Dec 23.") == []
    assert any("XYZQ" in i for i in lint("XYZQ jumped"))

def test_real_scripts_are_clean():
    """Every line the video engine can produce for a recent day must pass the check."""
    import json, pathlib
    from digest import clips
    days = sorted(pathlib.Path("assets/social").glob("*/moves.json"))[-3:]
    if not days:
        pytest.skip("no backfill data")
    for f in days:
        moves = json.loads(f.read_text())
        pairs, _ = clips.story(clips.story_moves(moves) or moves, "x", "on Dec 23")
        for _, line in pairs:
            bad = [i for i in lint(line) if not i.startswith("spell-out")]
            assert not bad, (f.parent.name, line, bad)

def test_clean_name_listing_suffixes():
    from digest.moves import clean_name
    assert clean_name("COMPASS Pathways - American Depositary Shares") == "COMPASS Pathways"
    assert clean_name("Anthropic PBC") == "Anthropic"
    assert clean_name("ASML N V - New York Registry Shares") == "ASML"
