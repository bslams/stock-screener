"""Tell a results post (jobs/results_post.py) as a short story video (1080x1920 MP4,
under 60 seconds) and post it as a Facebook Story, Reel and / or YouTube Short.

Run by .github/workflows/results_post.yml when its "video" input is set, right after
the run that posted the results (it passes the company as --ticker). Without --ticker:
the first company of results_post.day_list that Yahoo's EPS record has.

The parts: the hook, EPS against the estimate, the quarter's revenue and profit, the
share price since the report and the EPS record; Gemini writes them from the post's
numbers, a part it gets wrong is written by code (jobs/short_video.py). The video
goes up once per destination: the Reel's description has the date line
("🎬 <RESULTS_SERIES> <TICKER> | ไตรมาสสิ้นสุด <date>"); the Short leaves a mark in
Upstash Redis.

Usage:
    python -m jobs.results_video --ticker CRM --dry-run           # only make the video (out/video/)
    python -m jobs.results_video --ticker CRM --only story,reel   # make it and post it there
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import ai_news as ai, config, earnings_video as ev, outlook_post as op, proof_post as pp
from . import results_post as rp, short_video as sv, stock_post as sp, video_post as vp
from .movers_post import _tags

WHO = "results_video"
_ICON = "\U0001f3ac"                                              # clapper board
DESTINATIONS = {"story": "story", "reel": "reel", "short": "youtube",
                "ig_reel": "ig_reel", "ig_story": "ig_story"}
_TH_HEAD = {"eps": "EPS เทียบคาดการณ์", "revenue": "รายได้และกำไร",      # "EPS vs the estimate", "revenue and profit"
            "price": "ราคาหลังประกาศงบ", "record": "ย้อนดู 4 ไตรมาส"}    # "price since the report", "last 4 quarters"
_TH_FOLLOW_SUB = "สรุปงบหุ้นใหญ่หลังประกาศ ทุกวันจันทร์ถึงศุกร์"          # "big stocks' results, Mon to Fri"
# "follow the Page: Monday to Friday we sum up the big companies' results. This is not investment advice."
_TH_END_SAY = ("ติดตามเพจลงทุนยังไงไว้ ทุกวันจันทร์ถึงศุกร์เราสรุปงบหุ้นใหญ่หลังประกาศ "
               "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ")
_PARTS = ["hook", "eps", "revenue", "price", "record"]
_DROP = ["record", "revenue"]   # left out in this order when the video is too long
LETTERS = 850
MAX_LETTERS = 1300

SCRIPT_PROMPT = """You write the voice-over of a vertical story video under 60 seconds (Facebook
Story / Reel, YouTube Short) for Thai investors: {symbol} ({name}) has just reported its results
for the quarter that ended {end}. The data below was computed by code and is correct; everything
you may say is in it. Return JSON:
{{"hook": {{"say": "...", "screen": "..."}},
  "eps": {{"say": "...", "screen": "..."}},
  "revenue": {{"say": "...", "screen": "..."}},
  "price": {{"say": "...", "screen": "..."}},
  "record": {{"say": "...", "screen": "..."}}}}
- hook: the company has reported, and its most notable result below in one sentence (max ~100
  letters); a fact, not a riddle or clickbait.
- eps: actual EPS against the analysts' estimate and by how much (max ~160 letters).
- revenue: the quarter's revenue, net profit and margin when the data has them (max ~160 letters).
- price: the share price since the report against the close before it (max ~140 letters).
- record: EPS against the estimate in the last 4 quarters (max ~160 letters).
- Tell it as one story: "say" is read aloud in natural spoken {lang}, with linking words between
  the parts. Numbers as digits, but units as words: "เปอร์เซ็นต์" not "%", "ดอลลาร์" not "$",
  "พันล้านดอลลาร์" not "B". Dates with the month's full Thai name.
- "screen" is that part's line on screen: max ~45 letters, its key fact or number, no full stop.
- The hook's "screen" is shown big in the first 2 seconds: max ~30 letters, built around its most
  striking number, a fact, not a question.
- All "say" texts together: about {letters} letters.
Only numbers written in the data, written the same way (same rounding). No forecast, no buy /
sell, no advice, no price target. Keep tickers and "EPS" in English. No emoji, hashtags,
greetings or "ครับ" / "ค่ะ" (the closing line is added).

DATA:
{data}
"""


def date_line(sym: str, end) -> str:
    """'🎬 <series> <TICKER> | ไตรมาสสิ้นสุด <date>': how a repeat is spotted."""
    return sp.results_line(sym, end).replace(sp._RESULTS_ICON, _ICON, 1)


def _side(v) -> str:
    return "สูงกว่า" if v > 0 else "ต่ำกว่า" if v < 0 else "เท่ากับ"   # above / below / on


def _own(f: Dict, rep: Dict) -> Dict[str, Tuple[str, str]]:
    """Each part as (spoken text, screen line), written by code from the post's numbers."""
    sym, h = f["symbol"], f["eps_hist"][-1]
    hook = "{} ประกาศงบแล้ว EPS {}ตัวเลขคาดการณ์ {}".format(sym, _side(h["surprise"]), ev._say_pct(h["surprise"]))
    hook_screen = "EPS {}คาด {}".format(_side(h["surprise"]), sp._pct(h["surprise"]))
    a_s, e_s = sp._eps_pair(h["actual"], h["estimate"], "USD")
    eps = "EPS จริง {} ดอลลาร์ {}ตัวเลขคาดการณ์ {} ดอลลาร์".format(
        a_s.lstrip("$"), _side(h["surprise"]), e_s.lstrip("$"))
    eps_screen = "EPS {} · คาด {}".format(a_s, e_s)
    rev = rev_screen = ""
    q = f.get("quarter")
    if q and q.get("revenue") and f.get("fin_end") == h["end"]:
        rev = "รายได้ไตรมาสนี้ {}".format(ev._say_big(q["revenue"]))
        rev_screen = "รายได้ {}".format(sp._big(q["revenue"], "USD"))
        if q.get("earnings") is not None:
            rev += " กำไรสุทธิ {} อัตรากำไรสุทธิ {} เปอร์เซ็นต์".format(ev._say_big(q["earnings"]), sp._x(q["margin"]))
    price = price_screen = ""
    rx = sp.reaction(f, rep)
    if rx:
        price = "ราคาหุ้นหลังประกาศงบ {} {}ราคาปิดก่อนประกาศงบ {}".format(
            ev._say_usd(rx["price"]), "สูงกว่า" if rx["pct"] >= 0 else "ต่ำกว่า", ev._say_pct(rx["pct"]))
        price_screen = "{} หลังประกาศงบ".format(sp._pct(rx["pct"]))
    rec = rec_screen = ""
    b = f.get("beats")
    if b:
        rec = "EPS สูงกว่าตัวเลขคาดการณ์ {} จาก {} ไตรมาสล่าสุด".format(b["beat"], b["of"])
        rec_screen = "สูงกว่าคาด {} จาก {} ไตรมาส".format(b["beat"], b["of"])
    return {"hook": (hook, hook_screen), "eps": (eps, eps_screen), "revenue": (rev, rev_screen),
            "price": (price, price_screen), "record": (rec, rec_screen)}


def script(f: Dict, rep: Dict, with_ai: bool = True) -> Tuple[List[Dict], Optional[str]]:
    """([{"kind", "say", "screen"}] of the video's parts, model)."""
    facts = sp.fact_lines(f, beats=False, fwd=True, quarter=False)
    title, rows = sp.result_lines(f, rep)
    data = [title] + rows + facts["situation"] + facts["value"]
    raw, model = {}, None
    if with_ai and config.GEMINI_API_KEY:
        out, model = ai._ask(config.GEMINI_API_KEY, SCRIPT_PROMPT.format(
            symbol=f["symbol"], name=f["name"], end=ai.th_date(f["eps_hist"][-1]["end"]),
            lang=config.AI_SOCIAL_LANG, letters=LETTERS, data="\n".join(data)))
        raw = out if isinstance(out, dict) else {}
        print("[{}] script: {}".format(WHO, model if raw else "no answer; written by code"))
    allowed = set(pp._NUM.findall("\n".join(data)))
    return sv.beats(_PARTS, raw, _own(f, rep), allowed, WHO), model if raw else None


def caption(f: Dict, rep: Dict, hook: str, line: str) -> str:
    """The Reel / Short description (max 2,200 characters)."""
    tags = []
    own = str(config.RESULTS_TAGS).split()
    _tags(own[:1] + [f["symbol"].split(".")[0]] + own[1:], 6, tags)
    title, rows = sp.result_lines(f, rep)
    lines = [hook, line, "", "\U0001f4cb " + title] + rows + [
        "", "⚠️ " + op._TH_DISCLAIMER, "\U0001f4f0 {}: Yahoo Finance".format(ai._TH_SOURCES), " ".join(tags)]
    return "\n".join(lines)[:2200]


def make(f: Dict, rep: Dict, out: Path, with_voice: bool = True, with_ai: bool = True,
         keep_slides: bool = False) -> Dict:
    """Write the MP4 and its caption. {"video", "story", "caption", "seconds", "voice", "line"}."""
    parts, model = script(f, rep, with_ai)
    if not parts:
        raise RuntimeError("no usable text for the video")
    try:
        card = sp._card(f, sp.fact_lines(f, beats=False, fwd=True, quarter=False), None, rep)
    except Exception as exc:  # noqa: BLE001 - no card: the slide shows its line instead
        print("[{}] no card: {}".format(WHO, exc))
        card = None
    target = next((b for b in parts if b["kind"] == "record"), None) or \
        next((b for b in parts if b["kind"] != "hook"), None)
    if card and target:
        target["card"] = card
    src = "{}: Yahoo Finance".format(ai._TH_SOURCES)
    hook_body = sv.mv.hook_html(config.RESULTS_SERIES, parts[0].get("screen"), parts[0]["say"], " · ".join(
        x for x in ("{} {}".format(sp._TH_REPORT, ai.th_date(rep["date"])), f["name"]) if x))
    got = sv.make(parts, _TH_END_SAY, _DROP,
                  lambda s, i, n: sv.page(s, i, n, _TH_HEAD, hook_body, _TH_FOLLOW_SUB, src),
                  out, WHO, MAX_LETTERS, with_voice, keep_slides)
    line = date_line(f["symbol"], f["eps_hist"][-1]["end"])
    text = caption(f, rep, parts[0]["say"], line)
    sv.write_script(out, text, model, got["slides"])
    return {"video": out, "story": got["story"], "caption": text, "seconds": got["seconds"],
            "voice": got["voice"], "line": line}


def pick(ticker: Optional[str]) -> Optional[Dict]:
    """The video's company (a results_post row): --ticker, else the first that reported
    in the last RESULTS_HOURS hours and is in Yahoo's EPS record; None when there is none."""
    now = datetime.now(timezone.utc)
    rows = [rp.ticker_row(ticker, now)] if ticker else rp.day_list(now, config.RESULTS_HOURS) or []
    for r in rows:
        if r and rp.reported_quarter(r["symbol"], r["date"]):
            return r
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ticker", help="this company (it reported in the last {} days)".format(rp.TICKER_DAYS))
    ap.add_argument("--only", default="story,reel,short,ig_reel,ig_story",
                    help="comma-separated: story,reel,short,ig_reel,ig_story (default: all)")
    ap.add_argument("--out", default="out/video/results.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true", help="post even where it is already up")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--no-ai", action="store_true", help="the script written by code (no AI request)")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    names = [s.strip().lower() for s in args.only.split(",") if s.strip()]
    bad = [s for s in names if s not in DESTINATIONS]
    if bad or not names:
        print("[{}] --only: {} (choose from story, reel, short, ig_reel, ig_story)".format(WHO, ", ".join(bad) or "empty"))
        return 1
    want = [d for d in vp.DESTINATIONS if d in {DESTINATIONS[s] for s in names}]   # the Reel before its Story

    r = pick(args.ticker)
    if not r:
        print("[{}] no company to tell; no video".format(WHO))
        return 1 if args.ticker else 0
    sym = r["symbol"]
    line = date_line(sym, rp.reported_quarter(sym, r["date"]))
    print("[{}] \"{}\" ({})".format(WHO, line, " + ".join(want)))
    todo, failed = (want, False) if args.dry_run else vp.destinations(want, line, args.force)
    if not todo:
        print("[{}] nothing to post".format(WHO))
        return 1 if failed else 0
    rep = {"date": r["date"], "at": r["at"], "quote": r["quote"]}
    try:
        video = make(sp.gather(sym), rep, Path(args.out), with_voice=not args.no_voice,
                     with_ai=not args.no_ai, keep_slides=args.dry_run)
    except Exception as exc:  # noqa: BLE001 - Yahoo / AI / Chrome / ffmpeg failures: logged, then exit 1
        print("[{}] can't make the video: {}: {}".format(WHO, type(exc).__name__, exc))
        return 1
    if video["line"] != line:   # Yahoo's record changed in between
        print("[{}] {}: its quarter changed while making the video; nothing posted".format(WHO, sym))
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
