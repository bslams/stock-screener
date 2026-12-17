"""Post tonight's watchlist (the evening's economic data, today's big US
earnings, where US markets closed) to the Facebook Page and to Threads.

Run by .github/workflows/tonight_post.yml (started by an Upstash QStash
schedule, Monday to Friday 19:00 Thai time, before the US data and the US open).
"Tonight" is 19:00 Thai time to 06:00 the next morning.
  - economic data: the Forex Factory weekly feed (the same choice as the
    week-ahead post, jobs/outlook_post.py: high impact for USD / EUR / JPY / CNY /
    GBP, medium for USD / CNY / JPY), at most TONIGHT_EVENTS, plus a US bank
    holiday. When the feed fails or still shows another week, the post goes up
    without it.
  - earnings: S&P 500 companies whose next earnings date is today (US date;
    data/screener.json), at most TONIGHT_EARNINGS, the largest by revenue first.
    The data has no time of day (before the open or after the close).
  - where US markets closed: data/markets.json (last session's change).
No post when there is no event and no earnings tonight (a holiday alone isn't one). Gemini writes the hook,
the events' Thai names, one line per event on why it matters, and the question;
numbers come only from the data. Without Gemini the post goes up with the
feed's English event names.

The post carries a card image (jobs/post_card.agenda_card: the hook, tonight's
key events with Thai time, the reporting tickers; skipped when Chrome is
missing): Facebook a photo post, Threads on the main post.

The post's date line has the Thai date ("🌙 <series> | อังคาร 1 ธ.ค. 2569"), so a
day is posted once.

Usage:
    python -m jobs.tonight_post                      # write the post and publish it
    python -m jobs.tonight_post --dry-run            # only print it
    python -m jobs.tonight_post --force              # publish even if it is already up
    python -m jobs.tonight_post --date 2026-11-25    # another day (Thai date), for tests
"""
import argparse
import sys
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from . import ai_news as ai, config, fb_post
from . import hashtags as ht
from . import market_post as mp
from . import outlook_post as op
from .movers_post import _short_name

WHO = "tonight_post"
_ICON = "\U0001f319"  # crescent moon: only in the date line (how a repeat is spotted)
_START, _END = 19, 6  # tonight: 19:00 Thai time to 06:00 the next morning

_TH_CAL = "\U0001f4cc ตัวเลขเศรษฐกิจคืนนี้ (เวลาไทย)"          # "tonight's economic data (Thai time)"
_TH_EARN = "\U0001f4ca บริษัทใหญ่ในสหรัฐฯ ที่ประกาศงบวันนี้"            # "big US companies reporting today"
_TH_EARN_NOTE = "ประกาศก่อนตลาดเปิดหรือหลังตลาดปิด ตามเวลาสหรัฐฯ"  # "before the open or after the close, US time"
_TH_US = "\U0001f4cd ตลาดสหรัฐฯ ณ ราคาปิดล่าสุด"                      # "where US markets last closed"
_TH_MORNING = "เช้า"                                             # "the morning of"
_TH_MORE = "รายละเอียดในเธรดด้านล่าง"                            # "details in the thread below"
_TH_EARN_SHORT = "งบ"                                            # "earnings"
_TH_HOOK = "คืนนี้ตลาดสหรัฐฯ มีตัวเลขเศรษฐกิจและงบบริษัทใดประกาศบ้าง"  # "what data and earnings come out tonight"
_TH_SUBHOOK = "สรุปเวลาประกาศ ค่าคาดการณ์ และผลที่อาจมีต่อตลาด (เวลาไทย)"  # "release times, forecasts, possible effects"
_US_KEYS = ["us", "ndx", "dji", "us10y", "vix", "gold", "btc"]

TONIGHT_PROMPT = """You write a social media post for Thai retail investors about what to watch
tonight, {week}, Thai time: the economic data released tonight and the big US companies
reporting today. Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{
  "hook": "first line, max ~12 words: the most important event(s) or earnings tonight below;
           true - no clickbait, no predictions of the result",
  "hook_icon": "one of: {icons}",
  "subhook": "second line, max ~14 words: why an ordinary Thai investor should care tonight",
  "events": [{{"id": "the id as given", "name": "the event's name in {lang}, short (max ~8 words),
               without the country (it is shown next to it); keep well-known abbreviations such as
               CPI, PMI, GDP, PCE, Fed, ECB, BOJ; translate the rest, e.g. \"Core PCE Price
               Index m/m\" -> \"ดัชนีราคา PCE พื้นฐาน รายเดือน\"",
               "why": "max ~16 words: what this number / meeting tells investors and which assets it
                       usually moves; general knowledge only, no forecast of the result"}}],
  "question": "one specific question that is easy to answer in a few words, asking which event or
               company readers watch tonight or what they expect; not about buying or selling",
  "hashtags": ["2 or 3 hashtags in {lang} that people search or follow for this post's subject: the name of the person, central bank, asset, index, market or event in it (e.g. #ธนาคารกลางสหรัฐ #อัตราดอกเบี้ย #ทองคำ #วอร์เรนบัฟเฟตต์ #หุ้นอเมริกา), never a made-up phrase; no spaces"],
  "hashtags_en": ["1 or 2 English hashtags of the same subject, the names people search (e.g. #Fed #Gold #WarrenBuffett #SP500); no spaces"]
}}}}
"events": every event listed below (holidays too: "why" is "" for a holiday), same ids.
Don't invent numbers: the only numbers allowed are the forecast / previous values given below
(and you don't need to repeat them; they are shown already). Keep company names and tickers in
English; no emoji in the texts (they are added); no engagement bait; no "buy" / "sell" or targets.

EVENTS (Thai time):
{events}

EARNINGS (companies reporting today, before the US open or after the close):
{earnings}

WHERE US MARKETS LAST CLOSED:
{markets}
"""


def date_line(day: date) -> str:
    return "{} {} | {}".format(_ICON, config.TONIGHT_SERIES, ai.th_date(day))


# --- data ------------------------------------------------------------------
def ff_tonight(day: date) -> Optional[List[Dict]]:
    """Tonight's chosen Forex Factory events (sorted by time), or None when the
    feed fails or doesn't cover the day (it still shows another week)."""
    feed = op.ff_fetch(WHO)
    if feed is None:
        return None
    rows = [x for x in map(op.ff_row, feed) if x]
    if not rows or not min(x["ny"] for x in rows) <= day <= max(x["ny"] for x in rows):
        print("[{}] Forex Factory feed doesn't cover {} (it has {}); calendar left out".format(
            WHO, day, op.ff_span(feed)))
        return None
    start = datetime(day.year, day.month, day.day, _START, tzinfo=op.TH_TZ)
    end = datetime(day.year, day.month, day.day, _END, tzinfo=op.TH_TZ) + timedelta(days=1)
    keep = [x for x in rows if not x["holiday"] and start <= x["at"] < end and op.ff_wanted(x)]
    keep += [x for x in rows if x["holiday"] and x["country"] == "USD" and x["ny"] == day]
    return op.ff_pick(keep, config.TONIGHT_EVENTS)


def earnings(screener: Dict, day: date) -> List[Dict]:
    """S&P 500 companies reporting on `day` (US date), the largest (revenue) first."""
    rows = []
    for r in screener.get("all") or []:
        f = r.get("fundamentals") or {}
        if str(f.get("next_earnings") or "") != day.isoformat():
            continue
        rev = f.get("revenue")
        rev = rev.get("current") if isinstance(rev, dict) else rev
        rows.append({"symbol": r["symbol"], "name": _short_name(r.get("name") or r["symbol"]),
                     "sector": r.get("sector") or "", "day": day,
                     "estimate": bool(f.get("earnings_estimate")), "revenue": rev or 0})
    rows.sort(key=lambda x: -x["revenue"])
    return rows[:max(1, config.TONIGHT_EARNINGS)]


def us_lines(markets: Dict) -> (List[str], Optional[date]):
    """Where US markets last closed (one line per market) and that session's date."""
    rows = {r.get("key"): r for r in markets.get("markets") or []}
    out = [s for s in (mp._line(rows[k], "daily") for k in _US_KEYS if k in rows) if s]
    try:
        session = date.fromisoformat(str((rows.get("us") or {}).get("date")))
    except ValueError:
        session = None
    return out, session


# --- post ------------------------------------------------------------------
def _when(e: Dict, day: date) -> str:
    if e["holiday"]:
        return ""
    t = e["time"] + " น."
    return t if e["day"] == day else "{} ({}{})".format(t, _TH_MORNING, ai._TH_DAYS[e["day"].weekday()])


def build_post(day: date, events: List[Dict], earn: List[Dict], us: List[str],
               session: Optional[date]) -> Dict:
    if not any(not e["holiday"] for e in events) and not earn:
        raise RuntimeError("no events and no earnings tonight ({})".format(day))
    got = op._ask_ai(ai.th_date(day) + " ({})".format(day.strftime("%A %d %B %Y")),
                     events, earn, us, TONIGHT_PROMPT, WHO) or {}
    names, why = got.get("names") or {}, got.get("why") or {}
    if got.get("hook"):
        hook, subhook = "{} {}".format(got["hook_icon"], got["hook"]), got.get("subhook") or ""
    else:
        hook, subhook = "\U0001f440 " + _TH_HOOK, _TH_SUBHOOK
    question = got.get("question") or ""

    # each event: "🇺🇸 20:30 น. <name>", "คาด x | ครั้งก่อน y" and, for the most
    # important ones only, "↳ why"
    explain = set(op.ranked(events)[:op._EXPLAIN])
    ev_blocks, ev_short = [], []
    # by time; at the same time the most important first
    for i in sorted(range(1, len(events) + 1), key=lambda i: (events[i - 1]["sort"], op._key(events[i - 1]))):
        e = events[i - 1]
        if e["holiday"]:
            ev_blocks.append("\n".join(op.event_lines(e, "")))
            continue
        ev_blocks.append("\n".join(op.event_lines(e, op.event_name(e, names.get(i) or ""),
                                                  why.get(i, "") if i in explain else "", _when(e, day))))
        ev_short.append((e, "{} {} · {}".format(op._FLAG.get(e["country"], ""), _when(e, day),
                                                op.short_name(e, names.get(i) or "")).strip()))

    earn_lines = ["{} ({}){}".format(x["name"], x["symbol"], "*" if x["estimate"] else "") for x in earn]
    earn_block = [_TH_EARN, _TH_EARN_NOTE] + earn_lines + (
        ["* " + op._TH_EST] if any(x["estimate"] for x in earn) else [])
    us_title = _TH_US + (" ({})".format(op._th_day(session)) if session else "")

    tags = ht.pick(config.TONIGHT_TAGS, got.get("hashtags"), got.get("hashtags_en"))
    line = date_line(day)
    src = "{}: {}".format(ai._TH_SOURCES, " · ".join(
        ([op._TH_SRC_CAL] if events else []) + ([op._TH_SRC_EARN] if earn else [])
        + ([op._TH_SRC_PRICES] if us else [])))

    fb = [hook] + ([subhook] if subhook else []) + [ai._SEP, line]
    if ev_blocks:
        fb += [ai._SEP, _TH_CAL] + ev_blocks
    if earn:
        fb += [ai._SEP] + earn_block
    if us:
        fb += [ai._SEP, us_title] + us
    if question:
        fb += [ai._SEP, "\U0001f4ac " + question]
    fb += [ai._SEP, ai._TH_FOLLOW, "⚠️ " + op._TH_DISCLAIMER, src]
    if tags:
        fb += [ai._SEP, " ".join(tags)]

    # Threads: hook + the top events (and earnings) in the main post, the details in the replies
    topic = ai.topic_tag(config.TONIGHT_THREADS_TOPIC)
    # the series topic always (not the AI's subject tag, e.g. #ยอดค้าปลีก "retail sales")
    tail = ["", "\U0001f447 " + _TH_MORE] + ([topic] if topic else ht.lead(got.get("hashtags"), topic, tags))
    head = [hook] + ([subhook] if subhook else []) + ["", line, ""]
    ranked = sorted(ev_short, key=lambda x: (op._key(x[0]), x[0]["impact"] != "High",
                                             x[0]["country"] != "USD", x[0]["sort"]))[:4]
    top = [s for _, s in sorted(ranked, key=lambda x: (x[0]["sort"], op._key(x[0])))]
    if earn:
        top.append("{}: {}".format(_TH_EARN_SHORT, ", ".join(x["name"] for x in earn[:4])))
    while top and ai._tlen("\n".join(head + top + tail)) > ai._THREADS_MAX:
        top.pop()
    main = "\n".join(head + top + tail)
    if ai._tlen(main) > ai._THREADS_MAX:
        main = ai._cut("\n".join([hook, "", line] + tail), ai._THREADS_MAX)
    blocks = []
    if ev_blocks:
        blocks.append(_TH_CAL)
        blocks += [ai._cut(b, ai._THREADS_MAX) for b in ev_blocks]
    if earn:
        blocks.append(ai._cut("\n".join(earn_block), ai._THREADS_MAX))
    if us:
        blocks.append(ai._cut("\n".join([us_title] + us), ai._THREADS_MAX))
    last = "\n".join((["\U0001f4ac " + question, ""] if question else []) + [
        ai._TH_OUTRO, "⚠️ " + op._TH_DISCLAIMER, src])
    blocks.append(ai.tag_line(ai._cut(last, ai._THREADS_MAX), ([topic] if topic else []) + tags))
    card = {"hook": got.get("hook") or _TH_HOOK, "date": ai.th_date(day),
            "source": op.card_source(bool(events), bool(earn or us)),
            "sections": [{"title": op.strip_icon(_TH_CAL), "rows": _card_rows(events, names, day)},
                         op.earn_section(op.strip_icon(_TH_EARN), earn)]}
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks), "model": got.get("model"),
            "card": card}


def _card_rows(events: List[Dict], names: Dict, day: date) -> List[Dict]:
    """The card's events: the most important ones by time (the first one in yellow),
    then a US holiday."""
    order = op.ranked(events)
    rows = []
    for i in sorted(order[:op.CARD_EVENTS], key=lambda i: (events[i - 1]["sort"], op._key(events[i - 1]))):
        e = events[i - 1]
        rows.append({"when": e["time"] + " น.", "code": op.CODE.get(e["country"], ""), "hot": i == order[0],
                     "sub": "" if e["day"] == day else "{}{}".format(_TH_MORNING, ai._TH_DAYS[e["day"].weekday()]),
                     "text": op.short_name(e, names.get(i) or "")})
    rows += [{"when": "", "code": op.CODE.get(e["country"], ""), "text": op._TH_HOLIDAY}
             for e in events if e["holiday"]]
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true", help="post even if today's post is already up")
    ap.add_argument("--date", help="the day (Thai date, YYYY-MM-DD); default: today")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    day = date.fromisoformat(args.date) if args.date else datetime.now(op.TH_TZ).date()
    if day.weekday() >= 5:
        print("[{}] {} is a weekend; nothing to post".format(WHO, day))
        return 0
    line = date_line(day)
    print("[{}] tonight of {}".format(WHO, day))

    todo, failed = [], False
    if not args.dry_run:
        todo, failed = fb_post.platforms(args.force, line)
        if not todo:
            print("[{}] nothing to post".format(WHO))
            return 1 if failed else 0

    ff = ff_tonight(day)
    events = ff or []
    earn = earnings(op._fresh(config.SCREENER_JSON) or {}, day)
    us, session = us_lines(op._fresh(config.MARKETS_JSON) or {})
    print("[{}] {} events, {} earnings, {} market lines".format(WHO, len(events), len(earn), len(us)))
    if not any(not e["holiday"] for e in events) and not earn:  # a holiday alone isn't a post
        print("[{}] no events and no earnings tonight; nothing posted".format(WHO))
        return 1 if ff is None else 0
    post = build_post(day, events, earn, us, session)
    print("[{}] written by {}".format(WHO, post["model"] or "no AI"))
    image = op.show_card(config.TONIGHT_SERIES, post["card"], WHO)
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    bad = fb_post.publish(todo, post["facebook"], post["threads"], post["model"], image=image)
    return 1 if bad or failed or ff is None else 0


if __name__ == "__main__":
    sys.exit(main())
