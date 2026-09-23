"""Central configuration for the S&P 500 screener jobs.

All paths are resolved relative to the repository root so the scripts work
both locally and inside GitHub Actions.
"""
import os
from pathlib import Path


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
CHARTS_DIR = DATA_DIR / "charts"
CACHE_DIR = Path(__file__).resolve().parent / ".cache"

SCREENER_JSON = DATA_DIR / "screener.json"
NEWS_JSON = DATA_DIR / "news.json"

# --- Screener defaults -----------------------------------------------------
DRAWDOWN_THRESHOLD = _get_float("DRAWDOWN_THRESHOLD", 70)


# Data window & timeframe
HISTORY_PERIOD = _get("HISTORY_PERIOD", "max")   # yfinance-style period
INTERVAL = _get("INTERVAL", "1wk")               # weekly candles (drawdown basis)

# Chart timeframes generated per ticker. Each maps a key -> Yahoo interval,
# display range/label, and a (usually longer) `calc_range` used only to fetch
# enough history for EMA/RSI/MACD warm-up. Without a longer calc_range, an
# indicator recomputed from scratch on a short, freshly-truncated series
# needs hundreds of bars before it converges, so the start of the "Day" chart
# would show values that don't match TradingView (which always calculates
# over the full available history). `range` continues to control how much of
# that (already-warmed-up) series is actually sent to the UI/kept small.
TIMEFRAMES = {
    "1d": {
        "interval": "1d",
        "range": _get("DAY_RANGE", "2y"),
        "calc_range": _get("DAY_CALC_RANGE", "10y"),
        "label": "Day",
    },
    "1wk": {
        "interval": "1wk",
        "range": _get("WEEK_RANGE", "max"),
        "calc_range": _get("WEEK_CALC_RANGE", "max"),
        "label": "Week",
    },
    "1mo": {
        "interval": "1mo",
        "range": _get("MONTH_RANGE", "max"),
        "calc_range": _get("MONTH_CALC_RANGE", "max"),
        "label": "Month",
    },
}
DEFAULT_TIMEFRAME = _get("DEFAULT_TIMEFRAME", "1wk")


def range_to_days(rng):
    """Approximate a Yahoo-style range string ("2y", "6mo", "10d") as a
    number of calendar days. Returns None for "max"/empty (no trimming)."""
    import re

    if not rng or rng == "max":
        return None
    m = re.match(r"^(\d+)(d|mo|y)$", str(rng))
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    if unit == "d":
        return n
    if unit == "mo":
        return round(n * 30.44)
    if unit == "y":
        return round(n * 365.25)
    return None

# --- Indicator defaults ----------------------------------------------------
EMA_FAST = _get_int("EMA_FAST", 50)
EMA_SLOW = _get_int("EMA_SLOW", 200)
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
RSI_PERIOD = 14
VPVR_ROWS = _get_int("VPVR_ROWS", 100)

# --- News / email ----------------------------------------------------------
NEWS_PER_SOURCE = _get_int("NEWS_PER_SOURCE", 10)
SUMMARY_MAX_WORDS = _get_int("SUMMARY_MAX_WORDS", 100)

INVESTING_RSS = _get("INVESTING_RSS", "https://www.investing.com/rss/news_25.rss")
YAHOO_RSS = _get("YAHOO_RSS", "https://finance.yahoo.com/news/rssindex")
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
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)