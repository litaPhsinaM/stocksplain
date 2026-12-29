# Stocksplain mascot: research, brief, to-do

Started Dec 28, 2026. The owner wants a cool, likeable **talking** host that clearly belongs to a stock page.
Direction from the owner:
- an animal, a nerdy guy or a robot
- glasses were a good touch
- a suit, like a New York finance bro
- not random

## What we learned (research)
- **Names to avoid (already owned or carrying baggage):**
  - Owl: Duolingo, also an education app, so we'd look like a copy.
  - Bull: Merrill Lynch.
  - Ape: WallStreetBets meme culture, too gamble-y for us.
  - Wolf: Wolf of Wall Street (greed, fraud).
  - Top hat + monocle: the Monopoly man (trademark).
  - Raccoon: yhcet already has CACHE.
  - Bear: means "falling market" in finance, so it's a bad omen as a daily host.
- **What makes a mascot liked:**
  - a clear personality (cocky but charming works)
  - big readable eyes
  - one signature item
  - a silhouette you'd know at thumbnail size
  - playful, slightly daft, and never preachy
- **Talking hosts need:**
  - a face built for mouth shapes (Rhubarb A–F, X)
  - blinks
  - 3–4 poses
  - a voice that matches the look
- **Finance-bro uniform (instantly recognised):**
  - fleece / Patagonia-style vest over a button-down
  - slick hair
  - an AirPod
  - coffee
  - a Bloomberg-style terminal

  Keep it a playful nod, not a logo copy.

## Brief (what the mascot must do)
1. Read as "stocks / Wall Street" in one glance, and look different from every other finance account.
2. Talk on camera: mouth shapes, blinks, small head bob. It sits bottom-left with a speech bubble as the caption, outside the platform UI zones.
3. Show the move: its tie / pocket square / screen goes green on up days and red on down days.
4. Personality: a smart, dry, slightly cocky NY trader who explains, never hypes. Fireship-style deadpan, education not advice.
5. Drawn in code (Pillow), so it looks identical everywhere: videos, avatar, site, stickers.
6. Premium look: limited palette (our dark green, cream, accent green/red), thick clean outlines.

## Shortlist to sketch
- **A. Frenchie / bulldog trader:**
  - French bulldog, round tortoiseshell glasses, fleece vest over a blue shirt, AirPod
  - Bulldog nods to "bull" without being one
  - Very memeable and likeable
- **B. Fox analyst:**
  - Slick fox, thin gold glasses, navy suit, slicked-back fur
  - Clever and sly, "knows the street"
- **C. Nerdy quant guy:**
  - Human, big round glasses, messy hair, vest, a mug that says nothing
  - Most relatable, easiest to voice
- **D. TickerBot:**
  - A small retro trading-terminal robot in a suit jacket; its screen face shows eyes, and the chart on big moves
  - Most "stock page", and a robot voice is easy
- Wildcards:
  - **Whale:** "big money" slang, a whale in a suit
  - **Hawk:** Fed-talk, sharp, glasses

## To-do
1. [x] Research what's taken and what works.
2. [x] Code four busts (A–D) in one flat style. Each needs: neutral, talking mouth, unimpressed (red day), pleased (green day).
3. [ ] Put each into a real video frame (bottom-left, speech-bubble caption) and show the owner. The owner picks one.
4. [ ] Polish the pick:
   - full mouth set A–F + X
   - blink
   - 4 poses (idle, point, shrug, facepalm)
   - green/red accent
   - head bob
5. [ ] Voice: pick a Kokoro voice that fits, with a light ffmpeg touch if needed. The owner approves it.
6. [ ] Lip-sync with Rhubarb (as in yhcet), and wire the character into `digest/clips.py` as an optional layer.
7. [ ] Brand kit: avatar for IG / YouTube / TikTok / X, site favicon variant, end card, sticker sheet.
8. [ ] Name it. Check the name isn't a known finance brand or character.

## Resume here (Dec 28, 2026)
- Drafts made: `~/Desktop/Stocksplain Daily/mascots/HOSTS.jpg` (4 hosts × talking / green day / red day) and `HOSTS-talking.mp4` (lip-flap test).
- Source scripts: `~/Desktop/Stocksplain Daily/mascots/src/` (`hosts.py` draws the busts, `hostboard.py` the board, `talk.py` the talking clip).
- Recommendation given: A Frenchie (B Fox second). Waiting on the owner's pick, or a mix. Then step 3.
