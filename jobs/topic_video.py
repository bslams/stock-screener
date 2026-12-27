"""Tell the 16:00 topic post as a short story video (1080x1920 MP4, about 60 seconds)
and post it as a Facebook Reel and Story, and to TikTok. Facts only: the post's
view (upside / risk / impact) and its question are not in the video.

Run by .github/workflows/topic_post.yml right after the day's topic post, from the
facts that post saved (python -m jobs.topic_post --save-parts FILE). Without them
(no topic post in this run) no video is made: a topic can't be picked again once
it is up.

An on-demand post (topic_post --url / --topic, labelled เจาะข่าว) is told only with
--on-demand (the workflow's "video" input): to the Reel, Story and TikTok whatever
the output, under that label, with its article in the date line, so it doesn't
block (or wait for) the day's video. It uses the day's text-to-speech quota too
(6 requests).

How it works:
  1. One Gemini request turns the post's facts (headline, translation, key points,
     background, what to watch) into a story told in five parts: the hook, what
     happened, the details, the background and what to watch, each with a spoken
     text and a short line for the screen. A part with a number that isn't in the
     facts, an opinion word or no Thai is dropped (the post's own text is used
     instead where it has one). When the story is mainly about one listed company,
     the AI names it and its ticker: when Yahoo's name for that ticker matches, the
     "what happened" slide shows its price chart (our own drawing, last finished
     close) over the story's own timeline: 1 year, or as far back as the story goes
     (the AI's chart_years, or a period in the facts like "over the past five years"
     / "since 2020" / "ในรอบ 5 ปี"; at most 10 years).
  2. Gemini text-to-speech reads each part in its own request (6 requests; the
     free tier allows 10 a day per model), played TOPIC_VIDEO_SPEED times faster
     (empty: VIDEO_TTS_SPEED, default 1.5). When the video would be longer than a
     Facebook Story allows (60 s), parts are left out: what to watch, then the
     details, then the background.
  3. Each slide (jobs/market_video.py's look) has the part's line and its spoken
     text as a caption, for viewers with the sound off.

Where it goes (--output, else TOPIC_OUTPUT, as for jobs/topic_post.py): "all" and
"reel_story" the Reel and the Story, "reel" the Reel only, "story" the Story only,
"post" no video. TikTok gets it whenever a video is made (skipped while its settings
are empty). Without the text post on Facebook (reel / story / reel_story), the
topic is kept in Upstash Redis once the video is up, so it isn't posted again.

A day's video goes up once: the Reel's description has its date line
("🎬 <series> | <date>"); a Story posted alone (no text to check) and TikTok leave
a mark in Upstash Redis.

Usage:
    python -m jobs.topic_post --dry-run --save-parts parts.json
    python -m jobs.topic_video --parts parts.json --dry-run     # only make the video (out/video/)
    python -m jobs.topic_video --parts parts.json               # make it and post it
    python -m jobs.topic_video --parts parts.json --no-voice    # silent (no text-to-speech request)
    python -m jobs.topic_video --parts parts.json --output story  # the Story only
"""
import argparse
import html
import json
import re
import shutil
import sys
import tempfile
import time
import wave
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from . import ai_news as ai, config, fetch_data, market_video as mv, post_card, redis_store
from . import topic_post as tp, video_post as vp
from .movers_post import _tags
from .stock_post import _OPINION, _money
from .topic_post import _numbers, _numbers_ok

_ICON = "\U0001f3ac"                                            # clapper board
_TH_HEAD = {"what": "เกิดอะไรขึ้น", "detail": "รายละเอียดสำคัญ",  # "what happened", "the details"
            "background": "เบื้องหลัง", "watch": "ติดตามต่อ"}      # "background", "what to watch"
_TH_SOURCE = "ข่าวต้นฉบับ"                                       # "original news"
_TH_PRICE_YEARS = "ราคาปิด {} ปี"                                # "N-year close"
_TH_PRICE_SINCE = "ราคาปิดตั้งแต่ {}"                             # "close since <month yy>"
_TH_LAST = "ล่าสุด"                                              # "latest"
_TH_FOLLOW = "กดติดตาม ลงทุนยังไง"                               # "follow ลงทุนยังไง"
_TH_FOLLOW_SUB = "เล่าข่าวการลงทุนสำคัญให้ฟังทุกวัน"                  # "the key investment news, told daily"
_TH_DISCLAIMER = "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"          # "for education, not investment advice"
# spoken at the end: "follow the Page: every day we tell you the key investment news.
# This is not investment advice."
_TH_END_SAY = "ติดตามเพจลงทุนยังไงไว้ ทุกวันเราเล่าข่าวการลงทุนสำคัญให้ฟัง ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ"

_WANT = {"all": ["reel", "story", "tiktok", "youtube", "ig_reel", "ig_story"],
         "reel_story": ["reel", "story", "tiktok", "youtube", "ig_reel", "ig_story"],
         "reel": ["reel", "tiktok", "youtube", "ig_reel"], "story": ["story", "tiktok", "youtube", "ig_story"],
         "post": [], "ig_post": [],
         "reel_story_tiktok_youtube": ["reel", "story", "tiktok", "youtube", "ig_reel", "ig_story"]}
STORY_KEY = "stock-screener:topic-story-posted:"   # + date line: a Story posted without its Reel
_PARTS = ["hook", "what", "detail", "background", "watch"]
_DROP = ["watch", "detail", "background"]   # left out in this order when the video is too long
LETTERS = 950       # the script's length the AI is asked for (letters, without spaces; ~14 a second)
MAX_LETTERS = 1400  # far longer: parts are left out before the voice request (then by its length)
_TICKER = re.compile(r"^[A-Z0-9][A-Z0-9.\-=^]{0,14}$")
# "worth watching" is how Thai says "to watch next": not an opinion here
_OK_PHRASES = re.compile(r"ที่ควรติดตาม|ควรติดตาม")

STORY_PROMPT = """You write the voice-over of a 60-second vertical news video (Facebook Reel,
TikTok) for Thai investors: one news story, told by a narrator as a short story that flows
from one part to the next. Everything you may say is in FACTS below.
Return JSON:
{{"hook": {{"say": "...", "screen": "..."}},
  "what": {{"say": "...", "screen": "..."}},
  "detail": {{"say": "...", "screen": "..."}},
  "background": {{"say": "...", "screen": "..."}},
  "watch": {{"say": "...", "screen": "..."}},
  "company": "...", "ticker": "...", "chart_years": 1}}
- hook: the most striking fact of the story in one short sentence (max ~70 letters) that makes
  people keep watching; a fact, not a riddle or clickbait.
- what: what happened: who, what, when, with the key number (max ~250 letters).
- detail: one or two more facts from FACTS that matter to investors (max ~230 letters).
- background: how it came to this, the context from FACTS (max ~200 letters); empty strings
  when FACTS give none.
- watch: the next events, data or dates that FACTS name (max ~130 letters); empty strings when
  FACTS name none.
- Tell the news, not the source: leave out a newsletter's greeting, its host or author names
  ("Hello, this is ... with Morning Squawk") and who wrote the report.
- "say" is read aloud: natural spoken {lang}, linking words between the parts so it sounds like
  one story. Numbers as digits, but units as words: "เปอร์เซ็นต์" not "%", "ดอลลาร์" not "$".
- "screen" is that part's line on screen: max ~45 letters, its key fact or number, no full stop.
- The hook's "screen" is shown big in the video's first 2 seconds: max ~30 letters, built around its most striking number (e.g. "Bitcoin กลับเหนือ 48,000 ดอลลาร์"), a fact, not a question.
- All "say" texts together: about {letters} letters.
- company / ticker: when the story is mainly about one listed company, its name as written in
  FACTS and its Yahoo Finance ticker (e.g. NVDA, 7203.T, PTT.BK); else empty strings.
- chart_years: the company's price chart is shown over this many years, so it must cover the
  timeline the story tells: how far back FACTS go for the company or its shares (a whole number,
  1-10). "Shares up 400% over the past five years" -> 5; "the worst run since its 2020 listing"
  -> the years since 2020, rounded up; a 52-week high, this year's moves or only today's news -> 1.
Facts only: no opinion, no analysis of what it may mean, no prediction, nothing is "good" or
"bad" for investors, no buy / sell, no advice. Only numbers written in FACTS, written the same
way. No emoji, hashtags, greetings or "ครับ" / "ค่ะ" (the closing line is added). English only
for names, tickers and terms such as AI, Fed or CPI.

FACTS:
{facts}
"""


def _letters(s: str) -> int:
    return len(re.sub(r"\s", "", s or ""))


def _facts(parts: Dict) -> str:
    src = parts["source"]
    lines = ["HEADLINE: " + parts["headline"], "WHAT HAPPENED: " + parts["what"]]
    lines += ["KEY POINT: " + p for p in parts.get("points") or []]
    if parts.get("background"):
        lines.append("BACKGROUND: " + parts["background"])
    if parts.get("watch"):
        lines.append("TO WATCH: " + parts["watch"])
    lines += ["SOURCE ({}): {}".format(src["publisher"], src["title"]), "SOURCE TEXT: " + src["excerpt"]]
    return "\n".join(lines)


def _clean(s, allowed, what: str) -> str:
    """The AI's text, or "" when it has a number that isn't in the facts, an opinion
    word or (Thai) no Thai script."""
    s = mv._plain(ai._social_line(s))
    if not s:
        return ""
    if not _numbers_ok(s, allowed):
        print("[topic_video] {} dropped (a number not in the facts): {}".format(what, s[:80]))
        return ""
    if _OPINION.search(_OK_PHRASES.sub("", s)):
        print("[topic_video] {} dropped (opinion): {}".format(what, s[:80]))
        return ""
    return s if ai._lang_ok(s) else ""


def script(parts: Dict, with_ai: bool = True) -> Tuple[List[Dict], Dict, Optional[str]]:
    """([{"kind", "say", "screen"}] of the story's parts, {"company", "ticker"}, model).
    A part the AI gave no usable text for gets the post's own text, where it has one.
    A --url post (its text is a whole article): no Flash-Lite, as for the post, and
    RuntimeError when the AI gives no script (the article is too long to read out)."""
    page = bool(parts.get("page_only"))
    facts = _facts(parts)
    allowed = _numbers(facts)
    raw, model = {}, None
    if with_ai and config.GEMINI_API_KEY:
        prompt = STORY_PROMPT.format(lang=config.AI_SOCIAL_LANG, letters=LETTERS, facts=facts)
        out, model = ai._ask(config.GEMINI_API_KEY, prompt, lite=not page)
        if page and not isinstance(out, dict):
            print("[topic_video] no script from Gemini Flash; asking once more in a minute")
            time.sleep(60)
            out, model = ai._ask(config.GEMINI_API_KEY, prompt, lite=False)
        raw = out if isinstance(out, dict) else {}
        if page and not raw:
            raise RuntimeError("no script from Gemini Flash (busy or out of quota; Flash-Lite isn't "
                               "used for a url post)")
        print("[topic_video] story script: {}".format(model if raw else "no answer; the post's own text"))
    points = parts.get("points") or []
    what = parts["what"].split("\n\n")[0] if page else parts["what"]   # a page: its first paragraph
    own = {"hook": parts["headline"], "what": what, "detail": " ".join(points[:2]),
           "background": parts.get("background") or "", "watch": parts.get("watch") or ""}
    beats = []
    for k in _PARTS:
        got = raw.get(k) if isinstance(raw.get(k), dict) else {}
        say = _clean(got.get("say"), allowed, k)
        screen = _clean(got.get("screen"), allowed, k + " screen") if say else ""
        if not say:
            say = _clean(own[k], allowed, k + " (post)")
        if say:
            beats.append({"kind": k, "say": say, "screen": screen})
    pick = {"company": mv._plain(str(raw.get("company") or "")),
            "ticker": str(raw.get("ticker") or "").strip().upper()}
    try:
        pick["years"] = int(float(raw.get("chart_years") or 0))
    except (TypeError, ValueError):
        pick["years"] = 0
    return beats, pick, model if raw else None


# ---------- the price chart ----------

_SEARCH_URL = "https://query2.finance.yahoo.com/v1/finance/search"


def find_company(parts: Dict) -> Dict:
    """{"company", "ticker"} from the post's English hashtags (#Nvidia) when one of them
    is a name in the source's headline and Yahoo's search finds a stock for it; else {}.
    For when the AI named no company."""
    title = parts["source"]["title"].lower() + " " + parts["headline"].lower()
    for tag in parts.get("hashtags_en") or []:
        name = re.sub(r"[#\s]+", "", str(tag))
        if len(name) < 3 or not re.search(r"\b{}\b".format(re.escape(name.lower())), title):
            continue
        try:
            r = fetch_data._get(_SEARCH_URL, headers=fetch_data.HEADERS, timeout=20,
                                params={"q": name, "quotesCount": 3, "newsCount": 0})
            quotes = r.json().get("quotes") or []
        except Exception as exc:  # noqa: BLE001
            print("[topic_video] Yahoo search for {} failed ({})".format(name, type(exc).__name__))
            continue
        q = next((q for q in quotes if q.get("quoteType") == "EQUITY"), None)
        if q and q.get("symbol"):
            return {"company": name, "ticker": str(q["symbol"]).upper()}
    return {}


MAX_CHART_YEARS = 10
_CHART_POINTS = 520   # at most this many closes drawn (the chart is 620 wide)
_NUM_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
              "nine": 9, "ten": 10}
_N = r"(\d{1,2}|two|three|four|five|six|seven|eight|nine|ten)"
# a span looking back (not "in five years" / "over the next five years": those look ahead)
_SPAN_RES = [re.compile(p, re.I) for p in (
    r"\b(?:past|last|over)\s+(?:the\s+)?(?:past\s+|last\s+)?" + _N + r"\s+years\b",
    r"\b" + _N + r"[- ]year\s+(?:high|low|peak|rally|run|gain|rise|surge|climb|slump|decline|drop|fall|"
    r"return|performance|bull|bear|streak)",
    r"\b(?:highest|lowest|best|worst|biggest|strongest|weakest)\b[^.]{0,40}?\b(?:in|since)\s+" + _N + r"\s+years\b",
    r"(?:ในรอบ|ตลอด|ช่วง|กว่า|ย้อนหลัง)\s*(\d{1,2})\s*ปี(?!\s*(?:ข้างหน้า|ต่อจากนี้|นับจากนี้|หน้า))",
    r"(\d{1,2})\s*ปีที่ผ่านมา")]
_SINCE_RES = [re.compile(p, re.I) for p in (r"\bsince\s+(?:early\s+|late\s+|mid-?)?((?:19|20)\d\d)\b",
                                           r"ตั้งแต่(?:ปี|ต้นปี|ปลายปี|กลางปี)?\s*((?:19|20|25)\d\d)")]


def story_years(facts: str, today: Optional[date] = None) -> int:
    """How many years back the facts reach ("over the past five years" -> 5, "since
    2020" -> the years since then, "ในรอบ 5 ปี" -> 5), at most MAX_CHART_YEARS; 0 when
    they name no such span."""
    today = today or date.today()
    found = [0]
    for rx in _SPAN_RES:
        for m in rx.finditer(facts):
            w = m.group(1).lower()
            found.append(_NUM_WORDS.get(w) or int(w))
    for rx in _SINCE_RES:
        for m in rx.finditer(facts):
            y = int(m.group(1))
            y = y - 543 if y > 2400 else y   # a Buddhist-era year (2563)
            if today.year - MAX_CHART_YEARS <= y < today.year:
                found.append(today.year - y + 1)   # from the start of that year
    return min(max(found), MAX_CHART_YEARS)


def chart_years(pick: Dict, facts: str) -> int:
    """The chart's span: the AI's chart_years or the facts' own span, whichever is
    longer (a story about five years shows five), 1 to MAX_CHART_YEARS."""
    return max(1, min(max(pick.get("years") or 0, story_years(facts)), MAX_CHART_YEARS))


def chart(pick: Dict, facts: str, years: int = 1) -> Optional[Dict]:
    """The daily closes of the story's company over the last `years` years, or None:
    the company must be named in the facts and Yahoo's name for the ticker must start
    the same way. A session still trading is left out (its bar is the live price, not
    a close)."""
    t, company = pick.get("ticker") or "", pick.get("company") or ""
    if not t or not _TICKER.match(t) or not company or company.lower() not in facts.lower():
        if t or company:
            print("[topic_video] company {!r} / ticker {!r} not usable; no chart".format(company, t))
        return None
    years = max(1, min(int(years or 1), MAX_CHART_YEARS))
    today = date.today()
    try:
        since = today.replace(year=today.year - years)
    except ValueError:   # 29 February
        since = today.replace(year=today.year - years, day=28)
    try:
        r = fetch_data._get(fetch_data.CHART_URL.format(symbol=t), headers=fetch_data.HEADERS, timeout=20,
                            params={"period1": int(datetime(since.year, since.month, since.day,
                                                            tzinfo=timezone.utc).timestamp()),
                                    "period2": int(time.time()) + 86400, "interval": "1d"})
        res = r.json()["chart"]["result"][0]
        meta, stamps = res["meta"], res["timestamp"]
        closes = res["indicators"]["quote"][0]["close"]
    except Exception as exc:  # noqa: BLE001 - no chart, the slide works without it
        print("[topic_video] no price history for {} ({}); no chart".format(t, type(exc).__name__))
        return None
    names = " ".join(str(meta.get(k) or "") for k in ("longName", "shortName")).lower()
    first = re.findall(r"[a-z0-9]+", company.lower())
    if not first or first[0] not in re.findall(r"[a-z0-9]+", names):
        print("[topic_video] {} is {!r} on Yahoo, not {!r}; no chart".format(t, names.strip(), company))
        return None
    rows = [(datetime.fromtimestamp(s, timezone.utc).date(), c) for s, c in zip(stamps, closes)
            if isinstance(c, (int, float))]
    reg = (meta.get("currentTradingPeriod") or {}).get("regular") or {}
    try:
        start, end = int(reg["start"]), int(reg["end"])
        if rows and start <= time.time() < end and rows[-1][0] == datetime.fromtimestamp(start, timezone.utc).date():
            print("[topic_video] {} still trading; the chart ends at the last close".format(t))
            rows = rows[:-1]
    except (KeyError, TypeError, ValueError):
        pass
    if len(rows) < 60:
        return None
    if len(rows) > _CHART_POINTS:   # thinned out evenly, the first and last close kept
        k = len(rows) / (_CHART_POINTS - 1)
        rows = [rows[min(round(i * k), len(rows) - 1)] for i in range(_CHART_POINTS - 1)] + [rows[-1]]
    # the label: "N ปี", or "since <month yy>" when the stock's history is shorter
    label = _TH_PRICE_YEARS.format(years) if (rows[0][0] - since).days <= 45 else \
        _TH_PRICE_SINCE.format("{} {}".format(ai._TH_MONTHS[rows[0][0].month - 1], (rows[0][0].year + 543) % 100))
    print("[topic_video] chart of {}: {} ({} to {})".format(t, label, rows[0][0], rows[-1][0]))
    return {"symbol": re.sub(r"\.BK$", "", t), "currency": meta.get("currency") or "", "label": label,
            "dates": [d for d, _ in rows], "close": [c for _, c in rows]}


def _chart_html(c: Dict) -> str:
    # x labels: every 3 months on a year's chart, 6 on two, yearly (January) up to six,
    # every other year beyond
    dates = c["dates"]
    months = (dates[-1].year - dates[0].year) * 12 + dates[-1].month - dates[0].month
    step = 3 if months <= 15 else 6 if months <= 30 else 12 if months <= 78 else 24
    ticks, seen = [], set()
    for i, d in enumerate(dates):
        if (d.year, d.month) not in seen:
            seen.add((d.year, d.month))
            if step < 12:
                ok = d.month % step == dates[-1].month % step
            else:
                ok = d.month == 1 and (step == 12 or d.year % 2 == dates[-1].year % 2)
            if i > 8 and ok:
                ticks.append((i, ai._TH_MONTHS[d.month - 1] + (
                    " {}".format((d.year + 543) % 100) if d.month == 1 or step >= 6 else "")))
    last = c["close"][-1]
    digits = 0 if last >= 100 else 2
    svg = post_card._line_svg([{"values": c["close"], "color": "#5b8def", "width": 4, "area": True}],
                              ticks, lambda v: _money(v, c["currency"], digits), 620, 330)
    pct = (last / c["close"][0] - 1) * 100 if c["close"][0] else 0
    cls = "up" if pct > 0 else "down" if pct < 0 else "flat"
    return ('<div class="ch"><div class="t"><span><b>{}</b> · {}</span><span class="{}">{}{:.1f}%</span></div>'
            '{}<div class="t"><span>{} {} ({})</span></div></div>').format(
        html.escape(c["symbol"]), html.escape(c.get("label") or _TH_PRICE_YEARS.format(1)), cls, "+" if pct > 0 else "", pct, svg,
        _TH_LAST, html.escape(_money(last, c["currency"], 2)), _short(c["dates"][-1]))


def _short(d: date) -> str:
    """"27 พ.ย. 69"."""
    return "{} {} {}".format(d.day, ai._TH_MONTHS[d.month - 1], (d.year + 543) % 100)


# ---------- the slides ----------

_CSS = """
.hd{font-size:60px;font-weight:700;line-height:1.24;margin-top:34px;text-wrap:balance}
.hook{text-wrap:balance}
.cap{margin-top:40px;background:rgba(255,255,255,.07);border-left:8px solid #ffd43b;border-radius:18px;
  padding:26px 30px;font-size:VAR_CAP;line-height:1.45}
.ch{margin-top:30px;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.1);border-radius:24px;
  padding:20px 22px 16px}
.ch .t{display:flex;justify-content:space-between;font-size:32px;color:#c6d3f5}
.ch .t b{color:#eef3ff}
.ch svg{display:block;width:100%;height:auto;margin:12px 0 8px}
.src{margin-top:44px;font-size:30px;color:#9fb4e6}
.end{font-size:58px;font-weight:700;line-height:1.3}
"""


def _cap_size(text: str, with_chart: bool) -> str:
    n = _letters(text) + (120 if with_chart else 0)
    return "34px" if n > 300 else "37px" if n > 220 else "41px"


def _page(slide: Dict, parts: Dict, i: int, n: int) -> str:
    e = html.escape
    css = mv._css() + _CSS.replace("VAR_CAP", _cap_size(slide["say"], bool(slide.get("chart"))))
    logo = '<img src="{}">'.format(mv._LOGO.as_uri()) if mv._LOGO.exists() else ""
    if slide["kind"] == "outro":
        return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
                '<div class="outro">{}<div class="t">{}</div><div class="s">{}</div></div>'
                '</body></html>').format(css, logo, _TH_FOLLOW, _TH_FOLLOW_SUB)
    src = "{}: {}".format(_TH_SOURCE, parts["source"]["publisher"])
    if slide["kind"] == "hook":   # the first 2 seconds: the key fact big (the source is on the end slide)
        body = mv.hook_html(series(parts), slide.get("screen"), slide["say"])
    elif slide["kind"] == "end":
        body = '<div class="end">{}</div><div class="small">{}<br>{}</div>'.format(
            e(_TH_FOLLOW_SUB), e(_TH_DISCLAIMER), e(src))
    else:
        body = '<div class="pill">{}</div>{}{}<div class="cap">{}</div>'.format(
            _TH_HEAD[slide["kind"]], '<div class="hd">{}</div>'.format(e(slide["screen"])) if slide["screen"] else "",
            _chart_html(slide["chart"]) if slide.get("chart") else "", e(slide["say"]))
    bars = "".join('<i class="on"></i>' if j <= i else "<i></i>" for j in range(n))
    return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
            '<div class="top">{}</div><div class="brand">{}{}</div><div class="wrap{}">{}</div>'
            '</body></html>').format(css, bars, logo, mv._TH_BRAND, " mid", body)   # all centred


# ---------- the voice and the video ----------

def voice(says: List[str]) -> Tuple[Optional[List[np.ndarray]], Optional[str]]:
    """(each slide's voice clip, model), or (None, None): one request per paragraph,
    so each slide lasts exactly as long as its paragraph. Not the whole script in one
    request split at the pauses: some models read a "[long pause]" mark out loud, and
    without pauses the cuts land mid-sentence."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[topic_video] GEMINI_API_KEY not set; silent video")
        return None, None
    gap = np.zeros(int(mv._RATE * mv._GAP), dtype="<i2")
    clips, models = [], list(mv.TTS_MODELS)
    for text in says:
        pcm, model = mv._tts_one(key, text, models)
        if pcm is None:
            print("[topic_video] a paragraph got no voice (text-to-speech quota used up?)")
            return None, None
        models = [model] + [m for m in models if m != model]   # same voice for every slide
        clips.append(np.concatenate([mv._trim(pcm), gap]))
    return clips, models[0]


def _seconds(clips: List[np.ndarray], speed: float) -> float:
    """The video's length with these voice clips (plus the logo card and the tail)."""
    return sum(len(c) for c in clips) / mv._RATE / speed + mv._OUTRO + mv._TAIL


def _drop(slides: List[Dict], clips: Optional[List[np.ndarray]]) -> bool:
    """Leave out the next part of _DROP (and its clip); False when none is left."""
    for k in _DROP:
        for i, s in enumerate(slides):
            if s["kind"] == k:
                print("[topic_video] too long: \"{}\" left out".format(k))
                slides.pop(i)
                if clips:
                    clips.pop(i)
                return True
    return False


def caption(parts: Dict, hook: str, line: str) -> str:
    """The Reel / TikTok description: hook, date line (how a repeat is spotted), the
    headline and source, disclaimer, hashtags (max 2,200 characters, TikTok's limit)."""
    tags = ["#ข่าวการลงทุน"]
    _tags(parts.get("hashtags"), 3, tags)
    _tags(str(config.TOPIC_TAGS).split(), 5, tags)
    _tags(parts.get("hashtags_en"), 2, tags)
    lines = [hook, line, ""]
    if parts["headline"] != hook:
        lines.append("\U0001f4cc " + parts["headline"])
    if not parts.get("picked"):   # an on-demand video has it in its date line
        lines.append(_source_line(parts))
    lines += ["", "⚠️ " + _TH_DISCLAIMER, " ".join(tags[:9])]
    return "\n".join(lines)[:2200]


def _source_line(parts: Dict) -> str:
    return "\U0001f4c4 {}: \"{}\" ({})".format(_TH_SOURCE, parts["source"]["title"].replace('"', "'"),
                                             parts["source"]["publisher"])


def series(parts: Dict) -> str:
    """The video's label: TOPIC_VIDEO_SERIES for the day's video, the on-demand label otherwise."""
    return tp._TH_DEEP if parts.get("picked") else config.TOPIC_VIDEO_SERIES


def date_line(parts: Dict) -> str:
    """How a repeat is spotted (the Reel's description; TikTok's mark): the day's video
    by its label and date; an on-demand video also by its article, so another story
    that day, or the day's video, still goes up."""
    line = "{} {} | {}".format(_ICON, series(parts), ai.th_date(date.fromisoformat(parts["day"])))
    return line + "\n" + _source_line(parts) if parts.get("picked") else line


def make(parts: Dict, out: Path, with_voice: bool = True, with_ai: bool = True,
         keep_slides: bool = False) -> Dict:
    """Write the MP4 and its caption and script (.txt next to it).
    {"video", "story" (the video when it fits a Story, else None), "caption", "seconds", "voice"}."""
    parts = dict(parts, date=date.fromisoformat(parts["day"]))
    beats, pick, model = script(parts, with_ai)
    if not beats:
        raise RuntimeError("no usable text for the video")
    if not pick.get("ticker"):
        pick = dict(find_company(parts), years=pick.get("years") or 0)
        print("[topic_video] company from the hashtags: {}".format(
            "{} ({})".format(pick["company"], pick["ticker"]) if pick.get("ticker") else "none; no chart"))
    c = chart(pick, _facts(parts), chart_years(pick, _facts(parts)))
    if c:
        target = next((b for b in beats if b["kind"] == "what"), None) or \
            next((b for b in beats if b["kind"] != "hook"), None)
        if target:
            target["chart"] = c
            print("[topic_video] price chart of {} on the \"{}\" slide".format(c["symbol"], target["kind"]))
    slides = beats + [{"kind": "end", "say": _TH_END_SAY, "screen": ""}]
    while sum(_letters(s["say"]) for s in slides) > MAX_LETTERS and _drop(slides, None):
        pass
    speed = float(config.TOPIC_VIDEO_SPEED or mv.TTS_SPEED)
    old_speed, mv.TTS_SPEED = mv.TTS_SPEED, speed   # market_video.encode plays the voice at this speed
    try:
        clips, voice_model = voice([s["say"] for s in slides]) if with_voice else (None, None)
        if clips:
            while _seconds(clips, speed) > mv.STORY_MAX and _drop(slides, clips):
                pass
            print("[topic_video] voice {:.1f}s at x{} ({}, {})".format(
                sum(len(x) for x in clips) / mv._RATE / speed, speed, voice_model, mv.TTS_VOICE))
            clips = clips + [np.zeros(int(mv._RATE * mv._OUTRO * speed), dtype="<i2")]
        slides = slides + [{"kind": "outro", "say": "", "screen": ""}]
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="topic_video_") as tmp:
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
                times = [mv._OUTRO if not s["say"] else 3.0 + _letters(s["say"]) / 22.0 for s in slides]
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
    print("[topic_video] {} ({:.1f}s): {}".format(out.name, seconds, ", ".join(
        "{} {:.1f}s".format(s["kind"], t) for s, t in zip(slides, times))))
    hook = beats[0]["say"]
    line = date_line(parts)
    text = caption(parts, hook, line)
    out.with_suffix(".txt").write_text("{}\n\n--- voice-over script ({}) ---\n{}\n".format(
        text, model or "the post's own text", "\n\n".join(
            "[{}] {}{}".format(s["kind"], "<{}> ".format(s["screen"]) if s.get("screen") else "", s["say"])
            for s in slides if s["say"])), encoding="utf-8")
    return {"video": out, "story": out if seconds <= mv.STORY_MAX else None, "caption": text,
            "seconds": seconds, "voice": voice_model if with_voice else None, "line": line}


def story_up(line: str) -> Optional[bool]:
    """Whether this day's Story (posted without its Reel) is up, by its mark in Redis;
    None when Redis can't be read. False (logged) when Redis isn't set."""
    if not redis_store.is_configured():
        print("[topic_video] Upstash Redis not set; no repeat check for the Story")
        return False
    try:
        return bool(redis_store.get_json(STORY_KEY + line))
    except Exception as exc:  # noqa: BLE001
        print("[topic_video] reading the Story's mark failed ({})".format(type(exc).__name__))
        return None


def _mark_story(line: str) -> None:
    if redis_store.is_configured():
        try:
            redis_store.set_json(STORY_KEY + line, {"at": int(time.time())}, ex=40 * 86400)
        except Exception as exc:  # noqa: BLE001
            print("[topic_video] saving the Story's mark failed ({})".format(type(exc).__name__))


def load_parts(path: Path) -> Optional[Dict]:
    try:
        parts = json.loads(path.read_text(encoding="utf-8"))
        date.fromisoformat(parts["day"])
        if not (parts["headline"] and parts["what"] and parts["source"]["publisher"]):
            raise ValueError("no headline / text / source")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("[topic_video] no topic post's facts in {} ({}); no video".format(path, type(exc).__name__))
        return None
    return parts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--parts", metavar="FILE", required=True, help="the facts topic_post --save-parts wrote")
    ap.add_argument("--out", default="out/video/topic.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true", help="post even where it is already up")
    ap.add_argument("--only", choices=vp.DESTINATIONS, help="post to just one of them")
    ap.add_argument("--output", choices=tp.OUTPUTS, default=None,
                    help="all / reel_story (Reel + Story), reel, story, post (no video); "
                         "default TOPIC_OUTPUT, else all")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--no-ai", action="store_true", help="the post's own text as the script (no AI request)")
    ap.add_argument("--on-demand", action="store_true",
                    help="also tell an on-demand post (topic_post --url / --topic): Reel, Story and "
                         "TikTok, whatever the output")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        output = tp.output_mode(args.output)
    except ValueError as exc:
        print("[topic_video] {}".format(exc))
        return 1
    parts = load_parts(Path(args.parts))
    if not parts:
        return 0   # no topic post in this run (already up, or none today): nothing to tell
    picked = bool(parts.get("picked"))
    if picked and not args.on_demand:
        print("[topic_video] an on-demand post; its video only with --on-demand")
        return 0
    if output == "ig_post" and not args.only:
        print("[topic_video] output ig_post: the Instagram post only; no video")
        return 0
    if picked and args.output != "reel_story_tiktok_youtube":
        output = "all"   # the output setting is the day's post's (unless chosen for this run)
    if output == "post" and not args.only:
        print("[topic_video] output post: the day's post is the post only; no video")
        return 0
    line = date_line(parts)
    want = [args.only] if args.only else list(_WANT[output])
    print("[topic_video] \"{}\" ({}): {}".format(line.replace("\n", " / "), " + ".join(want), parts["headline"]))
    todo, failed = (want, False) if args.dry_run else vp.destinations(want, line, args.force)
    alone = "story" in todo and "reel" not in want   # a Story without its Reel: its own mark
    if alone and not (args.force or args.dry_run):
        up = story_up(line)
        if up is None or up:
            if up:
                print("[topic_video] Story: this day's Story is already up; skipped. Use --force to post again.")
            todo = [t for t in todo if t != "story"]
            failed = failed or up is None
    if not todo:
        print("[topic_video] nothing to post")
        return 1 if failed else 0
    try:
        got = make(parts, Path(args.out), with_voice=not args.no_voice, with_ai=not args.no_ai,
                   keep_slides=args.dry_run)
    except Exception as exc:  # noqa: BLE001 - AI / Chrome / ffmpeg failures: logged, then exit 1
        print("[topic_video] can't make the video: {}: {}".format(type(exc).__name__, exc))
        return 1
    print("[topic_video] video {:.0f}s ({}); Story: {}".format(
        got["seconds"], got["voice"] or "no voice", "yes" if got["story"] else "too long"))
    if args.dry_run:
        print("[topic_video] dry run; nothing posted. Description:\n" + got["caption"])
        return 0
    if not got["voice"] and not args.no_voice:
        if not args.allow_silent:
            print("[topic_video] no voice-over (text-to-speech quota used up?); nothing posted. "
                  "--allow-silent posts it anyway.")
            return 1
        print("[topic_video] no voice-over; posting it silent")
    done = []
    failed = vp.publish(todo, got, line, done) or failed
    if alone and "story" in done:
        _mark_story(line)
    if done and output in tp.VIDEO_ONLY and not picked:
        tp.remember_title(parts["source"]["title"])   # no text post on the Page tells it was posted
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
