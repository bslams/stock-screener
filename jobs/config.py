"""Central configuration for the S&P 500 screener jobs.

All paths are resolved relative to the repository root so the scripts work
both locally and inside GitHub Actions.
"""
import os
from pathlib import Path

# --- Paths -----------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
CHARTS_DIR = DATA_DIR / "charts"
CACHE_DIR = Path(__file__).resolve().parent / ".cache"

SCREENER_JSON = DATA_DIR / "screener.json"
NEWS_JSON = DATA_DIR / "news.json"

# --- Screener defaults -----------------------------------------------------
# Drawdown threshold: include stocks that have fallen at least this % from
# their all-time (in-sample) peak. Overridable via env var.
DRAWDOWN_THRESHOLD = float(os.getenv("DRAWDOWN_THRESHOLD", "70"))

# Data window & timeframe
HISTORY_PERIOD = os.getenv("HISTORY_PERIOD", "max")   # yfinance period
INTERVAL = os.getenv("INTERVAL", "1wk")               # weekly candles

# --- Indicator defaults ----------------------------------------------------
EMA_FAST = int(os.getenv("EMA_FAST", "50"))
EMA_SLOW = int(os.getenv("EMA_SLOW", "200"))
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
RSI_PERIOD = 14
VPVR_ROWS = int(os.getenv("VPVR_ROWS", "100"))

# --- News / email ----------------------------------------------------------
NEWS_PER_SOURCE = int(os.getenv("NEWS_PER_SOURCE", "10"))
SUMMARY_MAX_WORDS = int(os.getenv("SUMMARY_MAX_WORDS", "100"))

INVESTING_RSS = os.getenv(
    "INVESTING_RSS",
    "https://www.investing.com/rss/news_25.rss",
)
YAHOO_RSS = os.getenv(
    "YAHOO_RSS",
    "https://finance.yahoo.com/news/rssindex",
)

# SMTP (read from environment / GitHub secrets)
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_APP_PASSWORD = os.getenv("SMTP_APP_PASSWORD", "")
EMAIL_TO = os.getenv("EMAIL_TO", "")


def ensure_dirs():
    """Create the output directories if they do not exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

