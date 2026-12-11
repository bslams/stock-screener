"""Post the week-ahead outlook (economic calendar, big earnings, where the main
markets stand) to the Facebook Page and to Threads.

Run by .github/workflows/outlook_post.yml (started by an Upstash QStash
schedule, Sunday 19:00 Thai time). The week is the coming Monday to Friday.
  - economic calendar: the Forex Factory weekly feed (only "this week", Sunday
    to Saturday New York time: on Sunday it shows the coming week): every
    high-impact event, medium ones for USD / CNY / JPY (at most OUTLOOK_EVENTS),
    and US / China / Japan market holidays; plus Thai events from
    jobs/th_calendar.json (BOT rate meetings, SET holidays). When the feed fails
    or still shows another week, the post goes up without it.
  - earnings: S&P 500 companies reporting that week (data/screener.json
    next_earnings), the largest by revenue first.
  - where markets stand: data/markets.json (distance from the 52-week high, RSI).
Gemini writes the hook, the events' Thai names, one line per event on why it
matters, and the question. All dates and numbers come from the data. Without
Gemini the post goes up with the feed's English event names.

The post carries a card image (jobs/post_card.agenda_card: the hook, the
week's key events with day / Thai time, the reporting tickers; skipped when
Chrome is missing): Facebook a photo post, Threads on the main post.

The post's date line has the week ("🗓️ <series> | 30 พ.ย.–4 ธ.ค. 2569"), so a
week is posted once.

Usage:
    python -m jobs.outlook_post                       # write the post and publish it
    python -m jobs.outlook_post --dry-run             # only print it
    python -m jobs.outlook_post --force               # publish even if it is already up
    python -m jobs.outlook_post --week 2026-11-23     # another week (its Monday), for tests
"""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

import requests

from . import ai_news as ai, config, fb_post, post_card
from . import hashtags as ht
from .movers_post import _short_name

TH_TZ = timezone(timedelta(hours=7))
_ICON = "\U0001f5d3️"  # spiral calendar: only in the date line (how a repeat is spotted)

_HIGH_FOR = {"USD", "EUR", "JPY", "CNY", "GBP"}  # high-impact events kept for these
_MEDIUM_FOR = {"USD", "CNY", "JPY"}               # medium-impact events kept for these
_HOLIDAY_FOR = {"USD", "CNY", "JPY"}              # bank holidays shown for these
# the country's name at the end of an AI event name (the post shows the country already)
_COUNTRY_TAIL = re.compile(r"\s*(?:ของ)?(?:สหรัฐฯ?|อเมริกา|ยุโรป|ยูโรโซน|ญี่ปุ่น|จีน|อังกฤษ|"
                           r"ออสเตรเลีย|แคนาดา|นิวซีแลนด์|สวิตเซอร์แลนด์|ไทย)\s*$")

_TH_CAL = "\U0001f4cc ตัวเลขเศรษฐกิจและเหตุการณ์สำคัญ"   # "key economic data and events"
_TH_EARN = "\U0001f4ca บริษัทใหญ่ในสหรัฐฯ ที่ประกาศงบ"            # "big US companies reporting"
_TH_NOW = "\U0001f4cd สถานะตลาดล่าสุด"                # "where markets stand now"
_TH_FORECAST, _TH_PREVIOUS = "คาด", "ครั้งก่อน"             # "forecast", "previous"
_FLAG = {"USD": "\U0001f1fa\U0001f1f8", "EUR": "\U0001f1ea\U0001f1fa", "JPY": "\U0001f1ef\U0001f1f5",
         "CNY": "\U0001f1e8\U0001f1f3", "GBP": "\U0001f1ec\U0001f1e7", "AUD": "\U0001f1e6\U0001f1fa",
         "CAD": "\U0001f1e8\U0001f1e6", "NZD": "\U0001f1f3\U0001f1ff", "CHF": "\U0001f1e8\U0001f1ed",
         "THB": "\U0001f1f9\U0001f1ed"}
# the country on the card image (no flag emoji there: Linux runners may have no emoji font)
CODE = {"USD": "US", "EUR": "EU", "JPY": "JP", "CNY": "CN", "GBP": "GB", "AUD": "AU", "CAD": "CA",
        "NZD": "NZ", "CHF": "CH", "THB": "TH"}
CARD_EVENTS, CARD_EARNINGS = 6, 10                            # most events / tickers on the card
_TH_DAY_ICON = "\U0001f4c5"                                   # calendar: each day's header
_TH_BIG_DAY = "วันสำคัญของสัปดาห์"                            # "the week's key day"
_EXPLAIN = 3                                                  # events with a ↳ reason (the most important)

# Thai names of the usual Forex Factory events, so the post has them even when the
# AI gives none: core title -> (Thai name, short English name in brackets or "").
# A leading "Prelim" / "Flash"... and a trailing "m/m" / "y/y"... are read separately.
_NAME_PREFIX = {"Prelim": "เบื้องต้น", "Flash": "เบื้องต้น", "Advance": "ประมาณการแรก",
                "Final": "ฉบับสุดท้าย", "Revised": "ฉบับปรับปรุง"}
_NAME_PERIOD = {"m/m": "รายเดือน", "y/y": "รายปี", "q/q": "รายไตรมาส", "q/y": "เทียบปีก่อน"}
_NAMES = {
    "Non-Farm Employment Change": ("การจ้างงานนอกภาคเกษตร", "Non-Farm Payrolls"),
    "ADP Non-Farm Employment Change": ("การจ้างงานภาคเอกชน", "ADP"),
    "Unemployment Rate": ("อัตราว่างงาน", ""),
    "Unemployment Claims": ("ผู้ขอสวัสดิการว่างงานรายสัปดาห์", "Jobless Claims"),
    "Average Hourly Earnings": ("ค่าจ้างเฉลี่ยรายชั่วโมง", ""),
    "JOLTS Job Openings": ("ตำแหน่งงานว่าง", "JOLTS"),
    "Employment Cost Index": ("ดัชนีต้นทุนการจ้างงาน", "ECI"),
    "ISM Manufacturing PMI": ("ดัชนี PMI ภาคการผลิต", "ISM"),
    "ISM Services PMI": ("ดัชนี PMI ภาคบริการ", "ISM"),
    "ISM Manufacturing Prices": ("ดัชนีราคาภาคการผลิต", "ISM"),
    "Manufacturing PMI": ("ดัชนี PMI ภาคการผลิต", ""),
    "Services PMI": ("ดัชนี PMI ภาคบริการ", ""),
    "Non-Manufacturing PMI": ("ดัชนี PMI นอกภาคการผลิต", ""),
    "Caixin Manufacturing PMI": ("ดัชนี PMI ภาคการผลิต", "Caixin"),
    "Caixin Services PMI": ("ดัชนี PMI ภาคบริการ", "Caixin"),
    "CPI": ("เงินเฟ้อ", "CPI"),
    "Core CPI": ("เงินเฟ้อพื้นฐาน", "Core CPI"),
    "Tokyo Core CPI": ("เงินเฟ้อพื้นฐานโตเกียว", "Tokyo Core CPI"),
    "PPI": ("ดัชนีราคาผู้ผลิต", "PPI"),
    "Core PPI": ("ดัชนีราคาผู้ผลิตพื้นฐาน", "Core PPI"),
    "PCE Price Index": ("ดัชนีราคา PCE", ""),
    "Core PCE Price Index": ("ดัชนีราคา PCE พื้นฐาน", "Core PCE"),
    "Retail Sales": ("ยอดค้าปลีก", ""),
    "Core Retail Sales": ("ยอดค้าปลีกพื้นฐาน", ""),
    "GDP": ("GDP", ""),
    "GDP Price Index": ("ดัชนีราคา GDP", ""),
    "Federal Funds Rate": ("Fed ตัดสินอัตราดอกเบี้ย", ""),
    "FOMC Statement": ("แถลงการณ์ Fed", "FOMC"),
    "FOMC Press Conference": ("แถลงข่าวประธาน Fed", ""),
    "FOMC Meeting Minutes": ("บันทึกการประชุม Fed", "FOMC Minutes"),
    "FOMC Economic Projections": ("ประมาณการเศรษฐกิจของ Fed", ""),
    "UoM Consumer Sentiment": ("ความเชื่อมั่นผู้บริโภค", "UoM"),
    "UoM Inflation Expectations": ("คาดการณ์เงินเฟ้อของผู้บริโภค", "UoM"),
    "CB Consumer Confidence": ("ความเชื่อมั่นผู้บริโภค", "Conference Board"),
    "Durable Goods Orders": ("ยอดสั่งซื้อสินค้าคงทน", ""),
    "Core Durable Goods Orders": ("ยอดสั่งซื้อสินค้าคงทนพื้นฐาน", ""),
    "Building Permits": ("ใบอนุญาตก่อสร้าง", ""),
    "Housing Starts": ("การเริ่มสร้างบ้าน", ""),
    "New Home Sales": ("ยอดขายบ้านใหม่", ""),
    "Existing Home Sales": ("ยอดขายบ้านมือสอง", ""),
    "Pending Home Sales": ("ยอดทำสัญญาซื้อบ้าน", ""),
    "Empire State Manufacturing Index": ("ดัชนีภาคการผลิตนิวยอร์ก", "Empire State"),
    "Philly Fed Manufacturing Index": ("ดัชนีภาคการผลิตฟิลาเดลเฟีย", "Philly Fed"),
    "Crude Oil Inventories": ("สต็อกน้ำมันดิบ", "EIA"),
    "Trade Balance": ("ดุลการค้า", ""),
    "Industrial Production": ("ผลผลิตภาคอุตสาหกรรม", ""),
    "BOJ Policy Rate": ("BOJ ตัดสินอัตราดอกเบี้ย", ""),
    "BOJ Press Conference": ("แถลงข่าวผู้ว่าการ BOJ", ""),
    "Monetary Policy Statement": ("แถลงการณ์นโยบายการเงิน", ""),
    "Main Refinancing Rate": ("ECB ตัดสินอัตราดอกเบี้ย", ""),
    "ECB Press Conference": ("แถลงข่าวประธาน ECB", ""),
    "Official Bank Rate": ("BoE ตัดสินอัตราดอกเบี้ย", ""),
}
# "Fed Chair Powell Speaks" -> "ประธาน Fed Powell แถลง" (the name stays in English)
_SPEAKS = re.compile(r"^(Fed Chair|BOJ Gov|ECB President|BOE Gov|PBOC Gov|FOMC Member)\s+(.+?)\s+Speaks$")
_SPEAKER = {"Fed Chair": "ประธาน Fed", "BOJ Gov": "ผู้ว่าการ BOJ", "ECB President": "ประธาน ECB",
            "BOE Gov": "ผู้ว่าการ BoE", "PBOC Gov": "ผู้ว่าการ PBOC", "FOMC Member": "กรรมการ Fed"}
# the week's key US events, in order, and how their day is called
_KEY_EVENTS = [(re.compile(r"^Non-Farm Employment Change"), "วันตัวเลขจ้างงานสหรัฐฯ"),
               (re.compile(r"^Federal Funds Rate|^FOMC Statement"), "วันประชุม Fed"),
               (re.compile(r"^(Core )?CPI"), "วันตัวเลขเงินเฟ้อสหรัฐฯ"),
               (re.compile(r"PCE Price Index"), "วันตัวเลขเงินเฟ้อ PCE"),
               (re.compile(r"GDP q/q$"), "วันตัวเลข GDP สหรัฐฯ"),
               (re.compile(r"^(Core )?Retail Sales"), "วันตัวเลขค้าปลีกสหรัฐฯ"),
               (re.compile(r"^Unemployment Rate"), "วันตัวเลขจ้างงานสหรัฐฯ"),
               (re.compile(r"^ISM "), "")]
_TH_HOLIDAY = "วันหยุดธนาคาร"                               # "bank holiday" (the feed doesn't say if stocks trade)
_TH_FROM_HIGH = "ห่างจากจุดสูงสุดในรอบ 52 สัปดาห์"                  # "from the 52-week high"
_TH_AT_HIGH = "ใกล้จุดสูงสุดในรอบ 52 สัปดาห์"                    # "near the 52-week high"
_TH_EST = "วันที่ยังไม่ยืนยัน"                               # "date not confirmed"
_TH_TIME = "เวลาไทย"                                         # "Thai time"
_TH_MORE = "ปฏิทินครบทั้งสัปดาห์ในเธรดด้านล่าง"              # "the full week's calendar in the thread below"
_TH_DISCLAIMER = "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"  # "for education, not investment advice"
_TH_SRC_CAL = "ปฏิทินเศรษฐกิจ Forex Factory"     # "economic calendar"
_TH_SRC_EARN = "วันประกาศงบ Yahoo Finance"        # "earnings dates"
_TH_SRC_PRICES = "ราคา Yahoo Finance"             # "prices"
_TH_SUBHOOK = "สรุปตัวเลขเศรษฐกิจ ผลประกอบการ และสถานะตลาด ก่อนเริ่มสัปดาห์ใหม่"
_TH_HOOK = "ปัจจัยสำคัญที่ต้องติดตามในสัปดาห์หน้า"                       # "what to watch next week"
_NOW_KEYS = [("us", "S&P 500"), ("ndx", "Nasdaq 100"), ("th", "SET"), ("gold", "ทองคำ"), ("btc", "Bitcoin")]

OUTLOOK_PROMPT = """You write a social media post for Thai retail investors about what to watch
in the week of {week}. Return JSON with only the "social" key, written in {lang} in the
"social" style:
{{"social": {{
  "hook": "first line, max ~12 words: the most important event(s) or earnings of the week below;
           true - no clickbait, no predictions of the result",
  "hook_icon": "one of: {icons}",
  "subhook": "second line, max ~14 words: why an ordinary Thai investor should care this week",
  "events": [{{"id": "the id as given", "name": "the event's name in {lang}, short (max ~8 words),
               without the country (it is shown next to it); keep well-known abbreviations such as
               CPI, PMI, GDP, PCE, Fed, ECB, BOJ",
               "why": "max ~16 words: what this number / meeting tells investors and which assets it
                       usually moves; general knowledge only, no forecast of the result"}}],
  "question": "one specific question that is easy to answer in a few words, asking which event
               readers watch or what they expect; not about buying or selling",
  "hashtags": ["2 or 3 hashtags in {lang} that people search or follow for this post's subject: the name of the person, central bank, asset, index, market or event in it (e.g. #ธนาคารกลางสหรัฐ #อัตราดอกเบี้ย #ทองคำ #วอร์เรนบัฟเฟตต์ #หุ้นอเมริกา), never a made-up phrase; no spaces"],
  "hashtags_en": ["1 or 2 English hashtags of the same subject, the names people search (e.g. #Fed #Gold #WarrenBuffett #SP500); no spaces"]
}}}}
"events": every event listed below (holidays too: "why" is "" for a holiday), same ids.
Don't invent numbers: the only numbers allowed are the forecast / previous values given below
(and you don't need to repeat them; they are shown already). Keep company names and tickers in
English; no emoji in the texts (they are added); no engagement bait; no "buy" / "sell" or targets.

EVENTS:
{events}

EARNINGS (companies reporting this week):
{earnings}

WHERE MARKETS STAND:
{markets}
"""


def _th_day(d: date) -> str:
    return "{} {} {}".format(ai._TH_DAYS[d.weekday()], d.day, ai._TH_MONTHS[d.month - 1])


def week_span(monday: date) -> str:
    friday = monday + timedelta(days=4)
    if monday.month == friday.month:
        return "{}–{} {} {}".format(monday.day, friday.day, ai._TH_MONTHS[friday.month - 1], friday.year + 543)
    return "{} {}–{} {} {}".format(monday.day, ai._TH_MONTHS[monday.month - 1], friday.day,
                                   ai._TH_MONTHS[friday.month - 1], friday.year + 543)


def date_line(monday: date) -> str:
    return "{} {} | {}".format(_ICON, config.OUTLOOK_SERIES, week_span(monday))


def coming_monday(today: Optional[date] = None) -> date:
    today = today or datetime.now(TH_TZ).date()
    return today + timedelta(days=(7 - today.weekday()) % 7 or 7)


# --- data ------------------------------------------------------------------
_FF_COPY = config.CACHE_DIR / "ff_calendar_thisweek.json"
_FF_FRESH, _FF_STALE = timedelta(minutes=30), timedelta(hours=12)


def _ff_copy(most: timedelta) -> Optional[list]:
    """The feed as last fetched, when it is younger than `most`."""
    try:
        if datetime.now().timestamp() - _FF_COPY.stat().st_mtime > most.total_seconds():
            return None
        feed = json.loads(_FF_COPY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return feed if isinstance(feed, list) else None


def ff_fetch(who: str = "outlook_post") -> Optional[List[Dict]]:
    """The Forex Factory feed's events, or None when it fails. The feed refuses
    repeated requests (429), so a copy is kept (jobs/.cache): used for 30 minutes (the
    week-ahead video right after the post), and for 12 hours when the feed fails."""
    feed = _ff_copy(_FF_FRESH)
    if feed is None:
        try:
            r = requests.get(config.FOREX_FACTORY_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
            r.raise_for_status()
            feed = r.json()
        except (requests.RequestException, ValueError) as exc:
            feed = _ff_copy(_FF_STALE)
            print("[{}] Forex Factory feed failed: {}{}".format(
                who, exc, "; using the copy from earlier" if feed is not None else ""))
            if feed is None:
                return None
        else:
            try:
                _FF_COPY.parent.mkdir(parents=True, exist_ok=True)
                _FF_COPY.write_text(json.dumps(feed), encoding="utf-8")
            except OSError:
                pass
    return [e for e in feed if isinstance(e, dict)] if isinstance(feed, list) else None


def ff_row(e: Dict) -> Optional[Dict]:
    """A feed event as a row (Thai day and time; "ny" is its New York date)."""
    try:
        t = datetime.fromisoformat(str(e.get("date")))  # New York time with its offset
    except ValueError:
        return None
    th = t.astimezone(TH_TZ)
    impact = e.get("impact")
    holiday = impact == "Holiday"
    return {"title": str(e.get("title") or "").strip(), "country": e.get("country"), "impact": impact,
            "forecast": str(e.get("forecast") or "").strip(), "previous": str(e.get("previous") or "").strip(),
            "day": th.date(), "ny": t.date(), "time": None if holiday else th.strftime("%H:%M"),
            "at": th, "sort": t.astimezone(timezone.utc), "holiday": holiday}


def ff_wanted(row: Dict) -> bool:
    impact, cur = row["impact"], row["country"]
    return ((row["holiday"] and cur in _HOLIDAY_FOR) or (impact == "High" and cur in _HIGH_FOR)
            or (impact == "Medium" and cur in _MEDIUM_FOR))


def ff_pick(rows: List[Dict], most: int) -> List[Dict]:
    """At most `most` events (holidays extra): high impact first, USD first; sorted by time."""
    events = sorted((x for x in rows if not x["holiday"]),
                    key=lambda x: (x["impact"] != "High", x["country"] != "USD", x["sort"]))
    return sorted(events[:max(1, most)] + [x for x in rows if x["holiday"]], key=lambda x: x["sort"])


def ff_span(feed: List[Dict]) -> str:
    dates = sorted(str(e.get("date"))[:10] for e in feed)
    return "{} to {}".format(dates[0] if dates else "-", dates[-1] if dates else "-")


def ff_events(monday: date) -> Optional[List[Dict]]:
    """The week's chosen Forex Factory events (sorted by time), or None when the
    feed fails or has no event in that week (it still shows another week)."""
    feed = ff_fetch()
    if feed is None:
        return None
    end = monday + timedelta(days=4)
    # in the week by New York date (US data) or Thai date (Asian data, holidays)
    week = [x for x in map(ff_row, feed)
            if x and (monday <= x["ny"] <= end or monday <= x["day"] <= end)]
    if not week:
        print("[outlook_post] Forex Factory feed has no event in the week of {} (it has {}); "
              "calendar left out".format(monday, ff_span(feed)))
        return None
    return ff_pick([x for x in week if ff_wanted(x)], config.OUTLOOK_EVENTS)


def th_events(monday: date) -> List[Dict]:
    try:
        rows = json.loads(config.TH_CALENDAR_JSON.read_text(encoding="utf-8")).get("events") or []
    except (OSError, ValueError) as exc:
        print("[outlook_post] can't read {}: {}".format(config.TH_CALENDAR_JSON.name, exc))
        return []
    out = []
    for e in rows:
        try:
            d = date.fromisoformat(e["date"])
        except (KeyError, ValueError):
            continue
        if monday <= d <= monday + timedelta(days=4):
            out.append({"title": e.get("title") or "", "country": "THB", "impact": "High", "forecast": "",
                        "previous": "", "day": d, "time": e.get("time"), "thai": True,
                        "sort": datetime(d.year, d.month, d.day, 12, tzinfo=TH_TZ).astimezone(timezone.utc),
                        "holiday": e.get("kind") == "holiday"})
    return out


def earnings(screener: Dict, monday: date) -> List[Dict]:
    """S&P 500 companies reporting that week, the largest (revenue) first."""
    friday = (monday + timedelta(days=4)).isoformat()
    rows = []
    for r in screener.get("all") or []:
        f = r.get("fundamentals") or {}
        d = str(f.get("next_earnings") or "")
        if monday.isoformat() <= d <= friday:
            rev = (f.get("revenue") or {}).get("current") if isinstance(f.get("revenue"), dict) else f.get("revenue")
            rows.append({"symbol": r["symbol"], "name": _short_name(r.get("name") or r["symbol"]),
                         "sector": r.get("sector") or "", "day": date.fromisoformat(d),
                         "estimate": bool(f.get("earnings_estimate")), "revenue": rev or 0})
    rows.sort(key=lambda x: -x["revenue"])
    return sorted(rows[:max(1, config.OUTLOOK_EARNINGS)], key=lambda x: (x["day"], -x["revenue"]))


def market_lines(markets: Dict) -> List[str]:
    rows = {r.get("key"): r for r in markets.get("markets") or []}
    out = []
    for k, name in _NOW_KEYS:
        r = rows.get(k) or {}
        if not isinstance(r.get("close"), (int, float)):
            continue
        parts = ["{} {:,.2f}".format(name, r["close"])]
        h = r.get("from_52w_high_pct")
        if isinstance(h, (int, float)):
            parts.append(_TH_AT_HIGH if h > -1 else "{} {:.1f}%".format(_TH_FROM_HIGH, abs(h)))
        if isinstance(r.get("rsi"), (int, float)):
            parts.append("RSI {:.0f}".format(r["rsi"]))
        out.append(" · ".join(parts))
    vix = rows.get("vix") or {}
    if isinstance(vix.get("close"), (int, float)):
        out.append("VIX (ดัชนีความกลัว) {:.2f}".format(vix["close"]))
    return out


# --- AI --------------------------------------------------------------------
def _numbers_ok(text: str, allowed: set) -> bool:
    return all(m in allowed for m in re.findall(r"\d+(?:\.\d+)?", text))


def _ask_ai(period: str, events: List[Dict], earn: List[Dict], now: List[str],
            prompt_text: str = OUTLOOK_PROMPT, who: str = "outlook_post") -> Optional[Dict]:
    """The AI's hook, event names and reasons for `period` (its text in the prompt)."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[{}] GEMINI_API_KEY not set; English event names, no reasons".format(who))
        return None
    ev_text = []
    for i, e in enumerate(events, 1):
        ev_text.append("- id {} | {} {} | {} | {}{}".format(
            i, e["day"].isoformat(), e["time"] or "all day", e["country"],
            e["title"], " | holiday" if e["holiday"] else " | impact {} | forecast {} | previous {}".format(
                e["impact"], e["forecast"] or "-", e["previous"] or "-")))
    earn_text = ["- {} {} ({}, {})".format(x["day"].isoformat(), x["name"], x["symbol"], x["sector"]) for x in earn]
    prompt = prompt_text.format(
        week=period, lang=config.AI_SOCIAL_LANG, icons=", ".join(ai._ICONS),
        events="\n".join(ev_text) or "(none)", earnings="\n".join(earn_text) or "(none)",
        markets="\n".join(now) or "(none)")
    allowed = set()
    for e in events:
        allowed |= set(re.findall(r"\d+(?:\.\d+)?", e["forecast"] + " " + e["previous"] + " " + e["title"]))
    allowed |= {"10", "2", "5", "30"}  # e.g. "10-year", "2-year", "5-year", "30-year" in names
    for attempt in (1, 2):
        out, model = ai._ask(key, prompt)
        raw = out.get("social", out) if isinstance(out, dict) else None
        if not isinstance(raw, dict):
            print("[{}] AI attempt {}: no answer".format(who, attempt))
            continue

        def line(s, what):
            s = ai._social_line(s)
            if s and not _numbers_ok(s, allowed):
                print("[{}] {} dropped (a number not in the data): {}".format(who, what, s[:80]))
                return ""
            return s if s and ai._lang_ok(s) else ""
        hook = line(raw.get("hook"), "hook")
        if not hook:
            print("[{}] AI attempt {}: no usable hook".format(who, attempt))
            continue
        names, why = {}, {}
        for x in raw.get("events") or []:
            if not isinstance(x, dict):
                continue
            try:
                i = int(str(x.get("id")).strip())
            except ValueError:
                continue
            if 1 <= i <= len(events) and not events[i - 1]["holiday"]:
                names[i] = _COUNTRY_TAIL.sub("", line(x.get("name"), "name {}".format(i))).strip()
                why[i] = "" if events[i - 1]["holiday"] else line(x.get("why"), "why {}".format(i))
        return {"hook": hook,
                "hook_icon": ai._ICONS.get(str(raw.get("hook_icon") or "").strip().lower(), "\U0001f440"),
                "subhook": line(raw.get("subhook"), "subhook"), "question": ai._social_line(raw.get("question")),
                "names": names, "why": why, "hashtags": raw.get("hashtags") or [],
                "hashtags_en": raw.get("hashtags_en") or [], "model": model}
    return None


def known_name(title: str) -> Optional[str]:
    """The built-in Thai name of a Forex Factory event ("ดัชนี PMI ภาคการผลิต (ISM)",
    "เงินเฟ้อ (CPI) รายเดือน"), or None when it isn't in the list."""
    m = _SPEAKS.match(title)
    if m:
        return "{} {} แถลง".format(_SPEAKER[m.group(1)], m.group(2))
    words = title.split()
    prefix = _NAME_PREFIX.get(words[0], "") if words else ""
    if prefix:
        words = words[1:]
    period = _NAME_PERIOD.get(words[-1], "") if words else ""
    if period:
        words = words[:-1]
    got = _NAMES.get(" ".join(words))
    if not got:
        return None
    th, short = got
    return " ".join(p for p in (th + (" ({})".format(short) if short else ""), prefix, period) if p)


def event_name(e: Dict, ai_name: str = "") -> str:
    """An event's name: the built-in Thai name, else the AI's Thai name with the
    feed's English name in brackets (so readers can look it up), else the English name."""
    if e.get("thai"):
        return e["title"]
    title = e["title"]
    return known_name(title) or (
        "{} ({})".format(ai_name, title) if ai_name and ai_name.lower() != title.lower() else title)


def short_name(e: Dict, ai_name: str = "") -> str:
    """The Thai name alone (no brackets), for one-line lists."""
    if e.get("thai"):
        return e["title"]
    known = known_name(e["title"])
    return re.sub(r"\s*\([^)]*\)", "", known) if known else (ai_name or e["title"])


def event_lines(e: Dict, name: str, why: str = "", when: Optional[str] = None) -> List[str]:
    """An event as lines: "🇺🇸 20:30 น. <name>", then "คาด x | ครั้งก่อน y", then "↳ why"."""
    flag = _FLAG.get(e["country"], "")
    if e["holiday"]:
        return [" ".join(p for p in (flag, e["title"] if e.get("thai") else _TH_HOLIDAY) if p)]
    if when is None:
        when = e["time"] + " น." if e["time"] else ""
    out = [" ".join(p for p in (flag, when, name) if p)]
    nums = " | ".join(p for p in (
        "{} {}".format(_TH_FORECAST, e["forecast"]) if e["forecast"] else "",
        "{} {}".format(_TH_PREVIOUS, e["previous"]) if e["previous"] else "") if p)
    if nums:
        out.append(nums)
    if why:
        out.append("↳ " + why)
    return out


def _key(e: Dict) -> int:
    """The event's place in _KEY_EVENTS (US only), or len(_KEY_EVENTS)."""
    if e["country"] == "USD":
        for n, (pattern, _) in enumerate(_KEY_EVENTS):
            if pattern.search(e["title"]):
                return n
    return len(_KEY_EVENTS)


def ranked(events: List[Dict]) -> List[int]:
    """Ids (1-based) of the events that aren't holidays, most important first:
    the key US events, then high impact, then US."""
    return sorted((i for i, e in enumerate(events, 1) if not e["holiday"]),
                  key=lambda i: (_key(events[i - 1]), events[i - 1]["impact"] != "High",
                                 events[i - 1]["country"] != "USD", events[i - 1]["sort"]))


def big_day_label(e: Dict) -> str:
    """How the day of the week's most important event is called."""
    n = _key(e)
    return (_KEY_EVENTS[n][1] if n < len(_KEY_EVENTS) else "") or _TH_BIG_DAY


def _tags(items, most: int, tags: List[str]) -> None:
    n = 0
    for t in items or []:
        t = "#" + re.sub(r"[\s#]+", "", str(t))
        if n < most and len(t) > 1 and t.lower() not in [x.lower() for x in tags]:
            tags.append(t)
            n += 1


# --- post ------------------------------------------------------------------
def build_post(monday: date, events: List[Dict], earn: List[Dict], now: List[str]) -> Dict:
    if not events and not earn:
        raise RuntimeError("no events and no earnings for the week of {}".format(monday))
    got = _ask_ai("{} to {}".format(monday.strftime("%d %B %Y"), (monday + timedelta(days=4)).strftime("%d %B %Y")),
                  events, earn, now) or {}
    names, why = got.get("names") or {}, got.get("why") or {}
    if got.get("hook"):
        hook, subhook = "{} {}".format(got["hook_icon"], got["hook"]), got.get("subhook") or ""
    else:
        hook, subhook = "\U0001f440 " + _TH_HOOK, _TH_SUBHOOK
    question = got.get("question") or ""

    # the calendar by day: a header per day, then its events (only the most important
    # ones keep their ↳ reason); the day of the week's key event gets a 🔥
    order = ranked(events)
    explain = set(order[:_EXPLAIN])
    days = sorted({e["day"] for e in events})
    hot = events[order[0] - 1] if order and len({events[i - 1]["day"] for i in order}) > 1 else None
    ev_blocks = []
    for d in days:
        head = "{} {}".format(_TH_DAY_ICON, _th_day(d))
        if hot and hot["day"] == d:
            head += " \U0001f525 " + big_day_label(hot)
        lines = [head]
        # by time; at the same time the most important first
        for i in sorted((i for i, e in enumerate(events, 1) if e["day"] == d),
                        key=lambda i: (events[i - 1]["sort"], _key(events[i - 1]))):
            e = events[i - 1]
            lines += event_lines(e, event_name(e, names.get(i) or ""),
                                 why.get(i, "") if i in explain else "")
        ev_blocks.append("\n".join(lines))

    earn_lines, by_day = [], {}
    for x in earn:
        by_day.setdefault(x["day"], []).append("{} ({}){}".format(
            x["name"], x["symbol"], "*" if x["estimate"] else ""))
    for d, names_ in sorted(by_day.items()):
        earn_lines.append("{} · {}".format(_th_day(d), ", ".join(names_)))
    if any(x["estimate"] for x in earn):
        earn_lines.append("* " + _TH_EST)

    tags = ht.pick(config.OUTLOOK_TAGS, got.get("hashtags"), got.get("hashtags_en"))
    line = date_line(monday)
    cal_title = "{} ({})".format(_TH_CAL, _TH_TIME)
    src = "{}: {}".format(ai._TH_SOURCES, " · ".join(
        ([_TH_SRC_CAL] if any(not e.get("thai") for e in events) else [])
        + ([_TH_SRC_EARN] if earn_lines else []) + ([_TH_SRC_PRICES] if now else [])) or _TH_SRC_PRICES)

    fb = [hook] + ([subhook] if subhook else []) + [ai._SEP, line]
    if ev_blocks:
        fb += [ai._SEP, cal_title]
        for b in ev_blocks:   # each day between "." lines
            fb += [ai._SEP, b]
    if earn_lines:
        fb += [ai._SEP, _TH_EARN] + earn_lines
    if now:
        fb += [ai._SEP, _TH_NOW] + now
    if question:
        fb += [ai._SEP, "\U0001f4ac " + question]
    fb += [ai._SEP, ai._TH_FOLLOW, "⚠️ " + _TH_DISCLAIMER, src]
    if tags:
        fb += [ai._SEP, " ".join(tags)]

    # Threads: hook + the top events in the main post, the full calendar in the replies
    topic = ai.topic_tag(config.OUTLOOK_THREADS_TOPIC)
    # the fixed topic, not the AI's subject tag (that one is often #อัตราดอกเบี้ย)
    tail = ["", "\U0001f447 " + _TH_MORE] + ([topic] if topic else ht.lead(got.get("hashtags"), topic, tags))
    head = [hook] + ([subhook] if subhook else []) + ["", line, ""]
    top = ["{} {} · {}".format(_FLAG.get(events[i - 1]["country"], ""), _th_day(events[i - 1]["day"]),
                               short_name(events[i - 1], names.get(i) or "")).strip()
           for i in sorted(order[:4], key=lambda i: (events[i - 1]["sort"], _key(events[i - 1])))
           ] or [_TH_EARN] + [x for x in earn_lines if not x.startswith("* ")]
    while top and ai._tlen("\n".join(head + top + tail)) > ai._THREADS_MAX:
        top.pop()
    main = "\n".join(head + top + tail)
    if ai._tlen(main) > ai._THREADS_MAX:
        main = ai._cut("\n".join([hook, "", line] + tail), ai._THREADS_MAX)
    blocks = []
    if ev_blocks:
        blocks.append(cal_title)
        blocks += [ai._cut(b, ai._THREADS_MAX) for b in ev_blocks]
    if earn_lines and ev_blocks:  # without events the earnings are in the main post already
        blocks.append(ai._cut("\n".join([_TH_EARN] + earn_lines), ai._THREADS_MAX))
    if now:
        blocks.append(ai._cut("\n".join([_TH_NOW] + now), ai._THREADS_MAX))
    last = "\n".join((["\U0001f4ac " + question, ""] if question else []) + [
        ai._TH_OUTRO, "⚠️ " + _TH_DISCLAIMER, src])
    blocks.append(ai.tag_line(ai._cut(last, ai._THREADS_MAX), ([topic] if topic else []) + tags))
    card = make_card(monday, events, earn, now, names, got.get("hook") or _TH_HOOK)
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks), "model": got.get("model"),
            "card": card}


def make_card(monday: date, events: List[Dict], earn: List[Dict], now: List[str], names: Dict[int, str],
              hook: str) -> Dict:
    """The card's content (show_card draws it): the week's most important events by
    day and time (the key one yellow), and the reporting tickers. `names`: the AI's
    Thai event names by id (1-based)."""
    order = ranked(events)
    rows, last_day = [], None
    for i in sorted(order[:CARD_EVENTS], key=lambda i: (events[i - 1]["sort"], _key(events[i - 1]))):
        e = events[i - 1]
        rows.append({"when": _th_day(e["day"]) if e["day"] != last_day else "",  # the day once
                     "sub": e["time"] + " น." if e["time"] else "", "code": CODE.get(e["country"], ""),
                     "hot": i == order[0], "text": short_name(e, names.get(i) or "")})
        last_day = e["day"]
    return {"hook": hook, "date": week_span(monday),
            "source": card_source(any(not e.get("thai") for e in events), bool(earn or now)),
            "sections": [{"title": strip_icon(_TH_CAL), "note": _TH_TIME, "rows": rows},
                         earn_section(strip_icon(_TH_EARN), earn)]}


def card_source(calendar: bool, yahoo: bool) -> str:
    """The card's short sources line: "ที่มา: Forex Factory · Yahoo Finance"."""
    names = (["Forex Factory"] if calendar else []) + (["Yahoo Finance"] if yahoo else [])
    return "{}: {}".format(ai._TH_SOURCES, " · ".join(names)) if names else ""


def strip_icon(title: str) -> str:
    """A section title without its leading emoji (the card has none)."""
    return title.split(" ", 1)[-1]


def earn_section(title: str, earn: List[Dict]) -> Dict:
    """The card's earnings: a ticker chip each (the largest first; * date not confirmed)."""
    top = sorted(earn, key=lambda x: -x["revenue"])[:CARD_EARNINGS]
    return {"title": title, "note": "* " + _TH_EST if any(x["estimate"] for x in top) else "",
            "chips": [x["symbol"] + ("*" if x["estimate"] else "") for x in top]}


def show_card(series: str, card: Dict, who: str):
    """The post's card image (jobs/post_card.agenda_card), or None."""
    image = post_card.agenda_card(series, card["date"], card["hook"], card["sections"], card["source"], who)
    print("[{}] image: {}".format(who, image or "none (text only)"))
    return image


def _fresh(path, days: int = 4) -> Optional[Dict]:
    """The JSON file, or None when missing / older than `days`."""
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        made = datetime.strptime(str(d.get("generated_at")), "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
    except (OSError, ValueError) as exc:
        print("[outlook_post] can't read {}: {}".format(path.name, exc))
        return None
    if datetime.now(timezone.utc) - made > timedelta(days=days):
        print("[outlook_post] {} is from {}; left out".format(path.name, d.get("generated_at")))
        return None
    return d


def week_data(monday: date) -> Dict:
    """The week's data: {"ff" (the Forex Factory events, None when the feed failed),
    "events" (with the Thai ones, by time), "earn", "now" (market lines), "markets"}."""
    ff = ff_events(monday)
    events = sorted((ff or []) + th_events(monday), key=lambda x: x["sort"])
    screener = _fresh(config.SCREENER_JSON) or {}
    markets = _fresh(config.MARKETS_JSON) or {}
    return {"ff": ff, "events": events, "earn": earnings(screener, monday), "now": market_lines(markets),
            "markets": markets}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true", help="post even if this week's post is already up")
    ap.add_argument("--week", help="the week's Monday (YYYY-MM-DD); default: the coming Monday")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    monday = date.fromisoformat(args.week) if args.week else coming_monday()
    if monday.weekday() != 0:
        print("[outlook_post] --week must be a Monday")
        return 1
    line = date_line(monday)
    print("[outlook_post] week of {}".format(monday))

    todo, failed = [], False
    if not args.dry_run:
        todo, failed = fb_post.platforms(args.force, line)
        if not todo:
            print("[outlook_post] nothing to post")
            return 1 if failed else 0

    w = week_data(monday)
    ff, events, earn, now = w["ff"], w["events"], w["earn"], w["now"]
    print("[outlook_post] {} events ({} from Forex Factory), {} earnings, {} market lines".format(
        len(events), len(ff or []), len(earn), len(now)))
    try:
        post = build_post(monday, events, earn, now)
    except RuntimeError as exc:
        print("[outlook_post] {}; nothing posted".format(exc))
        return 1
    print("[outlook_post] written by {}".format(post["model"] or "no AI"))
    image = show_card(config.OUTLOOK_SERIES, post["card"], "outlook_post")
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    bad = fb_post.publish(todo, post["facebook"], post["threads"], post["model"], image=image)
    return 1 if bad or failed or ff is None else 0


if __name__ == "__main__":
    sys.exit(main())
