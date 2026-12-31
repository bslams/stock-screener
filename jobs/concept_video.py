"""Tell the investing concept post (jobs/concept_post.py) as a short video (1080x1920 MP4, under 60 seconds)
and post it as a Facebook Reel and Story, and to TikTok.

Run by .github/workflows/concept_post.yml right after the post, from the pieces that post saved
(python -m jobs.concept_post --save-parts FILE). Without them (no post in this run: it was already up) no video.

The slides, each read aloud by Gemini text-to-speech (one request per slide; the free tier allows 10 a day per
model, then the next model):
  1. the concept's name, the headline and why it is timely this week;
  2. what it is;
  3. how it works (up to 3 points);
  4. this week's real numbers (up to 4 boxes), spoken as the post's worked example; for a concept with a
     comparison (jobs/concept_compare.py) the comparison instead (the formula, bars, the result, a note),
     right after slide 2;
  5. what it means for Thai investors;
  6. the closing line (follow the Page, not investment advice), then the logo card.
For a concept about rules (concepts.json "rules": the tax-saving funds): the title, one slide per fund with every
condition of its table, one for the limits of all of them together, the closing line; the table's own words.
The spoken texts are the post's own (each number checked against the data when the post was written), so the
video makes no AI text request. When the video would be longer than a Facebook Story allows (60 s), slides are
left out: what it means for Thai investors, then how it works.

A day's video goes up once: the Reel's description has its date line ("🎬 <series> | <date>"); TikTok leaves a
mark in Upstash Redis. Nothing is posted without a voice-over (the quota is used up), unless --allow-silent.

Usage:
    python -m jobs.concept_post --dry-run --save-parts parts.json
    python -m jobs.concept_video --parts parts.json --dry-run     # only make the video (out/video/)
    python -m jobs.concept_video --parts parts.json               # make it and post it
    python -m jobs.concept_video --parts parts.json --no-voice    # silent (no text-to-speech request)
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
from . import hashtags as ht
from . import concept_post as cp
from . import house_view_video as hvv
from . import quote_video as qv

WHO = "concept_video"
_ICON = "\U0001f3ac"                                                  # clapper board
_TH_HEAD = {"what": "นิยามและสาระสำคัญ", "how": "กลไกการทำงาน",       # "definition and essentials", "how it works"
            "data": "ข้อมูลตลาดล่าสุด", "for_us": "นัยต่อนักลงทุนไทย",     # "the latest market data", "for Thai investors"
            "compare": "เทียบกันด้วยตัวเลขล่าสุด",                         # "compared, with the latest numbers"
            "worked": "ตัวอย่างการคำนวณ"}                                  # "a worked example" (made-up numbers)
_TH_WHY = "ทำไมสัปดาห์นี้"                                             # "why this week"
_TH_FOLLOW = "กดติดตาม ลงทุนยังไง"                                     # "follow ลงทุนยังไง"
_TH_FOLLOW_SUB = "อธิบายกลไกการลงทุนทุกสัปดาห์ ด้วยตัวเลขจริง"     # "investing mechanisms explained every week, real numbers"
_TH_DISCLAIMER = "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"              # "for education, not investment advice"
_TH_SRC = "ข้อมูลตลาด Yahoo Finance"
# spoken at the end: "follow the Page: we explain investing mechanisms every week, with real numbers. This is
# not investment advice."
_TH_END_SAY = ("ติดตามเพจลงทุนยังไงไว้ อธิบายกลไกการลงทุนทุกสัปดาห์ ด้วยตัวเลขจริง "
               "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ")
# the same for a concept about rules: "the rules may change every year; check with the Revenue Department ..."
_TH_END_RULES = ("เกณฑ์อาจเปลี่ยนได้ทุกปี ตรวจสอบกับกรมสรรพากรก่อนใช้สิทธิ ติดตามเพจลงทุนยังไงไว้ "
                 "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ")
_DROP = ["for_us", "how"]   # left out in this order when the video is too long
MAX_LETTERS = 1150
_MAX_HOW, _MAX_DATA = 3, 4


def _spoken(s: str) -> str:
    """A line as it is read aloud: "%", "$", "bp" and the comparison's math signs in words."""
    s = re.sub(r"([+-]?\d[\d.,]*)\s*bp\b", r"\1 เบสิสพอยต์", s)
    for sign, word in (("÷", " หารด้วย "), ("×", " คูณ "), ("√", " รากที่สองของ "), ("±", " บวกลบ "),
                       ("≈", " ประมาณ "), ("^", " ยกกำลัง "), ("→", " เป็น ")):
        s = s.replace(sign, word)
    return hvv._spoken(s)


def source(parts: Dict) -> str:
    """Where the video's facts are from: the rules' own source, else the market data's."""
    r = parts.get("rules")
    return "{} ({})".format(r["source"], r["title"]) if r else _TH_SRC


def _box(line: str):
    """("ค่าเงินบาท (USD/THB)", "33.92", "รอบสัปดาห์ -0.1%, รอบ 1 ปี +5.7%") from a data line."""
    name, _, rest = line.partition(": ")
    value, _, note = rest.partition(" (")
    if note.startswith(cp._TH_WEEK) and note.endswith(")"):   # "5.05% (รอบสัปดาห์ +15 bp, รอบ 1 ปี +96 bp)"
        return name, value, note[:-1]
    value, _, note = rest.partition(", ")   # "เฉลี่ย 2.95%, ต่ำสุด 0.5% (ปี 2020), ..." / "P/E 24.04 เท่า, ..."
    return name, value, note


# ---------- the script ----------

def script(parts: Dict) -> List[Dict]:
    """The slides [{"kind", "say", ...}] from the post's pieces."""
    clean = lambda s: mv._plain(str(s or ""))  # noqa: E731
    c = parts["concept"]
    why = clean((parts.get("why") or [""])[0])
    slides = [{"kind": "title", "why": why,
               "say": " ".join(x for x in (clean(c["th"]), clean(parts["headline"]),
                                           "{} {}".format(_TH_WHY, why) if why else "") if x)}]
    if parts.get("rules"):   # the conditions are the point: every one of them, none left out for time
        slides += [{"kind": "rules", "section": s, "say": clean(s["say"])}
                   for s in cp.rule_sections(parts["rules"])]
        slides[0]["say"] = "{} {}".format(clean(c["th"]), clean(parts["headline"]))   # the reason only on screen
        for s in slides:
            s["say"] = _spoken(s["say"])
        return slides + [{"kind": "end", "say": _TH_END_RULES}]
    if parts.get("what"):
        slides.append({"kind": "what", "say": clean(parts["what"])})
    how = [clean(x) for x in parts.get("how") or [] if clean(x)][:_MAX_HOW]
    if how:
        slides.append({"kind": "how", "points": how, "say": " ".join(how)})
    boxes = [_box(clean(x)) for x in parts.get("data") or [] if clean(x)][:_MAX_DATA]
    if boxes or parts.get("example"):
        say = clean(parts.get("example")) or " ".join("{} {}".format(a, b) for a, b, _ in boxes)
        slides.append({"kind": "data", "boxes": boxes, "say": say, "show": clean(parts.get("example"))})
    if parts.get("for_us"):
        slides.append({"kind": "for_us", "say": clean(parts["for_us"])})
    cmp = parts.get("compare")
    if cmp:   # the comparison is the point: right after the definition, on its own layout
        data = [s for s in slides if s["kind"] == "data"]
        if data:
            data[0]["compare"] = cmp
            if not clean(parts.get("example")):   # no example from the AI: read out the result box
                data[0]["say"] = " ".join(clean(x) for x in (cmp.get("show") or {}).get("result") or [] if x)
            slides.remove(data[0])
            slides.insert(next((i + 1 for i, s in enumerate(slides) if s["kind"] == "what"), 1), data[0])
    for s in slides:
        if s["kind"] in ("what", "for_us"):
            s.setdefault("show", s["say"])   # the screen shows the post's wording, the voice reads "%" in words
        s["say"] = _spoken(s["say"])
    return slides + [{"kind": "end", "say": _TH_END_SAY}]


# ---------- the slides ----------

_CSS = """
.nm{margin-top:40px;border-left:8px solid #ffd43b;padding-left:24px}
.nm b{display:block;font-size:46px;color:#ffd43b;line-height:1.3}
.nm span{display:block;font-size:30px;color:#c6d3f5;margin-top:8px}
.hl{font-size:VAR_HL;font-weight:700;line-height:1.3;margin-top:40px;text-wrap:balance}
.why{margin-top:36px;background:rgba(255,212,59,.12);border:2px solid rgba(255,212,59,.5);border-radius:24px;
  padding:22px 28px;font-size:32px;line-height:1.4}
.why i{font-style:normal;color:#ffd43b;font-weight:700;display:block;margin-bottom:6px}
.txt{margin-top:44px;background:rgba(255,255,255,.07);border-left:8px solid #ffd43b;border-radius:18px;
  padding:30px 34px;font-size:VAR_TXT;line-height:1.45}
.pt{margin-top:28px;background:rgba(255,255,255,.07);border-radius:22px;padding:24px 30px;
  font-size:VAR_PT;line-height:1.42;display:flex;gap:18px}
.pt i{font-style:normal;color:#ffd43b;font-weight:700}
.bx{margin-top:22px;background:rgba(255,255,255,.07);border-radius:22px;padding:22px 30px}
.bx span{display:block;font-size:30px;color:#c6d3f5;line-height:1.35}
.bx b{display:block;font-size:52px;color:#ffd43b;line-height:1.2;margin-top:4px}
.bx small{display:block;font-size:27px;color:#9fb4e6;margin-top:4px}
.ex{margin-top:26px;font-size:VAR_EX;line-height:1.45;color:#e8eeff}
.rw .pill{display:inline-block}
.rn{margin-top:14px;font-size:74px;font-weight:700;color:#ffd43b;line-height:1.15}
.rf{font-size:36px;color:#c6d3f5;line-height:1.35}
.rs{margin-top:16px;align-self:flex-start;display:inline-block;background:rgba(255,212,59,.14);
  border:2px solid rgba(255,212,59,.55);border-radius:18px;padding:8px 22px;font-size:31px;font-weight:600}
.rr{margin-top:16px;background:rgba(255,255,255,.07);border-left:8px solid #ffd43b;border-radius:16px;
  padding:14px 26px}
.rr span{display:block;font-size:28px;color:#ffd43b;font-weight:600;line-height:1.35}
.rr b{display:block;font-size:34px;font-weight:600;line-height:1.38}
.tight .rn{margin-top:14px;font-size:64px}
.tight .rr{margin-top:11px;padding:10px 24px}
.tight .rr span{font-size:25px}
.tight .rr b{font-size:31px;line-height:1.34}
.end{font-size:56px;font-weight:700;line-height:1.3}
.fx{margin-top:34px;background:rgba(255,255,255,.07);border-radius:22px;padding:22px 30px;font-size:32px;
  color:#c6d3f5;line-height:1.4}
.fx b{display:block;font-size:54px;color:#fff;margin-top:6px}
.cb{margin-top:26px}
.cb span{display:block;font-size:32px;color:#c6d3f5;line-height:1.35}
.cb .row{display:flex;align-items:center;gap:22px;margin-top:10px}
.cb .bar{height:78px;border-radius:14px;background:#5b6f9e}
.cb .bar.on{background:#ffd43b}
.cb .bar.neg{background:#ff6b6b}
.cb b{font-size:60px;font-weight:700;white-space:nowrap}
.gap{margin-top:40px;border:3px solid #ffd43b;border-radius:24px;padding:22px 30px}
.gap i{font-style:normal;display:block;font-size:30px;color:#c6d3f5}
.gap b{display:block;font-size:64px;color:#ffd43b;line-height:1.2}
.gap span{display:block;font-size:36px;font-weight:600;line-height:1.35;margin-top:4px}
.even{margin-top:30px;font-size:32px;color:#c6d3f5;line-height:1.4}
.even b{color:#fff}
"""


def _compare_html(cmp: Dict) -> str:
    """The comparison (jobs/concept_compare.py "show"): the formula, the values as bars on one scale (negative
    ones red, the one that matters yellow), the result box and a note."""
    e, sh = html.escape, cmp.get("show") or {}
    out = ""
    if sh.get("formula"):
        label, big = sh["formula"]
        size = qv._size(len(big), [(20, "54px"), (30, "44px"), (40, "38px")], "32px")
        out += '<div class="fx">{}<b style="font-size:{}">{}</b></div>'.format(e(label), size, e(big))
    bars = sh.get("bars") or []
    top = max((abs(b["num"]) for b in bars), default=0) or 1
    for b in bars:
        cls = "neg" if b["num"] < 0 else ("on" if b.get("on") else "")
        out += ('<div class="cb"><span>{}</span><div class="row"><div class="bar {}" style="width:{:.0f}%"></div>'
                '<b style="font-size:{}">{}</b></div></div>').format(
            e(b["name"]), cls, max(3, 100 * abs(b["num"]) / top * 0.55),
            qv._size(len(b["value"]), [(8, "60px"), (11, "50px")], "42px"), e(b["value"]))
    if sh.get("result"):
        label, big, sub = (list(sh["result"]) + ["", "", ""])[:3]
        size = qv._size(len(big), [(14, "64px"), (22, "52px")], "44px")
        out += '<div class="gap"><i>{}</i><b style="font-size:{}">{}</b>{}</div>'.format(
            e(label), size, e(big), "<span>{}</span>".format(e(sub)) if sub else "")
    if sh.get("note"):
        out += '<div class="even">{}</div>'.format(e(sh["note"]))
    return out


def _page(slide: Dict, parts: Dict, i: int, n: int) -> str:
    e = html.escape
    say = qv._letters(slide.get("show") or slide["say"])
    css = mv._css() + _CSS.replace(
        "VAR_HL", qv._size(qv._letters(parts["headline"]), [(50, "70px"), (80, "62px")], "54px")).replace(
        "VAR_TXT", qv._size(say, [(150, "50px"), (230, "45px"), (320, "41px"), (420, "37px")], "34px")).replace(
        "VAR_PT", qv._size(say, [(180, "40px"), (280, "36px")], "32px")).replace(
        "VAR_EX", qv._size(say, [(160, "36px"), (260, "32px")], "29px"))
    logo = '<img src="{}">'.format(mv._LOGO.as_uri()) if mv._LOGO.exists() else ""
    if slide["kind"] == "outro":
        return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
                '<div class="outro">{}<div class="t">{}</div><div class="s">{}</div></div>'
                '</body></html>').format(css, logo, _TH_FOLLOW, _TH_FOLLOW_SUB)
    c = parts["concept"]
    if slide["kind"] == "title":
        body = ('<div class="pill">{}</div><div class="date">{}</div><div class="nm"><b>{}</b><span>{}</span></div>'
                '<div class="hl">{}</div>{}').format(
            e(config.CONCEPT_SERIES), e(ai.th_date(date.fromisoformat(parts["day"]))), e(c["th"]), e(c["en"]),
            e(parts["headline"]),
            '<div class="why"><i>{}</i>{}</div>'.format(_TH_WHY, e(slide["why"])) if slide.get("why") else "")
    elif slide["kind"] == "how":
        body = '<div class="pill">{}</div>{}'.format(_TH_HEAD["how"], "".join(
            '<div class="pt"><i>{}</i><span>{}</span></div>'.format(k, e(p)) for k, p in enumerate(slide["points"], 1)))
    elif slide["kind"] == "data" and slide.get("compare"):
        body = '<div class="pill">{}</div>{}'.format(
            _TH_HEAD["compare"] if slide["compare"].get("live", True) else _TH_HEAD["worked"],
            _compare_html(slide["compare"]))
    elif slide["kind"] == "data":
        boxes ="".join('<div class="bx"><span>{}</span><b>{}</b>{}</div>'.format(
            e(a), e(b), "<small>{}</small>".format(e(x)) if x else "") for a, b, x in slide["boxes"])
        body = '<div class="pill">{}</div>{}{}'.format(
            _TH_HEAD["data"], boxes, '<div class="ex">{}</div>'.format(e(slide["show"])) if slide.get("show") else "")
    elif slide["kind"] == "rules":
        s = slide["section"]
        body = ('<div class="{}"><div class="pill">{}</div><div class="rn">{}</div><div class="rf">{}</div>'
                '{}{}</div>').format(
            "rw tight" if len(s["rows"]) > 6 else "rw", e(parts["rules"]["title"]), e(s["name"]), e(s["full"]),
            '<div class="rs">{}</div>'.format(e(s["status"])) if s.get("status") else "",
            "".join('<div class="rr"><span>{}</span><b>{}</b></div>'.format(e(a), e(b)) for a, b in s["rows"]))
    elif slide["kind"] == "end":
        body = '<div class="end">{}</div><div class="small">{}<br>{}</div>'.format(
            e(_TH_FOLLOW_SUB), e(_TH_DISCLAIMER), e("{}: {}".format(ai._TH_SOURCES, source(parts))))
    else:   # what / for_us: the post's own wording
        body = '<div class="pill">{}</div><div class="txt">{}</div>'.format(
            _TH_HEAD[slide["kind"]], e(slide.get("show") or slide["say"]))
    bars = "".join('<i class="on"></i>' if j <= i else "<i></i>" for j in range(n))
    return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
            '<div class="top">{}</div><div class="brand">{}{}</div><div class="wrap mid">{}</div>'
            '</body></html>').format(css, bars, logo, mv._TH_BRAND, body)


# ---------- the video ----------

def _drop(slides: List[Dict], clips: Optional[List[np.ndarray]]) -> bool:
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
    return "{} {} | {}".format(_ICON, config.CONCEPT_SERIES, ai.th_date(date.fromisoformat(parts["day"])))


def caption(parts: Dict, line: str) -> str:
    """The Reel / TikTok description (max 2,200 characters, TikTok's limit)."""
    c = parts["concept"]
    tags = ht.pick(config.CONCEPT_TAGS, parts.get("hashtags"), parts.get("hashtags_en"))
    lines = [parts["headline"], line, "", "\U0001f4da {} ({})".format(c["th"], c["en"])]
    lines += ["• " + x for x in (parts.get("card") or [])[:4]]
    lines += ["", "⚠️ " + _TH_DISCLAIMER, " ".join(tags[:9])]
    return "\n".join(lines)[:2200]


def make(parts: Dict, out: Path, with_voice: bool = True, keep_slides: bool = False) -> Dict:
    """Write the MP4 and its caption and script (.txt next to it)."""
    slides = script(parts)
    while sum(qv._letters(s["say"]) for s in slides) > MAX_LETTERS and _drop(slides, None):
        pass
    speed = float(config.CONCEPT_VIDEO_SPEED or mv.TTS_SPEED)
    old_speed, mv.TTS_SPEED = mv.TTS_SPEED, speed
    try:
        clips, voice_model = qv.voice([s["say"] for s in slides]) if with_voice else (None, None)
        if clips:
            while qv._seconds(clips, speed) > mv.STORY_MAX and _drop(slides, clips):
                pass
            print("[{}] voice {:.1f}s at x{} ({}, {})".format(
                WHO, sum(len(x) for x in clips) / mv._RATE / speed, speed, voice_model, mv.TTS_VOICE))
            clips = clips + [np.zeros(int(mv._RATE * mv._OUTRO * speed), dtype="<i2")]
        else:
            while (sum(qv._read_time(s) for s in slides) + mv._OUTRO + mv._TAIL > mv.STORY_MAX
                   and _drop(slides, None)):
                pass
        slides = slides + [{"kind": "outro", "say": ""}]
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="concept_video_") as tmp:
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
            n = len(slides) - 1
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
        if not (parts["headline"] and parts["concept"]["th"] and parts["concept"]["en"]):
            raise ValueError("no headline / concept")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("[{}] no concept post's pieces in {} ({}); no video".format(WHO, path, type(exc).__name__))
        return None
    return parts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--parts", metavar="FILE", required=True, help="the pieces concept_post --save-parts wrote")
    ap.add_argument("--out", default="out/video/concept.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true", help="post even where it is already up")
    ap.add_argument("--only", choices=vp.DESTINATIONS, help="post to just one of them")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    parts = load_parts(Path(args.parts))
    if not parts:
        return 0
    line = date_line(parts)
    want = [args.only] if args.only else list(vp.DESTINATIONS)
    print("[{}] \"{}\" ({}): {}".format(WHO, line, " + ".join(want), parts["concept"]["id"]))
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
