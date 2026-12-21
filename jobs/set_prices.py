"""SET100 price dataset: the daily closes of the SET100 stocks in Redis, so the weekly SET100
52-week movers post (jobs/set_52w_post.py) reads them instead of asking Yahoo for ~100 stocks
at post time -- the same idea as jobs/performance.py's S&P 500 dataset (perf:v1:*).

Storage layout (Upstash Redis, next to the S&P 500 dataset):

    perf:set:v1:meta  -> {"version", "generated_at", "as_of", "dates": [...], "symbols": [...],
                          "chunks", "chunk_size", "universe" ("symbols" | "market_cap"),
                          "stocks": {"PTT": {"yahoo", "name", "name_th", "market_cap", "day"}}}
    perf:set:v1:c:{i} -> {"PTT": [close, close, ...], ...}   (aligned to meta.dates)

Every close array has exactly len(dates) entries (forward filled; leading gaps before a listing
are null), as in the S&P 500 dataset.

The SET100: SET_52W_SYMBOLS when set (the official list), else the SET_52W_UNIVERSE (100) largest
SET stocks by market cap from Yahoo's screener (the SET's own website blocks scripts). NVDRs
"-R", DRs, warrants, ETFs, REITs / funds and stocks trading under SET_52W_MIN_VALUE baht a day
are left out, as the SET100 has none of them; so are stocks with no trade for a week (suspended).

Written by the daily run (.github/workflows/daily.yml, 05:00 Thai time) on Saturday only:
Friday's close for the Sunday post, so Yahoo is asked once a week (~103 requests, about a minute).
On other days, and on a Saturday rerun once Redis has Friday's close, it does nothing. The keys
live 8 days; jobs/set_52w_post.py falls back to Yahoo when the data is missing, older than
MAX_AGE_DAYS or was read during a session.

Usage:
    python -m jobs.set_prices                        # Saturday: refresh Redis when a session is missing
    python -m jobs.set_prices --force                # refresh now (any day, even when up to date)
    python -m jobs.set_prices --no-store --out F     # local: fetch only, write the payload to F
"""
import argparse
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import requests

from . import config, redis_store
from . import set_movers_post as smp

WHO = "set_prices"
TH_TZ = smp.TH_TZ
HISTORY = "2y"        # Yahoo chart range: 52 weeks back plus room for holidays
_SCREEN_SIZE = 300    # rows asked for at most: room for the funds and little traded stocks left out
_FUND = re.compile(r"ทรัสต์|กองทุน|\bREIT\b|Real Estate Investment Trust|Leasehold|Property Fund|"
                   r"Infrastructure Fund|\bFund\b", re.I)

KEY_PREFIX = "perf:set:v1"
META_KEY = KEY_PREFIX + ":meta"
CHUNK_KEY = KEY_PREFIX + ":c:{}"
# ~500 closes (2 years) per stock is ~4 KB of JSON, so 50 stocks is ~200 KB a key.
CHUNK_SIZE = 50
TTL_SECONDS = 8 * 24 * 60 * 60
REFRESH_WEEKDAY = 5   # Saturday (Monday = 0): the daily run refreshes on this day only
MAX_AGE_DAYS = 5      # older data (by its latest session) is not used; Yahoo is asked instead


# --- The SET100 ----------------------------------------------------------------
def _screen(session, crumb: str) -> List[Dict]:
    """Yahoo's screener: the largest SET listings by market cap, largest first (pages of 100)."""
    out = []
    for offset in range(0, _SCREEN_SIZE, 100):
        body = {"size": 100, "offset": offset, "sortField": "intradaymarketcap", "sortType": "DESC",
                "quoteType": "EQUITY", "userId": "", "userIdType": "guid",
                "query": {"operator": "AND", "operands": [{"operator": "eq", "operands": ["exchange", "SET"]}]}}
        r = session.post(smp.SCREENER_URL, params={"crumb": crumb, "lang": "en-US", "region": "TH"},
                         json=body, timeout=30)
        r.raise_for_status()
        res = ((r.json().get("finance") or {}).get("result") or [{}])[0] or {}
        page = res.get("quotes") or []
        out += page
        if len(page) < 100:
            break
    return out


def _fund(q: Dict) -> bool:
    """A REIT, property or infrastructure fund (Yahoo lists them as equities; not in the SET100)."""
    return bool(_FUND.search("{} {}".format(q.get("shortName") or "", q.get("longName") or "")))


def _traded(q: Dict) -> float:
    """The average traded value a day (3 months, baht)."""
    vol, price = q.get("averageDailyVolume3Month"), q.get("regularMarketPrice")
    return float(vol) * float(price) if isinstance(vol, (int, float)) and isinstance(price, (int, float)) else 0.0


def listed_symbols() -> List[str]:
    """SET_52W_SYMBOLS as tickers ("PTT"), [] when it is empty."""
    return [s.strip().upper().replace(".BK", "") for s in str(config.SET_52W_SYMBOLS).replace(";", ",").split(",")
            if s.strip()]


def universe(session, crumb: str) -> List[Dict]:
    """The SET100 as screener rows ({"symbol", "yahoo", "name", "name_th", "market_cap", "day", ...}):
    SET_52W_SYMBOLS when set, else the SET_52W_UNIVERSE largest by market cap. Stocks with no
    trade for a week (suspended) are left out."""
    rows, seen, left_out = [], set(), []
    listed = listed_symbols()
    for q in _screen(session, crumb):
        if not listed and len(rows) >= max(1, config.SET_52W_UNIVERSE):
            break
        r = smp._row(q)
        if not r or r["symbol"] in seen:
            continue
        seen.add(r["symbol"])
        if not listed and (_fund(q) or _traded(q) < config.SET_52W_MIN_VALUE):
            left_out.append(r["symbol"])   # the SET100 has no funds and only stocks that trade
            continue
        rows.append(r)
    if not rows:
        raise RuntimeError("Yahoo's screener returned no SET stocks")
    latest = max(r["day"] for r in rows)
    if listed:
        by_sym = {r["symbol"]: r for r in rows}
        missing = [s for s in listed if s not in by_sym]
        if missing:
            print("[{}] not in Yahoo's screener (ticker only, day unknown): {}".format(WHO, ", ".join(missing)))
        picked = [by_sym.get(s) or {"symbol": s, "yahoo": s + ".BK", "name": s, "name_th": "", "day": latest}
                  for s in listed]
    else:
        picked = rows
        if left_out:
            print("[{}] funds / under {:,.0f} baht traded a day (left out): {}".format(
                WHO, config.SET_52W_MIN_VALUE, ", ".join(left_out)))
    # no trade for a week: suspended (a thinly traded stock may miss a day or two)
    oldest = (date.fromisoformat(latest) - timedelta(days=7)).isoformat()
    stale = [r["symbol"] for r in picked if r["day"] < oldest]
    if stale:
        print("[{}] no trade since {} (left out): {}".format(WHO, oldest, ", ".join(stale)))
    return [r for r in picked if r["day"] >= oldest]


# --- Prices ----------------------------------------------------------------------
def fetch_closes(stocks: List[Dict]) -> Optional[Dict]:
    """The daily closes of `stocks` from Yahoo on a shared date index, as jobs.performance's
    payload plus "stocks" (each one's name, Thai name, market cap); None when Yahoo has none."""
    from . import fetch_data, performance as perf
    closes = {}
    for i, r in enumerate(stocks, 1):
        df = fetch_data.fetch_history(r["yahoo"], "1d", HISTORY)
        s = None if df is None or df.empty or "Close" not in df else pd.to_numeric(df["Close"], errors="coerce").dropna()
        if s is None or s.empty:
            print("  [{}/{}] {} -> no data".format(i, len(stocks), r["yahoo"]))
        else:
            s.index = pd.to_datetime(s.index).normalize()
            closes[r["symbol"]] = s[~s.index.duplicated(keep="last")]
        time.sleep(0.15)   # be polite to Yahoo
    if not closes:
        return None
    print("[{}] daily closes of {} of {} stocks".format(WHO, len(closes), len(stocks)))
    payload = perf.payload_from_frame(pd.DataFrame(closes).sort_index().ffill())
    payload["stocks"] = {r["symbol"]: {k: r.get(k) for k in ("yahoo", "name", "name_th", "market_cap", "day")}
                         for r in stocks if r["symbol"] in closes}
    payload["universe"] = "symbols" if listed_symbols() else "market_cap"
    return payload


def build(session=None, crumb: Optional[str] = None) -> Dict:
    """The SET100's daily closes straight from Yahoo (the screener, then ~100 charts). Raises when
    Yahoo gives none."""
    if not session or not crumb:
        from . import markets
        session, crumb = markets._yahoo_session()
    if not session or not crumb:
        raise RuntimeError("Yahoo gave no session (crumb)")
    stocks = universe(session, crumb)
    print("[{}] {} SET stocks ({})".format(WHO, len(stocks), "SET_52W_SYMBOLS" if listed_symbols()
                                           else "the largest by market cap"))
    payload = fetch_closes(stocks)
    if not payload:
        raise RuntimeError("Yahoo gave no daily closes")
    return payload


# --- Redis -----------------------------------------------------------------------
def store(payload: Dict) -> int:
    """Write the payload to Redis (sharded like the S&P 500 dataset); the bytes written."""
    if not redis_store.is_configured():
        raise redis_store.RedisError("UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN are not set")
    symbols = payload["symbols"]
    chunks = [symbols[i:i + CHUNK_SIZE] for i in range(0, len(symbols), CHUNK_SIZE)]
    size = 0
    for i, group in enumerate(chunks):
        value = {sym: payload["closes"][sym] for sym in group}
        redis_store.set_json(CHUNK_KEY.format(i), value, ex=TTL_SECONDS)
        size += len(json.dumps(value))   # as redis_store sends it
    meta = {k: payload.get(k) for k in ("version", "generated_at", "as_of", "dates", "universe", "stocks")}
    meta.update(symbols=symbols, chunks=len(chunks), chunk_size=CHUNK_SIZE)
    # meta last, so a reader never sees a meta that points at chunks not yet written
    redis_store.set_json(META_KEY, meta, ex=TTL_SECONDS)
    size += len(json.dumps(meta))
    print("[{}] stored {} stocks ({} to {}) in {} chunks, ~{:.0f} KB".format(
        WHO, len(symbols), payload["dates"][0], payload["as_of"], len(chunks), size / 1024))
    return size


def _meta() -> Optional[Dict]:
    meta = redis_store.get_json(META_KEY)
    return meta if meta and meta.get("dates") else None


def _closed(meta: Dict) -> bool:
    """Were the prices read after their latest session was over (not a run during trading)?"""
    try:
        made = datetime.strptime(str(meta.get("generated_at")), "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
        return made >= datetime.combine(date.fromisoformat(meta["as_of"]), smp.SESSION_END, TH_TZ)
    except (ValueError, KeyError, TypeError):
        return False


def load() -> Optional[Dict]:
    """The stored dataset (fetch_closes' payload), read-only; None when Redis isn't set up, has
    none, or its latest session is older than MAX_AGE_DAYS."""
    if not redis_store.is_configured():
        print("[{}] Redis not configured".format(WHO))
        return None
    try:
        meta = _meta()
        if not meta:
            print("[{}] no SET100 prices in Redis".format(WHO))
            return None
        age = (datetime.now(TH_TZ).date() - date.fromisoformat(meta["as_of"])).days
        if age > MAX_AGE_DAYS:
            print("[{}] the SET100 prices in Redis are from {} ({} days old)".format(WHO, meta["as_of"], age))
            return None
        if not _closed(meta):
            print("[{}] the SET100 prices in Redis were read during the {} session".format(WHO, meta["as_of"]))
            return None
        closes = {}
        for i in range(int(meta.get("chunks") or 0)):
            closes.update(redis_store.get_json(CHUNK_KEY.format(i)) or {})
    except (redis_store.RedisError, requests.RequestException, ValueError, KeyError) as exc:
        print("[{}] Redis read failed: {}".format(WHO, exc))
        return None
    missing = [s for s in meta.get("symbols") or [] if s not in closes]
    if not closes or missing:
        print("[{}] the SET100 prices in Redis are incomplete ({} missing)".format(WHO, len(missing)))
        return None
    print("[{}] {} stocks from Redis (as of {}, read {})".format(WHO, len(closes), meta["as_of"],
                                                                 meta.get("generated_at")))
    return dict(meta, closes=closes)


def latest_session(now: Optional[datetime] = None) -> date:
    """The latest weekday whose session is over (16:40 Thai time); holidays aren't known, so a
    holiday costs one extra fetch."""
    now = now or datetime.now(TH_TZ)
    day = now.date() if now.time() >= smp.SESSION_END else now.date() - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true", help="fetch now: any day, even when Redis has the latest session")
    ap.add_argument("--no-store", action="store_true", help="don't write to Redis (local testing)")
    ap.add_argument("--out", metavar="FILE", help="also write the payload to FILE")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    if not args.force and not args.no_store and datetime.now(TH_TZ).weekday() != REFRESH_WEEKDAY:
        print("[{}] the SET100 prices are refreshed on Saturday mornings only; nothing to do "
              "(--force to refresh now)".format(WHO))
        return 0
    if not args.force and not args.no_store and redis_store.is_configured():
        try:
            meta = _meta()
        except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
            print("[{}] Redis read failed ({}); fetching".format(WHO, exc))
            meta = None
        want = latest_session()
        if meta and meta.get("as_of", "") >= want.isoformat() and _closed(meta):
            print("[{}] Redis has the SET100 up to {} already (latest session {}); nothing to do".format(
                WHO, meta["as_of"], want))
            return 0
    try:
        payload = build()
    except (RuntimeError, ValueError, KeyError, requests.RequestException) as exc:
        print("[{}] can't read the SET100 prices: {}".format(WHO, exc))
        return 1
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print("[{}] wrote {}".format(WHO, args.out))
    if args.no_store:
        print("[{}] --no-store: Redis not written".format(WHO))
        return 0
    try:
        store(payload)
    except (redis_store.RedisError, requests.RequestException) as exc:
        print("[{}] store failed: {}".format(WHO, exc))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
