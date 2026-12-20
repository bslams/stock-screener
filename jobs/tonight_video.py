"""Tell tonight's watchlist (jobs/tonight_post.py, Monday to Friday 19:00) as a short
vertical video (1080x1920 MP4, under 60 seconds) and post it to TikTok and YouTube (a
Short) only: no Facebook Reel or Story, no Instagram (the Page already has the post).

Run by .github/workflows/tonight_post.yml right after the post. Tonight's data is read
again from the same sources (tonight_post: the Forex Factory feed, data/screener.json,
data/markets.json), so the events, times and numbers are the post's.

How it works:
  1. One Gemini request turns tonight into four parts: the hook, the key events (the
     most important ones with their Thai time, the key one's forecast), the big companies
     reporting today and where US markets last closed, each with a spoken text and a short
     line for the screen. A part with a number that isn't in the data, an advice word or
     no Thai is replaced by the one written by code (jobs/short_video.py).
  2. Gemini text-to-speech reads each part in its own request (5 with the closing line),
     played VIDEO_TTS_SPEED times faster. When the video would be longer than 60 seconds,
     parts are left out: the markets, then the earnings.
  3. The earnings slide (else the events slide) shows the post's card (tonight's events
     and the reporting tickers).

Where it goes: TONIGHT_VIDEO_DESTINATIONS (default tiktok,youtube); each is skipped while
its settings are empty. A night's video goes up once: TikTok and YouTube leave a mark in
Upstash Redis under the date line ("🎬 <TONIGHT_SERIES> | <date>"); --force posts it again.
No video on a night with no event and no earnings (no post either).

Usage:
    python -m jobs.tonight_video --dry-run                   # only make the video (out/video/)
    python -m jobs.tonight_video                             # make it and post it
    python -m jobs.tonight_video --date 2026-12-18 --no-voice --no-ai --dry-run
"""
import argparse
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import ai_news as ai, config, short_video as sv
from . import hashtags as ht
from . import outlook_post as op, outlook_video as ov, proof_post as pp, video_post as vp
from . import tonight_post as tp

WHO = "tonight_video"
_ICON = "\U0001f3ac"                                              # clapper board
_WANTED = ["tiktok", "youtube"]
_TH_HEAD = {"events": "ตัวเลขเศรษฐกิจคืนนี้", "earnings": "ประกาศงบวันนี้",  # "tonight's data", "reporting today"
            "markets": "ตลาดสหรัฐฯ"}                               # "US markets"
_TH_FOLLOW_SUB = "สรุปปัจจัยที่ต้องติดตามคืนนี้ ทุกเย็นวันจันทร์ถึงศุกร์"    # "what to watch tonight, every weekday evening"
# spoken at the end: "follow the Page: every weekday evening we sum up what to watch
# tonight. This is not investment advice."
_TH_END_SAY = ("ติดตามเพจลงทุนยังไงไว้ ทุกเย็นวันจันทร์ถึงศุกร์เราสรุปปัจจัยที่ต้องติดตามคืนนี้ "
               "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ")
_PARTS = ["hook", "events", "earnings", "markets"]
_DROP = ["markets", "earnings"]   # left out in this order when the video is too long
LETTERS = 750
MAX_LETTERS = 1200
SAY_EVENTS, SAY_EARNINGS = 3, 4   # events / companies in the code-written parts
DATA_EVENTS = 6                   # events the AI is shown (the most important)
_MARKETS = (("us", "S&P 500"), ("ndx", "Nasdaq 100"))

SCRIPT_PROMPT = """You write the voice-over of a vertical video under 60 seconds (TikTok, YouTube
Shorts) for Thai investors: what to watch tonight ({day}, 19:00 to 06:00 Thai time), posted at
19:00 Thai time. The data below was computed by code and is correct; everything you may say is in
it. Return JSON:
{{"hook": {{"say": "...", "screen": "..."}},
  "events": {{"say": "...", "screen": "..."}},
  "earnings": {{"say": "...", "screen": "..."}},
  "markets": {{"say": "...", "screen": "..."}}}}
- hook: tonight's most important event (marked KEY) or earnings, with its Thai time, as one
  sentence (max ~100 letters); a fact, not a riddle or clickbait.
- events: the 2 or 3 most important events below in time order, each with its Thai time (an event
  after midnight: its time as written and the morning given, e.g. "02:00 น. เช้าวันพุธ"), and the
  KEY event's forecast and previous value when given; one short clause on what the KEY event
  tells investors (general knowledge, no guess of the result) (max ~220 letters).
- earnings: the biggest companies reporting today, before the US open or after the close (the
  data has no time of day) (max ~150 letters).
- markets: where 2 or 3 of the US markets below last closed, with that session's day
  (max ~150 letters).
- When EVENTS is "(none)", return "events" as {{}}; when EARNINGS is "(none)", "earnings" as {{}}.
- Call tonight "คืนนี้".
- "say" is read aloud: natural spoken {lang}, linking words between the parts so it sounds like
  one story. Numbers as digits, but units as words: "เปอร์เซ็นต์" not "%", "พัน" not "K".
  Times as written ("20:30 น.").
- "screen" is that part's line on screen: max ~45 letters, its key fact, no full stop.
- The hook's "screen" is shown big in the video's first 2 seconds: max ~30 letters, built around
  tonight's key event and its time (e.g. "เงินเฟ้อ CPI สหรัฐฯ 20:30 น."), a fact, not a question.
- All "say" texts together: about {letters} letters.
Only numbers written below, written the same way. No forecast of any result or of the market, no
buy / sell / hold, no advice. Keep company names, tickers and abbreviations (CPI, PMI, GDP, PCE,
Fed, ECB, BOJ, S&P 500, VIX) in English. No emoji, hashtags, greetings or "ครับ" / "ค่ะ" (the
closing line is added).

DATA:
{data}
"""


def date_line(day: date) -> str:
    """'🎬 <series> | <the day>': the TikTok / YouTube repeat mark."""
    return "{} {} | {}".format(_ICON, config.TONIGHT_SERIES, ai.th_date(day))


# ---------- spoken words ----------

def _morning(e: Dict, day: date) -> str:
    """'เช้าวันพุธ' ("the morning of Wednesday") for an event after midnight, else ""."""
    return "" if e["day"] == day else "เช้าวัน" + ai._TH_DAYS[e["day"].weekday()]


def _say_event(e: Dict, day: date, numbers: bool) -> str:
    """'เงินเฟ้อ CPI ของสหรัฐฯ เวลา 20:30 น. ตลาดคาด 0.3 เปอร์เซ็นต์ ครั้งก่อน ...'
    (an event after midnight: '... เวลา 02:00 น. เช้าวันพุธ')."""
    s = ov._say_event(dict(e, time=None), False, day=False)   # the name and the country
    if e["time"]:
        s += " เวลา {} น.".format(e["time"]) + (" " + _morning(e, day) if _morning(e, day) else "")
    if numbers and e["forecast"]:
        s += " ตลาดคาด " + ov._say_value(e["forecast"])
    if numbers and e["previous"]:
        s += " ครั้งก่อน " + ov._say_value(e["previous"])
    return s


def _say_pc(v: float) -> str:
    return "{} {:.2f} เปอร์เซ็นต์".format("บวก" if v >= 0 else "ลบ", abs(v))


# ---------- the script ----------

def _session(markets: Dict) -> Optional[date]:
    try:
        return date.fromisoformat(str(next((r for r in markets.get("markets") or [] if r.get("key") == "us"),
                                           {}).get("date")))
    except ValueError:
        return None


def data_lines(day: date, w: Dict) -> List[str]:
    """What the AI may use: tonight, its most important events, the earnings and the
    market lines, as the post shows them."""
    events, order = w["events"], op.ranked(w["events"])
    out = ["TONIGHT: {} ({})".format(ai.th_date(day), day.strftime("%A %d %B %Y")), "", "EVENTS (Thai time):"]
    for i in ov._top(events, DATA_EVENTS, distinct=True):
        e = events[i - 1]
        out.append("- {}{} | {} | {}{}{}{}".format(
            e["time"] + " น." if e["time"] else "all day",
            " ({})".format(_morning(e, day)) if _morning(e, day) else "",
            ov._COUNTRY.get(e["country"], e["country"]), op.event_name(e),
            " | {} {}".format(op._TH_FORECAST, e["forecast"]) if e["forecast"] else "",
            " | {} {}".format(op._TH_PREVIOUS, e["previous"]) if e["previous"] else "",
            " | KEY" if order and i == order[0] else ""))
    if not order:
        out.append("(none)")
    out += ["", "EARNINGS (S&P 500 companies reporting today, the largest by revenue first):"]
    out += ["- {} ({}){}".format(x["name"], x["symbol"], " (" + op._TH_EST + ")" if x["estimate"] else "")
            for x in w["earn"]] or ["(none)"]
    session = w["session"]
    out += ["", "WHERE US MARKETS LAST CLOSED{}:".format(
        " (session of {}, {})".format(ov._say_day(session), session.isoformat()) if session else "")]
    out += w["us"] or ["(none)"]
    return out


def _own(day: date, w: Dict) -> Dict[str, Tuple[str, str]]:
    """Each part as (spoken text, screen line), written by code from the post's data."""
    events, earn, order = w["events"], w["earn"], op.ranked(w["events"])
    out = {}
    if order:
        top = events[order[0] - 1]
        # "tonight's highlight: <event>; what to watch tonight"
        out["hook"] = ("คืนนี้ ไฮไลต์คือ{} มาดูปัจจัยที่ต้องติดตามกัน".format(_say_event(top, day, False)),
                       "{} {} น.".format(op.short_name(top), top["time"]) if top["time"] else op.short_name(top))
        ids = ov._top(events, SAY_EVENTS, distinct=True)
        said = [("ต่อด้วย" if n else "") + _say_event(events[i - 1], day, i == order[0]) for n, i in enumerate(ids)]
        out["events"] = ("ตัวเลขที่ต้องจับตาคืนนี้ " + " ".join(said),
                         "{} ตัวเลขสำคัญคืนนี้".format(len(ids)) if len(ids) > 1 else out["hook"][1])
    if earn:
        names = [x["name"] for x in earn[:SAY_EARNINGS]]
        # "big US companies reporting today, before the open or after the close: A, B and C"
        say = "บริษัทใหญ่ในสหรัฐฯ ที่ประกาศงบวันนี้ ก่อนตลาดเปิดหรือหลังตลาดปิด ได้แก่ {}".format(
            " และ ".join([" ".join(names[:-1]), names[-1]]) if len(names) > 1 else names[0])
        one = len(earn) == 1
        out["earnings"] = (say, "{} ({}) ประกาศงบ".format(names[0], earn[0]["symbol"]) if one
                           else "{} บริษัทใหญ่ใน S&P 500 ประกาศงบ".format(len(earn)))
        if "hook" not in out:
            # "tonight <A> reports" / "tonight big US companies report, led by <A>"
            out["hook"] = (("คืนนี้ {} ประกาศงบ".format(names[0]) if one else
                            "คืนนี้ บริษัทใหญ่ในสหรัฐฯ ประกาศงบ นำโดย {}".format(names[0]))
                           + " มาดูปัจจัยที่ต้องติดตามกัน",
                           "{} ประกาศงบวันนี้".format(names[0]) if one
                           else "{} บริษัทใหญ่ประกาศงบวันนี้".format(len(earn)))
    rows = {r.get("key"): r for r in (w["markets"] or {}).get("markets") or []}
    said, screen = [], ""
    for k, name in _MARKETS:
        r = rows.get(k) or {}
        if not isinstance(r.get("close"), (int, float)) or not isinstance(r.get("d1_pct"), (int, float)):
            continue
        said.append("{} ปิดที่ {:,.2f} จุด {}".format(name, r["close"], _say_pc(r["d1_pct"])))
        if k == "us":
            screen = "S&P 500 {:+.2f}%".format(r["d1_pct"])
    vix = rows.get("vix") or {}
    if isinstance(vix.get("close"), (int, float)):
        said.append("VIX ดัชนีความกลัวอยู่ที่ {:.2f}".format(vix["close"]))
    if said:
        when = " " + ov._say_day(w["session"]) if w["session"] else ""
        # "US markets, the last session<day>: ..."
        out["markets"] = ("ตลาดสหรัฐฯ รอบล่าสุด{} {}".format(when, " ".join(said)),
                          screen or "ตลาดสหรัฐฯ รอบล่าสุด")
    return out


def script(day: date, w: Dict, with_ai: bool = True) -> Tuple[List[Dict], Optional[str]]:
    """([{"kind", "say", "screen"}] of the video's parts, model)."""
    data = data_lines(day, w)
    raw, model = {}, None
    if with_ai and config.GEMINI_API_KEY:
        out, model = ai._ask(config.GEMINI_API_KEY, SCRIPT_PROMPT.format(
            day=ai.th_date(day), lang=config.AI_SOCIAL_LANG, letters=LETTERS, data="\n".join(data)))
        raw = out if isinstance(out, dict) else {}
        print("[{}] script: {}".format(WHO, model if raw else "no answer; written by code"))
    # "500" / "100": the indexes' names ("S&P 500", "Nasdaq 100"), not figures
    allowed = set(pp._NUM.findall("\n".join(data))) | {"500", "100"}
    # no events / earnings part without them
    parts = [p for p in _PARTS if (p != "events" or op.ranked(w["events"])) and (p != "earnings" or w["earn"])]
    return sv.beats(parts, raw, _own(day, w), allowed, WHO), model if raw else None


def _source(w: Dict) -> str:
    """The post's sources line: "ที่มา: ปฏิทินเศรษฐกิจ Forex Factory · ..."."""
    names = (([op._TH_SRC_CAL] if w["events"] else []) + ([op._TH_SRC_EARN] if w["earn"] else [])
             + ([op._TH_SRC_PRICES] if w["us"] else []))
    return "{}: {}".format(ai._TH_SOURCES, " · ".join(names or [op._TH_SRC_PRICES]))


def caption(day: date, w: Dict, hook: str, line: str) -> str:
    """The TikTok / YouTube description: hook (YouTube's title), date line, tonight's key
    events, the earnings, disclaimer, source, hashtags (max 2,200 characters)."""
    events, earn = w["events"], w["earn"]
    text = [hook, line]
    ids = ov._top(events, op.CARD_EVENTS)
    if ids:
        text += ["", tp._TH_CAL]
        for i in ids:
            e = events[i - 1]
            when = e["time"] + " น." if e["time"] else ""
            if _morning(e, day):
                when += " ({})".format(_morning(e, day))
            text.append(" ".join(p for p in (op._FLAG.get(e["country"], ""), when, op.short_name(e)) if p))
    if earn:
        text += ["", tp._TH_EARN, ", ".join("{} ({}){}".format(x["name"], x["symbol"], "*" if x["estimate"] else "")
                                            for x in earn)]
        if any(x["estimate"] for x in earn):
            text.append("* " + op._TH_EST)
    text += ["", "⚠️ " + op._TH_DISCLAIMER, _source(w), "", " ".join(ht.pick(config.TONIGHT_TAGS))]
    return "\n".join(text)[:2200]


def make(day: date, w: Dict, out: Path, with_voice: bool = True, with_ai: bool = True,
         keep_slides: bool = False) -> Dict:
    """Write the MP4 and its caption and script (.txt next to it).
    {"video", "story", "caption", "seconds", "voice", "line"}."""
    parts, model = script(day, w, with_ai)
    if not parts:
        raise RuntimeError("no usable text for the video")
    events = w["events"]
    card = op.show_card(config.TONIGHT_SERIES, {
        "hook": parts[0].get("screen") or tp._TH_HOOK, "date": ai.th_date(day),
        "source": op.card_source(bool(events), bool(w["earn"] or w["us"])),
        "sections": [{"title": op.strip_icon(tp._TH_CAL), "rows": tp._card_rows(events, {}, day)},
                     op.earn_section(op.strip_icon(tp._TH_EARN), w["earn"])]}, WHO)
    if card:
        target = next((b for b in parts if b["kind"] == "earnings"), None) or \
            next((b for b in parts if b["kind"] == "events"), None)
        if target:
            target["card"] = card
    # the first 2 seconds: the key event big (the source is on the end slide)
    hook_body = sv.mv.hook_html(config.TONIGHT_SERIES, parts[0].get("screen"), parts[0]["say"])
    src = _source(w)
    got = sv.make(parts, _TH_END_SAY, _DROP,
                  lambda s, i, n: sv.page(s, i, n, _TH_HEAD, hook_body, _TH_FOLLOW_SUB, src),
                  out, WHO, MAX_LETTERS, with_voice, keep_slides)
    line = date_line(day)
    text = caption(day, w, parts[0]["say"], line)
    sv.write_script(out, text, model, got["slides"])
    return {"video": out, "story": got["story"], "caption": text, "seconds": got["seconds"],
            "voice": got["voice"], "line": line}


def wanted() -> List[str]:
    """The destinations of TONIGHT_VIDEO_DESTINATIONS (TikTok / YouTube only)."""
    names = [n.strip().lower() for n in config.TONIGHT_VIDEO_DESTINATIONS.split(",") if n.strip()]
    for n in names:
        if n not in _WANTED:
            print("[{}] TONIGHT_VIDEO_DESTINATIONS: \"{}\" ignored (only {})".format(WHO, n, ", ".join(_WANTED)))
    return [d for d in _WANTED if d in names]


def tonight_data(day: date) -> Dict:
    """Tonight's data, as tonight_post reads it: {"ff" (None when the feed failed),
    "events", "earn", "us" (market lines), "session", "markets"}."""
    ff = tp.ff_tonight(day)
    markets = op._fresh(config.MARKETS_JSON) or {}
    us, session = tp.us_lines(markets)
    return {"ff": ff, "events": ff or [], "earn": tp.earnings(op._fresh(config.SCREENER_JSON) or {}, day),
            "us": us, "session": session or _session(markets), "markets": markets}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--date", help="the day (Thai date, YYYY-MM-DD); default: today")
    ap.add_argument("--out", default="out/video/tonight.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true", help="post even where it is already up")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--no-ai", action="store_true", help="the script written by code (no AI request)")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    day = date.fromisoformat(args.date) if args.date else datetime.now(op.TH_TZ).date()
    if day.weekday() >= 5:
        print("[{}] {} is a weekend; no video".format(WHO, day))
        return 0
    line = date_line(day)
    want = _WANTED if args.dry_run else wanted()
    print("[{}] \"{}\" ({})".format(WHO, line, " + ".join(want) or "nowhere"))
    if not want:
        print("[{}] no destination; nothing posted".format(WHO))
        return 0
    todo, failed = (want, False) if args.dry_run else vp.destinations(want, line, args.force)
    if not todo:   # before the slow AI and voice requests
        print("[{}] nothing to post".format(WHO))
        return 1 if failed else 0
    w = tonight_data(day)
    print("[{}] {} events, {} earnings, {} market lines".format(WHO, len(w["events"]), len(w["earn"]), len(w["us"])))
    if not op.ranked(w["events"]) and not w["earn"]:   # a holiday alone isn't a video (nor a post)
        print("[{}] no events and no earnings tonight; no video".format(WHO))
        return 1 if w["ff"] is None else 0
    try:
        video = make(day, w, Path(args.out), with_voice=not args.no_voice, with_ai=not args.no_ai,
                     keep_slides=args.dry_run)
    except Exception as exc:  # noqa: BLE001 - AI / Chrome / ffmpeg failures: logged, then exit 1
        print("[{}] can't make the video: {}: {}".format(WHO, type(exc).__name__, exc))
        return 1
    print("[{}] video {:.0f}s ({})".format(WHO, video["seconds"], video["voice"] or "no voice"))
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
