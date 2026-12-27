"""Tell the 07:30 news post (jobs/fb_post.py) as a short vertical video (1080x1920 MP4,
under 60 seconds) and post it to TikTok and YouTube (a Short) only: no Facebook Reel or
Story, no Instagram (the Page already has the post). With --region th: the 09:30 Thai
stock market post's video (.github/workflows/th_post.yml); --region asia: the 17:30 Asia +
Europe post's (.github/workflows/asia_post.yml); --region tech: the 12:30 technology
post's (.github/workflows/tech_post.yml); each under its own date line.

Run by .github/workflows/fb_post.yml right after the post, from the pieces it saved
(python -m jobs.fb_post --save-parts FILE). Without them (no post in this run: it was
already up, or the workflow's "video_only" input) today's post is read back from the
Facebook Page (its "🗞️ <series> | <date>" line) and its text parsed, so the video tells
the same news as the post (a new post would leave today's stories out). The Page post
has no short screen line: the hook is shown big instead.

How it works (no AI request of its own: the post's text is read aloud, after the
advice check below):
  1. The slides: the hook (the AI's short on-screen line big, the post's hook and
     subhook spoken), the post's top NEWS_VIDEO_POINTS news points (default 3; the
     headline big, its details and why it matters as the caption; all three read
     aloud), the post's question with the follow line and the disclaimer, then the
     logo card.
  2. Gemini text-to-speech reads each slide in its own request (5 with 3 points; the
     free tier allows 10 a day per model), played VIDEO_TTS_SPEED times faster. When
     the script or the voice is too long for 60 seconds, the details are left out
     first (last point first), then the last points.

Advice check: a line with buy / sell / hold advice (proof_video's advice words plus
news ones such as ทยอยสะสม, เร่งขาย, ควร, ถือเงินสด) is left out of the video and its
description: a details or "why" line alone, a headline with its point (the next point
takes its place), the question (the end slide then shows the follow line), the hook
(the subhook or the short screen line is used; with neither, the series name).

Where it goes: NEWS_VIDEO_DESTINATIONS (default tiktok,youtube). YouTube only on
NEWS_VIDEO_YOUTUBE_DAYS (default "all": every day; or Thai weekdays, e.g. tue,thu,sat).
Each is skipped while its settings are empty.

A day's video goes up once: TikTok and YouTube leave a mark in Upstash Redis under
the date line ("🎬 <series> | <date>"); --force posts it again.

Usage:
    python -m jobs.fb_post --dry-run --save-parts parts.json
    python -m jobs.news_video --parts parts.json --dry-run     # only make the video (out/video/)
    python -m jobs.news_video --parts parts.json               # make it and post it
    python -m jobs.news_video --parts parts.json --no-voice --dry-run
    python -m jobs.news_video --dry-run          # from today's post on the Facebook Page
    python -m jobs.news_video --region th --dry-run   # today's Thai post, from the Page
    python -m jobs.news_video --region asia --dry-run # today's Asia + Europe post, from the Page
"""
import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional

from . import ai_news as ai, config, short_video as sv, video_post as vp
from . import proof_video as pv, topic_video as tv
from .concept_video import _spoken as _spoken_units
from .outlook_post import TH_TZ

WHO = "news_video"
_ICON = "\U0001f3ac"                                              # clapper board
_WANTED = ["tiktok", "youtube"]
_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_TH_HEAD = "ข่าวที่ {}"                                            # "story <n>"
_TH_ASK = "บอกกันในคอมเมนต์"                                      # "tell us in the comments"
# under the follow line, and spoken at the end ("follow the Page: ... This is not investment advice.")
_TH_FOLLOW_SUB = {None: "สรุปข่าวการลงทุนให้ทุกเช้า",                 # "the investment news, every morning"
                  "asia": "สรุปข่าวเอเชีย-ยุโรปให้ทุกเย็น",            # "the Asia-Europe news, every evening"
                  "th": "สรุปข่าวหุ้นไทยก่อนตลาดเปิด",                 # "the Thai stock news before the open"
                  "tech": "สรุปข่าวเทคโนโลยีให้ทุกวัน"}                # "the technology news, every day"
_TH_END_SAY = "ติดตามเพจลงทุนยังไงไว้ เรา{} ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ"
MAX_LETTERS = 1150
# advice in news wording, besides proof_video._ADVICE: "should", accumulate / buy / sell
# gradually, rush to buy / sell, no need to sell, keep holding, hold cash, a chance to buy,
# adjust / rebalance the portfolio
_NEWS_ADVICE = re.compile(
    r"ควร|ทยอย(?:ซื้อ|ขาย|สะสม)|ซื้อสะสม|สะสมหุ้น|เร่ง(?:ซื้อ|ขาย)|ไม่จำเป็นต้อง(?:รีบ|เร่ง)?(?:ซื้อ|ขาย)|"
    r"ถือต่อ|ถือยาว|ถือเงินสด|โอกาส(?:ซื้อ|สะสม|เข้าซื้อ)|ปรับพอร์ต|จัดพอร์ต|ปรับสัดส่วน", re.I)


def date_line(parts: Dict) -> str:
    """'🎬 <series> | <the post's day>': the TikTok / YouTube repeat mark."""
    day = date.fromisoformat(parts["day"]) if parts.get("day") else datetime.now(TH_TZ).date()
    return "{} {} | {}".format(_ICON, parts.get("series") or config.AI_SOCIAL_SERIES, ai.th_date(day))


def _spoken(s: str) -> str:
    """A line as it is read aloud: units in words, a range "4.00%-4.25%" as "... ถึง ..." ("to")."""
    s = _spoken_units(s)
    return re.sub(r"(\d)( เปอร์เซ็นต์| ดอลลาร์)?\s*[-–]\s*(\d)", r"\1\2 ถึง \3", s)


def _plain(s) -> str:
    return sv.mv._plain(str(s or ""))


def _ok(s: str, what: str) -> str:
    """s, or "" (logged) when it gives buy / sell / hold advice."""
    if s and (pv._ADVICE.search(s) or _NEWS_ADVICE.search(s)):
        print("[{}] {} left out (advice): {}".format(WHO, what, s[:80]))
        return ""
    return s


def checked(parts: Dict) -> Dict:
    """A copy of the post's pieces with every advice line left out (see the module's
    note); a point whose headline is advice goes with it."""
    out = dict(parts)
    for k in ("hook", "subhook", "screen", "question"):
        out[k] = _ok(_plain(parts.get(k)), k)
    points = []
    for n, p in enumerate(parts.get("points") or [], 1):
        text = _ok(_plain(p.get("text")), "point {}".format(n))
        if text:
            points.append({"text": text, "detail": _ok(_plain(p.get("detail")), "point {} details".format(n)),
                           "why": _ok(_plain(p.get("why")), "point {} why".format(n))})
    out["points"] = points
    return out


def script(parts: Dict) -> List[Dict]:
    """The slides [{"kind", "say" (read aloud), "screen" (the big line), "cap" (the
    caption, else "say")}] from the (checked) pieces, most critical point first."""
    hook, sub = _plain(parts.get("hook")), _plain(parts.get("subhook"))
    shown = " ".join(x for x in (hook, sub) if x)
    screen = _plain(parts.get("screen")) or hook
    if not shown:   # the hook and subhook were left out: the screen line, else the series
        shown = screen or parts.get("series") or config.AI_SOCIAL_SERIES
    slides = [{"kind": "hook", "say": _spoken(shown), "screen": screen if screen != shown else "",
               "cap": shown}]
    for n, p in enumerate((parts.get("points") or [])[:max(1, config.NEWS_VIDEO_POINTS)], 1):
        text, detail, why = _plain(p.get("text")), _plain(p.get("detail")), _plain(p.get("why"))
        if not text:
            continue
        slides.append({"kind": "p{}".format(n), "screen": text, "detail": detail, "why": why})
    for s in slides[1:]:
        _point_say(s, with_detail=True)
    # too long: the details go first (the last point's first), then sv.make drops points
    for s in reversed(slides[1:]):
        if sum(tv._letters(x["say"]) for x in slides) <= MAX_LETTERS:
            break
        if s["detail"]:
            print("[{}] too long: the details of \"{}\" left out".format(WHO, s["kind"]))
            _point_say(s, with_detail=False)
    return slides


def _point_say(s: Dict, with_detail: bool) -> None:
    rest = " ".join(x for x in ((s["detail"] if with_detail else ""), s["why"]) if x)
    s["say"] = _spoken(" ".join(x for x in (s["screen"], rest) if x))
    s["cap"] = rest


def end_say(parts: Dict) -> str:
    """The closing line: the post's question, then follow and the disclaimer."""
    q = _plain(parts.get("question"))
    follow = _TH_END_SAY.format(_TH_FOLLOW_SUB.get(parts.get("region"), _TH_FOLLOW_SUB[None]))
    return _spoken("{} {} {}".format(q, _TH_ASK, follow) if q else follow)


def caption(parts: Dict, line: str) -> str:
    """The TikTok / YouTube description: the hook (YouTube's title), the date line, the
    post's news points, its question, disclaimer, sources, hashtags (max 2,200 characters)."""
    text = [_plain(parts.get("hook")), line, ""]
    for n, p in enumerate((parts.get("points") or [])[:len(ai._NUM_EMOJI)]):
        if _plain(p.get("text")):
            text.append("{} {}".format(ai._NUM_EMOJI[n], _plain(p.get("text"))))
    if _plain(parts.get("question")):
        text += ["", "\U0001f4ac " + _plain(parts.get("question"))]
    text += ["", "⚠️ " + ai._TH_DISCLAIMER]
    if parts.get("sources"):
        text.append("\U0001f4f0 {}: {}".format(ai._TH_SOURCES, ", ".join(parts["sources"][:5])))
    if parts.get("tags"):
        text += ["", " ".join(parts["tags"][:8])]
    return "\n".join(text)[:2200]


def make(parts: Dict, out: Path, with_voice: bool = True, keep_slides: bool = False) -> Dict:
    """Write the MP4 and its caption and script (.txt next to it).
    {"video", "story", "caption", "seconds", "voice", "line"}."""
    parts = checked(parts)
    slides = script(parts)
    if len(slides) < 2:
        raise RuntimeError("no news points in the post's pieces")
    line = date_line(parts)
    heads = {s["kind"]: _TH_HEAD.format(s["kind"][1:]) for s in slides[1:]}
    src = "{}: {}".format(ai._TH_SOURCES, ", ".join((parts.get("sources") or [])[:3]))
    # the first 2 seconds: the short line big, the hook (as written, not as spoken) under it
    hook_body = sv.mv.hook_html(parts.get("series") or config.AI_SOCIAL_SERIES,
                                slides[0]["screen"], slides[0]["cap"])
    follow_sub = _TH_FOLLOW_SUB.get(parts.get("region"), _TH_FOLLOW_SUB[None])
    # the end slide shows the question (for viewers with the sound off), the logo card the follow line
    question = _plain(parts.get("question"))
    ask = "{} {}".format(question, _TH_ASK) if question else follow_sub
    drop = [s["kind"] for s in reversed(slides[2:])]   # the last points first; the first one stays
    got = sv.make(slides, end_say(parts), drop,
                  lambda s, i, n: sv.page(dict(s, say=s.get("cap") or s["say"]), i, n, heads, hook_body,
                                          ask if s["kind"] == "end" else follow_sub, src),
                  out, WHO, MAX_LETTERS, with_voice, keep_slides)
    text = caption(parts, line)
    sv.write_script(out, text, None, got["slides"])
    return {"video": out, "story": got["story"], "caption": text, "seconds": got["seconds"],
            "voice": got["voice"], "line": line}


def wanted(day: date) -> List[str]:
    """The destinations of NEWS_VIDEO_DESTINATIONS (TikTok / YouTube only); YouTube only
    on NEWS_VIDEO_YOUTUBE_DAYS."""
    names = [n.strip().lower() for n in config.NEWS_VIDEO_DESTINATIONS.split(",") if n.strip()]
    for n in names:
        if n not in _WANTED:
            print("[{}] NEWS_VIDEO_DESTINATIONS: \"{}\" ignored (only {})".format(WHO, n, ", ".join(_WANTED)))
    want = [d for d in _WANTED if d in names]
    days = [d.strip().lower()[:3] for d in config.NEWS_VIDEO_YOUTUBE_DAYS.split(",") if d.strip()]
    if "youtube" in want and "all" not in days and _DAYS[day.weekday()] not in days:
        print("[{}] YouTube: not on {} (NEWS_VIDEO_YOUTUBE_DAYS={}); skipped".format(
            WHO, _DAYS[day.weekday()], config.NEWS_VIDEO_YOUTUBE_DAYS))
        want.remove("youtube")
    return want


def parse_post(message: str, region: Optional[str] = None) -> Dict:
    """The pieces of a news post as jobs/ai_news._social wrote it on the Page: the hook
    (first line, its icon dropped), the subhook (the line before the first "." line),
    "1️⃣ fact" / "↳ details" / "💡 why" points, "💬 question", "📰 sources: a, b" and
    the hashtag line. The short screen line isn't on the Page: the hook is shown."""
    from .ai_news import _SEP
    lines = [ln.strip() for ln in (message or "").splitlines() if ln.strip()]
    head = []
    for ln in lines:
        if ln == _SEP:
            break
        head.append(ln)
    parts = {"hook": _plain(head[0]) if head else "", "subhook": _plain(head[1]) if len(head) > 1 else "",
             "screen": "", "question": "", "sources": [], "tags": [], "points": [], "region": region,
             "series": ai._profile(region)["series"], "day": datetime.now(TH_TZ).date().isoformat()}
    for ln in lines[len(head):]:
        num = next((e for e in ai._NUM_EMOJI if ln.startswith(e)), None)
        if num:
            parts["points"].append({"text": _plain(ln[len(num):]), "detail": "", "why": ""})
        elif ln.startswith("↳") and parts["points"]:
            parts["points"][-1]["detail"] = _plain(ln[1:])
        elif ln.startswith("\U0001f4a1") and parts["points"]:
            parts["points"][-1]["why"] = _plain(ln[1:])
        elif ln.startswith("\U0001f4ac"):
            parts["question"] = _plain(ln[1:])
        elif ln.startswith("\U0001f4f0"):
            parts["sources"] = [s.strip() for s in ln.partition(":")[2].split(",") if s.strip()]
        elif all(w.startswith("#") for w in ln.split()):
            parts["tags"] = ln.split()
    return parts


def from_page(region: Optional[str] = None) -> Optional[Dict]:
    """The pieces of today's news post, read back from the Facebook Page (when this run
    made no post: it was already up), or None (logged)."""
    import requests
    from . import fb_post
    if not (config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN):
        print("[{}] FACEBOOK_PAGE_ID / FACEBOOK_PAGE_ACCESS_TOKEN empty: can't read today's post; "
              "no video".format(WHO))
        return None
    line = ai.post_date_line(region)
    try:
        r = requests.get("{}/{}/posts".format(fb_post.GRAPH_URL, config.FACEBOOK_PAGE_ID), timeout=30,
                         params={"fields": "message,created_time", "limit": 10,
                                 "access_token": config.FACEBOOK_PAGE_ACCESS_TOKEN})
    except requests.RequestException as exc:
        print("[{}] reading the Page's posts failed ({}); no video".format(WHO, type(exc).__name__))
        return None
    if r.status_code != 200:
        print("[{}] reading the Page's posts failed: {}; no video".format(WHO, fb_post._error(r)))
        return None
    today = datetime.now(TH_TZ).date()
    post = next((p for p in r.json().get("data") or [] if line in (p.get("message") or "")
                 and fb_post._on_day(p.get("created_time"), today)), None)
    if not post:
        print("[{}] today's post (\"{}\") isn't on the Page; no video".format(WHO, line))
        return None
    parts = parse_post(post["message"], region)
    print("[{}] today's post read from the Page (post {}): {} news points".format(
        WHO, post.get("id"), len(parts["points"])))
    if not parts["points"]:
        print("[{}] no news points found in it; no video".format(WHO))
        return None
    return parts


def load_parts(path: Path, region: Optional[str] = None) -> Optional[Dict]:
    """The pieces fb_post --save-parts wrote; without them (no post in this run: it was
    already up) today's post from the Page. None (logged) when there are none."""
    try:
        parts = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print("[{}] no post pieces at {} (no post in this run); reading today's post from the "
              "Page".format(WHO, path))
        return from_page(region)
    except (OSError, ValueError) as exc:
        print("[{}] can't read {} ({}); no video".format(WHO, path, exc))
        return None
    if not isinstance(parts, dict) or not parts.get("points"):
        print("[{}] the post's pieces have no news points; no video".format(WHO))
        return None
    return parts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--parts", metavar="FILE",
                    help="the pieces fb_post --save-parts wrote (without it or when it's missing: "
                         "today's post read from the Facebook Page)")
    ap.add_argument("--region", choices=list(ai.REGIONS),
                    help="the regional post's video, for the Page post (default: the 07:30 post)")
    ap.add_argument("--out", default="out/video/news.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true", help="post even where it is already up")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    parts = load_parts(Path(args.parts), args.region) if args.parts else from_page(args.region)
    if not parts:
        return 0
    line = date_line(parts)
    want = _WANTED if args.dry_run else wanted(datetime.now(TH_TZ).date())
    print("[{}] \"{}\" ({})".format(WHO, line, " + ".join(want) or "nowhere"))
    if not want:
        print("[{}] no destination; nothing posted".format(WHO))
        return 0
    todo, failed = (want, False) if args.dry_run else vp.destinations(want, line, args.force)
    if not todo:   # before the slow voice requests
        print("[{}] nothing to post".format(WHO))
        return 1 if failed else 0
    try:
        video = make(parts, Path(args.out), with_voice=not args.no_voice, keep_slides=args.dry_run)
    except Exception as exc:  # noqa: BLE001 - Chrome / ffmpeg failures: logged, then exit 1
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
