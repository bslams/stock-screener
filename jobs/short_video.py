"""What the data videos (jobs/earnings_video.py, jobs/health_video.py) share: the
script's checks, the slides (jobs/market_video.py's look, jobs/proof_video.py's
layout) and the video (voice, slides, ffmpeg). Each part is a dict {"kind", "say"
(read aloud and shown as the caption), "screen" (the big line), "card" (a PNG
shown instead of the big line)}.
"""
import html
import re
import shutil
import tempfile
import wave
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from . import ai_news as ai, market_video as mv, outlook_post as op, proof_post as pp
from . import proof_video as pv, stock_post as sp, topic_video as tv


def clean(s, allowed: set, what: str, who: str) -> str:
    """The AI's text, or "" when it has a number that isn't in the data, an advice
    or opinion word, or no Thai script."""
    s = mv._plain(ai._social_line(s))
    if not s:
        return ""
    # "12 เปอร์เซ็นต์" is checked as a percent, like "12%"
    if not pp._numbers_ok(re.sub(r"\s*เปอร์เซ็นต์", "%", s), allowed):
        print("[{}] {} dropped (a number not in the data): {}".format(who, what, s[:80]))
        return ""
    if pv._ADVICE.search(s) or sp._OPINION.search(s):
        print("[{}] {} dropped (advice or opinion): {}".format(who, what, s[:80]))
        return ""
    return s if ai._lang_ok(s) else ""


def beats(parts: List[str], raw: Dict, own: Dict[str, Tuple[str, str]], allowed: set, who: str) -> List[Dict]:
    """Each part from the AI's answer (`raw`: {kind: {"say", "screen"}}), checked, else
    the one written by code (`own`: {kind: (say, screen)}); a part with neither is
    left out."""
    out = []
    for k in parts:
        got = raw.get(k) if isinstance(raw.get(k), dict) else {}
        say = clean(got.get("say"), allowed, k, who)
        screen = clean(got.get("screen"), allowed, k + " screen", who) if say else ""
        if not say and k in own:   # written by code: its say and screen line go together
            say, screen = mv._plain(own[k][0]), own[k][1]
        if say:
            out.append({"kind": k, "say": say, "screen": screen})
    return out


def page(slide: Dict, i: int, n: int, heads: Dict[str, str], hook_body: str, follow_sub: str,
         src: str) -> str:
    """One slide's HTML: the outro (logo), the hook (`hook_body`), the end (follow line,
    disclaimer, source), a card with its caption, or the part's pill, big line and caption."""
    e = html.escape
    card = slide.get("card")
    css = mv._css() + pv._CSS.replace("VAR_CAP", pv._cap_size(slide["say"], bool(card)))
    logo = '<img src="{}">'.format(mv._LOGO.as_uri()) if mv._LOGO.exists() else ""
    if slide["kind"] == "outro":
        return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
                '<div class="outro">{}<div class="t">{}</div><div class="s">{}</div></div>'
                '</body></html>').format(css, logo, mv._TH_FOLLOW, e(follow_sub))
    mid = True
    if slide["kind"] == "hook":
        body = hook_body
    elif slide["kind"] == "end":
        body = '<div class="end">{}</div><div class="small">{}<br>{}</div>'.format(
            e(follow_sub), e(op._TH_DISCLAIMER), e(src))
    elif card:   # the post's card: it shows the numbers
        mid = False
        body = '<div class="pill">{}</div><img class="card" src="{}"><div class="cap">{}</div>'.format(
            e(heads.get(slide["kind"], "")), Path(card).as_uri(), e(slide["say"]))
    else:
        body = '<div class="pill">{}</div>{}<div class="cap">{}</div>'.format(
            e(heads.get(slide["kind"], "")),
            '<div class="hd">{}</div>'.format(e(slide["screen"])) if slide["screen"] else "", e(slide["say"]))
    bars = "".join('<i class="on"></i>' if j <= i else "<i></i>" for j in range(n))
    return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
            '<div class="top">{}</div><div class="brand">{}{}</div><div class="wrap{}">{}</div>'
            '</body></html>').format(css, bars, logo, mv._TH_BRAND, " mid" if mid else "", body)


def _drop(slides: List[Dict], clips: Optional[List[np.ndarray]], order: List[str], who: str) -> bool:
    """Leave out the next part of `order` (and its clip); False when none is left."""
    for k in order:
        for i, s in enumerate(slides):
            if s["kind"] == k:
                print("[{}] too long: \"{}\" left out".format(who, k))
                slides.pop(i)
                if clips:
                    clips.pop(i)
                return True
    return False


def make(parts: List[Dict], end_say: str, drop: List[str], to_page: Callable[[Dict, int, int], str],
         out: Path, who: str, max_letters: int, with_voice: bool = True,
         keep_slides: bool = False) -> Dict:
    """Write the MP4 of `parts` plus the end slide (`end_say`) and the logo card.
    Parts of `drop` are left out, in that order, while the script is longer than
    `max_letters` or the voice longer than a Story allows. `to_page(slide, i, n)`:
    its HTML. {"slides", "seconds", "voice" (the TTS model, None when silent),
    "story" (the video when it fits a Story, else None)}."""
    slides = parts + [{"kind": "end", "say": end_say, "screen": ""}]
    while sum(tv._letters(s["say"]) for s in slides) > max_letters and _drop(slides, None, drop, who):
        pass
    speed = mv.TTS_SPEED
    clips, voice_model = pv.voice([s["say"] for s in slides], who) if with_voice else (None, None)
    if clips:
        while tv._seconds(clips, speed) > mv.STORY_MAX and _drop(slides, clips, drop, who):
            pass
        print("[{}] voice {:.1f}s at x{} ({}, {})".format(
            who, sum(len(x) for x in clips) / mv._RATE / speed, speed, voice_model, mv.TTS_VOICE))
        clips = clips + [np.zeros(int(mv._RATE * mv._OUTRO * speed), dtype="<i2")]
    slides = slides + [{"kind": "outro", "say": "", "screen": ""}]
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=who + "_") as tmp:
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
        pngs = mv.render([to_page(s, i, n) for i, s in enumerate(slides)], folder)
        mv.encode(pngs, times, wav, out)
        if keep_slides:
            for png in pngs:
                shutil.copy(png, "{}_{}".format(out.with_suffix(""), png.name))
    seconds = sum(times)
    print("[{}] {} ({:.1f}s): {}".format(who, out.name, seconds, ", ".join(
        "{} {:.1f}s".format(s["kind"], t) for s, t in zip(slides, times))))
    return {"slides": slides, "seconds": seconds, "voice": voice_model if clips else None,
            "story": out if seconds <= mv.STORY_MAX else None}


def write_script(out: Path, caption: str, model: Optional[str], slides: List[Dict]) -> None:
    """The caption and the voice-over script, next to the video (.txt)."""
    out.with_suffix(".txt").write_text("{}\n\n--- voice-over script ({}) ---\n{}\n".format(
        caption, model or "written by code", "\n\n".join(
            "[{}] {}{}".format(s["kind"], "<{}> ".format(s["screen"]) if s.get("screen") else "", s["say"])
            for s in slides if s["say"])), encoding="utf-8")
