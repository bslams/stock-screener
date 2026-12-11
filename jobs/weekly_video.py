"""Weekly long video: the week's world markets recap, told in Thai (5-10 minutes,
1920x1080), posted to YouTube's main Videos tab (not Shorts) and as a normal video
of the Facebook Page; then a Threads post with its link, and a vertical teaser (1080x1920,
up to WEEKLY_TEASER_SECONDS: the opening over the week's tiles, then "watch the full clip")
as a YouTube Short, a Facebook Reel and on TikTok, pointing to it. WEEKLY_VIDEO_DESTINATIONS
picks them. The thumbnail: the week, its main story, the S&P 500's line of the week and the
tiles of Nasdaq, SET, gold and bitcoin.

Run by .github/workflows/weekly_video.yml once a week (Sunday afternoon, when the
economic calendar already shows the coming week). Each week is posted once: a mark
in Upstash Redis (POSTED_KEY + the week's last US session) with each destination it
reached; a rerun posts only where it isn't up yet.

What it tells, one chapter each (all numbers come from the data, never from the AI):
  - the week at a glance: S&P 500, Nasdaq, SET, gold, bitcoin (data/markets.json);
  - US stocks; Europe and Asia; Thailand and ASEAN; FX, rates and commodities
    (1-week changes of data/markets.json);
  - the week's main news (Google News headlines of the past 7 days, as the weekly
    market post uses them);
  - the S&P 500's biggest gainers and losers of the week (the price dataset of the
    weekly movers email: Upstash Redis, else Yahoo);
  - the week ahead: the economic calendar (Forex Factory, Thai events) and the big
    S&P 500 companies reporting (data/screener.json), as the week-ahead post uses them;
  - a short wrap-up and a question.
One Gemini request writes the narration from those facts; a phrase with a number that
isn't in them is left out. The slides (tables, bars, news cards, the calendar) are
drawn by the code from the data. The voice is edge-tts (no Gemini TTS quota), with
the music of jobs/assets/music/ quietly under it; frames, subtitles and the encoding
are jobs/story_video.py's.

Usage:
    python -m jobs.weekly_video --dry-run                 # make the video, don't upload
    python -m jobs.weekly_video --dry-run --max-scenes 6  # quick test: a short cut of it
    python -m jobs.weekly_video --force                   # even where this week is already up
    python -m jobs.weekly_video --only facebook           # given destinations only
"""
import argparse
import html
import json
import re
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests

from . import ai_news as ai, config, fb_post as fbp, fetch_data as fd, market_video as mv, redis_store
from . import market_post as mp, outlook_post as op, story_video as sv, tiktok_post as tt
from . import video_post as vp, youtube_post as yt

WHO = "weekly_video"
TH_TZ = timezone(timedelta(hours=7))
POSTED_KEY = "stock-screener:weekly-video-posted:"   # + the week's last US session (YYYY-MM-DD)
DESTS = ["youtube", "facebook", "threads", "short", "reel", "tiktok"]
TEASER_DESTS = ("short", "reel", "tiktok")
_TIKTOK_PREFIX = "weekly-video:"                      # + the week: TikTok's repeat mark
W, H = sv.W, sv.H
_VIDEO_ICON = "\U0001f3ac"                            # clapper: the date line of the video's texts

# (key, chapter heading)
SECTIONS = [
    ("open", "ภาพรวมสัปดาห์นี้"),                        # "this week at a glance"
    ("us", "ตลาดหุ้นสหรัฐฯ"),                           # "US stocks"
    ("world", "ตลาดหุ้นยุโรปและเอเชีย"),                 # "Europe and Asia"
    ("asean", "ตลาดหุ้นไทยและอาเซียน"),                  # "Thailand and ASEAN"
    ("macro", "ค่าเงิน ดอกเบี้ย และสินค้าโภคภัณฑ์"),        # "FX, rates and commodities"
    ("news", "ข่าวสำคัญประจำสัปดาห์"),                   # "the week's main news"
    ("movers", "หุ้นเด่น S&P 500 ประจำสัปดาห์"),          # "S&P 500 movers of the week"
    ("ahead", "จับตาสัปดาห์หน้า"),                       # "the week ahead"
    ("close", "สรุปส่งท้าย"),                            # "wrap-up"
]
_REGIONS = {"us": ["us"], "world": ["europe", "asia"], "asean": ["asean"], "macro": ["macro"]}
_GLANCE = ["us", "ndx", "th", "gold", "btc"]           # the opening's tiles
_TH_TITLE = "สรุปตลาดหุ้นโลกประจำสัปดาห์"               # "world markets, the week in review"
_TH_WEEK_CHANGE = "เปลี่ยนแปลง 1 สัปดาห์"                 # "1-week change"
_TH_NEWS_N = "ข่าวที่ {} จาก {}"                          # "story {} of {}"
_TH_GAINERS, _TH_LOSERS = "ขึ้นแรงสุด", "ลงแรงสุด"         # "biggest gainers / losers"
_TH_EVENTS, _TH_EARNINGS = "ตัวเลขเศรษฐกิจและเหตุการณ์", "บริษัทใหญ่ประกาศงบ"   # "data and events", "big companies reporting"
_TH_NO_CALENDAR = "ปฏิทินเศรษฐกิจยังไม่ออก"               # "the calendar isn't out yet"
_TH_HOLIDAY = "วันหยุดตลาด"                                # "market holiday"
_TH_ASK = "ชวนคุย"                                         # "let's talk"
_TH_FOLLOW = "กดติดตาม ลงทุนยังไง"
_TH_FOLLOW_SUB = "สรุปตลาดหุ้นโลกให้ฟังทุกสัปดาห์"           # "the world markets recap, every week"
_TH_DISCLAIMER = "วิดีโอนี้จัดทำเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"
_TH_END_SAY = ("ทั้งหมดนี้คือสรุปตลาดหุ้นโลกประจำสัปดาห์ ถ้าชอบคลิปแบบนี้ กดติดตามช่องลงทุนยังไงไว้ได้เลยครับ "
               "แล้วพบกันใหม่สัปดาห์หน้าครับ")
_TH_WATCH_FULL = "ดูคลิปเต็ม {} นาที"                     # "watch the full clip, {} minutes"
_TH_INSIDE = "ตลาดหุ้นโลก · ข่าวเด่น · หุ้นเด่น · จับตาสัปดาห์หน้า"   # "world markets · news · movers · the week ahead"
_TH_TEASER_SAY = ("สรุปครบทุกตลาด ข่าวเด่น หุ้นเด่น และสิ่งที่ต้องจับตาสัปดาห์หน้า "
                  "ดูคลิปเต็มได้ที่ช่องลงทุนยังไงครับ")    # "every market, the news, movers, next week: the full clip on ลงทุนยังไง"
_TEASER_END = 8.0                                     # seconds of the teaser's end card, about
_TEASER_TILES = ["us", "ndx", "dji", "th", "gold", "btc"]
_TH_CONTENTS = "สารบัญ"
_TH_SOURCES = "แหล่งข้อมูล"                                 # "sources"
_TH_DAY = ["จ.", "อ.", "พ.", "พฤ.", "ศ.", "ส.", "อา."]
# GICS sector names (data/screener.json) in Thai; Yahoo's names come from stock_post._SECTOR_TH
_GICS_TH = {"Information Technology": "เทคโนโลยี", "Health Care": "สุขภาพ", "Financials": "การเงิน",
            "Consumer Discretionary": "สินค้าฟุ่มเฟือย", "Consumer Staples": "สินค้าจำเป็น", "Materials": "วัสดุ"}
_CUR = {"USD": "US", "EUR": "EU", "JPY": "JP", "CNY": "CN", "GBP": "UK", "THB": "TH"}


def _log(msg: str) -> None:
    print("[{}] {}".format(WHO, msg), flush=True)


# ---------- the facts ----------

def _name(r: Dict) -> str:
    return mp._LABEL.get(r["key"]) or r.get("name") or r["key"]


def _level(r: Dict) -> str:
    return mp._close(r["close"]) + ("%" if r["key"] == "us10y" else "")


def week_movers(most: int = 5) -> Optional[Dict]:
    """The S&P 500's biggest gainers / losers of the week, with names and sectors
    (the weekly movers email's data), or None."""
    from . import notify_weekly as nw
    from .movers_post import _short_name
    from .stock_post import _SECTOR_TH
    payload = nw._load_from_redis() or nw._load_from_yahoo()
    if not payload or len(payload.get("dates") or []) < 2:
        return None
    got = nw.build_weekly(payload, most)
    try:
        screener = json.loads(config.SCREENER_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        screener = {}
    info = {r["symbol"]: r for r in screener.get("all") or [] if r.get("symbol")}
    for r in got["gainers"] + got["losers"]:
        i = info.get(r["symbol"]) or {}
        r["name"] = _short_name(i.get("name") or r["symbol"])
        sector = i.get("sector") or ""
        r["sector"] = _GICS_TH.get(sector) or _SECTOR_TH.get(sector) or sector
    return got


def gather(today: date, with_news: bool = True) -> Dict:
    """The week's facts: {"as_of", "monday", "span", "rows", "regions", "movers", "heads",
    "next" (the coming Monday), "events", "calendar" (False: the feed isn't the coming
    week yet), "earn"}. Raises when data/markets.json can't be used."""
    markets = json.loads(config.MARKETS_JSON.read_text(encoding="utf-8"))
    why = mp._check(markets)
    if why:
        raise RuntimeError(why)
    rows = {r["key"]: r for r in markets.get("markets") or [] if r.get("key")}
    as_of = date.fromisoformat(rows["us"]["date"])
    monday = as_of - timedelta(days=as_of.weekday())
    regions = {}
    for rkey, title, keys in mp.REGIONS:
        regions[rkey] = {"title": title, "rows": [rows[k] for k in keys if k in rows and mp._line(rows[k], "weekly")]}
    nxt = op.coming_monday(today)
    week = op.week_data(nxt)
    # this week's news only (from the Sunday before, Thai time) and real headlines, not quote pages
    since = datetime(monday.year, monday.month, monday.day, tzinfo=TH_TZ) - timedelta(hours=12)
    heads = [h for h in (mp._headlines("weekly", most=40) if with_news else [])
             if (not h.get("time") or h["time"] >= since) and len(h["title"].split()) >= 5
             and not re.search(r"(?i)price chart|\bquote\b|stock price today", h["title"])]
    _log("{} headlines, {} events, {} companies reporting next week".format(
        len(heads), len(week["events"]), len(week["earn"])))
    return {"as_of": as_of, "monday": monday, "span": op.week_span(monday), "rows": rows, "regions": regions,
            "movers": week_movers(), "heads": heads[:24], "next": nxt, "next_span": op.week_span(nxt),
            "events": week["events"][:8], "calendar": week["ff"] is not None, "earn": week["earn"][:8]}


def _event_when(e: Dict) -> str:
    return "{} {}".format(_TH_DAY[e["day"].weekday()], e["time"] or "").strip()


def facts_text(f: Dict) -> str:
    """The facts as the AI reads them (every number it may say is here)."""
    out = ["WEEK: {} (Monday to Friday); prices up to the US close of {}.".format(f["span"], f["as_of"]), "",
           "MARKETS (close, 1-week change):"]
    for rkey, g in f["regions"].items():
        if g["rows"]:
            out.append("[{}] {}".format(rkey, " | ".join(
                "{} {} {}{}".format(_name(r), _level(r), mp._signed(r, "weekly"),
                                    " ({})".format(mp.closed_note(r, f["as_of"], "weekly"))
                                    if mp.closed_note(r, f["as_of"], "weekly") else "")
                for r in g["rows"])))
    m = f.get("movers")
    if m:
        for title, key in (("S&P 500 BIGGEST GAINERS OF THE WEEK", "gainers"),
                           ("S&P 500 BIGGEST LOSERS OF THE WEEK", "losers")):
            out += ["", title + " (1-week change, price):"] + [
                "{} ({}, {}) {:+.2f}% to {:,.2f}".format(r["symbol"], r["name"], r["sector"], r["week_pct"], r["price"])
                for r in m[key]]
    if f["heads"]:
        out += ["", "HEADLINES OF THE WEEK (id. title - publisher, date):"] + [
            "{}. {} - {}{}".format(i, h["title"], h["publisher"] or "?",
                                   ", " + h["time"].astimezone(TH_TZ).strftime("%a %d %b") if h.get("time") else "")
            for i, h in enumerate(f["heads"], 1)]
    out += ["", "NEXT WEEK ({}):".format(f["next_span"])]
    if f["events"]:
        out += ["- {} Thai time: {} [{}]{}".format(
            _event_when(e), op.event_name(e) if not e["holiday"] else _TH_HOLIDAY + " " + e["title"], e["country"],
            " forecast {}, previous {}".format(e["forecast"] or "-", e["previous"] or "-")
            if (e.get("forecast") or e.get("previous")) else "") for e in f["events"]]
    else:
        out.append("- no economic calendar yet")
    if f["earn"]:
        out.append("- reporting: " + ", ".join("{} ({}, {})".format(
            r["symbol"], r["name"], _TH_DAY[r["day"].weekday()]) for r in f["earn"]))
    return "\n".join(out)


PROMPT = """You are the writer of "ลงทุนยังไง" (How To Invest), a Thai YouTube channel. Write the
narration of this week's long video "{title}" ({span}): a calm, clear weekly recap of world
markets for Thai investors, about {letters:,} letters of Thai in all (6-8 minutes spoken).

FACTS (everything you may say; every number must come from here, written the same way):
{facts}

Return JSON:
{{"title": "YouTube title, max 90 characters, Thai, with the week's main story and the dates {span}",
  "thumb": "3-6 Thai words for the thumbnail: the week's main story",
  "summary": "2-3 Thai sentences for the description",
  "open": ["the opening: the week's main story in one striking sentence, then what moved most", "what this video covers, in one sentence"],
  "us": ["...", "..."],
  "world": ["...", "..."],
  "asean": ["...", "..."],
  "macro": ["...", "..."],
  "news": [{{"id": 3, "headline": "Thai headline, max 60 letters", "say": "..."}}, ...],
  "movers": ["...", "..."],
  "ahead": ["...", "..."],
  "close": ["the week in one or two sentences, then one open question for the comments"],
  "question": "that question alone",
  "tags": ["5-8 Thai or English YouTube tags about this week's stories"]}}

Rules:
- Each string of open / us / world / asean / macro / movers / ahead / close is one scene read
  aloud: 150-450 letters of natural spoken Thai, linking words between scenes so the whole
  video flows like one story. One to three scenes per section.
- us / world / asean / macro: the markets of [us], [europe] + [asia], [asean], [macro] in
  MARKETS: the 2-4 most notable moves (the biggest rise and fall, the S&P 500 and the SET always)
  and why, only when a HEADLINE says so. Don't read out every market: the screen shows the full
  table. Say a level as a whole number ("ราว 7,047 จุด"), never with its decimals.
- news: the 3-5 most important stories of the week for investors from HEADLINES ("id" = its
  number there; one story per item, no two items about the same story), each "say" 200-400
  letters: what happened and why it matters to markets. Nothing that is not in the headline.
- movers: the top 3 gainers and top 3 losers with their 1-week change (no prices; the screen
  shows the list); a reason only when a HEADLINE names that company, otherwise the sector, and
  what the moves have in common when the sectors show it.
- ahead: the main events and companies of NEXT WEEK and why investors watch them (no forecast
  of the result). When there is no economic calendar, talk about the companies reporting.
- Numbers as digits ("1.25 เปอร์เซ็นต์", "6,850 จุด"); "%" spoken as "เปอร์เซ็นต์", "bp" as
  "เบสิสพอยต์". Rise / fall words must match the sign of the numbers.
- Facts only: no forecast of prices, no buy / sell / hold, no advice, no "should". Calm words,
  never dramatic or harsh ones (no ถล่ม, พังทลาย, หายนะ, ดิ่งเหว).
- The first scene of "open" starts straight with the week's main story and its key number
  (it is also the first 2 seconds of the vertical teaser): no greeting, no "สวัสดี", no
  "ยินดีต้อนรับ", no channel name. No greetings in later scenes either. No emoji, no markdown."""


def write_script(f: Dict, letters: int) -> Optional[Dict]:
    raw, model = sv._gemini(PROMPT.format(title=_TH_TITLE, span=f["span"], letters=letters, facts=facts_text(f)))
    if not isinstance(raw, dict):
        return None
    raw["model"] = model
    _log("script by {}: {:,} letters".format(model, sum(
        sv._letters(s) for k, _ in SECTIONS for s in (raw.get(k) or []) if isinstance(s, str))
        + sum(sv._letters(n.get("say")) for n in raw.get("news") or [] if isinstance(n, dict))))
    return raw


# ---------- the slides ----------

_CSS = (
    "body{" + sv._GRADIENT + "}"
    ".w{position:absolute;left:120px;right:120px;top:130px;bottom:300px;display:flex;flex-direction:column}"
    ".t{font-size:64px;font-weight:700;line-height:1.2}"
    ".s{font-size:34px;color:#c6d3f5;margin-top:8px}"
    ".up{color:#34d399}.down{color:#fb7185}.flat{color:#c6d3f5}"
    ".rows{display:flex;flex-direction:column;justify-content:center;flex:1;gap:VAR_GAP;margin-top:18px}"
    ".r{display:grid;grid-template-columns:520px 300px 1fr 190px;align-items:center;column-gap:30px;font-size:VAR_FS}"
    ".r .n{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}"
    ".r .l{color:#c6d3f5;text-align:right}"
    ".r .c{font-weight:700;text-align:right;white-space:nowrap}"
    ".bar{height:22px;border-radius:11px;background:rgba(255,255,255,.08);overflow:hidden}"
    ".bar b{display:block;height:100%;border-radius:11px}"
    ".bar b.up{background:linear-gradient(90deg,#059669,#34d399)}.bar b.down{background:linear-gradient(90deg,#e11d48,#fb7185)}"
    ".note{font-size:24px;color:#9fb4e6;margin-left:12px;font-weight:400}"
    ".tiles{display:grid;grid-template-columns:repeat(5,1fr);gap:26px;margin-top:auto}"
    ".tile{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);border-radius:28px;padding:26px 28px}"
    ".tile .k{font-size:30px;color:#c6d3f5;font-weight:500}.tile .v{font-size:58px;font-weight:700;margin-top:6px}"
    ".tile .p{font-size:28px;color:#9fb4e6;margin-top:2px}"
    ".big{font-size:104px;font-weight:700;line-height:1.12;margin-top:24px}"
    ".pill{align-self:flex-start;font-size:32px;font-weight:600;color:#081633;background:#ffd43b;border-radius:40px;padding:6px 28px}"
    ".hl{font-size:76px;font-weight:700;line-height:1.24;margin-top:40px;text-wrap:balance}"
    ".src{font-size:32px;color:#9fb4e6;margin-top:34px}"
    ".cols{display:grid;grid-template-columns:1fr 1fr;gap:70px;flex:1;margin-top:26px}"
    ".col h3{font-size:36px;font-weight:600;margin-bottom:14px}"
    ".m{display:grid;grid-template-columns:150px 1fr 170px;align-items:center;column-gap:20px;font-size:34px;padding:9px 0;"
    "border-bottom:1px solid rgba(255,255,255,.08)}"
    ".m .y{font-weight:700}.m .nm{color:#c6d3f5;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}"
    ".m .c{font-weight:700;text-align:right}"
    ".ev{display:grid;grid-template-columns:170px 70px 1fr;column-gap:18px;font-size:32px;padding:9px 0;"
    "border-bottom:1px solid rgba(255,255,255,.08)}"
    ".ev .d{color:#ffd43b;font-weight:600}.ev .cc{color:#9fb4e6;font-weight:600}"
    ".chips{display:flex;flex-wrap:wrap;gap:16px}"
    ".chip{font-size:32px;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.14);border-radius:18px;padding:10px 20px}"
    ".chip b{font-weight:700}.chip span{color:#ffd43b;margin-left:10px}"
    ".ask{margin-top:50px;background:rgba(255,212,59,.12);border:2px solid rgba(255,212,59,.5);border-radius:28px;padding:30px 36px}"
    ".ask .k{font-size:30px;font-weight:600;color:#ffd43b}.ask .q{font-size:48px;font-weight:600;line-height:1.32;margin-top:6px}"
)


def _page(body: str, gap: str = "18px", fs: str = "40px") -> str:
    return sv._page('<div class="w">{}</div>'.format(body), _CSS.replace("VAR_GAP", gap).replace("VAR_FS", fs))


def _cls(v) -> str:
    return "flat" if not v else ("up" if v > 0 else "down")


def _chg(r: Dict) -> Tuple[Optional[float], str]:
    v, text = mp._change(r, "weekly")
    return v, ("-" if v is None else ("+" if v > 0 else "-" if v < 0 else "") + text)


def glance_slide(f: Dict) -> str:
    e = html.escape
    tiles = []
    for k in _GLANCE:
        r = f["rows"].get(k)
        if not r or not mp._line(r, "weekly"):
            continue
        v, text = _chg(r)
        tiles.append('<div class="tile"><div class="k">{}</div><div class="v {}">{}</div><div class="p">{}</div></div>'.format(
            e(_name(r).split(" (")[0]), _cls(v), e(text), e(_level(r))))
    return _page('<div class="t">{}</div><div class="s">{}</div><div class="big">{}</div><div class="tiles">{}</div>'.format(
        e(_TH_TITLE), e(_TH_WEEK_CHANGE), e(f["span"]), "".join(tiles)))


def rows_slide(title: str, rows: List[Dict], as_of: date) -> str:
    e = html.escape
    most = max((abs(_chg(r)[0] or 0) for r in rows), default=0) or 1
    n = len(rows)
    out = []
    for r in rows:
        v, text = _chg(r)
        note = mp.closed_note(r, as_of, "weekly")
        out.append('<div class="r"><div class="n">{}{}</div><div class="l">{}</div>'
                   '<div class="bar"><b class="{}" style="width:{:.0f}%"></b></div><div class="c {}">{}</div></div>'.format(
                       e(_name(r)), '<span class="note">{}</span>'.format(e(note)) if note else "", e(_level(r)),
                       _cls(v), max(3, 100 * abs(v or 0) / most), _cls(v), e(text)))
    return _page('<div class="t">{}</div><div class="s">{}</div><div class="rows">{}</div>'.format(
        e(title), e(_TH_WEEK_CHANGE), "".join(out)),
        gap="14px" if n > 7 else "20px", fs="34px" if n > 7 else "40px")


def news_slide(n: int, total: int, headline: str, head: Optional[Dict]) -> str:
    e = html.escape
    src = ""
    if head:
        when = head["time"].astimezone(TH_TZ).date() if head.get("time") else None
        src = " · ".join(x for x in (head.get("publisher") or "", ai.th_date(when) if when else "") if x)
    return _page('<div class="pill">{}</div><div class="hl">{}</div>{}'.format(
        e(_TH_NEWS_N.format(n, total)), e(headline), '<div class="src">{}</div>'.format(e(src)) if src else ""))


def movers_slide(m: Dict) -> str:
    e = html.escape

    def col(title: str, rows: List[Dict]) -> str:
        return '<div class="col"><h3>{}</h3>{}</div>'.format(e(title), "".join(
            '<div class="m"><div class="y">{}</div><div class="nm">{}</div><div class="c {}">{:+.2f}%</div></div>'.format(
                e(r["symbol"]), e(r["name"]), _cls(r["week_pct"]), r["week_pct"]) for r in rows))
    return _page('<div class="t">{}</div><div class="s">{}</div><div class="cols">{}{}</div>'.format(
        e(SECTIONS[6][1]), e(_TH_WEEK_CHANGE), col(_TH_GAINERS, m["gainers"]), col(_TH_LOSERS, m["losers"])))


def ahead_slide(f: Dict) -> str:
    e = html.escape
    evs = "".join('<div class="ev"><div class="d">{}</div><div class="cc">{}</div><div>{}</div></div>'.format(
        e(_event_when(x)), e(_CUR.get(x["country"], x["country"] or "")),
        e(_TH_HOLIDAY if x["holiday"] else op.short_name(x))) for x in f["events"][:7]) \
        or '<div class="s">{}</div>'.format(e(_TH_NO_CALENDAR))
    chips = "".join('<div class="chip"><b>{}</b><span>{}</span></div>'.format(
        e(r["symbol"]), e(_TH_DAY[r["day"].weekday()])) for r in f["earn"])
    return _page('<div class="t">{}</div><div class="s">{}</div><div class="cols"><div class="col"><h3>{}</h3>{}</div>'
                 '<div class="col"><h3>{}</h3><div class="chips">{}</div></div></div>'.format(
                     e(SECTIONS[7][1]), e(f["next_span"]), e(_TH_EVENTS), evs, e(_TH_EARNINGS), chips))


def close_slide(f: Dict, question: str) -> str:
    e = html.escape
    return _page('<div class="t">{}</div><div class="big" style="font-size:80px">{}</div>{}'.format(
        e(_TH_TITLE), e(f["span"]),
        '<div class="ask"><div class="k">{}</div><div class="q">{}</div></div>'.format(e(_TH_ASK), e(question))
        if question else ""))


def card_page(n: int, total: int, heading: str) -> str:
    return sv._page('<div class="w2"><div class="n">{} / {}</div><div class="h">{}</div><div class="b">{}</div></div>'.format(
        n, total, html.escape(heading), html.escape(sv._TH_BRAND)),
        "body{" + sv._GRADIENT + "}.w2{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;"
        "justify-content:center;text-align:center;padding:0 160px}"
        ".n{font-size:40px;font-weight:600;color:#081633;background:#ffd43b;border-radius:40px;padding:6px 34px}"
        ".h{font-size:96px;font-weight:700;margin-top:34px;line-height:1.25}"
        ".b{position:absolute;bottom:70px;font-size:30px;color:#9fb4e6}")


def end_page(sub: str = "") -> str:
    """The closing card: logo, follow line, `sub` (default: this series' line), disclaimer."""
    logo = '<img src="{}">'.format(mv._LOGO.as_uri()) if mv._LOGO.exists() else ""
    return sv._page('<div class="w2">{}<div class="t">{}</div><div class="s">{}</div><div class="d">{}</div></div>'.format(
        logo, html.escape(_TH_FOLLOW), html.escape(sub or _TH_FOLLOW_SUB), html.escape(_TH_DISCLAIMER)),
        "body{" + sv._GRADIENT + "}.w2{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;"
        "justify-content:center}img{width:360px;height:360px;filter:drop-shadow(0 0 60px rgba(255,190,60,.35))}"
        ".t{font-size:80px;font-weight:700;margin-top:40px}.s{font-size:40px;color:#c6d3f5;margin-top:10px}"
        ".d{font-size:28px;color:#8fa3d6;margin-top:50px}")


# ---------- the scenes ----------

def build_scenes(raw: Dict, f: Dict) -> List[Dict]:
    """The narration as scenes: a title card before each chapter after the first, each
    scene over its chapter's slide (numbers checked), the end card."""
    allowed = sv.allowed_numbers(facts_text(f))
    slides = {"open": glance_slide(f), "ahead": ahead_slide(f), "close": close_slide(f, sv._clean(raw.get("question")))}
    for key, rkeys in _REGIONS.items():
        rows = [r for k in rkeys for r in f["regions"].get(k, {}).get("rows", [])]
        if rows:
            slides[key] = rows_slide(dict(SECTIONS)[key], rows, f["as_of"])
    if f.get("movers") and (f["movers"]["gainers"] or f["movers"]["losers"]):
        slides["movers"] = movers_slide(f["movers"])
    scenes: List[Dict] = []

    def add(ci: int, heading: str, say, slide: str) -> None:
        say = sv.check_say(sv._clean(say), allowed)
        if sv._letters(say) >= 20:
            scenes.append({"type": "say", "chapter": ci, "heading": heading, "say": say, "slide": slide})

    for ci, (key, heading) in enumerate(SECTIONS):
        first = len(scenes)
        if key == "news":
            items = [n for n in raw.get("news") or [] if isinstance(n, dict) and sv._clean(n.get("headline"))][:5]
            seen = set()
            items = [n for n in items if not (n.get("id") in seen or seen.add(n.get("id")))]
            for k, n in enumerate(items, 1):
                head = None
                try:
                    head = f["heads"][int(n.get("id")) - 1]
                except (TypeError, ValueError, IndexError):
                    pass
                add(ci, heading, n.get("say"), news_slide(k, len(items), sv._clean(n.get("headline")), head))
        elif key in slides:
            for say in (raw.get(key) or [])[:3]:
                add(ci, heading, say, slides[key])
        if len(scenes) > first and ci > 0:
            scenes.insert(first, {"type": "card", "chapter": ci, "heading": heading, "say": ""})
    last = scenes[-1]["chapter"] if scenes else 0
    scenes.append({"type": "end", "chapter": last, "heading": scenes[-1]["heading"] if scenes else "",
                   "say": _TH_END_SAY})
    return scenes


def fit_length(scenes: List[Dict], lo: int = 0, hi: int = 0) -> float:
    """At most `hi` seconds (default WEEKLY_VIDEO_MAX_SECONDS): the last scene of the
    chapter with the most scenes is left out until it fits (a chapter keeps its first
    scene). The length; raises when it is under `lo` (default WEEKLY_VIDEO_MIN_SECONDS:
    a thin script, no video this run)."""
    lo, hi = lo or config.WEEKLY_VIDEO_MIN_SECONDS, hi or config.WEEKLY_VIDEO_MAX_SECONDS
    total = sv.timeline(scenes)
    while total > hi:
        count: Dict[int, List[int]] = {}
        for i, s in enumerate(scenes):
            if s["type"] == "say":
                count.setdefault(s["chapter"], []).append(i)
        many = [v for v in count.values() if len(v) > 1]
        if not many:
            break
        i = max(many, key=len)[-1]
        _log("{} is over {}: left out \"{}...\"".format(sv._stamp(total), sv._stamp(hi), scenes[i]["say"][:40]))
        scenes.pop(i)
        total = sv.timeline(scenes)
    if total < lo:
        raise RuntimeError("the video would be {}, under {}: the script came out too thin; "
                           "nothing made, run it again".format(sv._stamp(total), sv._stamp(lo)))
    _log("length {} (target {}-{})".format(sv._stamp(total), sv._stamp(lo), sv._stamp(hi)))
    return total


def encode(scenes: List[Dict], folder: Path, out: Path, end_sub: str = "") -> float:
    """Draw every slide and subtitle, join them with the voice (and music); the length.
    Each "say" scene has its "slide" page; `end_sub`: the end card's line (end_page)."""
    total = sv.timeline(scenes)
    sv.write_voice(scenes, folder / "voice.wav")
    chapters = sorted({s["chapter"] for s in scenes if s["type"] == "card"} | {0})
    shots, plan = [], []
    for i, s in enumerate(scenes):
        bg = folder / "bg{}.png".format(i)
        if s["type"] == "card":
            page = card_page(chapters.index(s["chapter"]) + 1, len(chapters), s["heading"])
        elif s["type"] == "end":
            page = end_page(end_sub)
        else:
            page = s["slide"]
        shots.append((page, bg, W, H, sv.SCALE, False))
        ovs = sv._subtitles(s, i, folder, shots, lambda text, credit, h=s["heading"]: sv.overlay(h, text, credit), (W, H))
        a, b = int(round(s["start"] * sv.FPS)), int(round((s["start"] + s["len"]) * sv.FPS))
        plan.append((bg, ovs, max(1, b - a), sv._STILL, folder / "seg{:03d}.mp4".format(i), (W, H)))
    _log("drawing {} frames with Chrome".format(len(shots)))
    sv.shoot(shots)
    _log("encoding {} scenes ({:.0f}s of video)".format(len(plan), total))
    sv._join(plan, folder, total, out)
    return total


# ---------- the texts ----------

def date_line(f: Dict) -> str:
    """"🎬 <WEEKLY_VIDEO_SERIES> | <Mon>–<Fri>": in the description, the teaser and the
    Threads post, so the stats report sorts them into this series."""
    return "{} {} | {}".format(_VIDEO_ICON, config.WEEKLY_VIDEO_SERIES, f["span"])


def video_title(raw: Dict, f: Dict) -> str:
    t = sv._clean(raw.get("title"))
    if not t or len(t) > 100:
        t = "{} {}".format(_TH_TITLE, f["span"])
    return t


def video_tags(raw: Dict) -> List[str]:
    out, size = [], 0
    for t in [sv._clean(x).lstrip("#") for x in (raw.get("tags") or []) if isinstance(x, str)] \
            + str(config.WEEKLY_VIDEO_TAGS).split(","):
        t = t.strip().lstrip("#")
        if t and t.lower() not in (x.lower() for x in out) and size + len(t) + 1 <= 450:
            out.append(t)
            size += len(t) + 1
    return out


def description(raw: Dict, scenes: List[Dict], f: Dict, tags: List[str]) -> str:
    pubs = []
    for h in f["heads"]:
        if h.get("publisher") and h["publisher"] not in pubs:
            pubs.append(h["publisher"])
    src = ["{}: {}".format(_TH_SOURCES, " · ".join(x for x in (
        mp._TH_PRICES, "S&P 500: Yahoo Finance", ("ข่าว: " + ", ".join(pubs[:5])) if pubs else "",
        "ปฏิทินเศรษฐกิจ: Forex Factory" if f["calendar"] else "") if x))]
    lines = [sv._clean(raw.get("summary")), "", date_line(f), "", _TH_CONTENTS]
    lines += ["{} {}".format(sv._stamp(t), h) for t, h in sv.chapters(scenes)]
    q = sv._clean(raw.get("question"))
    lines += [""] + (["\U0001f4ac " + q, ""] if q else []) + src + ["⚠️ " + _TH_DISCLAIMER, sv.hashtags(tags)]
    return "\n".join(lines)


def teaser_texts(got: Dict, f: Dict, yt_url: str = "", fb_url: str = "") -> Dict[str, str]:
    """The teaser's texts: "short_title" / "short" (YouTube Short), "reel", "tiktok"; each
    points to the full video (its link where the platform shows links)."""
    tags = sv.hashtags(got["tags"])
    warn = "⚠️ " + _TH_DISCLAIMER
    line = date_line(f)
    full_yt = sv._TH_FULL_AT.format(yt_url) if yt_url else sv._TH_FULL_CHANNEL
    full_fb = sv._TH_FULL_AT.format(fb_url or yt_url) if (fb_url or yt_url) else sv._TH_FULL_CHANNEL
    suffix = " #Shorts"
    return {"short_title": got["title"][:100 - len(suffix)].rstrip() + suffix,
            "short": "\n\n".join([got["summary"], full_yt, line, warn, tags]),
            "reel": "\n\n".join([got["title"], got["summary"], full_fb, line, warn, tags]),
            "tiktok": "\n\n".join([got["title"], got["summary"], sv._TH_FULL_CHANNEL, line, warn, tags])}


def threads_text(got: Dict, f: Dict, link: str) -> str:
    """One Threads post pointing to the full video: title, summary, link, what is in it,
    the date line and hashtags (max 500 characters)."""
    body = "\n\n".join(x for x in (
        "\U0001f3ac " + got["title"], got["summary"],
        "▶️ {} {}".format(_TH_WATCH_FULL.format(max(1, round(got["seconds"] / 60))), link) if link else "",
        "\U0001f4d1 " + _TH_INSIDE, date_line(f)) if x)
    topic = ai.topic_tag(config.MARKETS_THREADS_TOPIC)
    tags = ["#" + t.replace(" ", "") for t in got["tags"][:4]]
    keep = "\n\n".join(x for x in ("▶️ {} {}".format(_TH_WATCH_FULL.format(
        max(1, round(got["seconds"] / 60))), link) if link else "", date_line(f)) if x)
    if ai._tlen(body) > ai._THREADS_MAX - 40:   # the link and date line always stay whole
        body = ai._cut("\U0001f3ac " + got["title"] + "\n\n" + got["summary"],
                       ai._THREADS_MAX - 44 - ai._tlen(keep)) + "\n\n" + keep
    return ai.tag_line(body, ([topic] if topic else []) + tags)


# ---------- the thumbnail ----------

def week_points(f: Dict) -> List[Tuple[date, float]]:
    """The S&P 500's daily closes from the Friday before the week to its last session
    (Yahoo), or [] (the thumbnail then goes without its line)."""
    start = f["monday"] - timedelta(days=4)
    try:
        r = fd._get(fd.CHART_URL.format(symbol="^GSPC"), headers=fd.HEADERS, timeout=30, params={
            "period1": int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp()),
            "period2": int(datetime(f["as_of"].year, f["as_of"].month, f["as_of"].day, tzinfo=timezone.utc)
                           .timestamp()) + 2 * 86400, "interval": "1d"})
        res = ((r.json().get("chart") or {}).get("result") or [None])[0] or {}
        closes = res["indicators"]["quote"][0]["close"]
        off = int((res.get("meta") or {}).get("gmtoffset") or 0)   # the exchange's own day (New York)
        pts = [((datetime(1970, 1, 1) + timedelta(seconds=t + off)).date(), float(c))
               for t, c in zip(res.get("timestamp") or [], closes) if c]
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as exc:
        _log("no S&P 500 closes for the thumbnail ({})".format(type(exc).__name__))
        return []
    before = [p for p in pts if p[0] < f["monday"]][-1:]
    week = [p for p in pts if f["monday"] <= p[0] <= f["as_of"]]
    return before + week if before and len(week) >= 2 else []


def _spark(pts: List[Tuple[date, float]], w: int, h: int, up: bool) -> str:
    """The closes as an SVG line with a soft fill under it, a dot on the last close and the
    weekday under each point."""
    lo, hi = min(v for _, v in pts), max(v for _, v in pts)
    pad = (hi - lo) * 0.15 or 1
    lo, hi = lo - pad, hi + pad
    xs = [40 + i * (w - 80) / (len(pts) - 1) for i in range(len(pts))]
    ys = [20 + (hi - v) / (hi - lo) * (h - 70) for _, v in pts]
    line = " ".join("{:.1f},{:.1f}".format(x, y) for x, y in zip(xs, ys))
    col = "#34d399" if up else "#fb7185"
    days = "".join('<text x="{:.1f}" y="{}" text-anchor="middle">{}</text>'.format(
        x, h - 8, _TH_DAY[d.weekday()]) for x, (d, _) in zip(xs, pts))
    return ('<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
            '<stop offset="0" stop-color="{c}" stop-opacity=".45"/><stop offset="1" stop-color="{c}" stop-opacity="0"/>'
            '</linearGradient></defs><polygon points="{x0:.1f},{b} {line} {x1:.1f},{b}" fill="url(#g)"/>'
            '<polyline points="{line}" fill="none" stroke="{c}" stroke-width="9" stroke-linejoin="round" '
            'stroke-linecap="round"/><circle cx="{lx:.1f}" cy="{ly:.1f}" r="14" fill="{c}"/>'
            '<g fill="#c6d3f5" font-size="26" font-family="K">{days}</g></svg>').format(
        w=w, h=h, c=col, line=line, x0=xs[0], x1=xs[-1], b=h - 50, lx=xs[-1], ly=ys[-1], days=days)


def thumbnail_page(text: str, f: Dict, pts: List[Tuple[date, float]]) -> str:
    """1280x720: the week, the main story big on the left; the S&P 500's week (its line and
    change) on the right; tiles of Nasdaq, SET, gold and bitcoin along the bottom."""
    e = html.escape
    us = f["rows"].get("us")
    v = mp._change(us, "weekly")[0] if us else None
    up = bool(v and v > 0)
    spx = ""
    if isinstance(v, (int, float)):
        spx = ('<div class="spx"><div class="k">S&amp;P 500</div><div class="v {}">{:+.2f}%</div>{}</div>').format(
            "up" if up else "down", v, _spark(pts, 520, 260, up) if pts else "")
    tiles = []
    for k in ("ndx", "th", "gold", "btc"):
        r = f["rows"].get(k)
        if not r or not mp._line(r, "weekly"):
            continue
        tv, text_v = _chg(r)
        tiles.append('<div class="tl"><span>{}</span><b class="{}">{}</b></div>'.format(
            e(_name(r).split(" (")[0]), _cls(tv), e(text_v)))
    return sv._page(
        '<div class="wk">{}</div><div class="t">{}</div>{}<div class="tiles">{}</div><div class="br">{}</div>'.format(
            e(f["span"]), e(text), spx, "".join(tiles), e(sv._TH_BRAND)),
        "body{" + sv._GRADIENT + "}"
        ".wk{position:absolute;left:48px;top:44px;font-size:40px;font-weight:700;color:#081633;background:#ffd43b;"
        "border-radius:14px;padding:0 20px}"
        ".t{position:absolute;left:48px;top:126px;width:640px;font-size:84px;font-weight:700;line-height:1.14;"
        "color:#fff;text-shadow:0 6px 24px rgba(0,0,0,.6)}"
        ".spx{position:absolute;right:36px;top:40px;width:540px;background:rgba(255,255,255,.06);"
        "border:1px solid rgba(255,255,255,.14);border-radius:28px;padding:18px 10px 6px}"
        ".spx .k{font-size:34px;font-weight:600;color:#c6d3f5;padding-left:26px}"
        ".spx .v{font-size:96px;font-weight:700;line-height:1;padding-left:22px;margin-top:4px}"
        ".up{color:#34d399}.down{color:#fb7185}.flat{color:#c6d3f5}"
        ".tiles{position:absolute;left:48px;right:36px;bottom:74px;display:flex;gap:16px}"
        ".tl{flex:1;background:rgba(5,13,34,.7);border:1px solid rgba(255,255,255,.14);border-radius:18px;"
        "padding:10px 18px;display:flex;justify-content:space-between;align-items:baseline}"
        ".tl span{font-size:26px;color:#c6d3f5}.tl b{font-size:36px;font-weight:700}"
        ".br{position:absolute;left:48px;bottom:22px;font-size:26px;color:#9fb4e6}", w=1280, h=720)


def thumbnail(raw: Dict, f: Dict, png: Path, jpg: Path) -> None:
    page = thumbnail_page(sv._clean(raw.get("thumb")) or _TH_TITLE, f, week_points(f))
    sv._shoot((page, png, 1280, 720, 1, False))
    subprocess.run([mv._ffmpeg(), "-y", "-v", "error", "-i", str(png), "-q:v", "3", str(jpg)], check=True)


# ---------- the vertical teaser (YouTube Short, Facebook Reel, TikTok) ----------

TW, TH = sv.TW, sv.TH


def v_glance(f: Dict) -> str:
    """The week's main markets as big tiles across the middle of a tall frame (clear of
    the title on top and the subtitle under them)."""
    e = html.escape
    tiles = []
    for k in _TEASER_TILES:
        r = f["rows"].get(k)
        if not r or not mp._line(r, "weekly"):
            continue
        v, text = _chg(r)
        tiles.append('<div class="tile"><div class="k">{}</div><div class="v {}">{}</div><div class="p">{}</div></div>'.format(
            e(_name(r).split(" (")[0]), _cls(v), e(text), e(_level(r))))
    return sv._page('<div class="g">{}</div>'.format("".join(tiles)),
                    "body{" + sv._GRADIENT + "}"
                    ".g{position:absolute;left:60px;right:60px;top:600px;height:760px;display:grid;"
                    "grid-template-columns:1fr 1fr;gap:24px}"
                    ".tile{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);border-radius:30px;"
                    "padding:26px 30px;display:flex;flex-direction:column;justify-content:center}"
                    ".k{font-size:38px;color:#c6d3f5;font-weight:500}.v{font-size:84px;font-weight:700;line-height:1.1}"
                    ".p{font-size:32px;color:#9fb4e6}"
                    ".up{color:#34d399}.down{color:#fb7185}.flat{color:#c6d3f5}", TW, TH)


def v_end(minutes: int) -> str:
    logo = '<img src="{}">'.format(mv._LOGO.as_uri()) if mv._LOGO.exists() else ""
    return sv._page('<div class="w">{}<div class="t">{}</div><div class="s">{}</div><div class="c">{}</div>'
                    '<div class="b">{}</div><div class="d">{}</div></div>'.format(
                        logo, html.escape(_TH_WATCH_FULL.format(minutes)), html.escape(sv._TH_WHERE),
                        html.escape(_TH_INSIDE), html.escape(sv._TH_BRAND), html.escape(_TH_DISCLAIMER)),
                    "body{" + sv._GRADIENT + "}.w{position:absolute;left:0;right:0;top:300px;display:flex;"
                    "flex-direction:column;align-items:center;text-align:center;padding:0 80px}"
                    "img{width:300px;height:300px;filter:drop-shadow(0 0 60px rgba(255,190,60,.35))}"
                    ".t{font-size:92px;font-weight:700;margin-top:50px;color:#ffd43b}"
                    ".s{font-size:52px;font-weight:600;margin-top:16px}"
                    ".c{font-size:38px;color:#c6d3f5;margin-top:36px;line-height:1.45}"
                    ".b{font-size:40px;color:#c6d3f5;margin-top:30px}"
                    ".d{font-size:28px;color:#8fa3d6;margin-top:60px}", TW, TH)


def make_teaser(scenes: List[Dict], f: Dict, folder: Path, out: Path, minutes: int) -> float:
    """The teaser (at most WEEKLY_TEASER_SECONDS): the opening chapter with the long video's
    voice over the week's tiles, then the "watch the full clip" card; its length."""
    most = config.WEEKLY_TEASER_SECONDS
    hook, t = [], 0.0
    for s in scenes:
        if s["chapter"] == 0 and s["type"] == "say":
            if hook and t + s["len"] > most - _TEASER_END:
                break
            hook.append(dict(s))
            t += s["len"]
    tscenes = hook + [{"type": "end", "chapter": 0, "heading": "", "say": _TH_TEASER_SAY}]
    sv.voice(tscenes, folder)            # only its end card: the rest has the long video's voice
    while sv.timeline(tscenes) > most and sum(s["type"] == "say" for s in tscenes) > 1:
        tscenes.pop(max(i for i, s in enumerate(tscenes) if s["type"] == "say"))
    folder = folder / "teaser"
    folder.mkdir(parents=True, exist_ok=True)
    total = sv.timeline(tscenes)
    sv.write_voice(tscenes, folder / "voice.wav", every_slide=True)
    title = "{} {}".format(_TH_TITLE, f["span"])
    shots, plan = [], []
    for i, s in enumerate(tscenes):
        bg = folder / "bg{}.png".format(i)
        shots.append((v_end(minutes) if s["type"] == "end" else v_glance(f), bg, TW, TH, sv.SCALE, False))
        ovs = sv._subtitles(s, i, folder, shots, lambda text, credit: sv.v_overlay(title, text, credit), (TW, TH), 60)
        a, b = int(round(s["start"] * sv.FPS)), int(round((s["start"] + s["len"]) * sv.FPS))
        plan.append((bg, ovs, max(1, b - a), sv._STILL, folder / "seg{:03d}.mp4".format(i), (TW, TH)))
    _log("teaser: drawing {} frames, encoding {} scenes ({:.0f}s)".format(len(shots), len(plan), total))
    sv.shoot(shots)
    sv._join(plan, folder, total, out)
    return total


# ---------- the job ----------

def make(f: Dict, out: Path, max_scenes: int = 0, teaser: bool = True) -> Optional[Dict]:
    """Write the video, its thumbnail (.jpg) and texts (.txt) next to `out`, and the vertical
    teaser (<out>_teaser.mp4) when `teaser`; {"title", "description", "summary", "tags",
    "thumb", "seconds", "teaser", "teaser_seconds"} or None when the script failed."""
    raw = write_script(f, config.WEEKLY_VIDEO_LETTERS)
    if not raw:
        _log("no script from Gemini; nothing made")
        return None
    scenes = build_scenes(raw, f)
    if max_scenes:
        scenes = scenes[:max_scenes] + scenes[-1:]
    _log("{} scenes, {:,} letters of narration".format(len(scenes), sum(sv._letters(s["say"]) for s in scenes)))
    thumb = out.with_suffix(".jpg")
    out.parent.mkdir(parents=True, exist_ok=True)
    short, short_len = None, 0.0
    with tempfile.TemporaryDirectory(prefix="weekly_") as tmp:
        folder = Path(tmp)
        sv.voice(scenes, folder)
        if not max_scenes:     # a test cut is short on purpose
            fit_length(scenes)
        seconds = encode(scenes, folder, out)
        if teaser:
            short = out.with_name(out.stem + "_teaser.mp4")
            short_len = make_teaser(scenes, f, folder, short, max(1, round(seconds / 60)))
        thumbnail(raw, f, folder / "thumb.png", thumb)
    tags = video_tags(raw)
    got = {"title": video_title(raw, f), "description": description(raw, scenes, f, tags),
           "summary": sv._clean(raw.get("summary")), "tags": tags, "thumb": thumb, "seconds": seconds,
           "teaser": short, "teaser_seconds": short_len}
    texts = teaser_texts(got, f, "https://www.youtube.com/watch?v=...")
    out.with_suffix(".txt").write_text("{}\n\n{}\n\nTAGS: {}\n\n--- script ({}) ---\n{}\n\n--- teaser texts ---\n{}"
                                       "\n\n--- Threads ---\n{}\n".format(
        got["title"], got["description"], ", ".join(tags), raw.get("model"), "\n\n".join(
            "[{} {} | {}] {}".format(sv._stamp(s["start"]), s["type"], s["heading"], s["say"]) for s in scenes),
        "\n\n".join("[{}]\n{}".format(k, v) for k, v in texts.items()),
        threads_text(got, f, "https://www.youtube.com/watch?v=...")), encoding="utf-8")
    _log("video {} ({}), thumbnail {}, texts {}".format(out, sv._stamp(seconds), thumb.name,
                                                      out.with_suffix(".txt").name))
    if short:
        _log("teaser {} ({})".format(short, sv._stamp(short_len)))
    return got


def posted(week: str) -> Dict[str, Dict]:
    """Where this week's video is up already: {destination: {"id", "url", "at"}}."""
    return (redis_store.get_json(POSTED_KEY + week) or {}).get("done") or {}


def _save(week: str, dest: str, vid: str, url: str) -> None:
    mark = redis_store.get_json(POSTED_KEY + week) or {}
    mark.setdefault("done", {})[dest] = {"id": vid, "url": url, "at": int(time.time())}
    redis_store.set_json(POSTED_KEY + week, mark, ex=120 * 86400)


def _ready(dest: str) -> Optional[str]:
    if dest in ("youtube", "short"):
        return yt.ready()
    if dest == "threads":
        return None if config.THREADS_ACCESS_TOKEN else "THREADS_ACCESS_TOKEN empty"
    if dest == "tiktok":
        return tt.ready()
    if config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN:
        return None
    return "FACEBOOK_PAGE_ID / FACEBOOK_PAGE_ACCESS_TOKEN empty"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="out/video/weekly.mp4", help="where to write the video")
    ap.add_argument("--dry-run", action="store_true", help="make the video, don't upload it")
    ap.add_argument("--force", action="store_true", help="upload even where this week is already up")
    ap.add_argument("--only", help="comma-separated destinations: " + ",".join(DESTS))
    ap.add_argument("--privacy", choices=["public", "unlisted", "private"], help="YouTube privacy for this run")
    ap.add_argument("--max-scenes", type=int, default=0, help="a short test cut: the first N scenes + the end")
    ap.add_argument("--no-news", action="store_true", help="no headlines (no Google News request)")
    ap.add_argument("--date", help="the run's day (Thai date, YYYY-MM-DD); default: today")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    today = date.fromisoformat(args.date) if args.date else datetime.now(TH_TZ).date()
    try:
        f = gather(today, with_news=not args.no_news)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        _log("no usable market data: {}".format(exc))
        return 1
    week = f["as_of"].isoformat()
    want = [d.strip() for d in (args.only or config.WEEKLY_VIDEO_DESTINATIONS).split(",") if d.strip() in DESTS]
    todo, up = [], {}
    if not args.dry_run:
        try:
            up = posted(week)
        except (redis_store.RedisError, requests.RequestException) as exc:
            _log("can't read the marks ({}); nothing posted, so nothing is posted twice".format(exc))
            return 1
        for d in want:
            why = _ready(d)
            if d in up and not args.force:
                _log("{}: this week is up already ({}); --force to post again".format(d, up[d].get("url")))
            elif why:
                _log("{}: skipped ({})".format(d, why))
            else:
                todo.append(d)
        if not todo:
            _log("nothing to post")
            return 0
    out = Path(args.out)
    try:
        got = make(f, out, args.max_scenes, teaser=args.dry_run or any(d in TEASER_DESTS for d in todo))
    except RuntimeError as exc:
        _log(str(exc))
        return 1
    if not got:
        return 1
    if args.dry_run:
        _log("dry run; nothing posted. Title: {}".format(got["title"]))
        return 0

    privacy = args.privacy or config.WEEKLY_VIDEO_PRIVACY or None
    # the links the teaser and the Threads post point to: this run's uploads, else earlier ones
    links = {d: (up.get(d) or {}).get("url") or "" for d in ("youtube", "facebook")}
    failed = []

    def post(dest: str, fn) -> None:
        """One destination: fn() -> (id, url), then its mark; a failure is logged and the
        others still go."""
        try:
            vid, url = fn()
        except Exception as exc:  # noqa: BLE001 - network / API errors of one platform
            _log("{}: failed: {}: {}".format(dest, type(exc).__name__, exc))
            failed.append(dest)
            return
        if dest in links:
            links[dest] = url
        try:
            _save(week, dest, vid, url)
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
        url = fbp._th_post([threads_text(got, f, link)], fbp._image_link(got["thumb"], {}))
        return url.rstrip("/").rsplit("/", 1)[-1], url

    def short():
        texts = teaser_texts(got, f, links["youtube"], links["facebook"])
        vid = yt.upload_video(got["teaser"], texts["short_title"], texts["short"], got["tags"], privacy=privacy)
        return vid, "https://youtube.com/shorts/" + vid

    def reel():
        url = vp.post_reel(got["teaser"], teaser_texts(got, f, links["youtube"], links["facebook"])["reel"],
                           comment=False)
        return url.rstrip("/").rsplit("/", 1)[-1], url

    def tiktok():
        pid = tt.publish(got["teaser"], teaser_texts(got, f)["tiktok"], _TIKTOK_PREFIX + week)
        return pid, "tiktok publish id " + pid

    for dest, fn in (("youtube", youtube), ("facebook", facebook), ("threads", threads),
                     ("short", short), ("reel", reel), ("tiktok", tiktok)):
        if dest in todo:
            post(dest, fn)
    if failed:
        _log("failed: {}; a rerun posts only where it isn't up".format(", ".join(failed)))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
