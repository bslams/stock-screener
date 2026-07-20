# S&P 500 Drawdown Screener & Alert Platform

A free, open-source stock analysis platform for a hybrid value + technical
investor. It screens the S&P 500 for stocks that have fallen a configurable %
from their all-time peak, renders interactive weekly charts (EMA 50/200,
MACD 12/26/9, RSI 14, VPVR 100 rows), and emails a daily digest with the
falling-stock list plus summarized Investing.com and Yahoo Finance news.

Everything runs on free tiers: **GitHub Actions** (scheduled jobs) +
**Vercel** (static frontend). No paid server required.

## Architecture

```
jobs/        Python pipeline (fetch -> screen -> news -> email)
  fetch_data.py   S&P 500 tickers (Wikipedia) + weekly OHLCV (yfinance)
  indicators.py   EMA / MACD / RSI / VPVR
  screener.py     drawdown-from-peak filter -> data/*.json
  news.py         RSS headlines + sumy summaries -> data/news.json
  notify.py       HTML email via SMTP
  run_all.py      orchestrates the above
data/        Generated JSON (committed by the daily job)
frontend/    React + Vite + lightweight-charts (reads data/*.json)
.github/workflows/daily.yml   Scheduled cron
```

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
| `INTERVAL` | `1wk` | yfinance candle interval |
| `HISTORY_PERIOD` | `max` | History window |
| `EMA_FAST` / `EMA_SLOW` | `50` / `200` | EMA lengths |
| `VPVR_ROWS` | `100` | Volume-profile bins |
| `NEWS_PER_SOURCE` | `10` | Topics per news source |
| `SUMMARY_MAX_WORDS` | `100` | Max words per summary |
| `SMTP_HOST` / `SMTP_PORT` | `smtp.gmail.com` / `587` | SMTP server |
| `SMTP_USER` / `SMTP_APP_PASSWORD` | — | SMTP credentials |
| `EMAIL_TO` | — | Recipient(s), comma-separated |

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
3. The workflow runs daily at 06:30 UTC (or trigger manually via
   *Actions → Daily Screener & Notify → Run workflow*).

## Notes

- News uses RSS feeds first (fast, no blocking); summaries via `sumy` LexRank.
- VPVR is rendered as a canvas overlay aligned to the price axis.
- All data is precomputed to static JSON — no live backend, so it stays free.

