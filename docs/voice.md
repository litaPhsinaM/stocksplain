# Stocksplain voice guide (from research on finance creators + newsletters, Dec 27, 2026)

Sources studied: Humphrey Yang, Kyla Scanlon, Morning Brew social, Company Man, Brian Feroldi (video);
Sherwood/Snacks, The Daily Upside, Ben Carlson, Morgan Housel, Matt Levine, Stratechery, Finimize (writing);
FINRA/SEC finfluencer guidance (compliance).

## Who we sound like
A sharp, curious friend who loves markets. Not an influencer (no hype, no urgency), not a textbook, not a press release.

## Script shape (35–45 s short)
1. **Hook (≤14 words):** the twist or tension, not "X rose Y%". e.g. "Apple says memory chips are getting expensive.
   Then it signs an 8.5 billion dollar deal for them." The number can sit on screen.
2. **The move + counter-number:** "Micron jumped 7.9%. Even so, it's still down 21% over three months."
3. **What happened, in plain words,** translating one piece of jargon ("the modem, the part of a phone that talks to
   cell towers").
4. **Why it matters through a person/company with a problem**, then the money. Optional: ONE related line if it truly
   adds (same-week policy news, a rival's deal). Don't cram.
5. **Close on a date or a real question** ("Next checkpoint: earnings, around March 24th"), then the follow line.

## Rules
- One number per beat, always with a comparison (vs 3 months, vs the S&P, vs a rival, rarity).
- Short spoken sentences, varied length, one ≤6-word sentence. Read it aloud.
- Opinions about the STORY, never the TRADE. Always say the downside/counter-number. Attribute ("Apple has said").
- Never imply cause: no "because / due to / sent shares / drove". Say "the same day", "around the news".
- Banned: revenue visibility, headwinds/tailwinds, landscape, poised, robust, "it's worth noting", "in today's
  market", game-changer, massive, explodes, skyrocket, plummet, to the moon, free/cheap, "let's dive in", fixed labels
  like "Here's the news around it / Why it matters:" every day.
- Template-smell test: if a sentence still works with another company swapped in, rewrite it.
- Rotate hook styles (contrast, question, "three numbers on X", coffee-chat explainer); don't repeat within 3 days.

## Formats beyond daily movers (rotate through the week)
Insider Watch (SEC Form 4, `digest/insiders.py`) · Big Money Moves (13F, quarterly, next by Feb 14) · Capitol Trades
(STOCK Act disclosures, 45-day delay) · Deal Desk (M&A, big contracts) · Week Ahead (Mondays: earnings/Fed/data dates)
· Explainer tied to the news (short squeeze, buybacks, 10b5-1 plans). Report what the filing says, teach what it
means, never "copy this trade".

## Daily session (owner online ~2–3 pm PT)
1. `scripts/auto_post.py` has already made the template video + `data/insiders/<date>.json`.
2. Research agent (general-purpose, web) on the 2–3 best candidates: what happened in detail (2+ sources), backstory,
   who wins/loses, dated what's-next. Facts with URLs only.
3. Claude writes the script with this guide → `clips.render_story(..., voice=[...], ordered=True)` → preview → owner OK
   → post (IG API; YouTube + TikTok via Chrome).
Note: Gemini flash drafts (`digest/voicewriter.py`) passed the fact gate but read poorly and once reversed who paid
whom, so the session writes the script; voicewriter is a fallback experiment only.
