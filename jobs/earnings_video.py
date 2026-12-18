"""Tell the day's first earnings preview (jobs/earnings_post.py) as a short video
(1080x1920 MP4, under 60 seconds) and post it as a Facebook Reel and Story, and to
TikTok.

Run by .github/workflows/earnings_post.yml, Monday to Friday, right after the run
that posted the day's first preview (it passes the company as --ticker). Without
--ticker: the first of today's companies (earnings_post.day_list: the largest by
market value reporting today) whose report Yahoo still has on that day. Its numbers
are fetched again (Yahoo, live), as the post's are.

How it works:
  1. One Gemini request turns the preview (the report's day, the analysts' averages,
     EPS against the estimate in the last 4 quarters, price and valuation) into five
     parts: the hook, the estimate, the record, the price and what to compare on the
     day, each with a spoken text and a short line for the screen. A part with a
     number that isn't in the data, an advice word or no Thai is replaced by the one
     written by code from the same numbers (jobs/short_video.py).
  2. Gemini text-to-speech reads each part in its own request (6 with the closing
     line), all by one model (proof_video.voice), played VIDEO_TTS_SPEED times
     faster. When the video would be longer than a Story allows (60 s), parts are
     left out: the price, then what to compare.
  3. Each slide has the part's line and its spoken text as a caption; the record
     slide shows the post's card.

The company's video goes up once: the Reel's description has the date line
("🎬 <EARNINGS_SERIES> <TICKER> | ประกาศงบ <date>"); TikTok leaves a mark in Upstash Redis.

Usage:
    python -m jobs.earnings_video --dry-run                  # only make the video (out/video/)
    python -m jobs.earnings_video --ticker ORCL              # make it and post it
    python -m jobs.earnings_video --date 2026-12-09 --no-voice --no-ai --dry-run
"""
import argparse
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import ai_news as ai, config, earnings_post as ep, short_video as sv
from . import outlook_post as op, proof_post as pp, stock_post as sp, video_post as vp
from .movers_post import _tags

WHO = "earnings_video"
_ICON = "\U0001f3ac"                                              # clapper board
_TH_HEAD = {"estimate": "ตัวเลขคาดการณ์", "record": "ย้อนดู 4 ไตรมาส",   # "the estimate", "the last 4 quarters"
            "price": "ราคาและมูลค่า", "watch": "วันประกาศงบ"}        # "price and valuation", "on the day"
_TH_FOLLOW_SUB = "เจาะหุ้นใหญ่ก่อนประกาศงบ ทุกวันจันทร์ถึงศุกร์"          # "big stocks before their results, Mon to Fri"
# spoken at the end: "follow the Page: Monday to Friday we look at the big companies
# before their results. This is not investment advice."
_TH_END_SAY = ("ติดตามเพจลงทุนยังไงไว้ ทุกวันจันทร์ถึงศุกร์เราเจาะหุ้นใหญ่ก่อนประกาศงบ "
               "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ")
_PARTS = ["hook", "estimate", "record", "price", "watch"]
_DROP = ["price", "watch"]   # left out in this order when the video is too long
LETTERS = 850       # the script's length the AI is asked for (letters, without spaces)
MAX_LETTERS = 1300  # far longer: parts are left out before the voice request
_BIG_SAY = {"T": "ล้านล้านดอลลาร์", "B": "พันล้านดอลลาร์", "M": "ล้านดอลลาร์"}  # trillion / billion / million dollars

SCRIPT_PROMPT = """You write the voice-over of a vertical video under 60 seconds (Facebook Reel,
TikTok) for Thai investors: {symbol} ({name}) reports its quarterly results on {day} (US date:
before the US open or after the close). The data below was computed by code and is correct;
everything you may say is in it. Return JSON:
{{"hook": {{"say": "...", "screen": "..."}},
  "estimate": {{"say": "...", "screen": "..."}},
  "record": {{"say": "...", "screen": "..."}},
  "price": {{"say": "...", "screen": "..."}},
  "watch": {{"say": "...", "screen": "..."}}}}
- hook: the company and its report day, then its most notable fact below in one sentence
  (max ~100 letters together); a fact, not a riddle or clickbait.
- estimate: the analysts' average EPS (and its range) and revenue estimate for the quarter
  (max ~160 letters).
- record: EPS against the estimate in the last 4 quarters, with the latest quarter's numbers
  (max ~200 letters).
- price: the price against its 52-week high and the P/E against its own average (max ~160 letters).
- watch: which numbers to compare when the results come out (actual EPS and revenue against the
  averages above), as a plain fact; no guess of the result (max ~120 letters).
- "say" is read aloud: natural spoken {lang}, linking words between the parts so it sounds like
  one story. Numbers as digits, but units as words: "เปอร์เซ็นต์" not "%", "ดอลลาร์" not "$",
  "พันล้านดอลลาร์" not "B". Dates with the month's full Thai name.
- "screen" is that part's line on screen: max ~45 letters, its key fact or number, no full stop.
- The hook's "screen" is shown big in the video's first 2 seconds: max ~30 letters, built around its most striking number (e.g. "Bitcoin กลับเหนือ 48,000 ดอลลาร์"), a fact, not a question.
- All "say" texts together: about {letters} letters.
Only numbers written in the data, written the same way (same rounding). No forecast, no buy /
sell, no advice, no price target. Keep tickers and "EPS" / "P/E" in English. No emoji, hashtags,
greetings or "ครับ" / "ค่ะ" (the closing line is added).

DATA:
{data}
"""


def date_line(sym: str, nxt: Dict) -> str:
    """'🎬 <series> <TICKER> | ประกาศงบ <date>': how a repeat is spotted."""
    return "{} {} {} | {} {}".format(_ICON, config.EARNINGS_SERIES, sym, sp._TH_REPORT, ai.th_date(nxt["date"]))


# ---------- spoken numbers (the same digits as the post's) ----------

def _say_usd(v) -> str:
    return sp._money(v, "USD").lstrip("$") + " ดอลลาร์" if isinstance(v, (int, float)) else ""


def _say_big(v) -> str:
    s = sp._big(v, "USD").lstrip("$")
    return s[:-1] + " " + _BIG_SAY[s[-1]] if s and s[-1] in _BIG_SAY else s


def _say_pct(v) -> str:
    return "{:.1f} เปอร์เซ็นต์".format(abs(v))


def _say_day(d: date) -> str:
    """'วันพฤหัสบดีที่ 10 ธันวาคม'."""
    return "วัน{}ที่ {} {}".format(ai._TH_DAYS[d.weekday()], d.day, pp._TH_MONTH[d.month - 1])


# ---------- the script ----------

def data_lines(f: Dict, nxt: Dict) -> List[str]:
    """The numbers the video may use: the post's lines (written by code)."""
    facts = sp.fact_lines(f, beats=False)
    title, rows = sp.preview_lines(f, nxt)
    return ([title] + rows + facts["situation"] + facts["value"] + facts["fund"]
            + ["{} {}".format(_say_day(nxt["date"]), nxt["date"].year + 543)])


def _own(f: Dict, nxt: Dict) -> Dict[str, Tuple[str, str]]:
    """Each part as (spoken text, screen line), written by code from the post's numbers."""
    sym, fd = f["symbol"], f["fund"]
    # "<T> reports on <day>, US time: before the results, the estimate and the last 4 quarters"
    hook = "{} ประกาศงบ{} ตามเวลาสหรัฐฯ{} ก่อนงบออก มาดูตัวเลขคาดการณ์และผลงาน 4 ไตรมาสล่าสุดกัน".format(
        sym, _say_day(nxt["date"]), " ซึ่งยังเป็นวันที่คาดการณ์" if nxt.get("estimate") else "")
    est = est_screen = ""
    if nxt.get("eps_avg") is not None:
        est = "นักวิเคราะห์คาด EPS ไตรมาสนี้เฉลี่ย {}".format(_say_usd(nxt["eps_avg"]))
        est_screen = "คาด EPS {}".format(sp._money(nxt["eps_avg"], "USD"))
        if nxt.get("eps_low") is not None and nxt.get("eps_high") is not None:
            est += " ช่วงคาดการณ์ {} ถึง {}".format(_say_usd(nxt["eps_low"]).replace(" ดอลลาร์", ""),
                                                  _say_usd(nxt["eps_high"]))
        if nxt.get("rev_avg"):
            est += " และคาดรายได้ {}".format(_say_big(nxt["rev_avg"]))
            est_screen += " · รายได้ {}".format(sp._big(nxt["rev_avg"], "USD"))
    rec = rec_screen = ""
    hist = (f.get("eps_hist") or [])[-4:]
    if hist:
        last, n = hist[-1], len(hist)
        beat = sum(1 for h in hist if h["surprise"] >= 0)
        rec = ("EPS จริงสูงกว่าตัวเลขคาดการณ์ครบทั้ง {} ไตรมาสล่าสุด".format(n) if beat == n else
               "EPS จริงสูงกว่าตัวเลขคาดการณ์ {} จาก {} ไตรมาสล่าสุด".format(beat, n))
        a_s, e_s = sp._eps_pair(last["actual"], last["estimate"], "USD")
        rec += " ไตรมาสล่าสุดที่สิ้นสุดเดือน{} {} EPS {} ดอลลาร์ เทียบกับคาดการณ์ {} ดอลลาร์ {}คาด {}".format(
            pp._TH_MONTH[last["end"].month - 1], last["end"].year + 543, a_s.lstrip("$"),
            e_s.lstrip("$"), "สูงกว่า" if last["surprise"] >= 0 else "ต่ำกว่า", _say_pct(last["surprise"]))
        rec_screen = "EPS สูงกว่าคาด {} จาก {} ไตรมาส".format(beat, n)
    price = "ราคาหุ้นล่าสุด {} {}จุดสูงสุด 52 สัปดาห์ {}".format(
        _say_usd(f["close"]), "ต่ำกว่า" if f["from_hi"] < 0 else "สูงกว่า", _say_pct(f["from_hi"]))
    price_screen = "{} จากจุดสูงสุด 52 สัปดาห์".format(sp._pct(f["from_hi"]))
    pe = fd.get("pe") or {}
    if pe.get("current") is not None:
        price += " P/E {} เท่า".format(sp._x(pe["current"]))
        price_screen = "P/E {} เท่า".format(sp._x(pe["current"]))
        if pe.get("avg5") is not None:
            price += " เทียบกับค่าเฉลี่ย {} ปีของตัวเอง {} เท่า".format(fd.get("years") or 5, sp._x(pe["avg5"]))
            price_screen += " · เฉลี่ย {} ปี {} เท่า".format(fd.get("years") or 5, sp._x(pe["avg5"]))
    watch = watch_screen = ""
    if nxt.get("eps_avg") is not None:
        # "on <day>, see how the actual EPS compares with the estimate"
        watch = "{} มาดูกันว่า EPS จริงจะออกมาเทียบกับตัวเลขคาดการณ์ {} อย่างไร".format(
            _say_day(nxt["date"]), _say_usd(nxt["eps_avg"]))
        watch_screen = "EPS จริง เทียบกับคาด {}".format(sp._money(nxt["eps_avg"], "USD"))
    return {"hook": (hook, ""), "estimate": (est, est_screen), "record": (rec, rec_screen),
            "price": (price, price_screen), "watch": (watch, watch_screen)}


def script(f: Dict, nxt: Dict, with_ai: bool = True) -> Tuple[List[Dict], Optional[str]]:
    """([{"kind", "say", "screen"}] of the video's parts, model)."""
    data = data_lines(f, nxt)
    raw, model = {}, None
    if with_ai and config.GEMINI_API_KEY:
        out, model = ai._ask(config.GEMINI_API_KEY, SCRIPT_PROMPT.format(
            symbol=f["symbol"], name=f["name"], day=ai.th_date(nxt["date"]), lang=config.AI_SOCIAL_LANG,
            letters=LETTERS, data="\n".join(data)))
        raw = out if isinstance(out, dict) else {}
        print("[{}] script: {}".format(WHO, model if raw else "no answer; written by code"))
    allowed = set(pp._NUM.findall("\n".join(data)))
    return sv.beats(_PARTS, raw, _own(f, nxt), allowed, WHO), model if raw else None


# ---------- the video ----------

def caption(f: Dict, nxt: Dict, hook: str, line: str) -> str:
    """The Reel / TikTok description: hook, date line (how a repeat is spotted), the
    report's lines, disclaimer, source, hashtags (max 2,200 characters)."""
    tags = []
    own = str(config.EARNINGS_TAGS).split()
    _tags(own[:1] + [f["symbol"].split(".")[0]] + own[1:], 6, tags)
    title, rows = sp.preview_lines(f, nxt)
    lines = [hook, line, "", "\U0001f5d3️ " + title] + rows + [
        "", "⚠️ " + op._TH_DISCLAIMER, "\U0001f4f0 {}: Yahoo Finance".format(ai._TH_SOURCES), " ".join(tags)]
    return "\n".join(lines)[:2200]


def make(f: Dict, nxt: Dict, out: Path, with_voice: bool = True, with_ai: bool = True,
         keep_slides: bool = False) -> Dict:
    """Write the MP4 and its caption and script (.txt next to it).
    {"video", "story" (the video when it fits a Story, else None), "caption", "seconds", "voice", "line"}."""
    parts, model = script(f, nxt, with_ai)
    if not parts:
        raise RuntimeError("no usable text for the video")
    try:
        card = sp._card(f, sp.fact_lines(f, beats=False), nxt)
    except Exception as exc:  # noqa: BLE001 - no card: the slide shows its line instead
        print("[{}] no card: {}".format(WHO, exc))
        card = None
    if card:
        target = next((b for b in parts if b["kind"] == "record"), None) or \
            next((b for b in parts if b["kind"] != "hook"), None)
        if target:
            target["card"] = card
    sector = sp._SECTOR_TH.get(f["sector"], f["sector"])
    src = "{}: Yahoo Finance".format(ai._TH_SOURCES)
    # the first 2 seconds: the key fact big, the report day small (the source is on the end slide)
    hook_body = sv.mv.hook_html(config.EARNINGS_SERIES, parts[0].get("screen"), parts[0]["say"], " · ".join(
        x for x in ("{} {}".format(sp._TH_REPORT, ai.th_date(nxt["date"])), f["name"], sector) if x))
    got = sv.make(parts, _TH_END_SAY, _DROP,
                  lambda s, i, n: sv.page(s, i, n, _TH_HEAD, hook_body, _TH_FOLLOW_SUB, src),
                  out, WHO, MAX_LETTERS, with_voice, keep_slides)
    line = date_line(f["symbol"], nxt)
    text = caption(f, nxt, parts[0]["say"], line)
    sv.write_script(out, text, model, got["slides"])
    return {"video": out, "story": got["story"], "caption": text, "seconds": got["seconds"],
            "voice": got["voice"], "line": line}


def pick(day: date, ticker: Optional[str]) -> Optional[Tuple[str, Dict]]:
    """(symbol, next_report) of the video's company: --ticker, else the first of
    today's list whose report Yahoo still has on that day; None when there is none."""
    if ticker:
        sym = ticker.strip().upper()
        nxt = ep.report_of(sym, day)
        return (sym, nxt) if nxt else None
    for r in ep.day_list(day) or []:
        nxt = ep.report_of(r["symbol"], day)
        if nxt:
            return r["symbol"], nxt
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--date", help="the run's day (Thai date, YYYY-MM-DD); default: today")
    ap.add_argument("--ticker", help="this company instead of the day's first (it must report that day)")
    ap.add_argument("--out", default="out/video/earnings.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true", help="post even where it is already up")
    ap.add_argument("--only", choices=vp.DESTINATIONS, help="post to just one of them")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--no-ai", action="store_true", help="the script written by code (no AI request)")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    day = date.fromisoformat(args.date) if args.date else datetime.now(op.TH_TZ).date()
    got = pick(day, args.ticker)
    if not got:
        print("[{}] no company to tell on {}; no video".format(WHO, day))
        return 1 if args.ticker else 0
    sym, nxt = got
    line = date_line(sym, nxt)
    want = [args.only] if args.only else list(vp.DESTINATIONS)
    print("[{}] \"{}\" ({})".format(WHO, line, " + ".join(want)))
    todo, failed = (want, False) if args.dry_run else vp.destinations(want, line, args.force)
    if not todo:   # before the slow data, video and voice requests
        print("[{}] nothing to post".format(WHO))
        return 1 if failed else 0
    try:
        f = sp.gather(sym)
        video = make(f, nxt, Path(args.out), with_voice=not args.no_voice, with_ai=not args.no_ai,
                     keep_slides=args.dry_run)
    except Exception as exc:  # noqa: BLE001 - Yahoo / AI / Chrome / ffmpeg failures: logged, then exit 1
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
