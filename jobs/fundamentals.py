"""Fetch fundamental metrics from Yahoo Finance and compute 5-year averages.

Metrics: P/E, P/BV, Debt/Equity, ROE %, ROA %, revenue, net profit and
free-cash-flow yield, plus the next earnings date. For each we return the
current (trailing) value and a backward N-year average (default 5) computed
from annual financial statements.

Yahoo's quoteSummary / fundamentals-timeseries endpoints require a cookie +
crumb. Everything degrades gracefully to ``None`` if a value can't be fetched,
so the screener never fails because of missing fundamentals.
"""
import math
import time
from datetime import datetime, timezone
from functools import lru_cache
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


@lru_cache(maxsize=8)
def _quote_summary(symbol: str) -> Dict:
    """quoteSummary for a symbol; cached so the dilution check and the
    fundamentals of the same stock share one request."""
    s, crumb = _session_and_crumb()
    modules = "financialData,defaultKeyStatistics,summaryDetail,calendarEvents"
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


# Latest-quarter statement lines for the "current" values (one request, together
# with the annual lines used for the averages).
_QUARTERLY_TYPES = [
    "quarterlyNetIncome", "trailingNetIncome",
    "quarterlyTotalRevenue", "trailingTotalRevenue",
    "quarterlyDilutedEPS", "trailingDilutedEPS",
    "quarterlyStockholdersEquity", "quarterlyTotalAssets", "quarterlyTotalDebt",
    "quarterlyOrdinarySharesNumber", "quarterlyShareIssued",
    "quarterlyFreeCashFlow", "trailingFreeCashFlow",
]


def _timeseries(symbol: str, years: int) -> Dict[str, List[Tuple[str, float]]]:
    """Fetch annual statement series for the last `years`+ years plus the
    latest quarterly / trailing-twelve-month lines."""
    return _fetch_series(symbol, [
        "annualNetIncome",
        "annualTotalRevenue",
        "annualStockholdersEquity",
        "annualTotalAssets",
        "annualTotalDebt",
        "annualDilutedEPS",
        "annualOrdinarySharesNumber",
        "annualShareIssued",
        "annualFreeCashFlow",
    ] + _QUARTERLY_TYPES, years)


# --- stock splits ------------------------------------------------------------
# Yahoo's prices are split-adjusted at once, but its statement series (EPS,
# share counts) keep the pre-split per-share units until the figures are
# restated, usually with the next report. SNDK's 8:1 split on 2026-11-20:
# price 73.61 (post-split) / EPS TTM 125.61 (pre-split) = P/E 0.59 instead of ~5.
_PER_SHARE_KEYS = ("quarterlyDilutedEPS", "trailingDilutedEPS", "annualDilutedEPS")
_SHARE_COUNT_KEYS = ("quarterlyOrdinarySharesNumber", "annualOrdinarySharesNumber",
                     "quarterlyShareIssued", "annualShareIssued")


def pending_split(ts: Dict[str, List[Tuple[str, float]]], ks: Dict) -> Optional[Dict]:
    """{"date", "ratio"} when Yahoo's statement figures are still in pre-split
    units for the latest split, else None.

    Pre-split units = the last share count reported before the split is closer
    to today's share count / ratio than to today's share count (so a split that
    Yahoo has already restated is never applied twice)."""
    factor = str(ks.get("lastSplitFactor") or "")
    when = _raw(ks.get("lastSplitDate"))
    try:
        num, den = (float(x) for x in factor.split(":"))
        ratio = num / den
    except (ValueError, ZeroDivisionError):
        return None
    if not when or ratio <= 0 or abs(math.log(ratio)) < math.log(1.05):
        return None
    date = datetime.fromtimestamp(when, tz=timezone.utc).strftime("%Y-%m-%d")
    now = _raw(ks.get("sharesOutstanding")) or _raw(ks.get("impliedSharesOutstanding"))
    before = sorted((d, v) for key in _SHARE_COUNT_KEYS for d, v in ts.get(key, [])
                    if d < date and v and v > 0)
    if not now or not before:
        return None
    x = math.log(now / before[-1][1])
    if abs(x - math.log(ratio)) >= abs(x):
        return None
    return {"date": date, "ratio": round(ratio, 6)}


def apply_split(ts: Dict[str, List[Tuple[str, float]]], split: Optional[Dict]) -> None:
    """Restate pre-split per-share figures and share counts in today's units."""
    if not split:
        return
    date, r = split["date"], split["ratio"]
    for key in _PER_SHARE_KEYS:
        if key in ts:
            ts[key] = [(d, v / r if d < date else v) for d, v in ts[key]]
    for key in _SHARE_COUNT_KEYS:
        if key in ts:
            ts[key] = [(d, v * r if d < date else v) for d, v in ts[key]]


def next_earnings(qs: Dict, today: Optional[str] = None) -> Dict:
    """{"date", "estimate"} of the next earnings report from quoteSummary
    calendarEvents (estimate = Yahoo's guess, not yet confirmed by the
    company), or {} when none is scheduled on or after today."""
    ev = ((qs.get("calendarEvents") or {}).get("earnings") or {})
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    dates = sorted(datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%d")
                   for t in (_raw(x) for x in ev.get("earningsDate") or []) if t)
    upcoming = [d for d in dates if d >= today]
    if not upcoming:
        return {}
    est = ev.get("isEarningsDateEstimate")
    return {"date": upcoming[0], "estimate": bool(est) if est is not None else None}


def _days_between(a: str, b: str) -> int:
    return abs((datetime.strptime(b, "%Y-%m-%d") - datetime.strptime(a, "%Y-%m-%d")).days)


def _ttm(quarterly: List[Tuple[str, float]], trailing: List[Tuple[str, float]],
         end: str) -> Optional[float]:
    """Trailing-twelve-month value for the quarter ending `end`: Yahoo's
    trailing figure for that exact quarter, else the sum of 4 consecutive
    quarters ending there. None if neither reaches `end` (never a stale TTM)."""
    t = _by_date(trailing).get(end)
    if t is not None:
        return t
    q = sorted(p for p in quarterly if p[0] <= end)[-4:]
    if len(q) == 4 and q[-1][0] == end and _days_between(q[0][0], end) <= 300:
        return sum(v for _, v in q)
    return None


def latest_statement(ts: Dict[str, List[Tuple[str, float]]], ks: Dict) -> Dict:
    """Figures from the most recent quarterly statement.

    `date` is the latest quarter that has both an income statement and a
    balance sheet; every value returned belongs to that quarter (TTM for
    income lines, quarter-end for balance-sheet lines)."""
    inc = {d for d, _ in ts.get("quarterlyNetIncome", [])}
    bal = {d for d, _ in ts.get("quarterlyStockholdersEquity", [])}
    common = sorted(inc & bal)
    if not common:
        return {}
    end = common[-1]
    at = lambda key: _by_date(ts.get(key, [])).get(end)  # noqa: E731
    shares = at("quarterlyOrdinarySharesNumber") or at("quarterlyShareIssued")
    out = {
        "date": end,
        "net_income_ttm": _ttm(ts.get("quarterlyNetIncome", []), ts.get("trailingNetIncome", []), end),
        "revenue_ttm": _ttm(ts.get("quarterlyTotalRevenue", []), ts.get("trailingTotalRevenue", []), end),
        "eps_ttm": _ttm(ts.get("quarterlyDilutedEPS", []), ts.get("trailingDilutedEPS", []), end),
        "fcf_ttm": _ttm(ts.get("quarterlyFreeCashFlow", []), ts.get("trailingFreeCashFlow", []), end),
        "equity": at("quarterlyStockholdersEquity"),
        "assets": at("quarterlyTotalAssets"),
        "debt": at("quarterlyTotalDebt"),
        "shares": shares,
    }
    # Yahoo's statement dates are month-ends; its quoteSummary carries the
    # exact fiscal quarter end (e.g. Apple's 2026-09-26 vs "2026-09-30").
    mrq = _raw(ks.get("mostRecentQuarter"))
    if mrq:
        exact = datetime.fromtimestamp(mrq, tz=timezone.utc).strftime("%Y-%m-%d")
        if _days_between(exact, end) <= 10:
            out["date"] = exact
            # The quarterly EPS series sometimes lags a quarter behind net
            # income; Yahoo's trailingEps is the TTM EPS for this quarter.
            if out["eps_ttm"] is None:
                out["eps_ttm"] = _raw(ks.get("trailingEps"))
    if out["eps_ttm"] is None and out["net_income_ttm"] is not None and shares:
        out["eps_ttm"] = out["net_income_ttm"] / shares
    return out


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
    # A split is not a capital increase: restate older counts in today's units.
    ks = _quote_summary(symbol).get("defaultKeyStatistics", {}) or {}
    apply_split(data, pending_split(data, ks))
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

    ts = _timeseries(symbol, years)
    split = pending_split(ts, ks)
    apply_split(ts, split)

    # --- Current values: latest quarterly statement + latest price ---------
    # Same definitions as the annual averages below (ROE = net income /
    # equity, D/E = total debt / equity, ...), so "current vs average" compares
    # like with like. Yahoo's own ratios use other definitions (ROE on average
    # equity, D/E with a different debt figure -- Apple 0.84 vs 0.71) and are
    # only a fallback when the quarterly statement lacks a line.
    price = None
    try:
        if price_df is not None and not price_df.empty:
            price = float(price_df["Close"].iloc[-1])
    except Exception:  # noqa: BLE001
        price = None
    price = price or _raw(fd.get("currentPrice"))
    st = latest_statement(ts, ks)
    q_eq, q_sh = st.get("equity"), st.get("shares")
    q_ni, q_eps = st.get("net_income_ttm"), st.get("eps_ttm")
    q_debt, q_assets = st.get("debt"), st.get("assets")
    # Free-cash-flow yield = FCF (TTM) / market cap, in %. Negative = burning cash.
    mcap = price * q_sh if (price and q_sh) else _raw(sd.get("marketCap"))
    fcf_cur = st.get("fcf_ttm")
    fcfy_cur = fcf_cur / mcap * 100.0 if (fcf_cur is not None and mcap) else None
    earnings = next_earnings(qs)

    def yahoo_pct(node):           # Yahoo fractions / percents -> %
        v = _raw(node)
        return v * 100.0 if v is not None else None

    negative_equity = (q_eq is not None and q_eq <= 0) or (
        q_eq is None and (_raw(fd.get("debtToEquity")) or 0) < 0)
    pos_eq = q_eq if (q_eq is not None and q_eq > 0) else None

    pe_cur = price / q_eps if (price and q_eps and q_eps > 0) else None
    if pe_cur is None and q_eps is None:
        pe_cur = _raw(sd.get("trailingPE")) or _raw(ks.get("trailingPE"))
    pbv_cur = price / (pos_eq / q_sh) if (price and pos_eq and q_sh) else None
    if pbv_cur is None and q_eq is None:
        pbv_cur = _raw(ks.get("priceToBook"))
    de_cur = q_debt / pos_eq if (q_debt is not None and pos_eq) else None
    if de_cur is None and q_debt is None and not negative_equity:
        de_raw = _raw(fd.get("debtToEquity"))      # Yahoo gives this as a percent
        de_cur = de_raw / 100.0 if de_raw is not None else None
    roe_cur = q_ni / pos_eq * 100.0 if (q_ni is not None and pos_eq) else None
    if roe_cur is None and q_ni is None and not negative_equity:
        roe_cur = yahoo_pct(fd.get("returnOnEquity"))
    roa_cur = q_ni / q_assets * 100.0 if (q_ni is not None and q_assets) else None
    if roa_cur is None and q_ni is None:
        roa_cur = yahoo_pct(fd.get("returnOnAssets"))
    np_cur = q_ni if q_ni is not None else _raw(fd.get("netIncomeToCommon"))
    rev_cur = st.get("revenue_ttm")
    if rev_cur is None:
        rev_cur = _raw(fd.get("totalRevenue"))
    statement_date = st.get("date")
    if statement_date is None and _raw(ks.get("mostRecentQuarter")):
        statement_date = datetime.fromtimestamp(
            _raw(ks.get("mostRecentQuarter")), tz=timezone.utc).strftime("%Y-%m-%d")

    # --- Historical annual series -> N-year averages ----------------------
    ni = _by_date(ts.get("annualNetIncome", []))
    rev = _by_date(ts.get("annualTotalRevenue", []))
    eq = _by_date(ts.get("annualStockholdersEquity", []))
    ta = _by_date(ts.get("annualTotalAssets", []))
    td = _by_date(ts.get("annualTotalDebt", []))
    eps = _by_date(ts.get("annualDilutedEPS", []))
    fcf = _by_date(ts.get("annualFreeCashFlow", []))
    # Shares outstanding per fiscal year -> book value per share for P/BV.
    shares = _by_date(ts.get("annualOrdinarySharesNumber", []))
    if not shares:
        shares = _by_date(ts.get("annualShareIssued", []))

    dates = sorted(ni.keys())[-years:] if ni else []

    roe_hist, roa_hist, de_hist, np_hist, pe_hist, rev_hist = [], [], [], [], [], []
    pbv_hist, fcfy_hist = [], []
    for d in dates:
        n = ni.get(d)
        r = rev.get(d)
        e = eq.get(d)
        a = ta.get(d)
        debt = td.get(d)
        ep = eps.get(d)
        sh = shares.get(d)
        # ROE and D/E are meaningless with zero/negative equity (buyback-heavy
        # names like DELL, HPQ, BKNG: a profit / negative equity shows as a
        # large negative ROE), and P/E is meaningless with a loss -- those
        # years are left out of the averages rather than dragging them negative.
        if n is not None:
            np_hist.append(n)
            if e and e > 0:
                roe_hist.append(n / e * 100.0)
            if a and a > 0:
                roa_hist.append(n / a * 100.0)
        if r is not None:
            rev_hist.append(r)
        if debt is not None and e and e > 0:
            de_hist.append(debt / e)
        price = _price_on(price_df, d)
        if ep and ep > 0 and price:
            pe_hist.append(price / ep)
        if price and sh and fcf.get(d) is not None:
            fcfy_hist.append(fcf[d] / (price * sh) * 100.0)
        if price and e and sh:
            bvps = e / sh
            if bvps > 0:
                pbv_hist.append(price / bvps)

    if negative_equity:
        de_cur = roe_cur = pbv_cur = None
    if pe_cur is not None and pe_cur <= 0:
        pe_cur = None

    def pack(cur, avg):
        return {
            "current": round(cur, 4) if isinstance(cur, (int, float)) else None,
            "avg5": round(avg, 4) if isinstance(avg, (int, float)) else None,
        }

    de_pack, roe_pack = pack(de_cur, _mean(de_hist)), pack(roe_cur, _mean(roe_hist))
    pbv_pack = pack(pbv_cur, _mean(pbv_hist))
    if negative_equity:
        # Shown as "neg. equity" in the email / website instead of a number
        # (book value per share is negative, so P/BV has no meaning either).
        de_pack["note"] = roe_pack["note"] = pbv_pack["note"] = "neg. equity"
    return {
        "pe": pack(pe_cur, _mean(pe_hist)),
        "pbv": pbv_pack,
        "de": de_pack,
        "roe": roe_pack,
        "roa": pack(roa_cur, _mean(roa_hist)),
        "revenue": pack(rev_cur, _mean(rev_hist)),
        "net_profit": pack(np_cur, _mean(np_hist)),
        "fcf_yield": pack(fcfy_cur, _mean(fcfy_hist)),
        # Next quarterly report: big drawdown stocks often gap on the day.
        "next_earnings": earnings.get("date"),
        "earnings_estimate": earnings.get("estimate"),
        # Yahoo's free annual series usually holds 4 fiscal years, so the
        # "5y" average is in practice the last 4 annual reports.
        "years": len(dates),
        "negative_equity": bool(negative_equity),
        # Quarter end of the statement the current values come from (the
        # report itself is published ~4-8 weeks later), and the fiscal years
        # behind the average.
        "statement_date": statement_date,
        "avg_period": "{}..{}".format(dates[0], dates[-1]) if dates else None,
        # Set while Yahoo's per-share figures predate the latest split; the
        # website's chart applies the same restatement to its EPS / book value.
        "split": split,
    }


if __name__ == "__main__":
    import sys
    for sym in sys.argv[1:] or ["AAPL"]:
        print(sym, fetch_fundamentals(sym))
        time.sleep(0.3)

