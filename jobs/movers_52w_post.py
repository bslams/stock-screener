"""Post the S&P 500 stocks that rose and fell the most over 52 weeks (latest close vs
the close 52 weeks before) to the Facebook Page, Threads and Instagram, each with its 52-week
high / low and a short reason from its headlines of the year.

Run by .github/workflows/movers_52w_post.yml (started by an Upstash QStash schedule,
Saturday 14:00 Thai time), the same template as the daily movers post (jobs/movers_post.py):
  - reads the daily closes of every S&P 500 stock (the performance dataset the daily run
    stores in Upstash Redis; Yahoo when Redis is unavailable or stale), and ranks them by
    their 52-week % change. Each row also has the 52-week high and low (of the daily
    closes), how far the price is from them, and the 1-week and year-to-date change.
    Stocks listed less than 52 weeks ago are left out.
  - looks up each mover's headlines of the past year (Google News search by company
    name, the most relevant ones),
  - asks Gemini for the hook, a one-line reason per stock (only from those headlines), a
    summary, a question and hashtags. All prices and % changes come from the data, never
    from the AI. Without Gemini (no key / no answer) the post goes up with the numbers only.
  - draws the movers card (jobs/post_card.py; skipped when Chrome is missing),
  - posts it with jobs/fb_post.py (Facebook: one photo post; Threads: a main post with the
    moves and the image, replies with the reasons; Instagram: the card with the post as its
    caption, skipped while INSTAGRAM_USER_ID is empty or without the card).

The post's date line is the latest US session's date ("📊 <series> | ปิดตลาด <date>"), so
each week (Friday's close) is posted once; a second run finds the post and skips. It
refuses prices saved before the US close or older than 5 days (exit 1).

--save writes the movers and the AI's pieces for jobs/movers_52w_video.py, so the video
tells the post's numbers and reasons.

Usage:
    python -m jobs.movers_52w_post            # write the post and publish it
    python -m jobs.movers_52w_post --dry-run  # only print it
    python -m jobs.movers_52w_post --force    # publish even if this week's post is up
    python -m jobs.movers_52w_post --fetch    # prices from Yahoo, not Redis
    python -m jobs.movers_52w_post --dry-run --save out/movers_52w.json
"""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from . import ai_news as ai, config, fb_post, post_card
from . import movers_post as mp

WHO = "movers_52w_post"
WEEKS = 52
_TH_UP = "ขึ้นมากที่สุดรอบ 52 สัปดาห์ {} อันดับ"          # "top {n} gainers over 52 weeks"
_TH_DOWN = "ลงมากที่สุดรอบ 52 สัปดาห์ {} อันดับ"          # "top {n} losers over 52 weeks"
_TH_CARD_UP, _TH_CARD_DOWN = "ขึ้นมากสุด {} อันดับ", "ลงมากสุด {} อันดับ"   # the card's column titles
_TH_VS = "เทียบ 52 สัปดาห์ก่อน"                           # "vs 52 weeks earlier"
_TH_CLOSED_AT = "ปิด ${:,.2f}"                            # "closed at $x"
_TH_RANGE = "กรอบ 52 สัปดาห์ ${:,.2f} – ${:,.2f}"          # "52-week range $low - $high"
_TH_FROM_HIGH = "ห่างจุดสูงสุด"                           # "from the (52-week) high"
_TH_AT_HIGH = "ยืนที่จุดสูงสุด 52 สัปดาห์"                  # "at its 52-week high"
_TH_FROM_LOW = "เหนือจุดต่ำสุด"                            # "above the (52-week) low"
_TH_AT_LOW = "ยืนที่จุดต่ำสุด 52 สัปดาห์"                   # "at its 52-week low"
_TH_HOOK = "{} {} นำหุ้นที่ขึ้นมากที่สุดรอบ 52 สัปดาห์ ขณะที่ {} {} ลงมากที่สุด"  # "<A> <+x%> leads ..., <B> <-y%> fell the most"
_TH_SUBHOOK = "หุ้นใน S&P 500 ที่ปรับตัวขึ้นและลงมากที่สุดในรอบ 1 ปี"   # "the S&P 500 stocks that rose and fell the most in a year"
_TH_MORE = "ที่มาของการขึ้นลงแต่ละหุ้น อยู่ในเธรดด้านล่าง"           # "what drove each one, in the thread below"

MOVERS_52W_PROMPT = """You write a social media post about the S&P 500 stocks that rose and fell
the most over the last 52 weeks (the close of {date} vs the close 52 weeks earlier), for Thai
retail investors. Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{
  "hook": "first line, max ~12 words: the most striking move or pattern of the year in the data
           below (e.g. several chip stocks doubling, a household name halving, one sector
           everywhere); true and backed by the data or headlines - no clickbait",
  "hook_icon": "one of: {icons}",
  "subhook": "second line, max ~14 words: why an ordinary investor should care",
  "movers": [{{"symbol": "the ticker as given",
               "why": "max ~16 words: what drove its move over the year, ONLY from its headlines
                       below; empty string when no headline clearly explains this move"}}],
  "takeaway": "one short sentence tying the year's moves together (e.g. which sectors or themes
               led or lagged), only from the data and headlines",
  "question": "one specific question that is easy to answer in a few words, asking readers'
               opinion or experience about these moves; not about buying or selling",
  "hashtags": ["#2 to #4 hashtags in {lang}, no spaces, for this post's themes"],
  "hashtags_en": ["#1 to #3 English hashtags for this post's themes, no spaces, e.g. #Semiconductors #AI"]
}}}}
"movers": every stock listed below, same tickers.
The headlines are from the past year. A headline counts for "why" only when it is about that
company, fits the direction of its 52-week move (a stock that fell is not explained by good news)
and names a cause: results, guidance, a deal, a product, a regulator's decision, an analyst's
rating change, news about its industry. A headline that only says the stock rose / fell /
outperformed / hit a high or low is NOT a reason: then "why" is "". Say no more than the headlines
(no causes or numbers they don't give); don't repeat the stock's % change (it is shown already).
Write "why" fully in {lang}; English only for names, tickers and well-known terms such as AI or FDA.
Numbers in hook / subhook / takeaway: only the % changes given below, written the same way.
A stock's sector is only the one given below (don't put a stock in another sector's group).
Keep tickers and company names in English; no emoji in the texts (they are added); no
engagement bait ("like / share / type 1 if..."); no "buy" / "sell" or price targets.

{stocks}
"""


# --- Data ----------------------------------------------------------------------
def load_prices(fetch: bool = False) -> Optional[Dict]:
    """The daily closes of every S&P 500 stock ({"generated_at", "dates", "closes"}): the
    performance dataset in Redis (read-only), else from Yahoo; None when neither has them."""
    from . import notify_weekly
    payload = None if fetch else notify_weekly._load_from_redis()
    return payload or notify_weekly._load_from_yahoo()


def build_movers(payload: Dict, top: int) -> Dict:
    """The top / bottom `top` stocks by 52-week % change: {"as_of", "base_date",
    "generated_at", "count_total", "gainers", "losers"}; each row {"symbol", "price",
    "base_close", "change_pct" (52 weeks), "high_52w", "low_52w", "from_high_pct",
    "from_low_pct", "wow_pct", "ytd_pct"}."""
    from . import performance as perf
    dates = payload["dates"]
    if len(dates) < 2:
        raise RuntimeError("the price data has no dates")
    last = pd.Timestamp(dates[-1])
    base = perf._index_on_or_before(dates, (last - pd.DateOffset(weeks=WEEKS)).strftime("%Y-%m-%d"))
    if base is None:
        raise RuntimeError("the price data starts less than 52 weeks before {}".format(dates[-1]))
    refs = perf._reference_indexes(dates)
    rows = []
    for sym, closes in payload["closes"].items():
        now, then = closes[-1], closes[base]
        change = perf._pct(now, then)   # None for a stock listed within the 52 weeks
        window = [c for c in closes[base:] if c is not None]
        if change is None or not window:
            continue
        high, low = max(window), min(window)
        row = {"symbol": sym, "price": round(now, 2), "base_close": round(then, 2), "change_pct": change,
               "high_52w": round(high, 2), "low_52w": round(low, 2),
               "from_high_pct": perf._pct(now, high), "from_low_pct": perf._pct(now, low)}
        for k in ("wow", "ytd"):
            idx = refs.get(k)
            row[k + "_pct"] = perf._pct(now, closes[idx]) if idx is not None else None
        rows.append(row)
    rows.sort(key=lambda r: r["change_pct"], reverse=True)
    return {"generated_at": payload.get("generated_at"), "as_of": dates[-1], "base_date": dates[base],
            "count_total": len(rows),
            "gainers": [r for r in rows if r["change_pct"] > 0][:top],
            "losers": [r for r in reversed(rows) if r["change_pct"] < 0][:top]}


def add_names(movers: Dict) -> Dict:
    """The movers with each stock's short name and sector (data/screener.json)."""
    try:
        info = {r.get("symbol"): r for r in
                json.loads(config.SCREENER_JSON.read_text(encoding="utf-8")).get("all", [])}
    except (OSError, ValueError) as exc:
        print("[{}] no names and sectors ({}): tickers only".format(WHO, exc))
        info = {}
    for kind in ("gainers", "losers"):
        movers[kind] = [dict(r, name=mp._short_name((info.get(r["symbol"]) or {}).get("name") or r["symbol"]),
                             sector=(info.get(r["symbol"]) or {}).get("sector") or "")
                        for r in movers.get(kind) or []]
    return movers


def fetch_movers(fetch: bool = False) -> Dict:
    """This week's 52-week movers with names and sectors. Raises when there are no prices."""
    payload = load_prices(fetch)
    if not payload:
        raise RuntimeError("no price data (Redis and Yahoo)")
    return add_names(build_movers(payload, top_n()))


def check(movers: Dict) -> Optional[str]:
    """Why the movers can't be posted, or None."""
    if not movers.get("as_of") or not (movers.get("gainers") or movers.get("losers")):
        return "no 52-week gainers or losers"
    as_of = date.fromisoformat(movers["as_of"])
    try:
        made = datetime.strptime(str(movers.get("generated_at")), "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
    except ValueError:
        return "the price data has no generated_at"
    # 21:00 UTC: after the US close (16:00 New York) in summer and winter time
    if made < datetime(as_of.year, as_of.month, as_of.day, 21, tzinfo=timezone.utc):
        return "the prices were saved during the {} session (at {}), not after the close".format(
            as_of, movers["generated_at"])
    if datetime.now(timezone.utc).date() - as_of > timedelta(days=5):
        return "the latest prices are from {}; has the daily run failed?".format(as_of)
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


def get_movers(path: Optional[str] = None, fetch: bool = False) -> Dict:
    """The movers --save wrote at `path` (the same run's), else read now."""
    got = load(path)
    if got:
        print("[{}] movers of {} from {}".format(WHO, got.get("as_of"), path))
        return got
    if path:
        print("[{}] no saved movers at {}; reading the prices".format(WHO, path))
    return fetch_movers(fetch)


# --- Post ----------------------------------------------------------------------
def top_n() -> int:
    return max(1, min(len(ai._NUM_EMOJI), config.MOVERS_52W_TOP))


def date_line(as_of: date) -> str:
    """'📊 <series> | ปิดตลาด <US session date in Thai>': also how a repeat is spotted."""
    return "{} {} | {} {}".format(mp._ICON, config.MOVERS_52W_SERIES, mp._TH_CLOSE, ai.th_date(as_of))


def date_text(as_of: date) -> str:
    """The card's date: 'ปิดตลาด <date> เทียบ 52 สัปดาห์ก่อน'."""
    return "{} {} {}".format(mp._TH_CLOSE, ai.th_date(as_of), _TH_VS)


def allowed(rows: List[Dict]) -> set:
    """The numbers (before a %) the AI's texts may use."""
    out = set()
    for r in rows:
        for k in ("change_pct", "wow_pct", "ytd_pct", "from_high_pct", "from_low_pct"):
            v = r.get(k)
            if isinstance(v, (int, float)):
                out |= {"{:.2f}".format(abs(v)), "{:.1f}".format(abs(v)), "{:.0f}".format(abs(v))}
    return out


def _row_line(r: Dict, sector: str) -> str:
    """A stock's line in the AI prompt."""
    return ("### {} | {} | sector: {} | 52 weeks: {} | close {:.2f} dollars | 52-week high {:.2f} "
            "({} from it) | 52-week low {:.2f} ({} above it) | 1 week: {} | YTD: {}").format(
        r["symbol"], r["name"], sector or "-", mp._pct(r["change_pct"]), r["price"], r["high_52w"],
        mp._pct(r.get("from_high_pct")), r["low_52w"], mp._pct(r.get("from_low_pct")),
        mp._pct(r.get("wow_pct")), mp._pct(r.get("ytd_pct")))


def range_lines(r: Dict) -> List[str]:
    """The stock's close, 52-week range and where it is in it."""
    if r.get("from_high_pct") is not None and r["from_high_pct"] >= 0:
        where = _TH_AT_HIGH
    elif r.get("from_low_pct") is not None and r["from_low_pct"] <= 0:
        where = _TH_AT_LOW
    else:
        where = "{} {} · {} {}".format(_TH_FROM_HIGH, mp._pct(r.get("from_high_pct")),
                                       _TH_FROM_LOW, mp._pct(r.get("from_low_pct")))
    return ["⏱️ {} · {}".format(_TH_CLOSED_AT.format(r["price"]), _TH_RANGE.format(r["low_52w"], r["high_52w"])),
            "\U0001f4cd " + where]


def build_post(movers: Dict, with_news: bool = True, with_card: bool = True) -> Dict:
    """{"facebook": text, "threads": [parts], "model", "reasons", "image": card PNG or None,
    "pieces": the AI's hook / reasons / takeaway / question / hashtags for the video}."""
    top = top_n()
    as_of = date.fromisoformat(movers["as_of"])
    since = datetime(as_of.year, as_of.month, as_of.day, tzinfo=timezone.utc) - timedelta(weeks=WEEKS)
    groups, cards = [], []
    for title, card_title, key in ((_TH_UP, _TH_CARD_UP, "gainers"), (_TH_DOWN, _TH_CARD_DOWN, "losers")):
        rows = []
        for r in (movers.get(key) or [])[:top]:
            heads = (mp._headlines(r["symbol"], r["name"], since, most=6, when="1y", newest=False)
                     if with_news else [])
            print("[{}] {:<5} {:>9}  {} headline(s)  {}".format(
                WHO, r["symbol"], mp._pct(r.get("change_pct")), len(heads), r["name"]))
            rows.append(dict(r, sector=r.get("sector") or "", headlines=heads))
        if rows:
            groups.append((title.format(len(rows)), rows))
            cards.append((card_title.format(len(rows)), rows))
    if not groups:
        raise RuntimeError("no 52-week gainers or losers")
    rows = [r for _, g in groups for r in g]

    got = mp._ask_ai(groups, as_of, MOVERS_52W_PROMPT, who=WHO, row_line=_row_line, allowed=allowed(rows)) or {}
    first = {k: g[0] for k, g in zip(("up", "down"), (movers.get("gainers"), movers.get("losers"))) if g}
    if got.get("hook"):
        icon, hook_text, subhook = got["hook_icon"], got["hook"], got.get("subhook") or ""
    elif len(first) == 2:
        icon, subhook = "\U0001f525", _TH_SUBHOOK
        hook_text = _TH_HOOK.format(first["up"]["symbol"], mp._pct(first["up"]["change_pct"]),
                                    first["down"]["symbol"], mp._pct(first["down"]["change_pct"]))
    else:
        icon, hook_text, subhook = "\U0001f525", _TH_SUBHOOK, ""
    hook = "{} {}".format(icon, hook_text)
    why = got.get("why") or {}
    takeaway, question = got.get("takeaway") or "", got.get("question") or ""

    def stock(n, r):
        sector = mp._SECTOR_TH.get(r["sector"], r["sector"])
        head = "{} {} {} | {}{}".format(ai._NUM_EMOJI[n], r["symbol"], mp._pct(r["change_pct"]),
                                       r["name"], " · " + sector if sector else "")
        reason = why.get(r["symbol"])
        return [head] + range_lines(r) + (["↳ " + reason] if reason else [])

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
    mp._tags(str(config.MOVERS_52W_TAGS).split(), 8, tags)
    mp._tags([g[0]["symbol"] for _, g in groups], 2, tags)
    mp._tags(got.get("hashtags_en"), 3, tags)
    line = date_line(as_of)

    # Facebook: blocks split by "." lines (Facebook drops plain empty lines)
    fb = [hook] + ([subhook] if subhook else []) + [ai._SEP, line]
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
    topic = ai.topic_tag(config.MOVERS_52W_THREADS_TOPIC)
    moves = ["{} {}".format(mp._UP if g[0]["change_pct"] > 0 else mp._DOWN,
                            " | ".join("{} {}".format(r["symbol"], mp._pct(r["change_pct"])) for r in g))
             for _, g in groups]
    tail = ["", "\U0001f447 " + _TH_MORE] + ([topic] if topic else tags[:1])
    main = "\n".join([hook] + ([subhook] if subhook else []) + ["", line, ""] + moves + tail)
    if ai._tlen(main) > ai._THREADS_MAX:
        main = ai._cut("\n".join([hook, "", line, ""] + moves + tail), ai._THREADS_MAX)
    last = "\n".join(end + ["", "\U0001f514 " + ai._TH_OUTRO, "⚠️ " + mp._TH_DISCLAIMER, sources]).strip()
    blocks.append(ai.tag_line(ai._cut(last, ai._THREADS_MAX), ([topic] if topic else []) + tags))
    card = post_card.movers_card(config.MOVERS_52W_SERIES, date_text(as_of), hook_text, cards,
                                 mp._TH_PRICES) if with_card else None
    pieces = {"hook": got.get("hook") or "", "subhook": subhook, "why": why, "takeaway": takeaway,
              "question": question, "hashtags": got.get("hashtags") or [],
              "hashtags_en": got.get("hashtags_en") or [], "model": got.get("model")}
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks),
            "model": got.get("model"), "reasons": len(why), "image": card, "pieces": pieces}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true", help="post even if this week's post is already up")
    ap.add_argument("--fetch", action="store_true", help="prices from Yahoo, not the Redis dataset")
    ap.add_argument("--save", metavar="FILE", help="write the movers and the AI's pieces (for the video)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        movers = fetch_movers(args.fetch)
    except (RuntimeError, ValueError, KeyError) as exc:
        print("[{}] can't read the movers: {}".format(WHO, exc))
        return 1
    problem = check(movers)
    if problem and not args.dry_run:
        print("[{}] {}; nothing posted".format(WHO, problem))
        return 1
    if problem:
        print("[{}] WARNING: {} (dry run: shown anyway)".format(WHO, problem))
    if args.save:   # the numbers now, so the video has them even when the post fails
        save(args.save, movers)
    line = date_line(date.fromisoformat(movers["as_of"]))
    print("[{}] {} vs {} ({} stocks compared)".format(WHO, movers["as_of"], movers["base_date"],
                                                      movers["count_total"]))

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
