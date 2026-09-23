"""Fetch S&P 500 constituents and weekly OHLCV data via yfinance.

Usage:
    python -m jobs.fetch_data            # fetch all S&P 500 tickers
    python -m jobs.fetch_data AAPL MSFT  # fetch a subset (vertical-slice testing)
"""
import io
import sys
import time
import json
from typing import List, Dict, Optional

import pandas as pd
import requests
import urllib3

from . import config

WIKI_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; StockScreener/1.0)"}

# Verify TLS by default; auto-fall back to unverified if a corporate MITM proxy
# presents a self-signed certificate (common on locked-down networks).
_VERIFY = True


def _get(url: str, **kwargs):
    """requests.get with automatic fallback to unverified TLS behind MITM proxies."""
    global _VERIFY
    timeout = kwargs.pop("timeout", 30)
    try:
        return requests.get(url, timeout=timeout, verify=_VERIFY, **kwargs)
    except requests.exceptions.SSLError:
        _VERIFY = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        return requests.get(url, timeout=timeout, verify=False, **kwargs)

# Map yfinance-style periods to Yahoo chart API "range" values.
_PERIOD_TO_RANGE = {
    "max": "max", "10y": "10y", "5y": "5y", "2y": "2y", "1y": "1y",
    "6mo": "6mo", "3mo": "3mo", "1mo": "1mo",
}


def get_sp500_tickers() -> List[Dict[str, str]]:
    """Scrape the current S&P 500 constituents from Wikipedia.

    Returns a list of {symbol, name, sector} dicts. Falls back to a cached
    copy if the network request fails.
    """
    cache_file = config.CACHE_DIR / "sp500_tickers.json"
    try:
        resp = _get(WIKI_URL, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        tables = pd.read_html(io.StringIO(resp.text))
        df = tables[0]
        tickers = [
            {
                "symbol": str(row["Symbol"]).replace(".", "-").strip(),
                "name": str(row["Security"]).strip(),
                "sector": str(row.get("GICS Sector", "")).strip(),
            }
            for _, row in df.iterrows()
        ]
        config.ensure_dirs()
        cache_file.write_text(json.dumps(tickers, indent=2), encoding="utf-8")
        return tickers
    except Exception as exc:  # noqa: BLE001
        print("[fetch_data] Wikipedia fetch failed: {}".format(exc))
        if cache_file.exists():
            print("[fetch_data] Using cached ticker list.")
            return json.loads(cache_file.read_text(encoding="utf-8"))
        raise


def fetch_history(symbol: str, interval: Optional[str] = None,
                  rng: Optional[str] = None) -> Optional[pd.DataFrame]:
    """Download OHLCV history for a symbol/interval via Yahoo's chart API.

    Uses a plain HTTPS request (no yfinance) for reliability across
    environments. Returns a DataFrame indexed by date with the columns
    Open, High, Low, Close, Adj Close, Volume.
    """
    interval = interval or config.INTERVAL
    rng = rng or _PERIOD_TO_RANGE.get(config.HISTORY_PERIOD, "max")
    params = {
        "range": rng,
        "interval": interval,
        "includeAdjustedClose": "true",
        "events": "div,splits",
    }
    try:
        resp = _get(
            CHART_URL.format(symbol=symbol),
            params=params, headers=HEADERS, timeout=30,
        )
        resp.raise_for_status()
        payload = resp.json()
        result = (payload.get("chart", {}).get("result") or [None])[0]
        if not result:
            return None
        timestamps = result.get("timestamp")
        if not timestamps:
            return None
        quote = result["indicators"]["quote"][0]
        adj = None
        adjblock = result["indicators"].get("adjclose")
        if adjblock:
            adj = adjblock[0].get("adjclose")

        index = pd.to_datetime(timestamps, unit="s").normalize()
        df = pd.DataFrame({
            "Open": quote.get("open"),
            "High": quote.get("high"),
            "Low": quote.get("low"),
            "Close": quote.get("close"),
            "Adj Close": adj if adj is not None else quote.get("close"),
            "Volume": quote.get("volume"),
        }, index=index)
        df = df.dropna(subset=["Close"])
        # Attach any events (dividends, splits) to the DataFrame attrs so callers
        # can inspect corporate actions without re-fetching the raw payload.
        try:
            df.attrs["events"] = result.get("events", {}) or {}
        except Exception:
            # attrs may not be available in very old pandas versions; ignore
            pass
        if df.empty:
            return None
        return df
    except Exception as exc:  # noqa: BLE001
        print("[fetch_data] {} ({}) failed: {}".format(symbol, interval, exc))
        return None


def cache_history(symbol: str, df: pd.DataFrame, interval: str) -> None:
    """Persist raw history to the local cache as parquet-free CSV."""
    config.ensure_dirs()
    out = config.CACHE_DIR / "{}_{}.csv".format(symbol, interval)
    df.to_csv(out)


def load_cached_history(symbol: str, interval: str) -> Optional[pd.DataFrame]:
    path = config.CACHE_DIR / "{}_{}.csv".format(symbol, interval)
    if path.exists():
        return pd.read_csv(path, index_col=0, parse_dates=True)
    return None


def get_history(symbol: str, tf_key: str) -> Optional[pd.DataFrame]:
    """Load cached history for a timeframe, fetching + caching if absent.

    Fetches using the timeframe's `calc_range` (falling back to `range`) so
    indicators have enough warm-up bars to match TradingView. `range` alone
    is applied later, purely to trim the *displayed* window (see
    `indicators.compute_all`'s `display_days` argument).
    """
    tf = config.TIMEFRAMES[tf_key]
    df = load_cached_history(symbol, tf["interval"])
    if df is None:
        fetch_range = tf.get("calc_range") or tf["range"]
        df = fetch_history(symbol, tf["interval"], fetch_range)
        if df is not None:
            cache_history(symbol, df, tf["interval"])
    return df


def fetch_history_with_events(symbol: str, interval: Optional[str] = None,
                              rng: Optional[str] = None):
    """Fetch history and also return raw events dict (splits/dividends).

    Returns a tuple (DataFrame or None, events dict).
    """
    interval = interval or config.INTERVAL
    rng = rng or _PERIOD_TO_RANGE.get(config.HISTORY_PERIOD, "max")
    params = {
        "range": rng,
        "interval": interval,
        "includeAdjustedClose": "true",
        "events": "div,splits",
    }
    try:
        resp = _get(
            CHART_URL.format(symbol=symbol),
            params=params, headers=HEADERS, timeout=30,
        )
        resp.raise_for_status()
        payload = resp.json()
        result = (payload.get("chart", {}).get("result") or [None])[0]
        if not result:
            return None, {}
        timestamps = result.get("timestamp")
        if not timestamps:
            return None, result.get("events", {}) or {}
        quote = result["indicators"]["quote"][0]
        adj = None
        adjblock = result["indicators"].get("adjclose")
        if adjblock:
            adj = adjblock[0].get("adjclose")

        index = pd.to_datetime(timestamps, unit="s").normalize()
        df = pd.DataFrame({
            "Open": quote.get("open"),
            "High": quote.get("high"),
            "Low": quote.get("low"),
            "Close": quote.get("close"),
            "Adj Close": adj if adj is not None else quote.get("close"),
            "Volume": quote.get("volume"),
        }, index=index)
        df = df.dropna(subset=["Close"])
        events = result.get("events", {}) or {}
        try:
            df.attrs["events"] = events
        except Exception:
            pass
        if df.empty:
            return None, events
        return df, events
    except Exception as exc:  # noqa: BLE001
        print("[fetch_data] {} ({}) failed: {}".format(symbol, interval, exc))
        return None, {}


def main(argv: List[str]) -> None:
    config.ensure_dirs()
    if argv:
        symbols = [s.upper() for s in argv]
        tickers = [{"symbol": s, "name": s, "sector": ""} for s in symbols]
    else:
        tickers = get_sp500_tickers()
    print("[fetch_data] Fetching {} symbols x {} timeframes...".format(
        len(tickers), len(config.TIMEFRAMES)))
    for i, t in enumerate(tickers, 1):
        sym = t["symbol"]
        got = []
        for tf_key, tf in config.TIMEFRAMES.items():
            fetch_range = tf.get("calc_range") or tf["range"]
            df = fetch_history(sym, tf["interval"], fetch_range)
            if df is not None:
                cache_history(sym, df, tf["interval"])
                got.append("{}:{}".format(tf["label"], len(df)))
            time.sleep(0.15)  # be polite to the data source
        status = ", ".join(got) if got else "no data"
        print("  [{}/{}] {} -> {}".format(i, len(tickers), sym, status))


if __name__ == "__main__":
    main(sys.argv[1:])
