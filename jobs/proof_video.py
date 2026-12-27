"""Tell the week's "proof by numbers" study (jobs/proof_post.py, posted on Sunday) as
a short video (1080x1920 MP4, under 60 seconds) and post it as a Facebook Reel and
Story, and to TikTok.

Run by .github/workflows/proof_post.yml on Sunday 08:30 Thai time, right after the
proof post. The study is the one of the latest Sunday (that day itself when run on a
Sunday): the week's pick (proof_post.pick), computed again from the same Yahoo Finance
closes (sessions before that Sunday), so its numbers are the post's. --study tells
another study.

How it works:
  1. One Gemini request turns the study (question, method, results, real cases,
     answer) into five parts: the hook, how it was tested, the result, a closer look
     and the answer, each with a spoken text and a short line for the screen. A part
     with a number that isn't in the study, an advice word or no Thai is dropped (the
     study's own text is used instead).
  2. Gemini text-to-speech reads each part in its own request (6 requests with the
     closing line; the free tier allows 10 a day per model, then the next model),
     played VIDEO_TTS_SPEED times faster (default 1.5). When the video would be longer
     than a Facebook Story allows (60 s), parts are left out: the closer look, then
     the method.
  3. Each slide (jobs/market_video.py's look) has the part's line and its spoken text
     as a caption, for viewers with the sound off; the result slide shows the post's
     card (jobs/post_card.study_card).

The study's video goes up once: the Reel's description has the date line
("🎬 <series> | <the post's Sunday>"); TikTok leaves a mark in Upstash Redis.

Usage:
    python -m jobs.proof_video --dry-run                   # only make the video (out/video/)
    python -m jobs.proof_video                             # make it and post it
    python -m jobs.proof_video --date 2026-12-07 --dry-run # as the run of that (Thai) day
    python -m jobs.proof_video --study vix --dry-run       # another study
    python -m jobs.proof_video --no-voice --dry-run        # silent (no text-to-speech request)
"""
import argparse
import html
import re
import shutil
import sys
import tempfile
import wave
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from . import ai_news as ai, config, market_video as mv
from . import hashtags as ht
from . import outlook_post as op, proof_post as pp, topic_video as tv, video_post as vp

WHO = "proof_video"
_ICON = "\U0001f3ac"                                              # clapper board
_TH_HEAD = {"method": "วิธีทดสอบ", "result": "ผลการทดสอบ",          # "how it was tested", "results"
            "detail": "เจาะลึก", "answer": "สรุป"}                  # "a closer look", "in summary"
_TH_PILL = "พิสูจน์ด้วยตัวเลข"                                      # "proof by numbers"
_TH_FOLLOW_SUB = "พิสูจน์ความเชื่อเรื่องตลาดหุ้นด้วยข้อมูลจริง ทุกสัปดาห์"  # "market beliefs tested with real data, weekly"
# spoken at the end: "follow the Page: every week we test a stock market belief with
# real data. This is not investment advice."
_TH_END_SAY = ("ติดตามเพจลงทุนยังไงไว้ ทุกสัปดาห์เราพิสูจน์ความเชื่อเรื่องตลาดหุ้นด้วยข้อมูลจริง "
               "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ")
_PARTS = ["hook", "method", "result", "detail", "answer"]
_DROP = ["detail", "method"]   # left out in this order when the video is too long
LETTERS = 900       # the script's length the AI is asked for (letters, without spaces; ~14 a second)
MAX_LETTERS = 1400  # far longer: parts are left out before the voice request (then by its length)
# advice, not facts (narrower than stock_post._OPINION: "โอกาส" is "the odds" in a study)
_ADVICE = re.compile(r"น่าซื้อ|ควรซื้อ|ควรขาย|จังหวะซื้อ|เข้าซื้อ|ช้อนซื้อ|ขายทำกำไร|แนะนำ|น่าลงทุน|ราคาเป้า|"
                     r"\b(?:buy|sell|should)\b", re.I)

SCRIPT_PROMPT = """You write the voice-over of a vertical video under 60 seconds (Facebook Reel,
TikTok) for Thai investors: one "proof by numbers" study that tests a common market belief with
real market history. The study below was computed by code and is correct; everything you may say
is in it. Return JSON:
{{"hook": {{"say": "...", "screen": "..."}},
  "method": {{"say": "...", "screen": "..."}},
  "result": {{"say": "...", "screen": "..."}},
  "detail": {{"say": "...", "screen": "..."}},
  "answer": {{"say": "...", "screen": "..."}}}}
- hook: the belief as a short question, then its most surprising finding in one sentence
  (max ~90 letters together); a fact, not a riddle or clickbait.
- method: how it was tested, in one plain sentence: the data and the years (max ~120 letters).
- result: the key result with its numbers (max ~230 letters).
- detail: one more finding, or one real case from the study, that adds to the result
  (max ~200 letters).
- answer: the short answer, and what the numbers do NOT show (max ~180 letters).
- "say" is read aloud: natural spoken {lang}, linking words between the parts so it sounds like
  one story. Numbers as digits, but units as words: "เปอร์เซ็นต์" not "%".
- "screen" is that part's line on screen: max ~45 letters, its key fact or number, no full stop.
- The hook's "screen" is shown big in the video's first 2 seconds: max ~30 letters, built around its most striking number (e.g. "Bitcoin กลับเหนือ 48,000 ดอลลาร์"), a fact, not a question.
- All "say" texts together: about {letters} letters.
- The first "say" that mentions an average or a median says what is averaged and over how many
  years or cases, in a few words, as the study has it (e.g. "เดือน... เฉลี่ยจาก ... ปี"), so nobody
  takes one month's average for a full year's return. A "screen" with an average names what it is of.
Only numbers written in the study, written the same way (same rounding); the years shown may be
used too. Past results in the past tense. No forecast, no buy / sell, no advice, no market timing.
Keep index names in English (S&P 500, VIX, Nikkei 225). No emoji, hashtags, greetings or
"ครับ" / "ค่ะ" (the closing line is added).

STUDY: {question}

METHOD:
{method}

RESULTS:
{results}

REAL CASES:
{examples}

SHORT ANSWER: {answer}

LIMITS:
{limits}
"""


def post_day(today: date) -> date:
    """The day of the proof post the video tells: the latest Sunday (today when it is one)."""
    return today - timedelta(days=(today.weekday() + 1) % 7)


def date_line(day: date) -> str:
    """'🎬 <series> | <the post's day>': how a repeat is spotted."""
    return "{} {} | {}".format(_ICON, config.PROOF_SERIES, ai.th_date(day))


# ---------- the script ----------

def _allowed(st: Dict) -> set:
    own = "\n".join([st["question"], st["answer"]] + st["method"] + st["results"]
                    + pp.example_lines(st.get("example") or []) + st["limits"])
    return set(pp._NUM.findall(own))


def _clean(s, allowed: set, what: str) -> str:
    """The AI's text, or "" when it has a number that isn't in the study, an advice
    word or no Thai script."""
    s = mv._plain(ai._social_line(s))
    if not s:
        return ""
    # "12 เปอร์เซ็นต์" is checked as a percent, like "12%"
    if not pp._numbers_ok(re.sub(r"\s*เปอร์เซ็นต์", "%", s), allowed):
        print("[{}] {} dropped (a number not in the study): {}".format(WHO, what, s[:80]))
        return ""
    if _ADVICE.search(s):
        print("[{}] {} dropped (advice): {}".format(WHO, what, s[:80]))
        return ""
    return s if ai._lang_ok(s) else ""


def _own(st: Dict) -> Dict[str, str]:
    """Each part from the study's own text, for a part the AI gave nothing usable for."""
    detail = ""
    for title, details in st.get("example") or []:
        detail = "{}: {}".format(title, details[0]) if details else title
        break
    if not detail and len(st["results"]) > 2:
        detail = st["results"][2]
    return {"hook": st["question"], "method": (st["method"] or [""])[0],
            "result": " ".join(st["results"][:2]), "detail": detail, "answer": st["answer"]}


def script(st: Dict, with_ai: bool = True) -> Tuple[List[Dict], Optional[str]]:
    """([{"kind", "say", "screen"}] of the video's parts, model)."""
    allowed = _allowed(st)
    raw, model = {}, None
    if with_ai and config.GEMINI_API_KEY:
        bullets = lambda xs: "\n".join("- " + x for x in xs) or "-"  # noqa: E731
        out, model = ai._ask(config.GEMINI_API_KEY, SCRIPT_PROMPT.format(
            lang=config.AI_SOCIAL_LANG, letters=LETTERS, question=st["question_en"],
            method=bullets(st["method"]), results=bullets(st["results"]),
            examples="\n".join(pp.example_lines(st.get("example") or [])) or "-",
            answer=st["answer"], limits=bullets(st["limits"])))
        raw = out if isinstance(out, dict) else {}
        print("[{}] script: {}".format(WHO, model if raw else "no answer; the study's own text"))
    own = _own(st)
    beats = []
    for k in _PARTS:
        got = raw.get(k) if isinstance(raw.get(k), dict) else {}
        say = _clean(got.get("say"), allowed, k)
        screen = _clean(got.get("screen"), allowed, k + " screen") if say else ""
        if not say:
            say = mv._plain(own[k])   # the study's own text: its numbers are the study's
        if say:
            beats.append({"kind": k, "say": say, "screen": screen})
    return beats, model if raw else None


# ---------- the slides ----------

_CSS = """
.hd{font-size:60px;font-weight:700;line-height:1.24;margin-top:34px;text-wrap:balance}
.hook{text-wrap:balance}
.cap{margin-top:40px;background:rgba(255,255,255,.07);border-left:8px solid #ffd43b;border-radius:18px;
  padding:26px 30px;font-size:VAR_CAP;line-height:1.45}
.card{display:block;width:800px;height:auto;margin-top:26px;border-radius:24px;
  box-shadow:0 18px 60px rgba(0,0,0,.45)}
.card+.cap{margin-top:30px}
.src{margin-top:44px;font-size:30px;color:#9fb4e6}
.end{font-size:58px;font-weight:700;line-height:1.3}
"""


def _cap_size(text: str, with_card: bool) -> str:
    if with_card:
        return "32px"
    n = tv._letters(text)
    return "34px" if n > 300 else "37px" if n > 220 else "41px"


def _page(slide: Dict, st: Dict, i: int, n: int) -> str:
    e = html.escape
    card = slide.get("card")
    css = mv._css() + _CSS.replace("VAR_CAP", _cap_size(slide["say"], bool(card)))
    logo = '<img src="{}">'.format(mv._LOGO.as_uri()) if mv._LOGO.exists() else ""
    if slide["kind"] == "outro":
        return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
                '<div class="outro">{}<div class="t">{}</div><div class="s">{}</div></div>'
                '</body></html>').format(css, logo, mv._TH_FOLLOW, _TH_FOLLOW_SUB)
    src = "{}: {}".format(ai._TH_SOURCES, st["source"])
    mid = True
    if slide["kind"] == "hook":   # the first 2 seconds: the finding big (the source is on the end slide)
        shown = "{} {}".format(slide.get("screen") or "", slide["say"])
        body = mv.hook_html(_TH_PILL, slide.get("screen"), slide["say"],
                            st["question"] if st["question"] not in shown else "")
    elif slide["kind"] == "end":
        body = '<div class="end">{}</div><div class="small">{}<br>{}</div>'.format(
            e(_TH_FOLLOW_SUB), e(op._TH_DISCLAIMER), e(src))
    elif card:   # the post's card instead of the screen line: it shows the numbers
        mid = False
        body = '<div class="pill">{}</div><img class="card" src="{}"><div class="cap">{}</div>'.format(
            _TH_HEAD[slide["kind"]], Path(card).as_uri(), e(slide["say"]))
    else:
        body = '<div class="pill">{}</div>{}<div class="cap">{}</div>'.format(
            _TH_HEAD[slide["kind"]], '<div class="hd">{}</div>'.format(e(slide["screen"])) if slide["screen"] else "",
            e(slide["say"]))
    bars = "".join('<i class="on"></i>' if j <= i else "<i></i>" for j in range(n))
    return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
            '<div class="top">{}</div><div class="brand">{}{}</div><div class="wrap{}">{}</div>'
            '</body></html>').format(css, bars, logo, mv._TH_BRAND, " mid" if mid else "", body)


# ---------- the video ----------

def _drop(slides: List[Dict], clips: Optional[List[np.ndarray]]) -> bool:
    """Leave out the next part of _DROP (and its clip); False when none is left."""
    for k in _DROP:
        for i, s in enumerate(slides):
            if s["kind"] == k:
                print("[{}] too long: \"{}\" left out".format(WHO, k))
                slides.pop(i)
                if clips:
                    clips.pop(i)
                return True
    return False


def voice(says: List[str], who: str = WHO) -> Tuple[Optional[List[np.ndarray]], Optional[str]]:
    """(each slide's voice clip, model), or (None, None): one request per paragraph, each
    by the model that read the one before. When that model stops partway (its daily quota
    runs out), the next model reads only the paragraphs still missing, as topic_video and
    quote_video do. Reading the whole script again with each model, so the voice never
    changed mid-video, used up every model's quota: Monday 7 Dec 2026, 17 paragraphs were
    read for a 6-paragraph video and it still got no voice."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[{}] GEMINI_API_KEY not set; silent video".format(who))
        return None, None
    gap = np.zeros(int(mv._RATE * mv._GAP), dtype="<i2")
    clips, models, used = [], list(mv.TTS_MODELS), []
    for i, text in enumerate(says):
        pcm, model = mv._tts_one(key, text, models)
        if pcm is None:
            print("[{}] paragraph {} of {} got no voice (text-to-speech quota used up?)".format(
                who, i + 1, len(says)))
            return None, None
        if used and model != used[-1]:
            print("[{}] {} stopped after {} of {} paragraphs; {} reads the rest".format(
                who, used[-1], i, len(says), model))
        if model not in used:
            used.append(model)
        models = [model] + [m for m in models if m != model]   # the same voice while it lasts
        clips.append(np.concatenate([mv._trim(pcm), gap]))
    return clips, "+".join(used)


def caption(st: Dict, hook: str, line: str) -> str:
    """The Reel / TikTok description: hook, date line (how a repeat is spotted), the
    question and short answer, disclaimer, source, hashtags (max 2,200 characters)."""
    tags = ht.pick(config.PROOF_TAGS)
    lines = [hook, line, ""]
    if st["question"] not in hook:
        lines.append("❓ " + st["question"])
    lines += ["✅ " + st["answer"], "", "⚠️ " + op._TH_DISCLAIMER,
              "{}: {}".format(ai._TH_SOURCES, st["source"]), " ".join(tags)]
    return "\n".join(lines)[:2200]


def make(day: date, st: Dict, out: Path, with_voice: bool = True, with_ai: bool = True,
         keep_slides: bool = False) -> Dict:
    """Write the MP4 and its caption and script (.txt next to it). `day`: the post's day.
    {"video", "story" (the video when it fits a Story, else None), "caption", "seconds", "voice"}."""
    beats, model = script(st, with_ai)
    if not beats:
        raise RuntimeError("no usable text for the video")
    card = pp.show_card(day, st)   # the post's card (None when it can't be made)
    if card:
        target = next((b for b in beats if b["kind"] == "result"), None) or \
            next((b for b in beats if b["kind"] != "hook"), None)
        if target:
            target["card"] = card
    slides = beats + [{"kind": "end", "say": _TH_END_SAY, "screen": ""}]
    while sum(tv._letters(s["say"]) for s in slides) > MAX_LETTERS and _drop(slides, None):
        pass
    speed = mv.TTS_SPEED
    clips, voice_model = voice([s["say"] for s in slides]) if with_voice else (None, None)
    if clips:
        while tv._seconds(clips, speed) > mv.STORY_MAX and _drop(slides, clips):
            pass
        print("[{}] voice {:.1f}s at x{} ({}, {})".format(
            WHO, sum(len(x) for x in clips) / mv._RATE / speed, speed, voice_model, mv.TTS_VOICE))
        clips = clips + [np.zeros(int(mv._RATE * mv._OUTRO * speed), dtype="<i2")]
    slides = slides + [{"kind": "outro", "say": "", "screen": ""}]
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="proof_video_") as tmp:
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
            times = [mv._OUTRO if not s["say"] else 3.0 + tv._letters(s["say"]) / 22.0 for s in slides]
        times[-1] += mv._TAIL
        n = len(slides) - 1   # the progress bar leaves out the logo card
        pngs = mv.render([_page(s, st, i, n) for i, s in enumerate(slides)], folder)
        mv.encode(pngs, times, wav, out)
        if keep_slides:
            for png in pngs:
                shutil.copy(png, "{}_{}".format(out.with_suffix(""), png.name))
    seconds = sum(times)
    print("[{}] {} ({:.1f}s): {}".format(WHO, out.name, seconds, ", ".join(
        "{} {:.1f}s".format(s["kind"], t) for s, t in zip(slides, times))))
    hook = beats[0]["say"]
    line = date_line(day)
    text = caption(st, hook, line)
    out.with_suffix(".txt").write_text("{}\n\n--- voice-over script ({}) ---\n{}\n".format(
        text, model or "the study's own text", "\n\n".join(
            "[{}] {}{}".format(s["kind"], "<{}> ".format(s["screen"]) if s.get("screen") else "", s["say"])
            for s in slides if s["say"])), encoding="utf-8")
    return {"video": out, "story": out if seconds <= mv.STORY_MAX else None, "caption": text,
            "seconds": seconds, "voice": voice_model if with_voice else None, "line": line}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--date", help="the run's day (Thai date, YYYY-MM-DD); default: today. "
                                   "The video tells the post of the latest Sunday")
    ap.add_argument("--study", choices=sorted(pp.STUDIES), help="this study instead of the week's pick")
    ap.add_argument("--out", default="out/video/proof.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true", help="post even where it is already up")
    ap.add_argument("--only", choices=vp.DESTINATIONS, help="post to just one of them")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--no-ai", action="store_true", help="the study's own text as the script (no AI request)")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    today = date.fromisoformat(args.date) if args.date else datetime.now(op.TH_TZ).date()
    day = post_day(today)
    line = date_line(day)
    want = [args.only] if args.only else list(vp.DESTINATIONS)
    print("[{}] \"{}\" ({}): the post of {}".format(WHO, line, " + ".join(want), day))
    todo, failed = (want, False) if args.dry_run else vp.destinations(want, line, args.force)
    if not todo:   # before the slow study, video and voice requests
        print("[{}] nothing to post".format(WHO))
        return 1 if failed else 0

    mk = pp.Market(day)
    key, why = (args.study, "--study") if args.study else pp.pick(day, mk)
    print("[{}] study {} ({})".format(WHO, key, why))
    st = pp.make_study(key, mk, fallback=not args.study)   # the same study as the post
    if st is None:
        print("[{}] no study could be made; no video".format(WHO))
        return 1
    try:
        got = make(day, st, Path(args.out), with_voice=not args.no_voice, with_ai=not args.no_ai,
                   keep_slides=args.dry_run)
    except Exception as exc:  # noqa: BLE001 - AI / Chrome / ffmpeg failures: logged, then exit 1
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
    return 1 if vp.publish(todo, got, line) or failed else 0


if __name__ == "__main__":
    sys.exit(main())
