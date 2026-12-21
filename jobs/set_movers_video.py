"""Tell the SET's movers of the day (jobs/set_movers_post.py, Mon-Fri 17:10) as a
short video (1080x1920 MP4, under 60 seconds) and post it as a Facebook Reel and
Story, to TikTok and as a YouTube Short.

Run by .github/workflows/set_movers_post.yml right after the movers post. With
--data it reads the movers and the AI's reasons the post saved (set_movers_post
--save), so the video tells the post's numbers; without it (or when the post step
didn't save them) it reads the SET movers from Yahoo again and asks for the reasons.

How it works:
  1. One Gemini request turns the movers into four parts: the hook (with the SET
     index's close), the gainers, the losers and what the day's moves show together, each with a spoken text and a
     short line for the screen. A part with a number that isn't in the data, an advice
     word or no Thai is replaced by the one written by code (jobs/short_video.py);
     "what the moves show" has none (then it is left out).
  2. Gemini text-to-speech reads each part (5 with the closing line), played
     VIDEO_TTS_SPEED times faster. When the video would be longer than a Story allows
     (60 s), the summary is left out.
  3. The gainers and losers slides each show their card (jobs/post_card.py, one column).

Each session's video goes up once: the Reel's description has the date line
("🎬 <SET_MOVERS_SERIES> | ปิดตลาด <session date>"); TikTok and YouTube leave a mark in
Upstash Redis. Skipped on weekends and SET holidays unless --force.

Usage:
    python -m jobs.set_movers_video --dry-run                   # only make the video (out/video/)
    python -m jobs.set_movers_video                             # make it and post it
    python -m jobs.set_movers_video --data out/set_movers.json --no-voice --dry-run
"""
import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests

from . import ai_news as ai, config, hashtags as ht, movers_post as mp, post_card
from . import proof_post as pp, set_movers_post as smp, short_video as sv, video_post as vp

WHO = "set_movers_video"
_ICON = "\U0001f3ac"                                              # clapper board
_TH_HEAD = {"gainers": "ขึ้นแรงที่สุด", "losers": "ลงแรงที่สุด",       # "rose the most", "fell the most"
            "summary": "ภาพรวมวันนี้"}                                 # "the day in short"
_TH_FOLLOW_SUB = "สรุปหุ้นไทยขึ้นแรง ลงแรง ทุกวันหลังตลาดปิด"          # "Thai stocks up / down most, every day after the close"
# spoken at the end: "follow the Page: every day after the close we sum up the Thai stocks
# that rose and fell the most. This is not investment advice."
_TH_END_SAY = ("ติดตามเพจลงทุนยังไงไว้ ทุกวันหลังตลาดปิด เราสรุปหุ้นไทยที่ขึ้นแรงและลงแรงที่สุดให้ "
               "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ")
_PARTS = ["hook", "gainers", "losers", "summary"]
_DROP = ["summary"]   # left out when the video is too long
LETTERS = 700
MAX_LETTERS = 1300

SCRIPT_PROMPT = """You write the voice-over of a vertical video under 60 seconds (Facebook Reel,
TikTok, YouTube Short) for Thai investors: the larger SET (Stock Exchange of Thailand) stocks that
rose and fell the most in the session of {date}, posted right after the close. The numbers and
reasons below are correct; everything you may say is in them. Return JSON:
{{"hook": {{"say": "...", "screen": "..."}},
  "gainers": {{"say": "...", "screen": "..."}},
  "losers": {{"say": "...", "screen": "..."}},
  "summary": {{"say": "...", "screen": "..."}}}}
- hook: first how the SET index closed (its level in points and its % change), when given below,
  then the most striking move or pattern below with its number (max ~150 letters).
- gainers: the stocks that rose the most, biggest first, each with its % change; a stock's reason
  only where one is given below. No prices (the screen shows them) (max ~200 letters).
- losers: the same for the stocks that fell the most (max ~200 letters).
- summary: what the day's moves show together (e.g. which sectors led or lagged), only from the
  data and reasons below (max ~130 letters).
- "say" is read aloud: natural spoken {lang}, linking words between the parts so it sounds like
  one story. Numbers as digits, but units as words: "เปอร์เซ็นต์" not "%", "บาท" for prices,
  "จุด" for the index.
- "screen" is that part's line on screen: max ~45 letters, its key fact or number, no full stop.
- The hook's "screen" is shown big in the video's first 2 seconds: max ~30 letters, built around
  its most striking number (e.g. "BGRIM พุ่ง 4.56%"), a fact, not a question.
- All "say" texts together: about {letters} letters.
Only numbers written below, written the same way (same rounding). Facts only: no forecast of what
happens next, no buy / sell / hold, no advice, no price targets, no "strong" / "weak" judgements.
Keep tickers in English as given. No emoji, hashtags, greetings or "ครับ" / "ค่ะ" (the closing line
is added).

DATA:
{data}
"""


def date_line(as_of: date) -> str:
    """'🎬 <series> | ปิดตลาด <session date>': how a repeat is spotted."""
    return "{} {} | {} {}".format(_ICON, config.SET_MOVERS_SERIES, mp._TH_CLOSE, ai.th_date(as_of))


def _sides(movers: Dict) -> List[Tuple[str, str, List[Dict]]]:
    """[(kind, title, rows)] of the gainers and the losers that have rows."""
    top = smp.top_n()
    out = []
    for kind, key, title in (("gainers", "gainers", mp._TH_UP), ("losers", "losers", mp._TH_DOWN)):
        rows = (movers.get(key) or [])[:top]
        if rows:
            out.append((kind, title.format(len(rows)), rows))
    return out


def _say_pc(v) -> str:
    return "{} {:.2f} เปอร์เซ็นต์".format("บวก" if v > 0 else "ลบ", abs(v))


def data_lines(movers: Dict) -> List[str]:
    """The movers as the script prompt's data: one line per stock, with its reason when the post has one."""
    why = (movers.get("post") or {}).get("why") or {}
    as_of = date.fromisoformat(movers["as_of"])
    out = ["SESSION: {} ({})".format(ai.th_date(as_of), as_of.isoformat())]
    idx = movers.get("index")
    if idx:
        out.append("SET INDEX: close {:,.2f} points | 1 day {} ({:+,.2f} points)".format(
            idx["close"], mp._pct(idx["change_pct"]), idx["change"]))
    for kind, title, rows in _sides(movers):
        out.append("{} ({}):".format(kind.upper(), title))
        for r in rows:
            sector = smp._SECTOR_TH.get(r.get("sector") or "", r.get("sector") or "")
            out.append("- {} ({}{}) | 1 day {} | close {:.2f} baht | 1 week {} | YTD {}{}".format(
                r["symbol"], r["name"], ", " + sector if sector else "", mp._pct(r["change_pct"]), r["price"],
                mp._pct(r.get("wow_pct")), mp._pct(r.get("ytd_pct")),
                " | reason: " + why[r["symbol"]] if why.get(r["symbol"]) else ""))
    return out


def _own(movers: Dict) -> Dict[str, Tuple[str, str]]:
    """Each part as (spoken text, screen line), written by code from the movers' numbers."""
    out = {}
    sides = {kind: rows for kind, _, rows in _sides(movers)}
    g, lo = (sides.get("gainers") or [None])[0], (sides.get("losers") or [None])[0]
    if g and lo:
        # "today <A> rose the most among the SET's large stocks, +x percent; <B> fell the most, -y percent"
        out["hook"] = ("วันนี้ {} ขึ้นแรงที่สุดในหุ้นใหญ่ของ SET {} ส่วน {} ลงแรงที่สุด {}".format(
            g["symbol"], _say_pc(g["change_pct"]), lo["symbol"], _say_pc(lo["change_pct"])),
            "{} {} นำหุ้นขึ้นแรง".format(g["symbol"], mp._pct(g["change_pct"])))
    elif g or lo:
        r = g or lo
        out["hook"] = ("วันนี้ {} {}ที่สุดในหุ้นใหญ่ของ SET {}".format(
            r["symbol"], "ขึ้นแรง" if r is g else "ลงแรง", _say_pc(r["change_pct"])),
            "{} {}".format(r["symbol"], mp._pct(r["change_pct"])))
    idx = movers.get("index")
    if idx and "hook" in out:
        # "today the SET index closed at x points, +y percent; <A> rose the most ..."
        out["hook"] = ("วันนี้ดัชนี SET ปิดที่ {:,.2f} จุด {}{}".format(
            idx["close"], _say_pc(idx["change_pct"]), out["hook"][0][len("วันนี้"):]), out["hook"][1])
    for kind, title, rows in _sides(movers):
        out[kind] = ("{} ได้แก่ {}".format(title, " ".join(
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
    allowed = set(pp._NUM.findall("\n".join(data))) | mp._allowed(rows) | {str(len(rs)) for _, _, rs in _sides(movers)}
    return sv.beats(_PARTS, raw, _own(movers), allowed, WHO), model if raw else None


def caption(movers: Dict, hook: str, line: str) -> str:
    """The Reel / TikTok / Short description: hook, date line (how a repeat is spotted), the
    moves, disclaimer, source, hashtags (max 2,200 characters)."""
    post = movers.get("post") or {}
    tags = ht.pick(config.SET_MOVERS_TAGS, post.get("hashtags"), post.get("hashtags_en"))
    text = [hook, line] + ([smp.index_line(movers)] if movers.get("index") else [])
    for kind, title, rows in _sides(movers):
        text += ["", "{} {}".format(mp._UP if kind == "gainers" else mp._DOWN, title)]
        text += ["{} {} · {}".format(r["symbol"], mp._pct(r["change_pct"]), r["name"]) for r in rows]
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
    when = smp.card_date(movers)   # the session's date and the SET index's close
    for kind, title, rows in _sides(movers):
        target = next((b for b in parts if b["kind"] == kind), None)
        if target:
            card = post_card.movers_card(config.SET_MOVERS_SERIES, when, target.get("screen") or title,
                                         [(title, rows)], mp._TH_PRICES, smp.PRICE_FMT)
            if card:
                target["card"] = card
    src = "{}: {}".format(ai._TH_SOURCES, mp._TH_PRICES)
    # the first 2 seconds: the biggest move big (the source is on the end slide)
    hook_body = sv.mv.hook_html(config.SET_MOVERS_SERIES, parts[0].get("screen"), parts[0]["say"])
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
                    help="the movers set_movers_post --save wrote (else read from Yahoo again)")
    ap.add_argument("--out", default="out/video/set_movers.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true",
                    help="post even where it is already up or the SET is closed today")
    ap.add_argument("--only", choices=vp.DESTINATIONS, help="post to just one of them")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--no-ai", action="store_true", help="the script written by code (no AI request)")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    closed = smp.closed_today()
    if closed and not args.force:
        print("[{}] the SET is closed today ({}); no video. Use --force to post anyway.".format(WHO, closed))
        return 0
    try:
        movers = smp.get_movers(args.data)
    except (RuntimeError, ValueError, KeyError, requests.RequestException) as exc:
        print("[{}] can't read the SET movers: {}".format(WHO, exc))
        return 1
    problem = smp.check(movers, args.force)
    if problem and not args.dry_run:
        print("[{}] {}; no video".format(WHO, problem))
        return 1
    if problem:
        print("[{}] WARNING: {} (dry run: made anyway)".format(WHO, problem))
    line = date_line(date.fromisoformat(movers["as_of"]))
    want = [args.only] if args.only else list(vp.DESTINATIONS)
    print("[{}] \"{}\" ({})".format(WHO, line, " + ".join(want)))
    todo, failed = (want, False) if args.dry_run else vp.destinations(want, line, args.force)
    if not todo:   # before the slow news, AI, video and voice requests
        print("[{}] nothing to post".format(WHO))
        return 1 if failed else 0
    if "post" not in movers and not args.no_ai:   # no saved reasons: the post's news and AI step
        try:
            movers["post"] = smp.build_post(movers, with_card=False)["pieces"]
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
