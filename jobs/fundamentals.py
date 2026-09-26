"""Fetch fundamental metrics from Yahoo Finance and compute 5-year averages.

Metrics: P/E, Debt/Equity, ROE %, ROA %, Net Profit. For each we return the
current (trailing) value and a backward N-year average (default 5) computed
from annual financial statements.

Yahoo's quoteSummary / fundamentals-timeseries endpoints require a cookie +
crumb. Everything degrades gracefully to ``None`` if a value can't be fetched,
so the screener never fails because of missing fundamentals.
"""
import time
from datetime import datetime, timezone
from typing import Optional, Dict, List, Tuple

import requests
import urllib3

try:
    import pandas as pd
except ImportError:  # pragma: no cover
    pd = None

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; StockScreener/1.0)"}

_SESSION = None
_CRUMB = None
# Verify TLS by default; auto-fall back to unverified if a corporate MITM proxy
# presents a self-signed certificate (common on locked-down networks).
_VERIFY = True


def _get(session: requests.Session, url: str, **kwargs):
    """GET with automatic fallback to unverified TLS behind MITM proxies."""
    global _VERIFY
    timeout = kwargs.pop("timeout", 20)
    try:
        return session.get(url, timeout=timeout, verify=_VERIFY, **kwargs)
    except requests.exceptions.SSLError:
        _VERIFY = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        return session.get(url, timeout=timeout, verify=False, **kwargs)


def _session_and_crumb() -> Tuple[requests.Session, str]:
    """Create (once) an authenticated Yahoo session with a crumb."""
    global _SESSION, _CRUMB
    if _SESSION is not None and _CRUMB is not None:
        return _SESSION, _CRUMB
    s = requests.Session()
    s.headers.update(HEADERS)
    # Prime cookies.
    for url in ("https://fc.yahoo.com", "https://finance.yahoo.com/quote/AAPL"):
        try:
            _get(s, url)
        except Exception:  # noqa: BLE001
            pass
    crumb = ""
    try:
        r = _get(s, "https://query1.finance.yahoo.com/v1/test/getcrumb")
        if r.status_code == 200 and r.text and "<" not in r.text:
            crumb = r.text.strip()
    except Exception:  # noqa: BLE001
        pass
    _SESSION, _CRUMB = s, crumb
    return s, crumb


def _raw(node) -> Optional[float]:
    """Extract the numeric 'raw' value from a Yahoo {raw, fmt} node."""
    if isinstance(node, dict):
        v = node.get("raw")
        return float(v) if isinstance(v, (int, float)) else None
    if isinstance(node, (int, float)):
        return float(node)
    return None


def _quote_summary(symbol: str) -> Dict:
    s, crumb = _session_and_crumb()
    modules = "financialData,defaultKeyStatistics,summaryDetail"
    for host in ("query1", "query2"):
        url = "https://{}.finance.yahoo.com/v10/finance/quoteSummary/{}".format(
            host, symbol)
        try:
            r = _get(s, url, params={"modules": modules, "crumb": crumb})
            if r.status_code == 200:
                res = (r.json().get("quoteSummary", {}) or {}).get("result")
                if res:
                    return res[0]
        except Exception:  # noqa: BLE001
            pass
    return {}


def _fetch_series(symbol: str, types: List[str], years: int
                  ) -> Dict[str, List[Tuple[str, float]]]:
    """Fetch arbitrary annual/quarterly fundamentals-timeseries types."""
    s, crumb = _session_and_crumb()
    now = int(datetime.now(timezone.utc).timestamp())
    p1 = now - int((years + 3) * 365.25 * 24 * 3600)
    base = ("https://query1.finance.yahoo.com/ws/fundamentals-timeseries/"
            "v1/finance/timeseries/{}".format(symbol))
    params = {
        "type": ",".join(types),
        "period1": p1,
        "period2": now,
        "merge": "false",
        "crumb": crumb,
    }
    out: Dict[str, List[Tuple[str, float]]] = {}
    try:
        r = _get(s, base, params=params, timeout=25)
        if r.status_code != 200:
            return out
        for item in (r.json().get("timeseries", {}) or {}).get("result", []):
            t = (item.get("meta", {}) or {}).get("type", [None])
            t = t[0] if t else None
            arr = item.get(t) if t else None
            if not arr:
                continue
            series = []
            for e in arr:
                if not e:
                    continue
                d = e.get("asOfDate")
                v = _raw(e.get("reportedValue"))
                if d is not None and v is not None:
                    series.append((d, v))
            if series:
                out[t] = series
    except Exception:  # noqa: BLE001
        pass
    return out


def _timeseries(symbol: str, years: int) -> Dict[str, List[Tuple[str, float]]]:
    """Fetch annual financial-statement series for the last `years`+ years."""
    return _fetch_series(symbol, [
        "annualNetIncome",
        "annualTotalRevenue",
        "annualStockholdersEquity",
        "annualTotalAssets",
        "annualTotalDebt",
        "annualDilutedEPS",
        "annualOrdinarySharesNumber",
        "annualShareIssued",
    ], years)


def fetch_shares_series(symbol: str, years: int = 10) -> List[Tuple[str, float]]:
    """Return shares-outstanding history as a sorted [(date, shares)] list.

    Prefers quarterly granularity; falls back to annual. Used to detect
    dilution / capital-increase events.
    """
    data = _fetch_series(symbol, [
        "quarterlyOrdinarySharesNumber",
        "annualOrdinarySharesNumber",
        "quarterlyShareIssued",
        "annualShareIssued",
    ], years)
    for key in ("quarterlyOrdinarySharesNumber", "annualOrdinarySharesNumber",
                "quarterlyShareIssued", "annualShareIssued"):
        if data.get(key):
            return sorted(data[key], key=lambda p: p[0])
    return []


def latest_dilution_date(series: List[Tuple[str, float]],
                         threshold_pct: float) -> Optional[str]:
    """Most recent date where shares outstanding jumped >= threshold_pct vs
    the prior reading (a capital increase / dilution)."""
    last = None
    for i in range(1, len(series)):
        _, prev = series[i - 1]
        d, cur = series[i]
        if prev and cur and prev > 0:
            change = (cur - prev) / prev * 100.0
            if change >= threshold_pct:
                last = d
    return last


def _mean(xs: List[Optional[float]]) -> Optional[float]:
    vals = [x for x in xs if x is not None]
    return sum(vals) / len(vals) if vals else None


def _by_date(series: List[Tuple[str, float]]) -> Dict[str, float]:
    return {d: v for d, v in series} if series else {}


def _price_on(price_df, date_str: str) -> Optional[float]:
    """Closing price at or just before a fiscal date, from cached weekly data."""
    if price_df is None or pd is None or price_df.empty:
        return None
    try:
        ts = pd.Timestamp(date_str)
        sub = price_df.loc[:ts]
        if sub.empty:
            return None
        return float(sub["Close"].iloc[-1])
    except Exception:  # noqa: BLE001
        return None


def fetch_fundamentals(symbol: str, price_df=None, years: int = 5) -> Dict:
    """Return current + N-year-average fundamentals for a symbol."""
    qs = _quote_summary(symbol)
    fd = qs.get("financialData", {}) or {}
    sd = qs.get("summaryDetail", {}) or {}
    ks = qs.get("defaultKeyStatistics", {}) or {}

    # --- Current (trailing) values ----------------------------------------
    pe_cur = _raw(sd.get("trailingPE")) or _raw(ks.get("trailingPE"))
    pbv_cur = _raw(ks.get("priceToBook")) or _raw(sd.get("priceToBook"))
    de_raw = _raw(fd.get("debtToEquity"))          # Yahoo gives this as a percent
    de_cur = de_raw / 100.0 if de_raw is not None else None
    roe_cur = _raw(fd.get("returnOnEquity"))       # fraction
    roe_cur = roe_cur * 100.0 if roe_cur is not None else None
    roa_cur = _raw(fd.get("returnOnAssets"))       # fraction
    roa_cur = roa_cur * 100.0 if roa_cur is not None else None
    np_cur = _raw(fd.get("netIncomeToCommon"))     # absolute $
    rev_cur = _raw(fd.get("totalRevenue"))         # absolute $

    # --- Historical annual series -> N-year averages ----------------------
    ts = _timeseries(symbol, years)
    ni = _by_date(ts.get("annualNetIncome", []))
    rev = _by_date(ts.get("annualTotalRevenue", []))
    eq = _by_date(ts.get("annualStockholdersEquity", []))
    ta = _by_date(ts.get("annualTotalAssets", []))
    td = _by_date(ts.get("annualTotalDebt", []))
    eps = _by_date(ts.get("annualDilutedEPS", []))
    # Shares outstanding per fiscal year -> book value per share for P/BV.
    shares = _by_date(ts.get("annualOrdinarySharesNumber", []))
    if not shares:
        shares = _by_date(ts.get("annualShareIssued", []))

    dates = sorted(ni.keys())[-years:] if ni else []

    roe_hist, roa_hist, de_hist, np_hist, pe_hist, rev_hist = [], [], [], [], [], []
    pbv_hist = []
    for d in dates:
        n = ni.get(d)
        r = rev.get(d)
        e = eq.get(d)
        a = ta.get(d)
        debt = td.get(d)
        ep = eps.get(d)
        sh = shares.get(d)
        if n is not None:
            np_hist.append(n)
            if e:
                roe_hist.append(n / e * 100.0)
            if a:
                roa_hist.append(n / a * 100.0)
        if r is not None:
            rev_hist.append(r)
        if debt is not None and e:
            de_hist.append(debt / e)
        price = _price_on(price_df, d)
        if ep and price:
            pe_hist.append(price / ep)
        if price and e and sh:
            bvps = e / sh
            if bvps > 0:
                pbv_hist.append(price / bvps)

    # Fall back to the most recent annual figure when a trailing value is absent.
    recent = dates[-1] if dates else None
    if np_cur is None and recent is not None:
        np_cur = ni.get(recent)
    if rev_cur is None and recent is not None:
        rev_cur = rev.get(recent)
    if de_cur is None and de_hist:
        de_cur = de_hist[-1]
    if roe_cur is None and roe_hist:
        roe_cur = roe_hist[-1]
    if roa_cur is None and roa_hist:
        roa_cur = roa_hist[-1]
    # Yahoo omits priceToBook for some symbols: derive it from the latest
    # reported equity / shares outstanding and the most recent close.
    if pbv_cur is None and recent is not None:
        last_price = None
        try:
            if price_df is not None and not price_df.empty:
                last_price = float(price_df["Close"].iloc[-1])
        except Exception:  # noqa: BLE001
            last_price = None
        e = eq.get(recent)
        sh = shares.get(recent)
        if last_price and e and sh:
            bvps = e / sh
            if bvps > 0:
                pbv_cur = last_price / bvps
    if pbv_cur is None and pbv_hist:
        pbv_cur = pbv_hist[-1]

    def pack(cur, avg):
        return {
            "current": round(cur, 4) if isinstance(cur, (int, float)) else None,
            "avg5": round(avg, 4) if isinstance(avg, (int, float)) else None,
        }

    return {
        "pe": pack(pe_cur, _mean(pe_hist)),
        "pbv": pack(pbv_cur, _mean(pbv_hist)),
        "de": pack(de_cur, _mean(de_hist)),
        "roe": pack(roe_cur, _mean(roe_hist)),
        "roa": pack(roa_cur, _mean(roa_hist)),
        "revenue": pack(rev_cur, _mean(rev_hist)),
        "net_profit": pack(np_cur, _mean(np_hist)),
        "years": len(dates),
    }


if __name__ == "__main__":
    import sys
    for sym in sys.argv[1:] or ["AAPL"]:
        print(sym, fetch_fundamentals(sym))
        time.sleep(0.3)

