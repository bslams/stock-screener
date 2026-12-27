"""Post the weekly "proof by numbers" study (one market belief tested with real
history) to the Facebook Page and to Threads.

Run by .github/workflows/proof_post.yml (started by an Upstash QStash schedule,
Sunday 08:30 Thai time: the slot the market and movers posts leave empty, as
there is no new US session). Right after the post, the same run tells its study
as a short video (jobs/proof_video.py: Reel, Story, TikTok).

Every number is computed here from Yahoo Finance daily closes: the S&P 500
(^GSPC, price only, from 1950), the S&P 500 Total Return index (^SP500TR,
dividends reinvested, from 1988), the VIX (from 1990) and the Nikkei 225. Only
sessions before the post's (Thai) date count. Gemini writes the hook, the
insights, the takeaway and the question from those numbers; a line of its text
with a number that isn't in the study's own text is dropped. Without Gemini the
post goes up with the study's fixed text only.

Which study (`pick`), by the week (Monday to Sunday) of the post's date; a
Sunday post counts for the week that starts the next day (`week_of`):
  1. something happened in the market in the last 5 sessions: the S&P 500 first
     fell 30% below its high (buying in a bear market), or 20%, rallied 10% off a
     bear-market low, the Fed's first rate cut of a cycle, the yield curve first
     inverted, a 10% fall, the VIX first closed above 30 in 60 sessions, a 3% down
     day, or a new high after a 10% fall -> that study;
  2. the week has the 1st of a month -> that month's seasonality; Santa Claus
     rally (Monday 15-21 Dec), January barometer (8-14 Feb), Sell in May (8-14 May);
  3. otherwise the next of the 30 evergreen studies, in turn (only these weeks
     count, so each comes about 1.2 times a year).
A study posted in the last 8 weeks is skipped and the next one of its kind
taken (in a crash a 3% down day comes most weeks, the big-down post at most
every 8 weeks). What was posted is not stored: `plan` replays every week from
the rotation's start (30 Nov 2026) with that week's market data.

The post carries a card image (jobs/post_card.study_card: the question, then
the headline number and three key numbers, or two answer boxes; a chart; on the
newer cards a closing line; skipped when Chrome is missing): Facebook a photo post, Threads on the main post. Under the hook is
the series line ("📜 <series>", no date); a post with it made on the same Thai
day is a repeat, so a day is posted once.

Usage:
    python -m jobs.proof_post                       # pick the study, write the post, publish it
    python -m jobs.proof_post --dry-run             # only print it (and make the card)
    python -m jobs.proof_post --study vix --dry-run # a given study (see --list)
    python -m jobs.proof_post --list                # the studies and the one this week would pick
    python -m jobs.proof_post --date 2026-12-14     # another day (Thai date), for tests
"""
import argparse
import re
import sys
import time
from datetime import date, datetime, timedelta
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

from . import ai_news as ai, config, fb_post, fetch_data, post_card
from . import hashtags as ht
from . import outlook_post as op

WHO = "proof_post"
_ICON = "\U0001f4dc"  # scroll: the series line ("lessons from market history")
_YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{}"
_FROM_1928 = -1325376000  # 1928-01-01 (Yahoo's daily S&P 500 starts then)
_NUM = re.compile(r"\d+(?:\.\d+)?")
_TH_NUM_WORD = re.compile(r"(?:หนึ่ง|สอง|สาม|สี่|ห้า|หก|เจ็ด|แปด|เก้า|สิบ|ยี่สิบ|ร้อย)\s*"
                          r"(?:ปี|เดือน|สัปดาห์|วัน|เท่า|ครั้ง|เปอร์เซ็นต์|จุด)")

_TH_MONTH = ["มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
             "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"]
_EN_MONTH = ["January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December"]
_TH_WEEKDAY = ["จันทร์", "อังคาร", "พุธ", "พฤหัสบดี", "ศุกร์"]

_TH_Q = "❓ คำถาม"                                   # "the question"
_TH_METHOD = "\U0001f9ea วิธีทดสอบ"                  # "how it was tested"
_TH_RESULTS = "\U0001f4ca ผลการทดสอบ"                 # "results"
_TH_ANSWER = "✅ กล่าวโดยสรุป"                     # "in summary" (the answer)
_TH_DEEP = "\U0001f50d วิเคราะห์เชิงลึก"               # "a closer look"
_TH_EXAMPLE = "🗂️ ดังจะเห็นได้จากกรณีต่อไปนี้"  # "as these cases show"
_TH_LIMITS = "⚠️ ข้อจำกัดของการทดสอบ"               # "limits of the test"
_TH_TAKE = "\U0001f4a1 ข้อคิดสำหรับนักลงทุนระยะยาว"     # "for the long-term investor"
_TH_FOLLOW = "ติดตามเพจไว้ ทุกเช้าวันอาทิตย์เราพิสูจน์ความเชื่อเรื่องตลาดหุ้นด้วยข้อมูลจริง"
_TH_MORE = "วิธีทดสอบ ผลการทดสอบฉบับเต็ม และบทวิเคราะห์ อยู่ในเธรดด้านล่าง"
_TH_SRC = "Yahoo Finance · คำนวณโดยเพจ"              # "Yahoo Finance · computed by the Page"
_TH_PAST = "ผลในอดีตไม่ได้รับประกันผลในอนาคต และรูปแบบที่เป็นที่รู้จักแพร่หลายอาจอ่อนกำลังลง"
_TH_PRICE_ONLY = "ใช้ราคาดัชนีซึ่งไม่รวมเงินปันผล ผลตอบแทนจริงของผู้ถือจึงสูงกว่าตัวเลขในโพสต์นี้"
_TH_FEW = "จำนวนเหตุการณ์มีไม่มาก ค่าเฉลี่ยจึงอาจเปลี่ยนไปมากเมื่อมีเหตุการณ์ใหม่"
_TH_COSTS = "ยังไม่หักค่าธรรมเนียม ภาษี และส่วนต่างราคาเสนอซื้อขาย (spread)"
_TH_MEDIAN = "ค่ามัธยฐาน"                            # "median"

PROOF_PROMPT = """You write a social media post for Thai investors who like to learn in depth and
understand WHY: one "proof by numbers" study that tests a common market belief with real history.
The method, results and short answer below were computed by code from market data and are correct.
Tone for this post: calm, precise and analytical, like a good research note explained in plain Thai.
Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{
  "hook": "first line, max ~14 words: the most surprising true finding below; no clickbait",
  "hook_icon": "one of: {icons}",
  "subhook": "second line, max ~16 words: why this matters to a long-term investor",
  "insights": [{{"title": "max ~8 words",
                 "text": "2-3 sentences, max ~60 words: one insight from the results - what the numbers
                          show, a well-known explanation of why (say it is one explanation), and what the
                          numbers do NOT show"}}],
  "takeaway": "2-3 sentences: what a disciplined long-term investor can learn from this; no buy / sell
               or market-timing advice",
  "question": "one specific question that is easy to answer in a few words, about this finding or the
               reader's own experience; not about buying or selling",
  "hashtags": ["2 or 3 hashtags in {lang} that people search or follow for this post's subject: the name of the person, central bank, asset, index, market or event in it (e.g. #ธนาคารกลางสหรัฐ #อัตราดอกเบี้ย #ทองคำ #วอร์เรนบัฟเฟตต์ #หุ้นอเมริกา), never a made-up phrase; no spaces"],
  "hashtags_en": ["1 or 2 English hashtags of the same subject, the names people search (e.g. #Fed #Gold #WarrenBuffett #SP500); no spaces"]
}}}}
"insights": 4 or 5, each about something different, the deepest first: e.g. average vs median, how
many cases the result rests on, how it changed over time, the risk side, what would change the result.
Each insight must connect at least two of the results and explain what they mean TOGETHER (e.g. why
one number is higher or lower than another, what the gap between them tells), not restate a result
line. Readers see the method, results and limits in the post already: don't repeat them, interpret
them. The hook names one specific finding with its number.
Averages: the first time a text mentions an average or a median, it says what is averaged and over how
many years or cases, as the study has it (e.g. "ค่าเฉลี่ยของเดือน... จาก ... ปี"), so nobody takes one
month's average for a full year's return.
Numbers: use only numbers that appear below, copied exactly as written (same rounding, same sign);
the years shown may be used too. No other numbers or dates, no forecasts of what happens next, no
"buy" / "sell", no targets. Keep index names in English (S&P 500, VIX, Nikkei 225); no emoji in the texts.
Thai style: write like a professional research note in plain, standard Thai - short sentences, one idea
per sentence, no slang, no filler ("นั่นเอง", "ก็คือ", "อย่างไรก็ตาม" at every turn), no rhetorical
exaggeration. Past results in the past ("ในอดีต", "ตั้งแต่ปี 1950 ... เคย"), the present state as "ปัจจุบัน".
Use the same terms as the study: ปรับฐาน (a 10% fall), ตลาดหมี (a 20% fall), จุดสูงสุดเดิม, ฟื้นตัว,
ค่ามัธยฐาน (median), ค่าเฉลี่ย, ผลตอบแทน, ความผันผวน. An explanation of WHY must be a well-known one from
finance (e.g. volatility clustering, earnings recovery, mean reversion, survivorship) introduced as
"คำอธิบายหนึ่งคือ ..." - don't make up psychology (panic, fear, confidence). No insight about the sample
size, dividends or other limits: the post lists them already. No numbers written as words ("หนึ่งปี",
"สองเท่า", "ครึ่งหนึ่ง"). Check the spelling of every Thai word before answering.

STUDY: {question}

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


# --- data ------------------------------------------------------------------
class Market:
    """Daily closes by Yahoo symbol, fetched on first use; sessions before `before` only."""

    def __init__(self, before: date):
        self.before = before
        self._got: Dict[str, pd.Series] = {}
        self.memo: Dict[str, object] = {}  # results computed once per run

    def __call__(self, symbol: str) -> pd.Series:
        if symbol not in self._got:
            self._got[symbol] = closes(symbol, self.before)
        return self._got[symbol]

    def fred(self, series_id: str) -> pd.Series:
        """A FRED series (see `fred`), fetched on first use."""
        key = "fred:" + series_id
        if key not in self._got:
            self._got[key] = fred(series_id, self.before)
        return self._got[key]


_FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv"


def fred(series_id: str, before: date) -> pd.Series:
    """A FRED series by observation date (USREC: 1 in the months of a US
    recession, NBER dates; DFEDTAR / DFEDTARU: the Fed funds target, the upper
    end from Dec 2008), observations before `before` only. Raises when FRED fails."""
    r = fetch_data._get(_FRED, params={"id": series_id}, headers=fetch_data.HEADERS, timeout=60)
    r.raise_for_status()
    rows = [ln.split(",") for ln in r.text.strip().splitlines()[1:]]
    s = pd.Series({pd.Timestamp(d): float(v) for d, v in rows if v not in ("", ".")}, dtype=float).sort_index()
    s = s[s.index < pd.Timestamp(before)]
    if s.empty:
        raise RuntimeError("FRED has no data for " + series_id)
    print("[{}] FRED {}: {} observations {} .. {}".format(WHO, series_id, len(s), s.index[0].date(), s.index[-1].date()))
    return s


def fed_target(mk: "Market") -> pd.Series:
    """The Fed funds target by day it took effect (the upper end from Dec 2008), from Sep 1982."""
    t = pd.concat([mk.fred("DFEDTAR"), mk.fred("DFEDTARU")]).sort_index()
    return t[t.diff().fillna(1) != 0]


def first_cuts(target: pd.Series) -> List[pd.Timestamp]:
    """The first cut of each easing cycle: a cut with no cut in the year before."""
    cuts = target.index[target.diff() < 0]
    return [d for i, d in enumerate(cuts) if i == 0 or (d - cuts[i - 1]).days > 365]


def recession_months(mk: "Market") -> pd.Series:
    """USREC: 1 in each month of a US recession (NBER), by the month's first day."""
    return mk.fred("USREC")


def closes(symbol: str, before: date) -> pd.Series:
    """Daily closes indexed by session date (exchange time), the session still
    trading left out. Raises when Yahoo fails."""
    r = fetch_data._get(_YAHOO.format(requests.utils.quote(symbol)), headers=fetch_data.HEADERS, timeout=60,
                        params={"period1": _FROM_1928, "period2": int(time.time()) + 86400, "interval": "1d"})
    r.raise_for_status()
    res = (r.json().get("chart") or {}).get("result") or []
    if not res:
        raise RuntimeError("Yahoo has no data for " + symbol)
    res, meta = res[0], res[0].get("meta") or {}
    tz = meta.get("exchangeTimezoneName") or "America/New_York"
    days = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert(tz).tz_localize(None).normalize()
    s = pd.Series(res["indicators"]["quote"][0]["close"], index=days, dtype=float).dropna()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    reg = (meta.get("currentTradingPeriod") or {}).get("regular") or {}
    if reg.get("start") and reg["start"] <= time.time() < reg.get("end", 0):
        live = pd.Timestamp(reg["start"], unit="s", tz="UTC").tz_convert(tz).tz_localize(None).normalize()
        s = s[s.index != live]  # no final close yet
    s = s[s.index < pd.Timestamp(before)]
    if len(s) < 500:
        raise RuntimeError("Yahoo returned only {} sessions for {}".format(len(s), symbol))
    print("[{}] {}: {} sessions {} .. {}".format(WHO, symbol, len(s), s.index[0].date(), s.index[-1].date()))
    return s


def monthly(s: pd.Series, before: date) -> pd.Series:
    """Month-end closes (PeriodIndex) of the months that ended before `before`."""
    m = s.groupby(s.index.to_period("M")).last()
    return m[[p.end_time.date() < before for p in m.index]]


def since(s: pd.Series, start: str) -> pd.Series:
    return s[s.index >= pd.Timestamp(start)]


def fwd(s: pd.Series, n: int) -> pd.Series:
    """% return over the next n sessions (NaN at the end)."""
    return (s.shift(-n) / s - 1) * 100


def first_hits(cond: pd.Series, gap: int) -> pd.Series:
    """cond, only where it wasn't true in the `gap` sessions before."""
    before = cond.shift(1, fill_value=False).astype(float).rolling(gap, min_periods=1).max().astype(bool)
    return cond & ~before


def episodes(px: pd.Series, th: float) -> List[Dict]:
    """Falls of at least th% below the last high, until a new high: peak, first
    close at -th% ("hit"), trough, depth %, recovery (None while still below)."""
    out, ep = [], None
    peak_v, peak_d = px.iloc[0], px.index[0]
    for d, v in px.items():
        if v >= peak_v:
            if ep:
                ep["recovery"] = d
                out.append(ep)
                ep = None
            peak_v, peak_d = v, d
            continue
        if ep is None and v / peak_v - 1 <= -th / 100:
            ep = {"peak": peak_d, "peak_v": peak_v, "hit": d, "trough": d, "trough_v": v, "recovery": None}
        if ep and v < ep["trough_v"]:
            ep["trough"], ep["trough_v"] = d, v
    if ep:
        out.append(ep)
    for e in out:
        e["depth"] = (e["trough_v"] / e["peak_v"] - 1) * 100
    return out


# --- formatting --------------------------------------------------------------
def pc(v: float, nd: int = 2) -> str:
    """A signed percent: "+1.39%", "-0.89%"."""
    return "{:+.{}f}%".format(v, nd)


def share(frac: float) -> str:
    """A fraction as a whole percent: "73%"."""
    return "{:.0f}%".format(frac * 100)


def money(v: float) -> str:
    return "${:,.0f}".format(v)


def th_day(d) -> str:
    """A date in Thai with the Western year (the studies use it): "19 ต.ค. 1987"."""
    return "{} {} {}".format(d.day, ai._TH_MONTHS[d.month - 1], d.year)


def avg_up(x: pd.Series) -> Tuple[str, str]:
    x = x.dropna()
    return pc(x.mean()), share((x > 0).mean())


# well-known market events, for the names in the example section: (first day,
# last day, Thai name); the first range a date falls in names it
_EVENTS = [
    ("1950-06-12", "1950-07-31", "สงครามเกาหลี"),
    ("1953-01-05", "1953-09-30", "ภาวะเศรษฐกิจถดถอยปี 1953"),
    ("1955-09-26", "1955-10-14", "ข่าวประธานาธิบดี Eisenhower ป่วยด้วยโรคหัวใจ"),
    ("1957-07-15", "1957-10-31", "ภาวะเศรษฐกิจถดถอยปี 1957"),
    ("1961-12-12", "1962-06-30", "Kennedy Slide ปี 1962"),
    ("1966-02-09", "1966-10-31", "ภาวะสินเชื่อตึงตัวปี 1966"),
    ("1968-11-29", "1970-05-31", "เงินเฟ้อและเศรษฐกิจถดถอยปี 1969–1970"),
    ("1973-01-11", "1974-12-31", "วิกฤตน้ำมันและเงินเฟ้อปี 1973–1974"),
    ("1980-11-28", "1982-08-31", "ดอกเบี้ยสูงยุค Paul Volcker"),
    ("1987-08-25", "1987-12-31", "Black Monday ปี 1987"),
    ("1989-10-13", "1989-10-31", "Mini-crash ปี 1989"),
    ("1990-07-16", "1991-01-31", "สงครามอ่าวเปอร์เซียปี 1990–1991"),
    ("1997-10-01", "1997-11-30", "วิกฤตการเงินเอเชีย (ต้มยำกุ้ง)"),
    ("1998-07-17", "1998-10-31", "วิกฤตรัสเซียและกองทุน LTCM ปี 1998"),
    ("2001-09-11", "2001-09-30", "เหตุการณ์ 9/11"),
    ("2000-03-24", "2002-10-31", "ฟองสบู่ดอทคอมแตก"),
    ("2007-10-09", "2009-03-31", "วิกฤตการเงินโลก (ซับไพรม์)"),
    ("2010-04-23", "2010-07-31", "Flash Crash และวิกฤตหนี้ยุโรปปี 2010"),
    ("2011-04-29", "2011-10-31", "วิกฤตหนี้ยุโรปและสหรัฐฯ ถูกลดอันดับเครดิตปี 2011"),
    ("2015-05-21", "2016-02-29", "จีนลดค่าเงินหยวนและราคาน้ำมันดิ่งปี 2015–2016"),
    ("2018-01-26", "2018-04-30", "ความผันผวนพุ่งต้นปี 2018"),
    ("2018-09-20", "2018-12-31", "Fed ขึ้นดอกเบี้ยและสงครามการค้าปลายปี 2018"),
    ("2020-02-19", "2020-04-30", "การระบาดของโควิด-19"),
    ("2022-01-03", "2022-10-31", "เงินเฟ้อสูงและ Fed ขึ้นดอกเบี้ยเร็วปี 2022"),
    ("2023-07-31", "2023-10-31", "บอนด์ยีลด์สหรัฐฯ พุ่งปี 2023"),
    ("2024-07-16", "2024-08-09", "การปิดสถานะ Yen Carry Trade ปี 2024"),
    ("2025-02-19", "2025-04-30", "มาตรการภาษีนำเข้าของสหรัฐฯ ปี 2025"),
]


def event_name(d) -> str:
    d = pd.Timestamp(d)
    for a, b, name in _EVENTS:
        if pd.Timestamp(a) <= d <= pd.Timestamp(b):
            return name
    return ""


def titled(base: str, d) -> str:
    """An example's title, with the market event of day `d` when it is a known one."""
    name = event_name(d)
    return "{} · {}".format(base, name) if name else base


def span_txt(sessions: int) -> str:
    """A length in sessions as Thai text: "12 วันทำการ", "5 เดือน"."""
    return "{} วันทำการ".format(sessions) if sessions < 21 else "{:.0f} เดือน".format(sessions / 21)


def example_lines(ex) -> List[str]:
    """[(title, [detail lines])] as post lines."""
    out = []
    for title, details in ex:
        out.append("\U0001f4cc " + title)
        out += ["• " + d for d in details]
    return out


def _bars(rows) -> List[Dict]:
    return [{"label": r[0], "value": r[1], "text": r[2], "hot": bool(r[3]) if len(r) > 3 else False}
            for r in rows]


def _split_take(pos: pd.Series, neg: pd.Series, before: str) -> str:
    """What the split by the time before (`before`) says about the chance of a rise:
    no real gap (under 5 points), a gap that chance could explain (under 2 standard
    errors), or a clear one."""
    a, b = (pos > 0).mean(), (neg > 0).mean()
    p = ((pos > 0).sum() + (neg > 0).sum()) / (len(pos) + len(neg))
    se = (p * (1 - p) * (1 / len(pos) + 1 / len(neg))) ** 0.5
    if abs(a - b) < 0.05:
        return "สรุป: โอกาสปิดบวกแทบไม่ต่างกัน ไม่ว่า{}ตลาดจะขึ้นหรือลง".format(before)
    side = "ขึ้น" if a > b else "ลง"
    if abs(a - b) < 2 * se:
        return "สรุป: โอกาสปิดบวกสูงกว่าเมื่อ{}ตลาด{} แต่จำนวนครั้งยังน้อย จึงอาจเป็นเรื่องบังเอิญ".format(before, side)
    return "สรุป: ในอดีต โอกาสปิดบวกสูงกว่าชัดเจนเมื่อ{}ตลาด{}".format(before, side)


# --- the studies -------------------------------------------------------------
# Each returns {"key", "question" (Thai), "question_en", "method", "results",
# "limits" (Thai lines), "answer" (Thai), "card", "source" (the card's footer)}.
# The card (see post_card.study_card) is either {"big", "big_label", "tiles":
# [(label, value)], "bars_title", "bars"}, or 2 answer boxes "qa" [(question,
# answer, note)] with "bars_title" + "bars" or "pairs_title" + "pair_heads" +
# "pairs" (two bars a row; "pairs_up": the left one a gain), and "take" (closing
# line, *bold parts*).
def s_month(mk: Market, month: int) -> Dict:
    px = mk("^GSPC")
    mm = monthly(px, mk.before)
    r = (mm.pct_change() * 100).dropna()
    r = r[r.index.year >= 1950]
    x = r[r.index.month == month]
    name = _TH_MONTH[month - 1]
    n, up = len(x), int((x > 0).sum())
    by_avg = r.groupby(r.index.month).mean()
    by_up = r.groupby(r.index.month).apply(lambda v: (v > 0).mean())
    rank_avg = int((by_avg > by_avg[month]).sum()) + 1
    rank_up = int((by_up > by_up[month]).sum()) + 1
    best, worst = x.idxmax(), x.idxmin()
    last10 = x.iloc[-10:]
    # the year so far before the month (January: the year before)
    prior = {}
    for p in x.index:
        if month == 1:
            a, b = mm.get(pd.Period(year=p.year - 2, month=12, freq="M")), mm.get(p - 1)
        else:
            a, b = mm.get(pd.Period(year=p.year - 1, month=12, freq="M")), mm.get(p - 1)
        if a is not None and b is not None:
            prior[p] = bool(b > a)
    pos = x[[prior.get(p) is True for p in x.index]]
    neg = x[[prior.get(p) is False for p in x.index]]
    before_txt = "ในปีก่อนหน้า" if month == 1 else "ตั้งแต่ต้นปีถึงสิ้น{}".format(_TH_MONTH[month - 2])
    y0, y1 = x.index[0].year, x.index[-1].year
    if rank_avg <= 3:
        judge = "ติด 3 อันดับแรกของปี"
    elif rank_avg >= 10:
        judge = "อยู่ในกลุ่ม 3 เดือนที่อ่อนแอที่สุดของปี"
    else:
        judge = "อยู่ระดับกลางเมื่อเทียบกับเดือนอื่น"
    results = [
        "เดือน{}ปิดบวก {} จาก {} ปี ({})".format(name, up, n, share(up / n)),
        "ผลตอบแทนเฉพาะเดือน{} (จาก {} ปี): เฉลี่ย {} ต่อเดือน · {} {}".format(
            name, n, pc(x.mean()), _TH_MEDIAN, pc(x.median())),
        "เทียบกับเดือนทั่วไป (เฉลี่ยจากทั้ง 12 เดือน): ปิดบวก {} · เฉลี่ย {}".format(share((r > 0).mean()), pc(r.mean())),
        "อันดับ {} จาก 12 เดือนเมื่อวัดจากผลตอบแทนเฉลี่ย · อันดับ {} เมื่อวัดจากโอกาสปิดบวก".format(rank_avg, rank_up),
        "ปีที่ดีที่สุด {} ({}) · ปีที่แย่ที่สุด {} ({})".format(pc(x.max()), best.year, pc(x.min()), worst.year),
        "10 ปีล่าสุด ({}–{}): ปิดบวก {} จาก 10 ปี · เฉลี่ย {}".format(
            last10.index[0].year, last10.index[-1].year, int((last10 > 0).sum()), pc(last10.mean())),
    ]
    when = "ถ้าปีก่อนหน้าตลาด{}" if month == 1 else "ถ้าตลาด{}" + before_txt
    for label, part in (("ขึ้น", pos), ("ลง", neg)):
        if len(part):
            results.append("{} (เกิดขึ้น {} ครั้ง): เดือน{}ปิดบวก {} ของครั้ง · เฉลี่ย {}".format(
                when.format(label), len(part), name, share((part > 0).mean()), pc(part.mean())))
    if len(pos) and len(neg):
        results.append(_split_take(pos, neg, "ปีก่อนหน้า" if month == 1 else "ช่วงก่อนหน้า"))
    def month_ex(p):
        a, q = mm[p - 1], p - 1
        return ["S&P 500 จาก {:,.0f} (สิ้น{} {}) ปิดที่ {:,.0f} ({})".format(
            a, _TH_MONTH[q.month - 1], q.year, mm[p], pc(x[p]))]
    ex = [("เดือน{} {}".format(name, p.year), month_ex(p)) for p in reversed(x.index[-2:])]
    if worst not in x.index[-2:]:
        ex.append((titled("เดือน{} {} (ปีที่แย่ที่สุด)".format(name, worst.year),
                          worst.to_timestamp() + pd.Timedelta(days=14)), month_ex(worst)))
    return {
        "key": "month-{}".format(month),
        "example": ex,
        "question": "S&P 500 เดือน{} มักปรับตัวขึ้นจริงหรือไม่".format(name),
        "question_en": "Does the S&P 500 usually rise in {}? How does it compare with the other months?".format(
            _EN_MONTH[month - 1]),
        "method": ["ข้อมูล: ราคาปิดสิ้นเดือนของดัชนี S&P 500 ค.ศ. {}–{} ({} ปี)".format(y0, y1, n),
                   "วัดผลตอบแทนของเดือน{}ในทุกปี แล้วเทียบกับอีก 11 เดือน".format(name),
                   "แยกปีที่ตลาดเป็นบวกกับติดลบ{} เพื่อดูว่าเดือน{}ให้ผลต่างกันหรือไม่".format(before_txt, name)],
        "results": results,
        "answer": "ในอดีต เดือน{}ปิดบวก {} ของปี ผลตอบแทนเฉลี่ย {} และ{}".format(name, share(up / n), pc(x.mean()), judge),
        "limits": [_TH_PRICE_ONLY,
                   "ค่าเฉลี่ยรายเดือนอาจถูกดึงขึ้นหรือลงได้ง่ายจากปีที่ผิดปกติเพียงปีเดียว จึงควรดูค่ามัธยฐานและโอกาสปิดบวกประกอบ",
                   _TH_PAST],
        "card": {"qa": [("ปิดบวกบ่อยแค่ไหน?", share(up / n),
                         "{} จาก {} ปี · เดือนทั่วไป {}".format(up, n, share((r > 0).mean()))),
                        ("อันดับเท่าไรใน 12 เดือน?", "อันดับ {}".format(rank_avg),
                         "วัดจากผลตอบแทนเฉลี่ย {} · ทุกเดือนเฉลี่ย {}".format(pc(x.mean()), pc(r.mean())))],
                 "bars_title": "S&P 500 เดือน{} ใน {} ปีล่าสุด".format(name, len(last10)),
                 "bars": _bars((str(p.year), v, pc(v), p == x.index[-1]) for p, v in last10.items()),
                 "take": "10 ปีล่าสุด ปิดบวก *{} จาก 10 ปี* · ตั้งแต่ปี 1950 ดีสุด {} ({}) แย่สุด {} ({})".format(
                     int((last10 > 0).sum()), pc(x.max(), 1), best.year, pc(x.min(), 1), worst.year)},
        "source": "S&P 500 · " + _TH_SRC,
    }


def s_santa(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1949-12-01")
    mm = monthly(px, mk.before)
    rows = []
    for y in range(1950, mk.before.year + 1):
        dec = px[(px.index.year == y) & (px.index.month == 12)]
        jan = px[(px.index.year == y + 1) & (px.index.month == 1)]
        if len(dec) < 6 or len(jan) < 2:
            continue
        ret = (jan.iloc[1] / dec.iloc[-6] - 1) * 100
        a, b = mm.get(pd.Period(year=y, month=12, freq="M")), mm.get(pd.Period(year=y + 1, month=12, freq="M"))
        nxt = (b / a - 1) * 100 if a is not None and b is not None else None
        rows.append((y, ret, nxt, dec.index[-5], jan.index[1], dec.iloc[-6], jan.iloc[1]))
    x = pd.Series([r[1] for r in rows], index=[r[0] for r in rows])
    n, up = len(x), int((x > 0).sum())
    base = fwd(since(px, "1950-01-01"), 7).dropna()
    nxt_up = pd.Series([r[2] for r in rows if r[2] is not None and r[1] > 0])
    nxt_dn = pd.Series([r[2] for r in rows if r[2] is not None and r[1] <= 0])
    b_avg, b_up = avg_up(base)
    last = rows[-1]
    better = up / n - (base > 0).mean()
    if better >= 0.05:
        answer = "มีจริงในเชิงสถิติ: ช่วง 7 วันนี้ปิดบวก {} ของปี สูงกว่าช่วง 7 วันทำการทั่วไปที่ปิดบวก {}".format(
            share(up / n), b_up)
    else:
        answer = "แทบไม่ต่างจากช่วงปกติ: ช่วง 7 วันนี้ปิดบวก {} ของปี ใกล้เคียงกับช่วง 7 วันทำการทั่วไปที่ปิดบวก {}".format(
            share(up / n), b_up)
    results = [
        "ช่วง Santa Claus Rally ปิดบวก {} จาก {} ปี ({})".format(up, n, share(up / n)),
        "ผลตอบแทนเฉลี่ย {} · {} {}".format(pc(x.mean()), _TH_MEDIAN, pc(x.median())),
        "เทียบกับทุกช่วง 7 วันทำการตลอดปี: เฉลี่ย {} · ปิดบวก {}".format(b_avg, b_up),
        "ครั้งที่ดีที่สุด {} (ปลายปี {}) · แย่ที่สุด {} (ปลายปี {})".format(
            pc(x.max()), x.idxmax(), pc(x.min()), x.idxmin()),
        "ครั้งล่าสุด (ปลายปี {}): {}".format(last[0], pc(last[1])),
    ]
    if len(nxt_dn):
        results.append("ปีที่ Santa Claus Rally ไม่เกิดขึ้น ({} ครั้ง): ปีถัดไปทั้งปีเฉลี่ย {} · ปิดบวก {}".format(
            len(nxt_dn), *avg_up(nxt_dn)))
    if len(nxt_up):
        results.append("ปีที่ Santa Claus Rally เกิดขึ้น ({} ครั้ง): ปีถัดไปทั้งปีเฉลี่ย {} · ปิดบวก {}".format(
            len(nxt_up), *avg_up(nxt_up)))
    tail = x.iloc[-12:]

    def santa_ex(row):
        y, ret, nxt, d0, d1, v0, v1 = row
        det = ["{} ถึง {}: S&P 500 จาก {:,.0f} เป็น {:,.0f} ({})".format(th_day(d0), th_day(d1), v0, v1, pc(ret))]
        if nxt is not None:
            det.append("ผลตอบแทนทั้งปี {}: {}".format(y + 1, pc(nxt)))
        return det
    ex = [("ปลายปี {}".format(row[0]), santa_ex(row)) for row in reversed(rows[-2:])]
    low = min(rows, key=lambda row: row[1])
    if low not in rows[-2:]:
        ex.append((titled("ปลายปี {} (ครั้งที่แย่ที่สุด)".format(low[0]), low[3]), santa_ex(low)))
    return {
        "key": "santa",
        "example": ex,
        "question": "Santa Claus Rally: S&P 500 ขึ้นช่วงปลายปีจริงหรือไม่",
        "question_en": "Is the 'Santa Claus rally' (the last 5 sessions of December and the first 2 of "
                       "January) real for the S&P 500? Does a missing rally say anything about the next year?",
        "method": ["นิยามตาม Stock Trader's Almanac: 5 วันทำการสุดท้ายของเดือนธันวาคม รวมกับ 2 วันทำการแรกของเดือนมกราคม",
                   "ข้อมูล: ราคาปิดรายวันของดัชนี S&P 500 ปลายปี {}–{} ({} ครั้ง)".format(x.index[0], x.index[-1], n),
                   "เทียบกับผลตอบแทนของทุกช่วง 7 วันทำการตลอดปี และดูผลตอบแทนทั้งปีถัดไป"],
        "results": results,
        "answer": answer,
        "limits": ["เป็นช่วงเวลาสั้นเพียง 7 วัน ผลตอบแทนแต่ละครั้งจึงมีขนาดเล็กและผันผวนตามข่าวได้ง่าย",
                   "รูปแบบนี้ถูกตั้งชื่อหลังจากที่มีผู้สังเกตเห็นแล้ว และปัจจุบันเป็นที่รู้จักอย่างกว้างขวาง", _TH_PAST],
        "card": {"qa": [("ช่วงนี้ปิดบวกบ่อยแค่ไหน?", share(up / n),
                         "{} จาก {} ปี · ช่วง 7 วันทั่วไปปิดบวก {}".format(up, n, b_up)),
                        ("ได้เฉลี่ยเท่าไร?", pc(x.mean()), "ช่วง 7 วันทั่วไป เฉลี่ย {}".format(b_avg))],
                 "bars_title": "S&P 500 ช่วง 5 วันสุดท้ายของ ธ.ค. + 2 วันแรกของ ม.ค. ({} ปีล่าสุด)".format(len(tail)),
                 "bars": _bars(("ปลายปี {}".format(y), v, pc(v), y == tail.index[-1]) for y, v in tail.items()),
                 "take": "ปีที่ไม่เกิด Santa Rally ปีถัดไปเฉลี่ย *{}* · ปีที่เกิด {}".format(
                     avg_up(nxt_dn)[0], avg_up(nxt_up)[0]) if len(nxt_dn) and len(nxt_up) else ""},
        "source": "S&P 500 · " + _TH_SRC,
    }


def _year_parts(mm: pd.Series, first: int):
    """(year, Jan %, Feb-Dec %, full-year %) for each year with a complete December."""
    out = []
    for y in range(first, 2200):
        d0, j, d1 = (mm.get(pd.Period(year=y - 1, month=12, freq="M")), mm.get(pd.Period(year=y, month=1, freq="M")),
                     mm.get(pd.Period(year=y, month=12, freq="M")))
        if d1 is None:
            if j is None:
                break
            continue
        if d0 is not None and j is not None:
            out.append((y, (j / d0 - 1) * 100, (d1 / j - 1) * 100, (d1 / d0 - 1) * 100))
    return out


def s_january(mk: Market) -> Dict:
    mm = monthly(since(mk("^GSPC"), "1949-12-01"), mk.before)
    rows = _year_parts(mm, 1950)
    up = [r for r in rows if r[1] > 0]
    dn = [r for r in rows if r[1] <= 0]
    rest = pd.Series([r[2] for r in rows])
    ru, rd = pd.Series([r[2] for r in up]), pd.Series([r[2] for r in dn])
    full_dn = sum(1 for r in dn if r[3] < 0)
    y0, y1 = rows[0][0], rows[-1][0]
    results = [
        "ปีที่มกราคมเป็นบวก ({} ปี): ช่วง ก.พ.–ธ.ค. ปิดบวกต่อ {} · เฉลี่ย {}".format(
            len(up), share((ru > 0).mean()), pc(ru.mean())),
        "ปีที่มกราคมติดลบ ({} ปี): ช่วง ก.พ.–ธ.ค. ยังปิดบวก {} · เฉลี่ย {}".format(
            len(dn), share((rd > 0).mean()), pc(rd.mean())),
        "ทุกปีรวมกัน: ช่วง ก.พ.–ธ.ค. ปิดบวก {} · เฉลี่ย {}".format(share((rest > 0).mean()), pc(rest.mean())),
        "ปีที่มกราคมติดลบ และทั้งปี (รวมมกราคม) ปิดลบด้วย: {} จาก {} ปี".format(full_dn, len(dn)),
    ]
    jan_now = mm.get(pd.Period(year=mk.before.year, month=1, freq="M"))
    dec_prev = mm.get(pd.Period(year=mk.before.year - 1, month=12, freq="M"))
    if jan_now is not None and dec_prev is not None:
        results.append("มกราคมปีนี้ ({}): {}".format(mk.before.year, pc((jan_now / dec_prev - 1) * 100)))

    def jan_ex(row):
        return ["มกราคม {} → ก.พ.–ธ.ค. {} · ทั้งปี {}".format(pc(row[1]), pc(row[2]), pc(row[3]))]
    ex = [("ปี {}".format(row[0]), jan_ex(row)) for row in reversed(rows[-2:])]
    miss = [row for row in dn if row[2] > 0 and row not in rows[-2:]]
    if miss:
        ex.append(("ปี {} (มกราคมติดลบ แต่ช่วงที่เหลือของปีเป็นบวก)".format(miss[-1][0]), jan_ex(miss[-1])))
    return {
        "key": "january",
        "example": ex,
        "question": "S&P 500 เดือนมกราคม บอกทิศทางทั้งปีได้จริงหรือไม่ (January Barometer)",
        "question_en": "The 'January barometer': does the S&P 500's January tell where the rest of the year goes?",
        "method": ["ข้อมูล: ราคาปิดสิ้นเดือนของดัชนี S&P 500 ค.ศ. {}–{} ({} ปี)".format(y0, y1, len(rows)),
                   "แบ่งปีที่มกราคมเป็นบวกกับติดลบ แล้ววัดผลตอบแทนของช่วงที่เหลือ (สิ้นมกราคมถึงสิ้นธันวาคม)",
                   "ไม่นับผลของเดือนมกราคมรวมในช่วงที่เหลือ เพื่อไม่ให้ผลดูดีเกินจริง"],
        "results": results,
        "answer": "พอเป็นสัญญาณได้บ้าง แต่ไม่ใช่คำทำนาย: ในปีที่มกราคมติดลบ ช่วง ก.พ.–ธ.ค. ยังปิดบวก {} ของปี".format(
            share((rd > 0).mean())),
        "limits": [_TH_PRICE_ONLY, "ปีที่มกราคมติดลบมีจำนวนน้อยกว่าปีที่เป็นบวกมาก ผลของกลุ่มนี้จึงเปลี่ยนแปลงได้ง่าย",
                   _TH_PAST],
        "card": {"qa": [("ม.ค. บวก แล้วที่เหลือของปี?", share((ru > 0).mean()),
                         "ช่วง ก.พ.–ธ.ค. ปิดบวกต่อ ({} ปี) · เฉลี่ย {}".format(len(up), pc(ru.mean()))),
                        ("ม.ค. ลบ แล้วที่เหลือของปี?", share((rd > 0).mean()),
                         "ช่วง ก.พ.–ธ.ค. ยังปิดบวก ({} ปี) · เฉลี่ย {}".format(len(dn), pc(rd.mean())))],
                 "bars_title": "S&P 500 ช่วง ก.พ.–ธ.ค. แยกตามผลเดือนมกราคม ({}–{})".format(y0, y1),
                 "pair_heads": ("โอกาสปิดบวก", "ผลตอบแทนเฉลี่ย"), "pairs_up": True,
                 "pairs": [{"label": label, "left": (v > 0).mean() * 100, "left_text": share((v > 0).mean()),
                            "right": v.mean(), "right_text": pc(v.mean()), "hot": hot}
                           for label, v, hot in (("หลัง ม.ค. บวก", ru, False), ("หลัง ม.ค. ลบ", rd, True),
                                                 ("ทุกปี", rest, False))],
                 "take": ("*ม.ค. ติดลบ ไม่ได้แปลว่าทั้งปีจะแย่* · ทั้งปีปิดลบจริง {} จาก {} ปี"
                          if (rd > 0).mean() >= 0.5 else
                          "*ม.ค. ติดลบ มักตามมาด้วยปีที่แย่* · ทั้งปีปิดลบ {} จาก {} ปี").format(full_dn, len(dn))},
        "source": "S&P 500 · " + _TH_SRC,
    }


def s_sell_in_may(mk: Market) -> Dict:
    mm = monthly(since(mk("^GSPC"), "1950-01-01"), mk.before)
    rows = []
    for y in range(1951, mk.before.year + 1):
        o0, a, o1 = (mm.get(pd.Period(year=y - 1, month=10, freq="M")), mm.get(pd.Period(year=y, month=4, freq="M")),
                     mm.get(pd.Period(year=y, month=10, freq="M")))
        if o0 is not None and a is not None and o1 is not None:
            rows.append((y, (a / o0 - 1) * 100, (o1 / a - 1) * 100))
    w = pd.Series([r[1] for r in rows], index=[r[0] for r in rows])
    s = pd.Series([r[2] for r in rows], index=[r[0] for r in rows])
    n = len(rows)
    grow_w, grow_s = 10000 * (1 + w / 100).prod(), 10000 * (1 + s / 100).prod()
    grow_all = 10000 * ((1 + w / 100) * (1 + s / 100)).prod()
    w20, s20 = w.iloc[-20:], s.iloc[-20:]
    if s.mean() < w.mean() and (s > 0).mean() >= 0.5:
        answer = ("จริงเพียงบางส่วน: ช่วง พ.ค.–ต.ค. ให้ผลตอบแทนเฉลี่ยต่ำกว่า แต่ยังปิดบวก {} ของปี "
                  "การขายออกทั้งช่วงจึงทำให้พลาดผลตอบแทนส่วนนี้ไปด้วย").format(share((s > 0).mean()))
    elif s.mean() < w.mean():
        answer = "เป็นจริงในข้อมูลชุดนี้: ช่วง พ.ค.–ต.ค. เฉลี่ย {} ต่ำกว่าช่วง พ.ย.–เม.ย. ที่ {}".format(
            pc(s.mean()), pc(w.mean()))
    else:
        answer = "ไม่เป็นจริงในข้อมูลชุดนี้: ช่วง พ.ค.–ต.ค. เฉลี่ย {} ไม่ได้ต่ำกว่าช่วง พ.ย.–เม.ย. ที่ {}".format(
            pc(s.mean()), pc(w.mean()))

    def may_ex(row):
        y = row[0]
        return ["พ.ย. {}–เม.ย. {}: {} · พ.ค.–ต.ค. {}: {}".format(y - 1, y, pc(row[1]), y, pc(row[2]))]
    ex = [("ปี {}".format(row[0]), may_ex(row)) for row in reversed(rows[-2:])]
    low = min(rows, key=lambda row: row[2])
    if low not in rows[-2:]:
        ex.append((titled("ปี {} (ช่วง พ.ค.–ต.ค. ที่แย่ที่สุด)".format(low[0]), pd.Timestamp(low[0], 8, 15)),
                   may_ex(low)))
    return {
        "key": "sell-in-may",
        "example": ex,
        "question": "Sell in May: ขาย S&P 500 ช่วง พ.ค.–ต.ค. แล้วพักไว้ ได้ผลจริงหรือไม่",
        "question_en": "'Sell in May and go away': is May-October really worse than November-April for "
                       "the S&P 500, and would sitting out May-October have paid?",
        "method": ["ข้อมูล: ราคาปิดสิ้นเดือนของดัชนี S&P 500 ค.ศ. {}–{} ({} ปี)".format(w.index[0], w.index[-1], n),
                   "แบ่งแต่ละปีเป็น พ.ย.–เม.ย. (สิ้นตุลาคมถึงสิ้นเมษายน) และ พ.ค.–ต.ค. (สิ้นเมษายนถึงสิ้นตุลาคม)",
                   "เทียบเงิน $10,000 ที่ลงทุนเฉพาะครึ่งปีใดครึ่งปีหนึ่งในทุกปี กับการถือตลอดทั้งปี"],
        "results": [
            "ช่วง พ.ย.–เม.ย.: เฉลี่ย {} · ปิดบวก {}".format(*avg_up(w)),
            "ช่วง พ.ค.–ต.ค.: เฉลี่ย {} · ปิดบวก {}".format(*avg_up(s)),
            "ช่วง พ.ย.–เม.ย. ให้ผลดีกว่าช่วง พ.ค.–ต.ค. {} จาก {} ปี".format(int((w > s).sum()), n),
            "เงิน $10,000 ถือตลอดทั้งปี: {} · ถือเฉพาะ พ.ย.–เม.ย.: {} · ถือเฉพาะ พ.ค.–ต.ค.: {}".format(
                money(grow_all), money(grow_w), money(grow_s)),
            "20 ปีล่าสุด ({}–{}): พ.ย.–เม.ย. เฉลี่ย {} · พ.ค.–ต.ค. เฉลี่ย {} (ปิดบวก {})".format(
                w20.index[0], w20.index[-1], pc(w20.mean()), pc(s20.mean()), share((s20 > 0).mean())),
            "ช่วง พ.ค.–ต.ค. ที่แย่ที่สุด {} ({}) · ดีที่สุด {} ({})".format(
                pc(s.min()), s.idxmin(), pc(s.max()), s.idxmax()),
        ],
        "answer": answer,
        "limits": ["ช่วงที่ขายออกไม่ได้นับดอกเบี้ยเงินฝาก และการทดสอบใช้ราคาซึ่งไม่รวมเงินปันผล",
                   "การขายและซื้อคืนทุกปีมีค่าธรรมเนียมและภาษี ซึ่งยังไม่ได้หักในตัวเลขนี้", _TH_PAST],
        "card": {"qa": [("ถือทั้งปี ได้เท่าไร?", money(grow_all),
                         "เงิน $10,000 ตั้งแต่ปลายปี {} ไม่ขายเลย".format(w.index[0] - 1)),
                        ("ขายหนี พ.ค.–ต.ค. ทุกปี?", money(grow_w),
                         "ถือแค่ พ.ย.–เม.ย. · เงินช่วงที่ขายไม่นับดอกเบี้ย")],
                 "bars_title": "S&P 500 แต่ละครึ่งปี ({}–{})".format(w.index[0], w.index[-1]),
                 "pair_heads": ("โอกาสปิดบวก", "ผลตอบแทนเฉลี่ย"), "pairs_up": True,
                 "pairs": [{"label": label, "left": (v > 0).mean() * 100, "left_text": share((v > 0).mean()),
                            "right": v.mean(), "right_text": pc(v.mean()), "hot": hot}
                           for label, v, hot in (("พ.ย.–เม.ย. ทุกปี", w, False), ("พ.ค.–ต.ค. ทุกปี", s, True),
                                                 ("พ.ย.–เม.ย. 20 ปีหลัง", w20, False),
                                                 ("พ.ค.–ต.ค. 20 ปีหลัง", s20, True))],
                 "take": "ช่วง พ.ค.–ต.ค. ยังปิดบวก *{} ของปี* · ขายหนีจึงพลาดกำไรส่วนนี้".format(share((s > 0).mean()))
                 if (s > 0).mean() >= 0.5 else "ช่วง พ.ค.–ต.ค. ปิดบวกแค่ *{} ของปี*".format(share((s > 0).mean()))},
        "source": "S&P 500 · " + _TH_SRC,
    }


def s_weekday(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1952-12-31")
    r = (px.pct_change() * 100).dropna()
    old, new = r[r.index.year < 2000], r[r.index.year >= 2000]

    def by_day(x):
        g = x.groupby(x.index.weekday)
        return g.mean(), g.apply(lambda v: (v > 0).mean()), g.size()
    oa, ou, _ = by_day(old)
    na, nu, nn = by_day(new)
    mon = r[r.index.weekday == 0]
    y1 = r.index[-1].year
    best, worst = int(na.idxmax()), int(na.idxmin())
    if oa[0] < 0 <= na[0]:
        answer = "เคยเป็นจริงในอดีต: ก่อนปี 2000 วันจันทร์ให้ผลตอบแทนเฉลี่ยติดลบ แต่ตั้งแต่ปี 2000 รูปแบบนี้หายไป"
    elif na[0] < 0:
        answer = "ยังเป็นจริงอยู่: ตั้งแต่ปี 2000 วันจันทร์ยังให้ผลตอบแทนเฉลี่ยติดลบ ({})".format(pc(na[0], 3))
    else:
        answer = "ยังไม่ชัดเจน: วันจันทร์ให้ผลตอบแทนเฉลี่ย {} ก่อนปี 2000 และ {} ตั้งแต่ปี 2000".format(
            pc(oa[0], 3), pc(na[0], 3))
    ex = [("5 วันจันทร์ล่าสุด", ["{}: {}".format(th_day(d), pc(v)) for d, v in mon.iloc[-5:][::-1].items()])]
    yr = r[r.index.year == y1]
    ym = yr[yr.index.weekday == 0]
    if len(ym):
        ex.append(("ปี {} จนถึงปัจจุบัน".format(y1), ["วันจันทร์ปิดบวก {} จาก {} วัน · เฉลี่ย {} · ทุกวันเฉลี่ย {}".format(
            int((ym > 0).sum()), len(ym), pc(ym.mean(), 3), pc(yr.mean(), 3))]))
    d = mon.idxmin()
    ex.append((titled("วันจันทร์ที่ลงแรงที่สุด", d), ["{}: {} · วันทำการถัดไป {}".format(
        th_day(d), pc(mon[d]), pc(r.shift(-1)[d]))]))
    return {
        "key": "weekday",
        "example": ex,
        "question": "S&P 500 วันจันทร์มักปรับตัวลงจริงหรือไม่ (Monday Effect)",
        "question_en": "The 'Monday effect': does the S&P 500 tend to fall on Mondays? Did it change over time?",
        "method": ["ข้อมูล: ผลตอบแทนรายวันของดัชนี S&P 500 ค.ศ. 1953–{} ({:,} วันทำการ)".format(y1, len(r)),
                   "แยกตามวันในสัปดาห์ และแบ่งเป็น 2 ช่วง ได้แก่ 1953–1999 และ 2000–{}".format(y1),
                   "ผลตอบแทนวันจันทร์วัดจากราคาปิดวันศุกร์ จึงรวมผลของข่าวช่วงสุดสัปดาห์ไว้ด้วย"],
        "results": [
            "ค.ศ. 1953–1999: วันจันทร์เฉลี่ย {} · ปิดบวก {} (ทุกวันเฉลี่ย {})".format(pc(oa[0], 3), share(ou[0]),
                                                                                 pc(old.mean(), 3)),
            "ค.ศ. 2000–{}: วันจันทร์เฉลี่ย {} · ปิดบวก {} (ทุกวันเฉลี่ย {})".format(y1, pc(na[0], 3), share(nu[0]),
                                                                                 pc(new.mean(), 3)),
            "ตั้งแต่ปี 2000 วันที่ให้ผลเฉลี่ยดีที่สุดคือวัน{} ({}) · แย่ที่สุดคือวัน{} ({})".format(
                _TH_WEEKDAY[best], pc(na[best], 3), _TH_WEEKDAY[worst], pc(na[worst], 3)),
            "วันจันทร์ที่ลงแรงที่สุด: {} ({}) · ขึ้นแรงที่สุด: {} ({})".format(
                th_day(mon.idxmin()), pc(mon.min()), th_day(mon.idxmax()), pc(mon.max())),
        ],
        "answer": answer,
        "limits": ["ผลตอบแทนเฉลี่ยรายวันมีขนาดเล็กมากเมื่อเทียบกับความผันผวนในแต่ละวัน ความต่างระหว่างวันจึงอาจเป็นเพียงความบังเอิญ",
                   _TH_COSTS, _TH_PAST],
        "card": {"qa": [("ก่อนปี 2000 วันจันทร์?", pc(oa[0], 3),
                         "เฉลี่ยต่อวัน · ปิดบวก {} ของวันจันทร์".format(share(ou[0]))),
                        ("ตั้งแต่ปี 2000?", pc(na[0], 3),
                         "เฉลี่ยต่อวัน · ปิดบวก {} · ทุกวันเฉลี่ย {}".format(share(nu[0]), pc(new.mean(), 3)))],
                 "bars_title": "S&P 500 ผลตอบแทนเฉลี่ยต่อวัน แยกตามวันในสัปดาห์",
                 "bars": _bars(row for d in range(5) if nn.get(d)
                               for row in (("{} · 1953–1999".format(_TH_WEEKDAY[d]), oa[d], pc(oa[d], 3), d == 0),
                                           ("{} · 2000–{}".format(_TH_WEEKDAY[d], y1), na[d], pc(na[d], 3), d == 0))),
                 "take": "*Monday Effect เคยมีจริง แต่หายไปหลังปี 2000*" if oa[0] < 0 <= na[0] else
                         "*วันจันทร์ยังเฉลี่ยติดลบอยู่*" if na[0] < 0 else "*วันจันทร์ไม่ได้ต่างจากวันอื่นชัดเจน*"},
        "source": "S&P 500 · " + _TH_SRC,
    }


def s_best_days(mk: Market) -> Dict:
    tr = mk("^SP500TR")
    r = tr.pct_change().dropna()
    years = (r.index[-1] - tr.index[0]).days / 365.25

    def grow(x):
        v = 10000 * (1 + x).prod()
        return v, ((v / 10000) ** (1 / years) - 1) * 100
    full, cagr = grow(r)
    miss = {}
    for k in (10, 20, 30, 50):
        x = r.copy()
        x[r.nlargest(k).index] = 0
        miss[k] = grow(x)
    best10, worst10 = r.nlargest(10).index, r.nsmallest(10).index
    xw = r.copy()
    xw[worst10] = 0
    no_worst = grow(xw)[0]
    xb = xw.copy()
    xb[best10] = 0
    no_both = grow(xb)[0]
    pos = {d: i for i, d in enumerate(r.index)}
    near = sum(1 for d in best10 if min(abs(pos[d] - pos[w]) for w in worst10) <= 20)
    ma = tr.rolling(200).mean()
    below = sum(1 for d in best10 if tr.shift(1)[d] < ma.shift(1)[d])
    by_year = pd.Series([d.year for d in best10]).value_counts()
    loss = 1 - miss[10][0] / full
    yrs = " · ".join("{} ({} วัน)".format(y, c) for y, c in by_year.sort_index().items())
    ex = []
    for d in r.nlargest(3).index:
        i = pos[d]
        near_r = r.iloc[max(i - 10, 0):i + 11].drop(d)
        w = near_r.idxmin()
        ex.append((titled("{} ({})".format(th_day(d), pc(r[d] * 100)), d), [
            "วันที่ลงแรงที่สุดในช่วง 10 วันทำการก่อนและหลัง: {} ({})".format(th_day(w), pc(r[w] * 100)),
            "หากพลาดวันนี้เพียงวันเดียว เงินปลายทาง {} จะเหลือ {}".format(money(full), money(full / (1 + r[d])))]))
    return {
        "key": "best-days",
        "example": ex,
        "question": "ถือ S&P 500 มา {:.0f} ปี แต่ขายออกแค่ 10 วันที่ขึ้นแรงที่สุด เงินหายไปเท่าไร".format(years),
        "question_en": "How much of the S&P 500's long-run return comes from a handful of best days, and "
                       "when do those best days happen?",
        "method": ["ข้อมูล: ดัชนี S&P 500 Total Return (นำเงินปันผลกลับไปลงทุนต่อ) {} ถึง {} ({:,} วันทำการ)".format(
                       th_day(tr.index[0]), th_day(tr.index[-1]), len(r)),
                   "เริ่มต้นด้วยเงิน $10,000 แล้วเทียบการถือตลอดช่วง กับการพลาดวันที่ขึ้นแรงที่สุด 10, 20, 30 และ 50 วัน",
                   "วันที่พลาดถือว่าอยู่ในเงินสด ได้ผลตอบแทน 0% ในวันนั้น"],
        "results": [
            "ถือตลอดช่วง: {} (เฉลี่ย {}/ปี)".format(money(full), pc(cagr)),
        ] + ["พลาด {} วันที่ดีที่สุด: {} ({}/ปี)".format(k, money(v), pc(c)) for k, (v, c) in miss.items()] + [
            "พลาด 10 วันที่แย่ที่สุด: {} · พลาดทั้ง 10 วันที่ดีที่สุดและ 10 วันที่แย่ที่สุด: {}".format(
                money(no_worst), money(no_both)),
            "{} ใน 10 วันที่ดีที่สุด เกิดห่างจากหนึ่งใน 10 วันที่แย่ที่สุดไม่เกิน 20 วันทำการ".format(near),
            "{} ใน 10 วันที่ดีที่สุด เกิดขณะดัชนีอยู่ใต้เส้นค่าเฉลี่ย 200 วัน (ช่วงตลาดขาลง)".format(below),
            "ปีที่เกิด 10 วันที่ดีที่สุด: " + yrs,
        ],
        "answer": "พลาดเพียง 10 จาก {:,} วัน เงินปลายทางลดลง {} และวันที่ดีที่สุดมักเกิดใกล้กับวันที่แย่ที่สุด".format(
            len(r), share(loss)),
        "limits": ["ไม่มีใครรู้ล่วงหน้าว่าวันใดจะดีที่สุดหรือแย่ที่สุด ทั้งสองกรณีจึงเป็นการทดลองเชิงสมมติฐาน",
                   "วันที่ถือเงินสดไม่ได้นับดอกเบี้ย และยังไม่หักค่าธรรมเนียมหรือภาษี", _TH_PAST],
        "card": {"qa": [("10 วันนี้มากแค่ไหน?", "{:.1f}%".format(10 / len(r) * 100),
                         "ของวันทำการทั้งหมด (10 จาก {:,} วัน)".format(len(r))),
                        ("เงินหายไปเท่าไร?", "−" + share(loss),
                         "จาก {} เหลือ {}".format(money(full), money(miss[10][0])))],
                 "bars_title": "ลงทุน $10,000 ตั้งแต่ปี {} · วันที่ขายออกถือเป็นเงินสด".format(tr.index[0].year),
                 "bars": _bars([("ถือทุกวัน ไม่ขายเลย", full, money(full), True)]
                               + [("ขายออก {} วันที่ขึ้นแรงสุด".format(k), v,
                                   "{} (−{})".format(money(v), share(1 - v / full))) for k, (v, _) in miss.items()]),
                 "take": "{} ใน 10 วันที่ขึ้นแรงที่สุด เกิดห่างวันที่ลงแรงที่สุดไม่เกิน 1 เดือน · "
                         "*ขายหนีตอนตลาดลง จึงมักพลาดวันที่ขึ้นแรงที่สุด*".format(near)},
        "source": "S&P 500 TR · " + _TH_SRC,
    }


_HORIZONS = [("1 วัน", 1), ("1 เดือน", 21), ("1 ปี", 252), ("3 ปี", 756), ("5 ปี", 1260),
             ("10 ปี", 2520), ("15 ปี", 3780), ("20 ปี", 5040)]


def s_holding(mk: Market) -> Dict:
    tr = mk("^SP500TR")
    rows = []
    for label, h in _HORIZONS:
        x = fwd(tr, h).dropna()
        if len(x) < 100:
            continue
        ann = ((1 + x / 100) ** (252 / h) - 1) * 100
        rows.append((label, h, (x < 0).mean(), ann.min(), ann.median(), len(x)))
    zero = next((r for r in rows if r[2] == 0), None)
    results = []
    for label, h, lossp, worst, med, _ in rows:
        line = "ถือ {}: ขาดทุน {} ของช่วงเวลาทั้งหมด".format(label, share(lossp))
        if h >= 252:
            line += " · แย่ที่สุด {}/ปี · {} {}/ปี".format(pc(worst), _TH_MEDIAN, pc(med))
        results.append(line)
    last = rows[-1]
    results.append("การถือ {} เริ่มต้นได้ไม่เกินปี {} ช่วงเวลาที่ทดสอบจึงซ้อนทับกันมาก".format(
        last[0], (tr.index[-1] - pd.Timedelta(days=int(last[1] / 252 * 365.25))).year))
    limits = ["เป็นข้อมูลของตลาดสหรัฐฯ ซึ่งเป็นหนึ่งในตลาดที่ให้ผลดีที่สุดในช่วงเวลานี้ ผลของตลาดอื่นอาจแตกต่างออกไปมาก"]
    nk_line = ""
    try:
        nk = mk("^N225")
        old = nk[nk.index < pd.Timestamp("1991-01-01")]
        peak_d, peak_v = old.idxmax(), old.max()
        back = nk[(nk.index > peak_d) & (nk >= peak_v)]
        if len(back):
            yrs = (back.index[0] - peak_d).days / 365.25
            nk_line = ("ตัวอย่างจากตลาดญี่ปุ่น: Nikkei 225 ทำจุดสูงสุดเมื่อ {} และใช้เวลา {:.0f} ปีจึงกลับมาที่เดิม "
                       "({}, ไม่รวมเงินปันผล)").format(th_day(peak_d), yrs, th_day(back.index[0]))
        else:
            nk_line = "ตัวอย่างจากตลาดญี่ปุ่น: Nikkei 225 ยังไม่กลับไปถึงจุดสูงสุดเมื่อ {} (ไม่รวมเงินปันผล)".format(
                th_day(peak_d))
    except (RuntimeError, requests.RequestException, ValueError) as exc:
        print("[{}] Nikkei left out: {}".format(WHO, exc))
    if nk_line:
        limits.append(nk_line)
    limits += ["ใช้ดัชนีที่รวมเงินปันผลแล้ว แต่ยังไม่หักค่าธรรมเนียมและภาษี", _TH_PAST]
    if zero:
        answer = ("ยิ่งถือนาน โอกาสขาดทุนยิ่งลดลง: ถือ 1 วันขาดทุน {} ของครั้ง "
                  "แต่การถือ {}ขึ้นไปไม่เคยขาดทุนเลยในข้อมูลชุดนี้").format(share(rows[0][2]), zero[0])
    else:
        answer = "ยิ่งถือนาน โอกาสขาดทุนยิ่งลดลง: จาก {} เมื่อถือ 1 วัน เหลือ {} เมื่อถือ {}".format(
            share(rows[0][2]), share(last[2]), last[0])
    ten = next((r for r in rows if r[1] == 2520), last)
    names = {h: label for label, h in _HORIZONS}
    ex, seen = [], set()
    for h_pick, look in ((2520, (252, 1260, 2520, 3780)), (252, (252, 756, 1260, 2520))):
        x = fwd(tr, h_pick).dropna()
        if not len(x):
            continue
        d = x.idxmin()
        if d in seen:
            continue
        seen.add(d)
        parts = ["{} {}".format(names[h], pc(fwd(tr, h)[d])) for h in look if pd.notna(fwd(tr, h)[d])]
        ex.append((titled("ซื้อวันที่ {} (จุดเริ่มต้นที่แย่ที่สุดสำหรับการถือ {})".format(th_day(d), names[h_pick]), d), [
            "ผลตอบแทนรวม (รวมเงินปันผล): " + " · ".join(parts),
            "ถึงปัจจุบัน ({}): {}".format(th_day(tr.index[-1]), pc((tr.iloc[-1] / tr[d] - 1) * 100))]))
    return {
        "key": "holding",
        "example": ex,
        "question": "ลงทุน S&P 500 ต้องถือนานแค่ไหน จึงจะไม่ขาดทุน",
        "question_en": "How does the chance of losing money in the S&P 500 change with how long you hold?",
        "method": ["ข้อมูล: ดัชนี S&P 500 Total Return (นำเงินปันผลกลับไปลงทุนต่อ) {} ถึง {}".format(
                       th_day(tr.index[0]), th_day(tr.index[-1])),
                   "จำลองการซื้อในทุกวันทำการ แล้วถือตั้งแต่ 1 วันถึง 20 ปี จากนั้นนับว่าขาดทุนกี่ครั้ง",
                   "ผลตอบแทนของการถือตั้งแต่ 1 ปีขึ้นไปแสดงเป็นอัตราต่อปี"],
        "results": results,
        "answer": answer,
        "limits": limits,
        "card": {"qa": [("ถือนานแค่ไหน ถึงไม่เคยขาดทุน?", zero[0] if zero else "เกิน " + last[0],
                         "ซื้อวันใดก็ได้ตั้งแต่ปี {} แล้วถือครบ {} ไม่เคยขาดทุนเลย".format(tr.index[0].year, zero[0])
                         if zero else "ถือ {} ยังขาดทุน {} ของช่วงเวลา".format(last[0], share(last[2]))),
                        ("ถ้าถือแค่ 1 วัน?", share(rows[0][2]),
                         "คือโอกาสขาดทุน · เกือบครึ่ง ๆ เหมือนโยนเหรียญ" if rows[0][2] >= 0.4
                         else "คือโอกาสขาดทุน")],
                 "bars_title": "โอกาสขาดทุน เมื่อซื้อ S&P 500 วันใดก็ได้ แล้วถือ… (รวมปันผล)",
                 "bars": _bars(("ถือ " + r[0], r[2] * 100, share(r[2]) if r[2] else "ไม่เคยขาดทุน", not r[2])
                                  for r in rows),
                 "take": "ถือ {} ครึ่งหนึ่งของทุกครั้งได้มากกว่า *{}/ปี* · แย่ที่สุด {}/ปี".format(
                     ten[0], pc(ten[4]), pc(ten[3]))},
        "source": "S&P 500 TR · " + _TH_SRC,
    }


_BUCKETS = [(-999, -20, "ต่ำกว่า -20%"), (-20, -10, "-20% ถึง -10%"), (-10, 0, "-10% ถึง 0%"),
            (0, 10, "0% ถึง 10%"), (10, 20, "10% ถึง 20%"), (20, 30, "20% ถึง 30%"), (30, 999, "30% ขึ้นไป")]


_BUCKET_WORDS = {"ต่ำกว่า -20%": "ขาดทุนเกิน 20%", "-20% ถึง -10%": "ขาดทุน 10–20%", "-10% ถึง 0%": "ขาดทุน 0–10%",
                 "0% ถึง 10%": "กำไร 0–10%", "10% ถึง 20%": "กำไร 10–20%", "20% ถึง 30%": "กำไร 20–30%",
                 "30% ขึ้นไป": "กำไรเกิน 30%"}


def s_annual(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1949-12-01")
    rows = _year_parts(monthly(px, mk.before), 1950)
    ret = pd.Series([r[3] for r in rows], index=[r[0] for r in rows])
    dd, dd_at = {}, {}
    for y in ret.index:
        part = px[(px.index.year == y) | ((px.index.year == y - 1) & (px.index.month == 12))]
        part = part[part.index >= part[part.index.year == y - 1].index[-1]]
        draw = part / part.cummax() - 1
        dd[y], dd_at[y] = draw.min() * 100, draw.idxmin()
    dd = pd.Series(dd)
    n, avg = len(ret), ret.mean()
    lo, hi = round(avg) - 2, round(avg) + 2
    near = int(((ret >= lo) & (ret <= hi)).sum())
    dip_up = int(((dd <= -10) & (ret > 0)).sum())
    counts = [(label, int(((ret >= a) & (ret < b)).sum())) for a, b, label in _BUCKETS]
    top = max(counts, key=lambda c: c[1])[0]
    y0, y1 = ret.index[0], ret.index[-1]
    ex = [("ปี {}".format(y1), ["ทั้งปี {} · ระหว่างปีลงลึกที่สุด {} ({})".format(
        pc(ret[y1]), pc(dd[y1]), th_day(dd_at[y1]))])]
    dips = [y for y in ret.index if dd[y] <= -10 and ret[y] > 0 and y != y1]
    if dips:
        y = dips[-1]
        ex.append((titled("ปี {}".format(y), dd_at[y]), ["ระหว่างปีเคยลง {} ({}) แต่ปิดปีเป็นบวก {}".format(
            pc(dd[y]), th_day(dd_at[y]), pc(ret[y]))]))
    yw = ret.idxmin()
    if yw != y1:
        ex.append((titled("ปี {} (ปีที่แย่ที่สุด)".format(yw), dd_at[yw]), ["ทั้งปี {} · ระหว่างปีลงลึกที่สุด {}".format(
            pc(ret[yw]), pc(dd[yw]))]))
    return {
        "key": "annual",
        "example": ex,
        "question": "S&P 500 ให้ผลตอบแทน 'ใกล้ค่าเฉลี่ยทุกปี' จริงหรือไม่",
        "question_en": "The S&P 500 has a long-run average yearly return, but how often is a year actually "
                       "close to that average? How deep do falls during a year usually go?",
        "method": ["ข้อมูล: ราคาปิดของดัชนี S&P 500 รายปีปฏิทิน ค.ศ. {}–{} ({} ปี)".format(y0, y1, n),
                   "วัดผลตอบแทนของแต่ละปี และการลดลงลึกที่สุดระหว่างปีจากจุดสูงสุดก่อนหน้าในปีนั้น",
                   "นับจำนวนปีที่ผลตอบแทนอยู่ใกล้ค่าเฉลี่ย ({}% ถึง {}%)".format(lo, hi)],
        "results": [
            "ผลตอบแทนเฉลี่ย {}/ปี · {} {}".format(pc(avg), _TH_MEDIAN, pc(ret.median())),
            "ปีที่ผลตอบแทนอยู่ใกล้ค่าเฉลี่ย ({}% ถึง {}%): {} จาก {} ปี".format(lo, hi, near, n),
            "ปีที่ติดลบ: {} จาก {} ปี · ลบเกิน 20%: {} ปี · บวกเกิน 20%: {} ปี".format(
                int((ret < 0).sum()), n, int((ret < -20).sum()), int((ret > 20).sum())),
            "ปีที่ดีที่สุด {} ({}) · ปีที่แย่ที่สุด {} ({})".format(pc(ret.max()), ret.idxmax(), pc(ret.min()), ret.idxmin()),
            "การลดลงลึกที่สุดระหว่างปี: {} {}".format(_TH_MEDIAN, pc(dd.median())),
            "ปีที่ระหว่างปีเคยลง 10% ขึ้นไป แต่ยังปิดปีเป็นบวก: {} ปี".format(dip_up),
            "ปีล่าสุด ({}): {} · ระหว่างปีลงลึกที่สุด {}".format(y1, pc(ret.iloc[-1]), pc(dd.iloc[-1])),
        ],
        "answer": "ค่าเฉลี่ยอยู่ที่ {}/ปี แต่มีเพียง {} จาก {} ปีที่ผลตอบแทนอยู่ใกล้ค่าเฉลี่ย ปีส่วนใหญ่ห่างจากค่าเฉลี่ยมาก".format(
            pc(avg), near, n),
        "limits": [_TH_PRICE_ONLY, "ปีปฏิทินเป็นเพียงการแบ่งช่วงเวลาแบบหนึ่ง ผลตอบแทนของช่วง 12 เดือนอื่นอาจแตกต่างออกไป",
                   _TH_PAST],
        "card": {"qa": [("เฉลี่ยปีละเท่าไร?", pc(avg), "S&P 500 ปี {}–{} ({} ปี, ไม่รวมปันผล)".format(y0, y1, n)),
                        ("กี่ปีที่ได้ใกล้ค่าเฉลี่ย?", "แค่ {} ปี".format(near),
                         "จาก {} ปี ที่ได้ {}% ถึง {}% · ปีส่วนใหญ่ห่างจากค่าเฉลี่ยมาก".format(n, lo, hi))],
                 "bars_title": "S&P 500 แต่ละปีได้เท่าไร (นับจำนวนปี {}–{})".format(y0, y1),
                 "bars": _bars((_BUCKET_WORDS[label], c, "{} ปี".format(c), label == top) for label, c in counts),
                 "take": "ปีที่ติดลบ {} จาก {} ปี · *{} ปีที่ระหว่างปีเคยลงเกิน 10% แต่ยังปิดปีเป็นบวก*".format(
                     int((ret < 0).sum()), n, dip_up)},
        "source": "S&P 500 · " + _TH_SRC,
    }


def _months(pos: Dict, e: Dict) -> int:
    """Months (21 sessions) from a fall's trough back to its old high; at least 1."""
    return max(1, round((pos[e["recovery"]] - pos[e["trough"]]) / 21))


def _recovery_take(done: List[Dict], pos: Dict, th: int) -> str:
    """The card's closing line on recovery times, from the finished falls."""
    back = [((pos[e["recovery"]] - pos[e["trough"]]) / 21, e) for e in done]
    small = [m for m, e in back if e["depth"] > -20]
    bear = [m for m, e in back if e["depth"] <= -20]
    if th < 20 and small and bear:
        return "รอบที่ลงไม่ถึง 20% *ฟื้นภายใน {} เดือนทุกครั้ง* · ส่วนตลาดหมีใช้ราว {:.0f} เดือน".format(
            int(np.ceil(max(small))), float(np.median(bear)))
    if len(back) < 2:
        return ""
    fast, slow = min(back, key=lambda b: b[0]), max(back, key=lambda b: b[0])
    return "ฟื้นเร็วที่สุด {} เดือน · *นานที่สุด {:.1f} ปี* (รอบที่เริ่ม {} {})".format(
        _months(pos, fast[1]), slow[0] / 12, ai._TH_MONTHS[slow[1]["peak"].month - 1], slow[1]["peak"].year)


def s_drawdown(mk: Market, th: int) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    eps = episodes(px, th)
    done = [e for e in eps if e["recovery"] is not None]
    pos = {d: i for i, d in enumerate(px.index)}
    span = (px.index[-1] - px.index[0]).days / 365.25
    depth = pd.Series([e["depth"] for e in eps])
    down_m = pd.Series([(pos[e["trough"]] - pos[e["peak"]]) / 21 for e in eps])
    back_m = pd.Series([(pos[e["recovery"]] - pos[e["trough"]]) / 21 for e in done])
    f1, f3 = fwd(px, 252), fwd(px, 756)
    h1 = pd.Series([f1[e["hit"]] for e in eps]).dropna()
    h3 = pd.Series([f3[e["hit"]] for e in eps]).dropna()
    deepest = min(eps, key=lambda e: e["depth"])
    cur = (px.iloc[-1] / px.max() - 1) * 100
    name = "ปรับฐาน" if th < 20 else "ตลาดหมี"
    results = [
        "ตั้งแต่ปี 1950 S&P 500 ลงจากจุดสูงสุด {}% ขึ้นไปรวม {} ครั้ง หรือเฉลี่ยราวทุก {:.1f} ปี".format(
            th, len(eps), span / len(eps)),
        "ความลึก: {} {} · ลึกที่สุด {} (รอบที่เริ่มจากจุดสูงสุดเมื่อ {})".format(
            _TH_MEDIAN, pc(depth.median(), 1), pc(deepest["depth"], 1), th_day(deepest["peak"])),
        "ระยะเวลา ({}): ขาลงถึงจุดต่ำสุด {:.0f} เดือน · ฟื้นตัวกลับถึงจุดสูงสุดเดิม {:.0f} เดือน".format(
            _TH_MEDIAN, down_m.median(), back_m.median()),
    ]
    if th < 20:
        bear = sum(1 for e in eps if e["depth"] <= -20)
        results.append("ใน {} ครั้งนี้ มี {} ครั้งที่ลงต่อจนถึง 20% ขึ้นไป (กลายเป็นตลาดหมี)".format(len(eps), bear))
        answer = "การ{} {}% เกิดขึ้นราวทุก {:.1f} ปี และส่วนใหญ่ ({} จาก {} ครั้ง) ไม่ได้ลุกลามเป็นตลาดหมี".format(
            name, th, span / len(eps), len(eps) - bear, len(eps))
    else:
        answer = ("ตลาดหมีเกิดขึ้น {} ครั้งในราว {:.0f} ปี และหลังถึงจุดต่ำสุด "
                  "ใช้เวลาฟื้นตัวกลับถึงจุดสูงสุดเดิม ({}) {:.0f} เดือน").format(
            len(eps), span, _TH_MEDIAN, back_m.median())
    if cur > -0.05:
        now = "ปัจจุบัน S&P 500 อยู่ที่จุดสูงสุดเดิม ({})".format(th_day(px.idxmax()))
    else:
        now = "ปัจจุบัน S&P 500 อยู่ต่ำกว่าจุดสูงสุด {:.1f}% (จุดสูงสุดเมื่อ {})".format(-cur, th_day(px.idxmax()))
    results += [
        "ซื้อในวันที่ลงถึง {}% เป็นวันแรก: 1 ปีต่อมาเฉลี่ย {} (เป็นบวก {} ของครั้ง) · 3 ปีต่อมาเฉลี่ย {}".format(
            th, *avg_up(h1), pc(h3.mean())),
        "เทียบกับซื้อวันใดก็ได้: 1 ปีต่อมาเฉลี่ย {} (เป็นบวก {} ของครั้ง) · 3 ปีต่อมาเฉลี่ย {}".format(
            *avg_up(f1), pc(f3.dropna().mean())),
        now,
    ]
    if eps[-1]["recovery"] is None:
        results.append("รอบล่าสุด ซึ่งเริ่มจากจุดสูงสุดเมื่อ {} ยังไม่ฟื้นตัวกลับถึงจุดเดิม".format(th_day(eps[-1]["peak"])))
    tail = eps[-8:]

    def ep_ex(e):
        base = "ในตอน {} {}".format(ai._TH_MONTHS[e["peak"].month - 1], e["peak"].year)
        if th < 20:
            base += " (ลุกลามเป็นตลาดหมี)" if e["depth"] <= -20 else " (ไม่ลุกลามเป็นตลาดหมี)"
        det = ["S&P 500 จาก {:,.0f} ({}) ลงถึง {:,.0f} ({}) รวม {} ใช้เวลา {}".format(
            e["peak_v"], th_day(e["peak"]), e["trough_v"], th_day(e["trough"]), pc(e["depth"], 1),
            span_txt(pos[e["trough"]] - pos[e["peak"]]))]
        if e["recovery"] is not None:
            det.append("กลับถึงจุดสูงสุดเดิมเมื่อ {} หรือ {} หลังจุดต่ำสุด".format(
                th_day(e["recovery"]), span_txt(pos[e["recovery"]] - pos[e["trough"]])))
        if pd.notna(f1[e["hit"]]):
            det.append("ผู้ที่ซื้อในวันแรกที่ลงถึง {}% ({}) มีผลตอบแทน 1 ปีต่อมา {}".format(
                th, th_day(e["hit"]), pc(f1[e["hit"]])))
        return titled(base, e["trough"]), det
    picked = done[-1:]
    if th < 20 and picked:
        other = [e for e in done[:-1] if (e["depth"] <= -20) == (picked[0]["depth"] > -20)]
        picked += other[-1:]
    else:
        picked = done[-2:][::-1]
    return {
        "key": "drawdown-{}".format(th),
        "example": [ep_ex(e) for e in picked],
        "question": "S&P 500 ลง {}% จากจุดสูงสุด เกิดบ่อยแค่ไหน และใช้เวลาฟื้นตัวนานเท่าไร".format(th),
        "question_en": "How often has the S&P 500 fallen {}% or more from its high, how long did those falls "
                       "last, and what came after?".format(th),
        "method": ["ข้อมูล: ราคาปิดรายวันของดัชนี S&P 500 {} ถึง {}".format(th_day(px.index[0]), th_day(px.index[-1])),
                   "นิยาม: นับเป็น 1 ครั้ง เมื่อราคาปิดต่ำกว่าจุดสูงสุดเดิมตั้งแต่ {}% ขึ้นไป "
                   "และสิ้นสุดเมื่อดัชนีทำจุดสูงสุดใหม่".format(th),
                   "วัดความลึก ระยะเวลาขาลง ระยะเวลาฟื้นตัว และผลตอบแทนหลังวันที่ดัชนีลงถึง {}% เป็นวันแรก".format(th)],
        "results": results,
        "answer": answer,
        "limits": [_TH_PRICE_ONLY, _TH_FEW,
                   "ผลนี้มาจากตลาดหุ้นสหรัฐฯ ซึ่งฟื้นตัวได้ทุกครั้งในอดีต ตลาดอื่นบางแห่งเคยใช้เวลาฟื้นตัวนานกว่านี้มาก",
                   _TH_PAST],
        "card": {"qa": [("เกิดบ่อยแค่ไหน?", "ทุก ~{:.1f} ปี".format(span / len(eps)),
                         "{} ครั้ง ตั้งแต่ปี 1950".format(len(eps))),
                        ("ใช้เวลาฟื้นตัวนานเท่าไร?", "~{:.0f} เดือน".format(back_m.median()),
                         "นับจากจุดต่ำสุด · ครึ่งหนึ่งของทุกครั้งฟื้นได้ภายในเวลานี้")],
                 "pairs_title": "{} ครั้งล่าสุด (เดือนที่เริ่มลง)".format(len(tail)),
                 "pair_heads": ("ลงลึกแค่ไหน", "ใช้เวลาฟื้นกี่เดือน"),
                 "pairs": [{"label": "{} {}".format(ai._TH_MONTHS[e["peak"].month - 1], e["peak"].year),
                            "left": -e["depth"], "left_text": pc(e["depth"], 1),
                            "right": None if e["recovery"] is None else _months(pos, e),
                            "right_text": "ยังไม่ฟื้น" if e["recovery"] is None
                            else "{} เดือน".format(_months(pos, e)),
                            "hot": e["recovery"] is None} for e in tail],
                 "take": _recovery_take(done, pos, th)},
        "source": "S&P 500 · " + _TH_SRC,
    }


def _bear_buys(px: pd.Series, eps: List[Dict], level: int, ahead: Dict[str, pd.Series]) -> List[Dict]:
    """The first close `level`% below the high in each bear market that fell that
    far: day, how much further it fell to the trough (%), and the `ahead` returns."""
    out = []
    for e in eps:
        if e["depth"] > -level:
            continue
        seg = px[e["peak"]:e["trough"]]
        d = seg.index[(seg / e["peak_v"] - 1) <= -level / 100][0]
        out.append({"day": d, "ep": e, "more": (e["trough_v"] / px[d] - 1) * 100,
                    **{k: s[d] for k, s in ahead.items()}})
    return out


def _col(buys: List[Dict], k: str) -> pd.Series:
    return pd.Series([x[k] for x in buys], dtype=float).dropna()


def s_bear_buy(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    eps = episodes(px, 20)
    ahead = {k: fwd(px, n) for k, n in (("y1", 252), ("y3", 756), ("y5", 1260))}
    levels = [(lv, b) for lv, b in ((lv, _bear_buys(px, eps, lv, ahead)) for lv in (20, 30, 40))
              if len(_col(b, "y1")) >= 2]
    buys = levels[0][1]
    any_ = {k: s.dropna() for k, s in ahead.items()}
    more = _col(buys, "more")
    worst = min(buys, key=lambda x: x["more"])
    y5 = _col(buys, "y5")
    cur = eps[-1] if eps and eps[-1]["recovery"] is None else None
    now_dd = (px.iloc[-1] / px.max() - 1) * 100
    reached = [lv for lv, _ in levels if cur is not None and cur["depth"] <= -lv]
    results = ["ตั้งแต่ปี 1950 S&P 500 เข้าสู่ตลาดหมี (ลงจากจุดสูงสุด 20% ขึ้นไป) {} ครั้ง".format(len(eps))]
    for lv, b in levels:
        y1, y3, y5_ = _col(b, "y1"), _col(b, "y3"), _col(b, "y5")
        results.append("ซื้อวันแรกที่ลงถึง {}% ({} ครั้ง): 1 ปีต่อมาเฉลี่ย {} (กำไร {} จาก {} ครั้ง) · 3 ปี {} · "
                       "5 ปี {} (กำไร {} จาก {} ครั้ง)".format(
                           lv, len(b), pc(y1.mean()), int((y1 > 0).sum()), len(y1), pc(y3.mean()),
                           pc(y5_.mean()), int((y5_ > 0).sum()), len(y5_)))
    results += [
        "เทียบกับซื้อวันใดก็ได้: 1 ปีต่อมาเฉลี่ย {} · 3 ปี {} · 5 ปี {} (กำไร {} ของช่วงเวลา)".format(
            pc(any_["y1"].mean()), pc(any_["y3"].mean()), pc(any_["y5"].mean()), share((any_["y5"] > 0).mean())),
        "หลังซื้อตอนลง 20% ดัชนีลงต่ออีกจนถึงจุดต่ำสุด: {} {} · มากที่สุด {} (ซื้อเมื่อ {})".format(
            _TH_MEDIAN, pc(more.median(), 1), pc(worst["more"], 1), th_day(worst["day"])),
        "ปัจจุบัน S&P 500 อยู่ต่ำกว่าจุดสูงสุด {:.1f}% (จุดสูงสุดเมื่อ {})".format(-now_dd, th_day(px.idxmax()))
        if now_dd < -0.05 else "ปัจจุบัน S&P 500 อยู่ที่จุดสูงสุดเดิม ({})".format(th_day(px.idxmax())),
    ]
    if cur is not None:
        results.append("ขณะนี้อยู่ในตลาดหมีที่เริ่มจากจุดสูงสุดเมื่อ {} ลงไปแล้วลึกสุด {}".format(
            th_day(cur["peak"]), pc(cur["depth"], 1)))

    def ex(x):
        e = x["ep"]
        det = ["ซื้อวันแรกที่ลงถึง 20% คือ {} ที่ {:,.0f} จุด จากนั้นลงต่ออีก {} ถึงจุดต่ำสุด {}".format(
            th_day(x["day"]), px[x["day"]], pc(x["more"], 1), th_day(e["trough"]))]
        got = ["{} {}".format(n, pc(x[k])) for k, n in (("y1", "1 ปี"), ("y3", "3 ปี"), ("y5", "5 ปี"))
               if pd.notna(x[k])]
        if got:
            det.append("ผลตอบแทนหลังซื้อ: " + " · ".join(got))
        return titled("ตลาดหมีที่เริ่ม {} {}".format(ai._TH_MONTHS[e["peak"].month - 1], e["peak"].year), e["trough"]), det
    y1 = _col(buys, "y1")
    return {
        "key": "bear-buy",
        "example": [ex(x) for x in buys[-2:][::-1]],
        "question": "ซื้อ S&P 500 ตอนเข้าตลาดหมี (ลง 20%) ถือต่อ 1–5 ปี ได้ผลตอบแทนเท่าไร",
        "question_en": "If you bought the S&P 500 once it was 20%, 30% or 40% below its high (a bear market), "
                       "what did you earn 1, 3 and 5 years later, and how much further did it fall first?",
        "method": ["ข้อมูล: ราคาปิดรายวันของดัชนี S&P 500 {} ถึง {}".format(th_day(px.index[0]), th_day(px.index[-1])),
                   "ตลาดหมี: ราคาปิดต่ำกว่าจุดสูงสุดเดิมตั้งแต่ 20% ขึ้นไป จนกว่าจะทำจุดสูงสุดใหม่",
                   "ซื้อในวันแรกที่ดัชนีลงถึง 20%, 30% และ 40% ของแต่ละรอบ แล้ววัดผลตอบแทน 1, 3 และ 5 ปีต่อมา "
                   "เทียบกับการซื้อวันใดก็ได้"],
        "results": results,
        "answer": ("ซื้อตอนลง 20% แล้วถือ 1 ปี เฉลี่ย {} เทียบกับวันทั่วไป {} และถือ 5 ปี กำไร {} จาก {} ครั้ง "
                   "แต่หลังซื้อ ดัชนีมักลงต่ออีกราว {:.1f}% ({}) ก่อนถึงจุดต่ำสุด").format(
            pc(y1.mean()), pc(any_["y1"].mean()), int((y5 > 0).sum()), len(y5), -more.median(), _TH_MEDIAN),
        "limits": [_TH_PRICE_ONLY, _TH_FEW,
                   "ผลนี้มาจากตลาดหุ้นสหรัฐฯ ซึ่งฟื้นตัวได้ทุกครั้งในอดีต ตลาดอื่นบางแห่งเคยใช้เวลาฟื้นตัวนานกว่านี้มาก",
                   _TH_PAST],
        "card": {"qa": [("ซื้อตอนลง 20% ถือ 1 ปี?", pc(y1.mean(), 1),
                         "เฉลี่ย {} ครั้ง · ซื้อวันทั่วไป {}".format(len(y1), pc(any_["y1"].mean(), 1))),
                        ("ซื้อแล้ว ลงต่ออีกเท่าไร?", pc(more.median(), 1),
                         "ค่ากลาง ก่อนถึงจุดต่ำสุด · แย่สุด {} ({})".format(pc(worst["more"], 1), worst["day"].year))],
                 "pairs_title": "ผลตอบแทนเฉลี่ย ตามจุดที่ซื้อ (ตั้งแต่ปี 1950)",
                 "pair_heads": ("ถือ 1 ปี", "ถือ 5 ปี"),
                 "pairs_up": True,
                 "pairs": [{"label": "ซื้อตอนลง {}% ({} ครั้ง)".format(lv, len(b)),
                            "left": _col(b, "y1").mean(), "left_text": pc(_col(b, "y1").mean(), 1),
                            "right": _col(b, "y5").mean(), "right_text": pc(_col(b, "y5").mean(), 1),
                            "hot": bool(reached) and lv == reached[-1]} for lv, b in levels]
                 + [{"label": "ซื้อวันใดก็ได้", "left": any_["y1"].mean(), "left_text": pc(any_["y1"].mean(), 1),
                     "right": any_["y5"].mean(), "right_text": pc(any_["y5"].mean(), 1)}],
                 "take": "ซื้อตอนลง 20% แม้ไม่ตรงจุดต่ำสุด ถือ 5 ปี *กำไร {} จาก {} ครั้ง*".format(
                     int((y5 > 0).sum()), len(y5))},
        "source": "S&P 500 · " + _TH_SRC,
    }


_TH_SRC_FRED = "Yahoo Finance · FRED · คำนวณโดยเพจ"  # "... FRED (St. Louis Fed) · computed by the Page"
_TH_NBER = "ช่วงเศรษฐกิจถดถอยตามการกำหนดของ NBER (ข้อมูล USREC จาก FRED) ซึ่งประกาศย้อนหลังหลายเดือน"


def _mon_year(d) -> str:
    """ "ก.ย. 2024" """
    return "{} {}".format(ai._TH_MONTHS[d.month - 1], d.year)


def _rec_set(mk: Market) -> set:
    """The months (pd.Period) of US recessions."""
    rec = recession_months(mk)
    return {d.to_period("M") for d in rec.index[rec == 1]}


def _rec_within(rec: set, d, months_before: int, months_after: int) -> bool:
    p = pd.Period(d, "M")
    return any((p + k) in rec for k in range(-months_before, months_after + 1))


def _yearly(s: pd.Series) -> pd.Series:
    """% change of each full calendar year (the year still running left out)."""
    y = s.groupby(s.index.year).last().pct_change().dropna() * 100
    last = s.index[-1]
    return y if (last.month == 12 and last.day >= 24) else y[y.index < last.year]


def s_thb(mk: Market) -> Dict:
    tr, fx = mk("^SP500TR"), mk("THB=X")
    fx_d = fx.reindex(tr.index).ffill().dropna()
    usd = tr.reindex(fx_d.index)
    thb = usd * fx_d
    tab = pd.DataFrame({"usd": _yearly(usd), "thb": _yearly(thb)}).dropna()
    tab["fx"] = tab["thb"] - tab["usd"]
    if len(tab) < 5:
        raise RuntimeError("too few years of USD/THB")
    yrs = (usd.index[-1] - usd.index[0]).days / 365.25
    cu = ((usd.iloc[-1] / usd.iloc[0]) ** (1 / yrs) - 1) * 100
    ct = ((thb.iloc[-1] / thb.iloc[0]) ** (1 / yrs) - 1) * 100
    hurt = int((tab["fx"] < 0).sum())
    worst, best = tab["fx"].idxmin(), tab["fx"].idxmax()
    down = tab[tab["usd"] < 0]
    start = _mon_year(usd.index[0])
    results = [
        "ตั้งแต่ {} ถึง {}: S&P 500 (รวมปันผล) ในรูปดอลลาร์ {}/ปี · ในรูปเงินบาท {}/ปี".format(
            start, th_day(usd.index[-1]), pc(cu), pc(ct)),
        "ค่าเงินบาทจาก {:.2f} เป็น {:.2f} บาทต่อดอลลาร์ ({})".format(
            fx_d.iloc[0], fx_d.iloc[-1], "บาทแข็งค่าขึ้น" if fx_d.iloc[-1] < fx_d.iloc[0] else "บาทอ่อนค่าลง"),
        "รายปี: ค่าเงินทำให้ผลตอบแทนเงินบาทต่ำกว่าดอลลาร์ {} จาก {} ปี และสูงกว่า {} ปี".format(
            hurt, len(tab), len(tab) - hurt),
        "ปีที่ค่าเงินฉุดมากที่สุด: {} (ดอลลาร์ {} · เงินบาท {}) · ช่วยมากที่สุด: {} (ดอลลาร์ {} · เงินบาท {})".format(
            worst, pc(tab.at[worst, "usd"], 1), pc(tab.at[worst, "thb"], 1),
            best, pc(tab.at[best, "usd"], 1), pc(tab.at[best, "thb"], 1)),
    ]
    if len(down):
        results.append("ปีที่ S&P 500 ติดลบ ({}): ค่าเงินทำให้ต่างจากดอลลาร์เฉลี่ย {}".format(
            ", ".join(str(y) for y in down.index), pc(down["fx"].mean(), 1)))
    tail = tab.tail(12)
    return {
        "key": "thb",
        "example": [("ปี {}".format(y), ["S&P 500 ในรูปดอลลาร์ {} แต่ในรูปเงินบาท {} (ค่าเงินทำให้ต่างกัน {})".format(
            pc(tab.at[y, "usd"], 1), pc(tab.at[y, "thb"], 1), pc(tab.at[y, "fx"], 1))]) for y in (worst, best)],
        "question": "ลงทุน S&P 500 เป็นเงินบาท ได้ผลตอบแทนต่างจากดอลลาร์แค่ไหน",
        "question_en": "For a Thai investor, how different is the S&P 500's return in baht from its return "
                       "in US dollars, year by year and over the long run?",
        "method": ["ข้อมูล: ดัชนี S&P 500 Total Return (รวมเงินปันผล) และอัตราแลกเปลี่ยน USD/THB รายวัน "
                   "{} ถึง {}".format(th_day(usd.index[0]), th_day(usd.index[-1])),
                   "ผลตอบแทนเงินบาท = มูลค่าดัชนีในรูปดอลลาร์ คูณอัตราแลกเปลี่ยนของวันเดียวกัน",
                   "เทียบผลตอบแทนรายปี (ปีปฏิทินที่ครบปี) และผลตอบแทนเฉลี่ยต่อปีตลอดช่วง"],
        "results": results,
        "answer": "ระยะยาว เงินบาทได้ {}/ปี เทียบกับดอลลาร์ {}/ปี แต่รายปีค่าเงินทำให้ต่างกันได้ตั้งแต่ {} ถึง {}".format(
            pc(ct, 1), pc(cu, 1), pc(tab["fx"].min(), 1), pc(tab["fx"].max(), 1)),
        "limits": ["ยังไม่หักค่าธรรมเนียมกองทุน ภาษี และต้นทุนการแลกเงิน กองทุนที่ป้องกันความเสี่ยงค่าเงิน "
                   "(hedged) จะได้ผลใกล้เคียงผลตอบแทนในรูปดอลลาร์มากกว่า",
                   "ข้อมูลอัตราแลกเปลี่ยนเริ่มปลายปี 2003 จึงครอบคลุมเพียงราว {:.0f} ปี".format(yrs), _TH_PAST],
        "card": {"qa": [("ถือยาว ค่าเงินทำให้ต่างเท่าไร?", "{}/ปี".format(pc(ct - cu, 1)),
                         "บาท {}/ปี · ดอลลาร์ {}/ปี (ตั้งแต่ {})".format(pc(ct, 1), pc(cu, 1), start)),
                        ("ค่าเงินฉุดบ่อยแค่ไหน?", "{} จาก {} ปี".format(hurt, len(tab)),
                         "แย่สุด {} {} · ดีสุด {} {}".format(worst, pc(tab.at[worst, "fx"], 1),
                                                           best, pc(tab.at[best, "fx"], 1)))],
                 "bars_title": "ผลตอบแทนเงินบาท ต่างจากดอลลาร์กี่ % (รายปี)",
                 "bars": _bars([(str(y), r["fx"], pc(r["fx"], 1), y == tail.index[-1]) for y, r in tail.iterrows()]),
                 "take": "บาทอ่อน = ได้เพิ่ม · บาทแข็ง = ได้ลดลง · *ระยะยาวต่างกันแค่ {:.1f}% ต่อปี*".format(
                     abs(ct - cu))},
        "source": "S&P 500 TR · THB · " + _TH_SRC,
    }


def _wait_dip(px: pd.Series, dip: int, wait: int = 252) -> Tuple[float, np.ndarray]:
    """Each day: wait for a close `dip`% below that day's, at most `wait` sessions,
    then buy (at the dip, or at the last day of waiting). (share of days the dip
    came, % paid against buying that day)."""
    v = px.values
    n = len(v) - wait
    got, paid = 0, np.empty(n)
    for i in range(n):
        w = v[i + 1:i + 1 + wait]
        hit = np.flatnonzero(w <= v[i] * (1 - dip / 100))
        if hit.size:
            got += 1
            paid[i] = w[hit[0]] / v[i] - 1
        else:
            paid[i] = w[-1] / v[i] - 1
    return got / n, paid * 100


def s_wait_dip(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    rows = [(dip, *_wait_dip(px, dip)) for dip in (3, 5, 10, 20)]
    five = next(r for r in rows if r[0] == 5)
    cost = [r[2].mean() for r in rows]
    rising = all(a < b for a, b in zip(cost, cost[1:]))
    n = len(five[2])   # the days with a full year after them
    results = ["วันเริ่มรอ: ทุกวันทำการ {} ถึง {} ({:,} วัน)".format(th_day(px.index[0]), th_day(px.index[n - 1]), n)]
    for dip, came, paid in rows:
        results.append("รอย่อ {}%: ได้ซื้อตอนย่อภายใน 1 ปี {} ของวัน · ราคาที่ได้ซื้อเทียบกับซื้อเลย เฉลี่ย {} · "
                       "จ่ายแพงกว่าซื้อเลย {} ของวัน".format(dip, share(came), pc(paid.mean(), 1), share((paid > 0).mean())))
    worse = five[2][five[2] > 0]
    results.append("กรณีรอย่อ 5% แล้วไม่ได้ย่อ: ต้องซื้อแพงกว่าวันแรกเฉลี่ย {}".format(pc(worse.mean(), 1)))
    paid5 = five[2].mean()
    return {
        "key": "wait-dip",
        "example": [],
        "question": "รอให้ S&P 500 ย่อก่อนค่อยซื้อ คุ้มกว่าซื้อเลยจริงไหม",
        "question_en": "If you wait for the S&P 500 to dip 3%, 5%, 10% or 20% before buying (giving up after a "
                       "year), how often does the dip come, and do you end up paying less or more?",
        "method": ["ข้อมูล: ราคาปิดรายวันของดัชนี S&P 500 {} ถึง {}".format(th_day(px.index[0]), th_day(px.index[-1])),
                   "ทุกวันทำการ: ผู้ที่รอจะซื้อเมื่อราคาลงจากวันนั้น 3%, 5%, 10% หรือ 20% ภายใน 1 ปี "
                   "ถ้าไม่ลงถึง จะยอมซื้อในวันครบ 1 ปี",
                   "เทียบราคาที่ได้ซื้อกับการซื้อในวันแรกเลย"],
        "results": results,
        "answer": "รอย่อ 5% ได้ซื้อตอนย่อจริงเพียง {} ของวัน และโดยเฉลี่ยจ่าย{}กว่าซื้อเลย {:.1f}%".format(
            share(five[1]), "แพง" if paid5 > 0 else "ถูก", abs(paid5)),
        "limits": [_TH_PRICE_ONLY + " (ผู้ที่รอยังไม่ได้รับเงินปันผลระหว่างรอ)",
                   "ระหว่างรอ เงินสดอาจได้ดอกเบี้ย ซึ่งการทดสอบนี้ไม่ได้นับรวม", _TH_PAST],
        "card": {"qa": [("รอย่อ 5% ได้ซื้อจริงบ่อยแค่ไหน?", share(five[1]),
                         "ภายใน 1 ปี · ที่เหลือราคาไม่ลงถึง ต้องซื้อแพงขึ้น"),
                        ("สุดท้ายจ่ายแพงหรือถูกกว่า?", "{}กว่า {:.1f}%".format("แพง" if paid5 > 0 else "ถูก", abs(paid5)),
                         "ราคาที่ได้ซื้อเฉลี่ย เทียบกับซื้อวันนั้นเลย")],
                 "pairs_title": "ทุกวันตั้งแต่ปี 1950 · รอได้นานสุด 1 ปี",
                 "pair_heads": ("ได้ซื้อตอนย่อ", "จ่ายเพิ่มเฉลี่ย"),
                 "pairs_up": True,
                 "pairs": [{"label": "รอย่อ {}%".format(dip), "left": came * 100, "left_text": share(came),
                            "right": paid.mean(), "right_text": pc(paid.mean(), 1), "hot": dip == 5}
                           for dip, came, paid in rows],
                 "take": ("ยิ่งรอย่อลึก *ยิ่งจ่ายแพงขึ้น* เพราะตลาดขึ้นมากกว่าลง" if rising else
                          "รอย่อ 5% *จ่ายแพงกว่าซื้อเลย {} ของวัน*".format(share((five[2] > 0).mean())))},
        "source": "S&P 500 · " + _TH_SRC,
    }


def s_nikkei(mk: Market) -> Dict:
    nk = mk("^N225")
    big = min(episodes(nk, 20), key=lambda e: e["depth"])
    years = ((big["recovery"] or nk.index[-1]) - big["peak"]).days / 365.25
    part = nk[big["peak"]:]
    mon = part.groupby(part.index.to_period("M")).last()
    gain = (1 / mon).cumsum() * mon / pd.Series(range(1, len(mon) + 1), index=mon.index) - 1
    first_up = gain.index[gain > 0][0] if (gain > 0).any() else None
    stays = gain.index[(gain > 0) & (gain[::-1].cummin()[::-1] > 0)]
    up_y = (first_up.to_timestamp() - big["peak"]).days / 365.25 if first_up is not None else None
    stay_y = (stays[0].to_timestamp() - big["peak"]).days / 365.25 if len(stays) else None

    def worst(sym, start, name):
        s = since(mk(sym), start)
        e = min(episodes(s, 20), key=lambda x: x["depth"])
        return name, e
    others = [worst("^GSPC", "1928-01-01", "S&P 500"), worst("^IXIC", "1971-01-01", "Nasdaq")]
    sp50 = since(mk("^GSPC"), "1950-01-01")
    others += [("S&P 500", e) for e in episodes(sp50, 40)]
    seen, rows = set(), [("Nikkei", big)]
    for name, e in others:
        if (name, e["peak"]) not in seen:
            seen.add((name, e["peak"]))
            rows.append((name, e))
    rows = rows[:1] + sorted(rows[1:], key=lambda r: r[1]["depth"])

    def yrs(e):
        return None if e["recovery"] is None else (e["recovery"] - e["peak"]).days / 365.25
    results = [
        "Nikkei 225 ทำจุดสูงสุด {:,.0f} จุด เมื่อ {} แล้วลงลึกที่สุด {} ถึง {} จุด ({})".format(
            big["peak_v"], th_day(big["peak"]), pc(big["depth"], 1), "{:,.0f}".format(big["trough_v"]),
            th_day(big["trough"])),
        ("กลับถึงจุดสูงสุดเดิมเมื่อ {} รวม {:.1f} ปี".format(th_day(big["recovery"]), years)
         if big["recovery"] is not None else "ยังไม่กลับถึงจุดสูงสุดเดิม ผ่านมาแล้ว {:.1f} ปี".format(years)),
    ]
    if up_y is not None:
        results.append("ทยอยซื้อเท่ากันทุกเดือน (DCA) ตั้งแต่เดือนที่เป็นจุดสูงสุด: มีกำไรครั้งแรกหลัง {:.1f} ปี "
                       "และกำไรต่อเนื่องตั้งแต่ {} ({:.1f} ปี) · ปัจจุบัน {}".format(
                           up_y, _mon_year(stays[0].to_timestamp()) if len(stays) else "-", stay_y or 0,
                           pc(gain.iloc[-1] * 100, 1)))
    results += ["{} เมื่อ {}: ลงลึกสุด {} · {}".format(
        n, _mon_year(e["peak"]), pc(e["depth"], 1),
        "กลับถึงจุดสูงสุดเดิมใน {:.1f} ปี".format(yrs(e)) if yrs(e) is not None else "ยังไม่ฟื้น")
        for n, e in rows[1:]]
    return {
        "key": "nikkei",
        "example": [],
        "question": ("Nikkei 225 ใช้เวลา {:.0f} ปีกว่าจะฟื้น ตลาดหุ้นฟื้นเร็วเสมอจริงหรือ" if big["recovery"] is not None
                     else "Nikkei 225 ผ่านไป {:.0f} ปียังไม่ฟื้น ตลาดหุ้นฟื้นเร็วเสมอจริงหรือ").format(years),
        "question_en": "Japan's Nikkei 225 took decades to regain its 1989 high: how does that compare with the "
                       "worst US crashes, and how did monthly investing from the top work out?",
        "method": ["ข้อมูล: ราคาปิดรายวันของ Nikkei 225 ({} ถึง {}), S&P 500 (ตั้งแต่ปี 1928) และ Nasdaq".format(
                       th_day(nk.index[0]), th_day(nk.index[-1])),
                   "วัดการลดลงจากจุดสูงสุด และเวลาจนกลับถึงจุดสูงสุดเดิม",
                   "DCA: ซื้อด้วยเงินเท่ากันทุกสิ้นเดือน เริ่มจากเดือนที่เป็นจุดสูงสุด"],
        "results": results,
        "answer": ("Nikkei 225 ใช้เวลา {:.1f} ปีกว่าจะกลับถึงจุดสูงสุดปี {}{}" if big["recovery"] is not None
                   else "ผ่านไป {:.1f} ปี Nikkei 225 ยังไม่กลับถึงจุดสูงสุดปี {}{}").format(
            years, big["peak"].year,
            " แต่การทยอยซื้อทุกเดือนตั้งแต่จุดสูงสุด มีกำไรครั้งแรกหลัง {:.1f} ปี".format(up_y) if up_y else ""),
        "limits": ["ใช้ราคาดัชนีซึ่งไม่รวมเงินปันผล หากรวมเงินปันผล เวลาฟื้นตัวจะสั้นกว่านี้",
                   "ผลตอบแทนในรูปเงินเยน ยังไม่รวมผลของค่าเงิน", _TH_PAST],
        "card": {"qa": [("กว่าจะกลับถึงจุดสูงสุดเดิม?",
                         "{:.0f} ปี".format(years) if big["recovery"] is not None else "{:.0f} ปี+".format(years),
                         "{} → {} · ลงลึกสุด {}".format(_mon_year(big["peak"]),
                                                        _mon_year(big["recovery"]) if big["recovery"] is not None
                                                        else "ยังไม่ฟื้น", pc(big["depth"], 1))),
                        ("ถ้าทยอยซื้อทุกเดือน (DCA)?", "กำไรใน {:.0f} ปี".format(up_y) if up_y else "ยังขาดทุน",
                         "เริ่ม DCA ที่จุดสูงสุด · กำไรต่อเนื่องหลัง {:.0f} ปี".format(stay_y) if stay_y else
                         "เริ่ม DCA ที่จุดสูงสุด")],
                 "pairs_title": "ตลาดหุ้นที่ลงหนักที่สุด (ปีที่เป็นจุดสูงสุด)",
                 "pair_heads": ("ลงลึกสุด", "กลับถึงจุดเดิม"),
                 "pairs": [{"label": "{} {}".format(n, e["peak"].year), "left": -e["depth"],
                            "left_text": pc(e["depth"], 1), "right": yrs(e),
                            "right_text": "{:.1f} ปี".format(yrs(e)) if yrs(e) is not None else "ยังไม่ฟื้น",
                            "hot": n == "Nikkei"} for n, e in rows[:6]],
                 "take": "ตลาดเดียวอาจฟื้นช้าหลายสิบปี · *DCA จากจุดสูงสุด กำไรใน {:.0f} ปี*".format(up_y)
                 if up_y else "ตลาดเดียวอาจใช้เวลาฟื้นหลายสิบปี"},
        "source": "Nikkei · S&P 500 · " + _TH_SRC,
    }


def s_fed_cut(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    tgt = fed_target(mk)
    rec = _rec_set(mk)
    y1, m6 = fwd(px, 252), fwd(px, 126)
    cuts = []
    for d in first_cuts(tgt):
        if (d - tgt.index[0]).days <= 365:   # the series starts in a cycle: its first cut isn't one
            continue
        s = px.index[px.index.searchsorted(d)] if d <= px.index[-1] else None
        if s is None:
            continue
        before = tgt[tgt.index < d].iloc[-1]
        cuts.append({"day": s, "from": before, "to": tgt[d], "rec": _rec_within(rec, d, 0, 12),
                     "y1": y1[s], "m6": m6[s]})
    done = [c for c in cuts if pd.notna(c["y1"])]
    if len(done) < 4:
        raise RuntimeError("too few Fed cutting cycles")
    r1 = pd.Series([c["y1"] for c in done])
    with_r = pd.Series([c["y1"] for c in done if c["rec"]])
    no_r = pd.Series([c["y1"] for c in done if not c["rec"]])
    any1 = y1.dropna()
    results = ["ตั้งแต่ปี {} Fed เริ่มรอบลดดอกเบี้ย {} ครั้ง (ครั้งแรกของแต่ละรอบ คือการลดที่ไม่มีการลดในปีก่อนหน้า)".format(
        tgt.index[0].year, len(cuts))]
    results += ["{}: {}% → {}% · S&P 500 6 เดือนต่อมา {} · 1 ปีต่อมา {}{}".format(
        th_day(c["day"]), "{:g}".format(c["from"]), "{:g}".format(c["to"]),
        pc(c["m6"], 1) if pd.notna(c["m6"]) else "-", pc(c["y1"], 1) if pd.notna(c["y1"]) else "ยังไม่ครบ 1 ปี",
        " (เศรษฐกิจถดถอยตามมาภายใน 1 ปี)" if c["rec"] else "") for c in cuts]
    results += ["1 ปีหลังลดครั้งแรก: S&P 500 ขึ้น {} จาก {} ครั้ง เฉลี่ย {} · ซื้อวันใดก็ได้เฉลี่ย {}".format(
        int((r1 > 0).sum()), len(r1), pc(r1.mean(), 1), pc(any1.mean(), 1))]
    if len(with_r) and len(no_r):
        results.append("เมื่อเศรษฐกิจถดถอยตามมา ({} ครั้ง) 1 ปีต่อมาเฉลี่ย {} · ไม่ถดถอย ({} ครั้ง) เฉลี่ย {}".format(
            len(with_r), pc(with_r.mean(), 1), len(no_r), pc(no_r.mean(), 1)))
    qa2 = (("ถ้าเศรษฐกิจถดถอยตามมา?", pc(with_r.mean(), 1),
            "เฉลี่ย 1 ปี ({} ครั้ง) · ไม่ถดถอย {}".format(len(with_r), pc(no_r.mean(), 1)))
           if len(with_r) and len(no_r) else ("ซื้อวันใดก็ได้?", pc(any1.mean(), 1), "1 ปีต่อมา เฉลี่ย"))
    return {
        "key": "fed-cut",
        "example": [],
        "question": "Fed เริ่มลดดอกเบี้ย S&P 500 ขึ้นหรือลง",
        "question_en": "What did the S&P 500 do in the 6 and 12 months after the Fed's first rate cut of a "
                       "cycle, and did it matter whether a recession followed?",
        "method": ["ข้อมูล: เป้าหมายอัตราดอกเบี้ยนโยบายของ Fed (Fed funds target จาก FRED ตั้งแต่ปี {}) "
                   "และราคาปิดดัชนี S&P 500".format(tgt.index[0].year),
                   "ครั้งแรกของรอบ: การลดดอกเบี้ยที่ไม่มีการลดในช่วง 1 ปีก่อนหน้า",
                   "วัดผลตอบแทน S&P 500 6 เดือนและ 1 ปีหลังวันที่ลด และแยกตามว่ามีเศรษฐกิจถดถอยภายใน 1 ปีหรือไม่"],
        "results": results,
        "answer": "1 ปีหลัง Fed เริ่มลดดอกเบี้ย S&P 500 ขึ้น {} จาก {} ครั้ง ผลแย่เกิดในรอบที่เศรษฐกิจถดถอยตามมา".format(
            int((r1 > 0).sum()), len(r1)) if len(with_r) else "1 ปีหลัง Fed เริ่มลดดอกเบี้ย S&P 500 ขึ้น {} จาก {} ครั้ง".format(
            int((r1 > 0).sum()), len(r1)),
        "limits": [_TH_PRICE_ONLY, _TH_FEW, _TH_NBER, _TH_PAST],
        "card": {"qa": [("1 ปีหลังลดครั้งแรก หุ้นขึ้นบ่อยแค่ไหน?", "{} จาก {} ครั้ง".format(int((r1 > 0).sum()), len(r1)),
                         "เฉลี่ย {} · ซื้อวันใดก็ได้ {}".format(pc(r1.mean(), 1), pc(any1.mean(), 1))), qa2],
                 "bars_title": "S&P 500 1 ปีหลัง Fed เริ่มลดดอกเบี้ย",
                 "bars": _bars([("{}{}".format(_mon_year(c["day"]), " · ถดถอย" if c["rec"] else ""),
                                 c["y1"] if pd.notna(c["y1"]) else 0,
                                 pc(c["y1"], 1) if pd.notna(c["y1"]) else "ยังไม่ครบปี", pd.isna(c["y1"]))
                                for c in cuts]
                               + [("ซื้อวันใดก็ได้", any1.mean(), pc(any1.mean(), 1))]),
                 "take": "หุ้นขึ้นหรือลงหลังลดดอกเบี้ย ขึ้นกับว่า *เศรษฐกิจถดถอยตามมาหรือไม่*"},
        "source": "S&P 500 · " + _TH_SRC_FRED,
    }


def s_yield_curve(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    spread = (mk("^TNX") - mk("^IRX")).dropna()
    avg = spread.rolling(20).mean()
    rec = _rec_set(mk)
    rec_starts = sorted(p for p in rec if (p - 1) not in rec)
    y1 = fwd(px, 252)
    inv = []
    for d in spread.index[first_hits(avg < 0, 252)]:
        s = px.index[px.index.searchsorted(d)]
        after = avg[d:]
        end = after.index[after >= 0][0] if (after >= 0).any() else None
        nxt = next((p for p in rec_starts if p >= pd.Period(d, "M")), None)
        lag = (nxt - pd.Period(d, "M")).n if nxt is not None else None
        settled = (px.index[-1] - d).days > 730
        inv.append({"day": s, "end": end, "lag": lag if lag is not None and lag <= 24 else None,
                    "settled": settled or (lag is not None and lag <= 24), "y1": y1[s]})
    known = [x for x in inv if x["settled"]]
    hit = [x for x in known if x["lag"] is not None]
    done = pd.Series([x["y1"] for x in inv if pd.notna(x["y1"])])
    if len(known) < 4 or len(done) < 4:
        raise RuntimeError("too few yield curve inversions")
    lag_med = float(np.median([x["lag"] for x in hit])) if hit else None
    any1 = y1.dropna()
    now = spread.iloc[-1]
    results = ["ตั้งแต่ปี {} yield curve (ผลตอบแทนพันธบัตร 10 ปี ลบ ตั๋วเงินคลัง 3 เดือน) กลับหัว {} ครั้ง".format(
        spread.index[0].year, len(inv))]
    results += ["{}: กลับหัว{} · เศรษฐกิจถดถอย{} · S&P 500 1 ปีต่อมา {}".format(
        th_day(x["day"]), " {:.0f} เดือน".format((x["end"] - x["day"]).days / 30.4) if x["end"] is not None else " (ยังไม่จบ)",
        "ตามมาใน {} เดือน".format(x["lag"]) if x["lag"] is not None else
        ("ไม่เกิดภายใน 2 ปี" if x["settled"] else "ยังไม่เกิด (ยังไม่ครบ 2 ปี)"),
        pc(x["y1"], 1) if pd.notna(x["y1"]) else "ยังไม่ครบ 1 ปี") for x in inv]
    results += ["1 ปีหลังกลับหัว S&P 500 ขึ้น {} จาก {} ครั้ง เฉลี่ย {} · ซื้อวันใดก็ได้เฉลี่ย {}".format(
                    int((done > 0).sum()), len(done), pc(done.mean(), 1), pc(any1.mean(), 1)),
                "ปัจจุบัน ส่วนต่าง 10 ปี ลบ 3 เดือน อยู่ที่ {:+.2f} จุดเปอร์เซ็นต์ ({})".format(
                    now, "กลับหัว" if now < 0 else "ไม่กลับหัว")]
    return {
        "key": "yield-curve",
        "example": [],
        "question": "Yield curve กลับหัว แปลว่า S&P 500 จะลงจริงไหม",
        "question_en": "When the US yield curve (10-year minus 3-month) inverted, how often did a recession "
                       "follow, and what did the S&P 500 do over the next year?",
        "method": ["ข้อมูล: ผลตอบแทนพันธบัตรรัฐบาลสหรัฐฯ 10 ปี (^TNX) และตั๋วเงินคลัง 13 สัปดาห์ (^IRX) "
                   "ตั้งแต่ {} และราคาปิดดัชนี S&P 500".format(th_day(spread.index[0])),
                   "กลับหัว: ค่าเฉลี่ย 20 วันของส่วนต่างติดลบเป็นครั้งแรก หลังไม่กลับหัวอย่างน้อย 1 ปี",
                   "นับว่าเศรษฐกิจถดถอยตามมา เมื่อเริ่มถดถอย (NBER) ภายใน 2 ปีหลังกลับหัว"],
        "results": results,
        "answer": "เศรษฐกิจถดถอยตามมา {} จาก {} ครั้ง แต่ 1 ปีหลังกลับหัว S&P 500 ยังขึ้น {} จาก {} ครั้ง".format(
            len(hit), len(known), int((done > 0).sum()), len(done)),
        "limits": [_TH_PRICE_ONLY, _TH_FEW, _TH_NBER, _TH_PAST],
        "card": {"qa": [("ตามมาด้วยเศรษฐกิจถดถอยบ่อยแค่ไหน?", "{} จาก {} ครั้ง".format(len(hit), len(known)),
                         "ภายใน 2 ปี" + (" · ห่างกันราว {:.0f} เดือน".format(lag_med) if lag_med else "")),
                        ("1 ปีต่อมา หุ้นเป็นอย่างไร?", "ขึ้น {} จาก {}".format(int((done > 0).sum()), len(done)),
                         "เฉลี่ย {} · ซื้อวันใดก็ได้ {}".format(pc(done.mean(), 1), pc(any1.mean(), 1)))],
                 "bars_title": "S&P 500 1 ปีหลัง yield curve กลับหัว",
                 "bars": _bars([("{}{}".format(_mon_year(x["day"]), " · ถดถอย" if x["lag"] is not None else ""),
                                 x["y1"] if pd.notna(x["y1"]) else 0,
                                 pc(x["y1"], 1) if pd.notna(x["y1"]) else "ยังไม่ครบปี", pd.isna(x["y1"]))
                                for x in inv] + [("ซื้อวันใดก็ได้", any1.mean(), pc(any1.mean(), 1))]),
                 "take": "สัญญาณนี้ *บอกเศรษฐกิจได้บ่อยกว่าบอกจังหวะหุ้น* · ปัจจุบัน{}".format(
                     "กลับหัว" if now < 0 else "ไม่กลับหัว")},
        "source": "S&P 500 · " + _TH_SRC_FRED,
    }


def bear_rallies(px: pd.Series, e: Dict) -> List[Dict]:
    """Rallies of 10% or more off a low in bear market `e` (after its first -20%
    close) that later fell to a lower low: low, low_v, top, top_v, gain %."""
    seg = px[e["hit"]:(e["recovery"] or px.index[-1])]
    out, low_d, low_v, top_d, top_v = [], seg.index[0], seg.iloc[0], None, None
    for d, v in seg.items():
        if v < low_v:
            if top_v is not None and top_v >= low_v * 1.1:
                out.append({"low": low_d, "low_v": low_v, "top": top_d, "top_v": top_v,
                            "gain": (top_v / low_v - 1) * 100})
            low_d, low_v, top_d, top_v = d, v, None, None
        elif top_v is None or v > top_v:
            top_d, top_v = d, v
    return out


def bear_rally_days(px: pd.Series) -> Dict:
    """{day: why}: in a bear market, the first close 10% above its lowest close so far."""
    got = {}
    for e in episodes(px, 20):
        seg = px[e["hit"]:(e["recovery"] or px.index[-1])]
        low, fired = seg.iloc[0], False
        for d, v in seg.items():
            if v < low:
                low, fired = v, False
            elif not fired and v >= low * 1.1:
                got[d] = "S&P 500 closed 10% above its bear-market low on {}".format(d.date())
                fired = True
    return got


def s_bear_rally(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    eps = episodes(px, 20)
    per = [(e, bear_rallies(px, e)) for e in eps]
    false = [r for _, rs in per for r in rs]
    real = sum(1 for e in eps if e["recovery"] is not None)
    with_f = [(e, rs) for e, rs in per if rs]
    if not false:
        raise RuntimeError("no bear-market rallies")
    top = max(false, key=lambda r: r["gain"])
    top_ep = next(e for e, rs in per if top in rs)
    results = ["ตั้งแต่ปี 1950 S&P 500 เข้าสู่ตลาดหมี {} ครั้ง".format(len(eps)),
               "หลังลงถึง 20% แล้ว ดัชนีเด้งขึ้น 10% ขึ้นไปจากจุดต่ำสุดระหว่างทาง แต่ลงต่อทำจุดต่ำสุดใหม่ (เด้งหลอก) "
               "{} ครั้ง ใน {} จาก {} ตลาดหมี".format(len(false), len(with_f), len(eps)),
               "เทียบกับการเด้งจากจุดต่ำสุดจริง {} ครั้ง: การเด้ง 10% ในตลาดหมีเป็นเด้งหลอก {} จาก {} ครั้ง".format(
                   real, len(false), len(false) + real),
               "เด้งหลอกแรงที่สุด {} (จาก {} ถึง {}) ก่อนลงต่อถึงจุดต่ำสุด {}".format(
                   pc(top["gain"], 1), th_day(top["low"]), th_day(top["top"]), th_day(top_ep["trough"]))]
    for e, rs in with_f:
        results.append("ตลาดหมีที่เริ่ม {}: เด้งหลอก {} ครั้ง แรงสุด {}".format(
            _mon_year(e["peak"]), len(rs), pc(max(r["gain"] for r in rs), 1)))
    cur = eps[-1] if eps and eps[-1]["recovery"] is None else None
    if cur is not None:
        results.append("ขณะนี้อยู่ในตลาดหมีที่เริ่มจากจุดสูงสุดเมื่อ {}".format(th_day(cur["peak"])))

    def row(e, rs):
        b = max(rs, key=lambda r: r["gain"])
        fall = (e["trough_v"] / b["top_v"] - 1) * 100
        return {"label": "{} ({} ครั้ง)".format(_mon_year(e["peak"]), len(rs)), "left": b["gain"],
                "left_text": pc(b["gain"], 1), "right": -fall, "right_text": pc(fall, 1), "hot": e is cur}
    no_f = len(eps) - len(with_f)
    return {
        "key": "bear-rally",
        "example": [],
        "question": "S&P 500 เด้ง 10% ในตลาดหมี แปลว่าถึงจุดต่ำสุดแล้วหรือยัง",
        "question_en": "In S&P 500 bear markets, how often did a 10% rally off a low turn out to be a "
                       "bear-market rally that was followed by a lower low?",
        "method": ["ข้อมูล: ราคาปิดรายวันของดัชนี S&P 500 {} ถึง {}".format(th_day(px.index[0]), th_day(px.index[-1])),
                   "ตลาดหมี: ราคาปิดต่ำกว่าจุดสูงสุดเดิมตั้งแต่ 20% ขึ้นไป จนกว่าจะทำจุดสูงสุดใหม่",
                   "เด้งหลอก: หลังลงถึง 20% ดัชนีขึ้น 10% ขึ้นไปจากจุดต่ำสุดระหว่างทาง แล้วกลับลงไปทำจุดต่ำสุดใหม่"],
        "results": results,
        "answer": "การเด้ง 10% ในตลาดหมีเป็นเด้งหลอก {} จาก {} ครั้ง และเกิดใน {} จาก {} ตลาดหมี".format(
            len(false), len(false) + real, len(with_f), len(eps)),
        "limits": [_TH_FEW, "จุดต่ำสุดจริงรู้ได้หลังเกิดขึ้นแล้วเท่านั้น", _TH_PAST],
        "card": {"qa": [("เด้ง 10% แล้วลงต่อ บ่อยแค่ไหน?", "{} จาก {} ครั้ง".format(len(false), len(false) + real),
                         "เด้งหลอก · เกิดใน {} จาก {} ตลาดหมี".format(len(with_f), len(eps))),
                        ("เด้งหลอกแรงสุด?", pc(top["gain"], 1),
                         "{} ก่อนลงต่อถึงจุดต่ำสุด {}".format(_mon_year(top["low"]), _mon_year(top_ep["trough"])))],
                 "pairs_title": "ตลาดหมีที่มีเด้งหลอก (เดือนที่เริ่มลง)",
                 "pair_heads": ("เด้งหลอกแรงสุด", "จากนั้นลงต่ออีก"),
                 "pairs_up": True,
                 "pairs": [row(e, rs) for e, rs in with_f][-8:],
                 "take": "อีก {} จาก {} ตลาดหมีไม่มีเด้งหลอก · *เด้ง 10% อย่างเดียว ยังบอกไม่ได้ว่าถึงจุดต่ำสุด*".format(
                     no_f, len(eps))},
        "source": "S&P 500 · " + _TH_SRC,
    }


def s_bear_recession(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    eps = episodes(px, 20)
    rec = _rec_set(mk)
    pos = {d: i for i, d in enumerate(px.index)}
    rows = []
    for e in eps:
        a, b = pd.Period(e["peak"], "M"), pd.Period(e["trough"], "M")
        has = any(p in rec for p in pd.period_range(a - 6, b + 6, freq="M"))
        rows.append({"e": e, "rec": has, "down": (pos[e["trough"]] - pos[e["peak"]]) / 21,
                     "back": None if e["recovery"] is None else (pos[e["recovery"]] - pos[e["trough"]]) / 21})
    yes = [r for r in rows if r["rec"]]
    no = [r for r in rows if not r["rec"]]
    if not yes or not no:
        raise RuntimeError("bear markets all with or all without a recession")

    def med(rs, k):
        x = [r["e"]["depth"] if k == "depth" else r[k] for r in rs]
        x = [v for v in x if v is not None]
        return float(np.median(x)) if x else float("nan")
    results = ["ตั้งแต่ปี 1950 S&P 500 เข้าสู่ตลาดหมี {} ครั้ง: มีเศรษฐกิจถดถอยร่วมด้วย {} ครั้ง · ไม่มี {} ครั้ง".format(
                   len(rows), len(yes), len(no)),
               "ความลึก ({}): มีถดถอย {} · ไม่มีถดถอย {}".format(_TH_MEDIAN, pc(med(yes, "depth"), 1), pc(med(no, "depth"), 1)),
               "ระยะขาลงถึงจุดต่ำสุด ({}): มีถดถอย {:.0f} เดือน · ไม่มีถดถอย {:.0f} เดือน".format(
                   _TH_MEDIAN, med(yes, "down"), med(no, "down")),
               "ฟื้นตัวกลับถึงจุดสูงสุดเดิมหลังจุดต่ำสุด ({}): มีถดถอย {:.0f} เดือน · ไม่มีถดถอย {:.0f} เดือน".format(
                   _TH_MEDIAN, med(yes, "back"), med(no, "back"))]
    results += ["{} ({}): ลง {} ใน {:.0f} เดือน · {}".format(
        _mon_year(r["e"]["peak"]), "มีถดถอย" if r["rec"] else "ไม่มีถดถอย", pc(r["e"]["depth"], 1), r["down"],
        "ฟื้นใน {:.0f} เดือน".format(r["back"]) if r["back"] is not None else "ยังไม่ฟื้น") for r in rows]
    return {
        "key": "bear-recession",
        "example": [],
        "question": "S&P 500 ตลาดหมีที่มีเศรษฐกิจถดถอย ลงลึกและฟื้นช้ากว่าจริงไหม",
        "question_en": "Were S&P 500 bear markets that came with a US recession deeper, longer and slower to "
                       "recover than those without one?",
        "method": ["ข้อมูล: ราคาปิดรายวันของดัชนี S&P 500 {} ถึง {} และช่วงเศรษฐกิจถดถอยของสหรัฐฯ".format(
                       th_day(px.index[0]), th_day(px.index[-1])),
                   "ตลาดหมี: ราคาปิดต่ำกว่าจุดสูงสุดเดิมตั้งแต่ 20% ขึ้นไป จนกว่าจะทำจุดสูงสุดใหม่",
                   "มีเศรษฐกิจถดถอยร่วมด้วย: มีเดือนที่ถดถอยในช่วง 6 เดือนก่อนจุดสูงสุด ถึง 6 เดือนหลังจุดต่ำสุด"],
        "results": results,
        "answer": "ตลาดหมีที่มีเศรษฐกิจถดถอยลงลึกกว่า ({} เทียบกับ {}) และลงนานกว่า ({:.0f} เทียบกับ {:.0f} เดือน)".format(
            pc(med(yes, "depth"), 1), pc(med(no, "depth"), 1), med(yes, "down"), med(no, "down")),
        "limits": [_TH_PRICE_ONLY, _TH_FEW, _TH_NBER, _TH_PAST],
        "card": {"qa": [("มีเศรษฐกิจถดถอย ลงลึกแค่ไหน?", pc(med(yes, "depth"), 1),
                         "ค่ากลาง {} ครั้ง · ไม่มีถดถอย {}".format(len(yes), pc(med(no, "depth"), 1))),
                        ("ลงนานแค่ไหนกว่าจะถึงจุดต่ำสุด?", "{:.0f} เดือน".format(med(yes, "down")),
                         "ค่ากลาง · ไม่มีถดถอย {:.0f} เดือน".format(med(no, "down")))],
                 "pairs_title": "ตลาดหมีตั้งแต่ปี 1950 (สีเหลือง = มีเศรษฐกิจถดถอย)",
                 "pair_heads": ("ลงลึกแค่ไหน", "ใช้เวลาฟื้นกี่เดือน"),
                 "pairs": [{"label": _mon_year(r["e"]["peak"]), "left": -r["e"]["depth"],
                            "left_text": pc(r["e"]["depth"], 1),
                            "right": None if r["back"] is None else max(1, round(r["back"])),
                            "right_text": "ยังไม่ฟื้น" if r["back"] is None else "{} เดือน".format(max(1, round(r["back"]))),
                            "hot": r["rec"]} for r in rows[-12:]],
                 "take": "ฟื้นกลับจุดเดิม (ค่ากลาง): มีถดถอย *{:.0f} เดือน* · ไม่มีถดถอย {:.0f} เดือน".format(
                     med(yes, "back"), med(no, "back"))},
        "source": "S&P 500 · " + _TH_SRC_FRED,
    }


def _year_done(s: pd.Series) -> bool:
    """The series' last session closes its calendar year."""
    return s.index[-1].month == 12 and s.index[-1].day >= 24


def s_intra_year(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    ye = px.groupby(px.index.year).last()
    rows = []
    for y in sorted(set(px.index.year))[1:]:
        s = px[px.index.year == y]
        s = pd.concat([pd.Series([ye[y - 1]], index=[pd.Timestamp(y - 1, 12, 31)]), s])   # from last year's close
        rows.append((y, (s / s.cummax() - 1).min() * 100, (s.iloc[-1] / s.iloc[0] - 1) * 100))
    t = pd.DataFrame(rows, columns=["y", "dd", "ret"]).set_index("y")
    full = t if _year_done(px) else t.iloc[:-1]
    up = int((full["ret"] > 0).sum())
    d10, d20 = full[full["dd"] <= -10], full[full["dd"] <= -20]
    now_y = t.index[-1]
    results = [
        "ทุกปี {} ถึง {} ({} ปี): S&P 500 ลงลึกสุดระหว่างปี (จากจุดสูงสุดถึงจุดต่ำสุด) เฉลี่ย {} · {} {}".format(
            full.index[0], full.index[-1], len(full), pc(full["dd"].mean(), 1), _TH_MEDIAN, pc(full["dd"].median(), 1)),
        "จบปีเป็นบวก {} จาก {} ปี".format(up, len(full)),
        "ปีที่ระหว่างทางลงเกิน 10%: {} ปี จบปีเป็นบวก {} ปี".format(len(d10), int((d10["ret"] > 0).sum())),
        "ปีที่ระหว่างทางลงเกิน 20%: {} ปี จบปีเป็นบวก {} ปี".format(len(d20), int((d20["ret"] > 0).sum())),
        "ปีที่ระหว่างทางลงน้อยที่สุด: {} ({}) · มากที่สุด: {} ({})".format(
            full["dd"].idxmax(), pc(full["dd"].max(), 1), full["dd"].idxmin(), pc(full["dd"].min(), 1)),
    ]
    if now_y not in full.index:
        results.append("ปี {} ถึงปัจจุบัน: ระหว่างทางลงลึกสุด {} · ผลตอบแทนตั้งแต่ต้นปี {}".format(
            now_y, pc(t.at[now_y, "dd"], 1), pc(t.at[now_y, "ret"], 1)))
    tail = t.tail(10)
    return {
        "key": "intra-year",
        "example": [],
        "question": "S&P 500 ระหว่างปีลงลึกแค่ไหน แล้วจบปีเป็นอย่างไร",
        "question_en": "How far does the S&P 500 typically fall at some point within a calendar year, and how "
                       "often does the year still end higher?",
        "method": ["ข้อมูล: ราคาปิดรายวันของดัชนี S&P 500 {} ถึง {}".format(th_day(px.index[0]), th_day(px.index[-1])),
                   "แต่ละปีปฏิทิน: วัดการลดลงจากจุดสูงสุดถึงจุดต่ำสุดที่มากที่สุดในปีนั้น (นับจากราคาปิดสิ้นปีก่อน) "
                   "และผลตอบแทนทั้งปี"],
        "results": results,
        "answer": "ระหว่างปี S&P 500 ลงลึกสุดเฉลี่ย {} แต่จบปีเป็นบวก {} จาก {} ปี".format(
            pc(full["dd"].mean(), 1), up, len(full)),
        "limits": [_TH_PRICE_ONLY, _TH_PAST],
        "card": {"qa": [("ระหว่างปี ลงลึกสุดเฉลี่ยเท่าไร?", pc(full["dd"].mean(), 1),
                         "ทุกปีตั้งแต่ {} · {} {}".format(full.index[0], _TH_MEDIAN, pc(full["dd"].median(), 1))),
                        ("แล้วจบปีเป็นบวกกี่ปี?", "{} จาก {} ปี".format(up, len(full)),
                         "ปีที่ระหว่างทางลงเกิน 10% ยังจบบวก {} จาก {} ปี".format(int((d10["ret"] > 0).sum()), len(d10)))],
                 "pairs_title": "S&P 500 {} ปีล่าสุด".format(len(tail)),
                 "pair_heads": ("ลงลึกสุดระหว่างปี", "จบปี"),
                 "pairs": [{"label": "{}{}".format(y, "" if y in full.index else " (ถึงปัจจุบัน)"),
                            "left": -r["dd"], "left_text": pc(r["dd"], 1), "right": r["ret"],
                            "right_text": pc(r["ret"], 1), "hot": y not in full.index} for y, r in tail.iterrows()],
                 "take": "ลงระหว่างปีเป็นเรื่องปกติ · *ปีที่ลงเกิน 10% ยังจบบวก {} จาก {} ปี*".format(
                     int((d10["ret"] > 0).sum()), len(d10))},
        "source": "S&P 500 · " + _TH_SRC,
    }


def s_unemployment(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    un, rec = mk.fred("UNRATE"), recession_months(mk)
    starts = [d for d in rec.index[(rec == 1) & (rec.shift(1) == 0)] if d >= px.index[0] + pd.DateOffset(months=6)]
    cyc = []
    for i, st in enumerate(starts):
        nxt = starts[i + 1] if i + 1 < len(starts) else None
        stop = st + pd.DateOffset(months=36)
        if nxt is None and stop > un.index[-1]:
            continue   # the peak of a recent one may still be ahead
        w = un[(un.index >= st) & (un.index < (min(nxt, stop) if nxt is not None else stop))]
        pk = w.idxmax()
        pk_end = pk + pd.offsets.MonthEnd(0)
        seg = px[(px.index >= st - pd.DateOffset(months=6)) & (px.index <= pk_end)]
        bot = seg.idxmin()
        cyc.append({"start": st, "peak": pk, "rate": w.max(), "bottom": bot,
                    "lag": (pk_end - bot).days / 30.4, "gain": (px[:pk_end].iloc[-1] / seg.min() - 1) * 100})
    if len(cyc) < 4:
        raise RuntimeError("too few recessions with an unemployment peak")
    lag = float(np.median([c["lag"] for c in cyc]))
    gain = float(np.median([c["gain"] for c in cyc]))
    first = sum(1 for c in cyc if c["lag"] > 0)
    results = ["ตั้งแต่ปี {} สหรัฐฯ มีเศรษฐกิจถดถอย {} ครั้ง: S&P 500 ถึงจุดต่ำสุดก่อนอัตราการว่างงานสูงสุด {} ครั้ง".format(
        cyc[0]["start"].year, len(cyc), first),
        "หุ้นถึงจุดต่ำสุดก่อนการว่างงานสูงสุด ({}) {:.0f} เดือน · ถึงวันที่ว่างงานสูงสุด S&P 500 ขึ้นจากจุดต่ำสุดไปแล้ว "
        "({}) {}".format(_TH_MEDIAN, lag, _TH_MEDIAN, pc(gain, 1))]
    results += ["ถดถอยที่เริ่ม {}: S&P 500 ต่ำสุด {} · ว่างงานสูงสุด {:.1f}% ({}) · ห่างกัน {:.0f} เดือน · "
                "หุ้นขึ้นไปแล้ว {}".format(_mon_year(c["start"]), th_day(c["bottom"]), c["rate"], _mon_year(c["peak"]),
                                          c["lag"], pc(c["gain"], 1)) for c in cyc]
    results.append("อัตราการว่างงานล่าสุด {:.1f}% ({})".format(un.iloc[-1], _mon_year(un.index[-1])))
    return {
        "key": "unemployment",
        "example": [],
        "question": "รอให้การว่างงานผ่านจุดสูงสุดก่อนค่อยซื้อ S&P 500 ทันไหม",
        "question_en": "In US recessions, did the S&P 500 bottom before or after the unemployment rate peaked, "
                       "and how much had it already risen by the time unemployment peaked?",
        "method": ["ข้อมูล: อัตราการว่างงานรายเดือนของสหรัฐฯ (UNRATE) และช่วงเศรษฐกิจถดถอย (USREC) จาก FRED "
                   "และราคาปิดรายวันของดัชนี S&P 500",
                   "แต่ละครั้งที่เศรษฐกิจถดถอย: หาเดือนที่อัตราการว่างงานสูงสุดภายใน 3 ปี "
                   "และจุดต่ำสุดของ S&P 500 ตั้งแต่ 6 เดือนก่อนถดถอยจนถึงเดือนนั้น"],
        "results": results,
        "answer": "S&P 500 ถึงจุดต่ำสุดก่อนการว่างงานสูงสุด {} จาก {} ครั้ง ราว {:.0f} เดือน และขึ้นไปแล้ว {} ({})".format(
            first, len(cyc), lag, pc(gain, 1), _TH_MEDIAN),
        "limits": [_TH_PRICE_ONLY, _TH_FEW, _TH_NBER,
                   "ตัวเลขการว่างงานประกาศหลังสิ้นเดือน และอาจถูกปรับแก้ภายหลัง", _TH_PAST],
        "card": {"qa": [("หุ้นต่ำสุดก่อนว่างงานสูงสุดกี่เดือน?", "~{:.0f} เดือน".format(lag),
                         "{} · หุ้นต่ำสุดก่อน {} จาก {} ครั้ง".format(_TH_MEDIAN, first, len(cyc))),
                        ("รอว่างงานพีคค่อยซื้อ พลาดไปเท่าไร?", pc(gain, 1),
                         "S&P 500 ขึ้นจากจุดต่ำสุดไปแล้ว ({})".format(_TH_MEDIAN))],
                 "pairs_title": "เศรษฐกิจถดถอยแต่ละครั้ง (ปีที่เริ่ม)",
                 "pair_heads": ("หุ้นต่ำสุดก่อน", "ขึ้นไปแล้ว"),
                 "pairs_up": True,
                 "pairs": [{"label": "ถดถอย {}".format(c["start"].year), "left": c["lag"],
                            "left_text": "{:.0f} เดือน".format(c["lag"]), "right": c["gain"],
                            "right_text": pc(c["gain"], 1)} for c in cyc[-8:]],
                 "take": "ข่าวเศรษฐกิจแย่ที่สุดมักมาหลังหุ้นต่ำสุด · *ว่างงานพีคเมื่อหุ้นขึ้นไปแล้ว {}*".format(
                     pc(gain, 0))},
        "source": "S&P 500 · " + _TH_SRC_FRED,
    }


_INFL_BANDS = [(-99, 2, "เงินเฟ้อต่ำกว่า 2%"), (2, 4, "เงินเฟ้อ 2–4%"), (4, 6, "เงินเฟ้อ 4–6%"), (6, 99, "เงินเฟ้อเกิน 6%")]


def s_inflation(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    cpi = mk.fred("CPIAUCSL")
    dec = cpi[cpi.index.month == 12]
    infl = dec.pct_change() * 100
    infl.index = infl.index.year
    sp = px.groupby(px.index.year).last().pct_change() * 100
    d = pd.DataFrame({"inf": infl, "sp": sp}).dropna()
    d["real"] = ((1 + d["sp"] / 100) / (1 + d["inf"] / 100) - 1) * 100
    n = len(d)

    def cagr(col):
        return ((1 + d[col] / 100).prod() ** (1 / n) - 1) * 100
    bands = []
    for lo, hi, name in _INFL_BANDS:
        g = d[(d["inf"] >= lo) & (d["inf"] < hi)]
        if len(g):
            bands.append((name, lo, hi, g))
    hot = next((b for b in bands if b[3].index[-1] == d.index[-1]), None)
    real = [g["real"].mean() for _, _, _, g in bands]
    falling = len(real) > 2 and all(a > b for a, b in zip(real, real[1:]))
    yoy = (cpi.iloc[-1] / cpi.iloc[-13] - 1) * 100 if len(cpi) > 13 else None
    high = next((b for b in bands if b[1] == 6), None)
    results = ["ทุกปี {} ถึง {} ({} ปี): S&P 500 เฉลี่ย {}/ปี · เงินเฟ้อ {}/ปี · หลังหักเงินเฟ้อ {}/ปี".format(
        d.index[0], d.index[-1], n, pc(cagr("sp")), pc(cagr("inf")), pc(cagr("real")))]
    results += ["{} ({} ปี): S&P 500 เฉลี่ย {} · หลังหักเงินเฟ้อ {} · ชนะเงินเฟ้อ {} ปี".format(
        name, len(g), pc(g["sp"].mean(), 1), pc(g["real"].mean(), 1), int((g["real"] > 0).sum()))
        for name, _, _, g in bands]
    if high is not None:
        results.append("ปีที่เงินเฟ้อเกิน 6%: " + ", ".join(str(y) for y in high[3].index))
    if yoy is not None:
        results.append("เงินเฟ้อล่าสุด 12 เดือน (ถึง {}): {}".format(_mon_year(cpi.index[-1]), pc(yoy, 1)))
    qa2 = (("ปีที่เงินเฟ้อเกิน 6%?", "ชนะ {} จาก {} ปี".format(int((high[3]["real"] > 0).sum()), len(high[3])),
            "หลังหักเงินเฟ้อ เฉลี่ย {}".format(pc(high[3]["real"].mean(), 1)))
           if high is not None else ("ชนะเงินเฟ้อกี่ปี?", "{} จาก {} ปี".format(int((d["real"] > 0).sum()), n), ""))
    return {
        "key": "inflation",
        "example": [],
        "question": "เงินเฟ้อสูง S&P 500 ยังชนะเงินเฟ้อไหม",
        "question_en": "After inflation, what has the S&P 500 returned over the long run, and how did it do in "
                       "years of low versus high inflation?",
        "method": ["ข้อมูล: ราคาปิดสิ้นปีของดัชนี S&P 500 และดัชนีราคาผู้บริโภคสหรัฐฯ (CPI จาก FRED) "
                   "ปี {} ถึง {}".format(d.index[0], d.index[-1]),
                   "เงินเฟ้อของปี: CPI ธันวาคมเทียบธันวาคมปีก่อน · ผลตอบแทนหลังหักเงินเฟ้อ = (1 + ผลตอบแทน) ÷ "
                   "(1 + เงินเฟ้อ) − 1",
                   "แบ่งปีตามระดับเงินเฟ้อ: ต่ำกว่า 2%, 2–4%, 4–6% และเกิน 6%"],
        "results": results,
        "answer": "ระยะยาว S&P 500 ชนะเงินเฟ้อ {}/ปี (ไม่รวมปันผล) แต่ในปีที่เงินเฟ้อเกิน 6% "
                  "หลังหักเงินเฟ้อเฉลี่ย {}".format(pc(cagr("real"), 1), pc(high[3]["real"].mean(), 1))
        if high is not None else "ระยะยาว S&P 500 ชนะเงินเฟ้อ {}/ปี (ไม่รวมปันผล)".format(pc(cagr("real"), 1)),
        "limits": [_TH_PRICE_ONLY, "ผลรายปีขึ้นกับเงินเฟ้อของปีเดียวกัน ตลาดหุ้นอาจตอบสนองล่วงหน้าหรือล่าช้ากว่านั้น",
                   _TH_PAST],
        "card": {"qa": [("ระยะยาว ชนะเงินเฟ้อไหม?", "{}/ปี".format(pc(cagr("real"), 1)),
                         "หลังหักเงินเฟ้อ ตั้งแต่ปี {} · ยังไม่รวมปันผล".format(d.index[0])), qa2],
                 "bars_title": "ผลตอบแทน S&P 500 หลังหักเงินเฟ้อ เฉลี่ยต่อปี (ตามระดับเงินเฟ้อปีนั้น)",
                 "bars": _bars([("{} ({} ปี)".format(name, len(g)), g["real"].mean(), pc(g["real"].mean(), 1),
                                 hot is not None and name == hot[0]) for name, _, _, g in bands]),
                 "take": ("ยิ่งเงินเฟ้อสูง *ปีนั้นหุ้นยิ่งชนะเงินเฟ้อยาก* · แต่ระยะยาวยังชนะ {}/ปี" if falling else
                          "ระยะยาว S&P 500 *ชนะเงินเฟ้อ {}/ปี* (ยังไม่รวมปันผล)").format(pc(cagr("real"), 1))},
        "source": "S&P 500 · " + _TH_SRC_FRED,
    }


def s_small_caps(mk: Market) -> Dict:
    rut = mk("^RUT")
    gs = mk("^GSPC").reindex(rut.index).ffill()
    yrs = (rut.index[-1] - rut.index[0]).days / 365.25

    def cagr(s):
        return ((s.iloc[-1] / s.iloc[0]) ** (1 / yrs) - 1) * 100

    def worst(s):
        return (s / s.cummax() - 1).min() * 100

    def vol(s):
        return s.pct_change().std() * np.sqrt(252) * 100
    cr, cs = cagr(rut), cagr(gs)
    w5 = (fwd(rut, 1260) - fwd(gs, 1260)).dropna()
    w10 = (fwd(rut, 2520) - fwd(gs, 2520)).dropna()
    diff = (_yearly(rut) - _yearly(gs)).dropna()
    won = int((diff > 0).sum())
    vr = vol(rut) / vol(gs) - 1
    start = _mon_year(rut.index[0])
    results = [
        "{} ถึง {}: Russell 2000 (หุ้นเล็ก) {}/ปี · S&P 500 {}/ปี".format(start, th_day(rut.index[-1]), pc(cr), pc(cs)),
        "ลงลึกที่สุด: Russell 2000 {} · S&P 500 {}".format(pc(worst(rut), 1), pc(worst(gs), 1)),
        "ความผันผวนต่อปี: Russell 2000 {:.1f}% · S&P 500 {:.1f}%".format(vol(rut), vol(gs)),
        "รายปี: Russell 2000 ชนะ {} จาก {} ปี".format(won, len(diff)),
        "ถือครบ 5 ปี: Russell 2000 ชนะ {} ของช่วงเวลา · ถือครบ 10 ปี: ชนะ {}".format(
            share((w5 > 0).mean()), share((w10 > 0).mean())),
    ]
    tail = diff.tail(12)
    return {
        "key": "small-caps",
        "example": [],
        "question": "หุ้นเล็ก (Russell 2000) ให้ผลตอบแทนดีกว่า S&P 500 จริงไหม",
        "question_en": "Since 1987, have US small caps (Russell 2000) beaten the S&P 500, and at what risk?",
        "method": ["ข้อมูล: ราคาปิดรายวันของดัชนี Russell 2000 และ S&P 500 {} ถึง {}".format(
                       th_day(rut.index[0]), th_day(rut.index[-1])),
                   "เทียบผลตอบแทนเฉลี่ยต่อปี การลดลงลึกที่สุด ความผันผวน ผลรายปี "
                   "และผลเมื่อถือครบ 5 และ 10 ปี (ทุกวันที่เริ่มถือ)"],
        "results": results,
        "answer": "ตั้งแต่ {} หุ้นเล็กได้ {}/ปี เทียบกับ S&P 500 {}/ปี และผันผวนมากกว่า · ถือ 5 ปีชนะ {} ของช่วงเวลา".format(
            start, pc(cr, 1), pc(cs, 1), share((w5 > 0).mean())),
        "limits": ["ใช้ราคาดัชนีซึ่งไม่รวมเงินปันผล (S&P 500 จ่ายปันผลสูงกว่าหุ้นเล็กโดยเฉลี่ย)",
                   "ข้อมูล Russell 2000 เริ่มปี 1987 การศึกษาที่ย้อนไปไกลกว่านั้นเคยพบว่าหุ้นเล็กให้ผลตอบแทนสูงกว่า",
                   _TH_PAST],
        "card": {"qa": [("หุ้นเล็กได้ผลตอบแทนมากกว่าไหม?", "{}/ปี".format(pc(cr, 1)),
                         "S&P 500 {}/ปี · ตั้งแต่ {} (ไม่รวมปันผล)".format(pc(cs, 1), start)),
                        ("ถือ 5 ปี หุ้นเล็กชนะบ่อยแค่ไหน?", share((w5 > 0).mean()),
                         "ของช่วงเวลา · ผันผวนกว่า S&P 500 {:.0f}%".format(vr * 100))],
                 "bars_title": "Russell 2000 ชนะ (+) หรือแพ้ (−) S&P 500 กี่ % (รายปี)",
                 "bars": _bars([(str(y), v, pc(v, 1), y == tail.index[-1]) for y, v in tail.items()]),
                 "take": ("ตั้งแต่ปี {} *หุ้นเล็กได้น้อยกว่า แต่ผันผวนกว่า* · ชนะ {} จาก {} ปี" if cr < cs else
                          "ตั้งแต่ปี {} หุ้นเล็กได้มากกว่า *แต่ผันผวนกว่า* · ชนะ {} จาก {} ปี").format(
                     rut.index[0].year, won, len(diff))},
        "source": "Russell · S&P 500 · " + _TH_SRC,
    }


_FWD = [("1 เดือน", 21), ("3 เดือน", 63), ("6 เดือน", 126), ("1 ปี", 252)]


def s_vix(mk: Market) -> Dict:
    vix, px = mk("^VIX"), mk("^GSPC")
    idx = vix.index.intersection(px.index)
    vix, px = vix[idx], px[idx]
    ev = first_hits(vix > 30, 60)
    days = list(vix.index[ev])
    results = ["ตั้งแต่ปี {} VIX ปิดเกิน 30 เป็นครั้งแรกในรอบ 60 วันทำการ รวม {} ครั้ง".format(idx[0].year, len(days))]
    bars = []
    stats = {}
    for label, h in _FWD:
        f = fwd(px, h)
        e = f[days].dropna()
        a, u = avg_up(e)
        ba, bu = avg_up(f)
        stats[h] = (a, u, ba, bu)
        results.append("{}ต่อมา: เฉลี่ย {} · ปิดบวก {} (ทุกวัน: เฉลี่ย {} · ปิดบวก {})".format(label, a, u, ba, bu))
        bars += [("{} · หลัง VIX เกิน 30".format(label), e.mean(), a, True),
                 ("{} · ซื้อวันใดก็ได้".format(label), f.dropna().mean(), ba)]
    fut_min = px[::-1].rolling(63, min_periods=1).min()[::-1].shift(-1)
    further = pd.Series([(fut_min[d] / px[d] - 1) * 100 for d in days]).dropna()
    results += [
        "ภายใน 3 เดือนหลังสัญญาณ S&P 500 ลงต่ออีก {} {} · มี {} จาก {} ครั้งที่ลงต่อเกิน 10%".format(
            _TH_MEDIAN, pc(further.median(), 1), int((further <= -10).sum()), len(further)),
        "สัญญาณครั้งล่าสุด: {} · ปัจจุบัน VIX ปิดที่ {:.2f} ({})".format(
            th_day(days[-1]), vix.iloc[-1], th_day(vix.index[-1])),
    ]
    a1, u1, ba1, bu1 = stats[252]
    e1 = fwd(px, 252)[days].dropna().mean()
    b1 = fwd(px, 252).dropna().mean()
    if e1 > b1:
        answer = ("ในอดีต ช่วงที่ตลาดกลัวสุดขีดมักตามมาด้วยผลตอบแทนที่ดีกว่าปกติ: 1 ปีหลัง VIX เกิน 30 "
                  "S&P 500 เฉลี่ย {} เทียบกับ {} ของทุกวัน แต่ระหว่างทางมักปรับตัวลงต่อก่อน").format(a1, ba1)
    else:
        answer = "ไม่ได้ดีกว่าปกติ: 1 ปีหลัง VIX เกิน 30 S&P 500 เฉลี่ย {} เทียบกับ {} ของทุกวัน".format(a1, ba1)
    f1 = fwd(px, 252)

    def vix_ex(d, tag):
        parts = ["VIX ปิด {:.2f}".format(vix[d])]
        if vix.index.get_loc(d) + 63 >= len(vix):
            parts.append("ยังไม่ครบ 3 เดือน")
        elif pd.notna(fut_min[d]):
            low = (fut_min[d] / px[d] - 1) * 100
            parts.append("S&P 500 ลงต่ออีก {} ภายใน 3 เดือน".format(pc(low, 1)) if low < 0
                         else "S&P 500 ไม่ลงต่ำกว่าวันสัญญาณอีกภายใน 3 เดือน")
        parts.append("1 ปีต่อมา {}".format(pc(f1[d])) if pd.notna(f1[d])
                     else "ถึงปัจจุบัน {}".format(pc((px.iloc[-1] / px[d] - 1) * 100)))
        return titled("{} ({})".format(th_day(d), tag), d), [" · ".join(parts)]
    full = f1[days].dropna()
    ex = [vix_ex(days[-1], "สัญญาณล่าสุด")]
    if len(full):
        for d, tag in ((full.idxmin(), "1 ปีต่อมาแย่ที่สุด"), (full.idxmax(), "1 ปีต่อมาดีที่สุด")):
            if d != days[-1]:
                ex.append(vix_ex(d, tag))
    return {
        "key": "vix",
        "example": ex,
        "question": "เมื่อตลาดกลัวสุดขีด (VIX เกิน 30) S&P 500 เป็นอย่างไรต่อ",
        "question_en": "When fear spikes (the VIX first closes above 30), what has the S&P 500 done in the "
                       "following months, and how much further did it fall first?",
        "method": ["ข้อมูล: ราคาปิดรายวันของ VIX (ดัชนีความกลัว) และ S&P 500 {} ถึง {}".format(
                       th_day(idx[0]), th_day(idx[-1])),
                   "สัญญาณ: วันแรกที่ VIX ปิดเกิน 30 หลังจากไม่เกิน 30 มาอย่างน้อย 60 วันทำการ",
                   "วัดผลตอบแทนของ S&P 500 หลังวันสัญญาณ เทียบกับการซื้อวันใดก็ได้"],
        "results": results,
        "answer": answer,
        "limits": [_TH_PRICE_ONLY, _TH_FEW,
                   "ช่วงที่ VIX สูงมักมีความผันผวนมาก ผลตอบแทนเฉลี่ยจึงไม่ได้สะท้อนความเสี่ยงระหว่างทาง", _TH_PAST],
        "card": {"qa": [("ถือ 1 ปี มีกำไรบ่อยแค่ไหน?", u1,
                         "ซื้อวันที่ VIX เกิน 30 ({} ครั้ง) · วันทั่วไป {}".format(len(days), bu1)),
                        ("ระหว่างทาง ลงต่ออีกเท่าไร?", pc(further.median(), 1),
                         "ครึ่งหนึ่งของครั้งลงต่อมากกว่านี้ ภายใน 3 เดือน · ลงต่อเกิน 10%: {} ครั้ง".format(
                             int((further <= -10).sum())))],
                 "bars_title": "ผลตอบแทนเฉลี่ย S&P 500 หลัง VIX เกิน 30 เทียบวันใดก็ได้",
                 "bars": _bars(bars),
                 "take": "VIX = ดัชนีความกลัว ล่าสุด {:.2f} · *{}*".format(
                     vix.iloc[-1], "กลัวสุดขีด มักตามมาด้วยผลตอบแทนที่ดีกว่าปกติใน 1 ปี" if e1 > b1
                     else "หลังกลัวสุดขีด ไม่ได้ดีกว่าปกติ")},
        "source": "VIX · S&P 500 · " + _TH_SRC,
    }


def s_ath(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    ath = px >= px.cummax()
    k = int(ath.sum())
    rows, bars = [], []
    for label, h in (("1 เดือน", 21), ("1 ปี", 252), ("3 ปี", 756)):
        f = fwd(px, h)
        a, u = avg_up(f[ath])
        ba, bu = avg_up(f)
        rows.append((label, a, u, ba, bu))
        bars += [("{} · ซื้อที่จุดสูงสุด".format(label), f[ath].mean(), a, True),
                 ("{} · ซื้อวันใดก็ได้".format(label), f.mean(), ba)]
    fut_min = px[::-1].rolling(252, min_periods=252).min()[::-1].shift(-1)
    drop = (fut_min / px - 1) * 100
    p_ath = (drop[ath].dropna() <= -10).mean()
    p_all = (drop.dropna() <= -10).mean()
    by_year = ath.groupby(ath.index.year).sum()
    this_year = int(by_year.get(px.index[-1].year, 0))
    one = rows[1]
    gap = float(one[2].rstrip("%")) - float(one[4].rstrip("%"))
    word = "ใกล้เคียงกับ" if abs(gap) <= 5 else ("สูงกว่า" if gap > 0 else "ต่ำกว่า")
    results = ["ตั้งแต่ปี 1950 มีวันที่ดัชนีปิดที่จุดสูงสุดใหม่ {:,} วัน ({} ของวันทำการ)".format(k, share(ath.mean()))]
    for label, a, u, ba, bu in rows:
        results.append("ซื้อในวันที่ทำจุดสูงสุดใหม่ {}ต่อมา: เฉลี่ย {} · ปิดบวก {} (ทุกวัน: {} · {})".format(
            label, a, u, ba, bu))
    results += [
        "โอกาสเจอการลง 10% ภายใน 1 ปี: หลังวันที่ทำจุดสูงสุดใหม่ {} · ทุกวัน {}".format(share(p_ath), share(p_all)),
        "ปีที่ทำจุดสูงสุดใหม่มากที่สุด: {} ({} วัน) · ปี {} จนถึงปัจจุบัน: {} วัน".format(
            int(by_year.idxmax()), int(by_year.max()), px.index[-1].year, this_year),
        "จุดสูงสุดล่าสุด: {}".format(th_day(px.idxmax())),
    ]
    f1, f3 = fwd(px, 252), fwd(px, 756)
    got1 = f1[ath].dropna()
    ex, seen = [], set()
    for d, tag in ((got1.index[-1], "จุดสูงสุดใหม่ล่าสุดที่ครบ 1 ปีแล้ว"),
                   (drop[ath].dropna().idxmin(), "ก่อนการลดลงลึกที่สุดภายใน 1 ปี"),
                   (got1.idxmin(), "1 ปีต่อมาแย่ที่สุด")):
        if d in seen:
            continue
        seen.add(d)
        det = ["1 ปีต่อมา {}".format(pc(f1[d]))]
        if pd.notna(f3[d]):
            det.append("3 ปีต่อมา {}".format(pc(f3[d])))
        det.append("ถึงปัจจุบัน {}".format(pc((px.iloc[-1] / px[d] - 1) * 100)))
        ex.append((titled("ซื้อวันที่ {} ({})".format(th_day(d), tag), d), [" · ".join(det)]))
    return {
        "key": "ath",
        "example": ex,
        "question": "ซื้อ S&P 500 ตอนทำจุดสูงสุดตลอดกาล น่ากลัวจริงหรือไม่",
        "question_en": "Is buying the S&P 500 on an all-time-high day worse than buying on any other day?",
        "method": ["ข้อมูล: ราคาปิดรายวันของดัชนี S&P 500 {} ถึง {}".format(th_day(px.index[0]), th_day(px.index[-1])),
                   "วันที่ทำจุดสูงสุดใหม่: วันที่ราคาปิดสูงที่สุดนับตั้งแต่ปี 1950 จนถึงวันนั้น",
                   "เทียบผลตอบแทนหลังซื้อในวันที่ทำจุดสูงสุดใหม่ กับการซื้อวันใดก็ได้ และโอกาสเจอการลง 10% ภายใน 1 ปี"],
        "results": results,
        "answer": "ไม่น่ากลัวอย่างที่คิด: 1 ปีหลังวันที่ทำจุดสูงสุดใหม่ ตลาดปิดบวก {} ของครั้ง {}วันทั่วไปที่ปิดบวก {}".format(
            one[2], word, one[4]),
        "limits": [_TH_PRICE_ONLY, "วันที่ทำจุดสูงสุดใหม่มักเกิดติดกันเป็นกลุ่ม ผลจึงมาจากตลาดขาขึ้นใหญ่เพียงไม่กี่รอบ",
                   _TH_PAST],
        "card": {"qa": [("ถือ 1 ปี มีกำไรบ่อยแค่ไหน?", one[2],
                         "ซื้อวันที่ทำจุดสูงสุดใหม่ · ซื้อวันใดก็ได้ {}".format(one[4])),
                        ("เจอการลง 10% บ่อยกว่าไหม?", share(p_ath),
                         "โอกาสลง 10% ภายใน 1 ปี หลังจุดสูงสุดใหม่ · วันทั่วไป {}".format(share(p_all)))],
                 "bars_title": "ผลตอบแทนเฉลี่ย S&P 500 หลังซื้อ: ที่จุดสูงสุด เทียบวันใดก็ได้",
                 "bars": _bars(bars),
                 "take": "ตั้งแต่ปี 1950 ทำจุดสูงสุดใหม่ {:,} วัน · ปี {} นี้แล้ว *{} วัน*".format(
                     k, px.index[-1].year, this_year)},
        "source": "S&P 500 · " + _TH_SRC,
    }


def s_big_down(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    r = (px.pct_change() * 100).dropna()
    ev = r <= -3
    days = list(r.index[ev])
    k = len(days)
    cluster = first_hits(ev, 20)
    clustered = k - int(cluster.sum())
    near_any = ev[::-1].rolling(21, min_periods=1).max()[::-1].astype(bool) | ev.rolling(21, min_periods=1).max().astype(bool)
    upbig = r >= 3
    up_near = int((upbig & near_any).sum())
    results = ["ตั้งแต่ปี 1950 S&P 500 ลง 3% ขึ้นไปในวันเดียวรวม {} วัน ({:.1f}% ของวันทำการ)".format(
        k, ev.mean() * 100)]
    bars, after = [], {}
    for label, when, h in (("วันถัดไป", "วันทำการถัดไป", 1), ("1 เดือน", "1 เดือนต่อมา", 21), ("1 ปี", "1 ปีต่อมา", 252)):
        f = fwd(px, h)
        a, u = avg_up(f[days])
        ba, bu = avg_up(f)
        results.append("{}: เฉลี่ย {} · ปิดบวก {} (ทุกวัน: {} · {})".format(when, a, u, ba, bu))
        bars += [("{} · หลังลง 3%".format(label), f[days].mean(), a, True),
                 ("{} · ซื้อวันใดก็ได้".format(label), f.mean(), ba)]
        after[h] = (a, ba)
    by_year = ev.groupby(ev.index.year).sum()
    results += [
        "{} จาก {} วัน เกิดภายใน 20 วันทำการหลังวันที่ลง 3% ครั้งก่อน (เกิดเป็นกลุ่ม)".format(clustered, k),
        "วันที่บวก 3% ขึ้นไปมี {} วัน ในจำนวนนี้ {} วันอยู่ห่างจากวันที่ลง 3% ไม่เกิน 20 วันทำการ".format(
            int(upbig.sum()), up_near),
        "ปีที่เกิดมากที่สุด: {} ({} วัน) · ครั้งล่าสุด: {} ({})".format(
            int(by_year.idxmax()), int(by_year.max()), th_day(days[-1]), pc(r[days[-1]])),
    ]
    f1 = fwd(px, 252)

    def bd_ex(d, tag):
        parts = ["วันนั้น {}".format(pc(r[d]))]
        for lab, h in (("วันทำการถัดไป", 1), ("1 เดือนต่อมา", 21), ("1 ปีต่อมา", 252)):
            v = fwd(px, h)[d]
            if pd.notna(v):
                parts.append("{} {}".format(lab, pc(v)))
        return titled("{} ({})".format(th_day(d), tag), d), [" · ".join(parts)]
    ex = [bd_ex(days[-1], "ครั้งล่าสุด")]
    if r.idxmin() != days[-1]:
        ex.append(bd_ex(r.idxmin(), "วันที่ลงแรงที่สุด"))
    return {
        "key": "big-down",
        "example": ex,
        "question": "หลังวันที่ S&P 500 ลงแรง 3% ขึ้นไป ตลาดเป็นอย่างไรต่อ",
        "question_en": "After the S&P 500 falls 3% or more in a day, what happened next? Do such days come "
                       "in clusters, and where do the biggest up days happen?",
        "method": ["ข้อมูล: ผลตอบแทนรายวันของดัชนี S&P 500 {} ถึง {}".format(th_day(px.index[0]), th_day(px.index[-1])),
                   "สัญญาณ: ทุกวันที่ดัชนีปิดลง 3% ขึ้นไป",
                   "วัดผลตอบแทนหลังจากนั้นเทียบกับการซื้อวันใดก็ได้ และดูว่าวันที่ลงแรงกับวันที่ขึ้นแรงเกิดใกล้กันเพียงใด"],
        "results": results,
        "answer": "วันที่ลงแรงมักเกิดเป็นกลุ่ม และวันที่ขึ้นแรงที่สุดก็มักเกิดในช่วงเดียวกัน ส่วน 1 ปีต่อมาตลาดเฉลี่ย {}".format(
            pc(f1[days].mean())),
        "limits": [_TH_PRICE_ONLY, "วันที่ลงแรงกระจุกตัวอยู่ในวิกฤตเพียงไม่กี่ครั้ง ผลเฉลี่ยจึงขึ้นกับวิกฤตเหล่านั้นมาก",
                   _TH_PAST],
        "card": {"qa": [("เกิดบ่อยแค่ไหน?", "{} วัน".format(k),
                         "ตั้งแต่ปี 1950 · {} วันเกิดติด ๆ กันภายใน 1 เดือน".format(clustered)),
                        ("1 ปีต่อมาได้เท่าไร?", after[252][0],
                         "เฉลี่ย หลังวันลง 3% · ซื้อวันใดก็ได้ {}".format(after[252][1]))],
                 "bars_title": "ผลตอบแทนเฉลี่ย S&P 500 หลังวันลง 3% เทียบวันใดก็ได้",
                 "bars": _bars(bars),
                 "take": "วันบวก 3% ขึ้นไป {} จาก {} วัน เกิดใกล้วันลงแรง · *ขายตอนตกหนัก มักพลาดวันเด้งแรง*".format(
                     up_near, int(upbig.sum()))},
        "source": "S&P 500 · " + _TH_SRC,
    }


def s_ma200(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    ma = px.rolling(200).mean()
    r = (px.pct_change() * 100)
    above = (px.shift(1) > ma.shift(1))[ma.shift(1).notna()]
    r = r[above.index].dropna()
    above = above[r.index]
    up, dn = r[above], r[~above]

    def ann(x):
        return x.mean() * 252, x.std() * np.sqrt(252)
    ua, uv = ann(up)
    da, dv = ann(dn)
    best20, worst20 = r.nlargest(20).index, r.nsmallest(20).index
    b_below, w_below = int((~above[best20]).sum()), int((~above[worst20]).sum())
    ratio = dv / uv
    big_up, big_dn = (up.abs() >= 2).mean(), (dn.abs() >= 2).mean()
    now = "เหนือ" if px.iloc[-1] > ma.iloc[-1] else "ใต้"
    # spells below the line (by the close), 20 sessions or longer
    state = (px > ma)[ma.notna()]
    runs = [(g.index[0], g.index[-1], len(g)) for _, g in state.groupby((state != state.shift()).cumsum())
            if not g.iloc[0] and len(g) >= 20]
    daily = px.pct_change() * 100
    loc = {d: i for i, d in enumerate(px.index)}

    def run_ex(run, tag):
        a, b, n = run
        x = daily[a:b]
        chg = (px[b] / px.iloc[loc[a] - 1] - 1) * 100
        ongoing = b == px.index[-1]
        return titled("{} ({})".format("ช่วงที่เริ่ม " + th_day(a), tag), a), [
            "อยู่ใต้เส้น {} วันทำการ ({} ถึง {}) · S&P 500 ระหว่างช่วง {}".format(
                n, th_day(a), "ปัจจุบัน" if ongoing else th_day(b), pc(chg, 1)),
            "ความผันผวน {:.1f}%/ปี · วันที่ขึ้นหรือลงเกิน 2%: {} วัน".format(
                x.std() * np.sqrt(252), int((x.abs() >= 2).sum()))]
    ex = []
    if runs:
        last_done = [x for x in runs if x[1] != px.index[-1]]
        if last_done:
            ex.append(run_ex(last_done[-1], "ครั้งล่าสุดที่จบแล้ว"))
        longest = max(runs, key=lambda x: x[2])
        if not last_done or longest != last_done[-1]:
            ex.append(run_ex(longest, "ช่วงที่ยาวที่สุด"))
    return {
        "key": "ma200",
        "example": ex,
        "question": "S&P 500 ตอนอยู่เหนือและใต้เส้นค่าเฉลี่ย 200 วัน ต่างกันแค่ไหน",
        "question_en": "How different is the S&P 500 when it trades above vs below its 200-day moving average "
                       "(return, volatility, where the best and worst days happen)?",
        "method": ["ข้อมูล: ผลตอบแทนรายวันของดัชนี S&P 500 {} ถึง {}".format(th_day(r.index[0]), th_day(r.index[-1])),
                   "แบ่งทุกวันตามราคาปิดของวันก่อนหน้า ว่าอยู่เหนือหรือใต้เส้นค่าเฉลี่ย 200 วัน (ทราบได้ก่อนวันนั้น)",
                   "เทียบผลตอบแทน (ค่าเฉลี่ยรายวัน × 252) ความผันผวนต่อปี และจำนวนวันที่ขึ้นหรือลงแรง"],
        "results": [
            "ช่วงเวลาที่อยู่เหนือเส้น: {} ของวันทำการ".format(share(above.mean())),
            "เหนือเส้น: ผลตอบแทน {}/ปี · ความผันผวน {:.1f}%/ปี".format(pc(ua, 1), uv),
            "ใต้เส้น: ผลตอบแทน {}/ปี · ความผันผวน {:.1f}%/ปี".format(pc(da, 1), dv),
            "ความผันผวนช่วงใต้เส้นสูงกว่าช่วงเหนือเส้น {:.1f} เท่า".format(ratio),
            "วันที่ขึ้นหรือลงเกิน 2%: {:.1f}% ของวันช่วงเหนือเส้น · {:.1f}% ของวันช่วงใต้เส้น".format(
                big_up * 100, big_dn * 100),
            "20 วันที่ดีที่สุด เกิดใต้เส้น {} วัน · 20 วันที่แย่ที่สุด เกิดใต้เส้น {} วัน".format(b_below, w_below),
            "ปัจจุบัน S&P 500 อยู่{}เส้น 200 วัน ({:+.1f}%)".format(now, (px.iloc[-1] / ma.iloc[-1] - 1) * 100),
        ],
        "answer": ("ช่วงใต้เส้น 200 วันมีความผันผวนสูงกว่า {:.1f} เท่า "
                   "และทั้งวันที่ดีที่สุดกับวันที่แย่ที่สุดส่วนใหญ่เกิดในช่วงนี้").format(ratio)
        if b_below > 10 and w_below > 10 else
        "ช่วงใต้เส้น 200 วันมีความผันผวนสูงกว่า {:.1f} เท่า และให้ผลตอบแทนเฉลี่ย {}/ปี เทียบกับ {}/ปี เมื่ออยู่เหนือเส้น".format(
            ratio, pc(da, 1), pc(ua, 1)),
        "limits": [_TH_PRICE_ONLY, "เส้นค่าเฉลี่ยเป็นเครื่องมือที่ตามหลังราคา จึงสะท้อนสภาพตลาดที่ผ่านมา ไม่ได้บอกทิศทางล่วงหน้า",
                   _TH_COSTS, _TH_PAST],
        "card": {"qa": [("ใต้เส้น ผันผวนกว่ากี่เท่า?", "{:.1f} เท่า".format(ratio),
                         "ความผันผวน {:.1f}%/ปี เทียบเหนือเส้น {:.1f}%/ปี".format(dv, uv)),
                        ("ตอนนี้ S&P 500 อยู่ตรงไหน?", now + "เส้น",
                         "{:+.1f}% จากเส้น 200 วัน · ปกติอยู่เหนือเส้น {} ของเวลา".format(
                             (px.iloc[-1] / ma.iloc[-1] - 1) * 100, share(above.mean())))],
                 "bars_title": "S&P 500 เหนือเส้น เทียบใต้เส้น 200 วัน (ตั้งแต่ปี 1950)",
                 "bars": _bars([("ผลตอบแทนต่อปี · เหนือเส้น", ua, pc(ua, 1)),
                                ("ผลตอบแทนต่อปี · ใต้เส้น", da, pc(da, 1), True),
                                ("ความผันผวนต่อปี · เหนือเส้น", uv, "{:.1f}%".format(uv)),
                                ("ความผันผวนต่อปี · ใต้เส้น", dv, "{:.1f}%".format(dv), True),
                                ("วันที่ขึ้น/ลงเกิน 2% · เหนือเส้น", big_up * 100, share(big_up)),
                                ("วันที่ขึ้น/ลงเกิน 2% · ใต้เส้น", big_dn * 100, share(big_dn), True)]),
                 "take": "เส้น 200 วัน = ราคาเฉลี่ยย้อนหลัง 200 วัน · 20 วันที่ดีที่สุดเกิดใต้เส้น *{} จาก 20 วัน*".format(
                     b_below)},
        "source": "S&P 500 · " + _TH_SRC,
    }


def s_dca(mk: Market) -> Dict:
    mm = monthly(mk("^SP500TR"), mk.before)
    p = mm.values
    rows = []
    for t in range(len(p) - 12):
        lump = (p[t + 12] / p[t] - 1) * 100
        dca = (sum(p[t + 12] / p[t + k] for k in range(12)) / 12 - 1) * 100
        rows.append((mm.index[t], lump, dca))
    lump = pd.Series([r[1] for r in rows], index=[r[0] for r in rows])
    dca = pd.Series([r[2] for r in rows], index=[r[0] for r in rows])
    gap = lump - dca
    n = len(rows)
    lw = (gap > 0).mean()

    def mon(per):
        return "{} {}".format(ai._TH_MONTHS[per.month - 1], per.year)

    def dca_ex(per, tag):
        lv, dv = 12000 * (1 + lump[per] / 100), 12000 * (1 + dca[per] / 100)
        return titled("เริ่ม {} ({})".format(mon(per), tag), per.to_timestamp() + pd.Timedelta(days=14)), [
            "เงิน $12,000 เมื่อครบ 12 เดือน: ลงทุนก้อนเดียวมีมูลค่า {} ({}) · DCA เดือนละ $1,000 มีมูลค่า {} ({})".format(
                money(lv), pc(lump[per]), money(dv), pc(dca[per]))]
    ex, seen = [], set()
    for per, tag in ((lump.index[-1], "ช่วงล่าสุด"), (gap.idxmin(), "DCA ชนะมากที่สุด"),
                     (gap.idxmax(), "ลงทุนก้อนเดียวชนะมากที่สุด")):
        if per not in seen:
            seen.add(per)
            ex.append(dca_ex(per, tag))
    return {
        "key": "dca",
        "example": ex,
        "question": "ลงทุน S&P 500 ก้อนเดียว หรือทยอยลงทุน (DCA) แบบไหนได้ผลดีกว่า",
        "question_en": "Lump sum vs dollar-cost averaging over 12 months into the S&P 500 (dividends "
                       "reinvested): which won more often, by how much, and which hurt less in bad years?",
        "method": ["ข้อมูล: ดัชนี S&P 500 Total Return (นำเงินปันผลกลับไปลงทุนต่อ) รายเดือน {} ถึง {}".format(
                       mon(mm.index[0]), mon(mm.index[-1])),
                   "ลงทุนก้อนเดียว: ลงเงินทั้งหมดในเดือนแรก · DCA: แบ่งลงทุนเท่า ๆ กันเป็นเวลา 12 เดือน",
                   "วัดผลเมื่อครบ 12 เดือน โดยเริ่มทุกเดือนที่เป็นไปได้ ({} ช่วงที่ซ้อนทับกัน)".format(n)],
        "results": [
            "ลงทุนก้อนเดียวชนะ {} ของช่วงเวลา · DCA ชนะ {}".format(share(lw), share(1 - lw)),
            "ผลตอบแทนเฉลี่ยเมื่อครบ 12 เดือน: ลงทุนก้อนเดียว {} · DCA {}".format(pc(lump.mean()), pc(dca.mean())),
            "ส่วนต่างที่ลงทุนก้อนเดียวชนะ: เฉลี่ย {:.2f} จุดเปอร์เซ็นต์ · {} {:.2f} จุดเปอร์เซ็นต์".format(
                gap.mean(), _TH_MEDIAN, gap.median()),
            "กรณีแย่ที่สุด: ลงทุนก้อนเดียว {} (เริ่ม {}) · DCA {} (เริ่ม {})".format(
                pc(lump.min()), mon(lump.idxmin()), pc(dca.min()), mon(dca.idxmin())),
            "โอกาสขาดทุนเมื่อครบ 12 เดือน: ลงทุนก้อนเดียว {} · DCA {}".format(
                share((lump < 0).mean()), share((dca < 0).mean())),
            "ช่วงที่ DCA ชนะมากที่สุด: เริ่ม {} ชนะ {:.2f} จุดเปอร์เซ็นต์".format(mon(gap.idxmin()), -gap.min()),
        ],
        "answer": ("ลงทุนก้อนเดียวชนะบ่อยกว่า ({}) เพราะตลาดขึ้นบ่อยกว่าลง "
                   "แต่ DCA ช่วยลดผลขาดทุนในช่วงที่แย่ที่สุด ({} เทียบกับ {})").format(
            share(lw), pc(dca.min()), pc(lump.min())),
        "limits": ["เงินที่รอทยอยลงทุนไม่ได้นับดอกเบี้ย หากนับรวม ผลของ DCA จะดีขึ้นเล็กน้อย",
                   "ทดสอบเฉพาะการทยอยลงทุน 12 เดือน และไม่ได้วัดความสบายใจของผู้ลงทุน ซึ่งมีผลต่อการถือลงทุนระยะยาว",
                   _TH_COSTS, _TH_PAST],
        "card": {"qa": [("แบบไหนชนะบ่อยกว่า?", "ก้อนเดียว" if lw >= 0.5 else "DCA",
                         "ชนะ {} ของ {} ช่วงเวลา · วัดเมื่อครบ 12 เดือน".format(share(max(lw, 1 - lw)), n)),
                        ("ปีที่แย่สุด ใครเจ็บน้อยกว่า?", "DCA" if dca.min() > lump.min() else "ก้อนเดียว",
                         "แย่ที่สุด: DCA {} · ก้อนเดียว {}".format(pc(dca.min(), 1), pc(lump.min(), 1)))],
                 "bars_title": "ลงทุน S&P 500 ครบ 12 เดือน ได้เท่าไร (รวมปันผล)",
                 "bars": _bars([("ก้อนเดียว · เฉลี่ย", lump.mean(), pc(lump.mean())),
                                ("DCA · เฉลี่ย", dca.mean(), pc(dca.mean()), True),
                                ("ก้อนเดียว · ช่วงที่แย่สุด", lump.min(), pc(lump.min())),
                                ("DCA · ช่วงที่แย่สุด", dca.min(), pc(dca.min()), True)]),
                 "take": "DCA = ทยอยลงทุนเท่า ๆ กันทุกเดือน · ก้อนเดียวได้มากกว่าเฉลี่ย *{:.1f}%*".format(
                     gap.mean())},
        "source": "S&P 500 TR · " + _TH_SRC,
    }


# years of the US presidential cycle: (year % 4, full name, short name)
_PHASES = [(1, "ปีแรกหลังเลือกตั้ง", "ปีที่ 1"), (2, "ปีเลือกตั้งกลางเทอม", "ปีที่ 2 (กลางเทอม)"),
           (3, "ปีก่อนเลือกตั้ง", "ปีที่ 3"), (0, "ปีเลือกตั้งประธานาธิบดี", "ปีที่ 4 (เลือกตั้ง)")]
_PHASE_NAME = {ph: name for ph, name, _ in _PHASES}
_PHASE_WORD = {1: "หลังเลือกตั้ง", 2: "กลางเทอม", 3: "ก่อนเลือกตั้ง", 0: "ปีเลือกตั้ง"}  # short, for the card


def _annual(mk: Market) -> Tuple[pd.Series, pd.Series]:
    """Calendar-year % returns of the S&P 500 from 1950, and the month-end closes."""
    mm = monthly(since(mk("^GSPC"), "1949-12-01"), mk.before)
    rows = _year_parts(mm, 1950)
    return pd.Series([r[3] for r in rows], index=[r[0] for r in rows]), mm


def s_election(mk: Market) -> Dict:
    ret, mm = _annual(mk)
    y0, y1 = ret.index[0], ret.index[-1]
    stats = [(ph, name, short, ret[ret.index % 4 == ph]) for ph, name, short in _PHASES]
    best = max(stats, key=lambda s: s[3].mean())
    worst = min(stats, key=lambda s: s[3].mean())
    results = ["{} ({} ปี): เฉลี่ย {} · {} {} · ปิดบวก {}".format(
        name, len(x), pc(x.mean()), _TH_MEDIAN, pc(x.median()), share((x > 0).mean())) for _, name, _, x in stats]
    results.append("ทุกปีรวมกัน: เฉลี่ย {} · ปิดบวก {}".format(pc(ret.mean()), share((ret > 0).mean())))
    bx = best[3]
    results.append("{}ที่ปิดลบ: {} จาก {} ปี".format(best[1], int((bx < 0).sum()), len(bx)))
    now_y = mk.before.year
    dec = mm.get(pd.Period(year=now_y - 1, month=12, freq="M"))
    px = mk("^GSPC")
    if dec is not None and px.index[-1].year == now_y:
        results.append("ปี {} เป็น{}: ตั้งแต่ต้นปีจนถึงปัจจุบัน {}".format(
            now_y, _PHASE_NAME[now_y % 4], pc((px.iloc[-1] / dec - 1) * 100)))
    cyc = now_y - (now_y - 1) % 4  # the first year of the current term
    year_of = {(cyc + k) % 4: cyc + k for k in range(4)}
    now_ph = now_y % 4
    last4 = max(y for y in ret.index if y % 4 == 0)
    ex = [("วัฏจักรล่าสุด ({}–{})".format(last4 - 3, last4),
           ["ปี {} ({}): {}".format(y, _PHASE_NAME[y % 4], pc(ret[y])) for y in range(last4 - 3, last4 + 1)])]
    neg = bx[bx < 0]
    if len(neg):
        y = int(neg.index[-1])
        ex.append((titled("ปี {} ({}ที่ปิดลบ)".format(y, best[1]), pd.Timestamp(y, 6, 30)),
                   ["ผลตอบแทนทั้งปี {}".format(pc(ret[y]))]))
    return {
        "key": "election",
        "example": ex,
        "question": "ปีเลือกตั้งสหรัฐฯ มีผลต่อ S&P 500 จริงหรือไม่ (วาระประธานาธิบดี 4 ปี)",
        "question_en": "The US presidential cycle: does the S&P 500 do better or worse in some years of the "
                       "4-year presidential term (post-election, midterm, pre-election, election year)?",
        "method": ["ข้อมูล: ผลตอบแทนรายปีปฏิทินของดัชนี S&P 500 ค.ศ. {}–{} ({} ปี)".format(y0, y1, len(ret)),
                   "แบ่งแต่ละปีตามวาระประธานาธิบดีสหรัฐฯ 4 ปี โดยปีเลือกตั้งคือ 1952, 1956, ... , 2024",
                   "เทียบผลตอบแทนเฉลี่ย ค่ามัธยฐาน และโอกาสปิดบวกของแต่ละปีในวัฏจักร"],
        "results": results,
        "answer": "{}ให้ผลดีที่สุดในวัฏจักร เฉลี่ย {} และปิดบวก {} ของปี ส่วน{}อ่อนแอที่สุด เฉลี่ย {}".format(
            best[1], pc(bx.mean()), share((bx > 0).mean()), worst[1], pc(worst[3].mean())),
        "limits": [_TH_PRICE_ONLY, "แต่ละกลุ่มมีเพียงราว 19 ปี ผลจึงอาจขึ้นกับเหตุการณ์ใหญ่เพียงไม่กี่ปี",
                   "เป็นความสัมพันธ์ทางสถิติ ไม่ได้พิสูจน์ว่าการเมืองเป็นสาเหตุ", _TH_PAST],
        "card": {"qa": [("ปีที่ดีที่สุด: {}".format(_PHASE_WORD[best[0]]), pc(bx.mean()),
                         "เฉลี่ยต่อปี · ปิดบวก {} จาก {} ปี (รอบถัดไป: {})".format(
                             int((bx > 0).sum()), len(bx), year_of[best[0]])),
                        ("ปีที่อ่อนแอที่สุด: {}".format(_PHASE_WORD[worst[0]]), pc(worst[3].mean()),
                         "เฉลี่ยต่อปี · ปิดบวก {} จาก {} ปี (รอบนี้: {})".format(
                             int((worst[3] > 0).sum()), len(worst[3]), year_of[worst[0]]))],
                 "bars_title": "S&P 500 ในแต่ละปีของวาระประธานาธิบดี ({}–{})".format(y0, y1),
                 "pair_heads": ("โอกาสปิดบวก", "ผลตอบแทนเฉลี่ย"), "pairs_up": True,
                 "pairs": [{"label": "{} {}".format(_PHASE_WORD[ph], year_of[ph]), "left": (x > 0).mean() * 100,
                            "left_text": share((x > 0).mean()), "right": x.mean(), "right_text": pc(x.mean()),
                            "hot": ph == now_ph} for ph, _, _, x in stats],
                 "take": "ปี {} คือ{} (สีเหลือง) · ทุกปีรวมกันเฉลี่ย *{}/ปี*".format(
                     now_y, _PHASE_NAME[now_ph], pc(ret.mean()))},
        "source": "S&P 500 · " + _TH_SRC,
    }


def s_bull(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    eps = episodes(px, 20)
    pos = {d: i for i, d in enumerate(px.index)}
    bulls = []
    for i, e in enumerate(eps):
        if i + 1 < len(eps):
            end, end_v, done = eps[i + 1]["peak"], eps[i + 1]["peak_v"], True
        elif e["recovery"] is not None:
            seg = px[px.index > e["trough"]]
            end, end_v, done = seg.idxmax(), seg.max(), False
        else:
            break
        bulls.append({"start": e["trough"], "start_v": e["trough_v"], "end": end, "end_v": end_v, "done": done,
                      "gain": (end_v / e["trough_v"] - 1) * 100, "yrs": (pos[end] - pos[e["trough"]]) / 252})
    done = [b for b in bulls if b["done"]]
    gain = pd.Series([b["gain"] for b in done])
    yrs = pd.Series([b["yrs"] for b in done])
    depth = pd.Series([e["depth"] for e in eps])
    down = pd.Series([pos[e["trough"]] - pos[e["peak"]] for e in eps])
    bear_share = down.sum() / len(px)
    longest = max(done, key=lambda b: b["yrs"])
    results = [
        "ตั้งแต่ปี 1950 มีตลาดกระทิงที่จบรอบแล้ว {} รอบ".format(len(done)),
        "ระยะเวลา: {} {:.1f} ปี · ยาวที่สุด {:.1f} ปี ({} ถึง {})".format(
            _TH_MEDIAN, yrs.median(), longest["yrs"], th_day(longest["start"]), th_day(longest["end"])),
        "ผลตอบแทน: {} {} · สูงที่สุด {}".format(_TH_MEDIAN, pc(gain.median(), 0), pc(gain.max(), 0)),
        "เทียบกับตลาดหมี {} ครั้ง: {} ลง {} ใช้เวลาขาลง {}".format(
            len(eps), _TH_MEDIAN, pc(depth.median(), 1), span_txt(int(down.median()))),
        "สัดส่วนเวลาที่ตลาดอยู่ในช่วงขาลงของตลาดหมี (จากจุดสูงสุดถึงจุดต่ำสุด): {} ของวันทำการ".format(
            share(bear_share)),
    ]
    cur = bulls[-1] if bulls else None
    if cur and not cur["done"]:
        results.append("ตลาดกระทิงปัจจุบันเริ่มเมื่อ {} ผ่านมาแล้ว {:.1f} ปี และขึ้นมาแล้ว {} ถึงจุดสูงสุดล่าสุด ({})".format(
            th_day(cur["start"]), (pos[px.index[-1]] - pos[cur["start"]]) / 252, pc(cur["gain"], 0), th_day(cur["end"])))
    else:
        results.append("ปัจจุบันอยู่ในตลาดหมีที่เริ่มจากจุดสูงสุดเมื่อ {}".format(th_day(eps[-1]["peak"])))

    def bull_ex(b, tag):
        det = ["S&P 500 จาก {:,.0f} ({}) ขึ้นไปถึง {:,.0f} ({}) รวม {} ใช้เวลา {:.1f} ปี".format(
            b["start_v"], th_day(b["start"]), b["end_v"], th_day(b["end"]), pc(b["gain"], 0), b["yrs"])]
        det.append("จบรอบเมื่อเริ่มตลาดหมีครั้งถัดไป" if b["done"] else "ยังไม่จบรอบ (ยังไม่เกิดตลาดหมีครั้งใหม่)")
        return titled("ตลาดกระทิงที่เริ่มจาก{} ({})".format(
            "จุดต่ำสุดเมื่อ " + th_day(b["start"]), tag), b["start"]), det
    ex = [bull_ex(longest, "ยาวที่สุด")]
    if bulls[-1] is not longest:
        ex.append(bull_ex(bulls[-1], "รอบล่าสุด"))
    tail = bulls[-8:]
    return {
        "key": "bull",
        "example": ex,
        "question": "ตลาดกระทิงอยู่ได้นานแค่ไหน และขึ้นไปได้มากเท่าไร",
        "question_en": "How long have S&P 500 bull markets lasted and how far did they go, compared with "
                       "bear markets?",
        "method": ["ข้อมูล: ราคาปิดรายวันของดัชนี S&P 500 {} ถึง {}".format(th_day(px.index[0]), th_day(px.index[-1])),
                   "ตลาดหมี: ราคาปิดต่ำกว่าจุดสูงสุดเดิมตั้งแต่ 20% ขึ้นไป",
                   "ตลาดกระทิง: จากจุดต่ำสุดของตลาดหมี ถึงจุดสูงสุดก่อนเกิดตลาดหมีครั้งถัดไป"],
        "results": results,
        "answer": ("ตลาดกระทิงอยู่นานกว่าตลาดหมีมาก: {} {:.1f} ปี และขึ้นไป {} "
                   "ขณะที่ตลาดหมีลง {} ในเวลา {}").format(
            _TH_MEDIAN, yrs.median(), pc(gain.median(), 0), pc(depth.median(), 1), span_txt(int(down.median()))),
        "limits": [_TH_PRICE_ONLY, _TH_FEW,
                   "เกณฑ์ 20% เป็นนิยามที่นิยมใช้ หากใช้เกณฑ์อื่น จำนวนรอบและระยะเวลาจะเปลี่ยนไป", _TH_PAST],
        "card": {"qa": [("อยู่ได้นานแค่ไหน?", "~{:.1f} ปี".format(yrs.median()),
                         "ครึ่งหนึ่งของ {} รอบที่จบแล้ว อยู่ได้นานกว่านี้".format(len(done))),
                        ("ขึ้นไปได้มากเท่าไร?", pc(gain.median(), 0),
                         "ครึ่งหนึ่งของ {} รอบที่จบแล้ว ขึ้นได้มากกว่านี้".format(len(done)))],
                 "pairs_title": "ตลาดกระทิง {} รอบล่าสุด (เดือนที่เริ่ม)".format(len(tail)),
                 "pair_heads": ("ขึ้นไปเท่าไร", "อยู่นานกี่ปี"), "pairs_up": True,
                 "pairs": [{"label": "{} {}".format(ai._TH_MONTHS[b["start"].month - 1], b["start"].year),
                            "left": b["gain"], "left_text": pc(b["gain"], 0), "right": b["yrs"],
                            "right_text": "{:.1f} ปี{}".format(b["yrs"], "" if b["done"] else " · ยังไม่จบ"),
                            "hot": not b["done"]} for b in tail],
                 "take": "ส่วนตลาดหมีโดยทั่วไปลง {} ในเวลาแค่ *{}*".format(
                     pc(depth.median(), 0), span_txt(int(down.median())))},
        "source": "S&P 500 · " + _TH_SRC,
    }


_YEAR_GROUPS = [("หลังปีที่ติดลบ", -999, 0), ("หลังปีที่ขึ้น 0–10%", 0, 10), ("หลังปีที่ขึ้น 10–20%", 10, 20),
                ("หลังปีที่ขึ้นเกิน 20%", 20, 999)]


def s_after_big_year(mk: Market) -> Dict:
    ret, _ = _annual(mk)
    nxt = pd.Series(ret.reindex(ret.index + 1).values, index=ret.index)
    has = nxt.notna()
    y0, y1 = ret.index[0], ret.index[-1]
    rows = []
    for label, a, b in _YEAR_GROUPS:
        x = nxt[has & (ret >= a) & (ret < b)]
        rows.append((label, x))
    big = rows[-1][1]
    allx = nxt[has]
    results = ["{} ({} ครั้ง): ปีถัดไปเฉลี่ย {} · ปิดบวก {}".format(label, len(x), pc(x.mean()), share((x > 0).mean()))
               for label, x in rows]
    results.append("ทุกปีรวมกัน: ปีถัดไปเฉลี่ย {} · ปิดบวก {}".format(pc(allx.mean()), share((allx > 0).mean())))
    two = [y for y in ret.index if ret.get(y - 1, 0) >= 20 and ret[y] >= 20 and pd.notna(nxt[y])]
    if two:
        t = nxt[two]
        results.append("หลังขึ้นเกิน 20% สองปีติดกัน ({} ครั้ง): ปีที่สามเฉลี่ย {} · ปิดบวก {}".format(
            len(t), pc(t.mean()), share((t > 0).mean())))
    results.append("ปีล่าสุด ({}): {}".format(y1, pc(ret[y1])))
    gap = (big > 0).mean() - (allx > 0).mean()
    if gap >= -0.05:
        answer = "ไม่จริงในข้อมูลชุดนี้: หลังปีที่ขึ้นเกิน 20% ปีถัดไปยังปิดบวก {} เฉลี่ย {} เทียบกับทุกปีที่ปิดบวก {}".format(
            share((big > 0).mean()), pc(big.mean()), share((allx > 0).mean()))
    else:
        answer = "จริงบางส่วน: หลังปีที่ขึ้นเกิน 20% ปีถัดไปปิดบวก {} ต่ำกว่าทุกปีที่ปิดบวก {}".format(
            share((big > 0).mean()), share((allx > 0).mean()))

    def yr_ex(y, tag):
        return titled("ปี {} ({})".format(y, tag), pd.Timestamp(y + 1, 6, 30)), [
            "ปี {}: {} → ปี {}: {}".format(y, pc(ret[y]), y + 1, pc(nxt[y]))]
    ex = [yr_ex(int(y), "ปีที่ขึ้นเกิน 20% ล่าสุด") for y in big.index[-1:]]
    if len(big) > 1:
        w = int(big.idxmin())
        if w != big.index[-1]:
            ex.append(yr_ex(w, "ปีถัดไปแย่ที่สุด"))
    neg = rows[0][1]
    if len(neg):
        ex.append(yr_ex(int(neg.index[-1]), "ปีที่ติดลบล่าสุด"))
    return {
        "key": "after-big-year",
        "example": ex,
        "question": "หลังปีที่ S&P 500 ขึ้นแรงเกิน 20% ปีถัดไปมักแย่จริงหรือไม่",
        "question_en": "After a year when the S&P 500 rose more than 20%, is the next year usually weak? How "
                       "does it compare with the years after a negative or an average year?",
        "method": ["ข้อมูล: ผลตอบแทนรายปีปฏิทินของดัชนี S&P 500 ค.ศ. {}–{} ({} ปี)".format(y0, y1, len(ret)),
                   "จัดกลุ่มปีตามผลตอบแทน แล้ววัดผลตอบแทนของปีถัดไป",
                   "ดูเพิ่มเติมกรณีที่ขึ้นเกิน 20% สองปีติดกัน"],
        "results": results,
        "answer": answer,
        "limits": [_TH_PRICE_ONLY, _TH_FEW, "ปีปฏิทินเป็นเพียงการแบ่งช่วงเวลาแบบหนึ่ง", _TH_PAST],
        "card": {"qa": [("ปีถัดไปยังกำไรบ่อยแค่ไหน?", share((big > 0).mean()),
                         "หลังปีที่ขึ้นเกิน 20% ({} ครั้ง) · ปีทั่วไป {}".format(len(big), share((allx > 0).mean()))),
                        ("ปีถัดไปได้เฉลี่ยเท่าไร?", pc(big.mean()), "ปีทั่วไปเฉลี่ย {}".format(pc(allx.mean())))],
                 "bars_title": "S&P 500 ปีถัดไป แยกตามผลของปีก่อนหน้า ({}–{})".format(y0, y1),
                 "pair_heads": ("โอกาสปิดบวก", "ผลตอบแทนเฉลี่ย"), "pairs_up": True,
                 "pairs": [{"label": label, "left": (x > 0).mean() * 100, "left_text": share((x > 0).mean()),
                            "right": x.mean(), "right_text": pc(x.mean()), "hot": label == rows[-1][0]}
                           for label, x in rows + [("ทุกปี", allx)]],
                 "take": "ปี {} S&P 500 {} · *{}*".format(
                     y1, pc(ret[y1]), "ขึ้นแรงแล้ว ปีถัดไปไม่ได้แย่กว่าปกติ" if gap >= -0.05
                     else "หลังขึ้นแรง ปีถัดไปปิดบวกน้อยกว่าปกติ")},
        "source": "S&P 500 · " + _TH_SRC,
    }


_VIX_BUCKETS = [("VIX ต่ำกว่า 12", 0, 12), ("VIX 12–20", 12, 20), ("VIX 20–30", 20, 30), ("VIX 30 ขึ้นไป", 30, 999)]


def s_low_vix(mk: Market) -> Dict:
    vix, px = mk("^VIX"), mk("^GSPC")
    idx = vix.index.intersection(px.index)
    vix, px = vix[idx], px[idx]
    f3, f1 = fwd(px, 63), fwd(px, 252)
    low1 = px[::-1].rolling(252, min_periods=252).min()[::-1].shift(-1)
    drop = ((low1 / px - 1) * 100 <= -10).where(low1.notna())
    results, rows = [], []
    for label, a, b in _VIX_BUCKETS:
        m = (vix >= a) & (vix < b)
        e1 = f1[m].dropna()
        p = drop[m].dropna().mean()
        rows.append((label, m.mean(), e1.mean(), p))
        results.append("{} ({} ของวันทำการ): 3 เดือนต่อมาเฉลี่ย {} · 1 ปีต่อมาเฉลี่ย {} (ปิดบวก {}) · เจอการลง 10% ภายใน 1 ปี {}".format(
            label, share(m.mean()), pc(f3[m].dropna().mean()), pc(e1.mean()), share((e1 > 0).mean()), share(p)))
    a1, p_all = f1.dropna().mean(), drop.dropna().mean()
    results.append("ทุกวัน: 1 ปีต่อมาเฉลี่ย {} · เจอการลง 10% ภายใน 1 ปี {}".format(pc(a1), share(p_all)))
    results.append("ปัจจุบัน VIX ปิดที่ {:.2f} ({})".format(vix.iloc[-1], th_day(vix.index[-1])))
    _, low_share, low_avg, low_p = rows[0]
    word = "ใกล้เคียงกับ" if abs(low_avg - a1) <= 1 else ("สูงกว่า" if low_avg > a1 else "ต่ำกว่า")
    verdict = "ไม่จริงในข้อมูลชุดนี้" if low_p <= p_all else "จริงบางส่วน"
    answer = "{}: 1 ปีหลังวันที่ VIX ต่ำกว่า 12 S&P 500 เฉลี่ย {} {}ทุกวันที่ {} และเจอการลง 10% ภายใน 1 ปี {} เทียบกับ {}".format(
        verdict, pc(low_avg), word, pc(a1), share(low_p), share(p_all))

    def vx_ex(d, tag):
        parts = ["VIX ปิด {:.2f}".format(vix[d])]
        pos = vix.index.get_loc(d)
        if pos + 63 < len(vix):
            m3 = (px.iloc[pos + 1:pos + 64].min() / px[d] - 1) * 100
            parts.append("จุดต่ำสุดใน 3 เดือนต่อมา {}".format(pc(min(m3, 0.0), 1)))
        parts.append("1 ปีต่อมา {}".format(pc(f1[d])) if pd.notna(f1[d])
                     else "ถึงปัจจุบัน {}".format(pc((px.iloc[-1] / px[d] - 1) * 100)))
        return titled("{} ({})".format(th_day(d), tag), d), [" · ".join(parts)]
    ex = [vx_ex(vix.idxmin(), "VIX ต่ำที่สุดในข้อมูล")]
    lows = vix[vix < 12]
    if len(lows) and lows.index[-1] != vix.idxmin():
        ex.append(vx_ex(lows.index[-1], "ครั้งล่าสุดที่ VIX ต่ำกว่า 12"))
    return {
        "key": "low-vix",
        "example": ex,
        "question": "VIX (ดัชนีความกลัว) ต่ำมาก แปลว่าตลาดหุ้นประมาทเกินไปจริงหรือไม่",
        "question_en": "When the VIX is very low (below 12), is the market 'too complacent'? What did the S&P 500 "
                       "do next, compared with times of normal or high fear?",
        "method": ["ข้อมูล: ราคาปิดรายวันของ VIX (ดัชนีความกลัว) และ S&P 500 {} ถึง {}".format(
                       th_day(idx[0]), th_day(idx[-1])),
                   "แบ่งทุกวันตามระดับ VIX: ต่ำกว่า 12, 12–20, 20–30 และ 30 ขึ้นไป",
                   "วัดผลตอบแทน S&P 500 หลังจากนั้น และโอกาสเจอการลง 10% ภายใน 1 ปี"],
        "results": results,
        "answer": answer,
        "limits": [_TH_PRICE_ONLY, "วันที่ VIX ต่ำมักเกิดติดกันเป็นช่วงยาว ผลจึงมาจากไม่กี่ช่วงเวลา", _TH_PAST],
        "card": {"qa": [("1 ปีหลัง VIX ต่ำ ได้เท่าไร?", pc(low_avg),
                         "S&P 500 เฉลี่ย หลังวันที่ VIX ต่ำกว่า 12 · ซื้อวันใดก็ได้ {}".format(pc(a1))),
                        ("เจอการลง 10% บ่อยขึ้นไหม?", share(low_p),
                         "โอกาสลง 10% ภายใน 1 ปี หลัง VIX ต่ำกว่า 12 · วันทั่วไป {}".format(share(p_all)))],
                 "bars_title": "S&P 500 หลังจากนั้น 1 ปี แยกตามระดับ VIX",
                 "pair_heads": ("โอกาสลง 10% ใน 1 ปี", "ผลตอบแทน 1 ปีต่อมา"),
                 "pairs": [{"label": label, "left": p * 100, "left_text": share(p), "right": avg,
                            "right_text": pc(avg), "hot": i == 0} for i, (label, _, avg, p) in enumerate(rows)],
                 "take": "VIX = ดัชนีความกลัวของตลาด · *{}*".format(
                     "VIX ต่ำ ไม่ได้ทำให้หุ้นลงบ่อยขึ้น" if low_p <= p_all else "หลัง VIX ต่ำ หุ้นลง 10% บ่อยกว่าปกติ")},
        "source": "VIX · S&P 500 · " + _TH_SRC,
    }


def _cagr(a: float, b: float, sessions: int) -> float:
    return ((b / a) ** (252 / sessions) - 1) * 100


def s_dividends(mk: Market) -> Dict:
    tr, gs = mk("^SP500TR"), mk("^GSPC")
    idx = tr.index.intersection(gs.index)
    tr, gs = tr[idx], gs[idx]
    n = len(idx) - 1
    cp, ct = _cagr(gs.iloc[0], gs.iloc[-1], n), _cagr(tr.iloc[0], tr.iloc[-1], n)
    vp, vt = 10000 * gs.iloc[-1] / gs.iloc[0], 10000 * tr.iloc[-1] / tr.iloc[0]
    from_div = (vt - vp) / (vt - 10000)
    decades = []
    for y in range(1990, idx[-1].year + 1, 10):
        seg = idx[(idx >= pd.Timestamp(y - 1, 12, 31)) & (idx < pd.Timestamp(y + 10, 1, 1))]
        if len(seg) < 252:
            continue
        a, b = seg[0], seg[-1]
        label = "ค.ศ. {}–{}".format(y, min(y + 9, b.year)) if y + 9 <= b.year else "ค.ศ. {}–ปัจจุบัน".format(y)
        decades.append((label, a, b, _cagr(gs[a], gs[b], len(seg) - 1), _cagr(tr[a], tr[b], len(seg) - 1)))
    ye_p = gs.groupby(gs.index.year).last()
    ye_t = tr.groupby(tr.index.year).last()
    yp, yt = (ye_p.pct_change() * 100).dropna(), (ye_t.pct_change() * 100).dropna()
    yp, yt = yp[yp.index < mk.before.year], yt[yt.index < mk.before.year]
    saved = int(((yp < 0) & (yt >= 0)).sum())
    results = [
        "เงิน $10,000 ตั้งแต่ {} ถึง {}: ไม่รวมเงินปันผล {} · รวมเงินปันผล {}".format(
            th_day(idx[0]), th_day(idx[-1]), money(vp), money(vt)),
        "ผลตอบแทนเฉลี่ยต่อปี: ราคาอย่างเดียว {} · รวมเงินปันผล {} (ต่างกัน {:.2f} จุดเปอร์เซ็นต์ต่อปี)".format(
            pc(cp), pc(ct), ct - cp),
        "สัดส่วนของกำไรรวมที่มาจากเงินปันผลและการนำไปลงทุนต่อ: {}".format(share(from_div)),
    ] + ["{}: ราคา {}/ปี · รวมเงินปันผล {}/ปี".format(label, pc(p), pc(t)) for label, _, _, p, t in decades] + [
        "ปีที่ราคาติดลบแต่ผลตอบแทนรวมเงินปันผลไม่ติดลบ: {} ปี".format(saved)]
    worst = min(decades, key=lambda d: d[3])
    ex = [(titled("{} (ทศวรรษที่ราคาแย่ที่สุด)".format(worst[0]), worst[1] + pd.Timedelta(days=400)), [
        "เงิน $10,000: ไม่รวมเงินปันผลมีมูลค่า {} · รวมเงินปันผลมีมูลค่า {}".format(
            money(10000 * gs[worst[2]] / gs[worst[1]]), money(10000 * tr[worst[2]] / tr[worst[1]]))])]
    a10 = idx[max(0, len(idx) - 1 - 2520)]
    ex.append(("10 ปีล่าสุด ({} ถึง {})".format(th_day(a10), th_day(idx[-1])), [
        "เงิน $10,000: ไม่รวมเงินปันผลมีมูลค่า {} · รวมเงินปันผลมีมูลค่า {}".format(
            money(10000 * gs.iloc[-1] / gs[a10]), money(10000 * tr.iloc[-1] / tr[a10]))]))
    return {
        "key": "dividends",
        "example": ex,
        "question": "เงินปันผลสำคัญแค่ไหนต่อผลตอบแทนระยะยาวของ S&P 500",
        "question_en": "How much of the S&P 500's long-run return comes from reinvested dividends?",
        "method": ["ข้อมูล: ดัชนี S&P 500 (ราคาอย่างเดียว) และ S&P 500 Total Return (นำเงินปันผลกลับไปลงทุนต่อ) "
                   "{} ถึง {}".format(th_day(idx[0]), th_day(idx[-1])),
                   "เทียบเงิน $10,000 และผลตอบแทนเฉลี่ยต่อปีของทั้งสองดัชนี",
                   "แยกดูรายทศวรรษ และนับปีที่เงินปันผลช่วยให้ไม่ขาดทุน"],
        "results": results,
        "answer": "เงินปันผลที่นำกลับไปลงทุนต่อเพิ่มผลตอบแทนราว {:.2f} จุดเปอร์เซ็นต์ต่อปี ทำให้เงินปลายทางมากกว่า {:.1f} เท่า".format(
            ct - cp, vt / vp),
        "limits": ["ข้อมูลรวมเงินปันผลเริ่มปี 1988 ในอดีตก่อนหน้านั้นอัตราเงินปันผลสูงกว่านี้ บทบาทของเงินปันผลจึงเคยมากกว่านี้",
                   "โดยทั่วไปนักลงทุนไทยที่ถือหุ้นสหรัฐฯ ถูกหักภาษีเงินปันผล ณ ที่จ่าย 15% ผลจริงจึงต่ำกว่าตัวเลขนี้",
                   _TH_COSTS, _TH_PAST],
        "card": {"qa": [("กำไรมาจากปันผลกี่ %?", share(from_div),
                         "เงิน $10,000 ตั้งแต่ปี {}: รวมปันผล {} · ไม่รวม {}".format(idx[0].year, money(vt), money(vp))),
                        ("ปันผลเพิ่มผลตอบแทนปีละ?", "+{:.2f}%".format(ct - cp),
                         "รวมปันผล {}/ปี เทียบไม่รวม {}/ปี".format(pc(ct), pc(cp)))],
                 "bars_title": "ผลตอบแทนต่อปีของ S&P 500 แต่ละทศวรรษ",
                 "bars": _bars([row for label, _, _, p, t in decades
                                for row in (("{} · ไม่รวมปันผล".format(label.replace("ค.ศ. ", "")), p, pc(p)),
                                            ("{} · รวมปันผล".format(label.replace("ค.ศ. ", "")), t, pc(t), True))]),
                 "take": "นักลงทุนไทยถูกหักภาษีปันผลหุ้นสหรัฐฯ *15%* ผลจริงจึงต่ำกว่านี้เล็กน้อย"},
        "source": "S&P 500 / TR · " + _TH_SRC,
    }


def s_death_cross(mk: Market) -> Dict:
    px = since(mk("^GSPC"), "1950-01-01")
    m50, m200 = px.rolling(50).mean(), px.rolling(200).mean()
    ok = m200.notna()
    above = (m50 > m200) & ok
    prev = above.shift(1, fill_value=False)
    ok_prev = ok.shift(1, fill_value=False)
    death = prev & ~above & ok & ok_prev
    golden = ~prev & above & ok & ok_prev
    days, gdays = list(px.index[death]), list(px.index[golden])
    low6 = px[::-1].rolling(126, min_periods=126).min()[::-1].shift(-1)
    further = ((low6 / px - 1) * 100)[days].dropna()
    hi1 = px.rolling(252, min_periods=1).max()
    already = ((px / hi1 - 1) * 100)[days]
    pos = {d: i for i, d in enumerate(px.index)}
    gpos = [pos[g] for g in gdays]
    whip = sum(1 for d in days if any(0 < g - pos[d] <= 63 for g in gpos))
    results = ["ตั้งแต่ปี 1950 เกิด Death Cross {} ครั้ง และ Golden Cross {} ครั้ง".format(len(days), len(gdays)),
               "ณ วันที่เกิด Death Cross ดัชนีลงจากจุดสูงสุดในรอบ 1 ปีมาแล้ว {} {}".format(_TH_MEDIAN, pc(already.median(), 1))]
    bars = []
    stats = {}
    for label, h in (("1 เดือน", 21), ("6 เดือน", 126), ("1 ปี", 252)):
        f = fwd(px, h)
        a, u = avg_up(f[days])
        ga, gu = avg_up(f[gdays])
        ba, bu = avg_up(f)
        stats[h] = (f[days].dropna().mean(), f.dropna().mean(), a, u, ba)
        results.append("{}ต่อมา: หลัง Death Cross เฉลี่ย {} (ปิดบวก {}) · หลัง Golden Cross {} · ทุกวัน {}".format(
            label, a, u, ga, ba))
        bars += [("{} · หลังสัญญาณ".format(label), f[days].mean(), a, True),
                 ("{} · ซื้อวันใดก็ได้".format(label), f.mean(), ba)]
    k10 = int((further <= -10).sum())
    results += ["ภายใน 6 เดือนหลัง Death Cross ลงต่อเกิน 10%: {} จาก {} ครั้ง".format(k10, len(further)),
                "Death Cross ที่กลับเป็น Golden Cross ภายใน 3 เดือน (สัญญาณหลอก): {} จาก {} ครั้ง".format(whip, len(days)),
                "ปัจจุบันเส้น 50 วันอยู่{}เส้น 200 วัน".format("เหนือ" if above.iloc[-1] else "ใต้")]
    e1, b1, a1, u1, ba1 = stats[252]
    if e1 >= b1 - 2:
        answer = ("ไม่ใช่สัญญาณขายที่เชื่อถือได้: 1 ปีหลัง Death Cross S&P 500 เฉลี่ย {} (ปิดบวก {}) เทียบกับทุกวัน {} "
                  "และลงต่อเกิน 10% เพียง {} จาก {} ครั้ง").format(a1, u1, ba1, k10, len(further))
    else:
        answer = ("เป็นสัญญาณเตือนได้บ้าง: 1 ปีหลัง Death Cross S&P 500 เฉลี่ย {} ต่ำกว่าทุกวันที่ {} "
                  "และลงต่อเกิน 10% {} จาก {} ครั้ง").format(a1, ba1, k10, len(further))
    f6, f1 = fwd(px, 126), fwd(px, 252)

    def dc_ex(d, tag):
        parts = ["ณ วันนั้นลงจากจุดสูงสุดในรอบ 1 ปีแล้ว {}".format(pc(already[d], 1))]
        if pd.notna(f6[d]):
            parts.append("6 เดือนต่อมา {}".format(pc(f6[d])))
        parts.append("1 ปีต่อมา {}".format(pc(f1[d])) if pd.notna(f1[d])
                     else "ถึงปัจจุบัน {}".format(pc((px.iloc[-1] / px[d] - 1) * 100)))
        return titled("{} ({})".format(th_day(d), tag), d), [" · ".join(parts)]
    ex, seen = [], set()
    picks = [(days[-1], "ครั้งล่าสุด")]
    if len(further):
        picks += [(further.idxmin(), "ลงต่อมากที่สุด"), (f6[days].dropna().idxmax(), "สัญญาณหลอกที่ชัดที่สุด")]
    for d, tag in picks:
        if d not in seen:
            seen.add(d)
            ex.append(dc_ex(d, tag))
    return {
        "key": "death-cross",
        "example": ex,
        "question": "Death Cross ของ S&P 500 (เส้นค่าเฉลี่ย 50 วันตัดลงใต้เส้น 200 วัน) เป็นสัญญาณขายจริงหรือไม่",
        "question_en": "Is the 'death cross' (the 50-day average crossing below the 200-day average) a reliable "
                       "sell signal for the S&P 500? How did it compare with the golden cross and with any day?",
        "method": ["ข้อมูล: ราคาปิดรายวันของดัชนี S&P 500 {} ถึง {}".format(th_day(px.index[0]), th_day(px.index[-1])),
                   "Death Cross: วันที่เส้นค่าเฉลี่ย 50 วันตัดลงใต้เส้นค่าเฉลี่ย 200 วัน · Golden Cross: ตัดขึ้น",
                   "วัดผลตอบแทนหลังสัญญาณ เทียบกับการซื้อวันใดก็ได้ และนับสัญญาณหลอก"],
        "results": results,
        "answer": answer,
        "limits": [_TH_PRICE_ONLY, "สัญญาณจากเส้นค่าเฉลี่ยมาช้ากว่าราคาเสมอ เพราะคำนวณจากราคาในอดีต",
                   _TH_COSTS, _TH_PAST],
        "card": {"qa": [("หลังสัญญาณ ลงต่อแรงไหม?", share(k10 / len(further)) if len(further) else "-",
                         "{} จาก {} ครั้ง ที่ S&P 500 ลงต่อเกิน 10% ภายใน 6 เดือน".format(k10, len(further))),
                        ("1 ปีหลังสัญญาณ ได้เท่าไร?", a1, "เฉลี่ย · ถ้าซื้อวันใดก็ได้ เฉลี่ย {}".format(ba1))],
                 "bars_title": "ผลตอบแทนเฉลี่ย S&P 500 หลัง Death Cross เทียบซื้อวันใดก็ได้",
                 "bars": _bars(bars),
                 "take": "สัญญาณหลอก: *{} จาก {} ครั้ง* กลับตัวขึ้น (Golden Cross) ภายใน 3 เดือน".format(
                     whip, len(days))},
        "source": "S&P 500 · " + _TH_SRC,
    }


def _worst_fall(px: pd.Series) -> Dict:
    """The deepest fall below a past high: peak, trough, depth %, recovery (None while below)."""
    dd = px / px.cummax() - 1
    trough = dd.idxmin()
    peak = px[:trough].idxmax()
    back = px[(px.index > trough) & (px >= px[peak])]
    return {"peak": peak, "trough": trough, "depth": dd.min() * 100, "recovery": back.index[0] if len(back) else None}


def s_nasdaq(mk: Market) -> Dict:
    nq, gs = mk("^IXIC"), mk("^GSPC")
    idx = nq.index.intersection(gs.index)
    nq, gs = nq[idx], gs[idx]
    n = len(idx) - 1
    cn, cs = _cagr(nq.iloc[0], nq.iloc[-1], n), _cagr(gs.iloc[0], gs.iloc[-1], n)
    vn = nq.pct_change().std() * np.sqrt(252) * 100
    vs = gs.pct_change().std() * np.sqrt(252) * 100
    wn, ws = _worst_fall(nq), _worst_fall(gs)
    bn, bs = len(episodes(nq, 20)), len(episodes(gs, 20))
    yn = (nq.groupby(nq.index.year).last().pct_change() * 100).dropna()
    ys = (gs.groupby(gs.index.year).last().pct_change() * 100).dropna()
    yn, ys = yn[yn.index < mk.before.year], ys[ys.index < mk.before.year]
    r10 = (fwd(nq, 2520) - fwd(gs, 2520)).dropna()

    def back_txt(w):
        if w["recovery"] is None:
            return "ยังไม่กลับถึงจุดเดิม"
        return "ใช้เวลา {:.0f} ปีกว่าจะกลับถึงจุดเดิม ({})".format(
            (w["recovery"] - w["peak"]).days / 365.25, th_day(w["recovery"]))
    results = [
        "ผลตอบแทนเฉลี่ยต่อปี: Nasdaq {} · S&P 500 {}".format(pc(cn), pc(cs)),
        "ความผันผวนต่อปี: Nasdaq {:.1f}% · S&P 500 {:.1f}% (สูงกว่า {:.1f} เท่า)".format(vn, vs, vn / vs),
        "ลงลึกที่สุด: Nasdaq {} ({} ถึง {}) {}".format(pc(wn["depth"], 1), th_day(wn["peak"]), th_day(wn["trough"]),
                                                      back_txt(wn)),
        "ลงลึกที่สุด: S&P 500 {} ({} ถึง {}) {}".format(pc(ws["depth"], 1), th_day(ws["peak"]), th_day(ws["trough"]),
                                                       back_txt(ws)),
        "จำนวนครั้งที่ลง 20% ขึ้นไป: Nasdaq {} ครั้ง · S&P 500 {} ครั้ง".format(bn, bs),
        "ปีที่แย่ที่สุด: Nasdaq {} ({}) · S&P 500 {} ({})".format(pc(yn.min()), yn.idxmin(), pc(ys.min()), ys.idxmin()),
        "ถือครบ 10 ปี Nasdaq ชนะ S&P 500: {} ของช่วงเวลา".format(share((r10 > 0).mean())),
    ]

    def fall_ex(w, tag):
        p, t = w["peak"], w["trough"]
        det = ["Nasdaq จาก {:,.0f} ({}) ลงถึง {:,.0f} ({}) รวม {} · S&P 500 ช่วงเดียวกัน {}".format(
            nq[p], th_day(p), nq[t], th_day(t), pc((nq[t] / nq[p] - 1) * 100, 1), pc((gs[t] / gs[p] - 1) * 100, 1))]
        if w["recovery"] is not None:
            yrs = (w["recovery"] - p).days / 365.25
            det.append("Nasdaq กลับถึงจุดเดิมเมื่อ {} รวม {} จากจุดสูงสุด".format(
                th_day(w["recovery"]), "{:.1f} ปี".format(yrs) if yrs >= 1 else "{:.0f} เดือน".format(yrs * 12)))
        return titled("ช่วงที่เริ่ม {} ({})".format(th_day(p), tag), t), det
    ex = [fall_ex(wn, "ลงลึกที่สุด")]
    falls = episodes(nq, 20)
    tail = falls[-8:]
    npos = {d: i for i, d in enumerate(nq.index)}

    def back_card(e):
        m = (npos[e["recovery"]] - npos[e["trough"]]) / 21
        return "{:.0f} เดือน".format(max(1, m)) if m < 24 else "{:.1f} ปี".format(m / 12)
    eps = [e for e in falls if e["recovery"] is not None and e["peak"] != wn["peak"]]
    if eps:
        e = eps[-1]
        ex.append(fall_ex({"peak": e["peak"], "trough": e["trough"], "recovery": e["recovery"]}, "รอบล่าสุดที่จบแล้ว"))
    return {
        "key": "nasdaq",
        "example": ex,
        "question": "หุ้นเทค (Nasdaq) เสี่ยงกว่า S&P 500 แค่ไหน",
        "question_en": "How much riskier has the tech-heavy Nasdaq Composite been than the S&P 500, and did the "
                       "extra return make up for it?",
        "method": ["ข้อมูล: ราคาปิดรายวันของดัชนี Nasdaq Composite และ S&P 500 {} ถึง {}".format(
                       th_day(idx[0]), th_day(idx[-1])),
                   "เทียบผลตอบแทนต่อปี ความผันผวน การลดลงลึกที่สุด และเวลาที่ใช้ฟื้นตัว",
                   "ดูว่าเมื่อถือครบ 10 ปี ดัชนีใดให้ผลดีกว่าบ่อยกว่า"],
        "results": results,
        "answer": "Nasdaq ให้ผลตอบแทนสูงกว่า ({}/ปี เทียบกับ {}/ปี) แต่ผันผวนกว่า {:.1f} เท่า และเคยลงลึกถึง {}".format(
            pc(cn), pc(cs), vn / vs, pc(wn["depth"], 1)),
        "limits": ["ใช้ราคาดัชนีซึ่งไม่รวมเงินปันผลทั้งคู่", "ดัชนีเปลี่ยนสมาชิกตลอดเวลา บริษัทที่ล้มหายไปถูกแทนที่ด้วยบริษัทที่เติบโต",
                   "ผลของ Nasdaq ในอดีตมาจากบริษัทเทคโนโลยีเพียงกลุ่มหนึ่ง", _TH_PAST],
        "card": {"qa": [("เสี่ยงกว่าแค่ไหน?", pc(wn["depth"], 1),
                         "ลงลึกสุด (S&P 500 {}) · ผันผวนกว่า {:.1f} เท่า".format(pc(ws["depth"], 1), vn / vs)),
                        ("แลกกับผลตอบแทนเท่าไร?", "{:+.1f}%/ปี".format(cn),
                         "เทียบ S&P 500 {:+.1f}%/ปี (ตั้งแต่ปี {})".format(cs, idx[0].year))],
                 "pairs_title": "Nasdaq ลง 20% ขึ้นไป {} ครั้งล่าสุด (เดือนที่เริ่มลง)".format(len(tail)),
                 "pair_heads": ("ลงลึกแค่ไหน", "ใช้เวลาฟื้นนานเท่าไร"),
                 "pairs": [{"label": "{} {}".format(ai._TH_MONTHS[e["peak"].month - 1], e["peak"].year),
                            "left": -e["depth"], "left_text": pc(e["depth"], 1),
                            "right": None if e["recovery"] is None else npos[e["recovery"]] - npos[e["trough"]],
                            "right_text": "ยังไม่ฟื้น" if e["recovery"] is None else back_card(e),
                            "hot": e["recovery"] is None} for e in tail],
                 "take": "ถือครบ 10 ปี Nasdaq ชนะ S&P 500 *{} ของช่วงเวลา*".format(share((r10 > 0).mean()))},
        "source": "Nasdaq · S&P 500 · " + _TH_SRC,
    }


STUDIES: Dict[str, Callable[[Market], Dict]] = {
    **{"month-{}".format(m): (lambda mk, m=m: s_month(mk, m)) for m in range(1, 13)},
    "santa": s_santa, "january": s_january, "sell-in-may": s_sell_in_may,
    "weekday": s_weekday, "best-days": s_best_days, "holding": s_holding, "annual": s_annual,
    "drawdown-10": lambda mk: s_drawdown(mk, 10), "drawdown-20": lambda mk: s_drawdown(mk, 20),
    "vix": s_vix, "ath": s_ath, "big-down": s_big_down, "ma200": s_ma200, "dca": s_dca,
    "election": s_election, "bull": s_bull, "after-big-year": s_after_big_year, "low-vix": s_low_vix,
    "dividends": s_dividends, "death-cross": s_death_cross, "nasdaq": s_nasdaq, "bear-buy": s_bear_buy,
    "thb": s_thb, "wait-dip": s_wait_dip, "nikkei": s_nikkei, "fed-cut": s_fed_cut, "yield-curve": s_yield_curve,
    "bear-rally": s_bear_rally, "bear-recession": s_bear_recession, "intra-year": s_intra_year,
    "unemployment": s_unemployment, "inflation": s_inflation, "small-caps": s_small_caps,
}
# in turn on the weeks without a market event or a seasonal study (about 37
# a year: with 30 studies each comes about 1.2 times a year); similar studies
# kept apart
EVERGREEN = ["holding", "election", "thb", "best-days", "death-cross", "fed-cut", "annual", "intra-year", "dividends",
             "wait-dip", "drawdown-10", "low-vix", "nikkei", "inflation", "dca", "bull", "yield-curve", "weekday",
             "unemployment", "bear-buy", "nasdaq", "small-caps", "bear-recession", "ath", "after-big-year", "big-down",
             "bear-rally", "ma200", "drawdown-20", "vix"]
_ROTATION_START = date(2026, 11, 30)  # a Monday: week 0 of the rotation


# --- which study -------------------------------------------------------------
RECENT_WEEKS = 8  # a study posted in the last 8 weeks is skipped
_EVENT_ORDER = ["bear-buy", "drawdown-20", "bear-rally", "fed-cut", "yield-curve", "drawdown-10", "vix", "big-down",
                "ath"]


def _event_days(mk: Market) -> Dict[str, Dict]:
    """For each market-event study, {session: why} of the days it fires on.
    Each day only depends on the sessions up to it, so the same table serves
    every past week. Cached on the Market."""
    got = mk.memo.get("events")
    if got is not None:
        return got
    px = since(mk("^GSPC"), "1950-01-01")
    got = {}
    for th in (20, 10):
        got["drawdown-{}".format(th)] = {
            e["hit"]: "S&P 500 first closed {}% below its high on {}".format(th, e["hit"].date())
            for e in episodes(px, th)}
    # a bear market deepening to -30%: "should I buy now?"
    got["bear-buy"] = {e["hit"]: "S&P 500 first closed 30% below its high on {}".format(e["hit"].date())
                       for e in episodes(px, 30)}
    got["bear-rally"] = bear_rally_days(px)
    try:
        got["fed-cut"] = {px.index[px.index.searchsorted(d)]: "the Fed's first rate cut of a cycle on {}".format(d.date())
                          for d in first_cuts(fed_target(mk)) if d <= px.index[-1]}
    except (RuntimeError, requests.RequestException, ValueError) as exc:
        print("[{}] Fed rate check skipped: {}".format(WHO, exc))
        got["fed-cut"] = {}
    try:
        avg = (mk("^TNX") - mk("^IRX")).dropna().rolling(20).mean()
        got["yield-curve"] = {d: "the yield curve (10y - 3m, 20-day average) first inverted on {}".format(d.date())
                              for d in avg.index[first_hits(avg < 0, 252)]}
    except (RuntimeError, requests.RequestException, ValueError) as exc:
        print("[{}] yield curve check skipped: {}".format(WHO, exc))
        got["yield-curve"] = {}
    try:
        vix = mk("^VIX")
        got["vix"] = {d: "VIX first closed above 30 on {}".format(d.date()) for d in vix.index[first_hits(vix > 30, 60)]}
    except (RuntimeError, requests.RequestException, ValueError) as exc:
        print("[{}] VIX check skipped: {}".format(WHO, exc))
        got["vix"] = {}
    r = px.pct_change() * 100
    got["big-down"] = {d: "S&P 500 fell {:.2f}% on {}".format(r[d], d.date()) for d in r.index[r <= -3]}
    got["ath"] = {e["recovery"]: "S&P 500 made a new high on {} after a {:.1f}% fall".format(
        e["recovery"].date(), e["depth"]) for e in episodes(px, 10) if e["recovery"] is not None}
    mk.memo["events"] = got
    return got


def events(mk: Market, mon: date) -> List[Tuple[str, str]]:
    """(study, why) of the market events before the week of Monday `mon` (its
    last 5 sessions, within 10 days), most important first."""
    idx = mk("^GSPC").index
    recent = [d for d in idx[idx < pd.Timestamp(mon)][-5:] if d >= pd.Timestamp(mon - timedelta(days=10))]
    table = _event_days(mk)
    out = []
    for key in _EVENT_ORDER:
        hit = [d for d in recent if d in table[key]]
        if hit:
            out.append((key, table[key][hit[0]]))
    return out


def seasonal(day: date) -> Optional[str]:
    """The seasonal study of the week (Monday to Sunday) of `day`, or None."""
    mon = day - timedelta(days=day.weekday())
    for i in range(7):
        d = mon + timedelta(days=i)
        if d.day == 1:
            return "month-{}".format(d.month)
    for month, first, key in ((12, 15, "santa"), (2, 8, "january"), (5, 8, "sell-in-may")):
        if mon.month == month and first <= mon.day <= first + 6:
            return key
    return None


def week_of(day: date) -> date:
    """The Monday of the week a post of `day` is for: its own week, but a Sunday
    post is for the week that starts the next day (it sees the same sessions as
    a Monday-morning post: none trade in between)."""
    nxt = day + timedelta(days=1)
    return nxt - timedelta(days=nxt.weekday())


def plan(day: date, mk: Market) -> List[Tuple[date, str, str]]:
    """(Monday, study, why) of every week from the rotation's start to the week
    of `day` (week_of), replayed with the market data of each week. Each week: a
    market event, else the seasonal study, else the next study of the rotation; a
    study posted in the last RECENT_WEEKS weeks is skipped (the next one of its
    kind is taken). Only rotation weeks move the rotation on."""
    target = week_of(day)
    week, hist, ptr = min(_ROTATION_START, target), [], 0
    try:
        _event_days(mk)
        check = True
    except (RuntimeError, requests.RequestException, ValueError) as exc:
        print("[{}] market-event check skipped: {}".format(WHO, exc))
        check = False
    while week <= target:
        recent = {k for m, k, _ in hist if (week - m).days <= 7 * RECENT_WEEKS}
        cands = events(mk, week) if check else []
        got = next(((k, why) for k, why in cands if k not in recent), None)
        skipped = [k for k, _ in cands if k in recent]
        if got is None:
            s = seasonal(week)
            if s and s not in recent:
                got = (s, "seasonal study of the week")
            elif s:
                skipped.append(s)
        if got is None:
            n = len(EVERGREEN)
            i = next((i for i in range(n) if EVERGREEN[(ptr + i) % n] not in recent), 0)
            skipped += [EVERGREEN[(ptr + j) % n] for j in range(i)]
            got = (EVERGREEN[(ptr + i) % n], "evergreen rotation")
            ptr = (ptr + i + 1) % n
        why = got[1]
        if skipped:
            why += "; skipped (posted in the last {} weeks): {}".format(RECENT_WEEKS, ", ".join(dict.fromkeys(skipped)))
        hist.append((week, got[0], why))
        week += timedelta(weeks=1)
    return hist


def _after(key: str) -> List[str]:
    """The evergreen studies after `key` in the rotation (all of them when `key` isn't one)."""
    i = EVERGREEN.index(key) + 1 if key in EVERGREEN else 0
    return EVERGREEN[i:] + EVERGREEN[:i]


def make_study(key: str, mk: Market, fallback: bool = True) -> Optional[Dict]:
    """Study `key`, or None when it fails. `fallback`: a failed study (its data
    source down) gives way to the next evergreen ones in turn, so the week still
    gets a post (the post and its video run this the same way)."""
    for k in [key] + ([k for k in _after(key) if k != key] if fallback else []):
        try:
            return STUDIES[k](mk)
        except (RuntimeError, requests.RequestException, ValueError, KeyError) as exc:
            print("[{}] study {} failed: {}".format(WHO, k, exc))
    return None


def pick(day: date, mk: Market) -> Tuple[str, str]:
    """(study, why) for the post of `day`."""
    return plan(day, mk)[-1][1:]


# --- AI ------------------------------------------------------------------------
def _numbers_ok(text: str, allowed: set) -> bool:
    """Every number in `text` is in the study's own text; small whole numbers
    (1-12, not a percent) are fine too ("3 เดือน", "2 ช่วง"). A number in Thai
    words with a unit ("หนึ่งปี", "สองเท่า") can't be checked, so it fails."""
    if _TH_NUM_WORD.search(text):
        return False
    for m in _NUM.finditer(text):
        n = m.group()
        if n in allowed:
            continue
        pct = text[m.end():m.end() + 1] == "%"
        if not pct and "." not in n and int(n) <= 12:
            continue
        return False
    return True


def ask_ai(st: Dict, prompt_text: str = "") -> Optional[Dict]:
    """The AI's hook, insights, takeaway and question, or None. `prompt_text`:
    another post's prompt with the same fields (default PROOF_PROMPT)."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[{}] GEMINI_API_KEY not set; the post has the study's own text only".format(WHO))
        return None
    examples = example_lines(st.get("example") or [])
    own = "\n".join([st["question"], st["answer"]] + st["method"] + st["results"] + examples + st["limits"])
    allowed = set(_NUM.findall(own))
    prompt = (prompt_text or PROOF_PROMPT).format(
        lang=config.AI_SOCIAL_LANG, icons=", ".join(ai._ICONS), question=st["question_en"],
        method="\n".join("- " + x for x in st["method"]), results="\n".join("- " + x for x in st["results"]),
        answer=st["answer"], limits="\n".join("- " + x for x in st["limits"]),
        examples="\n".join(examples) or "-")

    def line(s, what):
        s = ai._social_line(s)
        if s and not _numbers_ok(s, allowed):
            print("[{}] {} dropped (a number not in the study): {}".format(WHO, what, s[:90]))
            return ""
        return s if s and ai._lang_ok(s) else ""
    best = None
    for attempt in (1, 2):
        out, model = ai._ask(key, prompt)
        raw = out.get("social", out) if isinstance(out, dict) else None
        if not isinstance(raw, dict):
            print("[{}] AI attempt {}: no answer".format(WHO, attempt))
            continue
        hook = line(raw.get("hook"), "hook")
        if not hook:
            print("[{}] AI attempt {}: no usable hook".format(WHO, attempt))
            continue
        insights = []
        for i, x in enumerate(raw.get("insights") or [], 1):
            if isinstance(x, dict):
                t, b = line(x.get("title"), "insight {} title".format(i)), line(x.get("text"), "insight {}".format(i))
                if t and b:
                    insights.append((t, b))
        got = {"hook": hook,
               "hook_icon": ai._ICONS.get(str(raw.get("hook_icon") or "").strip().lower(), "\U0001f9ea"),
               "subhook": line(raw.get("subhook"), "subhook"), "insights": insights[:5],
               "takeaway": line(raw.get("takeaway"), "takeaway"),
               "question": line(raw.get("question"), "question"),
               "hashtags": raw.get("hashtags") or [], "hashtags_en": raw.get("hashtags_en") or [], "model": model}
        if best is None or len(got["insights"]) > len(best["insights"]):
            best = got
        if len(insights) >= 3:
            break
        print("[{}] AI attempt {}: only {} usable insights".format(WHO, attempt, len(insights)))
    return best


# --- post ----------------------------------------------------------------------
def date_line(day: date) -> str:
    """The series line under the hook; no date in it, so a repeat is a post
    with it made on the same Thai day."""
    return "{} {}".format(_ICON, config.PROOF_SERIES)


def proof_look() -> Dict:
    """The fixed parts of a proof post; jobs/ask_post.py passes its own."""
    return {"prompt": PROOF_PROMPT, "line": "{} {}".format(_ICON, config.PROOF_SERIES), "series": config.PROOF_SERIES,
            "tags": config.PROOF_TAGS, "topic": config.PROOF_THREADS_TOPIC, "method": _TH_METHOD,
            "results": _TH_RESULTS, "limits": _TH_LIMITS, "take": _TH_TAKE, "follow": _TH_FOLLOW, "more": _TH_MORE}


def _chunks(lines: List[str]) -> List[str]:
    """Lines joined into Threads posts of at most 500 characters (a long line is cut)."""
    out = []
    for s in lines:
        s = ai._cut(s, ai._THREADS_MAX)
        if out and ai._tlen(out[-1] + "\n" + s) <= ai._THREADS_MAX:
            out[-1] += "\n" + s
        else:
            out.append(s)
    return out


def build_post(day: date, st: Dict, look: Optional[Dict] = None) -> Dict:
    look = look or proof_look()
    got = ask_ai(st, look["prompt"]) or {}
    if got.get("hook"):
        hook, subhook = "{} {}".format(got["hook_icon"], got["hook"]), got.get("subhook") or ""
    else:
        hook, subhook = "\U0001f9ea " + st["question"], ""
    insights, takeaway, question = got.get("insights") or [], got.get("takeaway") or "", got.get("question") or ""
    line = look["line"]
    bullets = lambda xs: ["• " + x for x in xs]  # noqa: E731
    src = "{}: {}".format(ai._TH_SOURCES, st["source"])
    tags = ht.pick(look["tags"], got.get("hashtags"), got.get("hashtags_en"))

    deep = []
    for i, (t, b) in enumerate(insights):
        deep += ["{} {}".format(ai._NUM_EMOJI[i], t), b]
    fb = [hook] + ([subhook] if subhook else []) + [ai._SEP, line]
    if got.get("hook"):
        fb += [ai._SEP, _TH_Q, st["question"]]
    fb += [ai._SEP, look["method"]] + bullets(st["method"])
    fb += [ai._SEP, look["results"]] + bullets(st["results"])
    example = example_lines(st.get("example") or [])
    if example:
        fb += [ai._SEP, _TH_EXAMPLE] + example
    fb += [ai._SEP, _TH_ANSWER, st["answer"]]
    if deep:
        fb += [ai._SEP, _TH_DEEP] + deep
    fb += [ai._SEP, look["limits"]] + bullets(st["limits"])
    if takeaway:
        fb += [ai._SEP, look["take"], takeaway]
    if question:
        fb += [ai._SEP, "\U0001f4ac " + question]
    fb += [ai._SEP, look["follow"], "⚠️ " + op._TH_DISCLAIMER, src]
    if tags:
        fb += [ai._SEP, " ".join(tags)]

    # Threads: the hook and the short answer in the main post, the rest in the replies
    topic = ai.topic_tag(look["topic"])
    tail = ["", "\U0001f447 " + look["more"]] + ht.lead(got.get("hashtags"), topic, tags)
    head = [hook] + ([subhook] if subhook else []) + ["", line, ""]
    main = "\n".join(head + ["✅ " + st["answer"]] + tail)
    if ai._tlen(main) > ai._THREADS_MAX:
        main = ai._cut("\n".join(head + tail), ai._THREADS_MAX)
    blocks = _chunks([_TH_Q, st["question"], "", look["method"]] + bullets(st["method"]))
    blocks += _chunks([look["results"]] + bullets(st["results"]))
    if example:
        blocks += _chunks([_TH_EXAMPLE] + example)
    if deep:
        blocks += [ai._cut("{} {}\n{}".format(ai._NUM_EMOJI[i], t, b), ai._THREADS_MAX)
                   for i, (t, b) in enumerate(insights)]
    blocks += _chunks([look["limits"]] + bullets(st["limits"]))
    last = "\n".join(([look["take"], takeaway, ""] if takeaway else []) + (["\U0001f4ac " + question, ""] if question else [])
                     + [look["follow"], "⚠️ " + op._TH_DISCLAIMER, src])
    blocks.append(ai.tag_line(ai._cut(last, ai._THREADS_MAX), ([topic] if topic else []) + tags))
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks), "model": got.get("model")}


def show_card(day: date, st: Dict, series: str = ""):
    c = st["card"]
    image = post_card.study_card(series or config.PROOF_SERIES, ai.th_date(day), st["question"], c.get("big", ""),
                                 c.get("big_label", ""), c.get("tiles", []), c.get("pairs_title") or c["bars_title"],
                                 c.get("bars", []),
                                 "{}: {}".format(ai._TH_SOURCES, st["source"]), qa=c.get("qa", ()),
                                 pairs=c.get("pairs", ()), pair_heads=c.get("pair_heads", ("", "")),
                                 pairs_up=c.get("pairs_up", False), take=c.get("take", ""))
    print("[{}] image: {}".format(WHO, image or "none (text only)"))
    return image


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true", help="post even if today's post is already up")
    ap.add_argument("--date", help="the day (Thai date, YYYY-MM-DD); default: today")
    ap.add_argument("--study", choices=sorted(STUDIES), help="this study instead of the week's pick")
    ap.add_argument("--list", action="store_true", help="list the studies and this week's pick")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    day = date.fromisoformat(args.date) if args.date else datetime.now(op.TH_TZ).date()
    mk = Market(day)
    if args.list:
        print("studies: " + ", ".join(sorted(STUDIES)))
        print("evergreen rotation: " + ", ".join(EVERGREEN))
        for week, key, why in plan(day, mk)[-(RECENT_WEEKS + 1):]:
            print("{}: {} ({})".format(week, key, why))
        return 0
    line = date_line(day)
    todo, failed = [], False
    if not args.dry_run:
        todo, failed = fb_post.platforms(args.force, line, day)
        if not todo:
            print("[{}] nothing to post".format(WHO))
            return 1 if failed else 0

    key, why = (args.study, "--study") if args.study else pick(day, mk)
    print("[{}] {}: {} ({})".format(WHO, day, key, why))
    st = make_study(key, mk, fallback=not args.study)
    if st is None:
        print("[{}] no study could be made; nothing posted".format(WHO))
        return 1
    post = build_post(day, st)
    print("[{}] written by {}".format(WHO, post["model"] or "no AI"))
    image = show_card(day, st)
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    bad = fb_post.publish(todo, post["facebook"], post["threads"], post["model"], image=image)
    return 1 if bad or failed else 0


if __name__ == "__main__":
    sys.exit(main())
