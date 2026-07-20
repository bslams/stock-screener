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
from typing import List, Dict, Optional

import pandas as pd

from . import config
from . import fetch_data
from . import indicators


def compute_drawdown(df: pd.DataFrame) -> Dict[str, float]:
    """Return peak, current price, drawdown % and dates."""
    close = df["Close"]
    peak_val = float(close.max())
    peak_idx = close.idxmax()
    current = float(close.iloc[-1])
    drawdown = (1.0 - current / peak_val) * 100.0 if peak_val > 0 else 0.0
    return {
        "peak": round(peak_val, 4),
        "peak_date": pd.Timestamp(peak_idx).strftime("%Y-%m-%d"),
        "current": round(current, 4),
        "current_date": pd.Timestamp(close.index[-1]).strftime("%Y-%m-%d"),
        "drawdown_pct": round(drawdown, 2),
    }


def process_symbol(symbol: str, name: str, sector: str,
                   df: Optional[pd.DataFrame]) -> Optional[Dict]:
    if df is None or df.empty or len(df) < 2:
        return None
    stats = compute_drawdown(df)
    # Always write the chart payload so the frontend can render any symbol.
    chart = indicators.compute_all(df)
    chart["symbol"] = symbol
    chart["name"] = name
    chart["stats"] = stats
    (config.CHARTS_DIR / "{}.json".format(symbol)).write_text(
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
        sym = t["symbol"]
        df = fetch_data.load_cached_history(sym)
        if df is None:
            df = fetch_data.fetch_history(sym)
            if df is not None:
                fetch_data.cache_history(sym, df)
        row = process_symbol(sym, t.get("name", sym), t.get("sector", ""), df)
        if row is None:
            continue
        all_rows.append(row)
        if row["drawdown_pct"] >= threshold:
            matches.append(row)

    all_rows.sort(key=lambda r: r["drawdown_pct"], reverse=True)
    matches.sort(key=lambda r: r["drawdown_pct"], reverse=True)

    payload = {
        "generated_at": pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "threshold": threshold,
        "interval": config.INTERVAL,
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

