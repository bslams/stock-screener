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

Redis is the *only* store for the full dataset -- it is not written to disk
or committed to git -- so UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN
must be set wherever this job runs. The one exception is a tiny daily
top-gainers / top-losers summary (`data/movers.json`) used by the email.

Usage:
    python -m jobs.performance            # full S&P 500
    python -m jobs.performance AAPL MSFT  # subset (vertical-slice testing)
    python -m jobs.performance --no-store # local: write data/movers.json, skip Redis
"""
import bisect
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
    """Write the payload to Redis (sharded across several keys)."""
    if not redis_store.is_configured():
        raise redis_store.RedisError(
            "UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN are not set; "
            "the performance dataset is stored in Redis only."
        )

    symbols = payload["symbols"]
    chunks = [symbols[i:i + CHUNK_SIZE] for i in range(0, len(symbols), CHUNK_SIZE)]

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


def _index_on_or_before(dates: List[str], target: str) -> Optional[int]:
    """Index of the last trading date <= target (ISO strings sort correctly)."""
    i = bisect.bisect_right(dates, target) - 1
    return i if i >= 0 else None


def _reference_indexes(dates: List[str]) -> Dict[str, Optional[int]]:
    """Comparison points, matching the website's Movers tab (performanceData.js)."""
    last = pd.Timestamp(dates[-1])
    targets = {
        "wow": last - pd.DateOffset(days=7),
        "mom": last - pd.DateOffset(months=1),
        "yoy": last - pd.DateOffset(years=1),
        "ytd": pd.Timestamp(year=last.year - 1, month=12, day=31),
    }
    return {k: _index_on_or_before(dates, t.strftime("%Y-%m-%d")) for k, t in targets.items()}


def _pct(last, base) -> Optional[float]:
    if last is None or base is None or base <= 0:
        return None
    return round((last / base - 1.0) * 100.0, 2)


def build_movers(payload: Dict, count: int) -> Dict:
    """Top gainers / losers by 1-day % change (latest close vs previous close).

    Each row also carries week-over-week, month-over-month, year-over-year and
    year-to-date % changes for context.
    """
    dates = payload["dates"]
    rows = []
    refs = _reference_indexes(dates) if dates else {}
    if len(dates) >= 2:
        for sym, closes in payload["closes"].items():
            last, prev = closes[-1], closes[-2]
            change = _pct(last, prev)
            if change is None:
                continue
            row = {
                "symbol": sym,
                "price": round(last, 2),
                "prev_close": round(prev, 2),
                "change_pct": change,
            }
            for k, idx in refs.items():
                row[k + "_pct"] = _pct(last, closes[idx]) if idx is not None else None
            rows.append(row)
    rows.sort(key=lambda r: r["change_pct"], reverse=True)
    gainers = [r for r in rows if r["change_pct"] > 0][:count]
    losers = [r for r in reversed(rows) if r["change_pct"] < 0][:count]
    return {
        "generated_at": payload["generated_at"],
        "as_of": dates[-1] if dates else None,
        "prev_date": dates[-2] if len(dates) >= 2 else None,
        "period": "1d",
        "reference_dates": {k: (dates[i] if i is not None else None) for k, i in refs.items()},
        "count_total": len(rows),
        "gainers": gainers,
        "losers": losers,
    }


def write_movers(payload: Dict) -> None:
    """Save the small daily movers summary to data/ for the email job."""
    import json

    movers = build_movers(payload, config.MOVERS_COUNT)
    config.MOVERS_JSON.write_text(json.dumps(movers, indent=2), encoding="utf-8")
    print("[performance] movers -> {} ({} gainers, {} losers, {} vs {})".format(
        config.MOVERS_JSON, len(movers["gainers"]), len(movers["losers"]),
        movers["as_of"], movers["prev_date"]))


def main(argv: List[str]) -> None:
    config.ensure_dirs()
    # --no-store: build data/movers.json only and skip the Redis upload, so a
    # local email preview can't overwrite the production dataset.
    no_store = "--no-store" in argv
    argv = [a for a in argv if not a.startswith("--")]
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
        write_movers(payload)
    except Exception as exc:  # noqa: BLE001
        print("[performance] movers summary failed: {}".format(exc))
    if no_store:
        print("[performance] --no-store: skipped Redis upload.")
        return
    try:
        store(payload)
    except Exception as exc:  # noqa: BLE001
        # Never fail the whole pipeline because Redis was unreachable.
        print("[performance] store failed: {}".format(exc))


if __name__ == "__main__":
    main(sys.argv[1:])
