# Post types

Every kind of post the project publishes: what it says, where its facts come from, and where it goes.
For exact times and the weekly calendar, see [post-schedule.md](post-schedule.md). All times are
Thailand time.

## How every post works

- **Where it goes:** a Facebook Page post, plus a Threads post. Threads allows 500 characters, so a
  long post goes up there as a thread: a main post with replies.
- **Card image:** most posts carry a picture card (headline plus key numbers), drawn with headless
  Chrome. Without Chrome the post goes up as text only.
- **Numbers come from code, not AI:** prices, % changes and statistics are calculated by the code.
  Gemini only writes the words (hook, explanations, question). Any AI line with a number that isn't
  in the data is dropped. Most posts go up with numbers only if Gemini fails.
- **No repeats:** each post has a series line (e.g. "🗞️ <series> | <date>"). A run that finds
  today's post already up skips it, unless you tick **force**.
- **Running by hand:** every workflow can be started from GitHub: Actions → workflow →
  Run workflow. Tick **dry_run** to only print the post in the log.
- **Short videos** (🎬): a vertical video of the post with a Gemini TTS voice-over, posted as a
  Facebook Reel and Story, on TikTok and as a YouTube Short. Each destination is skipped while
  its settings are empty. With no voice (TTS quota used up) the video isn't posted, and the next
  run tries again. 📱 is the same kind of video for TikTok and YouTube Shorts only (no Reel or
  Story): the [world news](#world-news) video.
- **Long videos** (📺): a 4–10 minute horizontal video (1920x1080) with chapters and a
  thumbnail, on YouTube's main Videos tab (not Shorts) and as a normal Facebook Page video. The
  [story videos](#story-videos) and the [weekly recap](#weekly-recap-video) also get a vertical
  teaser (🎬) that points to it, and so do the [proof](#proof-by-numbers-long-version),
  [concept](#investing-concept) and [house view roundup](#house-view-roundup) videos (leave
  `short,reel,tiktok` out of their `*_DESTINATIONS` for no teaser). Theirs is the opening's first
  scene and then the findings chapter's scenes while they fit, with the long video's voice, then a
  "watch the full clip" card, up to `LONG_TEASER_SECONDS` (59), as a YouTube Short, a Reel and on
  TikTok, adding 1 YouTube upload that day. Each slide is redrawn at phone width between the
  title and the subtitles, so its text is about 1.6x the size of the wide slide shrunk to fit;
  one that still doesn't fit is drawn smaller (to 60% at least). Their voice is edge-tts, so they
  don't use the Gemini TTS quota. When YouTube's quota is used up, the failed upload's log says so
  and when it resets (midnight Pacific: 15:00 in Thailand in winter, 14:00 in summer); a rerun
  after that posts only where the video isn't up. See
  [post-schedule.md](post-schedule.md#youtube-quota) for the quota and the uploads per day.

## Summary

**Text post:** *FB + Threads* is a written post on the Facebook Page (with its card) and a thread
on Threads. *Threads only* means no written post on the Page, only the video (its description is
the text); Threads gets the insight thread (*thread*) or one post with the video's link and
thumbnail (*link*).

| Post | When | Text post | Video | Long video | Workflow | Code |
|---|---|---|:---:|:---:|---|---|
| [World news](#world-news) | Daily 07:30 | FB + Threads | 📱 | | `fb_post.yml` | `jobs/fb_post.py`, `jobs/news_video.py` |
| [World market summary](#world-market-summary) | Daily 08:00 (once per US session) | FB + Threads | 🎬 | | `market_post.yml` | `jobs/market_post.py` |
| [US market health check](#us-market-health-check) | Mon 08:00 | FB + Threads | 🎬 | | `health_post.yml` | `jobs/health_post.py` |
| [S&P 500 movers](#sp-500-movers) | Daily 08:30 (once per US session) | FB + Threads | 📱 | | `movers_post.yml` | `jobs/movers_post.py`, `jobs/movers_video.py` |
| [Proof by numbers](#proof-by-numbers) | Sun 08:30 | FB + Threads | 🎬 | | `proof_post.yml` | `jobs/proof_post.py` |
| [Proof by numbers, long version](#proof-by-numbers-long-version) | Sun 08:30, after the post | Threads only (link) | | 📺 | `proof_post.yml` | `jobs/proof_long_video.py` |
| [Earnings preview](#earnings-preview) | Mon–Fri, hourly 09:00–15:00 | FB + Threads | 🎬 | | `earnings_post.yml` | `jobs/earnings_post.py` |
| [Thai stock market news](#thai-stock-market-news) | Mon–Fri 09:30 | FB + Threads | 📱 | | `th_post.yml` | `jobs/fb_post.py --region th`, `jobs/news_video.py --region th` |
| [Story videos](#story-videos) | Mon / Wed / Sat 11:30 | Threads only (thread) | 🎬 | 📺 | `story_post.yml` | `jobs/story_video.py` |
| [House view](#house-view) | Tue, Fri 11:45 | FB + Threads | 🎬 | | `house_view_post.yml` | `jobs/house_view_post.py` |
| [House view roundup](#house-view-roundup) | Fri 11:45, after the post, about monthly | Threads only (link) | | 📺 | `house_view_post.yml` | `jobs/house_view_roundup.py` |
| [Investor quote](#investor-quote) | Wed, Sat 11:45 | FB + Threads | 🎬 | | `quote_post.yml` | `jobs/quote_post.py` |
| [Investing concept](#investing-concept) | Thu 11:45 | FB + Threads | 🎬 | 📺 | `concept_post.yml` | `jobs/concept_post.py` |
| [Weekly recap video](#weekly-recap-video) | Sun 12:15 | Threads only (link) | 🎬 | 📺 | `weekly_video.yml` | `jobs/weekly_video.py` |
| [Technology news](#technology-news) | Daily 12:30 | FB + Threads | 📱 | | `tech_post.yml` | `jobs/fb_post.py --region tech`, `jobs/news_video.py --region tech` |
| [S&P 500 52-week movers](#sp-500-52-week-movers) | Sat 14:00 (once per week) | FB + Threads + IG | 🎬 | | `movers_52w_post.yml` | `jobs/movers_52w_post.py`, `jobs/movers_52w_video.py` |
| [SET100 52-week movers](#set100-52-week-movers) | Sun 14:00 (once per week) | FB + Threads + IG | 🎬 | | `set_52w_post.yml` | `jobs/set_52w_post.py`, `jobs/set_52w_video.py` |
| [Topic of the day](#topic-of-the-day) | Daily 16:00 | FB + Threads | 🎬 | | `topic_post.yml` | `jobs/topic_post.py` |
| [SET movers](#set-movers) | Mon–Fri 17:10 (once per SET session) | FB + Threads | 🎬 | | `set_movers_post.yml` | `jobs/set_movers_post.py` |
| [Asia + Europe news](#asia--europe-news) | Daily 17:30 | FB + Threads | 📱 | | `asia_post.yml` | `jobs/fb_post.py --region asia`, `jobs/news_video.py --region asia` |
| [Tonight watchlist](#tonight-watchlist) | Mon–Fri 19:00 | FB + Threads | 📱 | | `tonight_post.yml` | `jobs/tonight_post.py`, `jobs/tonight_video.py` |
| [Week ahead](#week-ahead) | Sun 19:00 | FB + Threads | 🎬 | | `outlook_post.yml` | `jobs/outlook_post.py` |
| [One stock](#one-stock-on-demand) | On demand | FB + Threads | | | `stock_post.yml` | `jobs/stock_post.py` |
| [Ask a question](#ask-a-question-on-demand) | On demand | FB + Threads | | | `ask_post.yml` | `jobs/ask_post.py` |

---

## News posts

### World news
**Daily 07:30.** The most important US market news from the last hours.
- **Source:** many news feeds, ranked by how important and widely covered each story is.
- **Content:** a hook, the date, numbered headlines, and the details of each story (in the
  Threads replies).
- **No repeats:** stories used in news posts in the last 48 hours are left out (remembered in
  Upstash Redis).
- **Short video (📱, TikTok and YouTube Shorts only):** the post's top 3 news points as a vertical
  video under 60 seconds (`jobs/news_video.py`): the hook, one slide per point (the headline big,
  its details and why it matters read aloud and shown as the caption), then the post's question.
  No Facebook Reel or Story and no Instagram (the Page has the post). It reads the post's own
  text, so there is no second AI request; 5 Gemini TTS requests. Lines with buy / sell / hold
  advice (e.g. ควร, ทยอยสะสม, เร่งขาย, ราคาเป้า) are left out of the video and its description: the
  line alone, a point whose headline is advice, or the question. Settings: `NEWS_VIDEO_POINTS`,
  `NEWS_VIDEO_DESTINATIONS` (default `tiktok,youtube`), `NEWS_VIDEO_YOUTUBE_DAYS` (default `all`;
  Thai weekdays such as `tue,thu,sat` limit YouTube to those days); `NEWS_VIDEO=off` turns it off.
  When the post was already up (or with the workflow's `video_only` input: no new post), the video
  is made from today's post read back from the Facebook Page, so it tells the same news.

### Thai stock market news
**Mon–Fri 09:30, before the SET opens.** The same layout as World news, from Thai market news feeds.
On Monday it also covers the weekend. Skipped on SET holidays (`jobs/th_calendar.json`).
- **Short video (📱, TikTok and YouTube Shorts only):** the same as the World news video
  (`jobs/news_video.py --region th`): the post's top 3 news points, the same advice check, 5 Gemini
  TTS requests, and the end slide says "สรุปข่าวหุ้นไทยก่อนตลาดเปิด" ("the Thai stock news before the
  open"). It has its own repeat mark, so it never blocks the 07:30 video. Same settings as the World
  news video; `TH_VIDEO=off` turns it off. The workflow's `video_only` input makes only the video,
  from today's post on the Page.

### Technology news
**Daily 12:30.** The 8 biggest technology stories in the world: AI, chips, big tech's products and
deals, software, cybersecurity, robots and space. No geopolitics or government policy (export
controls, tariffs, new laws), economics or stock market news. On a quiet day it can have fewer. The same layout as World news, under its own
series line ("💻 สรุปข่าวเทคโนโลยี | <date>"), so it doesn't block the other news posts.
- **Source:** CNBC Tech, TechCrunch, SCMP Tech, The Verge, Ars Technica, Google News' Technology
  section, and Google News searches of Reuters, Bloomberg, CNBC, WSJ and FT, from the last 36 hours. Only headlines that name a technology
  subject or company count (`tech_ok` in `jobs/news_rank.py`); politics, economics, stock market
  news, crypto, reviews, shopping deals, games and stock tips are left out.
- **No repeats:** stories the other news posts had in the last 48 hours are left out, and theirs
  leave out this post's.
- **Short video (📱, TikTok and YouTube Shorts only):** the same as the World news video
  (`jobs/news_video.py --region tech`), 5 Gemini TTS requests; `TECH_VIDEO=off` turns it off.
- **Settings:** `TECH_POINTS` (default 8), `TECH_LOOKBACK_HOURS`, `TECH_STORIES`,
  `TECH_PER_SOURCE`, `TECH_SERIES`, `TECH_TAGS`, `TECH_THREADS_TOPIC`. The schedule is made with
  `scripts/qstash_tech_schedule.ps1`.

### Asia + Europe news
**Daily 17:30.** The same layout as World news, from Asian and European news feeds. It has its own
series line, so it doesn't block the morning post.
- **Short video (📱, TikTok and YouTube Shorts only):** the same as the World news video
  (`jobs/news_video.py --region asia`), every day; the end slide says "สรุปข่าวเอเชีย-ยุโรปให้ทุกเย็น"
  ("the Asia-Europe news, every evening"). Its own repeat mark; same settings as the World news
  video; `ASIA_VIDEO=off` turns it off. The workflow's `video_only` input makes only the video.

### Topic of the day
**Daily 16:00. 🎬** The financial news topic that the most different publishers covered (Reuters,
Bloomberg, CNBC and others), skipping topics posted recently.
- **Content:** the article's headline and first 2–3 sentences translated into Thai (a short
  excerpt with the source named), the key points, background, analysis (upside, risk, what it may
  mean for investors), what to watch next, and a question.
- **Rules:** no post without Gemini. A translation that leaves out a number from the original is
  refused.
- **On demand:** two ways to post a story you pick, labelled "เจาะข่าว". Neither replaces the
  16:00 post.
  - `url`: translates that page only, whole, with the source named. No other source, no analysis.
    If the page can't be read (paywall, bots blocked), nothing is posted. A page over about 800
    words is translated in parts (one Gemini request per ~600 words); a part that fails is asked
    again, and nothing is posted unless every part is complete. Flash-Lite is not used (too many
    wording mistakes): when Gemini Flash is busy, the run fails; run it again later. The same goes for its
    video: no script from Gemini Flash, no video.
  - `topic`: search words; finds the story in the news and posts it with the analysis.
  - `video_only`: with a `url` or `topic`, makes only the video, no text post. Use it when the post
    is up but its video failed. Run it the same day, so videos that are already up are skipped.

---

## Market posts

### World market summary
**Daily 08:00, one post per US session. 🎬**
- **Source:** `data/markets.json`, saved by the 05:00 data run after the US close.
- **Content:** stock indices, FX, rates, commodities and bitcoin by region, with one line per
  region on why it moved (from recent headlines), a summary and a question.
- **Weekly version:** Saturday's run posts 1-week changes instead of 1-day changes. Sunday and Monday
  find the post already up and skip.
- A market closed for a holiday is labelled "ปิด <date>".

### Weekly recap video
**Sunday 12:15. 📺 🎬** "สรุปตลาดหุ้นโลกประจำสัปดาห์": the week in review as a 5–10 minute video
(1920×1080) on YouTube (Videos tab) and as a Facebook Page video, with chapter timestamps.
- **Pointing people to it:** a Threads post with the link and the thumbnail, and a vertical teaser
  (up to 59 seconds: the opening over the week's tiles, then "ดูคลิปเต็ม N นาที") as a YouTube Short,
  a Reel and on TikTok, with the link in its text.
- **Thumbnail:** the week, its main story, the S&P 500's line of the week with its change, and tiles of
  Nasdaq, SET, gold and bitcoin.
- **Chapters:** the week at a glance, US stocks, Europe and Asia, Thailand and ASEAN, FX / rates /
  commodities, the week's 3–5 main news stories, the S&P 500's biggest gainers and losers, the week
  ahead (economic calendar and big earnings), and a wrap-up question.
- **Sources:** `data/markets.json` (1-week changes), the weekly movers price data (Redis, else Yahoo),
  Google News headlines of the week, the Forex Factory calendar and `data/screener.json` earnings dates.
- **Script:** one Gemini text request; a phrase with a number that isn't in the data is dropped.
  The slides (tables, bars, news cards, calendar) are drawn by the code from the data.
- **Voice:** edge-tts (`STORY_VOICE`), so no Gemini TTS quota. Music from `jobs/assets/music/`.
- **Week ahead chapter:** the calendar feed only shows the coming week from Sunday 00:00 New York
  time (12:00 Thailand time in winter, 11:00 in summer), so 12:15 is the earliest time with next
  week's economic events all year. It is still before the 15:00 YouTube quota reset.
- **Settings:** `WEEKLY_VIDEO_DESTINATIONS` (youtube, facebook, threads, short, reel, tiktok),
  `WEEKLY_TEASER_SECONDS`, `WEEKLY_VIDEO_SERIES`, `WEEKLY_VIDEO_PRIVACY`, `WEEKLY_VIDEO_MIN_SECONDS` /
  `WEEKLY_VIDEO_MAX_SECONDS`, `WEEKLY_VIDEO_LETTERS`, `WEEKLY_VIDEO_TAGS`. Each week goes up once
  (a mark in Redis); a rerun posts only where it isn't up yet.

### S&P 500 movers
**Daily 08:30, one post per US session.** The top gainers and losers of the S&P 500.
- **Source:** `data/movers.json` (from the 05:00 run), the S&P 500's close from `data/markets.json`
  (same run; left out when it has another session), plus each stock's recent headlines from
  Google News.
- **Content:** the S&P 500's close (points, %) under the date line, then each stock's move, its
  1-week and year-to-date change, and a one-line reason taken only from its headlines. The card
  shows the index's close next to the date.
- **Short video (📱, TikTok and YouTube Shorts only):** the hook (starting with the S&P 500's
  close; the description has the index line too), the gainers and the losers (each
  with its card) and what the session's moves show, as a vertical video under 60 seconds
  (`jobs/movers_video.py`), using the post's numbers and reasons (saved by `movers_post --save`).
  No Facebook Reel or Story and no Instagram (the Page has the post). One Gemini request for the
  script, 5 Gemini TTS requests. Reasons with buy / sell / hold advice are not used, and a script
  line with a number not in the data or an advice word is replaced by one written by code.
  Settings: `MOVERS_VIDEO_DESTINATIONS` (default `tiktok,youtube`); `MOVERS_VIDEO=off` turns it
  off. When the post was already up (or with the workflow's `video_only` input: no new post), the
  video is made from `data/movers.json` and the reasons are asked for again. Each session's video
  goes up once (a mark in Upstash Redis).

### S&P 500 52-week movers
**Saturday 14:00, one post per week. 🎬** The 5 S&P 500 stocks that rose the most and the 5 that
fell the most over 52 weeks: Friday's close vs the close 52 weeks before.
- **Source:** the daily closes of every S&P 500 stock (the performance dataset the 05:00 run
  stores in Upstash Redis; Yahoo when Redis has none or it is stale), names and sectors from
  `data/screener.json`, plus each stock's most relevant headlines of the past year from Google News.
  Stocks listed less than 52 weeks ago are left out.
- **Content:** the same template as the daily movers post: each stock's 52-week change, its
  close and 52-week range (low – high of the daily closes), how far it is from the high and the
  low, and a one-line reason taken only from its headlines. The card shows both sides. Posted to
  Facebook and Threads, and to Instagram as the card with the post as its caption.
- **Video** (`jobs/movers_52w_video.py`): the hook, the gainers and the losers (each with its
  card) and what the year's moves show, using the post's numbers and reasons. A Facebook Reel and
  Story, TikTok, a YouTube Short and an Instagram Reel and Story (`MOVERS_52W_VIDEO_DESTINATIONS`,
  default `reel,story,tiktok,youtube,ig_reel,ig_story`). One Gemini request for the script, 5 Gemini TTS requests.
- **Settings:** `MOVERS_52W_TOP` (5), `MOVERS_52W_SERIES`, `MOVERS_52W_TAGS`,
  `MOVERS_52W_THREADS_TOPIC`, `MOVERS_52W_VIDEO_DESTINATIONS`.
- Not posted when the prices were saved before the US close or are more than 5 days old. The
  date line is the latest session's date, so a rerun the same week skips what is already up.

### SET100 52-week movers
**Sunday 14:00, one post per week. 🎬** The 5 SET100 stocks that rose the most and the 5 that fell
the most over 52 weeks: Friday's SET close vs the close 52 weeks before. The same template as the
S&P 500 52-week movers, with prices in baht.
- **Source:** the SET100 members: `SET_52W_SYMBOLS` when set (a comma list of the official
  members, e.g. `ADVANC,AOT,BBL,...`; update it after the SET's half-yearly review in January and
  July), else the 100 largest SET stocks by market cap from Yahoo's screener. The SET's own
  website blocks scripts, so the official list can't be read automatically. NVDRs, DRs, warrants,
  ETFs, REITs and funds, stocks trading under `SET_52W_MIN_VALUE` baht a day (10 million,
  3-month average) and stocks with no trade for a week are left out, as the SET100 has none of
  them. Their daily closes of the past 2 years are kept in Redis (`perf:set:v1:*`, ~320 KB) by
  the 05:00 daily run (`jobs/set_prices.py`, Saturday only: Friday's close), so the post
  reads them there. It asks Yahoo directly (about 100 requests, a minute) only when Redis has
  none, they are more than 5 days old or were read during a session, or with `--fetch`. Then
  each mover's Yahoo sector (10 requests) and its most relevant Thai headlines of the past year
  from Google News Thailand (by ticker and Thai company name). Stocks listed less than 52 weeks ago are left out.
- **Content:** each stock's 52-week change, its close and 52-week range in baht, how far it is
  from the high and the low, and a one-line reason taken only from its headlines. The card shows
  both sides. Posted to Facebook and Threads, and to Instagram as the card with the post as its caption.
- **Video** (`jobs/set_52w_video.py`): the hook, the gainers and the losers (each with its card)
  and what the year's moves show, using the post's numbers and reasons. A Facebook Reel and
  Story, TikTok, a YouTube Short and an Instagram Reel and Story (`SET_52W_VIDEO_DESTINATIONS`,
  default `reel,story,tiktok,youtube,ig_reel,ig_story`). One Gemini request for the script, 5 Gemini TTS requests.
- **Settings:** `SET_52W_TOP` (5), `SET_52W_SYMBOLS`, `SET_52W_UNIVERSE` (100),
  `SET_52W_MIN_VALUE`, `SET_52W_SERIES`, `SET_52W_TAGS`, `SET_52W_THREADS_TOPIC`,
  `SET_52W_VIDEO_DESTINATIONS`.
- Not posted when the prices were read before the SET's close (16:40) or are more than 5 days
  old. The date line is the latest session's date, so a rerun the same week skips what is already up.

### SET movers
**Mon–Fri 17:10, one post per SET session. 🎬** The top 5 gainers and top 5 losers of the SET
(Thai stocks) after the 16:30 close.
- **Source:** Yahoo Finance's screener, SET stocks of at least `SET_MOVERS_MIN_CAP` baht market
  cap (default 10 billion, about 150 stocks; NVDRs, DRs and warrants left out), plus each stock's
  recent Thai headlines from Google News, and the SET index's close (Yahoo's `^SET.BK` quote; left
  out when it isn't that session's).
- **Content:** the SET index's close (points, change, %) under the date line, then each stock's
  move, closing price, 1-week and year-to-date change, and a one-line reason taken only from its
  headlines. The card shows prices in baht and the index's close next to the date.
- **Video** (`jobs/set_movers_video.py`): the hook (starting with the SET index's close), the
  gainers and the losers (each with its card) and what the day's moves show, using the post's
  numbers and reasons; the description has the index line too.
- Skipped on SET holidays (`jobs/th_calendar.json`); not posted when the prices were read before
  the close (16:40), are not today's session (no trading today, or Yahoo not updated yet;
  `force` posts the latest session) or are more than 5 days old.

### US market health check
**Monday 08:00. 🎬** How healthy the US market is going into the week.
- **Breadth:** the share of S&P 500 stocks above their 200-day average (now, a week ago, a month
  ago, 1-year range).
- **The S&P 500:** the week's change, distance from its 52-week high and 200-day average, RSI,
  VIX, P/E, P/BV and dividend yield.
- **Single stocks:** how far each S&P 500 stock is below its own peak, by sector.
- Not posted when the data is more than 4 days old.

### Tonight watchlist
**Mon–Fri 19:00.** What to watch from 19:00 tonight to 06:00 tomorrow.
- **Content:** tonight's important economic data (Forex Factory), today's big US earnings
  reports, and where US markets closed. One line per event on why it matters.
- **No post** on a night with no economic data and no earnings.
- **Short video (📱, TikTok and YouTube Shorts only)** (`jobs/tonight_video.py`): tonight's key
  event with its Thai time, the 2–3 most important events (the key one's forecast and previous
  value), the big companies reporting today (the earnings slide shows the post's card) and where
  US markets last closed. No Facebook Reel or Story and no Instagram. Tonight's data is read again
  from the same sources; one Gemini request writes the script, checked against the data (a part
  with a number not in the data, an advice word or no Thai is replaced by one written by code);
  5 Gemini TTS requests. Settings: `TONIGHT_VIDEO_DESTINATIONS` (default `tiktok,youtube`);
  `TONIGHT_VIDEO=off` turns it off. The workflow's `video_only` input makes only the video.

### Week ahead
**Sunday 19:00. 🎬** The coming Monday to Friday.
- **Content:** the week's important economic data, US / China / Japan market holidays, Thai events
  (Bank of Thailand meetings, SET holidays), the big S&P 500 earnings reports, and where the main
  markets stand.
- **Video** (`jobs/outlook_video.py`): the week's key event, the 2–3 most important events with
  their day and Thai time, the biggest companies reporting, and where the markets stand. The
  earnings slide shows the post's card. Uses the Forex Factory feed the post just fetched (the
  feed refuses repeated requests).

### Earnings preview
**Mon–Fri, one post an hour from 09:00 to 15:00. 🎬 (first preview of the day only)**
- **Which companies:** large S&P 500 companies that report tonight (at least `EARNINGS_MIN_CAP`
  billion dollars), largest first, up to `EARNINGS_MAX` a day (default 7). A company whose report
  date has moved is skipped.
- **Content:** the report day, the analysts' EPS and revenue estimates, the last 4 quarters' EPS
  against the estimate, how far the price moved on the first session after each of those reports,
  then the One stock post (price, valuation, fundamentals, news).
- **Card:** the 1-year price chart, with a dot on each past report day (green: EPS beat the
  estimate, red: missed), beside the EPS chart. The report days and times come from the 8-K
  "Results of Operations" filings on SEC EDGAR. The results post's card has the same dots.

---

## Education posts

### Proof by numbers
**Sunday 08:30. 🎬** One market belief tested with real history.
- **Source:** Yahoo Finance history of the S&P 500 (from 1950), the S&P 500 Total Return index,
  the VIX and the Nikkei 225. Every number is calculated by the code.
- **Which study:**
  1. **Something just happened:** for example a 10%, 20% or 30% fall, a big down day, the VIX
     above 30, or the Fed's first rate cut. Then the study is about that event.
  2. **The season:** a month's seasonality, the Santa Claus rally, the January barometer, Sell in May.
  3. **Otherwise:** the next of 30 evergreen studies in turn.

  A study posted in the last 8 weeks is skipped.

### Proof by numbers, long version
**Sunday 08:30, right after the proof post and its short video (same workflow). 📺** "พิสูจน์ด้วยตัวเลข ฉบับเต็ม": the same Sunday study as a 4–8 minute video
(1920×1080) on YouTube (Videos tab, category Education) and as a Facebook Page video, with
chapter timestamps, then a Threads post with the link and the thumbnail.
- **Chapters:** the belief and its most striking finding, where the belief comes from, how it
  was tested, the results, the real cases, a closer look (3–4 insights that read the results
  together), the limits, and the short answer with a question.
- **Slides:** drawn by the code from the study: the result lines (the ones the narration is
  talking about highlighted), the post's card, its chart drawn wide, one slide per real case.
- **Script:** one Gemini text request; a phrase with a number that isn't in the study, or an
  advice word, is dropped.
- **Thumbnail:** the belief or finding, the study's headline numbers and its chart.
- **Voice:** edge-tts (`STORY_VOICE`), so no Gemini TTS quota.
- **Teaser:** up to 59 seconds as a YouTube Short, a Reel and on TikTok, every time: the
  question, then the results (the first results slide shows only its rows, not the card, big
  enough to read on a phone). A `PROOF_LONG_DESTINATIONS` variable without `short` takes the
  Short out.
- **Settings:** `PROOF_LONG_DESTINATIONS` (youtube, facebook; also threads, short, reel, tiktok), `PROOF_LONG_MIN_SECONDS`
  / `PROOF_LONG_MAX_SECONDS` (180 / 540), `PROOF_LONG_LETTERS` (4000), `PROOF_LONG_PRIVACY`,
  `PROOF_LONG_TAGS`, `PROOF_LONG_SERIES`. No schedule of its own: `proof_post.yml` runs it; its
  `output` input `long` makes only the long video.

### Investor quote
**Wed, Sat 11:45. 🎬** One quote from a great investor, explained.
- **Source:** quotes are always checked against the original, because AI misquotes. They come from:
  - role models' own writing: Buffett's letters, Howard Marks's memos, John Bogle's speeches,
    Prem Watsa's letters. The code posts a passage only when it finds it there word for word.
  - the checked list in `jobs/quotes.json`.
- No quote is posted twice (remembered in Upstash Redis).
- **On demand:** pick a quote by id or search words, or a person (and year).

### Investing concept
**Thursday 11:45. 🎬** One investing concept (how a market mechanism works), explained with this
week's real numbers.
- **Which concept:** about 40 concepts (`jobs/concepts.json`). The one that best fits the week wins,
  scored on:
  - market moves (e.g. the 10-year yield moving 20 bp, the VIX above 25);
  - this week's events (Fed decision, CPI, Bank of Thailand meeting);
  - the season (earnings season, tax-saving funds in Nov–Dec);
  - news keywords.

  Concepts posted in the last 12 weeks are skipped.
- **Content**, in the depth of a research note:
  - what it is;
  - how it works (4 steps of cause and effect);
  - this week's real numbers;
  - how the numbers relate and what they signify;
  - a common misreading;
  - what it means for Thai investors;
  - the points to watch ("🧭 ประเด็นที่ควรติดตาม").

  The post also says why this week ("📌 ทำไมสัปดาห์นี้").
- **The relations** are worked out by the code from Yahoo history, never by the AI:
  - where each market stands in its 10-year range;
  - how closely two markets moved together over the last 52 weeks (correlation and same-direction weeks);
  - whether this week followed or broke that pattern.

  The AI then interprets them, as tendencies and never as causes.
- **A concept about rules** (`"rules"` in `jobs/concepts.json`: the tax-saving funds RMF, ThaiESG, SSF)
  shows no market numbers. Instead:
  - Every condition is in a table written and checked by hand: the most each fund allows, buying,
    holding, selling early, the limits together, an example.
  - The code puts the whole table, word for word, in the post, the short video (one slide per fund)
    and the long video (its own chapter). The AI only explains around it.
  - `valid_until` is the last day the rules were checked for. After it the concept isn't posted, on
    demand either, until someone checks the new rules and updates the table (`title`, `rows`, `say`,
    `scenes`, `card`, `key`) and that date. The current table is for tax year 2569 (until 31 Dec 2026).
- **Video:** uses a condensed version of each part, so it stays under 60 seconds.
- **Long video (📺)**, right after the short one in the same workflow (`jobs/concept_long_video.py`):
  "อธิบายกลไกการลงทุน ฉบับเต็ม", a 5–10 minute explainer (1920×1080) on YouTube (Videos tab, category
  Education) and as a Facebook Page video, then a Threads post with its link.
  - Chapters: this week's finding and why now, what it is, how it works step by step (the step
    being explained highlighted), a worked example with made-up round numbers ("ตัวอย่างสมมติ"),
    this week's real numbers, how they relate, a common misreading (myth and fact side by side),
    what it means for Thai investors, the points to watch, and a question.
  - One Gemini request writes the narration from the post's pieces (`--save-parts`), going deeper
    than the post. A phrase with a real number that isn't in the data, or an advice word, is dropped;
    the made-up example may use round numbers, never next to a real market's name.
  - Voice: edge-tts (`STORY_VOICE`), so no Gemini TTS quota.
  - Teaser: off by default; adding `short,reel,tiktok` to `CONCEPT_LONG_DESTINATIONS` brings back a
    vertical teaser of up to 59 seconds (the concept, then how it works) as a YouTube Short, a Reel
    and on TikTok.
  - Settings: `CONCEPT_LONG_DESTINATIONS` (youtube, facebook, threads),
    `CONCEPT_LONG_MIN_SECONDS` / `CONCEPT_LONG_MAX_SECONDS` (240 / 600), `CONCEPT_LONG_LETTERS` (5000),
    `CONCEPT_LONG_PRIVACY`, `CONCEPT_LONG_TAGS`, `CONCEPT_LONG_SERIES`; the workflow's `long_video` input turns it off.
- **On demand:** pick a concept.

### House view
**Tue, Fri 11:45. 🎬** A big firm's new market outlook, summed up in Thai.
- **Source:** the public outlooks of J.P. Morgan, BlackRock, Goldman Sachs, Morgan Stanley, Amundi,
  PIMCO, Vanguard and Schwab (`jobs/house_views.json`): year-ahead, mid-year and quarterly outlooks.
- **Content:** the main view, 4–6 calls (stocks, bonds, rates, regions), the risks, and what it
  means for a Thai investor. Every call must match a sentence found word for word in the
  document, so every number is the firm's own.
- **Only when something is new:** most posts come mid-November to December and June to July.
  Other weeks usually have nothing new, so nothing is posted.
- **On demand:** pick a firm or give a document URL.

### House view roundup
**Friday 11:45, after the house view post (same workflow), about once a month in the outlook
seasons. 📺** "สรุปมุมมองสถาบันการเงินโลก": the outlooks posted lately in one 5–10 minute video
(1920×1080) on YouTube (Videos tab, category Education) and as a Facebook Page video, then a
Threads post with its link.
- **When:** on a Friday, at least `HOUSE_ROUNDUP_GAP_DAYS` (25) days after the last roundup, with
  at least `HOUSE_ROUNDUP_MIN` (3) outlooks posted since then (within `HOUSE_ROUNDUP_DAYS`, 40), up
  to 8 firms. Otherwise the step logs why and does nothing. So it comes about monthly from late
  November to January and in July, and skips the quiet months.
- **Source:** each post keeps its checked summary in Upstash Redis (`house_view:summaries`, the last
  40). Every line passed the post's checks, so every number is the firm's own. An outlook posted
  before the summaries were kept is read and summed up again with the same checks.
- **Chapters:** the firms covered, where they agree, firm by firm (headline and forecasts on
  screen), their S&P 500 targets as bars (when two or more give one), where they differ, the
  risks they share, what it means for Thai investors, and a question.
- **Script:** one Gemini text request. Every forecast is named as its firm's view, never the
  channel's; the AI may not compute numbers of its own (no averages of targets). A phrase with a
  number that isn't in the summaries, or an advice word, is dropped.
- **Description:** chapter timestamps and each firm's document link.
- **Voice:** edge-tts (`STORY_VOICE`), so no Gemini TTS quota.
- **Teaser:** up to 59 seconds as a YouTube Short, a Reel and on TikTok, every time: the
  outlooks brought together, then where the firms agree. A `HOUSE_ROUNDUP_DESTINATIONS`
  variable without `short` takes the Short out.
- **Settings:** `HOUSE_ROUNDUP_DESTINATIONS` (youtube, facebook, threads, short, reel, tiktok), `HOUSE_ROUNDUP_MIN` /
  `HOUSE_ROUNDUP_DAYS` / `HOUSE_ROUNDUP_GAP_DAYS`, `HOUSE_ROUNDUP_MIN_SECONDS` /
  `HOUSE_ROUNDUP_MAX_SECONDS` (240 / 600), `HOUSE_ROUNDUP_LETTERS` (5000), `HOUSE_ROUNDUP_PRIVACY`,
  `HOUSE_ROUNDUP_TAGS`, `HOUSE_ROUNDUP_SERIES`.
- **On demand:** House View Post with `roundup_now` makes one any day (`dry_run` to only render
  it); `roundup` off skips the check. Locally: `python -m jobs.house_view_roundup --list` shows the
  outlooks it would take and whether one is due.

### Story videos
**11:30: Monday a legendary investor, Wednesday a company's rise and fall, Saturday a market crash.**
- **Content:** an 8–10 minute documentary video of the next story in the series:
  - investors: `jobs/investor_stories.json`;
  - crashes: `jobs/crash_stories.json`;
  - companies: `jobs/company_stories.json`.
- **Script:** Gemini writes it chapter by chapter, scene by scene. A script that comes out short
  gets more scenes that explain the same facts and financial terms more deeply, so every video
  is 8–10 minutes (`STORY_MIN_SECONDS` / `STORY_MAX_SECONDS`).
- **Facts:** every number comes from the story's checked facts and price data. A phrase with any
  other number is left out. The chart uses real daily closes from Yahoo Finance.
- **Wording:** titles use gentle words, never harsh ones like ล่มสลาย or เจ๊ง. After the hook the
  story goes in time order, with the year at each step, in a positive tone (hard times as lessons).
- **Pictures:** free-licensed photos matched to each scene and to its time (the year or decade
  goes into the search), from Wikimedia Commons, Openverse and Pixabay (optional
  `PIXABAY_API_KEY`), each credited on screen. Never images from a web search.
  - **Safe and positive only:** a word filter on each picture's title, tags, description and
    Commons categories (nudity, violence, death, hate, drugs, graffiti, political murals,
    kissing). Then Gemini looks at the pictures and turns down any that is unsafe (nude
    paintings too), gloomy or off the subject (a random street or car). The picture is replaced
    by another search's, or by one already passed. When Gemini is busy it tries again a minute
    later.
  - **People:** a person's photo is used only when it surely shows them: their Wikipedia
    article's picture, Commons files that "depict" them, their own Commons category, or a file
    with their full name and the story's context. A search phrase with a person's name is never
    searched as such (it finds namesakes, places and old documents). The investor series shows
    the investor's photos in the opening, in the scenes about them, and on the thumbnail. Other
    people a scene is about (Gemini names them) get their photo the same way.
  - **Photos added by hand:** `jobs/people_photos.json` maps a person's name to photos you add
    yourself: a file in `jobs/assets/people/` or a `url`, with its `license` (required),
    `author` (required for CC BY) and `source` for the on-screen credit. They come first, for
    the investor and for anyone a scene is about, in every series. Add only photos whose
    license allows a monetized video (a CC BY Flickr photo, a press photo cleared for media use,
    a licensed agency photo). Gemini does not check them.
  - **No photo at all** (none free, none added by hand; e.g. Peter Lynch): the opening shows a
    name card instead (their Thai and English name and what they are known for). Copyrighted
    photos are never searched for.
  - The photos move slowly (Ken Burns), with optional quiet music from `jobs/assets/music/`
    (`STORY_MUSIC_VOLUME`).
- **Where it goes:**
  - the full video on YouTube (chapters as timestamps in the description, category Education)
    and as a Facebook Page video;
  - a deep-insight thread on Threads (the story, 5–7 insights, a link to the video);
  - a vertical teaser of up to 88 seconds (`STORY_TEASER_SECONDS`; the opening, the chart, "watch
    the full story") as a YouTube Short, a Facebook Reel, on TikTok and as an Instagram Reel.
  - `STORY_DESTINATIONS` picks them (default: all of `youtube,facebook,threads,short,reel,tiktok,instagram`).
- **No repeats:** each run tells the next story not up yet. A mark in Upstash Redis keeps every
  destination a story reached, so a rerun with `story` posts only the missing ones.
- **Voice:** edge-tts (`STORY_VOICE`, default `th-TH-NiwatNeural`), not Gemini TTS.
- **YouTube quota:** a story is 2 uploads (the video and the Short) of the default 100 a day (see
  [post-schedule.md](post-schedule.md#youtube-quota)).
- **Settings:** set `STORY_CONTACT` so Wikimedia allows the photo downloads (without it,
  Wikimedia often answers "busy" or 429). The schedules are made with
  `scripts/qstash_story_schedule.ps1 -Series investor|crash|company`.

---

## On demand only

### One stock (on demand)
**Actions → Stock Post → Run workflow**, with a ticker.
- **Content:** price situation (1-year chart, 50 / 200-day averages, 52-week range), what the
  company does, market cap, revenue and profit, EPS against estimates, P/E, P/BV, FCF yield, ROE
  and D/E next to the stock's own multi-year average, and up to 3 facts from recent headlines.
- **No opinion:** never "cheap", "expensive", "buy" or "sell". Valuation is compared only with the
  stock's own past.

### Ask a question (on demand)
**Actions → Ask Post → Run workflow**, with an investor question in Thai or English.
- **How:** Gemini turns the question into one of 4 analyses, and the code calculates it from
  Yahoo Finance history:
  - **correlation:** how 2 assets move together;
  - **compare:** return, risk and worst fall of 2–5 assets;
  - **drawdown:** how often and how deep one asset fell, and how long it took to recover;
  - **seasonality:** which months are usually up or down.
- **Can't answer:** "why" questions, news or predictions. Nothing is posted, and the log says why.
- One question post a day. Tick **force** for a second.

---

## Jobs that don't post

| Job | When | What | Workflow |
|---|---|---|---|
| Screener data refresh | Daily 05:00 | Downloads prices and fundamentals and saves `data/*.json`, which the market, movers, health, tonight and week-ahead posts read | `daily.yml` |
| eToro bot | Tue–Sat 05:00 | Trading bot | `etoro_bot.yml` |
| Weekly movers email | Sun 07:00 | An email summary of the week | `weekly.yml` |
