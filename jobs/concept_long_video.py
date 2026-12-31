"""Investing concept, the long version: the week's concept post (jobs/concept_post.py, Thursday 11:45) told as
a 5-10 minute explainer video in Thai (1920x1080), posted to YouTube's main Videos tab (not Shorts) and as a
normal video of the Facebook Page, then a Threads post with its link and the thumbnail, and a vertical teaser
(Short, Reel, TikTok: the opening, then "watch the full clip"). CONCEPT_LONG_DESTINATIONS picks them (all by
default; leave out short / reel / tiktok for no teaser).

Run by .github/workflows/concept_post.yml after the post and its short video, from the pieces the post saved
(python -m jobs.concept_post --save-parts FILE: the concept, why it is timely, this week's numbers, the
comparison, the relations and the post's own full text). Without them (no post in this run: it was already up)
no video. Each post's day goes up once: a mark in Upstash Redis (POSTED_KEY + the day) with each destination it
reached; a rerun posts only where it isn't up yet.

The chapters:
  - this week's finding and why the concept is timely (the first seconds: no greeting);
  - what it is;
  - for a concept about rules (concepts.json "rules": the tax-saving funds): every condition of each fund, read
    out by the code from the table (the conditions being read highlighted), never written or left out by the AI;
    no market numbers;
  - how it works, step by step (the post's steps on screen, the one being explained highlighted);
  - a worked example with made-up round numbers ("ตัวอย่างสมมติ"), when it helps;
  - this week's real numbers (the post's data or comparison, the lines being read highlighted);
  - how the numbers relate (the post's relation lines), when there are any;
  - a common misreading: the myth and the fact side by side;
  - what it means for Thai investors; the points to watch; a wrap-up and a question.
One Gemini request writes the narration, building on the post (already checked) and going deeper. A phrase
with a number that isn't in the post's data, or an advice word, is left out; the worked example may use round
numbers of its own, but never next to a real index or asset name. The voice is edge-tts (no Gemini TTS
quota), with the music of jobs/assets/music/; slides as jobs/proof_long_video.py's, the chapter cards, end
card and encoding jobs/weekly_video.py's.

Usage:
    python -m jobs.concept_post --dry-run --save-parts parts.json
    python -m jobs.concept_long_video --parts parts.json --dry-run                 # make it, don't upload
    python -m jobs.concept_long_video --parts parts.json --dry-run --max-scenes 5  # quick test cut
    python -m jobs.concept_long_video --parts parts.json --only youtube --force
"""
import argparse
import html
import re
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests

from . import ai_news as ai, config, fb_post as fbp, market_video as mv, redis_store
from . import concept_post as cp, concept_video as cv, proof_long_video as pl, story_video as sv, video_post as vp
from . import weekly_video as wv, youtube_post as yt

WHO = "concept_long_video"
POSTED_KEY = "stock-screener:concept-long-posted:"   # + the post's day (YYYY-MM-DD)
DESTS = ["youtube", "facebook", "threads", "short", "reel", "tiktok", "instagram"]
TEASER_DESTS = wv.TEASER_DESTS
_TIKTOK_PREFIX = "concept-long:"   # + the day: TikTok's repeat mark
_ICON = "\U0001f3ac"                                  # clapper: the date line of the video's texts
_EDUCATION = "27"                                     # YouTube category: Education

# (key, chapter heading)
SECTIONS = [
    ("open", "แนวคิดประจำสัปดาห์"),                       # "the concept of the week"
    ("what", "นิยามและสาระสำคัญ"),                        # "definition and essentials"
    ("rules", "เงื่อนไขของแต่ละกองทุน"),                    # "each fund's conditions" (a rules concept only)
    ("how", "กลไกการทำงาน"),                              # "how it works"
    ("example", "ตัวอย่างให้เห็นภาพ"),                      # "an example to picture it"
    ("data", "ตัวเลขจริงสัปดาห์นี้"),                        # "this week's real numbers"
    ("relations", "ความสัมพันธ์ของตัวเลข"),                 # "how the numbers relate"
    ("misread", "ความเข้าใจผิดที่พบบ่อย"),                  # "a common misreading"
    ("for_us", "นัยต่อนักลงทุนไทย"),                        # "for Thai investors"
    ("watch", "ประเด็นที่ควรติดตาม"),                       # "points to watch"
    ("close", "สรุปส่งท้าย"),                              # "wrap-up"
]
_HEAD = dict(SECTIONS)
_TH_PILL = "ความรู้การลงทุน"                                # "investing knowledge"
_TH_WHY = "ทำไมสัปดาห์นี้"                                   # "why this week"
_TH_MADE_UP = "ตัวอย่างสมมติ (ตัวเลขสมมติ ไม่ใช่ข้อมูลจริง)"    # "a made-up example (not real data)"
_TH_MYTH, _TH_FACT = "ความเข้าใจผิด", "ความจริง"                # "the misreading", "the fact"
_TH_SUM = "สรุปสั้น ๆ"                                       # "in short"
_TH_ASK = "ชวนคุย"                                          # "let's talk"
_TH_FOLLOW_SUB = cv._TH_FOLLOW_SUB                          # "investing mechanisms explained every week"
_TH_TEASER_SAY = "กลไกเต็ม ๆ พร้อมตัวเลขจริงของสัปดาห์นี้ ดูคลิปเต็มได้ที่ช่องลงทุนยังไงครับ"   # "the whole mechanism with this week's numbers: the full clip on ลงทุนยังไง"
_TH_END_SAY = ("ทั้งหมดนี้คือคำอธิบายกลไกการลงทุนประจำสัปดาห์ ข้อมูลนี้เพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน "
               "ถ้าชอบคลิปแบบนี้ กดติดตามช่องลงทุนยังไงไว้ได้เลยครับ แล้วพบกันใหม่สัปดาห์หน้าครับ")
_TH_INSIDE = "นิยาม · กลไก · ตัวอย่าง · ตัวเลขจริง · นัยต่อนักลงทุนไทย"   # what is in the video
_TH_INSIDE_RULES = "วงเงินสูงสุด · การซื้อ · การถือครอง · ขายก่อนกำหนด · ตัวอย่าง"   # the same, for a rules concept
_RULES_AI_LETTERS = 3000   # a rules concept: the AI's part of the narration (the table is read out besides)
# a real market in the worked example: then its numbers must be real ones
_REAL_NAME = re.compile(r"S&P|SET|Nasdaq|Dow|Nikkei|Fed|ธปท|ดอลลาร์|บาท/ดอลลาร์|ทองคำ|บิตคอยน์|Bitcoin", re.I)


def _log(msg: str) -> None:
    print("[{}] {}".format(WHO, msg), flush=True)


# ---------- the facts ----------

def facts_text(p: Dict) -> str:
    """The post's pieces as the AI reads them (every real number it may say is here)."""
    c, f = p["concept"], p.get("full") or {}
    out = ["CONCEPT: {} ({})".format(c["en"], c["th"])]
    if c.get("about"):
        out.append("WHAT TO EXPLAIN: " + c["about"])
    if p.get("rules"):
        out += ["", "RULES (checked by hand, in force now):", cp.rules_text(p["rules"]), ""]
    out.append("WHY THIS WEEK: " + ((p.get("why") or [""])[0] or "(a concept of the regular rotation)"))
    data = p.get("data") or []
    if data:
        out += ["", "THIS WEEK'S NUMBERS (numbered{}):".format(
            "; the comparison worked out by the code, step by step" if p.get("compare") else "")]
        out += ["{}. {}".format(i, x) for i, x in enumerate(data, 1)]
        en = (p.get("compare") or {}).get("en") or []
        if en:
            out += ["(the same in English, for its meaning only: {})".format(" | ".join(en))]
    rel = p.get("relations") or []
    if rel:
        out += ["", "RELATIONS (numbered; from 10 years of Yahoo Finance history, tendencies only):"]
        out += ["{}. {}".format(i, x) for i, x in enumerate(rel, 1)]
    out += ["", "THE POST (written and checked already; build on it, go deeper):",
            "headline: " + (f.get("headline") or p.get("headline") or ""), "what: " + (f.get("what") or "")]
    out += ["how {}: {}".format(i, x) for i, x in enumerate(f.get("how") or [], 1)]
    for k in ("example", "misread", "for_us"):
        if f.get(k):
            out.append("{}: {}".format(k, f[k]))
    out += ["watch: " + x for x in f.get("watch") or []]
    return "\n".join(out)


def how_lines(p: Dict) -> List[str]:
    return [mv._plain(x) for x in (p.get("full") or {}).get("how") or p.get("how") or [] if mv._plain(x)][:5]


PROMPT = """You are the writer of "ลงทุนยังไง" (How To Invest), a Thai YouTube channel. Write the narration of a
long explainer video about one investing concept, about {letters:,} letters of Thai in all (6-8 minutes spoken),
for Thai investors who have never met the concept: clear, patient, like a good teacher, with the depth of a
research note. It teaches; it never advises.

{facts}

Return JSON:
{{"title": "YouTube title, max 90 characters, Thai: the concept's name and the question it answers (with this week's key number when it helps); no clickbait, no emoji",
  "thumb": "3-6 Thai words for the thumbnail: the concept or the question it answers",
  "summary": "2-3 Thai sentences for the description",
  "open": ["this week's finding with its key number, then why the concept matters this week", "what this video explains, in one sentence"],
  "what": ["what it is, defined precisely in plain words (its formula, if it has one), who sets or measures it", "what it tells an investor"],
  "how": [{{"step": 1, "say": "..."}}, ...],
  "example": {{"lines": ["3-5 short lines for the screen, max 40 letters each: the example's numbers step by step"], "say": ["1-2 scenes"]}},
  "data": [{{"rows": [1, 2], "say": "..."}}, ...],
  "relations": [{{"rows": [1], "say": "..."}}, ...],
  "misread": {{"myth": "the misreading in max 60 letters", "fact": "the fact in max 60 letters", "say": "..."}},
  "for_us": ["..."],
  "watch": ["..."],
  "close": ["the concept in two sentences, then one open question for the comments"],
  "question": "that question alone",
  "tags": ["5-8 Thai or English YouTube tags about this concept"]}}

Rules:
- Each "say", and each string of open / what / for_us / watch / close and of example "say", is one scene read
  aloud: 150-450 letters of natural spoken Thai, with linking words between scenes so the whole video flows
  like one lesson. Each technical term explained in plain words the first time.
- how: one scene per step of the post's "how" ("step" = its number; the screen highlights it), 3-5 scenes:
  the chain of cause and effect, each saying why, deeper than the post.
- example: a simple worked example with made-up round numbers (100 บาท, 1,000 บาท, 5%), never a real market,
  index, asset or this week's levels in it; simple arithmetic you check twice; the scenes say "สมมติว่า".
  An empty object when the concept needs no example.
- data: 1-3 scenes walking through THIS WEEK'S NUMBERS ("rows" = the numbers of the lines it reads; the
  screen highlights them): what each says through the concept. An empty list when there are none.
- relations: 0-2 scenes about RELATIONS ("rows" as above); an empty list when there are none.
- misread: one common misreading and why it misleads.
- for_us: 1-2 scenes: why it matters to an investor in Thailand (the baht, Thai rates and markets, foreign
  investment funds), through which channel. watch: 1 scene: what to keep an eye on, without forecasts.
- Numbers: real numbers only from THIS WEEK'S NUMBERS, RELATIONS, WHY THIS WEEK and THE POST, written the same
  way; never compute a real number of your own. Digits, not words; "%" spoken as "เปอร์เซ็นต์", "bp" as
  "เบสิสพอยต์". A higher USD/THB means a weaker baht; a higher yield means a lower bond price.
- Moves, not causes: never say one number made another move this week; relations are tendencies ("มักจะ",
  "สอดคล้องกับ"). No forecast, no buy / sell / hold, no advice, no market timing, no "should". Never name a
  single company, stock, fund or fund manager; index names and central banks are fine.
- The first scene of "open" starts straight with this week's finding (the first seconds of the video): no
  greeting, no "สวัสดี", no "ยินดีต้อนรับ", no channel name. No greetings in later scenes either. No emoji, no
  markdown. Plain standard Thai; check the spelling of every word."""


# after PROMPT, for a concept about rules
RULES_PROMPT = """

This concept is about RULES, not about markets. This comes before everything above:
- The video itself has a chapter right after "what" that reads out every condition of RULES, fund by fund. Never list
  the conditions again; refer to them and explain them. In "what", say what these funds are for and how a deduction
  works, and lead into the conditions.
- Never mention a market, an index (SET, S&P 500), its level, the baht, interest rates or this week's numbers.
- open: the most a year allows and that each fund has its own conditions; then what the video explains.
- how: why the conditions are made this way and how they work together, one scene per step of the post's "how".
- example: an empty object (the chapter of the conditions has its own, checked by hand). No worked example or
  arithmetic of your own in any other scene either. data and relations: empty lists.
- misread: a common misunderstanding of these conditions. for_us: what a taxpayer has to check by themselves, without
  advice. watch: dates, continuity, rules that may change.
- Never contradict RULES, never add a condition that isn't in them, keep each fund's own exceptions (RMF held 5 years
  but sold before the age of 55 keeps its gain tax-free: never say that every early sale has its gain taxed), never say when or whether new rules come.
- title and thumb: about the conditions and limits of the funds."""


def write_script(p: Dict, letters: int) -> Optional[Dict]:
    raw, model = sv._gemini(PROMPT.format(letters=min(letters, _RULES_AI_LETTERS) if p.get("rules") else letters,
                                          facts=facts_text(p)) + (RULES_PROMPT if p.get("rules") else ""))
    if not isinstance(raw, dict):
        return None
    raw["model"] = model
    return raw


def _check_example(s: str, allowed: set) -> str:
    """The worked example: its own round numbers are fine, but a phrase with a real market's name keeps to
    the real numbers (phrases are space-separated)."""
    keep = []
    for phrase in sv._clean(s).split(" "):
        bad = _REAL_NAME.search(phrase) and sv.bad_numbers(phrase, allowed)
        if bad:
            _log("left out (a real market with a made-up number): {}".format(phrase[:80]))
        else:
            keep.append(phrase)
    return " ".join(keep).strip()


# ---------- the slides ----------

_CSS = (
    ".nm{font-size:96px;font-weight:700;line-height:1.15;margin-top:30px;color:#ffd43b;text-wrap:balance}"
    ".en{font-size:40px;color:#c6d3f5;margin-top:10px}"
    ".hd{font-size:50px;font-weight:600;line-height:1.3;margin-top:34px;text-wrap:balance}"
    ".why{margin-top:34px;align-self:flex-start;background:rgba(255,212,59,.12);border:2px solid rgba(255,212,59,.5);"
    "border-radius:24px;padding:18px 28px;font-size:34px;line-height:1.4;max-width:1500px}"
    ".why i{font-style:normal;color:#ffd43b;font-weight:700;margin-right:14px}"
    ".box{margin-top:34px;background:rgba(255,255,255,.07);border-left:8px solid #ffd43b;border-radius:18px;"
    "padding:30px 36px;font-size:VAR_TXT;line-height:1.5}"
    ".mf{display:grid;grid-template-columns:1fr 1fr;gap:40px;margin-top:40px}"
    ".mf div{border-radius:28px;padding:34px 38px;font-size:46px;font-weight:600;line-height:1.35}"
    ".mf i{display:block;font-style:normal;font-size:32px;margin-bottom:12px}"
    ".mf .m{background:rgba(251,113,133,.12);border:2px solid rgba(251,113,133,.55)}.mf .m i{color:#fb7185}"
    ".mf .f{background:rgba(52,211,153,.12);border:2px solid rgba(52,211,153,.55)}.mf .f i{color:#34d399}"
)


def _txt(text: str) -> str:
    n = sv._letters(text)
    return "36px" if n > 380 else "40px" if n > 260 else "46px"


# the slides at phone width (the teaser's, wv.tall_page): the myth and the fact one above the other
_TALL_CSS = ".mf{grid-template-columns:1fr!important;gap:26px!important}"


def _page(body: str, mid: bool = True, text: str = "") -> str:
    return pl._page(body, mid=mid, css=_CSS.replace("VAR_TXT", _txt(text)))


def open_slide(p: Dict) -> str:
    e, c = html.escape, p["concept"]
    why = (p.get("why") or [""])[0]
    return _page('<div class="pill">{}</div><div class="nm">{}</div><div class="en">{}</div><div class="hd">{}</div>{}'.format(
        e(_TH_PILL), e(c["th"]), e(c["en"]), e(pl._nb(p.get("headline") or "")),
        '<div class="why"><i>{}</i>{}</div>'.format(e(_TH_WHY), e(why)) if why else ""))


def text_slide(heading: str, text: str) -> str:
    e = html.escape
    return _page('<div class="t">{}</div><div class="box">{}</div>'.format(e(heading), e(pl._nb(text))), text=text)


def example_slide(lines: List[str]) -> str:
    e = html.escape
    return pl._page('<div class="pill">{}</div><div class="list" style="flex:none;margin-top:40px">{}</div>'.format(
        e(_TH_MADE_UP), "".join('<div class="li">{}</div>'.format(e(x)) for x in lines)), mid=True, fs="46px")


def misread_slide(myth: str, fact: str) -> str:
    e = html.escape
    return _page('<div class="t">{}</div><div class="mf"><div class="m"><i>✗ {}</i>{}</div>'
                 '<div class="f"><i>✓ {}</i>{}</div></div>'.format(
                     e(_HEAD["misread"]), e(_TH_MYTH), e(myth), e(_TH_FACT), e(fact)))


def close_slide(p: Dict, question: str) -> str:
    e = html.escape
    ask = '<div class="ask"><div class="k">{}</div><div class="a">{}</div></div>'.format(e(_TH_ASK), e(question)) \
        if question else ""
    return _page('<div class="t">{} ({})</div><div class="ans"><div class="k">{}</div><div class="a">{}</div></div>{}'.format(
        e(p["concept"]["th"]), e(p["concept"]["en"]), e(_TH_SUM), e(pl._nb(p.get("headline") or "")), ask))


# ---------- the scenes ----------

def build_scenes(raw: Dict, p: Dict) -> List[Dict]:
    """The narration as scenes: a chapter card before each chapter after the first, each scene over its slide
    (numbers and advice words checked), the end card."""
    allowed = sv.allowed_numbers(facts_text(p))
    f = p.get("full") or {}
    data, rel, how = p.get("data") or [], p.get("relations") or [], how_lines(p)
    question = sv._clean(raw.get("question"))
    if question and sv.bad_numbers(question, allowed):
        question = ""
    scenes: List[Dict] = []

    def add(ci: int, say, slide: str, example: bool = False) -> None:
        say = sv._clean(say)
        say = _check_example(say, allowed) if example else sv.check_say(say, allowed)
        say = pl._no_advice(say)
        if sv._letters(say) >= 20:
            scenes.append({"type": "say", "chapter": ci, "heading": SECTIONS[ci][1], "say": say, "slide": slide})

    def numbered(xs: List[str]) -> List[str]:
        return ["{}. {}".format(i, x) for i, x in enumerate(xs, 1)]

    for ci, (key, heading) in enumerate(SECTIONS):
        first = len(scenes)
        if key == "open":
            for say in pl._list(raw.get("open"))[:2]:
                add(ci, say, open_slide(p))
        elif key == "what":
            slide = text_slide(heading, f.get("what") or p.get("what") or "")
            for say in pl._list(raw.get("what"))[:2]:
                add(ci, say, slide)
        elif key == "rules" and p.get("rules"):   # the table's own words: no AI, no check, none left out for time
            for s in cp.rule_sections(p["rules"]):
                for x in s["scenes"]:
                    scenes.append({"type": "say", "chapter": ci, "heading": heading, "say": x["say"], "keep": True,
                                   "slide": pl.list_slide(cp.rule_head(s), cp.rule_lines(s), x["rows"])})
        elif key == "how" and how:
            for x in [x for x in pl._list(raw.get("how")) if isinstance(x, dict)][:5]:
                add(ci, x.get("say"), pl.list_slide(heading, numbered(how), pl._rows(x.get("step"), len(how))))
        elif key == "example" and not p.get("rules"):   # the table has its own; the AI's got a limit wrong (Dec 2026)
            ex = raw.get("example") if isinstance(raw.get("example"), dict) else {}
            lines = [_check_example(x, allowed) for x in pl._list(ex.get("lines")) if isinstance(x, str)]
            lines = [x for x in lines if x][:5]
            if lines:
                for say in pl._list(ex.get("say"))[:2]:
                    add(ci, say, example_slide(lines), example=True)
        elif key in ("data", "relations"):
            rows = data if key == "data" else rel
            if rows:
                for x in [x for x in pl._list(raw.get(key)) if isinstance(x, dict)][:3 if key == "data" else 2]:
                    add(ci, x.get("say"), pl.list_slide(heading, numbered(rows), pl._rows(x.get("rows"), len(rows))))
        elif key == "misread":
            m = raw.get("misread") if isinstance(raw.get("misread"), dict) else {}
            myth, fact = sv._clean(m.get("myth")), sv._clean(m.get("fact"))
            if myth and fact and not (sv.bad_numbers(myth, allowed) or sv.bad_numbers(fact, allowed)):
                add(ci, m.get("say"), misread_slide(myth, fact))
            elif f.get("misread"):
                add(ci, m.get("say"), text_slide(heading, f["misread"]))
        elif key == "for_us":
            slide = text_slide(heading, f.get("for_us") or p.get("for_us") or "")
            for say in pl._list(raw.get("for_us"))[:2]:
                add(ci, say, slide)
        elif key == "watch":
            lines = [mv._plain(x) for x in f.get("watch") or [] if mv._plain(x)]
            slide = pl.list_slide(heading, lines) if lines else text_slide(heading, f.get("for_us") or "")
            for say in pl._list(raw.get("watch"))[:1]:
                add(ci, say, slide)
        elif key == "close":
            for say in pl._list(raw.get("close"))[:2]:
                add(ci, say, close_slide(p, question))
        if len(scenes) > first and ci > 0:
            scenes.insert(first, {"type": "card", "chapter": ci, "heading": heading, "say": ""})
    last = scenes[-1]["chapter"] if scenes else 0
    scenes.append({"type": "end", "chapter": last, "heading": scenes[-1]["heading"] if scenes else "",
                   "say": _TH_END_SAY})
    return scenes


# ---------- the texts ----------

def date_line(p: Dict) -> str:
    """"🎬 <CONCEPT_LONG_SERIES> | <the post's day>": in the description and the Threads post, so the stats
    report sorts them into this series."""
    return "{} {} | {}".format(_ICON, config.CONCEPT_LONG_SERIES, ai.th_date(date.fromisoformat(p["day"])))


_TH_QUESTION = ("อะไร", "อย่างไร", "ทำไม", "แค่ไหน", "ไหม")   # a concept name that already asks


def what_is(th: str) -> str:
    """"<concept> คืออะไร" ("what is ..."), or the name itself when it already asks a
    question ("CPI วัดอะไร และทำไมตลาดจับตา")."""
    return th if any(w in th for w in _TH_QUESTION) else "{} คืออะไร".format(th)


def video_title(raw: Dict, p: Dict, allowed: set) -> str:
    t = sv._clean(raw.get("title"))
    if not t or len(t) > 100 or sv.bad_numbers(t, allowed):
        th = p["concept"]["th"]
        t = "{} ({}) | {}".format(th, p["concept"]["en"], _TH_PILL) if what_is(th) == th \
            else "{} ({}) คืออะไร | {}".format(th, p["concept"]["en"], _TH_PILL)
    return t


def video_tags(raw: Dict) -> List[str]:
    out, size = [], 0
    for t in [sv._clean(x) for x in (raw.get("tags") or []) if isinstance(x, str)] \
            + str(config.CONCEPT_LONG_TAGS).split(","):
        t = t.strip().lstrip("#").replace("<", "").replace(">", "")
        if t and t.lower() not in (x.lower() for x in out) and size + len(t) + 1 <= 450:
            out.append(t)
            size += len(t) + 1
    return out


def description(raw: Dict, scenes: List[Dict], p: Dict, tags: List[str], question: str) -> str:
    c = p["concept"]
    lines = [sv._clean(raw.get("summary")), "", date_line(p), "", "\U0001f4da {} ({})".format(c["th"], c["en"]), "",
             wv._TH_CONTENTS]
    lines += ["{} {}".format(sv._stamp(t), h) for t, h in sv.chapters(scenes)]
    lines += [""] + (["\U0001f4ac " + question, ""] if question else [])
    if p.get("rules"):   # the conditions in short, for whoever only reads
        lines += ["\U0001f4cb " + p["rules"]["title"]] + ["• " + x for x in p["rules"]["card"]] + [""]
    if p.get("data") or p.get("rules"):
        lines.append("{}: {}".format(wv._TH_SOURCES, cv.source(p)))
    lines += ["⚠️ " + cv._TH_DISCLAIMER, sv.hashtags(tags)]
    return "\n".join(lines)


def inside(p: Dict) -> str:
    """What is in the video, in a line."""
    return _TH_INSIDE_RULES if p.get("rules") else _TH_INSIDE


def threads_text(got: Dict, p: Dict, link: str) -> str:
    """One Threads post pointing to the full video (max 500 characters; the link and date line stay whole)."""
    watch = "▶️ {} {}".format(wv._TH_WATCH_FULL.format(max(1, round(got["seconds"] / 60))), link) if link else ""
    body = "\n\n".join(x for x in ("\U0001f3ac " + got["title"], got["summary"], watch,
                                   "\U0001f4d1 " + inside(p), date_line(p)) if x)
    topic = ai.topic_tag(config.CONCEPT_THREADS_TOPIC)
    tags = [x for x in ("#" + pl._TAG_DROP.sub("", t) for t in got["tags"][:4]) if len(x) > 1]
    keep = "\n\n".join(x for x in (watch, date_line(p)) if x)
    if ai._tlen(body) > ai._THREADS_MAX - 40:
        body = ai._cut("\U0001f3ac " + got["title"] + "\n\n" + got["summary"],
                       ai._THREADS_MAX - 44 - ai._tlen(keep)) + "\n\n" + keep
    return ai.tag_line(body, ([topic] if topic else []) + tags)


# ---------- the thumbnail ----------

_PCT = re.compile(r"[+-]?\d[\d,]*(?:\.\d+)?%")


def key_number(p: Dict) -> Tuple[str, str]:
    """This week's key number for the thumbnail: the first percent of the data (the comparison's first step
    when there is one) and the words before it, or ("", ""); a rules concept's own."""
    if p.get("rules"):
        return tuple(p["rules"]["key"])
    for line in p.get("data") or []:
        line = mv._plain(line)
        m = _PCT.search(line)
        if m:
            label = line[:m.start()].strip(" :(").strip()
            return m.group(), label if len(label) <= 45 else ai._cut(label, 45)
    return "", ""


def thumbnail_page(text: str, p: Dict) -> str:
    """1280x720: the series pill and the question big on the left; the concept's name (and this week's key
    number, when there is a short one) in a box on the right."""
    e, c = html.escape, p["concept"]
    value, label = key_number(p)
    n = sv._letters(text)
    size = 64 if n > 40 else 76 if n > 26 else 88
    stat = '<div class="v">{}</div><div class="l">{}</div>'.format(e(value), e(label)) if value else ""
    return sv._page(
        '<div class="p">{}</div><div class="t" style="font-size:{}px">{}</div>'
        '<div class="bx"><div class="en">{}</div><div class="th">{}</div>{}</div><div class="br">{}</div>'.format(
            e(_TH_PILL), size, e(pl._nb(text)), e(c["en"]), "" if c["th"] in text or text in c["th"] else e(c["th"]),
            stat, e(sv._TH_BRAND)),
        "body{" + sv._GRADIENT + "}"
        ".p{position:absolute;left:48px;top:44px;font-size:38px;font-weight:700;color:#081633;background:#ffd43b;"
        "border-radius:14px;padding:0 20px}"
        ".t{position:absolute;left:48px;top:130px;width:680px;font-weight:700;line-height:1.16;color:#fff;"
        "text-shadow:0 6px 24px rgba(0,0,0,.6)}"
        ".bx{position:absolute;right:40px;top:44px;width:470px;background:rgba(255,255,255,.06);"
        "border:1px solid rgba(255,255,255,.14);border-radius:28px;padding:28px 32px}"
        ".bx .en{font-size:52px;font-weight:700;color:#fff;line-height:1.15}"
        ".bx .th{font-size:30px;color:#c6d3f5;margin-top:10px;line-height:1.3}"
        ".bx .v{font-size:96px;font-weight:700;color:#ffd43b;line-height:1;margin-top:34px;white-space:nowrap}"
        ".bx .l{font-size:28px;color:#c6d3f5;margin-top:10px;line-height:1.3}"
        ".br{position:absolute;left:48px;bottom:26px;font-size:26px;color:#9fb4e6}", w=1280, h=720)


def thumbnail(raw: Dict, p: Dict, allowed: set, png: Path, jpg: Path) -> None:
    text = sv._clean(raw.get("thumb"))
    if not text or sv.bad_numbers(text, allowed):
        text = what_is(p["concept"]["th"])
    sv._shoot((thumbnail_page(text, p), png, 1280, 720, 1, False))
    subprocess.run([mv._ffmpeg(), "-y", "-v", "error", "-i", str(png), "-q:v", "3", str(jpg)], check=True)


# ---------- the job ----------

def make(p: Dict, out: Path, max_scenes: int = 0, teaser: bool = False) -> Optional[Dict]:
    """Write the video, its thumbnail (.jpg) and texts (.txt) next to `out`, and the vertical teaser
    (<out>_teaser.mp4) when `teaser`; {"title", "description", "summary", "tags", "thumb", "seconds",
    "teaser", "teaser_seconds"} or None when the script failed."""
    raw = write_script(p, config.CONCEPT_LONG_LETTERS)
    if not raw:
        _log("no script from Gemini; nothing made")
        return None
    allowed = sv.allowed_numbers(facts_text(p))
    scenes = build_scenes(raw, p)
    if max_scenes:
        scenes = scenes[:max_scenes] + scenes[-1:]
    _log("script by {}: {} scenes, {:,} letters of narration".format(
        raw.get("model"), len(scenes), sum(sv._letters(s["say"]) for s in scenes)))
    thumb = out.with_suffix(".jpg")
    out.parent.mkdir(parents=True, exist_ok=True)
    short, short_len = None, 0.0
    with tempfile.TemporaryDirectory(prefix="concept_long_") as tmp:
        folder = Path(tmp)
        sv.voice(scenes, folder)
        if not max_scenes:     # a test cut is short on purpose
            wv.fit_length(scenes, config.CONCEPT_LONG_MIN_SECONDS, config.CONCEPT_LONG_MAX_SECONDS)
        seconds = wv.encode(scenes, folder, out, _TH_FOLLOW_SUB)
        if teaser:
            short = out.with_name(out.stem + "_teaser.mp4")
            head = what_is(p["concept"]["th"])
            short_len = wv.slide_teaser(scenes, folder, short, head, _TH_TEASER_SAY, max(1, round(seconds / 60)),
                                        inside(p), [k for k, _ in SECTIONS].index("rules" if p.get("rules") else "how"),
                                        _TALL_CSS)
        thumbnail(raw, p, allowed, folder / "thumb.png", thumb)
    question = sv._clean(raw.get("question"))
    if question and sv.bad_numbers(question, allowed):
        question = ""
    tags = video_tags(raw)
    got = {"title": video_title(raw, p, allowed), "summary": sv._clean(raw.get("summary")), "tags": tags,
           "description": description(raw, scenes, p, tags, question), "thumb": thumb, "seconds": seconds}
    got.update(teaser=short, teaser_seconds=short_len)
    clips = wv.clip_texts(got, date_line(p), "https://www.youtube.com/watch?v=...")
    out.with_suffix(".txt").write_text("{}\n\n{}\n\nTAGS: {}\n\n--- script ({}) ---\n{}\n\n--- Threads ---\n{}\n{}".format(
        got["title"], got["description"], ", ".join(tags), raw.get("model"), "\n\n".join(
            "[{} {} | {}] {}".format(sv._stamp(s["start"]), s["type"], s["heading"], s["say"]) for s in scenes),
        threads_text(got, p, "https://www.youtube.com/watch?v=..."),
        "\n--- teaser texts ---\n" + "\n\n".join("[{}]\n{}".format(k, v) for k, v in clips.items())
        if short else ""), encoding="utf-8")
    _log("video {} ({}), thumbnail {}, texts {}".format(out, sv._stamp(seconds), thumb.name,
                                                      out.with_suffix(".txt").name))
    if short:
        _log("teaser {} ({})".format(short, sv._stamp(short_len)))
    return got


def posted(day: str) -> Dict[str, Dict]:
    """Where this day's video is up already: {destination: {"id", "url", "at"}}."""
    return (redis_store.get_json(POSTED_KEY + day) or {}).get("done") or {}


def _save(day: str, concept: str, dest: str, vid: str, url: str) -> None:
    mark = redis_store.get_json(POSTED_KEY + day) or {}
    mark["concept"] = concept
    mark.setdefault("done", {})[dest] = {"id": vid, "url": url, "at": int(time.time())}
    redis_store.set_json(POSTED_KEY + day, mark, ex=120 * 86400)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--parts", metavar="FILE", required=True, help="the pieces concept_post --save-parts wrote")
    ap.add_argument("--out", default="out/video/concept_long.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="make the video, don't upload it")
    ap.add_argument("--force", action="store_true", help="upload even where this day's video is already up")
    ap.add_argument("--only", help="comma-separated destinations: " + ",".join(DESTS))
    ap.add_argument("--privacy", choices=["public", "unlisted", "private"], help="YouTube privacy for this run")
    ap.add_argument("--max-scenes", type=int, default=0, help="a short test cut: the first N scenes + the end")
    ap.add_argument("--teaser", action="store_true", help="also the vertical teaser (short, reel, tiktok)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    p = cv.load_parts(Path(args.parts))
    if not p:
        return 0
    if not (p.get("full") or {}).get("what"):
        _log("the pieces have no full text (saved by an older concept_post); no video")
        return 0
    day = p["day"]
    _log("{}: {} ({})".format(day, p["concept"]["id"], p["concept"]["en"]))
    want = [d.strip() for d in (args.only or config.CONCEPT_LONG_DESTINATIONS).split(",") if d.strip() in DESTS]
    if args.teaser:
        want += [d for d in TEASER_DESTS if d not in want]
    todo, up = [], {}
    if not args.dry_run:
        try:
            up = posted(day)
        except (redis_store.RedisError, requests.RequestException) as exc:
            _log("can't read the marks ({}); nothing posted, so nothing is posted twice".format(exc))
            return 1
        for d in want:
            why = wv._ready(d)
            if d in up and not args.force:
                _log("{}: this day's video is up already ({}); --force to post again".format(d, up[d].get("url")))
            elif why:
                _log("{}: skipped ({})".format(d, why))
            else:
                todo.append(d)
        if not todo:
            _log("nothing to post")
            return 0
    clip = any(d in TEASER_DESTS for d in (want if args.dry_run else todo))
    out = Path(args.out)
    try:
        got = make(p, out, args.max_scenes, teaser=clip)
    except RuntimeError as exc:
        _log(str(exc))
        return 1
    if not got:
        return 1
    if args.dry_run:
        _log("dry run; nothing posted. Title: {}".format(got["title"]))
        return 0

    privacy = args.privacy or config.CONCEPT_LONG_PRIVACY or None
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
            _save(day, p["concept"]["id"], dest, vid, url)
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
        url = fbp._th_post([threads_text(got, p, link)], fbp._image_link(got["thumb"], {}))
        return url.rstrip("/").rsplit("/", 1)[-1], url

    clips = wv.teaser_posts(got, date_line(p), links, privacy, _TIKTOK_PREFIX + day, _EDUCATION)
    for dest, fn in [("youtube", youtube), ("facebook", facebook), ("threads", threads)] + list(clips.items()):
        if dest in todo:
            post(dest, fn)
    if failed:
        _log("failed: {}; a rerun posts only where it isn't up".format(", ".join(failed)))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
