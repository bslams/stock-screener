# Tech Stack

This is an S&P 500 drawdown screener, a web dashboard, and an automated social-media content pipeline. Everything runs on free tiers: GitHub Actions for jobs, Vercel for the web app, and Upstash Redis for the cache. No paid server is required.

## At a glance

| Layer | Technology |
|---|---|
| Backend / jobs | Python 3.11 (`jobs/`) |
| Frontend | React 18 + Vite 5 (`frontend/`) |
| Charts | TradingView `lightweight-charts` 4 |
| Serverless API | Vercel Functions (Node.js, `frontend/api/`) |
| Cache / store | Upstash Redis (REST) |
| Scheduling | GitHub Actions cron + Upstash QStash |
| AI (text + voice) | Google Gemini API |
| Hosting | Vercel (static site + API), GitHub (repo + generated JSON) |

## Backend: Python pipeline (`jobs/`)

**Language and runtime:** Python 3.11 on GitHub Actions. The code also runs locally on Python 3.8+. It runs as modules, for example `python -m jobs.run_all`.

**Core libraries** (`jobs/requirements.txt`):

| Library | Used for |
|---|---|
| `pandas`, `numpy` | OHLCV handling, indicators, screening, backtests |
| `requests` | Every HTTP call: Yahoo chart API, social APIs, Gemini, Redis REST |
| `python-dotenv` | Loads `.env` for local runs |
| `feedparser` | RSS news feeds |
| `beautifulsoup4`, `lxml`, `trafilatura` | HTML scraping and article text extraction |
| `sumy` + `nltk` | Extractive (LexRank) news summaries |
| `pypdf` + `cryptography` | Reads PDF memos, including encrypted ones, for quotes |
| `edge-tts` | Free Microsoft Edge Thai neural voice for the weekly long video |
| `Pillow` | Image processing and picture motion in videos |
| `imageio-ffmpeg` | Fallback ffmpeg binary when the runner has none |

**Main modules:**

- **Data:** `fetch_data.py` (S&P 500 tickers from Wikipedia, OHLCV from Yahoo), `fundamentals.py`, `edgar_fundamentals.py` (SEC EDGAR), `markets.py`
- **Analysis:** `indicators.py` (EMA, MACD, RSI, VPVR), `screener.py` (drawdown from peak), `breakout.py`, `rebound.py`, `performance.py`, plus `*_backtest.py`
- **News:** `news.py`, `news_rank.py`, `ai_news.py` (Gemini-assisted)
- **Notifications:** `notify.py`, `notify_weekly.py` (HTML email over SMTP)
- **Trading bot:** `etoro_bot.py`, `etoro_client.py` (eToro public API, CDC Action Zone signal, demo or real mode)
- **Content:** `*_post.py` (post builders), `*_video.py` (short and long videos), `post_card.py` (image cards), `fb_post.py`, `youtube_post.py`, `tiktok_post.py`
- **Ops:** `redis_store.py`, `redis_cleanup.py`, `stats_report.py`

## Frontend (`frontend/`)

- **React 18** + **Vite 5** (`@vitejs/plugin-react`), plain JSX and CSS, with no UI framework
- **lightweight-charts** for candlestick charts with EMA 50/200, MACD, RSI, and VPVR
- **Components:** `ChartView`, `ResultsTable`, `CriteriaPanel`, `PerformancePanel`, `MarketsPanel`, `NewsPanel`, `BacktestPanel`
- **Static data:** `scripts/sync-data.mjs` copies `data/*.json` into the build
- **Node scripts** (`frontend/scripts/*.mjs`): backtest reports and rotation backtests, whose output goes to `docs/`

**Serverless API** (Vercel Functions, `frontend/api/`):

| Route | Purpose |
|---|---|
| `/api/chart` | Fetches candle history from Yahoo when requested and caches it in Redis (6 h TTL) |
| `/api/performance` | % change for the whole S&P 500 over any period, from daily closes stored in Redis |
| `/api/valuation` | Market valuation data |

These routes use the `@upstash/redis` client.

## Data store

**Upstash Redis** (free tier, 256 MB) holds:

- the chart cache (`chart:v2:*`)
- the sharded performance dataset (`perf:v1:*`) and the SET100 one (`perf:set:v1:*`)
- the eToro bot log
- posting state

**Git** stores only small generated JSON in `data/` (screener, news, movers, markets, breakout, rebound). The daily job commits it with `[skip ci]`.

## Automation and scheduling

**GitHub Actions** has 22 workflows in `.github/workflows/`:

- **Data:** `daily.yml` and `weekly.yml` refresh data and send emails
- **Content:** one workflow per post type, such as `market_post`, `topic_post`, `quote_post`, `earnings_post`, `outlook_post`, and `story_post`
- **Trading:** `etoro_bot.yml`
- **Reporting:** `stats_report.yml`

Each workflow uses `actions/checkout@v4`, `actions/setup-python@v5`, and `actions/upload-artifact@v4`.

**Upstash QStash** triggers the workflows on time through the `workflow_dispatch` API, because GitHub cron can start minutes to hours late. The schedules are set in `scripts/qstash_story_schedule.ps1`. All times are in Asia/Bangkok.

A **Vercel deploy hook** redeploys the site after the data refreshes.

## Content generation

| Need | Tool |
|---|---|
| Post text and scripts | Gemini (`gemini-flash-latest`, `gemini-flash-lite-latest`) |
| Voice-over (short videos) | Gemini TTS models (free quota of 10 requests per day per model) |
| Voice-over (weekly long video) | `edge-tts` (`th-TH-NiwatNeural`) |
| Image cards and slides | HTML/CSS templates rendered to PNG by headless Chrome |
| Video assembly | ffmpeg (system binary or `imageio-ffmpeg`) |
| Assets | Fonts, music, and sound effects in `jobs/assets/`, Noto CJK fonts installed on CI |
| Stock imagery | Pixabay API, Openverse, Wikimedia Commons |

## Publishing targets

| Platform | API |
|---|---|
| Facebook Page | Graph API (posts and Reels upload) |
| Threads | Threads Graph API |
| YouTube Shorts | YouTube Data API v3 (OAuth refresh token) |
| TikTok | TikTok Content Posting API |
| Email | SMTP (app password) |

## External data sources

| Source | Data |
|---|---|
| Yahoo Finance | Prices from the chart API (not `yfinance`), quotes, and RSS |
| Wikipedia / Wikidata | S&P 500 constituents and people data for quotes |
| SEC EDGAR | Fundamentals |
| FRED (St. Louis Fed) | Macro series |
| Forex Factory (`faireconomy.media`) | Economic calendar |
| RSS feeds | Google News, CNBC, Investing.com, Dow Jones, DW, SCMP, CoinDesk, Bangkok Post, and Thai outlets (Thairath, Prachachat, Kaohoon, InfoQuest, Hoonsmart, and others) |
| eToro public API | Trading-bot orders and positions |

## Configuration and secrets

- **Local runs:** `.env`, auto-loaded by `jobs/config.py`. See `.env.example` for the template.
- **CI:** GitHub Actions secrets, including `GEMINI_API_KEY` (and the optional backups
  `GEMINI_API_KEY_2` and `GEMINI_API_KEY_3`, from other Google accounts: a request the first
  key's quota refuses goes again with them, in that order), `FACEBOOK_*`, `THREADS_*`, `YOUTUBE_*`, `TIKTOK_*`, `UPSTASH_REDIS_*`, `SMTP_*`, `ETORO_*`, `PIXABAY_API_KEY`, and `VERCEL_DEPLOY_HOOK`.

## Dev tooling

- Python virtualenv (`.venv`) and npm (`frontend/package-lock.json`)
- Editors: VS Code (`.vscode/`) and JetBrains (`.idea/`)
- PowerShell scripts for Windows-side ops (`scripts/`)
