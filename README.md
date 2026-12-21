# S&P 500 Drawdown Screener & Alert Platform

A free, open-source stock analysis platform for a hybrid value + technical
investor. It screens the S&P 500 for stocks that have fallen a configurable %
from their all-time peak, renders interactive weekly charts (EMA 50/200,
MACD 12/26/9, RSI 14, VPVR 100 rows), and emails a daily digest with the
falling-stock list plus summarized Investing.com and Yahoo Finance news.

Everything runs on free tiers: **GitHub Actions** (scheduled jobs) +
**Vercel** (static frontend + a serverless API route) + **Upstash Redis**
(chart cache). No paid server required.

## Architecture

```
jobs/        Python pipeline (fetch -> screen -> performance -> news -> email)
  fetch_data.py   S&P 500 tickers (Wikipedia) + weekly OHLCV (Yahoo chart API)
  indicators.py   EMA / MACD / RSI / VPVR (used for local/offline analysis;
                  not called by the daily job -- see frontend/api/chart.js)
  screener.py     drawdown-from-peak filter + fundamentals -> data/screener.json
  performance.py  10y of daily closes for the whole universe -> Redis
                  (powers the Performance / Movers tab via /api/performance)
  news.py         RSS headlines + sumy summaries -> data/news.json
  notify.py       HTML email via SMTP
  run_all.py      orchestrates the above
data/        Generated JSON (committed by the daily job; small -- just the
             screener list + news, not per-stock chart history)
frontend/    React + Vite + lightweight-charts
  src/            reads data/screener.json + data/news.json (static)
  api/chart.js    Vercel serverless function: fetches candle history from
                  Yahoo on demand, cached in Upstash Redis (falls back to
                  live fetch, uncached, if Redis env vars aren't set)
  api/performance.js  Vercel serverless function: % change of every S&P 500
                  stock vs the previous day/week/month/year, YTD, 3y/5y, or
                  any `?from=YYYY-MM-DD` compare date, computed from the
                  daily-close series in Redis
.github/workflows/daily.yml   Scheduled cron
```

The performance dataset is sharded across `perf:v1:meta` + `perf:v1:c:{i}`
Redis keys (a single 500-symbol payload exceeds Upstash's request size
limit). **Redis is the only store for it** -- nothing is written to disk or
committed to git -- so `jobs/performance.py`, `npm run dev` and the deployed
API all need `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN`
(`vite.config.js` loads them from the repo-root `.env` in dev).

Chart candle/indicator data used to be pre-generated per symbol/timeframe and
committed to git, which grew the repository past 1GB. It's now fetched
on-demand by `/api/chart` and cached in Redis instead, so nothing but the
small screener/news summaries are stored in git.

### Keeping Redis under the free 256 MB quota

Upstash's free tier caps the whole database at 256 MB and, once exceeded,
**every write fails** (`ERR DB capacity quota exceeded`) — the chart cache,
the performance dataset and the eToro bot log all stop persisting. Budget:

| Keys | Size |
|------|------|
| `perf:v1:meta` + `perf:v1:c:{0..20}` | ~9.5 MB total (8-day TTL) |
| `perf:set:v1:meta` + `perf:set:v1:c:{0..1}` (SET100, 2 years, `jobs/set_prices.py`) | ~0.32 MB total (8-day TTL) |
| `chart:v2:{SYM}:{1d,1wk,1mo}` | ~0.15–0.6 MB each (6-hour TTL) |
| `etoro:bot:log` | a few KB |

So the chart cache is what fills the DB. Mitigations already in place:
candles are stored as positional arrays (`[time,o,h,l,c,v]`, roughly half the
bytes of the object form) and expanded on read, entries expire after 6 hours,
and the daily workflow prunes the cache before the pipeline runs.

To inspect or prune manually:

```bash
python -m jobs.redis_cleanup                 # usage report per key prefix
python -m jobs.redis_cleanup --purge-charts  # drop the whole chart cache
python -m jobs.redis_cleanup --purge perf:   # drop a specific prefix
```

Purging is always safe: chart entries are rebuilt from Yahoo on the next
request, the performance dataset is rebuilt by `python -m jobs.performance`, and the
SET100 dataset by `python -m jobs.set_prices --force` (until then the SET100 post asks Yahoo).

## Prerequisites

- Git, **Node.js ≥ 18**, **Python 3.11+** (local 3.8 works for most jobs, but
  3.11 is used in CI)
- GitHub account (Actions) and Vercel account (hosting)
- Gmail with 2FA + an **App Password** (or any SMTP provider, e.g. Brevo)

## Quick start (local vertical slice)

```powershell
# 1) Backend jobs
cd jobs
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m nltk.downloader punkt punkt_tab

# Run a small subset end-to-end (no email):
cd ..
python -m jobs.run_all --dry AAPL MSFT NVDA INTC PYPL

# 2) Frontend
cd frontend
npm install
npm run dev   # copies ../data -> public/data, then starts Vite
```

Open http://localhost:5173.

## Full run

```powershell
# All 500 tickers + send email (requires SMTP env vars)
$env:SMTP_USER="you@gmail.com"
$env:SMTP_APP_PASSWORD="xxxx xxxx xxxx xxxx"
$env:EMAIL_TO="you@gmail.com"
python -m jobs.run_all
```

## Configuration (environment variables)

| Variable | Default | Purpose |
|----------|---------|---------|
| `DRAWDOWN_THRESHOLD` | `70` | Min % drop from peak to flag |
| `INTERVAL` | `1wk` | Yahoo chart API candle interval |
| `HISTORY_PERIOD` | `max` | History window |
| `EMA_FAST` / `EMA_SLOW` | `50` / `200` | EMA lengths |
| `VPVR_ROWS` | `100` | Volume-profile bins |
| `NEWS_PER_SOURCE` | `10` | Topics per news source |
| `SUMMARY_MAX_WORDS` | `100` | Max words per summary |
| `SMTP_HOST` / `SMTP_PORT` | `smtp.gmail.com` / `587` | SMTP server |
| `SMTP_USER` / `SMTP_APP_PASSWORD` | — | SMTP credentials |
| `EMAIL_TO` | — | Recipient(s), comma-separated |
| `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN` | — | Redis cache for `/api/chart` and store for the `/api/performance` dataset (Vercel env vars + workflow secrets) |

On-screen, EMA lengths, RSI period, VPVR rows and the drawdown threshold are
adjustable and recompute the chart live (client-side).

## Deployment

1. **GitHub secrets** (Settings → Secrets and variables → Actions):
   `SMTP_USER`, `SMTP_APP_PASSWORD`, `EMAIL_TO`, optional `SMTP_HOST`,
   `SMTP_PORT`, `VERCEL_DEPLOY_HOOK`. Optional repo **variable**
   `DRAWDOWN_THRESHOLD`.
2. **Vercel**: import the repo, set root directory to `frontend/`. Create a
   Deploy Hook and add it as `VERCEL_DEPLOY_HOOK` secret so the daily job
   redeploys with fresh data.
3. **Upstash Redis** (required for the Performance / Movers tab): add the
   Upstash integration from the Vercel Marketplace (or create a free database
   at [upstash.com](https://upstash.com)) and set `UPSTASH_REDIS_REST_URL` /
   `UPSTASH_REDIS_REST_TOKEN` as Vercel environment variables **and** as
   GitHub Actions secrets (the daily job writes the performance dataset
   there). Without these, `/api/chart` still works, just uncached (every chart
   view re-fetches from Yahoo), and `/api/performance` returns 404.
4. The workflow runs daily at 06:30 UTC (or trigger manually via
   *Actions → Daily Screener & Notify → Run workflow*).

## eToro CDC Action Zone bot (optional, automated trading)

`jobs/etoro_bot.py` + `.github/workflows/etoro_bot.yml` watch a configurable list
of S&P 500 symbols (set `ETORO_SYMBOLS` in `.env` locally, or the `ETORO_SYMBOLS`
GitHub Actions repo Variable — `.env.example` ships a Magnificent 7 +
semiconductors + hyperscalers list) for the same CDC Action Zone
Buy/Sell signal used by the app's chart/Backtest panel (Day timeframe), and
can automatically place matching market orders via
[eToro's public API](https://api-portal.etoro.com/).

**⚠️ This can execute real trades with real money once fully enabled. Read
the safety notes below before turning on live trading.**

### How it decides to trade

- On each run, for every watched symbol: fetch daily candles, compute the
  CDC Action Zone signal, and look at the **most recent** candle only.
- **Buy**: fresh Buy flip *and* no existing open position in that instrument
  → buy an equal `1/N` share of account equity (N = number of watched
  symbols).
- **Sell**: fresh Sell flip *and* a held position exists → fully close it.
- Everything is logged to a Redis key (`ETORO_BOT_LOG_REDIS_KEY`, default
  `etoro:bot:log`) via Upstash's REST API regardless of dry-run/live mode --
  no `data/*.json` file is written or committed by the workflow.

### Setup

1. Generate an eToro API key: log in at etoro.com → **Settings → Trading →
   API Key Management → Create New Key**. This gives you a Public API Key
   and a User Key.
2. Add them as GitHub **secrets** (Settings → Secrets and variables →
   Actions → *Secrets*): `ETORO_API_KEY`, `ETORO_USER_KEY`, and (to persist
   the run log) `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN` --
   reuse the same Upstash instance/credentials as the frontend's chart
   cache (see below). Without these two, the bot still runs fine, it just
   skips log persistence.
3. (Optional) Add GitHub **variables** (same page, *Variables* tab) to
   override defaults:

   | Variable | Default | Purpose |
   |----------|---------|---------|
   | `ETORO_ACCOUNT_MODE` | `demo` | `demo` or `real` |
   | `ETORO_DRY_RUN` | `true` | `true` = log-only, no orders ever placed; `false` = place real orders |
   | `ETORO_SYMBOLS` | (25-symbol default list) | comma-separated ticker override |
   | `ETORO_BOT_LOG_REDIS_KEY` | `etoro:bot:log` | Redis key the run log is stored under |
   | `ETORO_USE_RSI_FILTER` | `false` | `true` = only act on a Buy signal when RSI(14) is below `ETORO_RSI_MAX_BUY` (same optional filter as the web app's Backtest panel "RSI14 filter" checkbox) |
   | `ETORO_RSI_MAX_BUY` | `50` | RSI ceiling for the filter above. Note: CDC's Buy signal is a lagging trend-confirmation, so by the time it fires RSI is usually already >50 -- a threshold of `50` can suppress almost all trades. Consider `65`-`70` if you want the filter to actually let signals through while still avoiding the most overbought spikes. |

4. Test manually first: *Actions → eToro CDC Action Zone Bot → Run
   workflow*, optionally passing a symbol or two, and check the run log
   in the workflow output (and the Redis key above, if configured).

### Safety defaults & recommended rollout

- **Defaults are the safest possible setting**: `demo` account + `dry_run`.
  With credentials configured, dry-run still *reads* your real demo account
  (cash/positions) so logs show exactly what it *would* do — but it never
  calls the order/close endpoints.
- Recommended path: (1) run against **demo** with `ETORO_DRY_RUN=true` for a
  few days and review the logs; (2) flip to **demo** with
  `ETORO_DRY_RUN=false` to confirm real demo orders execute as expected;
  (3) only then consider `ETORO_ACCOUNT_MODE=real`, `ETORO_DRY_RUN=false`
  for actual money, understanding the full risk of automated trading.
- Sizing is a simple equal 1/N split of account equity per symbol, all-in /
  full-liquidate per trade (no partial positions, no stop-loss) — the same
  simplistic logic as the in-app Backtest panel. This is **not** financial
  advice or a risk-managed strategy; use at your own risk.
- eToro's exact JSON field names for position IDs aren't fully published;
  `jobs/etoro_client.py` handles a few common casings defensively. Run
  `python -m jobs.etoro_bot --dump-pnl` locally against your own demo
  account to confirm the shape before relying on live order execution.

## Notes

- News uses RSS feeds first (fast, no blocking); summaries via `sumy` LexRank.
- VPVR is rendered as a canvas overlay aligned to the price axis, scoped to
  whatever's currently visible on screen.
- The screener list + news are precomputed to static JSON. Chart candle data
  is fetched on-demand via `/api/chart` (a Vercel serverless function) and
  cached in Redis, so no large per-symbol history is stored in git.

