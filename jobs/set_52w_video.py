"""Tell the SET100 stocks that rose and fell the most over 52 weeks (jobs/set_52w_post.py,
Sunday 14:00) as a short vertical video (1080x1920 MP4, under 60 seconds) and post it as a
Facebook Reel and Story, to TikTok, as a YouTube Short and as an Instagram Reel and Story
(SET_52W_VIDEO_DESTINATIONS).

Run by .github/workflows/set_52w_post.yml right after the post. With --data it reads the movers
and the AI's reasons the post saved (set_52w_post --save), so the video tells the post's
numbers; without them (no post in this run, e.g. it was already up) it reads the prices from
Yahoo again and asks for the reasons (the post's news and AI step).

How it works:
  1. One Gemini request turns the movers into four parts: the hook, the gainers, the losers
     and what the year's moves show together, each with a spoken text and a short line for
     the screen. A part with a number that isn't in the data, an advice or opinion word or no
     Thai is replaced by the one written by code (jobs/short_video.py); "what the moves show"
     has none (then it is left out). Reasons with buy / sell / hold advice are not given to
     the AI.
  2. Gemini text-to-speech reads each part (5 with the closing line), played VIDEO_TTS_SPEED
     times faster. When the video would be longer than a Story allows (60 s), the summary is
     left out.
  3. The gainers and losers slides each show their card (jobs/post_card.py, one column, baht).

Each week's video goes up once: the Reel's description has the date line ("🎬
<SET_52W_SERIES> | ปิดตลาด <session date>"); TikTok, YouTube and Instagram leave a mark in
Upstash Redis. A destination whose settings are empty is skipped.

Usage:
    python -m jobs.set_52w_post --dry-run --save out/set_52w.json
    python -m jobs.set_52w_video --data out/set_52w.json --dry-run   # only make the video
    python -m jobs.set_52w_video --data out/set_52w.json             # make it and post it
    python -m jobs.set_52w_video --dry-run --no-voice                # prices read again
"""
import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests

from . import ai_news as ai, config, hashtags as ht, movers_post as mp, movers_52w_post as wp
from . import news_video as nv, post_card, proof_post as pp, proof_video as pv
from . import set_52w_post as sp, set_movers_post as smp, short_video as sv, video_post as vp

WHO = "set_52w_video"
_ICON = "\U0001f3ac"                                                     # clapper board
_TH_HEAD = {"gainers": "ขึ้นมากสุดรอบ 52 สัปดาห์", "losers": "ลงมากสุดรอบ 52 สัปดาห์",  # "rose / fell the most over 52 weeks"
            "summary": "ภาพรวมรอบปี"}                                              # "the year in short"
_TH_FOLLOW_SUB = "สรุปหุ้น SET100 ขึ้นแรง ลงแรงรอบ 52 สัปดาห์ ทุกวันอาทิตย์"      # "... over 52 weeks, every Sunday"
# spoken at the end: "follow the Page: every Sunday we sum up the SET100 stocks that rose and
# fell the most over 52 weeks. This is not investment advice."
_TH_END_SAY = ("ติดตามเพจลงทุนยังไงไว้ ทุกวันอาทิตย์เราสรุปหุ้นใน SET100 ที่ขึ้นและลงมากที่สุดในรอบ 52 สัปดาห์ให้ "
               "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ")
_PARTS = ["hook", "gainers", "losers", "summary"]
_DROP = ["summary"]   # left out when the video is too long
LETTERS = 700
MAX_LETTERS = 1300

SCRIPT_PROMPT = """You write the voice-over of a vertical video under 60 seconds (Facebook Reel,
TikTok, YouTube Short) for Thai investors: the SET100 stocks (the 100 largest stocks of the Stock
Exchange of Thailand) that rose and fell the most over the last 52 weeks (the close of {date} vs
the close 52 weeks earlier). The numbers and reasons below are correct; everything you may say is
in them. Return JSON:
{{"hook": {{"say": "...", "screen": "..."}},
  "gainers": {{"say": "...", "screen": "..."}},
  "losers": {{"say": "...", "screen": "..."}},
  "summary": {{"say": "...", "screen": "..."}}}}
- hook: the most striking move or pattern of the year below with its number, as one sentence
  (max ~100 letters).
- gainers: the stocks that rose the most in 52 weeks, biggest first, each with its % change; a
  stock's reason only where one is given below. No prices (the screen shows them) (max ~200 letters).
- losers: the same for the stocks that fell the most (max ~200 letters).
- summary: what the year's moves show together (e.g. which sectors or themes led or lagged), only
  from the data and reasons below (max ~130 letters).
- "say" is read aloud: natural spoken {lang}, linking words between the parts so it sounds like
  one story. Numbers as digits, but units as words: "เปอร์เซ็นต์" not "%", "บาท" for prices.
- "screen" is that part's line on screen: max ~45 letters, its key fact or number, no full stop.
- The hook's "screen" is shown big in the video's first 2 seconds: max ~30 letters, built around
  its most striking number (e.g. "KCE พุ่ง 174.53% ใน 1 ปี"), a fact, not a question.
- All "say" texts together: about {letters} letters.
Only numbers written below, written exactly the same way (same rounding, never "over 170%").
Facts only: no forecast of what happens next, no buy / sell / hold, no advice, no price targets,
no "strong" / "weak" judgements. A stock's sector is only the one given below. Keep tickers in
English as given. No emoji, hashtags, greetings or "ครับ" / "ค่ะ" (the closing line is added).

DATA:
{data}
"""


def date_line(as_of: date) -> str:
    """'🎬 <series> | ปิดตลาด <session date>': how a repeat is spotted."""
    return "{} {} | {} {}".format(_ICON, config.SET_52W_SERIES, mp._TH_CLOSE, ai.th_date(as_of))


def _sides(movers: Dict) -> List[Tuple[str, str, List[Dict]]]:
    """[(kind, card title, rows)] of the gainers and the losers that have rows."""
    out = []
    for kind, title in (("gainers", wp._TH_CARD_UP), ("losers", wp._TH_CARD_DOWN)):
        rows = (movers.get(kind) or [])[:sp.top_n()]
        if rows:
            out.append((kind, title.format(len(rows)), rows))
    return out


def _say_pc(v) -> str:
    return "{} {:.2f} เปอร์เซ็นต์".format("บวก" if v > 0 else "ลบ", abs(v))


def _reasons(movers: Dict) -> Dict[str, str]:
    """The post's reason per stock, without those that give buy / sell / hold advice."""
    out = {}
    for sym, why in ((movers.get("post") or {}).get("why") or {}).items():
        if pv._ADVICE.search(why) or nv._NEWS_ADVICE.search(why):
            print("[{}] {} reason left out (advice): {}".format(WHO, sym, why[:80]))
        else:
            out[sym] = why
    return out


def data_lines(movers: Dict) -> List[str]:
    """The movers as the script prompt's data: one line per stock, with its reason when the post has one."""
    why = _reasons(movers)
    as_of = date.fromisoformat(movers["as_of"])
    out = ["CLOSE OF: {} ({}), compared with {}".format(ai.th_date(as_of), as_of.isoformat(), movers.get("base_date"))]
    for kind, _, rows in _sides(movers):
        out.append("{} ({}):".format(kind.upper(), _TH_HEAD[kind]))
        for r in rows:
            sector = smp._SECTOR_TH.get(r.get("sector") or "", r.get("sector") or "")
            out.append("- {} ({}{}) | 52 weeks {} | close {:.2f} baht | 52-week high {:.2f} ({} from it) | "
                       "52-week low {:.2f} | YTD {}{}".format(
                           r["symbol"], r.get("name") or r["symbol"], ", " + sector if sector else "",
                           mp._pct(r["change_pct"]), r["price"], r["high_52w"], mp._pct(r.get("from_high_pct")),
                           r["low_52w"], mp._pct(r.get("ytd_pct")),
                           " | reason: " + why[r["symbol"]] if why.get(r["symbol"]) else ""))
    return out


def _own(movers: Dict) -> Dict[str, Tuple[str, str]]:
    """Each part as (spoken text, screen line), written by code from the movers' numbers."""
    out = {}
    sides = {kind: rows for kind, _, rows in _sides(movers)}
    g, lo = (sides.get("gainers") or [None])[0], (sides.get("losers") or [None])[0]
    if g and lo:
        # "over 52 weeks <A> rose the most in the SET100, +x percent; <B> fell the most, -y percent"
        out["hook"] = ("รอบ 52 สัปดาห์ {} ขึ้นมากที่สุดใน SET100 {} ส่วน {} ลงมากที่สุด {}".format(
            g["symbol"], _say_pc(g["change_pct"]), lo["symbol"], _say_pc(lo["change_pct"])),
            "{} {} ใน 52 สัปดาห์".format(g["symbol"], mp._pct(g["change_pct"])))
    elif g or lo:
        r = g or lo
        out["hook"] = ("รอบ 52 สัปดาห์ {} {}ที่สุดใน SET100 {}".format(
            r["symbol"], "ขึ้นมาก" if r is g else "ลงมาก", _say_pc(r["change_pct"])),
            "{} {} ใน 52 สัปดาห์".format(r["symbol"], mp._pct(r["change_pct"])))
    for kind, _, rows in _sides(movers):
        out[kind] = ("หุ้นที่{} ได้แก่ {}".format(_TH_HEAD[kind], " ".join(
            "{} {}".format(r["symbol"], _say_pc(r["change_pct"])) for r in rows)),
            "{} {} {}".format(_TH_HEAD[kind], rows[0]["symbol"], mp._pct(rows[0]["change_pct"])))
    return out


def script(movers: Dict, with_ai: bool = True) -> Tuple[List[Dict], Optional[str]]:
    """([{"kind", "say", "screen"}] of the video's parts, model)."""
    data = data_lines(movers)
    raw, model = {}, None
    if with_ai and config.GEMINI_API_KEY:
        out, model = ai._ask(config.GEMINI_API_KEY, SCRIPT_PROMPT.format(
            date=date.fromisoformat(movers["as_of"]).strftime("%A %d %B %Y"),
            lang=config.AI_SOCIAL_LANG, letters=LETTERS, data="\n".join(data)))
        raw = out if isinstance(out, dict) else {}
        print("[{}] script: {}".format(WHO, model if raw else "no answer; written by code"))
    rows = [r for _, _, rs in _sides(movers) for r in rs]
    # "100": the index's name ("SET100"), "52" / "1": "52 weeks", "1 year": not figures
    allowed = (set(pp._NUM.findall("\n".join(data))) | wp.allowed(rows) | {"100", "52", "1"}
               | {str(len(rs)) for _, _, rs in _sides(movers)})
    return sv.beats(_PARTS, raw, _own(movers), allowed, WHO), model if raw else None


def caption(movers: Dict, hook: str, line: str) -> str:
    """The Reel / TikTok / Short description: hook (YouTube's title), date line (how a repeat is
    spotted), the moves, disclaimer, source, hashtags (max 2,200 characters)."""
    post = movers.get("post") or {}
    tags = ht.pick(config.SET_52W_TAGS, post.get("hashtags"), post.get("hashtags_en"))
    text = [hook, line]
    for kind, title, rows in (("gainers", wp._TH_UP, movers.get("gainers")), ("losers", wp._TH_DOWN, movers.get("losers"))):
        rows = (rows or [])[:sp.top_n()]
        if rows:
            text += ["", "{} {}".format(mp._UP if kind == "gainers" else mp._DOWN, title.format(len(rows)))]
            text += ["{} {} · {}".format(r["symbol"], mp._pct(r["change_pct"]), r.get("name") or r["symbol"])
                     for r in rows]
    text += ["", "⚠️ " + mp._TH_DISCLAIMER, "\U0001f4f0 {}: {}".format(ai._TH_SOURCES, mp._TH_PRICES), " ".join(tags)]
    return "\n".join(text)[:2200]


def make(movers: Dict, out: Path, with_voice: bool = True, with_ai: bool = True,
         keep_slides: bool = False) -> Dict:
    """Write the MP4 and its caption and script (.txt next to it).
    {"video", "story", "caption", "seconds", "voice", "line"}."""
    parts, model = script(movers, with_ai)
    if not parts:
        raise RuntimeError("no usable text for the video")
    as_of = date.fromisoformat(movers["as_of"])
    for kind, title, rows in _sides(movers):
        target = next((b for b in parts if b["kind"] == kind), None)
        if target:
            card = post_card.movers_card(config.SET_52W_SERIES, wp.date_text(as_of),
                                         target.get("screen") or title, [(title, rows)], mp._TH_PRICES,
                                         smp.PRICE_FMT)
            if card:
                target["card"] = card
    src = "{}: {}".format(ai._TH_SOURCES, mp._TH_PRICES)
    # the first 2 seconds: the biggest move big (the source is on the end slide)
    hook_body = sv.mv.hook_html(config.SET_52W_SERIES, parts[0].get("screen"), parts[0]["say"])
    got = sv.make(parts, _TH_END_SAY, _DROP,
                  lambda s, i, n: sv.page(s, i, n, _TH_HEAD, hook_body, _TH_FOLLOW_SUB, src),
                  out, WHO, MAX_LETTERS, with_voice, keep_slides)
    line = date_line(as_of)
    text = caption(movers, parts[0]["say"], line)
    sv.write_script(out, text, model, got["slides"])
    return {"video": out, "story": got["story"], "caption": text, "seconds": got["seconds"],
            "voice": got["voice"], "line": line}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", metavar="FILE",
                    help="the movers set_52w_post --save wrote (else read from Yahoo again)")
    ap.add_argument("--out", default="out/video/set_52w.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true", help="post even where it is already up")
    ap.add_argument("--only", help="a comma list of destinations / platforms (default SET_52W_VIDEO_DESTINATIONS)")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--no-ai", action="store_true", help="the script written by code (no AI request)")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        want = vp.pick(args.only or config.SET_52W_VIDEO_DESTINATIONS)
    except ValueError as exc:
        print("[{}] {}".format(WHO, exc))
        return 1
    try:
        movers = sp.get_movers(args.data)
    except (OSError, RuntimeError, ValueError, KeyError, requests.RequestException) as exc:
        print("[{}] can't read the SET movers: {}".format(WHO, exc))
        return 1
    problem = sp.check(movers)
    if problem and not args.dry_run:
        print("[{}] {}; no video".format(WHO, problem))
        return 1
    if problem:
        print("[{}] WARNING: {} (dry run: made anyway)".format(WHO, problem))
    line = date_line(date.fromisoformat(movers["as_of"]))
    print("[{}] \"{}\" ({})".format(WHO, line, " + ".join(want) or "nowhere"))
    if not want:
        print("[{}] no destination; nothing posted".format(WHO))
        return 0
    todo, failed = (want, False) if args.dry_run else vp.destinations(want, line, args.force)
    if not todo:   # before the slow news, AI, video and voice requests
        print("[{}] nothing to post".format(WHO))
        return 1 if failed else 0
    if "post" not in movers and not args.no_ai:   # no saved reasons: the post's news and AI step
        try:
            movers["post"] = sp.build_post(movers, with_card=False)["pieces"]
        except (RuntimeError, ValueError, KeyError) as exc:
            print("[{}] no reasons from the news ({}); numbers only".format(WHO, exc))
    try:
        video = make(movers, Path(args.out), with_voice=not args.no_voice, with_ai=not args.no_ai,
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
