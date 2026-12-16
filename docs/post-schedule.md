# Post schedule

All times are Thailand time (Asia/Bangkok). Upstash QStash starts every scheduled job by
calling the GitHub `workflow_dispatch` API. The `cron:` lines in `.github/workflows/*.yml`
are comments only, so to change a time, edit the schedule in the Upstash console
(QStash -> Schedules).

**Outputs**

- **FB**: a Facebook Page post (long videos: a Facebook Page video).
- **Threads**: a Threads post with replies.
- **Reel**: a Facebook Reel.
- **Story**: a Facebook Story.
- **TikTok**: the same video posted to TikTok.
- **YouTube**: the same video as a YouTube Short (story videos: also the full video).

Every video has a Gemini TTS voice-over.

## Daily timeline

| Time        | Days                | What                          | FB | Threads | Reel | Story | TikTok | YouTube | Workflow              |
|-------------|---------------------|-------------------------------|:--:|:-------:|:----:|:-----:|:------:|:-------:|-----------------------|
| 05:00       | Every day           | Screener data refresh (no post) |    |         |      |       |        |         | `daily.yml`           |
| 05:00       | Tue–Sat             | eToro bot (no post)           |    |         |      |       |        |         | `etoro_bot.yml`       |
| 07:00       | Sun                 | Weekly movers email (no post) |    |         |      |       |        |         | `weekly.yml`          |
| 07:30       | Every day           | World news post               | ✅  | ✅       |      |       |        |         | `fb_post.yml`         |
| 08:00       | Every day ¹         | World market summary          | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `market_post.yml`     |
| 08:00       | Mon                 | US market health check        | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `health_post.yml`     |
| 08:30       | Every day ¹         | S&P 500 top gainers / losers  | ✅  | ✅       |      |       |        |         | `movers_post.yml`     |
| 08:30       | Sun                 | Proof by numbers study        | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `proof_post.yml`      |
| 08:30       | Sun                 | Proof by numbers, long video ⁸ | ✅  |         | ✅   |       | ✅     | ✅      | `proof_post.yml`      |
| 09:00–15:00 | Mon–Fri, every hour | Earnings preview ²            | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `earnings_post.yml`   |
| 09:30       | Mon–Fri ³           | Thai stock market news        | ✅  | ✅       |      |       |        |         | `th_post.yml`         |
| 11:30       | Mon                 | Legendary investor video ⁶    | ✅  | ✅       | ✅   |       | ✅     | ✅      | `story_post.yml`      |
| 11:30       | Wed                 | Company rise and fall video ⁶ | ✅  | ✅       | ✅   |       | ✅     | ✅      | `story_post.yml`      |
| 11:30       | Sat                 | Market crash story video ⁶    | ✅  | ✅       | ✅   |       | ✅     | ✅      | `story_post.yml`      |
| 11:45       | Tue, Fri            | House view (big firm outlook) ⁴ | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `house_view_post.yml` |
| 11:45       | Fri, about monthly  | House view roundup, long video ¹⁰ | ✅  | ✅       | ✅   |       | ✅     | ✅      | `house_view_post.yml` |
| 11:45       | Wed, Sat            | Investor quote, explained     | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `quote_post.yml`      |
| 11:45       | Thu                 | Investing concept of the week | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `concept_post.yml`    |
| 11:45       | Thu                 | Investing concept, long video ⁹ | ✅  | ✅       | ✅   |       | ✅     | ✅      | `concept_post.yml`    |
| 12:15       | Sun                 | Weekly recap video ⁷          | ✅  | ✅       | ✅   |       | ✅     | ✅      | `weekly_video.yml`    |
| 16:00       | Every day           | Topic of the day (news story) | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `topic_post.yml`      |
| 17:10       | Mon–Fri ³           | SET top gainers / losers      | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `set_movers_post.yml` |
| 17:30       | Every day           | Asia + Europe news            | ✅  | ✅       |      |       |        |         | `asia_post.yml`       |
| 19:00       | Mon–Fri ⁵           | Tonight watchlist             | ✅  | ✅       |      |       |        |         | `tonight_post.yml`    |
| 19:00       | Sun                 | Week ahead outlook            | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `outlook_post.yml`    |

1. **Market summary and movers:** each job runs every day but posts once per US session.
   - Tue–Fri: the daily post, with 1-day changes.
   - Sat: the market summary posts the weekly version (1-week changes). Movers posts the
     Friday session.
   - Sun and Mon: both find the post already up and skip.
   - The market video follows the post. Set `MARKETS_VIDEO=off` to turn it off.
2. **Earnings preview:** each hourly run posts the next large company that reports tonight,
   largest first, up to `EARNINGS_MAX` a day (default 7). Only the day's first preview also
   gets the video.
3. **Thai news and SET movers:** skipped on SET holidays (`jobs/th_calendar.json`).
4. **House view:** posts only when a firm has a new outlook. Most come from mid-November to
   December and from June to July. Otherwise nothing is posted.
5. **Tonight watchlist:** no post on a night with no economic data and no earnings.
6. **Story videos:** an 8-10 minute video of the next story of the series: Monday a legendary
   investor (`jobs/investor_stories.json`), Wednesday a company's rise and fall
   (`jobs/company_stories.json`), Saturday a market crash (`jobs/crash_stories.json`). Each is posted to YouTube and as a normal Facebook Page video, with a deep-insight thread
   on Threads (5-7 insights and a link to the full video). A vertical teaser of up to 88
   seconds goes out as a YouTube Short, a Reel and on TikTok. The voice is edge-tts, not
   Gemini TTS. Schedules: `scripts/qstash_story_schedule.ps1` (`-Series crash` / `-Series company` / `-Series investor`).
   YouTube quota: 10,000 units a day, reset at 15:00 Thailand time, 1,600 per upload. With the
   story's 2 uploads (the video and the Short), the day up to 15:00 comes to at most 9,600 on
   Monday and Wednesday and 8,000 on Saturday. Monday and Wednesday have no room for a rerun.
7. **Weekly recap video:** the week's markets, news, S&P 500 movers and the week ahead as a
   5-10 minute video on YouTube and as a Facebook Page video, with a Threads post and a teaser of
   up to 59 seconds as a YouTube Short, a Reel and on TikTok. The voice is edge-tts. Schedule:
   `scripts/qstash_weekly_schedule.ps1 -Job video`. 12:15 is the earliest time the economic
   calendar shows next week all year (it switches at Sunday 00:00 New York time: 12:00 Thailand
   time in winter, 11:00 in summer).
8. **Proof by numbers, long video:** the Sunday study as a 4-8 minute video on YouTube and as a
   Facebook Page video, with a Threads post and its link, and a vertical teaser of up to 59
   seconds as a YouTube Short, a Reel and on TikTok (off by default: `PROOF_LONG_DESTINATIONS` is
   `youtube,facebook`; add `threads`, `short`, `reel`, `tiktok` to turn them on). The voice is edge-tts. The last step of `proof_post.yml`, after the
   post and the short video (no schedule of its own).
   YouTube quota from Saturday 15:00 to Sunday 15:00: Saturday's topic Short, the proof Short,
   this video and its teaser, and the weekly recap video and its Short: 9,600 units, no room for a
   rerun.
9. **Investing concept, long video:** the concept post as a 5-10 minute explainer on YouTube and
   as a Facebook Page video, with a Threads post and its link, and a vertical teaser of up to 59
   seconds as a YouTube Short, a Reel and on TikTok (on by default: `short,reel,tiktok` in
   `CONCEPT_LONG_DESTINATIONS`). The voice is edge-tts. The last step of `concept_post.yml`, after
   the post and the short video.
   YouTube quota from Wednesday 15:00 to Thursday 15:00: Wednesday's topic Short, Thursday's
   market, earnings and concept Shorts, and this video and its teaser: 9,600 units, no room for a
   rerun.
10. **House view roundup, long video:** the outlooks posted lately in one 5-10 minute video on
    YouTube and as a Facebook Page video, with a Threads post and its link, and a vertical teaser of
    up to 59 seconds as a YouTube Short, a Reel and on TikTok (on by default: `short,reel,tiktok` in
    `HOUSE_ROUNDUP_DESTINATIONS`). The last
    step of `house_view_post.yml`; it makes one only on a Friday at least 25 days after the last
    roundup with at least 3 outlooks posted since (about monthly from late November to January and
    in July). The voice is edge-tts. YouTube quota from Thursday 15:00 to Friday 15:00: Thursday's
    topic Short, Friday's market, earnings and house view Shorts, and this video and its teaser:
    9,600 units, no room for a rerun.

## Week at a glance

| Time        | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|-------------|-----|-----|-----|-----|-----|-----|-----|
| 07:30       | News | News | News | News | News | News | News |
| 08:00       | Health 🎬 | Market 🎬 | Market 🎬 | Market 🎬 | Market 🎬 | Market weekly 🎬 | – |
| 08:30       | – | Movers | Movers | Movers | Movers | Movers | Proof 🎬 + long 📺 |
| 09:00–15:00 | Earnings 🎬 | Earnings 🎬 | Earnings 🎬 | Earnings 🎬 | Earnings 🎬 | – | – |
| 09:30       | Thai news | Thai news | Thai news | Thai news | Thai news | – | – |
| 11:30       | Investor story 🎬 | – | Company story 🎬 | – | – | Crash story 🎬 | – |
| 11:45       | – | House view 🎬 | Quote 🎬 | Concept 🎬 + long 📺 | House view 🎬 (+ roundup 📺 monthly) | Quote 🎬 | – |
| 12:15       | – | – | – | – | – | – | Weekly recap 🎬 |
| 16:00       | Topic 🎬 | Topic 🎬 | Topic 🎬 | Topic 🎬 | Topic 🎬 | Topic 🎬 | Topic 🎬 |
| 17:10       | SET movers 🎬 | SET movers 🎬 | SET movers 🎬 | SET movers 🎬 | SET movers 🎬 | – | – |
| 17:30       | Asia news | Asia news | Asia news | Asia news | Asia news | Asia news | Asia news |
| 19:00       | Tonight | Tonight | Tonight | Tonight | Tonight | – | Week ahead 🎬 |

🎬 = also posted as video (Reel + Story + TikTok + YouTube Short)
📺 = a long video only (YouTube Videos tab + Facebook Page video)

## On demand only (no schedule)

Start these from GitHub: Actions -> workflow -> Run workflow.

| What | FB | Threads | Workflow |
|---|:---:|:---:|---|
| One stock: chart, valuation, fundamentals | ✅ | ✅ | `stock_post.yml` |
| Answer an investor question with price history | ✅ | ✅ | `ask_post.yml` |

The scheduled posts can also be run by hand. Each skips a post that is already up unless
`force` is ticked.

## Video TTS budget (Gemini free tier: 10 requests a day per TTS model)

There are 4 free TTS models (`TTS_MODELS` in `jobs/market_video.py`), so 40 requests per
quota day. Each spoken slide is one request; the silent logo card at the end is free. The
quota resets at midnight Pacific: 15:00 Thailand time in winter, 14:00 in summer. So a
video after the reset counts toward the next day's quota: the daily 16:00 Topic video and
Sunday's 19:00 Week ahead video. Story videos use edge-tts and don't count. With the
backup key `GEMINI_API_KEY_2` (a second Google account's project) set, a request the first
key's quota refuses goes again with it: up to 40 more a day, as spare; the plan below still
fits the first key alone.

| Quota day ends | Videos (requests) | Total / 40 |
|---|---|---|
| Mon | Topic Sun (6), Week ahead Sun (5), Health (6), Earnings (6) | 23 |
| Tue | Topic Mon (6), Market (7), Earnings (6), House view (up to 7) | 26 |
| Wed | Topic Tue (6), Market (7), Earnings (6), Quote (6) | 25 |
| Thu | Topic Wed (6), Market (7), Earnings (6), Concept (up to 6) | 25 |
| Fri | Topic Thu (6), Market (7), Earnings (6), House view (up to 7) | 26 |
| Sat | Topic Fri (6), Market weekly (7), Quote (6) | 19 |
| Sun | Topic Sat (6), Proof (6) | 12 |

Earnings is only the day's first preview video, and House view only runs on days a firm has
a new outlook. The spare requests also cover clips the code rejects (it then retries on the
next model, and the rejected request still counts), the market video's fallback of reading
the whole script in one more request, and manual re-runs.

If the quota runs out, the video is not posted (unless `VIDEO_ALLOW_SILENT=on`), and the
next run tries again.
