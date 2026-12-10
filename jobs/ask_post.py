"""Answer an investor's question with real market history and post the answer
to the Facebook Page and to Threads (on demand: the question is the input).

Run by .github/workflows/ask_post.yml (Actions -> Ask Post -> Run workflow, with
the question), or locally:
    python -m jobs.ask_post --question "How do gold and the US dollar move together over 20 years?" --dry-run

How a question is answered:
  1. Gemini turns the question (Thai or English) into a plan the code can
     compute: one of the analyses below, the assets (from ASSETS, or a Yahoo
     ticker such as NVDA or PTT.BK) and how many years to look back. A question
     that price history can't answer ("why did gold rise?") gets no post: the
     job prints why and exits 1. --analysis / --assets / --years skip this step.
  2. Yahoo Finance daily closes (jobs/proof_post.closes), sessions before the
     post's (Thai) date only, cut to the years asked for (or all the history the
     assets share; the method says when the data starts later than asked).
  3. The code computes every number of the post:
       correlation  (2 assets)   how two assets move together: correlation of
                                 monthly and weekly changes, by 5-year period and
                                 by year, what the first does in the months the
                                 second falls / rises, the years that broke the rule;
       compare      (2-5 assets) return, yearly average, volatility, worst fall,
                                 best / worst year, share of years up;
       drawdown     (1 asset)    the falls of at least N% below a high: how often,
                                 how deep, how long to the bottom and back;
       seasonality  (1 asset)    the average change and share of years up by
                                 calendar month.
  4. Gemini writes the hook, insights, takeaway and question from those numbers
     (jobs/proof_post.ask_ai: a line with a number that isn't in the analysis is
     dropped), in the proof post's layout, with a card image.

The series line is "🧮 <ASK_SERIES>" (no date); a post with it made on the same
Thai day is a repeat (use --force to post a second question that day).

Usage:
    python -m jobs.ask_post --question "..."             # plan, write and publish
    python -m jobs.ask_post --question "..." --dry-run   # only print it (and make the card)
    python -m jobs.ask_post --question "..." --plan-only # only print the plan (no data, no post)
    python -m jobs.ask_post --analysis correlation --assets gold,dollar --years 20 --dry-run
    python -m jobs.ask_post --list-assets                # the asset names the plan can use
"""
import argparse
import re
import sys
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

from . import ai_news as ai, config, fb_post
from . import outlook_post as op
from . import proof_post as pp

WHO = "ask_post"
_ICON = "\U0001f9ee"  # abacus: the series line ("answered with real data")

# key: (Yahoo symbol, name in the post, English description for the plan, unit, currency, kind)
#   unit: "price" (changes in %), "yield" (changes in percentage points), "points" (changes in points)
#   kind: "stock" (an index or a stock: names market events), "futures", "fx", "crypto", "rate"
ASSETS = {
    "sp500": ("^GSPC", "S&P 500", "S&P 500 index (US large caps)", "price", "USD", "stock"),
    "nasdaq": ("^IXIC", "Nasdaq Composite", "Nasdaq Composite index", "price", "USD", "stock"),
    "nasdaq100": ("^NDX", "Nasdaq 100", "Nasdaq 100 index", "price", "USD", "stock"),
    "dow": ("^DJI", "Dow Jones", "Dow Jones Industrial Average (from 1992)", "price", "USD", "stock"),
    "russell2000": ("^RUT", "Russell 2000", "Russell 2000 index (US small caps)", "price", "USD", "stock"),
    "set50": ("TDEX.BK", "SET50 (กองทุน TDEX)",
              "Thai stock market: the SET50 ETF TDEX.BK, from 2008 (Yahoo has no SET index history)",
              "price", "THB", "stock"),
    "nikkei": ("^N225", "Nikkei 225", "Nikkei 225 index (Japan)", "price", "JPY", "stock"),
    "hangseng": ("^HSI", "Hang Seng", "Hang Seng index (Hong Kong)", "price", "HKD", "stock"),
    "shanghai": ("000001.SS", "Shanghai Composite", "Shanghai Composite index (China, from 1997)", "price", "CNY", "stock"),
    "kospi": ("^KS11", "KOSPI", "KOSPI index (South Korea)", "price", "KRW", "stock"),
    "sensex": ("^BSESN", "Sensex", "BSE Sensex index (India, from 1997)", "price", "INR", "stock"),
    "sti": ("^STI", "Straits Times Index", "Straits Times Index (Singapore)", "price", "SGD", "stock"),
    "jkse": ("^JKSE", "Jakarta Composite", "Jakarta Composite index (Indonesia)", "price", "IDR", "stock"),
    "klse": ("^KLSE", "FTSE Bursa Malaysia KLCI", "FTSE Bursa Malaysia KLCI (Malaysia)", "price", "MYR", "stock"),
    "dax": ("^GDAXI", "DAX", "DAX index (Germany)", "price", "EUR", "stock"),
    "ftse": ("^FTSE", "FTSE 100", "FTSE 100 index (UK)", "price", "GBP", "stock"),
    "eurostoxx": ("^STOXX50E", "Euro Stoxx 50", "Euro Stoxx 50 index (from 2007)", "price", "EUR", "stock"),
    "gold": ("GC=F", "ทองคำ", "gold (COMEX futures, from 2000)", "price", "USD", "futures"),
    "silver": ("SI=F", "แร่เงิน", "silver (futures, from 2000)", "price", "USD", "futures"),
    "platinum": ("PL=F", "แพลทินัม", "platinum (futures, from 1997)", "price", "USD", "futures"),
    "copper": ("HG=F", "ทองแดง", "copper (futures, from 2000)", "price", "USD", "futures"),
    "oil": ("CL=F", "น้ำมันดิบ WTI", "WTI crude oil (futures, from 2000)", "price", "USD", "futures"),
    "brent": ("BZ=F", "น้ำมันดิบ Brent", "Brent crude oil (futures, from 2007)", "price", "USD", "futures"),
    "natgas": ("NG=F", "ก๊าซธรรมชาติ", "natural gas (futures, from 2000)", "price", "USD", "futures"),
    "dollar": ("DX-Y.NYB", "ดัชนีดอลลาร์สหรัฐ (DXY)", "US dollar index DXY (the dollar against 6 currencies)",
               "price", "USD", "fx"),
    "usdthb": ("THB=X", "อัตราแลกเปลี่ยน USD/THB", "USD/THB exchange rate (up = weaker baht, from 2003)",
               "price", "THB", "fx"),
    "usdjpy": ("JPY=X", "อัตราแลกเปลี่ยน USD/JPY", "USD/JPY exchange rate (up = weaker yen, from 1996)", "price", "JPY", "fx"),
    "usdcny": ("CNY=X", "อัตราแลกเปลี่ยน USD/CNY", "USD/CNY exchange rate (up = weaker yuan, from 2001)", "price", "CNY", "fx"),
    "eurusd": ("EURUSD=X", "อัตราแลกเปลี่ยน EUR/USD", "EUR/USD exchange rate (up = stronger euro, from 2003)",
               "price", "USD", "fx"),
    "us10y": ("^TNX", "อัตราผลตอบแทนพันธบัตรรัฐบาลสหรัฐฯ อายุ 10 ปี", "US 10-year Treasury yield", "yield", "USD", "rate"),
    "us30y": ("^TYX", "อัตราผลตอบแทนพันธบัตรรัฐบาลสหรัฐฯ อายุ 30 ปี", "US 30-year Treasury yield", "yield", "USD", "rate"),
    "us3m": ("^IRX", "อัตราผลตอบแทนตั๋วเงินคลังสหรัฐฯ อายุ 3 เดือน",
             "US 3-month Treasury bill yield (follows the Fed's policy rate)", "yield", "USD", "rate"),
    "vix": ("^VIX", "VIX", "VIX, the S&P 500 volatility ('fear') index, from 1990", "points", "USD", "rate"),
    "bitcoin": ("BTC-USD", "Bitcoin", "Bitcoin in US dollars (from 2014)", "price", "USD", "crypto"),
    "ethereum": ("ETH-USD", "Ethereum", "Ethereum in US dollars (from 2017)", "price", "USD", "crypto"),
}
_NOTES = {  # a line of the method for an asset whose numbers need it
    "set50": "ใช้ราคากองทุน TDEX ซึ่งอ้างอิงดัชนี SET50 แทนดัชนี SET เพราะ Yahoo Finance ไม่มีข้อมูลรายวันของดัชนี SET ย้อนหลัง",
    "usdthb": "USD/THB ที่สูงขึ้นหมายถึงเงินบาทอ่อนค่าลง",
    "usdjpy": "USD/JPY ที่สูงขึ้นหมายถึงเงินเยนอ่อนค่าลง",
    "usdcny": "USD/CNY ที่สูงขึ้นหมายถึงเงินหยวนอ่อนค่าลง",
    "eurusd": "EUR/USD ที่สูงขึ้นหมายถึงเงินยูโรแข็งค่าขึ้นเมื่อเทียบกับดอลลาร์สหรัฐ",
    "dollar": "ดัชนีดอลลาร์สหรัฐ (DXY) วัดค่าเงินดอลลาร์เทียบกับ 6 สกุลเงินหลัก ค่าที่สูงขึ้นหมายถึงดอลลาร์แข็งค่า",
}
_SHORT = {"set50": "SET50", "nasdaq": "Nasdaq", "shanghai": "Shanghai", "sti": "STI", "jkse": "JCI", "klse": "KLCI",
          "dollar": "DXY", "usdthb": "USD/THB", "usdjpy": "USD/JPY", "usdcny": "USD/CNY", "eurusd": "EUR/USD",
          "us10y": "ยีลด์ 10 ปี", "us30y": "ยีลด์ 30 ปี", "us3m": "ยีลด์ 3 เดือน"}  # names on the card
_SUFFIX_CUR = {".BK": "THB", ".T": "JPY", ".HK": "HKD", ".SS": "CNY", ".SZ": "CNY", ".L": "GBP", ".DE": "EUR",
               ".PA": "EUR", ".AS": "EUR", ".SI": "SGD", ".KS": "KRW", ".NS": "INR", ".BO": "INR", ".TO": "CAD",
               ".AX": "AUD", ".TW": "TWD"}
_TICKER = re.compile(r"^\^?[A-Z0-9][A-Z0-9.\-=]{0,14}$")
ANALYSES = {"correlation": (2, 2), "compare": (2, 5), "drawdown": (1, 1), "seasonality": (1, 1)}
_MIN_YEARS = {"correlation": 3, "compare": 3, "drawdown": 5, "seasonality": 10}

_TH_METHOD = "\U0001f9ea วิธีวิเคราะห์"                 # "how it was analysed"
_TH_RESULTS = "\U0001f4ca ผลการวิเคราะห์"                # "results"
_TH_LIMITS = "⚠️ ข้อจำกัดของการวิเคราะห์"              # "limits of the analysis"
_TH_TAKE = "\U0001f4a1 ข้อคิดสำหรับนักลงทุน"              # "for the investor"
_TH_FOLLOW = ("ติดตามเพจไว้ มีคำถามเรื่องการลงทุนที่อยากให้เราหาคำตอบด้วยข้อมูลจริง "
              "ส่งมาได้ในคอมเมนต์")                      # "follow; send us your questions in the comments"
_TH_MORE = "วิธีวิเคราะห์ ผลการวิเคราะห์ฉบับเต็ม และบทวิเคราะห์ อยู่ในเธรดด้านล่าง"
_TH_CORR_WHAT = ("ค่าสหสัมพันธ์ (correlation) อยู่ระหว่าง -1 ถึง +1: +1 คือเคลื่อนไหวไปทางเดียวกันเสมอ "
                 "-1 คือสวนทางกันเสมอ และ 0 คือไม่สัมพันธ์กัน")
_TH_NOT_CAUSE = "ค่าสหสัมพันธ์บอกเพียงว่าสองสินทรัพย์เคลื่อนไหวไปด้วยกันหรือไม่ ไม่ได้บอกว่าสิ่งหนึ่งเป็นสาเหตุของอีกสิ่งหนึ่ง"
_TH_FUTURES = "ราคา{} ใช้สัญญาซื้อขายล่วงหน้าที่ใกล้ครบกำหนดที่สุด จึงอาจต่างจากราคาตลาดจริง (spot) เล็กน้อย"
_TH_PRICE_ONLY = "ใช้ราคาซึ่งไม่รวมเงินปันผล ผลตอบแทนจริงของผู้ถือหุ้นและดัชนีหุ้นจึงสูงกว่าตัวเลขในโพสต์นี้"
_TH_CURRENCY = "แต่ละสินทรัพย์คิดในสกุลเงินที่ซื้อขาย ยังไม่ได้ปรับด้วยอัตราแลกเปลี่ยน"

PLAN_PROMPT = """An investor asked the question below. Turn it into an analysis plan that code can compute
from daily price history (Yahoo Finance closes). Return JSON only:
{{"analysis": "correlation" | "compare" | "drawdown" | "seasonality" | "none",
  "assets": ["names from ASSETS below, or {{"ticker": "Yahoo symbol", "name": "company or fund name in English"}}"],
  "years": how many years to look back as a whole number, or null for all the history available,
  "threshold": for "drawdown" only: the size of fall in % (e.g. 10, 20, 30; 20 when the question gives none), else null,
  "question_th": "the question as one clear, natural Thai question for the post (max ~22 words), in standard
                  written Thai; each asset by its [name in the post] from ASSETS, or a ticker's name in
                  English; keep its time span",
  "question_en": "the same question in English",
  "reason": "when analysis is none: why price history can't answer it (one English sentence)"}}
Analyses:
- correlation: how 2 assets move together / against each other (e.g. gold and the dollar, oil and the baht).
  Exactly 2 assets: the one the question is mainly about first, the one it is compared against second.
- compare: which of 2-5 assets did better / riskier over a period (return, volatility, worst fall).
  Price assets only (not yields or VIX).
- drawdown: how often 1 asset fell N% or more, how deep and how long it took to recover. Price assets only.
- seasonality: whether 1 asset has good / bad calendar months. Price assets only.
- none: anything else (why something happened, forecasts, what to buy, company fundamentals, events that
  price history alone can't define, assets not available).
Assets: use a name from ASSETS when one fits. A single stock or ETF: {{"ticker": ..., "name": ...}} with its
Yahoo symbol (US: NVDA, SPY; Thailand: PTT.BK; Japan: 7203.T; Hong Kong: 0700.HK).
ASSETS:
{assets}

QUESTION: {question}
"""


# --- the plan ------------------------------------------------------------------
def asset(item) -> Optional[Dict]:
    """A plan's asset (a name of ASSETS or {"ticker", "name"}) as a dict, or None."""
    if isinstance(item, str) and item.strip().lower() in ASSETS:
        key = item.strip().lower()
        sym, th, en, unit, cur, kind = ASSETS[key]
        return {"key": key, "symbol": sym, "name": th, "short": _SHORT.get(key, th), "en": en, "unit": unit,
                "cur": cur, "kind": kind}
    if isinstance(item, str):
        item = {"ticker": item, "name": ""}
    if not isinstance(item, dict):
        return None
    sym = str(item.get("ticker") or "").strip().upper()
    if not _TICKER.match(sym):
        return None
    for key, a in ASSETS.items():  # a ticker that is one of ASSETS
        if a[0] == sym:
            return asset(key)
    name = re.sub(r"\s+", " ", str(item.get("name") or "")).strip()[:40]
    cur = next((c for suf, c in _SUFFIX_CUR.items() if sym.endswith(suf)), "USD" if "." not in sym else "?")
    return {"key": sym, "symbol": sym, "name": "{} ({})".format(name, sym) if name and name.upper() != sym else sym,
            "short": sym, "en": name or sym, "unit": "price", "cur": cur, "kind": "stock"}


def w(a) -> str:
    """An asset's name (or a text) to put between Thai words: spaced when it has
    Latin letters or digits ("ในเดือนที่ S&P 500 ลดลง"), as is when all Thai
    ("ในเดือนที่ทองคำลดลง")."""
    name = a["name"] if isinstance(a, dict) else a
    lead = " " if re.match(r"[A-Za-z0-9&^(]", name) else ""
    trail = " " if re.search(r"[A-Za-z0-9)%]$", name) or " " in name else ""
    return lead + name + trail


def tidy(text: str) -> str:
    return re.sub(r" {2,}", " ", text).strip()


def big_pc(v: float) -> str:
    """A whole percent with thousands: "+40,491%"."""
    return "{:+,.0f}%".format(v)


def check_plan(raw) -> Tuple[Optional[Dict], str]:
    """(the plan, "") or (None, why it can't be done)."""
    if not isinstance(raw, dict):
        return None, "no plan"
    kind = str(raw.get("analysis") or "").strip().lower()
    if kind not in ANALYSES:
        return None, str(raw.get("reason") or "this question can't be answered from price history").strip()
    items = raw.get("assets") or []
    assets = [asset(x) for x in items] if isinstance(items, list) else []
    if not assets or None in assets:
        return None, "unknown asset in {}".format(items)
    if len({a["symbol"] for a in assets}) != len(assets):
        return None, "the same asset twice: {}".format(items)
    least, most = ANALYSES[kind]
    if not least <= len(assets) <= most:
        return None, "{} takes {}-{} assets, the plan has {}".format(kind, least, most, len(assets))
    if kind != "correlation" and any(a["unit"] != "price" for a in assets):
        return None, "{} needs prices (a yield or the VIX has no return)".format(kind)
    years = raw.get("years")
    try:
        years = int(years) if years not in (None, "", "null") else None
    except (TypeError, ValueError):
        years = None
    if years is not None and not 1 <= years <= 100:
        years = None
    th = raw.get("threshold")
    try:
        th = int(float(th)) if th not in (None, "", "null") else 20
    except (TypeError, ValueError):
        th = 20
    th = min(max(th, 5), 80)
    return {"analysis": kind, "assets": assets, "years": years, "threshold": th,
            "question_th": ai._social_line(raw.get("question_th")) or "",
            "question_en": re.sub(r"\s+", " ", str(raw.get("question_en") or "")).strip()}, ""


def plan_question(question: str) -> Tuple[Optional[Dict], str]:
    key = config.GEMINI_API_KEY
    if not key:
        return None, "GEMINI_API_KEY not set (needed to read the question; or give --analysis and --assets)"
    listing = "\n".join("- {}: {} [name in the post: {}]".format(k, v[2], v[1]) for k, v in ASSETS.items())
    out, model = ai._ask(key, PLAN_PROMPT.format(assets=listing, question=question))
    print("[{}] plan by {}: {}".format(WHO, model, out))
    return check_plan(out)


def default_question(plan: Dict, n_years: int) -> str:
    names = [a["name"] for a in plan["assets"]]
    kind = plan["analysis"]
    if kind == "correlation":
        q = "{}กับ{}เคลื่อนไหวสัมพันธ์กันอย่างไรในช่วง {} ปีที่ผ่านมา".format(w(names[0]), w(names[1]), n_years)
    elif kind == "compare":
        q = "ในช่วง {} ปีที่ผ่านมา {} ให้ผลตอบแทนและความเสี่ยงต่างกันอย่างไร".format(
            n_years, ", ".join(names[:-1]) + " และ " + names[-1])
    elif kind == "drawdown":
        q = "{}เคยลดลงเกิน {}% บ่อยแค่ไหน และใช้เวลาฟื้นตัวนานเท่าไร".format(w(names[0]), plan["threshold"])
    else:
        q = "{}มีเดือนที่มักขึ้นหรือลงเป็นประจำหรือไม่".format(w(names[0]))
    return tidy(q)


# --- numbers -------------------------------------------------------------------
def change(s: pd.Series, unit: str) -> pd.Series:
    """Period changes: % for a price, the difference for a yield / points."""
    return (s.pct_change() * 100 if unit == "price" else s.diff()).dropna()


def ch_txt(v: float, unit: str, nd: int = 1) -> str:
    if unit == "price":
        return pp.pc(v, nd)
    if unit == "yield":
        return "{:+.2f} จุดเปอร์เซ็นต์".format(v)
    return "{:+.1f} จุด".format(v)


def lvl(v: float, unit: str) -> str:
    if unit == "yield":
        return "{:.2f}%".format(v)
    return "{:,.0f}".format(v) if v >= 1000 else "{:,.1f}".format(v) if v >= 10 else "{:,.2f}".format(v)


def r_txt(r: float) -> str:
    return "{:+.2f}".format(r)


def strength(r: float) -> str:
    a = abs(r)
    if a < 0.2:
        return "แทบไม่มีความสัมพันธ์กัน"
    level = "ต่ำ" if a < 0.4 else "ปานกลาง" if a < 0.6 else "สูง" if a < 0.8 else "สูงมาก"
    way = "สวนทางกัน" if r < 0 else "ไปในทิศทางเดียวกัน"
    return "มักเคลื่อนไหว{}ในระดับ{}".format(way, level)


def months_between(a, b) -> int:
    return max(0, int(round((pd.Timestamp(b) - pd.Timestamp(a)).days / 30.44)))


def span_months(a, b) -> str:
    days = (pd.Timestamp(b) - pd.Timestamp(a)).days
    return "{} วัน".format(days) if days < 45 else "{} เดือน".format(months_between(a, b))


def window(mk: pp.Market, plan: Dict) -> Tuple[List[pd.Series], pd.Timestamp, pd.Timestamp, List[str]]:
    """Each asset's closes cut to the plan's years (or the history they share):
    (series, start, end, method lines about a later start)."""
    raw = [mk(a["symbol"]) for a in plan["assets"]]
    end = min(s.index[-1] for s in raw)
    first = max(s.index[0] for s in raw)
    start = first
    notes = []
    if plan["years"]:
        want = end - pd.DateOffset(years=plan["years"])
        if want >= first:
            start = want
        else:
            late = [a for a, s in zip(plan["assets"], raw) if s.index[0] == first][0]
            notes.append("ข้อมูลของ {} เริ่ม {} จึงย้อนหลังได้ไม่ถึง {} ปี".format(
                late["name"], pp.th_day(first), plan["years"]))
    cut = [s[(s.index >= start) & (s.index <= end)] for s in raw]
    return cut, start, end, notes


def n_years(start, end) -> int:
    return int(round((pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25))


def method_head(plan: Dict, start, end, notes: List[str]) -> List[str]:
    out = ["ข้อมูล: ราคาปิดรายวันจาก Yahoo Finance ({})".format(", ".join(a["symbol"] for a in plan["assets"])),
           "ช่วงเวลา: {} ถึง {} (ประมาณ {} ปี)".format(pp.th_day(start), pp.th_day(end), n_years(start, end))]
    out += notes
    out += [_NOTES[a["key"]] for a in plan["assets"] if a["key"] in _NOTES]
    return out


def common_limits(plan: Dict) -> List[str]:
    out = []
    fut = [a["name"] for a in plan["assets"] if a["kind"] == "futures"]
    if fut:
        out.append(_TH_FUTURES.format(" และ".join(fut)))
    if plan["analysis"] != "correlation" and any(a["kind"] == "stock" for a in plan["assets"]):
        out.append(_TH_PRICE_ONLY)
    if plan["analysis"] == "compare" and len({a["cur"] for a in plan["assets"]}) > 1:
        out.append(_TH_CURRENCY)
    return out


def fall_example(a: Dict, px: pd.Series, f: Dict) -> Tuple[str, List[str]]:
    """An example of one fall: its title (with the market event for a stock) and lines."""
    base = "{} · ในตอน {} {}".format(a["name"], ai._TH_MONTHS[f["trough"].month - 1], f["trough"].year)
    name = (pp.event_name(f["trough"]) or pp.event_name(f["peak"])) if a["kind"] == "stock" else ""
    title = "{} · {}".format(base, name) if name else base
    lines = ["ลดลง {} จาก {} ถึง {} (ใช้เวลา {})".format(pp.pc(f["depth"], 0), pp.th_day(f["peak"]),
                                                       pp.th_day(f["trough"]), span_months(f["peak"], f["trough"]))]
    if f.get("recovery") is not None:
        lines.append("กลับขึ้นไปที่จุดสูงสุดเดิมในอีก {} หลังจุดต่ำสุด".format(span_months(f["trough"], f["recovery"])))
    else:
        lines.append("ณ {} ยังไม่กลับไปที่จุดสูงสุดเดิม ({} จากจุดสูงสุด)".format(
            pp.th_day(px.index[-1]), pp.pc((px.iloc[-1] / f["peak_v"] - 1) * 100, 0)))
    return title, lines


def _fall(px: pd.Series) -> Dict:
    f = pp._worst_fall(px)
    f["peak_v"] = px[f["peak"]]
    return f


def source(plan: Dict) -> str:
    return "{} · {}".format(" · ".join(a["symbol"] for a in plan["assets"]), pp._TH_SRC)


# --- analyses ------------------------------------------------------------------
def a_correlation(mk: pp.Market, plan: Dict, day: date) -> Dict:
    (sa, sb), start, end, notes = window(mk, plan)
    A, B = plan["assets"]
    N = n_years(start, end)
    ma, mb = pp.monthly(sa, day), pp.monthly(sb, day)
    m = pd.concat([ma.rename("a"), mb.rename("b")], axis=1, join="inner").dropna()
    ca, cb = change(m["a"], A["unit"]), change(m["b"], B["unit"])
    mc = pd.concat([ca.rename("a"), cb.rename("b")], axis=1, join="inner").dropna()
    if len(mc) < 36:
        raise ValueError("only {} months the two assets share".format(len(mc)))
    r_m = mc["a"].corr(mc["b"])
    wk = pd.concat([sa.resample("W-FRI").last().rename("a"), sb.resample("W-FRI").last().rename("b")],
                   axis=1, join="inner").dropna()
    wc = pd.concat([change(wk["a"], A["unit"]).rename("a"), change(wk["b"], B["unit"]).rename("b")],
                   axis=1, join="inner").dropna()
    r_w = wc["a"].corr(wc["b"])

    years = sorted(set(mc.index.year))
    by_year = {y: mc[mc.index.year == y] for y in years}
    yr_r = {y: x["a"].corr(x["b"]) for y, x in by_year.items() if len(x) >= 8}
    size = 5 if len(years) >= 10 else 2 if len(years) >= 4 else 0
    blocks, hi = [], years[-1]
    while size and hi - size + 1 >= years[0]:
        blocks.append((hi - size + 1, hi))
        hi -= size
    if blocks and hi >= years[0]:
        blocks[-1] = (years[0], blocks[-1][1])
    blocks.reverse()
    sign = -1 if r_m < 0 else 1
    same_sign = sum(1 for r in yr_r.values() if np.sign(r) == sign)

    dec = m[m.index.month == 12]
    ya, yb = change(dec["a"], A["unit"]), change(dec["b"], B["unit"])
    yy = pd.concat([ya.rename("a"), yb.rename("b")], axis=1, join="inner").dropna()
    yy.index = [p.year for p in yy.index]
    together = int(((yy["a"] > 0) == (yy["b"] > 0)).sum())

    dn, up = mc[mc["b"] < 0], mc[mc["b"] > 0]
    results = ["ค่าสหสัมพันธ์ของการเปลี่ยนแปลงรายเดือน ตลอด {} ปี: {} (รายสัปดาห์ {})".format(N, r_txt(r_m), r_txt(r_w))]
    results += ["ช่วง {}–{}: {}".format(lo, hi, r_txt(mc[(mc.index.year >= lo) & (mc.index.year <= hi)]["a"].corr(
        mc[(mc.index.year >= lo) & (mc.index.year <= hi)]["b"]))) for lo, hi in blocks]
    results.append("ปีที่ค่าสหสัมพันธ์รายเดือนเป็น{}: {} จาก {} ปี".format(
        "ลบ" if sign < 0 else "บวก", same_sign, len(yr_r)))
    results.append(tidy("ในเดือนที่{}ลดลง ({} เดือน): {}เพิ่มขึ้น {} ของเดือน เฉลี่ย {}".format(
        w(B), len(dn), w(A), pp.share((dn["a"] > 0).mean()), ch_txt(dn["a"].mean(), A["unit"], 2))))
    results.append(tidy("ในเดือนที่{}เพิ่มขึ้น ({} เดือน): {}เพิ่มขึ้น {} ของเดือน เฉลี่ย {}".format(
        w(B), len(up), w(A), pp.share((up["a"] > 0).mean()), ch_txt(up["a"].mean(), A["unit"], 2))))
    if len(yy):
        results.append("ปีที่ทั้งคู่เคลื่อนไหวไปทางเดียวกัน (ทั้งปี): {} จาก {} ปี".format(together, len(yy)))
    tot = []
    for a, s in ((A, sa), (B, sb)):
        whole = (s.iloc[-1] / s.iloc[0] - 1) * 100 if a["unit"] == "price" else s.iloc[-1] - s.iloc[0]
        tot.append("{} จาก {} เป็น {} ({})".format(a["name"], lvl(s.iloc[0], a["unit"]), lvl(s.iloc[-1], a["unit"]),
                                                big_pc(whole) if a["unit"] == "price" else ch_txt(whole, a["unit"])))
    results.append("ทั้งช่วง: " + " · ".join(tot))

    # the years that broke the usual relation (both the same way when it is negative)
    example = []
    if abs(r_m) >= 0.2 and len(yy):
        odd = yy[((yy["a"] > 0) == (yy["b"] > 0)) == (sign < 0)]
        for y in odd.reindex(odd["a"].abs().sort_values(ascending=False).index).index[:3]:
            a_v, b_v = yy.loc[y, "a"], yy.loc[y, "b"]
            how = ("ทั้งคู่เพิ่มขึ้น" if a_v > 0 else "ทั้งคู่ลดลง") if sign < 0 else "เคลื่อนไหวสวนทางกัน"
            lines = ["{} {} · {} {}".format(A["name"], ch_txt(a_v, A["unit"]), B["name"], ch_txt(b_v, B["unit"]))]
            if y in yr_r:
                note = " (รายเดือนยังคงเป็นไปตามความสัมพันธ์เดิม)" if np.sign(yr_r[y]) == sign else ""
                lines.append("ค่าสหสัมพันธ์รายเดือนในปีนั้น {}{}".format(r_txt(yr_r[y]), note))
            example.append(("ปี {} · {}".format(y, how), lines))
    if len(example) < 2 and yr_r:  # the clearest years of each kind
        for y in sorted(yr_r, key=lambda k: yr_r[k])[:1] + sorted(yr_r, key=lambda k: -yr_r[k])[:1]:
            if any(t.startswith("ปี {} ".format(y)) for t, _ in example):
                continue
            lines = ["ค่าสหสัมพันธ์รายเดือนในปีนั้น {}".format(r_txt(yr_r[y]))]
            if y in yy.index:
                lines.insert(0, "{} {} · {} {}".format(A["name"], ch_txt(yy.loc[y, "a"], A["unit"]),
                                                       B["name"], ch_txt(yy.loc[y, "b"], B["unit"])))
            example.append(("ปี {} · {}".format(y, "สวนทางกันชัดเจน" if yr_r[y] < 0 else "ไปทางเดียวกันชัดเจน"), lines))

    answer = tidy("ในช่วง {} ปีที่ผ่านมา {}และ{}{} (ค่าสหสัมพันธ์รายเดือน {})".format(
        N, w(A), w(B), strength(r_m), r_txt(r_m)))
    if abs(r_m) >= 0.2 and len(yy):
        broke = len(yy) - together if sign > 0 else together
        answer += " แต่ไม่ได้เป็นเช่นนั้นทุกปี: มี {} จาก {} ปีที่ทั้งปี{}".format(
            broke, len(yy), "ทั้งคู่ไปทางเดียวกัน" if sign < 0 else "ทั้งคู่สวนทางกัน")
    last = sorted(yr_r)[-12:]
    return {
        "key": "correlation", "question": plan["question_th"] or default_question(plan, N),
        "question_en": plan["question_en"] or "How do {} and {} move together?".format(A["en"], B["en"]),
        "method": method_head(plan, start, end, notes) + [
            "วัดค่าสหสัมพันธ์ของการเปลี่ยนแปลงรายเดือน (และรายสัปดาห์) ของทั้งสองสินทรัพย์",
            _TH_CORR_WHAT,
            "แบ่งดูทีละช่วงและทีละปี เพื่อดูว่าความสัมพันธ์คงที่หรือเปลี่ยนไป",
            tidy("นับว่าในเดือนที่{}ลดลงหรือเพิ่มขึ้น {}เคลื่อนไหวอย่างไร".format(w(B), w(A)))],
        "results": results, "answer": answer,
        "limits": [_TH_NOT_CAUSE, "ความสัมพันธ์เปลี่ยนไปตามช่วงเวลา ค่าในอดีตจึงอาจไม่เหมือนในอนาคต"]
                  + common_limits(plan),
        "example": example,
        "card": {"big": r_txt(r_m), "big_label": "ค่าสหสัมพันธ์รายเดือน · {} ปี".format(N),
                 "tiles": [("รายสัปดาห์", r_txt(r_w)),
                           (tidy("{} ลง → {} ขึ้น".format(B["short"], A["short"])), pp.share((dn["a"] > 0).mean())),
                           ("ปีที่ไปทางเดียวกัน", "{}/{}".format(together, len(yy)))],
                 "bars_title": "ค่าสหสัมพันธ์รายเดือน แยกรายปี",
                 "bars": pp._bars((str(y), yr_r[y], r_txt(yr_r[y]), np.sign(yr_r[y]) != sign) for y in last)},
        "source": source(plan),
    }


def a_compare(mk: pp.Market, plan: Dict, day: date) -> Dict:
    series, start, end, notes = window(mk, plan)
    N = n_years(start, end)
    rows = []
    for a, s in zip(plan["assets"], series):
        mo = pp.monthly(s, day)
        dec = mo[mo.index.month == 12]
        yr = change(dec, "price")
        yr.index = [p.year for p in yr.index]
        days = (s.index[-1] - s.index[0]).days
        rows.append({"a": a, "s": s, "total": (s.iloc[-1] / s.iloc[0] - 1) * 100,
                     "cagr": ((s.iloc[-1] / s.iloc[0]) ** (365.25 / days) - 1) * 100,
                     "vol": change(mo, "price").std() * np.sqrt(12), "fall": _fall(s), "yr": yr})
    best = max(rows, key=lambda r: r["cagr"])
    safe = max(rows, key=lambda r: r["fall"]["depth"])
    results = []
    for r in rows:
        results.append("{}: ทั้งช่วง {} · เฉลี่ยปีละ {} · ความผันผวน {:.0f}% ต่อปี · ลดลงหนักที่สุด {}".format(
            r["a"]["name"], big_pc(r["total"]), pp.pc(r["cagr"], 1), r["vol"], pp.pc(r["fall"]["depth"], 1)))
    for r in rows:
        if len(r["yr"]) >= 3:
            results.append("{}: ปีที่ดีที่สุด {} ({}) · แย่ที่สุด {} ({}) · ปีที่เป็นบวก {} จาก {} ปี".format(
                r["a"]["name"], r["yr"].idxmax(), pp.pc(r["yr"].max(), 1), r["yr"].idxmin(), pp.pc(r["yr"].min(), 1),
                int((r["yr"] > 0).sum()), len(r["yr"])))
    if len(rows) == 2:
        both = pd.concat([rows[0]["yr"], rows[1]["yr"]], axis=1, join="inner").dropna()
        if len(both) >= 3:
            results.append(tidy("ปีที่{}ให้ผลตอบแทนสูงกว่า{}: {} จาก {} ปี".format(
                w(rows[0]["a"]), w(rows[1]["a"]), int((both.iloc[:, 0] > both.iloc[:, 1]).sum()), len(both))))
    if best is safe:
        answer = ("ในช่วง {} ปีที่ผ่านมา {}ให้ผลตอบแทนสูงที่สุด (เฉลี่ยปีละ {}) และในช่วงที่แย่ที่สุด"
                  "ก็ลดลงน้อยที่สุดด้วย ({})").format(N, w(best["a"]), pp.pc(best["cagr"], 1),
                                                     pp.pc(best["fall"]["depth"], 1))
    else:
        answer = ("ในช่วง {} ปีที่ผ่านมา {}ให้ผลตอบแทนสูงที่สุด (เฉลี่ยปีละ {}) แต่ในช่วงที่แย่ที่สุดลดลงถึง {} "
                  "ขณะที่ {}ลดลงน้อยที่สุด ({})").format(N, w(best["a"]), pp.pc(best["cagr"], 1),
                                                        pp.pc(best["fall"]["depth"], 1), w(safe["a"]),
                                                        pp.pc(safe["fall"]["depth"], 1))
    answer = tidy(answer)
    deep = sorted(rows, key=lambda r: r["fall"]["depth"])[:3]
    return {
        "key": "compare", "question": plan["question_th"] or default_question(plan, N),
        "question_en": plan["question_en"] or "Which did better: {}?".format(", ".join(a["en"] for a in plan["assets"])),
        "method": method_head(plan, start, end, notes) + [
            "ผลตอบแทนทั้งช่วงและผลตอบแทนเฉลี่ยต่อปี (ทบต้น) จากราคาต้นช่วงถึงปลายช่วง",
            "ความผันผวนต่อปีจากการเปลี่ยนแปลงรายเดือน และการลดลงหนักที่สุดจากจุดสูงสุด",
            "ผลตอบแทนรายปีตามปีปฏิทิน (เฉพาะปีที่มีข้อมูลครบ)"],
        "results": results, "answer": answer,
        "limits": common_limits(plan) + [pp._TH_PAST, pp._TH_COSTS],
        "example": [fall_example(r["a"], r["s"], r["fall"]) for r in deep],
        "card": {"big": pp.pc(best["cagr"], 1), "big_label": "ผลตอบแทนเฉลี่ยต่อปีของ {} · {} ปี".format(best["a"]["name"], N),
                 "tiles": [("{} ทั้งช่วง".format(r["a"]["short"]), big_pc(r["total"])) for r in rows[:3]],
                 "bars_title": "ผลตอบแทนเฉลี่ยต่อปี",
                 "bars": pp._bars((r["a"]["short"], r["cagr"],
                                   pp.pc(r["cagr"], 1), r is best) for r in rows)},
        "source": source(plan),
    }


def a_drawdown(mk: pp.Market, plan: Dict, day: date) -> Dict:
    (s,), start, end, notes = window(mk, plan)
    A, th = plan["assets"][0], plan["threshold"]
    N = n_years(start, end)
    eps = pp.episodes(s, th)
    if not eps:
        raise ValueError("{} never fell {}% below a high in {} years; try a smaller threshold".format(A["symbol"], th, N))
    depth = pd.Series([e["depth"] for e in eps])
    down = [months_between(e["peak"], e["trough"]) for e in eps]
    done = [e for e in eps if e["recovery"] is not None]
    back = [months_between(e["trough"], e["recovery"]) for e in done]
    dd = (s.iloc[-1] / s.max() - 1) * 100
    results = ["ลดลงเกิน {}% จากจุดสูงสุด: {} ครั้งใน {} ปี".format(th, len(eps), N),
               "ลดลงลึกที่สุดในแต่ละครั้ง: เฉลี่ย {} · {} {} · ลึกที่สุด {}".format(
                   pp.pc(depth.mean(), 0), pp._TH_MEDIAN, pp.pc(depth.median(), 0), pp.pc(depth.min(), 0)),
               "ระยะเวลาจากจุดสูงสุดถึงจุดต่ำสุด: {} {:.0f} เดือน".format(pp._TH_MEDIAN, np.median(down))]
    if back:
        results.append("ระยะเวลาจากจุดต่ำสุดกลับไปที่จุดสูงสุดเดิม: {} {:.0f} เดือน (นานที่สุด {} เดือน, {} จาก {} ครั้ง"
                       "ที่ฟื้นตัวแล้ว)".format(pp._TH_MEDIAN, np.median(back), max(back), len(done), len(eps)))
    results.append("ณ {} {} อยู่ห่างจากจุดสูงสุด {}".format(pp.th_day(end), A["name"], pp.pc(dd, 1))
                   if dd < -0.5 else "ณ {} {} อยู่ใกล้จุดสูงสุด".format(pp.th_day(end), A["name"]))
    answer = "ในช่วง {} ปีที่ผ่านมา {}เคยลดลงเกิน {}% จากจุดสูงสุด {} ครั้ง ลดลงลึกที่สุดเฉลี่ย {}".format(
        N, w(A), th, len(eps), pp.pc(depth.mean(), 0))
    if back:
        answer += " และหลังจุดต่ำสุดใช้เวลากลับไปที่จุดสูงสุดเดิม ({}) {:.0f} เดือน".format(pp._TH_MEDIAN, np.median(back))
    if len(done) < len(eps):
        answer += " โดยครั้งล่าสุดยังไม่กลับไปที่จุดสูงสุดเดิม"
    answer = tidy(answer)
    worst = sorted(eps, key=lambda e: e["depth"])[:3]
    shown = eps[-12:]
    deepest = min(shown, key=lambda e: e["depth"])
    return {
        "key": "drawdown", "question": plan["question_th"] or default_question(plan, N),
        "question_en": plan["question_en"] or "How often did {} fall {}%?".format(A["en"], th),
        "method": method_head(plan, start, end, notes) + [
            "นับทุกครั้งที่ราคาปิดลดลงเกิน {}% จากจุดสูงสุดก่อนหน้า (ครั้งต่อไปเริ่มนับเมื่อทำจุดสูงสุดใหม่แล้ว)".format(th),
            "วัดความลึก เวลาที่ใช้ลงถึงจุดต่ำสุด และเวลาที่ใช้กลับไปที่จุดสูงสุดเดิม"],
        "results": results, "answer": answer,
        "limits": common_limits(plan) + ([pp._TH_FEW] if len(eps) < 8 else []) + [pp._TH_PAST],
        "example": [fall_example(A, s, e) for e in worst],
        "card": {"big": "{} ครั้ง".format(len(eps)), "big_label": "{} ลดลงเกิน {}% · {} ปี".format(A["short"], th, N),
                 "tiles": [("ลึกที่สุดเฉลี่ย", pp.pc(depth.mean(), 0)),
                           ("ฟื้นตัว ({})".format(pp._TH_MEDIAN), "{:.0f} เดือน".format(np.median(back)) if back else "-"),
                           ("ปัจจุบัน", pp.pc(dd, 1))],
                 "bars_title": "ความลึกของแต่ละครั้ง",
                 "bars": pp._bars(("{} {}".format(ai._TH_MONTHS[e["hit"].month - 1], e["hit"].year), e["depth"],
                                   pp.pc(e["depth"], 0), e is deepest) for e in shown)},
        "source": source(plan),
    }


def a_seasonality(mk: pp.Market, plan: Dict, day: date) -> Dict:
    (s,), start, end, notes = window(mk, plan)
    A = plan["assets"][0]
    N = n_years(start, end)
    mc = change(pp.monthly(s, day), "price")
    by = {mo: mc[mc.index.month == mo] for mo in range(1, 13)}
    stat = {mo: (x.mean(), x.median(), (x > 0).mean(), len(x)) for mo, x in by.items() if len(x)}
    order = sorted(stat, key=lambda mo: -stat[mo][0])
    line = lambda mo, rank: "{} ({}): เฉลี่ย {} · {} {} · เพิ่มขึ้น {} ของปี ({} ปี)".format(  # noqa: E731
        pp._TH_MONTH[mo - 1], rank, pp.pc(stat[mo][0]), pp._TH_MEDIAN, pp.pc(stat[mo][1]), pp.share(stat[mo][2]),
        stat[mo][3])
    best, worst = order[0], order[-1]
    results = [line(mo, "ดีที่สุดอันดับ {}".format(i)) for i, mo in enumerate(order[:3], 1)]
    results += [line(mo, "แย่ที่สุดอันดับ {}".format(i)) for i, mo in enumerate(order[::-1][:3], 1)]
    results.append("ทุกเดือนรวมกัน: เฉลี่ย {} · เพิ่มขึ้น {} ของเดือน ({} เดือน)".format(
        pp.pc(mc.mean()), pp.share((mc > 0).mean()), len(mc)))
    answer = tidy(("ในช่วง {} ปีที่ผ่านมา เดือนที่{}ให้ผลตอบแทนดีที่สุดโดยเฉลี่ยคือ{} ({} เพิ่มขึ้น {} ของปี) "
                   "และแย่ที่สุดคือ{} ({} เพิ่มขึ้น {} ของปี)").format(
        N, w(A), pp._TH_MONTH[best - 1], pp.pc(stat[best][0]), pp.share(stat[best][2]),
        pp._TH_MONTH[worst - 1], pp.pc(stat[worst][0]), pp.share(stat[worst][2])))

    def ex(mo, pick_best, base):
        x = by[mo]
        p = x.idxmax() if pick_best else x.idxmin()
        when = p.to_timestamp(how="end")
        title = "{} {} · {}".format(pp._TH_MONTH[mo - 1], p.year, base)
        name = pp.event_name(when) if A["kind"] == "stock" else ""
        return ("{} · {}".format(title, name) if name else title,
                ["{} {} ในเดือนนั้น".format(A["name"], pp.pc(x[p], 1)),
                 "ค่าเฉลี่ยของเดือน{}ทั้งช่วง {}".format(pp._TH_MONTH[mo - 1], pp.pc(stat[mo][0]))])
    return {
        "key": "seasonality", "question": plan["question_th"] or default_question(plan, N),
        "question_en": plan["question_en"] or "Does {} have good and bad months?".format(A["en"]),
        "method": method_head(plan, start, end, notes) + [
            "คำนวณการเปลี่ยนแปลงของราคาในแต่ละเดือน แล้วจัดกลุ่มตามเดือนปฏิทิน",
            "ดูทั้งค่าเฉลี่ย {} และสัดส่วนของปีที่เดือนนั้นเป็นบวก".format(pp._TH_MEDIAN)],
        "results": results, "answer": answer,
        "limits": ["แต่ละเดือนมีข้อมูลเพียงประมาณ {} ครั้ง ค่าเฉลี่ยจึงอาจถูกดึงโดยปีที่ผิดปกติเพียงไม่กี่ปี".format(
            stat[best][3])] + common_limits(plan) + [pp._TH_PAST],
        "example": [ex(best, True, "เดือนที่ดีที่สุด ในปีที่ดีที่สุด"), ex(best, False, "แม้แต่เดือนที่ดีที่สุดก็เคยลดลง"),
                    ex(worst, False, "เดือนที่แย่ที่สุด ในปีที่แย่ที่สุด")],
        "card": {"big": pp.pc(stat[best][0]), "big_label": tidy("{} เดือนที่ดีที่สุดของ{}· {} ปี".format(
                     pp._TH_MONTH[best - 1], w(A["short"]), N)),
                 "tiles": [("แย่ที่สุด: " + ai._TH_MONTHS[worst - 1], pp.pc(stat[worst][0])),
                           ("{} เพิ่มขึ้น".format(ai._TH_MONTHS[best - 1]), pp.share(stat[best][2])),
                           ("ทุกเดือนเฉลี่ย", pp.pc(mc.mean()))],
                 "bars_title": "การเปลี่ยนแปลงเฉลี่ยรายเดือน",
                 "bars": pp._bars((ai._TH_MONTHS[mo - 1], stat[mo][0], pp.pc(stat[mo][0]), mo in (best, worst))
                                  for mo in sorted(stat))},
        "source": source(plan),
    }


RUN = {"correlation": a_correlation, "compare": a_compare, "drawdown": a_drawdown, "seasonality": a_seasonality}

ASK_PROMPT = """You write a social media post for Thai investors who like to learn in depth and
understand WHY: the answer to one investor question, computed from real market history.
The method, results and short answer below were computed by code from market data and are correct.
Tone for this post: calm, precise and analytical, like a good research note explained in plain Thai.
Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{
  "hook": "first line, max ~14 words: the most useful true finding below; no clickbait",
  "hook_icon": "one of: {icons}",
  "subhook": "second line, max ~16 words: why this matters to an investor",
  "insights": [{{"title": "max ~8 words",
                 "text": "2-3 sentences, max ~60 words: one insight from the results - what the numbers
                          show, a well-known explanation of why (say it is one explanation), and what the
                          numbers do NOT show"}}],
  "takeaway": "2-3 sentences: what an investor can learn from this (e.g. for diversification or for
               expectations); no buy / sell or market-timing advice",
  "question": "one specific question that is easy to answer in a few words, about this finding or the
               reader's own experience; not about buying or selling",
  "hashtags": ["2 or 3 hashtags in {lang} that people search or follow for this post's subject: the name of the person, central bank, asset, index, market or event in it (e.g. #ธนาคารกลางสหรัฐ #อัตราดอกเบี้ย #ทองคำ #วอร์เรนบัฟเฟตต์ #หุ้นอเมริกา), never a made-up phrase; no spaces"],
  "hashtags_en": ["1 or 2 English hashtags of the same subject, the names people search (e.g. #Fed #Gold #WarrenBuffett #SP500); no spaces"]
}}}}
"insights": 4 or 5, each about something different, the deepest first: e.g. how stable the result is over
time, the gap between the average and the typical case, the exceptions, the risk side, what would change it.
Each insight must connect at least two of the results and explain what they mean TOGETHER, not restate a
result line. Readers see the method, results and limits in the post already: don't repeat them, interpret
them. The hook names one specific finding with its number.
Numbers: use only numbers that appear below, copied exactly as written (same rounding, same sign);
the years shown may be used too. No other numbers or dates, no forecasts of what happens next, no
"buy" / "sell", no targets. Keep index and asset names as written below; no emoji in the texts.
Thai style: write like a professional research note in plain, standard Thai - short sentences, one idea
per sentence, no slang, no filler ("นั่นเอง", "ก็คือ", "อย่างไรก็ตาม" at every turn), no rhetorical
exaggeration. Past results in the past ("ในอดีต", "ในช่วง ... ที่ผ่านมา"), the present state as "ปัจจุบัน".
Use the same terms as the analysis: ค่าสหสัมพันธ์ (correlation), ค่ามัธยฐาน (median), ค่าเฉลี่ย,
ผลตอบแทน, ความผันผวน, จุดสูงสุดเดิม, ฟื้นตัว. An explanation of WHY must be a well-known one from finance or
economics (e.g. gold priced in dollars, safe-haven flows, interest rates and the cost of holding, risk
appetite) introduced as "คำอธิบายหนึ่งคือ ..." - don't make up psychology (panic, fear, confidence) and
don't name events that aren't below. No insight about the sample size or other limits: the post lists
them already. No numbers written as words ("หนึ่งปี", "สองเท่า", "ครึ่งหนึ่ง"). Check the spelling of every
Thai word before answering.

QUESTION: {question}

METHOD:
{method}

RESULTS:
{results}

SHORT ANSWER: {answer}

REAL CASES (the post shows them already; an insight may cite one in a sentence as evidence for a point
about the results, but no insight may be about a case or retell it):
{examples}

LIMITS:
{limits}
"""


def look() -> Dict:
    return {"prompt": ASK_PROMPT, "line": "{} {}".format(_ICON, config.ASK_SERIES), "series": config.ASK_SERIES,
            "tags": config.ASK_TAGS, "topic": config.ASK_THREADS_TOPIC, "method": _TH_METHOD,
            "results": _TH_RESULTS, "limits": _TH_LIMITS, "take": _TH_TAKE, "follow": _TH_FOLLOW, "more": _TH_MORE}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--question", default="", help="the investor question (Thai or English)")
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true", help="post even if a post of this series is up today")
    ap.add_argument("--plan-only", action="store_true", help="only print the plan")
    ap.add_argument("--analysis", choices=sorted(ANALYSES), help="skip the AI plan: this analysis")
    ap.add_argument("--assets", default="", help="with --analysis: comma-separated asset names or tickers")
    ap.add_argument("--years", type=int, help="with --analysis: years to look back (default: all)")
    ap.add_argument("--threshold", type=int, default=20, help="with --analysis drawdown: the fall in %%")
    ap.add_argument("--date", help="the day (Thai date, YYYY-MM-DD); default: today")
    ap.add_argument("--list-assets", action="store_true", help="list the asset names")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    if args.list_assets:
        for k, v in ASSETS.items():
            print("{:<12} {:<10} {}".format(k, v[0], v[2]))
        return 0
    question = re.sub(r"\s+", " ", args.question).strip()
    if args.analysis:
        plan, why = check_plan({"analysis": args.analysis, "assets": [x for x in args.assets.split(",") if x.strip()],
                                "years": args.years, "threshold": args.threshold,
                                "question_th": question, "question_en": question})
    elif question:
        plan, why = plan_question(question)
    else:
        ap.error("give --question (or --analysis with --assets)")
    if not plan:
        print("[{}] can't answer this question from price history: {}; nothing posted".format(WHO, why))
        return 1
    print("[{}] plan: {} · {} · {} years{}".format(
        WHO, plan["analysis"], ", ".join("{} ({})".format(a["key"], a["symbol"]) for a in plan["assets"]),
        plan["years"] or "all", " · {}%".format(plan["threshold"]) if plan["analysis"] == "drawdown" else ""))
    if args.plan_only:
        print("[{}] question: {}".format(WHO, plan["question_th"] or "(default)"))
        return 0

    day = date.fromisoformat(args.date) if args.date else datetime.now(op.TH_TZ).date()
    lk = look()
    todo, failed = [], False
    if not args.dry_run:
        todo, failed = fb_post.platforms(args.force, lk["line"], day)
        if not todo:
            print("[{}] nothing to post".format(WHO))
            return 1 if failed else 0
    mk = pp.Market(day)
    try:
        st = RUN[plan["analysis"]](mk, plan, day)
    except (RuntimeError, requests.RequestException, ValueError, KeyError, IndexError) as exc:
        print("[{}] {} failed: {}; nothing posted".format(WHO, plan["analysis"], exc))
        return 1
    post = pp.build_post(day, st, lk)
    print("[{}] written by {}".format(WHO, post["model"] or "no AI"))
    image = pp.show_card(day, st, lk["series"])
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    bad = fb_post.publish(todo, post["facebook"], post["threads"], post["model"], image=image)
    return 1 if bad or failed else 0


if __name__ == "__main__":
    sys.exit(main())
