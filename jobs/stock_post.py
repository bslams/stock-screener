"""On demand: a post about one stock (--ticker) for the Facebook Page and
Threads: its price situation, valuation and fundamentals, facts only.

Run by .github/workflows/stock_post.yml (workflow_dispatch, input "ticker").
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
    Hong Kong, 600519.SS / 002594.SZ China). The price is in the currency the shares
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
jobs/earnings_post.py instead: the coming report first (its day, the analysts' EPS /
revenue averages, EPS against the estimate in the last 4 quarters), its own date
line ("📅 <EARNINGS_SERIES> <TICKER> | ประกาศงบ <date>") and card label.

Usage:
    python -m jobs.stock_post --ticker NVDA --dry-run        # only print it
    python -m jobs.stock_post --ticker NVDA --dry-run --out card.png
    python -m jobs.stock_post --ticker PTT.BK                # Thai stocks: Yahoo's .BK ticker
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
_TH_PRICE = "ราคาปิด"                                  # legend: the close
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


def _summary(symbol: str, modules: str = "price,assetProfile,summaryDetail,earnings,earningsHistory") -> Dict:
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
        "eps_hist": eps_hist,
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


def fact_lines(f: Dict, beats: bool = True) -> Dict[str, List[str]]:
    """The post's numbers as Thai lines, by section (all written by code). `beats`: False leaves
    out the EPS beat count (an earnings preview lists each quarter instead)."""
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
    q = f["quarter"]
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


def preview_lines(f: Dict, nxt: Dict) -> Tuple[str, List[str]]:
    """(section title, lines) of the coming report: the analysts' averages for the
    quarter and EPS against the estimate in the last 4 reported quarters (in the
    currency the company reports in)."""
    cur = f.get("report_currency") or f["currency"]
    title = "{} {}{}".format(_TH_REPORT, ai.th_date(nxt["date"]),
                             " ({})".format(_TH_DATE_EST) if nxt.get("estimate") else "")
    rows = []
    if nxt.get("eps_avg") is not None:
        s = "• นักวิเคราะห์คาด EPS ไตรมาสนี้ {}".format(_money(nxt["eps_avg"], cur))   # "analysts expect EPS"
        if nxt.get("eps_low") is not None and nxt.get("eps_high") is not None:
            s += " (ช่วงคาดการณ์ {}–{})".format(_money(nxt["eps_low"], cur), _money(nxt["eps_high"], cur))
        rows.append(s)
    if nxt.get("rev_avg"):
        rows.append("• นักวิเคราะห์คาดรายได้ไตรมาสนี้ {}".format(_big(nxt["rev_avg"], cur)))
    for h in reversed(f.get("eps_hist", [])[-4:]):
        rows.append("• ไตรมาสสิ้นสุด {}: EPS จริง {} · คาดการณ์ {} ({}คาด {})".format(  # "quarter ended: actual / estimate"
            _th_short(h["end"]), _money(h["actual"], cur), _money(h["estimate"], cur),
            "สูงกว่า" if h["surprise"] >= 0 else "ต่ำกว่า", _pct(h["surprise"])))     # "above / below the estimate"
    return title, rows


def _preview_hook(f: Dict, nxt: Dict) -> str:
    """The hook without the AI: the report day and the EPS record."""
    b = f["beats"]
    hook = "{} {} {}".format(f["symbol"], _TH_REPORT, ai.th_date(nxt["date"]))
    if b and b["beat"]:
        hook += ": EPS สูงกว่าตัวเลขคาดการณ์ {} จาก {} ไตรมาสล่าสุด".format(b["beat"], b["of"])
    return hook


def _card(f: Dict, facts: Dict, nxt: Optional[Dict] = None) -> Optional[object]:
    cur, fd, c = f["currency"], f["fund"], f["chart"]
    ticks, seen = [], set()
    for i, d in enumerate(c["dates"]):
        if (d.year, d.month) not in seen:
            seen.add((d.year, d.month))
            if i > 8 and d.month % 2 == c["dates"][-1].month % 2:
                ticks.append((i, ai._TH_MONTHS[d.month - 1] + (" {}".format((d.year + 543) % 100) if d.month == 1 else "")))
    digits = 0 if f["close"] >= 100 else 2
    chart = {"series": [{"name": _TH_PRICE, "values": c["close"], "color": "#5b8def", "width": 5, "area": True},
                        {"name": _TH_SMA.format(50), "values": c["sma50"], "color": "#e08020", "width": 3.5},
                        {"name": _TH_SMA.format(200), "values": c["sma200"], "color": "#c25bd9", "width": 3.5}],
             "ticks": ticks, "fmt": lambda v: _money(v, cur, digits)}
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
    tiles = [t for t in (lead + [grow] + rest if nxt else lead + rest + [grow]) if t]
    series, date_text = config.STOCK_SERIES, "{} {}".format(_TH_CLOSE, ai.th_date(f["date"]))
    if nxt:   # an earnings preview: the report day on top, the EPS record first
        series, date_text = config.EARNINGS_SERIES, "{} {}".format(_TH_REPORT, ai.th_date(nxt["date"]))
        first = []
        if nxt.get("eps_avg") is not None:
            first.append(("คาด EPS ไตรมาสนี้", _money(nxt["eps_avg"], f.get("report_currency") or cur),
                          "ค่าเฉลี่ยนักวิเคราะห์"))  # "analysts' average"
        b = f["beats"]
        if b:
            first.append(("EPS สูงกว่าคาด", "{}/{}".format(b["beat"], b["of"]), "ไตรมาสล่าสุด"))  # "beat the estimate"
        tiles = first + tiles
    sector = _SECTOR_TH.get(f["sector"], f["sector"])
    name_line = " · ".join(x for x in (f["name"], sector) if x)
    src = "Yahoo Finance"
    if fd.get("statement_date"):
        src += " · งบถึง " + _th_short(datetime.strptime(fd["statement_date"], "%Y-%m-%d").date())
    return post_card.stock_card(series, date_text,
                                f["symbol"], name_line, _money(f["close"], cur), f["day_pct"],
                                "{:.2f}%".format(abs(f["day_pct"])) if f["day_pct"] is not None else "-",
                                chart, rng, tiles, src)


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


def build_post(symbol: str, with_ai: bool = True, with_card: bool = True, nxt: Optional[Dict] = None) -> Dict:
    """The post. `nxt` (next_report's answer): an earnings preview instead, for a company
    reporting soon (jobs/earnings_post.py): the report's section first, its own date line."""
    f = gather(symbol)
    facts = fact_lines(f, beats=not nxt)
    heads = _headlines(f) if with_ai else []
    print("[stock_post] {} {} | {} headline(s)".format(f["symbol"], f["name"], len(heads)))
    icon, lead, got = _ICON, None, {}
    if nxt:
        icon, lead = _PREVIEW_ICON, preview_lines(f, nxt)
        extra = ("This post goes up before {s} reports its quarterly results on {th}. The hook must say "
                 "that {s} reports on that day (written as \"{th}\") and add the most notable fact of the EPS "
                 "record or the analysts' estimate in DATA. The analysts' averages are facts to quote as "
                 "numbers.").format(s=f["symbol"], th=ai.th_date(nxt["date"]))
        if with_ai:
            got = _ask_ai(f, facts, heads, [lead[0]] + lead[1], extra)
    elif with_ai:
        got = _ask_ai(f, facts, heads)
    cur = f["currency"]
    hook = got.get("hook") or (_preview_hook(f, nxt) if nxt else "{} {} {} จากจุดสูงสุดรอบ 52 สัปดาห์".format(
        f["symbol"], _money(f["close"], cur), _pct(f["from_hi"])))   # "<T> <price> <x%> from its 52-week high"
    sector = _SECTOR_TH.get(f["sector"], f["sector"])
    company = "\U0001f3e2 {}{}".format(f["name"], " · {} ({})".format(sector, f["industry"]) if sector else "")
    line = preview_line(f, nxt) if nxt else date_line(f)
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
    tags, own = [], (config.EARNINGS_TAGS if nxt else config.STOCK_TAGS).split()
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
    if lead:   # the coming report first (its lines open the Threads post)
        sections.insert(0, ("\U0001f5d3️ " + lead[0], lead[1]))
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
            "model": got.get("model"), "image": _card(f, facts, nxt) if with_card else None}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ticker", required=True, help="Yahoo ticker: NVDA, BRK-B, PTT.BK ...")
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true", help="post even if this stock's post is already up")
    ap.add_argument("--no-ai", action="store_true", help="numbers only (no Gemini, no headlines)")
    ap.add_argument("--out", help="dry run: also save the card image here")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    symbol = args.ticker.strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-=^]{0,14}", symbol):
        print("[stock_post] not a ticker: {!r}".format(args.ticker))
        return 1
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
