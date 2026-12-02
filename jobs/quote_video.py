"""Tell the quote post (jobs/quote_post.py) as a short video (1080x1920 MP4, under 60
seconds) and post it as a Facebook Reel and Story, and to TikTok.

Run by .github/workflows/quote_post.yml right after the quote post, from the pieces
that post saved (python -m jobs.quote_post --save-parts FILE). Without them (no quote
post in this run: it was already up) no video is made.

The slides, each read aloud by Gemini text-to-speech (one request per slide, so each
slide lasts as long as its voice; the free tier allows 10 a day per model, then the
next model):
  1. the quote: the Thai on screen with the English and who said it where, spoken as
     "<name> said: <Thai quote>";
  2. what it means;
  3. the real numbers, when the post has a study (its question and answer);
  4. the key points (two);
  5. how to apply it;
  6. the closing line (follow the Page, not investment advice), then the logo card.
The spoken texts are the post's own (checked when the post was written: no number
that isn't in the quote, its source or its study), so the video makes no AI text
request. When the video would be longer than a Facebook Story allows (60 s), slides
are left out: the key points, then how to apply it, then the numbers.

A day's video goes up once: the Reel's description has its date line
("🎬 <series> | <date>"); TikTok leaves a mark in Upstash Redis. Nothing is posted
without a voice-over (the quota is used up), unless --allow-silent.

Usage:
    python -m jobs.quote_post --dry-run --save-parts parts.json
    python -m jobs.quote_video --parts parts.json --dry-run     # only make the video (out/video/)
    python -m jobs.quote_video --parts parts.json               # make it and post it
    python -m jobs.quote_video --parts parts.json --no-voice    # silent (no text-to-speech request)
    python -m jobs.quote_video --parts parts.json --only tiktok # reel / story / tiktok: just one of them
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
from typing import Dict, List, Optional, Tuple

import numpy as np

from . import ai_news as ai, config, market_video as mv, video_post as vp
from . import quote_post as qp
from .movers_post import _tags

WHO = "quote_video"
_ICON = "\U0001f3ac"                                       # clapper board
_TH_SAID = "{} กล่าวไว้ว่า"                                  # "<name> said:"
_TH_HEAD = {"meaning": "ความหมาย", "data": "ข้อมูลจริง",      # "what it means", "the real numbers"
            "points": "ประเด็นสำคัญ", "apply": "นำไปใช้อย่างไร"}  # "the key points", "how to apply it"
_TH_DATA_SAY = "ข้อมูลจริงว่าอย่างไร"                        # "what do the real numbers say"
_TH_FOLLOW = "กดติดตาม ลงทุนยังไง"                          # "follow ลงทุนยังไง"
_TH_FOLLOW_SUB = "หยิบคำคมนักลงทุนระดับโลกมาอธิบายให้ฟังทุกสัปดาห์"   # "world investors' quotes, explained weekly"
_TH_DISCLAIMER = "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"     # "for education, not investment advice"
# spoken at the end: "follow the Page: every week we explain a quote of the world's great
# investors. This is not investment advice."
_TH_END_SAY = ("ติดตามเพจลงทุนยังไงไว้ ทุกสัปดาห์เราหยิบคำคมของนักลงทุนระดับโลกมาอธิบายให้ฟัง "
               "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ")
_DROP = ["points", "apply", "data"]   # left out in this order when the video is too long
MAX_LETTERS = 1150                    # far longer than a Story: slides left out before the voice request


def _letters(s: str) -> int:
    return len(re.sub(r"\s", "", s or ""))


def _spoken(s: str) -> str:
    """A line as it is read aloud: "%" in words (the voice may skip the sign)."""
    return re.sub(r"\s*%", " เปอร์เซ็นต์", s)


# ---------- the script ----------

def script(parts: Dict) -> List[Dict]:
    """The slides [{"kind", "say", ...}] from the post's pieces (each with its text)."""
    q = parts["quote"]
    clean = lambda s: mv._plain(str(s or ""))  # noqa: E731
    slides = [{"kind": "quote", "say": "{} {}".format(_TH_SAID.format(q["by_th"]), clean(q["th"]))}]
    if parts.get("meaning"):
        slides.append({"kind": "meaning", "say": clean(parts["meaning"])})
    st = parts.get("study")
    if st and st.get("question") and st.get("answer"):
        slides.append({"kind": "data", "say": _spoken("{} {}".format(clean(st["question"]), clean(st["answer"]))),
                       "question": clean(st["question"]), "answer": clean(st["answer"])})
    points = [clean(p) for p in parts.get("points") or [] if clean(p)][:2]
    if points:
        slides.append({"kind": "points", "say": " ".join(points), "points": points})
    if parts.get("apply"):
        slides.append({"kind": "apply", "say": clean(parts["apply"])})
    return slides + [{"kind": "end", "say": _TH_END_SAY}]


# ---------- the slides ----------

_CSS = """
.qm{font-size:170px;font-weight:700;line-height:.6;color:#ffd43b;margin-top:46px;height:80px}
.qt{font-size:VAR_QT;font-weight:700;line-height:1.3;margin-top:10px;text-wrap:balance}
.qe{font-size:VAR_QE;font-style:italic;line-height:1.42;color:#9fb4e6;margin-top:30px}
.qby{margin-top:34px;border-left:8px solid #ffd43b;padding-left:24px}
.qby b{display:block;font-size:42px;color:#ffd43b}
.qby span{display:block;font-size:29px;color:#c6d3f5;margin-top:6px;line-height:1.35}
.txt{margin-top:44px;background:rgba(255,255,255,.07);border-left:8px solid #ffd43b;border-radius:18px;
  padding:30px 34px;font-size:VAR_TXT;line-height:1.45}
.hd{font-size:50px;font-weight:700;line-height:1.28;margin-top:36px;text-wrap:balance}
.ans{margin-top:34px;background:rgba(255,212,59,.12);border:2px solid rgba(255,212,59,.5);border-radius:28px;
  padding:28px 32px;font-size:VAR_TXT;font-weight:600;line-height:1.38}
.pt{margin-top:30px;background:rgba(255,255,255,.07);border-radius:22px;padding:26px 30px;
  font-size:VAR_TXT;line-height:1.42;display:flex;gap:18px}
.pt i{font-style:normal;color:#ffd43b;font-weight:700}
.end{font-size:58px;font-weight:700;line-height:1.3}
"""


def _size(n: int, sizes: List[Tuple[int, str]], last: str) -> str:
    """The first size whose letter limit `n` stays under, else `last`."""
    return next((s for limit, s in sizes if n <= limit), last)


def _page(slide: Dict, parts: Dict, i: int, n: int) -> str:
    e = html.escape
    q = parts["quote"]
    css = mv._css() + _CSS.replace(
        "VAR_QT", _size(_letters(q["th"]), [(70, "74px"), (110, "64px"), (160, "56px")], "50px")).replace(
        "VAR_QE", _size(len(q["en"]), [(110, "38px"), (190, "34px")], "30px")).replace(
        "VAR_TXT", _size(_letters(slide["say"]), [(150, "50px"), (230, "45px"), (320, "41px")], "37px"))
    logo = '<img src="{}">'.format(mv._LOGO.as_uri()) if mv._LOGO.exists() else ""
    if slide["kind"] == "outro":
        return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
                '<div class="outro">{}<div class="t">{}</div><div class="s">{}</div></div>'
                '</body></html>').format(css, logo, _TH_FOLLOW, _TH_FOLLOW_SUB)
    if slide["kind"] == "quote":
        body = ('<div class="pill">{}</div><div class="date">{}</div><div class="qm">“</div>'
                '<div class="qt">{}</div><div class="qe">“{}”</div>'
                '<div class="qby"><b>{} ({})</b><span>{}</span></div>').format(
            e(config.QUOTE_SERIES), e(ai.th_date(date.fromisoformat(parts["day"]))), e(q["th"]), e(q["en"]),
            e(q["by_th"]), e(q["by"]), e(q.get("where_th") or ""))
    elif slide["kind"] == "data":
        body = '<div class="pill">{}</div><div class="hd">{}</div><div class="ans">{}</div>'.format(
            _TH_HEAD["data"], e(slide["question"]), e(slide["answer"]))
    elif slide["kind"] == "points":
        body = '<div class="pill">{}</div>{}'.format(_TH_HEAD["points"], "".join(
            '<div class="pt"><i>{}</i><span>{}</span></div>'.format(k, e(p))
            for k, p in enumerate(slide["points"], 1)))
    elif slide["kind"] == "end":
        body = '<div class="end">{}</div><div class="small">{}<br>{}</div>'.format(
            e(_TH_FOLLOW_SUB), e(_TH_DISCLAIMER), e(q.get("where_th") or q["by"]))
    else:   # meaning / apply
        body = '<div class="pill">{}</div><div class="txt">{}</div>'.format(_TH_HEAD[slide["kind"]], e(slide["say"]))
    bars = "".join('<i class="on"></i>' if j <= i else "<i></i>" for j in range(n))
    return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
            '<div class="top">{}</div><div class="brand">{}{}</div><div class="wrap mid">{}</div>'
            '</body></html>').format(css, bars, logo, mv._TH_BRAND, body)


# ---------- the voice and the video ----------

def voice(says: List[str]) -> Tuple[Optional[List[np.ndarray]], Optional[str]]:
    """(each slide's voice clip, model), or (None, None): one request per slide, the
    same voice model for all of them."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[{}] GEMINI_API_KEY not set; silent video".format(WHO))
        return None, None
    gap = np.zeros(int(mv._RATE * mv._GAP), dtype="<i2")
    clips, models = [], list(mv.TTS_MODELS)
    for text in says:
        pcm, model = mv._tts_one(key, text, models)
        if pcm is None:
            print("[{}] a slide got no voice (text-to-speech quota used up?)".format(WHO))
            return None, None
        models = [model] + [m for m in models if m != model]
        clips.append(np.concatenate([mv._trim(pcm), gap]))
    return clips, models[0]


def _read_time(slide: Dict) -> float:
    """How long a silent slide stays up: long enough to read it."""
    return 3.0 + _letters(slide["say"]) / 22.0


def _seconds(clips: List[np.ndarray], speed: float) -> float:
    """The video's length with these voice clips (plus the logo card and the tail)."""
    return sum(len(c) for c in clips) / mv._RATE / speed + mv._OUTRO + mv._TAIL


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
    return "{} {} | {}".format(_ICON, config.QUOTE_SERIES, ai.th_date(date.fromisoformat(parts["day"])))


def caption(parts: Dict, line: str) -> str:
    """The Reel / TikTok description: the Thai quote, the date line, who said it where,
    the English, disclaimer, hashtags (max 2,200 characters, TikTok's limit)."""
    q = parts["quote"]
    tags = []
    _tags(str(config.QUOTE_TAGS).split(), 6, tags)
    _tags(parts.get("hashtags"), 1, tags)
    _tags(parts.get("hashtags_en"), 1, tags)
    lines = ["❝ {} ❞".format(q["th"]), line, "", qp.by_line(q), "\"{}\"".format(q["en"]),
             "", "⚠️ " + _TH_DISCLAIMER, " ".join(tags[:9])]
    return "\n".join(lines)[:2200]


def make(parts: Dict, out: Path, with_voice: bool = True, keep_slides: bool = False) -> Dict:
    """Write the MP4 and its caption and script (.txt next to it).
    {"video", "story" (the video when it fits a Story, else None), "caption", "seconds", "voice", "line"}."""
    slides = script(parts)
    while sum(_letters(s["say"]) for s in slides) > MAX_LETTERS and _drop(slides, None):
        pass
    speed = float(config.QUOTE_VIDEO_SPEED or mv.TTS_SPEED)
    old_speed, mv.TTS_SPEED = mv.TTS_SPEED, speed   # market_video.encode plays the voice at this speed
    try:
        clips, voice_model = voice([s["say"] for s in slides]) if with_voice else (None, None)
        if clips:
            while _seconds(clips, speed) > mv.STORY_MAX and _drop(slides, clips):
                pass
            print("[{}] voice {:.1f}s at x{} ({}, {})".format(
                WHO, sum(len(x) for x in clips) / mv._RATE / speed, speed, voice_model, mv.TTS_VOICE))
            clips = clips + [np.zeros(int(mv._RATE * mv._OUTRO * speed), dtype="<i2")]
        else:   # silent: each slide long enough to read; it must fit a Story too
            while sum(_read_time(s) for s in slides) + mv._OUTRO + mv._TAIL > mv.STORY_MAX and _drop(slides, None):
                pass
        slides = slides + [{"kind": "outro", "say": ""}]
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="quote_video_") as tmp:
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
            else:   # silent: long enough to read the slide
                times = [mv._OUTRO if not s["say"] else _read_time(s) for s in slides]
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
        q = parts["quote"]
        if not (q["th"] and q["en"] and q["by_th"] and q["by"]):
            raise ValueError("no quote / name")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("[{}] no quote post's pieces in {} ({}); no video".format(WHO, path, type(exc).__name__))
        return None
    return parts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--parts", metavar="FILE", required=True, help="the pieces quote_post --save-parts wrote")
    ap.add_argument("--out", default="out/video/quote.mp4", help="where to write the video")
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
        return 0   # no quote post in this run (already up): nothing to tell
    line = date_line(parts)
    want = [args.only] if args.only else ["reel", "story", "tiktok"]
    print("[{}] \"{}\" ({}): {}".format(WHO, line, " + ".join(want), parts["quote"]["en"][:80]))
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
