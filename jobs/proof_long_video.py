"""Proof by numbers, the long version: the week's "proof by numbers" study (jobs/proof_post.py,
posted on Sunday 08:30) told as a 4-8 minute video in Thai (1920x1080), posted to YouTube's
main Videos tab (not Shorts) and as a normal video of the Facebook Page, then a Threads post
with its link and the thumbnail, and a vertical teaser (Short, Reel, TikTok: the opening, then "watch the
full clip"). PROOF_LONG_DESTINATIONS picks them (youtube,facebook by default; add threads / short /
reel / tiktok for the Threads post and the teaser).

Run by .github/workflows/proof_post.yml on Sunday 08:30 Thai time, after the proof post and its
short video (output "long" runs it alone). The study is the one
of the latest Sunday (that day itself when run on a Sunday): the week's pick (proof_post.pick),
computed again from the same Yahoo Finance / FRED data (sessions before that Sunday), so its
numbers are the post's. Each study goes up once: a mark in Upstash Redis (POSTED_KEY + the
Sunday) with each destination it reached; a rerun posts only where it isn't up yet.

The chapters (all numbers come from the study, never from the AI):
  - the belief and the study's most striking finding (the first seconds: no greeting);
  - where the belief comes from;
  - how it was tested (the study's method);
  - the results, scene by scene, each over the result lines it names (highlighted), the
    post's card (jobs/post_card.study_card) and its chart drawn wide;
  - the real cases of the study, one scene each;
  - a closer look: 3-4 insights that read two or more results together;
  - the limits of the test;
  - the short answer, what a long-term investor can take from it, and a question.
One Gemini request writes the narration; a phrase with a number that isn't in the study, or
an advice word, is left out. The voice is edge-tts (no Gemini TTS quota), with the music of
jobs/assets/music/; frames, subtitles and the encoding are jobs/story_video.py's, the chapter
cards and the end card jobs/weekly_video.py's.

Usage:
    python -m jobs.proof_long_video --dry-run                  # make the video, don't upload
    python -m jobs.proof_long_video --dry-run --study vix      # another study
    python -m jobs.proof_long_video --dry-run --max-scenes 5   # quick test: a short cut of it
    python -m jobs.proof_long_video --only youtube --force     # given destinations, even if up
    python -m jobs.proof_long_video --dry-run --teaser         # with the vertical teaser
"""
import argparse
import html
import re
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests

from . import ai_news as ai, config, fb_post as fbp, market_video as mv, redis_store
from . import proof_post as pp, proof_video as pv, story_video as sv, video_post as vp
from . import weekly_video as wv, youtube_post as yt

WHO = "proof_long_video"
POSTED_KEY = "stock-screener:proof-long-posted:"   # + the study's Sunday (YYYY-MM-DD)
DESTS = ["youtube", "facebook", "threads", "short", "reel", "tiktok", "instagram"]
TEASER_DESTS = wv.TEASER_DESTS
_TIKTOK_PREFIX = "proof-long:"   # + the day: TikTok's repeat mark
W, H = sv.W, sv.H
_ICON = "\U0001f3ac"                                 # clapper: the date line of the video's texts
_EDUCATION = "27"                                    # YouTube category: Education

# (key, chapter heading)
SECTIONS = [
    ("open", "คำถามของสัปดาห์"),                         # "this week's question"
    ("belief", "ที่มาของความเชื่อ"),                      # "where the belief comes from"
    ("method", "วิธีทดสอบ"),                             # "how it was tested"
    ("results", "ผลการทดสอบ"),                           # "results"
    ("cases", "กรณีจริงในอดีต"),                          # "real cases"
    ("insights", "วิเคราะห์เชิงลึก"),                      # "a closer look"
    ("limits", "ข้อจำกัดของการทดสอบ"),                    # "limits of the test"
    ("close", "สรุปและข้อคิด"),                           # "summary and takeaway"
]
_HEAD = dict(SECTIONS)
_CHAPTER = {k: i for i, (k, _) in enumerate(SECTIONS)}
_TH_PILL = pv._TH_PILL                                         # "proof by numbers"
_TH_BELIEF = "ความเชื่อ"                                       # "the belief"
_TH_TESTED = "ทดสอบด้วยข้อมูลจริง"                              # "tested with real data"
_TH_CASE_N = "กรณีที่ {} จาก {}"                               # "case {} of {}"
_TH_INSIGHT_N = "ข้อสังเกตที่ {} จาก {}"                        # "point {} of {}"
_TH_ANSWER = "คำตอบสั้น ๆ"                                     # "the short answer"
_TH_ASK = "ชวนคุย"                                             # "let's talk"
_TH_FOLLOW_SUB = "พิสูจน์ความเชื่อเรื่องตลาดหุ้นด้วยข้อมูลจริง ทุกสัปดาห์"
_TH_END_SAY = ("ทั้งหมดนี้คือการพิสูจน์ความเชื่อด้วยตัวเลขของสัปดาห์นี้ ผลในอดีตไม่ได้รับประกันผลในอนาคต "
               "ถ้าชอบคลิปแบบนี้ กดติดตามช่องลงทุนยังไงไว้ได้เลยครับ แล้วพบกันใหม่สัปดาห์หน้าครับ")
_TH_TEASER_SAY = ("ผลการทดสอบทั้งหมด กรณีจริง และข้อจำกัดของการทดสอบ ดูคลิปเต็มได้ที่ช่องลงทุนยังไงครับ")   # "all results, real cases, limits: the full clip on ลงทุนยังไง"
_TH_INSIDE = "ความเชื่อ · วิธีทดสอบ · ผลการทดสอบ · กรณีจริง · ข้อจำกัด"   # what is in the video
_TH_WATCH_FULL = wv._TH_WATCH_FULL                              # "watch the full clip, {} minutes"
_TH_CONTENTS = wv._TH_CONTENTS
_TH_SOURCES = wv._TH_SOURCES
_TH_DISCLAIMER = wv._TH_DISCLAIMER


def _log(msg: str) -> None:
    print("[{}] {}".format(WHO, msg), flush=True)


# ---------- the facts ----------

def facts_text(st: Dict) -> str:
    """The study as the AI reads it (every number it may say is here)."""
    out = ["STUDY: {} ({})".format(st["question"], st["question_en"]), "", "METHOD:"]
    out += ["- " + x for x in st["method"]]
    out += ["", "RESULTS (numbered):"] + ["{}. {}".format(i, x) for i, x in enumerate(st["results"], 1)]
    cases = st.get("example") or []
    if cases:
        out += ["", "REAL CASES (numbered):"] + ["{}. {}: {}".format(i, t, " · ".join(d))
                                                for i, (t, d) in enumerate(cases, 1)]
    out += ["", "SHORT ANSWER: " + st["answer"], "", "LIMITS:"] + ["- " + x for x in st["limits"]]
    out += ["", "SOURCE: " + st["source"]]
    return "\n".join(out)


def key_stats(st: Dict) -> List[Tuple[str, str]]:
    """The study's headline numbers with their labels (from the post's card): its 2 answer
    boxes, or its big number and tiles; [] when it has none."""
    c = st.get("card") or {}
    if c.get("qa"):
        return [(a, q) for q, a, _ in c["qa"] if a]
    out = [(c["big"], c.get("big_label", ""))] if c.get("big") else []
    return out + [(v, k) for k, v in c.get("tiles") or [] if v]


def key_stat(st: Dict) -> Tuple[str, str]:
    """The study's headline number and its label, or ("", "")."""
    return (key_stats(st) or [("", "")])[0]


def _nb(text: str) -> str:
    """Index names kept on one line ("S&P 500" never breaks after "S&P")."""
    return re.sub(r"\b(S&P|Nikkei|Russell|Dow|SET) (\d+)", "\\1\u00a0\\2", text)


PROMPT = """You are the writer of "ลงทุนยังไง" (How To Invest), a Thai YouTube channel. Write the
narration of a long video that tests one common market belief with real history, about
{letters:,} letters of Thai in all (5-7 minutes spoken). The study below was computed by code
from market data and is correct; it is everything you may say. Every number must come from it,
written the same way (same rounding, same sign); the years shown may be used too.

{facts}

Return JSON:
{{"title": "YouTube title, max 90 characters, Thai: the belief as a question and a hint of the answer; no clickbait, no emoji",
  "thumb": "3-6 Thai words for the thumbnail: the belief or the finding",
  "summary": "2-3 Thai sentences for the description",
  "open": ["the belief, then the study's most surprising finding with its number", "what this video tests and how, in one sentence"],
  "belief": ["where this belief comes from and why investors hear it so often"],
  "method": ["how it was tested, in plain words: the data, the years, what was measured"],
  "results": [{{"rows": [1, 2], "say": "..."}}, ...],
  "cases": [{{"id": 1, "say": "..."}}, ...],
  "insights": [{{"title": "max 8 words", "rows": [2, 5], "say": "..."}}, ...],
  "limits": ["..."],
  "close": ["the short answer, then what a disciplined long-term investor can take from it, then one open question for the comments"],
  "question": "that question alone",
  "tags": ["5-8 Thai or English YouTube tags about this study's subject"]}}

Rules:
- Each "say", and each string of open / belief / method / limits / close, is one scene read
  aloud: 150-450 letters of natural spoken Thai, with linking words between scenes so the whole
  video flows like one story.
- belief: general knowledge only: no numbers, no dates, no names of people, books or studies.
- results: 2-4 scenes that walk through RESULTS in a sensible order; "rows" = the numbers of
  the result lines that scene talks about (the screen highlights them), and the scene says
  their numbers.
- cases: one scene per REAL CASE ("id" = its number): what happened then, with its numbers.
- insights: 3-4, each about something different, each connecting at least two results ("rows")
  and explaining what they mean TOGETHER (average vs median, how many cases the result rests
  on, how it changed over time, the risk side), not restating them. An insight may give one
  explanation of why: a well-known one from finance (volatility clustering, earnings recovery,
  mean reversion, survivorship), introduced as "คำอธิบายหนึ่งคือ ..." right before it, at most
  once per insight; never start an insight with that phrase. No made-up psychology (panic, fear).
- limits: one scene: the LIMITS in plain words.
- Averages: the first time the narration mentions an average or a median, and again when an
  insight builds on one, it says what is averaged and over how many years or cases, as the study
  has it (e.g. "ค่าเฉลี่ยของเดือน... จาก ... ปี"), so nobody takes one month's average for a full
  year's return.
- Numbers as digits ("63.2 เปอร์เซ็นต์", "ปี 1987"); "%" spoken as "เปอร์เซ็นต์". Past results in the
  past tense ("ในอดีต"). No forecast, no buy / sell / hold, no advice, no market timing, no
  "should". Keep index names in English (S&P 500, VIX, Nikkei 225).
- The first scene of "open" starts straight with the belief and the finding (the first seconds
  of the video): no greeting, no "สวัสดี", no "ยินดีต้อนรับ", no channel name. No greetings in later
  scenes either. No emoji, no markdown.
- Thai style: plain standard Thai, short sentences, one idea each, no slang, no filler; check
  the spelling of every word."""


def write_script(st: Dict, letters: int) -> Optional[Dict]:
    raw, model = sv._gemini(PROMPT.format(letters=letters, facts=facts_text(st)))
    if not isinstance(raw, dict):
        return None
    raw["model"] = model
    return raw


def _list(v) -> List:
    return [v] if isinstance(v, (str, dict)) else (v if isinstance(v, list) else [])


def _rows(v, n: int) -> List[int]:
    """The valid result line numbers (1-based) of the AI's "rows"."""
    out = []
    for x in _list(v) if not isinstance(v, int) else [v]:
        try:
            i = int(x)
        except (TypeError, ValueError):
            continue
        if 1 <= i <= n and i not in out:
            out.append(i)
    return out


def _no_advice(say: str) -> str:
    """The narration without the phrases (space-separated) that have an advice word."""
    keep = []
    for phrase in say.split(" "):
        if pv._ADVICE.search(phrase):
            _log("left out (advice): {}".format(phrase[:80]))
        else:
            keep.append(phrase)
    return " ".join(keep).strip()


# ---------- the slides ----------

_CSS = (
    "body{" + sv._GRADIENT + "}"
    ".w{position:absolute;left:120px;right:120px;top:130px;bottom:270px;display:flex;flex-direction:column}"
    ".w.tall{top:110px;bottom:250px}.w.mid{justify-content:center}.w.mid .stat{margin-top:56px}"
    ".pill{align-self:flex-start;font-size:32px;font-weight:600;color:#081633;background:#ffd43b;border-radius:40px;padding:6px 28px}"
    ".q{font-size:VAR_Q;font-weight:700;line-height:1.22;margin-top:34px;text-wrap:balance}"
    ".s{font-size:34px;color:#c6d3f5;margin-top:14px}"
    ".stat{margin-top:auto;align-self:flex-start;display:flex;align-items:center;gap:34px;background:rgba(255,255,255,.07);"
    "border:1px solid rgba(255,255,255,.12);border-radius:28px;padding:22px 40px}"
    ".stat b{font-size:110px;font-weight:700;color:#ffd43b;line-height:1;white-space:nowrap}"
    ".stat span{font-size:38px;color:#c6d3f5;max-width:900px;line-height:1.3}"
    ".t{font-size:60px;font-weight:700;line-height:1.2}"
    ".list{display:flex;flex-direction:column;justify-content:center;flex:1;min-height:0;gap:VAR_GAP;margin-top:18px}"
    ".li{font-size:VAR_FS;line-height:1.38;padding:12px 26px;border-left:8px solid rgba(255,255,255,.2);"
    "background:rgba(255,255,255,.04);border-radius:14px}"
    ".li.on{border-left-color:#ffd43b;background:rgba(255,212,59,.13);font-weight:600}"
    ".li.off{opacity:.45}"
    ".res{display:flex;gap:54px;flex:1;min-height:0}"
    ".res img{height:100%;width:auto;border-radius:22px;box-shadow:0 18px 60px rgba(0,0,0,.45)}"
    ".res .list{margin-top:0}"
    ".hl{font-size:72px;font-weight:700;line-height:1.24;margin-top:36px;text-wrap:balance}"
    ".det{margin-top:34px;display:flex;flex-direction:column;gap:16px}"
    ".det div{font-size:38px;line-height:1.4;color:#dbe5ff}"
    ".det div::before{content:'• ';color:#ffd43b}"
    ".ans{margin-top:30px;background:rgba(52,211,153,.12);border:2px solid rgba(52,211,153,.5);border-radius:28px;padding:28px 36px}"
    ".ans .k{font-size:30px;font-weight:600;color:#34d399}.ans .a{font-size:44px;font-weight:600;line-height:1.36;margin-top:6px}"
    ".ask{margin-top:34px;background:rgba(255,212,59,.12);border:2px solid rgba(255,212,59,.5);border-radius:28px;padding:26px 36px}"
    ".ask .k{font-size:30px;font-weight:600;color:#ffd43b}.ask .a{font-size:44px;font-weight:600;line-height:1.34;margin-top:6px}"
    ".chart{position:relative;flex:1;margin-top:24px;display:grid;grid-template-columns:repeat(VAR_N,1fr);gap:14px}"
    ".zl{position:absolute;left:0;right:0;height:3px;background:rgba(255,255,255,.35)}"
    ".cl{position:relative}"
    ".cl i{position:absolute;left:14%;right:14%;border-radius:10px}"
    ".cl i.up{background:linear-gradient(180deg,#34d399,#059669)}"
    ".cl i.down{background:linear-gradient(0deg,#fb7185,#e11d48)}"
    ".cl i.hot{background:linear-gradient(180deg,#ffd43b,#f59e0b)}"
    ".cl em{position:absolute;left:-12px;right:-12px;text-align:center;font-style:normal;font-size:VAR_VF;font-weight:700;white-space:nowrap}"
    ".cl span{position:absolute;bottom:0;left:-8px;right:-8px;text-align:center;font-size:VAR_LF;color:#c6d3f5;line-height:1.2}"
)


def _page(body: str, tall: bool = False, q: str = "80px", fs: str = "36px", gap: str = "18px", n: int = 1,
          vf: str = "30px", lf: str = "28px", mid: bool = False, css: str = "") -> str:
    """A 1920x1080 slide in this video's look; `css`: more rules (jobs/concept_long_video.py's)."""
    css = (_CSS.replace("VAR_Q", q).replace("VAR_FS", fs).replace("VAR_GAP", gap).replace("VAR_N", str(n))
           .replace("VAR_VF", vf).replace("VAR_LF", lf)) + css
    return sv._page('<div class="w{}{}">{}</div>'.format(" tall" if tall else "", " mid" if mid else "", body), css)


def _q_size(text: str) -> str:
    n = sv._letters(text)
    return "64px" if n > 60 else "72px" if n > 40 else "84px"


def open_slide(st: Dict) -> str:
    e = html.escape
    value, label = key_stat(st)
    stat = '<div class="stat"><b>{}</b><span>{}</span></div>'.format(e(value), e(label)) if value else ""
    return _page('<div class="pill">{}</div><div class="q">{}</div>{}'.format(e(_TH_PILL), e(_nb(st["question"])), stat),
                 q=_q_size(st["question"]), mid=True)


def belief_slide(st: Dict) -> str:
    e = html.escape
    return _page('<div class="pill">{}</div><div class="q">{}</div><div class="s">{}: {}</div>'.format(
        e(_TH_BELIEF), e(_nb(st["question"])), e(_TH_TESTED), e((st["method"] or [""])[0])), q=_q_size(st["question"]), mid=True)


def _fs(lines: List[str], wide: bool) -> str:
    n = sum(sv._letters(x) for x in lines) + 30 * len(lines)
    size = 38 if n < 360 else 34 if n < 560 else 30 if n < 800 else 27
    return "{}px".format(size + (4 if wide else 0))


def _rows_look(lines: List[str], wide: bool, gap: str) -> Dict[str, str]:
    """_page's text size, gap (`gap` up to 6 lines) and row padding for a list; 8 lines or
    more get tighter rows, or they run over the heading."""
    if len(lines) > 7:
        return {"fs": "28px", "gap": "10px", "css": ".li{padding:8px 26px}"}
    return {"fs": _fs(lines, wide), "gap": gap if len(lines) <= 6 else "14px" if wide else "12px"}


def list_slide(heading: str, lines: List[str], on: Optional[List[int]] = None) -> str:
    """A heading and lines; `on` (1-based): the lines highlighted, the others dimmed."""
    e = html.escape
    items = "".join('<div class="li{}">{}</div>'.format(
        "" if not on else (" on" if i in on else " off"), e(x)) for i, x in enumerate(lines, 1))
    return _page('<div class="t">{}</div><div class="list">{}</div>'.format(e(heading), items),
                 **_rows_look(lines, True, "20px"))


# the slides at phone width (the teaser's, wv.tall_page): the chart's columns are narrower
_TALL_CSS = ".cl em{font-size:22px!important}.cl span{font-size:22px!important}"

# the result rows of results_slide with the card, for the teaser's zoom (x, y, w, h): the
# card (4:5) is as tall as .w.tall (1080 - 110 - 250 = 720), so 576 wide; the rows start
# 54 after it (120 + 576 + 54 = 750) and end at 1920 - 120; a little margin around them
_RES_ZOOM = (730, 100, 1090, 740)


def results_slide(st: Dict, on: List[int], card: Optional[Path]) -> str:
    """The result lines (`on` highlighted), with the post's card on the left when given."""
    if not card:
        return list_slide(_HEAD["results"], st["results"], on)
    e = html.escape
    items = "".join('<div class="li{}">{}</div>'.format(
        "" if not on else (" on" if i in on else " off"), e(x)) for i, x in enumerate(st["results"], 1))
    return _page('<div class="res"><img src="{}"><div class="list">{}</div></div>'.format(card.as_uri(), items),
                 tall=True, **_rows_look(st["results"], False, "18px"))


def chart_slide(st: Dict) -> Optional[str]:
    """The card's bars as a wide column chart (a zero line; gains up, falls down), or None
    when the card has no bars (its pairs show only on the card itself)."""
    c = st.get("card") or {}
    bars = [b for b in c.get("bars") or [] if isinstance(b.get("value"), (int, float))][:16]
    if len(bars) < 2:
        return None
    e = html.escape
    pos = max([b["value"] for b in bars if b["value"] > 0], default=0)
    neg = max([-b["value"] for b in bars if b["value"] < 0], default=0)
    span = (pos + neg) or 1
    total, top_txt, labels = 560, 46, 70
    room = total - top_txt - labels - (46 if neg else 0)
    zero = top_txt + room * pos / span
    cols = []
    for b in bars:
        v = float(b["value"])
        h = max(4.0, room * abs(v) / span)
        top = zero - h if v >= 0 else zero
        txt = top - 42 if v >= 0 else top + h + 6
        cls = "hot" if b.get("hot") else ("up" if v >= 0 else "down")
        cols.append('<div class="cl"><i class="{}" style="top:{:.0f}px;height:{:.0f}px"></i>'
                    '<em style="top:{:.0f}px">{}</em><span>{}</span></div>'.format(
                        cls, top, h, txt, e(str(b.get("text") or "")), e(str(b.get("label") or ""))))
    n = len(bars)
    return _page('<div class="t">{}</div><div class="chart" style="height:{}px;flex:none">'
                 '<div class="zl" style="top:{:.0f}px"></div>{}</div>'.format(
                     e(c.get("bars_title") or _HEAD["results"]), total, zero, "".join(cols)),
                 n=n, vf="30px" if n <= 10 else "24px", lf="28px" if n <= 10 else "22px")


def case_slide(k: int, n: int, title: str, details: List[str]) -> str:
    e = html.escape
    return _page('<div class="pill">{}</div><div class="hl">{}</div><div class="det">{}</div>'.format(
        e(_TH_CASE_N.format(k, n)), e(title), "".join("<div>{}</div>".format(e(d)) for d in details[:4])), mid=True)


def insight_slide(k: int, n: int, title: str, lines: List[str]) -> str:
    e = html.escape
    return _page('<div class="pill">{}</div><div class="hl">{}</div><div class="list" style="flex:none;margin-top:40px">{}</div>'.format(
        e(_TH_INSIGHT_N.format(k, n)), e(title), "".join('<div class="li on">{}</div>'.format(e(x)) for x in lines[:2])),
        fs="40px", mid=True)


def close_slide(st: Dict, question: str) -> str:
    e = html.escape
    ask = '<div class="ask"><div class="k">{}</div><div class="a">{}</div></div>'.format(e(_TH_ASK), e(question)) \
        if question else ""
    return _page('<div class="t">{}</div><div class="ans"><div class="k">{}</div><div class="a">{}</div></div>{}'.format(
        e(_nb(st["question"])), e(_TH_ANSWER), e(st["answer"]), ask), mid=True)


# ---------- the scenes ----------

def build_scenes(raw: Dict, st: Dict, card: Optional[Path]) -> List[Dict]:
    """The narration as scenes: a chapter card before each chapter after the first, each
    scene over its slide (numbers and advice words checked), the end card."""
    allowed = sv.allowed_numbers(facts_text(st))
    results, cases = st["results"], st.get("example") or []
    chart = chart_slide(st)
    question = sv._clean(raw.get("question"))
    if question and sv.bad_numbers(question, allowed):
        question = ""
    fixed = {"open": open_slide(st), "belief": belief_slide(st), "method": list_slide(_HEAD["method"], st["method"]),
             "limits": list_slide(_HEAD["limits"], st["limits"]), "close": close_slide(st, question)}
    scenes: List[Dict] = []

    def add(ci: int, heading: str, say, slide: str, zoom=None) -> None:
        say = _no_advice(sv.check_say(sv._clean(say), allowed))
        if sv._letters(say) >= 20:
            scenes.append({"type": "say", "chapter": ci, "heading": heading, "say": say, "slide": slide})
            if zoom:
                scenes[-1]["zoom"] = zoom     # the teaser shows only this part (wv.v_slide)

    for ci, (key, heading) in enumerate(SECTIONS):
        first = len(scenes)
        if key == "results":
            items = [x for x in _list(raw.get("results")) if isinstance(x, dict)][:4]
            for k, x in enumerate(items):
                on = _rows(x.get("rows"), len(results))
                zoom = None
                if k == 1 and chart:
                    slide = chart
                else:
                    slide = results_slide(st, on, card if k == 0 else None)
                    zoom = _RES_ZOOM if k == 0 and card else None
                add(ci, heading, x.get("say"), slide, zoom)
        elif key == "cases":
            seen, items = set(), []
            for x in _list(raw.get("cases")):
                try:
                    i = int(x.get("id")) if isinstance(x, dict) else 0
                except (TypeError, ValueError):
                    i = 0
                if 1 <= i <= len(cases) and i not in seen:
                    seen.add(i)
                    items.append((i, x.get("say")))
            for k, (i, say) in enumerate(items[:3], 1):
                title, details = cases[i - 1]
                add(ci, heading, say, case_slide(k, min(len(items), 3), title, details))
        elif key == "insights":
            items = [x for x in _list(raw.get("insights")) if isinstance(x, dict) and sv._clean(x.get("title"))][:4]
            for k, x in enumerate(items, 1):
                title = sv._clean(x.get("title"))
                if sv.bad_numbers(title, allowed):
                    title = heading
                lines = [results[i - 1] for i in _rows(x.get("rows"), len(results))]
                add(ci, heading, x.get("say"), insight_slide(k, len(items), title, lines))
        else:
            for say in _list(raw.get(key))[:3 if key == "open" else 2]:
                if isinstance(say, str):
                    add(ci, heading, say, fixed[key])
        if len(scenes) > first and ci > 0:
            scenes.insert(first, {"type": "card", "chapter": ci, "heading": heading, "say": ""})
    last = scenes[-1]["chapter"] if scenes else 0
    scenes.append({"type": "end", "chapter": last, "heading": scenes[-1]["heading"] if scenes else "",
                   "say": _TH_END_SAY})
    return scenes


# ---------- the texts ----------

def date_line(day: date) -> str:
    """"🎬 <PROOF_LONG_SERIES> | <the post's Sunday>": in the description and the Threads
    post, so the stats report sorts them into this series."""
    return "{} {} | {}".format(_ICON, config.PROOF_LONG_SERIES, ai.th_date(day))


def video_title(raw: Dict, st: Dict, allowed: set) -> str:
    t = sv._clean(raw.get("title"))
    if not t or len(t) > 100 or sv.bad_numbers(t, allowed):
        t = "{} | {}".format(st["question"], _TH_PILL)
    return t


def video_tags(raw: Dict) -> List[str]:
    out, size = [], 0
    for t in [sv._clean(x) for x in (raw.get("tags") or []) if isinstance(x, str)] \
            + str(config.PROOF_LONG_TAGS).split(","):
        t = t.strip().lstrip("#").replace("<", "").replace(">", "")
        if t and t.lower() not in (x.lower() for x in out) and size + len(t) + 1 <= 450:
            out.append(t)
            size += len(t) + 1
    return out


def description(raw: Dict, scenes: List[Dict], st: Dict, day: date, tags: List[str], question: str) -> str:
    lines = [sv._clean(raw.get("summary")), "", date_line(day), "", "❓ " + st["question"], "✅ " + st["answer"], "",
             _TH_CONTENTS]
    lines += ["{} {}".format(sv._stamp(t), h) for t, h in sv.chapters(scenes)]
    lines += [""] + (["\U0001f4ac " + question, ""] if question else [])
    lines += ["{}: {}".format(_TH_SOURCES, st["source"]), "⚠️ " + pp._TH_PAST, "⚠️ " + _TH_DISCLAIMER,
              sv.hashtags(tags)]
    return "\n".join(x for x in lines if x is not None)


_TAG_DROP = re.compile(r"[\s&+#.,:;!?'\"()/\\-]")   # what breaks a hashtag (Thai vowel marks stay)


def threads_text(got: Dict, day: date, link: str) -> str:
    """One Threads post pointing to the full video: title, summary, link, what is in it,
    the date line and hashtags (max 500 characters; the link and date line stay whole)."""
    watch = "▶️ {} {}".format(_TH_WATCH_FULL.format(max(1, round(got["seconds"] / 60))), link) if link else ""
    body = "\n\n".join(x for x in ("\U0001f3ac " + got["title"], got["summary"], watch,
                                   "\U0001f4d1 " + _TH_INSIDE, date_line(day)) if x)
    topic = ai.topic_tag(config.PROOF_THREADS_TOPIC)
    tags = [x for x in ("#" + _TAG_DROP.sub("", t) for t in got["tags"][:4]) if len(x) > 1]
    keep = "\n\n".join(x for x in (watch, date_line(day)) if x)
    if ai._tlen(body) > ai._THREADS_MAX - 40:
        body = ai._cut("\U0001f3ac " + got["title"] + "\n\n" + got["summary"],
                       ai._THREADS_MAX - 44 - ai._tlen(keep)) + "\n\n" + keep
    return ai.tag_line(body, ([topic] if topic else []) + tags)


# ---------- the thumbnail ----------

def _mini_bars(st: Dict) -> str:
    """The card's last bars (up to 10) as small columns for the thumbnail, or ""."""
    bars = [b for b in (st.get("card") or {}).get("bars") or [] if isinstance(b.get("value"), (int, float))][-10:]
    if len(bars) < 3:
        return ""
    pos = max([b["value"] for b in bars if b["value"] > 0], default=0)
    neg = max([-b["value"] for b in bars if b["value"] < 0], default=0)
    span = (pos + neg) or 1
    room, zero = 150.0, 150.0 * pos / span
    cols = []
    for b in bars:
        h = max(3.0, room * abs(b["value"]) / span)
        top = zero - h if b["value"] >= 0 else zero
        col = "#ffd43b" if b.get("hot") else ("#34d399" if b["value"] >= 0 else "#fb7185")
        cols.append('<i style="top:{:.0f}px;height:{:.0f}px;background:{}"></i>'.format(top, h, col))
    return '<div class="mb">{}</div>'.format("".join('<div class="c">{}</div>'.format(c) for c in cols))


def thumbnail_page(text: str, st: Dict) -> str:
    """1280x720: the series pill and the belief / finding big on the left; the headline number
    with its label on the right, then the card's bars, else its second number."""
    e = html.escape
    stats = key_stats(st)
    value = stats[0][0] if stats else ""
    n = sv._letters(text)
    size = 64 if n > 40 else 76 if n > 26 else 88
    bars = _mini_bars(st)
    shown = stats[:1] if bars else stats[:2]
    box = ('<div class="bx{}">{}{}</div>'.format(
        "" if bars else " fit", "".join('<div class="v">{}</div><div class="l">{}</div>'.format(e(v), e(k))
                                       for v, k in shown), bars) if value else "")
    return sv._page(
        '<div class="p">{}</div><div class="t" style="font-size:{}px">{}</div>{}<div class="br">{}</div>'.format(
            e(_TH_PILL), size, e(_nb(text)), box, e(sv._TH_BRAND)),
        "body{" + sv._GRADIENT + "}"
        ".p{position:absolute;left:48px;top:44px;font-size:38px;font-weight:700;color:#081633;background:#ffd43b;"
        "border-radius:14px;padding:0 20px}"
        ".t{position:absolute;left:48px;top:130px;width:" + ("680" if value else "1180") + "px;font-weight:700;"
        "line-height:1.16;color:#fff;text-shadow:0 6px 24px rgba(0,0,0,.6)}"
        ".bx{position:absolute;right:40px;top:44px;width:470px;bottom:80px;background:rgba(255,255,255,.06);"
        "border:1px solid rgba(255,255,255,.14);border-radius:28px;padding:26px 30px;display:flex;flex-direction:column}"
        ".bx.fit{bottom:auto}"
        ".bx .v{font-size:" + ("120px" if len(value) <= 6 else "96px") + ";font-weight:700;color:#ffd43b;line-height:1;white-space:nowrap}"
        ".bx .v~.v{margin-top:30px;color:#fff}"
        ".bx .l{font-size:30px;color:#c6d3f5;margin-top:12px;line-height:1.3}"
        ".mb{position:relative;margin-top:auto;height:150px;display:flex;gap:10px}"
        ".mb .c{position:relative;flex:1}.mb i{position:absolute;left:0;right:0;border-radius:6px}"
        ".br{position:absolute;left:48px;bottom:26px;font-size:26px;color:#9fb4e6}", w=1280, h=720)


def thumbnail(raw: Dict, st: Dict, allowed: set, png: Path, jpg: Path) -> None:
    text = sv._clean(raw.get("thumb"))
    if not text or sv.bad_numbers(text, allowed):
        text = st["question"]
    sv._shoot((thumbnail_page(text, st), png, 1280, 720, 1, False))
    subprocess.run([mv._ffmpeg(), "-y", "-v", "error", "-i", str(png), "-q:v", "3", str(jpg)], check=True)


# ---------- the job ----------

def make(day: date, st: Dict, out: Path, max_scenes: int = 0, teaser: bool = False) -> Optional[Dict]:
    """Write the video, its thumbnail (.jpg) and texts (.txt) next to `out`, and the vertical teaser
    (<out>_teaser.mp4) when `teaser`; {"title", "description", "summary", "tags", "thumb", "seconds",
    "teaser", "teaser_seconds"} or None when the script failed."""
    raw = write_script(st, config.PROOF_LONG_LETTERS)
    if not raw:
        _log("no script from Gemini; nothing made")
        return None
    allowed = sv.allowed_numbers(facts_text(st))
    card = pp.show_card(day, st)
    scenes = build_scenes(raw, st, Path(card) if card else None)
    if max_scenes:
        scenes = scenes[:max_scenes] + scenes[-1:]
    _log("script by {}: {} scenes, {:,} letters of narration".format(
        raw.get("model"), len(scenes), sum(sv._letters(s["say"]) for s in scenes)))
    thumb = out.with_suffix(".jpg")
    out.parent.mkdir(parents=True, exist_ok=True)
    short, short_len = None, 0.0
    with tempfile.TemporaryDirectory(prefix="proof_long_") as tmp:
        folder = Path(tmp)
        sv.voice(scenes, folder)
        if not max_scenes:     # a test cut is short on purpose
            wv.fit_length(scenes, config.PROOF_LONG_MIN_SECONDS, config.PROOF_LONG_MAX_SECONDS)
        seconds = wv.encode(scenes, folder, out, _TH_FOLLOW_SUB)
        if teaser:
            short = out.with_name(out.stem + "_teaser.mp4")
            short_len = wv.slide_teaser(scenes, folder, short, st["question"], _TH_TEASER_SAY,
                                        max(1, round(seconds / 60)), _TH_INSIDE, _CHAPTER["results"], _TALL_CSS)
        thumbnail(raw, st, allowed, folder / "thumb.png", thumb)
    question = sv._clean(raw.get("question"))
    if question and sv.bad_numbers(question, allowed):
        question = ""
    tags = video_tags(raw)
    got = {"title": video_title(raw, st, allowed), "summary": sv._clean(raw.get("summary")), "tags": tags,
           "description": description(raw, scenes, st, day, tags, question), "thumb": thumb, "seconds": seconds}
    got.update(teaser=short, teaser_seconds=short_len)
    clips = wv.clip_texts(got, date_line(day), "https://www.youtube.com/watch?v=...")
    out.with_suffix(".txt").write_text("{}\n\n{}\n\nTAGS: {}\n\n--- script ({}) ---\n{}\n\n--- Threads ---\n{}\n{}".format(
        got["title"], got["description"], ", ".join(tags), raw.get("model"), "\n\n".join(
            "[{} {} | {}] {}".format(sv._stamp(s["start"]), s["type"], s["heading"], s["say"]) for s in scenes),
        threads_text(got, day, "https://www.youtube.com/watch?v=..."),
        "\n--- teaser texts ---\n" + "\n\n".join("[{}]\n{}".format(k, v) for k, v in clips.items())
        if short else ""), encoding="utf-8")
    _log("video {} ({}), thumbnail {}, texts {}".format(out, sv._stamp(seconds), thumb.name,
                                                      out.with_suffix(".txt").name))
    if short:
        _log("teaser {} ({})".format(short, sv._stamp(short_len)))
    return got


def posted(day: str) -> Dict[str, Dict]:
    """Where this Sunday's video is up already: {destination: {"id", "url", "at"}}."""
    return (redis_store.get_json(POSTED_KEY + day) or {}).get("done") or {}


def _save(day: str, study: str, dest: str, vid: str, url: str) -> None:
    mark = redis_store.get_json(POSTED_KEY + day) or {}
    mark["study"] = study
    mark.setdefault("done", {})[dest] = {"id": vid, "url": url, "at": int(time.time())}
    redis_store.set_json(POSTED_KEY + day, mark, ex=120 * 86400)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="out/video/proof_long.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="make the video, don't upload it")
    ap.add_argument("--force", action="store_true", help="upload even where this study is already up")
    ap.add_argument("--only", help="comma-separated destinations: " + ",".join(DESTS))
    ap.add_argument("--privacy", choices=["public", "unlisted", "private"], help="YouTube privacy for this run")
    ap.add_argument("--max-scenes", type=int, default=0, help="a short test cut: the first N scenes + the end")
    ap.add_argument("--teaser", action="store_true", help="also the vertical teaser (short, reel, tiktok)")
    ap.add_argument("--study", choices=sorted(pp.STUDIES), help="this study instead of the week's pick")
    ap.add_argument("--date", help="the run's day (Thai date, YYYY-MM-DD); default: today. "
                                   "The video tells the study of the latest Sunday")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    today = date.fromisoformat(args.date) if args.date else datetime.now(wv.TH_TZ).date()
    day = pv.post_day(today)
    sunday = day.isoformat()
    want = [d.strip() for d in (args.only or config.PROOF_LONG_DESTINATIONS).split(",") if d.strip() in DESTS]
    if args.teaser:
        want += [d for d in TEASER_DESTS if d not in want]
    todo, up = [], {}
    if not args.dry_run:   # before the slow study and video
        try:
            up = posted(sunday)
        except (redis_store.RedisError, requests.RequestException) as exc:
            _log("can't read the marks ({}); nothing posted, so nothing is posted twice".format(exc))
            return 1
        for d in want:
            why = wv._ready(d)
            if d in up and not args.force:
                _log("{}: this study is up already ({}); --force to post again".format(d, up[d].get("url")))
            elif why:
                _log("{}: skipped ({})".format(d, why))
            else:
                todo.append(d)
        if not todo:
            _log("nothing to post")
            return 0
    clip = any(d in TEASER_DESTS for d in (want if args.dry_run else todo))

    mk = pp.Market(day)
    key, why = (args.study, "--study") if args.study else pp.pick(day, mk)
    _log("study of {}: {} ({})".format(sunday, key, why))
    st = pp.make_study(key, mk, fallback=not args.study)   # the same study as the post
    if st is None:
        _log("no study could be made; no video")
        return 1
    out = Path(args.out)
    try:
        got = make(day, st, out, args.max_scenes, teaser=clip)
    except RuntimeError as exc:
        _log(str(exc))
        return 1
    if not got:
        return 1
    if args.dry_run:
        _log("dry run; nothing posted. Title: {}".format(got["title"]))
        return 0

    privacy = args.privacy or config.PROOF_LONG_PRIVACY or None
    links = {d: (up.get(d) or {}).get("url") or "" for d in ("youtube", "facebook")}
    failed = []

    def post(dest: str, fn) -> None:
        try:
            vid, url = fn()
        except Exception as exc:  # noqa: BLE001 - network / API errors of one platform
            _log("{}: failed: {}: {}".format(dest, type(exc).__name__, exc))
            failed.append(dest)
            return
        if dest in links:
            links[dest] = url
        try:
            _save(sunday, st["key"], dest, vid, url)
        except (redis_store.RedisError, requests.RequestException) as exc:
            _log("{}: up, but its mark failed ({}); rerun with --only for the others".format(dest, exc))
        _log("{}: {}".format(dest, url))

    def youtube():
        vid = yt.upload_video(out, got["title"], got["description"], got["tags"], privacy=privacy,
                              category=_EDUCATION)
        yt.set_thumbnail(vid, got["thumb"])
        return vid, "https://www.youtube.com/watch?v=" + vid

    def facebook():
        url = vp.post_page_video(out, got["title"], got["description"], got["thumb"])
        return url.rstrip("/").rsplit("/", 1)[-1], url

    def threads():
        link = links["youtube"] or links["facebook"]
        if not link:
            raise RuntimeError("the full video isn't up anywhere yet; no link to point to")
        url = fbp._th_post([threads_text(got, day, link)], fbp._image_link(got["thumb"], {}))
        return url.rstrip("/").rsplit("/", 1)[-1], url

    clips = wv.teaser_posts(got, date_line(day), links, privacy, _TIKTOK_PREFIX + sunday, _EDUCATION)
    for dest, fn in [("youtube", youtube), ("facebook", facebook), ("threads", threads)] + list(clips.items()):
        if dest in todo:
            post(dest, fn)
    if failed:
        _log("failed: {}; a rerun posts only where it isn't up".format(", ".join(failed)))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
