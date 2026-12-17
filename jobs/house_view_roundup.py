"""House view roundup, a long video: the big firms' market outlooks posted lately (jobs/house_view_post.py,
Tuesday and Friday) brought together in one 5-10 minute video in Thai (1920x1080): where the firms agree,
each firm's main view and forecasts, their S&P 500 targets side by side, where they differ, the risks they
share and what it means for Thai investors. Posted to YouTube's main Videos tab (not Shorts) and as a normal
video of the Facebook Page, then a Threads post with its link, and a vertical teaser (Short, Reel, TikTok:
the opening, then "watch the full clip"). HOUSE_ROUNDUP_DESTINATIONS picks them (all by default; leave out
short / reel / tiktok for no teaser).

Run by .github/workflows/house_view_post.yml after the Friday post. It makes a roundup only when one is due:
on a Friday, HOUSE_ROUNDUP_GAP_DAYS (25) after the last roundup, with at least HOUSE_ROUNDUP_MIN (3)
outlooks posted since then (within HOUSE_ROUNDUP_DAYS, 40). So it comes about monthly in the outlook seasons
(mid-November to January, June to July) and skips the quiet months. --now makes one anyway.

The source: the checked summary of each outlook posted (house_view:summaries in Upstash Redis, kept by the
post): every line passed the post's checks, so every number in it is the firm's own. An outlook posted
before the summaries were kept is read and summed up again (house_view_post.summarize, with the same checks)
and its summary kept (also in a dry run: it is a cache of checked data); when that fails, its forecast lines
alone. One Gemini request writes the narration from the summaries: every forecast named as its firm's view,
never the channel's; a phrase with a number that isn't in them, or an advice word, is left out. The slides
(the firms, each firm's forecasts, the S&P 500 targets as bars) are drawn by the code. The voice is edge-tts
(no Gemini TTS quota); slides as jobs/proof_long_video.py's, the chapter cards, end card and encoding
jobs/weekly_video.py's.

Each roundup goes up once: a mark in Upstash Redis (MARK_KEY: its day, the outlooks in it, each destination
it reached); a rerun that day posts only where it isn't up yet.

Usage:
    python -m jobs.house_view_roundup                         # make and post it when one is due
    python -m jobs.house_view_roundup --dry-run --now         # make it now, don't upload
    python -m jobs.house_view_roundup --dry-run --now --max-scenes 5
    python -m jobs.house_view_roundup --list                  # the outlooks a roundup would take
"""
import argparse
import html
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests

from . import ai_news as ai, config, fb_post as fbp, house_view_post as hv, market_video as mv, redis_store
from . import proof_long_video as pl, proof_post as pp, story_video as sv, video_post as vp
from . import weekly_video as wv, youtube_post as yt

WHO = "house_view_roundup"
MARK_KEY = "stock-screener:house-roundup"   # {"day", "keys", "done": {dest: {"id", "url", "at"}}}
DESTS = ["youtube", "facebook", "threads", "short", "reel", "tiktok", "instagram"]
TEASER_DESTS = wv.TEASER_DESTS
_TIKTOK_PREFIX = "house-roundup:"   # + the day: TikTok's repeat mark
_ICON = "\U0001f3ac"                         # clapper: the date line of the video's texts
_FRIDAY = 4
_MAX_FIRMS = 8

# (key, chapter heading)
SECTIONS = [
    ("open", "ภาพรวมมุมมองล่าสุด"),                       # "the latest views at a glance"
    ("agree", "ประเด็นที่สถาบันเห็นตรงกัน"),               # "where the firms agree"
    ("firms", "มุมมองรายสถาบัน"),                          # "firm by firm"
    ("targets", "เป้าหมาย S&P 500"),                       # "S&P 500 targets"
    ("differ", "ประเด็นที่มองต่างกัน"),                     # "where they differ"
    ("risks", "ความเสี่ยงที่ต้องติดตาม"),                    # "risks to watch"
    ("for_us", "นัยต่อนักลงทุนไทย"),                        # "for Thai investors"
    ("close", "สรุปส่งท้าย"),                              # "wrap-up"
]
_HEAD = dict(SECTIONS)
_TH_PILL = "สรุปมุมมองสถาบันการเงินโลก"                      # "global firms' views, summed up"
_TH_FROM = "จาก {} สถาบันการเงินระดับโลก"                     # "from N global firms"
_TH_FIRM_N = "สถาบันที่ {} จาก {}"                            # "firm {} of {}"
_TH_RISK = "ความเสี่ยง: "                                       # "risk: "
_TH_TARGETS = "เป้าหมาย S&P 500 ตามรายงานของแต่ละสถาบัน"       # "each firm's S&P 500 target"
_TH_NOTE = "สรุปจากรายงานของแต่ละสถาบัน เป็นมุมมองของสถาบันนั้น ไม่ใช่ความเห็นของช่อง"  # "their views, not the channel's"
_TH_ASK = "ชวนคุย"
_TH_SUM = "สรุปสั้น ๆ"
_TH_FOLLOW_SUB = "สรุปมุมมองตลาดจากสถาบันการเงินชั้นนำของโลกเป็นภาษาไทย"
_TH_TEASER_SAY = ("มุมมองของแต่ละสถาบัน จุดที่เห็นต่าง และความเสี่ยงที่ต้องระวัง "
                  "ดูคลิปเต็มได้ที่ช่องลงทุนยังไงครับ")   # "each firm, where they differ, the risks: the full clip"
_TH_END_SAY = ("ทั้งหมดนี้คือสรุปมุมมองตลาดจากสถาบันการเงินระดับโลก ซึ่งเป็นมุมมองของแต่ละสถาบัน ไม่ใช่คำแนะนำการลงทุน "
               "ถ้าชอบคลิปแบบนี้ กดติดตามช่องลงทุนยังไงไว้ได้เลยครับ แล้วพบกันใหม่ครับ")


def _log(msg: str) -> None:
    print("[{}] {}".format(WHO, msg), flush=True)


# ---------- which outlooks ----------

def mark() -> Dict:
    got = redis_store.get_json(MARK_KEY) if redis_store.is_configured() else None
    return got if isinstance(got, dict) else {}


def last_roundup(m: Dict) -> Optional[date]:
    """The day of the last roundup that went up somewhere."""
    try:
        return date.fromisoformat(m["day"]) if m.get("done") else None
    except (KeyError, ValueError):
        return None


def window(day: date, m: Dict) -> List[Dict]:
    """The outlooks posted since the last roundup (within HOUSE_ROUNDUP_DAYS), newest last, one per document:
    house_view_post's memory entries."""
    since = day - timedelta(days=config.HOUSE_ROUNDUP_DAYS)
    last = last_roundup(m)
    if last and last != day:
        since = max(since, last + timedelta(days=1))
    out, seen = [], set()
    for e in hv.posted() or []:
        try:
            when = date.fromisoformat(e.get("day") or "")
        except ValueError:
            continue
        key = hv.qs._doc_key(e.get("url") or "")
        if e.get("skipped") or not (since <= when <= day) or key in seen:
            continue
        seen.add(key)
        out.append(e)
    return out[-_MAX_FIRMS:]


def due(day: date, m: Dict, outlooks: List[Dict]) -> str:
    """Why no roundup today ("" when one is due)."""
    if day.weekday() != _FRIDAY:
        return "roundups are made on Fridays"
    last = last_roundup(m)
    if last == day:
        return ""   # today's roundup: a rerun posts where it isn't up
    if last and (day - last).days < config.HOUSE_ROUNDUP_GAP_DAYS:
        return "the last roundup was {} ({} days ago, at least {})".format(
            last, (day - last).days, config.HOUSE_ROUNDUP_GAP_DAYS)
    if len(outlooks) < config.HOUSE_ROUNDUP_MIN:
        return "{} outlook(s) since the last roundup (at least {})".format(len(outlooks), config.HOUSE_ROUNDUP_MIN)
    return ""


def gather(outlooks: List[Dict]) -> List[Dict]:
    """The summaries of the outlooks: kept ones, else summed up again and kept, else the forecast lines alone."""
    kept = {s.get("key"): s for s in hv.summaries()}
    firms = {f["id"]: f for f in hv.firms()}
    out = []
    for e in outlooks:
        key = hv.qs._doc_key(e.get("url") or "")
        s = kept.get(key)
        f = firms.get(e.get("firm"))
        if not s and f:
            s = resummarize(f, e)
        if s and not s.get("sp500") and (e.get("sp500") or {}).get("target"):
            s = dict(s, sp500=e["sp500"]["target"])   # checked when the post went out
        if not s:
            name = (f or {}).get("name") or e.get("firm") or ""
            s = {"key": key, "firm": e.get("firm"), "name": name, "short": (f or {}).get("short") or name,
                 "url": e.get("url") or "", "title": e.get("title") or "", "label": "", "day": e.get("day"),
                 "headline": "", "view": "", "shift": "", "figures": e.get("figures") or [], "calls": [],
                 "position": [], "risks": [], "for_us": "",
                 "sp500": (e.get("sp500") or {}).get("target") or ""}
            _log("{}: no summary; its forecast lines only".format(s["short"]))
        out.append(s)
    return out


def resummarize(f: Dict, e: Dict) -> Optional[Dict]:
    """An outlook posted before the summaries were kept: read and summed up again with the post's checks, then
    kept; None when that fails."""
    url = e.get("url") or ""
    try:
        text = hv.read(url)
    except (requests.RequestException, RuntimeError, ValueError) as exc:
        _log("{}: can't be read again ({})".format(f["short"], exc))
        return None
    when = date.fromisoformat(e["day"])
    want = hv.outlook_year(when)
    year = e.get("year") or want
    base = {str(want), str(want + 1), str(year)}   # the years the post allowed (house_view_post.main)
    _log("{}: summing up again ({} characters)".format(f["short"], len(text)))
    got, why = hv.summarize(f, {"url": url, "title": e.get("title") or ""}, text, base)
    if not got:
        _log("{}: no usable summary ({})".format(f["short"], why or "no answer"))
        return None
    per = hv.period_of(e.get("horizon") or "year", year, when)
    s = hv.summary_of(f, {"url": url, "title": e.get("title") or ""}, per, got, when)
    hv.keep_summary(s)
    return s


# ---------- the facts ----------

def facts_text(firms: List[Dict]) -> str:
    """The summaries as the AI reads them (every number it may say is here)."""
    out = ["OUTLOOKS (numbered; each line is the firm's own view, checked against its report):"]
    for i, s in enumerate(firms, 1):
        out += ["", "[{}] {} - \"{}\"{}".format(i, s["name"], s["title"], " - " + s["label"] if s.get("label") else "")]
        for k in ("headline", "view", "shift"):
            if s.get(k):
                out.append("{}: {}".format(k, s[k]))
        out += ["forecast: " + x for x in s.get("figures") or []]
        out += ["call ({}): {}".format(c.get("topic"), c.get("th")) for c in s.get("calls") or []]
        out += ["positioning: " + x for x in s.get("position") or []]
        out += ["risk: " + x for x in s.get("risks") or []]
        if s.get("sp500"):
            out.append("S&P 500 target: " + s["sp500"])
    return "\n".join(out)


def targets(firms: List[Dict]) -> List[Tuple[str, str, float]]:
    """(firm, target as written, value) of the firms that give an S&P 500 target."""
    out = []
    for s in firms:
        t = str(s.get("sp500") or "")
        try:
            out.append((s["short"], t, float(t.replace(",", ""))))
        except ValueError:
            continue
    return out


PROMPT = """You are the writer of "ลงทุนยังไง" (How To Invest), a Thai YouTube channel. Write the narration of a
long video that brings together the market outlooks of big global firms published lately, about {letters:,}
letters of Thai in all (6-8 minutes spoken), for serious Thai investors: calm, precise, like a strategist
comparing the houses' views.

{facts}

Return JSON:
{{"title": "YouTube title, max 90 characters, Thai: the firms' shared big theme and the period (e.g. ปี 2027); no clickbait, no emoji",
  "thumb": "3-6 Thai words for the thumbnail: the shared big theme",
  "summary": "2-3 Thai sentences for the description",
  "open": ["the firms' shared big theme in one striking sentence with a key forecast of one firm (named)", "which firms this video covers and what it compares"],
  "agree": {{"lines": ["3-5 short lines for the screen, max 45 letters each: the themes most firms share"], "say": ["1-2 scenes"]}},
  "firms": [{{"id": 1, "view": "...", "calls": "..."}}, ...],
  "targets": ["one scene comparing the S&P 500 targets, only when two or more firms give one; else an empty list"],
  "differ": {{"lines": ["2-4 short lines, max 45 letters each: where the firms' views differ, each naming the firms"], "say": ["1-2 scenes"]}},
  "risks": {{"lines": ["3-4 short lines, max 45 letters each: the risks several firms name"], "say": ["1 scene"]}},
  "for_us": {{"lines": ["2-3 short lines, max 45 letters each: what Thai investors can take from them"], "say": ["1-2 scenes"]}},
  "close": ["the big picture in two sentences, then one open question for the comments"],
  "question": "that question alone",
  "tags": ["5-8 Thai or English YouTube tags about these outlooks"]}}

Rules:
- Each "say", each "view" and "calls", and each string of open / targets / close, is one scene read aloud:
  150-450 letters of natural spoken Thai, with linking words between scenes so the whole video flows like one
  story.
- firms: one entry per OUTLOOK ("id" = its number), in the order given; "view": the firm's central view and
  its key forecasts with their numbers; "calls": its calls and positioning, and the risks it names. Name the
  firm, never read the report's English title aloud.
- Every forecast, call and number is the firm's view: always name the firm ("Goldman Sachs คาดว่า...",
  "ตามมุมมองของ BlackRock"); never state a forecast as fact or as the channel's view. Write the firms' names
  in English as given.
- agree / differ: only what the OUTLOOKS say; a theme "most firms share" only when at least two say it.
- for_us: what an investor in Thailand can take from the outlooks (the baht, foreign fund flows, exports,
  energy prices), and how to use them: one base case among many, which can change.
- Numbers: only numbers in the OUTLOOKS, written the same way; never compute one of your own (no averages,
  no gaps between targets). Digits, not words; "%" spoken as "เปอร์เซ็นต์".
- No buy / sell / hold, no advice of the channel, no market timing, no named single stocks or funds.
- The first scene of "open" starts straight with the shared theme (the first seconds of the video): no
  greeting, no "สวัสดี", no "ยินดีต้อนรับ", no channel name. No greetings in later scenes either. No emoji, no
  markdown. Plain standard Thai; check the spelling of every word."""


def write_script(firms: List[Dict], letters: int) -> Optional[Dict]:
    raw, model = sv._gemini(PROMPT.format(letters=letters, facts=facts_text(firms)))
    if not isinstance(raw, dict):
        return None
    raw["model"] = model
    return raw


# ---------- the slides ----------

_CSS = (
    ".big{font-size:84px;font-weight:700;line-height:1.18;margin-top:30px;text-wrap:balance}"
    ".chips{display:flex;flex-wrap:wrap;gap:18px;margin-top:44px}"
    ".chip{font-size:38px;font-weight:600;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.16);"
    "border-radius:20px;padding:12px 26px}"
    ".fn{font-size:84px;font-weight:700;color:#ffd43b;line-height:1.1;margin-top:26px}"
    ".lb{font-size:34px;color:#c6d3f5;margin-top:8px}"
    ".hd{font-size:46px;font-weight:600;line-height:1.32;margin-top:26px;text-wrap:balance}"
    ".tg{display:flex;flex-direction:column;gap:26px;margin-top:40px}"
    ".tr{display:grid;grid-template-columns:460px 1fr 220px;align-items:center;column-gap:30px;font-size:44px}"
    ".tr .n{font-weight:600}.tr .v{font-weight:700;text-align:right;color:#ffd43b}"
    ".tr .b{height:34px;border-radius:17px;background:rgba(255,255,255,.08);overflow:hidden}"
    ".tr .b i{display:block;height:100%;border-radius:17px;background:linear-gradient(90deg,#2563eb,#60a5fa)}"
)


# the slides at phone width (the teaser's, wv.tall_page): a narrower firm column of the targets
_TALL_CSS = ".tr{grid-template-columns:330px 1fr 190px!important;column-gap:22px!important;font-size:40px!important}"


def _page(body: str, fs: str = "36px") -> str:
    return pl._page(body, mid=True, fs=fs, css=_CSS)


def period_text(firms: List[Dict]) -> str:
    labels = [s["label"] for s in firms if s.get("label")]
    return max(set(labels), key=labels.count) if labels else ""


def open_slide(firms: List[Dict]) -> str:
    e = html.escape
    head = " ".join(x for x in (period_text(firms), _TH_FROM.format(len(firms))) if x)
    return _page('<div class="pill">{}</div><div class="big">{}</div><div class="chips">{}</div>'.format(
        e(_TH_PILL), e(head), "".join('<div class="chip">{}</div>'.format(e(s["short"])) for s in firms)))


def lines_slide(heading: str, lines: List[str]) -> str:
    return pl.list_slide(heading, lines)


def firm_slide(k: int, n: int, s: Dict, part: int = 0) -> str:
    """Part 0: the firm's headline and forecasts; part 1: its calls and the risks it names."""
    e = html.escape
    calls = []
    for c in s.get("calls") or []:
        text, topic = c.get("short") or c.get("th") or "", c.get("topic") or ""
        if text:   # "topic: call", unless the call names its topic already
            calls.append(text if not topic or topic.lower() in text.lower() else "{}: {}".format(topic, text))
    figures = list(s.get("figures") or [])
    if part == 0:
        head = s.get("headline") or s.get("view") or ""
        rows = (figures or calls)[:3]
    else:
        head = ""
        rows = (calls or s.get("position") or figures)[:3] + [_TH_RISK + x for x in (s.get("risks") or [])[:2]]
        rows = rows[:4]
    items = "".join('<div class="li{}">{}</div>'.format(" on" if part == 0 or not x.startswith(_TH_RISK) else "",
                                                      e(pl._nb(x))) for x in rows)
    return _page('<div class="fn">{}</div><div class="lb">{}</div>{}'
                 '<div class="list" style="flex:none;margin-top:30px">{}</div>'.format(
                     e(s["short"]), e(" · ".join(x for x in (_TH_FIRM_N.format(k, n), s.get("label")) if x)),
                     '<div class="hd">{}</div>'.format(e(pl._nb(head))) if head else "", items),
                 fs="32px")


def targets_slide(ts: List[Tuple[str, str, float]]) -> str:
    """The targets as bars from a common floor (80% of the lowest), so the differences show."""
    e = html.escape
    lo, hi = min(v for _, _, v in ts) * 0.8, max(v for _, _, v in ts)
    rows = "".join('<div class="tr"><div class="n">{}</div><div class="b"><i style="width:{:.0f}%"></i></div>'
                   '<div class="v">{}</div></div>'.format(e(n), max(6, 100 * (v - lo) / ((hi - lo) or 1)), e(t))
                   for n, t, v in sorted(ts, key=lambda x: -x[2]))
    return _page('<div class="t">{}</div><div class="tg">{}</div>'.format(e(_TH_TARGETS), rows))


def close_slide(firms: List[Dict], summary: str, question: str) -> str:
    e = html.escape
    ask = '<div class="ask"><div class="k">{}</div><div class="a">{}</div></div>'.format(e(_TH_ASK), e(question)) \
        if question else ""
    return _page('<div class="t">{}</div><div class="ans"><div class="k">{}</div><div class="a">{}</div></div>{}'.format(
        e(" ".join(x for x in (_TH_PILL, period_text(firms)) if x)), e(_TH_SUM), e(summary or _TH_NOTE), ask))


# ---------- the scenes ----------

def _ungarbled(say: str) -> str:
    """The narration without the phrases (space-separated) that have letters of another script or stray Latin
    letters inside a Thai word ("ข้างונ"): lighter models slip them in."""
    keep = []
    for phrase in say.split(" "):
        if ai._FOREIGN_SCRIPT.search(phrase) or ai._LATIN_IN_THAI.search(phrase):
            _log("left out (garbled): " + phrase)
        else:
            keep.append(phrase)
    return " ".join(keep)


def build_scenes(raw: Dict, firms: List[Dict]) -> List[Dict]:
    allowed = sv.allowed_numbers(facts_text(firms))
    ts = targets(firms)
    question = sv._clean(raw.get("question"))
    if question and sv.bad_numbers(question, allowed):
        question = ""
    summary = sv._clean(raw.get("summary"))
    if summary and sv.bad_numbers(summary, allowed):
        summary = ""
    scenes: List[Dict] = []

    def add(ci: int, say, slide: str) -> None:
        say = pl._no_advice(sv.check_say(_ungarbled(sv._clean(say)), allowed))
        if sv._letters(say) >= 20:
            scenes.append({"type": "say", "chapter": ci, "heading": SECTIONS[ci][1], "say": say, "slide": slide})

    def screen(block) -> Tuple[List[str], List]:
        block = block if isinstance(block, dict) else {}
        lines = [sv._clean(x) for x in pl._list(block.get("lines")) if isinstance(x, str)]
        return [x for x in lines if x and not sv.bad_numbers(x, allowed)][:5], pl._list(block.get("say"))

    for ci, (key, heading) in enumerate(SECTIONS):
        first = len(scenes)
        if key == "open":
            for say in pl._list(raw.get("open"))[:2]:
                add(ci, say, open_slide(firms))
        elif key in ("agree", "differ", "risks", "for_us"):
            lines, says = screen(raw.get(key))
            if lines:
                for say in says[:1 if key == "risks" else 2]:
                    add(ci, say, lines_slide(heading, lines))
        elif key == "firms":
            seen = set()
            for x in pl._list(raw.get("firms")):
                try:
                    i = int(x.get("id")) if isinstance(x, dict) else 0
                except (TypeError, ValueError):
                    i = 0
                if 1 <= i <= len(firms) and i not in seen:
                    seen.add(i)
                    add(ci, x.get("view") or x.get("say"), firm_slide(len(seen), len(firms), firms[i - 1], 0))
                    add(ci, x.get("calls"), firm_slide(len(seen), len(firms), firms[i - 1], 1))
        elif key == "targets" and len(ts) >= 2:
            for say in pl._list(raw.get("targets"))[:1]:
                add(ci, say, targets_slide(ts))
        elif key == "close":
            for say in pl._list(raw.get("close"))[:2]:
                add(ci, say, close_slide(firms, summary, question))
        if len(scenes) > first and ci > 0:
            scenes.insert(first, {"type": "card", "chapter": ci, "heading": heading, "say": ""})
    last = scenes[-1]["chapter"] if scenes else 0
    scenes.append({"type": "end", "chapter": last, "heading": scenes[-1]["heading"] if scenes else "",
                   "say": _TH_END_SAY})
    return scenes


# ---------- the texts ----------

def month_text(day: date) -> str:
    return "{} {}".format(pp._TH_MONTH[day.month - 1], day.year + 543)


def date_line(day: date) -> str:
    """"🎬 <HOUSE_ROUNDUP_SERIES> | <month>": in the description and the Threads post, so the stats report
    sorts them into this series."""
    return "{} {} | {}".format(_ICON, config.HOUSE_ROUNDUP_SERIES, month_text(day))


def video_title(raw: Dict, firms: List[Dict], allowed: set) -> str:
    t = sv._clean(raw.get("title"))
    if not t or len(t) > 100 or sv.bad_numbers(t, allowed):
        t = " ".join(x for x in (_TH_PILL, period_text(firms), _TH_FROM.format(len(firms))) if x)
    return t


def video_tags(raw: Dict) -> List[str]:
    out, size = [], 0
    for t in [sv._clean(x) for x in (raw.get("tags") or []) if isinstance(x, str)] \
            + str(config.HOUSE_ROUNDUP_TAGS).split(","):
        t = t.strip().lstrip("#").replace("<", "").replace(">", "")
        if t and t.lower() not in (x.lower() for x in out) and size + len(t) + 1 <= 450:
            out.append(t)
            size += len(t) + 1
    return out


def description(raw: Dict, scenes: List[Dict], firms: List[Dict], day: date, tags: List[str], question: str,
                summary: str) -> str:
    lines = [summary, "", date_line(day), "", wv._TH_CONTENTS]
    lines += ["{} {}".format(sv._stamp(t), h) for t, h in sv.chapters(scenes)]
    lines += [""] + (["\U0001f4ac " + question, ""] if question else [])
    lines.append("{}:".format(wv._TH_SOURCES))
    lines += ["• {}, \"{}\" {}".format(s["name"], ai._cut(s["title"], 100), s["url"]) for s in firms]
    lines += ["", "\U0001f4dd " + _TH_NOTE, "⚠️ " + wv._TH_DISCLAIMER, sv.hashtags(tags)]
    return "\n".join(lines)


def threads_text(got: Dict, day: date, link: str) -> str:
    watch = "▶️ {} {}".format(wv._TH_WATCH_FULL.format(max(1, round(got["seconds"] / 60))), link) if link else ""
    body = "\n\n".join(x for x in ("\U0001f3ac " + got["title"], got["summary"], watch,
                                   "\U0001f4d1 " + got["inside"], date_line(day)) if x)
    topic = ai.topic_tag(config.HOUSE_THREADS_TOPIC)
    tags = [x for x in ("#" + pl._TAG_DROP.sub("", t) for t in got["tags"][:4]) if len(x) > 1]
    keep = "\n\n".join(x for x in (watch, date_line(day)) if x)
    if ai._tlen(body) > ai._THREADS_MAX - 40:
        body = ai._cut("\U0001f3ac " + got["title"] + "\n\n" + got["summary"],
                       ai._THREADS_MAX - 44 - ai._tlen(keep)) + "\n\n" + keep
    return ai.tag_line(body, ([topic] if topic else []) + tags)


# ---------- the thumbnail ----------

def _firm_row(s: Dict) -> str:
    """A firm in the thumbnail's box: its name and first forecast's value, the forecast's label below."""
    e = html.escape
    label, _, value = (s.get("figures") or [""])[0].rpartition(": ")
    if not label or len(value) > 14:
        return '<div class="r"><span>{}</span></div>'.format(e(s["short"]))
    return '<div class="r f"><div class="nv"><span>{}</span><b>{}</b></div><em>{}</em></div>'.format(
        e(s["short"]), e(value), e(pl._nb(label)))


def thumbnail_page(text: str, firms: List[Dict]) -> str:
    """1280x720: the series pill and the shared theme big on the left; the firms (and their S&P 500 targets,
    when two or more give one) in a box on the right."""
    e = html.escape
    ts = targets(firms)
    n = sv._letters(text)
    size = 72 if n > 40 else 88 if n > 26 else 104
    if len(ts) >= 2:
        rows = "".join('<div class="r"><span>{}</span><b>{}</b></div>'.format(e(f), e(t))
                       for f, t, _ in sorted(ts, key=lambda x: -x[2])[:5])
        box = '<div class="k">เป้า S&amp;P 500</div>{}'.format(rows)
    else:
        box = '<div class="k">{}</div>{}'.format(e(_TH_FROM.format(len(firms))), "".join(
            _firm_row(s) for s in firms[:5]))
    return sv._page(
        '<div class="p">{}</div><div class="t" style="font-size:{}px">{}</div><div class="bx">{}</div>'
        '<div class="br">{}</div>'.format(e(_TH_PILL), size, e(pl._nb(text)), box, e(sv._TH_BRAND)),
        "body{" + sv._GRADIENT + "}"
        ".p{position:absolute;left:48px;top:44px;font-size:34px;font-weight:700;color:#081633;background:#ffd43b;"
        "border-radius:14px;padding:0 20px}"
        ".t{position:absolute;left:48px;top:150px;width:620px;font-weight:700;line-height:1.16;color:#fff;"
        "text-shadow:0 6px 24px rgba(0,0,0,.6)}"
        ".bx{position:absolute;right:40px;top:44px;width:500px;background:rgba(255,255,255,.06);"
        "border:1px solid rgba(255,255,255,.14);border-radius:28px;padding:24px 30px}"
        ".bx .k{font-size:30px;color:#c6d3f5;margin-bottom:10px}"
        ".bx .r{display:flex;justify-content:space-between;align-items:baseline;padding:8px 0;"
        "border-bottom:1px solid rgba(255,255,255,.1);font-size:30px;font-weight:600}"
        ".bx .r b{font-size:44px;color:#ffd43b}"
        ".bx .r.f{flex-direction:column;align-items:stretch;gap:0}"
        ".bx .nv{display:flex;justify-content:space-between;align-items:baseline;gap:16px}"
        ".bx .nv span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}"
        ".bx .nv b{font-size:40px;color:#ffd43b;white-space:nowrap}"
        ".bx .r.f em{font-style:normal;font-size:22px;font-weight:400;color:#c6d3f5;white-space:nowrap;"
        "overflow:hidden;text-overflow:ellipsis}"
        ".br{position:absolute;left:48px;bottom:26px;font-size:26px;color:#9fb4e6}", w=1280, h=720)


def thumbnail(raw: Dict, firms: List[Dict], allowed: set, png: Path, jpg: Path) -> None:
    text = sv._clean(raw.get("thumb"))
    if not text or sv.bad_numbers(text, allowed):
        text = " ".join(x for x in (_TH_PILL, period_text(firms)) if x)
    sv._shoot((thumbnail_page(text, firms), png, 1280, 720, 1, False))
    subprocess.run([mv._ffmpeg(), "-y", "-v", "error", "-i", str(png), "-q:v", "3", str(jpg)], check=True)


# ---------- the job ----------

def make(firms: List[Dict], day: date, out: Path, max_scenes: int = 0, teaser: bool = False) -> Optional[Dict]:
    """Write the video, its thumbnail (.jpg) and texts (.txt) next to `out`, and the vertical teaser
    (<out>_teaser.mp4) when `teaser`; {"title", "description", "summary", "tags", "thumb", "seconds",
    "inside", "teaser", "teaser_seconds"} or None when the script failed."""
    raw = write_script(firms, config.HOUSE_ROUNDUP_LETTERS)
    if not raw:
        _log("no script from Gemini; nothing made")
        return None
    allowed = sv.allowed_numbers(facts_text(firms))
    scenes = build_scenes(raw, firms)
    if max_scenes:
        scenes = scenes[:max_scenes] + scenes[-1:]
    _log("script by {}: {} scenes, {:,} letters of narration".format(
        raw.get("model"), len(scenes), sum(sv._letters(s["say"]) for s in scenes)))
    thumb = out.with_suffix(".jpg")
    out.parent.mkdir(parents=True, exist_ok=True)
    short, short_len = None, 0.0
    with tempfile.TemporaryDirectory(prefix="house_roundup_") as tmp:
        folder = Path(tmp)
        sv.voice(scenes, folder)
        if not max_scenes:
            wv.fit_length(scenes, config.HOUSE_ROUNDUP_MIN_SECONDS, config.HOUSE_ROUNDUP_MAX_SECONDS)
        seconds = wv.encode(scenes, folder, out, _TH_FOLLOW_SUB)
        if teaser:
            short = out.with_name(out.stem + "_teaser.mp4")
            head = " ".join(x for x in (_TH_PILL, period_text(firms)) if x)
            short_len = wv.slide_teaser(scenes, folder, short, head, _TH_TEASER_SAY, max(1, round(seconds / 60)),
                                        " · ".join(h for _, h in sv.chapters(scenes)[1:5]),
                                        [k for k, _ in SECTIONS].index("agree"), _TALL_CSS)
        thumbnail(raw, firms, allowed, folder / "thumb.png", thumb)
    question = sv._clean(raw.get("question"))
    question = "" if question and sv.bad_numbers(question, allowed) else question
    summary = sv._clean(raw.get("summary"))
    summary = "" if summary and sv.bad_numbers(summary, allowed) else summary
    tags = video_tags(raw)
    got = {"title": video_title(raw, firms, allowed), "summary": summary, "tags": tags, "thumb": thumb,
           "description": description(raw, scenes, firms, day, tags, question, summary), "seconds": seconds,
           "inside": " · ".join(h for _, h in sv.chapters(scenes)[1:-1])}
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


def _save(day: str, keys: List[str], dest: str, vid: str, url: str) -> None:
    m = mark()
    if m.get("day") != day:
        m = {"day": day, "keys": keys, "done": {}}
    m.setdefault("done", {})[dest] = {"id": vid, "url": url, "at": int(time.time())}
    redis_store.set_json(MARK_KEY, m)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="out/video/house_roundup.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="make the video, don't upload it")
    ap.add_argument("--now", action="store_true", help="make a roundup even when none is due")
    ap.add_argument("--force", action="store_true", help="upload even where today's roundup is already up")
    ap.add_argument("--only", help="comma-separated destinations: " + ",".join(DESTS))
    ap.add_argument("--privacy", choices=["public", "unlisted", "private"], help="YouTube privacy for this run")
    ap.add_argument("--max-scenes", type=int, default=0, help="a short test cut: the first N scenes + the end")
    ap.add_argument("--teaser", action="store_true", help="also the vertical teaser (short, reel, tiktok)")
    ap.add_argument("--date", help="the day (Thai date, YYYY-MM-DD); default: today")
    ap.add_argument("--list", action="store_true", help="show the outlooks a roundup would take, and if one is due")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    day = date.fromisoformat(args.date) if args.date else datetime.now(wv.TH_TZ).date()
    try:
        m = mark()
    except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
        _log("can't read the mark ({}); nothing made, so nothing is posted twice".format(exc))
        return 1
    outlooks = window(day, m)
    why = due(day, m, outlooks)
    if args.list:
        print("last roundup: {}; due today: {}".format(last_roundup(m) or "never", why or "yes"))
        for e in outlooks:
            print("  {} {:<15} {}".format(e.get("day"), e.get("firm"), (e.get("title") or "")[:70]))
        return 0
    if why and not args.now:
        _log("no roundup today: {}".format(why))
        return 0
    if len(outlooks) < 2:
        _log("{} outlook(s) to bring together; a roundup needs at least 2".format(len(outlooks)))
        return 0
    want = [d.strip() for d in (args.only or config.HOUSE_ROUNDUP_DESTINATIONS).split(",") if d.strip() in DESTS]
    if args.teaser:
        want += [d for d in TEASER_DESTS if d not in want]
    up = (m.get("done") or {}) if m.get("day") == day.isoformat() else {}
    todo = []
    if not args.dry_run:
        for d in want:
            reason = wv._ready(d)
            if d in up and not args.force:
                _log("{}: today's roundup is up already ({}); --force to post again".format(d, up[d].get("url")))
            elif reason:
                _log("{}: skipped ({})".format(d, reason))
            else:
                todo.append(d)
        if not todo:
            _log("nothing to post")
            return 0
    clip = any(d in TEASER_DESTS for d in (want if args.dry_run else todo))
    firms = gather(outlooks)
    _log("{} outlooks: {}".format(len(firms), ", ".join(s["short"] for s in firms)))
    out = Path(args.out)
    try:
        got = make(firms, day, out, args.max_scenes, teaser=clip)
    except RuntimeError as exc:
        _log(str(exc))
        return 1
    if not got:
        return 1
    if args.dry_run:
        _log("dry run; nothing posted. Title: {}".format(got["title"]))
        return 0

    privacy = args.privacy or config.HOUSE_ROUNDUP_PRIVACY or None
    links = {d: (up.get(d) or {}).get("url") or "" for d in ("youtube", "facebook")}
    keys = [s["key"] for s in firms]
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
            _save(day.isoformat(), keys, dest, vid, url)
        except (redis_store.RedisError, requests.RequestException) as exc:
            _log("{}: up, but its mark failed ({}); rerun with --only for the others".format(dest, exc))
        _log("{}: {}".format(dest, url))

    def youtube():
        vid = yt.upload_video(out, got["title"], got["description"], got["tags"], privacy=privacy)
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

    clips = wv.teaser_posts(got, date_line(day), links, privacy, _TIKTOK_PREFIX + day.isoformat(), None)
    for dest, fn in [("youtube", youtube), ("facebook", facebook), ("threads", threads)] + list(clips.items()):
        if dest in todo:
            post(dest, fn)
    if failed:
        _log("failed: {}; a rerun posts only where it isn't up".format(", ".join(failed)))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
