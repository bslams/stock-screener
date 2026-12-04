"""Post the world market summary (stock indices, FX, rates, commodities,
bitcoin) to the Facebook Page and to Threads.

Run by .github/workflows/market_post.yml (started by an Upstash QStash
schedule, 08:00 Thai time). It reads data/markets.json, which the daily
05:00 run commits after the US close, so it needs no price download of its own:
  - Monday to Friday sessions: the daily post (1-day changes),
  - after the last session of the week (the Saturday run): the weekly post
    (1-week changes) instead of that day's daily post.
Gemini writes the hook, one line per region on why it moved (only from recent
market headlines, Google News), a summary, a question and hashtags. All prices
and % changes come from the data, never from the AI. Without Gemini (no key /
no answer) the post goes up with the numbers only.
The post carries a card image (jobs/post_card.py: the hook and a tile per main
market; skipped when Chrome is missing): Facebook a photo post, Threads on the
main post. The video (jobs/video_post.py) stays a post of its own.

The post's date line is the US session's date, so each session (or week) is
posted once: the Sunday / Monday runs and a run after a failed daily run find
that post already up and skip. It refuses a markets.json saved before the US
close or older than 5 days (exit 1).
A stock index whose last session isn't the US session's date (closed for a holiday)
is labelled "ปิด <date>" (closed_note): on the region's header when the whole region
was closed, else on that market's own line (also the Threads main post, the card tile
and the video, whose voice-over then leaves it out).

Usage:
    python -m jobs.market_post                    # write the post and publish it
    python -m jobs.market_post --dry-run          # only print it
    python -m jobs.market_post --force            # publish even if it is already up
    python -m jobs.market_post --mode weekly      # daily / weekly instead of by the day
    python -m jobs.market_post --save-parts F     # also save the pieces for the video
"""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional
from urllib.parse import urlencode

from . import ai_news as ai, config, fb_post, post_card

_UP, _DOWN, _FLAT = "\U0001f7e2", "\U0001f534", "⚪"  # green / red / white circle
_ICON = "\U0001f310"                    # globe: only in the date line (how a repeat is spotted)

# (region key for the AI, header, rows of markets.json in order)
REGIONS = [
    ("us", "\U0001f1fa\U0001f1f8 ตลาดหุ้นสหรัฐฯ", ["us", "ndx", "dji"]),
    ("europe", "\U0001f1ea\U0001f1fa ตลาดหุ้นยุโรป", ["eu"]),
    ("asia", "\U0001f30f ตลาดหุ้นเอเชีย", ["jp", "kr", "tw", "cn", "sz", "hk", "in"]),
    ("asean", "\U0001f1f9\U0001f1ed ตลาดหุ้นไทยและอาเซียน", ["th", "sg", "my", "id", "vn"]),
    ("macro", "\U0001f4b5 ค่าเงิน อัตราดอกเบี้ย และสินค้าโภคภัณฑ์",
     ["usdthb", "us10y", "dxy", "vix", "gold", "silver", "brent", "copper", "btc"]),
]
# row key: name in the post (with the country in Thai where the index name doesn't say it)
_LABEL = {
    "us": "S&P 500", "ndx": "Nasdaq 100", "dji": "Dow Jones", "eu": "Euro Stoxx 50",
    "jp": "Nikkei 225 (ญี่ปุ่น)", "kr": "KOSPI (เกาหลีใต้)", "tw": "TAIEX (ไต้หวัน)",
    "cn": "SSE เซี่ยงไฮ้ (จีน)", "sz": "SZSE เซินเจิ้น (จีน)", "hk": "Hang Seng (ฮ่องกง)", "in": "SENSEX (อินเดีย)",
    "th": "SET (ไทย)", "sg": "STI (สิงคโปร์)", "my": "KLCI (มาเลเซีย)",
    "id": "IDX (อินโดนีเซีย)", "vn": "VN30 ETF (เวียดนาม)",
    "usdthb": "เงินบาท USD/THB", "us10y": "บอนด์สหรัฐฯ 10 ปี", "dxy": "ดัชนีดอลลาร์ (DXY)",
    "vix": "VIX (ดัชนีความกลัว)", "gold": "ทองคำ", "silver": "แร่เงิน (Silver)", "brent": "น้ำมันดิบ Brent",
    "copper": "ทองแดง", "btc": "Bitcoin",
}
# the main Threads post: one line each
_HEADLINE_KEYS = ["us", "ndx", "eu", "jp", "hk", "th", "gold", "btc"]
# the card image: a tile each (2 columns)
_CARD_KEYS = ["us", "ndx", "eu", "jp", "hk", "th", "usdthb", "us10y", "gold", "btc"]

_TH_DAILY = "ปิดตลาด"                                           # "market close"
_TH_SESSION = "ปิด"                                              # "closed" (a region's own date)
_TH_THB_UP, _TH_THB_DOWN = "บาทอ่อนค่า", "บาทแข็งค่า"          # "baht weaker / stronger"
_TH_MORE = "รายละเอียดแต่ละภูมิภาคและปัจจัยที่เกี่ยวข้อง อยู่ในเธรดด้านล่าง"                # "each region and why, in the thread below"
_TH_DISCLAIMER = "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"    # "for education, not investment advice"
_TH_PRICES = "ราคาปิด Yahoo Finance"                            # "closing prices: Yahoo Finance"
_TH_NEWS = "ข่าว"                                                # "news"
_TH_SUBHOOK = {"daily": "สรุปความเคลื่อนไหวของตลาดหุ้นและสินทรัพย์ทั่วโลกเมื่อคืนนี้",      # "world markets last night"
               "weekly": "สรุปความเคลื่อนไหวของตลาดหุ้นและสินทรัพย์ทั่วโลกตลอดสัปดาห์ที่ผ่านมา"}  # "world markets this week"

MARKET_PROMPT = """You write a social media post summarising world markets {period}
for Thai retail investors. The changes below are {change}.
Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{
  "hook": "first line, max ~12 words: the most striking move or pattern in the data below
           (e.g. US tech leading, gold jumping, Asia lagging the US); true and backed by the
           data or headlines - no clickbait",
  "hook_icon": "one of: {icons}",
  "subhook": "second line, max ~14 words: why an ordinary Thai investor should care",
  "regions": {{"us": "...", "europe": "...", "asia": "...", "asean": "...", "macro": "..."}},
  "takeaway": "one short sentence tying {period_short} together, only from the data and headlines",
  "question": "one specific question that is easy to answer in a few words, asking readers'
               opinion about these markets; not about buying or selling",
  "hashtags": ["#2 to #4 hashtags in {lang}, no spaces, for the themes"],
  "hashtags_en": ["#1 to #3 English hashtags for the themes, no spaces, e.g. #Gold #Nasdaq"]
}}}}
"regions": max ~18 words each: why that region moved, ONLY from the headlines below (a cause
they name: central banks, data, earnings, trade, oil, politics); empty string when no headline
clearly explains it. The reason must fit the direction of that region's
moves as counted below (a region that mostly fell -> a reason it fell). Say no more than the
headlines. The hook and takeaway must not say all / global markets rose or fell unless every
region below moved that way. A region line gives the cause; don't say which of its markets
rose or fell (the numbers are shown next to it). "macro" is about the baht, US yields, the
dollar, VIX, gold, silver, oil, copper and bitcoin; "asean" includes Thailand's SET.
Numbers in any text: only the % changes given below, written the same way; don't repeat a
region's numbers in its line (they are shown already). Keep index and company names in English;
no emoji in the texts (they are added); no engagement bait; no "buy" / "sell" or targets.

{markets}

HEADLINES:
{headlines}
"""


def _pct(v) -> str:
    return "{:+.2f}%".format(v) if isinstance(v, (int, float)) else "-"


def _dot(v) -> str:
    return _FLAT if not v else (_UP if v > 0 else _DOWN)


def _signed(r: Dict, mode: str) -> str:
    """The change with its sign, for the AI: "+5.60%", "-9 bp"."""
    v, text = _change(r, mode)
    return "-" if v is None else ("-" if v < 0 else "+") + text


def _mood(rows: List[Dict], mode: str) -> str:
    """"up" / "down" when most of the rows rose / fell, else "mixed"."""
    vals = [_change(r, mode)[0] or 0 for r in rows]
    up, down = sum(v > 0 for v in vals), sum(v < 0 for v in vals)
    return "up" if up > down else "down" if down > up else "mixed"


# Thai words for a rise / a fall: a region line must not claim the opposite of its numbers
_UP_WORDS = re.compile("ขึ้น|บวก|ฟื้น|รีบาวด์|พุ่ง|ทะยาน|คึกคัก")
_DOWN_WORDS = re.compile("ลง|ลบ|ร่วง|ดิ่ง|ทรุด|เทขาย|แรงขาย|ซบเซา")
# "the whole world / all markets" in a hook: only true when every region moved the same way
_WHOLE_WORLD = re.compile("ทั่วโลก|พร้อมกัน|ทุกภูมิภาค|ทุกตลาด")


def _fits(text: str, mood: str) -> bool:
    """False when the line only talks of a rise while the region mostly fell (or the reverse)."""
    up, down = bool(_UP_WORDS.search(text)), bool(_DOWN_WORDS.search(text))
    return not ((mood == "down" and up and not down) or (mood == "up" and down and not up))


def _close(v: float) -> str:
    return "{:,.2f}".format(v)


def _change(r: Dict, mode: str):
    """(value for the colour, text) of the row's 1-day / 1-week change, or (None, None)."""
    k = "d1" if mode == "daily" else "wow"
    unit = r.get("change_unit")
    if unit in ("bp", "pt"):
        v = r.get("{}_{}".format(k, unit))
        return (v, "{:d} {}".format(abs(int(v)), unit)) if isinstance(v, (int, float)) else (None, None)
    v = r.get(k + "_pct")  # the arrow shows the direction
    return (v, "{:.2f}%".format(abs(v))) if isinstance(v, (int, float)) else (None, None)


def _line(r: Dict, mode: str) -> Optional[str]:
    v, text = _change(r, mode)
    if text is None or not isinstance(r.get("close"), (int, float)):
        return None
    name = _LABEL.get(r["key"]) or r.get("name") or r["key"]
    level = _close(r["close"]) + ("%" if r["key"] == "us10y" else "")
    s = "{} {} {} {}".format(name, level, _dot(v), text)
    if r["key"] == "usdthb" and v:
        s += " ({})".format(_TH_THB_UP if v > 0 else _TH_THB_DOWN)
    return s


def _th_short(d: date) -> str:
    return "{} {}".format(d.day, ai._TH_MONTHS[d.month - 1])


def date_line(mode: str, as_of: date) -> str:
    """'🌐 <series> | ปิดตลาด <US session date>' (weekly: '| <Mon>–<Fri date>'):
    also how a repeat is spotted."""
    if mode == "weekly":
        start = as_of - timedelta(days=as_of.weekday())
        span = ("{}–{} {} {}".format(start.day, as_of.day, ai._TH_MONTHS[as_of.month - 1], as_of.year + 543)
                if start.month == as_of.month else
                "{}–{} {}".format(_th_short(start), _th_short(as_of), as_of.year + 543))
        return "{} {} | {}".format(_ICON, config.MARKETS_WEEKLY_SERIES, span)
    return "{} {} | {} {}".format(_ICON, config.MARKETS_SERIES, _TH_DAILY, ai.th_date(as_of))


_MACRO_KEYS = set(next(keys for rkey, _, keys in REGIONS if rkey == "macro"))


def closed_note(r: Dict, as_of: date, mode: str) -> str:
    """'ปิด <date>' for a stock index whose last session isn't the US session's date
    (closed for a holiday, so its change is from that earlier session), else ""."""
    d = r.get("date")
    if mode != "daily" or r.get("key") in _MACRO_KEYS or not d or d == as_of.isoformat():
        return ""
    return "{} {}".format(_TH_SESSION, _th_short(date.fromisoformat(d)))


def region_note(rkey: str, rows: List[Dict], as_of: date, mode: str) -> str:
    """The header note when the whole region was closed (all its rows on one earlier
    date), else "" (then each closed row carries its own closed_note)."""
    notes = {closed_note(r, as_of, mode) for r in rows}
    return notes.pop() if rkey != "macro" and len(notes) == 1 else ""


def row_notes(rkey: str, rows: List[Dict], as_of: date, mode: str) -> Dict[str, str]:
    """{row key: closed_note} for the rows of a region that is only partly closed."""
    if region_note(rkey, rows, as_of, mode):
        return {}
    return {r["key"]: n for r in rows if (n := closed_note(r, as_of, mode))}


def pick_mode(as_of: date, today: Optional[date] = None) -> str:
    """weekly after the week's last US session (a Friday, or the Saturday to Monday
    runs when Friday was a holiday), else daily."""
    today = today or datetime.now(timezone(timedelta(hours=7))).date()  # Thai date
    return "weekly" if as_of.weekday() == 4 or today.weekday() in (5, 6, 0) else "daily"


# well-known publishers: their headlines are used when there are enough of them
_KNOWN = re.compile(r"reuters|bloomberg|cnbc|yahoo|marketwatch|associated press|\bap\b|financial times|"
                    r"wall street journal|wsj|barron|investing\.com|nikkei|bangkok post|the nation|"
                    r"kitco|coindesk|fox business|morningstar|business insider|forbes|guardian|bbc|"
                    r"\bcnn\b|south china morning post|economic times|straits times|fortune|axios|"
                    r"investopedia|the motley fool|seeking alpha|benzinga|thestreet", re.I)


def _headlines(mode: str, most: int = 24) -> List[Dict]:
    """Recent market headlines (Google News searches), newest first."""
    from . import news
    days = 1 if mode == "daily" else 7
    since = datetime.now(timezone.utc) - timedelta(days=days, hours=12)
    queries = ['("stock market" OR "Wall Street" OR "S&P 500") when:{}d',
               '("Asian stocks" OR "Asian markets" OR Nikkei OR "Hang Seng") when:{}d',
               '("European stocks" OR "Stoxx 600" OR "Thai stocks" OR "SET index") when:{}d',
               '("gold prices" OR "silver prices" OR "oil prices" OR "Treasury yields" OR bitcoin) when:{}d']
    out, seen = [], set()
    for q in queries:
        url = "https://news.google.com/rss/search?" + urlencode(
            {"q": q.format(days), "hl": "en-US", "gl": "US", "ceid": "US:en"})
        try:
            entries = news._parse_feed(url, retries=2).entries
        except Exception as exc:  # noqa: BLE001  (the post still goes up)
            print("[market_post] headlines failed: {}".format(exc))
            continue
        n = 0
        for e in entries:
            dt = news._entry_time(e)
            title = news._PUBLISHER_SUFFIX_RE.sub("", news._strip_html(e.get("title", ""))).strip()
            if not title or (dt and dt < since) or title.lower() in seen:
                continue
            seen.add(title.lower())
            out.append({"title": title, "time": dt, "publisher": (e.get("source") or {}).get("title") or ""})
            n += 1
            if n >= most // len(queries):
                break
    out.sort(key=lambda h: h["time"] or since, reverse=True)
    known = [h for h in out if _KNOWN.search(h["publisher"])]
    return known if len(known) >= 8 else out


def _allowed(rows: List[Dict], mode: str) -> set:
    out = set()
    for r in rows:
        v, _ = _change(r, mode)
        if isinstance(v, (int, float)) and r.get("change_unit") not in ("bp", "pt"):
            out |= {"{:.2f}".format(abs(v)), "{:.1f}".format(abs(v)), "{:.0f}".format(abs(v))}
    return out


def _numbers_ok(text: str, allowed: set) -> bool:
    """Every "x%" in the text is one of the data's % changes (no made-up numbers)."""
    return all(m in allowed for m in re.findall(r"\d+(?:\.\d+)?(?=\s*%)", text))


def _ask_ai(mode: str, groups, heads: List[Dict], as_of: date) -> Optional[Dict]:
    """The AI's pieces ({"hook", "subhook", "regions": {key: text}, ...}) or None."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[market_post] GEMINI_API_KEY not set; numbers only")
        return None
    parts, moods = [], {}
    for rkey, _, rows in groups:
        moods[rkey] = _mood(rows, mode)
        vals = [_change(r, mode)[0] or 0 for r in rows]
        parts.append("{}: {} rose, {} fell{}".format(
            rkey.upper(), sum(v > 0 for v in vals), sum(v < 0 for v in vals),
            " (mostly {})".format(moods[rkey]) if rkey != "macro" and moods[rkey] != "mixed" else ""))
        for r in rows:
            parts.append("- {} ({}): {} | session {}".format(r.get("name"), r.get("country"),
                                                            _signed(r, mode), r.get("date")))
    lines = ["- [{}{}] {}".format(h["time"].strftime("%b %d %H:%M UTC") if h["time"] else "no date",
                                  ", " + h["publisher"] if h["publisher"] else "", h["title"])
             for h in heads] or ["(no headlines found)"]
    if mode == "daily":
        period, period_short, change = ("in the session of {}".format(as_of.strftime("%A %d %B %Y")),
                                        "the session", "1-day changes (close vs the previous close)")
    else:
        period, period_short, change = ("in the week to {}".format(as_of.strftime("%A %d %B %Y")),
                                        "the week", "1-week changes")
    prompt = MARKET_PROMPT.format(period=period, period_short=period_short, change=change,
                                  lang=config.AI_SOCIAL_LANG, icons=", ".join(ai._ICONS),
                                  markets="\n".join(parts), headlines="\n".join(lines))
    allowed = _allowed([r for _, _, g in groups for r in g], mode)
    for attempt in (1, 2):
        out, model = ai._ask(key, prompt)
        raw = ai._social_in_lang(key, model, out.get("social", out)) if isinstance(out, dict) else None
        if not isinstance(raw, dict):
            print("[market_post] AI attempt {}: no answer".format(attempt))
            continue

        def line(s, what):
            s = ai._social_line(s)
            if s and not _numbers_ok(s, allowed):
                print("[market_post] {} dropped (a % not in the data): {}".format(what, s[:80]))
                return ""
            return s if s and ai._lang_ok(s) else ""
        hook = line(raw.get("hook"), "hook")
        if hook and _WHOLE_WORLD.search(hook) and any(
                m != moods.get("us") for k, m in moods.items() if k != "macro"):
            print("[market_post] hook dropped (says the whole world moved together): {}".format(hook[:80]))
            hook = ""
        if not hook:
            print("[market_post] AI attempt {}: no usable hook".format(attempt))
            continue
        regions = raw.get("regions") if isinstance(raw.get("regions"), dict) else {}
        why = {}
        for k, _, _ in groups if heads else []:
            text = line(regions.get(k), k)
            if text and k != "macro" and not _fits(text, moods[k]):
                print("[market_post] {} dropped (direction doesn't fit: mostly {}): {}".format(k, moods[k], text[:80]))
                text = ""
            why[k] = text
        return {"hook": hook,
                "hook_icon": ai._ICONS.get(str(raw.get("hook_icon") or "").strip().lower(), "\U0001f30d"),
                "subhook": line(raw.get("subhook"), "subhook"), "takeaway": line(raw.get("takeaway"), "takeaway"),
                "question": ai._social_line(raw.get("question")),
                "why": {k: v for k, v in why.items() if v},
                "hashtags": raw.get("hashtags") or [], "hashtags_en": raw.get("hashtags_en") or [],
                "model": model}
    return None


def _tags(items, most: int, tags: List[str]) -> None:
    n = 0
    for t in items or []:
        t = "#" + re.sub(r"[\s#]+", "", str(t))
        if n < most and len(t) > 1 and t.lower() not in [x.lower() for x in tags]:
            tags.append(t)
            n += 1


def build_post(markets: Dict, mode: str, with_news: bool = True) -> Dict:
    """{"facebook": text, "threads": [parts], "model": ..., "reasons": n}."""
    rows = {r["key"]: r for r in markets.get("markets") or [] if r.get("key")}
    as_of = date.fromisoformat(rows["us"]["date"])
    groups = []
    for rkey, title, keys in REGIONS:
        got = [rows[k] for k in keys if k in rows and _line(rows[k], mode)]
        # risers first (biggest gain at the top), then fallers (biggest loss at the bottom)
        got.sort(key=lambda r: -(_change(r, mode)[0] or 0))
        if got:
            groups.append((rkey, title, got))
    if not groups:
        raise RuntimeError("markets.json has no usable rows")

    heads = _headlines(mode) if with_news else []
    print("[market_post] {} headlines".format(len(heads)))
    got = _ask_ai(mode, groups, heads, as_of) or {}
    if got.get("hook"):
        hook, subhook = "{} {}".format(got["hook_icon"], got["hook"]), got.get("subhook") or ""
    else:
        hook = "\U0001f30d " + " · ".join("{} {} {}".format(_LABEL[k], _dot(_change(rows[k], mode)[0]), _change(rows[k], mode)[1])
                                          for k in ("us", "th", "gold") if k in rows and _line(rows[k], mode))
        subhook = _TH_SUBHOOK[mode]
    why = got.get("why") or {}
    takeaway, question = got.get("takeaway") or "", got.get("question") or ""

    blocks = []
    for rkey, title, g in groups:
        note = region_note(rkey, g, as_of, mode)
        if note:
            title += " · " + note
        notes = row_notes(rkey, g, as_of, mode)
        b =[title] + [_line(r, mode) + (" · " + notes[r["key"]] if r["key"] in notes else "") for r in g]
        if why.get(rkey):
            b.append("↳ " + why[rkey])
        blocks.append(b)

    publishers = []
    for h in heads if why else []:
        if h["publisher"] and h["publisher"] not in publishers:
            publishers.append(h["publisher"])
    sources = "{}: {}".format(ai._TH_SOURCES, _TH_PRICES + (
        " · {} {}".format(_TH_NEWS, ", ".join(publishers[:4])) if publishers else ""))
    tags = []
    _tags(str(config.MARKETS_TAGS).split(), 6, tags)  # the series tags first (#ข่าวการลงทุน leads)
    _tags(got.get("hashtags"), 1, tags)
    _tags(got.get("hashtags_en"), 1, tags)
    line = date_line(mode, as_of)

    # Facebook: blocks split by "." lines (Facebook drops plain empty lines)
    fb = [hook] + ([subhook] if subhook else []) + [ai._SEP, line]
    for b in blocks:
        fb += [ai._SEP] + b
    end = []
    if takeaway:
        end.append("\U0001f4a1 {}: {}".format(ai._TH_SUMMARY, takeaway))
    if question:
        end.append("\U0001f4ac " + question)
    for e in end:
        fb += [ai._SEP, e]
    fb += [ai._SEP, ai._TH_FOLLOW, "⚠️ " + _TH_DISCLAIMER, sources]
    if tags:
        fb += [ai._SEP, " ".join(tags)]

    # Threads: the main markets in the main post, each region in the replies
    topic = ai.topic_tag(config.MARKETS_THREADS_TOPIC)
    tail = ["", "\U0001f447 " + _TH_MORE] + ([topic] if topic else tags[:1])
    head = [hook] + ([subhook] if subhook else []) + ["", line, ""]
    quick = ["{} {} {}".format(_LABEL[k], _dot(_change(rows[k], mode)[0]), _change(rows[k], mode)[1])
             + (" · " + closed_note(rows[k], as_of, mode) if closed_note(rows[k], as_of, mode) else "")
             for k in _HEADLINE_KEYS if k in rows and _line(rows[k], mode)]
    while quick and ai._tlen("\n".join(head + quick + tail)) > ai._THREADS_MAX:
        quick.pop()
    main = "\n".join(head + quick + tail)
    if ai._tlen(main) > ai._THREADS_MAX:
        main = ai._cut("\n".join([hook, "", line] + tail), ai._THREADS_MAX)
    replies = [ai._cut("\n".join(b), ai._THREADS_MAX) for b in blocks]
    last = "\n".join(end + ["", ai._TH_OUTRO, "⚠️ " + _TH_DISCLAIMER, sources]).strip()
    replies.append(ai.tag_line(ai._cut(last, ai._THREADS_MAX), ([topic] if topic else []) + tags))
    # the same pieces for the TikTok video (jobs/tiktok_video.py), without the emoji
    parts = {"mode": mode, "as_of": as_of, "date_line": line, "rows": rows,
             "hook": got.get("hook") or "", "subhook": got.get("subhook") or _TH_SUBHOOK[mode],
             "takeaway": takeaway, "question": question, "tags": tags,
             "regions": [{"key": k, "title": t, "rows": g, "why": why.get(k) or ""}
                         for k, t, g in groups]}
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(replies),
            "model": got.get("model"), "reasons": len(why), "parts": parts}


def card(parts: Dict):
    """The post's card image (the hook and a tile per main market), or None."""
    mode, rows = parts["mode"], parts["rows"]
    tiles = []
    for k in _CARD_KEYS:
        r = rows.get(k)
        if not r or not _line(r, mode):
            continue
        v, text = _change(r, mode)
        note = ((_TH_THB_UP if v > 0 else _TH_THB_DOWN) if k == "usdthb" and v else
                closed_note(r, parts["as_of"], mode))
        tiles.append({"name": _LABEL[k], "level": _close(r["close"]) + ("%" if k == "us10y" else ""),
                      "note": note, "value": v, "change": text})
    series = config.MARKETS_WEEKLY_SERIES if mode == "weekly" else config.MARKETS_SERIES
    return post_card.market_card(series, parts["date_line"].split("|", 1)[-1].strip(),
                                 parts["hook"] or parts["subhook"], tiles, _TH_PRICES)


def _check(markets: Dict) -> Optional[str]:
    """Why markets.json can't be posted, or None."""
    us = next((r for r in markets.get("markets") or [] if r.get("key") == "us"), None)
    if not us or not us.get("date"):
        return "data/markets.json has no S&P 500 row"
    as_of = date.fromisoformat(us["date"])
    try:
        made = datetime.strptime(str(markets.get("generated_at")), "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
    except ValueError:
        return "data/markets.json has no generated_at"
    # 21:00 UTC: after the US close (16:00 New York) in summer and winter time
    if made < datetime(as_of.year, as_of.month, as_of.day, 21, tzinfo=timezone.utc):
        return "data/markets.json was saved during the {} US session (at {}), not after the close".format(
            as_of, markets["generated_at"])
    if datetime.now(timezone.utc).date() - as_of > timedelta(days=5):
        return "data/markets.json is from {}; has the daily run failed?".format(as_of)
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true", help="post even if this post is already up")
    ap.add_argument("--mode", choices=["auto", "daily", "weekly"], default="auto",
                    help="daily / weekly post (auto: weekly after the week's last session)")
    ap.add_argument("--save-parts", metavar="FILE",
                    help="also save the post's pieces (JSON) for the video (jobs/video_post.py)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        markets = json.loads(config.MARKETS_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("[market_post] can't read the data: {}".format(exc))
        return 1
    problem = _check(markets)
    if problem:
        print("[market_post] {}; nothing posted".format(problem))
        return 1
    as_of = date.fromisoformat(next(r for r in markets["markets"] if r.get("key") == "us")["date"])
    mode = pick_mode(as_of) if args.mode == "auto" else args.mode
    line = date_line(mode, as_of)
    print("[market_post] {} post, US session {} (saved {})".format(mode, as_of, markets.get("generated_at")))

    todo, failed = [], False
    if not args.dry_run:
        todo, failed = fb_post.platforms(args.force, line)
        if not todo:
            print("[market_post] nothing to post")
            return 1 if failed else 0

    try:
        post = build_post(markets, mode)
    except (RuntimeError, ValueError, KeyError) as exc:
        print("[market_post] can't write the post: {}".format(exc))
        return 1
    print("[market_post] {} region reasons from the news ({})".format(
        post["reasons"], post["model"] or "no AI: numbers only"))
    if args.save_parts:
        try:
            with open(args.save_parts, "w", encoding="utf-8") as f:
                json.dump(post["parts"], f, ensure_ascii=False, default=str)  # dates as YYYY-MM-DD
        except OSError as exc:
            print("[market_post] can't save the pieces for the video: {}".format(exc))
    image = card(post["parts"])
    print("[market_post] image: {}".format(image or "none (text only)"))
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    return 1 if fb_post.publish(todo, post["facebook"], post["threads"], post["model"],
                                image=image) or failed else 0


if __name__ == "__main__":
    sys.exit(main())
