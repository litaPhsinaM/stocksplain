# Stocksplain brand (all posts, carousels, videos)

- **Name / tagline:** Stocksplain · "The market, decoded". Vibe: sharp newsroom. Audience: students + young professionals.
- **Wording:** facts from the data only. Say "in the news" / "the news around it", never "because" / "behind it"
  unless the source states the cause. Always "context, not proof of the cause". Education, never advice.
- **Colours:** dark green-black background, brand green `#5cc0a2`, up green, down red; topic accents from `digest/themes.py`.
- **Type:** Fraunces (serif) headlines, sans for UI and numbers. Caps "stickers" (pills) for labels:
  MARKET MOVERS, IN THE NEWS, LEARN THE TERM, THE MARKET, DECODED.
- **Pictures:** simple illustrations through the retro print filter (`themes.retro`); never photoreal fakes, no logos/people.
- **Every piece ends with:** logo, "The market, decoded", stocksplain.app.

## Daily outputs
| Where | What | How |
|---|---|---|
| X | text post + card, ≤280 (X-weighted) | auto after close (`digest/social.py`) |
| Instagram | carousel (or single card on thin days) | auto after close (`digest/instagram.py`) |
| TikTok / Reels / Shorts | short.mp4 (+ long.mp4 on rich days) | `scripts/daily_pack.py`, owner uploads |

## Video formats (`digest/clips.py` `render_story`)
- Scenes: hook → 3-month chart → in the news → (more stories) → learn the term → end card.
- Each scene lasts as long as its voice line, with a minimum so animations finish; end card holds while music fades.
- Voice: local Kokoro (`digest/voice.py`). Music: `assets/music/` (Pixabay licence, git-ignored, see SOURCES.txt),
  picked by topic, ~26 dB under the voice and ducked while it speaks.
