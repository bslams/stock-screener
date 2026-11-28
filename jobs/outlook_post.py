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

from . import ai_news as ai, config, fb_post
from .movers_post import _short_name

TH_TZ = timezone(timedelta(hours=7))
_ICON = "\U0001f5d3️"  # spiral calendar: only in the date line (how a repeat is spotted)

_COUNTRY = {"USD": "สหรัฐฯ", "EUR": "ยุโรป", "JPY": "ญี่ปุ่น", "CNY": "จีน", "GBP": "อังกฤษ",
            "AUD": "ออสเตรเลีย", "CAD": "แคนาดา", "NZD": "นิวซีแลนด์", "CHF": "สวิตเซอร์แลนด์",
            "THB": "ไทย"}
_HIGH_FOR = {"USD", "EUR", "JPY", "CNY", "GBP"}  # high-impact events kept for these
_MEDIUM_FOR = {"USD", "CNY", "JPY"}               # medium-impact events kept for these
_HOLIDAY_FOR = {"USD", "CNY", "JPY"}              # bank holidays shown for these
# the country's name at the end of an AI event name (the post shows the country already)
_COUNTRY_TAIL = re.compile(r"\s*(?:ของ)?(?:สหรัฐฯ?|อเมริกา|ยุโรป|ยูโรโซน|ญี่ปุ่น|จีน|อังกฤษ|"
                           r"ออสเตรเลีย|แคนาดา|นิวซีแลนด์|สวิตเซอร์แลนด์|ไทย)\s*$")

_TH_CAL = "\U0001f4cc ตัวเลขเศรษฐกิจและเหตุการณ์สำคัญ"   # "key economic data and events"
_TH_EARN = "\U0001f4ca หุ้นใหญ่สหรัฐฯ ประกาศงบ"            # "big US companies reporting"
_TH_NOW = "\U0001f4cd ตลาดตอนนี้อยู่ตรงไหน"                # "where markets stand now"
_TH_FORECAST, _TH_PREVIOUS = "คาด", "ก่อนหน้า"              # "forecast", "previous"
_TH_HOLIDAY = "วันหยุดธนาคาร"                               # "bank holiday" (the feed doesn't say if stocks trade)
_TH_FROM_HIGH = "ห่างจุดสูงสุด 52 สัปดาห์"                  # "from the 52-week high"
_TH_AT_HIGH = "ใกล้จุดสูงสุด 52 สัปดาห์"                    # "near the 52-week high"
_TH_EST = "วันที่ยังไม่ยืนยัน"                               # "date not confirmed"
_TH_TIME = "เวลาไทย"                                         # "Thai time"
_TH_MORE = "ปฏิทินครบทั้งสัปดาห์ในเธรดด้านล่าง"              # "the full week's calendar in the thread below"
_TH_DISCLAIMER = "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"  # "for education, not investment advice"
_TH_SRC_CAL = "ปฏิทินเศรษฐกิจ Forex Factory"     # "economic calendar"
_TH_SRC_EARN = "วันประกาศงบ Yahoo Finance"        # "earnings dates"
_TH_SRC_PRICES = "ราคา Yahoo Finance"             # "prices"
_TH_SUBHOOK = "สรุปตัวเลขเศรษฐกิจ งบบริษัท และสถานะตลาด ก่อนเริ่มสัปดาห์ใหม่"
_TH_HOOK = "สัปดาห์หน้าจับตาอะไรบ้าง"                       # "what to watch next week"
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
  "hashtags": ["#1 or #2 hashtags in {lang}, no spaces"],
  "hashtags_en": ["#1 or #2 English hashtags, no spaces, e.g. #CPI #Fed"]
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
def ff_events(monday: date) -> Optional[List[Dict]]:
    """The week's chosen Forex Factory events (sorted by time), or None when the
    feed fails or has no event in that week (it still shows another week)."""
    try:
        r = requests.get(config.FOREX_FACTORY_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        r.raise_for_status()
        feed = r.json()
    except (requests.RequestException, ValueError) as exc:
        print("[outlook_post] Forex Factory feed failed: {}".format(exc))
        return None
    week, keep = [], []
    for e in feed if isinstance(feed, list) else []:
        try:
            t = datetime.fromisoformat(str(e.get("date")))  # New York time with its offset
        except ValueError:
            continue
        th = t.astimezone(TH_TZ)
        end = monday + timedelta(days=4)
        # in the week by New York date (US data) or Thai date (Asian data, holidays)
        if not (monday <= t.date() <= end or monday <= th.date() <= end):
            continue
        week.append(e)
        impact, cur = e.get("impact"), e.get("country")
        holiday = impact == "Holiday"
        row = {"title": str(e.get("title") or "").strip(), "country": cur, "impact": impact,
               "forecast": str(e.get("forecast") or "").strip(), "previous": str(e.get("previous") or "").strip(),
               "day": th.date(), "time": None if holiday else th.strftime("%H:%M"),
               "sort": t.astimezone(timezone.utc), "holiday": holiday}
        if ((holiday and cur in _HOLIDAY_FOR) or (impact == "High" and cur in _HIGH_FOR)
                or (impact == "Medium" and cur in _MEDIUM_FOR)):
            keep.append(row)
    if not week:
        dates = sorted(str(e.get("date"))[:10] for e in feed if isinstance(e, dict)) if isinstance(feed, list) else []
        print("[outlook_post] Forex Factory feed has no event in the week of {} (it has {} to {}); "
              "calendar left out".format(monday, dates[0] if dates else "-", dates[-1] if dates else "-"))
        return None
    # at most OUTLOOK_EVENTS events (holidays extra): high impact first, USD first
    events = [x for x in keep if not x["holiday"]]
    events.sort(key=lambda x: (x["impact"] != "High", x["country"] != "USD", x["sort"]))
    chosen = events[:max(1, config.OUTLOOK_EVENTS)] + [x for x in keep if x["holiday"]]
    return sorted(chosen, key=lambda x: x["sort"])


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


def _ask_ai(monday: date, events: List[Dict], earn: List[Dict], now: List[str]) -> Optional[Dict]:
    key = config.GEMINI_API_KEY
    if not key:
        print("[outlook_post] GEMINI_API_KEY not set; English event names, no reasons")
        return None
    ev_text = []
    for i, e in enumerate(events, 1):
        ev_text.append("- id {} | {} {} | {} | {}{}".format(
            i, e["day"].isoformat(), e["time"] or "all day", e["country"],
            e["title"], " | holiday" if e["holiday"] else " | impact {} | forecast {} | previous {}".format(
                e["impact"], e["forecast"] or "-", e["previous"] or "-")))
    earn_text = ["- {} {} ({}, {})".format(x["day"].isoformat(), x["name"], x["symbol"], x["sector"]) for x in earn]
    prompt = OUTLOOK_PROMPT.format(
        week="{} to {}".format(monday.strftime("%d %B %Y"), (monday + timedelta(days=4)).strftime("%d %B %Y")),
        lang=config.AI_SOCIAL_LANG, icons=", ".join(ai._ICONS),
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
            print("[outlook_post] AI attempt {}: no answer".format(attempt))
            continue

        def line(s, what):
            s = ai._social_line(s)
            if s and not _numbers_ok(s, allowed):
                print("[outlook_post] {} dropped (a number not in the data): {}".format(what, s[:80]))
                return ""
            return s if s and ai._lang_ok(s) else ""
        hook = line(raw.get("hook"), "hook")
        if not hook:
            print("[outlook_post] AI attempt {}: no usable hook".format(attempt))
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
    got = _ask_ai(monday, events, earn, now) or {}
    names, why = got.get("names") or {}, got.get("why") or {}
    if got.get("hook"):
        hook, subhook = "{} {}".format(got["hook_icon"], got["hook"]), got.get("subhook") or ""
    else:
        hook, subhook = "\U0001f440 " + _TH_HOOK, _TH_SUBHOOK
    question = got.get("question") or ""

    ev_blocks = []
    for i, e in enumerate(events, 1):
        name = names.get(i) or e["title"]
        when = _th_day(e["day"]) + (" " + e["time"] + " น." if e["time"] else "")
        if e["holiday"]:
            head = "{} | {}: {}".format(when, _COUNTRY.get(e["country"], e["country"]),
                                        name if e.get("thai") else _TH_HOLIDAY)
        else:
            nums = " / ".join(p for p in (
                "{} {}".format(_TH_FORECAST, e["forecast"]) if e["forecast"] else "",
                "{} {}".format(_TH_PREVIOUS, e["previous"]) if e["previous"] else "") if p)
            head = "{} | {}: {}{}".format(when, _COUNTRY.get(e["country"], e["country"]), name,
                                          " ({})".format(nums) if nums else "")
        ev_blocks.append(head + ("\n↳ " + why[i] if why.get(i) else ""))

    earn_lines, by_day = [], {}
    for x in earn:
        by_day.setdefault(x["day"], []).append("{} ({}){}".format(
            x["name"], x["symbol"], "*" if x["estimate"] else ""))
    for d, names_ in sorted(by_day.items()):
        earn_lines.append("{} · {}".format(_th_day(d), ", ".join(names_)))
    if any(x["estimate"] for x in earn):
        earn_lines.append("* " + _TH_EST)

    tags = []
    _tags(got.get("hashtags"), 1, tags)
    _tags(str(config.OUTLOOK_TAGS).split(), 6, tags)
    _tags(got.get("hashtags_en"), 1, tags)
    line = date_line(monday)
    cal_title = "{} ({})".format(_TH_CAL, _TH_TIME)
    src = "{}: {}".format(ai._TH_SOURCES, " · ".join(
        ([_TH_SRC_CAL] if any(not e.get("thai") for e in events) else [])
        + ([_TH_SRC_EARN] if earn_lines else []) + ([_TH_SRC_PRICES] if now else [])) or _TH_SRC_PRICES)

    fb = [hook] + ([subhook] if subhook else []) + [ai._SEP, line]
    if ev_blocks:
        fb += [ai._SEP, cal_title] + ev_blocks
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
    tail = ["", "\U0001f447 " + _TH_MORE] + ([topic] if topic else tags[:1])
    head = [hook] + ([subhook] if subhook else []) + ["", line, ""]
    ranked = sorted((i for i, e in enumerate(events, 1) if not e["holiday"]),
                    key=lambda i: (events[i - 1]["impact"] != "High", events[i - 1]["country"] != "USD", i))[:4]
    top = ["{} · {}".format(_th_day(events[i - 1]["day"]), names.get(i) or events[i - 1]["title"])
           for i in sorted(ranked)] or [_TH_EARN] + [x for x in earn_lines if not x.startswith("* ")]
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
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks), "model": got.get("model")}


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

    ff = ff_events(monday)
    events = sorted((ff or []) + th_events(monday), key=lambda x: x["sort"])
    screener = _fresh(config.SCREENER_JSON) or {}
    markets = _fresh(config.MARKETS_JSON) or {}
    earn = earnings(screener, monday)
    now = market_lines(markets)
    print("[outlook_post] {} events ({} from Forex Factory), {} earnings, {} market lines".format(
        len(events), len(ff or []), len(earn), len(now)))
    try:
        post = build_post(monday, events, earn, now)
    except RuntimeError as exc:
        print("[outlook_post] {}; nothing posted".format(exc))
        return 1
    print("[outlook_post] written by {}".format(post["model"] or "no AI"))
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    bad = fb_post.publish(todo, post["facebook"], post["threads"], post["model"])
    return 1 if bad or failed or ff is None else 0


if __name__ == "__main__":
    sys.exit(main())
