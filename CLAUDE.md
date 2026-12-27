# Stocksplain (repo: litaPhsinaM/stocksplain; local folder ~/market-digest): notes for AI assistants

A free app that teaches beginners investing: it turns 15 finance podcasts and 27 newsrooms into a 5-minute daily
lesson, with quizzes, lessons, paper trading and a pundit scorecard. Live at https://stocksplain.app/ (GitHub Pages custom domain; the old github.io address redirects)
(web, Android APK, iPhone app via Capacitor). Owner: Manish (GitHub `litaPhsinaM`).

## Start here (saves tokens)

- **Status first:** for "how are we doing / did it post / is it working", run `.venv/bin/python scripts/status.py`
  (`--logs` scans after-close post errors, `--tests` runs the suite). One command instead of ten; don't re-check by hand.
- **Insights:** `.venv/bin/python scripts/insights.py` (Instagram + X + site in one table; `--no-x` skips paid X reads).
- Previews: `scripts/preview_covers.py` (today's cover in every layout). Art: `scripts/make_art.py` (local image model).

## Daily routine (owner checks in once a day; keep it to ~3 commands)

1. `.venv/bin/python scripts/status.py --logs`: runs, X + Instagram posts, errors (X/IG post themselves after the close).
2. `.venv/bin/python scripts/daily_pack.py`: today's videos to `~/Desktop/Stocksplain Daily/<date>/` (short.mp4
   ~20–25 s lead story; long.mp4 30–60 s when 2–3 strong stories; captions.txt; sheet.jpg). Read **only sheet.jpg**
   to review (one image), not the videos. Owner uploads to TikTok/Reels/Shorts by hand for now.
   It prints a **Pronunciation check** if any voice line is risky; fix it in `digest/say.py` (rule + test case in
   `tests/test_say.py`) and re-run before posting. All voice text goes through `say.spoken()` (dates → "December 23rd",
   %, $, S&P, Q3, unknown short acronyms spelled out), so never hand-write spoken forms in scripts.
3. Fix only what the check shows.

**Auto-post (Dec 27):** launchd `~/Library/LaunchAgents/app.stocksplain.autopost.plist` runs `scripts/auto_post.py`
weekdays 2:00 pm PT (5 pm ET): waits for today's final moves → daily_pack → Instagram Reel (API) → YouTube Short
(`digest/youtube.py`, once YT_CLIENT_ID/SECRET are in .env and `python -m digest.youtube auth` was run) → Mac
notification. TikTok is manual: upload `short-upload.mp4` with `post.json` → `tiktok`. Markers `.posted-ig/.posted-yt`
in the day folder stop double posts; a Pronunciation-check warning stops posting. Log: `~/Library/Logs/stocksplain-autopost.log`. Brand + formats: `docs/brand.md`; strategy: `docs/short-video-plan.md`.

## Rules that matter most

- **Education, never advice.** No buy/sell recommendations, price targets or "you should". Opinions are labelled as
  the speaker's. Paper trading is play money and is always described that way.
- **Every number, ticker and quote must match its source.** `digest/checks.py` (summaries, hot topics) and
  `digest/claims.py` (forecast quotes) enforce this; don't weaken them to make a run pass.
- **Usernames are public** on leaderboards: never derive them from emails.
- **Pull before pushing:** a bot commits price snapshots every 15 minutes in market hours, so always
  `git pull --rebase --autostash` (or `--no-rebase` for merges) before `git push`.
- **Database migrations are applied by the owner.** Write `supabase/migrations/NNN_name.sql`, test it inside a
  rolled-back transaction, then ask Manish to run `.venv/bin/python migrate.py`. Don't change production data or
  cron jobs directly.
- **Secrets live in `.env` (git-ignored) and GitHub/Supabase secrets.** Never print them, commit them, or ask for them
  in chat; ask the owner to paste them into `.env`.
- Test UI changes at phone width (390px) and desktop (1440px), light and dark, before publishing. Pop-ups: run
  `scripts/qa_popups.py` (every dialog must fit the visible screen; sizes use `--vvh`/`--kb` from features.js, never
  plain `100vh`). Don't auto-focus inputs on touch screens (the keyboard covers the pop-up).
- Class names collide: `.mini` (small button) and `.feed` (pill) are taken; check `style.css` before naming a new class.

## Brand and design rules

- **Type:** page titles and section headings use the display serif (`--font-display`, Fraunces, loaded once in
  `base.html`); UI, body text and all numbers use the sans (`--font`). One title scale for every page (end of `style.css`).
- **Page header pattern:** `.eyebrow` + serif `h1` + one-line `.lede`. Keep headers compact: content should start in
  the top half of a 1440×900 screen.
- **Colour accents:** green `#3fbf8f` (primary), blue `#6aa0ff`, amber `#e0a33b`, purple `#b48cff`, red `#ef7d7d`,
  cyan `#4fc3d9`; used for groups/topics, never for meaning that conflicts with up/down green/red.
- **Motion:** cards below the fold fade up once (`.rv` → `.in`, features.js), pages cross-fade (`@view-transition`),
  tappable cards lift 2px on hover. Everything is off under `prefers-reduced-motion`.

## How it runs

```
Supabase pg_cron (the clock)
 ├─ 5:30 am ET weekdays → .github/workflows/daily.yml: podcast RSS → Gemini transcript + summary → checks →
 │                         brief, hot topics, quiz, Kokoro audio, forecasts → commit data/ → publish
 ├─ every 15 min, market hours → prices.yml: Yahoo → Supabase prices (fills paper trades, settles calls) → publish
 │                         (+ about hourly: newsroom RSS → data/headlines/<date>.json, no AI, for "Why stocks moved")
 └─ after the close → public.after_close(): range-game scoring + portfolio snapshots (Sharpe, drawdown)
GitHub Pages: static site built by digest/build.py from templates/ + data/
```

- `run.py`: the pipeline. `--build-only` (no AI), `--market-only`, `--hot-only`, `--extras-only`, `--claims`, `--redo`.
- `digest/`: sources (RSS), transcribe (local Whisper), summarize (Gemini or Ollama, with a model fallback chain and
  hard timeouts), checks, claims, market (yfinance), hours (NYSE calendar: holidays, early closes), supa, voice
  (Kokoro), build.
- `templates/`: Jinja pages + plain JS modules (`app.js`, `features.js`, `account.js`, `social.js`, `quant.js`,
  `learn.js`, `admin.js`) sharing `window.MD`.
- `supabase/migrations/`: schema, row-level security, all game logic (orders, predictions, rewards, range game).
- `mobile/`: Capacitor shell that loads the live site (Android + iOS; iOS needs `SceneDelegate.swift` for iOS 27).
- `scripts/daily.sh`: offline Mac fallback (Whisper + Ollama qwen3:14b).
- `docs/ideas-from-daily-stock-analysis.md`: the prioritized feature backlog.

## Product focus (Dec 2026): "why your stock moved, in plain English"

- `digest/moves.py` `why_moved()`: pairs each move ≥1.5% (or ≥1.5 pts vs the S&P 500) with already-checked text, in
  order: hot topic tagged with the ticker → newsroom headline (incl. hourly `data/headlines`) → podcast key point.
  **No AI and no guessing**: no matching news = no card. Matching rules (all tested in `tests/test_moves.py`): the
  company must lead the headline/point; roundups ("biggest moves…") are skipped; a bare ticker only counts as
  `(LNG)`/`$LNG`; "analyst *of* Deutsche Bank" doesn't count; generic first words (Central, Best, Charter…) aren't
  aliases. Always label it "context, not proof of the cause".
- Used by: Today's "Why stocks moved" (top of the page, "Updated" time, client-side **New** badge via `wm_seen`),
  per-stock pages `site/stocks/<SYM>.html` + `stocks/index.html` (built in `build.py` from every market day, in the
  sitemap), Learn's "Today's market" chips, and the daily email (top 3 moves + a personal "Your stocks" block from
  `user_state.state.stars`).
- If Gemini is down: prices, moves and hourly headlines keep working (no AI). AI jobs fall back Gemini models →
  Groq → Claude (`summarize.py`). The About page FAQ explains this to users; keep it in step with features.

## Social (Dec 2026)

- `digest/social.py`: each build writes `site/social/latest.jpg` (1200×675 card, top 3 moves) + `latest.json` (≤280-char
  post, cashtags, **no URL**: X charges ~$0.20 for a post with a link vs ~$0.015 without), a preview image per stock
  page, and a paste-ready Reddit reply on each stock page. The admin page shows "Today's post" (copy / download / X).
- Auto-posting: prices.yml runs `python -m digest.social` after the close; it posts once per trading day and commits
  `data/social/<date>.json` so it never posts twice. **OAuth 2.0 only** (X dropped OAuth 1.0a user keys for apps made
  after Dec 1, 2026): GitHub secrets `X_CLIENT_ID`/`X_CLIENT_SECRET`, plus a refresh token in the Supabase Vault
  (`x_refresh_token`) that the owner creates once with `.venv/bin/python -m digest.x_auth` (callback
  `http://127.0.0.1:8765/callback`). X rotates the refresh token on every use; the new one is saved before posting.
  The X API is pay-per-use (owner buys credits). Never auto-post to Reddit.

## Navigation (Dec 2026)

Four sections: Today · Learn · Play · About (`group` in `base.html` maps each page's `active`, which also picks its
scripts). Sub-tabs (`.subnav`): Today | Past days, Lessons | Words, Portfolio | Games | Friends | Scorecard,
About | Sources. Play shows one pane at a time (`data-pane`, switched in features.js; `#range`/`#lb` open their pane).
Learn = simple catalogue + step player (`learn.js`); lesson 1 free, 2–29 need a free sign-in (+$500 play money each).

## Gotchas learned the hard way

- GitHub's own cron never fired for this repo; the database timer (`015`, `016` migrations) starts jobs instead.
- Gemini free tier: some models are overloaded (503) or have tiny daily quotas; keep the fallback chain and timeouts.
- The Play page reads the newest prices (the API returns at most 1,000 rows per request).
- `data/audio/*.mp3` must be committed, or the live site has no audio.
- Supabase direct DB host is IPv6-only: use the session pooler URL in `.env` (`SUPABASE_DB_URL`).
