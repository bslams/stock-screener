"""On demand: a post about one stock (--ticker) for the Facebook Page and
Threads: its price situation, valuation and fundamentals, facts only.

Run by .github/workflows/stock_post.yml (workflow_dispatch, inputs "market", "ticker").
  - Yahoo Finance: 2 years of daily prices (the card's 1-year chart, the 50 / 200
    day averages, the 52-week range), the company's name / sector / business
    summary, market cap, yearly and quarterly revenue and profit, the last 4
    quarters' EPS against the analysts' estimate, and jobs/fundamentals.py's
    P/E, P/BV, FCF yield, ROE and D/E next to the stock's own multi-year average.
  - every number in the post is computed here and written by code; the AI
    (Gemini) only writes the hook, one line on what the company does and up to
    3 facts from the last days' headlines (Google News). An AI line with a
    number that is not in the data or the headlines, or with an opinion word
    (buy / sell, cheap / expensive, attractive, should, opportunity, price
    target...), is dropped. Without Gemini the post goes up with the numbers.
  - no opinion anywhere: valuation is compared only with the stock's own past
    ("P/E 19.0, its 4-year average 39.9"), never called cheap or expensive.
  - any market Yahoo has (its ticker suffix: 7203.T Tokyo, 005930.KS Korea, 0700.HK
    Hong Kong, 600519.SS / 002594.SZ China); with --market (MARKETS: the workflow's
    "market" list) the code alone is enough and the suffix is added (yahoo_ticker:
    7203 + Japan -> 7203.T, 700 + Hong Kong -> 0700.HK, BRK.B + US -> BRK-B). The price is in the currency the shares
    trade in; revenue, profit and EPS in the one the company reports in (Tencent:
    HK$ price, CN¥ results). When they differ, jobs/fundamentals.py converts the
    statements for P/E, P/BV and FCF yield (and counts a US share of a foreign
    company, BABA's ADS = 8 shares, as such), and the post says at which rate.
  - Yahoo's data is checked first: a revenue change of 2x or more (or to half) that
    net income doesn't back (Toyota's +177% while profit fell) isn't shown, nor a
    latest quarter with impossible figures, and a one-day price spike that comes
    straight back (a bad tick) is left out of the chart and the 52-week range.
  - draws a card image (jobs/post_card.stock_card: price chart, 52-week range,
    6 key numbers) and posts it with the text (Facebook: a photo post; Threads:
    the main post with the image, replies with the rest).

A stock is posted once per session: the job skips a platform where a recent post
has the same date line ("🔎 เจาะหุ้น <TICKER> | ราคาปิด <date>"); --force posts again.

build_post(..., nxt=next_report(ticker)) makes the earnings preview of
jobs/earnings_post.py instead: the coming report first (a US company's: before the
open / after the close, in Thai time; the analysts' EPS / revenue averages against
the same quarter a year ago, EPS against the estimate in the last 4 quarters), the
forward P/E, its own date line ("📅 <EARNINGS_SERIES> <TICKER> | ประกาศงบ <date>")
and card label; the card has an EPS chart (the last 4 quarters against their
estimates, the coming one's estimate) next to a half-width price chart.
build_post(..., rep={"date", "at", "quote"}) makes the results post of
jobs/results_post.py: EPS against the estimate, the quarter's revenue and profit and
the share price since the report first ("📢 <RESULTS_SERIES> <TICKER> | ไตรมาสสิ้นสุด
<date>"), the same two charts on its card.

Usage:
    python -m jobs.stock_post --ticker NVDA --dry-run        # only print it
    python -m jobs.stock_post --ticker NVDA --dry-run --out card.png
    python -m jobs.stock_post --ticker PTT --market th --dry-run     # = PTT.BK
    python -m jobs.stock_post --ticker 700 --market "Hong Kong" --dry-run  # = 0700.HK
    python -m jobs.stock_post --ticker PTT.BK --dry-run      # a Yahoo ticker works as typed
"""
import argparse
import math
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from . import ai_news as ai, config, fb_post, fetch_data, fundamentals, post_card

_ICON = "\U0001f50e"                       # magnifier: the date line
_CUR = {"USD": "$", "THB": "฿", "EUR": "€", "GBP": "£", "JPY": "¥", "HKD": "HK$", "CNY": "CN¥",
        "KRW": "₩", "TWD": "NT$", "SGD": "S$", "INR": "₹", "AUD": "A$", "CAD": "C$"}
_SECTOR_TH = {  # Yahoo's sector names in Thai
    "Technology": "เทคโนโลยี", "Healthcare": "สุขภาพ", "Financial Services": "การเงิน",
    "Consumer Cyclical": "สินค้าฟุ่มเฟือย", "Consumer Defensive": "สินค้าจำเป็น",
    "Industrials": "อุตสาหกรรม", "Energy": "พลังงาน", "Basic Materials": "วัสดุ",
    "Utilities": "สาธารณูปโภค", "Real Estate": "อสังหาฯ", "Communication Services": "สื่อสาร",
}
_TH_CLOSE = "ราคาปิด"                                  # "close"
_TH_PRICE = "ราคาปิด 1 ปี"                             # legend: the close, 1 year (the chart's span)
_TH_REPORT_DAY = "ประกาศงบ"                             # legend: a report day's dot
_TH_SMA = "เส้นเฉลี่ย {} วัน"                          # "{n}-day average"
_TH_LOW52, _TH_HIGH52 = "ต่ำสุด 52 สัปดาห์", "สูงสุด 52 สัปดาห์"   # 52-week low / high
_TH_AVG = "เฉลี่ย {} ปี {}"                             # "{n}-year average {v}"
_TH_TIMES = "เท่า"                                     # "times" (x)
_TH_SITUATION = "สถานการณ์ราคา"                        # "price situation"
_TH_VALUE = "มูลค่า (เทียบกับค่าเฉลี่ยของหุ้นตัวนี้เอง {} ปี)"  # "valuation (vs this stock's own n-year average)"
# "shareholders' equity is negative, so P/BV, ROE and D/E are not shown"
_TH_NEG_LINE = "ส่วนผู้ถือหุ้นติดลบ จึงไม่แสดง P/BV, ROE และ D/E"
_TH_NEG_TILE = ("ส่วนผู้ถือหุ้น", "ติดลบ", "ไม่มี P/BV · ROE · D/E")   # "equity", "negative", "no ..."
_TH_FUND = "พื้นฐาน"                                    # "fundamentals"
_TH_NEWS = "ข่าวล่าสุด"                                 # "latest news"
_TH_NEXT = "ประกาศงบครั้งถัดไป"                          # "next earnings report"
_TH_SRC = "Yahoo Finance (งบการเงินถึง {})"             # "(financial statements up to <date>)"
_TH_DISCLAIMER = "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"  # "information for education, not investment advice"
_TH_MORE = "{} อยู่ในเธรดด้านล่าง"  # "<sections> in the thread below"
# the sections' short names for that line: "price", "valuation", "fundamentals", "latest news"
_TH_SHORT = {"situation": "ราคา", "value": "มูลค่า", "fund": "พื้นฐาน", "news": "ข่าวล่าสุด"}

STOCK_PROMPT = """You write parts of a social media post about one stock, {symbol} ({name}),
for Thai retail investors. The post is FACTS ONLY: no opinion, no advice, no forecast.
Return JSON with only the "social" key, written in {lang}:
{{"social": {{
  "hook": "first line, max ~14 words: the most notable FACT in the data or headlines below
           (e.g. how far the price is from its 52-week high, a valuation figure against its own
           average, a growth figure, the main event of the headlines); a neutral statement of
           fact, no clickbait, no judgement. Don't just repeat the closing price.",
  "about": "one sentence, max ~22 words: what the company does, only from the business
            summary below",
  "news": ["0 to 3 items, max ~22 words each: one fact each from the headlines below, the
            most important first; only what the headline says"],
  "hashtags": ["#2 to #3 hashtags in {lang}, no spaces, for this company's business"],
  "hashtags_en": ["#1 to #3 English hashtags, no spaces, e.g. #Semiconductors #AI"]
}}}}
{extra}"news": pick the events that matter most for this company and its share price: results and
guidance, regulators / government / lawmakers, lawsuits, management changes, large contracts,
deals and products, events that explain the price move in the data. Leave out press releases
about small partners, other companies' news that is not mainly about {symbol}, market wraps,
and headlines that only describe the stock price. No two items about the same event.
Never judge or predict: no buy / sell / hold, no "cheap", "expensive", "undervalued",
"overvalued", "attractive", "opportunity", "should", "worth", "upside", "risk of", no price
targets, no analyst ratings or upgrades / downgrades (leave those headlines out), no words
like "worrying", "impressive" or "strong buy". Describe numbers only as higher / lower than
the figure they are compared with. Numbers: only ones in the data or headlines below, written
the same way. Keep tickers and company names in English; no emoji; no questions.

DATA:
{facts}

BUSINESS SUMMARY:
{summary}

HEADLINES (last days, newest first):
{headlines}
"""

# Opinion / advice words: an AI line with one is dropped (Thai and English).
_OPINION = re.compile(
    r"น่าซื้อ|ควรซื้อ|ควรขาย|จังหวะซื้อ|เข้าซื้อหุ้น|ช้อนซื้อ|ขายทำกำไร|ถือต่อ|แนะนำ|น่าสนใจ|น่าลงทุน|"
    r"คุ้มค่า|ราคาถูก|ถูกเกินไป|ราคาแพง|แพงเกินไป|โอกาส|ราคาเป้าหมาย|เป้าหมายราคา|ราคาเป้า|อัปไซด์|"
    r"ควร|น่ากังวล|โดดเด่น|แข็งแกร่ง|ยอดเยี่ยม|"
    r"\b(?:buy|sell|hold|cheap|expensive|undervalued|overvalued|bargain|attractive|opportunity|"
    r"upside|price target|should|worth)\b", re.I)


def _money(v, cur: str, digits: int = 2) -> str:
    """A price or amount with its currency: $150.49, ฿34.25, 1,234 JPY."""
    if not isinstance(v, (int, float)):
        return "-"
    s = "{:,.{}f}".format(v, digits)
    return _CUR[cur] + s if cur in _CUR else "{} {}".format(s, cur)


def _eps_digits(a, e) -> int:
    """Decimals for an EPS pair: 2, more when actual and estimate differ but round alike
    (Yahoo's estimate 0.3734 vs 0.37 would read "$0.37 vs $0.37 (-0.9%)")."""
    if not (isinstance(a, (int, float)) and isinstance(e, (int, float))):
        return 2
    for d in (2, 3, 4):
        if round(a, d) != round(e, d):
            return d
    return 2


def _eps_pair(a, e, cur: str) -> Tuple[str, str]:
    """(actual, estimate) as money, with enough decimals to tell them apart."""
    d = _eps_digits(a, e)
    return _money(a, cur, d), _money(e, cur, d)


def _big(v, cur: str) -> str:
    """A large amount: $3.63T, $215.9B, $812.0M."""
    if not isinstance(v, (int, float)):
        return "-"
    for div, unit in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(v) >= div:
            n = "{:,.2f}{}".format(v / div, unit) if div == 1e12 else "{:,.1f}{}".format(v / div, unit)
            return (_CUR[cur] + n) if cur in _CUR else "{} {}".format(n, cur)
    return _money(v, cur, 0)


def _pct(v, digits: int = 1) -> str:
    return "{:+.{}f}%".format(v, digits) if isinstance(v, (int, float)) else "-"


def _x(v, digits: int = 1) -> str:
    return "{:.{}f}".format(v, digits) if isinstance(v, (int, float)) else "-"


def _raw(node):
    return node.get("raw") if isinstance(node, dict) else (node if isinstance(node, (int, float)) else None)


def _th_short(d) -> str:
    """'31 ก.ค. 2569'."""
    return "{} {} {}".format(d.day, ai._TH_MONTHS[d.month - 1], d.year + 543)


def _summary(symbol: str,
             modules: str = "price,assetProfile,summaryDetail,earnings,earningsHistory,earningsTrend") -> Dict:
    """Yahoo's quoteSummary modules this post needs ({} when Yahoo refuses)."""
    s, crumb = fundamentals._session_and_crumb()
    for host in ("query2", "query1"):
        try:
            r = fundamentals._get(s, "https://{}.finance.yahoo.com/v10/finance/quoteSummary/{}".format(host, symbol),
                                  params={"modules": modules, "crumb": crumb})
            if r.status_code == 200:
                res = (r.json().get("quoteSummary") or {}).get("result")
                if res:
                    return res[0]
        except Exception:  # noqa: BLE001
            pass
    return {}


def next_report(symbol: str) -> Optional[Dict]:
    """The company's next earnings report as Yahoo has it now: {"date", "estimate"
    (Yahoo's date is an estimate, or a window of days), "eps_avg", "eps_low",
    "eps_high", "rev_avg" (analysts' averages for that quarter, None when missing),
    "at" (the report's time, UTC, when Yahoo gives a set day with a time, else None)},
    or None when Yahoo gives no date."""
    ev = ((_summary(symbol, "calendarEvents").get("calendarEvents") or {}).get("earnings") or {})
    times = sorted({datetime.fromtimestamp(_raw(x), timezone.utc) for x in ev.get("earningsDate") or []
                    if isinstance(_raw(x), (int, float))})
    days = sorted({t.date() for t in times})
    if not days:
        return None
    estimate = bool(ev.get("isEarningsDateEstimate")) or len(days) > 1
    at = times[0] if not estimate and len(times) == 1 and (times[0].hour, times[0].minute) != (0, 0) else None
    return {"date": days[0], "estimate": estimate, "at": at,
            "eps_avg": _raw(ev.get("earningsAverage")), "eps_low": _raw(ev.get("earningsLow")),
            "eps_high": _raw(ev.get("earningsHigh")), "rev_avg": _raw(ev.get("revenueAverage"))}


def _live_session(symbol: str, now: Optional[float] = None):
    """The date (as the daily bars are dated: the session start's UTC day) of the
    exchange's session that is trading now (lunch break included), or None when
    the market is closed / Yahoo doesn't say. Yahoo's daily history has a bar for
    a session as soon as it opens, priced at the live price."""
    import time
    import pandas as pd
    try:
        r = fetch_data._get(fetch_data.CHART_URL.format(symbol=symbol), headers=fetch_data.HEADERS,
                            params={"range": "1d", "interval": "1d"}, timeout=20)
        meta = r.json()["chart"]["result"][0]["meta"]
        reg = meta["currentTradingPeriod"]["regular"]
        start, end = int(reg["start"]), int(reg["end"])
    except Exception as exc:  # noqa: BLE001
        print("[stock_post] {}: no trading hours from Yahoo ({}); taking the last bar as the close".format(
            symbol, exc))
        return None
    now = time.time() if now is None else now
    if start <= now < end:
        return pd.to_datetime(start, unit="s").normalize()
    return None


def _drop_spikes(df, symbol: str = ""):
    """Yahoo's daily bars without its bad ticks (some exchanges' data has them): a
    close 25% or more above both the day before and the day after (or 20% below
    both: the price comes straight back, so it was no move) is left out, and an
    intraday high / low more than 30% beyond that day's open and close is cut to
    them. They'd make the 52-week high / low and the chart wrong."""
    c = df["Close"].astype(float)
    up, down = c / c.shift(1), c / c.shift(-1)
    bad = ((up >= 1.25) & (down >= 1.25)) | ((up <= 0.8) & (down <= 0.8))
    if bad.any():
        print("[stock_post] {}: bad price tick(s) left out: {}".format(
            symbol, ", ".join("{} {:,.2f}".format(d.date(), v) for d, v in c[bad].items())))
        df = df[~bad]
    df = df.copy()
    top, bottom = df[["Open", "Close"]].max(axis=1), df[["Open", "Close"]].min(axis=1)
    high, low = df["High"] > top * 1.3, df["Low"] < bottom * 0.7
    if high.any() or low.any():
        print("[stock_post] {}: {} intraday high / low tick(s) cut to the open / close".format(
            symbol, int(high.sum() + low.sum())))
        df.loc[high, "High"], df.loc[low, "Low"] = top[high], bottom[low]
    return df


def _jump(new, old, ni_new, ni_old) -> bool:
    """Revenue changed to 2x or more (or to half or less) and net income doesn't back
    it: profit moved the other way or less than half as much (log scale). A real jump
    comes with profit (NVDA FY2024: revenue +126%, profit +581%); Yahoo's wrong
    figures don't (Toyota: 18.3T -> 50.7T yen, +177%, while profit fell 19%)."""
    if not (new and old and new > 0 and old > 0):
        return False
    r = math.log(new / old)
    if abs(r) < math.log(2):
        return False
    if not (ni_new and ni_old and ni_new > 0 and ni_old > 0):
        return True
    e = math.log(ni_new / ni_old)
    return e * r <= 0 or abs(e) < abs(r) / 2


def gather(symbol: str) -> Dict:
    """Every number of the post, computed from Yahoo's data. Raises when the
    ticker has no price history."""
    df = fetch_data.fetch_history(symbol, "1d", "2y")
    if df is None or len(df) < 60:
        raise RuntimeError("no price history for {} (is the ticker right? Thai stocks end in .BK)".format(symbol))
    df = _drop_spikes(df, symbol)
    live = _live_session(symbol)
    if live is not None and df.index[-1] == live:
        # the session is still trading: its bar is a live price, not a close
        print("[stock_post] {} session {} still trading; using the last close ({})".format(
            symbol, live.date(), df.index[-2].date()))
        df = df.iloc[:-1]
    qs = _summary(symbol)
    pr, ap, sd = qs.get("price") or {}, qs.get("assetProfile") or {}, qs.get("summaryDetail") or {}
    # the averages need the price at each fiscal year end (4-5 years back): the 2
    # daily years only reach 2, so weekly closes before them (the current price stays
    # the last daily close, not a weekly bar's live price)
    weekly = fetch_data.fetch_history(symbol, "1wk", "10y")
    prices = df
    if weekly is not None and len(weekly):
        import pandas as pd
        prices = pd.concat([weekly[weekly.index < df.index[0]], df])
    fund = fundamentals.fetch_fundamentals(symbol, prices)
    close = df["Close"].astype(float)
    sma50, sma200 = close.rolling(50).mean(), close.rolling(200).mean()
    last, prev = float(close.iloc[-1]), float(close.iloc[-2])
    day = df.index[-1].date()

    def ago(n):
        return float(close.iloc[-1 - n]) if len(close) > n else None

    def chg(a):
        return (last / a - 1) * 100 if a else None
    year_start = close[close.index.year < day.year]
    ytd_base = float(year_start.iloc[-1]) if len(year_start) else None
    one_year = df[df.index >= df.index[-1] - timedelta(days=365)]
    hi52, lo52 = float(one_year["High"].max()), float(one_year["Low"].min())

    yearly = ((qs.get("earnings") or {}).get("financialsChart") or {}).get("yearly") or []
    quarterly = ((qs.get("earnings") or {}).get("financialsChart") or {}).get("quarterly") or []
    growth = None
    if len(yearly) >= 2:
        a, b = yearly[-2], yearly[-1]
        # a profit of exactly 0 is Yahoo's missing figure (BRK-B's quarters), not a result
        ra, rb, ea, eb = (_raw(a.get("revenue")), _raw(b.get("revenue")),
                          _raw(a.get("earnings")) or None, _raw(b.get("earnings")) or None)
        growth = {"year": b.get("date"), "revenue": rb, "earnings": eb,
                  "rev_pct": (rb / ra - 1) * 100 if (ra and rb and ra > 0) else None,
                  "earn_pct": (eb / ea - 1) * 100 if (ea and eb and ea > 0) else None}
        if _jump(rb, ra, eb, ea):
            print("[stock_post] {}: revenue FY{} {:+.0f}% while net income {}: Yahoo's figures look "
                  "wrong; the revenue change is left out".format(
                      symbol, b.get("date"), growth["rev_pct"],
                      "{:+.0f}%".format(growth["earn_pct"]) if growth["earn_pct"] is not None else "-"))
            growth["rev_pct"] = None
    quarter = None
    if quarterly:
        q = quarterly[-1]
        rq, eq = _raw(q.get("revenue")), _raw(q.get("earnings")) or None   # 0: missing
        quarter = {"label": q.get("fiscalQuarter") or q.get("date"), "revenue": rq, "earnings": eq,
                   "margin": eq / rq * 100 if (rq and rq > 0 and eq is not None) else None}
        p = quarterly[-2] if len(quarterly) > 1 else {}
        bad = (not rq or rq <= 0 or (quarter["margin"] is not None and not -500 <= quarter["margin"] <= 100)
               or _jump(rq, _raw(p.get("revenue")), eq, _raw(p.get("earnings")) or None))
        if bad:
            print("[stock_post] {}: the latest quarter's figures look wrong (revenue {}, net income {}, "
                  "the quarter before {}); left out".format(symbol, rq, eq, _raw(p.get("revenue"))))
            quarter = None
    hist = [h for h in ((qs.get("earningsHistory") or {}).get("history") or [])
            if _raw(h.get("surprisePercent")) is not None]
    beats = None
    if hist:
        beats = {"beat": sum(1 for h in hist if _raw(h["surprisePercent"]) > 0), "of": len(hist),
                 "last": _raw(hist[-1]["surprisePercent"]) * 100}
    eps_hist = []   # each reported quarter: EPS against the analysts' estimate, oldest first
    for h in hist:
        q, a, e = _raw(h.get("quarter")), _raw(h.get("epsActual")), _raw(h.get("epsEstimate"))
        if isinstance(q, (int, float)) and a is not None and e is not None:
            eps_hist.append({"end": datetime.fromtimestamp(q, timezone.utc).date(), "actual": a, "estimate": e,
                             "surprise": _raw(h["surprisePercent"]) * 100})
    # the end of the last quarter in Yahoo's earnings chart: its quarterly revenue is that
    # quarter's once it matches the EPS record's (Yahoo updates the two apart)
    chart_q = ((qs.get("earnings") or {}).get("earningsChart") or {}).get("quarterly") or []
    fin_end = _raw(chart_q[-1].get("periodEndDate")) if chart_q else None
    fin_end = datetime.fromtimestamp(fin_end, timezone.utc).date() if isinstance(fin_end, (int, float)) else None
    # forward P/E: the price over the analysts' EPS average for the current fiscal year, only
    # when price and EPS are in the same unit (no other reporting currency, ADR or pence)
    fwd = None
    trend = {t.get("period"): t for t in ((qs.get("earningsTrend") or {}).get("trend") or [])}
    y0 = trend.get("0y") or {}
    fy_eps = _raw((y0.get("earningsEstimate") or {}).get("avg"))
    cur = pr.get("currency") or "USD"
    if (isinstance(fy_eps, (int, float)) and fy_eps > 0 and (fund.get("report_currency") or cur) == cur
            and not fund.get("share_ratio") and cur not in fundamentals._SUBUNIT):
        fwd = {"pe": last / fy_eps, "eps": fy_eps, "year": str(y0.get("endDate") or "")[:4]}

    return {
        "symbol": re.sub(r"\.BK$", "", symbol.upper()),   # SET stocks shown as Thai readers know them
        "name": pr.get("longName") or pr.get("shortName") or symbol.upper(),
        "currency": pr.get("currency") or "USD", "sector": ap.get("sector") or "",
        # the financial statements' (revenue, profit, EPS): Tencent's CNY, its price's HKD
        "report_currency": fund.get("report_currency") or pr.get("currency") or "USD",
        "industry": ap.get("industry") or "", "business": (ap.get("longBusinessSummary") or "")[:900],
        "date": day, "close": last, "day_pct": chg(prev), "m1_pct": chg(ago(21)), "ytd_pct": chg(ytd_base),
        "y1_pct": chg(ago(252)), "hi52": hi52, "lo52": lo52,
        "from_hi": (last / hi52 - 1) * 100, "from_lo": (last / lo52 - 1) * 100,
        "sma50": float(sma50.iloc[-1]), "sma200": float(sma200.iloc[-1]) if len(close) >= 200 else None,
        "mcap": _raw(sd.get("marketCap")), "fund": fund, "growth": growth, "quarter": quarter, "beats": beats,
        "eps_hist": eps_hist, "fin_end": fin_end, "fwd": fwd,
        # Yahoo's last 4 quarters' revenue, oldest first (a year-ago comparison)
        "quarters": [{"label": q.get("date"), "revenue": _raw(q.get("revenue")) or None} for q in quarterly],
        "chart": {"close": close.iloc[-252:].tolist(), "sma50": sma50.iloc[-252:].tolist(),
                  "sma200": sma200.iloc[-252:].tolist(), "dates": [d.date() for d in close.index[-252:]]},
    }


def currency_note(f: Dict) -> str:
    """When the company reports in another currency than its shares trade in: how
    the valuation was made ("งบการเงินเป็น CNY: P/E, P/BV, FCF Yield คำนวณหลังแปลงเป็น HKD
    (1 CNY = 1.1732 HKD)"), or that it couldn't be; "" otherwise."""
    fd = f["fund"]
    fx = fd.get("fx")
    if fx:
        return "งบการเงินเป็น {}: P/E, P/BV, FCF Yield คำนวณหลังแปลงเป็น {} (1 {} = {:,.4f} {})".format(
            fx["from"], fx["to"], fx["from"], fx["rate"], fx["to"])
    if fd.get("fx_missing"):
        return "งบการเงินเป็น {} ราคาหุ้นเป็น {}: ไม่มีอัตราแลกเปลี่ยน P/E และ P/BV จึงเป็นค่าจาก Yahoo".format(
            fd.get("report_currency"), f["currency"])
    return ""


def fact_lines(f: Dict, beats: bool = True, fwd: bool = False, quarter: bool = True) -> Dict[str, List[str]]:
    """The post's numbers as Thai lines, by section (all written by code). `beats`: False leaves
    out the EPS beat count (an earnings preview lists each quarter instead); `fwd`: the
    forward P/E too (the earnings posts); `quarter`: False leaves out the latest quarter
    (a results post has it first)."""
    cur, fd = f["currency"], f["fund"]
    years = fd.get("years") or 5
    m = lambda v: _money(v, cur)  # noqa: E731
    sit = ["• {} {} ({} จากวันก่อน)".format(_TH_CLOSE, m(f["close"]), _pct(f["day_pct"], 2)),
           "• 1 เดือน {} · ตั้งแต่ต้นปี {} · 1 ปี {}".format(_pct(f["m1_pct"]), _pct(f["ytd_pct"]), _pct(f["y1_pct"])),
           "• {} จาก{} ({}) · {} จาก{} ({})".format(
               _pct(f["from_hi"]), "จุดสูงสุด 52 สัปดาห์", m(f["hi52"]),
               _pct(f["from_lo"]), "จุดต่ำสุด 52 สัปดาห์", m(f["lo52"]))]
    for n, v in ((50, f["sma50"]), (200, f["sma200"])):
        if v:
            side = "เหนือ" if f["close"] >= v else "ใต้"     # "above" / "below"
            sit.append("• ราคาอยู่{}{} ({}) {}".format(side, _TH_SMA.format(n), m(v), _pct((f["close"] / v - 1) * 100)))

    def avg(key, fmt, unit=""):
        p = fd.get(key) or {}
        if p.get("current") is None:
            return None
        a = p.get("avg5")
        return "{}{}{}".format(fmt(p["current"]), unit, " (เฉลี่ย {}{})".format(fmt(a), unit) if a is not None else "")
    val = []
    if f["mcap"]:
        val.append("• มูลค่าตลาด {}".format(_big(f["mcap"], cur)))
    for label, key, fmt, unit in (("P/E", "pe", _x, " เท่า"), ("P/BV", "pbv", _x, " เท่า"),
                                  ("FCF Yield", "fcf_yield", _x, "%")):
        s = avg(key, fmt, unit)
        if s:
            val.append("• {} {}".format(label, s))
        if key == "pe" and fwd and f.get("fwd"):
            # "P/E on the analysts' expected EPS for fiscal year <y>: <x> times (EPS <e>)"
            val.append("• P/E จากกำไรที่นักวิเคราะห์คาดปีงบ {} {} เท่า (EPS คาด {})".format(
                f["fwd"]["year"], _x(f["fwd"]["pe"]), _money(f["fwd"]["eps"], cur)))
    if fd.get("negative_equity"):
        val.append("• " + _TH_NEG_LINE)
    note = currency_note(f)
    if note:
        val.append("• " + note)
    fun = []
    rc = f.get("report_currency") or cur   # amounts as the company reports them
    g = f["growth"]
    if g and g.get("revenue"):
        fun.append("• รายได้ปีงบ {} {}{}{}".format(
            g["year"], _big(g["revenue"], rc),
            " ({} จากปีก่อน)".format(_pct(g["rev_pct"])) if g.get("rev_pct") is not None else "",
            " · กำไรสุทธิ {}{}".format(_big(g["earnings"], rc), " ({})".format(_pct(g["earn_pct"]))
                                       if g.get("earn_pct") is not None else "")
            if g.get("earnings") is not None else ""))
    q = f["quarter"] if quarter else None
    if q and q.get("revenue"):   # no profit figure (Yahoo's missing): the revenue only
        fun.append("• ไตรมาสล่าสุด ({}): รายได้ {}{}".format(
            q["label"], _big(q["revenue"], rc),
            " · กำไรสุทธิ {} · อัตรากำไรสุทธิ {}%".format(_big(q["earnings"], rc), _x(q["margin"]))
            if q.get("earnings") is not None else ""))
    for label, key, fmt, unit in (("ROE", "roe", _x, "%"), ("D/E", "de", lambda v: _x(v, 2), " เท่า")):
        s = avg(key, fmt, unit)
        if s:
            fun.append("• {} {}".format(label, s))
    b = f["beats"]
    if b and beats:
        fun.append("• EPS {}ตัวเลขคาดการณ์ของนักวิเคราะห์ {} จาก {} ไตรมาสล่าสุด (ไตรมาสล่าสุด {})".format(
            "สูงกว่า" if b["beat"] else "ต่ำกว่า", b["beat"] if b["beat"] else b["of"], b["of"], _pct(b["last"])))
    return {"situation": sit, "value": val, "fund": fun, "years": years}


# Headlines that are no news about the company: holdings filings, law-firm ads,
# opinion / prediction pieces and "should you buy" questions.
_NOISE = re.compile(
    r"shares (?:acquired|sold|bought|purchased)|stake (?:in|raised|lowered|cut|trimmed|boosted)|"
    r"(?:acquired|sold|bought|purchased|buys|sells) by|position in|holdings? in|investor rights|"
    r"class action.*(?:deadline|counsel|investors)|law firm|securities fraud|\?\s*$|here's|here is|"
    r"prediction|forecast|price target|top pick|no.?brainer|better buy|should you|is it time|"
    r"buy|sell|hold|explained|what is|tokeni[sz]ed|among hedge funds|vs\.?|"
    r"could|would|might|will (?:it|the)|why i|i'm|my|millionaire|dividend stocks?", re.I)
# Wire services and business news first (more likely plain news than opinion).
_NEWSROOMS = ("reuters", "bloomberg", "cnbc", "associated press", "ap news", "wall street journal",
              "financial times", "barron", "marketwatch", "yahoo finance", "investing.com",
              "nikkei", "the information", "axios", "punchbowl", "bangkok post", "the standard")


def _headlines(f: Dict, most: int = 12, every: bool = False) -> List[Dict]:
    """The last 7 days' news headlines about the company (Google News), newsrooms
    first, then newest first; opinion pieces, filings and ads left out (`every`: kept,
    for jobs/earnings_post.py's check whether the results are out)."""
    from urllib.parse import urlencode
    from . import news
    from .movers_post import _about, _short_name
    name = _short_name(f["name"])
    sym = f["symbol"].split(".")[0]
    q = '"{}" (stock OR shares OR {}) when:7d'.format(name, sym)
    url = "https://news.google.com/rss/search?" + urlencode({"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    since = datetime.now(timezone.utc) - timedelta(days=7)
    out, seen = [], set()
    try:
        entries = news._parse_feed(url, retries=2).entries
    except Exception as exc:  # noqa: BLE001
        print("[stock_post] headlines failed: {}".format(exc))
        return []
    for e in entries:
        dt = news._entry_time(e)
        title = news._PUBLISHER_SUFFIX_RE.sub("", news._strip_html(e.get("title", ""))).strip()
        key = title.lower()[:60]
        if (not title or (dt and dt < since) or key in seen or not _about(title, sym, name)
                or (not every and (_NOISE.search(title) or _OPINION.search(title)))):
            continue
        seen.add(key)
        pub = (e.get("source") or {}).get("title") or ""
        out.append({"title": title, "time": dt, "publisher": pub,
                    "newsroom": any(n in pub.lower() for n in _NEWSROOMS)})
    out.sort(key=lambda h: (h["newsroom"], h["time"] or since), reverse=True)
    return out[:most]


def _numbers(text: str) -> set:
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def _ok(text: str, allowed: set) -> bool:
    """No opinion word and no number that isn't in the data or headlines."""
    if _OPINION.search(text):
        return False
    return _numbers(text) <= allowed


def _ask_ai(f: Dict, facts: Dict, heads: List[Dict], lead: Optional[List[str]] = None, extra: str = "") -> Dict:
    """`lead`: more data lines (an earnings preview's); `extra`: more instructions."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[stock_post] GEMINI_API_KEY not set; numbers only")
        return {}
    data = "\n".join((lead or []) + facts["situation"] + facts["value"] + facts["fund"])
    htext = "\n".join("- [{}{}] {}".format(h["time"].strftime("%b %d") if h["time"] else "no date",
                                          ", " + h["publisher"] if h["publisher"] else "", h["title"])
                      for h in heads) or "(no headlines found)"
    prompt = STOCK_PROMPT.format(symbol=f["symbol"], name=f["name"], lang=config.AI_SOCIAL_LANG,
                                 facts=data, summary=f["business"] or "(none)", headlines=htext,
                                 extra=extra + "\n" if extra else "")
    allowed = _numbers(data + "\n" + htext) | {"52", "50", "200"}
    out, model = ai._ask(key, prompt)
    raw = out.get("social", out) if isinstance(out, dict) else None
    if not isinstance(raw, dict):
        print("[stock_post] AI: no answer; numbers only")
        return {}

    def line(s, what):
        s = ai._social_line(s)
        if s and (not _ok(s, allowed) or not ai._lang_ok(s)):
            print("[stock_post] AI {} dropped (opinion word, a number not in the data, or not Thai): {}".format(
                what, s[:90]))
            return ""
        return s
    return {"hook": line(raw.get("hook"), "hook"), "about": line(raw.get("about"), "about"),
            "news": [x for x in (line(n, "news") for n in (raw.get("news") or [])[:3]) if x],
            "hashtags": raw.get("hashtags") or [], "hashtags_en": raw.get("hashtags_en") or [], "model": model}


def date_line(f: Dict) -> str:
    return "{} {} {} | {} {}".format(_ICON, config.STOCK_SERIES, f["symbol"], _TH_CLOSE, ai.th_date(f["date"]))


# --- earnings preview (jobs/earnings_post.py: a company reporting tonight) ------------
_PREVIEW_ICON = "\U0001f4c5"                                # calendar: the preview's date line
_TH_REPORT = "ประกาศงบ"                                     # "reports its results"
_TH_DATE_EST = "วันที่คาดการณ์"                               # "estimated date"


def preview_line(f: Dict, nxt: Dict) -> str:
    """'📅 <series> <TICKER> | ประกาศงบ <date>': one post per company and report."""
    return "{} {} {} | {} {}".format(_PREVIEW_ICON, config.EARNINGS_SERIES, f["symbol"], _TH_REPORT,
                                     ai.th_date(nxt["date"]))


_TH_WATCH = "ตัวเลขที่ต้องจับตา"                              # "the numbers to watch"
_TH_YEAR_AGO = "ไตรมาสเดียวกันปีก่อน"                         # "the same quarter a year ago"
_TH_RESULTS = "ผลประกอบการ"                                  # "the results"
_TH_SIDE = {"before": ("ก่อนตลาดหุ้นสหรัฐฯ เปิด", "ตลาดเปิด", "ก่อนตลาดเปิด"),   # (text, "market opens", card)
            "after": ("หลังตลาดหุ้นสหรัฐฯ ปิด", "ตลาดปิด", "หลังตลาดปิด")}


def _mark(surprise) -> str:
    """✅ above the estimate, ❌ below, ➖ on it."""
    return "✅" if surprise > 0 else "❌" if surprise < 0 else "➖"


def _th_month(d) -> str:
    """'ส.ค. 69' (a quarter's end, short)."""
    return "{} {}".format(ai._TH_MONTHS[d.month - 1], (d.year + 543) % 100)


def year_ago(f: Dict, nxt: Dict) -> Dict:
    """The coming quarter against the same quarter a year ago: {"eps", "eps_pct", "rev",
    "rev_pct"} (None when Yahoo has no such quarter; no % from a loss). Yahoo's last 4
    quarters: the oldest is the year-ago one when they are 4 in a row."""
    out = {"eps": None, "eps_pct": None, "rev": None, "rev_pct": None}
    h = f.get("eps_hist") or []
    if len(h) >= 4 and 250 <= (h[-1]["end"] - h[-4]["end"]).days <= 300:
        out["eps"] = h[-4]["actual"]
        if nxt.get("eps_avg") is not None and out["eps"] > 0:
            out["eps_pct"] = (nxt["eps_avg"] / out["eps"] - 1) * 100
    q = f.get("quarters") or []
    if len(q) >= 4 and q[-4]["revenue"] and nxt.get("rev_avg"):
        # Yahoo's labels ("4Q2025") must step one quarter each, and the change look like a
        # quarter's (a wrong quarter or unit is left out)
        if 0.5 <= nxt["rev_avg"] / q[-4]["revenue"] <= 2:
            out["rev"] = q[-4]["revenue"]
            out["rev_pct"] = (nxt["rev_avg"] / out["rev"] - 1) * 100
    return out


def report_when(f: Dict, nxt: Dict) -> Optional[Dict]:
    """A US company's report before the market opens or after it closes, from Yahoo's
    report time: {"side": "before" / "after", "th": that open / close in Thai time
    ("21:30"), "th_day": its Thai date}. None for other markets, without a set time or
    during the session. Yahoo's minute isn't always the real one, its side is."""
    at = nxt.get("at")
    if not at or f.get("currency") != "USD" or "." in f["symbol"]:
        return None
    import pandas as pd
    et = pd.Timestamp(at).tz_convert("America/New_York")
    day = et.normalize()
    if et < day + pd.Timedelta(hours=9, minutes=30):
        side, ref = "before", day + pd.Timedelta(hours=9, minutes=30)
    elif et >= day + pd.Timedelta(hours=16):
        side, ref = "after", day + pd.Timedelta(hours=16)
    else:
        return None
    th = ref.tz_convert("Asia/Bangkok")
    return {"side": side, "th": th.strftime("%H:%M"), "th_day": th.date()}


def _when_line(f: Dict, nxt: Dict) -> Optional[str]:
    """'• ประกาศงบก่อนตลาดหุ้นสหรัฐฯ เปิด (ตลาดเปิด 21:30 น. เวลาไทย)' (with Yahoo's
    estimated day: '(วันที่คาดการณ์)')."""
    w = report_when(f, nxt)
    est = " ({})".format(_TH_DATE_EST) if nxt.get("estimate") else ""
    if not w:
        return "• {} {}{}".format(_TH_REPORT, ai.th_date(nxt["date"]), est) if est else None
    text, ref, _ = _TH_SIDE[w["side"]]
    morning = ""
    if w["th_day"] != nxt["date"]:   # the US close is the next morning in Thailand
        morning = " เช้าวัน{}".format(ai._TH_DAYS[w["th_day"].weekday()])   # "the morning of <day>"
    return "• {}{}{} ({} {} น.{} เวลาไทย)".format(_TH_REPORT, text, est, ref, w["th"], morning)


def preview_lines(f: Dict, nxt: Dict) -> Tuple[str, List[str]]:
    """(section title, lines) of the coming report: when (US: before the open / after the
    close), the analysts' averages for the quarter against the same quarter a year ago,
    and EPS against the estimate in the last 4 reported quarters (in the currency the
    company reports in). The date itself is in the date line above."""
    cur = f.get("report_currency") or f["currency"]
    rows = []
    w = _when_line(f, nxt)
    if w:
        rows.append(w)
    ya = year_ago(f, nxt)
    if nxt.get("eps_avg") is not None:
        s = "• นักวิเคราะห์คาด EPS ไตรมาสนี้ {}".format(_money(nxt["eps_avg"], cur))   # "analysts expect EPS"
        if ya["eps_pct"] is not None:
            s += " ({} จาก {} ใน{})".format(_pct(ya["eps_pct"]), _money(ya["eps"], cur), _TH_YEAR_AGO)
        elif ya["eps"] is not None:
            s += " ({}: {})".format(_TH_YEAR_AGO, _money(ya["eps"], cur))
        rows.append(s)
        if nxt.get("eps_low") is not None and nxt.get("eps_high") is not None:
            rows.append("• ช่วงคาดการณ์ EPS {}–{}".format(_money(nxt["eps_low"], cur), _money(nxt["eps_high"], cur)))
    if nxt.get("rev_avg"):
        s = "• นักวิเคราะห์คาดรายได้ไตรมาสนี้ {}".format(_big(nxt["rev_avg"], cur))
        if ya["rev_pct"] is not None:
            s += " ({} จาก {} ใน{})".format(_pct(ya["rev_pct"]), _big(ya["rev"], cur), _TH_YEAR_AGO)
        rows.append(s)
    rows += _record_lines(f)
    moves = _moves_line(f)
    if moves:
        rows.append(moves)
    return _TH_WATCH, rows


def _record_lines(f: Dict) -> List[str]:
    """'• EPS จริงเทียบกับตัวเลขคาดการณ์ 4 ไตรมาสล่าสุด' and one short line a quarter, newest
    first: '✅ ไตรมาส ส.ค. 69: $56.05 · คาด $53.89 (+4.0%)'."""
    cur = f.get("report_currency") or f["currency"]
    hist = f.get("eps_hist", [])[-4:]
    if not hist:
        return []
    rows = ["• EPS จริงเทียบกับตัวเลขคาดการณ์ {} ไตรมาสล่าสุด".format(len(hist))]  # "actual EPS vs the estimate"
    for h in reversed(hist):
        rows.append("{} ไตรมาส {}: {} · คาด {} ({})".format(
            _mark(h["surprise"]), _th_month(h["end"]), *_eps_pair(h["actual"], h["estimate"], cur),
            _pct(h["surprise"])))
    return rows


_SEC_SUBMISSIONS = "https://data.sec.gov/submissions/CIK{:010d}.json"
_sec_ciks: Optional[Dict[str, int]] = None


def _sec_cik(symbol: str) -> Optional[int]:
    """The company's SEC number (CIK) from SEC's ticker list (fetched once a run)."""
    global _sec_ciks
    from . import edgar_fundamentals as ef
    if _sec_ciks is None:
        _sec_ciks = {}
        try:
            r = fetch_data._get(ef.TICKERS_URL, headers=ef.HEADERS, timeout=30)
            _sec_ciks = {str(v["ticker"]).upper().replace(".", "-"): int(v["cik_str"]) for v in r.json().values()}
        except Exception as exc:  # noqa: BLE001 - no report days on the chart
            print("[stock_post] SEC's ticker list failed ({})".format(type(exc).__name__))
    return _sec_ciks.get(symbol.upper().replace(".", "-"))


def report_days(f: Dict) -> List[Dict]:
    """The company's reports on the price chart (f["chart"]), oldest first: [{"filed" (the
    US date), "day" (the first session that traded on it: the report's own day when it came
    before the close, the next one after the close), "index" (that day's place in the chart),
    "pct" (that session's close against the one before), "beat" (EPS against the estimate:
    True / False / None), "end" (the quarter's end)}]. Each is a quarter of the EPS record
    (f["eps_hist"]), matched to the 8-K with item 2.02 ("Results of Operations") the company
    filed at SEC EDGAR after it, with the time it was filed. [] for a company that isn't
    listed in the US or when EDGAR fails. Kept in f."""
    if "reports" in f:
        return f["reports"]
    f["reports"] = []
    hist = f.get("eps_hist") or []
    if f.get("currency") != "USD" or "." in f["symbol"] or not hist:
        return f["reports"]
    import pandas as pd
    from . import edgar_fundamentals as ef
    try:
        cik = _sec_cik(f["symbol"])
        if not cik:
            print("[stock_post] {}: not in SEC's ticker list; no report days".format(f["symbol"]))
            return f["reports"]
        r = fetch_data._get(_SEC_SUBMISSIONS.format(cik), headers=ef.HEADERS, timeout=30)
        rec = r.json()["filings"]["recent"]
    except Exception as exc:  # noqa: BLE001 - no report days on the chart
        print("[stock_post] {}: SEC filings failed ({}); no report days".format(f["symbol"], type(exc).__name__))
        return f["reports"]
    filed = []   # (US time) of each 8-K with item 2.02, oldest first
    for form, items, at in zip(rec.get("form") or [], rec.get("items") or [], rec.get("acceptanceDateTime") or []):
        if form == "8-K" and "2.02" in str(items).split(","):
            try:
                filed.append(pd.Timestamp(at).tz_convert("America/New_York"))
            except (TypeError, ValueError):
                continue
    filed.sort()
    dates, closes = f["chart"]["dates"], f["chart"]["close"]
    out = []
    for h in hist:
        # the first 8-K filed after the quarter's end (a second one for it is a correction)
        et = next((t for t in filed if 0 < (t.date() - h["end"]).days <= 100), None)
        if et is None:
            continue
        after = (et.hour, et.minute) >= (16, 0)
        i = next((j for j, d in enumerate(dates) if (d > et.date() if after else d >= et.date())), None)
        if not i or (dates[i] - et.date()).days > 5:   # not in the chart (or a gap in it)
            continue
        a, b = closes[i], closes[i - 1]
        pct = (a / b - 1) * 100 if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b else None
        out.append({"filed": et.date(), "day": dates[i], "index": i, "pct": pct, "end": h["end"],
                    "beat": h["surprise"] > 0 if h["surprise"] else None})
    print("[stock_post] {} report days: {}".format(f["symbol"], ", ".join(
        "{} ({})".format(x["day"], _pct(x["pct"])) for x in out) or "none in the chart"))
    f["reports"] = out
    return out


def _moves_line(f: Dict) -> Optional[str]:
    """'• ราคาหุ้นวันแรกหลังประกาศงบ 4 ครั้งล่าสุด: ขยับเฉลี่ย ±5.2% (+3.1%, -8.3%, ...)' (newest
    first): how far the price moved on each report's first session."""
    rs = [r for r in report_days(f) if r["pct"] is not None][-4:]
    if len(rs) < 2:
        return None
    avg = sum(abs(r["pct"]) for r in rs) / len(rs)
    return "• ราคาหุ้นวันแรกหลังประกาศงบ {} ครั้งล่าสุด: ขยับเฉลี่ย ±{:.1f}% ({})".format(
        len(rs), avg, ", ".join(_pct(r["pct"]) for r in reversed(rs)))


def _preview_hook(f: Dict, nxt: Dict) -> str:
    """The hook without the AI: tonight's report and the expected change from a year ago
    (else the EPS record). The date is in the date line under it."""
    b, ya = f["beats"], year_ago(f, nxt)
    hook = "{} {}คืนนี้".format(f["symbol"], _TH_REPORT)   # "<T> reports tonight"
    if ya["eps_pct"] is not None:
        hook += ": นักวิเคราะห์คาด EPS {} จาก{}".format(_pct(ya["eps_pct"]), _TH_YEAR_AGO)
    elif b and b["beat"]:
        hook += ": EPS สูงกว่าตัวเลขคาดการณ์ {} จาก {} ไตรมาสล่าสุด".format(b["beat"], b["of"])
    return hook


# --- results (jobs/results_post.py: a company that has just reported) -------------------
_RESULTS_ICON = "\U0001f4e2"                                # loudspeaker: the results' date line


def results_line(symbol: str, end) -> str:
    """'📢 <series> <TICKER> | ไตรมาสสิ้นสุด <date>': one post per company and quarter."""
    return "{} {} {} | ไตรมาสสิ้นสุด {}".format(_RESULTS_ICON, config.RESULTS_SERIES,
                                              re.sub(r"\.BK$", "", symbol.upper()), _th_short(end))


def reaction(f: Dict, rep: Dict) -> Optional[Dict]:
    """The share price since the report: {"base" (the last close before it), "price",
    "pct", "ext" (True: a pre / after-market price)}, None when there's no price after it
    yet. rep: {"date", "at", "quote" (Yahoo's quote: its pre / post-market price)}."""
    w = report_when(f, {"at": rep.get("at")})
    dates, closes = f["chart"]["dates"], f["chart"]["close"]
    # before the open: the close the day before is the last one without the news; after the
    # close (or no set time): that day's own close
    cut = rep["date"] if (w and w["side"] == "before") else rep["date"] + timedelta(days=1)
    before = [(d, c) for d, c in zip(dates, closes) if d < cut and isinstance(c, (int, float))]
    if not before:
        return None
    base_day, base = before[-1]
    price, ext = (closes[-1], False) if dates[-1] > base_day else (None, False)
    q, at = rep.get("quote") or {}, rep.get("at")
    for p, t in (("postMarketPrice", "postMarketTime"), ("preMarketPrice", "preMarketTime")):
        stamp = q.get(t)
        if (isinstance(q.get(p), (int, float)) and isinstance(stamp, (int, float))
                and stamp > (q.get("regularMarketTime") or 0)
                and (at is None or datetime.fromtimestamp(stamp, timezone.utc) > at)):
            price, ext = q[p], True
            break
    if price is None or not base:
        return None
    return {"base": base, "price": price, "pct": (price / base - 1) * 100, "ext": ext}


def result_lines(f: Dict, rep: Dict) -> Tuple[str, List[str]]:
    """(section title, lines) of a report that is out: EPS against the estimate, the
    quarter's revenue and profit (when Yahoo's chart has that quarter), the share price
    since the report and the EPS record."""
    cur, rc = f["currency"], f.get("report_currency") or f["currency"]
    h = f["eps_hist"][-1]
    side = "สูงกว่า" if h["surprise"] > 0 else "ต่ำกว่า" if h["surprise"] < 0 else "เท่ากับ"   # above / below / on
    a_s, e_s = _eps_pair(h["actual"], h["estimate"], rc)
    rows = ["{} EPS จริง {} {}ตัวเลขคาดการณ์ {} ({})".format(
        _mark(h["surprise"]), a_s, side, e_s, _pct(h["surprise"]))]
    q = f["quarter"]
    if q and q.get("revenue") and f.get("fin_end") == h["end"]:
        rows.append("• รายได้ไตรมาสนี้ {}{}".format(
            _big(q["revenue"], rc), " · กำไรสุทธิ {} · อัตรากำไรสุทธิ {}%".format(_big(q["earnings"], rc), _x(q["margin"]))
            if q.get("earnings") is not None else ""))
    rx = reaction(f, rep)
    if rx:
        rows.append("• ราคาหุ้นหลังประกาศงบ {} ({} จากราคาปิดก่อนประกาศงบ {}){}".format(
            _money(rx["price"], cur), _pct(rx["pct"]), _money(rx["base"], cur),
            " · ราคาซื้อขายนอกเวลาทำการ" if rx["ext"] else ""))   # "pre / after-market price"
    b = f["beats"]
    if b:
        rows.append("• EPS สูงกว่าตัวเลขคาดการณ์ {} จาก {} ไตรมาสล่าสุด".format(b["beat"], b["of"]))
    rows += _record_lines(f)[1:]
    return _TH_RESULTS, rows   # the quarter is in the date line above


def _results_hook(f: Dict) -> str:
    """The hook without the AI: EPS against the estimate."""
    h = f["eps_hist"][-1]
    rc = f.get("report_currency") or f["currency"]
    return "{} ประกาศงบแล้ว: EPS {} {}ตัวเลขคาดการณ์ {}".format(
        f["symbol"], _money(h["actual"], rc), "สูงกว่า" if h["surprise"] > 0 else "ต่ำกว่า" if h["surprise"] < 0
        else "เท่ากับ", _pct(h["surprise"]))


def eps_groups(f: Dict, nxt: Optional[Dict] = None) -> List[Dict]:
    """The card's EPS chart: the last 4 quarters (actual, estimate, beat) oldest first,
    then the coming quarter's estimate (a preview) -- or, after a report, the newest
    quarter marked."""
    hist = f.get("eps_hist", [])[-4:]
    out = [{"label": _th_month(h["end"]), "actual": h["actual"], "estimate": h["estimate"],
            "beat": h["surprise"] > 0 if h["surprise"] else None} for h in hist]
    if nxt and nxt.get("eps_avg") is not None:
        out.append({"label": "ไตรมาสนี้", "actual": None, "estimate": nxt["eps_avg"], "beat": None, "hot": True})
    elif not nxt and out:
        out[-1]["hot"] = True
    return out


def _card(f: Dict, facts: Dict, nxt: Optional[Dict] = None, rep: Optional[Dict] = None) -> Optional[object]:
    """The post's card. `nxt`: an earnings preview's, `rep`: a results post's (both: the
    price chart next to an EPS chart, the report's tiles first)."""
    cur, fd, c = f["currency"], f["fund"], f["chart"]
    rc = f.get("report_currency") or cur
    earn = bool(nxt or rep)
    every = 3 if earn else 2   # a half-width chart: a month label every 3 months
    ticks, seen = [], set()
    for i, d in enumerate(c["dates"]):
        if (d.year, d.month) not in seen:
            seen.add((d.year, d.month))
            if i > 8 and d.month % every == c["dates"][-1].month % every:
                ticks.append((i, ai._TH_MONTHS[d.month - 1] + (" {}".format((d.year + 543) % 100) if d.month == 1 else "")))
    digits = 0 if f["close"] >= 100 else 2
    sma = "{} วัน" if earn else _TH_SMA   # "50 วัน" in the half-width legend
    chart = {"series": [{"name": _TH_PRICE, "values": c["close"], "color": "#5b8def", "width": 5, "area": True},
                        {"name": sma.format(50), "values": c["sma50"], "color": "#e08020", "width": 3.5},
                        {"name": sma.format(200), "values": c["sma200"], "color": "#c25bd9", "width": 3.5}],
             "ticks": ticks, "fmt": lambda v: _money(v, cur, digits)}
    if earn:   # the past reports on the price, coloured like the EPS bars beside it
        chart["marks"] = [(r["index"], {True: post_card._GREEN, False: post_card._RED}.get(r["beat"], "#c6d3f5"))
                          for r in report_days(f)]
        chart["marks_label"] = _TH_REPORT_DAY
    eps = None
    groups = eps_groups(f, nxt) if earn else []
    if len(groups) >= 2:
        eps = {"groups": groups, "fmt": lambda v: _money(v, rc, 2 if abs(v) < 1000 else 0),
               "legend": [("#34d399", "สูงกว่าคาด"), ("#fb7185", "ต่ำกว่าคาด")],   # "beat", "missed"
               "est_label": "คาดการณ์"}                                              # "estimate"
    span = f["hi52"] - f["lo52"]
    rng = {"pos": (f["close"] - f["lo52"]) / span if span else 0.5, "low": _money(f["lo52"], cur),
           "high": _money(f["hi52"], cur), "lo_label": _TH_LOW52, "hi_label": _TH_HIGH52}
    years = facts["years"]

    def tile(name, key, fmt, unit=""):
        p = fd.get(key) or {}
        if p.get("current") is None:
            return None
        a = p.get("avg5")
        return (name, fmt(p["current"]) + unit, _TH_AVG.format(years, fmt(a) + unit) if a is not None else "")
    # Negative equity: one tile saying so where P/BV would be, instead of P/BV, ROE and
    # D/E silently missing (they mean nothing then).
    neg = (_TH_NEG_TILE if fd.get("negative_equity") else None)
    g = f["growth"]
    grow = (("รายได้ปีงบ {}".format(g["year"]), _pct(g["rev_pct"]), "เทียบกับปีก่อน")   # "revenue FY", "vs the year before"
            if g and g.get("rev_pct") is not None else None)
    lead = [tile("P/E", "pe", _x, "x"), tile("P/BV", "pbv", _x, "x") or neg, tile("FCF Yield", "fcf_yield", _x, "%")]
    rest = [tile("ROE", "roe", _x, "%"), tile("D/E", "de", lambda v: _x(v, 2), "x")]
    # a preview has two report tiles first and room for 6: revenue growth before ROE and
    # D/E there, so it is not the one cut
    tiles = [t for t in (lead + [grow] + rest if earn else lead + rest + [grow]) if t]
    series, date_text = config.STOCK_SERIES, "{} {}".format(_TH_CLOSE, ai.th_date(f["date"]))
    b = f["beats"]
    marks = [h["surprise"] > 0 if h["surprise"] else None for h in f.get("eps_hist", [])[-4:]]
    beat_tile = (("EPS สูงกว่าคาด", "{}/{}".format(b["beat"], b["of"]), "ไตรมาสล่าสุด", marks)   # "beat the estimate"
                 if b else None)
    if nxt:   # an earnings preview: the report day (and side of the session) on top, its tiles first
        w = report_when(f, nxt)
        series = config.EARNINGS_SERIES
        date_text = "{} {}{}".format(_TH_REPORT, ai.th_date(nxt["date"]), " · " + _TH_SIDE[w["side"]][2] if w else "")
        first = []
        if nxt.get("eps_avg") is not None:
            ya = year_ago(f, nxt)
            first.append(("คาด EPS ไตรมาสนี้", _money(nxt["eps_avg"], rc),
                          "{} จากปีก่อน".format(_pct(ya["eps_pct"])) if ya["eps_pct"] is not None   # "from a year ago"
                          else "ค่าเฉลี่ยนักวิเคราะห์"))  # "analysts' average"
        tiles = first + [t for t in (beat_tile,) if t] + tiles
    elif rep:   # a report that is out: EPS against the estimate, the price since
        h = f["eps_hist"][-1]
        series, date_text = config.RESULTS_SERIES, "{} {}".format(_TH_REPORT, ai.th_date(rep["date"]))
        a_s, e_s = _eps_pair(h["actual"], h["estimate"], rc)
        first = [("EPS จริง", a_s, "คาด {} · {}".format(e_s, _pct(h["surprise"])))]
        if beat_tile:
            first.append(beat_tile)
        rx = reaction(f, rep)
        if rx:
            first.append(("ราคาหลังประกาศงบ", _pct(rx["pct"]), "จากราคาปิดก่อนงบ"))   # "price since", "from the close before"
        tiles = first + tiles
    sector = _SECTOR_TH.get(f["sector"], f["sector"])
    name_line = " · ".join(x for x in (f["name"], sector) if x)
    src = "Yahoo Finance"
    if fd.get("statement_date"):
        src += " · งบถึง " + _th_short(datetime.strptime(fd["statement_date"], "%Y-%m-%d").date())
    return post_card.stock_card(series, date_text,
                                f["symbol"], name_line, _money(f["close"], cur), f["day_pct"],
                                "{:.2f}%".format(abs(f["day_pct"])) if f["day_pct"] is not None else "-",
                                chart, rng, tiles, src, eps=eps)


def _tags(items, most: int, tags: List[str]) -> None:
    n = 0
    for t in items or []:
        t = "#" + re.sub(r"[\s#.]+", "", str(t))
        if n < most and len(t) > 1 and t.lower() not in [x.lower() for x in tags]:
            tags.append(t)
            n += 1


def _th_and(items: List[str]) -> str:
    """"a b และc": a Thai list."""
    return items[0] if len(items) < 2 else " ".join(items[:-1]) + " และ" + items[-1]


def build_post(symbol: str, with_ai: bool = True, with_card: bool = True, nxt: Optional[Dict] = None,
               rep: Optional[Dict] = None) -> Dict:
    """The post. `nxt` (next_report's answer): an earnings preview instead, for a company
    reporting soon (jobs/earnings_post.py): the report's section first, its own date line.
    `rep` ({"date", "at", "quote"}): a results post (jobs/results_post.py) for a company
    whose report is out and in Yahoo's EPS record."""
    f = gather(symbol)
    facts = fact_lines(f, beats=not (nxt or rep), fwd=bool(nxt or rep), quarter=not rep)
    heads = _headlines(f) if with_ai else []
    print("[stock_post] {} {} | {} headline(s)".format(f["symbol"], f["name"], len(heads)))
    icon, lead, got = _ICON, None, {}
    if nxt:
        icon, lead = _PREVIEW_ICON, preview_lines(f, nxt)
        extra = ("This post goes up before {s} reports its quarterly results tonight (Thai time). The date "
                 "line under the hook already gives the day: the hook must NOT repeat the date or say the "
                 "weekday. It says that {s} reports tonight and gives the most notable fact of the report "
                 "section in DATA: the analysts' expected change from the same quarter a year ago, or the EPS "
                 "record against the estimates. The analysts' averages are facts to quote as numbers.").format(
                     s=f["symbol"])
        if with_ai:
            got = _ask_ai(f, facts, heads, [lead[0]] + lead[1], extra)
    elif rep:
        icon, lead = _RESULTS_ICON, result_lines(f, rep)
        extra = ("This post goes up after {s} reported its quarterly results. The hook gives the result: "
                 "EPS against the analysts' estimate (from DATA), or the share price move since the report. "
                 "\"news\": the results, the company's outlook / guidance and what management said, from the "
                 "headlines.").format(s=f["symbol"])
        if with_ai:
            got = _ask_ai(f, facts, heads, [lead[0]] + lead[1], extra)
    elif with_ai:
        got = _ask_ai(f, facts, heads)
    cur = f["currency"]
    hook = got.get("hook") or (_preview_hook(f, nxt) if nxt else _results_hook(f) if rep else
                               "{} {} {} จากจุดสูงสุดรอบ 52 สัปดาห์".format(   # "<T> <price> <x%> from its 52-week high"
                                   f["symbol"], _money(f["close"], cur), _pct(f["from_hi"])))
    sector = _SECTOR_TH.get(f["sector"], f["sector"])
    company = "\U0001f3e2 {}{}".format(f["name"], " · {} ({})".format(sector, f["industry"]) if sector else "")
    line = (preview_line(f, nxt) if nxt else results_line(f["symbol"], f["eps_hist"][-1]["end"]) if rep
            else date_line(f))
    fd = f["fund"]
    src = "Yahoo Finance"
    if fd.get("statement_date"):
        src = _TH_SRC.format(_th_short(datetime.strptime(fd["statement_date"], "%Y-%m-%d").date()))
    pubs = []
    for h in heads:
        if h["publisher"] and h["publisher"] not in pubs:
            pubs.append(h["publisher"])
    sources = "\U0001f4f0 {}: {}".format(ai._TH_SOURCES, src + (" · ข่าว " + ", ".join(pubs[:3])
                                                                 if got.get("news") and pubs else ""))
    tags, own = [], (config.EARNINGS_TAGS if nxt else config.RESULTS_TAGS if rep else config.STOCK_TAGS).split()
    _tags(own[:1], 1, tags)       # #ข่าวการลงทุน (a preview: #ประกาศงบ) first
    _tags([f["symbol"].split(".")[0]], 1, tags)
    _tags(got.get("hashtags"), 3, tags)
    _tags(own[1:], 4, tags)
    _tags(got.get("hashtags_en"), 3, tags)

    sections = [("\U0001f4cd " + _TH_SITUATION, facts["situation"]),
                ("\U0001f4b0 " + _TH_VALUE.format(facts["years"]), facts["value"]),
                ("\U0001f4ca " + _TH_FUND, facts["fund"])]
    if got.get("news"):
        sections.append(("\U0001f4f0 " + _TH_NEWS, ["• " + n for n in got["news"]]))
    short = dict(zip([t for t, _ in sections], [_TH_SHORT[k] for k in ("situation", "value", "fund", "news")]))
    if lead:   # the coming report (the results) first: its lines open the Threads post
        sections.insert(0, (("\U0001f4cb " if rep else "\U0001f5d3️ ") + lead[0], lead[1]))
    elif fd.get("next_earnings"):
        d = datetime.strptime(fd["next_earnings"], "%Y-%m-%d").date()
        sections.append(("\U0001f4c5 {}: {}{}".format(_TH_NEXT, ai.th_date(d),
                                                       " (คาดการณ์)" if fd.get("earnings_estimate") else ""), []))

    head = [icon + " " + hook, ai._SEP, line, company] + ([got["about"]] if got.get("about") else [])
    fb = list(head)
    for title, rows in sections:
        if rows or title.startswith("\U0001f4c5"):
            fb += [ai._SEP, title] + rows
    fb += [ai._SEP, "\U0001f514 " + ai._TH_FOLLOW, "⚠️ " + _TH_DISCLAIMER, sources, ai._SEP, " ".join(tags)]

    topic = ai.topic_tag(config.STOCK_THREADS_TOPIC)
    first = list(sections[0][1])   # the price lines (a preview: the report's lines)
    more = [short[t] for t, r in sections[1:] if r and t in short]   # only what the replies hold
    tail = (["", "\U0001f447 " + _TH_MORE.format(_th_and(more))] if more else []) + ([topic] if topic else [])
    sit = list(first)
    while sit and ai._tlen("\n".join([icon + " " + hook, "", line, company, ""] + sit + tail)) > ai._THREADS_MAX:
        sit.pop()   # the lines that don't fit open the replies
    main = ai._cut("\n".join([icon + " " + hook, "", line, company, ""] + sit + tail), ai._THREADS_MAX)
    blocks = [ai._cut("\n".join([t] + r), ai._THREADS_MAX) for t, r in sections[1:] if r or t.startswith("\U0001f4c5")]
    rest = first[len(sit):]
    if got.get("about") or rest:
        blocks.insert(0, "\n".join(([got["about"]] if got.get("about") else []) + rest))
    end = "\n".join(["\U0001f514 " + ai._TH_OUTRO, "⚠️ " + _TH_DISCLAIMER, sources])
    blocks.append(ai.tag_line(ai._cut(end, ai._THREADS_MAX), ([topic] if topic else []) + tags))
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks), "line": line,
            "model": got.get("model"), "image": _card(f, facts, nxt, rep) if with_card else None}


# --market: the stock's market, so --ticker is the code the exchange shows (7203,
# not 7203.T). key: (name in the workflow's list, Yahoo suffixes); with two
# suffixes, the first one Yahoo has prices for (Korea: KOSPI .KS / KOSDAQ .KQ,
# Taiwan: TWSE .TW / TPEx .TWO); China's comes from the code (see yahoo_ticker).
MARKETS = {
    "us": ("US", ()),
    "th": ("Thailand", (".BK",)),
    "jp": ("Japan", (".T",)),
    "hk": ("Hong Kong", (".HK",)),
    "cn": ("China", (".SS", ".SZ")),
    "kr": ("South Korea", (".KS", ".KQ")),
    "tw": ("Taiwan", (".TW", ".TWO")),
}
_SUFFIX = re.compile(r"\.(?:{})$".format("|".join(sorted(
    {s[1:] for _, ss in MARKETS.values() for s in ss}, key=len, reverse=True))))


def market_key(text: str) -> str:
    """'Hong Kong', 'hk', 'HONGKONG' -> 'hk'. Raises ValueError for another."""
    t = re.sub(r"[\s_-]", "", (text or "us").lower())
    for key, (name, _) in MARKETS.items():
        if t in (key, name.lower().replace(" ", "")):
            return key
    raise ValueError("unknown market {!r} (one of: {})".format(
        text, ", ".join(n for n, _ in MARKETS.values())))


def yahoo_ticker(text: str, market: str = "us") -> str:
    """The Yahoo ticker of a code typed for a market: ('7203', 'jp') -> 7203.T,
    ('700', 'hk') -> 0700.HK, ('600519', 'cn') -> 600519.SS, ('000001', 'cn') ->
    000001.SZ, ('BRK.B', 'us') -> BRK-B, ('PTT', 'th') -> PTT.BK. A prefix is dropped
    ('$NVDA', 'NASDAQ:NVDA', 'SET:PTT', 'SH600519'); a code that already ends in one
    of MARKETS' suffixes (PTT.BK, 0700.HK) is used as typed, whatever the market.
    Raises ValueError for a code the market's tickers can't be."""
    key = market_key(market)
    s = re.sub(r"\s+", "", text or "").upper().lstrip("$")
    s = s.rsplit(":", 1)[-1]                     # NASDAQ:NVDA, SET:PTT, TYO:7203
    if not s:
        raise ValueError("no stock code")
    if _SUFFIX.search(s):
        return s
    name, suffixes = MARKETS[key]

    def digits(width: int, most: int) -> str:
        if not s.isdigit() or len(s.lstrip("0")) > most:
            raise ValueError("{} stock codes are numbers of up to {} digits: {!r}".format(name, most, text))
        return s.lstrip("0").zfill(width)

    if key == "us":
        return re.sub(r"[./]", "-", s)            # BRK.B, BRK/B -> BRK-B
    if key == "hk":
        return digits(4, 5) + ".HK"               # 700, 00700 -> 0700.HK
    if key == "cn":
        m = re.fullmatch(r"(SH|SS|SZ)?(\d{6})", s)
        if not m:
            raise ValueError("China stock codes have 6 digits (600519, 000001): {!r}".format(text))
        if m.group(1):
            return m.group(2) + (".SZ" if m.group(1) == "SZ" else ".SS")
        # Shanghai: 6xxxxx shares, 9xxxxx B shares, 5xxxxx funds; the rest Shenzhen
        return m.group(2) + (".SS" if m.group(2)[0] in "659" else ".SZ")
    if key == "kr":
        s = digits(6, 6)                          # 5930 -> 005930
    if key == "tw" and s.isdigit():
        s = s.zfill(4)                            # 50 -> 0050; 2330, 00878 as typed
    if len(suffixes) == 1:
        return s + suffixes[0]
    # Yahoo keeps an old copy under the other suffix of some stocks (EcoPro BM, a
    # KOSDAQ stock, also as 247540.KS: last traded July 2024, a different price):
    # the listing that traded last is the stock's
    times = {suf: _last_trade(s + suf) for suf in suffixes}
    best = max(suffixes, key=lambda suf: times[suf])
    return s + (best if times[best] else suffixes[0])


def _last_trade(symbol: str) -> int:
    """Yahoo's time of the symbol's last trade (Unix seconds); 0 if it has none."""
    try:
        resp = fetch_data._get(fetch_data.CHART_URL.format(symbol=symbol),
                               params={"range": "5d", "interval": "1d"},
                               headers=fetch_data.HEADERS, timeout=30)
        if resp.status_code != 200:
            return 0
        meta = ((resp.json().get("chart") or {}).get("result") or [{}])[0].get("meta") or {}
        return int(meta.get("regularMarketTime") or 0)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OSError):
        return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ticker", required=True,
                    help="the stock's code: NVDA, BRK.B, PTT, 7203, 700 ... (with --market), "
                         "or a Yahoo ticker: PTT.BK, 0700.HK")
    ap.add_argument("--market", default="us",
                    help="the stock's market: " + ", ".join(
                        "{} ({})".format(k, n) for k, (n, _) in MARKETS.items()) + "; default us")
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true", help="post even if this stock's post is already up")
    ap.add_argument("--no-ai", action="store_true", help="numbers only (no Gemini, no headlines)")
    ap.add_argument("--out", help="dry run: also save the card image here")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        symbol = yahoo_ticker(args.ticker, args.market)
    except ValueError as exc:
        print("[stock_post] {}".format(exc))
        return 1
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.&\-=^]{0,14}", symbol):
        print("[stock_post] not a ticker: {!r}".format(args.ticker))
        return 1
    if symbol != args.ticker.strip().upper():
        print("[stock_post] {} ({}) -> Yahoo ticker {}".format(
            args.ticker.strip(), MARKETS[market_key(args.market)][0], symbol))
    try:
        post = build_post(symbol, with_ai=not args.no_ai)
    except (RuntimeError, ValueError, KeyError) as exc:
        print("[stock_post] can't write the post: {}".format(exc))
        return 1
    print("[stock_post] AI: {} | image: {}".format(post["model"] or "none (numbers only)",
                                                   post["image"] or "none (text only)"))
    if args.dry_run:
        if args.out and post["image"]:
            shutil.copyfile(post["image"], args.out)
            print("[stock_post] card saved: {}".format(args.out))
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    todo, failed = fb_post.platforms(args.force, post["line"])
    if not todo:
        print("[stock_post] nothing to post")
        return 1 if failed else 0
    return 1 if fb_post.publish(todo, post["facebook"], post["threads"], post["model"],
                                image=post["image"]) or failed else 0


if __name__ == "__main__":
    sys.exit(main())
