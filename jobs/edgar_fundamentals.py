"""Point-in-time annual fundamentals from SEC EDGAR -- for backtests only.

Yahoo keeps only ~5 years of annual statements, so the screener's
"current vs 5-year average" fundamentals can't be rebuilt for past dates
from it. SEC EDGAR's XBRL "frames" API has every US filer's reported annual
figures since ~2009; one request returns one concept, for one calendar-aligned
year, for all companies.

A fiscal year's figures are treated as public AVAILABILITY_LAG_DAYS after the
period ends (10-K deadlines are 60-90 days), so a backtest never uses numbers
before they were published. On each date the "current" value is the latest
published fiscal year and "avg5" is the mean of the last 5 published years
(at least 3), mirroring jobs/fundamentals.py. P/E and P/BV use that day's
close, so they move with the price exactly like the live screener's.

D/E is approximated as total liabilities / equity ((assets - equity) / equity):
debt tags vary too much between filers to rebuild "total debt" reliably, and
only the direction versus the stock's own average matters here.

Downloads are cached under jobs/.cache/edgar/. SEC asks automated clients to
identify themselves; set SEC_USER_AGENT (e.g. "Your Name you@example.com") to
use your own contact instead of the generic default.
"""
import json
import os
import time
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from . import config
from . import fetch_data

CACHE = config.CACHE_DIR / "edgar"
FRAMES_URL = "https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/{unit}/{period}.json"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
HEADERS = {
    "User-Agent": os.environ.get("SEC_USER_AGENT") or "StockScreenerBacktest research-script",
    "Accept-Encoding": "gzip, deflate",
}
FIRST_YEAR = 2008
AVAILABILITY_LAG_DAYS = 90
STALE_DAYS = 550          # drop a company's figures if nothing new was published for this long
MIN_YEARS_FOR_AVG = 3

# metric -> candidate (tag, unit) pairs. Durations use CY{year}; instants CY{year}Q4I.
DURATION = {
    "revenue": [("Revenues", "USD"),
                ("RevenueFromContractWithCustomerExcludingAssessedTax", "USD"),
                ("SalesRevenueNet", "USD"),
                ("RevenueFromContractWithCustomerIncludingAssessedTax", "USD")],
    "net_income": [("NetIncomeLoss", "USD")],
    "eps": [("EarningsPerShareDiluted", "USD-per-shares"),
            ("EarningsPerShareBasic", "USD-per-shares")],
    "shares": [("WeightedAverageNumberOfDilutedSharesOutstanding", "shares")],
}
INSTANT = {
    "equity": [("StockholdersEquity", "USD"),
               ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "USD")],
    "assets": [("Assets", "USD")],
}


def _norm(sym: str) -> str:
    return sym.upper().replace(".", "-")


def _fetch_json(url: str) -> Optional[dict]:
    for attempt in range(3):
        resp = fetch_data._get(url, headers=HEADERS, timeout=60)
        if resp.status_code == 404:
            return None
        if resp.ok:
            return resp.json()
        time.sleep(2 + attempt * 3)   # 429 / 5xx: back off
    resp.raise_for_status()
    return None


def _frame(tag: str, unit: str, period: str) -> List[list]:
    """[[cik, end, val], ...] for one concept/period, cached on disk."""
    path = CACHE / "{}_{}_{}.json".format(tag, unit, period)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    data = _fetch_json(FRAMES_URL.format(tag=tag, unit=unit, period=period))
    rows = [[d["cik"], d["end"], d["val"]] for d in (data or {}).get("data", [])]
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows), encoding="utf-8")
    time.sleep(0.15)   # SEC fair-access limit is 10 requests/second
    return rows


# Tickers whose current CIK has no filing history (corporate re-organisations):
# also read the predecessor's filings.
PREDECESSOR_CIKS = {
    "XOM": [34088],   # Exxon Mobil Corp -> ExxonMobil Holdings Corp (2026)
}


def _cik_map() -> Dict[int, List[str]]:
    """CIK -> every ticker it trades under (share classes like GOOG/GOOGL share one CIK)."""
    path = CACHE / "company_tickers.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        data = _fetch_json(TICKERS_URL) or {}
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    out: Dict[int, List[str]] = {}
    for row in data.values():
        out.setdefault(int(row["cik_str"]), []).append(_norm(row["ticker"]))
    for ticker, ciks in PREDECESSOR_CIKS.items():
        for cik in ciks:
            out.setdefault(cik, []).append(ticker)
    return out


def annual_table(symbols: List[str]) -> pd.DataFrame:
    """One row per (symbol, fiscal year) with the raw figures.

    Income-statement figures come from the calendar-aligned annual frames.
    Balance-sheet figures (equity, assets) are taken at the company's own
    fiscal year-end, picked from the four quarterly instant frames, so a June
    or September fiscal year isn't matched with a December balance sheet.
    """
    wanted = {_norm(s): s for s in symbols}
    cik_to_syms = {cik: [wanted[t] for t in tickers if t in wanted]
                   for cik, tickers in _cik_map().items()}
    years = range(FIRST_YEAR, datetime.utcnow().year + 1)
    records: Dict[tuple, dict] = {}

    for metric, specs in DURATION.items():
        for year in years:
            for rank, (tag, unit) in enumerate(specs):
                for cik, end, val in _frame(tag, unit, "CY{}".format(year)):
                    for sym in cik_to_syms.get(cik, ()):
                        rec = records.setdefault((sym, year), {"symbol": sym, "year": year})
                        key = metric + "_rank"
                        if metric == "revenue":     # several total-revenue tags: keep the largest
                            if val > rec.get("revenue", -np.inf):
                                rec["revenue"] = val
                        elif rank < rec.get(key, 99):   # otherwise: first tag in priority order
                            rec[metric], rec[key] = val, rank
                        rec["fy_end"] = max(rec.get("fy_end", ""), end)

    # Balance sheet at each fiscal year-end: nearest quarter-end instant within 45 days.
    for metric, specs in INSTANT.items():
        cands: Dict[str, List[tuple]] = {}
        for year in years:
            for q in (1, 2, 3, 4):
                for rank, (tag, unit) in enumerate(specs):
                    for cik, end, val in _frame(tag, unit, "CY{}Q{}I".format(year, q)):
                        for sym in cik_to_syms.get(cik, ()):
                            cands.setdefault(sym, []).append((pd.Timestamp(end), rank, val))
        for (sym, _year), rec in records.items():
            if "fy_end" not in rec or sym not in cands:
                continue
            fy = pd.Timestamp(rec["fy_end"])
            best = min(((abs((e - fy).days), r, v) for e, r, v in cands[sym]
                        if abs((e - fy).days) <= 45), default=None)
            if best is not None:
                rec[metric] = best[2]

    df = pd.DataFrame(records.values())
    if df.empty:
        return df
    df = df.drop(columns=[c for c in df.columns if c.endswith("_rank")])
    df = _drop_bad_revenue(df.sort_values(["symbol", "year"]))
    df = df.dropna(subset=["fy_end"])
    df["fy_end"] = pd.to_datetime(df["fy_end"])
    df["avail"] = df["fy_end"] + pd.Timedelta(days=AVAILABILITY_LAG_DAYS)
    return df.sort_values(["symbol", "year"]).reset_index(drop=True)


def _drop_bad_revenue(df: pd.DataFrame) -> pd.DataFrame:
    """Blank out revenue figures that can't be a company's real total revenue.

    Some filers tag a partial figure (a segment, one line of income) with the
    total-revenue concept in a given year, e.g. FIX 2025 shows 1.8B against 7.0B
    the year before. Caught here: non-positive revenue, net income larger than
    revenue, and revenue falling by more than 60% in a year in which net income
    was positive and rose. A genuine collapse (cruise lines and airlines in 2020)
    comes with a loss, so it is kept.
    """
    rev, ni = df["revenue"], df["net_income"]
    rev_prev = df.groupby("symbol")["revenue"].shift(1)
    ni_prev = df.groupby("symbol")["net_income"].shift(1)
    bad = ((rev <= 0)
           | ((ni > 0) & (rev > 0) & (ni > rev))
           | ((rev < 0.4 * rev_prev) & (rev_prev > 0) & (ni > 0) & (ni >= ni_prev)))
    return df.assign(revenue=rev.where(~bad))


def _price_at(close: pd.DataFrame, sym: str, dates: pd.Series) -> np.ndarray:
    if sym not in close:
        return np.full(len(dates), np.nan)
    s = close[sym].dropna()
    if s.empty:
        return np.full(len(dates), np.nan)
    idx = s.index.searchsorted(dates.values, side="right") - 1
    out = np.where(idx >= 0, s.to_numpy()[np.clip(idx, 0, None)], np.nan)
    return out


def point_in_time(close: pd.DataFrame, table: Optional[pd.DataFrame] = None
                  ) -> Dict[str, Dict[str, pd.DataFrame]]:
    """Daily wide panels {"cur": {metric: df}, "avg": {metric: df}} aligned to `close`.

    Metric keys match the screener's fundamentals dict: pe, pbv, de, roe, roa,
    revenue, net_profit.
    """
    if table is None:
        table = annual_table(list(close.columns))
    t = table.copy()
    eq = t["equity"].where(t["equity"] > 0)
    t["net_profit"] = t["net_income"]
    t["roe"] = t["net_income"] / eq * 100.0
    t["roa"] = t["net_income"] / t["assets"].where(t["assets"] > 0) * 100.0
    t["de"] = (t["assets"] - t["equity"]) / eq
    t["bvps"] = eq / t["shares"].where(t["shares"] > 0)
    t["eps_pos"] = t["eps"].where(t["eps"] > 0)
    t["bvps_pos"] = t["bvps"].where(t["bvps"] > 0)
    t["fy_price"] = np.nan
    for sym, g in t.groupby("symbol"):
        t.loc[g.index, "fy_price"] = _price_at(close, sym, g["fy_end"])
    t["pe_fy"] = t["fy_price"] / t["eps_pos"]
    t["pbv_fy"] = t["fy_price"] / t["bvps_pos"]

    avg_src = {"pe": "pe_fy", "pbv": "pbv_fy", "de": "de", "roe": "roe", "roa": "roa",
               "revenue": "revenue", "net_profit": "net_profit"}
    for m, col in avg_src.items():
        t["avg_" + m] = (t.groupby("symbol")[col]
                         .transform(lambda s: s.rolling(5, min_periods=MIN_YEARS_FOR_AVG).mean()))

    missing = -1.2345e30   # "published, but n/a" -- must not be forward-filled over

    def panel(col: str) -> pd.DataFrame:
        src = t[["avail", "symbol"]].assign(v=t[col].fillna(missing))
        wide = (src.drop_duplicates(["avail", "symbol"], keep="last")
                .pivot(index="avail", columns="symbol", values="v"))
        wide = wide.reindex(wide.index.union(close.index)).ffill().reindex(close.index)
        wide = wide.reindex(columns=close.columns).where(lambda w: w != missing)
        return wide.astype("float32")

    # Mask out figures that have gone stale (company stopped filing under this CIK).
    t["avail_num"] = t["avail"].values.astype("datetime64[D]").astype("int64").astype(float)
    last_avail = panel("avail_num")
    today_num = close.index.values.astype("datetime64[D]").astype("int64").astype(float)
    fresh = (today_num[:, None] - last_avail.to_numpy()) <= STALE_DAYS

    out = {"cur": {}, "avg": {}}
    for m in avg_src:
        out["avg"][m] = panel("avg_" + m).where(fresh)
    for m in ("de", "roe", "roa", "revenue", "net_profit"):
        out["cur"][m] = panel(m).where(fresh)
    out["cur"]["pe"] = (close / panel("eps_pos")).astype("float32").where(fresh)
    out["cur"]["pbv"] = (close / panel("bvps_pos")).astype("float32").where(fresh)
    return out
