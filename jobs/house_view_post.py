"""Sum up a big firm's new market outlook in Thai and post it to the Facebook Page and to Threads.

Run by .github/workflows/house_view_post.yml (an Upstash QStash schedule, Tuesday and Friday) or on demand.
    python -m jobs.house_view_post --dry-run                       # the next new outlook
    python -m jobs.house_view_post --firm goldman --dry-run        # ... of one firm
    python -m jobs.house_view_post --url https://... --dry-run     # this document (any date)
    python -m jobs.house_view_post --list                          # the documents found and what was posted

Where from: jobs/house_views.json, the public outlook pages of big firms (J.P. Morgan, BlackRock, Goldman
Sachs, Morgan Stanley, Amundi, PIMCO, Vanguard, Schwab): their year-ahead, mid-year and quarterly outlooks.
A document is new when it isn't posted yet and isn't older than the outlook year (the year itself, from
November the next one: a "2026" outlook is old in December 2026). How far ahead it looks comes from its
address and title ("year-ahead", "annual", "2027 outlook" -> year; "mid-year", "second half" -> half;
"quarter", "Cyclical Outlook" -> quarter; "weekly", "monthly" -> too short, never posted), else from the AI,
which reads it. Each firm is posted at most "most" times (default 1) per period: a year ("2027"), its second
half ("2027-H2") or a quarter ("2027-Q1", by when it came out), so a firm's year-ahead and mid-year outlooks
and each quarterly one get their own turn; the post shows the period ("📅 มุมมองปี 2027"). A firm's
quarterly outlook waits while its year or mid-year outlook was posted less than 45 days ago (they would
say much the same). With nothing new, nothing is posted: most posts come in the outlook seasons
(mid-November to December, June to July) and with PIMCO's quarterly outlook.

Order (one post a run): firms posted in the last 10 days go last; then the documents found most recently
first, by week (the date each one was first found is remembered); then the firm's place in
jobs/house_views.json (its priority); then the document's place on the firm's page.

How: the code reads the whole document (web page or PDF) and Gemini sums it up: the main view, 4 to 6
calls (stocks, bonds, rates, regions...), the risks the firm names, what it means for a Thai investor.
Every call and risk comes with the document's own sentence, which the code finds there word for word
(jobs/quote_source.exact); a call whose sentence isn't there is dropped, and a Thai line with a number
not in its sentence is dropped, so every number posted is the firm's own. The post says it is a summary
of the firm's view (not the page's) and links the document.

Memory (Upstash Redis): house_view:posted, each document posted or found unusable (not an outlook, too
old), with its S&P 500 target when it gives one; house_view:summaries, the checked summary of each outlook
posted (the last 40), for the roundup video (jobs/house_view_roundup.py);
house_view:seen, when each document on the firms' pages was first found (a fixed page: each version, by
its title). Without Redis nothing is posted (it would post the same outlook again); a dry run works.

The video (Reel, Story, TikTok): --save-parts FILE saves the post's checked pieces, and
jobs/house_view_video.py tells them as a short voiced video (the workflow's next step).

The series line "🔭 <HOUSE_SERIES>" (no date) is the post's first line; a post with it made on the same
Thai day is a repeat (--force posts a second one that day).
"""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlsplit

import requests

from . import ai_news as ai, config, fb_post, fetch_data, post_card, redis_store
from . import hashtags as ht
from . import outlook_post as op
from . import proof_post as pp
from . import quote_source as qs

WHO = "house_view_post"
POSTED_KEY = "house_view:posted"
SEEN_KEY = "house_view:seen"  # when each document was first found: {firm: {document: "YYYY-MM-DD"}}
SUMMARIES_KEY = "house_view:summaries"  # the checked summaries of the outlooks posted (the roundup video's source)
_KEEP_SUMMARIES = 40
_KEEP = 300               # documents remembered
_READS = 10               # documents read at most in one run
_REST_DAYS = 10           # a firm posted this recently goes after the others
_QUARTER_GAP = 45         # a firm's quarterly outlook waits this long after its year or mid-year post
# a document dated (in its own text) longer ago than this is skipped, by how far ahead it looks
_STALE_DAYS = {"year": 150, "half": 120, "quarter": 75}
# how far ahead a document looks, from its address and title (else the AI's "horizon"); first match wins
_GUESS = [("shorter", re.compile(r"weekly|week[- ]ahead|monthly|month[- ]ahead|daily", re.I)),
          ("quarter", re.compile(r"\bQ[1-4]\b|quarter|cyclical", re.I)),
          ("half", re.compile(r"mid-?year|second[- ]half|\bH2\b|half-year", re.I)),
          ("year", re.compile(r"year-ahead|year ahead|annual|outlook[- ]20\d\d|20\d\d[- ](?:global[- ])?"
                              r"(?:investment[- ]|economic[- ]|market[- ])?outlook", re.I))]
_TH_HORIZON = {"year": "มุมมองปี {}", "half": "มุมมองครึ่งหลังปี {}", "quarter": "มุมมองรายไตรมาส"}  # year / H2 / quarter
_MIN_CALLS, _MAX_CALLS = 3, 7
_MAX_FIGURES, _MAX_POSITION, _MAX_RISKS = 6, 3, 3
_ICON = "\U0001f52d"      # telescope: the series line
# index and ratio names whose digits aren't numbers of the outlook ("S&P 500", "60/40")
_NAMED = re.compile(r"S&P\s*500|Nasdaq[- ]?100|Russell\s*[12]000|Stoxx\s*600|FTSE\s*100|Nikkei\s*225|"
                    r"\bG-?(?:7|10|20)\b|\b60/40\b|\b10-year\b|\b2-year\b|\b30-year\b|[QH][1-4]\b", re.I)

_TH_VIEW = "\U0001f9ed ภาพรวมและแนวคิดหลัก"                      # "the big picture and the core thesis"
_TH_SHIFT = "\U0001f504 อะไรเปลี่ยนไป"                           # "what has changed"
_TH_FIGURES = "\U0001f4ca ตัวเลขคาดการณ์สำคัญ"                   # "key forecasts"
_TH_CALLS = "\U0001f3af มุมมองรายประเด็น"                        # "views by topic"
_TH_POSITION = "\U0001f9e9 การจัดพอร์ตตามมุมมองของ {}"          # "positioning in the firm's view"
_TH_RISKS = "\U0001f6a7 ปัจจัยเสี่ยงที่ต้องติดตาม"                 # "risks to watch"
_TH_FOR_US = "\U0001f4a1 นัยต่อนักลงทุนไทย"                      # "what it means for Thai investors"
_TH_NOTE = "สรุปและแปลจากรายงานของ {} เป็นมุมมองของสถาบันนั้น ไม่ใช่ความเห็นของเพจ"  # "summed up from X's report: its view, not the page's"
_TH_FOLLOW = "ติดตามเพจไว้ เราสรุปมุมมองตลาดจากสถาบันการเงินชั้นนำของโลกเป็นภาษาไทยให้อ่าน"
_TH_MORE = "ตัวเลขคาดการณ์ มุมมองรายประเด็น ปัจจัยเสี่ยง และนัยต่อนักลงทุนไทย อยู่ในเธรดด้านล่าง"  # "the rest: in the thread"
_TH_REPORT = "รายงาน"                                           # "report"

SUMMARY_PROMPT = """Below is the full text of a document published by {name} ({about}){title}.
First decide whether it is the firm's own outlook for markets or the economy for a period ahead: a
year-ahead, mid-year or quarterly outlook, or one chapter of one. A podcast page, a product page, a list
of links, a piece about one company or a look back only is not. If it isn't, return {{"outlook": false}}.
Otherwise sum it up in Thai for serious investors, in the tone of a professional research note by the
strategy team of a Thai securities firm: precise, measured and well reasoned, rich in the document's own
facts and figures, with cause and effect made clear. Return JSON only:
{{"outlook": true,
  "title": "the document's title, as written in it",
  "period": "the period the outlook covers, in English as the document says it (e.g. 2027, second half of 2027, Q1 2027)",
  "horizon": "how far ahead it looks: year (a year-ahead or annual outlook), half (a mid-year outlook, or one for
              the second half), quarter (a quarterly outlook, or one for the next 3 to 6 months), shorter (a week or a month)",
  "published": "the publication date written in the document as YYYY-MM-DD, or an empty string when none is written",
  "headline": "a Thai headline of at most 100 characters: the firm's main message, with its key number when there is one",
  "quote": "the ONE sentence of the text that best sums up the firm's view, copied EXACTLY",
  "quote_th": "a faithful Thai translation of that sentence",
  "view": "4-5 Thai sentences: the firm's central thesis for the period, the main forces it sees behind it (growth,
           inflation, policy, earnings, technology, energy...) and how they fit together into its base case",
  "shift": "1-2 Thai sentences on what is new: how the view differs from the firm's previous outlook or from the
            market consensus, ONLY when the text says so; else an empty string",
  "figures": [{{"label": "what the forecast is, in Thai, with its period (e.g. GDP โลกปี 2027,
                          เป้าหมาย S&P 500 สิ้นปี 2027, เงินเฟ้อพื้นฐาน PCE สหรัฐฯ ปลายปี 2027)",
               "value": "the figure with its unit written in Thai (e.g. 2.8%, 8,700 จุด, 78 ดอลลาร์ต่อบาร์เรล,
                          1.8 ล้านล้านดอลลาร์); its number exactly as the text writes it",
               "evidence": "the sentence of the text that gives it, copied EXACTLY"}}],
  "calls": [{{"topic": "what it is about, in Thai, 1-3 words (e.g. หุ้นสหรัฐฯ, ดอกเบี้ย, เศรษฐกิจโลก, ตลาดเกิดใหม่, ทองคำ)",
             "th": "2-3 Thai sentences: what the firm expects or favors, the reasons and drivers it gives, and what
                    would follow from it, with the firm's numbers when it gives them",
             "short": "the call in at most 55 characters of Thai, with its key number when there is one",
             "evidence": "1 to 3 consecutive sentences of the text that state this call, copied EXACTLY"}}],
  "positioning": [{{"th": "1-2 Thai sentences: an allocation view of the firm (what it overweights, underweights or
                           prefers: asset classes, regions, sectors, styles) and the reason it gives",
                   "evidence": "1 or 2 consecutive sentences of the text that state it, copied EXACTLY"}}],
  "risks": [{{"th": "1-2 Thai sentences: a risk the firm itself names, and how it would hurt the outlook",
             "evidence": "1 or 2 consecutive sentences of the text that name it, copied EXACTLY"}}],
  "for_us": "3-4 Thai sentences: what an investor in Thailand can take from it: which global forces to watch and how
             they reach Thai investors (the baht, foreign fund flows, exports, energy prices, foreign funds sold in
             Thailand), and how to use a firm's outlook (one base case among many, which can change); no buy or sell
             advice, no named stocks or funds, no market timing",
  "sp500": "the firm's target level for the S&P 500 index exactly as written in the text (e.g. 8,700), or an
            empty string when the text gives none",
  "question": "one thoughtful Thai question for discussion about the view, answerable in a few words",
  "hashtags": ["2 or 3 hashtags in Thai that people search or follow for this post's subject: the name of the person, central bank, asset, index, market or event in it (e.g. #ธนาคารกลางสหรัฐ #อัตราดอกเบี้ย #ทองคำ #วอร์เรนบัฟเฟตต์ #หุ้นอเมริกา), never a made-up phrase; no spaces"],
  "hashtags_en": ["1 or 2 English hashtags of the same subject, the names people search (e.g. #Fed #Gold #WarrenBuffett #SP500); no spaces"]}}
Figures: {figures} of the document's key forecasts stated as numbers (growth, inflation, rates, index targets,
earnings, commodities), most important first; none the text doesn't give. Calls: {least} to {most}, each about
something different (stocks, bonds, rates, inflation, growth, regions, sectors, currencies, commodities),
most important first; only the firm's own views, not those of others it quotes. Positioning: 0 to {position},
only when the firm gives allocation views. Risks: 2 to {risks}. Wording: write "downside risks" as
"ความเสี่ยงด้านลบ" (or "ความเสี่ยงที่จะแย่กว่าคาด") and "upside risks" as "ความเสี่ยงด้านบวก", never "ความเสี่ยงด้านต่ำ".
Copy "quote" and every "evidence" character for character from the text: they are checked against it, and
a changed, added or missing word drops the item. Numbers: in the Thai texts use only numbers that are in
the evidence sentences, copied exactly (same rounding, same sign); years as the text writes them (e.g. 2027),
never Buddhist-era years. Forecasts and targets are the firm's: write them as its view, never as facts or as
advice of the post. Name the firm ({short}) in "headline" and "view"; the other items are shown under the
firm's name, so start each with its subject or with "คาดว่า" / "มองว่า", not with the firm's name.
Thai style: formal written Thai of a professional research note: complete, well-linked sentences; standard
Thai financial terms (ปัจจัยหนุน, แรงกดดัน, อัตราผลตอบแทนพันธบัตร, กรณีฐาน, น้ำหนักการลงทุนมากกว่าตลาด
(Overweight)); cause and effect stated. No slang, no filler ("นั่นเอง", "ก็คือ"), no hype, no exclamation
marks, no emoji; don't address the reader ("ท่าน", "คุณ") except in "question". Write the firm as {short}; keep
index names, central banks and terms in English where Thai investors use them (S&P 500, Fed, AI, PCE). No
numbers written as words ("สองเท่า", "ครึ่งหนึ่ง"). Check the spelling and the choice of every Thai word
before answering: only real, standard Thai words, no made-up compounds.

TEXT:
{text}
"""


# --- the firms and their documents -------------------------------------------------
def firms() -> List[Dict]:
    """The firms of jobs/house_views.json that have every field they need."""
    raw = json.loads(config.HOUSE_VIEWS_JSON.read_text(encoding="utf-8"))
    out = []
    for f in raw.get("firms") or []:
        missing = [k for k in ("id", "name", "short", "about") if not str(f.get(k) or "").strip()]
        if not missing and not (f.get("index") and f.get("link")) and not f.get("pages"):
            missing = ["index and link, or pages"]
        if missing:
            print("[{}] firm {!r} skipped: missing {}".format(WHO, f.get("id"), ", ".join(missing)))
            continue
        out.append(f)
    return out


def outlook_year(day: date) -> int:
    """The year the current outlooks are about: from November, the next one."""
    return day.year + 1 if day.month >= 11 else day.year


def _hub(f: Dict, index: str) -> str:
    """The newest year's page that `index` links to (f["hub"]), or `index` when there is none."""
    r = fetch_data._get(index, headers=qs._UA, timeout=40)
    r.raise_for_status()
    hub, best = re.compile(f["hub"], re.I), (-1, index)
    for m in qs._A.finditer(r.text):
        href = html.unescape(m.group(1) or m.group(2) or "").strip()
        if hub.search(href):
            y = qs._YEAR.search(href)
            best = max(best, (int(y.group(1)) if y else 0, urljoin(index, href)))
    return best[1]


def documents(f: Dict) -> List[Dict]:
    """The firm's outlook documents: [{"url", "year" (or None), "title"}], its fixed pages first."""
    out = [{"url": u, "year": None, "title": ""} for u in f.get("pages") or []]
    seen = {qs._doc_key(d["url"]) for d in out}
    indexes = f.get("index") or []
    label = re.compile(f["label"], re.I) if f.get("label") else None
    for index in [indexes] if isinstance(indexes, str) else indexes:
        if f.get("hub"):
            index = _hub(f, index)
        for d in qs.documents(dict(f, index=index)):
            if (label and not label.search(d.get("title") or "")) or qs._doc_key(d["url"]) in seen:
                continue
            seen.add(qs._doc_key(d["url"]))
            out.append(d)
    return [d for d in out if qs.readable(d["url"])]


def stamp(text: str) -> str:
    """What tells one version of a document from another: its title (a web page's text starts with it:
    "2027 Global Investment Outlook | BlackRock"), else its first words (a PDF)."""
    head = text[:300]
    head = head.split(" | ")[0] if " | " in head else head[:90]
    return re.sub(r"\s+", " ", head).strip()[:120]


def doc_id(url: str, st: str) -> str:
    """A document's key in the memory: its address and title (a fixed page gets a new title with each outlook)."""
    return "{}#{}".format(qs._doc_key(url), qs.key(st)[:8])


def _year_of(text: str) -> Optional[int]:
    m = qs._YEAR.search(text or "")
    return int(m.group(1)) if m else None


# --- memory ----------------------------------------------------------------------
def posted() -> Optional[List[Dict]]:
    """The documents posted or found unusable before (oldest first), or None without the memory."""
    if not redis_store.is_configured():
        print("[{}] Upstash Redis not set: no memory of the outlooks posted".format(WHO))
        return None
    try:
        got = redis_store.get_json(POSTED_KEY)
    except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
        print("[{}] Redis: {}; no memory of the outlooks posted".format(WHO, exc))
        return None
    return got if isinstance(got, list) else []


def remember(entry: Dict) -> None:
    """Add a document to the memory (logged when it can't be saved)."""
    if not redis_store.is_configured():
        return
    try:
        got = redis_store.get_json(POSTED_KEY)
        got = got if isinstance(got, list) else []
        got.append(entry)
        redis_store.set_json(POSTED_KEY, got[-_KEEP:])
        print("[{}] remembered: {} {} {}".format(WHO, entry["firm"], entry["url"][:80],
                                                 "(skipped: {})".format(entry["skipped"]) if entry.get("skipped")
                                                 else "(posted)"))
    except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
        print("[{}] Redis: {}; this document isn't remembered".format(WHO, exc))


def summary_of(f: Dict, d: Dict, per: Dict, got: Dict, day: date) -> Dict:
    """The checked summary of a posted outlook, as the monthly roundup (jobs/house_view_roundup.py) reads it:
    every line here passed the post's checks (each number is the firm's own)."""
    return {"key": qs._doc_key(d["url"]), "firm": f["id"], "name": f["name"], "short": f["short"],
            "url": d["url"], "title": _title(d, got), "label": per["label"], "period_key": per["key"],
            "day": day.isoformat(), "headline": got.get("headline") or "", "view": got.get("view") or "",
            "shift": got.get("shift") or "", "figures": [x["line"] for x in got.get("figures") or []],
            "calls": [{k: c.get(k) or "" for k in ("topic", "short", "th")} for c in got.get("calls") or []],
            "position": [x["th"] for x in got.get("position") or []],
            "risks": [x["th"] for x in got.get("risks") or []], "for_us": got.get("for_us") or "",
            "sp500": (got.get("sp500") or {}).get("target") or ""}


def summaries() -> List[Dict]:
    """The summaries kept (oldest first); [] without the memory."""
    if not redis_store.is_configured():
        return []
    try:
        got = redis_store.get_json(SUMMARIES_KEY)
    except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
        print("[{}] Redis: {}; no summaries".format(WHO, exc))
        return []
    return got if isinstance(got, list) else []


def keep_summary(s: Dict) -> None:
    """Keep a posted outlook's summary (the same document again replaces it); logged when it can't be saved."""
    if not redis_store.is_configured():
        return
    try:
        got = [x for x in summaries() if x.get("key") != s["key"]] + [s]
        redis_store.set_json(SUMMARIES_KEY, got[-_KEEP_SUMMARIES:])
    except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
        print("[{}] Redis: {}; the summary isn't kept for the roundup".format(WHO, exc))


def guess_horizon(*texts) -> str:
    """"year", "half", "quarter" or "shorter" from a document's address and titles; "" when they don't say."""
    s = " ".join(t or "" for t in texts)
    return next((h for h, rx in _GUESS if rx.search(s)), "")


def period_of(horizon: str, year: int, when: date) -> Dict:
    """The period an outlook is about: {"horizon", "year", "key" (one turn of the firm: "2027", "2027-H2",
    "2027-Q1" by the quarter it came out in), "label" (the post's Thai line)}."""
    key = {"half": "{}-H2".format(year), "quarter": "{}-Q{}".format(when.year, (when.month - 1) // 3 + 1)}
    return {"horizon": horizon, "year": year, "key": key.get(horizon, str(year)),
            "label": _TH_HORIZON.get(horizon, _TH_HORIZON["year"]).format(year)}


def _entry(f: Dict, d: Dict, st: str, per: Optional[Dict], day: date, skipped: str = "",
           got: Optional[Dict] = None) -> Dict:
    got, per = got or {}, per or {}
    return {"key": doc_id(d["url"], st), "firm": f["id"], "url": d["url"], "title": got.get("title") or st[:100],
            "year": per.get("year"), "horizon": per.get("horizon") or "", "period_key": per.get("key") or "",
            "period": got.get("period") or "", "day": day.isoformat(), "skipped": skipped,
            "sp500": got.get("sp500") or None, "figures": [x["line"] for x in got.get("figures") or []]}


def _used(done: List[Dict], firm: str, key: str) -> int:
    """How many of the firm's documents of that period ("2027", "2027-H2", "2027-Q1") were posted."""
    return sum(1 for e in done if e.get("firm") == firm and not e.get("skipped") and e.get("period_key") == key)


# --- the AI's summary, checked ----------------------------------------------------------
def _numbers(text: str) -> set:
    return set(pp._NUM.findall(_NAMED.sub(" ", text or "")))


def _line(s, allowed: set, what: str) -> str:
    """A Thai line of the AI, or "" when it is unusable (stray English, no Thai, a number not allowed)."""
    s = qs.mend_thai(ai._social_line(s), what)
    if not s or not ai._lang_ok(s):
        return ""
    if not pp._numbers_ok(_NAMED.sub(" ", s), allowed):
        print("[{}] {} dropped (a number not in its source sentence): {}".format(WHO, what, s[:90]))
        return ""
    return s


def _sp500(target: str, text: str) -> Optional[Dict]:
    """The S&P 500 target as the text writes it, when it is there near "S&P 500"; else None."""
    target = re.sub(r"\s+", "", str(target or ""))
    if not re.fullmatch(r"\d{1,2},?\d{3}", target):
        return None
    for m in re.finditer(r"(?<![\d,]){}(?![\d,])".format(re.escape(target)), text):
        around = text[max(0, m.start() - 250):m.end() + 250]
        if re.search(r"S&P\s*500", around):
            return {"target": target, "evidence": re.sub(r"\s+", " ", around).strip()}
    print("[{}] S&P 500 target {} not found next to \"S&P 500\" in the text; not kept".format(WHO, target))
    return None


def _unnamed(s: str, short: str) -> str:
    """A call without the firm's name in front (it is shown under the name already)."""
    return re.sub(r"^{}\s*".format(re.escape(short)), "", s).strip() if s else s


def _backed(items, text: str, base: set, short: str, what: str) -> List[Dict]:
    """The items ({"th", "evidence"}) whose sentence is in the document word for word and whose Thai has no
    number outside it: [{"th", "en"}]."""
    out = []
    for i, r in enumerate(items or [], 1):
        if not isinstance(r, dict):
            continue
        ev = qs.exact(text, re.sub(r"\s+", " ", str(r.get("evidence") or "")).strip())
        if not ev:
            print("[{}] {} {} dropped (its sentence isn't in the document)".format(WHO, what, i))
            continue
        th = _unnamed(_line(r.get("th"), _numbers(ev) | base, "{} {}".format(what, i)), short)
        if th:
            out.append({"th": th, "en": ev})
    return out


def _checked(raw: Dict, text: str, base: set, short: str) -> Tuple[Optional[Dict], str]:
    """(the summary with every call checked, why it can't be used)."""
    calls = []
    for i, c in enumerate(raw.get("calls") or [], 1):
        if not isinstance(c, dict):
            continue
        ev = qs.exact(text, re.sub(r"\s+", " ", str(c.get("evidence") or "")).strip())
        if not ev:
            print("[{}] call {} dropped (its sentence isn't in the document): {}".format(
                WHO, i, str(c.get("evidence") or "")[:90]))
            continue
        allowed = _numbers(ev) | base
        got = {"topic": _line(c.get("topic"), allowed, "call {} topic".format(i)),
               "th": _unnamed(_line(c.get("th"), allowed, "call {}".format(i)), short),
               "short": _line(c.get("short"), allowed, "call {} short".format(i)), "en": ev}
        if got["topic"] and got["th"]:
            calls.append(got)
    risks = _backed(raw.get("risks"), text, base, short, "risk")
    position = _backed(raw.get("positioning"), text, base, short, "positioning")
    figures = []
    for i, x in enumerate(raw.get("figures") or [], 1):
        if not isinstance(x, dict) or not str(x.get("label") or "").strip() or not str(x.get("value") or "").strip():
            continue
        ev = qs.exact(text, re.sub(r"\s+", " ", str(x.get("evidence") or "")).strip())
        row = _line("{}: {}".format(x["label"], x["value"]), _numbers(ev) | base, "figure {}".format(i)) if ev else ""
        if row:
            figures.append({"line": row, "en": ev})
    if len(calls) < _MIN_CALLS:
        return None, "only {} calls found in the document".format(len(calls))
    allowed = set().union(base, *(_numbers(c["en"]) for c in calls + figures + position + risks))
    quote = qs.exact(text, re.sub(r"\s+", " ", str(raw.get("quote") or "")).strip())
    if quote and qs.quoted(text, quote):  # someone's quoted words ("..., says ..."): not shown
        quote = None
    quote_th = _line(raw.get("quote_th"), _numbers(quote) | base, "quote") if quote else ""
    horizon = str(raw.get("horizon") or "").strip().lower()
    got = {"title": ai._clean_line(raw.get("title")), "period": ai._clean_line(raw.get("period")),
           "horizon": horizon if horizon in ("year", "half", "quarter", "shorter") else "",
           "published": str(raw.get("published") or "").strip(),
           "headline": _line(raw.get("headline"), allowed, "headline"),
           "quote": quote if quote and quote_th and len(quote) <= 400 else "", "quote_th": quote_th,
           "view": _line(raw.get("view"), allowed, "view"), "shift": _line(raw.get("shift"), allowed, "shift"),
           "figures": figures[:_MAX_FIGURES], "calls": calls[:_MAX_CALLS], "position": position[:_MAX_POSITION],
           "risks": risks[:_MAX_RISKS],
           "for_us": _line(raw.get("for_us"), allowed, "for Thai investors"),
           "question": _line(raw.get("question"), allowed, "question"),
           "sp500": _sp500(raw.get("sp500"), text),
           "hashtags": raw.get("hashtags") or [], "hashtags_en": raw.get("hashtags_en") or []}
    if not (got["headline"] and got["view"]):
        return None, "no usable headline or view"
    return got, ""


def summarize(f: Dict, d: Dict, text: str, base: set) -> Tuple[Optional[Dict], str]:
    """(the checked summary, "") or (None, why): "not an outlook" / why it is unusable / "" when the AI
    gave no answer at all (worth another try another day)."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[{}] GEMINI_API_KEY not set".format(WHO))
        return None, ""
    title = ', titled "{}"'.format(d["title"]) if d.get("title") else ""
    prompt = SUMMARY_PROMPT.format(name=f["name"], about=f["about"], title=title, short=f["short"],
                                   least=_MIN_CALLS + 2, most=_MAX_CALLS, figures="3 to {}".format(_MAX_FIGURES),
                                   position=_MAX_POSITION, risks=_MAX_RISKS, text=text)
    why = ""
    for attempt in (1, 2):
        out, model = ai._ask(key, prompt)
        if not isinstance(out, dict):
            print("[{}] AI attempt {}: no answer".format(WHO, attempt))
            continue
        if out.get("outlook") is False:
            return None, "not an outlook ({})".format(model)
        got, why = _checked(out, text, base, f["short"])
        if got:
            got["model"] = model
            return got, ""
        print("[{}] AI attempt {} ({}): {}".format(WHO, attempt, model, why))
    return None, why


# --- which document ----------------------------------------------------------------
_TEXT: Dict[str, object] = {}  # the documents read in this run: address -> text (or the error)


def read(url: str) -> str:
    """The document's text, read once a run (raises like quote_source.doc_text)."""
    if url not in _TEXT:
        try:
            _TEXT[url] = qs.doc_text(url)
        except (requests.RequestException, RuntimeError, ValueError) as exc:
            _TEXT[url] = exc
    got = _TEXT[url]
    if isinstance(got, Exception):
        raise got
    return got


def seen() -> Dict[str, Dict[str, str]]:
    """When each document was first found, by firm: {id: {document: "YYYY-MM-DD"}} ({} without Redis)."""
    if not redis_store.is_configured():
        return {}
    try:
        got = redis_store.get_json(SEEN_KEY)
    except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
        print("[{}] Redis: {}; documents found are all taken as new today".format(WHO, exc))
        return {}
    return got if isinstance(got, dict) else {}


def _waits(f: Dict, done: List[Dict], day: date) -> str:
    """Why the firm's quarterly outlook waits ("" when it doesn't): its year or mid-year outlook was posted
    less than _QUARTER_GAP days ago."""
    for e in reversed(done):
        if e.get("firm") != f["id"] or e.get("skipped") or e.get("horizon") not in ("year", "half"):
            continue
        try:
            age = (day - date.fromisoformat(e.get("day") or "")).days
        except ValueError:
            continue
        if 0 <= age < _QUARTER_GAP:
            return "its {} outlook was posted {} days ago (a quarterly one waits {} days)".format(
                "mid-year" if e["horizon"] == "half" else "year", age, _QUARTER_GAP)
    return ""


def _taken(f: Dict, d: Dict, done: List[Dict], day: date, want: int) -> bool:
    """Before reading: the address or title says it is a short-term view, a quarterly outlook that waits,
    or of a period the firm has had its posts for already."""
    h = guess_horizon(d["url"], d.get("title"))
    if h == "shorter" or (h == "quarter" and _waits(f, done, day)):
        return True
    return bool(h) and _used(done, f["id"], period_of(h, d["year"] or want, day)["key"]) >= int(f.get("most") or 1)


def _version(f: Dict, d: Dict) -> Optional[Dict]:
    """A fixed page (no year in its address: its content is replaced with each outlook), read to tell its
    version: the document with "version" (its key) and, for a web page, its title added. None when unreadable."""
    try:
        text = read(d["url"])
    except (requests.RequestException, RuntimeError, ValueError) as exc:
        print("[{}] {}: can't be read ({})".format(WHO, d["url"], exc))
        return None
    st = stamp(text)
    title = " ".join([d.get("title") or "", st]).strip() if " | " in text[:300] else d.get("title") or ""
    return dict(d, version=doc_id(d["url"], st), stamp_year=_year_of(st), title=title)


def candidates(fs: List[Dict], done: List[Dict], day: date, save: bool = False) -> List[Tuple[Dict, Dict]]:
    """(firm, document) pairs that may be new, in the order to try: firms posted in the last _REST_DAYS days
    last; then the documents first found most recently (by week); then the firm's place in house_views.json
    (its priority); then the document's place on the firm's page. Records when each was first found (`save`)."""
    want = outlook_year(day)
    known = {qs._doc_key(e.get("url") or "") for e in done}
    keys = {e.get("key") for e in done}
    last = {}
    for e in done:
        if not e.get("skipped"):
            last[e.get("firm")] = max(last.get(e.get("firm"), ""), e.get("day") or "")
    found, rows = seen(), []
    for rank, f in enumerate(fs):
        try:
            docs = documents(f)
        except (requests.RequestException, re.error) as exc:
            print("[{}] {}: index can't be read ({})".format(WHO, f["id"], exc))
            continue
        mine = found.get(f["id"]) if isinstance(found.get(f["id"]), dict) else {}
        dates, fresh = {}, []
        for pos, d in enumerate(docs):
            if d["year"] and d["year"] < want:
                continue
            if not d["year"]:
                d = _version(f, d)
                if not d:
                    continue
            k = d.get("version") or qs._doc_key(d["url"])
            dates[k] = mine.get(k) or day.isoformat()
            if (d.get("version") in keys if d.get("version") else qs._doc_key(d["url"]) in known):
                continue  # posted or found unusable before
            if (d.get("stamp_year") or want) < want or _taken(f, d, done, day, want):
                continue
            fresh.append((rank, pos, f, d, dates[k]))
        found[f["id"]] = dates  # only what is on the page now
        print("[{}] {}: {} documents, {} may be new".format(WHO, f["id"], len(docs), len(fresh)))
        rows += fresh
    if save and redis_store.is_configured():
        try:
            redis_store.set_json(SEEN_KEY, found)
        except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
            print("[{}] Redis: {}; the dates documents were found aren't saved".format(WHO, exc))

    def order(row):
        rank, pos, f, _, first = row
        rest = bool(last.get(f["id"])) and (day - date.fromisoformat(last[f["id"]])).days < _REST_DAYS
        return rest, (day - date.fromisoformat(first)).days // 7, rank, pos
    rows.sort(key=order)
    for rank, pos, f, d, first in rows[:_READS]:
        print("[{}]   to try: {:<15} found {}  {}".format(WHO, f["id"], first, d["url"][:80]))
    return [(f, d) for _, _, f, d, _ in rows]


def _published(got: Dict) -> Optional[date]:
    try:
        return date.fromisoformat(got.get("published") or "")
    except ValueError:
        return None


def _stale(got: Dict, per: Dict, day: date, want: int) -> str:
    """Why the outlook is too old ("" when it isn't): by its own publication date, or an older year."""
    when = _published(got)
    if when and (day - when).days > _STALE_DAYS.get(per["horizon"], 150):
        return "published {} ({} days ago)".format(when, (day - when).days)
    return "an old outlook ({})".format(per["year"]) if per["horizon"] != "quarter" and per["year"] < want else ""


def pick(pairs: List[Tuple[Dict, Dict]], done: List[Dict], day: date, save: bool, any_year: bool = False,
         again: bool = False):
    """The first new document that sums up well: (firm, document, title stamp, outlook year, summary), or
    None. Documents found unusable are remembered (when `save`), so they aren't read again."""
    want = outlook_year(day)
    keys = {e.get("key") for e in done}
    for f, d in pairs[:_READS]:
        try:
            text = read(d["url"])
        except (requests.RequestException, RuntimeError, ValueError) as exc:
            print("[{}] {}: can't be read ({})".format(WHO, d["url"], exc))
            continue
        st = stamp(text)
        if doc_id(d["url"], st) in keys and not again:
            print("[{}] {}: posted before ({})".format(WHO, d["url"][:90], st[:60]))
            continue
        year = d["year"] or _year_of(st)
        if year and year < want and not any_year:
            print("[{}] {}: an old outlook ({}): {}".format(WHO, f["id"], year, st[:70]))
            if save:
                remember(_entry(f, d, st, {"year": year}, day, "old outlook ({})".format(year)))
            continue
        page_title = st if " | " in text[:300] else ""  # a PDF's first words aren't a title
        if not any_year and _taken(f, dict(d, title=" ".join([d.get("title") or "", page_title])), done, day, want):
            print("[{}] {}: a short-term view, or the firm's turn for this period is taken: {}".format(
                WHO, f["id"], st[:70]))
            continue
        print("[{}] {}: reading {} ({} characters): {}".format(WHO, f["id"], d["url"][:90], len(text), st[:60]))
        base = {str(want), str(want + 1)} | ({str(year)} if year else set())
        got, why = summarize(f, d, text, base)
        if not got:
            if why and save:
                remember(_entry(f, d, st, {"year": year}, day, why))
            continue
        horizon = (guess_horizon(d["url"], d.get("title"), page_title, got.get("title")) or got.get("horizon")
                   or "year")
        per = period_of(horizon, year or _year_of(got.get("period") or "") or want, _published(got) or day)
        why = ""
        if horizon == "quarter" and not any_year and _waits(f, done, day):
            print("[{}] {}: waits: {}".format(WHO, f["id"], _waits(f, done, day)))
            continue  # not remembered: posted once the wait is over
        if horizon == "shorter":
            why = "a short-term view ({})".format(got.get("period") or "a week or a month")
        elif not any_year:
            why = _stale(got, per, day, want)
            if not why and _used(done, f["id"], per["key"]) >= int(f.get("most") or 1):
                why = "the firm's posts for {} are up already".format(per["key"])
        if why:
            print("[{}] {}: {}".format(WHO, f["id"], why))
            if save:
                remember(_entry(f, d, st, per, day, why, got))
            continue
        return f, d, st, per, got
    return None


def _fill(lines: List[str]) -> List[str]:
    """Lines joined into Threads posts of at most 500 characters. A long line fills the room left in the post
    before it (split between words), so a heading never stands alone."""
    most, out = ai._THREADS_MAX, []
    for s in lines:
        while s:
            room = most - ai._tlen(out[-1]) - 1 if out else 0
            if out and ai._tlen(s) <= room:
                out[-1] += "\n" + s
                break
            if out and room >= 120 and " " in s:
                head, cut = "", 0
                for w in s.split(" "):
                    if ai._tlen((head + " " + w).strip()) > room:
                        break
                    head, cut = (head + " " + w).strip(), cut + len(w) + 1
                if head:
                    out[-1] += "\n" + head
                    s = s[cut:].strip()
                    continue
            if ai._tlen(s) <= most:
                out.append(s)
                break
            head = ai._cut(s, most)  # one line longer than a post: cut between words where it can
            at = s.rfind(" ", 0, most - 1)
            head, s = (s[:at], s[at + 1:]) if at > most // 2 else (head, "")
            out.append(head)
    return out


# --- post ----------------------------------------------------------------------------
def series_line() -> str:
    return "{} {}".format(_ICON, config.HOUSE_SERIES)


def _title(d: Dict, got: Dict) -> str:
    return got.get("title") or d.get("title") or got.get("period") or _TH_REPORT


def source_line(f: Dict, d: Dict, got: Dict) -> str:
    return "{}: {}, \"{}\" {}".format(ai._TH_SOURCES, f["name"], _title(d, got), d["url"])


def build_post(f: Dict, d: Dict, per: Dict, got: Dict) -> Dict:
    bullets = lambda xs: ["• " + x for x in xs]  # noqa: E731
    # the opening is the highlight only, all in Thai: the period and the firm's own sentence (no series line,
    # headline, English title or English quote); without a quote the headline stands in for it
    when = "\U0001f4c5 " + per["label"]
    quote = "❝ {} ❞".format(got["quote_th"]) if got.get("quote") and got.get("quote_th") else ""
    parts = []
    parts.append([_TH_VIEW, got["view"]])
    if got.get("shift"):
        parts.append([_TH_SHIFT, got["shift"]])
    if got.get("figures"):
        parts.append([_TH_FIGURES] + bullets(x["line"] for x in got["figures"]))
    parts.append([_TH_CALLS] + bullets("{}: {}".format(c["topic"], c["th"]) for c in got["calls"]))
    if got.get("position"):
        parts.append([_TH_POSITION.format(f["short"])] + bullets(x["th"] for x in got["position"]))
    if got.get("risks"):
        parts.append([_TH_RISKS] + bullets(x["th"] for x in got["risks"]))
    if got.get("for_us"):
        parts.append([_TH_FOR_US, got["for_us"]])
    note = "\U0001f4dd " + _TH_NOTE.format(f["short"])
    end = [note, _TH_FOLLOW, "⚠️ " + op._TH_DISCLAIMER, source_line(f, d, got)]
    tags = ht.pick(config.HOUSE_TAGS, got.get("hashtags"), got.get("hashtags_en"))

    fb = [when, ai._SEP, quote or got["headline"]]
    for p in parts:
        fb += [ai._SEP] + p
    if got.get("question"):
        fb += [ai._SEP, "\U0001f4ac " + got["question"]]
    fb += [ai._SEP] + end
    if tags:
        fb += [ai._SEP, " ".join(tags)]

    # Threads: the same highlight in the main post, the rest in the replies (a quote too long for the main
    # post goes to the first reply, and the headline opens instead)
    topic = ai.topic_tag(config.HOUSE_THREADS_TOPIC)
    # the fixed topic, not the AI's subject tag (that one is often the firm, e.g. #MorganStanley)
    foot = ["", "\U0001f447 " + _TH_MORE] + ([topic] if topic else ht.lead(got.get("hashtags"), topic, tags))
    main, rest = "\n".join([when, "", quote or got["headline"]] + foot), []
    if quote and ai._tlen(main) > ai._THREADS_MAX:
        main, rest = "\n".join([when, "", got["headline"]] + foot), [quote]
    main = ai._cut(main, ai._THREADS_MAX)
    blocks = _fill(rest + [x for p in parts for x in p])
    last = "\n".join((["\U0001f4ac " + got["question"], ""] if got.get("question") else []) + end[:-1])
    blocks.append(ai._cut(last, ai._THREADS_MAX))
    # the source in a block of its own, so its link is never cut short
    src = "{}: {}, \"{}\"".format(ai._TH_SOURCES, f["name"], ai._cut(_title(d, got), 120))
    blocks.append(ai.tag_line("\n".join([src, d["url"]]), ([topic] if topic else []) + tags))
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks), "model": got.get("model")}


def show_card(day: date, f: Dict, per: Dict, got: Dict):
    """The card: the headline and the firm's key calls (numbered); the firm and the period at the foot."""
    points = ["{}: {}".format(c["topic"], c["short"] or ai._cut(c["th"], 60)) for c in got["calls"][:5]]
    image = post_card.news_card(config.HOUSE_SERIES, ai.th_date(day), got["headline"], points,
                                "{}: {} · {}".format(ai._TH_SOURCES, f["short"], per["label"]))
    print("[{}] image: {}".format(WHO, image or "none (text only)"))
    return image


def save_parts(path: str, day: date, f: Dict, d: Dict, per: Dict, got: Dict) -> None:
    """The post's pieces for its video (jobs/house_view_video.py): the firm, the period, and the checked
    lines (headline, view, key forecasts, calls, risks, what it means for Thai investors)."""
    parts = {"day": day.isoformat(), "model": got.get("model"),
             "firm": {k: f[k] for k in ("id", "name", "short")}, "url": d["url"], "title": _title(d, got),
             "label": per["label"], "horizon": per["horizon"], "headline": got["headline"],
             "view": got.get("view") or "", "figures": [x["line"] for x in got.get("figures") or []],
             "calls": [{k: c.get(k) or "" for k in ("topic", "short", "th")} for c in got["calls"]],
             "risks": [x["th"] for x in got.get("risks") or []], "for_us": got.get("for_us") or "",
             "hashtags": got.get("hashtags") or [], "hashtags_en": got.get("hashtags_en") or []}
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(parts, fh, ensure_ascii=False)
    except OSError as exc:
        print("[{}] can't save the pieces for the video: {}".format(WHO, exc))


def show_list(fs: List[Dict], day: date) -> None:
    done, found = posted() or [], seen()
    want = outlook_year(day)
    print("Outlook year: {} (older documents are skipped); the firms in order of priority\n".format(want))
    for f in fs:
        try:
            docs = documents(f)
        except (requests.RequestException, re.error) as exc:
            print("{}: index can't be read ({})".format(f["id"], exc))
            continue
        periods = sorted({e.get("period_key") for e in done if e.get("firm") == f["id"] and not e.get("skipped")
                          and e.get("period_key")})
        print("{} (at most {} a period; posted for: {})".format(f["id"], f.get("most") or 1, ", ".join(periods) or "-"))
        for d in docs:
            mine = [e for e in done if qs._doc_key(e.get("url") or "") == qs._doc_key(d["url"])]
            if d["year"] and d["year"] < want:
                mark = "old"
            elif mine:
                mark = "skip" if mine[-1].get("skipped") else "done"
            else:
                mark = "new?"
            first = (found.get(f["id"]) or {}).get(qs._doc_key(d["url"])) or "-"
            print("  {:<5} {:<5} {:<8} {:<10} {}".format(mark, d["year"] or "-",
                                                       guess_horizon(d["url"], d.get("title")) or "?", first,
                                                       d["url"][:90]))
    print("\nnew? = not posted yet (a fixed page is read to tell); done = posted (a fixed page: its last version);"
          "\nyear / half / quarter = how far ahead it looks, from its address or title (?: the AI tells when read);"
          "\nthe date: when it was first found (a fixed page: not shown, each version is dated)")
    for e in done[-10:]:
        print("  {} {:<15} {:<6} {}{}".format(e.get("day"), e.get("firm"), e.get("year") or "-",
                                             (e.get("title") or "")[:60],
                                             " (skipped: {})".format(e["skipped"]) if e.get("skipped") else
                                             " (S&P 500 {})".format(e["sp500"]["target"]) if e.get("sp500") else ""))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--firm", help="only this firm (an id of house_views.json, e.g. goldman)")
    ap.add_argument("--url", help="sum up this document (of --firm, or of the firm whose site it is on), any date")
    ap.add_argument("--dry-run", action="store_true", help="only print the post (and make the card)")
    ap.add_argument("--force", action="store_true", help="post even if this series is up today "
                                                         "(with --url: even if that document was posted)")
    ap.add_argument("--date", help="the day (Thai date, YYYY-MM-DD); default: today")
    ap.add_argument("--list", action="store_true", help="list the documents found and what was posted")
    ap.add_argument("--save-parts", metavar="FILE", help="also save the post's pieces for its video")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    day = date.fromisoformat(args.date) if args.date else datetime.now(op.TH_TZ).date()
    fs = firms()
    if args.firm:
        fs = [f for f in fs if f["id"] == args.firm]
        if not fs:
            print("[{}] no firm {!r} in {}".format(WHO, args.firm, config.HOUSE_VIEWS_JSON.name))
            return 1
    if args.list:
        show_list(fs, day)
        return 0

    todo, failed = [], False
    if not args.dry_run:  # before reading anything: nothing to do when today's post is up
        todo, failed = fb_post.platforms(args.force, series_line(), day)
        if not todo:
            print("[{}] nothing to post".format(WHO))
            return 1 if failed else 0
    done = posted()
    if done is None and not args.dry_run:
        print("[{}] without the memory (Upstash Redis) the same outlook would be posted again; nothing "
              "posted (a dry run works)".format(WHO))
        return 1
    done = done or []

    if args.url:
        host = urlsplit(args.url).netloc
        f = next((f for f in fs if args.firm or any(urlsplit(u).netloc == host for u in
                  ([f["index"]] if isinstance(f.get("index"), str) else f.get("index") or []) + (f.get("pages") or []))),
                 None)
        if not f:
            print("[{}] no firm of {} is on {}; name it with --firm".format(WHO, config.HOUSE_VIEWS_JSON.name, host))
            return 1
        pairs = [(f, {"url": args.url, "year": _year_of(urlsplit(args.url).path), "title": ""})]
        found = pick(pairs, done, day, save=False, any_year=True, again=args.force)
    else:
        found = pick(candidates(fs, done, day, save=not args.dry_run), done, day, save=not args.dry_run)
    if not found:
        print("[{}] no new outlook to post; nothing posted".format(WHO))
        return 0
    f, d, st, per, got = found
    post = build_post(f, d, per, got)
    print("[{}] {} ({}, {}), written by {}; {} calls{}".format(
        WHO, f["id"], per["key"], per["horizon"], post["model"], len(got["calls"]),
        "; S&P 500 target {}".format(got["sp500"]["target"]) if got.get("sp500") else ""))
    if args.save_parts:
        save_parts(args.save_parts, day, f, d, per, got)
    image = show_card(day, f, per, got)
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    up = []
    bad = fb_post.publish(todo, post["facebook"], post["threads"], post["model"], image=image, done=up)
    if up:  # up on at least one platform: never picked again
        remember(_entry(f, d, st, per, day, got=got))
        keep_summary(summary_of(f, d, per, got, day))
    return 1 if bad or failed else 0


if __name__ == "__main__":
    sys.exit(main())
