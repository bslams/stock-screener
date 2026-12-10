"""Tell the weekly US market health check (jobs/health_post.py, Monday 08:00) as a
short video (1080x1920 MP4, under 60 seconds) and post it as a Facebook Reel and
Story, and to TikTok.

Run by .github/workflows/health_post.yml right after the health check post. The
numbers are computed again from the same data files (health_post.health_data), so
they are the post's.

How it works:
  1. One Gemini request turns the check into five parts: the hook, breadth (the
     share of S&P 500 stocks above their 200-day average, against a week / a month
     ago and the 1-year range), the index (S&P 500, VIX, P/E), single stocks (how far
     below their peaks, by sector) and what the numbers show together, each with a
     spoken text and a short line for the screen. A part with a number that isn't in
     the data, an advice word or no Thai is replaced by the one written by code
     (jobs/short_video.py); "what the numbers show" has none (then it is left out).
  2. Gemini text-to-speech reads each part in its own request (6 with the closing
     line), all by one model, played VIDEO_TTS_SPEED times faster. When the video
     would be longer than a Story allows (60 s), parts are left out: the index, then
     breadth.
  3. The single stocks slide shows the post's card.

The week's video goes up once: the Reel's description has the date line
("🎬 <HEALTH_SERIES> | <the post's Monday>"); TikTok leaves a mark in Upstash Redis.

Usage:
    python -m jobs.health_video --dry-run                   # only make the video (out/video/)
    python -m jobs.health_video                             # make it and post it
    python -m jobs.health_video --no-voice --no-ai --dry-run
"""
import argparse
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import ai_news as ai, config, health_post as hp, short_video as sv
from . import hashtags as ht
from . import outlook_post as op, proof_post as pp, video_post as vp

WHO = "health_video"
_ICON = "\U0001f3ac"                                              # clapper board
_TH_HEAD = {"breadth": "ความกว้างของตลาด", "index": "ดัชนี S&P 500",     # "market breadth", "the index"
            "stocks": "หุ้นรายตัว", "summary": "ตัวเลขบอกอะไร"}          # "single stocks", "what the numbers show"
_TH_FOLLOW_SUB = "เช็กสุขภาพตลาดหุ้นสหรัฐฯ ทุกเช้าวันจันทร์"             # "the US market health check, every Monday morning"
# spoken at the end: "follow the Page: every Monday morning we check the health of
# the US stock market. This is not investment advice."
_TH_END_SAY = ("ติดตามเพจลงทุนยังไงไว้ ทุกเช้าวันจันทร์เราเช็กสุขภาพตลาดหุ้นสหรัฐฯ ด้วยตัวเลขจริง "
               "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ")
_PARTS = ["hook", "breadth", "index", "stocks", "summary"]
_DROP = ["index", "breadth"]   # left out in this order when the video is too long
LETTERS = 850
MAX_LETTERS = 1300

SCRIPT_PROMPT = """You write the voice-over of a vertical video under 60 seconds (Facebook Reel,
TikTok) for Thai investors: the weekly "market health check" of the US stock market, posted on
Monday morning before the week's sessions. The numbers below were computed by code and are
correct; everything you may say is in them. Return JSON:
{{"hook": {{"say": "...", "screen": "..."}},
  "breadth": {{"say": "...", "screen": "..."}},
  "index": {{"say": "...", "screen": "..."}},
  "stocks": {{"say": "...", "screen": "..."}},
  "summary": {{"say": "...", "screen": "..."}}}}
- hook: the most notable level or change below with its number, as one sentence (max ~100 letters).
- breadth: the share of S&P 500 stocks above their 200-day average now, against a week and a
  month ago and its 1-year low and high (max ~180 letters).
- index: the S&P 500's distance from its 52-week high, the VIX and the P/E (max ~170 letters).
- stocks: how many single stocks are far below their own peak, and the sector furthest from
  and closest to its peak (max ~180 letters).
- summary: what two or more of the numbers show TOGETHER (e.g. the index near its high while
  fewer stocks are above their average). Describe only: higher / lower, more / fewer
  (max ~150 letters).
- "say" is read aloud: natural spoken {lang}, linking words between the parts so it sounds like
  one story. Numbers as digits, but units as words: "เปอร์เซ็นต์" not "%".
- "screen" is that part's line on screen: max ~45 letters, its key fact or number, no full stop.
- The hook's "screen" is shown big in the video's first 2 seconds: max ~30 letters, built around its most striking number (e.g. "Bitcoin กลับเหนือ 48,000 ดอลลาร์"), a fact, not a question.
- All "say" texts together: about {letters} letters.
Only numbers written below, written the same way (same rounding). Facts only: no forecast of what
happens next, no buy / sell / hold, no advice, no "strong" / "weak" judgements of the market.
Keep index names in English (S&P 500, VIX, P/E). No emoji, hashtags, greetings or "ครับ" / "ค่ะ"
(the closing line is added).

DATA:
{data}
"""


def date_line(day: date) -> str:
    """'🎬 <series> | <the post's day>': how a repeat is spotted."""
    return "{} {} | {}".format(_ICON, config.HEALTH_SERIES, ai.th_date(day))


def _say_pc(v, nd: int = 1) -> str:
    return "{:.{}f} เปอร์เซ็นต์".format(abs(v), nd)


def _own(h: Dict) -> Dict[str, Tuple[str, str]]:
    """Each part as (spoken text, screen line), written by code from the check's numbers."""
    b, s, us, vix = h["breadth"], h["stocks"], h["us"], h["vix"]
    now = b["now"]["pct"]
    # "<x> percent of S&P 500 stocks are above their 200-day average: this week's check"
    hook = "ตอนนี้หุ้นใน S&P 500 {} อยู่เหนือเส้นค่าเฉลี่ย 200 วัน มาเช็กสุขภาพตลาดหุ้นสหรัฐฯ สัปดาห์นี้กัน".format(
        _say_pc(now))
    past = [("สัปดาห์ก่อน", b["week"]), ("เดือนก่อน", b["month"])]          # "a week / a month ago"
    br = " ".join("{} {}".format(t, _say_pc(p["pct"])) for t, p in past if p)
    br += " ส่วนช่วง 1 ปีที่ผ่านมา ต่ำสุด {} สูงสุด {}".format(_say_pc(b["lo"]["pct"]), _say_pc(b["hi"]["pct"]))
    # the hook's screen line: the level, big ("<x> of S&P 500 stocks above the 200-day line")
    hook_screen = "{} ของหุ้น S&P 500 อยู่เหนือเส้น 200 วัน".format(hp._pc(now, sign=False))
    out = {"hook": (hook, hook_screen), "breadth": (br.strip(), "เหนือเส้นเฉลี่ย 200 วัน {}".format(hp._pc(now, sign=False)))}
    ix, ix_screen = [], ""
    if isinstance(us.get("close"), (int, float)):
        ix.append("ดัชนี S&P 500 ปิดที่ {:,.2f} จุด".format(us["close"]))
        if isinstance(us.get("from_52w_high_pct"), (int, float)):
            ix.append("{}จุดสูงสุด 52 สัปดาห์ {}".format(
                "ต่ำกว่า" if us["from_52w_high_pct"] < 0 else "สูงกว่า", _say_pc(us["from_52w_high_pct"])))
            ix_screen = "S&P 500 {} จากจุดสูงสุด 1 ปี".format(hp._pc(us["from_52w_high_pct"]))
    if isinstance(vix.get("close"), (int, float)):
        ix.append("VIX อยู่ที่ {:.2f}".format(vix["close"]))
    pe = (us.get("valuation") or {}).get("pe")
    if isinstance(pe, (int, float)):
        ix.append("P/E ของ S&P 500 {:.2f} เท่า".format(pe))
    if ix:
        out["index"] = (" ".join(ix), ix_screen)
    if s["n"]:
        st = "หุ้นรายตัว {} จาก {} ตัว ต่ำกว่าจุดสูงสุดเดิม 20 เปอร์เซ็นต์ขึ้นไป ส่วนที่ห่างไม่เกิน 10 เปอร์เซ็นต์ มี {} ตัว".format(
            s["deep"], s["n"], s["near"])
        if len(s["sectors"]) >= 2:
            a, z = s["sectors"][0], s["sectors"][-1]
            st += " กลุ่มที่ไกลจุดสูงสุดที่สุดคือ{} มัธยฐาน {} ใกล้ที่สุดคือ{} {}".format(
                hp._SECTOR_TH.get(z[0], z[0]), _say_pc(z[1]), hp._SECTOR_TH.get(a[0], a[0]), _say_pc(a[1]))
        out["stocks"] = (st, "{} จาก {} ตัว ต่ำกว่าจุดสูงสุด 20%+".format(s["deep"], s["n"]))
    return out


def script(h: Dict, with_ai: bool = True) -> Tuple[List[Dict], Optional[str]]:
    """([{"kind", "say", "screen"}] of the video's parts, model)."""
    lines = hp.health_lines(h)
    data = lines["breadth"] + lines["index"] + lines["stocks"]
    raw, model = {}, None
    if with_ai and config.GEMINI_API_KEY:
        out, model = ai._ask(config.GEMINI_API_KEY, SCRIPT_PROMPT.format(
            lang=config.AI_SOCIAL_LANG, letters=LETTERS, data="\n".join(data)))
        raw = out if isinstance(out, dict) else {}
        print("[{}] script: {}".format(WHO, model if raw else "no answer; written by code"))
    allowed = set(pp._NUM.findall("\n".join(data))) | {"200", "52"}
    return sv.beats(_PARTS, raw, _own(h), allowed, WHO), model if raw else None


def caption(h: Dict, hook: str, line: str) -> str:
    """The Reel / TikTok description: hook, date line (how a repeat is spotted), the
    breadth and index lines, disclaimer, source, hashtags (max 2,200 characters)."""
    tags = ht.pick(config.HEALTH_TAGS)
    lines = hp.health_lines(h)
    text = [hook, line, "", hp._TH_BREADTH] + lines["breadth"] + ["", hp._TH_INDEX] + lines["index"] + [
        "", "⚠️ " + op._TH_DISCLAIMER,
        "\U0001f4f0 {}: {} (ข้อมูลถึง {})".format(ai._TH_SOURCES, hp._TH_SRC, hp._th_short(h["as_of"])), " ".join(tags)]
    return "\n".join(text)[:2200]


def make(day: date, h: Dict, out: Path, with_voice: bool = True, with_ai: bool = True,
         keep_slides: bool = False) -> Dict:
    """Write the MP4 and its caption and script (.txt next to it).
    {"video", "story", "caption", "seconds", "voice", "line"}."""
    parts, model = script(h, with_ai)
    if not parts:
        raise RuntimeError("no usable text for the video")
    card = hp.health_card(day, h, "")
    if card:
        target = next((b for b in parts if b["kind"] == "stocks"), None) or \
            next((b for b in parts if b["kind"] != "hook"), None)
        if target:
            target["card"] = card
    src = "{}: {}".format(ai._TH_SOURCES, hp._TH_SRC)
    # the first 2 seconds: the key level big (the source is on the end slide)
    hook_body = sv.mv.hook_html(config.HEALTH_SERIES, parts[0].get("screen"), parts[0]["say"])
    got = sv.make(parts, _TH_END_SAY, _DROP,
                  lambda s, i, n: sv.page(s, i, n, _TH_HEAD, hook_body, _TH_FOLLOW_SUB, src),
                  out, WHO, MAX_LETTERS, with_voice, keep_slides)
    line = date_line(day)
    text = caption(h, parts[0]["say"], line)
    sv.write_script(out, text, model, got["slides"])
    return {"video": out, "story": got["story"], "caption": text, "seconds": got["seconds"],
            "voice": got["voice"], "line": line}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--date", help="the run's day (Thai date, YYYY-MM-DD); default: today")
    ap.add_argument("--out", default="out/video/health.mp4", help="where to write the video")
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
    line = date_line(day)
    want = [args.only] if args.only else list(vp.DESTINATIONS)
    print("[{}] \"{}\" ({})".format(WHO, line, " + ".join(want)))
    todo, failed = (want, False) if args.dry_run else vp.destinations(want, line, args.force)
    if not todo:
        print("[{}] nothing to post".format(WHO))
        return 1 if failed else 0
    h = hp.health_data()
    if not h:
        print("[{}] no health check: breadth.json / screener.json missing or stale; no video".format(WHO))
        return 1
    try:
        video = make(day, h, Path(args.out), with_voice=not args.no_voice, with_ai=not args.no_ai,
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
