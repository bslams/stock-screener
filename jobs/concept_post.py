"""Explain one investing concept (how a market mechanism works) with this week's real numbers, and post it to
the Facebook Page and to Threads.

Run by .github/workflows/concept_post.yml (an Upstash QStash schedule, Thursday 11:45 Thai time) or on demand.
    python -m jobs.concept_post --dry-run                    # the week's concept
    python -m jobs.concept_post --scores                     # every concept's score this week, and why
    python -m jobs.concept_post --concept fed --dry-run      # this concept
    python -m jobs.concept_post --dry-run --save-parts p.json   # ... and the pieces for its video

Which concept (jobs/concepts.json, about 40, never a single stock or fund): the one that matches the week best.
Each concept has triggers, and each trigger that fires adds points:
  - market (3): a move in data/markets.json over the week (the 10-year yield 20 bp, the baht 1.5%, the VIX
    above 25...);
  - event (2): this week's economic calendar (the Forex Factory feed of jobs/outlook_post.py: a Fed decision,
    CPI, the jobs report...) and the Bank of Thailand's meetings (jobs/th_calendar.json, 3 days back to 7 ahead);
  - season (2): earnings season (many S&P 500 companies reporting in the next days, data/screener.json), or
    the concept's months (tax-saving funds in November and December);
  - news (1): its keywords in the last 3 days' headlines of at least 3 publishers (jobs/topic_post.headlines).
Concepts posted in the last 12 weeks are skipped; the highest score wins (a tie: the one posted longest ago);
with nothing firing, the one posted longest ago (never posted first, in the file's order). The post says why
the concept is timely ("📌 ทำไมสัปดาห์นี้: ...", written by the code from the trigger).

The numbers: this week's values of the concept's markets (data/markets.json: the level, the week's and the
year's change), the P/E, P/BV and dividend yield of its indexes (data/markets_valuation.json) and, for some,
10 years of history (Yahoo Finance: the average, the low and the high). For the concepts with a "compare"
(jobs/concept_compare.py: earnings yield vs bonds, P/E and P/BV of two markets, dividends, a bond's price move,
the yield curve, a foreign return in baht, the VIX's range, fees) the code works out the comparison that is the
point of the example; the post shows only its steps, and the AI walks through them (the other numbers are its
background). Gemini explains the concept (what it
is, how it works, a worked example with these numbers, a common misreading, what it means for Thai investors)
in the tone of a professional research note; a line with a number that isn't in the data is dropped. No
advice, no single stocks or funds. Without Gemini nothing is posted.

Memory (Upstash Redis, concept_post:posted): the concepts posted, with the day. Without Redis nothing is
remembered: the 12-week rule can't apply, so a dry run works but the week's pick may repeat.

The series line "📘 <CONCEPT_SERIES>" (no date) is the post's first line; a post with it made on the same
Thai day is a repeat (--force posts a second one that day).
"""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

import pandas as pd
import requests

from . import ai_news as ai, config, fb_post, post_card, redis_store
from . import concept_compare as cc
from . import house_view_post as hv
from . import outlook_post as op
from . import proof_post as pp
from . import quote_source as qs

WHO = "concept_post"
POSTED_KEY = "concept_post:posted"
_KEEP = 200
_ICON = "\U0001f4d8"   # blue book: the series line
# Thai names of the markets of data/markets.json (the post's data lines)
_TH_NAME = {"us": "S&P 500", "ndx": "Nasdaq 100", "dji": "Dow Jones", "th": "ดัชนี SET", "jp": "Nikkei 225",
            "cn": "ดัชนีเซี่ยงไฮ้", "sz": "ดัชนีเซินเจิ้น", "hk": "Hang Seng", "eu": "Euro Stoxx 50",
            "us10y": "ผลตอบแทนพันธบัตรรัฐบาลสหรัฐฯ อายุ 10 ปี", "usdthb": "ค่าเงินบาท (USD/THB)",
            "dxy": "ดัชนีค่าเงินดอลลาร์ (DXY)", "vix": "ดัชนีความผันผวน VIX", "brent": "น้ำมันดิบ Brent",
            "gold": "ทองคำ (ดอลลาร์ต่อออนซ์)", "silver": "แร่เงิน (ดอลลาร์ต่อออนซ์)",
"copper": "ทองแดง (ดอลลาร์ต่อปอนด์)",
            "curve": "ส่วนต่างผลตอบแทนพันธบัตรสหรัฐฯ 10 ปี กับ 3 เดือน",
            "breadth": "สัดส่วนหุ้นใน S&P 500 ที่อยู่เหนือเส้นค่าเฉลี่ย 200 วัน", "btc": "Bitcoin"}
_TH_WEEK, _TH_YEAR, _TH_10Y = "รอบสัปดาห์", "รอบ 1 ปี", "ย้อนหลัง 10 ปี"
_TH_AVG, _TH_LOW, _TH_HIGH = "เฉลี่ย", "ต่ำสุด", "สูงสุด"
_TH_WHY = "\U0001f4cc ทำไมสัปดาห์นี้"                     # "why this week"
_TH_WHAT = "\U0001f50e คืออะไร"                           # "what it is"
_TH_HOW = "⚙️ ทำงานอย่างไร"                           # "how it works"
_TH_DATA = "\U0001f4ca ตัวอย่างจากตัวเลขล่าสุด"            # "an example with the latest numbers"
_TH_WORKED = "\U0001f4ca ตัวอย่างการคำนวณ"                  # "a worked example" (made-up numbers)
_TH_MISREAD = "\U0001f9d0 เข้าใจผิดบ่อย"                  # "a common misreading"
_TH_FOR_US = "\U0001f4a1 สำคัญอย่างไรกับนักลงทุนไทย"        # "why it matters for Thai investors"
_TH_FOLLOW = "ติดตามเพจไว้ ทุกสัปดาห์เราอธิบายกลไกการลงทุนหนึ่งเรื่องด้วยตัวเลขจริง"
_TH_MORE = "กลไกการทำงาน ตัวอย่างจากตัวเลขจริง และความหมายต่อนักลงทุนไทย อยู่ในเธรดด้านล่าง"
_TH_SRC = "ข้อมูลตลาด Yahoo Finance"                       # "market data: Yahoo Finance"
_TH_EARNINGS = "ฤดูประกาศงบ: บริษัทใน S&P 500 จำนวน {} แห่งประกาศงบใน {} วันข้างหน้า"
_TH_NEWS = "ข่าวเรื่อง \"{}\" จาก {} สำนักข่าวในช่วง 3 วัน"

CONCEPT_PROMPT = """You write a social media post for Thai investors who want to understand how markets work:
one investing concept explained, in the tone of a professional research note by the strategy team of a Thai
securities firm: precise, measured, with cause and effect made explicit. It teaches; it never advises.
It must be understood at first reading by an investor who has never met the concept: short sentences, one idea
per sentence, each technical term explained in plain words the first time, no chains of jargon. Everything in
the post serves one point: what the concept shows this week, with this week's numbers.
CONCEPT: {en} ({th})
WHAT TO EXPLAIN: {about}
WHY THIS WEEK: {why}
DATA (this week's real numbers, background):
{data}
{compare}Return JSON only:
{{"headline": "a Thai headline of at most 90 characters that states this week's finding (with its key number
               when there is a COMPARISON) and makes the reader want to understand the concept",
  "what": "2 short Thai sentences: what it is, defined precisely in plain words (with its formula, if it has one)",
  "how": ["{how}"],
  "example": "{example}",
  "misread": "1-2 Thai sentences: a common misreading or a limit of the concept",
  "for_us": "2-3 Thai sentences: why it matters to an investor in Thailand (the baht, Thai rates and markets,
             foreign investment funds); no buy or sell advice, no named stocks or funds, no market timing",
  "card": ["3 or 4 key takeaways for the image, each at most 55 characters of Thai; with a COMPARISON, the first
           one states it with its numbers"],
  "question": "one Thai question for discussion, answerable in a few words, about the reader's own understanding",
  "hashtags": ["1 or 2 Thai hashtags, no spaces"],
  "hashtags_en": ["1 or 2 English hashtags, no spaces"]}}
Numbers: use only numbers that appear in DATA, COMPARISON or WHY THIS WEEK, copied exactly (same rounding, same
sign), or round example numbers in "example" when DATA is empty; never compute a number of your own; no
forecasts, no targets. Never name a single company,
stock, fund or fund manager; index names (S&P 500, SET) and central banks are fine. No "buy", "sell", "should
invest". Thai style: formal written Thai of a professional research note, complete and well-linked sentences,
standard Thai financial terms, English terms in brackets the first time where Thai investors use them (P/E,
Fed, CPI); no slang, no filler ("นั่นเอง", "ก็คือ"), no hype, no exclamation marks, no emoji; don't address the
reader ("ท่าน", "คุณ") except in "question". No numbers written as words ("สองเท่า", "ครึ่งหนึ่ง", "หนึ่งปี", "สิบปี"):
digits always ("1 ปี", "10 ปี"). Check the
spelling and the choice of every Thai word: only real, standard Thai words.
"""
# with a comparison (jobs/concept_compare.py): the worked example walks through it; without: reads the DATA
_COMPARE_BLOCK = """COMPARISON (worked out from the DATA, step by step, in the post's own Thai: the heart of the post):
{}
The same in English, for its meaning only (never copy its English words into the Thai text):
{}
"""
_EXAMPLE_COMPARE = ("3-4 short Thai sentences walking the reader through COMPARISON step by step, in its order, "
                    "saying in plain words what each result means for the reader this week, up to its last step; "
                    "COMPARISON's numbers only, copied exactly")
_HOW_COMPARE = ("3 points, each 1 short Thai sentence: the mechanism behind COMPARISON, in cause and effect (why "
                "the two numbers are compared, what makes the result bigger or smaller, how prices or returns "
                "adjust), each about a different aspect")
_HOW_PLAIN = ("3 points, each 1 short Thai sentence: how it works, the mechanism and cause and effect, each about a "
              "different aspect")
_EXAMPLE_PLAIN = ("2-3 Thai sentences: read this week's DATA through the concept, a worked example using the DATA "
                  "numbers (only those); if DATA is empty, a simple worked example with round numbers (100 บาท, 1%)")


# --- the concepts ----------------------------------------------------------------------
def load() -> Tuple[List[Dict], Dict]:
    """(the concepts of jobs/concepts.json that have every field, the settings)."""
    raw = json.loads(config.CONCEPTS_JSON.read_text(encoding="utf-8"))
    out, seen = [], set()
    for c in raw.get("concepts") or []:
        missing = [k for k in ("id", "th", "en", "about") if not str(c.get(k) or "").strip()]
        if missing or c["id"] in seen:
            print("[{}] concept {!r} skipped: {}".format(WHO, c.get("id"), "missing " + ", ".join(missing)
                                                         if missing else "repeated id"))
            continue
        seen.add(c["id"])
        out.append(c)
    return out, raw.get("_settings") or {}


# --- what happened this week ---------------------------------------------------------------
def markets() -> Dict[str, Dict]:
    """data/markets.json's markets by key ({} when missing or older than 4 days)."""
    got = op._fresh(config.MARKETS_JSON)
    return {r.get("key"): r for r in (got or {}).get("markets") or []}


def calendar(day: date) -> List[Dict]:
    """This week's economic calendar (Forex Factory) and the Bank of Thailand's dates 3 days back to 7 ahead:
    [{"match": "<currency> <title>", "name" (Thai), "day"}]."""
    out = []
    for r in filter(None, map(op.ff_row, op.ff_fetch(WHO) or [])):
        if not r["holiday"] and r["impact"] in ("High", "Medium"):
            out.append({"match": "{} {}".format(r["country"], r["title"]), "name": op.short_name(r), "day": r["day"]})
    try:
        th = json.loads(config.TH_CALENDAR_JSON.read_text(encoding="utf-8")).get("events") or []
    except (OSError, ValueError) as exc:
        print("[{}] can't read {}: {}".format(WHO, config.TH_CALENDAR_JSON.name, exc))
        th = []
    for e in th:
        try:
            d = date.fromisoformat(str(e.get("date")))
        except ValueError:
            continue
        if e.get("kind") != "holiday" and day - timedelta(days=3) <= d <= day + timedelta(days=7):
            out.append({"match": "THB " + str(e.get("title") or ""), "name": str(e.get("title") or ""), "day": d})
    return out


def reporting(day: date, days: int) -> int:
    """How many S&P 500 companies report in the next `days` days (data/screener.json)."""
    try:
        rows = json.loads(config.SCREENER_JSON.read_text(encoding="utf-8")).get("all") or []
    except (OSError, ValueError) as exc:
        print("[{}] can't read {}: {}".format(WHO, config.SCREENER_JSON.name, exc))
        return 0
    end = (day + timedelta(days=days)).isoformat()
    return sum(1 for r in rows if day.isoformat() <= str((r.get("fundamentals") or {}).get("next_earnings") or "") <= end)


def headlines(hours: int) -> List[Dict]:
    """The last hours' headlines ({"title", "publisher"}); [] when the feeds fail."""
    try:
        from . import topic_post
        return [{"title": h["title"], "publisher": h["publisher"]} for h in topic_post.headlines(hours)]
    except Exception as exc:  # noqa: BLE001 - news is one signal of four: never fatal
        print("[{}] news headlines failed: {}".format(WHO, exc))
        return []


def week(day: date, settings: Dict) -> Dict:
    """Everything the triggers look at this week."""
    return {"day": day, "markets": markets(), "calendar": calendar(day),
            "reporting": reporting(day, int(settings.get("earnings_days") or 10)),
            "news": headlines(int(settings.get("news_hours") or 72))}


# --- scoring -------------------------------------------------------------------------------
def _fmt_change(row: Dict, field: str) -> str:
    v = row.get(field)
    if field == "wow_bp":
        return "{:+d} bp".format(int(v))
    if field == "wow_pct":
        return "{:+.1f}%".format(v)
    return "{:,.2f}".format(v).rstrip("0").rstrip(".")


def _market_hit(t: Dict, rows: Dict[str, Dict]) -> str:
    """The Thai reason when the market trigger fires, else ""."""
    row = rows.get(t.get("key")) or {}
    v = row.get(t.get("field"))
    if not isinstance(v, (int, float)):
        return ""
    if ("abs" in t and abs(v) >= t["abs"]) or ("min" in t and v >= t["min"]):
        name = _TH_NAME.get(t["key"], row.get("name") or t["key"])
        if t["field"] == "close":
            return "{} อยู่ที่ {}".format(name, _fmt_change(row, "close"))
        return "{} เปลี่ยนแปลง {} ในรอบสัปดาห์".format(name, _fmt_change(row, t["field"]))
    return ""


def _news_hit(keyword: str, news: List[Dict], least: int) -> int:
    """How many publishers have `keyword` in a headline (0 when fewer than `least`)."""
    rx = re.compile(r"(?<![A-Za-z]){}(?![A-Za-z])".format(re.escape(keyword)), re.I)
    pubs = {h["publisher"] for h in news if rx.search(h["title"])}
    return len(pubs) if len(pubs) >= least else 0


def score(c: Dict, w: Dict, settings: Dict) -> Tuple[int, List[str]]:
    """(the concept's points this week, the Thai reasons, strongest first)."""
    pts = {"market": 3, "event": 2, "season": 2, "news": 1}
    pts.update(settings.get("points") or {})
    t, total, why = c.get("triggers") or {}, 0, []
    hits = [r for r in (_market_hit(x, w["markets"]) for x in t.get("market") or []) if r]
    if hits:
        total += pts["market"]
        why += hits[:1]
    events = [e for e in w["calendar"] if any(re.search(rx, e["match"]) for rx in t.get("events") or [])]
    if events:
        total += pts["event"]
        e = events[0]
        why.append("{} ({})".format(e["name"], ai.th_date(e["day"])))
    if t.get("earnings") and w["reporting"] >= int(settings.get("earnings_companies") or 40):
        total += pts["season"]
        why.append(_TH_EARNINGS.format(w["reporting"], int(settings.get("earnings_days") or 10)))
    elif w["day"].month in (t.get("months") or []):
        total += pts["season"]
        why.append(t.get("season_th") or "")
    least = int(settings.get("news_publishers") or 3)
    news = sorted(((k, _news_hit(k, w["news"], least)) for k in t.get("news") or []), key=lambda x: -x[1])
    if news and news[0][1]:
        total += pts["news"]
        why.append(_TH_NEWS.format(news[0][0], news[0][1]))
    return total, [x for x in why if x]


def posted() -> Optional[List[Dict]]:
    """The concepts posted before (oldest first), or None without the memory."""
    if not redis_store.is_configured():
        print("[{}] Upstash Redis not set: no memory of the concepts posted".format(WHO))
        return None
    try:
        got = redis_store.get_json(POSTED_KEY)
    except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
        print("[{}] Redis: {}; no memory of the concepts posted".format(WHO, exc))
        return None
    return got if isinstance(got, list) else []


def remember(c: Dict, day: date, why: List[str]) -> None:
    if not redis_store.is_configured():
        return
    try:
        got = redis_store.get_json(POSTED_KEY)
        got = got if isinstance(got, list) else []
        got.append({"id": c["id"], "day": day.isoformat(), "why": why[:2]})
        redis_store.set_json(POSTED_KEY, got[-_KEEP:])
        print("[{}] remembered as posted: {}".format(WHO, c["id"]))
    except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
        print("[{}] Redis: {}; this concept isn't remembered as posted".format(WHO, exc))


def ranked(concepts: List[Dict], w: Dict, done: List[Dict], settings: Dict) -> List[Dict]:
    """Every concept with its score, reasons and when it was last posted, in the order to pick:
    [{"c", "score", "why", "last", "rest" (posted within the cooldown)}]."""
    last = {}
    for e in done:
        last[e.get("id")] = max(last.get(e.get("id"), ""), e.get("day") or "")
    cool = int(settings.get("cooldown_days") or 84)
    rows = []
    for i, c in enumerate(concepts):
        pts, why = score(c, w, settings)
        when = last.get(c["id"], "")
        rest = bool(when) and (w["day"] - date.fromisoformat(when)).days < cool
        rows.append({"c": c, "score": pts, "why": why, "last": when, "rest": rest, "order": i})
    return sorted(rows, key=lambda r: (r["rest"], -r["score"], r["last"], r["order"]))


# --- the numbers --------------------------------------------------------------------------
def _num(v: float, unit: str = "") -> str:
    s = "{:,.2f}".format(v).rstrip("0").rstrip(".") if abs(v) < 1000 else "{:,.0f}".format(v)
    return s + unit


def _unit(row: Dict) -> str:
    return "%" if row.get("currency") == "%" else ""


def data_lines(c: Dict, rows: Dict[str, Dict], day: date) -> Tuple[List[str], List[str]]:
    """(the Thai lines the post shows, the English lines the AI gets): the concept's markets this week, the
    valuation of its indexes, the 10-year history of some."""
    th, en = [], []
    for k in c.get("data") or []:
        r = rows.get(k)
        if not r or not isinstance(r.get("close"), (int, float)):
            continue
        name, u = _TH_NAME.get(k, r.get("name") or k), _unit(r)
        bp = r.get("change_unit") == "bp"
        wk = "{:+d} bp".format(int(r["wow_bp"])) if bp and r.get("wow_bp") is not None else (
            "{:+.1f}%".format(r["wow_pct"]) if r.get("wow_pct") is not None else "")
        yr = "{:+d} bp".format(int(r["yoy_bp"])) if bp and r.get("yoy_bp") is not None else (
            "{:+.1f}%".format(r["yoy_pct"]) if r.get("yoy_pct") is not None else "")
        th.append("{}: {}{}".format(name, _num(r["close"], u), " ({})".format(", ".join(
            x for x in ("{} {}".format(_TH_WEEK, wk) if wk else "", "{} {}".format(_TH_YEAR, yr) if yr else "") if x))
            if wk or yr else ""))
        en.append("{} ({}): {} on {}; change this week {}; over 1 year {}".format(
            r.get("name") or k, name, _num(r["close"], u), r.get("date"), wk or "-", yr or "-"))
    vals = _valuations()
    for k in c.get("valuation") or []:
        v = (vals.get(k) or [{}])[-1]
        if v.get("pe"):
            name = _TH_NAME.get(k, k)
            th.append("{}: P/E {} เท่า, P/BV {} เท่า, อัตราเงินปันผล {}%".format(
                name, _num(v["pe"]), _num(v.get("pb") or 0), _num(v.get("div_yield") or 0)))
            en.append("{} valuation on {}: P/E {}, P/BV {}, dividend yield {}%".format(
                name, v.get("date"), _num(v["pe"]), _num(v.get("pb") or 0), _num(v.get("div_yield") or 0)))
    for k in c.get("history") or []:
        r = rows.get(k)
        if not r or not r.get("symbol"):
            continue
        try:
            s = pp.closes(r["symbol"], day)
        except (requests.RequestException, RuntimeError, ValueError, KeyError) as exc:
            print("[{}] {} history: {}".format(WHO, k, exc))
            continue
        s = s[s.index >= s.index[-1] - pd.DateOffset(years=10)]
        u, name = _unit(r), _TH_NAME.get(k, r.get("name") or k)
        lo, hi = s.idxmin(), s.idxmax()
        th.append("{} {}: {} {}, {} {} (ปี {}), {} {} (ปี {})".format(
            name, _TH_10Y, _TH_AVG, _num(s.mean(), u), _TH_LOW, _num(s.min(), u), lo.year, _TH_HIGH,
            _num(s.max(), u), hi.year))
        en.append("{} over the last 10 years: average {}, low {} ({}), high {} ({})".format(
            r.get("name") or k, _num(s.mean(), u), _num(s.min(), u), lo.date(), _num(s.max(), u), hi.date()))
    return th, en


def _valuations() -> Dict:
    try:
        return json.loads((config.DATA_DIR / "markets_valuation.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# --- the AI ----------------------------------------------------------------------------------
def _line(s, allowed: set, what: str) -> str:
    s = qs.mend_thai(ai._social_line(s), what)
    if not s or not ai._lang_ok(s):
        return ""
    if not pp._numbers_ok(hv._NAMED.sub(" ", s), allowed):
        print("[{}] {} dropped (a number not in the data): {}".format(WHO, what, s[:90]))
        return ""
    return s


def ask_ai(c: Dict, why: List[str], th: List[str], en: List[str], cmp: Optional[Dict] = None) -> Optional[Dict]:
    """The AI's explanation, every line checked, or None (no key / no usable answer in 2 attempts). `cmp`: the
    comparison (jobs/concept_compare.py), which the worked example must walk through: given in Thai (the post's
    own wording, so the AI doesn't copy English phrases into Thai text), with the English as a reference."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[{}] GEMINI_API_KEY not set".format(WHO))
        return None
    cmp_th, cmp_en = (cmp or {}).get("th") or [], (cmp or {}).get("en") or []
    why_text = "; ".join(why) or "(a concept of the regular rotation)"
    allowed = hv._numbers(" ".join(th + en + cmp_th + cmp_en + why))
    block = _COMPARE_BLOCK.format("\n".join("- " + x for x in cmp_th),
                                  "\n".join("- " + x for x in cmp_en)) if cmp_th else ""
    prompt = CONCEPT_PROMPT.format(en=c["en"], th=c["th"], about=c["about"], why=why_text,
                                   data="\n".join("- " + x for x in en) or "(none)", compare=block,
                                   example=_EXAMPLE_COMPARE if cmp_th else _EXAMPLE_PLAIN,
                                   how=_HOW_COMPARE if cmp_th else _HOW_PLAIN)
    # with no data, the worked example may use round numbers of its own; the comparison may be told per 100
    loose = allowed | ({"100", "1000", "10", "1", "5", "50", "20", "2", "3"} if not (en or cmp_th) else set()) | (
        {"100"} if cmp_th else set())
    best = None
    for attempt in (1, 2):
        out, model = ai._ask(key, prompt)
        if not isinstance(out, dict):
            print("[{}] AI attempt {}: no answer".format(WHO, attempt))
            continue
        how = [x for x in (_line(p, allowed, "how {}".format(i)) for i, p in enumerate(out.get("how") or [], 1)
                           if isinstance(p, str)) if x]
        got = {"headline": _line(out.get("headline"), allowed, "headline"),
               "what": _line(out.get("what"), allowed, "what"), "how": how[:4],
               "example": _line(out.get("example"), loose, "example"),
               "misread": _line(out.get("misread"), allowed, "misread"),
               "for_us": _line(out.get("for_us"), allowed, "for Thai investors"),
               "card": [x for x in (_line(p, allowed, "card") for p in out.get("card") or [] if isinstance(p, str))
                        if x][:4],
               "question": _line(out.get("question"), allowed, "question"),
               "hashtags": out.get("hashtags") or [], "hashtags_en": out.get("hashtags_en") or [], "model": model}
        if not (got["headline"] and got["what"] and len(how) >= 2):
            print("[{}] AI attempt {}: no usable headline, definition or mechanism".format(WHO, attempt))
            continue
        if best is None or len(how) > len(best["how"]):
            best = got
        if len(how) >= 3:
            break
    return best


# --- post ------------------------------------------------------------------------------------
def series_line() -> str:
    return "{} {}".format(_ICON, config.CONCEPT_SERIES)


def build_post(c: Dict, why: List[str], th: List[str], got: Dict, day: date, live: Optional[bool] = None) -> Dict:
    """`live`: the numbers are this week's market data (the source line); default: any data lines."""
    live = bool(th) if live is None else live
    line, bullets = series_line(), lambda xs: ["• " + x for x in xs]  # noqa: E731
    name = "\U0001f4da {} ({})".format(c["th"], c["en"])
    head = [got["headline"], name] + (["{}: {}".format(_TH_WHY, why[0])] if why else [])
    parts = [[_TH_WHAT, got["what"]], [_TH_HOW] + bullets(got["how"])]
    if th or got.get("example"):
        parts.append([_TH_DATA if live else _TH_WORKED] + bullets(th) + ([got["example"]] if got.get("example") else []))
    if got.get("misread"):
        parts.append([_TH_MISREAD, got["misread"]])
    if got.get("for_us"):
        parts.append([_TH_FOR_US, got["for_us"]])
    src = "{}: {} ({})".format(ai._TH_SOURCES, _TH_SRC, ai.th_date(day))
    end = [_TH_FOLLOW, "⚠️ " + op._TH_DISCLAIMER] + ([src] if live else [])
    tags = []
    op._tags(str(config.CONCEPT_TAGS).split(), 6, tags)
    op._tags(got.get("hashtags"), 1, tags)
    op._tags(got.get("hashtags_en"), 1, tags)

    fb = [line, ai._SEP] + head
    for p in parts:
        fb += [ai._SEP] + p
    if got.get("question"):
        fb += [ai._SEP, "\U0001f4ac " + got["question"]]
    fb += [ai._SEP] + end
    if tags:
        fb += [ai._SEP, " ".join(tags)]

    topic = ai.topic_tag(config.CONCEPT_THREADS_TOPIC)
    main = ai._cut("\n".join([line, ""] + head + ["", "\U0001f447 " + _TH_MORE] + ([topic] if topic else tags[:1])),
                   ai._THREADS_MAX)
    blocks = hv._fill([x for p in parts for x in p])
    last = "\n".join((["\U0001f4ac " + got["question"], ""] if got.get("question") else []) + end)
    blocks.append(ai.tag_line(ai._cut(last, ai._THREADS_MAX), ([topic] if topic else []) + tags))
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks), "model": got.get("model")}


def show_card(day: date, c: Dict, got: Dict):
    """The card: the headline and the key takeaways (numbered); the concept's name at the foot."""
    points = got.get("card") or [ai._cut(x, 60) for x in got["how"][:4]]
    image = post_card.news_card(config.CONCEPT_SERIES, ai.th_date(day), got["headline"], points, c["th"])
    print("[{}] image: {}".format(WHO, image or "none (text only)"))
    return image


def save_parts(path: str, day: date, c: Dict, why: List[str], th: List[str], got: Dict,
               cmp: Optional[Dict] = None) -> None:
    """The post's pieces for its video (jobs/concept_video.py)."""
    parts = {"day": day.isoformat(), "model": got.get("model"),
             "concept": {k: c[k] for k in ("id", "th", "en")}, "why": why[:1], "data": th, "compare": cmp,
             **{k: got.get(k) or ("" if k not in ("how", "card", "hashtags", "hashtags_en") else [])
                for k in ("headline", "what", "how", "example", "misread", "for_us", "card", "hashtags",
                          "hashtags_en")}}
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(parts, fh, ensure_ascii=False)
    except OSError as exc:
        print("[{}] can't save the pieces for the video: {}".format(WHO, exc))


def show_scores(rows: List[Dict], w: Dict) -> None:
    print("Week of {}: {} calendar events, {} companies reporting soon, {} headlines\n".format(
        w["day"], len(w["calendar"]), w["reporting"], len(w["news"])))
    for r in rows:
        print("{:>2} {:<20} {:<12} {}{}".format(r["score"], r["c"]["id"], r["last"] or "never",
                                               "(resting) " if r["rest"] else "", " | ".join(r["why"])))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--concept", help="post this concept (an id of concepts.json); empty: the week's pick")
    ap.add_argument("--dry-run", action="store_true", help="only print the post (and make the card)")
    ap.add_argument("--force", action="store_true", help="post even if this series is up today")
    ap.add_argument("--date", help="the day (Thai date, YYYY-MM-DD); default: today")
    ap.add_argument("--scores", action="store_true", help="show every concept's score this week, and why")
    ap.add_argument("--save-parts", metavar="FILE", help="also save the post's pieces for its video")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    day = date.fromisoformat(args.date) if args.date else datetime.now(op.TH_TZ).date()
    concepts, settings = load()
    todo, failed = [], False
    if not (args.dry_run or args.scores):
        todo, failed = fb_post.platforms(args.force, series_line(), day)
        if not todo:
            print("[{}] nothing to post".format(WHO))
            return 1 if failed else 0
    done = posted()
    w = week(day, settings)
    rows = ranked(concepts, w, done or [], settings)
    if args.scores:
        show_scores(rows, w)
        return 0
    if args.concept:
        rows = [r for r in rows if r["c"]["id"] == args.concept]
        if not rows:
            print("[{}] no concept {!r} in {}".format(WHO, args.concept, config.CONCEPTS_JSON.name))
            return 1
    r = rows[0]
    c, why = r["c"], r["why"]
    print("[{}] concept: {} (score {}{}){}".format(WHO, c["id"], r["score"], ", resting" if r["rest"] else "",
                                                  ": " + " | ".join(why) if why else ": the rotation"))
    th, en = data_lines(c, w["markets"], day)
    cmp = cc.compare(c.get("compare"), w["markets"], _valuations(), lambda k: _TH_NAME.get(k, k))
    if cmp:   # the post shows the comparison only (the point); the other numbers are the AI's background
        th = cmp["th"]
    got = ask_ai(c, why, th, en, cmp)
    if not got:
        print("[{}] the AI gave no usable explanation; nothing posted".format(WHO))
        return 1
    post = build_post(c, why, th, got, day, live=bool(th) and (not cmp or cmp["live"]))
    print("[{}] written by {}".format(WHO, post["model"]))
    if args.save_parts:
        save_parts(args.save_parts, day, c, why, th, got, cmp)
    image = show_card(day, c, got)
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    up = []
    bad = fb_post.publish(todo, post["facebook"], post["threads"], post["model"], image=image, done=up)
    if up:
        remember(c, day, why)
    return 1 if bad or failed else 0


if __name__ == "__main__":
    sys.exit(main())
