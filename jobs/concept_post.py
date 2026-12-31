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
background).

The relations (worked out by the code from Yahoo Finance's daily history, shown in "🔗 ความสัมพันธ์และนัยสำคัญ
ของตัวเลข"): where each of the concept's markets stands in its 10-year range (the share of the sessions that
closed below today's level; near the top or bottom flagged), and for up to 3 pairs of its markets how closely
they moved together week by week over the last 52 weeks (the correlation, the weeks they moved the same way)
and whether this week's moves were in line with that. The SET has no daily history on Yahoo: its chart
stand-in (a SET50 ETF) gives its weekly moves, never its place in the range.

Gemini explains the concept in the tone of a professional research note, with the depth of one: what it is,
how it works (4 steps of cause and effect), the analyst's reading of the numbers and the relations (how
significant, in line with or against the usual relation, possible explanations), a common misreading, what it
means for Thai investors, and the points to watch ("🧭 ประเด็นที่ควรติดตาม"). It also writes a condensed
version of each part for the 60-second video. A line with a number that isn't in the data is dropped. No
advice, no single stocks or funds. Without Gemini nothing is posted.

Memory (Upstash Redis, concept_post:posted): the concepts posted, with the day. Without Redis nothing is
remembered: the 12-week rule can't apply, so a dry run works but the week's pick may repeat.

A concept about rules, not markets (concepts.json "rules": the tax-saving funds), shows no market numbers. The
post, its card and both videos show every condition of the table word for word, written by the code; the AI only
explains around them. After the table's "valid_until" the concept isn't posted until someone checks the rules
again: tax rules change by the year, and an old limit must never go out as today's.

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
from . import hashtags as ht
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
# shorter names for the relation lines (two names in one line)
_TH_SHORT = {"us10y": "บอนด์ยีลด์สหรัฐฯ 10 ปี", "usdthb": "USD/THB", "dxy": "ดัชนีดอลลาร์ (DXY)",
             "vix": "VIX", "brent": "น้ำมัน Brent", "gold": "ทองคำ", "silver": "แร่เงิน", "copper": "ทองแดง",
             "th": "SET", "cn": "เซี่ยงไฮ้", "sz": "เซินเจิ้น", "btc": "Bitcoin"}
_NO_HISTORY = ("curve", "breadth")   # not one Yahoo symbol: no daily history
_TH_WEEK, _TH_YEAR, _TH_10Y = "รอบสัปดาห์", "รอบ 1 ปี", "ย้อนหลัง 10 ปี"
_TH_AVG, _TH_LOW, _TH_HIGH = "เฉลี่ย", "ต่ำสุด", "สูงสุด"
_TH_WHY = "\U0001f4cc ทำไมสัปดาห์นี้"                     # "why this week"
_TH_WHAT = "\U0001f50e นิยามและสาระสำคัญ"                 # "definition and essentials"
_TH_HOW = "⚙️ กลไกการทำงาน"                           # "how it works"
_TH_DATA = "\U0001f4ca ข้อมูลตลาดล่าสุด"                    # "the latest market data"
_TH_WORKED = "\U0001f4ca ตัวอย่างการคำนวณ"                  # "a worked example" (made-up numbers)
_TH_READ = "\U0001f517 ความสัมพันธ์และนัยสำคัญของตัวเลข"      # "how the numbers relate and what they signify"
_TH_MISREAD = "\U0001f9d0 ความเข้าใจคลาดเคลื่อนและข้อจำกัด"  # "common misreadings and limits"
_TH_FOR_US = "\U0001f4a1 นัยต่อนักลงทุนไทย"                  # "what it means for Thai investors"
_TH_WATCH = "\U0001f9ed ประเด็นที่ควรติดตาม"                 # "points to watch"
# the relation lines (worked out by the code from Yahoo Finance history)
_TH_POS = "ระดับล่าสุดสูงกว่ากี่ % ของวันทำการในรอบ 10 ปี: {}"
_TH_POS_HIGH, _TH_POS_LOW = " (ใกล้ขอบบนของช่วง)", " (ใกล้ขอบล่างของช่วง)"
_TH_PAIR = "{} กับ {}: {} (ขยับไปทางเดียวกัน {} จาก {} สัปดาห์ล่าสุด, ค่าสหสัมพันธ์ {:+.2f})"
_TH_THIS_WEEK = "สัปดาห์นี้{}ความสัมพันธ์ปกติ: {} และ {}"
_TH_ALONG, _TH_AGAINST = "เป็นไปตาม", "ผิดไปจาก"
_TH_UP, _TH_DOWN = "ขึ้น", "ลง"
_TH_BAHT_WEAK, _TH_BAHT_STRONG = " (เงินบาทอ่อนค่า)", " (เงินบาทแข็งค่า)"
_REL_WEEKS = 52
_TH_FOLLOW = "ติดตามเพจไว้ ทุกสัปดาห์เราอธิบายกลไกการลงทุนหนึ่งเรื่องด้วยตัวเลขจริง"
_TH_MORE = "กลไกการทำงาน ข้อมูลตลาดล่าสุด และนัยต่อนักลงทุนไทย อยู่ในเธรดด้านล่าง"
_TH_SRC = "ข้อมูลตลาด Yahoo Finance"                       # "market data: Yahoo Finance"
# a concept about rules (concepts.json "rules")
_TH_RULE = "\U0001f4cb"                                    # clipboard: a fund's conditions
_TH_MORE_RULES = "เงื่อนไขครบทุกข้อของแต่ละกองทุน อยู่ในเธรดด้านล่าง"   # "every condition of each fund, in the thread below"
_TH_WORKED_RULES = "\U0001f4ca ตัวอย่างให้เห็นภาพ"            # "an example to picture it"
_TH_EARNINGS = "ฤดูประกาศงบ: บริษัทใน S&P 500 จำนวน {} แห่งประกาศงบใน {} วันข้างหน้า"
_TH_NEWS = "ข่าวเรื่อง \"{}\" จาก {} สำนักข่าวในช่วง 3 วัน"

CONCEPT_PROMPT = """You write a social media post for Thai investors who want to understand how markets work:
one investing concept explained, in the tone of a professional research note by the strategy team of a Thai
securities firm: precise, measured, with cause and effect made explicit. It teaches; it never advises.
It must be understood at first reading by an investor who has never met the concept: clear sentences, one idea
per sentence, each technical term explained in plain words the first time, no chains of jargon. It must also
have the depth of a research note: the full chain of cause and effect, an analyst's reading of what this week's
numbers mean (not only what they are), how they relate to each other, how significant they are, and the points
of concern. Everything in the post serves one point: what the concept shows this week, with this week's numbers.
CONCEPT: {en} ({th})
WHAT TO EXPLAIN: {about}
WHY THIS WEEK: {why}
DATA (this week's real numbers, background):
{data}
{relations}{compare}{rules}Return JSON only:
{{"headline": "a Thai headline of at most 90 characters that states this week's finding (with its key number
               when there is a COMPARISON) and makes the reader want to understand the concept",
  "what": "3-4 Thai sentences: what it is, defined precisely in plain words (with its formula, if it has one),
           who sets or measures it and how, and what it tells an investor",
  "how": ["{how}"],
  "example": "{example}",
  "misread": "2-3 Thai sentences: a common misreading or a limit of the concept, and why it misleads",
  "for_us": "3-4 Thai sentences: why it matters to an investor in Thailand (the baht, Thai rates and markets,
             foreign investment funds), through which channel and with what effect; a number only where it shows
             that channel at work (never a level restated for its own sake); no buy or sell advice, no named
             stocks or funds, no market timing",
  "watch": ["2 or 3 points, each 1-2 Thai sentences: a concern this week's numbers raise and why it matters: a
            level near its 10-year high or low, a relation that broke this week, an upcoming event of WHY THIS
            WEEK, a risk to the usual mechanism; what an investor should keep an eye on, without forecasts or
            advice"],
  "short": {{"what": "1-2 short Thai sentences: 'what' condensed, for a 60-second video",
             "how": ["3 points, each 1 short Thai sentence: 'how' condensed"],
             "example": "2 short Thai sentences: the main finding of 'example', with its key numbers",
             "for_us": "1-2 short Thai sentences: 'for_us' condensed"}},
  "card": ["3 or 4 key takeaways for the image, each at most 55 characters of Thai; with a COMPARISON, the first
           one states it with its numbers"],
  "question": "one Thai question for discussion, answerable in a few words, about the reader's own understanding
               of the mechanism (how or why), never a fact to look up (a date, a level)",
  "hashtags": ["2 or 3 hashtags in Thai that people search or follow for this post's subject: the name of the person, central bank, asset, index, market or event in it (e.g. #ธนาคารกลางสหรัฐ #อัตราดอกเบี้ย #ทองคำ #วอร์เรนบัฟเฟตต์ #หุ้นอเมริกา), never a made-up phrase; no spaces"],
  "hashtags_en": ["1 or 2 English hashtags of the same subject, the names people search (e.g. #Fed #Gold #WarrenBuffett #SP500); no spaces"]}}
Numbers: use only numbers that appear in DATA, COMPARISON, WHY THIS WEEK or WHAT TO EXPLAIN, copied exactly (same
rounding, same sign), or round example numbers in "example" when DATA is empty; never compute a number of your own; no
forecasts, no targets. Never write a date as YYYY-MM-DD (the DATA's dates only show how fresh it is). Read
directions correctly: a higher USD/THB means a weaker baht; a higher yield means a lower bond price; a place in
the 10-year range under 100% is near the top, never "the highest" ("สูงสุดในรอบ 10 ปี"). The numbers
show moves, not their causes: never say that one number made another move this week; relations are tendencies
("มักจะ", "สอดคล้องกับ", "สวนทางกับ"), and a correlation is not proof of cause. Never name a single company,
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
_RELATIONS_BLOCK = """RELATIONS (worked out by the code from Yahoo Finance history: where each market stands in
its 10-year range, and how closely two markets moved together week by week over the last year; tendencies only):
{}
"""
# a concept about rules: the code shows every condition itself; the AI explains around them
_RULES_BLOCK = """RULES (checked by hand, in force now; the post lists every one of them itself, word for word, right
after "what", so never list them all again):
{}
This concept is about RULES, not about markets. This changes the fields below:
- never mention a market, an index (SET, S&P 500), its level, the baht, interest rates or "this week's numbers";
- "headline": says that the post gives every condition of the funds, with the most a year allows;
- "what": what these funds are for, how the deduction works in general, who sets the rules;
- "how": why the rules are made this way and how they work together (the shared limit of the retirement group and
  the separate one, the holding counted from the first purchase or from each purchase, what returning the tax means);
- "example": walks through the made-up example of RULES and its result, step by step;
- "misread": a common misunderstanding of these conditions;
- "for_us": what a taxpayer has to check by themselves (income, the room left under the limits, age, how long the
  money can stay), without advice;
- "watch": the points to be careful about in the conditions (dates, continuity, rules that may change);
- "card" and "question" are about the conditions too.
Never contradict RULES, never add a condition that isn't in them, and keep each fund's own exceptions (RMF held 5 years
but sold before the age of 55 keeps its gain tax-free: never say that every early sale has its gain taxed). Numbers: only those of RULES, copied exactly.
"""
_SIGNIFY = ("Then interpret, as an analyst, what the numbers signify (don't recite every number: pick the 2 or 3 "
            "that carry the story): how significant a level is (its place in the 10-year range of RELATIONS); "
            "whether the markets moved this week in line with or against their usual relation and what that may "
            "signal; where a usual relation broke, the possible explanations, as possibilities only. A weak "
            "relation (correlation between -0.2 and +0.2) means the two don't move reliably together: never call "
            "it in line or against")
_EXAMPLE_COMPARE = ("4-6 Thai sentences: walk the reader through COMPARISON step by step, in its order, saying in "
                    "plain words what each result means for the reader this week, up to its last step. " + _SIGNIFY
                    + " (only when RELATIONS is given). Numbers of COMPARISON and RELATIONS only, copied exactly")
_HOW_COMPARE = ("4 points, each 1-2 Thai sentences: the mechanism behind COMPARISON as a chain of cause and effect "
                "(why the two numbers are compared, what makes the result bigger or smaller, how prices or returns "
                "adjust, what breaks the link), each about a different aspect, each saying why")
_HOW_PLAIN = ("4 points, each 1-2 Thai sentences: how it works as a chain of cause and effect, step by step (what "
              "moves first, how it passes on to the next market, how long it takes, what can weaken the link), "
              "each about a different aspect, each saying why")
_EXAMPLE_PLAIN = ("4-6 Thai sentences, the analyst's reading of this week's DATA through the concept: what each "
                  "number's level and move says, and how they connect through the mechanism of 'how'. " + _SIGNIFY
                  + " (only when RELATIONS is given). DATA and RELATIONS numbers only; if DATA is empty, a simple "
                  "worked example with round numbers (100 บาท, 1%)")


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


def expired(c: Dict, day: date) -> bool:
    """The concept has a table of rules that nobody has checked for this day (past its "valid_until")."""
    r = c.get("rules")
    return bool(r) and day > date.fromisoformat(r["valid_until"])


def rule_sections(rules: Dict) -> List[Dict]:
    """The tables of a rules concept: each fund's, then the one for all of them together."""
    return (rules.get("items") or []) + ([rules["total"]] if rules.get("total") else [])


def rule_lines(section: Dict) -> List[str]:
    """A table's conditions, one line each: "การถือครอง: ครบ 5 ปี ..."."""
    return ["{}: {}".format(a, b) for a, b in section["rows"]]


def rule_head(section: Dict) -> str:
    """"RMF กองทุนรวมเพื่อการเลี้ยงชีพ (ซื้อในปี 2569 ใช้ลดหย่อนได้)"."""
    return "{} {}{}".format(section["name"], section["full"],
                            " ({})".format(section["status"]) if section.get("status") else "")


def rules_text(rules: Dict) -> str:
    """Every condition, as the AI reads them."""
    return "\n".join("\n".join([rule_head(s)] + ["- " + x for x in rule_lines(s)]) for s in rule_sections(rules))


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
        r, s = rows.get(k), _closes(k, rows, day)
        if not r or s is None:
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


_CLOSES: Dict[str, Optional[pd.Series]] = {}
_PROXY: Dict[str, Optional[pd.Series]] = {}


def _yahoo(k: str, sym: str, day: date) -> Optional[pd.Series]:
    try:
        return pp.closes(sym, day)
    except (requests.RequestException, RuntimeError, ValueError, KeyError) as exc:
        print("[{}] {} history ({}): {}".format(WHO, k, sym, exc))
        return None


def _closes(k: str, rows: Dict[str, Dict], day: date) -> Optional[pd.Series]:
    """A market's daily closes (Yahoo Finance, fetched once a run), or None (no symbol, or Yahoo fails)."""
    if k not in _CLOSES:
        sym = (rows.get(k) or {}).get("symbol")
        _CLOSES[k] = _yahoo(k, sym, day) if sym and k not in _NO_HISTORY else None
    return _CLOSES[k]


def _moves(k: str, rows: Dict[str, Dict], day: date) -> Optional[pd.Series]:
    """The closes to measure week-by-week moves with: the market's own, or its chart stand-in (data/markets.json
    "chart_symbol": the SET's is a SET50 ETF, as Yahoo has no daily SET history). A stand-in moves with the
    market week by week, but its level isn't the market's: never used for the place in the 10-year range."""
    s = _closes(k, rows, day)
    if s is not None:
        return s
    if k not in _PROXY:
        sym = (rows.get(k) or {}).get("chart_symbol")
        _PROXY[k] = _yahoo(k, sym, day) if sym else None
    return _PROXY[k]


def _weekly(k: str, rows: Dict[str, Dict], day: date) -> Optional[pd.Series]:
    """The week-on-week changes of the complete weeks (Friday to Friday): in points for a yield, else in %."""
    s = _moves(k, rows, day)
    if s is None:
        return None
    w = s.resample("W-FRI").last()
    w = w[w.index <= s.index[-1]]   # the week still going left out
    return w.diff() if rows[k].get("change_unit") == "bp" else w.pct_change()


def _tie_th(r: float) -> str:
    """A correlation in Thai words."""
    if abs(r) < 0.2:
        return "แทบไม่สัมพันธ์กัน"
    way = "ไปทางเดียวกัน" if r > 0 else "สวนทางกัน"
    return "มักเคลื่อนไหว{}อย่างชัดเจน".format(way) if abs(r) >= 0.5 else "มีแนวโน้ม{}แต่ไม่สม่ำเสมอ".format(way)


def _move_th(k: str, row: Dict) -> str:
    """This week's move in Thai words ("" when flat or unknown): "USD/THB ปรับลง (เงินบาทแข็งค่า)"."""
    v = row.get("wow_bp") if row.get("change_unit") == "bp" else row.get("wow_pct")
    if not isinstance(v, (int, float)) or not v:
        return ""
    baht = (_TH_BAHT_WEAK if v > 0 else _TH_BAHT_STRONG) if k == "usdthb" else ""
    return "{} {}{}".format(_TH_SHORT.get(k, _TH_NAME.get(k, k)), _TH_UP if v > 0 else _TH_DOWN, baht)


def relations(c: Dict, rows: Dict[str, Dict], day: date) -> Tuple[List[str], List[str]]:
    """(Thai lines, English lines): where each of the concept's markets stands in its 10-year range (the share
    of the sessions it closed below today's level), and, for up to 3 pairs, how closely they moved together
    week by week over the last 52 weeks and whether this week's moves were in line with that."""
    keys = [k for k in c.get("data") or [] if rows.get(k) and _moves(k, rows, day) is not None]
    th, en, pos_th, pos_en = [], [], [], []
    for k in keys:
        s = _closes(k, rows, day)
        s = None if s is None else s[s.index >= s.index[-1] - pd.DateOffset(years=10)]
        if s is None or len(s) < 1000:
            continue
        p = int(round((s < s.iloc[-1]).mean() * 100))
        name = _TH_SHORT.get(k, _TH_NAME.get(k, k))
        pos_th.append("{} {}%{}".format(name, p, _TH_POS_HIGH if p >= 90 else _TH_POS_LOW if p <= 10 else ""))
        pos_en.append("{} {}%{}".format(rows[k].get("name") or k, p, " (near the top of the range, not its "
                                        "highest)" if 90 <= p < 100 else " (near the bottom)" if p <= 10 else ""))
    if pos_th:
        th.append(_TH_POS.format(", ".join(pos_th)))
        en.append("Place in the 10-year range (share of the sessions of the last 10 years that closed below "
                  "today's level): " + ", ".join(pos_en))
    pairs = [(a, b) for i, a in enumerate(keys) for b in keys[i + 1:]][:3]
    for a, b in pairs:
        got = pd.concat([_weekly(a, rows, day), _weekly(b, rows, day)], axis=1, join="inner").dropna()
        got = got.iloc[-_REL_WEEKS:]
        if len(got) < 40:
            continue
        x, y = got.iloc[:, 0], got.iloc[:, 1]
        r = float(x.corr(y))
        if pd.isna(r):   # a flat series
            continue
        same, n = int(((x > 0) & (y > 0) | (x < 0) & (y < 0)).sum()), len(got)
        na, nb = (_TH_SHORT.get(k, _TH_NAME.get(k, k)) for k in (a, b))
        line = _TH_PAIR.format(na, nb, _tie_th(r), same, n, r)
        eline = "{} and {}, weekly changes over the last {} weeks: correlation {:+.2f}; moved the same way in {} " \
                "of {} weeks".format(rows[a].get("name") or a, rows[b].get("name") or b, n, r, same, n)
        ma, mb = _move_th(a, rows[a]), _move_th(b, rows[b])
        if abs(r) >= 0.2 and ma and mb:
            va = rows[a].get("wow_bp") if rows[a].get("change_unit") == "bp" else rows[a].get("wow_pct")
            vb = rows[b].get("wow_bp") if rows[b].get("change_unit") == "bp" else rows[b].get("wow_pct")
            along = (va > 0) == (vb > 0) if r > 0 else (va > 0) != (vb > 0)
            line += "; " + _TH_THIS_WEEK.format(_TH_ALONG if along else _TH_AGAINST, ma, mb)
            eline += "; this week {} the usual relation".format("in line with" if along else "against")
        th.append(line)
        en.append(eline)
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


def _lines(xs, allowed: set, what: str, most: int) -> List[str]:
    return [x for x in (_line(p, allowed, "{} {}".format(what, i)) for i, p in enumerate(xs or [], 1)
                        if isinstance(p, str)) if x][:most]


def ask_ai(c: Dict, why: List[str], th: List[str], en: List[str], cmp: Optional[Dict] = None,
           rel: Optional[Tuple[List[str], List[str]]] = None) -> Optional[Dict]:
    """The AI's explanation, every line checked, or None (no key / no usable answer in 2 attempts). `cmp`: the
    comparison (jobs/concept_compare.py), which the worked example must walk through: given in Thai (the post's
    own wording, so the AI doesn't copy English phrases into Thai text), with the English as a reference.
    `rel`: the relation lines (relations()), the Thai and the English."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[{}] GEMINI_API_KEY not set".format(WHO))
        return None
    rules = rules_text(c["rules"]) if c.get("rules") else ""
    cmp_th, cmp_en = (cmp or {}).get("th") or [], (cmp or {}).get("en") or []
    rel_th, rel_en = rel or ([], [])
    why_text = "; ".join(why) or "(a concept of the regular rotation)"
    # the numbers of `about` are fixed facts of the definition (the VIX's 30 days, the PMI's 50): without them
    # every definition that names one was dropped, and the post with it (the VIX concept, 11 Dec 2026)
    allowed = hv._numbers(" ".join(th + en + cmp_th + cmp_en + rel_th + rel_en + why + [c["about"], rules]))
    block = _COMPARE_BLOCK.format("\n".join("- " + x for x in cmp_th),
                                  "\n".join("- " + x for x in cmp_en)) if cmp_th else ""
    rel_block = _RELATIONS_BLOCK.format("\n".join("- " + x for x in rel_en)) if rel_en else ""
    prompt = CONCEPT_PROMPT.format(en=c["en"], th=c["th"], about=c["about"], why=why_text,
                                   data="\n".join("- " + x for x in en) or "(none)", compare=block,
                                   relations=rel_block, rules=_RULES_BLOCK.format(rules) if rules else "",
                                   example=_EXAMPLE_COMPARE if cmp_th else _EXAMPLE_PLAIN,
                                   how=_HOW_COMPARE if cmp_th else _HOW_PLAIN)
    # with no data, the worked example may use round numbers of its own; the comparison may be told per 100
    loose = allowed | ({"100", "1000", "10", "1", "5", "50", "20", "2", "3"} if not (en or cmp_th or rules) else set()) | (
        {"100"} if cmp_th else set())
    best = None
    for attempt in (1, 2):
        out, model = ai._ask(key, prompt)
        if not isinstance(out, dict):
            print("[{}] AI attempt {}: no answer".format(WHO, attempt))
            continue
        how = _lines(out.get("how"), allowed, "how", 5)
        short = out.get("short") if isinstance(out.get("short"), dict) else {}
        got = {"headline": _line(out.get("headline"), allowed, "headline"),
               "what": _line(out.get("what"), allowed, "what"), "how": how[:4],
               "example": _line(out.get("example"), loose, "example"),
               "misread": _line(out.get("misread"), allowed, "misread"),
               "for_us": _line(out.get("for_us"), allowed, "for Thai investors"),
               "watch": _lines(out.get("watch"), allowed, "watch", 3),
               "card": _lines(out.get("card"), allowed, "card", 4),
               "question": _line(out.get("question"), allowed, "question"),
               # the same, condensed for the 60-second video
               "short": {"what": _line(short.get("what"), allowed, "short what"),
                         "how": _lines(short.get("how"), allowed, "short how", 3),
                         "example": _line(short.get("example"), loose, "short example"),
                         "for_us": _line(short.get("for_us"), allowed, "short for Thai investors")},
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


def build_post(c: Dict, why: List[str], th: List[str], got: Dict, day: date, live: Optional[bool] = None,
               rel: Optional[List[str]] = None) -> Dict:
    """`live`: the numbers are this week's market data (the source line); default: any data lines. `rel`: the
    Thai relation lines (relations()): with them, the AI's reading of the numbers follows them in a section of
    its own."""
    live = bool(th) if live is None else live
    line, bullets = series_line(), lambda xs: ["• " + x for x in xs]  # noqa: E731
    name = "\U0001f4da {} ({})".format(c["th"], c["en"])
    head = [got["headline"], name] + (["{}: {}".format(_TH_WHY, why[0])] if why else [])
    rules = c.get("rules")
    # a rules concept: every condition, from the table, right after what the funds are
    parts = [[_TH_WHAT, got["what"]]] + [["{} {}".format(_TH_RULE, rule_head(s))] + bullets(rule_lines(s))
                                         for s in (rule_sections(rules) if rules else [])]
    parts.append([_TH_HOW] + bullets(got["how"]))
    example = [got["example"]] if got.get("example") else []
    if rel:   # the numbers, then how they relate and the reading
        if th:
            parts.append([_TH_DATA if live else _TH_WORKED] + bullets(th))
        parts.append([_TH_READ] + bullets(rel) + example)
    elif th or example:
        parts.append([_TH_WORKED_RULES if rules else _TH_DATA if live else _TH_WORKED] + bullets(th) + example)
    if got.get("misread"):
        parts.append([_TH_MISREAD, got["misread"]])
    if got.get("for_us"):
        parts.append([_TH_FOR_US, got["for_us"]])
    if got.get("watch"):
        parts.append([_TH_WATCH] + bullets(got["watch"]))
    src = "{}: {} ({})".format(ai._TH_SOURCES, *((rules["source"], rules["title"]) if rules
                                                else (_TH_SRC, ai.th_date(day))))
    end = [_TH_FOLLOW, "⚠️ " + op._TH_DISCLAIMER] + ([src] if live or rules else [])
    tags = ht.pick(config.CONCEPT_TAGS, got.get("hashtags"), got.get("hashtags_en"))

    fb = [line, ai._SEP] + head
    for p in parts:
        fb += [ai._SEP] + p
    if got.get("question"):
        fb += [ai._SEP, "\U0001f4ac " + got["question"]]
    fb += [ai._SEP] + end
    if tags:
        fb += [ai._SEP, " ".join(tags)]

    topic = ai.topic_tag(config.CONCEPT_THREADS_TOPIC)
    main = ai._cut("\n".join([line, ""] + head + ["", "\U0001f447 " + (_TH_MORE_RULES if rules else _TH_MORE)]
                             + ht.lead(got.get("hashtags"), topic, tags)),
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
               cmp: Optional[Dict] = None, rel: Optional[List[str]] = None) -> None:
    """The post's pieces for its videos: the short one (jobs/concept_video.py) reads the condensed wording,
    the long one (jobs/concept_long_video.py) "full" (the post's own parts), "relations" and the concept's
    "about"."""
    short = got.get("short") or {}   # the video is under 60 seconds: the condensed wording where the AI gave it
    parts = {"day": day.isoformat(), "model": got.get("model"),
             "concept": {k: c.get(k, "") for k in ("id", "th", "en", "about")}, "why": why[:1], "data": th,
             "compare": cmp, "relations": rel or [], "rules": c.get("rules"),
             "full": {k: got.get(k) or ([] if k in ("how", "watch") else "")
                      for k in ("headline", "what", "how", "example", "misread", "for_us", "watch", "question")},
             **{k: short.get(k) or got.get(k) or ("" if k not in ("how", "card", "hashtags", "hashtags_en") else [])
                for k in ("headline", "what", "how", "example", "misread", "for_us", "card", "hashtags",
                          "hashtags_en")}}
    if len(short.get("how") or []) < 2:   # too few condensed points: the post's own
        parts["how"] = got.get("how") or []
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
    for r in rows:
        if expired(r["c"], day):
            print("[{}] {}: its rules were checked up to {} only; not posted until {} has the new ones".format(
                WHO, r["c"]["id"], r["c"]["rules"]["valid_until"], config.CONCEPTS_JSON.name))
    rows = [r for r in rows if not expired(r["c"], day)]
    if not rows:
        return 1
    r = rows[0]
    c, why = r["c"], r["why"]
    print("[{}] concept: {} (score {}{}){}".format(WHO, c["id"], r["score"], ", resting" if r["rest"] else "",
                                                  ": " + " | ".join(why) if why else ": the rotation"))
    th, en = data_lines(c, w["markets"], day)
    cmp = cc.compare(c.get("compare"), w["markets"], _valuations(), lambda k: _TH_NAME.get(k, k))
    if cmp:   # the post shows the comparison only (the point); the other numbers are the AI's background
        th = cmp["th"]
    rel = relations(c, w["markets"], day)
    got = ask_ai(c, why, th, en, cmp, rel)
    if not got:
        print("[{}] the AI gave no usable explanation; nothing posted".format(WHO))
        return 1
    if c.get("rules"):   # the image's lines and the captions': the table's own
        got["card"] = list(c["rules"]["card"])
    post = build_post(c, why, th, got, day, live=bool(th) and (not cmp or cmp["live"]), rel=rel[0])
    print("[{}] written by {}".format(WHO, post["model"]))
    if args.save_parts:
        save_parts(args.save_parts, day, c, why, th, got, cmp, rel[0])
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
