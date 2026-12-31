"""Make a short vertical video (1080x1920 MP4) of the 08:00 world market post, for
a Facebook Reel and Story (jobs/video_post.py posts them) and later TikTok.
This module only makes the files; it posts nothing.

How it works:
  1. jobs.market_post builds the post as usual (one Gemini request: the hook,
     each region's reason and the summary). Prices and % changes come from
     data/markets.json, never from the AI.
  2. A Thai voice-over script is put together from those pieces: no new
     facts and no new numbers.
  3. Gemini text-to-speech reads it (free tier): one short request per slide, so
     each slide lasts exactly as long as its paragraph. If one fails, one request
     reads the whole script and it is split at the pauses between paragraphs.
  4. Each slide is an HTML page (Kanit font, jobs/assets/fonts) that headless
     Chrome saves as a PNG.
  5. ffmpeg joins the slides (slow zoom, fade between slides) and the voice,
     played VIDEO_TTS_SPEED times faster (default 1.5).
  6. A Facebook Story may be at most 60 seconds: when the video is longer, a
     short version is made too (the title, the US and the closing slide, with
     the same voice clips).
Without a Gemini key or a voice answer, the video is made silent, with fixed
slide lengths.

Usage:
    python -m jobs.market_video                       # video of the latest session (out/video/)
    python -m jobs.market_video --out out/market.mp4  # another file name
    python -m jobs.market_video --mode weekly         # daily / weekly instead of by the day
    python -m jobs.market_video --no-voice            # silent (no text-to-speech request)
"""
import argparse
import base64
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import requests

from . import ai_news as ai, config, market_post as mp

W, H = 1080, 1920
FPS = 30
_FONTS = Path(__file__).resolve().parent / "assets" / "fonts"
_RATE = 24000                      # Gemini TTS: 16-bit mono PCM at 24 kHz
_FADE = 0.25                       # seconds of fade at each slide's start and end
_TAIL = 1.5                        # seconds of the last slide after the voice ends
_OUTRO = 1.0                       # seconds of the closing logo card (plus _TAIL), no voice
_LOGO = Path(__file__).resolve().parent / "assets" / "logo.png"   # the Page's round logo
_GAP = 0.45                        # seconds of quiet after each paragraph (before the speed-up)
STORY_MAX = 59.5                   # a Facebook video story: 3 to 60 seconds
_SPENT = set()                     # TTS models whose daily quota ran out in this run
TTS_MODELS = [m for m in (os.environ.get("VIDEO_TTS_MODEL", "").strip(),
                          "gemini-2.5-flash-preview-tts", "gemini-3.8-flash-tts",
                          "gemini-3.1-flash-tts-preview", "gemini-3.8-flash-lite-tts") if m]
# all on the free tier, each with its own daily quota; gemini-2.5-pro-preview-tts is paid only
TTS_VOICE = os.environ.get("VIDEO_TTS_VOICE", "").strip() or "Charon"   # male: the script says ครับ
TTS_SPEED = float(os.environ.get("VIDEO_TTS_SPEED", "").strip() or 1.5)  # played this much faster (0.5-2.0)
# The request holds the script only: a style instruction ("say it quickly...") is
# sometimes read out loud as part of the speech. The voice and speed set the tone.

_TH_BRAND = "ลงทุนยังไง · How To Invest"
_TH_WHY = "เพราะอะไร"                                       # "why"
_TH_SUM = "สรุป"                                            # "summary"
_TH_ASK = "คุณมีมุมมองอย่างไร แสดงความคิดเห็นได้ในคอมเมนต์"               # "what do you think? tell us in the comments"
_TH_CTA = "ติดตามไว้ เราสรุปตลาดโลกให้ทุกวัน"            # "follow: the world market summary every day"
_TH_FOLLOW = "กดติดตาม ลงทุนยังไง"                         # the closing card: "follow ลงทุนยังไง"
_TH_FOLLOW_SUB = "สรุปตลาดโลกให้ทุกวัน"                     # under it: "the world market summary every day"
_TH_CTA_SAY = "ติดตามไว้ แล้วพบกันใหม่พรุ่งนี้เช้าครับ"           # spoken: "follow us, see you tomorrow morning"
_TH_CTA_SAY_WEEK = "ติดตามไว้ แล้วพบกันใหม่สัปดาห์หน้าครับ"       # "... see you next week"
_TH_DISCLAIMER_SAY = "ข้อมูลนี้ไม่ใช่คำแนะนำการลงทุนครับ"          # spoken: "not investment advice"
_TH_PLUS, _TH_MINUS, _TH_FLAT = "บวก", "ลบ", "ทรงตัว"        # "up", "down", "flat"
_TH_PCT = "เปอร์เซ็นต์"                                     # "percent"
_TH_LEAD = "นำโดย"                                          # "led by"
_TH_WHILE = "ส่วน"                                          # "while"
# each region's short spoken name ("US stocks", "Europe", "Asia", "Thai and ASEAN stocks",
# "the baht, gold and bitcoin")
_SAY_REGION = {"us": "หุ้นสหรัฐฯ", "europe": "ยุโรป", "asia": "เอเชีย",
               "asean": "หุ้นไทยและอาเซียน", "macro": "ฝั่งค่าเงินและสินทรัพย์"}
_TILE_KEYS = ["us", "th", "gold", "btc", "ndx", "jp"]      # the first slide's four boxes (first usable)

_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]+")


# ---------- the script ----------

def _plain(s: str) -> str:
    return re.sub(r"\s+", " ", _EMOJI.sub("", s or "")).strip()


# names to read out where the voice garbles the index code (TAIEX, SENSEX...): the country
_SAY_NAME = {"jp": "ญี่ปุ่น", "kr": "เกาหลีใต้", "tw": "ไต้หวัน", "cn": "เซี่ยงไฮ้", "sz": "เซินเจิ้น",
             "hk": "ฮ่องกง",
             "in": "อินเดีย", "th": "หุ้นไทย", "sg": "สิงคโปร์", "my": "มาเลเซีย",
             "id": "อินโดนีเซีย", "vn": "เวียดนาม", "btc": "บิตคอยน์"}


def _say_name(r: Dict) -> str:
    """The market's name to read out: "ญี่ปุ่น", "S&P 500"."""
    return _SAY_NAME.get(r["key"]) or re.sub(
        r"[()]", "", mp._LABEL.get(r["key"]) or r.get("name") or r["key"]).strip()


def _num(v: float) -> str:
    return ("%.2f" % abs(v)).rstrip("0").rstrip(".")


def _say_move(r: Dict, mode: str, unit: bool) -> str:
    """"S&P 500 บวก 1.6 เปอร์เซ็นต์" ("up 1.6 percent"); without "percent" when unit is False."""
    v, text = mp._change(r, mode)
    if not v:
        return "{} {}".format(_say_name(r), _TH_FLAT)
    num = text if r.get("change_unit") in ("bp", "pt") else _num(v) + (" " + _TH_PCT if unit else "")
    return "{} {} {}".format(_say_name(r), _TH_PLUS if v > 0 else _TH_MINUS, num)


def _region_says(reg: Dict, mode: str, as_of: date) -> str:
    """One short paragraph per region: two or three main moves, then why.
    Only the first number says "percent" (the rest are understood). In a region
    that is only partly closed, the closed markets aren't read out (their change
    is from an earlier session)."""
    closed = mp.row_notes(reg["key"], reg["rows"], as_of, mode)
    rows = [r for r in reg["rows"] if r["key"] not in closed] or reg["rows"]  # biggest gain first
    k = reg["key"]
    pick = {r["key"]: r for r in rows}
    if k == "us":
        chosen = [pick[x] for x in ("us", "ndx") if x in pick] or rows[:2]
        moves = [(None, r) for r in chosen]
    elif k == "europe":
        moves = [(None, r) for r in rows[:1]]
    elif k == "macro":
        moves = [(None, pick[x]) for x in ("gold", "btc") if x in pick]
    else:
        first = [r for r in rows if k == "asean" and r["key"] == "th"]
        rest = [r for r in rows if r not in first]
        moves = [(None, r) for r in first]
        if rest:
            top, low = rest[0], rest[-1]
            moves.append((_TH_LEAD, top))
            if low is not top and (mp._change(low, mode)[0] or 0) < 0:
                moves.append((_TH_WHILE, low))
    said = []
    if k == "macro" and "usdthb" in pick and mp._change(pick["usdthb"], mode)[0]:
        v = mp._change(pick["usdthb"], mode)[0]
        said.append("{} {} {}".format(mp._TH_THB_UP if v > 0 else mp._TH_THB_DOWN, _num(v), _TH_PCT))
    for word, r in moves:
        s = _say_move(r, mode, unit=not said)
        said.append("{} {}".format(word, s) if word else s)
    text = "{}: {}".format(_SAY_REGION.get(k) or _plain(reg["title"]), ", ".join(said))
    if reg["why"]:
        text += " " + _plain(reg["why"])
    return text


def build_slides(parts: Dict) -> List[Dict]:
    """[{"kind", "say", ...}]: one slide per paragraph of the voice-over."""
    mode = parts["mode"]
    hook = _plain(parts["hook"]) or _plain(parts["subhook"])
    slides = [{"kind": "title", "hook": hook,
               "subhook": _plain(parts["subhook"]) if parts["hook"] else "", "say": hook}]
    for reg in parts["regions"]:
        slides.append({"kind": "region", "region": reg, "say": _region_says(reg, mode, parts["as_of"])})
    end = [s for s in (_plain(parts["question"]),) if s]
    slides.append({"kind": "end", "say": " ".join(end + [
        _TH_CTA_SAY_WEEK if mode == "weekly" else _TH_CTA_SAY, _TH_DISCLAIMER_SAY])})
    slides.append({"kind": "outro", "say": ""})   # the big logo, no voice
    return slides


# ---------- the voice ----------

# how every voice says these, letter by letter with a space between (the audio only: slides, subtitles and
# captions keep the usual spelling). Longer names first.
_SAY_AS = [(re.compile(rx, re.I), said) for rx, said in (
    (r"(?<![A-Za-z])Thai\s?ESGX(?![A-Za-z])", "ไทย อี เอส จี เอ็กซ์"),
    (r"(?<![A-Za-z])Thai\s?ESG(?![A-Za-z])", "ไทย อี เอส จี"),
    (r"(?<![A-Za-z])SSF(?![A-Za-z])", "เอส เอส เอฟ"),
    (r"(?<![A-Za-z])RMF(?![A-Za-z])", "อาร์ เอ็ม เอฟ"),
    (r"(?<![A-Za-z])VDO(?![A-Za-z])|วิดีโอ|วีดีโอ", "หวิ ดี โอ"))]


def say_as(text: str) -> str:
    """The text as the voice should read it (_SAY_AS)."""
    for rx, said in _SAY_AS:
        text = rx.sub(said, text)
    return text


def _tts_one(key: str, text: str, models: List[str]) -> Tuple[Optional[np.ndarray], Optional[str]]:
    """(16-bit samples at 24 kHz, model) of Gemini reading the text, or (None, None).
    A busy model (429 / 5xx) or a timed-out request gets one retry after a short wait,
    then the next model."""
    body = {"contents": [{"parts": [{"text": say_as(text)}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": TTS_VOICE}}}}}
    for model in [m for m in models if m not in _SPENT]:
        for attempt in (1, 2):
            try:
                r = ai.gemini_post(key, model, body, 240)   # a backup key when the first is out
            except requests.RequestException as exc:
                print("[market_video] TTS failed ({}): {}".format(model, exc))
                # a hung or dropped request isn't a spent quota: one more try on this model
                # (7 Dec 2026: one read timeout moved the voice off a model that still had quota)
                if attempt == 1 and isinstance(exc, (requests.Timeout, requests.ConnectionError)):
                    time.sleep(5)
                    continue
                break
            if r.status_code != 200:
                print("[market_video] TTS error ({}): HTTP {} {}".format(
                    model, r.status_code, " ".join(r.text.split())[:160]))
                if r.status_code == 429 and "quota" in r.text.lower():
                    _SPENT.add(model)   # the day's free quota is used up: not again this run
                    break
                if r.status_code in (429, 500, 503) and attempt == 1:
                    time.sleep(25)
                    continue
                break
            try:
                part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
                pcm = np.frombuffer(base64.b64decode(part["data"]), dtype="<i2")
            except (KeyError, IndexError, ValueError) as exc:
                print("[market_video] TTS answer unusable ({}): {}".format(model, exc))
                break
            # Thai is read at about 14 letters a second: a clip far longer than that
            # has extra speech in it (a repeat, words that aren't in the text), one
            # far shorter was cut off (it happens: 6 s for 700 letters)
            letters = len(re.sub(r"\s", "", text))
            spoken = len(_trim(pcm)) / _RATE
            if len(pcm) < _RATE // 2 or spoken > max(4.0, letters / 7.0) or spoken < letters / 30.0:
                print("[market_video] TTS clip of {:.1f}s for {} letters looks wrong ({}); next model".format(
                    len(pcm) / _RATE, letters, model))
                break
            return pcm, model
    return None, None


def _trim(pcm: np.ndarray) -> np.ndarray:
    """The clip without its quiet start and end (keeps 80 ms on each side)."""
    step = _RATE // 50
    n = len(pcm) // step
    if not n:
        return pcm
    win = pcm[:n * step].astype(np.float32).reshape(n, step)
    loud = np.nonzero(20 * np.log10(np.sqrt((win ** 2).mean(axis=1)) / 32768 + 1e-9) > -42)[0]
    if not len(loud):
        return pcm
    a = max(0, loud[0] * step - _RATE * 8 // 100)
    b = min(len(pcm), (loud[-1] + 1) * step + _RATE * 8 // 100)
    return pcm[a:b]


def voice(says: List[str]) -> Tuple[Optional[List[np.ndarray]], Optional[str]]:
    """(each slide's voice clip, model), or (None, None).
    One request per paragraph gives each slide exactly its paragraph's length; when
    one of them fails, one request reads the whole script and it is split at the pauses."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[market_video] GEMINI_API_KEY not set; silent video")
        return None, None
    gap = np.zeros(int(_RATE * _GAP), dtype="<i2")
    clips, models = [], list(TTS_MODELS)
    for text in says:
        pcm, model = _tts_one(key, text, models)
        if pcm is None:
            print("[market_video] a paragraph got no voice; reading the whole script at once")
            break
        models = [model] + [m for m in models if m != model]   # same voice for every slide
        clips.append(np.concatenate([_trim(pcm), gap]))
    if len(clips) == len(says):
        return clips, models[0]
    pcm, model = _tts_one(key, "\n\n[long pause]\n\n".join(says), models)
    if pcm is None:
        return None, None
    edges = [0] + [int(c * _RATE) for c in _cuts(pcm, says)] + [len(pcm)]
    return [pcm[a:b] for a, b in zip(edges, edges[1:])], model


def _silences(pcm: np.ndarray, min_len: float = 0.22) -> List[Tuple[float, float]]:
    """(middle, length) in seconds of each quiet stretch of the voice."""
    step = _RATE // 50                                 # 20 ms windows
    n = len(pcm) // step
    if not n:
        return []
    win = pcm[:n * step].astype(np.float32).reshape(n, step)
    rms = np.sqrt((win ** 2).mean(axis=1)) + 1e-9
    quiet = 20 * np.log10(rms / 32768) < -42
    out, start = [], None
    for i, q in enumerate(list(quiet) + [False]):
        if q and start is None:
            start = i
        elif not q and start is not None:
            length = (i - start) * 0.02
            if length >= min_len and start > 0 and i < n:   # not the lead-in or the end
                out.append(((start + i) / 2 * 0.02, length))
            start = None
    return out


def _cuts(pcm: np.ndarray, says: List[str]) -> List[float]:
    """Where each paragraph after the first starts (seconds into the voice): at the
    pause nearest to where it should start by its share of the script's letters."""
    total = len(pcm) / _RATE
    sizes = [len(re.sub(r"\s", "", s)) or 1 for s in says]
    gaps = _silences(pcm)
    longest = max((g[1] for g in gaps), default=1.0)
    cuts, done, last = [], 0, 0.0
    for size in sizes[:-1]:
        done += size
        want = total * done / sum(sizes)
        near = [g for g in gaps if last + 1.0 < g[0] < total - 1.0 and abs(g[0] - want) < 3.0]
        # nearest wins, but a long (paragraph) pause beats a short (comma) one close by
        best = min(near, key=lambda g: abs(g[0] - want) / 3.0 - g[1] / longest, default=None)
        last = best[0] if best else max(want, last + 1.0)
        cuts.append(last)
    return cuts


# ---------- the slides ----------

def _css() -> str:
    faces = "".join("@font-face{{font-family:K;src:url('{}');font-weight:{}}}".format(
        (_FONTS / "Kanit-{}.ttf".format(n)).as_uri(), w)
        for n, w in (("Regular", 400), ("Medium", 500), ("SemiBold", 600), ("Bold", 700)))
    return faces + """
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1920px;overflow:hidden}
body{font-family:K,sans-serif;color:#eef3ff;background:
  radial-gradient(1100px 900px at 95% -5%,#1e4fd8 0%,rgba(30,79,216,0) 62%),
  radial-gradient(900px 900px at -10% 105%,#0c7c74 0%,rgba(12,124,116,0) 58%),
  linear-gradient(180deg,#081633 0%,#050d22 100%)}
.top{position:absolute;left:72px;right:72px;top:96px;display:flex;gap:10px}
.top i{flex:1;height:8px;border-radius:4px;background:rgba(255,255,255,.18)}
.top i.on{background:#ffd43b}
.brand{position:absolute;left:72px;top:112px;display:flex;align-items:center;gap:18px;
  font-size:30px;font-weight:500;color:#9fb4e6;letter-spacing:.5px}
.brand img{width:88px;height:88px}
.outro{position:absolute;left:0;right:0;top:330px;display:flex;flex-direction:column;align-items:center}
.outro img{width:660px;height:660px;filter:drop-shadow(0 0 70px rgba(255,190,60,.35))}
.outro .t{font-size:54px;font-weight:700;margin-top:70px;text-align:center}
.outro .s{font-size:34px;color:#c6d3f5;margin-top:12px;text-align:center}
.wrap{position:absolute;left:72px;right:150px;top:215px;bottom:400px;display:flex;flex-direction:column}
.pill{align-self:flex-start;font-size:32px;font-weight:600;color:#081633;background:#ffd43b;
  border-radius:40px;padding:6px 26px}
.date{font-size:34px;color:#c6d3f5;margin-top:18px}
.hook{font-size:80px;font-weight:700;line-height:1.22;margin-top:38px}
.sub{font-size:42px;line-height:1.35;color:#c6d3f5;margin-top:26px}
.tiles{display:grid;grid-template-columns:1fr 1fr;gap:22px;margin-top:auto}
.tile{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);border-radius:28px;padding:24px 28px}
.tile .n{font-size:32px;font-weight:500;color:#c6d3f5}
.tile .c{font-size:52px;font-weight:700;margin-top:4px}
.h{font-size:66px;font-weight:700;line-height:1.2}
.note{font-size:32px;color:#9fb4e6;margin-top:6px}
.rows{display:flex;flex-direction:column;justify-content:center;gap:VAR_GAP;flex:1;padding:30px 0}
.row .l{display:flex;align-items:baseline;justify-content:space-between;gap:20px}
.row .n{font-size:VAR_NAME;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row .p{font-size:VAR_LEVEL;color:#9fb4e6;margin-left:14px;font-weight:400}
.row .c{font-size:VAR_CHG;font-weight:700;white-space:nowrap}
.bar{height:VAR_BAR;border-radius:8px;background:rgba(255,255,255,.08);margin-top:8px;overflow:hidden}
.bar b{display:block;height:100%;border-radius:8px}
.up{color:#34d399}.down{color:#fb7185}.flat{color:#c6d3f5}
.bar b.up{background:linear-gradient(90deg,#059669,#34d399)}
.bar b.down{background:linear-gradient(90deg,#e11d48,#fb7185)}
.tri{display:inline-block;width:0;height:0;margin-right:12px;vertical-align:middle;
  border-left:.32em solid transparent;border-right:.32em solid transparent}
.tri.up{border-bottom:.5em solid #34d399;position:relative;top:-.08em}
.tri.down{border-top:.5em solid #fb7185;position:relative;top:-.04em}
.why{background:rgba(255,255,255,.07);border-left:8px solid #ffd43b;border-radius:18px;
  padding:24px 30px}
.why .k{font-size:30px;font-weight:600;color:#ffd43b}
.why .t{font-size:38px;line-height:1.38;margin-top:6px}
.big{font-size:62px;font-weight:700;line-height:1.28;margin-top:26px}
.ask{margin-top:44px;background:rgba(255,212,59,.12);border:2px solid rgba(255,212,59,.5);border-radius:28px;padding:28px 32px}
.ask .k{font-size:30px;font-weight:600;color:#ffd43b}
.ask .t{font-size:44px;font-weight:600;line-height:1.32;margin-top:6px}
.wrap.mid{justify-content:center}
.cta{margin-top:70px;font-size:40px;font-weight:600}
.small{font-size:28px;color:#9fb4e6;margin-top:14px;line-height:1.4}
.num{color:#ffd43b}
.hk{font-weight:700;line-height:1.16;margin-top:40px;text-wrap:balance}
.hk-say{font-size:44px;line-height:1.4;color:#c6d3f5;margin-top:36px}
.hk-small{font-size:32px;line-height:1.35;color:#9fb4e6;margin-top:30px}
"""


# a number as the eye should catch it: "48,000", "-3.2%", "$1.5" (not "S&P 500", "Q4")
_HOOK_NUM = re.compile(r"(?<![A-Za-z\d])[+\-−]?\$?\d[\d,]*(?:\.\d+)?(?:\s?(?:%|เปอร์เซ็นต์|เท่า))?")


def mark_numbers(text: str) -> str:
    """`text` as HTML with its numbers in the highlight colour (class "num")."""
    out, last = [], 0
    for m in _HOOK_NUM.finditer(text or ""):
        if re.search(r"S&P\s?$", text[max(0, m.start() - 5):m.start()]):
            continue   # "S&P 500" is a name, not a number
        out += [html.escape(text[last:m.start()]), '<span class="num">{}</span>'.format(html.escape(m.group()))]
        last = m.end()
    return "".join(out) + html.escape((text or "")[last:])


def hook_html(pill: str, screen: str, say: str, small: str = "") -> str:
    """The first slide of a short video, made to be caught in its first 2 seconds: the
    series pill, the short screen line big with its numbers highlighted, then the spoken
    sentence smaller (without a screen line, the spoken sentence is the big line) and an
    optional small line. Nothing else (date, source: the end slide shows the source)."""
    screen, say = (screen or "").strip(), (say or "").strip()
    big = screen or say
    n = len(re.sub(r"\s", "", big))
    size = ("128px" if n <= 20 else "112px" if n <= 32 else "100px" if n <= 45 else "88px" if n <= 70 else "76px")
    out = '<div class="pill">{}</div><div class="hk" style="font-size:{}">{}</div>'.format(
        html.escape(pill), size, mark_numbers(big))
    if screen and say:
        out += '<div class="hk-say">{}</div>'.format(html.escape(say))
    if small:
        out += '<div class="hk-small">{}</div>'.format(html.escape(small))
    return out


def _chg_html(r: Dict, mode: str) -> str:
    v, text = mp._change(r, mode)
    cls = "flat" if not v else ("up" if v > 0 else "down")
    tri = '<span class="tri {}"></span>'.format(cls) if v else ""
    sign = "" if not v else ("+" if v > 0 else "-")
    return '<span class="c {}">{}{}{}</span>'.format(cls, tri, sign, html.escape(text or "-"))


def _level(r: Dict) -> str:
    return mp._close(r["close"]) + ("%" if r["key"] == "us10y" else "")


def _page(slide: Dict, parts: Dict, i: int, n: int) -> str:
    mode, e = parts["mode"], html.escape
    bars = "".join('<i class="on"></i>' if j <= i else "<i></i>" for j in range(n))
    css = _css()
    if slide["kind"] == "title":
        tiles = "".join('<div class="tile"><div class="n">{}</div><div>{}</div></div>'.format(
            e(re.sub(r"\s*\(.*\)", "", mp._LABEL[k])), _chg_html(parts["rows"][k], mode))
            for k in [k for k in _TILE_KEYS if k in parts["rows"] and mp._line(parts["rows"][k], mode)][:4])
        series = config.MARKETS_WEEKLY_SERIES if mode == "weekly" else config.MARKETS_SERIES
        body = ('<div class="pill">{}</div><div class="date">{}</div><div class="hook">{}</div>'
                '{}<div class="tiles">{}</div>').format(
            e(series), e(parts["date_line"].split("|", 1)[-1].strip()), mark_numbers(slide["hook"]),
            '<div class="sub">{}</div>'.format(e(slide["subhook"])) if slide["subhook"] else "", tiles)
    elif slide["kind"] == "region":
        reg = slide["region"]
        rows = reg["rows"]
        big = len(rows) <= 3
        dense = len(rows) >= 7
        css = (css.replace("VAR_GAP", "38px" if big else "18px" if dense else "26px")
               .replace("VAR_NAME", "50px" if big else "36px" if dense else "42px")
               .replace("VAR_LEVEL", "34px" if big else "26px" if dense else "30px")
               .replace("VAR_CHG", "56px" if big else "40px" if dense else "46px")
               .replace("VAR_BAR", "22px" if big else "12px" if dense else "16px"))
        most = max(abs(mp._change(r, mode)[0] or 0) for r in rows) or 1
        closed = mp.row_notes(reg["key"], rows, parts["as_of"], mode)
        lines = []
        for r in rows:
            v = mp._change(r, mode)[0] or 0
            cls = "up" if v > 0 else "down"
            lines.append('<div class="row"><div class="l"><span class="n">{}<span class="p">{}</span></span>{}</div>'
                         '<div class="bar"><b class="{}" style="width:{:.0f}%"></b></div></div>'.format(
                e(mp._LABEL.get(r["key"]) or r.get("name") or r["key"]),
                e(_level(r) + (" · " + closed[r["key"]] if r["key"] in closed else "")),
                _chg_html(r, mode), cls, max(3, abs(v) / most * 100)))
        whole = mp.region_note(reg["key"], rows, parts["as_of"], mode)
        note = '<div class="note">{}</div>'.format(e(whole)) if whole else ""
        why = ('<div class="why"><div class="k">{}</div><div class="t">{}</div></div>'.format(
            _TH_WHY, e(_plain(reg["why"]))) if reg["why"] else "")
        body = '<div class="h">{}</div>{}<div class="rows">{}</div>{}'.format(
            e(_plain(reg["title"])), note, "".join(lines), why)
    else:
        take = _plain(parts["takeaway"])
        body = ('<div class="pill">{}</div>{}{}<div class="cta">{}</div><div class="small">{}<br>{}</div>').format(
            _TH_SUM, '<div class="big">{}</div>'.format(e(take)) if take else "",
            '<div class="ask"><div class="k">{}</div><div class="t">{}</div></div>'.format(
                _TH_ASK, e(_plain(parts["question"]))) if parts["question"] else "",
            _TH_CTA, e(mp._TH_DISCLAIMER), e("{}: {}".format(ai._TH_SOURCES, mp._TH_PRICES)))
    logo = '<img src="{}">'.format(_LOGO.as_uri()) if _LOGO.exists() else ""
    if slide["kind"] == "outro":   # the closing card: the big logo and the follow line
        return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
                '<div class="outro">{}<div class="t">{}</div><div class="s">{}</div></div>'
                '</body></html>').format(css, logo, _TH_FOLLOW, _TH_FOLLOW_SUB)
    return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
            '<div class="top">{}</div><div class="brand">{}{}</div><div class="wrap{}">{}</div>'
            '</body></html>').format(css, bars, logo, _TH_BRAND, " mid" if slide["kind"] == "end" else "", body)


def _chrome() -> str:
    for c in (os.environ.get("CHROME_PATH", ""), shutil.which("google-chrome"), shutil.which("chromium"),
              shutil.which("chromium-browser"), shutil.which("chrome"),
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"):
        if c and Path(c).exists():
            return c
    raise RuntimeError("no Chrome found (set CHROME_PATH)")


def render(pages: List[str], folder: Path) -> List[Path]:
    """Each HTML page as a 1080x1920 PNG, by headless Chrome."""
    chrome, out = _chrome(), []
    for i, page in enumerate(pages):
        src, png = folder / "slide{}.html".format(i), folder / "slide{}.png".format(i)
        src.write_text(page, encoding="utf-8")
        # Linux runners (Ubuntu 24.04) block Chrome's sandbox; the pages are our own files
        sandbox = ["--no-sandbox"] if sys.platform.startswith("linux") else []
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars"] + sandbox + [
                        "--force-device-scale-factor=1", "--allow-file-access-from-files",
                        "--window-size={},{}".format(W, H), "--virtual-time-budget=3000",
                        "--screenshot={}".format(png), src.as_uri()],
                       check=True, capture_output=True, timeout=120)
        out.append(png)
    return out


# ---------- the video ----------

def _ffmpeg() -> str:
    for c in (os.environ.get("FFMPEG_PATH", ""), shutil.which("ffmpeg")):
        if c:
            return c
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise RuntimeError("no ffmpeg found (install it or pip install imageio-ffmpeg)")


SFX_DIR = Path(__file__).resolve().parent / "assets" / "sfx"


def enter_click(rate: int) -> np.ndarray:
    """The sound of pressing a keyboard's Enter key (float, peak 1.0, at `rate`): jobs/assets/
    sfx/enter.wav when there is one, else made here: the press (a sharp click and the key's
    low thock), then the softer release 90 ms later. Every video uses the same click."""
    own = SFX_DIR / "enter.wav"
    if own.exists():
        try:
            with wave.open(str(own), "rb") as w:
                ch, width, sr = w.getnchannels(), w.getsampwidth(), w.getframerate()
                raw = np.frombuffer(w.readframes(w.getnframes()), dtype={1: "u1", 2: "<i2", 4: "<i4"}[width])
            x = raw.astype(np.float64).reshape(-1, ch).mean(axis=1)
            x = x - 128 if width == 1 else x
            if sr != rate:
                x = np.interp(np.arange(0, len(x), sr / rate), np.arange(len(x)), x)
            return x / (np.abs(x).max() or 1)
        except (wave.Error, KeyError, ValueError, OSError) as exc:
            print("[video] {} not used ({}); the built-in click instead".format(own.name, exc))
    rng = np.random.default_rng(7)

    def hit(ms: float, tone: float, loud: float) -> np.ndarray:
        n = int(rate * ms / 1000)
        t = np.arange(n) / rate
        noise = rng.standard_normal(n)
        noise = np.convolve(noise, np.ones(6) / 6, "same")              # dull: no hiss (a spark)
        return loud * (0.6 * noise * np.exp(-t / 0.004) + np.sin(2 * np.pi * tone * t) * np.exp(-t / 0.018))

    out = np.zeros(int(rate * 0.2))
    press, release = hit(60, 190, 1.0), hit(45, 260, 0.45)
    out[:len(press)] += press
    at = int(rate * 0.09)
    out[at:at + len(release)] += release
    return out / np.abs(out).max()


def _drop_sparks(x: np.ndarray, a: int, b: int, rate: int) -> None:
    """Silence a tiny burst (a click or crackle of at most 40 ms, then 80 ms of quiet) at
    the start or end of the voice clip x[a:b]: TTS clips sometimes begin or end with one,
    heard as a spark when the slide changes. Real speech is longer, so it stays."""
    step = rate // 100                                       # 10 ms frames
    n = (b - a) // step
    if n < 4:
        return
    frames = x[a:a + n * step].reshape(n, step)
    loud = 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) / 32768 + 1e-9) > -40
    for order in (range(n), range(n - 1, -1, -1)):           # from the start, then from the end
        idx = [i for i in order]
        first = next((k for k, i in enumerate(idx) if loud[i]), None)
        if first is None:
            return
        run = next((k for k in range(first, len(idx)) if not loud[idx[k]]), len(idx)) - first
        quiet = next((k for k in range(first + run, len(idx)) if loud[idx[k]]), len(idx)) - first - run
        if run <= 4 and quiet >= 8:
            for k in range(first, first + run):
                i = idx[k]
                x[a + i * step:a + (i + 1) * step] = 0.0


def _fx(voice: Path, times: List[float], folder: Path) -> Tuple[Path, Optional[Path]]:
    """The voice with its joins smoothed (no sparks, no pops where one slide's clip meets
    the next), and a track of the Enter key's click at every slide change (or None when
    VIDEO_SLIDE_CLICK is 0), on the video's own timeline (after the speed-up)."""
    with wave.open(str(voice), "rb") as w:
        rate = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64)
    cuts = np.cumsum(times[:-1])                             # seconds of the video
    edges = [0] + [min(len(x), int(round(c * TTS_SPEED * rate))) for c in cuts] + [len(x)]
    for a, b in zip(edges, edges[1:]):
        _drop_sparks(x, a, b, rate)
    fade = int(rate * 0.012)                                 # 12 ms in and out at each join: no pop
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fade))
    for e in edges[1:-1]:
        if e - fade >= 0 and e + fade <= len(x):
            x[e - fade:e] *= ramp[::-1]
            x[e:e + fade] *= ramp
    smooth = folder / (voice.stem + "_smooth.wav")
    with wave.open(str(smooth), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.clip(x, -32768, 32767).astype("<i2").tobytes())
    loud = config.VIDEO_SLIDE_CLICK
    if loud <= 0 or not len(cuts):
        return smooth, None
    click = enter_click(rate) * 32767 * min(1.0, loud)
    track = np.zeros(int(round(sum(times) * rate)) + len(click))
    for c in cuts:                                           # the key lands on the cut
        at = max(0, int(round((c - 0.05) * rate)))
        track[at:at + len(click)] += click
    clicks = folder / (voice.stem + "_clicks.wav")
    with wave.open(str(clicks), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.clip(track, -32768, 32767).astype("<i2").tobytes())
    return smooth, clicks


def encode(pngs: List[Path], times: List[float], voice: Optional[Path], out: Path) -> None:
    """Slides (each zooming in slowly, fading in and out) and the voice as an MP4, with
    the Enter key's click at every slide change."""
    cmd = [_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error"]
    for png, t in zip(pngs, times):
        cmd += ["-loop", "1", "-framerate", str(FPS), "-t", "{:.3f}".format(t), "-i", str(png)]
    clicks = None
    if voice:
        voice, clicks = _fx(voice, times, voice.parent)
        cmd += ["-i", str(voice)]
        if clicks:
            cmd += ["-i", str(clicks)]
    chains = []
    for i, t in enumerate(times):
        frames = max(1, int(round(t * FPS)))
        chains.append(
            "[{i}:v]scale={w2}:{h2},zoompan=z='1+0.035*on/{f}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            ":d=1:s={w}x{h}:fps={fps},trim=end_frame={f},setsar=1,"
            "fade=t=in:st=0:d={fd},fade=t=out:st={fo:.3f}:d={fd}[v{i}]".format(
                i=i, w2=W * 2, h2=H * 2, w=W, h=H, fps=FPS, f=frames, fd=_FADE if i else 0.01,
                fo=max(0.0, t - _FADE)))
    chains.append("{}concat=n={}:v=1:a=0[v]".format("".join("[v{}]".format(i) for i in range(len(times))),
                                                    len(times)))
    if voice:
        n = len(times)
        # the voice sped up; the clicks join after the speed-up, so they keep their sound
        chains.append("[{}:a]atempo={:.3f},apad[va]".format(n, TTS_SPEED))
        if clicks:
            chains.append("[{}:a]apad[ca];[va][ca]amix=inputs=2:duration=first:dropout_transition=0,"
                          "volume=2[a]".format(n + 1))
    cmd += ["-filter_complex", ";".join(chains), "-map", "[v]"]
    if voice:
        cmd += ["-map", "[a]" if clicks else "[va]", "-c:a", "aac", "-b:a", "160k"]
    cmd += ["-t", "{:.3f}".format(sum(times)), "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p", "-r", str(FPS), "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)


def caption(parts: Dict) -> str:
    """The Reel / TikTok description: hook, date line (how a repeat is spotted), the main
    moves, disclaimer, hashtags (max 2,200 characters, TikTok's limit)."""
    mode, rows = parts["mode"], parts["rows"]
    lines = [_plain(parts["hook"]) or _plain(parts["subhook"]), parts["date_line"], ""]
    for k in mp._HEADLINE_KEYS:
        if k in rows and mp._line(rows[k], mode):
            v, text = mp._change(rows[k], mode)
            lines.append("{} {} {}".format(mp._LABEL[k], mp._dot(v), text))
    lines += ["", "⚠️ " + mp._TH_DISCLAIMER, " ".join(parts["tags"][:6])]
    return "\n".join(lines)[:2200]


def _cut(slides: List[Dict], clips: Optional[List[np.ndarray]], parts: Dict, out: Path,
         folder: Path) -> List[float]:
    """Write one MP4 of these slides (and their voice clips); each slide's length."""
    folder.mkdir(parents=True, exist_ok=True)
    wav = None
    if clips:
        times = [len(c) / _RATE / TTS_SPEED for c in clips]
        wav = folder / "voice.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(_RATE)
            w.writeframes(np.concatenate(clips).tobytes())
    else:   # silent: long enough to read the slide; the logo card its fixed length
        times = [_OUTRO if not s["say"] else 3.0 + len(s["say"]) / 25.0 for s in slides]
    times[-1] += _TAIL
    n = sum(1 for s in slides if s["kind"] != "outro")   # the progress bar leaves out the logo card
    pngs = render([_page(s, parts, i, n) for i, s in enumerate(slides)], folder)
    encode(pngs, times, wav, out)
    return times


def make(parts: Dict, out: Path, with_voice: bool = True, keep_slides: bool = False) -> Dict:
    """Write the MP4, its caption and script (.txt next to it) and, when the video is
    too long for a Facebook Story, a short version (<name>_story.mp4).
    {"video", "story" (the file for the Story, or None), "caption", "seconds",
     "story_seconds", "voice" (the TTS model or None)}."""
    slides = build_slides(parts)
    script = "\n\n".join(s["say"] for s in slides if s["say"])
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="market_video_") as tmp:
        tmp = Path(tmp)
        spoken = [s["say"] for s in slides if s["say"]]
        said, model = voice(spoken) if with_voice else (None, None)
        clips = None
        if said:
            print("[market_video] voice {:.1f}s at x{} ({}, {})".format(
                sum(len(c) for c in said) / _RATE / TTS_SPEED, TTS_SPEED, model, TTS_VOICE))
            quiet = np.zeros(int(_RATE * _OUTRO * TTS_SPEED), dtype="<i2")   # the logo card
            it = iter(said)
            clips = [next(it) if s["say"] else quiet for s in slides]
        times = _cut(slides, clips, parts, out, tmp / "full")
        if keep_slides:   # the slide images next to the video, for checking
            for png in sorted((tmp / "full").glob("slide*.png")):
                shutil.copy(png, "{}_{}".format(out.with_suffix(""), png.name))
        print("[market_video] {} ({:.1f}s): {}".format(
            out.name, sum(times), ", ".join("{:.1f}s".format(t) for t in times)))
        story, story_times = (out, times) if sum(times) <= STORY_MAX else (None, [])
        # too long for a Story: the title, the US slide, the summary and the logo card
        last = len(slides) - 1
        for pick in ([0, 1, last - 1, last], [0, last - 1, last]):
            if story:
                break
            pick = sorted(set(pick))
            path = out.with_name(out.stem + "_story.mp4")
            story_times = _cut([slides[i] for i in pick], [clips[i] for i in pick] if clips else None,
                               parts, path, tmp / "story{}".format(len(pick)))
            print("[market_video] {} ({:.1f}s, for the Story)".format(path.name, sum(story_times)))
            if sum(story_times) <= STORY_MAX:
                story = path
        if not story:
            print("[market_video] no version short enough for a Story")
    text = caption(parts)
    out.with_suffix(".txt").write_text("{}\n\n--- voice-over script ---\n{}\n".format(text, script),
                                       encoding="utf-8")
    return {"video": out, "story": story, "caption": text, "seconds": sum(times),
            "story_seconds": sum(story_times) if story else 0.0, "voice": model}


def load_parts(path: Path, date_line: str, mode: str) -> Optional[Dict]:
    """The post's pieces that `python -m jobs.market_post --save-parts` wrote, when they
    are of this session (date line) and mode; else None."""
    try:
        parts = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if parts.get("date_line") != date_line or parts.get("mode") != mode:
        print("[market_video] {} is of another post ({}); not used".format(path, parts.get("date_line")))
        return None
    parts["as_of"] = date.fromisoformat(str(parts["as_of"]))
    return parts


def session(markets: Dict, mode: str = "auto") -> Tuple[date, str, str]:
    """(US session date, mode, date line) of markets.json."""
    as_of = date.fromisoformat(next(r for r in markets["markets"] if r.get("key") == "us")["date"])
    mode = mp.pick_mode(as_of) if mode == "auto" else mode
    return as_of, mode, mp.date_line(mode, as_of)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="out/video/market.mp4", help="the MP4 to write")
    ap.add_argument("--mode", choices=["auto", "daily", "weekly"], default="auto")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        markets = json.loads(config.MARKETS_JSON.read_text(encoding="utf-8"))
        as_of, mode, _ = session(markets, args.mode)
    except (OSError, ValueError, KeyError, StopIteration) as exc:
        print("[market_video] can't read the data: {}".format(exc))
        return 1
    post = mp.build_post(markets, mode)
    print("[market_video] {} post, US session {} ({})".format(mode, as_of, post["model"] or "no AI"))
    got = make(post["parts"], Path(args.out), with_voice=not args.no_voice, keep_slides=True)
    print("[market_video] wrote {} ({:.0f}s); Story: {}".format(got["video"], got["seconds"], got["story"]))
    print(got["caption"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
