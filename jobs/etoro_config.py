"""Configuration for the automated eToro CDC Action Zone trading bot.

Credentials come from environment variables (GitHub Actions secrets) --
NEVER hardcode real API keys here. Safety toggles (account mode, dry-run)
default to the safest possible setting: a DEMO account with DRY_RUN=true,
so nothing real happens until you explicitly opt in via GitHub repo
Variables (Settings > Secrets and variables > Actions > Variables).
"""
import os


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

# How much daily history to fetch for EMA warm-up. 5y is comfortably enough
# for EMA12/26 to converge; the bot only needs the latest signal, not a full
# backtest window.
HISTORY_RANGE = "5y"

# --- Watch list --------------------------------------------------------------
# Magnificent 7 + major S&P 500 semiconductor names + hyperscalers, deduped.
# Override entirely via the ETORO_SYMBOLS env var (comma-separated tickers).
DEFAULT_SYMBOLS = [
    # Magnificent 7
    "AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA",
    # Semiconductors
    "AMD", "INTC", "AVGO", "QCOM", "TXN", "MU", "ADI", "LRCX", "KLAC",
    "AMAT", "MRVL", "ON", "MCHP", "MPWR", "NXPI", "SWKS", "TER",
    # Hyperscalers (MSFT/AMZN/GOOGL/META already covered above)
    "ORCL",
]

_symbols_env = _get("ETORO_SYMBOLS", "")
SYMBOLS = (
    [s.strip().upper() for s in _symbols_env.split(",") if s.strip()]
    if _symbols_env
    else DEFAULT_SYMBOLS
)

API_BASE = "https://public-api.etoro.com"
