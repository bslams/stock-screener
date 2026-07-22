"""Drawdown screener.

Computes each stock's peak price and the % decline from that peak to the most
recent close. Stocks whose drawdown meets/exceeds the threshold are written to
`data/screener.json`. Per-ticker chart payloads are written to
`data/charts/<symbol>.json`.

Usage:
    python -m jobs.screener            # process cached tickers (run fetch first)
    python -m jobs.screener AAPL MSFT  # subset for a vertical slice
"""
import sys
import json
import time
from typing import List, Dict, Optional

import pandas as pd

from . import config
from . import fetch_data
from . import indicators
from . import fundamentals


def compute_drawdown(df: pd.DataFrame, since: Optional[str] = None) -> Dict:
    """Return peak, current price, drawdown % and dates.

    If `since` (a date string) is provided, the peak is measured only from that
    date onward — used to ignore pre-dilution highs after a capital increase.
    """
    close = df["Close"]
    window = close
    if since is not None:
        try:
            sub = close[close.index >= pd.Timestamp(since)]
            if len(sub) >= 2:
                window = sub
        except Exception:  # noqa: BLE001
            window = close

    peak_val = float(window.max())
    peak_idx = window.idxmax()
    current = float(close.iloc[-1])
    drawdown = (1.0 - current / peak_val) * 100.0 if peak_val > 0 else 0.0
    return {
        "peak": round(peak_val, 4),
        "peak_date": pd.Timestamp(peak_idx).strftime("%Y-%m-%d"),
        "current": round(current, 4),
        "current_date": pd.Timestamp(close.index[-1]).strftime("%Y-%m-%d"),
        "drawdown_pct": round(drawdown, 2),
        "dilution_date": since,
    }


def process_symbol(symbol: str, name: str, sector: str,
                   with_fundamentals: bool = True) -> Optional[Dict]:
    # Weekly data is the canonical basis for drawdown/peak and fundamentals.
    weekly = fetch_data.get_history(symbol, "1wk")
    if weekly is None or weekly.empty or len(weekly) < 2:
        return None

    # Detect the latest dilution / capital-increase date from shares outstanding
    # and measure the peak only from AFTER that date (always on). A >= 5% jump in
    # shares outstanding is treated as a capital increase.
    dilution_date = None
    try:
        shares = fundamentals.fetch_shares_series(symbol)
        dilution_date = fundamentals.latest_dilution_date(shares, 5.0)
    except Exception as exc:  # noqa: BLE001
        print("[screener] dilution check for {} failed: {}".format(symbol, exc))

    stats = compute_drawdown(weekly, since=dilution_date)

    funds = {}
    if with_fundamentals:
        try:
            funds = fundamentals.fetch_fundamentals(symbol, price_df=weekly)
        except Exception as exc:  # noqa: BLE001
            print("[screener] fundamentals for {} failed: {}".format(symbol, exc))
            funds = {}

    # Write one chart payload per timeframe so the UI can switch Day/Week/Month.
    for tf_key, tf in config.TIMEFRAMES.items():
        df_tf = weekly if tf_key == "1wk" else fetch_data.get_history(symbol, tf_key)
        if df_tf is None or df_tf.empty:
            continue
        chart = indicators.compute_all(df_tf)
        chart["symbol"] = symbol
        chart["name"] = name
        chart["timeframe"] = tf_key
        chart["timeframe_label"] = tf["label"]
        chart["stats"] = stats
        chart["fundamentals"] = funds
        (config.CHARTS_DIR / "{}_{}.json".format(symbol, tf_key)).write_text(
            json.dumps(chart), encoding="utf-8"
        )

    row = {
        "symbol": symbol,
        "name": name,
        "sector": sector,
        "peak": stats["peak"],
        "peak_date": stats["peak_date"],
        "current": stats["current"],
        "drawdown_pct": stats["drawdown_pct"],
        "dilution_date": dilution_date,
        "fundamentals": funds,
    }
    return row


def main(argv: List[str]) -> None:
    config.ensure_dirs()
    if argv:
        tickers = [{"symbol": s.upper(), "name": s.upper(), "sector": ""}
                   for s in argv]
    else:
        tickers = fetch_data.get_sp500_tickers()

    threshold = config.DRAWDOWN_THRESHOLD
    all_rows: List[Dict] = []
    matches: List[Dict] = []

    for t in tickers:
        row = process_symbol(t["symbol"], t.get("name", t["symbol"]),
                             t.get("sector", ""))
        if row is None:
            continue
        all_rows.append(row)
        if row["drawdown_pct"] >= threshold:
            matches.append(row)
        time.sleep(0.15)  # be polite: fundamentals + timeframes add requests

    all_rows.sort(key=lambda r: r["drawdown_pct"], reverse=True)
    matches.sort(key=lambda r: r["drawdown_pct"], reverse=True)

    payload = {
        "generated_at": pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "threshold": threshold,
        "interval": config.INTERVAL,
        "timeframes": {k: v["label"] for k, v in config.TIMEFRAMES.items()},
        "default_timeframe": config.DEFAULT_TIMEFRAME,
        "count_total": len(all_rows),
        "count_matches": len(matches),
        "matches": matches,
        "all": all_rows,
    }
    config.SCREENER_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print("[screener] {} of {} stocks fell >= {}% from peak.".format(
        len(matches), len(all_rows), threshold))


if __name__ == "__main__":
    main(sys.argv[1:])
