"""Tell the S&P 500 movers of the US session (jobs/movers_post.py, 08:30) as a short
vertical video (1080x1920 MP4, under 60 seconds) and post it to TikTok and YouTube (a
Short) only: no Facebook Reel or Story, no Instagram (the Page already has the post).

Run by .github/workflows/movers_post.yml right after the movers post. With --data it
reads the movers and the AI's reasons the post saved (movers_post --save), so the video
tells the post's numbers; without it (no post in this run: it was already up, or the
workflow's "video_only" input) it reads data/movers.json again and asks for the reasons
(the post's news and AI step).

How it works:
  1. One Gemini request turns the movers into four parts: the hook (with the S&P 500's
     close), the gainers, the losers and what the session's moves show together, each
     with a spoken text and a short line for the screen. A part with a number that isn't
     in the data, an advice or opinion word or no Thai is replaced by the one written by code
     (jobs/short_video.py); "what the moves show" has none (then it is left out).
     Reasons with buy / sell / hold advice (jobs/news_video.py's check) are not given
     to the AI.
  2. Gemini text-to-speech reads each part (5 with the closing line), played
     VIDEO_TTS_SPEED times faster. When the video would be longer than 60 seconds, the
     summary is left out.
  3. The gainers and losers slides each show their card (jobs/post_card.py, one column).

Where it goes: MOVERS_VIDEO_DESTINATIONS (default tiktok,youtube; each skipped while its
settings are empty). Each session's video goes up once: TikTok and YouTube leave a mark
in Upstash Redis under the date line ("🎬 <MOVERS_SERIES> | ปิดตลาด <session date>"), so
the Sunday / Monday runs (no new session) find it up and skip; --force posts it again.

Usage:
    python -m jobs.movers_post --dry-run --save out/movers.json
    python -m jobs.movers_video --data out/movers.json --dry-run   # only make the video (out/video/)
    python -m jobs.movers_video --data out/movers.json             # make it and post it
    python -m jobs.movers_video --dry-run --no-voice               # from data/movers.json
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import ai_news as ai, config, hashtags as ht, movers_post as mp, news_video as nv, post_card
from . import proof_post as pp, proof_video as pv, short_video as sv, video_post as vp

WHO = "movers_video"
_ICON = "\U0001f3ac"                                              # clapper board
_WANTED = ["tiktok", "youtube"]
_TH_HEAD = {"gainers": "ขึ้นแรงที่สุด", "losers": "ลงแรงที่สุด",       # "rose the most", "fell the most"
            "summary": "ภาพรวมเมื่อคืน"}                               # "last night in short"
_TH_FOLLOW_SUB = "สรุปหุ้น S&P 500 ขึ้นแรง ลงแรง ทุกเช้า"              # "S&P 500 stocks up / down most, every morning"
# spoken at the end: "follow the Page: every morning we sum up the S&P 500 stocks that rose
# and fell the most last night. This is not investment advice."
_TH_END_SAY = ("ติดตามเพจลงทุนยังไงไว้ ทุกเช้าเราสรุปหุ้นใน S&P 500 ที่ขึ้นแรงและลงแรงที่สุดเมื่อคืนให้ "
               "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ")
_PARTS = ["hook", "gainers", "losers", "summary"]
_DROP = ["summary"]   # left out when the video is too long
LETTERS = 700
MAX_LETTERS = 1300

SCRIPT_PROMPT = """You write the voice-over of a vertical video under 60 seconds (TikTok, YouTube
Short) for Thai investors: the S&P 500 stocks that rose and fell the most in the US session of
{date} (posted the next morning, Thai time). The numbers and reasons below are correct; everything
you may say is in them. Return JSON:
{{"hook": {{"say": "...", "screen": "..."}},
  "gainers": {{"say": "...", "screen": "..."}},
  "losers": {{"say": "...", "screen": "..."}},
  "summary": {{"say": "...", "screen": "..."}}}}
- hook: first how the S&P 500 closed (its level in points and its % change), when given below,
  then the most striking move or pattern below with its number (max ~150 letters).
- gainers: the stocks that rose the most, biggest first, each with its % change; a stock's reason
  only where one is given below. No prices (the screen shows them) (max ~200 letters).
- losers: the same for the stocks that fell the most (max ~200 letters).
- summary: what the session's moves show together (e.g. which sectors led or lagged), only from
  the data and reasons below (max ~130 letters).
- "say" is read aloud: natural spoken {lang}, linking words between the parts so it sounds like
  one story. Numbers as digits, but units as words: "เปอร์เซ็นต์" not "%", "จุด" for the index.
- "screen" is that part's line on screen: max ~45 letters, its key fact or number, no full stop.
- The hook's "screen" is shown big in the video's first 2 seconds: max ~30 letters, built around
  its most striking number (e.g. "APP พุ่ง 9.25%"), a fact, not a question.
- All "say" texts together: about {letters} letters.
Only numbers written below, written the same way (same rounding). Facts only: no forecast of what
happens next, no buy / sell / hold, no advice, no price targets, no "strong" / "weak" judgements.
Keep tickers and company names in English as given. No emoji, hashtags, greetings or "ครับ" /
"ค่ะ" (the closing line is added).

DATA:
{data}
"""


def date_line(as_of: date) -> str:
    """'🎬 <series> | ปิดตลาด <session date>': the TikTok / YouTube repeat mark."""
    return "{} {} | {} {}".format(_ICON, config.MOVERS_SERIES, mp._TH_CLOSE, ai.th_date(as_of))


def top_n() -> int:
    return max(1, min(len(ai._NUM_EMOJI), config.MOVERS_POST_TOP))


def _sides(movers: Dict) -> List[Tuple[str, str, List[Dict]]]:
    """[(kind, title, rows)] of the gainers and the losers that have rows."""
    out = []
    for kind, title in (("gainers", mp._TH_UP), ("losers", mp._TH_DOWN)):
        rows = (movers.get(kind) or [])[:top_n()]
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
    out = ["SESSION: {} ({})".format(ai.th_date(as_of), as_of.isoformat())]
    if movers.get("index"):
        out.append(mp.index_data("S&P 500 INDEX", movers["index"]))
    for kind, title, rows in _sides(movers):
        out.append("{} ({}):".format(kind.upper(), title))
        for r in rows:
            sector = mp._SECTOR_TH.get(r.get("sector") or "", r.get("sector") or "")
            out.append("- {} ({}{}) | 1 day {} | close {:.2f} dollars | 1 week {} | YTD {}{}".format(
                r["symbol"], r.get("name") or r["symbol"], ", " + sector if sector else "",
                mp._pct(r["change_pct"]), r["price"], mp._pct(r.get("wow_pct")), mp._pct(r.get("ytd_pct")),
                " | reason: " + why[r["symbol"]] if why.get(r["symbol"]) else ""))
    return out


def _own(movers: Dict) -> Dict[str, Tuple[str, str]]:
    """Each part as (spoken text, screen line), written by code from the movers' numbers."""
    out = {}
    sides = {kind: rows for kind, _, rows in _sides(movers)}
    g, lo = (sides.get("gainers") or [None])[0], (sides.get("losers") or [None])[0]
    if g and lo:
        # "last night <A> rose the most in the S&P 500, +x percent; <B> fell the most, -y percent"
        out["hook"] = ("เมื่อคืน {} ขึ้นแรงที่สุดใน S&P 500 {} ส่วน {} ลงแรงที่สุด {}".format(
            g["symbol"], _say_pc(g["change_pct"]), lo["symbol"], _say_pc(lo["change_pct"])),
            "{} {} นำหุ้นขึ้นแรง".format(g["symbol"], mp._pct(g["change_pct"])))
    elif g or lo:
        r = g or lo
        out["hook"] = ("เมื่อคืน {} {}ที่สุดใน S&P 500 {}".format(
            r["symbol"], "ขึ้นแรง" if r is g else "ลงแรง", _say_pc(r["change_pct"])),
            "{} {}".format(r["symbol"], mp._pct(r["change_pct"])))
    idx = movers.get("index")
    if idx and "hook" in out:
        # "last night the S&P 500 closed at x points, +y percent; <A> rose the most ..."
        out["hook"] = ("เมื่อคืน S&P 500 ปิดที่ {:,.2f} จุด {}{}".format(
            idx["close"], _say_pc(idx["change_pct"]), out["hook"][0][len("เมื่อคืน"):]), out["hook"][1])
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
    # "500": the index's name ("S&P 500"), not a figure
    allowed = (set(pp._NUM.findall("\n".join(data))) | mp._allowed(rows) | {"500"}
               | {str(len(rs)) for _, _, rs in _sides(movers)})
    return sv.beats(_PARTS, raw, _own(movers), allowed, WHO), model if raw else None


def caption(movers: Dict, hook: str, line: str) -> str:
    """The TikTok / YouTube description: hook (YouTube's title), date line, the moves,
    disclaimer, source, hashtags (max 2,200 characters)."""
    post = movers.get("post") or {}
    tags = ht.pick(config.MOVERS_TAGS, post.get("hashtags"), post.get("hashtags_en"))
    text = [hook, line] + ([mp.index_line(mp.INDEX_NAME, movers["index"])] if movers.get("index") else [])
    for kind, title, rows in _sides(movers):
        text += ["", "{} {}".format(mp._UP if kind == "gainers" else mp._DOWN, title)]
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
    when = mp.card_date(as_of, mp.INDEX_NAME, movers.get("index"))   # the date and the S&P 500's close
    for kind, title, rows in _sides(movers):
        target = next((b for b in parts if b["kind"] == kind), None)
        if target:
            card = post_card.movers_card(config.MOVERS_SERIES, when, target.get("screen") or title,
                                         [(title, rows)], mp._TH_PRICES)
            if card:
                target["card"] = card
    src = "{}: {}".format(ai._TH_SOURCES, mp._TH_PRICES)
    # the first 2 seconds: the biggest move big (the source is on the end slide)
    hook_body = sv.mv.hook_html(config.MOVERS_SERIES, parts[0].get("screen"), parts[0]["say"])
    got = sv.make(parts, _TH_END_SAY, _DROP,
                  lambda s, i, n: sv.page(s, i, n, _TH_HEAD, hook_body, _TH_FOLLOW_SUB, src),
                  out, WHO, MAX_LETTERS, with_voice, keep_slides)
    line = date_line(as_of)
    text = caption(movers, parts[0]["say"], line)
    sv.write_script(out, text, model, got["slides"])
    return {"video": out, "story": got["story"], "caption": text, "seconds": got["seconds"],
            "voice": got["voice"], "line": line}


def wanted() -> List[str]:
    """The destinations of MOVERS_VIDEO_DESTINATIONS (TikTok / YouTube only)."""
    names = [n.strip().lower() for n in config.MOVERS_VIDEO_DESTINATIONS.split(",") if n.strip()]
    for n in names:
        if n not in _WANTED:
            print("[{}] MOVERS_VIDEO_DESTINATIONS: \"{}\" ignored (only {})".format(WHO, n, ", ".join(_WANTED)))
    return [d for d in _WANTED if d in names]


def get_movers(path: Optional[str]) -> Tuple[Dict, bool]:
    """(the movers, whether they have the post's pieces): those movers_post --save wrote
    at `path` (the same run's), else data/movers.json with names and sectors from
    data/screener.json."""
    if path and Path(path).exists():
        return json.loads(Path(path).read_text(encoding="utf-8")), True
    if path:
        print("[{}] no saved movers at {} (no post in this run); reading data/movers.json".format(WHO, path))
    movers = json.loads(config.MOVERS_JSON.read_text(encoding="utf-8"))
    info = {r.get("symbol"): r for r in json.loads(config.SCREENER_JSON.read_text(encoding="utf-8")).get("all", [])}
    for kind in ("gainers", "losers"):
        movers[kind] = [dict(r, name=mp._short_name((info.get(r["symbol"]) or {}).get("name") or r["symbol"]),
                             sector=(info.get(r["symbol"]) or {}).get("sector") or "")
                        for r in (movers.get(kind) or [])[:top_n()]]
    movers["index"] = mp.index_close(movers["as_of"])
    return movers, False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", metavar="FILE",
                    help="the movers movers_post --save wrote (else data/movers.json, reasons asked again)")
    ap.add_argument("--out", default="out/video/movers.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true", help="post even where it is already up")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--no-ai", action="store_true", help="the script written by code (no AI request)")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        movers, saved = get_movers(args.data)
    except (OSError, ValueError, KeyError) as exc:
        print("[{}] can't read the movers: {}".format(WHO, exc))
        return 1
    problem = mp._check(movers)
    if problem and not args.dry_run:
        print("[{}] {}; no video".format(WHO, problem))
        return 1
    if problem:
        print("[{}] WARNING: {} (dry run: made anyway)".format(WHO, problem))
    line = date_line(date.fromisoformat(movers["as_of"]))
    want = _WANTED if args.dry_run else wanted()
    print("[{}] \"{}\" ({})".format(WHO, line, " + ".join(want) or "nowhere"))
    if not want:
        print("[{}] no destination; nothing posted".format(WHO))
        return 0
    todo, failed = (want, False) if args.dry_run else vp.destinations(want, line, args.force)
    if not todo:   # before the slow news, AI, video and voice requests
        print("[{}] nothing to post".format(WHO))
        return 1 if failed else 0
    if not saved and not args.no_ai:   # no saved reasons: the post's news and AI step
        try:
            screener = json.loads(config.SCREENER_JSON.read_text(encoding="utf-8"))
            movers["post"] = mp.build_post(json.loads(config.MOVERS_JSON.read_text(encoding="utf-8")),
                                           screener, with_card=False)["pieces"]
        except (OSError, RuntimeError, ValueError, KeyError) as exc:
            print("[{}] no reasons from the news ({}); numbers only".format(WHO, exc))
    try:
        video = make(movers, Path(args.out), with_voice=not args.no_voice, with_ai=not args.no_ai,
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
