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

from . import config

WIKI_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; StockScreener/1.0)"}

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
        resp = requests.get(WIKI_URL, headers=HEADERS, timeout=30)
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


def fetch_history(symbol: str) -> Optional[pd.DataFrame]:
    """Download weekly OHLCV history for a single symbol via Yahoo's chart API.

    Uses a plain HTTPS request (no yfinance) for reliability across
    environments. Returns a DataFrame indexed by date with the columns
    Open, High, Low, Close, Adj Close, Volume.
    """
    rng = _PERIOD_TO_RANGE.get(config.HISTORY_PERIOD, "max")
    params = {
        "range": rng,
        "interval": config.INTERVAL,
        "includeAdjustedClose": "true",
        "events": "div,splits",
    }
    try:
        resp = requests.get(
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
        if df.empty:
            return None
        return df
    except Exception as exc:  # noqa: BLE001
        print("[fetch_data] {} failed: {}".format(symbol, exc))
        return None


def cache_history(symbol: str, df: pd.DataFrame) -> None:
    """Persist raw history to the local cache as parquet-free CSV."""
    config.ensure_dirs()
    out = config.CACHE_DIR / "{}.csv".format(symbol)
    df.to_csv(out)


def load_cached_history(symbol: str) -> Optional[pd.DataFrame]:
    path = config.CACHE_DIR / "{}.csv".format(symbol)
    if path.exists():
        return pd.read_csv(path, index_col=0, parse_dates=True)
    return None


def main(argv: List[str]) -> None:
    config.ensure_dirs()
    if argv:
        symbols = [s.upper() for s in argv]
        tickers = [{"symbol": s, "name": s, "sector": ""} for s in symbols]
    else:
        tickers = get_sp500_tickers()
    print("[fetch_data] Fetching {} symbols...".format(len(tickers)))
    for i, t in enumerate(tickers, 1):
        sym = t["symbol"]
        df = fetch_history(sym)
        if df is not None:
            cache_history(sym, df)
            print("  [{}/{}] {} -> {} rows".format(i, len(tickers), sym, len(df)))
        else:
            print("  [{}/{}] {} -> no data".format(i, len(tickers), sym))
        time.sleep(0.2)  # be polite to the data source


if __name__ == "__main__":
    main(sys.argv[1:])

