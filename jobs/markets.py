"""Market index overview -> data/markets.json (+ two small history files).

One row per index: latest close, the day's change in points (d1_change), %
change (1D / 1W / 1M / YTD / 1Y), distance from its all-time and 52-week
highs, RSI(14), distance from EMA200, the CDC Action Zone colour, and a
valuation snapshot (P/E, P/BV, dividend yield).
Rows with group="macro" (USD/THB, US 10Y yield, dollar index, VIX, Brent,
gold, copper, bitcoin) get the same price/trend stats but no valuation.
Two macro rows are calculated rather than quoted, so they have no chart:
the US yield curve (10Y minus 3-month yield, changes in bp) and S&P 500
breadth (% of stocks above their 200-day average, from data/breadth.json
written by jobs.performance; changes in percentage points). The website's Markets tab lists these rows; clicking one opens the normal
chart (candles, EMA, MACD, RSI, VPVR, CDC) for the index.

Data gaps on Yahoo, and what is used instead:
  Thailand  SET (^SET.BK) has no daily history and its monthly series stops in
            April 2023. The row uses Yahoo's live SET quote (level, 1D, 52-week
            high/low, 1Y, 200-day average) and each run saves that day's SET
            bar to data/markets_daily.json, so 1W / 1M / YTD / RSI / EMA200 /
            CDC fill in as that history builds up. The chart shows the
            ThaiDEX SET50 ETF (TDEX.BK) meanwhile.
  Vietnam   no VN-Index history at all -> VFMVN30 ETF (E1VFVN30.VN, VND).

Valuation: Yahoo has no P/E for indices, so it comes from an ETF that holds
the same market (a local one tracking the same index where Yahoo has data,
otherwise a US-listed ETF). Only today's value is available, so each run
appends it to data/markets_valuation.json; the chart's P/E and P/BV panes
draw that history, which therefore starts on the first run.

Usage:
    python -m jobs.markets          # writes data/markets*.json (no Redis)
"""
import json
import time
from typing import Dict, List, Optional, Tuple

import pandas as pd
import requests
import urllib3

from . import config
from . import fetch_data
from . import indicators
from .performance import _pct, _reference_indexes

# symbol: the index the row describes (stats come from its daily history).
# chart_symbol: what the chart opens when it differs from `symbol` (chart_note says why).
# quote_only: no usable history on Yahoo -> live quote + our saved daily bars.
# quote_fill: Yahoo's daily history of Asian indices sometimes still ends a session
#   early when the 05:00 run reads it -> the live quote's close fills in that session.
# valuation: ETFs tried in order for P/E, P/BV and dividend yield.
MARKETS: List[Dict] = [
    {"key": "th", "country": "Thailand", "name": "SET Index",
     "symbol": "^SET.BK", "chart_symbol": "TDEX.BK", "quote_only": True,
     "chart_note": "ThaiDEX SET50 ETF; Yahoo has no daily SET history",
     "currency": "THB", "valuation": ["TDEX.BK", "THD"]},
    {"key": "jp", "country": "Japan", "name": "Nikkei 225",
     "symbol": "^N225", "quote_fill": True, "currency": "JPY", "valuation": ["1321.T", "EWJ"]},
    {"key": "kr", "country": "Korea", "name": "KOSPI",
     "symbol": "^KS11", "quote_fill": True, "currency": "KRW", "valuation": ["EWY"]},
    {"key": "tw", "country": "Taiwan", "name": "TAIEX",
     "symbol": "^TWII", "quote_fill": True, "currency": "TWD", "valuation": ["0050.TW", "EWT"]},
    {"key": "in", "country": "India", "name": "SENSEX",
     "symbol": "^BSESN", "quote_fill": True, "currency": "INR", "valuation": ["INDA"]},
    {"key": "vn", "country": "Vietnam", "name": "VN30 (VFMVN30 ETF)",
     "symbol": "E1VFVN30.VN", "quote_fill": True, "currency": "VND", "proxy": True,
     "valuation": ["E1VFVN30.VN", "VNM"]},
    {"key": "id", "country": "Indonesia", "name": "IDX Composite",
     "symbol": "^JKSE", "quote_fill": True, "currency": "IDR", "valuation": ["EIDO"]},
    {"key": "my", "country": "Malaysia", "name": "FTSE Bursa Malaysia KLCI",
     "symbol": "^KLSE", "quote_fill": True, "currency": "MYR", "valuation": ["EWM"]},
    {"key": "sg", "country": "Singapore", "name": "Straits Times Index",
     "symbol": "^STI", "quote_fill": True, "currency": "SGD", "valuation": ["ES3.SI", "EWS"]},
    {"key": "cn", "country": "China", "name": "SSE Composite (Shanghai)",
     "symbol": "000001.SS", "quote_fill": True, "currency": "CNY", "valuation": ["ASHR", "MCHI"]},
    # No ETF on Yahoo tracks the SZSE Component with holdings data: ChiNext
    # (CNXT, all Shenzhen-listed growth stocks) is the closest, CSI 500 next.
    {"key": "sz", "country": "China", "name": "SZSE Component (Shenzhen)",
     "symbol": "399001.SZ", "quote_fill": True, "currency": "CNY", "valuation": ["CNXT", "ASHS"]},
    {"key": "hk", "country": "Hong Kong", "name": "Hang Seng",
     "symbol": "^HSI", "quote_fill": True, "currency": "HKD", "valuation": ["2800.HK", "EWH"]},
    {"key": "eu", "country": "Europe", "name": "Euro Stoxx 50",
     "symbol": "^STOXX50E", "currency": "EUR", "valuation": ["FEZ"]},
    {"key": "us", "country": "US", "name": "S&P 500",
     "symbol": "^GSPC", "currency": "USD", "valuation": ["SPY"]},
    {"key": "dji", "country": "US", "name": "Dow Jones",
     "symbol": "^DJI", "currency": "USD", "valuation": ["DIA"]},
    {"key": "ndx", "country": "US", "name": "Nasdaq 100",
     "symbol": "^NDX", "currency": "USD", "valuation": ["QQQ"]},
    # Macro drivers of Asian / Thai stocks: same price and trend stats, no
    # valuation. hint = what a rise usually means for stocks.
    {"key": "usdthb", "group": "macro", "country": "FX", "name": "USD/THB",
     "symbol": "THB=X", "currency": "THB",
     "hint": "Weaker baht; foreigners usually selling Thai stocks"},
    {"key": "us10y", "group": "macro", "country": "Rates", "name": "US 10Y yield",
     "symbol": "^TNX", "currency": "%", "change_unit": "bp",
     "hint": "Tighter money; pressure on growth stocks and emerging markets"},
    {"key": "dxy", "group": "macro", "country": "FX", "name": "US Dollar Index",
     "symbol": "DX-Y.NYB", "currency": "index",
     "hint": "Strong dollar; usually a headwind for Asian markets"},
    {"key": "vix", "group": "macro", "country": "Volatility", "name": "VIX",
     "symbol": "^VIX", "currency": "index",
     "hint": "More fear; above ~25 is selloff territory"},
    {"key": "brent", "group": "macro", "country": "Commodity", "name": "Brent crude",
     "symbol": "BZ=F", "currency": "USD",
     "hint": "Helps energy stocks (PTT), adds to inflation"},
    {"key": "gold", "group": "macro", "country": "Commodity", "name": "Gold",
     "symbol": "GC=F", "currency": "USD",
     "hint": "Demand for safety, or a weaker dollar"},
    {"key": "silver", "group": "macro", "country": "Commodity", "name": "Silver",
     "symbol": "SI=F", "currency": "USD",
     "hint": "Like gold (safety, weaker dollar) plus factory demand (solar, electronics); swings harder"},
    {"key": "copper", "group": "macro", "country": "Commodity", "name": "Copper",
     "symbol": "HG=F", "currency": "USD",
     "hint": "Stronger factory demand (China, Asia); good for cyclical stocks"},
    {"key": "curve", "group": "macro", "country": "Rates", "name": "US yield curve (10Y-3M)",
     "symbol": "^TNX-^IRX", "spread": ["^TNX", "^IRX"], "currency": "%", "change_unit": "bp",
     "hint": "Healthier outlook; below 0 (inverted) has come before most US recessions"},
    {"key": "breadth", "group": "macro", "country": "Breadth",
     "name": "S&P 500 above 200-day avg", "symbol": "breadth", "breadth": True,
     "currency": "%", "change_unit": "pt",
     "hint": "More stocks in uptrends; below ~20% = washed out (often near lows), above ~80% = stretched"},
    {"key": "btc", "group": "macro", "country": "Crypto", "name": "Bitcoin",
     "symbol": "BTC-USD", "currency": "USD",
     "hint": "Risk appetite; tends to move with tech and growth stocks"},
]

# Bounded range: Yahoo degrades range=max to sparse bars (see chartData.js).
HISTORY_RANGE = "50y"
QUOTE_URL = "https://query2.finance.yahoo.com/v7/finance/quote"
QUOTE_SUMMARY_URL = "https://query2.finance.yahoo.com/v10/finance/quoteSummary/{}"
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


# --- Yahoo session (quote / quoteSummary need a cookie + crumb) -------------

def _yahoo_session():
    """(session, crumb), or (None, None) if Yahoo refuses."""
    s = requests.Session()
    s.headers["User-Agent"] = BROWSER_UA
    try:
        try:
            s.get("https://fc.yahoo.com", timeout=20)
        except requests.exceptions.SSLError:
            # Same fallback as fetch_data._get for TLS-intercepting proxies.
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            s.verify = False
            s.get("https://fc.yahoo.com", timeout=20)
        except requests.RequestException:
            pass  # fc.yahoo.com often 404s but still sets the cookie
        crumb = s.get("https://query1.finance.yahoo.com/v1/test/getcrumb", timeout=20).text.strip()
    except requests.RequestException as exc:
        print("[markets] Yahoo crumb failed: {}".format(exc))
        return None, None
    if not crumb or "<" in crumb or len(crumb) > 40:
        print("[markets] Yahoo returned no crumb; quotes and valuation skipped.")
        return None, None
    return s, crumb


def fetch_quotes(session, crumb, symbols: List[str]) -> Dict[str, Dict]:
    """symbol -> Yahoo v7 quote dict (empty if unavailable)."""
    if not session or not symbols:
        return {}
    # Yahoo sometimes answers with {"finance": {"error": ...}} (e.g. "Invalid
    # Crumb" from CI runner IPs) instead of quoteResponse: try the other host
    # and back off a little before giving up.
    params = {"symbols": ",".join(symbols), "crumb": crumb}
    for attempt, host in enumerate(("query2", "query1", "query2", "query1")):
        if attempt:
            time.sleep(2 * attempt)
        try:
            r = session.get(QUOTE_URL.replace("query2", host, 1), timeout=20, params=params)
            data = r.json()
            if "quoteResponse" in data:
                return {q["symbol"]: q for q in data["quoteResponse"].get("result") or []}
            err = (data.get("finance") or {}).get("error") or data
            print("[markets] quotes failed ({} HTTP {}): {}".format(host, r.status_code, err))
        except (requests.RequestException, ValueError, AttributeError) as exc:
            print("[markets] quotes failed ({}): {}".format(host, exc))
    return {}


# --- valuation ---------------------------------------------------------------

def _raw(d: Dict, key: str) -> Optional[float]:
    v = (d or {}).get(key)
    if isinstance(v, dict):
        v = v.get("raw")
    return float(v) if isinstance(v, (int, float)) else None


def _inverse(v: Optional[float]) -> Optional[float]:
    # Yahoo's ETF holdings ratios are stored inverted (SPY: 0.0416 -> P/E 24).
    return round(1.0 / v, 2) if v and v > 0 else None


def etf_valuation(session, crumb: str, etf: str) -> Optional[Dict]:
    """P/E, P/BV, dividend yield (%) of an ETF's holdings, or None."""
    try:
        r = session.get(QUOTE_SUMMARY_URL.format(etf), timeout=20,
                        params={"modules": "summaryDetail,topHoldings", "crumb": crumb})
        res = (r.json().get("quoteSummary", {}).get("result") or [None])[0] or {}
    except (requests.RequestException, ValueError) as exc:
        print("[markets] valuation {} failed: {}".format(etf, exc))
        return None
    sd = res.get("summaryDetail") or {}
    eq = (res.get("topHoldings") or {}).get("equityHoldings") or {}
    # Holdings-weighted P/E is computed the same way for every ETF; the
    # summaryDetail trailingPE is missing for several local ETFs.
    pe = _inverse(_raw(eq, "priceToEarnings"))
    if pe is None and _raw(sd, "trailingPE"):
        pe = round(_raw(sd, "trailingPE"), 2)
    pb = _inverse(_raw(eq, "priceToBook"))
    dy = _raw(sd, "yield")
    if pe is None and pb is None:
        return None
    return {"pe": pe, "pb": pb,
            # 0 means "not reported" (e.g. INDA, E1VFVN30.VN), not a 0% yield.
            "div_yield": round(dy * 100, 2) if dy else None,
            "source": etf}


def market_valuation(session, crumb, etfs: List[str]) -> Optional[Dict]:
    if not session:
        return None
    for etf in etfs:
        v = etf_valuation(session, crumb, etf)
        time.sleep(0.3)
        if v:
            return v
    return None


# --- price stats ------------------------------------------------------------

def _clean_close(close: pd.Series) -> pd.Series:
    close = pd.to_numeric(close, errors="coerce").dropna()
    close.index = pd.to_datetime(close.index).normalize()
    return close[~close.index.duplicated(keep="last")].sort_index()


def _indicator_stats(close: pd.Series) -> Dict:
    """RSI / EMA200 / CDC on daily closes (None until there are enough bars)."""
    out = {"rsi": None, "vs_ema200_pct": None, "cdc_zone": None}
    if len(close) >= 30:
        out["rsi"] = round(float(indicators.rsi(close).iloc[-1]), 1)
        out["cdc_zone"] = indicators.cdc_action_zone(close)[0][-1]
    if len(close) >= 200:
        out["vs_ema200_pct"] = round((close.iloc[-1] / indicators.ema(close, 200).iloc[-1] - 1) * 100, 2)
    return out


def index_stats(df: pd.DataFrame, change_unit: Optional[str] = None) -> Dict:
    """Latest close, % changes, drawdowns and indicator state from daily bars.
    change_unit="bp" (a yield quoted in %) also gives each change in basis
    points as *_bp, which is how yield moves are normally read."""
    close = _clean_close(df["Close"])
    dates = [d.strftime("%Y-%m-%d") for d in close.index]
    vals = close.tolist()
    last = vals[-1]

    refs = {"d1": len(vals) - 2 if len(vals) >= 2 else None, **_reference_indexes(dates)}
    changes = {}
    for k, i in refs.items():
        changes[k + "_pct"] = _pct(last, vals[i]) if i is not None else None
        if change_unit == "bp":
            changes[k + "_bp"] = round((last - vals[i]) * 100) if i is not None else None

    ath_i = int(close.values.argmax())
    year = close[close.index > close.index[-1] - pd.DateOffset(years=1)]
    return {
        "date": dates[-1],
        "close": round(last, 2),
        # the day's change in the row's own units (index points, price)
        "d1_change": round(last - vals[-2], 2) if len(vals) >= 2 else None,
        **changes,
        "ath": round(vals[ath_i], 2),
        "ath_date": dates[ath_i],
        "from_ath_pct": round((last / vals[ath_i] - 1) * 100, 2),
        "from_52w_high_pct": round((last / year.max() - 1) * 100, 2),
        **_indicator_stats(close),
        "history_start": dates[0],
    }


def derived_stats(close: pd.Series, unit: str) -> Dict:
    """Stats for a calculated series (yield spread, breadth %): level and its
    changes in bp (unit="bp", series in %) or percentage points (unit="pt").
    % changes, highs and EMA distance mean nothing for a value that crosses
    zero or is itself a percentage, so they are left blank."""
    close = _clean_close(close)
    dates = [d.strftime("%Y-%m-%d") for d in close.index]
    vals = close.tolist()
    last = vals[-1]
    scale = 100 if unit == "bp" else 1
    refs = {"d1": len(vals) - 2 if len(vals) >= 2 else None, **_reference_indexes(dates)}
    out = {"date": dates[-1], "close": round(last, 2),
           "from_ath_pct": None, "from_52w_high_pct": None}
    for k, i in refs.items():
        out[k + "_pct"] = None
        diff = (last - vals[i]) * scale if i is not None else None
        out["{}_{}".format(k, unit)] = (None if diff is None else
                                        round(diff) if unit == "bp" else round(diff, 1))
    year = close[close.index > close.index[-1] - pd.DateOffset(years=1)]
    out.update({"low_52w": round(float(year.min()), 2), "high_52w": round(float(year.max()), 2)})
    stats = _indicator_stats(close)
    out.update({"rsi": stats["rsi"], "cdc_zone": stats["cdc_zone"], "vs_ema200_pct": None,
                "history_start": dates[0]})
    return out


def spread_series(a: str, b: str) -> Optional[pd.Series]:
    """Daily close of `a` minus `b` on the dates both traded."""
    closes = []
    for sym in (a, b):
        df = fetch_data.fetch_history(sym, "1d", HISTORY_RANGE)
        if df is None or df.empty or "Close" not in df:
            return None
        closes.append(_clean_close(df["Close"]))
    both = pd.concat(closes, axis=1, join="inner").dropna()
    return both.iloc[:, 0] - both.iloc[:, 1] if len(both) else None


def breadth_series() -> Optional[pd.Series]:
    if not config.BREADTH_JSON.exists():
        return None
    try:
        data = json.loads(config.BREADTH_JSON.read_text(encoding="utf-8"))
    except ValueError:
        return None
    pts = data.get("series") or []
    return pd.Series({p["date"]: p["pct"] for p in pts}) if pts else None


def _quote_date(q: Dict) -> Optional[str]:
    t = q.get("regularMarketTime")
    if not isinstance(t, (int, float)):
        return None
    ts = pd.Timestamp(int(t), unit="s", tz="UTC")
    try:
        ts = ts.tz_convert(q.get("exchangeTimezoneName") or "UTC")
    except Exception:  # noqa: BLE001 - unknown tz name
        pass
    return ts.strftime("%Y-%m-%d")


def quote_bar(q: Dict) -> Optional[Dict]:
    """Today's OHLCV bar from a live quote (for markets_daily.json)."""
    date, close = _quote_date(q), q.get("regularMarketPrice")
    if not date or not isinstance(close, (int, float)):
        return None
    r = lambda v: round(float(v), 2) if isinstance(v, (int, float)) else None  # noqa: E731
    return {"date": date, "open": r(q.get("regularMarketOpen")),
            "high": r(q.get("regularMarketDayHigh")), "low": r(q.get("regularMarketDayLow")),
            "close": r(close), "volume": q.get("regularMarketVolume")}


def quote_stats(q: Dict, bars: List[Dict], old_high: Optional[Tuple[float, str]]) -> Dict:
    """Row stats for a market with no Yahoo history: the live quote plus the
    daily bars saved by previous runs (1W / 1M / YTD / RSI / EMA200 / CDC
    appear once the saved history covers them)."""
    last = float(q["regularMarketPrice"])
    close = _clean_close(pd.Series({b["date"]: b["close"] for b in bars}))
    dates = [d.strftime("%Y-%m-%d") for d in close.index]
    out = {"date": _quote_date(q), "close": round(last, 2),
           "d1_pct": round(q["regularMarketChangePercent"], 2)
           if isinstance(q.get("regularMarketChangePercent"), (int, float)) else None,
           "d1_change": round(q["regularMarketChange"], 2)
           if isinstance(q.get("regularMarketChange"), (int, float)) else None,
           "wow_pct": None, "mom_pct": None, "ytd_pct": None,
           "yoy_pct": round(q["fiftyTwoWeekChangePercent"], 2)
           if isinstance(q.get("fiftyTwoWeekChangePercent"), (int, float)) else None}
    if dates:
        for k, i in _reference_indexes(dates).items():
            # None until the saved history reaches back to that date; 1Y
            # comes from the quote.
            if i is not None and k != "yoy":
                out[k + "_pct"] = _pct(last, close.iloc[i])

    hi52 = q.get("fiftyTwoWeekHigh")
    out["from_52w_high_pct"] = round((last / hi52 - 1) * 100, 2) if hi52 else None
    # All-time high: Yahoo's old monthly closes, the 52-week high, our bars.
    cands = [(hi52, "last 52 weeks")] if hi52 else []
    if old_high:
        cands.append(old_high)
    if len(close):
        cands.append((float(close.max()), close.idxmax().strftime("%Y-%m-%d")))
    if cands:
        ath, ath_date = max(cands, key=lambda c: c[0])
        out.update({"ath": round(ath, 2), "ath_date": ath_date,
                    "from_ath_pct": round((last / ath - 1) * 100, 2)})
    out.update(_indicator_stats(close))
    if out["vs_ema200_pct"] is None and q.get("twoHundredDayAverage"):
        out["vs_ema200_pct"] = round((last / q["twoHundredDayAverage"] - 1) * 100, 2)
        out["ma_basis"] = "200-day simple average (Yahoo quote)"
    out["history_start"] = dates[0] if dates else out["date"]
    out["saved_days"] = len(dates)
    return out


def monthly_high(symbol: str) -> Optional[Tuple[float, str]]:
    """(highest monthly close, date) from Yahoo's sparse monthly series."""
    df = fetch_data.fetch_history(symbol, "1mo", "max")
    if df is None or df.empty or "Close" not in df:
        return None
    close = _clean_close(df["Close"])
    if close.empty:
        return None
    return float(close.max()), close.idxmax().strftime("%Y-%m-%d")


# --- small JSON histories (append-only, one point per market per day) ------

def _load(path) -> Dict[str, List[Dict]]:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            print("[markets] {} unreadable; starting a new history.".format(path))
    return {}


def add_point(history: Dict[str, List[Dict]], key: str, point: Dict) -> List[Dict]:
    """Insert/replace point["date"] for `key`; returns that market's series."""
    series = [p for p in history.get(key, []) if p.get("date") != point["date"]]
    series.append(point)
    series.sort(key=lambda p: p["date"])
    history[key] = series
    return series


def _price_row(m: Dict, quotes: Dict[str, Dict], daily: Dict[str, List[Dict]]) -> Dict:
    if m.get("spread") or m.get("breadth"):
        series = spread_series(*m["spread"]) if m.get("spread") else breadth_series()
        if series is None or series.empty:
            return {"error": "no data" if m.get("spread") else
                    "no breadth yet (written by jobs.performance)"}
        return derived_stats(series, m["change_unit"])
    if m.get("quote_only"):
        q = quotes.get(m["symbol"]) or {}
        bar = quote_bar(q)
        if not bar:
            return {"error": "no live quote"}
        bars = add_point(daily, m["key"], bar)
        return quote_stats(q, bars, monthly_high(m["symbol"]))
    df = fetch_data.fetch_history(m["symbol"], "1d", HISTORY_RANGE)
    if df is None or df.empty or "Close" not in df:
        return {"error": "no price data"}
    if m.get("quote_fill"):
        df = with_quote_close(df, quotes.get(m["symbol"]) or {}, m["key"])
    return index_stats(df, m.get("change_unit"))


def with_quote_close(df: pd.DataFrame, q: Dict, key: str = "") -> pd.DataFrame:
    """The daily history plus the live quote's close as one more bar, when the
    quote is from a later session than the history's last bar and that session
    is over (not marketState REGULAR, so no half-day bar). Else df unchanged."""
    day, price = _quote_date(q), q.get("regularMarketPrice")
    if not day or not isinstance(price, (int, float)) or q.get("marketState") == "REGULAR":
        return df
    last = _clean_close(df["Close"]).index
    if len(last) and day <= last[-1].strftime("%Y-%m-%d"):
        return df
    print("[markets] {}: history ends {}; {} close {} from the live quote".format(
        key, last[-1].date() if len(last) else "-", day, price))
    bar = pd.DataFrame({"Close": [float(price)]}, index=[pd.Timestamp(day)])
    return pd.concat([df, bar])


def _row_valuation(m: Dict, session, crumb, history, today: str) -> Optional[Dict]:
    """Today's ETF snapshot (also saved to history), else the last saved one."""
    if not m.get("valuation"):
        return None  # macro rows: no P/E for a currency or a yield
    v = market_valuation(session, crumb, m["valuation"])
    if v:
        add_point(history, m["key"], {"date": today, **v})
        return {**v, "date": today}
    # Keep showing the last saved value rather than a blank.
    return (history.get(m["key"]) or [None])[-1]


def build(markets: List[Dict] = MARKETS):
    """(markets.json payload, valuation history, saved daily bars)."""
    session, crumb = _yahoo_session()
    history = _load(config.MARKETS_VALUATION_JSON)
    daily = _load(config.MARKETS_DAILY_JSON)
    quotes = fetch_quotes(session, crumb, [m["symbol"] for m in markets
                                           if m.get("quote_only") or m.get("quote_fill")])
    today = pd.Timestamp.utcnow().strftime("%Y-%m-%d")
    rows = []
    for m in markets:
        row = {k: m[k] for k in ("key", "country", "name", "symbol", "currency")}
        # Calculated rows (yield curve, breadth) have no Yahoo symbol to chart.
        derived = bool(m.get("spread") or m.get("breadth"))
        row["chart_symbol"] = None if derived else (m.get("chart_symbol") or m["symbol"])
        if derived:
            row["derived"] = True
        if m.get("chart_note"):
            row["chart_note"] = m["chart_note"]
        row["proxy"] = bool(m.get("proxy"))
        row["group"] = m.get("group", "stocks")
        for k in ("hint", "change_unit"):
            if m.get(k):
                row[k] = m[k]
        row.update(_price_row(m, quotes, daily))
        row["valuation"] = _row_valuation(m, session, crumb, history, today)
        print("[markets] {:10} {:12} {:11} close={} 1D={} P/E={}".format(
            m["country"], m["name"][:12], m["symbol"], row.get("close"), row.get("d1_pct"),
            (row.get("valuation") or {}).get("pe")))
        rows.append(row)
        time.sleep(0.2)
    return {
        "generated_at": pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "markets": rows,
    }, history, daily


def main() -> None:
    config.ensure_dirs()
    out, history, daily = build()
    config.MARKETS_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")
    config.MARKETS_VALUATION_JSON.write_text(json.dumps(history, indent=1), encoding="utf-8")
    config.MARKETS_DAILY_JSON.write_text(json.dumps(daily, indent=1), encoding="utf-8")
    print("[markets] {} markets -> {} (+ {}, {})".format(
        len(out["markets"]), config.MARKETS_JSON,
        config.MARKETS_VALUATION_JSON.name, config.MARKETS_DAILY_JSON.name))


if __name__ == "__main__":
    main()
