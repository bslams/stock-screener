"""Post the SET's movers of the day (the top gainers / losers among its larger
stocks) to the Facebook Page and to Threads, each with a short reason from that
stock's news.

Run by .github/workflows/set_movers_post.yml (started by an Upstash QStash
schedule, Monday to Friday 17:10 Thai time, after the SET's 16:30 close):
  - asks Yahoo Finance's screener for the day's biggest % moves among SET stocks
    of at least SET_MOVERS_MIN_CAP baht market cap (NVDRs "-R", DRs, warrants and
    ETFs left out), then each mover's 1W / YTD change (chart) and sector, and the
    SET index's close (Yahoo's ^SET.BK quote; left out when it isn't that session's),
  - looks up each mover's recent headlines (Google News Thailand, by ticker and
    Thai company name),
  - asks Gemini for the hook, a one-line reason per stock (only from those
    headlines), a summary, a question and hashtags (jobs/movers_post.py's checks).
    All prices and % changes come from Yahoo, never from the AI. Without Gemini
    (no key / no answer) the post goes up with the numbers only.
  - draws the movers card (jobs/post_card.py, prices in baht, the SET index's close
    next to the date; skipped when Chrome is missing),
  - posts it with jobs/fb_post.py (Facebook: one photo post; Threads: a main post
    with the moves and the image, replies with the reasons).
--save writes the movers and the AI's pieces for jobs/set_movers_video.py, so the
same run's video tells the same numbers and reasons.

The post's date line is the session's date ("📊 <series> | ปิดตลาด <date>"), so each
session is posted once; the SET index's close is the line under it. Skipped on
weekends and SET holidays (jobs/th_calendar.json) unless --force. Refuses prices read
before the session was over (16:40 Thai time) or older than 5 days (exit 1); a dry
run shows them anyway.

Usage:
    python -m jobs.set_movers_post            # write the post and publish it
    python -m jobs.set_movers_post --dry-run  # only print it
    python -m jobs.set_movers_post --force    # publish even if this session's post is up
    python -m jobs.set_movers_post --dry-run --save out/set_movers.json
"""
import argparse
import json
import re
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlencode

import requests

from . import ai_news as ai, config, fb_post, post_card
from . import movers_post as mp

WHO = "set_movers_post"
TH_TZ = timezone(timedelta(hours=7))
SCREENER_URL = "https://query1.finance.yahoo.com/v1/finance/screener"
INDEX_SYMBOL = "^SET.BK"   # the SET index (Yahoo's live quote; it has no daily history)
# the SET closes at 16:30 (closing auction, random end by 16:35): the day's prices are final
SESSION_END = time(16, 40)
_SCREEN_SIZE = 60   # rows asked for per side: room for the NVDRs, DRs and stale quotes left out
_STOCK = re.compile(r"[A-Z0-9&]+\.BK")   # an ordinary share: not "-R" (NVDR), "-F", "-W", "-P"
_THAI = re.compile(r"[\u0e00-\u0e7f]")
PRICE_FMT = "฿{:,.2f}"

_SECTOR_TH = {  # Yahoo Finance sectors in Thai
    "Technology": "เทคโนโลยี",
    "Healthcare": "สุขภาพ",
    "Financial Services": "การเงิน",
    "Consumer Cyclical": "สินค้าฟุ่มเฟือย",
    "Consumer Defensive": "สินค้าจำเป็น",
    "Industrials": "อุตสาหกรรม",
    "Energy": "พลังงาน",
    "Basic Materials": "วัสดุ",
    "Utilities": "สาธารณูปโภค",
    "Real Estate": "อสังหาฯ",
    "Communication Services": "สื่อสาร",
}
_TH_SUBHOOK = "หุ้นใน SET ที่ปรับตัวขึ้นและลงมากที่สุดวันนี้"   # "the SET stocks that rose and fell the most today"
_TH_CLOSED_AT = "ปิด {:,.2f} บาท"                             # "closed at x baht"
_TH_INDEX = "ดัชนี SET ปิด {:,.2f} จุด {:+,.2f} จุด ({})"     # "the SET index closed at x points, +y points (+z%)"

SET_MOVERS_PROMPT = """You write a social media post about the biggest moves among the larger stocks
of the SET (the Stock Exchange of Thailand) in the session of {date} (close vs the previous close),
for Thai retail investors.
Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{
  "hook": "first line, max ~12 words: the most striking move or pattern in the data below
           (e.g. several energy stocks leading, a big bank falling, one sector everywhere);
           true and backed by the data or headlines - no clickbait",
  "hook_icon": "one of: {icons}",
  "subhook": "second line, max ~14 words: why an ordinary investor should care",
  "movers": [{{"symbol": "the ticker as given",
               "why": "max ~16 words: why it moved, ONLY from its headlines below; empty string
                       when no headline clearly explains this move"}}],
  "takeaway": "one short sentence tying the day's moves together (e.g. which sectors led or
               lagged), only from the data and headlines",
  "question": "one specific question that is easy to answer in a few words, asking readers'
               opinion or experience about these moves; not about buying or selling",
  "hashtags": ["#2 to #4 hashtags in {lang}, no spaces, for today's themes"],
  "hashtags_en": ["#1 to #3 English hashtags for today's themes, no spaces, e.g. #ThaiBanks #Energy"]
}}}}
"movers": every stock listed below, same tickers.
The headlines are in Thai or English. A headline counts for "why" only when it is about that
company, fits the direction of its move (a stock that fell is not explained by good news) and
names a cause: results, guidance, a dividend, a deal, a project, a regulator's decision, an
analyst's rating change, news about its industry or about Thailand's economy that touches it.
A headline that only says the stock rose / fell / is hot / is moving (e.g. "หุ้น X พุ่ง 5%") or
only gives a technical view is NOT a reason: then "why" is "". Say no more than the headline (no
causes or numbers it doesn't give); don't repeat the stock's % change (it is shown already).
Write "why" fully in {lang}; English only for names, tickers and well-known terms.
The SET index's own move is given first (when known): the hook / subhook / takeaway may set the
stocks' moves against it (e.g. "rose while the SET fell").
Numbers in hook / subhook / takeaway: only the % changes given below, written the same way.
Keep tickers in English as given (PTT, not PTT.BK); no emoji in the texts (they are added); no
engagement bait ("like / share / type 1 if..."); no "buy" / "sell" or price targets.

{index}{stocks}
"""


# --- Data ----------------------------------------------------------------------
def _screen(session, crumb: str, order: str) -> List[Dict]:
    """Yahoo's screener: SET stocks of at least SET_MOVERS_MIN_CAP, by % change (DESC / ASC)."""
    body = {"size": _SCREEN_SIZE, "offset": 0, "sortField": "percentchange", "sortType": order,
            "quoteType": "EQUITY", "userId": "", "userIdType": "guid",
            "query": {"operator": "AND", "operands": [
                {"operator": "eq", "operands": ["exchange", "SET"]},
                {"operator": "gt", "operands": ["intradaymarketcap", config.SET_MOVERS_MIN_CAP]}]}}
    r = session.post(SCREENER_URL, params={"crumb": crumb, "lang": "en-US", "region": "TH"},
                     json=body, timeout=30)
    r.raise_for_status()
    res = ((r.json().get("finance") or {}).get("result") or [{}])[0] or {}
    return res.get("quotes") or []


def _name(q: Dict, sym: str) -> str:
    """The English short name: "BGRIM_B.GRIMM POWER" -> "B.Grimm Power"."""
    short = str(q.get("shortName") or "")
    n = (short.split("_", 1)[1] if "_" in short else short).strip()
    if not n or n.upper() == sym:
        return sym
    n = " ".join(w if len(w) <= 3 and w not in ("AND", "THE") else w.title() for w in n.split())
    return mp._short_name(n)


def _name_th(q: Dict) -> str:
    """The Thai name without the legal form: "บริษัท ปตท. จำกัด (มหาชน)" -> "ปตท."; "" when none."""
    n = str(q.get("longName") or "")
    if not _THAI.search(n):
        return ""
    n = re.sub(r"^บริษัท\s*", "", n.strip())
    return re.sub(r"\s*จำกัด\s*\(\s*มหาชน\s*\)\s*$", "", n).strip()


def _row(q: Dict) -> Optional[Dict]:
    """A screener quote as a mover row, or None (an NVDR, a DR, no trade)."""
    ysym = str(q.get("symbol") or "")
    pct, price = q.get("regularMarketChangePercent"), q.get("regularMarketPrice")
    if (not _STOCK.fullmatch(ysym) or "_DR" in str(q.get("shortName") or "")
            or not isinstance(pct, (int, float)) or not isinstance(price, (int, float))
            or not q.get("regularMarketVolume") or not q.get("regularMarketTime")):
        return None
    sym = ysym[:-3]
    return {"symbol": sym, "yahoo": ysym, "name": _name(q, sym), "name_th": _name_th(q),
            "price": round(float(price), 2), "change_pct": round(float(pct), 2),
            "market_cap": q.get("marketCap"), "volume": q.get("regularMarketVolume"),
            "day": datetime.fromtimestamp(int(q["regularMarketTime"]), TH_TZ).date().isoformat()}


def _changes(r: Dict, as_of: date) -> Dict:
    """{"wow_pct", "ytd_pct"} of the stock's close (Yahoo's daily chart), {} when it has none."""
    from . import fetch_data
    df = fetch_data.fetch_history(r["yahoo"], "1d", "1y")
    if df is None or df.empty:
        return {}
    closes = [(d.date(), float(c)) for d, c in df["Close"].items()]

    def change(day: date) -> Optional[float]:
        base = [c for d, c in closes if d <= day]
        return round((r["price"] / base[-1] - 1) * 100, 2) if base and base[-1] else None
    return {"wow_pct": change(as_of - timedelta(days=7)), "ytd_pct": change(date(as_of.year - 1, 12, 31))}


def _sector(session, crumb: str, ysym: str) -> str:
    """The stock's Yahoo sector (English), "" when Yahoo has none."""
    from . import markets
    try:
        r = session.get(markets.QUOTE_SUMMARY_URL.format(ysym),
                        params={"modules": "assetProfile", "crumb": crumb}, timeout=20)
        res = ((r.json().get("quoteSummary") or {}).get("result") or [{}])[0] or {}
        return str((res.get("assetProfile") or {}).get("sector") or "")
    except (requests.RequestException, ValueError, AttributeError):
        return ""


def _index(session, crumb: str, as_of: str) -> Optional[Dict]:
    """The SET index's close in the session `as_of`: {"close", "change", "change_pct"}; None
    when Yahoo has no quote of that session (the post then goes up without it)."""
    from . import markets
    q = markets.fetch_quotes(session, crumb, [INDEX_SYMBOL]).get(INDEX_SYMBOL) or {}
    close, change, pct, t = (q.get(k) for k in ("regularMarketPrice", "regularMarketChange",
                                                "regularMarketChangePercent", "regularMarketTime"))
    if not all(isinstance(v, (int, float)) for v in (close, change, pct, t)):
        print("[{}] no SET index quote; left out".format(WHO))
        return None
    day = datetime.fromtimestamp(int(t), TH_TZ).date().isoformat()
    if day != as_of:
        print("[{}] the SET index quote is of {}, not {}; left out".format(WHO, day, as_of))
        return None
    return {"close": round(float(close), 2), "change": round(float(change), 2),
            "change_pct": round(float(pct), 2)}


def index_text(movers: Dict) -> str:
    """'ดัชนี SET ปิด 1,234.56 จุด +5.67 จุด (+0.46%)'; "" when the movers have no index."""
    i = movers.get("index")
    return _TH_INDEX.format(i["close"], i["change"], mp._pct(i["change_pct"])) if i else ""


def index_line(movers: Dict) -> str:
    """index_text with 📈 / 📉 in front; "" when the movers have no index."""
    i = movers.get("index")
    return "{} {}".format("\U0001f4c8" if i["change_pct"] >= 0 else "\U0001f4c9", index_text(movers)) if i else ""


def card_date(movers: Dict) -> str:
    """The card's date line: 'ปิดตลาด <date> · SET 1,234.56 (+0.46%)'."""
    when = "{} {}".format(mp._TH_CLOSE, ai.th_date(date.fromisoformat(movers["as_of"])))
    i = movers.get("index")
    return "{} · SET {:,.2f} ({})".format(when, i["close"], mp._pct(i["change_pct"])) if i else when


def fetch_movers(top: int) -> Dict:
    """The session's top gainers / losers: {"as_of", "generated_at" (Thai time), "min_cap",
    "index" (the SET's close, see _index; None when unknown), "gainers", "losers"}; each row
    {"symbol", "yahoo", "name", "name_th", "price", "change_pct", "wow_pct", "ytd_pct",
    "sector", ...}. Raises when Yahoo gives none."""
    from . import markets
    session, crumb = markets._yahoo_session()
    if not session or not crumb:
        raise RuntimeError("Yahoo gave no session (crumb)")
    sides = {}
    for key, order in (("gainers", "DESC"), ("losers", "ASC")):
        sides[key] = [r for r in map(_row, _screen(session, crumb, order)) if r]
    days = [r["day"] for rows in sides.values() for r in rows]
    if not days:
        raise RuntimeError("Yahoo's screener returned no SET stocks")
    as_of = max(days)   # a stock whose last trade is older (suspended) is left out
    out = {"as_of": as_of, "generated_at": datetime.now(TH_TZ).strftime("%Y-%m-%d %H:%M"),
           "min_cap": config.SET_MOVERS_MIN_CAP, "index": _index(session, crumb, as_of)}
    for key, rows in sides.items():
        sign = 1 if key == "gainers" else -1
        keep = [r for r in rows if r["day"] == as_of and r["change_pct"] * sign > 0][:top]
        for r in keep:
            r.update(_changes(r, date.fromisoformat(as_of)))
            r["sector"] = _sector(session, crumb, r["yahoo"])
        out[key] = keep
    return out


def check(movers: Dict, latest_ok: bool = False) -> Optional[str]:
    """Why the movers can't be posted, or None. The session must be the day the prices were
    read, unless `latest_ok` (--force: post the latest session, e.g. a missed one)."""
    if not movers.get("as_of") or not (movers.get("gainers") or movers.get("losers")):
        return "no SET gainers or losers"
    as_of = date.fromisoformat(movers["as_of"])
    try:
        made = datetime.strptime(str(movers.get("generated_at")), "%Y-%m-%d %H:%M").replace(tzinfo=TH_TZ)
    except ValueError:
        return "the movers have no generated_at"
    if made < datetime.combine(as_of, SESSION_END, TH_TZ):
        return "the prices were read during the {} session (at {} Thai time), not after the close".format(
            as_of, movers["generated_at"])
    if made.date() - as_of > timedelta(days=5):
        return "the latest SET prices are from {}; has Yahoo stopped updating them?".format(as_of)
    if not latest_ok and as_of != made.date():
        # the post speaks of "today": an older session means the SET didn't trade today
        # (a holiday missing from jobs/th_calendar.json) or Yahoo has no prices yet
        return "the latest SET session is {}, not today ({}): no trading today?".format(as_of, made.date())
    return None


def load(path: Optional[str]) -> Optional[Dict]:
    """The movers --save wrote, or None when there is no such file."""
    if not path or not Path(path).exists():
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path: str, movers: Dict) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(movers, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[{}] saved the movers to {}".format(WHO, path))


# --- Post ----------------------------------------------------------------------
def _headlines(r: Dict, since: datetime, most: int = 5, when: str = "3d", newest: bool = True) -> List[Dict]:
    """Recent headlines about the company (Google News Thailand, by ticker and Thai name, the
    last `when`), newest first. `newest=False`: the `most` most relevant (Google's order) rather
    than the newest, for a longer window (jobs/set_52w_post.py: a year)."""
    from . import news
    names = [r["symbol"]] + ([r["name_th"]] if r.get("name_th") else [])
    q = "({}) หุ้น when:{}".format(" OR ".join('"{}"'.format(n) for n in names), when)
    url = "https://news.google.com/rss/search?" + urlencode({"q": q, "hl": "th", "gl": "TH", "ceid": "TH:th"})
    out, seen = [], set()
    for e in news._parse_feed(url, retries=2).entries:
        dt = news._entry_time(e)
        title = news._PUBLISHER_SUFFIX_RE.sub("", news._strip_html(e.get("title", ""))).strip()
        about = mp._about(title, r["symbol"], r["name"]) or bool(r.get("name_th") and r["name_th"] in title)
        if (not title or (dt and dt < since) or title.lower() in seen or not about
                or mp._NO_REASON.search(title)):
            continue
        seen.add(title.lower())
        out.append({"title": title, "time": dt, "publisher": (e.get("source") or {}).get("title") or ""})
    if not newest:
        out = out[:most]
    out.sort(key=lambda h: h["time"] or since, reverse=True)
    return out[:most]


def date_line(as_of: date) -> str:
    """'📊 <series> | ปิดตลาด <session date in Thai>': also how a repeat is spotted."""
    return "{} {} | {} {}".format(mp._ICON, config.SET_MOVERS_SERIES, mp._TH_CLOSE, ai.th_date(as_of))


def top_n() -> int:
    return max(1, min(len(ai._NUM_EMOJI), config.SET_MOVERS_TOP))


def build_post(movers: Dict, with_news: bool = True, with_card: bool = True) -> Dict:
    """{"facebook": text, "threads": [parts], "model", "reasons", "image": card PNG or None,
    "pieces": the AI's hook / reasons / takeaway / hashtags for the video}."""
    top = top_n()
    as_of = date.fromisoformat(movers["as_of"])
    since = datetime(as_of.year, as_of.month, as_of.day, tzinfo=TH_TZ) - timedelta(days=1)
    groups = []
    for title, key in ((mp._TH_UP, "gainers"), (mp._TH_DOWN, "losers")):
        rows = []
        for r in (movers.get(key) or [])[:top]:
            heads = _headlines(r, since) if with_news else []
            print("[{}] {:<7} {:>8}  {} headline(s)  {}".format(
                WHO, r["symbol"], mp._pct(r.get("change_pct")), len(heads), r["name"]))
            rows.append(dict(r, sector=r.get("sector") or "", headlines=heads))
        if rows:
            groups.append((title.format(len(rows)), rows))
    if not groups:
        raise RuntimeError("no SET gainers or losers")
    rows = [r for _, g in groups for r in g]

    idx = movers.get("index")
    prompt = SET_MOVERS_PROMPT.replace("{index}", "SET INDEX: closed at {:,.2f} points | 1 day: {} ({:+,.2f} points)\n\n".format(
        idx["close"], mp._pct(idx["change_pct"]), idx["change"]) if idx else "")
    got = mp._ask_ai(groups, as_of, prompt, _SECTOR_TH, WHO,
                     allowed=mp._allowed(rows + ([idx] if idx else []))) or {}
    first = {k: g[0] for k, g in zip(("up", "down"), (movers.get("gainers"), movers.get("losers"))) if g}
    if got.get("hook"):
        icon, hook_text, subhook = got["hook_icon"], got["hook"], got.get("subhook") or ""
    elif len(first) == 2:
        icon, subhook = "\U0001f525", _TH_SUBHOOK
        hook_text = mp._TH_HOOK.format(first["up"]["symbol"], mp._pct(first["up"]["change_pct"]),
                                       first["down"]["symbol"], mp._pct(first["down"]["change_pct"]))
    else:
        icon, hook_text, subhook = "\U0001f525", _TH_SUBHOOK, ""
    hook = "{} {}".format(icon, hook_text)
    why = got.get("why") or {}
    takeaway, question = got.get("takeaway") or "", got.get("question") or ""

    def stock(n, r):
        sector = _SECTOR_TH.get(r["sector"], r["sector"])
        head = "{} {} {} | {}{}".format(ai._NUM_EMOJI[n], r["symbol"], mp._pct(r["change_pct"]),
                                       r["name"], " · " + sector if sector else "")
        stats = "⏱️ {} · {} {} · {} {}".format(
            _TH_CLOSED_AT.format(r["price"]), mp._TH_WEEK, mp._pct(r.get("wow_pct")),
            mp._TH_YTD, mp._pct(r.get("ytd_pct")))
        reason = why.get(r["symbol"])
        return [head, stats] + (["↳ " + reason] if reason else [])

    publishers = []
    for r in rows:
        if r["symbol"] in why:
            for h in r["headlines"]:
                if h["publisher"] and h["publisher"] not in publishers:
                    publishers.append(h["publisher"])
    sources = "\U0001f4f0 {}: {}".format(ai._TH_SOURCES, mp._TH_PRICES + (
        " · {} {}".format(mp._TH_NEWS, ", ".join(publishers[:4])) if publishers else ""))
    tags = []
    mp._tags(got.get("hashtags"), 4, tags)
    mp._tags(str(config.SET_MOVERS_TAGS).split(), 8, tags)
    mp._tags([g[0]["symbol"] for _, g in groups], 2, tags)
    mp._tags(got.get("hashtags_en"), 3, tags)
    line = date_line(as_of)
    index = index_line(movers)

    # Facebook: blocks split by "." lines (Facebook drops plain empty lines)
    fb = [hook] + ([subhook] if subhook else []) + [ai._SEP, line] + ([index] if index else [])
    blocks = []  # the same stock blocks for the Threads replies
    for title, g in groups:
        emoji = mp._UP if g[0]["change_pct"] > 0 else mp._DOWN
        for n, r in enumerate(g):
            b = ([emoji + " " + title] if n == 0 else []) + stock(n, r)
            fb += [ai._SEP] + b
            blocks.append(ai._cut("\n".join(b), ai._THREADS_MAX))
    end = []
    if takeaway:
        end.append("\U0001f4a1 {}: {}".format(ai._TH_SUMMARY, takeaway))
    if question:
        end.append("\U0001f4ac " + question)
    for e in end:
        fb += [ai._SEP, e]
    fb += [ai._SEP, "\U0001f514 " + ai._TH_FOLLOW, "⚠️ " + mp._TH_DISCLAIMER, sources]
    if tags:
        fb += [ai._SEP, " ".join(tags)]

    # Threads: the moves in the main post, the reasons in the replies
    topic = ai.topic_tag(config.SET_MOVERS_THREADS_TOPIC)
    moves = ["{} {}".format(mp._UP if g[0]["change_pct"] > 0 else mp._DOWN,
                            " | ".join("{} {}".format(r["symbol"], mp._pct(r["change_pct"])) for r in g))
             for _, g in groups]
    tail = ["", "\U0001f447 " + mp._TH_MORE] + ([topic] if topic else tags[:1])
    head = [line] + ([index] if index else [])
    main = "\n".join([hook] + ([subhook] if subhook else []) + [""] + head + [""] + moves + tail)
    if ai._tlen(main) > ai._THREADS_MAX:
        main = ai._cut("\n".join([hook, ""] + head + [""] + moves + tail), ai._THREADS_MAX)
    last = "\n".join(end + ["", "\U0001f514 " + ai._TH_OUTRO, "⚠️ " + mp._TH_DISCLAIMER, sources]).strip()
    blocks.append(ai.tag_line(ai._cut(last, ai._THREADS_MAX), ([topic] if topic else []) + tags))
    card = post_card.movers_card(config.SET_MOVERS_SERIES, card_date(movers), hook_text, groups,
                                 mp._TH_PRICES, PRICE_FMT) if with_card else None
    pieces = {"hook": got.get("hook") or "", "why": why, "takeaway": takeaway,
              "hashtags": got.get("hashtags") or [], "hashtags_en": got.get("hashtags_en") or [],
              "model": got.get("model")}
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks),
            "model": got.get("model"), "reasons": len(why), "image": card, "pieces": pieces}


def closed_today() -> Optional[str]:
    """Why the SET is closed today (a weekend or a holiday), else None."""
    return fb_post.set_closed(datetime.now(TH_TZ).date())


def get_movers(path: Optional[str] = None) -> Dict:
    """The movers --save wrote at `path` (the same run's), else fetched from Yahoo now."""
    got = load(path)
    if got:
        print("[{}] movers of {} from {}".format(WHO, got.get("as_of"), path))
        return got
    return fetch_movers(top_n())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true",
                    help="post even if this session's post is already up or the SET is closed today")
    ap.add_argument("--save", metavar="FILE", help="write the movers and the AI's pieces (for the video)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    closed = closed_today()
    if closed and not args.force:
        print("[{}] the SET is closed today ({}); no post. Use --force to post anyway.".format(WHO, closed))
        return 0
    try:
        movers = fetch_movers(top_n())
    except (RuntimeError, ValueError, KeyError, requests.RequestException) as exc:
        print("[{}] can't read the SET movers: {}".format(WHO, exc))
        return 1
    problem = check(movers, args.force)
    if problem and not args.dry_run:
        print("[{}] {}; nothing posted".format(WHO, problem))
        return 1
    if problem:
        print("[{}] WARNING: {} (dry run: shown anyway)".format(WHO, problem))
    if args.save:
        save(args.save, movers)
    line = date_line(date.fromisoformat(movers["as_of"]))
    print("[{}] session {} ({} gainers, {} losers, market cap >= {:,.0f} baht; {})".format(
        WHO, movers["as_of"], len(movers.get("gainers") or []), len(movers.get("losers") or []),
        config.SET_MOVERS_MIN_CAP, index_text(movers) or "no SET index"))

    todo, failed = [], False
    if not args.dry_run:
        todo, failed = fb_post.platforms(args.force, line)
        if not todo:
            print("[{}] nothing to post".format(WHO))
            return 1 if failed else 0

    try:
        post = build_post(movers)
    except (RuntimeError, ValueError, KeyError) as exc:
        print("[{}] can't write the post: {}".format(WHO, exc))
        return 1
    if args.save:
        save(args.save, dict(movers, post=post["pieces"]))
    print("[{}] {} reasons from the news ({})".format(
        WHO, post["reasons"], post["model"] or "no AI: numbers only"))
    print("[{}] image: {}".format(WHO, post["image"] or "none (text only)"))
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    return 1 if fb_post.publish(todo, post["facebook"], post["threads"], post["model"],
                                image=post["image"]) or failed else 0


if __name__ == "__main__":
    sys.exit(main())
