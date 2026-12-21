"""Post the daily S&P 500 movers (top gainers / losers) to the Facebook Page
and to Threads, each with a short reason from that stock's news.

Run by .github/workflows/movers_post.yml (started by an Upstash QStash
schedule, 08:30 Thai time). It reads data/movers.json, which the daily
05:00 run commits after the US close, so it needs no price download of its own:
  - looks up each mover's recent headlines (Google News search by company name),
  - asks Gemini for the hook, a one-line reason per stock (only from those
    headlines; every stock also shows its 1W / YTD change),
    a summary, a question and hashtags. All prices and % changes come from the
    data, never from the AI. Without Gemini (no key / no answer) the post goes
    up with the numbers only.
  - takes the S&P 500's close of the session from data/markets.json (same daily run;
    left out when that file has another session) for the line under the date line,
    the card and the AI's data,
  - draws a card image of the moves (jobs/post_card.py: headline, price and %
    change of each stock, the S&P 500's close next to the date; skipped when
    Chrome is missing),
  - posts it with jobs/fb_post.py (Facebook: one photo post; Threads: a main post
    with the moves and the image, replies with the reasons).

The post's date line is the US session's date ("📊 <series> | ปิดตลาด <date>"),
so each session is posted once: on Sunday / Monday (no new session) and when the
daily run failed (movers.json still has the session already posted) the job finds
that post and skips. It refuses a movers.json saved before the US close or older
than 5 days (exit 1).

--save writes the movers (with names and sectors) and the AI's pieces for
jobs/movers_video.py, so the video tells the post's numbers and reasons.

Usage:
    python -m jobs.movers_post            # write the post and publish it
    python -m jobs.movers_post --dry-run  # only print it
    python -m jobs.movers_post --force    # publish even if this session's post is up
    python -m jobs.movers_post --dry-run --save out/movers.json
"""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlencode

from . import ai_news as ai, config, fb_post, post_card

_SECTOR_TH = {  # GICS sectors in Thai
    "Information Technology": "เทคโนโลยี",
    "Health Care": "สุขภาพ",
    "Financials": "การเงิน",
    "Consumer Discretionary": "สินค้าฟุ่มเฟือย",
    "Consumer Staples": "สินค้าจำเป็น",
    "Industrials": "อุตสาหกรรม",
    "Energy": "พลังงาน",
    "Materials": "วัสดุ",
    "Utilities": "สาธารณูปโภค",
    "Real Estate": "อสังหาฯ",
    "Communication Services": "สื่อสาร",
}
_TH_CLOSE = "ปิดตลาด"                                    # "market close"
_TH_UP = "ขึ้นแรงที่สุด {} อันดับ"                         # "top {n} gainers"
_TH_DOWN = "ลงแรงที่สุด {} อันดับ"                         # "top {n} losers"
_TH_WEEK, _TH_YTD = "1 สัปดาห์", "ตั้งแต่ต้นปี"         # "1 week", "year to date"
_TH_MORE = "สาเหตุการเคลื่อนไหวของแต่ละหุ้น อยู่ในเธรดด้านล่าง"            # "the reason for each one in the thread below"
_TH_DISCLAIMER = "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"  # "information for education, not investment advice"
_TH_PRICES = "ราคาปิด Yahoo Finance"                    # "closing prices: Yahoo Finance"
_TH_NEWS = "ข่าว"                                        # "news"
_TH_HOOK = "{} {} นำกลุ่มหุ้นที่ขึ้นแรง ขณะที่ {} {} ลงมากที่สุด"   # "<A> <+x%> leads the gainers, <B> <-y%> falls the most"
_TH_SUBHOOK = "หุ้นใน S&P 500 ที่ปรับตัวขึ้นและลงมากที่สุดเมื่อคืนนี้"  # "the S&P 500 stocks that rose and fell the most last night"
_UP, _DOWN = "\U0001f7e2", "\U0001f534"                  # green / red circle
INDEX_NAME = "S&P 500"
_ICON = "\U0001f4ca"                                     # bar chart

MOVERS_PROMPT = """You write a social media post about the biggest moves among S&P 500
stocks in the US session of {date} (close vs the previous close), for Thai retail investors.
Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{
  "hook": "first line, max ~12 words: the most striking move or pattern in the data below
           (e.g. several chip stocks leading, a big name falling, one sector everywhere);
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
  "hashtags_en": ["#1 to #3 English hashtags for today's themes, no spaces, e.g. #Semiconductors #AI"]
}}}}
"movers": every stock listed below, same tickers.
A headline counts for "why" only when it is about that company, fits the direction of its
move (a stock that fell is not explained by good news) and names a cause: results, guidance,
a deal, a product, a regulator's decision, an analyst's rating change, news about its industry.
A headline that only says the stock rose / fell / outperformed / is moving, or is about options
trading, is NOT a reason: then "why" is "". Say no more than the headline (no causes or numbers
it doesn't give); don't repeat the stock's % change (it is shown already). Write "why" fully in
{lang}; English only for names, tickers and well-known terms such as AI or FDA.
The S&P 500's own move is given first (when known): the hook / subhook / takeaway may set the
stocks' moves against it (e.g. "rose while the S&P 500 fell").
Numbers in hook / subhook / takeaway: only the % changes given below, written the same way.
Keep tickers and company names in English; no emoji in the texts (they are added); no
engagement bait ("like / share / type 1 if..."); no "buy" / "sell" or price targets.

{stocks}
"""


def _pct(v) -> str:
    return "{:+.2f}%".format(v) if isinstance(v, (int, float)) else "-"


# --- The index's close (this post: the S&P 500; jobs/set_movers_post.py: the SET) ----
# an index row: {"close", "change_pct"} and, when known, "change" (points)
def index_close(as_of: str) -> Optional[Dict]:
    """The S&P 500's close in the session `as_of`, from data/markets.json (written by the
    same daily run as movers.json), with its points change (d1_change) when the file has
    it; None when that file has no row of that session."""
    try:
        rows = json.loads(config.MARKETS_JSON.read_text(encoding="utf-8")).get("markets") or []
    except (OSError, ValueError) as exc:
        print("[movers_post] can't read data/markets.json ({}); no S&P 500 close".format(exc))
        return None
    us = next((r for r in rows if r.get("key") == "us"), None) or {}
    close, pct = us.get("close"), us.get("d1_pct")
    if us.get("date") != as_of or not isinstance(close, (int, float)) or not isinstance(pct, (int, float)):
        print("[movers_post] data/markets.json has no S&P 500 close of {} (it has {}); left out".format(
            as_of, us.get("date")))
        return None
    out = {"close": round(float(close), 2), "change_pct": round(float(pct), 2)}
    if isinstance(us.get("d1_change"), (int, float)):
        out["change"] = round(float(us["d1_change"]), 2)
    return out


def index_text(name: str, idx: Optional[Dict]) -> str:
    """'<name> ปิด 7,301.33 จุด +104.97 จุด (+1.46%)' (the points when known); "" without `idx`."""
    if not idx:
        return ""
    pts = " {:+,.2f} จุด".format(idx["change"]) if isinstance(idx.get("change"), (int, float)) else ""
    return "{} ปิด {:,.2f} จุด{} ({})".format(name, idx["close"], pts, _pct(idx["change_pct"]))


def index_line(name: str, idx: Optional[Dict]) -> str:
    """index_text with 📈 / 📉 in front: the line under the post's date line."""
    if not idx:
        return ""
    return "{} {}".format("\U0001f4c8" if idx["change_pct"] >= 0 else "\U0001f4c9", index_text(name, idx))


def card_date(as_of: date, name: str, idx: Optional[Dict]) -> str:
    """The card's date line: 'ปิดตลาด <date> · <name> 7,301.33 (+1.46%)'."""
    when = "{} {}".format(_TH_CLOSE, ai.th_date(as_of))
    return "{} · {} {:,.2f} ({})".format(when, name, idx["close"], _pct(idx["change_pct"])) if idx else when


def index_data(name: str, idx: Optional[Dict]) -> str:
    """The index's line in the AI prompts' data (English), "" without `idx`."""
    if not idx:
        return ""
    pts = " ({:+,.2f} points)".format(idx["change"]) if isinstance(idx.get("change"), (int, float)) else ""
    return "{}: closed at {:,.2f} points | 1 day: {}{}".format(name, idx["close"], _pct(idx["change_pct"]), pts)


def with_index(prompt_text: str, name: str, idx: Optional[Dict]) -> str:
    """The post's prompt with the index's line above the stocks."""
    return prompt_text.replace("{stocks}", index_data(name, idx) + "\n\n{stocks}") if idx else prompt_text


def _short_name(name: str) -> str:
    """Company name without the legal form: "Coherent Corp." -> "Coherent"."""
    n = re.sub(r"\s*\(The\)\s*$", "", str(name or "")).strip()
    prev = None
    while n != prev:
        prev = n
        n = re.sub(r",?\s+(?:Inc\.?|Incorporated|Corp\.?|Corporation|Company|Co\.?|plc|Ltd\.?|"
                   r"N\.V\.|S\.A\.)$", "", n, flags=re.I).strip()
    return n or str(name or "")


_GENERIC = set("""international technology technologies group holdings american general united
national first digital western resources services pharmaceuticals pharmaceutical energy
financial systems industries global capital brands health bank trust paper""".split())


def _about(title: str, sym: str, name: str) -> bool:
    """The headline names the company (its name, a distinctive word of it, or the ticker)."""
    low = title.lower()
    if name.lower() in low:
        return True
    if len(sym) >= 2 and re.search(r"(?<![A-Za-z]){}(?![A-Za-z])".format(re.escape(sym)), title):
        return True
    return any(len(w) >= 4 and w not in _GENERIC and re.search(r"\b{}\b".format(re.escape(w)), low)
               for w in re.findall(r"[a-z][a-z.&'-]+", name.lower()))


# Headlines that only describe the price move (automated market reports, options
# activity): no reason in them, so they are not given to the AI.
_NO_REASON = re.compile(
    r"\b(?:out|under)performs?\b|\boptions?\b|\b(?:stock|shares?) (?:price )?(?:is |are )?"
    r"(?:up|down|higher|lower|trading|moving|rises?|falls?|drops?|jumps?|slides?|gains?)"
    r"(?: \S+)?(?: today| on \w+day)?\s*$", re.I)


def _headlines(sym: str, name: str, since: datetime, most: int = 4, when: str = "3d",
               newest: bool = True) -> List[Dict]:
    """Recent headlines about the company (Google News search, the last `when`), newest
    first. `newest=False`: the `most` most relevant (Google's order) rather than the newest,
    for a longer window (jobs/movers_52w_post.py: a year)."""
    from . import news
    q = '"{}" (stock OR shares OR {}) when:{}'.format(name, sym, when)
    url = "https://news.google.com/rss/search?" + urlencode(
        {"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    out, seen = [], set()
    for e in news._parse_feed(url, retries=2).entries:
        dt = news._entry_time(e)
        title = news._PUBLISHER_SUFFIX_RE.sub("", news._strip_html(e.get("title", ""))).strip()
        if (not title or (dt and dt < since) or title.lower() in seen
                or not _about(title, sym, name) or _NO_REASON.search(title)):
            continue
        seen.add(title.lower())
        out.append({"title": title, "time": dt, "publisher": (e.get("source") or {}).get("title") or ""})
    if not newest:
        out = out[:most]
    out.sort(key=lambda h: h["time"] or since, reverse=True)
    return out[:most]


def _numbers_ok(text: str, allowed: set) -> bool:
    """Every "x%" in the text is one of the data's % changes (no made-up numbers)."""
    return all(m in allowed for m in re.findall(r"\d+(?:\.\d+)?(?=\s*%)", text))


def _allowed(rows: List[Dict]) -> set:
    out = set()
    for r in rows:
        for k in ("change_pct", "wow_pct", "ytd_pct", "mom_pct", "yoy_pct"):
            v = r.get(k)
            if isinstance(v, (int, float)):
                out |= {"{:.2f}".format(abs(v)), "{:.1f}".format(abs(v)), "{:.0f}".format(abs(v))}
    return out


def _row_line(r: Dict, sector: str) -> str:
    """A stock's line in the AI prompt (1-day movers)."""
    return "### {} | {} | sector: {} | 1 day: {} | 1 week: {} | YTD: {}".format(
        r["symbol"], r["name"], sector or "-", _pct(r.get("change_pct")),
        _pct(r.get("wow_pct")), _pct(r.get("ytd_pct")))


def _ask_ai(groups, as_of: date, prompt_text: str = MOVERS_PROMPT, sectors: Optional[Dict[str, str]] = None,
            who: str = "movers_post", row_line=None, allowed: Optional[set] = None):
    """The AI's pieces ({"hook", "subhook", "why": {symbol: text}, ...}) or None.
    `prompt_text` / `sectors` / `who`: another market's prompt, sector names and log name
    (jobs/set_movers_post.py); `row_line(row, sector)` / `allowed`: another period's stock
    line and the numbers the texts may use (jobs/movers_52w_post.py)."""
    sectors = _SECTOR_TH if sectors is None else sectors
    row_line = row_line or _row_line
    key = config.GEMINI_API_KEY
    if not key:
        print("[{}] GEMINI_API_KEY not set; numbers only".format(who))
        return None
    parts = []
    for title, rows in groups:
        parts.append(title.upper() + ":")
        for r in rows:
            parts.append(row_line(r, sectors.get(r["sector"], r["sector"])))
            parts += ["- [{}{}] {}".format(h["time"].strftime("%b %d %H:%M UTC") if h["time"] else "no date",
                                           ", " + h["publisher"] if h["publisher"] else "", h["title"])
                      for h in r["headlines"]] or ["(no headlines found)"]
        parts.append("")
    prompt = prompt_text.format(
        date=as_of.strftime("%A %d %B %Y"), lang=config.AI_SOCIAL_LANG,
        icons=", ".join(ai._ICONS), stocks="\n".join(parts))
    rows = [r for _, g in groups for r in g]
    allowed = _allowed(rows) if allowed is None else allowed
    for attempt in (1, 2):
        out, model = ai._ask(key, prompt)
        raw = ai._social_in_lang(key, model, out.get("social", out)) if isinstance(out, dict) else None
        if not isinstance(raw, dict):
            print("[{}] AI attempt {}: no answer".format(who, attempt))
            continue

        def line(k):
            s = ai._social_line(raw.get(k))
            if s and not _numbers_ok(s, allowed):
                print("[{}] {} dropped (a % not in the data): {}".format(who, k, s[:80]))
                return ""
            return s
        hook = line("hook")
        if not hook or not ai._lang_ok(hook):
            print("[{}] AI attempt {}: no usable hook".format(who, attempt))
            continue
        why = {}
        syms = {r["symbol"] for r in rows if r["headlines"]}  # a reason needs headlines
        for m in raw.get("movers") or []:
            if isinstance(m, dict) and str(m.get("symbol") or "").strip().upper() in syms:
                text = ai._social_line(m.get("why"))
                if text and ai._lang_ok(text):
                    why[str(m["symbol"]).strip().upper()] = text
        return {"hook": hook, "hook_icon": ai._ICONS.get(str(raw.get("hook_icon") or "").strip().lower(), "\U0001f525"),
                "subhook": line("subhook"), "takeaway": line("takeaway"),
                "question": ai._social_line(raw.get("question")), "why": why,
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


def date_line(as_of: date) -> str:
    """'📊 <series> | ปิดตลาด <US session date in Thai>': also how a repeat is spotted."""
    return "{} {} | {} {}".format(_ICON, config.MOVERS_SERIES, _TH_CLOSE, ai.th_date(as_of))


def build_post(movers: Dict, screener: Dict, with_news: bool = True, with_card: bool = True) -> Dict:
    """{"facebook": text, "threads": [parts], "model": ..., "image": card PNG or
    None, "sides": {"gainers" / "losers": the rows posted, with name and sector},
    "pieces": the AI's hook / reasons / takeaway / question / hashtags for the video}
    for movers.json."""
    top = max(1, min(len(ai._NUM_EMOJI), config.MOVERS_POST_TOP))
    info = {r.get("symbol"): r for r in screener.get("all", [])}
    as_of = date.fromisoformat(movers["as_of"])
    since = datetime(as_of.year, as_of.month, as_of.day, tzinfo=timezone.utc) - timedelta(days=1)
    groups, sides = [], {}
    for title, key in ((_TH_UP, "gainers"), (_TH_DOWN, "losers")):
        rows = []
        for r in (movers.get(key) or [])[:top]:
            meta = info.get(r["symbol"]) or {}
            name = _short_name(meta.get("name") or r["symbol"])
            heads = _headlines(r["symbol"], name, since) if with_news else []
            print("[movers_post] {:<5} {:>8}  {} headline(s)  {}".format(
                r["symbol"], _pct(r.get("change_pct")), len(heads), name))
            rows.append(dict(r, name=name, sector=meta.get("sector") or "", headlines=heads))
        if rows:
            groups.append((title.format(len(rows)), rows))
            sides[key] = [{k: v for k, v in r.items() if k != "headlines"} for r in rows]
    if not groups:
        raise RuntimeError("movers.json has no gainers or losers")
    rows = [r for _, g in groups for r in g]

    idx = movers["index"] if "index" in movers else index_close(movers["as_of"])
    got = _ask_ai(groups, as_of, with_index(MOVERS_PROMPT, INDEX_NAME, idx),
                  allowed=_allowed(rows + ([idx] if idx else []))) or {}
    first = {k: g[0] for k, g in zip(("up", "down"), (movers.get("gainers"), movers.get("losers"))) if g}
    if got.get("hook"):
        icon, hook_text, subhook = got["hook_icon"], got["hook"], got.get("subhook") or ""
    elif len(first) == 2:
        icon, subhook = "\U0001f525", _TH_SUBHOOK
        hook_text = _TH_HOOK.format(first["up"]["symbol"], _pct(first["up"]["change_pct"]),
                                    first["down"]["symbol"], _pct(first["down"]["change_pct"]))
    else:
        icon, hook_text, subhook = "\U0001f525", _TH_SUBHOOK, ""
    hook = "{} {}".format(icon, hook_text)
    why = got.get("why") or {}
    takeaway, question = got.get("takeaway") or "", got.get("question") or ""

    def stock(n, r):
        sector = _SECTOR_TH.get(r["sector"], r["sector"])
        head = "{} {} {} | {}{}".format(ai._NUM_EMOJI[n], r["symbol"], _pct(r["change_pct"]),
                                       r["name"], " · " + sector if sector else "")
        stats = "⏱️ {} {} · {} {}".format(
            _TH_WEEK, _pct(r.get("wow_pct")), _TH_YTD, _pct(r.get("ytd_pct")))
        reason = why.get(r["symbol"])
        return [head, stats] + (["↳ " + reason] if reason else [])

    publishers = []
    for r in rows:
        if r["symbol"] in why:
            for h in r["headlines"]:
                if h["publisher"] and h["publisher"] not in publishers:
                    publishers.append(h["publisher"])
    sources = "\U0001f4f0 {}: {}".format(ai._TH_SOURCES, _TH_PRICES + (
        " · {} {}".format(_TH_NEWS, ", ".join(publishers[:4])) if publishers else ""))
    tags = []
    _tags(got.get("hashtags"), 4, tags)
    _tags(str(config.MOVERS_TAGS).split(), 8, tags)
    _tags([g[0]["symbol"] for _, g in groups], 2, tags)
    _tags(got.get("hashtags_en"), 3, tags)
    line = date_line(as_of)
    index = index_line(INDEX_NAME, idx)

    # Facebook: blocks split by "." lines (Facebook drops plain empty lines)
    fb = [hook] + ([subhook] if subhook else []) + [ai._SEP, line] + ([index] if index else [])
    blocks = []  # the same stock blocks for the Threads replies
    for title, g in groups:
        emoji = _UP if g[0]["change_pct"] > 0 else _DOWN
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
    fb += [ai._SEP, "\U0001f514 " + ai._TH_FOLLOW, "⚠️ " + _TH_DISCLAIMER, sources]
    if tags:
        fb += [ai._SEP, " ".join(tags)]

    # Threads: the moves in the main post, the reasons in the replies
    topic = ai.topic_tag(config.MOVERS_THREADS_TOPIC)
    moves = ["{} {}".format(_UP if g[0]["change_pct"] > 0 else _DOWN,
                            " | ".join("{} {}".format(r["symbol"], _pct(r["change_pct"])) for r in g))
             for _, g in groups]
    tail = ["", "\U0001f447 " + _TH_MORE] + ([topic] if topic else tags[:1])
    head = [line] + ([index] if index else [])
    main = "\n".join([hook] + ([subhook] if subhook else []) + [""] + head + [""] + moves + tail)
    if ai._tlen(main) > ai._THREADS_MAX:
        main = ai._cut("\n".join([hook, ""] + head + [""] + moves + tail), ai._THREADS_MAX)
    last = "\n".join(end + ["", "\U0001f514 " + ai._TH_OUTRO, "⚠️ " + _TH_DISCLAIMER, sources]).strip()
    blocks.append(ai.tag_line(ai._cut(last, ai._THREADS_MAX), ([topic] if topic else []) + tags))
    card = post_card.movers_card(config.MOVERS_SERIES, card_date(as_of, INDEX_NAME, idx),
                                 hook_text, groups, _TH_PRICES) if with_card else None
    pieces = {"hook": hook_text, "subhook": subhook, "why": why, "takeaway": takeaway, "question": question,
              "hashtags": got.get("hashtags") or [], "hashtags_en": got.get("hashtags_en") or [],
              "model": got.get("model")}
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks),
            "model": got.get("model"), "reasons": len(why), "image": card, "sides": sides, "pieces": pieces,
            "index": idx}


def save(path: str, movers: Dict, post: Dict) -> None:
    """Write movers.json's session with the posted rows (names, sectors), the S&P 500's
    close and the AI's pieces, for jobs/movers_video.py."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(dict(movers, **post["sides"], index=post["index"], post=post["pieces"]),
                                      ensure_ascii=False, indent=2), encoding="utf-8")
    print("[movers_post] saved the movers to {}".format(path))


def _check(movers: Dict) -> Optional[str]:
    """Why movers.json can't be posted, or None."""
    if not movers.get("as_of") or not (movers.get("gainers") or movers.get("losers")):
        return "data/movers.json has no movers"
    as_of = date.fromisoformat(movers["as_of"])
    try:
        made = datetime.strptime(str(movers.get("generated_at")), "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
    except ValueError:
        return "data/movers.json has no generated_at"
    # 21:00 UTC: after the US close (16:00 New York) in summer and winter time
    if made < datetime(as_of.year, as_of.month, as_of.day, 21, tzinfo=timezone.utc):
        return "data/movers.json was saved during the {} session (at {}), not after the close".format(
            as_of, movers["generated_at"])
    if datetime.now(timezone.utc).date() - as_of > timedelta(days=5):
        return "data/movers.json is from {}; has the daily run failed?".format(as_of)
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true",
                    help="post even if this session's post is already up")
    ap.add_argument("--save", metavar="FILE", help="write the movers and the AI's pieces (for the video)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        movers = json.loads(config.MOVERS_JSON.read_text(encoding="utf-8"))
        screener = json.loads(config.SCREENER_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("[movers_post] can't read the data: {}".format(exc))
        return 1
    problem = _check(movers)
    if problem:
        print("[movers_post] {}; nothing posted".format(problem))
        return 1
    line = date_line(date.fromisoformat(movers["as_of"]))
    movers["index"] = index_close(movers["as_of"])
    print("[movers_post] session {} vs {} ({} stocks; {})".format(
        movers["as_of"], movers.get("prev_date"), movers.get("count_total"),
        index_text(INDEX_NAME, movers["index"]) or "no S&P 500 close"))

    todo, failed = [], False
    if not args.dry_run:
        todo, failed = fb_post.platforms(args.force, line)
        if not todo:
            print("[movers_post] nothing to post")
            return 1 if failed else 0

    try:
        post = build_post(movers, screener)
    except (RuntimeError, ValueError, KeyError) as exc:
        print("[movers_post] can't write the post: {}".format(exc))
        return 1
    print("[movers_post] {} reasons from the news ({})".format(
        post["reasons"], post["model"] or "no AI: numbers only"))
    print("[movers_post] image: {}".format(post["image"] or "none (text only)"))
    if args.save:
        save(args.save, movers, post)
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    return 1 if fb_post.publish(todo, post["facebook"], post["threads"], post["model"],
                                image=post["image"]) or failed else 0


if __name__ == "__main__":
    sys.exit(main())
