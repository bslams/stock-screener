# Plan: S&P 500 Screener & Alert Platform — Phased Checklist

Phased, trackable build plan. All items start unchecked (`[ ]`); mark `[x]` as each completes. 100% free/open-source, static-first architecture (GitHub Actions jobs + precomputed JSON + Vercel frontend). Phases are ordered so each unblocks the next.

## Overview

100% free/open-source. React frontend renders interactive charts (EMA 50/200, VPVR, MACD, RSI, weekly default) and a drawdown screener. A Python job on GitHub Actions cron fetches S&P 500 weekly data, filters stocks down >70% from peak, scrapes Investing.com + Yahoo RSS news (≤100-word summaries via `sumy`), emails you, and commits precomputed JSON the static site reads — no paid server.

## Confirmed Decisions

1. Summarization: `sumy` extractive (no keys).
2. News: RSS-first, `playwright` fallback.
3. Hosting: GitHub Actions jobs + static frontend on Vercel free tier.
4. Email: Gmail SMTP App Password via GitHub secrets; recipient list via env var.
5. VPVR: custom histogram overlay from precomputed volume-by-price bins.
6. Refresh: weekly data with daily cron. Static JSON now; real-time deferred.

## Repo Structure

1. `frontend/` — React + Vite + `lightweight-charts`, criteria panel + screener table + chart page.
2. `jobs/` — `fetch_data.py`, `screener.py`, `indicators.py`, `news.py`, `notify.py`.
3. `data/` — `screener.json`, `charts/<ticker>.json`, `news.json` (committed by job).
4. `.github/workflows/daily.yml` — scheduled cron.

## Phase 0 — Environment & Prerequisites

- [x] Install Git, Node.js ≥18, Python 3.11+ _(local: Git 2.45, Node 24, Python 3.8 — CI uses 3.11)_
- [ ] Create GitHub account/repo and Vercel account _(user action)_
- [ ] Set up Gmail 2FA + App Password (or Brevo SMTP) _(user action)_
- [ ] Prepare GitHub secrets: `SMTP_USER`, `SMTP_APP_PASSWORD`, `EMAIL_TO`, `VERCEL_DEPLOY_HOOK` _(user action)_

## Phase 1 — Repo Scaffold

- [x] Create folders: `frontend/`, `jobs/`, `data/`, `.github/workflows/`
- [x] Init `frontend/` with Vite React
- [x] Init `jobs/` venv + `requirements.txt`
- [x] Add `.gitignore` and `README.md`

## Phase 2 — Data Layer

- [x] `fetch_data.py`: scrape S&P 500 tickers from Wikipedia
- [x] Pull weekly OHLCV via Yahoo chart API (direct `requests`, no yfinance) with caching
- [x] Persist raw data to `jobs/.cache/` (CSV)

## Phase 3 — Screener & Indicators

- [x] `indicators.py`: EMA 50/200, MACD(12,26,9), RSI(14), VPVR(100 bins)
- [x] `screener.py`: compute peak & drawdown %, filter >70% (adjustable)
- [x] Write `screener.json` and per-ticker `charts/<ticker>.json`

## Phase 4 — Frontend UI

- [x] Screener table page reading `screener.json` (sortable, threshold input)
- [x] Chart page with `lightweight-charts` candlesticks
- [x] Overlays: EMA 50/200, MACD, RSI, VPVR (canvas overlay)
- [x] Editable criteria panel (threshold, EMA lengths, VPVR rows, RSI period) — recompute live

## Phase 5 — News & Email Notifications

- [x] `news.py`: fetch 10 Investing.com + 10 Yahoo topics via RSS
- [x] Summarize each topic with `sumy` (≤100 words)
- [x] `notify.py`: build HTML email (falling-stock list + news), send via SMTP (+ `--dry` preview)
- [x] Write `news.json` for the frontend

## Phase 6 — Automation & Deployment

- [x] `.github/workflows/daily.yml`: cron to run jobs + commit JSON
- [x] Trigger Vercel deploy hook after commit (in workflow)
- [x] Configure Vercel project for `frontend/` (`vercel.json`)
- [ ] Verify end-to-end run in the cloud _(user action after secrets/hosting are set)_

## Phase 7 — Validation & Polish

- [x] Local end-to-end verified (fetch → screen → chart → news → email dry run; PYPL flagged 80.6%)
- [x] Frontend builds successfully (`npm run build`)
- [ ] Confirm real email delivery & formatting _(needs SMTP secrets)_
- [x] Document usage + criteria configuration in `README.md`

## Prerequisites

1. Git, Node.js ≥18, Python 3.11+, GitHub account, Vercel account.
2. Frontend deps: `react`, `vite`, `lightweight-charts`.
3. Python deps: `yfinance`, `pandas`, `requests`, `feedparser`, `sumy`, `beautifulsoup4`, `lxml`, `nltk` (sumy needs it), optional `playwright`.
4. GitHub secrets: `SMTP_USER`, `SMTP_APP_PASSWORD`, `EMAIL_TO`, `VERCEL_DEPLOY_HOOK`.
5. Gmail 2FA + App Password (or free Brevo SMTP).

## Further Considerations

1. **Progress tracking file** — this file (`plan-sp500ScreenerAlertPlatform.prompt.md`) is the persistent checklist; update statuses here across sessions.
2. **Phase gating** — recommend a thin end-to-end vertical slice first (one ticker) then expand, rather than strict phase-by-phase.

