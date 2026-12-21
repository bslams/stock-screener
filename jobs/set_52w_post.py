"""Post the SET100 stocks that rose and fell the most over 52 weeks (latest close vs the close
52 weeks before) to the Facebook Page, Threads and Instagram, each with its 52-week high / low
and a short reason from its Thai headlines of the year.

Run by .github/workflows/set_52w_post.yml (started by an Upstash QStash schedule, Sunday
14:00 Thai time), the same template as the S&P 500 52-week movers post (jobs/movers_52w_post.py):
  - reads the daily closes of the SET100 (2 years) that the daily run keeps in Redis
    (jobs/set_prices.py: SET_52W_SYMBOLS when set, else the 100 largest SET stocks by market cap
    without REITs / funds and little traded stocks); straight from Yahoo (about 100 requests, a
    minute) when Redis has none or they are older than 5 days, or with --fetch. It ranks them by
    their 52-week % change. Each row also has the 52-week high and low (of the daily closes), how
    far the price is from them, and the 1-week and year-to-date change. Stocks listed less than
    52 weeks ago are left out. Sectors come from Yahoo (10 requests).
  - looks up each mover's headlines of the past year (Google News Thailand, by ticker and Thai
    company name, the most relevant ones),
  - asks Gemini for the hook, a one-line reason per stock (only from those headlines), a summary,
    a question and hashtags (jobs/movers_post.py's checks). All prices and % changes come from
    Yahoo, never from the AI. Without Gemini (no key / no answer) the post goes up with the
    numbers only.
  - draws the movers card (jobs/post_card.py, prices in baht; skipped when Chrome is missing),
  - posts it with jobs/fb_post.py (Facebook: one photo post; Threads: a main post with the moves
    and the image, replies with the reasons; Instagram: the card with the post as its caption,
    skipped while INSTAGRAM_USER_ID is empty or without the card).

The post's date line is the latest SET session's date ("📊 <series> | ปิดตลาด <date>"), so each
week (Friday's close) is posted once; a second run finds the post and skips. It refuses prices
read before the session was over (16:40 Thai time) or older than 5 days (exit 1).

--save writes the movers and the AI's pieces for jobs/set_52w_video.py, so the video tells the
post's numbers and reasons.

Usage:
    python -m jobs.set_52w_post            # write the post and publish it
    python -m jobs.set_52w_post --dry-run  # only print it
    python -m jobs.set_52w_post --force    # publish even if this week's post is up
    python -m jobs.set_52w_post --fetch    # prices from Yahoo, not Redis
    python -m jobs.set_52w_post --dry-run --save out/set_52w.json
"""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

import requests

from . import ai_news as ai, config, fb_post, post_card
from . import movers_52w_post as wp
from . import movers_post as mp
from . import set_movers_post as smp
from . import set_prices as setp

WHO = "set_52w_post"
TH_TZ = smp.TH_TZ
_TH_CLOSED_AT = "ปิด {:,.2f} บาท"                          # "closed at x baht"
_TH_RANGE = "กรอบ 52 สัปดาห์ {:,.2f} – {:,.2f} บาท"         # "52-week range low - high baht"
_TH_HOOK = "{} {} นำหุ้น SET100 ที่ขึ้นมากที่สุดรอบ 52 สัปดาห์ ขณะที่ {} {} ลงมากที่สุด"  # "<A> <+x%> leads ..., <B> <-y%> fell the most"
_TH_SUBHOOK = "หุ้นใน SET100 ที่ปรับตัวขึ้นและลงมากที่สุดในรอบ 1 ปี"   # "the SET100 stocks that rose and fell the most in a year"

SET_52W_PROMPT = """You write a social media post about the SET100 stocks (the 100 largest stocks of
the Stock Exchange of Thailand) that rose and fell the most over the last 52 weeks (the close of
{date} vs the close 52 weeks earlier), for Thai retail investors.
Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{
  "hook": "first line, max ~12 words: the most striking move or pattern of the year in the data
           below (e.g. several energy stocks halving, a big bank leading, one sector everywhere);
           true and backed by the data or headlines - no clickbait",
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
  "hashtags_en": ["#1 to #3 English hashtags for this post's themes, no spaces, e.g. #ThaiBanks #Energy"]
}}}}
"movers": every stock listed below, same tickers.
The headlines are from the past year, in Thai or English. A headline counts for "why" only when it
is about that company, fits the direction of its 52-week move (a stock that fell is not explained by
good news) and names a cause: results, guidance, a dividend, a deal, a project, a regulator's
decision, an analyst's rating change, news about its industry or about Thailand's economy that
touches it. A headline that only says the stock rose / fell / is hot / hit a high or low (e.g.
"หุ้น X พุ่ง 5%") or only gives a technical view is NOT a reason: then "why" is "". Say no more than
the headlines (no causes or numbers they don't give); don't repeat the stock's % change (it is
shown already).
Write "why" fully in {lang}; English only for names, tickers and well-known terms.
Numbers in hook / subhook / takeaway: only the % changes given below, written exactly the same way
(e.g. "174.53%", never rounded or "over 170%").
A stock's sector is only the one given below (don't put a stock in another sector's group).
Keep tickers in English as given (PTT, not PTT.BK); no emoji in the texts (they are added); no
engagement bait ("like / share / type 1 if..."); no "buy" / "sell" or price targets.

{stocks}
"""


# --- Data ----------------------------------------------------------------------
def fetch_movers(top: int, fetch: bool = False) -> Dict:
    """This week's SET100 52-week movers (movers_52w_post.build_movers' rows) with names, Thai
    names and sectors: the SET100 prices the daily run keeps in Redis (jobs/set_prices.py), else
    straight from Yahoo (also with fetch). Raises when neither has them."""
    from . import markets
    session, crumb = markets._yahoo_session()
    payload = None if fetch else setp.load()
    if payload is None:
        payload = setp.build(session, crumb)
    movers = wp.build_movers(payload, top)
    info = payload.get("stocks") or {}
    for kind in ("gainers", "losers"):
        rows = []
        for r in movers.get(kind) or []:
            s = info.get(r["symbol"]) or {}
            ysym = s.get("yahoo") or r["symbol"] + ".BK"
            rows.append(dict(r, yahoo=ysym, name=s.get("name") or r["symbol"],
                             name_th=s.get("name_th") or "", market_cap=s.get("market_cap"),
                             sector=smp._sector(session, crumb, ysym) if session and crumb else ""))
        movers[kind] = rows
    movers["universe"] = payload.get("universe") or "market_cap"
    return movers


def check(movers: Dict) -> Optional[str]:
    """Why the movers can't be posted, or None."""
    if not movers.get("as_of") or not (movers.get("gainers") or movers.get("losers")):
        return "no 52-week gainers or losers"
    as_of = date.fromisoformat(movers["as_of"])
    try:
        made = datetime.strptime(str(movers.get("generated_at")), "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
    except ValueError:
        return "the price data has no generated_at"
    if made < datetime.combine(as_of, smp.SESSION_END, TH_TZ):
        return "the prices were read during the {} session (at {}), not after the close".format(
            as_of, movers["generated_at"])
    if datetime.now(TH_TZ).date() - as_of > timedelta(days=5):
        return "the latest SET prices are from {}; has Yahoo stopped updating them?".format(as_of)
    return None


def save(path: str, movers: Dict) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(movers, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[{}] saved the movers to {}".format(WHO, path))


def get_movers(path: Optional[str] = None) -> Dict:
    """The movers --save wrote at `path` (the same run's), else read the prices now."""
    got = wp.load(path)
    if got:
        print("[{}] movers of {} from {}".format(WHO, got.get("as_of"), path))
        return got
    if path:
        print("[{}] no saved movers at {}; reading the prices".format(WHO, path))
    return fetch_movers(top_n())


# --- Post ----------------------------------------------------------------------
def top_n() -> int:
    return max(1, min(len(ai._NUM_EMOJI), config.SET_52W_TOP))


def date_line(as_of: date) -> str:
    """'📊 <series> | ปิดตลาด <SET session date in Thai>': also how a repeat is spotted."""
    return "{} {} | {} {}".format(mp._ICON, config.SET_52W_SERIES, mp._TH_CLOSE, ai.th_date(as_of))


def _row_line(r: Dict, sector: str) -> str:
    """A stock's line in the AI prompt."""
    return ("### {} | {}{} | sector: {} | 52 weeks: {} | close {:.2f} baht | 52-week high {:.2f} "
            "({} from it) | 52-week low {:.2f} ({} above it) | 1 week: {} | YTD: {}").format(
        r["symbol"], r["name"], " ({})".format(r["name_th"]) if r.get("name_th") else "", sector or "-",
        mp._pct(r["change_pct"]), r["price"], r["high_52w"], mp._pct(r.get("from_high_pct")), r["low_52w"],
        mp._pct(r.get("from_low_pct")), mp._pct(r.get("wow_pct")), mp._pct(r.get("ytd_pct")))


def range_lines(r: Dict) -> List[str]:
    """The stock's close, 52-week range (baht) and where it is in it."""
    if r.get("from_high_pct") is not None and r["from_high_pct"] >= 0:
        where = wp._TH_AT_HIGH
    elif r.get("from_low_pct") is not None and r["from_low_pct"] <= 0:
        where = wp._TH_AT_LOW
    else:
        where = "{} {} · {} {}".format(wp._TH_FROM_HIGH, mp._pct(r.get("from_high_pct")),
                                       wp._TH_FROM_LOW, mp._pct(r.get("from_low_pct")))
    return ["⏱️ {} · {}".format(_TH_CLOSED_AT.format(r["price"]), _TH_RANGE.format(r["low_52w"], r["high_52w"])),
            "\U0001f4cd " + where]


def build_post(movers: Dict, with_news: bool = True, with_card: bool = True) -> Dict:
    """{"facebook": text, "threads": [parts], "model", "reasons", "image": card PNG or None,
    "pieces": the AI's hook / reasons / takeaway / question / hashtags for the video}."""
    top = top_n()
    as_of = date.fromisoformat(movers["as_of"])
    since = datetime(as_of.year, as_of.month, as_of.day, tzinfo=TH_TZ) - timedelta(weeks=wp.WEEKS)
    groups, cards = [], []
    for title, card_title, key in ((wp._TH_UP, wp._TH_CARD_UP, "gainers"), (wp._TH_DOWN, wp._TH_CARD_DOWN, "losers")):
        rows = []
        for r in (movers.get(key) or [])[:top]:
            heads = smp._headlines(r, since, most=6, when="1y", newest=False) if with_news else []
            print("[{}] {:<7} {:>9}  {} headline(s)  {}".format(
                WHO, r["symbol"], mp._pct(r.get("change_pct")), len(heads), r["name"]))
            rows.append(dict(r, sector=r.get("sector") or "", headlines=heads))
        if rows:
            groups.append((title.format(len(rows)), rows))
            cards.append((card_title.format(len(rows)), rows))
    if not groups:
        raise RuntimeError("no 52-week gainers or losers")
    rows = [r for _, g in groups for r in g]

    got = mp._ask_ai(groups, as_of, SET_52W_PROMPT, smp._SECTOR_TH, WHO, row_line=_row_line,
                     allowed=wp.allowed(rows)) or {}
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
        sector = smp._SECTOR_TH.get(r["sector"], r["sector"])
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
    mp._tags(str(config.SET_52W_TAGS).split(), 8, tags)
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
    topic = ai.topic_tag(config.SET_52W_THREADS_TOPIC)
    moves = ["{} {}".format(mp._UP if g[0]["change_pct"] > 0 else mp._DOWN,
                            " | ".join("{} {}".format(r["symbol"], mp._pct(r["change_pct"])) for r in g))
             for _, g in groups]
    tail = ["", "\U0001f447 " + wp._TH_MORE] + ([topic] if topic else tags[:1])
    main = "\n".join([hook] + ([subhook] if subhook else []) + ["", line, ""] + moves + tail)
    if ai._tlen(main) > ai._THREADS_MAX:
        main = ai._cut("\n".join([hook, "", line, ""] + moves + tail), ai._THREADS_MAX)
    last = "\n".join(end + ["", "\U0001f514 " + ai._TH_OUTRO, "⚠️ " + mp._TH_DISCLAIMER, sources]).strip()
    blocks.append(ai.tag_line(ai._cut(last, ai._THREADS_MAX), ([topic] if topic else []) + tags))
    card = post_card.movers_card(config.SET_52W_SERIES, wp.date_text(as_of), hook_text, cards,
                                 mp._TH_PRICES, smp.PRICE_FMT) if with_card else None
    pieces = {"hook": got.get("hook") or "", "subhook": subhook, "why": why, "takeaway": takeaway,
              "question": question, "hashtags": got.get("hashtags") or [],
              "hashtags_en": got.get("hashtags_en") or [], "model": got.get("model")}
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks),
            "model": got.get("model"), "reasons": len(why), "image": card, "pieces": pieces}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true", help="post even if this week's post is already up")
    ap.add_argument("--save", metavar="FILE", help="write the movers and the AI's pieces (for the video)")
    ap.add_argument("--fetch", action="store_true", help="prices from Yahoo, not the Redis dataset")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        movers = fetch_movers(top_n(), args.fetch)
    except (RuntimeError, ValueError, KeyError, requests.RequestException) as exc:
        print("[{}] can't read the SET movers: {}".format(WHO, exc))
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
