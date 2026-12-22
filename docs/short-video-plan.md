# Stocksplain short-video plan (researched Dec 22, 2026)

Unmarked timings, cadences and hashtags are rules of thumb. Example moves are made up.

## 1. Clip formats
All: 9:16, 1080×1920, burned-in captions kept clear of app buttons, readable muted, hook on screen at 0 s, real dates, no forecasts. Start at 12–20 s; one finance blog suggests only "under 45 s" for TikTok, so also test a 35 s version of #1 and #5 [9].

| Format (length) | Beats (seconds) | Example hook | Why it works |
|---|---|---|---|
| **1. The Headline** (15 s) | 0–2 move; 2–6 3-month chart draws; 6–11 headline + source; 11–15 term | "NVIDIA fell 4.6% today. Here's what was in the news." | The core product; answers one question |
| **2. Guess the Company** (14 s) | 0–3 unlabeled chart; 3–8 sector + headline clue; 8–10 pause; 10–14 reveal | "Which company dropped 6% today?" | Watch-to-reveal; honest comments |
| **3. Top 3 Movers** (18 s) | 0–2 title; 2–6, 6–10, 10–14 one mover + headline each; 14–18 recap | "3 big moves today, 3 headlines" | Fixed daily habit, saveable |
| **4. One Word** (15 s) | 0–3 move; 3–9 term in plain English; 9–13 same term on the chart; 13–15 recap | "What does 'guidance' mean? Ask today's 8% drop." | Searchable, evergreen |
| **5. Same News, Two Moves** (18 s) | 0–3 both %; 3–9 A; 9–15 B; 15–18 concept | "Both reported earnings. One rose 5%, one fell 7%." | Contrast; shareable |
| **6. No Clear Reason** (12 s) | 0–3 move; 3–8 "we checked our newsrooms"; 8–12 lesson on noise | "This stock jumped 3% and we found no clear headline." | Trust; sets us apart |
| **7. Zoom Out** (15 s) | 0–3 one-day move; 3–10 chart widens to 3 months; 10–15 compare | "Down 4% today. Now look at 3 months." | Visual payoff, teaches context |
| **8. Week in 20** (20 s) | 0–2 title; 2–16 four biggest moves; 16–20 glossary term | "Your market week in 20 seconds" | Weekend catch-up |

**Accuracy gate:** say "in the news", not "because", unless the source states the cause. Skip #1 if the headline match is weak.

**Voice and music:** A/B text-only against the Kokoro voice already in the pipeline. Label the voice as AI if it sounds realistic [1]. Use no music, or tracks cleared for a business on that platform (YouTube Audio Library [6]; TikTok Commercial Music Library).

## 2. Schedule (US Eastern)
| Platform | Weekdays | Weekend |
|---|---|---|
| TikTok | 6:30 pm: one clip | Sun 9 am: #8 |
| Reels | 7 pm: one clip; carousel continues | Sun 11 am: #8 |
| Shorts | 5 pm: one clip (Fri 4 pm) | Sat: #4 |
| X | Daily card as now; same clip Tue/Thu | #8 |

Rotation: Mon #1, Tue #2, Wed #4, Thu #5 or #6, Fri #3, weekend #8/#7. Buffer data favors TikTok evenings and Sunday 9 am, and Friday 4 pm for Shorts; Reels times are a looser guide [8]. Switch to our own analytics after 3–4 weeks. Begin at 3 a week per platform if daily review is too much.

## 3. Hooks, captions, tags
**Hooks** (under 8 words on screen where possible):
- "[Company] [rose/fell] [x]% today. Here's the news."
- "Which company just moved [x]%?"
- "What does [term] mean? Watch this stock."

**Caption:** `[Company] [±x%] on [date]. In the news: [headline, source]. Term: [word] = [plain meaning]. [Question] Education, not investment advice.`

**Questions that aren't bait:** "Which term should we explain next?" "Had you heard this story?" Never "comment YES" or "follow for the next winner".

**Hashtags:** Instagram allows at most 5 [3]; use 3–5 everywhere. Base: #stockmarket #investing101 #financialliteracy, plus one of #earnings #personalfinance and one topic tag.

**Avoid**
- "Buy", "sell", "dip", "cheap", "will", "should", "next NVIDIA", price targets, rocket emojis, profit screenshots, paper-trading gains presented as results.
- Anything resembling get-rich or investment-offer promotion [2].
- AI presenters or fake newsroom footage; unlabeled realistic AI [1].
- Article screenshots, publisher logos, podcast audio, TV clips, unlicensed music.
- Identical filler templates: YouTube bars mass-produced, low-variation content from monetization [7]; TikTok keeps unoriginal content out of For You [1].

## 4. Platforms and automation
**TikTok: do not plan on unattended auto-posting**
- Unaudited Direct Post: private-only, max 5 users a day, accounts must be private [10].
- The guidelines say a tool that uploads to accounts your own team manages does not qualify [10], so our bot would likely fail the audit.
- Direct Post also requires a preview, user-chosen privacy, no default interaction settings, explicit consent, and **no added logo, watermark or link** [10].
- Draft upload (`video.upload`) puts the clip in the inbox to finish by hand; max 5 pending per 24 h [11]. Needs scope approval and, for URL pulls, a verified domain. Those docs do not say whether unaudited apps are restricted; test it.
- Photo mode: up to 35 images; `MEDIA_UPLOAD` (draft) or `DIRECT_POST`; public URLs on a verified domain; unaudited apps can post only to private accounts [12].
- **Recommendation:** upload by hand (or through an already-audited scheduler) for month one. Render a TikTok version with no logo or URL if it goes through the API. Turn on "Your brand" disclosure when promoting the app [2].

**Reels:** automate with the Content Publishing API we already use for Instagram (publish limit applies [13]). Post original files, never TikTok downloads. Instagram limits recommendations for mostly unoriginal accounts [4].

**Shorts:** best first automation. Since Nov 2, 2026, API uploads from unverified projects are no longer locked private; set `privacyStatus` explicitly, since the default is now public. Uploads have their own quota bucket [5]. Shorts may run to 3 minutes; over 1 minute, a copyright claim blocks them [6].

**Automate:** data pull, render, captions, number checks, Shorts and Reels publishing. **By hand:** TikTok publish, replies, stitches, collabs, and a 2-minute review of each clip (ticker, %, headline fit).

**Before launch:** prices come from Yahoo via yfinance. Check that publishing its data and charts in promotional video is permitted; this research did not verify it.

## 5. Growth beyond posting
- Reply to every real comment for the first weeks; answer good questions with a video.
- Spend 15 minutes a day leaving useful comments on finance-education posts, with no links.
- Stitch/duet public news or filings only where allowed, adding an explanation.
- Collab posts with college investing clubs and student newsletters; offer a free "market decoded" slide for meetings.
- Run a named series ("Decoded #12") and pin a "start here" clip.
- Put `?src=tiktok|reels|shorts` on each profile link to see what brings users.
- Judge by watch-through, shares/sends and profile visits. Keep the two best formats after 4 weeks.
- No follow-for-follow, bought engagement or mass DMs.

## 6. Sources
1. TikTok integrity and AI labels: https://www.tiktok.com/community-guidelines/en/integrity-authenticity
2. TikTok commercial activities and disclosure: https://www.tiktok.com/community-guidelines/en/regulated-commercial-activities
3. Instagram 5-hashtag cap: https://www.socialmediatoday.com/news/instagram-implements-new-limits-on-hashtag-use/808309/
4. Instagram originality (Apr 2026): https://techcrunch.com/2026/04/30/instagram-restricts-reach-of-content-aggregators-in-new-crackdown/
5. YouTube API revision history: https://developers.google.com/youtube/v3/revision_history
6. Shorts length and music: https://support.google.com/youtube/answer/15424877
7. YouTube inauthentic content: https://support.google.com/youtube/answer/1311392
8. Posting times: https://buffer.com/resources/best-time-to-post-on-tiktok/ and https://buffer.com/best-time-to-post
9. Finance short-form length (vendor blog): https://shortzly.com/blog/short-form-video-for-finance-creators
10. TikTok sharing guidelines: https://developers.tiktok.com/doc/content-sharing-guidelines
11. TikTok draft upload: https://developers.tiktok.com/doc/content-posting-api-reference-upload-video
12. TikTok photo post: https://developers.tiktok.com/doc/content-posting-api-reference-photo-post
13. Instagram publishing: https://developers.facebook.com/docs/instagram-platform/content-publishing/
