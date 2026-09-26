"""Price-performance dataset builder.

Fetches ~10 years of *daily* closes for every S&P 500 constituent, aligns
them on a shared trading-date index and stores the result in Redis so the
frontend's `/api/performance` endpoint can compute "% change vs previous
day / week / month / year / any custom date" for the whole universe without
re-hitting Yahoo on every request.

Storage layout (Upstash Redis, shared with the chart cache):

    perf:v1:meta   -> {"generated_at", "as_of", "dates": [...], "chunks": N,
                       "symbols": [...]}
    perf:v1:c:{i}  -> {"AAPL": [close, close, ...], ...}

The series are sharded across several keys because a single 500-symbol
payload is far larger than Upstash's per-request size limit. Every close
array has exactly len(dates) entries (missing//pre-IPO days are forward
filled, leading gaps are null), so the API can index into them positionally.

A copy is also written to `jobs/.cache/performance.json` (git-ignored) so
`npm run dev` works locally without Redis credentials.

Usage:
    python -m jobs.performance            # full S&P 500
    python -m jobs.performance AAPL MSFT  # subset (vertical-slice testing)
"""
import json
import sys
import time
from typing import Dict, List, Optional

import pandas as pd

from . import config
from . import fetch_data
from . import redis_store

# How much daily history to keep. 10y covers "vs 5 years ago" comparisons
# with headroom while keeping the Redis payload manageable.
HISTORY_RANGE = "10y"

# Symbols per Redis chunk. ~2,500 daily closes per symbol is roughly 20 KB of
# JSON, so 25 symbols lands around 500 KB per key -- comfortably below
# Upstash's REST request size limit.
CHUNK_SIZE = 25

KEY_PREFIX = "perf:v1"
META_KEY = f"{KEY_PREFIX}:meta"
CHUNK_KEY = KEY_PREFIX + ":c:{}"

# Refreshed daily by the pipeline; keep a generous TTL so a few failed runs
# don't leave the UI with no data at all.
TTL_SECONDS = 8 * 24 * 60 * 60

LOCAL_CACHE = config.CACHE_DIR / "performance.json"


def fetch_closes(symbol: str) -> Optional[pd.Series]:
    """Return a date-indexed daily close Series for `symbol`, or None."""
    df = fetch_data.fetch_history(symbol, "1d", HISTORY_RANGE)
    if df is None or df.empty or "Close" not in df:
        return None
    close = pd.to_numeric(df["Close"], errors="coerce").dropna()
    if close.empty:
        return None
    close.index = pd.to_datetime(close.index).normalize()
    close = close[~close.index.duplicated(keep="last")].sort_index()
    return close


def build_payload(tickers: List[Dict[str, str]]) -> Optional[Dict]:
    """Fetch every ticker and align the closes on a shared date index."""
    series: Dict[str, pd.Series] = {}
    total = len(tickers)
    for i, t in enumerate(tickers, 1):
        sym = t["symbol"]
        closes = fetch_closes(sym)
        if closes is None:
            print("  [{}/{}] {} -> no data".format(i, total, sym))
        else:
            series[sym] = closes
            print("  [{}/{}] {} -> {} closes".format(i, total, sym, len(closes)))
        time.sleep(0.15)  # be polite to the data source

    if not series:
        print("[performance] no data fetched; aborting.")
        return None

    frame = pd.DataFrame(series).sort_index()
    # Forward-fill so a symbol that didn't trade on a given date (halt,
    # holiday mismatch) still carries its last known close; leading gaps
    # (pre-IPO) stay null and are skipped by the API.
    frame = frame.ffill()

    dates = [d.strftime("%Y-%m-%d") for d in frame.index]
    closes = {
        sym: [None if pd.isna(v) else round(float(v), 4)
              for v in frame[sym].tolist()]
        for sym in frame.columns
    }
    symbols = sorted(closes.keys())

    return {
        "version": 1,
        "generated_at": pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "as_of": dates[-1] if dates else None,
        "dates": dates,
        "symbols": symbols,
        "closes": closes,
    }


def store(payload: Dict) -> None:
    """Write the payload to Redis (sharded) and to the local dev cache."""
    symbols = payload["symbols"]
    chunks = [symbols[i:i + CHUNK_SIZE] for i in range(0, len(symbols), CHUNK_SIZE)]

    config.ensure_dirs()
    LOCAL_CACHE.write_text(json.dumps(payload), encoding="utf-8")
    print("[performance] wrote local cache -> {}".format(LOCAL_CACHE))

    if not redis_store.is_configured():
        print("[performance] Redis not configured (UPSTASH_REDIS_REST_URL / "
              "UPSTASH_REDIS_REST_TOKEN); skipped upload.")
        return

    for i, group in enumerate(chunks):
        redis_store.set_json(
            CHUNK_KEY.format(i),
            {sym: payload["closes"][sym] for sym in group},
            ex=TTL_SECONDS,
        )
    # Meta is written last so readers never see a meta that points at
    # chunks which haven't been refreshed yet.
    redis_store.set_json(
        META_KEY,
        {
            "version": payload["version"],
            "generated_at": payload["generated_at"],
            "as_of": payload["as_of"],
            "dates": payload["dates"],
            "symbols": symbols,
            "chunks": len(chunks),
            "chunk_size": CHUNK_SIZE,
        },
        ex=TTL_SECONDS,
    )
    print("[performance] uploaded {} symbols in {} chunks to Redis.".format(
        len(symbols), len(chunks)))


def main(argv: List[str]) -> None:
    config.ensure_dirs()
    if argv:
        tickers = [{"symbol": s.upper()} for s in argv]
    else:
        tickers = fetch_data.get_sp500_tickers()

    print("[performance] Fetching daily closes ({}) for {} symbols...".format(
        HISTORY_RANGE, len(tickers)))
    payload = build_payload(tickers)
    if payload is None:
        return
    try:
        store(payload)
    except Exception as exc:  # noqa: BLE001
        # Never fail the whole pipeline because Redis was unreachable.
        print("[performance] store failed: {}".format(exc))


if __name__ == "__main__":
    main(sys.argv[1:])
