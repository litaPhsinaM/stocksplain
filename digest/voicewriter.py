"""Human-sounding video scripts from verified facts only.

Why: a fill-in template ("X jumped Y%. Here's the news around it. Why it matters: ...") can't sound like a person who
loves markets. Real creators open with the twist, translate one term, say the counter-number, end on a date or a
question (research notes: docs/voice.md). So an AI writes the lines, and a strict gate checks them: every number and
every name must already be in the fact pack, banned phrases and advice words are refused, lengths are capped.
Any failure → None, and clips.py falls back to its template. The style rotates by date so days don't sound the same.
"""
from __future__ import annotations

import datetime as dt
import json
import re

from pydantic import BaseModel

STYLES = {
    "contrast": "Open with the tension between two facts (e.g. a customer's cost problem becoming the supplier's sale). "
                "Newsroom-friend energy.",
    "question": "Open with a plain-English question a smart friend would ask about this story, then answer it.",
    "numbers": "Open with 'Three numbers on <company>.' and walk through three numbers from the facts, each with what "
               "it means. Calm and precise.",
    "coffee": "Coffee-chat explainer: say the move, then what happened like you're telling a friend, translating the "
              "one piece of jargon in the story into everyday words.",
}

PROMPT = """You write the voice-over for a 35-second vertical video by Stocksplain ("The market, decoded"), which explains
why a stock was in the news on the day it moved. Audience: beginners, college students, people in software and finance.
Voice: a sharp, curious person who genuinely loves markets. Not an influencer, not a textbook, not a press release.

STYLE FOR TODAY: {style}

FACTS (the only facts you may use; do not add any company, person, place, number or date that is not here):
{facts}

Write five short parts. Total 70-95 words. Spoken sentences of 4-16 words; vary the length; one sentence of 6 words or
fewer somewhere.
- hook (max 14 words): the most interesting angle, not a dry "X rose Y%". Must name the company.
- move: the day's move in percent and the longer trend as the counter-number (e.g. one green day inside a red stretch).
- news: what happened, concretely, in plain words. If a term is jargon, translate it in a few words.
- meaning: why it matters, through a person or company with a problem, then the money. No abstract nouns.
- close: end on the dated thing to watch if the facts have one, else a genuine open question. Not "follow for more".

Hard rules:
- Never say or imply the news caused the move: no "because", "due to", "sent shares", "drove", "thanks to". Say "the
  same day", "around the news", "the headline that day".
- No advice or predictions: no buy, sell, should, will rise, price targets, "opportunity", "don't miss".
- Banned words: revenue visibility, headwinds, tailwinds, landscape, poised, robust, "it's worth noting", "in today's
  market", game-changer, massive, explodes, skyrocket, plummet, "to the moon", free, cheap, "let's dive in", "buckle up".
- No emoji, hashtags or URLs. Write numbers as digits with % (e.g. 7.9%, $8.5 billion). Say "Apple has said" style
  attributions for claims from one source.
- Every sentence must be specific to this story: if it still makes sense with another company swapped in, rewrite it.
"""


class Script(BaseModel):
    hook: str
    move: str
    news: str
    meaning: str
    close: str


BANNED = re.compile(
    r"\b(because|due to|sent (?:shares|the stock)|drove|thanks to|buy|sell|should|will (?:rise|fall|soar|jump|drop)|"
    r"price target|opportunity|don't miss|revenue visibility|headwinds?|tailwinds?|landscape|poised|robust|worth noting|"
    r"in today's market|game.?changer|massive|explod\w*|skyrocket\w*|plummet\w*|to the moon|free|cheap|dive in|buckle up|"
    r"guarantee\w*)\b|https?://|#|[\U0001F300-\U0001FAFF]", re.I)
MONTHS = {dt.date(2000, i, 1).strftime("%B") for i in range(1, 13)} | {dt.date(2000, i, 1).strftime("%b") for i in range(1, 13)}
OK_WORDS = {"I", "I'd", "I'm", "Stocksplain", "S", "P", "US", "U.S.", "AI", "CEO", "Wall", "Street", "Monday", "Tuesday",
            "Wednesday", "Thursday", "Friday", "Zoom", "Three", "One", "Two", "Next", "Nice", "Not", "No"}


def style_for(date: str, styles: list[str] | None = None) -> str:
    keys = styles or list(STYLES)
    return keys[dt.date.fromisoformat(date).toordinal() % len(keys)]


def facts(m: dict, when: str, chg3m: float | None, biggest: bool) -> dict:
    r = m.get("reason") or {}
    f = {"company": m["name"], "ticker": m["symbol"], "move_pct": round(m["change_pct"], 1),
         "day": "today" if when == "today" else when.replace("on ", ""),
         "headline": r.get("title"), "what_happened": r.get("text") or None,
         "other_reports": [f"{l.get('source')}: {l.get('title')}. {l.get('blurb') or ''}".strip()
                           for l in (r.get("links") or [])[:3]],
         "general_context": r.get("why") or None}
    if chg3m is not None:
        f["three_month_change_pct"] = round(chg3m, 1)
    if biggest:
        f["note"] = "biggest one-day move in three months"
    if m.get("vs_market") is not None:
        f["vs_sp500_points"] = round(m["vs_market"], 1)
    if m.get("next_earnings"):
        d = dt.date.fromisoformat(m["next_earnings"])
        f["next_earnings_expected_around"] = f"{d:%B} {d.day}"
    return {k: v for k, v in f.items() if v not in (None, [], "")}


def _nums(text: str) -> set[str]:
    out = set()
    for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
        n = n.replace(",", "")
        out.add(n)
        if "." in n:
            out.add(str(round(float(n))))          # 21.1 may be said as 21
    return out


def check(s: Script, fx: dict) -> list[str]:
    """Problems with a draft (empty = OK)."""
    blob = json.dumps(fx, ensure_ascii=False)
    allowed = _nums(blob) | {"1", "2", "3", "one", "three"}
    text = " ".join(s.model_dump().values())
    bad = []
    if hits := BANNED.findall(text):
        bad.append(f"banned: {hits[:3]}")
    if extra := sorted(_nums(text) - allowed):
        bad.append(f"numbers not in facts: {extra}")
    words = len(text.split())
    if not 55 <= words <= 110:
        bad.append(f"{words} words")
    if len(s.hook.split()) > 16:
        bad.append("hook too long")
    names = {w.rstrip(".,;:!?") for w in re.findall(r"(?<![.!?]\s)(?<!^)\b([A-Z][\w'&.-]+)", text)}
    unknown = [w for w in names if w not in OK_WORDS and w not in MONTHS and w.rstrip("'s") not in blob and w not in blob]
    if unknown:
        bad.append(f"names not in facts: {unknown[:4]}")
    if fx["company"].split()[0] not in s.hook and fx["ticker"] not in s.hook:
        bad.append("hook doesn't name the company")
    return bad


def write(m: dict, when: str, date: str, chg3m: float | None = None, biggest: bool = False, tries: int = 2) -> dict | None:
    """{'style', 'hook', 'move', 'news', 'meaning', 'close'} or None (caller uses the template)."""
    from digest import summarize
    fx = facts(m, when, chg3m, biggest)
    style = style_for(date, None if fx.get("next_earnings_expected_around") or "three_month_change_pct" in fx
                      else ["contrast", "question", "coffee"])
    prompt = PROMPT.format(style=STYLES[style], facts=json.dumps(fx, ensure_ascii=False, indent=1))
    for i in range(tries):
        try:
            s = summarize._generate(prompt + ("" if not i else f"\n\nYour last draft was rejected: {why}. Fix it."), Script)
        except Exception as e:
            print("  voicewriter: model failed:", str(e)[:120])
            return None
        why = check(s, fx)
        if not why:
            return {"style": style, **s.model_dump()}
        print(f"  voicewriter: draft rejected ({style}): {why}")
    return None
