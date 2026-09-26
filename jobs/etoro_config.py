"""Configuration for the automated eToro CDC Action Zone trading bot.

Credentials come from environment variables (GitHub Actions secrets, or a
local `.env` file for local runs -- see `.env.example`) -- NEVER hardcode
real API keys here. Safety toggles (account mode, dry-run) default to the
safest possible setting: a DEMO account with DRY_RUN=true, so nothing real
happens until you explicitly opt in via GitHub repo Variables (Settings >
Secrets and variables > Actions > Variables) or your local `.env`.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    # Loads repo-root .env into os.environ (if present) without overriding
    # any vars already set in the real environment (e.g. GitHub Actions
    # secrets/vars, or a manually-exported shell var).
    load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)
except ImportError:
    pass


def _get(name: str, default: str) -> str:
    val = os.getenv(name)
    if val is None or str(val).strip() == "":
        return default
    return val


def _get_bool(name: str, default: bool) -> bool:
    val = _get(name, "true" if default else "false")
    return str(val).strip().lower() not in ("false", "0", "no", "off", "")


# --- Credentials (GitHub secrets: ETORO_API_KEY / ETORO_USER_KEY) ----------
API_KEY = _get("ETORO_API_KEY", "")
USER_KEY = _get("ETORO_USER_KEY", "")

# --- Safety toggles (GitHub repo *Variables*, not secrets) -----------------
# "demo" | "real" -- which eToro account/environment to hit.
ACCOUNT_MODE = _get("ETORO_ACCOUNT_MODE", "demo").strip().lower()
# When true (default), the bot reads real account state (if credentials are
# present) to log exactly what it WOULD do, but never calls the order/close
# endpoints. Must be explicitly set to "false" to place real orders.
DRY_RUN = _get_bool("ETORO_DRY_RUN", True)

# --- Strategy: CDC Action Zone on Day candles (matches the in-app chart &
# Backtest panel exactly -- see jobs/indicators.py: cdc_action_zone()). -----
FAST_LEN = 12
SLOW_LEN = 26

# --- Optional RSI buy filter (same risk-management add-on as the web app's
# Backtest panel "RSI14 filter" checkbox). Off by default. When enabled, a
# Buy signal is only acted on if RSI(RSI_FILTER_PERIOD) on the last candle is
# below RSI_MAX_BUY -- skips buying when the stock is already overbought.
# Set via GitHub repo Variables (Settings > Secrets and variables > Actions >
# Variables), same place as ETORO_DRY_RUN / ETORO_ACCOUNT_MODE:
#   ETORO_USE_RSI_FILTER = true
#   ETORO_RSI_MAX_BUY    = 50   (or e.g. 70 -- see README for why 50 can
#                                 suppress almost all trades with CDC signals)
USE_RSI_FILTER = _get_bool("ETORO_USE_RSI_FILTER", False)
RSI_FILTER_PERIOD = int(_get("ETORO_RSI_PERIOD", "14"))
RSI_MAX_BUY = float(_get("ETORO_RSI_MAX_BUY", "50"))

# --- Timeframe ---------------------------------------------------------------
# Which candle timeframe the CDC Action Zone signal is computed on:
#   day (default) | week | month
# Mapped to Yahoo intervals (1d/1wk/1mo) plus a history range long enough for
# EMA12/26 to converge on that timeframe (a weekly/monthly EMA needs many more
# calendar years of data than a daily one).
_TIMEFRAMES = {
    "day": {"interval": "1d", "range": "5y"},
    "week": {"interval": "1wk", "range": "15y"},
    "month": {"interval": "1mo", "range": "max"},
}
TIMEFRAME = _get("ETORO_TIMEFRAME", "day").strip().lower()
if TIMEFRAME not in _TIMEFRAMES:
    TIMEFRAME = "day"
INTERVAL = _TIMEFRAMES[TIMEFRAME]["interval"]

# How much history to fetch for EMA warm-up on the selected timeframe. The bot
# only needs the latest signal, not a full backtest window.
HISTORY_RANGE = _TIMEFRAMES[TIMEFRAME]["range"]

# --- Watch list --------------------------------------------------------------
# The watch list is configuration, not code: set ETORO_SYMBOLS (comma-separated
# tickers) in the repo-root `.env` for local runs, or as the ETORO_SYMBOLS repo
# *Variable* for GitHub Actions. See `.env.example` for a ready-made list.
# If it is empty the bot has nothing to trade and will stop with an error.
_symbols_env = _get("ETORO_SYMBOLS", "")
SYMBOLS = [s.strip().upper() for s in _symbols_env.split(",") if s.strip()]

API_BASE = "https://public-api.etoro.com"

# --- Bot run log storage (Redis, not committed JSON files) -----------------
# Reuses the frontend's Upstash Redis instance/config (same env var names as
# frontend/api/_lib/chartData.js) so the daily signal/trade log lives in
# Redis instead of a data/*.json file that would otherwise need a git commit
# on every scheduled run.
UPSTASH_REDIS_REST_URL = _get("UPSTASH_REDIS_REST_URL", "")
UPSTASH_REDIS_REST_TOKEN = _get("UPSTASH_REDIS_REST_TOKEN", "")
REDIS_LOG_KEY = _get("ETORO_BOT_LOG_REDIS_KEY", "etoro:bot:log")
