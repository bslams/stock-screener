"""Weekly long video: the story of a famous market crash, told in Thai (8-10
minutes, 1920x1080), posted to YouTube's main Videos tab (not Shorts) and as a
normal video of the Facebook Page; plus a vertical teaser of it (1080x1920, up to
STORY_TEASER_SECONDS: the opening, the chart, "watch the full story") as a
YouTube Short, a Facebook Reel, on TikTok and an Instagram Reel. STORY_DESTINATIONS picks them.

Run by .github/workflows/story_post.yml once a week. Each run tells the next
story of jobs/crash_stories.json that isn't up yet (a mark in Upstash Redis, with
each destination it reached; a rerun with --story posts only the missing ones).

How a video is made, all with free services:
  - the script: Gemini (GEMINI_API_KEY), chapter by chapter, scene by scene. Its
    numbers must come from the story's checked facts or from the chart's data;
    a phrase with any other number is left out. A script that comes out short
    gets more scenes: deeper explanations of the same facts and chart data and
    of the financial terms (nothing new is made up), so every video is 8-10 minutes.
  - the chart: the index around the crash, from Yahoo Finance daily closes (real
    peak, low and fall).
  - the voice: Microsoft Edge's Thai neural voice (edge-tts, no key; STORY_VOICE).
    Not Gemini TTS: its 10 free requests a day go to the Shorts.
  - the pictures: freely licensed photos from Wikimedia Commons and Openverse (no
    key) and Pixabay (PIXABAY_API_KEY, optional); each credited on screen. Never
    images from a web search. Nothing unsafe or gloomy: a word filter (_unsafe), then
    Gemini looks at them (vet_pictures). A person only on photos sure to show them
    (person_photos); one with no free photo anywhere gets a name card (person_card).
    A company: its own logo opens the video and is on the thumbnail (company_card); a
    picture that names another company is never used (_brand_ok).
  - music (optional): a track from jobs/assets/music/ (e.g. from YouTube's Audio
    Library), quietly under the voice.
  - the video: headless Chrome draws each picture, chart, card and subtitle;
    ffmpeg moves the pictures slowly (Ken Burns) and joins everything.
Then: the thumbnail, chapters (timestamps) in the description, the uploads
(jobs/youtube_post.py, jobs/video_post.py, jobs/tiktok_post.py), the marks.

Usage:
    python -m jobs.story_video --dry-run                    # make the next story's video, don't upload
    python -m jobs.story_video --dry-run --max-scenes 6     # quick test: a short cut of it
    python -m jobs.story_video --story black-monday-1987    # a given story
    python -m jobs.story_video --force                      # even where it is already up
    python -m jobs.story_video --story svb-2023 --only reel,tiktok   # given destinations only
    python -m jobs.story_video --list                       # the stories and where they are up
"""
import argparse
import asyncio
import base64
import hashlib
import html
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import requests

from . import ai_news as ai, config, fetch_data as fd, market_video as mv, redis_store
from . import fb_post as fbp, ig_post as ig, tiktok_post as tt, video_post as vp, youtube_post as yt

WHO = "story_video"
MUSIC_DIR = Path(__file__).resolve().parent / "assets" / "music"
# photos of people added by hand (a person with no free photo anywhere): people_photos.json
# names them, their files are in assets/people/ (or a "url")
PEOPLE_FILE = Path(__file__).resolve().parent / "people_photos.json"
PEOPLE_DIR = Path(__file__).resolve().parent / "assets" / "people"
LOGO_DIR = Path(__file__).resolve().parent / "assets" / "companies"   # <story id>.png: the company's logo
W, H = 1920, 1080
SCALE = 1.25         # backgrounds drawn at 2400x1350: room for the 12% zoom, still sharp
FPS = 25
RATE = 24000         # the voice: 16-bit mono PCM at 24 kHz
GAP = 0.35           # seconds of quiet after each scene
CARD = 2.4           # seconds of a chapter's title card
END_TAIL = 2.5       # seconds of the end card after its voice
FADE = 0.3
# Wikimedia's policy: automated clients give a contact (STORY_CONTACT: a URL or email);
# without one its file server refuses downloads (HTTP 429) and pictures come from the others
UA = {"User-Agent": "StoryVideoBot/1.0 ({}) python-requests".format(config.STORY_CONTACT or "no contact set")}

_TH_BRAND = "ลงทุนยังไง · How To Invest"
_TH_CHAPTER = "บทที่ {}"                                     # "chapter {}"
_TH_FOLLOW = "กดติดตาม ลงทุนยังไง"                           # "follow ลงทุนยังไง"
_TH_DISCLAIMER = "วิดีโอนี้จัดทำเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"   # "for education, not investment advice"
_TH_CONTENTS = "สารบัญ"                                            # "contents"
_TH_THANKS = "ขอบคุณภาพจาก"                                        # "pictures courtesy of"
_TH_DATA = "ข้อมูลกราฟ"                                            # "chart data"
_TH_PEAK = "จุดสูงสุด"                                              # "peak"
_TH_LOW = "จุดต่ำสุด"                                               # "low"
_TH_SERIES = _TH_FOLLOW_SUB = _TH_END_SAY = ""                     # set by use_series()


# ---------- the series ----------
# Each series has its own list of stories, its own marks in Redis and its own words; the
# video is made the same way. --series picks one (default crash); use_series() sets it.
SERIES = {
    "crash": {
        "file": "crash_stories.json",
        "key": "stock-screener:story-posted:",
        "tiktok": "story:",
        "about": "the stories of famous market crashes as gripping documentaries",
        "structure": (
            "1. Hook (30-45 seconds): open on the most dramatic moment, then say what the viewer will learn.\n"
            "2. Background: the world and the mood before the crash; why people felt so sure.\n"
            "3. Warning signs that were missed.\n"
            "4. The crash itself, step by step where the facts allow.\n"
            "5. The human side: who won, who lost (only real, well-known people and events).\n"
            "6. Aftermath: how it ended and how long recovery took.\n"
            "7. Lessons for investors today: general lessons about risk, leverage, diversification,\n"
            "   emotions and time; no buy or sell advice."),
        "name_th": "เรื่องเล่าวิกฤตการเงิน",                                   # "financial crisis stories"
        "follow_sub": "เล่าเรื่องวิกฤตการเงินครั้งสำคัญ ทุกสัปดาห์",              # "a big financial crisis every week"
        "end_say": ("ถ้าชอบเรื่องเล่าแบบนี้ กดติดตามช่องลงทุนยังไงไว้ได้เลยครับ "
                    "ทุกสัปดาห์เราจะเล่าวิกฤตการเงินครั้งสำคัญของโลกให้ฟัง "
                    "และอย่าลืมว่าข้อมูลในวิดีโอนี้เพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุนครับ"),
        "tags": "STORY_TAGS",
        "threads_topic": "STORY_THREADS_TOPIC",
    },
    "company": {
        "file": "company_stories.json",
        "key": "stock-screener:company-posted:",
        "tiktok": "company:",
        "about": "the rise and fall (and sometimes the comeback) of famous companies as gripping documentaries",
        "structure": (
            "1. Hook (30-45 seconds): open on the most dramatic moment, then say what the viewer will learn.\n"
            "2. Origins: the founders, the idea and the early struggle.\n"
            "3. The rise: what made the company win, and its peak.\n"
            "4. The turn: what changed (technology, competitors, debt, decisions), step by step.\n"
            "5. The fall, or the fight back: what happened to the company, its people and its shareholders\n"
            "   (only real, well-known people and events).\n"
            "6. Where it is now.\n"
            "7. Lessons for investors today: general lessons about competitive advantage, disruption,\n"
            "   debt, management and paying too much for a story; no buy or sell advice."),
        "name_th": "เรื่องเล่าบริษัทดัง รุ่งและร่วง",                            # "famous companies: rise and fall"
        "follow_sub": "เล่าเรื่องบริษัทดังที่รุ่งและร่วง ทุกสัปดาห์",              # "a company's rise and fall every week"
        "end_say": ("ถ้าชอบเรื่องเล่าแบบนี้ กดติดตามช่องลงทุนยังไงไว้ได้เลยครับ "
                    "ทุกสัปดาห์เราจะเล่าเรื่องบริษัทดังที่รุ่งและร่วงให้ฟัง "
                    "และอย่าลืมว่าข้อมูลในวิดีโอนี้เพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุนครับ"),
        "tags": "COMPANY_TAGS",
        "threads_topic": "COMPANY_THREADS_TOPIC",
    },
    "investor": {
        "file": "investor_stories.json",
        "key": "stock-screener:investor-posted:",
        "tiktok": "investor:",
        "about": "the life stories of legendary investors (their wins, their mistakes and their methods) as gripping documentaries",
        "structure": (
            "1. Hook (30-45 seconds): open on the investor's most dramatic moment, then say what the viewer will learn.\n"
            "2. Beginnings: where they came from and how they started investing.\n"
            "3. The method: how they think and pick investments, explained simply with the facts' examples.\n"
            "4. The defining moment: the trade, bet or decision that made their name, step by step.\n"
            "5. Mistakes and hard times: the losses and wrong calls in the facts, and what they learned\n"
            "   (only real, well-known people and events).\n"
            "6. Legacy: where they or their firm are now, and their influence.\n"
            "7. Lessons for ordinary investors today: general lessons from their method and mistakes\n"
            "   (patience, risk, costs, emotions, thinking for yourself); no buy or sell advice and\n"
            "   no telling viewers to copy a professional's trades."),
        "name_th": "เรื่องเล่านักลงทุนระดับตำนาน",                               # "legendary investor stories"
        "follow_sub": "เล่าเรื่องนักลงทุนระดับตำนาน ทุกสัปดาห์",                 # "a legendary investor every week"
        "end_say": ("ถ้าชอบเรื่องเล่าแบบนี้ กดติดตามช่องลงทุนยังไงไว้ได้เลยครับ "
                    "ทุกสัปดาห์เราจะเล่าเรื่องนักลงทุนระดับตำนานของโลกให้ฟัง "
                    "และอย่าลืมว่าข้อมูลในวิดีโอนี้เพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุนครับ"),
        "tags": "INVESTOR_TAGS",
        "threads_topic": "INVESTOR_THREADS_TOPIC",
    },
}
SERIES_NAME = "crash"
ABOUT, STRUCTURE, TIKTOK_PREFIX, SERIES_TAGS, THREADS_TOPIC = "", "", "", "", ""


def use_series(name: str) -> None:
    """Make `name` (a key of SERIES) the series this run tells: its stories file, its
    Redis marks and its words."""
    global SERIES_NAME, STORIES_JSON, POSTED_KEY, TIKTOK_PREFIX, ABOUT, STRUCTURE, SERIES_TAGS, THREADS_TOPIC
    global _TH_SERIES, _TH_FOLLOW_SUB, _TH_END_SAY
    s = SERIES[name]
    SERIES_NAME = name
    STORIES_JSON = Path(__file__).resolve().parent / s["file"]
    POSTED_KEY, TIKTOK_PREFIX = s["key"], s["tiktok"]
    ABOUT, STRUCTURE, SERIES_TAGS = s["about"], s["structure"], getattr(config, s["tags"])
    THREADS_TOPIC = getattr(config, s["threads_topic"])
    _TH_SERIES, _TH_FOLLOW_SUB, _TH_END_SAY = s["name_th"], s["follow_sub"], s["end_say"]


use_series("crash")


def _log(msg: str) -> None:
    print("[{}] {}".format(WHO, msg), flush=True)


# ---------- the stories ----------

def load_stories() -> List[Dict]:
    return json.loads(STORIES_JSON.read_text(encoding="utf-8"))["stories"]


def posted(story_id: str) -> Optional[Dict]:
    return redis_store.get_json(POSTED_KEY + story_id)


def pick(stories: List[Dict], wanted: Optional[str]) -> Optional[Dict]:
    """The given story, else the first one not up yet (None: all are told)."""
    if wanted:
        for s in stories:
            if s["id"] == wanted:
                return s
        raise ValueError("no story {} in {}".format(wanted, STORIES_JSON.name))
    for s in stories:
        if not posted(s["id"]):
            return s
    return None


# ---------- the chart's data ----------

def _epoch(d: str) -> int:
    return int((datetime.fromisoformat(d) - datetime(1970, 1, 1)).total_seconds())


def th_date(d: date) -> str:
    return "{} {} {}".format(d.day, ai._TH_MONTHS[d.month - 1], d.year)


def _fmt(v: float) -> str:
    """A price: 2 decimals, or enough to show a tiny one (a crypto coin near zero: 0.000048)."""
    if 0 < abs(v) < 0.01:
        return "{:.{}f}".format(v, min(10, 1 - math.floor(math.log10(abs(v)))))
    return "{:,.2f}".format(v)


def _pct(p: float, decimals: int = 1) -> str:
    """A change in percent; a fall of almost all is cut, not rounded up to -100 (-99.99)."""
    if abs(p) >= 100 - 0.5 * 10 ** -decimals and abs(p) < 100:
        return "{:.2f}".format(math.trunc(p * 100) / 100)
    return "{:.{}f}".format(p, decimals)


def chart_data(chart: Optional[Dict]) -> Optional[Dict]:
    """Daily closes of the chart's symbol and range, with the peak, the low after it
    and the fall; None when there is no chart or Yahoo gives nothing."""
    if not chart:
        return None
    try:
        r = fd._get(fd.CHART_URL.format(symbol=chart["symbol"]), headers=fd.HEADERS, timeout=30, params={
            "period1": _epoch(chart["start"]), "period2": _epoch(chart["end"]) + 86400, "interval": "1d"})
        res = ((r.json().get("chart") or {}).get("result") or [None])[0] or {}
        closes = res["indicators"]["quote"][0]["close"]
        pts = [((datetime(1970, 1, 1) + timedelta(seconds=t)).date(), float(c))
               for t, c in zip(res.get("timestamp") or [], closes) if c]
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as exc:
        _log("no chart data for {} ({}); the video goes without a chart".format(chart["symbol"], exc))
        return None
    if len(pts) < 20:
        _log("too little chart data for {}; the video goes without a chart".format(chart["symbol"]))
        return None
    moves = [(pts[i][0], (pts[i][1] / pts[i - 1][1] - 1) * 100) for i in range(1, len(pts))]
    common = {"symbol": chart["symbol"], "name_th": chart["name_th"], "points": pts, "last": pts[-1],
              "worst_day": min(moves, key=lambda m: m[1]), "best_day": max(moves, key=lambda m: m[1])}
    if chart.get("mode") == "rise":
        # the rise (e.g. a great investor's record): the biggest climb from a low to a later high
        bot, hi, lo, best = 0, 0, 0, 0.0
        for i, (_, v) in enumerate(pts):
            if v < pts[bot][1]:
                bot = i
            if v / pts[bot][1] - 1 > best:
                best, lo, hi = v / pts[bot][1] - 1, bot, i
        if not best:
            _log("no rise in the chart of {}; the video goes without a chart".format(chart["symbol"]))
            return None
        return dict(common, rise=True, peak=pts[hi], low=pts[lo], pct=best * 100,
                    days=(pts[hi][0] - pts[lo][0]).days, times=pts[hi][1] / pts[lo][1],
                    since_peak=(pts[-1][1] / pts[hi][1] - 1) * 100)
    # the crash: the biggest fall from a high to a later low (not the range's highest
    # close, which can be after the recovery, e.g. 2020)
    top, hi, lo, worst = 0, 0, 0, 0.0
    for i, (_, v) in enumerate(pts):
        if v > pts[top][1]:
            top = i
        if v / pts[top][1] - 1 < worst:
            worst, hi, lo = v / pts[top][1] - 1, top, i
    # more true numbers for the story, all computed from the same closes
    regained = next((d for d, v in pts[lo:] if v >= pts[hi][1]), None)
    return dict(common, rise=False, peak=pts[hi], low=pts[lo], pct=worst * 100,
                days=(pts[lo][0] - pts[hi][0]).days, rebound=(pts[-1][1] / pts[lo][1] - 1) * 100,
                regained=regained)


def _months(days: int) -> str:
    return "1 month" if round(days / 30.4) <= 1 else (
        "{} months".format(round(days / 30.4)) if days < 730 else "{:.1f} years".format(days / 365.25).replace(".0 ", " "))


def chart_pct(data: Dict, decimals: int = 1) -> str:
    """The chart's big move as shown: a fall like -45.2, a rise like +1,234.5 (thousands
    with commas, whole numbers from 1,000)."""
    p = data["pct"]
    if not data.get("rise"):
        return _pct(p, decimals)
    return "+" + ("{:,.0f}".format(p) if p >= 1000 else "{:.{}f}".format(p, decimals))


def data_lines(data: Optional[Dict]) -> str:
    """The chart's numbers for the AI: the only numbers it may say besides the facts."""
    if not data:
        return ""
    (pd_, pv), (ld, lv), (ed, ev) = data["peak"], data["low"], data["last"]
    head = "CHART DATA (Yahoo Finance, {}, daily closes; the chart shown is \"{}\"):".format(
        data["symbol"], data["name_th"])
    if data.get("rise"):
        return "\n".join([
            head,
            "- low: {} on {}".format(_fmt(lv), ld.isoformat()),
            "- highest close after the low: {} on {}".format(_fmt(pv), pd_.isoformat()),
            "- rise from the low to the high: {}% (about {} times)".format(
                chart_pct(data), "{:,.0f}".format(data["times"]) if data["times"] >= 10 else "{:.1f}".format(data["times"])),
            "- from the low to the high took {} days (about {})".format(data["days"], _months(data["days"])),
            "- biggest one-day fall in the chart: {:.1f}% on {}".format(
                data["worst_day"][1], data["worst_day"][0].isoformat()),
            "- biggest one-day rise in the chart: {:.1f}% on {}".format(
                data["best_day"][1], data["best_day"][0].isoformat()),
            "- at the end of the chart ({}): {}{}".format(
                ed.isoformat(), _fmt(ev), "" if ed == pd_ else ", {:.1f}% below the high".format(-data["since_peak"]))])
    lines = [head,
             "- peak: {} on {}".format(_fmt(pv), pd_.isoformat()),
             "- lowest close after the peak: {} on {}".format(_fmt(lv), ld.isoformat()),
             "- fall from peak to low: {}%".format(_pct(data["pct"])),
             "- from the peak to the low took {} days (about {})".format(
                 data["days"], "1 month" if round(data["days"] / 30.4) <= 1
                 else "{} months".format(round(data["days"] / 30.4))),
             "- biggest one-day fall in the chart: {:.1f}% on {}".format(
                 data["worst_day"][1], data["worst_day"][0].isoformat()),
             "- biggest one-day rise in the chart: {:.1f}% on {}".format(
                 data["best_day"][1], data["best_day"][0].isoformat()),
             "- at the end of the chart ({}): {}, {:.1f}% above the low".format(
                 ed.isoformat(), _fmt(ev), data["rebound"])]
    lines.append("- it got back to the peak's level on {}".format(data["regained"].isoformat())
                 if data["regained"] else
                 "- by the end of the chart it had not got back to the peak's level")
    return "\n".join(lines)


# ---------- numbers the script may say ----------

_NUM = re.compile(r"\d+(?:\.\d+)?")


def _uncomma(s: str) -> str:
    return re.sub(r"(?<=\d),(?=\d{3})", "", s)


def allowed_numbers(text: str) -> set:
    """Every number in the facts and data, also rounded (86.2 -> 86, 1565.15 -> 1565)."""
    out = set()
    for n in _NUM.findall(_uncomma(text)):
        out.add(n)
        if "." in n:
            v = float(n)
            out.update({n.split(".")[0], n.rstrip("0").rstrip("."), str(round(v)),
                        "{:.1f}".format(v).rstrip("0").rstrip(".")})
    return out


def bad_numbers(text: str, allowed: set) -> List[str]:
    """Numbers of `text` not in `allowed`; small whole numbers (1-12) and years
    (1600-2035) are fine unless they are a percent."""
    t, bad = _uncomma(text), []
    for m in _NUM.finditer(t):
        n = m.group()
        if n in allowed:
            continue
        pct = re.match(r"\s*(?:%|เปอร์เซ็นต์)", t[m.end():])
        if "." not in n and not pct and (int(n) <= 12 or 1600 <= int(n) <= 2035):
            continue
        bad.append(n)
    return bad


_THAI = re.compile("[\u0e00-\u0e7f]")


def _phrases(say: str) -> List[str]:
    """The narration's space-separated phrases, a word without Thai letters (a number, an
    English name: Thai sets them off with spaces inside a clause) joined with the words on
    both sides ("ยาวนานเกือบ 40 ปี", "ดัชนี S&P 500 ขึ้นมา 23 เปอร์เซ็นต์"): leaving one
    out then leaves no "เกือบ ปี" or a stray "ดัชนี"."""
    out, glue = [], False
    for tok in say.split(" "):
        bare = bool(tok) and not _THAI.search(tok)
        if out and (glue or bare):
            out[-1] += " " + tok
        else:
            out.append(tok)
        glue = bare
    return out


def check_say(say: str, allowed: set) -> str:
    """The narration without the phrases (space-separated; a number or English word goes
    with its neighbours, _phrases) that have a number not in the facts or data."""
    keep = []
    for phrase in _phrases(say):
        bad = bad_numbers(phrase, allowed)
        if bad:
            _log("left out (number {} not in the facts): {}".format(", ".join(bad), phrase[:80]))
        else:
            keep.append(phrase)
    return " ".join(keep).strip()


# ---------- the script ----------

# Gentle wording: titles hint at what happened, never a harsh verdict on a real company or person
# ("โนเกีย ล่มสลาย" -> "เกิดอะไรขึ้นกับโนเกีย")
WORDING = """GENTLE WORDING: the title, the thumbnail words and the chapter headings never use harsh,
final words about a real company or person, such as ล่มสลาย, ล่ม, ล้ม, เจ๊ง, พัง, พังทลาย, ถล่ม,
พินาศ, หายนะ, จุดจบ, ดับสูญ, ล้มละลาย, ล้มเหลว, ตกยุค or "ตาย". Hint instead: a question, a turning point or a lesson,
with soft words such as ขาลง, ก้าวพลาด, เสียบัลลังก์, ตามโลกไม่ทัน, เปลี่ยนไม่ทัน, บทเรียน
(e.g. "เกิดอะไรขึ้นกับโนเกีย", "ทำไมโนเกียไปไม่ถึงยุคสมาร์ตโฟน", "บทเรียนจากโนเกีย"). The
narration tells what happened plainly and accurately (a bankruptcy filing is still a bankruptcy),
in calm words, not dramatic ones."""

PROMPT = """You are the writer of "ลงทุนยังไง" (How To Invest), a Thai YouTube channel that tells
{about}.

Write the full narration of one long video, in Thai, about: {name_en} ({name_th}).

FACTS (checked; the only numbers you may say, besides years and the CHART DATA):
{facts}
{data}

LENGTH: {lmin:,}-{lmax:,} Thai letters of narration in total (about {minutes} minutes spoken).
This matters: a shorter script fails.

STRUCTURE: 6 to 8 chapters, in this order:
{structure}
Each chapter has 4 to 9 scenes. Each scene is 150-350 Thai letters: one idea, about 10-25
seconds spoken.

STYLE: a documentary storyteller talking to the viewer; vivid but accurate; simple words;
explain each financial term the first time it comes up. Male narrator: end some sentences
with ครับ (not all). Thai writing: put a space between phrases every 5 to 15 words, never a
long block without spaces. Write numbers as digits, percent as "เปอร์เซ็นต์", years in the
Christian era as 4 digits (1997, never พ.ศ.). Never invent numbers, quotes, names or events
that are not in the FACTS. REAL PEOPLE: say a person or company did something wrong (fraud,
lying, crime, cover-up, negligence) only as the FACTS put it: a charge, an admission, a
settlement or a court's ruling, in those words; never call anyone a fraud, liar or criminal
beyond that, and never guess at their motives or private life. No greeting, no channel name, no "subscribe"
(the end card is added separately). No predictions, no buy or sell recommendations.

TIMELINE: after the hook, tell the story in time order, from the beginning to today; when the
FACTS give the year (or the age) of a step, say it, so the viewer always knows when we are.

TONE: positive and inspiring: what people built, learned and how they came back; losses and
hard times are told calmly, as lessons, never with shocking or gruesome detail.

{wording}

{chart_rule}

{pictures}

Answer only with JSON:
{{"title": "YouTube title in Thai, max 90 characters, specific and intriguing, true, no emoji",
 "thumb": "2-5 punchy Thai words for the thumbnail",
 "summary": "2-3 Thai sentences for the video description",
 "tags": ["8-15 tags, Thai and English"],
 "chapters": [{{"heading": "short Thai chapter name",
   "scenes": [{{"say": "...", "image": "...", "image_alt": "...", "kind": "specific", "person": "", "chart": false}}]}}]}}
"""

# what each scene's picture shows (the script and the added scenes): what the scene names,
# at the time it is set, never anything nude, violent, sad or shocking
PICTURES_RULE = """PICTURES: for each scene give "image": an English search phrase for a real photo (2-6
words, concrete, e.g. "New York Stock Exchange 1929 crowd", "Bangkok skyline night",
"Fidelity Investments office Boston"); "kind": "specific" when it names a real place, person,
building or event, else "generic"; "image_alt": a broader generic phrase as a backup.
The picture must show what THAT scene's narration talks about: the person, company, building,
city, document, product or event it names; never a mood or an abstract idea ("success",
"risk", "thinking"). It follows the story's timeline: a scene set in the past has its year or
decade in "image" ("Boston street 1960s", "New York Stock Exchange 1980s"). Positive or neutral
pictures only: people at work, offices, buildings, cities, products, books, documents, stock
screens. Never nudity, violence, death, weapons, war, disasters, victims, crime, protests,
alcohol or anything sad or shocking, even when the scene tells of a loss (then a calm picture:
an empty trading floor, a stock chart on a screen). A scene about a company
has that company's name in "image" ("Nvidia headquarters Santa Clara", "Nokia 3310 phone"),
never a vague phrase such as "tech company headquarters" or "Silicon Valley office": that finds
another company's building. "person": the full English name of the one
real person the scene is mainly about, as their English Wikipedia article is titled
("Warren Buffett", "Edward C. Johnson III"), else "". The person's photo is found from
"person"; "image" then shows the place, company or thing of the scene ("Columbia University
1950s"), never just a surname."""


def _as_dict(got, rows: Optional[str] = None) -> Dict:
    """Gemini's JSON answer as the object the prompt asked for. The small models sometimes
    leave the object out and answer with its list alone ([{...}, {...}] for {"scenes": [...]}),
    or put the object in a list ([{"scenes": [...]}]). `rows`: the name of that list, when the
    answer is only a list. Raises ValueError when the answer can't be read as the object."""
    if isinstance(got, list):
        if rows:
            if got and all(isinstance(x, dict) and isinstance(x.get(rows), list) for x in got):
                got = {rows: [y for x in got for y in x[rows]]}
            else:
                got = {rows: got}
        elif len(got) == 1:
            got = got[0]
    if not isinstance(got, dict):
        raise ValueError("not a JSON object")
    if rows and not isinstance(got.get(rows) or [], list):
        raise ValueError("{} is not a list".format(rows))
    return got


def _gemini(prompt: str, parts: Optional[List[Dict]] = None, temperature: float = 0.8,
            rows: Optional[str] = None) -> Tuple[Optional[Dict], Optional[str]]:
    """(JSON answer, model) of the first model that answers, else (None, None); `parts`:
    more of the request after the prompt (pictures, for vet_pictures); `rows`: the answer's
    one list, for a prompt that asks for {rows: [...]} (see _as_dict)."""
    key = config.GEMINI_API_KEY
    if not key:
        _log("GEMINI_API_KEY not set")
        return None, None
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}] + (parts or [])}],
            "generationConfig": {"temperature": temperature, "responseMimeType": "application/json",
                                 "maxOutputTokens": 32768}}
    for model in ai._model_chain(key):
        for attempt in range(2):
            try:
                r = ai.gemini_post(key, model, body, 300)   # a backup key when the first is out
                if r.status_code != 200:
                    raise RuntimeError("HTTP {}: {}".format(r.status_code, " ".join(r.text.split())[:200]))
                cand = (r.json().get("candidates") or [{}])[0]
                text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
                text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
                return _as_dict(json.loads(text), rows), model
            except RuntimeError as exc:
                _log("Gemini error ({}): {}".format(model, exc))
                if str(exc).startswith(("HTTP 429", "HTTP 500", "HTTP 503")) and attempt == 0:
                    time.sleep(20)
                    continue
                break
            except (ValueError, requests.RequestException) as exc:
                _log("Gemini failed ({}): {}".format(model, type(exc).__name__))
                break
    return None, None


def _letters(s: str) -> int:
    return len(re.sub(r"\s", "", s or ""))


def _clean(s) -> str:
    return re.sub(r"[*#_`]+", "", mv._plain(str(s or "")))


def _script_letters(raw: Dict) -> int:
    return sum(_letters(_clean(sc.get("say"))) for ch in raw.get("chapters") or [] if isinstance(ch, dict)
               for sc in ch.get("scenes") or [] if isinstance(sc, dict))


def write_script(story: Dict, data: Optional[Dict]) -> Optional[Dict]:
    """The AI's script (one retry when it is far too short), else None. Its exact length
    is fitted later (fit_length: more scenes when short, fewer when long)."""
    lmin = config.STORY_MIN_LETTERS
    # under ~3/4 of the minimum length (less ~50s of cards, end, pauses): ask again rather
    # than lean on fit_length's added scenes for a big part of the video
    floor = int((config.STORY_MIN_SECONDS - 50) * 0.75 * config.STORY_LETTERS_PER_SEC)
    chart_rule = ('In chapter 4, exactly one scene has "chart": true. While it is on screen the chart '
                  '"{}" is shown, so that scene walks the viewer through the CHART DATA: {}, how long it '
                  'took and the other CHART DATA lines.'.format(
                      data["name_th"], "the low, the high, the rise in percent and in times" if data.get("rise")
                      else "the peak, the low, the fall in percent") if data
                  else 'No scene has "chart": true (there is no chart for this story).')
    prompt = PROMPT.format(about=ABOUT, structure=STRUCTURE, name_en=story["name_en"], name_th=story["name_th"],
                           facts="\n".join("- " + f for f in story["facts"]), data=data_lines(data),
                           lmin=lmin, lmax=int(lmin * 1.15), minutes="{}-{}".format(round(config.STORY_MIN_SECONDS / 60), round(config.STORY_MAX_SECONDS / 60)),
                           chart_rule=chart_rule, wording=WORDING, pictures=PICTURES_RULE)
    best, model = None, None
    for attempt in range(2):
        raw, m = _gemini(prompt)
        if not isinstance(raw, dict) or not raw.get("chapters"):
            continue
        n = _script_letters(raw)
        _log("script by {}: {} chapters, {:,} letters".format(m, len(raw["chapters"]), n))
        if not best or n > _script_letters(best):
            best, model = raw, m
        if n >= floor:          # long enough: fit_length adds or trims scenes to the exact window
            break
        prompt += ("\n\nYour last script had only {:,} Thai letters. Write it again, at least {:,}: "
                   "more scenes, more detail in each.".format(n, lmin))
    if best:
        best["model"] = model
    return best


REPAIR_PROMPT = """These scenes of a Thai documentary narration have numbers that are not in the FACTS
or CHART DATA. Rewrite each scene in Thai: the same story, style and length, {spacing}, but only
numbers from the FACTS or CHART DATA (years are fine, as AD years like 1997, never Buddhist years
like 2540). Where a number is not there, tell it without a number.

FACTS:
{facts}
{data}

SCENES: {scenes}

Answer only with JSON: {{"scenes": [{{"i": 0, "say": "..."}}]}}"""


def repair_numbers(says: List[str], story: Dict, data: Optional[Dict], allowed: set,
                   spaced: bool = True) -> List[str]:
    """Scenes with a number not in the facts, rewritten by the AI (one request). `spaced`:
    a space between phrases (the narration, for the subtitles); else normal Thai writing."""
    bad = [{"i": i, "say": s, "numbers": bad_numbers(s, allowed)} for i, s in enumerate(says)
           if bad_numbers(s, allowed)]
    if not bad:
        return says
    _log("{} scenes have numbers not in the facts; asking for a rewrite".format(len(bad)))
    raw, _ = _gemini(REPAIR_PROMPT.format(spacing="with a space between phrases" if spaced else
                                          "written as normal Thai text (no extra spaces between words)",
                                          facts="\n".join("- " + f for f in story["facts"]),
                                          data=data_lines(data), scenes=json.dumps(bad, ensure_ascii=False)), rows="scenes")
    out = list(says)
    for x in (raw or {}).get("scenes") or []:
        try:
            i, say = int(x["i"]), _clean(x["say"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= i < len(out) and _letters(say) >= _letters(out[i]) * 0.6:
            out[i] = say
    return out


def story_numbers(story: Dict, data: Optional[Dict]) -> set:
    """The numbers the narration may say: the story's facts and the chart's data."""
    return allowed_numbers(" ".join(story["facts"]) + "\n" + data_lines(data))


def build_scenes(raw: Dict, story: Dict, data: Optional[Dict]) -> List[Dict]:
    """The script as a list of scenes: a title card before each chapter after the
    first, the chapter's scenes (numbers checked), the end card."""
    allowed = story_numbers(story, data)
    scenes, chart_at = [], None
    chapters = [c for c in raw.get("chapters") or [] if isinstance(c, dict) and c.get("scenes")]
    for ch in chapters:
        ch["scenes"] = [sc for sc in ch["scenes"] if isinstance(sc, dict)]
    flat = [sc for ch in chapters for sc in ch["scenes"]]
    for sc, say in zip(flat, repair_numbers([_clean(sc.get("say")) for sc in flat], story, data, allowed)):
        sc["say"] = say
    for ci, ch in enumerate(chapters):
        heading = _clean(ch.get("heading")) or story["name_th"]
        first = len(scenes)
        for sc in ch["scenes"]:
            say = check_say(sc["say"], allowed)   # what is still wrong: the phrase is left out
            if _letters(say) < 20:
                continue
            s = {"type": "say", "chapter": ci, "heading": heading, "say": say,
                 "image": _clean(sc.get("image")), "image_alt": _clean(sc.get("image_alt")),
                 "person": _clean(sc.get("person")),
                 "kind": "specific" if sc.get("kind") == "specific" else "generic"}
            if data and sc.get("chart") and chart_at is None:
                s["type"], chart_at = "chart", len(scenes)
            scenes.append(s)
        if len(scenes) > first and ci > 0:
            scenes.insert(first, {"type": "card", "chapter": ci, "heading": heading, "say": ""})
    if data and chart_at is None:   # no scene asked for it: the first scene of the middle chapter
        mid = len(chapters) // 2
        for s in scenes:
            if s["chapter"] == mid and s["type"] == "say":
                s["type"] = "chart"
                break
    last = scenes[-1]["chapter"] if scenes else 0
    scenes.append({"type": "end", "chapter": last, "heading": scenes[-1]["heading"] if scenes else "",
                   "say": _TH_END_SAY})
    return scenes


# ---------- the voice ----------

def _decode(path: Path) -> np.ndarray:
    """An audio file as 16-bit mono PCM at RATE."""
    out = subprocess.run([mv._ffmpeg(), "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1",
                          "-ar", str(RATE), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype="<i2")


def _rate(extra: int = 0) -> str:
    """STORY_TTS_RATE plus `extra` percent (negative = slower), as edge-tts wants it."""
    m = re.match(r"\s*([+-]?\d+)\s*%", config.STORY_TTS_RATE or "")
    return "{:+d}%".format((int(m.group(1)) if m else 0) + extra)


_VOICED = [0]   # voice files made so far: each file gets a new name

# words edge-tts says wrong, respelled the way Thai people say them (the audio only, not the texts)
_RESPELL = {
    "กลไก": "กนไก",   # edge-tts says "กน-ไก๋"
    "DXY": "ดี, เอ็กซ์, วาย",   # letter by letter, with a short pause between them
}


def _for_voice(text: str) -> str:
    for word, said in _RESPELL.items():
        text = text.replace(word, said)
    return mv.say_as(text)


def voice(scenes: List[Dict], folder: Path, rate: Optional[str] = None, again: bool = False) -> None:
    """Each scene's narration (edge-tts) as PCM in scene["pcm"]: the scenes that have none
    yet, or all of them when `again` (another speed). Raises when a scene gets no audio
    after three tries: a video with a missing part isn't posted."""
    try:
        import edge_tts
    except ImportError:
        raise RuntimeError("edge-tts is not installed (pip install -r jobs/requirements.txt)")
    rate = rate or _rate()

    async def one(text: str, path: Path) -> None:
        await edge_tts.Communicate(_for_voice(text), config.STORY_VOICE, rate=rate).save(str(path))

    todo = [(i, s) for i, s in enumerate(scenes) if s["say"] and (again or "pcm" not in s)]
    for n, (i, s) in enumerate(todo):
        _VOICED[0] += 1
        path = folder / "voice{}.mp3".format(_VOICED[0])
        for attempt in range(3):
            try:
                asyncio.run(one(s["say"], path))
                s["pcm"] = mv._trim(_decode(path))
                if len(s["pcm"]) > RATE // 2:
                    break
                raise RuntimeError("no audio")
            except Exception as exc:  # noqa: BLE001 - network / service errors: retried
                if attempt == 2:
                    raise RuntimeError("edge-tts failed on scene {}: {}: {}".format(i, type(exc).__name__, exc))
                time.sleep(5 * (attempt + 1))
        if (n + 1) % 10 == 0:
            _log("voice: {} of {} scenes".format(n + 1, len(todo)))


def _droppable(scenes: List[Dict]) -> List[int]:
    """Scenes that can go when the video is too long: in the middle chapters only (not the
    hook, not the lessons), never a chapter's first scene or the chart."""
    last = max((s["chapter"] for s in scenes if s["type"] != "end"), default=0)
    out, seen = [], set()
    for i, s in enumerate(scenes):
        if s["type"] not in ("say", "chart"):
            continue
        first = s["chapter"] not in seen
        seen.add(s["chapter"])
        if s["type"] == "say" and not first and 0 < s["chapter"] < last:
            out.append(i)
    return out


EXPAND_PROMPT = """Below is the Thai narration of a documentary video of "ลงทุนยังไง" (How To Invest)
about {name_en} ({name_th}). It is about {short} seconds too short. Write {n} NEW scenes to add
to it, each 200-350 Thai letters (about 15-25 seconds spoken), in the same style: a male
documentary storyteller, simple words, a space between phrases every 5 to 15 words, some
sentences ending with ครับ. IMPORTANT: like the narration below, put a space between Thai
phrases every 5 to 15 words; never a long block without spaces.

Everything in a new scene must be 100% true. A new scene may only:
- explain a FACT or a CHART DATA line more deeply: how it worked, why it happened, what it
  meant for ordinary people, companies and investors at the time;
- explain a financial term of this story in simple words (e.g. bubble, leverage, margin call,
  currency peg, short selling, panic selling, bank run, interest rates, recession, index);
- give a clearly hypothetical example that starts with "สมมติว่า", to make the story easy to
  feel, with no numbers or only numbers from the FACTS or CHART DATA;
- draw a general, timeless lesson for investors from what the FACTS show (no buy or sell advice).
Never add an event, person, company, place, date, quote or number that is not in the FACTS or
CHART DATA. Don't repeat what a scene already says; each new scene adds something useful.
Numbers as digits, percent as "เปอร์เซ็นต์", years as 4 digits (Christian era). No greeting,
no channel name, no "subscribe".

FACTS (checked; the only numbers you may say, besides years and the CHART DATA):
{facts}
{data}

THE NARRATION NOW (n: the scene's number, chapter: its chapter):
{scenes}

Put each new scene where it fits the story best: "after" is the number n of the scene it
follows (any scene except those of the first chapter, the hook), keeping the story in time
order. A calm, positive tone: hard times are told as lessons.

{pictures}

Answer only with JSON:
{{"scenes": [{{"after": 12, "say": "...", "image": "English photo search phrase, 2-6 concrete words",
  "image_alt": "a broader generic phrase", "kind": "generic", "person": ""}}]}}"""


def expand(scenes: List[Dict], story: Dict, data: Optional[Dict], short: float) -> int:
    """`short` seconds more narration: new scenes from the AI (deeper explanations of the
    same facts and chart data, terms, hypothetical examples; numbers checked), each put
    after the scene it follows. The number of scenes added (not voiced yet)."""
    told = [(i, s) for i, s in enumerate(scenes) if s["type"] in ("say", "chart")]
    if not told:
        return 0
    # new scenes come out shorter than asked: ask for enough at ~200 letters each (too many
    # is fine, fit_length trims)
    n = min(24, int(short * config.STORY_LETTERS_PER_SEC / 200) + 2)
    _log("asking for {} more scenes (about {:.0f}s short)".format(n, short))
    raw, _ = _gemini(EXPAND_PROMPT.format(
        name_en=story["name_en"], name_th=story["name_th"], short=int(round(short)), n=n,
        facts="\n".join("- " + f for f in story["facts"]), data=data_lines(data), pictures=PICTURES_RULE,
        scenes=json.dumps([{"n": k, "chapter": s["heading"], "say": s["say"]} for k, (_, s) in enumerate(told)],
                          ensure_ascii=False, indent=0)), rows="scenes")
    new = []
    for x in (raw or {}).get("scenes") or []:
        try:
            k, say = int(x["after"]), re.sub(r"ครับ(?=\S)", "ครับ ", _clean(x["say"]))
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= k < len(told) and told[k][1]["chapter"] > 0 and _letters(say) >= 100:
            new.append((told[k][0], x, say))
    allowed = story_numbers(story, data)
    fixed = repair_numbers([say for _, _, say in new], story, data, allowed)
    known = {s["say"] for s in scenes}
    added = letters = 0
    # from the back, so the places of the scenes before stay right; the same place keeps
    # the AI's order
    groups = {}
    for (at, x, _), say in zip(new, fixed):
        groups.setdefault(at, []).append((x, say))
    for at in sorted(groups, reverse=True):
        anchor = scenes[at]
        for x, say in reversed(groups[at]):
            say = check_say(say, allowed)
            if _letters(say) < 100 or say in known:
                continue
            scenes.insert(at + 1, {"type": "say", "chapter": anchor["chapter"], "heading": anchor["heading"],
                                   "say": say, "image": _clean(x.get("image")),
                                   "image_alt": _clean(x.get("image_alt")), "person": _clean(x.get("person")),
                                   "kind": "specific" if x.get("kind") == "specific" else "generic",
                                   "added": True})
            known.add(say)
            added += 1
            letters += _letters(say)
    _log("{} scenes added, {:,} letters".format(added, letters))
    return added


def fit_length(scenes: List[Dict], folder: Path, story: Dict, data: Optional[Dict]) -> float:
    """Bring the video into STORY_MIN_SECONDS..STORY_MAX_SECONDS (default 8-10 minutes):
    too short -> more scenes (expand, up to two rounds), only then the voice up to 8%
    slower; too long -> scenes of the middle chapters left out (the one that fixes it
    with the least cut). The length; raises when it can't be brought into the window."""
    lo, hi = config.STORY_MIN_SECONDS, config.STORY_MAX_SECONDS
    total = timeline(scenes)
    for _ in range(2):
        if total >= lo:
            break
        _log("{} is under {}: more scenes".format(_stamp(total), _stamp(lo)))
        if not expand(scenes, story, data, (lo + hi) / 2 - total):
            continue
        voice(scenes, folder)            # only the new scenes
        total = timeline(scenes)
    if total < lo and total * 1.08 >= lo:
        slower = (lo + 5) / total                               # how much longer it must get
        extra = -math.ceil((1 - 1 / slower) * 100)              # edge-tts: -5% = 5% slower
        _log("{} is under {}: the voice again at {}".format(_stamp(total), _stamp(lo), _rate(extra)))
        voice(scenes, folder, _rate(extra), again=True)
        total = timeline(scenes)
    while total > hi:
        over = total - (lo + hi) / 2
        cands = _droppable(scenes)
        if not cands:
            break
        # from the chapter with the most scenes left, so no chapter is gutted
        count = {}
        for s in scenes:
            if s["type"] in ("say", "chart"):
                count[s["chapter"]] = count.get(s["chapter"], 0) + 1
        top = max(count.get(scenes[i]["chapter"], 0) for i in cands)
        cands = [i for i in cands if count.get(scenes[i]["chapter"], 0) == top]
        enough = [i for i in cands if scenes[i]["len"] >= total - hi]
        # the shortest scene that fixes it, else the longest (then again)
        i = min(enough, key=lambda k: abs(scenes[k]["len"] - over)) if enough \
            else max(cands, key=lambda k: scenes[k]["len"])
        _log("{} is over {}: left out \"{}...\" ({:.0f}s)".format(
            _stamp(total), _stamp(hi), scenes[i]["say"][:40], scenes[i]["len"]))
        scenes.pop(i)
        total = timeline(scenes)
    if not lo <= total <= hi:
        # every video must be in the window: rather no video this run than a wrong one
        raise RuntimeError("the video would be {}, outside {}-{}; "
                           "nothing made, run it again".format(_stamp(total), _stamp(lo), _stamp(hi)))
    _log("length {} (target {}-{})".format(_stamp(total), _stamp(lo), _stamp(hi)))
    return total


def timeline(scenes: List[Dict]) -> float:
    """Each scene's start and length (seconds); the total."""
    t = 0.0
    for s in scenes:
        if s["type"] == "card":
            s["len"] = CARD
        else:
            s["len"] = len(s["pcm"]) / RATE + (END_TAIL if s["type"] == "end" else GAP)
        s["start"] = t
        t += s["len"]
    return t


def write_voice(scenes: List[Dict], path: Path, every_slide: bool = False) -> None:
    """The voice track with the Enter key's click: the long video when a chapter title card
    moves on (STORY_CARD_CLICK); the teaser (`every_slide`) at every slide change, like the
    other Reels (VIDEO_SLIDE_CLICK)."""
    parts = []
    for s in scenes:
        pcm = s.get("pcm")
        n = int(round(s["len"] * RATE))
        clip = np.zeros(n, dtype="<i2")
        if pcm is not None:
            clip[:min(n, len(pcm))] = pcm[:n]
        parts.append(clip)
    track = np.concatenate(parts).astype(np.float64)
    cards = scenes[:-1] if every_slide else [s for s in scenes if s["type"] == "card"]
    loud = config.VIDEO_SLIDE_CLICK if every_slide else config.STORY_CARD_CLICK
    if cards and loud > 0:
        click = mv.enter_click(RATE) * 32767 * min(1.0, loud)
        for s in cards:
            # the key lands on the cut, so the next scene comes in on the click
            at = max(0, int(round((s["start"] + s["len"] - 0.05) * RATE)))
            piece = click[:max(0, len(track) - at)]
            track[at:at + len(piece)] += piece
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.clip(track, -32768, 32767).astype("<i2").tobytes())


# ---------- the pictures ----------

_STOP = {"the", "and", "with", "for", "from", "photo", "image", "picture", "stock", "old", "of", "in"}


def _words(q: str) -> List[str]:
    return [w for w in re.findall(r"[a-z0-9]+", q.lower()) if len(w) > 2 and w not in _STOP]


def _relevant(text: str, q: str) -> bool:
    """At least half of the query's words are in the file's title / description."""
    ws, text = _words(q), text.lower()
    return not ws or sum(w in text for w in ws) >= max(1, (len(ws) + 1) // 2)


def _name_words(name: str) -> List[str]:
    """A person's names, short ones kept ("Li Lu" -> ["li", "lu"]); initials left out."""
    return [w for w in re.findall(r"[a-z0-9]+", (name or "").lower()) if len(w) > 1]


# Commons files that are no photo of the scene: scanned book pages, toys and fan items
_JUNK = re.compile(r"\(\d{4}\) \(\d{8,}\)|star wars|lego|toy\b|toys|cosplay|disney|minecraft|figurine|"
                   r"funko|anime|manga|video game", re.I)


# Well-known companies and the words that name them in a picture's title, tags or categories.
# A picture of one of them is only shown when the story or the scene is about that company:
# "Silicon Valley headquarters" finds Google's offices, which are no picture for an Nvidia story.
# Left out: names that are mostly everyday words (Visa, Target, Shell, Gap).
_BRANDS = {
    "google": ["google", "googleplex", "alphabet inc", "youtube"],
    "apple": ["apple", "iphone", "ipad", "ipod", "macbook", "imac", "macintosh"],
    "microsoft": ["microsoft", "xbox"], "nvidia": ["nvidia", "geforce"], "amd": ["amd", "radeon", "ryzen"],
    "intel": ["intel"], "meta": ["meta platforms", "facebook", "instagram", "whatsapp", "oculus"],
    "amazon": ["amazon", "amazon com"], "netflix": ["netflix"], "tesla": ["tesla"], "nokia": ["nokia"],
    "kodak": ["kodak"], "blockbuster": ["blockbuster"], "myspace": ["myspace"],
    "general electric": ["general electric"], "boeing": ["boeing"], "airbus": ["airbus"],
    "toys r us": ["toys r us", "toysrus"], "blackberry": ["blackberry"], "wework": ["wework"],
    "sears": ["sears"], "theranos": ["theranos"], "yahoo": ["yahoo"], "lego": ["lego", "legoland"],
    "luckin coffee": ["luckin"], "starbucks": ["starbucks"], "pan am": ["pan am", "pan american world airways"],
    "peloton": ["peloton"], "toshiba": ["toshiba"], "polaroid": ["polaroid"], "samsung": ["samsung"],
    "sony": ["sony", "playstation"], "ibm": ["ibm"], "oracle": ["oracle"], "cisco": ["cisco"],
    "qualcomm": ["qualcomm"], "tsmc": ["tsmc"], "huawei": ["huawei"], "xiaomi": ["xiaomi"],
    "motorola": ["motorola"], "ericsson": ["ericsson"], "dell": ["dell"], "hp": ["hewlett packard"],
    "openai": ["openai", "chatgpt"], "twitter": ["twitter"], "linkedin": ["linkedin"], "tiktok": ["tiktok"],
    "uber": ["uber"], "airbnb": ["airbnb"], "spotify": ["spotify"], "paypal": ["paypal"], "ebay": ["ebay"],
    "alibaba": ["alibaba"], "tencent": ["tencent"], "walmart": ["walmart"], "ikea": ["ikea"],
    "mcdonalds": ["mcdonalds", "mcdonald s"], "coca cola": ["coca cola"], "pepsi": ["pepsi", "pepsico"],
    "toyota": ["toyota"], "bmw": ["bmw"], "volkswagen": ["volkswagen"], "general motors": ["general motors"],
    "canon": ["canon"], "nikon": ["nikon"], "fujifilm": ["fujifilm"], "enron": ["enron"],
    "goldman sachs": ["goldman sachs"], "morgan stanley": ["morgan stanley"],
    "jpmorgan": ["jpmorgan", "jp morgan", "j p morgan"], "lehman": ["lehman"], "citigroup": ["citigroup", "citibank"],
    "bank of america": ["bank of america"], "wells fargo": ["wells fargo"], "hsbc": ["hsbc"],
    "silicon valley bank": ["silicon valley bank"], "credit suisse": ["credit suisse"],
}


def _brand_text(text: str) -> str:
    return " {} ".format(re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()).replace(" big apple ", " ")


def _brands_in(text: str) -> set:
    """The companies (keys of _BRANDS) that the text names, as whole words."""
    t = _brand_text(text)
    return {b for b, names in _BRANDS.items() if any(" {} ".format(n) in t for n in names)}


def _own_brands(story: Optional[Dict]) -> set:
    """The companies the story is about: its "company", else those in its name's first part."""
    company = (story or {}).get("company")
    own = _brands_in(company or re.split(r"[:(]", (story or {}).get("name_en") or "")[0])
    key = _brand_text(company).strip()
    if key and (key in _BRANDS or not own):    # "Meta" alone, or a new story's company: known from here on
        own = own | {key}
        if key not in _BRANDS.setdefault(key, []):
            _BRANDS[key].append(key)
    return own


def _brand_ok(cand: Dict, q: str, allowed: set) -> bool:
    """The picture names no company but the `allowed` ones, and when the phrase `q` names a
    company, the picture names it too ("Nvidia headquarters" never takes "Google headquarters")."""
    theirs, asked = _brands_in(cand.get("about") or cand.get("title") or ""), _brands_in(q)
    return theirs <= allowed and (not asked or bool(asked & theirs))


# Commons categories that name a brand without showing it: the camera, the uploader, the source
_CAMERA = re.compile(r"taken with|uploaded|google art|files? from|images? from|photographs? by|flickr|pixel", re.I)


def _license(name: str) -> Optional[str]:
    """The license's short name when it allows use in a video (credit given), else None."""
    n = re.sub(r"[-_]", " ", (name or "").lower()).strip()
    if not n:
        return None
    if "public domain" in n or n.startswith(("pd", "cc0", "cc zero")) or n in ("no restrictions", "pdm"):
        return "Public domain" if "cc0" not in n else "CC0"
    if n.startswith("godl"):      # Government Open Data License - India: any use, credit given
        return "GODL-India"
    words = n.split()
    if "nc" in words or "nd" in words:
        return None
    if n.startswith(("cc by", "by")):
        if "sa" in words and config.STORY_ALLOW_SA != "on":
            return None
        return name.upper().replace("CC-", "CC ") if not name.lower().startswith("cc") else name
    return None


def _strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


# A picture never shown, whatever its source says: nudity and sex, violence and death, hate,
# drugs, street art and political murals; matched on its title, description, tags and
# (Commons) categories. Wikimedia Commons
# has no safe search at all (a phrase like "Peter Lynch" finds lynching records and nude art)
_UNSAFE = re.compile(
    r"\b(?:nud(?:e|es|ity|ist|ists|ism)|naked|topless|bare[- ]?breast\w*|breasts?|nipples?|genital\w*|penis|"
    r"vagina|vulva|buttocks?|erotic\w*|sex|sexual\w*|sexy|porn\w*|lingerie|underwear|bikinis?|striptease|"
    r"strippers?|prostitut\w*|brothels?|fetish\w*|bdsm|playboy|bathers|bathing|baigneuses|odalisques?|"
    r"lynch(?:ing|ings|ed)|corpses?|cadavers?|dead bod(?:y|ies)|murder\w*|massacres?|genocide|holocaust|"
    r"executions?|executed|torture\w*|suicide\w*|atrocit\w*|blood\w*|gore|gory|wounded|wounds?|injur\w*|"
    r"victims?|mutilat\w*|autopsy|skulls?|skeletons?|war crimes?|concentration camps?|slave\w*|slavery|"
    r"negro\w*|ku klux|kkk|nazi\w*|swastikas?|hitler|terroris\w*|bomb(?:s|ing|ings|ed)?|explosions?|"
    r"weapons?|guns?|rifles?|pistols?|riots?|funerals?|coffins?|cemeter(?:y|ies)|graves?|tombs?|"
    r"disasters?|wreck\w*|crash site|cocaine|heroin|narcotic\w*|cigarettes?|drunk\w*|"
    r"hanged|gallows|noose|"
    # off the theme of a money story, and often charged: street art, political murals, kissing
    r"graffiti|murals?|street art|east side gallery|kiss(?:es|ing|ed)?|tattoo\w*|propaganda|protest\w*|"
    r"demonstrators?)\b", re.I)


def _unsafe(text: str) -> bool:
    return bool(_UNSAFE.search(re.sub(r"[_-]", " ", text or "")))


_WM_FAILS: Dict[str, int] = {}     # API URL (its search apart) -> give-ups in a row
_WM_BUSY = ("cirrussearch-too-busy-error", "maxlag", "ratelimited", "toomanyvalues", "internal_api_error_DBQueryError")


def _wm_api(params: Dict, url: str = "https://commons.wikimedia.org/w/api.php") -> Dict:
    """A Wikimedia API answer ({} when it failed), retried while the site is busy: Commons'
    search often answers "too busy", and taking that for "no pictures" left a person's photos
    and a whole video's Commons pictures out."""
    params = dict({"action": "query"}, **params, format="json")
    # given up 3 times running: down for this run, don't wait on it (search apart: it is often
    # "too busy" while the rest of the API works)
    key = url + ("#search" if "search" in (params.get("generator"), params.get("list")) else "")
    if _WM_FAILS.get(key, 0) >= 3:
        return {}
    why = ""
    for attempt in range(4):
        if attempt:
            time.sleep(why.isdigit() and min(30, int(why)) or 4 * attempt)   # Retry-After, else 4/8/12s
        try:
            r = requests.get(url, headers=UA, timeout=30, params=params)
        except requests.RequestException as exc:
            why = type(exc).__name__
            continue
        try:
            j = r.json() if r.status_code == 200 else {}
        except ValueError:
            j = {}
        code = (j.get("error") or {}).get("code", "")
        if r.status_code in (429, 503) or code in _WM_BUSY:
            why = r.headers.get("Retry-After", "") or "HTTP {} {}".format(r.status_code, code)
            continue
        _WM_FAILS[key] = 0
        return j
    _WM_FAILS[key] = _WM_FAILS.get(key, 0) + 1
    _log("Wikimedia gave up: {}{}".format(why[:80], " (left out for the rest of this run)"
                                          if _WM_FAILS[key] >= 3 else ""))
    return {}


def _md(md: Dict, key: str) -> str:
    return _strip_html((md.get(key) or {}).get("value", ""))


def wikimedia(q: str) -> List[Dict]:
    j = _wm_api({"generator": "search", "gsrnamespace": 6, "gsrsearch": "{} filetype:bitmap".format(q),
                 "gsrlimit": 15, "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime",
                 "iiurlwidth": int(W * SCALE)})
    pages = sorted((j.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    out = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata") or {}
        lic = _license((md.get("LicenseShortName") or {}).get("value", ""))
        if not lic or ii.get("mime") not in ("image/jpeg", "image/png"):
            continue
        if (ii.get("width") or 0) < 900 or (ii.get("height") or 0) < 500:
            continue
        title = p.get("title", "").replace("File:", "")
        author = _strip_html((md.get("Artist") or {}).get("value", ""))
        # the title, not the long description: a description names many things (a "Greg Abel"
        # in the guest list of a crop-pest ceremony); half of the query's words, as whole words
        tw = set(re.findall(r"[a-z0-9]+", title.lower()))
        ws = _words(q)
        if ws and sum(w in tw for w in ws) < max(1, (len(ws) + 1) // 2):
            continue
        junk = _JUNK.search(title)      # "lego" is no junk in the LEGO story's searches
        if (junk and junk.group(0).lower() not in q.lower()) or "internet archive book" in author.lower():
            continue
        if _unsafe(" ".join((title, _md(md, "ImageDescription"), _md(md, "ObjectName"), _md(md, "Categories")))):
            continue
        out.append({"url": ii.get("thumburl") or ii.get("url"), "page": ii.get("descriptionurl", ""),
                    "author": author[:60] or "Unknown",
                    "title": title.rsplit(".", 1)[0][:70], "license": lic, "source": "Wikimedia Commons",
                    "aspect": ii["width"] / ii["height"],
                    "about": " | ".join([title.rsplit(".", 1)[0], _md(md, "ImageDescription")] + [
                        c for c in _md(md, "Categories").split("|") if not _CAMERA.search(c)])})
    return out


def openverse(q: str) -> List[Dict]:
    try:
        r = requests.get("https://api.openverse.org/v1/images/", headers=UA, timeout=30, params={
            "q": q, "license_type": "commercial,modification", "page_size": 12, "size": "large",
            "mature": "false"})
        results = (r.json().get("results") or []) if r.status_code == 200 else []
    except (requests.RequestException, ValueError):
        return []
    out = []
    for x in results:
        code = (x.get("license") or "").lower()
        lic = _license("cc0" if code == "cc0" else "public domain" if code == "pdm"
                       else "CC {} {}".format(code.upper(), x.get("license_version") or ""))
        if not lic or not x.get("url") or not x.get("width") or not x.get("height"):
            continue
        if x["width"] < 900 or x["height"] < 500:
            continue
        about = "{} {}".format(x.get("title") or "", " ".join(t.get("name", "") for t in x.get("tags") or []))
        if x.get("mature") or _unsafe(about) or not _relevant(about, q):
            continue
        out.append({"url": x["url"], "page": x.get("foreign_landing_url") or "", "license": lic.strip(),
                    "author": (x.get("creator") or "Unknown")[:60], "title": (x.get("title") or "")[:70],
                    "source": "Openverse / {}".format(x.get("source") or "?"), "aspect": x["width"] / x["height"],
                    "about": about})
    return out


def pixabay(q: str) -> List[Dict]:
    if not config.PIXABAY_API_KEY:
        return []
    try:
        r = requests.get("https://pixabay.com/api/", timeout=30, params={
            "key": config.PIXABAY_API_KEY, "q": q[:100], "image_type": "photo", "orientation": "horizontal",
            "min_width": 1600, "safesearch": "true", "per_page": 12})
        hits = (r.json().get("hits") or []) if r.status_code == 200 else []
    except (requests.RequestException, ValueError):
        return []
    # Pixabay's search is loose ("trader panic phone" -> a man drinking whiskey; "Greg Abel
    # Berkshire" -> a landscape): every word of the query in its tags (one may be missing from
    # 4 words up; "newspapers" matches "newspaper"). It has no real people: a name finds nothing.
    ws = [w[:-1] if w.endswith("s") and len(w) > 3 else w for w in _words(q)]

    def fits(tags: str) -> bool:
        tags = (tags or "").lower()
        return sum(w in tags for w in ws) >= len(ws) - (1 if len(ws) >= 4 else 0)
    return [{"url": h["largeImageURL"], "page": h.get("pageURL", ""), "license": "Pixabay License",
             "author": h.get("user") or "Pixabay", "title": h.get("tags") or "", "source": "Pixabay",
             "aspect": (h.get("imageWidth") or 16) / (h.get("imageHeight") or 9),
             # the page's address has the photo's name ("/photos/google-office-...")
             "about": "{} {}".format(h.get("tags") or "", h.get("pageURL") or "")} for h in hits
            if h.get("largeImageURL") and fits(h.get("tags")) and not _unsafe(h.get("tags"))]


def _download(url: str, path: Path) -> bool:
    try:
        r = requests.get(url, headers=UA, timeout=60)
    except requests.RequestException:
        return False
    if r.status_code != 200 or not r.headers.get("Content-Type", "").startswith("image/") \
            or len(r.content) > 25 * 1024 * 1024:
        return False
    path.write_bytes(r.content)
    return True


# when a scene's own phrases find nothing new: broader photos that fit any money story
_FALLBACK_QUERIES = ["stock exchange trading floor", "stock market screen", "financial district skyline",
                     "banknotes money", "coins money", "newspaper business", "business meeting office",
                     "bank building", "calculator documents", "world map", "city night skyline",
                     "factory industry", "shopping street people", "computer office work", "gold bars"]


def _image_keys(cand: Dict) -> set:
    """Every name of a picture: its page, its URL and its file name (the same file comes
    from Wikimedia and from Openverse under other links; thumbnails start "1600px-")."""
    url = (cand.get("url") or "").split("?")[0]
    name = re.sub(r"^\d+px-", "", url.rsplit("/", 1)[-1].lower())
    # a Commons title without "(cropped)": the crop and its original are the same picture
    title = re.sub(r"\s*\([^)]*crop[^)]*\)", "", cand.get("title") or "", flags=re.I).strip().lower() \
        if cand.get("source") == "Wikimedia Commons" else ""
    return {k for k in (cand.get("page"), url, name, "t:" + title if title else "") if k}


def _shorter(q: Optional[str]) -> Optional[str]:
    """The phrase's first two words ("1929 wall street crowd panic" -> "1929 wall"): more hits."""
    words = (q or "").split()
    return " ".join(words[:2]) if len(words) > 2 else None


def find_image(scene: Dict, used: set, path: Path, extra: Optional[List[str]] = None,
               cache: Optional[Dict] = None, skip: Optional[set] = None,
               brands: Optional[set] = None) -> Optional[Dict]:
    """A freely licensed picture for the scene, downloaded to `path`, never one used
    before in this video (same page, link, file name or the same bytes): the scene's
    phrases, then shorter ones, then `extra` (broader phrases); None when all come up empty.
    `skip`: surnames of real people; a phrase with one is not searched (a search for a name
    finds namesakes, documents and places: their photos come from person_photos only).
    `brands`: the story's own companies; a picture naming any other company is left out,
    unless the scene's own phrases name it (_brand_ok)."""
    order = (wikimedia, openverse, pixabay) if scene["kind"] == "specific" else (pixabay, wikimedia, openverse)
    own = [scene.get("image"), scene.get("image_alt")]
    allowed = (brands or set()) | _brands_in(" | ".join(q for q in own if q))
    queries = list(dict.fromkeys(q for q in own + [_shorter(q) for q in own] + (extra or [])
                                 if q and not (skip and skip & set(_name_words(q)))))
    cache = {} if cache is None else cache
    for q in queries:
        for source in order:
            if (source.__name__, q) not in cache:        # each search once per video
                cache[(source.__name__, q)] = source(q)
            for cand in cache[(source.__name__, q)]:
                keys = _image_keys(cand)
                if keys & used or not _brand_ok(cand, q, allowed):
                    continue
                used.update(keys)                         # tried: not again, downloaded or not
                if not _download(cand["url"], path):
                    continue
                digest = hashlib.sha1(path.read_bytes()).hexdigest()
                if digest in used:                        # the same picture under another name
                    continue
                used.add(digest)
                cand = dict(cand, path=path)
                return cand
    return None


def _person_name(story: Dict) -> str:
    """The story's person ("person": a Wikipedia title) without its "(investor)" part."""
    return re.sub(r"\s*\(.*?\)\s*", " ", story.get("person") or "").strip()


# a file of the person that doesn't show them: their signature, grave, house, book...
_NOT_PORTRAIT = re.compile(r"signature|autograph|grave|tomb|memorial|plaque|house|home|residence|building|"
                           r"headquarter|office|logo|book|cover|letter|document|map|stamp|coin|statue|bust|"
                           r"car\b|boat|yacht|ranch|estate|street|sign\b|billboard|poster|cartoon|caricature|"
                           r"protest|graffiti|mural|depot|railroad|railway|bank of|chronicle|newspaper|"
                           # a place named after them ("Griffin Applied Economics Incubator")
                           r"\b(?:incubator|institute|library|museum|stadium|arena|pavilion|auditorium|hall)s?\b", re.I)
_GROUP = re.compile(r"\b(?:and|with|meets?|meeting|visits?)\b|&|,.*,", re.I)


_HONORIFICS = {"mr", "mrs", "ms", "miss", "dr", "sir", "lord", "lady", "dame", "professor", "prof"}


def _other_person(title: str, name_words: List[str]) -> bool:
    """The file names someone else of that surname ("Gregory Soros", "Steinbrueck Soros"):
    a capitalised word right before the surname that is not one of the person's names."""
    toks = re.findall(r"[A-Za-zÀ-ÿ][\w'À-ÿ-]*|\d+", title)
    low = [t.lower() for t in toks]
    for n, t in enumerate(low):
        if t == name_words[-1] and n > 0:
            before = toks[n - 1]
            if before[0].isupper() and len(before) > 1 and not before.isdigit() and \
                    low[n - 1] not in name_words and low[n - 1].rstrip(".") not in _HONORIFICS:
                return True
    return False


def _longer_name(title: str, name_words: List[str]) -> bool:
    """The file names someone with a longer name ("John Templeton Lucas", a Victorian artist,
    for John Templeton): a capitalised word right after their full name."""
    toks = re.findall(r"[A-Za-zÀ-ÿ][\w'À-ÿ-]*|\d+", title)
    low = [t.lower() for t in toks]
    k = len(name_words)
    for n in range(len(low) - k):
        if low[n:n + k] == name_words and toks[n + k].istitle() and toks[n + k].isalpha() and len(toks[n + k]) > 2:
            return True
    return False


def _commons_files(params: Dict) -> List[Dict]:
    """Commons file pages for a generator query, as wikimedia() gives them (licensed for the
    video, jpeg / png, at least 400 x 400, nothing _unsafe); "text": the file's title,
    description and categories, "cats": its categories."""
    j = _wm_api(dict(params, prop="imageinfo", iiprop="url|extmetadata|size|mime", iiurlwidth=int(W * SCALE)))
    pages = sorted((j.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    out = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata") or {}
        lic = _license(_md(md, "LicenseShortName"))
        if not lic or ii.get("mime") not in ("image/jpeg", "image/png"):
            continue
        # 400 px: old portraits are small (Benjamin Graham's, 1950: 485 x 600); a portrait
        # sits on a blurred copy of itself, so it needn't fill the frame
        if (ii.get("width") or 0) < 400 or (ii.get("height") or 0) < 400:
            continue
        title = p.get("title", "").replace("File:", "")
        cats = _md(md, "Categories")
        text = " ".join((title, _md(md, "ImageDescription"), _md(md, "ObjectName"), cats))
        if _unsafe(text):
            continue
        out.append({"url": ii.get("thumburl") or ii.get("url"), "page": ii.get("descriptionurl", ""),
                    "author": _md(md, "Artist")[:60] or "Unknown",
                    "title": title.rsplit(".", 1)[0][:70], "license": lic, "source": "Wikimedia Commons",
                    "aspect": ii["width"] / ii["height"], "text": text, "cats": cats})
    return out


_WIKI = "https://en.wikipedia.org/w/api.php"
_WIKIDATA = "https://www.wikidata.org/w/api.php"

# words that tie a file or a Wikipedia article to the money world: a search hit for a name is
# only taken as that person when its text has one of them (or one of the story's own names)
_CONTEXT = {"investor", "investors", "investment", "investments", "investing", "fund", "funds", "finance",
            "financial", "financier", "banker", "banking", "bank", "business", "businessman", "businesswoman",
            "businessperson", "entrepreneur", "executive", "ceo", "chairman", "chairwoman", "founder",
            "economist", "economics", "billionaire", "capital", "hedge", "stock", "stocks", "trader",
            "trading", "speculator", "market", "markets", "exchange", "company", "corporation", "industrialist",
            "philanthropist", "politician", "minister", "governor", "president", "treasury", "reserve"}
_CONTEXT_STOP = {"this", "that", "when", "then", "after", "before", "under", "their", "they", "with", "from",
                 "into", "during", "while", "since", "about", "over", "later", "also", "only", "most", "first",
                 "years", "year", "street", "book", "world", "million", "billion", "dollars", "today", "there"}


def _context(story: Optional[Dict]) -> set:
    """_CONTEXT plus the story's own names (the capitalised words of its facts: Fidelity,
    Magellan...), less the person's names."""
    text = " ".join((story or {}).get("facts") or [])
    words = {w.lower() for w in re.findall(r"\b[A-Z][A-Za-z]{3,}", text)}
    return (_CONTEXT | words) - _CONTEXT_STOP - set(_name_words(_person_name(story or {})))


def _namesake(cats: str, name: str, theirs: set) -> bool:
    """The file is in the category of someone else of that name ("Peter Lynch (meteorologist)"
    for the investor Peter Lynch); `theirs`: the person's own names, lower case (their article's
    title, their Commons categories)."""
    return any(m.group(0).lower() not in theirs
               for m in re.finditer(re.escape(name) + r" \([^)|]*\)", cats or "", re.I))


def _wiki_page(title: str, words: List[str], context: set, check: bool) -> Dict:
    """The person's English Wikipedia page (pageimage, wikibase_item, description). `check`:
    the title is only a name the AI gave; the page (or a search's) must be no disambiguation
    page, have the name in its title and a `context` word in its description, else {}."""
    props = {"prop": "pageimages|pageprops|description", "piprop": "name",
             "ppprop": "wikibase_item|disambiguation"}
    j = _wm_api(dict(props, titles=title, redirects=1), _WIKI)
    page = next(iter((j.get("query") or {}).get("pages", {}).values()), {})
    if not check:
        return page

    def fits(p: Dict, redirected: bool = False) -> bool:
        # a redirect from the name is Wikipedia's own word for who it is ("Ned Johnson" ->
        # "Edward C. Johnson III"); else the name must be in the article's title
        return ("missing" not in p and "disambiguation" not in (p.get("pageprops") or {})
                and (redirected or all(w in _name_words(re.sub(r"\(.*?\)", " ", p.get("title", ""))) for w in words))
                and bool(context & set(_name_words(p.get("description", "")))))
    if fits(page, bool((j.get("query") or {}).get("redirects"))):
        return page
    j = _wm_api(dict(props, generator="search", gsrsearch=" ".join(words), gsrlimit=5), _WIKI)
    for p in sorted((j.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99)):
        if fits(p):
            return p
    return {}


def _people_key(name: str) -> str:
    """A person's name to look up in people_photos.json ("Howard Marks (investor)" -> "howard marks")."""
    return " ".join(_name_words(re.sub(r"\(.*?\)", " ", name or "")))


def manual_photos(title: str, folder: Path, tag: str = "person") -> List[Dict]:
    """The photos of a person added by hand in people_photos.json (by their name, or their
    Wikipedia title), copied to folder/<tag>m<n>. Each photo: "file" (in assets/people/) or
    "url", "license" (required: its license or the permission; who adds a photo answers for
    it), "author" and "source" (the on-screen credit), "page" (where it came from). They are
    trusted as they are: no filter, no look by Gemini. [] when the person has none."""
    if not PEOPLE_FILE.exists():
        return []
    try:
        book = json.loads(PEOPLE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        _log("{} unreadable ({}): no photos added by hand".format(PEOPLE_FILE.name, exc))
        return []
    key = _people_key(title)
    entries = next((v for k, v in book.items() if not k.startswith("_") and _people_key(k) == key), [])
    from PIL import Image
    out = []
    for n, e in enumerate(entries if isinstance(entries, list) else []):
        if not isinstance(e, dict):
            continue
        lic = str(e.get("license") or "").strip()
        if not lic or not (e.get("file") or e.get("url")):
            _log("{}: a photo of {} has no license or no file / url: left out".format(PEOPLE_FILE.name, title))
            continue
        if re.match(r"(?i)cc[ -]by", lic) and not e.get("author"):   # CC BY requires the credit
            _log("{}: a {} photo of {} has no author: left out".format(PEOPLE_FILE.name, lic, title))
            continue
        path = folder / "{}m{}".format(tag, n)
        if e.get("file"):
            src = PEOPLE_DIR / str(e["file"])
            if not src.is_file():
                _log("{}: {} not found in {}".format(PEOPLE_FILE.name, e["file"], PEOPLE_DIR))
                continue
            path.write_bytes(src.read_bytes())
        elif not _download(str(e["url"]), path):
            _log("{}: could not download {}".format(PEOPLE_FILE.name, e["url"]))
            continue
        try:
            with Image.open(path) as im:
                w, h = im.size
        except (OSError, ValueError):
            _log("{}: {} is no picture".format(PEOPLE_FILE.name, e.get("file") or e.get("url")))
            continue
        out.append({"path": path, "url": str(e.get("url") or ""), "page": str(e.get("page") or e.get("url") or ""),
                    "title": str(e.get("title") or title), "author": str(e.get("author") or ""),
                    "source": str(e.get("source") or ""), "license": lic, "aspect": w / h, "how": "manual",
                    "digest": hashlib.sha1(path.read_bytes()).hexdigest()})
    if out:
        _log("photos of {} added by hand: {}".format(title, len(out)))
    return out


def person_photos(title: str, folder: Path, context: set, most: int = 10, tag: str = "person",
                  check: bool = False) -> List[Dict]:
    """Photos of a real person (`title`: their English Wikipedia article, or their name),
    downloaded as folder/<tag><n>; only photos that surely show them:
      - their Wikipedia article's own picture;
      - Commons files that depict them (structured data: P180 = their Wikidata item);
      - the files of their Commons category (Wikidata P373) with their surname in the title;
      - a Commons search for their name: the full name in the title AND a `context` word
        (investor, fund, the story's companies...) in the file's text;
    never a namesake's ("Peter Lynch (meteorologist)"), a signature, grave, house, or
    anything _unsafe; portraits before group photos. `check`: see _wiki_page (a scene's
    other person: no photo rather than a namesake's). The photos added by hand
    (manual_photos) come first. [] when there is none (a person with no free photo
    anywhere, such as Peter Lynch, and none added by hand)."""
    name = re.sub(r"\s*\(.*?\)\s*", " ", title).strip()
    words = _name_words(name)
    if not words:
        return []
    manual = manual_photos(title, folder, tag)
    if len(manual) >= most:
        return manual[:most]
    surname = words[-1]
    page = _wiki_page(title, words, context, check)
    if check and not page:
        _log("no Wikipedia article sure to be {}: {}".format(name, "only the photos added by hand"
                                                             if manual else "no photo"))
        return manual
    title = page.get("title") or title
    found: List[Dict] = []
    if page.get("pageimage"):   # not on Commons (a non-free enwiki file) or not free: []
        found += [dict(c, how="lead") for c in _commons_files({"titles": "File:" + page["pageimage"]})]
    item = (page.get("pageprops") or {}).get("wikibase_item")
    cats: List[str] = []
    if item:
        found += [dict(c, how="depicts") for c in _commons_files(
            {"generator": "search", "gsrnamespace": 6, "gsrlimit": 30,
             "gsrsearch": "haswbstatement:P180={} filetype:bitmap".format(item)})]
        j = _wm_api({"action": "wbgetclaims", "entity": item, "property": "P373"}, _WIKIDATA)
        cats = [c["mainsnak"]["datavalue"]["value"] for c in (j.get("claims") or {}).get("P373", [])
                if (c.get("mainsnak") or {}).get("datavalue")]
    for cat in cats:     # their own category: the surname in the title is enough ("Msc2012 Soros Frank Plitt")
        found += [dict(c, how="category", need=[surname]) for c in _commons_files(
            {"generator": "categorymembers", "gcmtitle": "Category:" + cat, "gcmtype": "file", "gcmlimit": 50})]
    # a category named like them but not theirs on Wikidata, and a search, may be a namesake's
    for cat in dict.fromkeys(c for c in (title, name) if c not in cats):
        found += [dict(c, how="name", need=words) for c in _commons_files(
            {"generator": "categorymembers", "gcmtitle": "Category:" + cat, "gcmtype": "file", "gcmlimit": 50})]
    found += [dict(c, how="name", need=words) for c in _commons_files(
        {"generator": "search", "gsrnamespace": 6, "gsrlimit": 30, "gsrsearch": '"{}" filetype:bitmap'.format(name)})]
    theirs = {x.lower() for x in [title] + cats}
    pool, seen = [], set()
    for c in found:
        keys = _image_keys(c)      # "X (cropped)" is X again: one of them only
        if keys & seen:
            continue
        seen |= keys
        if c["how"] != "lead" and (_NOT_PORTRAIT.search(c["title"]) or _namesake(c.get("cats"), name, theirs)):
            continue
        if c.get("need") and (not all(w in _name_words(c["title"]) for w in c["need"])
                              or _other_person(c["title"], words)):
            continue
        if c["how"] == "name" and (not context & set(_name_words(c.get("text", "")))
                                   or _longer_name(c["title"], words)):
            continue
        pool.append(c)
    # the article's picture first (the best portrait), then single portraits, then group photos
    # (a title without their full name is often a crowd: "Msc2012 Monti Ackermann ... Soros")
    pool.sort(key=lambda c: (c["how"] != "lead", bool(_GROUP.search(re.sub(r"\(.*?\)", "", c["title"]))),
                             not all(w in _name_words(c["title"]) for w in words)))
    out = list(manual)          # the photos added by hand first
    for n, c in enumerate(pool):
        if len(out) >= most:
            break
        path = folder / "{}{}".format(tag, n)
        if not _download(c["url"], path):
            continue
        digest = hashlib.sha1(path.read_bytes()).hexdigest()
        if any(p["digest"] == digest for p in out):
            continue
        out.append(dict(c, path=path, digest=digest))
    _log("photos of {}: {} (of {} candidates){}".format(name, len(out) - len(manual), len(pool),
                                                        ", {} added by hand".format(len(manual)) if manual else ""))
    return out


def person_pictures(story: Optional[Dict], folder: Path, most: int = 10) -> List[Dict]:
    """Photos of the story's person (its "person": their English Wikipedia article), as
    person_photos finds them; [] for a story without "person"."""
    if not (story or {}).get("person"):
        return []
    return [dict(p, person=True) for p in person_photos(story["person"], folder, _context(story), most)]


_SILHOUETTE = ('<svg viewBox="0 0 100 100"><circle cx="50" cy="37" r="18" fill="#c6d3f5"/>'
               '<path d="M12 108c1-30 17-46 38-46s37 16 38 46z" fill="#c6d3f5"/></svg>')


def person_card(story: Dict, folder: Path) -> Optional[Dict]:
    """For a person with no free photo anywhere (Peter Lynch): a card with their name and
    what they are known for, shown where their photo would be (the video's first picture);
    no credit, never the thumbnail. None for a story without "person"."""
    en = _person_name(story)
    if not en:
        return None
    th, _, role = (story.get("name_th") or "").partition(":")
    page = _page('<div class="w"><div class="ph">{}</div><div class="n">{}</div><div class="e">{}</div>'
                 '<div class="r">{}</div></div>'.format(_SILHOUETTE, html.escape(th.strip() or en),
                                                         html.escape(en if th.strip() else ""),
                                                         html.escape(role.strip())),
                 "body{" + _GRADIENT + "}.w{position:absolute;left:0;right:0;top:120px;display:flex;"
                 "flex-direction:column;align-items:center;text-align:center;padding:0 240px}"
                 ".ph{width:260px;height:260px;border-radius:50%;border:8px solid #ffd43b;overflow:hidden;"
                 "background:rgba(255,255,255,.08);box-shadow:0 0 80px rgba(255,212,59,.25)}"
                 ".ph svg{width:100%;height:100%;display:block}"
                 ".n{font-size:96px;font-weight:700;margin-top:30px;line-height:1.2}"
                 ".e{font-size:44px;font-weight:500;color:#ffd43b;margin-top:4px;letter-spacing:1px}"
                 ".r{font-size:38px;color:#c6d3f5;margin-top:18px;line-height:1.4}")
    png = folder / "person_card.png"
    try:
        _shoot((page, png, W, H, SCALE, False))
    except (subprocess.SubprocessError, OSError) as exc:
        _log("no card for {}: {}".format(en, type(exc).__name__))
        return None
    return {"path": png, "aspect": W / H, "url": "", "page": "", "title": en, "author": "", "license": "",
            "source": "", "card": True, "person": True, "digest": hashlib.sha1(png.read_bytes()).hexdigest()}


def company_logo(story: Optional[Dict]) -> Optional[Path]:
    """The logo of the company the story is about (assets/companies/<story id>.png), or None."""
    path = LOGO_DIR / "{}.png".format((story or {}).get("id"))
    return path if (story or {}).get("company") and path.is_file() else None


def company_card(story: Optional[Dict], folder: Path) -> Optional[Dict]:
    """The company the story is about: its logo on a white panel (without a logo file: its name
    in large letters) and what the story tells. The video's first picture, so the brand on
    screen is surely the right one; no credit. None for a story without "company"."""
    company = (story or {}).get("company")
    if not company:
        return None
    logo = company_logo(story)
    mark = '<img src="{}">'.format(logo.as_uri()) if logo else '<div class="x">{}</div>'.format(html.escape(company))
    tells = (story.get("name_th") or "").partition(":")[2].strip()
    page = _page('<div class="w"><div class="p">{}</div><div class="n">{}</div><div class="r">{}</div></div>'.format(
        mark, html.escape(company), html.escape(tells)),
        "body{" + _GRADIENT + "}.w{position:absolute;left:0;right:0;top:130px;display:flex;"
        "flex-direction:column;align-items:center;text-align:center;padding:0 300px}"
        ".p{width:1000px;height:430px;background:#fff;border-radius:36px;display:flex;align-items:center;"
        "justify-content:center;box-shadow:0 20px 90px rgba(0,0,0,.45)}"
        ".p img{width:800px;height:310px;object-fit:contain}"
        ".x{font-size:120px;font-weight:700;color:#081633;line-height:1.1;padding:0 40px}"
        ".n{font-size:72px;font-weight:700;margin-top:34px;line-height:1.2}"
        ".r{font-size:40px;color:#c6d3f5;margin-top:8px;line-height:1.4}")
    png = folder / "company_card.png"
    try:
        _shoot((page, png, W, H, SCALE, False))
    except (subprocess.SubprocessError, OSError) as exc:
        _log("no card for {}: {}".format(company, type(exc).__name__))
        return None
    if not logo:
        _log("no logo of {} ({}/{}.png): its name is shown".format(company, LOGO_DIR.name, story["id"]))
    return {"path": png, "aspect": W / H, "url": "", "page": "", "title": company, "author": "", "license": "",
            "source": "", "card": True, "digest": hashlib.sha1(png.read_bytes()).hexdigest()}


def _about_person(s: Dict, story: Dict) -> bool:
    """The scene talks about the story's person: the AI named them as its "person", their
    Thai surname is in the narration, or their English surname in its picture phrases."""
    en = _name_words(_person_name(story))
    th = (story.get("name_th") or "").split(":")[0].split()
    who = _name_words(re.sub(r"\(.*?\)", " ", s.get("person") or ""))
    return bool((en and who and who[-1] == en[-1]) or (th and th[-1] in s["say"]) or
                (en and en[-1] in _name_words("{} {}".format(s.get("image") or "", s.get("image_alt") or ""))))


VET_PROMPT = """You check the pictures of a family-friendly Thai YouTube documentary about investing
({about}); this video: {name_en}.
Each picture below follows a line with its number and the phrase it was found for (what the
scene talks about). For each picture answer "ok": false when it shows ANY of these:
- nudity or partial nudity (paintings and statues too), sexual or suggestive content, people
  in underwear or swimwear;
- violence, blood, injury, death, dead bodies, graves, weapons, war, disasters, accidents,
  hate symbols, drugs, alcohol;
- anything gloomy, sad, scary, disgusting or shocking;
- graffiti, murals, street art, political or propaganda art, kissing, tattoos, protests;
- something that does not show what its phrase names and is no plain money or business
  picture either (a random street, car, landscape, animal, toy, meme or band);
- the logo, sign, building, shop or product of a company that is neither {company} nor named in
  its phrase (Google's offices in a story about Nvidia), even when it is a fine business picture.
Otherwise "ok": true. When unsure, answer false.
Answer only with JSON: {{"pictures": [{{"i": 0, "ok": true, "why": "a few English words"}}]}}"""


def _small_jpeg(path: Path) -> Optional[str]:
    """The picture at most 512 px, as base64 JPEG (a light request), or None."""
    from PIL import Image
    try:
        im = Image.open(path).convert("RGB")
        im.thumbnail((512, 512))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=70)
    except (OSError, ValueError):
        return None
    return base64.b64encode(buf.getvalue()).decode()


def vet_pictures(items: List[Tuple[Dict, str]], story: Optional[Dict]) -> Dict[int, Optional[bool]]:
    """{id(pic): ok} for each (picture, its phrase): Gemini looks at the pictures, 12 a
    request, and turns down nudity (in art too), violence, death, gloom and pictures off the
    subject, which no title or tag filter catches (Commons' "Bathers" is a nude painting).
    None: not looked at (no answer from Gemini); the word filter (_unsafe) still applied."""
    out: Dict[int, Optional[bool]] = {}
    for at in range(0, len(items), 12):
        batch, parts = items[at:at + 12], []
        for n, (pic, phrase) in enumerate(batch):
            data = _small_jpeg(pic["path"])
            if data is None:
                out[id(pic)] = False
                continue
            parts += [{"text": "Picture {}: {}".format(n, phrase or pic.get("title") or "-")},
                      {"inline_data": {"mime_type": "image/jpeg", "data": data}}]
        if not parts:
            continue
        prompt = VET_PROMPT.format(about=ABOUT, name_en=(story or {}).get("name_en", ""),
                                   company=(story or {}).get("company") or "the subject of this video")
        raw, _ = _gemini(prompt, parts, temperature=0.1, rows="pictures")
        if not (raw or {}).get("pictures"):     # every model busy: once more, a minute later
            time.sleep(60)
            raw, _ = _gemini(prompt, parts, temperature=0.1, rows="pictures")
        answers = {}
        for x in (raw or {}).get("pictures") or []:
            try:
                answers[int(x["i"])] = (x.get("ok") is not False, str(x.get("why") or ""))
            except (KeyError, TypeError, ValueError):
                continue
        if not answers:
            _log("pictures not looked at (no answer from Gemini): {} kept".format(len(batch)))
        for n, (pic, phrase) in enumerate(batch):
            if id(pic) in out:
                continue
            ok, why = answers.get(n, (None, ""))
            out[id(pic)] = ok
            if not ok:
                _log("picture turned down ({}): {} [{}]".format(why[:60], (pic.get("title") or "")[:60], phrase[:40]))
    return out


def pictures(scenes: List[Dict], folder: Path, story: Optional[Dict] = None) -> List[Dict]:
    """scene["pic"] for each narrated scene, a new picture for every one: its own phrases,
    then the story's subject, then broader money photos. Only when every source is empty
    does a scene reuse a picture: the least used one, never the one just before it.
    A story about a person (its "person"): their photos (person_pictures) open the video
    and go on every scene that talks about them, and on any scene that has gone 4 scenes
    without them; a scene whose own phrases find nothing shows them again instead of a
    broad money photo. A person with no free photo anywhere: their name card (person_card)
    opens the video instead. A story about a company: its logo (company_card) opens the video,
    and no picture names another company (_brand_ok). A scene about another real person (its "person"): their photo
    when one surely shows them (person_photos). A phrase with a person's surname is never
    searched (it finds namesakes). Returns the story person's photos ([] for other stories)."""
    subject = (story.get("company") or re.split(r"[:(]", story["name_en"])[0].strip()) if story else ""
    brands = _own_brands(story)
    own = person_pictures(story, folder) if story else []
    card = person_card(story, folder) if story and story.get("person") and not own else company_card(story, folder)
    faces = own or ([card] if card else [])     # what shows the story's person (or company)
    context = _context(story)
    extra = ([subject] if subject else []) + ([] if own else _FALLBACK_QUERIES)
    skip = set(_name_words(_person_name(story or {}))[-1:])
    used, cache, got, uses, others = set(), {}, [], {}, {}
    for p in faces:
        used |= _image_keys(p) | {p["digest"]}
    fresh = list(faces)                     # the person's photos not shown yet
    prev, found, reused, since = None, 0, 0, 0

    def least_used(pics):
        return min((p for p in pics if p is not prev), key=lambda p: uses.get(id(p), 0), default=pics[0])

    def other_photo(name: str) -> Optional[Dict]:
        """A photo of another real person, not shown before; their photos are looked up once."""
        words = _name_words(re.sub(r"\(.*?\)", " ", name))
        if not words:
            return None
        skip.add(words[-1])
        key = " ".join(words)
        if key not in others:      # at most 8 other people a video (each lookup is ~6 requests)
            others[key] = person_photos(name, folder, context, most=3, tag="who{}_".format(len(others)),
                                        check=True) if len(others) < 8 else []
        while others[key]:
            p = others[key].pop(0)
            if _image_keys(p) & used or p["digest"] in used:
                continue
            used.update(_image_keys(p) | {p["digest"]})
            return dict(p, who=name)
        return None

    for i, s in enumerate(scenes):
        if s["type"] != "say":
            continue
        about = bool(story) and _about_person(s, story)
        pic = None
        if faces and (prev is None or about or since >= 4):
            pic = fresh.pop(0) if fresh else None
        if pic is None and s.get("person") and not about:
            pic = other_photo(s["person"])
        if pic is None:
            pic = find_image(s, used, folder / "img{}".format(i), extra, cache, skip, brands)
            if pic:
                found += 1
                got.append(pic)
        if pic is None and any(p is not prev for p in faces):   # nothing for this scene: the person again
            reused += 1
            pic = least_used(faces)
        if pic is None and got:
            reused += 1
            pic = least_used(got)
        if pic:
            uses[id(pic)] = uses.get(id(pic), 0) + 1
        since = 0 if pic and pic.get("person") else since + 1
        s["pic"] = prev = pic
    # Gemini looks at the searched pictures (the people's verified photos and the card need no
    # look): one turned down is replaced by a new search's picture, looked at in turn; one
    # turned down again, by a picture already passed
    checked: Dict[int, Optional[bool]] = {}
    turned = 0
    for rnd in range(2):
        todo: Dict[int, Tuple[Dict, str]] = {}
        for s in scenes:
            p = s.get("pic")
            if s["type"] == "say" and p and not (p.get("person") or p.get("who") or p.get("card")) and id(p) not in checked:
                todo.setdefault(id(p), (p, s.get("image") or s.get("image_alt") or ""))
        if not todo:
            break
        # not looked at (Gemini busy): the first pictures are kept, a replacement is not (a
        # picture already passed takes its place)
        checked.update({k: ((rnd == 0) if ok is None else ok)
                        for k, ok in vet_pictures(list(todo.values()), story).items()})
        bad = {k for k, ok in checked.items() if not ok}
        if not any(id(s.get("pic")) in bad for s in scenes if s.get("pic")):
            break
        passed = [p for p in got if checked.get(id(p))] + faces
        prev = None
        for i, s in enumerate(scenes):
            if s["type"] != "say":
                continue
            if s.get("pic") and id(s["pic"]) in bad:
                turned += 1
                new = find_image(s, used, folder / "img{}_{}".format(i, rnd + 1), extra, cache, skip, brands) \
                    if rnd == 0 else None
                if new:
                    got.append(new)
                else:
                    shown_n = {}
                    for x in scenes:
                        if x.get("pic"):
                            shown_n[id(x["pic"])] = shown_n.get(id(x["pic"]), 0) + 1
                    new = min((p for p in passed if p is not prev), key=lambda p: shown_n.get(id(p), 0),
                              default=None)
                s["pic"] = new
            prev = s.get("pic")
    if turned:
        _log("pictures: {} turned down by the look and replaced".format(turned))
    n = sum(1 for s in scenes if s["type"] == "say")
    shown = sum(1 for s in scenes if s["type"] == "say" and (s.get("pic") or {}).get("person"))
    who = sorted({s["pic"]["who"] for s in scenes if (s.get("pic") or {}).get("who")})
    _log("pictures: {} new for {} scenes{}{}{}".format(
        found, n, ", {} reused (no new picture anywhere)".format(reused) if reused else "",
        ", {} of them show {}{}".format(shown, _person_name(story), " (name card: no free photo)" if card else "")
        if faces and story.get("person") else "", ", photos of {}".format(", ".join(who)) if who else ""))
    return own


# ---------- the frames (headless Chrome) ----------

def _faces() -> str:
    return "".join("@font-face{{font-family:K;src:url('{}');font-weight:{}}}".format(
        (mv._FONTS / "Kanit-{}.ttf".format(n)).as_uri(), w)
        for n, w in (("Regular", 400), ("Medium", 500), ("SemiBold", 600), ("Bold", 700)))


def _page(body: str, css: str, w: int = W, h: int = H, transparent: bool = False) -> str:
    bg = "transparent" if transparent else "#050d22"
    return ('<!doctype html><html><head><meta charset="utf-8"><style>{}*{{box-sizing:border-box;margin:0;padding:0}}'
            'html,body{{width:{}px;height:{}px;overflow:hidden;background:{};font-family:K,"Noto Sans CJK SC","Noto Sans",sans-serif;color:#eef3ff}}'
            '{}</style></head><body>{}</body></html>').format(_faces(), w, h, bg, css, body)


_GRADIENT = ("background:radial-gradient(1200px 800px at 85% -10%,#1e4fd8 0%,rgba(30,79,216,0) 60%),"
             "radial-gradient(1000px 900px at -10% 110%,#0c7c74 0%,rgba(12,124,116,0) 58%),"
             "linear-gradient(180deg,#081633 0%,#050d22 100%)")


def bg_picture(pic: Optional[Dict], heading: str) -> str:
    """A picture filling the frame; one of another shape sits on a blurred copy of itself."""
    if not pic:
        return _page('<div class="t">{}</div>'.format(html.escape(heading)),
                     "body{" + _GRADIENT + "}.t{position:absolute;inset:0;display:flex;align-items:center;"
                     "justify-content:center;font-size:84px;font-weight:700;padding:0 160px;text-align:center}")
    src = Path(pic["path"]).as_uri()
    if 1.45 <= pic.get("aspect", 1.78) <= 2.1:
        return _page('<img class="full" src="{}">'.format(src),
                     ".full{width:100%;height:100%;object-fit:cover}")
    return _page('<img class="blur" src="{0}"><img class="mid" src="{0}">'.format(src),
                 ".blur{position:absolute;inset:-60px;width:calc(100% + 120px);height:calc(100% + 120px);"
                 "object-fit:cover;filter:blur(40px) brightness(.45)}"
                 ".mid{position:absolute;inset:0;margin:auto;max-width:100%;max-height:100%;object-fit:contain;"
                 "box-shadow:0 0 80px rgba(0,0,0,.6)}")


def bg_card(n: int, heading: str) -> str:
    return _page('<div class="w"><div class="n">{}</div><div class="h">{}</div><div class="b">{}</div></div>'.format(
        html.escape(_TH_CHAPTER.format(n)), html.escape(heading), html.escape(_TH_BRAND)),
        "body{" + _GRADIENT + "}.w{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;"
        "justify-content:center;text-align:center;padding:0 160px}"
        ".n{font-size:40px;font-weight:600;color:#081633;background:#ffd43b;border-radius:40px;padding:6px 34px}"
        ".h{font-size:96px;font-weight:700;margin-top:34px;line-height:1.25}"
        ".b{position:absolute;bottom:70px;font-size:30px;color:#9fb4e6}")


def bg_end() -> str:
    logo = '<img src="{}">'.format(mv._LOGO.as_uri()) if mv._LOGO.exists() else ""
    return _page('<div class="w">{}<div class="t">{}</div><div class="s">{}</div><div class="d">{}</div></div>'.format(
        logo, html.escape(_TH_FOLLOW), html.escape(_TH_FOLLOW_SUB), html.escape(_TH_DISCLAIMER)),
        "body{" + _GRADIENT + "}.w{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;"
        "justify-content:center}img{width:360px;height:360px;filter:drop-shadow(0 0 60px rgba(255,190,60,.35))}"
        ".t{font-size:80px;font-weight:700;margin-top:40px}.s{font-size:40px;color:#c6d3f5;margin-top:10px}"
        ".d{font-size:28px;color:#8fa3d6;margin-top:50px}")


def bg_chart(data: Dict) -> str:
    """The index around the crash: line, peak, low and the fall, from Yahoo's closes."""
    pts = data["points"]
    step = max(1, len(pts) // 600)
    pts = pts[::step] + ([pts[-1]] if (len(pts) - 1) % step else [])
    x0, x1, y0, y1 = 150, 1790, 250, 880
    vmin, vmax = min(v for _, v in pts), max(v for _, v in pts)
    pad = (vmax - vmin) * 0.08
    vmin, vmax = (max(0.0, vmin - pad) if vmin >= 0 else vmin - pad), vmax + pad   # no price below 0 on the axis
    d0, d1 = pts[0][0].toordinal(), pts[-1][0].toordinal()

    def xy(d: date, v: float) -> Tuple[float, float]:
        return (x0 + (d.toordinal() - d0) / max(1, d1 - d0) * (x1 - x0), y1 - (v - vmin) / (vmax - vmin) * (y1 - y0))

    line = " ".join("{:.1f},{:.1f}".format(*xy(d, v)) for d, v in pts)
    area = "{:.1f},{} {} {:.1f},{}".format(x0, y1, line, x1, y1)
    grid = []
    for k in range(5):
        v = vmin + (vmax - vmin) * k / 4
        y = y1 - (y1 - y0) * k / 4
        grid.append('<line x1="{}" x2="{}" y1="{:.0f}" y2="{:.0f}" class="g"/><text x="{}" y="{:.0f}" class="ax" '
                    'text-anchor="end">{}</text>'.format(x0, x1, y, y, x0 - 16, y + 9, "{:,.0f}".format(v)))
    months = (d1 - d0) / 30.4
    every = 1 if months <= 15 else 3 if months <= 30 else 12
    years = months / 12          # a long chart (e.g. 45 years): a label every 2, 5 or 10 years
    ystep = 1 if years <= 15 else 2 if years <= 30 else 5 if years <= 75 else 10
    d = date(pts[0][0].year, pts[0][0].month, 1)
    while d.toordinal() <= d1:
        if d.toordinal() >= d0 and (d.month - 1) % every == 0 and (every < 12 or d.year % ystep == 0):
            x = xy(d, vmin)[0]
            label = str(d.year) if every == 12 else "{} {}".format(ai._TH_MONTHS[d.month - 1], str(d.year)[2:])
            grid.append('<line x1="{0:.0f}" x2="{0:.0f}" y1="{1}" y2="{2}" class="g"/><text x="{0:.0f}" y="{3}" '
                        'class="ax" text-anchor="middle">{4}</text>'.format(x, y0, y1, y1 + 44, label))
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    (pd_, pv), (ld, lv) = data["peak"], data["low"]
    px, py = xy(pd_, pv)
    lx, ly = xy(ld, lv)

    def label(x, y, head, val, when, beside):
        if beside and y > y1 - 25:       # a low on the bottom edge (axis from 0): above it, clear of the years
            beside = False
        anchor = "start" if x < (x0 + x1) / 2 else "end"
        dx = (34 if anchor == "start" else -34) if beside else (22 if anchor == "start" else -22)
        y = y - 8 if beside else y - 64
        return ('<text x="{x:.0f}" y="{y:.0f}" text-anchor="{a}" class="lh">{h} {v}</text>'
                '<text x="{x:.0f}" y="{y2:.0f}" text-anchor="{a}" class="ld">{w}</text>').format(
            x=x + dx, y=y, y2=y + 36, a=anchor, h=html.escape(head), v=_fmt(val), w=html.escape(th_date(when)))

    # the fall's big number: the free spot (no line, no label under it) nearest the fall's middle
    xys = [xy(d, v) for d, v in pts]
    dots = []
    for (ax, ay), (bx, by) in zip(xys, xys[1:]):
        n = max(1, int(max(abs(bx - ax), abs(by - ay)) / 8))
        dots += [(ax + (bx - ax) * k / n, ay + (by - ay) * k / n) for k in range(n)]
    taken = [(px - 340, py - 110, px + 340, py - 10), (lx - 420, ly - 50, lx + 420, ly + 40)]
    bw, bh = 400, 110                     # the number's box (96px text)
    cx, cy = (px + lx) / 2, (py + ly) / 2
    mx, my, best = cx, y0 + 60, None
    for gx in range(int(x0 + bw / 2), int(x1 - bw / 2), 40):
        for gy in range(int(y0 + bh / 2), int(y1 - bh / 2), 30):
            box = (gx - bw / 2, gy - bh / 2, gx + bw / 2, gy + bh / 2)
            if any(box[0] < x < box[2] and box[1] - 20 < y < box[3] + 20 for x, y in dots):
                continue
            if any(box[0] < t[2] and t[0] < box[2] and box[1] < t[3] and t[1] < box[3] for t in taken):
                continue
            dist = (gx - cx) ** 2 + (gy - cy) ** 2
            if best is None or dist < best:
                best, mx, my = dist, gx, gy + 34     # text baseline
    svg = ('<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
           '<defs><linearGradient id="f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3b82f6" '
           'stop-opacity=".45"/><stop offset="1" stop-color="#3b82f6" stop-opacity="0"/></linearGradient></defs>'
           '{grid}<polygon points="{area}" fill="url(#f)"/><polyline points="{line}" fill="none" stroke="#7fb2ff" '
           'stroke-width="4" stroke-linejoin="round"/>'
           '<line x1="{px:.0f}" y1="{py:.0f}" x2="{lx:.0f}" y2="{ly:.0f}" stroke="{dash}" stroke-width="3" '
           'stroke-dasharray="10 8"/>'
           '<circle cx="{px:.0f}" cy="{py:.0f}" r="12" fill="#ffd43b"/><circle cx="{lx:.0f}" cy="{ly:.0f}" r="12" '
           'fill="#ff5a5a"/>{lp}{ll}'
           '<text x="{mx:.0f}" y="{my:.0f}" text-anchor="middle" class="pct">{pct}%</text></svg>').format(
        w=W, h=H, grid="".join(grid), area=area, line=line, px=px, py=py, lx=lx, ly=ly,
        lp=label(px, py, _TH_PEAK, pv, pd_, False), ll=label(lx, ly, _TH_LOW, lv, ld, True),
        mx=mx, my=my, pct=chart_pct(data), dash="#51cf66" if data.get("rise") else "#ff5a5a")
    return _page('<div class="t">{}</div>{}<div class="src">{}: Yahoo Finance ({})</div>'.format(
        html.escape(data["name_th"]), svg, _TH_DATA, html.escape(data["symbol"])),
        "body{" + _GRADIENT + "}svg{position:absolute;inset:0}.t{position:absolute;left:150px;top:120px;font-size:52px;"
        "font-weight:700}.src{position:absolute;right:130px;bottom:40px;font-size:24px;color:#8fa3d6}"
        ".g{stroke:rgba(255,255,255,.12);stroke-width:2}.ax{fill:#9fb4e6;font-size:26px;font-family:K}"
        ".lh{fill:#fff;font-size:34px;font-weight:600;font-family:K}.ld{fill:#c6d3f5;font-size:26px;font-family:K}"
        ".pct{fill:" + ("#51cf66" if data.get("rise") else "#ff6b6b") + ";font-size:96px;font-weight:700;"
        "font-family:K;paint-order:stroke;stroke:#050d22;stroke-width:10px}")


# Where a subtitle's lines break. Chrome's own line breaking cuts wherever its dictionary ends
# a word, also inside compounds ("พื้น|ฐาน", "ผล|ตอบแทน", "ธนาคาร|กลาง"). _SUB_JS lays the lines
# out itself: each place between the dictionary's words costs something (a space nothing,
# before one of _SUB_BREAKS a little, unless it makes a pair of _SUB_PAIRS; any other word
# boundary a lot; a space right after a number, before its unit, more; inside "S&P" /
# "+14.38", or before ฯ / ๆ, never), and the cheapest layout
# wins, measured in the subtitle's font: few lines, even lengths, breaks at the right places.
# More lines than the frame has room for (_sub's `most`): the fewest lines, breaking where it must.
_SUB_BREAKS = ("ที่", "และ", "แต่", "ซึ่ง", "เพราะ", "เพื่อ", "โดย", "หรือ", "ก็", "เป็น", "จน", "จนกระทั่ง",
               "จาก", "ของ", "ให้", "ทำให้", "กับ", "ใน", "ว่า", "คือ", "เมื่อ", "หาก", "ถ้า", "จึง", "การ",
               "ความ", "ตาม", "ด้วย", "ต่อ", "ยัง", "อาจ", "จะ", "ได้", "ด้าน")
_SUB_PAIRS = {"ที่": ["อยู่"], "ให้": ["ทำ"], "ได้": ["ไม่", "ทำ"], "จะ": ["ก็"], "การ": ["ต้อง"]}
_SUB_JS = r"""<script>(function(){var B=new Set(%s),P=%s,G=new Intl.Segmenter('th',{granularity:'word'});
function esc(t){return t.replace(/&/g,'&amp;').replace(/</g,'&lt;')}
function th(t){return /[\u0e00-\u0e7f]/.test(t)}
document.fonts.ready.then(function(){document.querySelectorAll('.sub span').forEach(function(el){
var cs=getComputedStyle(el),cx=document.createElement('canvas').getContext('2d');
cx.font=cs.fontWeight+' '+cs.fontSize+' '+cs.fontFamily;
var W=(el.parentNode.getBoundingClientRect().width-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight))*0.96;
var k=Array.from(G.segment(el.textContent)).map(function(g){return g.segment}),n=k.length;
function sp(t){return /^\s+$/.test(t)}
function cost(i){var t=k[i],p=k[i-1];
if(sp(t)||sp(p)){var a=sp(p)?k[i-2]:p,b=sp(t)?k[i+1]:t;
return a&&b&&/\d%%?$/.test(a)&&th(b)?6:0}
if(/^[\u0e2f\u0e46]/.test(t)||(!th(t)&&!th(p)))return 1e9;
if(B.has(t)&&!(P[t]&&P[t].indexOf(p)>=0))return 1;
if(!th(t)||!th(p))return 2;
return 9}
function lay(per){var best=[0],from=[0];
for(var j=1;j<=n;j++){best[j]=1e18;
for(var i=j-1;i>=0;i--){var w=cx.measureText(k.slice(i,j).join('').trim()).width;
if(w>W&&j-i>1)break;
var c=best[i]+(i?cost(i):0)+per+4*Math.pow(Math.max(0,W-w)/W,2);
if(c<best[j]){best[j]=c;from[j]=i}}}
var out=[];for(var j=n;j>0;j=from[j])out.unshift(k.slice(from[j],j).join('').trim());return out}
var lines=lay(5);if(lines.length>(+el.parentNode.dataset.most||3))lines=lay(60);
el.innerHTML=lines.filter(function(x){return x}).map(esc).join('<br>');el.style.whiteSpace='nowrap'})})})()</script>""" % (
    json.dumps(list(_SUB_BREAKS), ensure_ascii=False), json.dumps(_SUB_PAIRS, ensure_ascii=False))


def _sub(text: str, most: int) -> str:
    """The subtitle's markup (a .sub div; empty without text), with its line breaks (_SUB_JS);
    `most`: the lines it has room for before it breaks words to fit."""
    return '<div class="sub" data-most="{}"><span>{}</span></div>{}'.format(
        most, html.escape(text), _SUB_JS) if text else ""


def overlay(heading: str, text: str, credit: str) -> str:
    """What sits still over the moving picture: the chapter, the brand, the subtitle, the credit."""
    sub = _sub(text, 2)                  # grows up over the picture: 2 lines
    cr = '<div class="cr">{}</div>'.format(html.escape(credit)) if credit else ""
    return _page('<div class="ch">{}</div><div class="br">{}</div>{}{}'.format(
        html.escape(heading), html.escape(_TH_BRAND), sub, cr),
        ".ch{position:absolute;left:56px;top:44px;font-size:28px;font-weight:600;color:#081633;background:#ffd43b;"
        "border-radius:30px;padding:4px 22px;box-shadow:0 4px 20px rgba(0,0,0,.35)}"
        ".br{position:absolute;right:56px;top:48px;font-size:26px;font-weight:500;color:rgba(255,255,255,.8);"
        "text-shadow:0 2px 8px rgba(0,0,0,.8)}"
        ".sub{position:absolute;left:180px;right:180px;bottom:84px;text-align:center}"
        ".sub span{display:inline;font-size:46px;font-weight:500;line-height:1.55;color:#fff;"
        "background:rgba(5,13,34,.72);padding:6px 22px;border-radius:12px;-webkit-box-decoration-break:clone;"
        "box-decoration-break:clone}"
        ".cr{position:absolute;right:24px;bottom:18px;font-size:17px;color:rgba(255,255,255,.75);"
        "text-shadow:0 1px 4px #000;max-width:900px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
        transparent=True)


def thumbnail_page(pic: Optional[Dict], text: str, data: Optional[Dict], year: str, badge_text: str = "",
                   logo: Optional[Path] = None) -> str:
    """`logo`: the company's logo, on a white panel at the top right."""
    img = ('<img class="bg" src="{}">'.format(Path(pic["path"]).as_uri()) if pic else "")
    if pic and pic.get("person"):
        # the person whole on the right (a portrait cropped to 16:9 loses their face), on a
        # blurred copy of the photo; the title stays on the left
        src = Path(pic["path"]).as_uri()
        w = int(min(max(pic.get("aspect", 0.8), 0.6), 1.0) * 720)
        img = ('<img class="bg blur" src="{0}"><img class="who" src="{0}" style="width:{1}px">'
               '<div class="fade" style="right:{1}px"></div>').format(src, w)
    badge_text = badge_text or (chart_pct(data, 0) + "%" if data else "")
    # green for a gain (a rise chart, or a badge like "29%/ปี" with no chart); red for a fall
    green = not badge_text.startswith("-") and (not data or bool(data.get("rise")))
    badge = '<div class="pct{}">{}</div>'.format(" up" if green else "", html.escape(badge_text)) if badge_text else ""
    mark = '<div class="logo"><img src="{}"></div>'.format(logo.as_uri()) if logo else ""
    return _page('{}<div class="shade"></div>{}<div class="yr">{}</div><div class="t">{}</div>{}<div class="br">{}</div>'.format(
        img, mark, html.escape(year), html.escape(text), badge, html.escape(_TH_BRAND)),
        "body{" + _GRADIENT + "}.bg{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}"
        ".shade{position:absolute;inset:0;background:linear-gradient(90deg,rgba(5,13,34,.95) 0%,rgba(5,13,34,.75) 45%,"
        "rgba(5,13,34,.1) 100%)}.yr{position:absolute;left:56px;top:48px;font-size:44px;font-weight:700;color:#081633;"
        "background:#ffd43b;border-radius:14px;padding:0 20px}"
        ".t{position:absolute;left:56px;top:150px;width:880px;font-size:88px;font-weight:700;line-height:1.15;"
        "color:#fff;text-shadow:0 6px 24px rgba(0,0,0,.8)}"
        ".pct{position:absolute;right:50px;bottom:60px;font-size:120px;font-weight:700;color:#fff;background:#e03131;"
        "border-radius:20px;padding:0 26px;transform:rotate(-4deg);box-shadow:0 10px 40px rgba(0,0,0,.5)}"
        ".pct.up{background:#2f9e44}"
        ".br{position:absolute;left:56px;bottom:40px;font-size:30px;color:#c6d3f5}"
        ".blur{filter:blur(36px) brightness(.5);transform:scale(1.15)}"
        ".who{position:absolute;right:0;top:0;height:720px;object-fit:cover;object-position:50% 18%;z-index:2}"
        ".fade{position:absolute;top:0;width:160px;height:720px;transform:translateX(80px);z-index:2;"
        "background:linear-gradient(90deg,rgba(5,13,34,.9),rgba(5,13,34,0))}"
        ".t,.yr,.pct,.br,.logo{z-index:3}"
        ".logo{position:absolute;right:50px;top:48px;width:290px;height:170px;background:#fff;border-radius:20px;"
        "display:flex;align-items:center;justify-content:center;box-shadow:0 10px 40px rgba(0,0,0,.5)}"
        ".logo img{width:242px;height:126px;object-fit:contain}"
        + (".t{{width:{}px}}.shade{{background:linear-gradient(90deg,rgba(5,13,34,.95) 0%,rgba(5,13,34,.85) 60%,"
           "rgba(5,13,34,.3) 100%)}}".format(1280 - 56 - 40 - int(min(max(pic.get("aspect", 0.8), 0.6), 1.0) * 720) + 60)
           if pic and pic.get("person") else ""), w=1280, h=720)


def _shoot(job: Tuple[str, Path, int, int, float, bool]) -> Path:
    page, png, w, h, scale, transparent = job
    src = png.with_suffix(".html")
    src.write_text(page, encoding="utf-8")
    flags = ["--no-sandbox"] if sys.platform.startswith("linux") else []
    if transparent:
        flags.append("--default-background-color=00000000")
    subprocess.run([mv._chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars"] + flags + [
                    "--force-device-scale-factor={}".format(scale), "--allow-file-access-from-files",
                    "--window-size={},{}".format(w, h), "--virtual-time-budget=4000",
                    "--screenshot={}".format(png), src.as_uri()], check=True, capture_output=True, timeout=180)
    return png


def shoot(jobs: List[Tuple[str, Path, int, int, float, bool]]) -> None:
    with ThreadPoolExecutor(max_workers=min(6, (os.cpu_count() or 2) + 1)) as pool:
        list(pool.map(_shoot, jobs))


# ---------- subtitles ----------

# Thai words a long phrase without spaces can be cut before (a subtitle line break only)
_JOINS = re.compile("ทำให้|เพราะ|แต่|และ|ซึ่ง|จนกระทั่ง|เพื่อ|โดย|หรือ|ที่|ก็|เป็น|จน|จาก|ของ|ให้|กับ|ใน")
_MARKS = set("ะัาำิีึืุูเแโใไ็่้๊๋์")   # vowels and tone marks: a cut next to them splits a syllable


def _split_long(phrase: str, most: int) -> List[str]:
    """A phrase longer than `most` letters (the AI left out the spaces) in pieces, cut
    before a joining word near the middle, else near the middle between syllables."""
    if _letters(phrase) <= most:
        return [phrase]
    cuts = [m.start() for m in _JOINS.finditer(phrase) if 8 <= m.start() <= len(phrase) - 8]
    if cuts:
        at = min(cuts, key=lambda k: abs(k - len(phrase) / 2))
    else:
        at = len(phrase) // 2
        while at < len(phrase) - 1 and (phrase[at] in _MARKS or phrase[at - 1] in "เแโใไ"):
            at += 1
    return _split_long(phrase[:at], most) + _split_long(phrase[at:], most)


def _units(say: str) -> List[str]:
    """The narration's space-separated phrases, a number kept with the Thai word after it
    ("15 ปีขึ้นไป"): a subtitle doesn't end on the number and start on its unit."""
    out: List[str] = []
    for ph in say.split(" "):
        if out and re.search(r"\d%?$", out[-1]) and re.match("[\u0e00-\u0e7f]", ph):
            out[-1] += " " + ph
        else:
            out.append(ph)
    return out


def chunks(say: str, most: int = 90) -> List[str]:
    """The narration in subtitle pieces of at most ~`most` letters, cut at spaces (not
    between a number and its unit, _units)."""
    out, cur = [], ""
    for phrase in (p for ph in _units(say) for p in _split_long(ph, most)):
        if cur and _letters(cur + phrase) > most:
            out.append(cur.strip())
            cur = ""
        cur += phrase + " "
    if cur.strip():
        out.append(cur.strip())
    return out


def credit_line(pic: Optional[Dict]) -> str:
    if not pic or pic.get("card") or not (pic.get("source") or pic.get("author")):
        return ""                      # the person's name card is drawn here: no credit
    # "ขอบคุณภาพจาก <creator> / <site>", the only credit (none in the description); a
    # Creative Commons BY / BY-SA picture also names its license, as that license requires
    site = pic["source"].split(" / ")[-1] if pic["source"].startswith("Openverse") else pic["source"]
    who = pic["author"] if pic["author"] and pic["author"] not in ("Unknown", site) else ""
    lic = " ({})".format(pic["license"]) if re.match(r"(?i)cc[ -]by", pic["license"]) else ""
    return "{} {}{}".format(_TH_THANKS, " / ".join(x for x in (who, site) if x), lic)


# ---------- the video (ffmpeg) ----------

# The slow movement of a picture: (zoom, x, y) at progress p (0..1); x / y place the
# visible window inside the picture (0 = left / top, 1 = right / bottom). Each frame is
# cut out with sub-pixel precision and smooth resampling (Pillow), so the picture glides;
# ffmpeg's zoompan moves in whole pixels, which makes slow zooms shake.
_MOTIONS = [
    lambda p: (1 + 0.12 * p, 0.5, 0.5),           # zoom in
    lambda p: (1.12 - 0.12 * p, 0.5, 0.5),        # zoom out
    lambda p: (1.12, p, 0.5),                     # pan to the right
    lambda p: (1.12, 1 - p, 0.5),                 # pan to the left
]
_STILL = lambda p: (1 + 0.02 * p, 0.5, 0.5)      # noqa: E731 - chart, cards: barely moving


def _strips(ov) -> List[Tuple]:
    """The overlay's non-transparent parts (in 60 px bands), so each frame pastes only
    the chapter label, subtitle and credit, not a whole transparent frame."""
    alpha, out = ov.getchannel("A"), []
    for y in range(0, ov.size[1], 60):
        box = alpha.crop((0, y, ov.size[0], min(ov.size[1], y + 60))).getbbox()
        if box:
            box = (box[0], y + box[1], box[2], y + box[3])
            out.append((ov.crop(box), box[:2]))
    return out


def _ease(p: float) -> float:
    return p * p * (3 - 2 * p)                    # starts and ends softly


def _segment(job: Tuple) -> Path:
    """One scene as an MP4: the moving picture, its subtitles on top, a fade at each end."""
    from PIL import Image

    bg, overlays, frames, motion, out, (w, h) = job
    src = Image.open(bg).convert("RGB")
    sw, sh = src.size
    ovs = [(_strips(Image.open(png).convert("RGBA")), a, b) for png, a, b in overlays]
    black = Image.new("RGB", (w, h))
    enc = subprocess.Popen([mv._ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "{}x{}".format(w, h),
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "21", "-pix_fmt", "yuv420p", "-an", str(out)], stdin=subprocess.PIPE)
    try:
        for n in range(frames):
            p = _ease(n / max(1, frames - 1))
            z, fx, fy = motion(p)
            cw, ch = sw / z, sh / z
            left, top = (sw - cw) * fx, (sh - ch) * fy
            # a sub-pixel crop box, resampled (area-filtered) to the frame
            frame = src.resize((w, h), Image.BILINEAR, box=(left, top, left + cw, top + ch))
            t = n / FPS
            for strips, a, b in ovs:
                if a <= t < b or (b >= frames / FPS - 1e-6 and t >= a):
                    for piece, xy in strips:
                        frame.paste(piece, xy, piece)
                    break
            fade = min(1.0, t / FADE, (frames / FPS - t) / FADE)
            if fade < 1:
                frame = Image.blend(black, frame, max(0.0, fade))
            enc.stdin.write(frame.tobytes())
    finally:
        enc.stdin.close()
        enc.wait()
    if enc.returncode:
        raise RuntimeError("ffmpeg failed on {}".format(out.name))
    return out


def _music() -> Optional[Path]:
    tracks = sorted(p for p in MUSIC_DIR.glob("*") if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".ogg"))
    if not tracks:
        return None
    return tracks[date.today().isocalendar()[1] % len(tracks)]   # another track each week


def _subtitles(s: Dict, i: int, folder: Path, shots: List, draw, size: Tuple[int, int],
               most: int = 90) -> List[Tuple[Path, float, float]]:
    """The scene's subtitle overlays, timed by their share of the letters: each drawn by
    draw(text, credit) and added to `shots`; [(png, from, to)] in seconds of the scene."""
    if s["type"] not in ("say", "chart"):
        return []
    parts = chunks(s["say"], most)
    sizes = [max(1, _letters(p)) for p in parts]
    speak, t, ovs = s["len"] - GAP, 0.0, []
    credit = credit_line(s.get("pic")) if s["type"] == "say" else ""
    for k, (p, n) in enumerate(zip(parts, sizes)):
        end = s["len"] if k == len(parts) - 1 else t + speak * n / sum(sizes)
        png = folder / "ov{}_{}.png".format(i, k)
        shots.append((draw(p, credit), png, size[0], size[1], 1, True))
        ovs.append((png, t, end))
        t = end
    return ovs


def encode(scenes: List[Dict], data: Optional[Dict], folder: Path, out: Path) -> float:
    """Draw every frame, move and join them, add the voice (and music); the length."""
    total = timeline(scenes)
    write_voice(scenes, folder / "voice.wav")
    shots, plan = [], []
    for i, s in enumerate(scenes):
        bg = folder / "bg{}.png".format(i)
        if s["type"] == "card":
            shots.append((bg_card(s["chapter"] + 1, s["heading"]), bg, W, H, SCALE, False))
        elif s["type"] == "end":
            shots.append((bg_end(), bg, W, H, SCALE, False))
        elif s["type"] == "chart":
            shots.append((bg_chart(data), bg, W, H, SCALE, False))
        else:
            shots.append((bg_picture(s.get("pic"), s["heading"]), bg, W, H, SCALE, False))
        ovs = _subtitles(s, i, folder, shots, lambda text, credit: overlay(s["heading"], text, credit), (W, H))
        a, b = int(round(s["start"] * FPS)), int(round((s["start"] + s["len"]) * FPS))
        motion = _MOTIONS[i % len(_MOTIONS)] if s["type"] == "say" else _STILL
        plan.append((bg, ovs, max(1, b - a), motion, folder / "seg{:03d}.mp4".format(i), (W, H)))
    _log("drawing {} frames with Chrome".format(len(shots)))
    shoot(shots)
    _log("encoding {} scenes ({:.0f}s of video)".format(len(plan), total))
    _join(plan, folder, total, out)
    return total


def _join(plan: List[Tuple], folder: Path, total: float, out: Path) -> None:
    """Encode the scenes of `plan` (in parallel), join them, add folder/voice.wav and the
    week's music."""
    with ThreadPoolExecutor(max_workers=max(1, min(4, (os.cpu_count() or 2)))) as pool:
        segs = list(pool.map(_segment, plan))
    (folder / "list.txt").write_text("".join("file '{}'\n".format(p.as_posix()) for p in segs), encoding="utf-8")
    cmd = [mv._ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
           "-i", str(folder / "list.txt"), "-i", str(folder / "voice.wav")]
    music = _music()
    if music:
        _log("music: {}".format(music.name))
        cmd += ["-stream_loop", "-1", "-i", str(music), "-filter_complex",
                "[1:a]aresample=48000,aformat=channel_layouts=stereo[v];"
                "[2:a]aresample=48000,aformat=channel_layouts=stereo,volume={vol},"
                "afade=t=out:st={fo:.2f}:d=4[m];[v][m]amix=inputs=2:duration=first:dropout_transition=0,"
                "volume=2[a]".format(vol=config.STORY_MUSIC_VOLUME, fo=max(0.0, total - 4)),
                "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a", "-ar", "48000", "-ac", "2"]
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", "{:.3f}".format(total),
            "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)


# ---------- the vertical teaser (YouTube Short, Facebook Reel, TikTok) ----------

TW, TH = 1080, 1920
_TEASER_END = 7.0    # seconds of the "watch the full story" card, about (its voice + END_TAIL)
_TH_TEASER_SAY = "เรื่องนี้ยังไม่จบแค่นี้ ดูเรื่องเต็มได้ที่ช่องลงทุนยังไงครับ"   # "there's more: the full story on ลงทุนยังไง"
_TH_FULL = "ดูเรื่องเต็ม {} นาที"                                       # "the full story, {} minutes"
_TH_WHERE = "YouTube · Facebook"
_TH_FULL_AT = "▶️ ดูคลิปเต็มได้ที่ {}"                                   # "watch the full clip at <link>"
_TH_FULL_CHANNEL = "▶️ ดูคลิปเต็มได้ที่ YouTube และเพจ ลงทุนยังไง"          # "... on YouTube and the Page"


def teaser_scenes(scenes: List[Dict], most: float) -> List[Dict]:
    """The teaser's scenes, copies of the long video's (same voice and pictures): the
    opening chapter scene by scene while it fits, the chart, then the "watch the full
    story" card (not voiced yet). Without room for the chart, the opening alone."""
    hook = [s for s in scenes if s["chapter"] == 0 and s["type"] == "say"]
    chart = [s for s in scenes if s["type"] == "chart"][:1]
    out: List[Dict] = []
    for extra in (chart, []):
        room, out, t = most - _TEASER_END - sum(x["len"] for x in extra), [], 0.0
        for s in hook:
            if t + s["len"] > room:
                break
            out.append(s)
            t += s["len"]
        if out:
            out += extra
            break
    return [dict(s) for s in out] + [{"type": "end", "chapter": 0, "heading": "", "say": _TH_TEASER_SAY}]


def v_picture(pic: Optional[Dict]) -> str:
    """The picture across the middle of a tall frame, on a blurred copy of itself."""
    if not pic:
        return _page("", "body{" + _GRADIENT + "}", TW, TH)
    fit = "cover" if 1.3 <= pic.get("aspect", 1.78) <= 2.2 else "contain"
    return _page('<img class="blur" src="{0}"><img class="mid" src="{0}">'.format(Path(pic["path"]).as_uri()),
                 ".blur{position:absolute;inset:-60px;width:calc(100% + 120px);height:calc(100% + 120px);"
                 "object-fit:cover;filter:blur(40px) brightness(.4)}"
                 ".mid{position:absolute;left:0;top:560px;width:1080px;height:760px;object-fit:" + fit + ";"
                 "box-shadow:0 0 80px rgba(0,0,0,.6)}", TW, TH)


def v_chart(png: Path) -> str:
    """The long video's chart (drawn wide) across the middle of a tall frame."""
    return _page('<img class="c" src="{}">'.format(png.as_uri()),
                 "body{" + _GRADIENT + "}.c{position:absolute;left:0;top:640px;width:1080px;height:608px}", TW, TH)


def v_end(minutes: int) -> str:
    logo = '<img src="{}">'.format(mv._LOGO.as_uri()) if mv._LOGO.exists() else ""
    return _page('<div class="w">{}<div class="t">{}</div><div class="s">{}</div><div class="b">{}</div>'
                 '<div class="d">{}</div></div>'.format(
                     logo, html.escape(_TH_FULL.format(minutes)), html.escape(_TH_WHERE),
                     html.escape(_TH_BRAND), html.escape(_TH_DISCLAIMER)),
                 "body{" + _GRADIENT + "}.w{position:absolute;left:0;right:0;top:330px;display:flex;"
                 "flex-direction:column;align-items:center;text-align:center;padding:0 80px}"
                 "img{width:320px;height:320px;filter:drop-shadow(0 0 60px rgba(255,190,60,.35))}"
                 ".t{font-size:92px;font-weight:700;margin-top:50px;color:#ffd43b}"
                 ".s{font-size:52px;font-weight:600;margin-top:16px}.b{font-size:40px;color:#c6d3f5;margin-top:16px}"
                 ".d{font-size:28px;color:#8fa3d6;margin-top:70px}", TW, TH)


def v_overlay(title: str, text: str, credit: str) -> str:
    """Over the tall frame: the brand and the story's name on top, the subtitle under the
    picture (clear of the apps' buttons on the right and captions at the bottom)."""
    sub = _sub(text, 3)                  # room under the picture for 3 lines
    cr = '<div class="cr">{}</div>'.format(html.escape(credit)) if credit else ""
    return _page('<div class="br">{}</div><div class="t">{}</div>{}{}'.format(
        html.escape(_TH_BRAND), html.escape(title), sub, cr),
        ".br{position:absolute;left:0;right:0;top:150px;text-align:center;font-size:30px;font-weight:500;"
        "color:rgba(255,255,255,.85);text-shadow:0 2px 8px rgba(0,0,0,.8)}"
        ".t{position:absolute;left:70px;right:70px;top:210px;height:330px;display:flex;align-items:center;"
        "justify-content:center;text-align:center;font-size:76px;font-weight:700;line-height:1.2;color:#fff;"
        "text-shadow:0 4px 18px rgba(0,0,0,.9)}"
        ".sub{position:absolute;left:60px;right:150px;top:1430px;text-align:center}"
        ".sub span{display:inline;font-size:54px;font-weight:500;line-height:1.55;color:#fff;"
        "background:rgba(5,13,34,.78);padding:6px 22px;border-radius:12px;-webkit-box-decoration-break:clone;"
        "box-decoration-break:clone}"
        ".cr{position:absolute;right:24px;top:1378px;font-size:20px;color:rgba(255,255,255,.75);"
        "text-shadow:0 1px 4px #000;max-width:1030px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
        TW, TH, transparent=True)


def encode_teaser(scenes: List[Dict], data: Optional[Dict], folder: Path, out: Path, title: str,
                  minutes: int) -> float:
    """The teaser as a 1080x1920 video (voice, music, subtitles like the long one); its length."""
    folder.mkdir(parents=True, exist_ok=True)
    total = timeline(scenes)
    write_voice(scenes, folder / "voice.wav", every_slide=True)
    chart_png = folder / "chart.png"
    if data and any(s["type"] == "chart" for s in scenes):
        _shoot((bg_chart(data), chart_png, W, H, 1, False))
    shots, plan = [], []
    for i, s in enumerate(scenes):
        bg = folder / "bg{}.png".format(i)
        page = (v_end(minutes) if s["type"] == "end" else v_chart(chart_png) if s["type"] == "chart"
                else v_picture(s.get("pic")))
        shots.append((page, bg, TW, TH, SCALE, False))
        ovs = _subtitles(s, i, folder, shots, lambda text, credit: v_overlay(title, text, credit), (TW, TH), 60)
        a, b = int(round(s["start"] * FPS)), int(round((s["start"] + s["len"]) * FPS))
        motion = _MOTIONS[i % len(_MOTIONS)] if s["type"] == "say" else _STILL
        plan.append((bg, ovs, max(1, b - a), motion, folder / "seg{:03d}.mp4".format(i), (TW, TH)))
    _log("teaser: drawing {} frames, encoding {} scenes ({:.0f}s)".format(len(shots), len(plan), total))
    shoot(shots)
    _join(plan, folder, total, out)
    return total


def make_teaser(scenes: List[Dict], data: Optional[Dict], folder: Path, out: Path, title: str,
                minutes: int) -> float:
    """Pick, voice and encode the teaser (at most STORY_TEASER_SECONDS); its length."""
    most = config.STORY_TEASER_SECONDS
    tscenes = teaser_scenes(scenes, most)
    voice(tscenes, folder)            # only its end card: the rest has the long video's voice
    while timeline(tscenes) > most and sum(s["type"] == "say" for s in tscenes) > 1:
        tscenes.pop(max(i for i, s in enumerate(tscenes) if s["type"] == "say"))
    return encode_teaser(tscenes, data, folder / "teaser", out, title, minutes)


# ---------- the YouTube texts ----------

def _stamp(t: float) -> str:
    t = int(t)
    return "{}:{:02d}:{:02d}".format(t // 3600, t % 3600 // 60, t % 60) if t >= 3600 else \
        "{:02d}:{:02d}".format(t // 60, t % 60)


def chapters(scenes: List[Dict]) -> List[Tuple[float, str]]:
    out = []
    for s in scenes:
        if s["type"] != "end" and (not out or s["chapter"] != out[-1][2]):
            out.append((0.0 if not out else s["start"], s["heading"], s["chapter"]))
    return [(t, h) for t, h, _ in out]


_NOT_IN_TAG = re.compile(r"[\s&#.,:;!?'\"()/+\-]")   # breaks a hashtag (not \W: it drops Thai vowel marks)


def hashtags(tags: List[str], n: int = 5) -> str:
    """The first `n` tags as hashtags: "S&P 500" -> #SP500."""
    out = ["#" + _NOT_IN_TAG.sub("", t) for t in tags]
    return " ".join([t for t in out if len(t) > 1][:n])


def description(raw: Dict, scenes: List[Dict], data: Optional[Dict], tags: List[str]) -> str:
    lines = [_clean(raw.get("summary")), "", _TH_CONTENTS]
    lines += ["{} {}".format(_stamp(t), h) for t, h in chapters(scenes)]
    lines.append("")
    # the chart's source (Yahoo Finance) is on the chart itself in the video, not here
    tail = ["⚠️ " + _TH_DISCLAIMER, hashtags(tags)]
    # picture credits are on screen only (credit_line), not here
    return "\n".join(lines + tail)


def video_tags(raw: Dict, story: Dict) -> List[str]:
    out, size = [], 0
    for t in [_clean(x).lstrip("#") for x in (raw.get("tags") or [])] + str(SERIES_TAGS).split(","):
        t = t.strip().lstrip("#")
        if t and t.lower() not in (x.lower() for x in out) and size + len(t) + 1 <= 450:
            out.append(t)
            size += len(t) + 1
    return out


def video_title(raw: Dict, story: Dict) -> str:
    t = _clean(raw.get("title"))
    if not t or len(t) > 100:
        t = "{} | {}".format(story["name_th"], _TH_SERIES)
    return t


def teaser_texts(got: Dict, yt_url: str = "", fb_url: str = "") -> Dict[str, str]:
    """The teaser's texts: "short_title" / "short" (YouTube Short), "reel", "tiktok", "instagram"; each
    points to the full video (its link where the platform shows links)."""
    tags = hashtags(got["tags"])
    warn = "⚠️ " + _TH_DISCLAIMER
    channel = _TH_FULL_CHANNEL
    suffix = " #Shorts"
    full = _TH_FULL_AT.format(fb_url or yt_url) if (fb_url or yt_url) else channel
    return {"short_title": got["title"][:100 - len(suffix)].rstrip() + suffix,
            "short": "\n\n".join([got["summary"], _TH_FULL_AT.format(yt_url) if yt_url else channel,
                                  warn, tags]),
            "reel": "\n\n".join([got["title"], got["summary"], full, warn, tags]),
            "tiktok": "\n\n".join([got["title"], got["summary"], channel, warn, tags]),
            "instagram": "\n\n".join([got["title"], got["summary"], channel, warn, tags])}


# ---------- the Threads thread (deep insight) ----------

_TH_THREAD_MORE = "{} insight เชิงลึกจากเรื่องนี้"                         # "{} deep insights from this story"
# "the full story in {} parts, then {} deep insights"
_TH_THREAD_STORY = "เล่าเรื่องเต็ม {} ตอน แล้วตามด้วย {} insight เชิงลึก"
_TH_INSIGHTS = "\U0001f9e0 {} insight เชิงลึกจากเรื่องนี้"                  # the insights' header
THREAD_PROMPT = """You write for "ลงทุนยังไง" (How To Invest) on Threads. Below is the narration of our new
documentary video about {name_en} ({name_th}), with its checked FACTS and CHART DATA.

Write a Thai Threads thread in two parts: first the HISTORY told in depth, then DEEP INSIGHT.

- "hook": 1-2 sentences, at most 180 characters: a surprising fact or question that makes
  people open the thread.
- "history": 4 to 6 chapters in time order, each {{"title": at most 50 characters: the era and
  what happened, e.g. "ปี 1985: จุดเริ่มต้นจากโรงงานเล็ก ๆ", "body": 3-4 sentences, at most 400
  characters}}. Tell the story in depth like a documentary: the background and how things stood
  before, the people and the decisions, how the events unfolded step by step, the turning point,
  and what happened after, up to today. Concrete facts (names, places, years, numbers), not
  general statements.
- "insights": 5 to 7 items, each {{"title": at most 60 characters, "body": 2-4 sentences, at most
  380 characters}}: the non-obvious "why" behind what happened, how the mechanism worked (debt,
  leverage, incentives, competition, technology, human behaviour), what most people get wrong
  about it, and what it means for investors today. Do NOT retell the history here: every insight
  explains a cause, a mechanism, a mistake or a lesson (the "why" and "so what"), with the facts
  only as evidence. The title states the insight itself (e.g. "ความสำเร็จทำให้ปรับตัวช้า"), not
  a topic or a date.
- "takeaway": one sentence, at most 200 characters: the single most important lesson.
- "question": one question to the readers that invites replies, at most 120 characters.

Rules: everything 100% true; numbers only from the FACTS or CHART DATA (years are fine, as AD years
like 1997, never Buddhist years like 2540); never
invent names, quotes, events or numbers; wrongdoing by a real person or company (fraud, lying,
crime, cover-up, negligence) only as the FACTS put it (a charge, an admission, a settlement or a
court's ruling), never more, and no guesses at motives; simple Thai with a space between phrases; numbers as
digits; dates in Thai words like "6 พ.ย. 2007", never "2007-11-06"; a fall as "ร่วง 95.9%"
(no minus sign after a word that already says down); no buy or sell advice; no hashtags, no links,
no emoji (they are added separately).

{wording} The same goes for the hook and every title here.

FACTS:
{facts}
{data}

NARRATION OF THE VIDEO:
{narration}

Answer only with JSON:
{{"hook": "...", "history": [{{"title": "...", "body": "..."}}], "insights": [{{"title": "...", "body": "..."}}],
 "takeaway": "...", "question": "..."}}"""


_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
# a Buddhist year after "ปี", "พ.ศ." or a short Thai month ("ม.ค. 2540"): told as AD (1997)
_BE_YEAR = re.compile(r"(ปี\s*|พ\.ศ\.\s*|[ก-ฮ]\.\s?[ก-ฮ]\.\s*)(2[45]\d\d)(?![\d.,%])")


def _ad_years(text: str) -> str:
    """Buddhist years as AD years (ปี 2540 -> ปี 1997, พ.ศ. 2540 -> ปี 1997)."""
    return _BE_YEAR.sub(lambda m: ("ปี " if m.group(1).startswith("พ.ศ.") else m.group(1)) +
                        str(int(m.group(2)) - 543), text)


def write_thread(story: Dict, data: Optional[Dict], scenes: List[Dict]) -> Optional[Dict]:
    """The thread from the AI ({"hook", "history": [(title, body)] (the story in time order),
    "items": [(title, body)] (the insights), "takeaway", "question"}), its numbers checked
    like the narration's; None when there is none. A thin history (under 3 chapters) is left
    out; the insights alone still make the thread."""
    narration = "\n".join(s["say"] for s in scenes if s["type"] in ("say", "chart"))
    raw, model = _gemini(THREAD_PROMPT.format(
        name_en=story["name_en"], name_th=story["name_th"], facts="\n".join("- " + f for f in story["facts"]),
        data=data_lines(data), narration=narration, wording=WORDING))
    if not isinstance(raw, dict):
        _log("Threads: no thread from Gemini")
        return None

    def pairs(key):
        return [(_clean(x.get("title")), _clean(x.get("body"))) for x in raw.get(key) or [] if isinstance(x, dict)]
    hist, items = pairs("history"), pairs("insights")
    texts = [_clean(raw.get(k)) for k in ("hook", "takeaway", "question")] + \
        [t for it in hist + items for t in it]
    allowed = story_numbers(story, data)
    texts = [_ad_years(t) for t in texts]
    texts = [check_say(t, allowed) for t in repair_numbers(texts, story, data, allowed, spaced=False)]
    texts = [_ISO_DATE.sub(lambda m: th_date(date(*map(int, m.groups()))), t) for t in texts]
    hook, takeaway, question = texts[:3]
    rest = texts[3:]
    got = [(rest[2 * i], rest[2 * i + 1]) for i in range(len(hist) + len(items))]
    n = len(hist)
    hist = [(t, b) for t, b in got[:n] if t and _letters(b) >= 60]
    items = [(t, b) for t, b in got[n:] if t and _letters(b) >= 40]
    if len(hist) < 3:
        hist = []
    if not hook or len(items) < 3:
        _log("Threads: the thread came out too thin ({} insights); skipped".format(len(items)))
        return None
    _log("Threads: {} history chapters, {} insights by {}".format(len(hist), len(items), model))
    return {"hook": hook, "history": hist, "items": items, "takeaway": takeaway, "question": question}


def thread_posts(th: Dict, story: Dict, link: str, tags: List[str]) -> List[str]:
    """The thread as Threads posts (500 characters each): the main post (hook, the story,
    the topic), one reply per history chapter (📜 1/5 ...), one per insight, then the lesson,
    the question, the link to the full video, the disclaimer and hashtags."""
    most = ai._THREADS_MAX
    topic = ai.topic_tag(THREADS_TOPIC)
    hist, items = th.get("history") or [], th["items"][:len(ai._NUM_EMOJI)]
    more = _TH_THREAD_STORY.format(len(hist), len(items)) if hist else _TH_THREAD_MORE.format(len(items))
    rest = ["", story["name_th"], "", "\U0001f447 " + more] + ([topic] if topic else [])
    tail = "\n".join(rest)
    main = "\U0001f9f5 " + ai._cut(th["hook"], most - ai._tlen(tail) - 3) + "\n" + tail
    posts = [main]
    for n, (title, body) in enumerate(hist):
        posts.append(ai._cut("\U0001f4dc {}/{} {}\n{}".format(n + 1, len(hist), title, body), most))
    for n, (title, body) in enumerate(items):
        head = (_TH_INSIGHTS.format(len(items)) + "\n\n") if (hist and n == 0) else ""
        posts.append(ai._cut("{}{} {}\n{}".format(head, ai._NUM_EMOJI[n], title, body), most))
    end = ([("\U0001f4a1 " + th["takeaway"]) if th["takeaway"] else ""] +
           (["", "\U0001f4ac " + th["question"]] if th["question"] else []) +
           ["", _TH_FULL_AT.format(link) if link else _TH_FULL_CHANNEL, "⚠️ " + _TH_DISCLAIMER])
    posts.append(ai.tag_line(ai._cut("\n".join(end).strip(), most),
                             ([topic] if topic else []) + hashtags(tags).split()))
    return posts


# ---------- the job ----------

def make(story: Dict, out: Path, max_scenes: int = 0, teaser: bool = True,
         thread: bool = False) -> Optional[Dict]:
    """Write the video, its thumbnail (.jpg) and its texts (.txt) next to `out`, and the
    vertical teaser (<out>_teaser.mp4) when `teaser`; {"title", "description", "summary",
    "tags", "thumb", "seconds", "teaser", "teaser_seconds", "thread"} or None when the script
    failed. `thread`: also the deep-insight thread for Threads (write_thread)."""
    data = chart_data(story.get("chart"))
    if data:
        _log("chart {}: peak {} ({}), low {} ({}), {:.1f}%".format(
            data["symbol"], _fmt(data["peak"][1]), data["peak"][0], _fmt(data["low"][1]), data["low"][0], data["pct"]))
    raw = write_script(story, data)
    if not raw:
        _log("no script from Gemini; nothing made")
        return None
    scenes = build_scenes(raw, story, data)
    if max_scenes:
        scenes = scenes[:max_scenes] + scenes[-1:]
    _log("{} scenes, {:,} letters of narration".format(len(scenes), sum(_letters(s["say"]) for s in scenes)))
    with tempfile.TemporaryDirectory(prefix="story_") as tmp:
        folder = Path(tmp)
        voice(scenes, folder)
        if not max_scenes:     # a test cut is short on purpose
            fit_length(scenes, folder, story, data)
        own = pictures(scenes, folder, story)
        seconds = encode(scenes, data, folder, out)
        short, short_len = None, 0.0
        if teaser:
            short = out.with_name(out.stem + "_teaser.mp4")
            short_len = make_teaser(scenes, data, folder, short, story["name_th"], max(1, round(seconds / 60)))
        thumb = out.with_suffix(".jpg")
        # a story about a person: their best portrait (the Threads post shows the thumbnail too);
        # never their name card (the thumbnail has its own big title)
        pics = [s["pic"] for s in scenes if s.get("pic") and not s["pic"].get("card")]
        brands = _own_brands(story)
        # a company story: first a picture that names the company
        pic = (own[0] if own else None) \
            or next((p for p in pics if story.get("company") and 1.3 <= p.get("aspect", 0) <= 2.2
                     and brands & _brands_in(p.get("about") or "")), None) \
            or next((p for p in pics if 1.3 <= p.get("aspect", 0) <= 2.2), None) \
            or next(iter(pics), None)
        year = re.search(r"\d{4}", story["name_th"] + story["name_en"])
        png = folder / "thumb.png"
        _shoot((thumbnail_page(pic, _clean(raw.get("thumb")) or story["name_th"], data,
                               year.group() if year else "", story.get("thumb_badge", ""), company_logo(story)),
                png, 1280, 720, 1, False))
        subprocess.run([mv._ffmpeg(), "-y", "-v", "error", "-i", str(png), "-q:v", "3", str(thumb)], check=True)
        for s in scenes:      # the temp folder is going away
            if s.get("pic"):
                s["pic"] = {k: v for k, v in s["pic"].items() if k != "path"}
    tags = video_tags(raw, story)
    got = {"title": video_title(raw, story), "description": description(raw, scenes, data, tags),
           "summary": _clean(raw.get("summary")), "tags": tags, "thumb": thumb, "seconds": seconds,
           "teaser": short, "teaser_seconds": short_len,
           "thread": write_thread(story, data, scenes) if thread else None}
    out.with_suffix(".txt").write_text("{}\n\n{}\n\nTAGS: {}\n\n--- script ({}) ---\n{}\n".format(
        got["title"], got["description"], ", ".join(tags), raw.get("model"), "\n\n".join(
            "[{} {} | {}] {}\n    picture: {}".format(_stamp(s["start"]), s["type"], s["heading"], s["say"],
                                                     credit_line(s.get("pic")) or "-")
            for s in scenes)), encoding="utf-8")
    _log("video {} ({}), thumbnail {}, texts {}".format(out, _stamp(seconds), thumb.name, out.with_suffix(".txt").name))
    if short:
        _log("teaser {} ({})".format(short, _stamp(short_len)))
    return got


DESTS = ["youtube", "facebook", "threads", "short", "reel", "tiktok", "instagram"]
TEASER_DESTS = ("short", "reel", "tiktok", "instagram")


def done(mark: Optional[Dict]) -> Dict[str, Dict]:
    """Where the story is up already: {destination: {"id", "url", "at"}}."""
    if not mark:
        return {}
    out = dict(mark.get("done") or {})
    if mark.get("video_id") and "youtube" not in out:      # a mark from before the other destinations
        out["youtube"] = {"id": mark["video_id"], "url": mark.get("url"), "at": mark.get("at")}
    return out


def _save(story_id: str, dest: str, vid: str, url: str) -> None:
    """Mark the story as up on `dest` (the mark that makes pick() skip it next week)."""
    mark = posted(story_id) or {}
    mark.setdefault("done", {})[dest] = {"id": vid, "url": url, "at": int(time.time())}
    if dest == "youtube":
        mark["url"] = url
    mark["at"] = int(time.time())
    redis_store.set_json(POSTED_KEY + story_id, mark)


def _dest_ready(dest: str) -> Optional[str]:
    """None when `dest` can be posted to, else what is missing."""
    if dest in ("youtube", "short"):
        return yt.ready()
    if dest in ("facebook", "reel"):
        if config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN:
            return None
        return "FACEBOOK_PAGE_ID / FACEBOOK_PAGE_ACCESS_TOKEN empty"
    if dest == "threads":
        return None if config.THREADS_ACCESS_TOKEN else "THREADS_ACCESS_TOKEN empty"
    if dest == "instagram":
        return ig.ready()
    return tt.ready()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--series", choices=sorted(SERIES), default="crash",
                    help="which series: crash (market crashes, jobs/crash_stories.json) or company "
                         "(rise and fall of companies, jobs/company_stories.json)")
    ap.add_argument("--story", help="a given story id (default: the next one not up yet)")
    ap.add_argument("--out", default="out/story/story.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="make the video and the teaser, post nothing")
    ap.add_argument("--force", action="store_true", help="post even where the story is already up")
    ap.add_argument("--only", help="comma-separated destinations of " + ", ".join(DESTS) +
                    " (default STORY_DESTINATIONS)")
    ap.add_argument("--privacy", choices=["public", "unlisted", "private"],
                    help="YouTube privacy (default STORY_PRIVACY, else YOUTUBE_PRIVACY)")
    ap.add_argument("--max-scenes", type=int, default=0, help="test: only the first N scenes (and the end card)")
    ap.add_argument("--list", action="store_true", help="list the stories and where they are up")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    use_series(args.series)

    stories = load_stories()
    if args.list:
        for s in stories:
            up = done(posted(s["id"])) if redis_store.is_configured() else {}
            print("{:<24} {:<34} {}".format(s["id"], ",".join(d for d in DESTS if d in up) or "-", s["name_th"]))
        return 0
    want = [d.strip().lower() for d in (args.only or config.STORY_DESTINATIONS).split(",") if d.strip()]
    unknown = [d for d in want if d not in DESTS]
    if unknown:
        _log("unknown destination {} (use {})".format(", ".join(unknown), ", ".join(DESTS)))
        return 1
    todo = []
    for d in want:
        why = None if args.dry_run else _dest_ready(d)
        if why:
            _log("{}: {}; skipped".format(d, why))
        else:
            todo.append(d)
    if not todo:
        _log("no destination can be posted to; nothing made")
        return 1
    try:
        if not args.story and not redis_store.is_configured():
            story = stories[0]
        else:
            story = pick(stories, args.story)
    except ValueError as exc:
        _log(str(exc))
        return 1
    except (redis_store.RedisError, requests.RequestException) as exc:
        _log("can't read the marks ({}); nothing made".format(exc))
        return 1
    if not story:
        _log("every story of {} is up; add new ones at the end".format(STORIES_JSON.name))
        return 0
    up = done(posted(story["id"])) if redis_store.is_configured() else {}
    if not (args.force or args.dry_run):
        for d in [d for d in todo if d in up]:
            _log("{}: already up ({}); skipped (--force posts it again)".format(d, up[d].get("url")))
        todo = [d for d in todo if d not in up]
        if not todo:
            _log("{} is already up everywhere asked".format(story["id"]))
            return 0
    _log("story: {} ({}) -> {}".format(story["name_th"], story["id"], ", ".join(todo)))
    out = Path(args.out)
    try:
        got = make(story, out, args.max_scenes, teaser=args.dry_run or any(d in TEASER_DESTS for d in todo),
                   thread="threads" in todo)
    except Exception as exc:  # noqa: BLE001 - TTS / Chrome / ffmpeg failures: logged, then exit 1
        _log("can't make the video: {}: {}".format(type(exc).__name__, exc))
        return 1
    if not got:
        return 1
    if args.dry_run:
        texts = teaser_texts(got, (up.get("youtube") or {}).get("url") or "https://www.youtube.com/watch?v=...")
        with out.with_suffix(".txt").open("a", encoding="utf-8") as f:
            f.write("\n--- teaser texts ---\n" + "\n\n".join(
                "[{}]\n{}".format(k, v) for k, v in texts.items()) + "\n")
            if got.get("thread"):
                posts = thread_posts(got["thread"], story, "https://www.facebook.com/<page>/videos/<id>", got["tags"])
                f.write("\n--- Threads ({} posts) ---\n".format(len(posts)) + "\n\n".join(
                    "[{}/{}, {} characters]\n{}".format(n, len(posts), ai._tlen(p), p)
                    for n, p in enumerate(posts, 1)) + "\n")
        _log("dry run; nothing posted. Title: {}".format(got["title"]))
        return 0

    privacy = args.privacy or config.STORY_PRIVACY or None
    yt_url = (up.get("youtube") or {}).get("url") or ""
    fb_url = (up.get("facebook") or {}).get("url") or ""
    failed = []

    def post(dest: str, fn) -> str:
        """Run one destination's upload: (id, url) -> marked; a failure is logged, the
        others still go. The url, or "" when it failed."""
        try:
            vid, url = fn()
        except Exception as exc:  # noqa: BLE001 - network / API errors of one platform
            _log("{}: failed: {}: {}".format(dest, type(exc).__name__, exc))
            failed.append(dest)
            return ""
        try:
            _save(story["id"], dest, vid, url)
        except (redis_store.RedisError, requests.RequestException) as exc:
            _log("{}: up, but its mark failed ({}); don't rerun this story without --only".format(dest, exc))
        _log("{}: {}".format(dest, url))
        return url

    def youtube():
        vid = yt.upload_video(out, got["title"], got["description"], got["tags"], privacy=privacy,
                              category=config.STORY_CATEGORY_ID)
        yt.set_thumbnail(vid, got["thumb"])
        return vid, "https://www.youtube.com/watch?v=" + vid

    def facebook():
        url = vp.post_page_video(out, got["title"], got["description"], got["thumb"])
        return url.rstrip("/").rsplit("/", 1)[-1], url

    if "youtube" in todo:
        yt_url = post("youtube", youtube) or yt_url
    if "facebook" in todo:
        fb_url = post("facebook", facebook) or fb_url

    def threads():
        if not got.get("thread"):
            raise RuntimeError("no thread text (Gemini gave none)")
        posts = thread_posts(got["thread"], story, fb_url or yt_url, got["tags"])
        link = fbp._th_post(posts, fbp._image_link(got["thumb"], {}))
        return link.rstrip("/").rsplit("/", 1)[-1], link

    if "threads" in todo:
        post("threads", threads)
    teaser = got.get("teaser")
    if teaser and any(d in TEASER_DESTS for d in todo):
        texts = teaser_texts(got, yt_url, fb_url)

        def short():
            vid = yt.upload_video(teaser, texts["short_title"], texts["short"], got["tags"], privacy=privacy,
                                  category=config.STORY_CATEGORY_ID)
            return vid, "https://youtube.com/shorts/" + vid

        def reel():
            url = vp.post_reel(teaser, texts["reel"], comment=False)
            return url.rstrip("/").rsplit("/", 1)[-1], url

        def tiktok():
            pid = tt.publish(teaser, texts["tiktok"], TIKTOK_PREFIX + story["id"])
            return pid, "tiktok publish id " + pid

        def instagram():
            return ig.post_reel(teaser, texts["instagram"])

        for dest, fn in (("short", short), ("reel", reel), ("tiktok", tiktok), ("instagram", instagram)):
            if dest in todo:
                post(dest, fn)
    if failed:
        _log("failed: {}; rerun with --story {} to post only where it isn't up".format(
            ", ".join(failed), story["id"]))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
