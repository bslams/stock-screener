"""Central configuration for the S&P 500 screener jobs.

All paths are resolved relative to the repository root so the scripts work
both locally and inside GitHub Actions.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    # Loads repo-root .env into os.environ (if present) for local runs,
    # without overriding vars already set in the real environment (e.g.
    # GitHub Actions secrets/vars).
    load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)
except ImportError:
    pass


def _get(name, default):
    """Return env var value, falling back to default when unset OR empty."""
    val = os.getenv(name)
    if val is None or str(val).strip() == "":
        return default
    return val


def _get_float(name, default):
    try:
        return float(_get(name, default))
    except (TypeError, ValueError):
        return float(default)


def _get_int(name, default):
    try:
        return int(_get(name, default))
    except (TypeError, ValueError):
        return int(default)


# --- Paths -----------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
CACHE_DIR = Path(__file__).resolve().parent / ".cache"

SCREENER_JSON = DATA_DIR / "screener.json"
NEWS_JSON = DATA_DIR / "news.json"
# Daily top gainers / losers (written by jobs.performance, read by jobs.notify).
MOVERS_JSON = DATA_DIR / "movers.json"
# Today's rebound signals (written by jobs.performance via jobs.rebound_signals,
# read by jobs.notify).
REBOUND_JSON = DATA_DIR / "rebound.json"
# Asian market index overview (jobs.markets), read by the website's Markets tab.
MARKETS_JSON = DATA_DIR / "markets.json"
# Daily P/E / P/BV / dividend-yield snapshots per market (append-only history;
# Yahoo has no index valuation history, so it builds up from the first run).
MARKETS_VALUATION_JSON = DATA_DIR / "markets_valuation.json"
# Daily bars saved from the live quote for indices Yahoo has no history for
# (the SET index); 1W / 1M / YTD / RSI for them build up from this file.
MARKETS_DAILY_JSON = DATA_DIR / "markets_daily.json"
# Market breadth: daily % of S&P 500 stocks above their 200-day average
# (written by jobs.performance, shown as a Macro row by jobs.markets).
BREADTH_JSON = DATA_DIR / "breadth.json"

# --- Screener defaults -----------------------------------------------------
DRAWDOWN_THRESHOLD = _get_float("DRAWDOWN_THRESHOLD", 70)


# Data window & timeframe
HISTORY_PERIOD = _get("HISTORY_PERIOD", "max")   # yfinance-style period
INTERVAL = _get("INTERVAL", "1wk")               # weekly candles (drawdown basis)

# Timeframe labels surfaced in the UI (screener.json's "timeframes" field).
# Candle/indicator data for the interactive chart is fetched on-demand by the
# Vercel API (frontend/api/chart.js) and cached in Redis -- this job only
# needs the "1wk" interval for drawdown/peak + fundamentals below, so it no
# longer pre-generates or commits per-symbol chart JSON files.
TIMEFRAMES = {
    "1d": {"interval": "1d", "label": "Day"},
    "1wk": {"interval": "1wk", "label": "Week"},
    "1mo": {"interval": "1mo", "label": "Month"},
}
DEFAULT_TIMEFRAME = _get("DEFAULT_TIMEFRAME", "1wk")

# --- Indicator defaults ----------------------------------------------------
EMA_FAST = _get_int("EMA_FAST", 50)
EMA_SLOW = _get_int("EMA_SLOW", 200)
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
RSI_PERIOD = 14
VPVR_ROWS = _get_int("VPVR_ROWS", 100)

# Number of stocks listed in each "most / worst change %" email section.
MOVERS_COUNT = _get_int("MOVERS_COUNT", 10)
# Max rebound alerts per email (Strong first); selloffs can trigger dozens a day.
REBOUND_MAX_ALERTS = _get_int("REBOUND_MAX_ALERTS", 10)

# --- News / email ----------------------------------------------------------
NEWS_PER_SOURCE = _get_int("NEWS_PER_SOURCE", 10)
# Daily email size: screener rows (top by score, plus any stock new to the
# list today), gainers / losers each, and news headlines overall.
EMAIL_SCREENER_TOP = _get_int("EMAIL_SCREENER_TOP", 10)
EMAIL_MOVERS_TOP = _get_int("EMAIL_MOVERS_TOP", 5)
EMAIL_NEWS_TOP = _get_int("EMAIL_NEWS_TOP", 8)
# Website link for "see the full list" (optional; e.g. https://xxx.vercel.app).
SITE_URL = _get("SITE_URL", "")
SUMMARY_MAX_WORDS = _get_int("SUMMARY_MAX_WORDS", 100)

# AI news summaries (jobs/ai_news.py, Google Gemini free tier). Without the key
# the email / site keep the plain headline list.
GEMINI_API_KEY = _get("GEMINI_API_KEY", "")
# Backup keys, each from another Google account (another Google Cloud project, so its own free
# quota: keys of the same project share one). A request the first key's quota refuses (HTTP 429)
# goes again with the second, then the third: the scripts, the posts and the TTS voice
# (ai_news.gemini_post). Optional.
GEMINI_API_KEY_2 = _get("GEMINI_API_KEY_2", "")
GEMINI_API_KEY_3 = _get("GEMINI_API_KEY_3", "")
# "-latest" follows Google's current Flash; when busy or retired, ai_news falls
# back to the newest Flash, then Flash-Lite.
GEMINI_MODEL = _get("GEMINI_MODEL", "gemini-flash-latest")
# The AI's character: tone, language, focus, length. Fixed accuracy rules
# (only the given text, no advice) always apply on top; see ai_news.RULES.
AI_NEWS_STYLE = _get("AI_NEWS_STYLE",
                     "Calm, neutral financial journalist. Plain English, short sentences, "
                     "no hype or emotional words. Lead with what matters for stock prices.")
AI_NEWS_STORIES = _get_int("AI_NEWS_STORIES", 15)   # stories in the overall brief
AI_NEWS_DETAILED = _get_int("AI_NEWS_DETAILED", 10)  # top stories summarised one by one
# Social post drafts (Facebook caption + TikTok hook / script / caption) made in
# the same Gemini call. Shown in the email and News tab to copy; never posted (the
# Facebook Page and Threads get their own post from jobs/fb_post.py, written from the news at 07:30).
AI_SOCIAL = str(_get("AI_SOCIAL", "1")).strip().lower() not in ("0", "false", "no", "off")
AI_SOCIAL_STYLE = _get("AI_SOCIAL_STYLE",
                       "Professional Thai financial writer for Thai retail investors, like a "
                       "research note from a reputable securities firm explained in plain language. "
                       "Standard, polite written Thai (not chat language or slang, not a word-for-word "
                       "translation): short, clear sentences, one idea per sentence, no filler words "
                       "such as 'นั่นเอง', 'บอกเลย' or 'ต้องบอกว่า', no exclamation marks. Say in "
                       "plain words what the news means for investors and explain any jargon in a few "
                       "words. Calm and balanced: no hype, no fear, no clickbait. Keep company names, "
                       "people's names, tickers and index names in English, but their titles and "
                       "roles in Thai (e.g. 'นายกรัฐมนตรี Narendra Modi'). Check the spelling of "
                       "every Thai word.")
# English hashtags on every post (after the AI's Thai ones; the AI adds English topic tags too)
AI_SOCIAL_TAGS = _get("AI_SOCIAL_TAGS", "#Investment #Invest #News #Economy")
AI_SOCIAL_POINTS = _get_int("AI_SOCIAL_POINTS", 8)  # news in the Facebook post (1️⃣..; max 10)
AI_SOCIAL_LANG = _get("AI_SOCIAL_LANG", "Thai")  # the post's fixed lines (date, disclaimer) are Thai
AI_SOCIAL_SERIES = _get("AI_SOCIAL_SERIES", "สรุปข่าวการลงทุนประจำวันนี้")  # series name on every post (Thai for "Today's investment news summary")
# The 07:30 post (US news only): headlines of the last NEWS_POST_LOOKBACK_HOURS from the
# US feeds (no world feeds); the NEWS_POST_STORIES biggest go to the AI, which picks the points.
NEWS_POST_LOOKBACK_HOURS = _get_int("NEWS_POST_LOOKBACK_HOURS", 24)
NEWS_POST_STORIES = _get_int("NEWS_POST_STORIES", 25)
# The news post's short video (jobs/news_video.py, after the 07:30 post; with --region th / asia
# the 09:30 Thai and 17:30 Asia + Europe posts' too, with --region tech the 12:30 technology
# post's, with the same settings; TH_VIDEO=off / ASIA_VIDEO=off / TECH_VIDEO=off turn those off): its top
# NEWS_VIDEO_POINTS news points, read aloud (one TTS request per slide: points + 2).
# Only TikTok and YouTube (no Facebook Reel / Story, no Instagram). YouTube on
# NEWS_VIDEO_YOUTUBE_DAYS: "all" (every day, the default) or Thai weekdays, e.g. "tue,thu,sat".
# The upload quota (100 a day by default) has room for it every day (docs/post-schedule.md).
NEWS_VIDEO_POINTS = _get_int("NEWS_VIDEO_POINTS", 3)
NEWS_VIDEO_DESTINATIONS = _get("NEWS_VIDEO_DESTINATIONS", "tiktok,youtube")
NEWS_VIDEO_YOUTUBE_DAYS = _get("NEWS_VIDEO_YOUTUBE_DAYS", "all")
# Facebook Page + Threads posting (jobs/fb_post.py; .github/workflows/fb_post.yml, 07:30
# Thai time via QStash): fetches the news, writes a post and publishes it. Unset = skipped.
FACEBOOK_PAGE_ID = _get("FACEBOOK_PAGE_ID", "")
FACEBOOK_PAGE_ACCESS_TOKEN = _get("FACEBOOK_PAGE_ACCESS_TOKEN", "")
# Threads posting (same job, same post as a thread). The token is a long-lived
# Threads user token (valid 60 days); the user id defaults to the token's own account.
THREADS_USER_ID = _get("THREADS_USER_ID", "me")
THREADS_ACCESS_TOKEN = _get("THREADS_ACCESS_TOKEN", "")
# Topic tag of every Threads post (Threads turns one hashtag into a topic; Thai for "investment news")
THREADS_TOPIC = _get("THREADS_TOPIC", "ข่าวการลงทุน")
# Broad investing hashtags with a large audience, after the post's own subject tags and before the
# series' (jobs/hashtags.py). Each series' *_TAGS: its own 2 (only the first 2 are used).
BROAD_TAGS = _get("BROAD_TAGS", "#หุ้น #การลงทุน")
# TikTok posting of the market video (jobs/tiktok_post.py, used by jobs/video_post.py).
# The app's key / secret, and the first token pair of the account (from its one-time
# authorization); later tokens are refreshed and kept in Upstash Redis. Unset = skipped.
TIKTOK_CLIENT_KEY = _get("TIKTOK_CLIENT_KEY", "")
TIKTOK_CLIENT_SECRET = _get("TIKTOK_CLIENT_SECRET", "")
TIKTOK_ACCESS_TOKEN = _get("TIKTOK_ACCESS_TOKEN", "")
TIKTOK_REFRESH_TOKEN = _get("TIKTOK_REFRESH_TOKEN", "")
# PUBLIC_TO_EVERYONE / MUTUAL_FOLLOW_FRIENDS / FOLLOWER_OF_CREATOR / SELF_ONLY (private);
# empty = public when the account allows it. An app not yet audited by TikTok can only post SELF_ONLY.
TIKTOK_PRIVACY_LEVEL = _get("TIKTOK_PRIVACY_LEVEL", "")
# Instagram Reels posting (jobs/ig_post.py, used by jobs/story_video.py). The account is a
# Business / Creator account linked to the Page; the id is the Page's instagram_business_account.
# The token defaults to FACEBOOK_PAGE_ACCESS_TOKEN (needs instagram_content_publish). Unset = skipped.
INSTAGRAM_USER_ID = _get("INSTAGRAM_USER_ID", "")
INSTAGRAM_ACCESS_TOKEN = _get("INSTAGRAM_ACCESS_TOKEN", "")
# Text/image posts (jobs/fb_post.platforms) only to these, comma-separated: Facebook, Threads,
# Instagram (e.g. POST_PLATFORMS=Instagram for a test run). Empty = all.
POST_PLATFORMS = _get("POST_PLATFORMS", "")
# YouTube Shorts posting of every video (jobs/youtube_post.py, used by jobs/video_post.py).
# A Google Cloud OAuth client (Desktop app) and the channel's refresh token (from
# python -m jobs.youtube_post --authorize). Unset = skipped.
YOUTUBE_CLIENT_ID = _get("YOUTUBE_CLIENT_ID", "")
YOUTUBE_CLIENT_SECRET = _get("YOUTUBE_CLIENT_SECRET", "")
YOUTUBE_REFRESH_TOKEN = _get("YOUTUBE_REFRESH_TOKEN", "")
YOUTUBE_PRIVACY = _get("YOUTUBE_PRIVACY", "public")       # public / unlisted / private
YOUTUBE_CATEGORY_ID = _get("YOUTUBE_CATEGORY_ID", "25")   # 25 News & Politics, 27 Education, 22 People & Blogs
# on = YouTube's "altered or synthetic content" label (the voice is AI text-to-speech)
YOUTUBE_SYNTHETIC = _get("YOUTUBE_SYNTHETIC", "off")
# Weekly long video (jobs/story_video.py; .github/workflows/story_post.yml): a market crash
# story of jobs/crash_stories.json, 8-10 minutes, to YouTube's main Videos tab.
# STORY_DESTINATIONS: youtube = the long video on YouTube; facebook = the same video as a
# normal (long) video of the Page; threads = a deep-insight thread about the story on Threads
# (the thumbnail, 5-7 insights, the lesson, a link to the full video); short / reel / tiktok / instagram = a vertical teaser of it (up to
# STORY_TEASER_SECONDS: the opening and the chart, then "watch the full story") as a YouTube
# Short, a Facebook Reel, on TikTok and an Instagram Reel. One without its settings (keys, tokens) is skipped.
STORY_DESTINATIONS = _get("STORY_DESTINATIONS", "youtube,facebook,threads,short,reel,tiktok,instagram")
STORY_TEASER_SECONDS = _get_int("STORY_TEASER_SECONDS", 88)   # Facebook Reels: at most 90 seconds
STORY_VOICE = _get("STORY_VOICE", "th-TH-NiwatNeural")        # edge-tts voice (male); th-TH-PremwadeeNeural: female
STORY_TTS_RATE = _get("STORY_TTS_RATE", "+0%")                # speaking speed, e.g. +10% / -5%
# Every video's length: STORY_MIN_SECONDS..STORY_MAX_SECONDS (default 8-10 minutes). The AI is
# asked for STORY_MIN_LETTERS-+15% letters; a short video then gets more scenes (deeper
# explanations of the same checked facts and chart data), only then a slightly slower voice
# (up to 8%); a long one loses scenes of its middle chapters. STORY_LETTERS_PER_SEC: the voice's speed.
STORY_MIN_SECONDS = _get_int("STORY_MIN_SECONDS", 480)
STORY_MAX_SECONDS = _get_int("STORY_MAX_SECONDS", 600)
STORY_MIN_LETTERS = _get_int("STORY_MIN_LETTERS", 8000)
STORY_LETTERS_PER_SEC = _get_float("STORY_LETTERS_PER_SEC", 14.2)
STORY_PRIVACY = _get("STORY_PRIVACY", "")                     # public / unlisted / private; empty = YOUTUBE_PRIVACY
STORY_CATEGORY_ID = _get("STORY_CATEGORY_ID", "27")           # 27 Education
# off (default) = no CC BY-SA pictures (public domain / CC0 / CC BY / Pixabay only): a ShareAlike
# picture cropped and zoomed in a video may make the video an adaptation under BY-SA
STORY_ALLOW_SA = _get("STORY_ALLOW_SA", "off")
STORY_MUSIC_VOLUME = _get_float("STORY_MUSIC_VOLUME", 0.08)   # background music (jobs/assets/music/), under the voice
# the "Enter key" click as each chapter title card moves on (0 = off; jobs/assets/sfx/enter.wav
# replaces the built-in synthesized click when present)
STORY_CARD_CLICK = _get_float("STORY_CARD_CLICK", 0.8)
# the same click at every slide change of the short videos (Reels / TikTok / Shorts of the
# market, topic, quote, house view, concept, proof, earnings and health posts); 0 = off
VIDEO_SLIDE_CLICK = _get_float("VIDEO_SLIDE_CLICK", 0.8)
STORY_TAGS = _get("STORY_TAGS", "ลงทุนยังไง,วิกฤตการเงิน,ประวัติศาสตร์การเงิน,ตลาดหุ้น,การลงทุน,market crash,financial history")
# tags of the company series (python -m jobs.story_video --series company: rise and fall of companies)
STORY_THREADS_TOPIC = _get("STORY_THREADS_TOPIC", "ประวัติศาสตร์การเงิน")   # Thai for "financial history"
COMPANY_THREADS_TOPIC = _get("COMPANY_THREADS_TOPIC", "เรื่องเล่าธุรกิจ")     # Thai for "business stories"
COMPANY_TAGS = _get("COMPANY_TAGS", "ลงทุนยังไง,เรื่องเล่าธุรกิจ,บริษัทดัง,บทเรียนธุรกิจ,หุ้น,การลงทุน,business history,company stories")
# the investor series (--series investor: legendary investors' lives, wins and mistakes)
INVESTOR_TAGS = _get("INVESTOR_TAGS", "ลงทุนยังไง,นักลงทุนระดับตำนาน,บทเรียนการลงทุน,หุ้น,การลงทุน,แนวคิดการลงทุน,legendary investors,investing lessons")
INVESTOR_THREADS_TOPIC = _get("INVESTOR_THREADS_TOPIC", "นักลงทุนระดับตำนาน")   # Thai for "legendary investors"
PIXABAY_API_KEY = _get("PIXABAY_API_KEY", "")                 # optional: more pictures (pixabay.com/api/docs)
# A contact (URL or email) in the User-Agent of picture downloads: Wikimedia refuses
# automated downloads without one (its User-Agent policy). Empty = no Wikimedia pictures.
STORY_CONTACT = _get("STORY_CONTACT", "")
# Daily movers post (jobs/movers_post.py; .github/workflows/movers_post.yml via QStash):
# the top gainers / losers of data/movers.json, with a reason from each stock's headlines.
MOVERS_POST_TOP = _get_int("MOVERS_POST_TOP", 5)  # gainers and losers each (max 10)
MOVERS_SERIES = _get("MOVERS_SERIES", "หุ้นเด่น S&P 500")  # Thai for "S&P 500 standout stocks"
MOVERS_TAGS = _get("MOVERS_TAGS", "#หุ้นอเมริกา #หุ้นUS #SP500 #USStocks #Stocks #Investment")
MOVERS_THREADS_TOPIC = _get("MOVERS_THREADS_TOPIC", "หุ้นอเมริกา")  # Thai for "US stocks"
# The movers as a short video (jobs/movers_video.py): TikTok and YouTube Shorts only
# (comma-separated; each skipped while its settings are empty). 5 TTS requests.
MOVERS_VIDEO_DESTINATIONS = _get("MOVERS_VIDEO_DESTINATIONS", "tiktok,youtube")
# Weekly 52-week movers post and video (jobs/movers_52w_post.py, jobs/movers_52w_video.py;
# .github/workflows/movers_52w_post.yml, Saturday 14:00 Thai time via QStash): the S&P 500 stocks
# that rose / fell the most over 52 weeks (latest close vs the close 52 weeks before), with each
# one's 52-week high / low and a reason from its headlines of the year, then a short video.
MOVERS_52W_TOP = _get_int("MOVERS_52W_TOP", 5)  # gainers and losers each (max 10)
MOVERS_52W_SERIES = _get("MOVERS_52W_SERIES", "หุ้นเด่นรอบ 52 สัปดาห์ S&P 500")  # "S&P 500 standouts over 52 weeks"
MOVERS_52W_TAGS = _get("MOVERS_52W_TAGS", "#หุ้นอเมริกา #หุ้นUS #SP500 #USStocks #52WeekHigh #Investment")
MOVERS_52W_THREADS_TOPIC = _get("MOVERS_52W_THREADS_TOPIC", "หุ้นอเมริกา")  # Thai for "US stocks"
# where the video goes (comma list of jobs/video_post.py's destinations / platforms: Facebook Reel
# and Story, TikTok, YouTube Short, Instagram Reel and Story; each skipped while its settings are
# empty). 5 TTS requests. The post goes to Facebook, Threads and Instagram (POST_PLATFORMS).
MOVERS_52W_VIDEO_DESTINATIONS = _get("MOVERS_52W_VIDEO_DESTINATIONS", "reel,story,tiktok,youtube,ig_reel,ig_story")
# Daily SET movers post and video (jobs/set_movers_post.py, jobs/set_movers_video.py;
# .github/workflows/set_movers_post.yml, Mon-Fri 17:10 Thai time via QStash): the SET's top
# gainers / losers of the day (Yahoo's screener, after the 16:30 close), with a reason from
# each stock's Thai headlines, then a short video (Reel, Story, TikTok, YouTube Short).
SET_MOVERS_TOP = _get_int("SET_MOVERS_TOP", 5)  # gainers and losers each (max 10)
# only SET stocks of at least this market cap (THB): leaves out the small, thinly traded ones
# (10 billion: about 150 stocks; 20 billion: about the SET100)
SET_MOVERS_MIN_CAP = _get_float("SET_MOVERS_MIN_CAP", 10e9)
SET_MOVERS_SERIES = _get("SET_MOVERS_SERIES", "หุ้นเด่น SET")  # Thai for "SET standout stocks"
SET_MOVERS_TAGS = _get("SET_MOVERS_TAGS", "#หุ้นไทย #SET #ตลาดหุ้นไทย #ThaiStocks #Stocks #Investment")
SET_MOVERS_THREADS_TOPIC = _get("SET_MOVERS_THREADS_TOPIC", "หุ้นไทย")  # Thai for "Thai stocks"
# Weekly SET100 52-week movers post and video (jobs/set_52w_post.py, jobs/set_52w_video.py;
# .github/workflows/set_52w_post.yml, Sunday 14:00 Thai time via QStash): the SET100 stocks that
# rose / fell the most over 52 weeks (Friday's close vs the close 52 weeks before, Yahoo's daily
# closes), with each one's 52-week high / low and a reason from its Thai headlines of the year.
SET_52W_TOP = _get_int("SET_52W_TOP", 5)  # gainers and losers each (max 10)
# The SET100: the SET's official list can't be read by a script (its website blocks them), so by
# default the SET_52W_UNIVERSE largest SET stocks by market cap (Yahoo's screener; the SET100 is
# picked mostly by market cap), leaving out REITs / funds and stocks trading under
# SET_52W_MIN_VALUE baht a day (3-month average), which the SET100 doesn't take either.
# SET_52W_SYMBOLS (comma list, e.g. "ADVANC,AOT,BBL,...") is the exact list instead: paste the
# SET100 there after each half-yearly review (January, July).
SET_52W_UNIVERSE = _get_int("SET_52W_UNIVERSE", 100)
SET_52W_MIN_VALUE = _get_float("SET_52W_MIN_VALUE", 10e6)
SET_52W_SYMBOLS = _get("SET_52W_SYMBOLS", "")
SET_52W_SERIES = _get("SET_52W_SERIES", "หุ้นเด่นรอบ 52 สัปดาห์ SET100")  # "SET100 standouts over 52 weeks"
SET_52W_TAGS = _get("SET_52W_TAGS", "#หุ้นไทย #SET100 #ตลาดหุ้นไทย #ThaiStocks #52WeekHigh #Investment")
SET_52W_THREADS_TOPIC = _get("SET_52W_THREADS_TOPIC", "หุ้นไทย")  # Thai for "Thai stocks"
# where the video goes (comma list of jobs/video_post.py's destinations / platforms: Facebook Reel
# and Story, TikTok, YouTube Short, Instagram Reel and Story; each skipped while its settings are
# empty). 5 TTS requests. The post goes to Facebook, Threads and Instagram (POST_PLATFORMS).
SET_52W_VIDEO_DESTINATIONS = _get("SET_52W_VIDEO_DESTINATIONS", "reel,story,tiktok,youtube,ig_reel,ig_story")
# World market summary post (jobs/market_post.py; .github/workflows/market_post.yml, 08:00
# Thai time via QStash): data/markets.json, daily (1D) and after Friday weekly (1W).
MARKETS_SERIES = _get("MARKETS_SERIES", "สรุปตลาดโลก")  # Thai for "world market summary"
MARKETS_WEEKLY_SERIES = _get("MARKETS_WEEKLY_SERIES", "สรุปตลาดโลกประจำสัปดาห์")  # "... of the week"
MARKETS_TAGS = _get("MARKETS_TAGS", "#ข่าวการลงทุน #ตลาดหุ้นโลก")
MARKETS_THREADS_TOPIC = _get("MARKETS_THREADS_TOPIC", "ตลาดหุ้นโลก")  # Thai for "world stock markets"
# Weekly recap long video (jobs/weekly_video.py; .github/workflows/weekly_video.yml, Sunday 12:15
# Thai time via QStash): the week's markets, news, S&P 500 movers and the week ahead, 1920x1080,
# on YouTube (Videos tab) and as a Facebook Page video. The voice is edge-tts (STORY_VOICE,
# STORY_TTS_RATE), not Gemini TTS. LETTERS: how much narration Gemini is asked for (~14 a second).
# Then a Threads post with its link, and a vertical teaser (Short, Reel, TikTok) pointing to it.
# SERIES: on the date line of its texts (the stats report sorts them by it).
WEEKLY_VIDEO_SERIES = _get("WEEKLY_VIDEO_SERIES", "สรุปตลาดหุ้นโลกรายสัปดาห์")   # "world markets, weekly"
WEEKLY_VIDEO_DESTINATIONS = _get("WEEKLY_VIDEO_DESTINATIONS", "youtube,facebook,threads,instagram")
WEEKLY_TEASER_SECONDS = _get_int("WEEKLY_TEASER_SECONDS", 59)
WEEKLY_VIDEO_MIN_SECONDS = _get_int("WEEKLY_VIDEO_MIN_SECONDS", 240)
WEEKLY_VIDEO_MAX_SECONDS = _get_int("WEEKLY_VIDEO_MAX_SECONDS", 600)
WEEKLY_VIDEO_LETTERS = _get_int("WEEKLY_VIDEO_LETTERS", 5500)
WEEKLY_VIDEO_PRIVACY = _get("WEEKLY_VIDEO_PRIVACY", "")      # public / unlisted / private; empty = YOUTUBE_PRIVACY
WEEKLY_VIDEO_TAGS = _get("WEEKLY_VIDEO_TAGS", "สรุปตลาดหุ้น,สรุปตลาดหุ้นโลก,ตลาดหุ้นสัปดาห์นี้,หุ้นสหรัฐ,"
                     "หุ้นไทย,การลงทุน,ข่าวการลงทุน,ลงทุนยังไง,stock market weekly,market recap")
# The vertical teaser of the proof, concept and house view roundup long videos (Short, Reel, TikTok: their
# opening scenes, then "watch the full clip"): made when "short", "reel" or "tiktok" is in their
# DESTINATIONS (the default), or with --teaser.
LONG_TEASER_SECONDS = _get_int("LONG_TEASER_SECONDS", 59)
# Proof by numbers, long version (jobs/proof_long_video.py; the last step of
# .github/workflows/proof_post.yml, Sunday 08:30): the Sunday proof study told as a 4-8 minute 1920x1080 video
# on YouTube (Videos tab, category Education) and as a Facebook Page video, then a Threads post
# with its link, and a vertical teaser (DESTINATIONS: youtube, facebook, threads, short, reel, tiktok;
# default youtube,facebook: no Threads post and no teaser). The voice is edge-tts (STORY_VOICE), not Gemini TTS.
# SERIES: on the date line of its texts (the stats report sorts them by it).
PROOF_LONG_SERIES = _get("PROOF_LONG_SERIES", "พิสูจน์ด้วยตัวเลข ฉบับเต็ม")   # "proof by numbers, full version"
PROOF_LONG_DESTINATIONS = _get("PROOF_LONG_DESTINATIONS", "youtube,facebook,instagram")
PROOF_LONG_MIN_SECONDS = _get_int("PROOF_LONG_MIN_SECONDS", 180)
PROOF_LONG_MAX_SECONDS = _get_int("PROOF_LONG_MAX_SECONDS", 540)
PROOF_LONG_LETTERS = _get_int("PROOF_LONG_LETTERS", 4000)
PROOF_LONG_PRIVACY = _get("PROOF_LONG_PRIVACY", "")      # public / unlisted / private; empty = YOUTUBE_PRIVACY
PROOF_LONG_TAGS = _get("PROOF_LONG_TAGS", "สถิติตลาดหุ้น,ความรู้การลงทุน,หุ้นอเมริกา,การลงทุนระยะยาว,"
                   "ลงทุนยังไง,SP500,stock market history,investing myths")
# Week-ahead outlook post (jobs/outlook_post.py; .github/workflows/outlook_post.yml, Sunday 19:00
# Thai time via QStash): next week's economic calendar (Forex Factory + jobs/th_calendar.json),
# big S&P 500 earnings (screener.json) and where the main markets stand (markets.json).
OUTLOOK_SERIES = _get("OUTLOOK_SERIES", "จับตาสัปดาห์หน้า")  # Thai for "watch next week"
OUTLOOK_TAGS = _get("OUTLOOK_TAGS", "#ข่าวการลงทุน #ปฏิทินเศรษฐกิจ")
OUTLOOK_THREADS_TOPIC = _get("OUTLOOK_THREADS_TOPIC", "การลงทุน")  # Thai for "investing"; always the Threads topic
OUTLOOK_EVENTS = _get_int("OUTLOOK_EVENTS", 8)      # economic events at most (holidays not counted)
OUTLOOK_EARNINGS = _get_int("OUTLOOK_EARNINGS", 8)  # companies at most (largest revenue first)
FOREX_FACTORY_URL = _get("FOREX_FACTORY_URL", "https://nfs.faireconomy.media/ff_calendar_thisweek.json")
TH_CALENDAR_JSON = REPO_ROOT / "jobs" / "th_calendar.json"
TONIGHT_SERIES = _get("TONIGHT_SERIES", "ปัจจัยที่ต้องติดตามคืนนี้")  # Thai for "what to watch tonight"
TONIGHT_TAGS = _get("TONIGHT_TAGS", "#ข่าวการลงทุน #หุ้นอเมริกา")
TONIGHT_THREADS_TOPIC = _get("TONIGHT_THREADS_TOPIC", "การลงทุน")  # Thai for "investing"
TONIGHT_EVENTS = _get_int("TONIGHT_EVENTS", 6)      # economic events at most (a US holiday not counted)
TONIGHT_EARNINGS = _get_int("TONIGHT_EARNINGS", 6)  # companies at most (largest revenue first)
# Tonight's watchlist as a short video (jobs/tonight_video.py): TikTok and YouTube Shorts only
# (comma-separated; each skipped while its settings are empty). 5 TTS requests.
TONIGHT_VIDEO_DESTINATIONS = _get("TONIGHT_VIDEO_DESTINATIONS", "tiktok,youtube")
# Topic of the day post (jobs/topic_post.py; .github/workflows/topic_post.yml, every day
# 16:00 Thai time via QStash): the news topic most publishers covered, in Thai, with the AI's view.
TOPIC_SERIES = _get("TOPIC_SERIES", "เจาะประเด็นร้อน")  # Thai for "hot topic, explained"
TOPIC_TAGS = _get("TOPIC_TAGS", "#ข่าวการลงทุน #ข่าวหุ้น #หุ้น #Investment #StockNews")
TOPIC_THREADS_TOPIC = _get("TOPIC_THREADS_TOPIC", "ข่าวการลงทุน")  # Thai for "investment news"
TOPIC_LOOKBACK_HOURS = _get_int("TOPIC_LOOKBACK_HOURS", 24)  # headlines from this many hours
TOPIC_MIN_SOURCES = _get_int("TOPIC_MIN_SOURCES", 2)  # no post when no topic has this many publishers
# The 16:00 topic told as a ~60 s story video (jobs/topic_video.py): facts only, without
# the post's view. Its own label (the Reel's date line); the voice speed (empty: VIDEO_TTS_SPEED).
TOPIC_VIDEO_SERIES = _get("TOPIC_VIDEO_SERIES", "เล่าข่าว")  # Thai for "the news, told"
TOPIC_VIDEO_SPEED = _get("TOPIC_VIDEO_SPEED", "")
# What the day's 16:00 post is on Facebook: all (the post + Reel + Story), post,
# reel, story or reel_story (the video only). Threads always gets the text post.
TOPIC_OUTPUT = _get("TOPIC_OUTPUT", "all")
# Asia + Europe news post (jobs/fb_post.py --region asia; .github/workflows/asia_post.yml, every
# day 17:30 Thai time via QStash): the top news of Asia (closed) and Europe (trading), same layout
# as the 07:30 post, from the ASIA_*_RSS / EUROPE_*_RSS feeds below.
ASIA_SERIES = _get("ASIA_SERIES", "สรุปข่าวการลงทุนเอเชีย-ยุโรป")  # Thai for "Asia-Europe investment news summary"
ASIA_TAGS = _get("ASIA_TAGS", "#ข่าวการลงทุน #หุ้นเอเชีย #หุ้นยุโรป #ตลาดหุ้นโลก #AsiaMarkets #EuropeMarkets")
ASIA_THREADS_TOPIC = _get("ASIA_THREADS_TOPIC", "ตลาดหุ้นโลก")  # Thai for "world stock markets"
ASIA_LOOKBACK_HOURS = _get_int("ASIA_LOOKBACK_HOURS", 18)  # 17:30 back to the evening before
ASIA_STORIES = _get_int("ASIA_STORIES", 30)  # top stories the AI picks the post's points from
ASIA_PER_SOURCE = _get_int("ASIA_PER_SOURCE", 15)  # most popular stories taken from each feed
ASIA_CNBC_RSS = _get("ASIA_CNBC_RSS", "https://www.cnbc.com/id/19832390/device/rss/rss.html")
ASIA_SCMP_RSS = _get("ASIA_SCMP_RSS", "https://www.scmp.com/rss/92/feed")  # SCMP Business
ASIA_GOOGLE_RSS = _get(
    "ASIA_GOOGLE_RSS",
    "https://news.google.com/rss/search?q=(%22Asian+markets%22+OR+%22Asian+shares%22+OR+Nikkei"
    "+OR+%22Hang+Seng%22+OR+%22China+stocks%22+OR+Kospi+OR+%22Bank+of+Japan%22+OR+PBOC+OR+yuan)"
    "+when:1d&hl=en-US&gl=US&ceid=US:en",
)
EUROPE_CNBC_RSS = _get("EUROPE_CNBC_RSS", "https://www.cnbc.com/id/19794221/device/rss/rss.html")
# Reuters market news (mostly Europe, some Asia / global; the AI drops the US ones)
EUROPE_REUTERS_RSS = _get(
    "EUROPE_REUTERS_RSS",
    "https://news.google.com/rss/search?q=site:reuters.com+(Europe+OR+euro+OR+ECB+OR+Britain"
    "+OR+Germany+OR+France)+(stocks+OR+shares+OR+economy+OR+bonds+OR+inflation)+when:1d"
    "&hl=en-US&gl=US&ceid=US:en",
)
EUROPE_DW_RSS = _get("EUROPE_DW_RSS", "https://rss.dw.com/rdf/rss-en-bus")  # DW Business
EUROPE_GOOGLE_RSS = _get(
    "EUROPE_GOOGLE_RSS",
    "https://news.google.com/rss/search?q=(%22European+stocks%22+OR+%22European+shares%22"
    "+OR+%22Stoxx+600%22+OR+%22FTSE+100%22+OR+%22DAX+index%22+OR+ECB+OR+%22Bank+of+England%22"
    "+OR+%22euro+zone%22)+when:1d&hl=en-US&gl=US&ceid=US:en",
)
# Thai stock market news post (jobs/fb_post.py --region th; .github/workflows/th_post.yml,
# Monday to Friday 09:30 Thai time via QStash, before the SET opens; skipped on SET holidays
# in jobs/th_calendar.json): the TH_POINTS biggest Thailand stories for SET investors, from
# English-language Thai news feeds (the AI writes the post in Thai; English headlines keep the
# ranking and the repeat check working). Thailand stories are left out of the 17:30 post.
TH_SERIES = _get("TH_SERIES", "ข่าวการลงทุนไทย")  # Thai for "Thai investment news"
TH_TAGS = _get("TH_TAGS", "#ข่าวหุ้นไทย #หุ้นไทย #ตลาดหุ้นไทย #SET #ThaiStocks")
TH_THREADS_TOPIC = _get("TH_THREADS_TOPIC", "หุ้นไทย")  # Thai for "Thai stocks"
TH_POINTS = _get_int("TH_POINTS", 6)  # news in the post (the 07:30 / 17:30 posts: AI_SOCIAL_POINTS)
TH_LOOKBACK_HOURS = _get_int("TH_LOOKBACK_HOURS", 20)  # 09:30 back to the SET's close; Monday +48
TH_STORIES = _get_int("TH_STORIES", 25)  # top stories the AI picks the post's points from
TH_PER_SOURCE = _get_int("TH_PER_SOURCE", 15)  # most popular stories taken from each feed
TH_BANGKOKPOST_RSS = _get("TH_BANGKOKPOST_RSS", "https://www.bangkokpost.com/rss/data/business.xml")
TH_KAOHOON_RSS = _get("TH_KAOHOON_RSS", "https://www.kaohooninternational.com/feed")
TH_TBN_RSS = _get("TH_TBN_RSS", "https://www.thailand-business-news.com/feed")  # Thailand Business News
TH_NATION_RSS = _get(
    "TH_NATION_RSS",
    "https://news.google.com/rss/search?q=site:nationthailand.com+(business+OR+economy+OR+SET"
    "+OR+baht+OR+stocks+OR+shares)+when:1d&hl=en-US&gl=US&ceid=US:en",
)
TH_GOOGLE_RSS = _get(
    "TH_GOOGLE_RSS",
    "https://news.google.com/rss/search?q=(%22SET+index%22+OR+%22Thai+stocks%22+OR+%22Thai+shares%22"
    "+OR+%22Stock+Exchange+of+Thailand%22+OR+%22Bank+of+Thailand%22+OR+%22Thai+baht%22"
    "+OR+%22Thai+economy%22+OR+%22Thai+government%22+OR+%22Thai+exports%22)+when:1d"
    "&hl=en-US&gl=US&ceid=US:en",
)
# Technology news post (jobs/fb_post.py --region tech; .github/workflows/tech_post.yml, every
# day 12:30 Thai time via QStash): the TECH_POINTS biggest technology stories in the world, same
# layout as the 07:30 post; no geopolitics, economics or stock market news (jobs/news_rank.py). Stories the other news posts had are left out (jobs/news_rank.py), so
# the lookback can be longer than a day (quiet weekends) without repeating yesterday's post.
TECH_SERIES = _get("TECH_SERIES", "สรุปข่าวเทคโนโลยี")  # Thai for "technology news summary"
TECH_TAGS = _get("TECH_TAGS", "#ข่าวเทคโนโลยี #เทคโนโลยี #ข่าวไอที #AI #TechNews #Technology")
TECH_THREADS_TOPIC = _get("TECH_THREADS_TOPIC", "เทคโนโลยี")  # Thai for "technology"
TECH_POINTS = _get_int("TECH_POINTS", 8)  # news in the post
TECH_LOOKBACK_HOURS = _get_int("TECH_LOOKBACK_HOURS", 36)
TECH_STORIES = _get_int("TECH_STORIES", 35)  # top stories the AI picks the post's points from
TECH_PER_SOURCE = _get_int("TECH_PER_SOURCE", 25)  # most popular stories taken from each feed
TECH_CNBC_RSS = _get("TECH_CNBC_RSS", "https://www.cnbc.com/id/19854910/device/rss/rss.html")
TECH_TECHCRUNCH_RSS = _get("TECH_TECHCRUNCH_RSS", "https://techcrunch.com/feed/")
TECH_SCMP_RSS = _get("TECH_SCMP_RSS", "https://www.scmp.com/rss/36/feed")  # SCMP Tech
TECH_VERGE_RSS = _get("TECH_VERGE_RSS", "https://www.theverge.com/rss/index.xml")
TECH_ARS_RSS = _get("TECH_ARS_RSS", "https://feeds.arstechnica.com/arstechnica/index")  # Ars Technica
TECH_TOPIC_RSS = _get(  # Google News' own Technology section
    "TECH_TOPIC_RSS",
    "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=en-US&gl=US&ceid=US:en",
)
TECH_REUTERS_RSS = _get(
    "TECH_REUTERS_RSS",
    "https://news.google.com/rss/search?q=site:reuters.com+(AI+OR+chip+OR+chips+OR+semiconductor"
    "+OR+Nvidia+OR+OpenAI+OR+Apple+OR+Microsoft+OR+Google+OR+cyber)+when:2d"
    "&hl=en-US&gl=US&ceid=US:en",
)
TECH_GOOGLE_RSS = _get(
    "TECH_GOOGLE_RSS",
    "https://news.google.com/rss/search?q=(site:bloomberg.com+OR+site:cnbc.com+OR+site:wsj.com"
    "+OR+site:ft.com)+(AI+OR+chip+OR+semiconductor+OR+Nvidia+OR+OpenAI"
    "+OR+Apple+OR+Microsoft+OR+Google+OR+Meta+OR+Tesla)+when:2d"
    "&hl=en-US&gl=US&ceid=US:en",
)

# On-demand stock post (jobs/stock_post.py --ticker X): one stock's price chart,
# valuation and fundamentals, facts only.
STOCK_SERIES = _get("STOCK_SERIES", "เจาะหุ้น")  # Thai for "stock deep dive"
STOCK_TAGS = _get("STOCK_TAGS", "#ข่าวการลงทุน #เจาะหุ้น #หุ้นรายตัว")  # "investment news", "stock deep dive", "single stocks"
STOCK_THREADS_TOPIC = _get("STOCK_THREADS_TOPIC", "เจาะหุ้น")

# Earnings previews (jobs/earnings_post.py; .github/workflows/earnings_post.yml, Monday to
# Friday, hourly 09:00-15:00 Thai time via QStash): each S&P 500 company worth at least
# EARNINGS_MIN_CAP billion dollars reporting tonight, the largest first, one an hour, at most
# EARNINGS_MAX a day; the day's first also as a video (jobs/earnings_video.py).
# The weekly market health check (jobs/health_post.py + jobs/health_video.py;
# .github/workflows/health_post.yml, Monday 08:00).
EARNINGS_SERIES = _get("EARNINGS_SERIES", "เจาะหุ้นก่อนงบ")  # Thai for "stock deep dive before its results"
EARNINGS_MAX = _get_int("EARNINGS_MAX", 7)          # previews a day at most (09:00 to 15:00)
EARNINGS_MIN_CAP = _get_int("EARNINGS_MIN_CAP", 50)  # market value, billion USD
# "earnings report", "stock deep dive", "financial statements", "investment news"
EARNINGS_TAGS = _get("EARNINGS_TAGS", "#ประกาศงบ #เจาะหุ้น #งบการเงิน #ข่าวการลงทุน")
# Results posts (jobs/results_post.py; .github/workflows/results_post.yml, via QStash): each
# company of the same list (worth EARNINGS_MIN_CAP+) that reported in the last RESULTS_HOURS
# and is in Yahoo's EPS record, the largest first, one a run, at most RESULTS_MAX a report day.
RESULTS_SERIES = _get("RESULTS_SERIES", "งบออกแล้ว")  # Thai for "results are out"
RESULTS_MAX = _get_int("RESULTS_MAX", 5)            # companies a report day at most
RESULTS_HOURS = _get_int("RESULTS_HOURS", 36)       # how far back a report counts
# "results are out", "earnings report", "stock deep dive", "investment news"
RESULTS_TAGS = _get("RESULTS_TAGS", "#งบออกแล้ว #ประกาศงบ #เจาะหุ้น #ข่าวการลงทุน")
HEALTH_SERIES = _get("HEALTH_SERIES", "เช็กสุขภาพตลาดหุ้นสหรัฐฯ")  # Thai for "US stock market health check"
HEALTH_TAGS = _get("HEALTH_TAGS", "#หุ้นอเมริกา #SP500")

# Weekly "proof by numbers" post (jobs/proof_post.py; .github/workflows/proof_post.yml, Sunday
# 08:30 Thai time via QStash): one market belief tested with Yahoo Finance history. Right
# after the post, the same run tells that study as a short video (jobs/proof_video.py).
PROOF_SERIES = _get("PROOF_SERIES", "บทเรียนจากสถิติในตลาดหุ้นที่ผ่านมา")  # Thai for "lessons from past market statistics"
PROOF_TAGS = _get("PROOF_TAGS", "#ความรู้การลงทุน #หุ้นอเมริกา")
PROOF_THREADS_TOPIC = _get("PROOF_THREADS_TOPIC", "ความรู้การลงทุน")  # Thai for "investing knowledge"
# On-demand question post (jobs/ask_post.py; .github/workflows/ask_post.yml, run by hand with the
# question): an investor question answered with Yahoo Finance history.
ASK_SERIES = _get("ASK_SERIES", "ไขข้อสงสัยการลงทุนด้วยข้อมูลจริง")  # Thai for "investing questions answered with real data"
ASK_TAGS = _get("ASK_TAGS", "#ความรู้การลงทุน #ไขข้อสงสัยการลงทุน")
ASK_THREADS_TOPIC = _get("ASK_THREADS_TOPIC", "ความรู้การลงทุน")  # Thai for "investing knowledge"
# Investor quote post (jobs/quote_post.py; .github/workflows/quote_post.yml, Wednesday and Saturday 11:45 Thai time
# via QStash, or run by hand with a quote): one investor quote explained (role models' writing, or jobs/quotes.json).
QUOTE_SERIES = _get("QUOTE_SERIES", "คำคมนักลงทุน")  # Thai for "investor quotes"
QUOTE_TAGS = _get("QUOTE_TAGS", "#คำคมนักลงทุน #แนวคิดการลงทุน")
QUOTE_THREADS_TOPIC = _get("QUOTE_THREADS_TOPIC", "คำคมนักลงทุน")  # Thai for "investor quotes"
# the quote post's video (jobs/quote_video.py): its voice speed (empty: VIDEO_TTS_SPEED, default 1.5)
QUOTE_VIDEO_SPEED = _get("QUOTE_VIDEO_SPEED", "")
QUOTES_JSON = REPO_ROOT / "jobs" / "quotes.json"
QUOTE_PEOPLE_JSON = REPO_ROOT / "jobs" / "quote_people.json"  # role models quoted from their own documents
# Big firms' market outlooks summed up in Thai (jobs/house_view_post.py; .github/workflows/house_view_post.yml,
# Tuesday and Friday via QStash): a new year-ahead / mid-year / quarterly outlook of jobs/house_views.json.
HOUSE_SERIES = _get("HOUSE_SERIES", "มุมมองตลาดจากสถาบันการเงินระดับโลก")  # Thai for "market views of global financial firms"
HOUSE_TAGS = _get("HOUSE_TAGS", "#มุมมองตลาด #ตลาดหุ้นโลก")
HOUSE_THREADS_TOPIC = _get("HOUSE_THREADS_TOPIC", "การลงทุน")  # Thai for "investing"; always the Threads topic
HOUSE_VIEWS_JSON = REPO_ROOT / "jobs" / "house_views.json"
# the house view post's video (jobs/house_view_video.py): its voice speed (empty: VIDEO_TTS_SPEED, default 1.5)
HOUSE_VIDEO_SPEED = _get("HOUSE_VIDEO_SPEED", "")
# House view roundup, a long video (jobs/house_view_roundup.py, the last step of house_view_post.yml): the outlooks
# posted lately in one 5-10 minute video, on a Friday at least HOUSE_ROUNDUP_GAP_DAYS after the last one, with at
# least HOUSE_ROUNDUP_MIN outlooks posted since then (within HOUSE_ROUNDUP_DAYS). DESTINATIONS: youtube, facebook,
# threads, and the vertical teaser's short, reel, tiktok (leave those out for no teaser).
HOUSE_ROUNDUP_SERIES = _get("HOUSE_ROUNDUP_SERIES", "สรุปมุมมองสถาบันการเงินโลก")   # "global firms' views, summed up"
HOUSE_ROUNDUP_DESTINATIONS = _get("HOUSE_ROUNDUP_DESTINATIONS", "youtube,facebook,threads,instagram")
HOUSE_ROUNDUP_MIN = _get_int("HOUSE_ROUNDUP_MIN", 3)
HOUSE_ROUNDUP_DAYS = _get_int("HOUSE_ROUNDUP_DAYS", 40)
HOUSE_ROUNDUP_GAP_DAYS = _get_int("HOUSE_ROUNDUP_GAP_DAYS", 25)
HOUSE_ROUNDUP_MIN_SECONDS = _get_int("HOUSE_ROUNDUP_MIN_SECONDS", 240)
HOUSE_ROUNDUP_MAX_SECONDS = _get_int("HOUSE_ROUNDUP_MAX_SECONDS", 600)
HOUSE_ROUNDUP_LETTERS = _get_int("HOUSE_ROUNDUP_LETTERS", 5000)
HOUSE_ROUNDUP_PRIVACY = _get("HOUSE_ROUNDUP_PRIVACY", "")      # public / unlisted / private; empty = YOUTUBE_PRIVACY
HOUSE_ROUNDUP_TAGS = _get("HOUSE_ROUNDUP_TAGS", "มุมมองตลาด,ตลาดหุ้นโลก,แนวโน้มเศรษฐกิจ,Market Outlook,"
                          "S&P 500,ลงทุนต่างประเทศ")
# Investing concept of the week (jobs/concept_post.py; .github/workflows/concept_post.yml, Thursday 11:45 via
# QStash): how one market mechanism works, picked by the week's market moves, calendar and news (jobs/concepts.json).
CONCEPT_SERIES = _get("CONCEPT_SERIES", "ความรู้การลงทุนประจำสัปดาห์")  # Thai for "investing knowledge of the week"
CONCEPT_TAGS = _get("CONCEPT_TAGS", "#ความรู้การลงทุน #ความรู้การเงิน")
CONCEPT_THREADS_TOPIC = _get("CONCEPT_THREADS_TOPIC", "ความรู้การลงทุน")  # Thai for "investing knowledge"
CONCEPT_VIDEO_SPEED = _get("CONCEPT_VIDEO_SPEED", "")  # empty: VIDEO_TTS_SPEED, default 1.5
CONCEPTS_JSON = REPO_ROOT / "jobs" / "concepts.json"
# Investing concept, long version (jobs/concept_long_video.py; the last step of
# .github/workflows/concept_post.yml, Thursday 11:45): the week's concept post told as a 5-10 minute 1920x1080
# explainer on YouTube (Videos tab, category Education) and as a Facebook Page video, then a Threads post with
# its link, and a vertical teaser (DESTINATIONS: youtube, facebook, threads, short, reel, tiktok; leave out
# short / reel / tiktok for no teaser). The voice is edge-tts (STORY_VOICE), not Gemini TTS. SERIES: on the
# date line of its texts.
CONCEPT_LONG_SERIES = _get("CONCEPT_LONG_SERIES", "อธิบายกลไกการลงทุน ฉบับเต็ม")   # "investing mechanisms explained, full"
CONCEPT_LONG_DESTINATIONS = _get("CONCEPT_LONG_DESTINATIONS", "youtube,facebook,threads,instagram")
CONCEPT_LONG_MIN_SECONDS = _get_int("CONCEPT_LONG_MIN_SECONDS", 240)
CONCEPT_LONG_MAX_SECONDS = _get_int("CONCEPT_LONG_MAX_SECONDS", 600)
CONCEPT_LONG_LETTERS = _get_int("CONCEPT_LONG_LETTERS", 5000)
CONCEPT_LONG_PRIVACY = _get("CONCEPT_LONG_PRIVACY", "")      # public / unlisted / private; empty = YOUTUBE_PRIVACY
CONCEPT_LONG_TAGS = _get("CONCEPT_LONG_TAGS", "ความรู้การลงทุน,ความรู้การเงิน,การลงทุนสำหรับมือใหม่,"
                     "เศรษฐศาสตร์การลงทุน,ลงทุนยังไง,investing explained,finance basics")
# Shopee affiliate link commented on every Facebook Reel right after it goes up (jobs/affiliate.py,
# used by jobs/video_post.py): a random enabled product of jobs/shopee_links.json. "off" turns it off.
SHOPEE_COMMENTS = _get("SHOPEE_COMMENTS", "on")
SHOPEE_LINKS_JSON = REPO_ROOT / "jobs" / "shopee_links.json"

INVESTING_RSS = _get("INVESTING_RSS", "https://www.investing.com/rss/news_25.rss")
# NOTE: the old https://finance.yahoo.com/news/rssindex endpoint now returns 404.
YAHOO_RSS = _get(
    "YAHOO_RSS",
    "https://feeds.finance.yahoo.com/rss/2.0/headline?s=%5EGSPC,%5EDJI,%5EIXIC,SPY&region=US&lang=en-US",
)
# Used when the Yahoo feed comes back empty (Yahoo rate-limits/blocks some
# datacenter IPs such as GitHub Actions runners): Yahoo Finance stories via Google News.
YAHOO_FALLBACK_RSS = _get(
    "YAHOO_FALLBACK_RSS",
    "https://news.google.com/rss/search?q=site:finance.yahoo.com+when:1d&hl=en-US&gl=US&ceid=US:en",
)
MARKETWATCH_RSS = _get(
    "MARKETWATCH_RSS",
    "https://feeds.content.dowjones.io/public/rss/mw_topstories",
)
CNBC_RSS = _get(
    "CNBC_RSS",
    "https://www.cnbc.com/id/100003114/device/rss/rss.html",
)
GOOGLE_NEWS_RSS = _get(
    "GOOGLE_NEWS_RSS",
    "https://news.google.com/rss/search?q=stocks+when:1d&hl=en-US&gl=US&ceid=US:en",
)

# Only keep news published within this many hours ("news of the day").
# World (economy / trade / geopolitics) and crypto feeds. Their stories are
# tagged and get reserved places in the Top News (NEWS_MIN_WORLD / _CRYPTO).
CNBC_WORLD_RSS = _get("CNBC_WORLD_RSS", "https://www.cnbc.com/id/100727362/device/rss/rss.html")
GOOGLE_WORLD_RSS = _get(
    "GOOGLE_WORLD_RSS",
    "https://news.google.com/rss/search?q=(economy+OR+tariffs+OR+%22central+bank%22+OR+geopolitics)"
    "+when:1d&hl=en-US&gl=US&ceid=US:en",
)
INVESTING_CRYPTO_RSS = _get("INVESTING_CRYPTO_RSS", "https://www.investing.com/rss/news_301.rss")
COINDESK_RSS = _get("COINDESK_RSS", "https://www.coindesk.com/arc/outboundfeeds/rss/")
# At least this many world / crypto stories in the Top News (and in the AI's
# detailed top 10) when there are any that day; the rest is ranked as usual.
NEWS_MIN_WORLD = _get_int("NEWS_MIN_WORLD", 2)
NEWS_MIN_CRYPTO = _get_int("NEWS_MIN_CRYPTO", 2)
NEWS_LOOKBACK_HOURS = _get_int("NEWS_LOOKBACK_HOURS", 30)

# SMTP (read from environment / GitHub secrets)
SMTP_HOST = _get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = _get_int("SMTP_PORT", 587)
SMTP_USER = _get("SMTP_USER", "")
SMTP_APP_PASSWORD = _get("SMTP_APP_PASSWORD", "")
EMAIL_TO = _get("EMAIL_TO", "")


def ensure_dirs():
    """Create the output directories if they do not exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)