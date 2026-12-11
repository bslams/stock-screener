# Post schedule

All times are Thailand time (Asia/Bangkok). Upstash QStash starts every scheduled job by
calling the GitHub `workflow_dispatch` API. The `cron:` lines in `.github/workflows/*.yml`
are comments only, so to change a time, edit the schedule in the Upstash console
(QStash -> Schedules).

**Outputs**

- **Post**: a Facebook Page post plus a Threads post with replies.
- **Reel**: a Facebook Reel.
- **Story**: a Facebook Story.
- **TikTok**: the same video posted to TikTok.

Every video has a Gemini TTS voice-over.

## Daily timeline

| Time        | Days                | What                          | Post | Reel | Story | TikTok | Workflow              |
|-------------|---------------------|-------------------------------|:----:|:----:|:-----:|:------:|-----------------------|
| 05:00       | Every day           | Screener data refresh (no post) |    |      |       |        | `daily.yml`           |
| 05:00       | Tue–Sat             | eToro bot (no post)           |      |      |       |        | `etoro_bot.yml`       |
| 07:00       | Sun                 | Weekly movers email (no post) |      |      |       |        | `weekly.yml`          |
| 07:30       | Every day           | World news post               | ✅   |      |       |        | `fb_post.yml`         |
| 08:00       | Every day ¹         | World market summary          | ✅   | ✅   | ✅    | ✅     | `market_post.yml`     |
| 08:00       | Mon                 | US market health check        | ✅   | ✅   | ✅    | ✅     | `health_post.yml`     |
| 08:30       | Every day ¹         | S&P 500 top gainers / losers  | ✅   |      |       |        | `movers_post.yml`     |
| 08:30       | Sun                 | Proof by numbers study        | ✅   | ✅   | ✅    | ✅     | `proof_post.yml`      |
| 09:00–15:00 | Mon–Fri, every hour | Earnings preview ²            | ✅   | ✅   | ✅    | ✅     | `earnings_post.yml`   |
| 09:30       | Mon–Fri ³           | Thai stock market news        | ✅   |      |       |        | `th_post.yml`         |
| 11:30       | Mon                 | Legendary investor video ⁶    |      | ✅   |       | ✅     | `story_post.yml`      |
| 11:30       | Sat                 | Market crash story video ⁶    |      | ✅   |       | ✅     | `story_post.yml`      |
| 11:30       | Sun                 | Company rise and fall video ⁶ |      | ✅   |       | ✅     | `story_post.yml`      |
| 11:45       | Tue, Fri            | House view (big firm outlook) ⁴ | ✅ | ✅   | ✅    | ✅     | `house_view_post.yml` |
| 11:45       | Wed, Sat            | Investor quote, explained     | ✅   | ✅   | ✅    | ✅     | `quote_post.yml`      |
| 11:45       | Thu                 | Investing concept of the week | ✅   | ✅   | ✅    | ✅     | `concept_post.yml`    |
| 16:00       | Every day           | Topic of the day (news story) | ✅   | ✅   | ✅    | ✅     | `topic_post.yml`      |
| 17:30       | Every day           | Asia + Europe news            | ✅   |      |       |        | `asia_post.yml`       |
| 19:00       | Mon–Fri ⁵           | Tonight watchlist             | ✅   |      |       |        | `tonight_post.yml`    |
| 19:00       | Sun                 | Week ahead outlook            | ✅   | ✅   | ✅    | ✅     | `outlook_post.yml`    |

1. **Market summary and movers:** each job runs every day but posts once per US session.
   - Tue–Fri: the daily post, with 1-day changes.
   - Sat: the market summary posts the weekly version (1-week changes). Movers posts the
     Friday session.
   - Sun and Mon: both find the post already up and skip.
   - The market video follows the post. Set `MARKETS_VIDEO=off` to turn it off.
2. **Earnings preview:** each hourly run posts the next large company that reports tonight,
   largest first, up to `EARNINGS_MAX` a day (default 7). Only the day's first preview also
   gets the video.
3. **Thai news:** skipped on SET holidays (`jobs/th_calendar.json`).
4. **House view:** posts only when a firm has a new outlook. Most come from mid-November to
   December and from June to July. Otherwise nothing is posted.
5. **Tonight watchlist:** no post on a night with no economic data and no earnings.
6. **Story videos:** an 8-10 minute video of the next story of the series: Monday a legendary
   investor (`jobs/investor_stories.json`), Saturday a market crash (`jobs/crash_stories.json`),
   Sunday a company's rise and fall (`jobs/company_stories.json`). Each is posted to YouTube and as a normal Facebook Page video, with a deep-insight thread
   on Threads (5-7 insights and a link to the full video). A vertical teaser of up to 88
   seconds goes out as a YouTube Short, a Reel and on TikTok. The voice is edge-tts, not
   Gemini TTS. Schedules: `scripts/qstash_story_schedule.ps1` (`-Series crash` / `-Series company` / `-Series investor`).
   Monday is the only weekday with room in the YouTube quota (10,000 units a day, reset at
   15:00 Thailand time; 1,600 per upload): the story's 2 uploads bring Sunday 15:00 to Monday
   15:00 to 8,000, the same as Saturday. Other days would reach 9,600 or more.

## Week at a glance

| Time        | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|-------------|-----|-----|-----|-----|-----|-----|-----|
| 07:30       | News | News | News | News | News | News | News |
| 08:00       | Health 🎬 | Market 🎬 | Market 🎬 | Market 🎬 | Market 🎬 | Market weekly 🎬 | – |
| 08:30       | – | Movers | Movers | Movers | Movers | Movers | Proof 🎬 |
| 09:00–15:00 | Earnings 🎬 | Earnings 🎬 | Earnings 🎬 | Earnings 🎬 | Earnings 🎬 | – | – |
| 09:30       | Thai news | Thai news | Thai news | Thai news | Thai news | – | – |
| 11:30       | Investor story 🎬 | – | – | – | – | Crash story 🎬 | Company story 🎬 |
| 11:45       | – | House view 🎬 | Quote 🎬 | Concept 🎬 | House view 🎬 | Quote 🎬 | – |
| 16:00       | Topic 🎬 | Topic 🎬 | Topic 🎬 | Topic 🎬 | Topic 🎬 | Topic 🎬 | Topic 🎬 |
| 17:30       | Asia news | Asia news | Asia news | Asia news | Asia news | Asia news | Asia news |
| 19:00       | Tonight | Tonight | Tonight | Tonight | Tonight | – | Week ahead 🎬 |

🎬 = also posted as video (Reel + Story + TikTok)

## On demand only (no schedule)

Start these from GitHub: Actions -> workflow -> Run workflow.

| What | Post | Workflow |
|---|:---:|---|
| One stock: chart, valuation, fundamentals | ✅ | `stock_post.yml` |
| Answer an investor question with price history | ✅ | `ask_post.yml` |

The scheduled posts can also be run by hand. Each skips a post that is already up unless
`force` is ticked.

## Video TTS budget (Gemini free tier: 10 requests a day per TTS model)

| Day | Videos that use TTS |
|---|---|
| Every day | Market (about 7) and Topic (about 6), plus the first earnings video on weekdays |
| Mon | + Health |
| Tue, Fri | + House view (up to 7) |
| Wed, Sat | + Quote (about 6) |
| Thu | + Concept (up to 6) |
| Sun | + Proof; Week ahead (about 5, at 19:00: counts toward Monday's quota, which resets at 15:00) |

If the quota runs out, the video is not posted (unless `VIDEO_ALLOW_SILENT=on`), and the
next run tries again.
