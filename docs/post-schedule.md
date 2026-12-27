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
| 07:30       | Every day           | World news post ¹¹            | ✅  | ✅       |      |       | ✅     | ✅      | `fb_post.yml`         |
| 08:00       | Every day ¹         | World market summary          | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `market_post.yml`     |
| 08:00       | Mon                 | US market health check        | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `health_post.yml`     |
| 08:30       | Every day ¹         | S&P 500 top gainers / losers ¹² | ✅  | ✅       |      |       | ✅     | ✅      | `movers_post.yml`     |
| 08:30       | Sun                 | Proof by numbers study        | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `proof_post.yml`      |
| 08:30       | Sun                 | Proof by numbers, long video ⁸ | ✅  |         | ✅   |       | ✅     | ✅      | `proof_post.yml`      |
| 09:00–15:00 | Mon–Fri, every hour | Earnings preview ²            | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `earnings_post.yml`   |
| 09:30       | Mon–Fri ³           | Thai stock market news ¹³     | ✅  | ✅       |      |       | ✅     | ✅      | `th_post.yml`         |
| 11:30       | Mon                 | Legendary investor video ⁶    | ✅  | ✅       | ✅   |       | ✅     | ✅      | `story_post.yml`      |
| 11:30       | Wed                 | Company rise and fall video ⁶ | ✅  | ✅       | ✅   |       | ✅     | ✅      | `story_post.yml`      |
| 11:30       | Sat                 | Market crash story video ⁶    | ✅  | ✅       | ✅   |       | ✅     | ✅      | `story_post.yml`      |
| 11:45       | Tue, Fri            | House view (big firm outlook) ⁴ | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `house_view_post.yml` |
| 11:45       | Fri, about monthly  | House view roundup, long video ¹⁰ | ✅  | ✅       | ✅   |       | ✅     | ✅      | `house_view_post.yml` |
| 11:45       | Wed, Sat            | Investor quote, explained     | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `quote_post.yml`      |
| 11:45       | Thu                 | Investing concept of the week | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `concept_post.yml`    |
| 11:45       | Thu                 | Investing concept, long video ⁹ | ✅  | ✅       | ✅   |       | ✅     | ✅      | `concept_post.yml`    |
| 12:15       | Sun                 | Weekly recap video ⁷          | ✅  | ✅       | ✅   |       | ✅     | ✅      | `weekly_video.yml`    |
| 12:30       | Every day           | Technology news ¹⁸            | ✅  | ✅       |      |       | ✅     | ✅      | `tech_post.yml`       |
| 14:00       | Sat                 | S&P 500 52-week gainers / losers ¹⁶ | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `movers_52w_post.yml` |
| 14:00       | Sun                 | SET100 52-week gainers / losers ¹⁷ | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `set_52w_post.yml`    |
| 16:00       | Every day           | Topic of the day (news story) | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `topic_post.yml`      |
| 17:00       | Mon–Fri ³           | SET top gainers / losers      | ✅  | ✅       | ✅   | ✅    | ✅     | ✅      | `set_movers_post.yml` |
| 17:30       | Every day           | Asia + Europe news ¹⁴         | ✅  | ✅       |      |       | ✅     | ✅      | `asia_post.yml`       |
| 19:00       | Mon–Fri ⁵           | Tonight watchlist ¹⁵          | ✅  | ✅       |      |       | ✅     | ✅      | `tonight_post.yml`    |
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
   seconds goes out as a YouTube Short, a Facebook Reel, on TikTok and as an Instagram Reel. The voice is edge-tts, not
   Gemini TTS. Schedules: `scripts/qstash_story_schedule.ps1` (`-Series crash` / `-Series company` / `-Series investor`).
   A story is 2 YouTube uploads (the video and the Short); see [YouTube quota](#youtube-quota).
7. **Weekly recap video:** the week's markets, news, S&P 500 movers and the week ahead as a
   5-10 minute video on YouTube and as a Facebook Page video, with a Threads post. No teaser by
   default (add `short,reel,tiktok` to `WEEKLY_VIDEO_DESTINATIONS` for one of up to 59 seconds). The voice is edge-tts. Schedule:
   `scripts/qstash_weekly_schedule.ps1 -Job video`. 12:15 is the earliest time the economic
   calendar shows next week all year (it switches at Sunday 00:00 New York time: 12:00 Thailand
   time in winter, 11:00 in summer).
8. **Proof by numbers, long video:** the Sunday study as a 4-8 minute video on YouTube and as a
   Facebook Page video, with a Threads post and its link, and a vertical teaser of up to 59
   seconds as a YouTube Short, a Reel and on TikTok (off by default: `PROOF_LONG_DESTINATIONS` is
   `youtube,facebook`; add `threads`, `short`, `reel`, `tiktok` to turn them on). The voice is edge-tts. The last step of `proof_post.yml`, after the
   post and the short video (no schedule of its own).
9. **Investing concept, long video:** the concept post as a 5-10 minute explainer on YouTube and
   as a Facebook Page video, with a Threads post and its link. No vertical teaser by default (add
   `short,reel,tiktok` to `CONCEPT_LONG_DESTINATIONS` for one of up to 59 seconds). The voice is
   edge-tts. The last step of `concept_post.yml`, after the post and the short video.
10. **House view roundup, long video:** the outlooks posted lately in one 5-10 minute video on
    YouTube and as a Facebook Page video, with a Threads post and its link. No vertical teaser by default
    (add `short,reel,tiktok` to `HOUSE_ROUNDUP_DESTINATIONS` for one of up to 59 seconds). The last
    step of `house_view_post.yml`; it makes one only on a Friday at least 25 days after the last
    roundup with at least 3 outlooks posted since (about monthly from late November to January and
    in July). The voice is edge-tts.
11. **World news video:** the post's top 3 news points as a short video (`jobs/news_video.py`),
    to TikTok and YouTube Shorts only (no Reel, Story or Instagram). YouTube on
    `NEWS_VIDEO_YOUTUBE_DAYS`, default `all` (every day); set Thai weekdays such as
    `tue,thu,sat` to limit it.
12. **S&P 500 movers video:** the gainers and losers (each with its card) as a short video
    (`jobs/movers_video.py`), to TikTok and YouTube Shorts only (no Reel, Story or Instagram).
    Once per US session, like the post (Tue–Sat). Set `MOVERS_VIDEO_DESTINATIONS` to change where
    it goes, or `MOVERS_VIDEO=off` to turn it off.
13. **Thai news video:** the post's top 3 news points as a short video (`jobs/news_video.py
    --region th`), to TikTok and YouTube Shorts only (no Reel, Story or Instagram). Same
    settings as the world news video (`NEWS_VIDEO_POINTS`, `NEWS_VIDEO_DESTINATIONS`,
    `NEWS_VIDEO_YOUTUBE_DAYS`). Set `TH_VIDEO=off` to turn it off.
14. **Asia + Europe news video:** the same, from the 17:30 post (`jobs/news_video.py --region
    asia`), to TikTok and YouTube Shorts only, every day. Set `ASIA_VIDEO=off` to turn it off.
15. **Tonight watchlist video:** tonight's key events, the companies reporting and where US
    markets closed as a short video (`jobs/tonight_video.py`), to TikTok and YouTube Shorts only
    (no Reel, Story or Instagram). Set `TONIGHT_VIDEO_DESTINATIONS` to change where it goes, or
    `TONIGHT_VIDEO=off` to turn it off.
16. **S&P 500 52-week movers:** the 5 stocks that rose and the 5 that fell the most over 52
    weeks (Friday's close vs the close 52 weeks before), each with its 52-week high / low
    (`jobs/movers_52w_post.py`, also on Instagram), then the video (`jobs/movers_52w_video.py`,
    also as an Instagram Reel and Story). Once per week, on Saturday: the same Friday session as
    the 08:30 daily movers post, but over 52 weeks.
    Schedule: `scripts/qstash_movers_52w_schedule.ps1`. Set `MOVERS_52W_VIDEO_DESTINATIONS`
    to change where the video goes.
17. **SET100 52-week movers:** the same for the SET100: the 5 stocks that rose and the 5 that
    fell the most over 52 weeks (Friday's SET close vs the close 52 weeks before, prices in
    baht), each with its 52-week high / low and a reason from its Thai headlines
    (`jobs/set_52w_post.py`, also on Instagram), then the video (`jobs/set_52w_video.py`, also
    as an Instagram Reel and Story). Once per week, on Sunday. The SET's website blocks
    scripts, so the SET100 is the 100 largest SET stocks by market cap (no REITs / funds or
    little traded stocks) unless `SET_52W_SYMBOLS` lists the official members. Its prices
    come from Redis, where the Saturday 05:00 daily run puts them (`jobs/set_prices.py`).
    Schedule: `scripts/qstash_set_52w_schedule.ps1`. Set `SET_52W_VIDEO_DESTINATIONS` to
    change where the video goes.
18. **Technology news:** the 8 biggest technology stories in the world (`TECH_POINTS`), in the same
    layout as the world news post (`jobs/fb_post.py --region tech`), then its top 3 points as a
    short video (`jobs/news_video.py --region tech`), to TikTok and YouTube Shorts only. Same video
    settings as the world news video; set `TECH_VIDEO=off` to turn the video off.
    Schedule: `scripts/qstash_tech_schedule.ps1`.

## Week at a glance

| Time        | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|-------------|-----|-----|-----|-----|-----|-----|-----|
| 07:30       | News 📱▶ | News 📱▶ | News 📱▶ | News 📱▶ | News 📱▶ | News 📱▶ | News 📱▶ |
| 08:00       | Health 🎬 | Market 🎬 | Market 🎬 | Market 🎬 | Market 🎬 | Market weekly 🎬 | – |
| 08:30       | – | Movers 📱▶ | Movers 📱▶ | Movers 📱▶ | Movers 📱▶ | Movers 📱▶ | Proof 🎬 + long 📺 |
| 09:00–15:00 | Earnings 🎬 | Earnings 🎬 | Earnings 🎬 | Earnings 🎬 | Earnings 🎬 | – | – |
| 09:30       | Thai news 📱▶ | Thai news 📱▶ | Thai news 📱▶ | Thai news 📱▶ | Thai news 📱▶ | – | – |
| 11:30       | Investor story 🎬 | – | Company story 🎬 | – | – | Crash story 🎬 | – |
| 11:45       | – | House view 🎬 | Quote 🎬 | Concept 🎬 + long 📺 | House view 🎬 (+ roundup 📺 monthly) | Quote 🎬 | – |
| 12:15       | – | – | – | – | – | – | Weekly recap 🎬 |
| 12:30       | Tech news 📱▶ | Tech news 📱▶ | Tech news 📱▶ | Tech news 📱▶ | Tech news 📱▶ | Tech news 📱▶ | Tech news 📱▶ |
| 14:00       | – | – | – | – | – | 52-week movers 🎬 | SET100 52-week movers 🎬 |
| 16:00       | Topic 🎬 | Topic 🎬 | Topic 🎬 | Topic 🎬 | Topic 🎬 | Topic 🎬 | Topic 🎬 |
| 17:30       | Asia news 📱▶ | Asia news 📱▶ | Asia news 📱▶ | Asia news 📱▶ | Asia news 📱▶ | Asia news 📱▶ | Asia news 📱▶ |
| 19:00       | Tonight 📱▶ | Tonight 📱▶ | Tonight 📱▶ | Tonight 📱▶ | Tonight 📱▶ | – | Week ahead 🎬 |

🎬 = also posted as video (Reel + Story + TikTok + YouTube Short)
📱▶ = a short video on TikTok and as a YouTube Short (no Reel or Story)
📺 = a long video only (YouTube Videos tab + Facebook Page video)

## On demand only (no schedule)

Start these from GitHub: Actions -> workflow -> Run workflow.

| What | FB | Threads | Workflow |
|---|:---:|:---:|---|
| One stock: chart, valuation, fundamentals | ✅ | ✅ | `stock_post.yml` |
| Answer an investor question with price history | ✅ | ✅ | `ask_post.yml` |

The scheduled posts can also be run by hand. Each skips a post that is already up unless
`force` is ticked.

## YouTube quota

From Google's YouTube Data API quota page (checked 2026-12-20): an upload (`videos.insert`) has
its own quota, by default 100 uploads a day (and 100 a minute) per Google Cloud project, 1 unit
each. The 10,000 units a day are for the other calls (a custom thumbnail costs 50). Quotas reset
at midnight Pacific: 15:00 Thailand time in winter, 14:00 in summer, so an upload at 16:00 or
later counts toward the next day. The project's own limits are in Google Cloud Console: APIs &
Services -> YouTube Data API v3 -> Quotas & System Limits. Apart from the API, YouTube also limits
how many videos a channel can upload in 24 hours; it does not publish the number.

Uploads per quota day (winter; defaults, so no long-video teasers):

| Quota day ends | Uploads | Total |
|---|---|---|
| Mon | Topic Sun, Week ahead Sun, Asia news Sun, News, Health, Earnings, Thai news, Investor story + Short, Tech news | 10 |
| Tue | Topic Mon, SET movers Mon, Asia news Mon, Tonight Mon, News, Market, Movers, Earnings, Thai news, House view, Tech news | 11 |
| Wed | Topic Tue, SET movers Tue, Asia news Tue, Tonight Tue, News, Market, Movers, Earnings, Thai news, Company story + Short, Quote, Tech news | 13 |
| Thu | Topic Wed, SET movers Wed, Asia news Wed, Tonight Wed, News, Market, Movers, Earnings, Thai news, Concept, Concept long, Tech news | 12 |
| Fri | Topic Thu, SET movers Thu, Asia news Thu, Tonight Thu, News, Market, Movers, Earnings, Thai news, House view (+ roundup monthly), Tech news | 11-12 |
| Sat | Topic Fri, SET movers Fri, Asia news Fri, Tonight Fri, News, Market weekly, Movers, Crash story + Short, Quote, 52-week movers, Tech news | 13 |
| Sun | Topic Sat, Asia news Sat, News, Proof, Proof long, Weekly recap, SET100 52-week movers, Tech news | 8 |

House view only posts when a firm has a new outlook, and SET movers and Thai news only on SET
trading days.
Turning on a long video's teaser (`short` in its `*_DESTINATIONS`) adds 1 upload. Every day
stays far under 100, with room for reruns.

## Video TTS budget (Gemini free tier: 10 requests a day per TTS model)

There are 4 free TTS models (`TTS_MODELS` in `jobs/market_video.py`), so 40 requests per
quota day. Each spoken slide is one request; the silent logo card at the end is free. The
quota resets at midnight Pacific: 15:00 Thailand time in winter, 14:00 in summer. So a
video after the reset counts toward the next day's quota: the daily 16:00 Topic video, the
17:10 SET movers video, the daily 17:30 Asia news video, the weekday 19:00 Tonight video and
Sunday's 19:00 Week ahead video. Story videos use edge-tts and don't count. With the
backup keys `GEMINI_API_KEY_2` and `GEMINI_API_KEY_3` (other Google accounts' projects) set, a
request the first key's quota refuses goes again with key 2, then key 3: up to 40 more a day
each. The plan below no longer fits the first key alone (up to 61 of 40), so a backup key is
needed Mon–Sat; together the three keys give 120.

| Quota day ends | Videos (requests) | Total / 40 (first key) |
|---|---|---|
| Mon | Topic Sun (6), Week ahead Sun (5), Asia news Sun (5), News (5), Health (6), Earnings (6), Thai news (5), Tech news (5) | 43 |
| Tue | Topic Mon (6), SET movers Mon (5), Asia news Mon (5), Tonight Mon (5), News (5), Market (7), Movers (5), Earnings (6), Thai news (5), House view (up to 7), Tech news (5) | 61 |
| Wed | Topic Tue (6), SET movers Tue (5), Asia news Tue (5), Tonight Tue (5), News (5), Market (7), Movers (5), Earnings (6), Thai news (5), Quote (6), Tech news (5) | 60 |
| Thu | Topic Wed (6), SET movers Wed (5), Asia news Wed (5), Tonight Wed (5), News (5), Market (7), Movers (5), Earnings (6), Thai news (5), Concept (up to 6), Tech news (5) | 60 |
| Fri | Topic Thu (6), SET movers Thu (5), Asia news Thu (5), Tonight Thu (5), News (5), Market (7), Movers (5), Earnings (6), Thai news (5), House view (up to 7), Tech news (5) | 61 |
| Sat | Topic Fri (6), SET movers Fri (5), Asia news Fri (5), Tonight Fri (5), News (5), Market weekly (7), Movers (5), Quote (6), 52-week movers (5) †, Tech news (5) | 54 |
| Sun | Topic Sat (6), Asia news Sat (5), News (5), Proof (6), SET100 52-week movers (5) ‡, Tech news (5) | 32 |

† The 52-week movers video (Saturday 14:00) runs just before the 15:00 winter reset, so it counts
toward Saturday's quota day. In summer the reset is at 14:00, so it may count toward Sunday's
(then Sat 49, Sun 37).

‡ The SET100 52-week movers video (Sunday 14:00) also runs before the 15:00 winter reset, so it
counts toward Sunday's quota day. In summer it may count toward Monday's (then Mon 48, over the
first key's 40: the backup key takes the rest).

Earnings is only the day's first preview video, and House view only runs on days a firm has
a new outlook. SET movers (17:10, after the reset, so it counts toward the next day) and Thai
news only run on SET trading days; Tonight only on nights with data or earnings. The spare requests also cover clips the code rejects (it then retries on the
next model, and the rejected request still counts), the market video's fallback of reading
the whole script in one more request, and manual re-runs.

If the quota runs out, the video is not posted (unless `VIDEO_ALLOW_SILENT=on`), and the
next run tries again.
