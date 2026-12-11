"""Tell the week-ahead outlook (jobs/outlook_post.py, Sunday 19:00) as a short video
(1080x1920 MP4, under 60 seconds) and post it as a Facebook Reel and Story, to
TikTok and as a YouTube Short.

Run by .github/workflows/outlook_post.yml right after the week-ahead post. The
week's data is read again from the same sources (outlook_post.week_data: the Forex
Factory feed, jobs/th_calendar.json, data/screener.json, data/markets.json), so the
events, days, times and numbers are the post's.

How it works:
  1. One Gemini request turns the week into four parts: the hook, the key events
     (the most important ones with their day and Thai time, the key one's forecast),
     the big companies reporting and where the main markets stand, each with a
     spoken text and a short line for the screen. A part with a number that isn't in
     the data, an advice word or no Thai is replaced by the one written by code
     (jobs/short_video.py).
  2. Gemini text-to-speech reads each part in its own request (5 with the closing
     line), all by one model, played VIDEO_TTS_SPEED times faster. When the video
     would be longer than a Story allows (60 s), parts are left out: the markets,
     then the earnings.
  3. The earnings slide shows the post's card (the week's events and tickers).

The week's video goes up once: the Reel's description has the date line
("🎬 <OUTLOOK_SERIES> | <the week>"); TikTok and YouTube leave a mark in Upstash Redis.

Usage:
    python -m jobs.outlook_video --dry-run                   # only make the video (out/video/)
    python -m jobs.outlook_video                             # make it and post it
    python -m jobs.outlook_video --week 2026-12-14 --no-voice --no-ai --dry-run
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import ai_news as ai, config, short_video as sv
from . import hashtags as ht
from . import outlook_post as op, proof_post as pp, video_post as vp

WHO = "outlook_video"
_ICON = "\U0001f3ac"                                              # clapper board
_TH_HEAD = {"events": "ตัวเลขเศรษฐกิจ", "earnings": "ประกาศงบ",      # "economic data", "earnings"
            "markets": "สถานะตลาด"}                                # "where markets stand"
_TH_FOLLOW_SUB = "จับตาปัจจัยสำคัญของสัปดาห์หน้า ทุกเย็นวันอาทิตย์"     # "next week's key events, every Sunday evening"
# spoken at the end: "follow the Page: every Sunday evening we sum up what to watch
# in the coming week. This is not investment advice."
_TH_END_SAY = ("ติดตามเพจลงทุนยังไงไว้ ทุกเย็นวันอาทิตย์เราสรุปปัจจัยสำคัญที่ต้องจับตาในสัปดาห์หน้า "
               "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ")
_PARTS = ["hook", "events", "earnings", "markets"]
_DROP = ["markets", "earnings"]   # left out in this order when the video is too long
LETTERS = 800
MAX_LETTERS = 1250
SAY_EVENTS, SAY_EARNINGS = 3, 4   # events / companies in the code-written parts
DATA_EVENTS = 6                   # events the AI is shown (the most important)
_COUNTRY = {"USD": "สหรัฐฯ", "EUR": "ยูโรโซน", "JPY": "ญี่ปุ่น", "CNY": "จีน", "GBP": "อังกฤษ",
            "AUD": "ออสเตรเลีย", "CAD": "แคนาดา", "NZD": "นิวซีแลนด์", "CHF": "สวิตเซอร์แลนด์",
            "THB": "ไทย"}
_NAMED = re.compile(r"\b(?:Fed|FOMC|BOJ|ECB|BoE|BOE|PBOC|RBA|BOC|SNB|RBNZ)\b|ของ")
_UNIT = {"K": " พัน", "M": " ล้าน", "B": " พันล้าน", "T": " ล้านล้าน", "%": " เปอร์เซ็นต์"}

SCRIPT_PROMPT = """You write the voice-over of a vertical video under 60 seconds (Facebook Reel,
TikTok) for Thai investors: what to watch in the coming week ({week}), posted on Sunday evening.
The data below was computed by code and is correct; everything you may say is in it. Return JSON:
{{"hook": {{"say": "...", "screen": "..."}},
  "events": {{"say": "...", "screen": "..."}},
  "earnings": {{"say": "...", "screen": "..."}},
  "markets": {{"say": "...", "screen": "..."}}}}
- hook: the week's most important event (marked KEY) or earnings, with its day, as one sentence
  (max ~100 letters); a fact, not a riddle or clickbait.
- events: the 2 or 3 most important events below in time order, each with its day and Thai time,
  and the KEY event's forecast and previous value when given; one short clause on what the KEY
  event tells investors (general knowledge, no guess of the result) (max ~220 letters).
- earnings: the biggest companies reporting and their day (max ~150 letters).
- markets: where 2 or 3 of the markets below stand before the week starts (max ~150 letters).
- When EVENTS is "(none)", return "events" as {{}} and don't say there is no data that week (the
  calendar may only be missing).
- Call the week "สัปดาห์หน้า" (the video goes up on Sunday evening).
- "say" is read aloud: natural spoken {lang}, linking words between the parts so it sounds like
  one story. Numbers as digits, but units as words: "เปอร์เซ็นต์" not "%", "พัน" not "K".
  Days as "วันพุธที่ 16 ธันวาคม" (the month's full Thai name); times as written ("20:30 น.").
- "screen" is that part's line on screen: max ~45 letters, its key fact, no full stop.
- The hook's "screen" is shown big in the video's first 2 seconds: max ~30 letters, built around
  the week's key event and its day (e.g. "วันประชุม Fed พุธ 16 ธ.ค."), a fact, not a question.
- All "say" texts together: about {letters} letters.
Only numbers written below, written the same way. No forecast of any result or of the market, no
buy / sell / hold, no advice. Keep company names, tickers and abbreviations (CPI, PMI, GDP, PCE,
Fed, ECB, BOJ, S&P 500, VIX) in English. No emoji, hashtags, greetings or "ครับ" / "ค่ะ" (the
closing line is added).

DATA:
{data}
"""


def date_line(monday: date) -> str:
    """'🎬 <series> | <the week>': how a repeat is spotted."""
    return "{} {} | {}".format(_ICON, config.OUTLOOK_SERIES, op.week_span(monday))


# ---------- spoken words (the same digits as the post's) ----------

def _say_day(d: date) -> str:
    """'วันพุธที่ 16 ธันวาคม'."""
    return "วัน{}ที่ {} {}".format(ai._TH_DAYS[d.weekday()], d.day, pp._TH_MONTH[d.month - 1])


def _say_value(v: str) -> str:
    """A forecast / previous value read aloud: '0.3%' -> '0.3 เปอร์เซ็นต์', '-12K' ->
    'ติดลบ 12 พัน'."""
    v = v.strip()
    neg = v.startswith("-")
    v = v.lstrip("-+")
    if v and v[-1] in _UNIT:
        v = v[:-1] + _UNIT[v[-1]]
    return ("ติดลบ " if neg else "") + v


def _say_name(e: Dict) -> str:
    """The event's Thai name with its abbreviation kept ('เงินเฟ้อ CPI รายเดือน'), else
    the feed's English name."""
    if e.get("thai"):
        return e["title"]
    known = op.known_name(e["title"])
    return re.sub(r"\s+", " ", re.sub(r"\(([^)]*)\)", r"\1", known)).strip() if known else e["title"]


def _say_event(e: Dict, numbers: bool, day: bool = True) -> str:
    """'วันพุธที่ 16 ธันวาคม เงินเฟ้อ CPI ของสหรัฐฯ เวลา 20:30 น. ตลาดคาด 0.3 เปอร์เซ็นต์ ...'
    (without the day when `day` is False)."""
    name = _say_name(e)
    s = "{} {}".format(_say_day(e["day"]), name) if day else name
    # the country, unless the name says it already (a central bank, "ของ ...")
    if not e.get("thai") and e["country"] in _COUNTRY and not _NAMED.search(name):
        s += (" ของ" if re.search(r"[A-Za-z0-9]$", name) else "ของ") + _COUNTRY[e["country"]]
    if e["time"]:
        s += " เวลา {} น.".format(e["time"])
    if numbers and e["forecast"]:
        s += " ตลาดคาด " + _say_value(e["forecast"])
    if numbers and e["previous"]:
        s += " ครั้งก่อน " + _say_value(e["previous"])
    return s


# ---------- the script ----------

_VARIANT = re.compile(r"(?:^(?:Core|Prelim|Flash|Advance|Final|Revised) )|(?: (?:m/m|y/y|q/q|q/y)$)")


def _kind(e: Dict) -> tuple:
    """What an event is about: the Fed's decision and statement are one, so are CPI
    and core CPI, m/m and y/y."""
    n = op._key(e)
    return ("key", n) if n < len(op._KEY_EVENTS) else (e["country"], _VARIANT.sub("", _VARIANT.sub("", e["title"])))


def _top(events: List[Dict], most: int, distinct: bool = False) -> List[int]:
    """Ids (1-based) of the `most` most important events, in time order; `distinct`:
    one per kind (the most important of its kind)."""
    ids, seen = [], set()
    for i in op.ranked(events):
        k = _kind(events[i - 1])
        if distinct and k in seen:
            continue
        seen.add(k)
        ids.append(i)
    return sorted(ids[:most], key=lambda i: (events[i - 1]["sort"], op._key(events[i - 1])))


def data_lines(monday: date, w: Dict) -> List[str]:
    """What the AI may use: the week, the most important events, the earnings and the
    market lines, as the post shows them."""
    events, order = w["events"], op.ranked(w["events"])
    out = ["WEEK: {}".format(op.week_span(monday)), "", "EVENTS (Thai time):"]
    for i in _top(events, DATA_EVENTS, distinct=True):
        e = events[i - 1]
        out.append("- {} {} | {} | {}{}{}{}".format(
            op._th_day(e["day"]), e["time"] + " น." if e["time"] else "all day",
            _COUNTRY.get(e["country"], e["country"]), op.event_name(e),
            " | {} {}".format(op._TH_FORECAST, e["forecast"]) if e["forecast"] else "",
            " | {} {}".format(op._TH_PREVIOUS, e["previous"]) if e["previous"] else "",
            " | KEY ({})".format(op.big_day_label(e)) if order and i == order[0] else ""))
    if not order:
        out.append("(none)")
    out += ["", "EARNINGS (S&P 500, the largest by revenue first):"]
    out += ["- {} {} ({}){}".format(op._th_day(x["day"]), x["name"], x["symbol"],
                                    " (" + op._TH_EST + ")" if x["estimate"] else "")
            for x in sorted(w["earn"], key=lambda x: -x["revenue"])] or ["(none)"]
    out += ["", "WHERE MARKETS STAND:"] + (w["now"] or ["(none)"])
    return out


def _own(monday: date, w: Dict) -> Dict[str, Tuple[str, str]]:
    """Each part as (spoken text, screen line), written by code from the post's data."""
    events, earn, order = w["events"], w["earn"], op.ranked(w["events"])
    out = {}
    if order:
        top = events[order[0] - 1]
        label = op.big_day_label(top)
        # "next week's highlight: <event> on <day>; what to watch this week"
        hook = "สัปดาห์หน้า ไฮไลต์คือ{} มาดูปัจจัยสำคัญที่ต้องจับตากัน".format(_say_event(top, False))
        screen = "{} {}".format(op.short_name(top) if label == op._TH_BIG_DAY else label, op._th_day(top["day"]))
        out["hook"] = (hook, screen)
        ids, said, last = _top(events, SAY_EVENTS, distinct=True), [], None
        for i in ids:   # the day once; the next event of the same day "and then"
            e = events[i - 1]
            said.append(("" if e["day"] != last else "ต่อด้วย") + _say_event(e, i == order[0], e["day"] != last))
            last = e["day"]
        out["events"] = ("ตัวเลขที่ต้องจับตา " + " ".join(said), "{} เหตุการณ์สำคัญของสัปดาห์".format(len(ids)))
    if earn:
        big = sorted(earn, key=lambda x: -x["revenue"])[:SAY_EARNINGS]
        by_day = {}
        for x in sorted(big, key=lambda x: (x["day"], -x["revenue"])):
            by_day.setdefault(x["day"], []).append(x["name"])
        # "big US companies reporting: <day> <names> ..."
        say = "บริษัทใหญ่ในสหรัฐฯ ที่ประกาศงบ " + " ".join(
            "{} มี {}".format(_say_day(d), " และ ".join(names)) for d, names in by_day.items())
        out["earnings"] = (say, "{} บริษัทใหญ่ใน S&P 500 ประกาศงบ".format(len(earn)))
        if "hook" not in out:
            out["hook"] = ("สัปดาห์หน้า บริษัทใหญ่ในสหรัฐฯ ทยอยประกาศงบ นำโดย {} มาดูปัจจัยสำคัญที่ต้องจับตากัน".format(
                big[0]["name"]), "{} บริษัทใหญ่ประกาศงบสัปดาห์หน้า".format(len(earn)))
    rows = {r.get("key"): r for r in (w["markets"] or {}).get("markets") or []}
    said, screen = [], ""
    for k, name in (("us", "S&P 500"), ("th", "SET")):
        r = rows.get(k) or {}
        if not isinstance(r.get("close"), (int, float)):
            continue
        s = "{} ปิดที่ {:,.2f} จุด".format(name, r["close"])
        h = r.get("from_52w_high_pct")
        if isinstance(h, (int, float)):
            s += " " + (op._TH_AT_HIGH if h > -1 else "{} {:.1f} เปอร์เซ็นต์".format(op._TH_FROM_HIGH, abs(h)))
            if k == "us":
                screen = "S&P 500 ใกล้จุดสูงสุด 1 ปี" if h > -1 else "S&P 500 -{:.1f}% จากจุดสูงสุด 1 ปี".format(abs(h))
        said.append(s)
    vix = rows.get("vix") or {}
    if isinstance(vix.get("close"), (int, float)):
        said.append("VIX ดัชนีความกลัวอยู่ที่ {:.2f}".format(vix["close"]))
    if said:
        out["markets"] = ("ก่อนเริ่มสัปดาห์ " + " ".join(said), screen or "สถานะตลาดก่อนเริ่มสัปดาห์")
    return out


def script(monday: date, w: Dict, with_ai: bool = True) -> Tuple[List[Dict], Optional[str]]:
    """([{"kind", "say", "screen"}] of the video's parts, model)."""
    data = data_lines(monday, w)
    raw, model = {}, None
    if with_ai and config.GEMINI_API_KEY:
        out, model = ai._ask(config.GEMINI_API_KEY, SCRIPT_PROMPT.format(
            week=op.week_span(monday), lang=config.AI_SOCIAL_LANG, letters=LETTERS, data="\n".join(data)))
        raw = out if isinstance(out, dict) else {}
        print("[{}] script: {}".format(WHO, model if raw else "no answer; written by code"))
    allowed = set(pp._NUM.findall("\n".join(data))) | {"52"}
    # no events part without events (the calendar may only be missing)
    parts = [p for p in _PARTS if p != "events" or op.ranked(w["events"])]
    return sv.beats(parts, raw, _own(monday, w), allowed, WHO), model if raw else None


def _source(w: Dict) -> str:
    """The post's sources line: "ที่มา: ปฏิทินเศรษฐกิจ Forex Factory · ..."."""
    names = (([op._TH_SRC_CAL] if any(not e.get("thai") for e in w["events"]) else [])
             + ([op._TH_SRC_EARN] if w["earn"] else []) + ([op._TH_SRC_PRICES] if w["now"] else []))
    return "{}: {}".format(ai._TH_SOURCES, " · ".join(names or [op._TH_SRC_PRICES]))


def caption(monday: date, w: Dict, hook: str, line: str) -> str:
    """The Reel / TikTok / YouTube description: hook, date line (how a repeat is spotted),
    the key events, the earnings, the market lines, disclaimer, source, hashtags (max
    2,200 characters)."""
    events, earn = w["events"], w["earn"]
    text = [hook, line]
    ids = _top(events, op.CARD_EVENTS)
    if ids:
        text += ["", "{} ({})".format(op._TH_CAL, op._TH_TIME)]
        text += [" ".join(p for p in (op._FLAG.get(events[i - 1]["country"], ""), op._th_day(events[i - 1]["day"]),
                                      events[i - 1]["time"] + " น." if events[i - 1]["time"] else "",
                                      op.short_name(events[i - 1])) if p) for i in ids]
    if earn:
        by_day = {}
        for x in earn:
            by_day.setdefault(x["day"], []).append("{} ({}){}".format(x["name"], x["symbol"], "*" if x["estimate"] else ""))
        text += ["", op._TH_EARN] + ["{} · {}".format(op._th_day(d), ", ".join(n)) for d, n in sorted(by_day.items())]
        if any(x["estimate"] for x in earn):
            text.append("* " + op._TH_EST)
    if w["now"]:
        text += ["", op._TH_NOW] + w["now"]
    text += ["", "⚠️ " + op._TH_DISCLAIMER, _source(w), " ".join(ht.pick(config.OUTLOOK_TAGS))]
    return "\n".join(text)[:2200]


def make(monday: date, w: Dict, out: Path, with_voice: bool = True, with_ai: bool = True,
         keep_slides: bool = False) -> Dict:
    """Write the MP4 and its caption and script (.txt next to it).
    {"video", "story", "caption", "seconds", "voice", "line"}."""
    parts, model = script(monday, w, with_ai)
    if not parts:
        raise RuntimeError("no usable text for the video")
    card = op.show_card(config.OUTLOOK_SERIES, op.make_card(
        monday, w["events"], w["earn"], w["now"], {}, parts[0].get("screen") or op._TH_HOOK), WHO)
    if card:
        target = next((b for b in parts if b["kind"] == "earnings"), None) or \
            next((b for b in parts if b["kind"] != "hook"), None)
        if target:
            target["card"] = card
    # the first 2 seconds: the key event big (the source is on the end slide)
    hook_body = sv.mv.hook_html(config.OUTLOOK_SERIES, parts[0].get("screen"), parts[0]["say"])
    src = _source(w)
    got = sv.make(parts, _TH_END_SAY, _DROP,
                  lambda s, i, n: sv.page(s, i, n, _TH_HEAD, hook_body, _TH_FOLLOW_SUB, src),
                  out, WHO, MAX_LETTERS, with_voice, keep_slides)
    line = date_line(monday)
    text = caption(monday, w, parts[0]["say"], line)
    sv.write_script(out, text, model, got["slides"])
    return {"video": out, "story": got["story"], "caption": text, "seconds": got["seconds"],
            "voice": got["voice"], "line": line}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--week", help="the week's Monday (YYYY-MM-DD); default: the coming Monday")
    ap.add_argument("--out", default="out/video/outlook.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true", help="post even where it is already up")
    ap.add_argument("--only", choices=vp.DESTINATIONS, help="post to just one of them")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--no-ai", action="store_true", help="the script written by code (no AI request)")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    monday = date.fromisoformat(args.week) if args.week else op.coming_monday()
    if monday.weekday() != 0:
        print("[{}] --week must be a Monday".format(WHO))
        return 1
    line = date_line(monday)
    want = [args.only] if args.only else list(vp.DESTINATIONS)
    print("[{}] \"{}\" ({})".format(WHO, line, " + ".join(want)))
    todo, failed = (want, False) if args.dry_run else vp.destinations(want, line, args.force)
    if not todo:
        print("[{}] nothing to post".format(WHO))
        return 1 if failed else 0
    w = op.week_data(monday)
    print("[{}] {} events ({} from Forex Factory), {} earnings, {} market lines".format(
        WHO, len(w["events"]), len(w["ff"] or []), len(w["earn"]), len(w["now"])))
    if not op.ranked(w["events"]) and not w["earn"]:
        print("[{}] no events and no earnings for the week of {}; no video".format(WHO, monday))
        return 1
    try:
        video = make(monday, w, Path(args.out), with_voice=not args.no_voice, with_ai=not args.no_ai,
                     keep_slides=args.dry_run)
    except Exception as exc:  # noqa: BLE001 - AI / Chrome / ffmpeg failures: logged, then exit 1
        print("[{}] can't make the video: {}: {}".format(WHO, type(exc).__name__, exc))
        return 1
    print("[{}] video {:.0f}s ({}); Story: {}".format(
        WHO, video["seconds"], video["voice"] or "no voice", "yes" if video["story"] else "too long"))
    if args.dry_run:
        print("[{}] dry run; nothing posted. Description:\n{}".format(WHO, video["caption"]))
        return 0
    if not video["voice"] and not args.no_voice:
        if not args.allow_silent:
            print("[{}] no voice-over (text-to-speech quota used up?); nothing posted. "
                  "--allow-silent posts it anyway.".format(WHO))
            return 1
        print("[{}] no voice-over; posting it silent".format(WHO))
    return 1 if vp.publish(todo, video, line) or failed else 0


if __name__ == "__main__":
    sys.exit(main())
