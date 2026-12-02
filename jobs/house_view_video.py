"""Tell the house view post (jobs/house_view_post.py: a big firm's market outlook) as a short video
(1080x1920 MP4, under 60 seconds) and post it as a Facebook Reel and Story, and to TikTok.

Run by .github/workflows/house_view_post.yml right after the post, from the pieces that post saved
(python -m jobs.house_view_post --save-parts FILE). Without them (no post in this run: nothing new, or
today's post already up) no video is made.

The slides, each read aloud by Gemini text-to-speech (one request per slide, so each slide lasts as long
as its voice; the free tier allows 10 a day per model, then the next model):
  1. the firm, the period and the headline;
  2. the big picture (the firm's main view);
  3. the key forecasts (up to 5 figures);
  4. the main calls (up to 4, the short form);
  5. the main risk;
  6. what it means for Thai investors;
  7. the closing line (follow the Page, the firm's view, not investment advice), then the logo card.
The spoken texts are the post's own (each number checked against the firm's document when the post was
written), so the video makes no AI text request. When the video would be longer than a Facebook Story
allows (60 s), slides are left out: the risk, then what it means for Thai investors, then the big picture.

A day's video goes up once: the Reel's description has its date line ("🎬 <series> | <date>"); TikTok
leaves a mark in Upstash Redis. Nothing is posted without a voice-over (the quota is used up), unless
--allow-silent.

Usage:
    python -m jobs.house_view_post --dry-run --save-parts parts.json
    python -m jobs.house_view_video --parts parts.json --dry-run     # only make the video (out/video/)
    python -m jobs.house_view_video --parts parts.json               # make it and post it
    python -m jobs.house_view_video --parts parts.json --no-voice    # silent (no text-to-speech request)
    python -m jobs.house_view_video --parts parts.json --only tiktok # reel / story / tiktok: just one
"""
import argparse
import html
import json
import re
import shutil
import sys
import tempfile
import wave
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from . import ai_news as ai, config, market_video as mv, video_post as vp
from . import quote_video as qv
from .movers_post import _tags

WHO = "house_view_video"
_ICON = "\U0001f3ac"                                                 # clapper board
_TH_HEAD = {"view": "ภาพรวมและแนวคิดหลัก", "figures": "ตัวเลขคาดการณ์สำคัญ",   # "the big picture", "key forecasts"
            "calls": "มุมมองรายประเด็น", "risk": "ปัจจัยเสี่ยงที่ต้องติดตาม",       # "views by topic", "the risk to watch"
            "for_us": "นัยต่อนักลงทุนไทย"}                                  # "what it means for Thai investors"
_TH_FIGURES_SAY = "ตัวเลขคาดการณ์สำคัญ"                                # "the key forecasts:"
_TH_AT = "อยู่ที่"                                                     # "<forecast> at <figure>"
_TH_FROM = "{} จาก {}"                                                 # "<period outlook> from <firm>"
_TH_FOLLOW = "กดติดตาม ลงทุนยังไง"                                     # "follow ลงทุนยังไง"
_TH_FOLLOW_SUB = "สรุปมุมมองตลาดจากสถาบันการเงินชั้นนำของโลกเป็นภาษาไทย"   # "global firms' market views, in Thai"
_TH_VIEW_OF = "เป็นมุมมองของ {} ไม่ใช่ความเห็นของเพจ"                  # "the firm's view, not the page's"
_TH_DISCLAIMER = "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"              # "for education, not investment advice"
# spoken at the end: "follow the Page: we sum up the market views of the world's leading financial firms in
# Thai. This is <firm>'s view, not investment advice."
_TH_END_SAY = ("ติดตามเพจลงทุนยังไงไว้ เราสรุปมุมมองตลาดจากสถาบันการเงินชั้นนำของโลกเป็นภาษาไทย "
               "ข้อมูลนี้เป็นมุมมองของ {} ไม่ใช่คำแนะนำการลงทุนครับ")
_DROP = ["risk", "for_us", "view"]   # left out in this order when the video is too long
MAX_LETTERS = 1150                   # far longer than a Story: slides left out before the voice request
_MAX_FIGURES, _MAX_CALLS = 5, 4


def _spoken(s: str) -> str:
    """A line as it is read aloud: "%" and "$" in words."""
    s = re.sub(r"\$\s*([\d][\d.,]*)", r"\1 ดอลลาร์", s)
    return qv._spoken(s)


def _figure(line: str):
    """("GDP โลกปี 2027", "2.8%") from a forecast line "label: value"."""
    label, _, value = line.rpartition(": ")
    return (label, value) if label else (line, "")


# ---------- the script ----------

def script(parts: Dict) -> List[Dict]:
    """The slides [{"kind", "say", ...}] from the post's pieces."""
    clean = lambda s: mv._plain(str(s or ""))  # noqa: E731
    firm = parts["firm"]["short"]
    slides = [{"kind": "title", "say": "{} {}".format(_TH_FROM.format(parts["label"], firm), clean(parts["headline"]))}]
    if parts.get("view"):
        slides.append({"kind": "view", "say": clean(parts["view"])})
    figures = [_figure(clean(x)) for x in parts.get("figures") or [] if clean(x)][:_MAX_FIGURES]
    if figures:
        slides.append({"kind": "figures", "figures": figures, "say": "{} {}".format(
            _TH_FIGURES_SAY, " ".join("{} {} {}".format(a, _TH_AT, b) if b else a for a, b in figures))})
    calls = [(clean(c.get("topic")), clean(c.get("short") or c.get("th"))) for c in parts.get("calls") or []]
    calls = [(t, s) for t, s in calls if t and s][:_MAX_CALLS]
    if calls:
        slides.append({"kind": "calls", "calls": calls, "say": " ".join("{} {}".format(t, s) for t, s in calls)})
    risks = [clean(r) for r in parts.get("risks") or [] if clean(r)]
    if risks:
        slides.append({"kind": "risk", "say": risks[0]})
    if parts.get("for_us"):
        slides.append({"kind": "for_us", "say": clean(parts["for_us"])})
    for s in slides:
        s["say"] = _spoken(s["say"])
    return slides + [{"kind": "end", "say": _TH_END_SAY.format(firm)}]


# ---------- the slides ----------

_CSS = """
.who{margin-top:40px;border-left:8px solid #ffd43b;padding-left:24px}
.who b{display:block;font-size:44px;color:#ffd43b;line-height:1.3}
.who span{display:block;font-size:32px;color:#c6d3f5;margin-top:8px;line-height:1.35}
.hl{font-size:VAR_HL;font-weight:700;line-height:1.3;margin-top:40px;text-wrap:balance}
.txt{margin-top:44px;background:rgba(255,255,255,.07);border-left:8px solid #ffd43b;border-radius:18px;
  padding:30px 34px;font-size:VAR_TXT;line-height:1.45}
.fg{margin-top:26px;display:flex;justify-content:space-between;align-items:center;gap:26px;
  background:rgba(255,255,255,.07);border-radius:22px;padding:24px 30px}
.fg span{font-size:36px;line-height:1.35;color:#dbe4ff}
.fg b{font-size:VAR_FIG;color:#ffd43b;white-space:nowrap;text-align:right}
.pt{margin-top:28px;background:rgba(255,255,255,.07);border-radius:22px;padding:24px 30px;
  font-size:VAR_PT;line-height:1.42;display:flex;gap:18px}
.pt i{font-style:normal;color:#ffd43b;font-weight:700;white-space:nowrap}
.end{font-size:56px;font-weight:700;line-height:1.3}
"""


def _page(slide: Dict, parts: Dict, i: int, n: int) -> str:
    e = html.escape
    say = qv._letters(slide["say"])
    longest = max((len(b) for _, b in slide.get("figures") or []), default=0)
    css = mv._css() + _CSS.replace(
        "VAR_HL", qv._size(qv._letters(parts["headline"]), [(50, "72px"), (80, "64px")], "56px")).replace(
        "VAR_TXT", qv._size(say, [(150, "50px"), (230, "45px"), (320, "41px"), (420, "37px")], "34px")).replace(
        "VAR_FIG", qv._size(longest, [(8, "60px"), (14, "48px")], "38px")).replace(
        "VAR_PT", qv._size(say, [(160, "42px"), (240, "38px")], "34px"))
    logo = '<img src="{}">'.format(mv._LOGO.as_uri()) if mv._LOGO.exists() else ""
    if slide["kind"] == "outro":
        return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
                '<div class="outro">{}<div class="t">{}</div><div class="s">{}</div></div>'
                '</body></html>').format(css, logo, _TH_FOLLOW, _TH_FOLLOW_SUB)
    firm = parts["firm"]
    if slide["kind"] == "title":
        body = ('<div class="pill">{}</div><div class="date">{}</div>'
                '<div class="who"><b>{}</b><span>{} · {}</span></div><div class="hl">{}</div>').format(
            e(config.HOUSE_SERIES), e(ai.th_date(date.fromisoformat(parts["day"]))), e(firm["name"]),
            e(parts["label"]), e(parts.get("title") or ""), e(parts["headline"]))
    elif slide["kind"] == "figures":
        body = '<div class="pill">{}</div>{}'.format(_TH_HEAD["figures"], "".join(
            '<div class="fg"><span>{}</span><b>{}</b></div>'.format(e(a), e(b)) for a, b in slide["figures"]))
    elif slide["kind"] == "calls":
        body = '<div class="pill">{}</div>{}'.format(_TH_HEAD["calls"], "".join(
            '<div class="pt"><i>{}</i><span>{}</span></div>'.format(e(t), e(s)) for t, s in slide["calls"]))
    elif slide["kind"] == "end":
        body = '<div class="end">{}</div><div class="small">{}<br>{}<br>{}</div>'.format(
            e(_TH_FOLLOW_SUB), e(_TH_VIEW_OF.format(firm["short"])), e(_TH_DISCLAIMER),
            e("{}: {}".format(ai._TH_SOURCES, firm["name"])))
    else:   # view / risk / for_us: the line as written in the post
        text = slide.get("show") or slide["say"]
        body = '<div class="pill">{}</div><div class="txt">{}</div>'.format(_TH_HEAD[slide["kind"]], e(text))
    bars = "".join('<i class="on"></i>' if j <= i else "<i></i>" for j in range(n))
    return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
            '<div class="top">{}</div><div class="brand">{}{}</div><div class="wrap mid">{}</div>'
            '</body></html>').format(css, bars, logo, mv._TH_BRAND, body)


def _shown(slides: List[Dict], parts: Dict) -> None:
    """What the text slides show: the post's own wording (the spoken form has "%" written out)."""
    clean = lambda s: mv._plain(str(s or ""))  # noqa: E731
    risks = [clean(r) for r in parts.get("risks") or [] if clean(r)]
    own = {"view": clean(parts.get("view")), "risk": risks[0] if risks else "", "for_us": clean(parts.get("for_us"))}
    for s in slides:
        if own.get(s["kind"]):
            s["show"] = own[s["kind"]]


# ---------- the video ----------

def _drop(slides: List[Dict], clips: Optional[List[np.ndarray]]) -> bool:
    """Leave out the next slide of _DROP (and its clip); False when none is left."""
    for k in _DROP:
        for i, s in enumerate(slides):
            if s["kind"] == k:
                print("[{}] too long: \"{}\" left out".format(WHO, k))
                slides.pop(i)
                if clips:
                    clips.pop(i)
                return True
    return False


def date_line(parts: Dict) -> str:
    """How a repeat is spotted (the Reel's description; TikTok's mark): the series and the day."""
    return "{} {} | {}".format(_ICON, config.HOUSE_SERIES, ai.th_date(date.fromisoformat(parts["day"])))


def caption(parts: Dict, line: str) -> str:
    """The Reel / TikTok description: the headline, the date line, the firm and period, the key forecasts,
    the firm's-view note, disclaimer, source, hashtags (max 2,200 characters, TikTok's limit)."""
    firm = parts["firm"]
    tags = []
    _tags(str(config.HOUSE_TAGS).split(), 6, tags)
    _tags(parts.get("hashtags"), 1, tags)
    _tags(parts.get("hashtags_en"), 1, tags)
    lines = [parts["headline"], line, "", "\U0001f3e6 {} · {}".format(firm["name"], parts["label"])]
    lines += ["• " + x for x in (parts.get("figures") or [])[:_MAX_FIGURES]]
    lines += ["", "\U0001f4dd " + _TH_VIEW_OF.format(firm["short"]), "⚠️ " + _TH_DISCLAIMER,
              "{}: {} {}".format(ai._TH_SOURCES, firm["name"], parts.get("url") or ""), " ".join(tags[:9])]
    return "\n".join(lines)[:2200]


def make(parts: Dict, out: Path, with_voice: bool = True, keep_slides: bool = False) -> Dict:
    """Write the MP4 and its caption and script (.txt next to it).
    {"video", "story" (the video when it fits a Story, else None), "caption", "seconds", "voice", "line"}."""
    slides = script(parts)
    while sum(qv._letters(s["say"]) for s in slides) > MAX_LETTERS and _drop(slides, None):
        pass
    _shown(slides, parts)
    speed = float(config.HOUSE_VIDEO_SPEED or mv.TTS_SPEED)
    old_speed, mv.TTS_SPEED = mv.TTS_SPEED, speed   # market_video.encode plays the voice at this speed
    try:
        clips, voice_model = qv.voice([s["say"] for s in slides]) if with_voice else (None, None)
        if clips:
            while qv._seconds(clips, speed) > mv.STORY_MAX and _drop(slides, clips):
                pass
            print("[{}] voice {:.1f}s at x{} ({}, {})".format(
                WHO, sum(len(x) for x in clips) / mv._RATE / speed, speed, voice_model, mv.TTS_VOICE))
            clips = clips + [np.zeros(int(mv._RATE * mv._OUTRO * speed), dtype="<i2")]
        else:   # silent: each slide long enough to read; it must fit a Story too
            while (sum(qv._read_time(s) for s in slides) + mv._OUTRO + mv._TAIL > mv.STORY_MAX
                   and _drop(slides, None)):
                pass
        slides = slides + [{"kind": "outro", "say": ""}]
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="house_view_video_") as tmp:
            folder = Path(tmp)
            wav = None
            if clips:
                times = [len(x) / mv._RATE / speed for x in clips]
                wav = folder / "voice.wav"
                with wave.open(str(wav), "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(mv._RATE)
                    w.writeframes(np.concatenate(clips).tobytes())
            else:
                times = [mv._OUTRO if not s["say"] else qv._read_time(s) for s in slides]
            times[-1] += mv._TAIL
            n = len(slides) - 1   # the progress bar leaves out the logo card
            pngs = mv.render([_page(s, parts, i, n) for i, s in enumerate(slides)], folder)
            mv.encode(pngs, times, wav, out)
            if keep_slides:
                for png in pngs:
                    shutil.copy(png, "{}_{}".format(out.with_suffix(""), png.name))
    finally:
        mv.TTS_SPEED = old_speed
    seconds = sum(times)
    print("[{}] {} ({:.1f}s): {}".format(WHO, out.name, seconds, ", ".join(
        "{} {:.1f}s".format(s["kind"], t) for s, t in zip(slides, times))))
    line = date_line(parts)
    text = caption(parts, line)
    out.with_suffix(".txt").write_text("{}\n\n--- voice-over script ---\n{}\n".format(
        text, "\n\n".join("[{}] {}".format(s["kind"], s["say"]) for s in slides if s["say"])), encoding="utf-8")
    return {"video": out, "story": out if seconds <= mv.STORY_MAX else None, "caption": text,
            "seconds": seconds, "voice": voice_model if with_voice else None, "line": line}


def load_parts(path: Path) -> Optional[Dict]:
    try:
        parts = json.loads(path.read_text(encoding="utf-8"))
        date.fromisoformat(parts["day"])
        if not (parts["headline"] and parts["firm"]["short"] and parts["firm"]["name"] and parts["label"]):
            raise ValueError("no headline / firm")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("[{}] no house view post's pieces in {} ({}); no video".format(WHO, path, type(exc).__name__))
        return None
    return parts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--parts", metavar="FILE", required=True, help="the pieces house_view_post --save-parts wrote")
    ap.add_argument("--out", default="out/video/house_view.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true", help="post even where it is already up")
    ap.add_argument("--only", choices=["reel", "story", "tiktok"], help="post to just one of them")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    parts = load_parts(Path(args.parts))
    if not parts:
        return 0   # no house view post in this run (nothing new, or already up): nothing to tell
    line = date_line(parts)
    want = [args.only] if args.only else ["reel", "story", "tiktok"]
    print("[{}] \"{}\" ({}): {} | {}".format(WHO, line, " + ".join(want), parts["firm"]["id"], parts["headline"][:80]))
    todo, failed = (want, False) if args.dry_run else vp.destinations(want, line, args.force)
    if not todo:
        print("[{}] nothing to post".format(WHO))
        return 1 if failed else 0
    try:
        got = make(parts, Path(args.out), with_voice=not args.no_voice, keep_slides=args.dry_run)
    except Exception as exc:  # noqa: BLE001 - Chrome / ffmpeg / TTS failures: logged, then exit 1
        print("[{}] can't make the video: {}: {}".format(WHO, type(exc).__name__, exc))
        return 1
    print("[{}] video {:.0f}s ({}); Story: {}".format(
        WHO, got["seconds"], got["voice"] or "no voice", "yes" if got["story"] else "too long"))
    if args.dry_run:
        print("[{}] dry run; nothing posted. Description:\n{}".format(WHO, got["caption"]))
        return 0
    if not got["voice"] and not args.no_voice:
        if not args.allow_silent:
            print("[{}] no voice-over (text-to-speech quota used up?); nothing posted. "
                  "--allow-silent posts it anyway.".format(WHO))
            return 1
        print("[{}] no voice-over; posting it silent".format(WHO))
    failed = vp.publish(todo, got, line) or failed
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
