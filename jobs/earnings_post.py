"""Earnings previews to the Facebook Page and Threads: each large US company that
reports tonight, one an hour.

Run by .github/workflows/earnings_post.yml, started by an Upstash QStash schedule
Monday to Friday, every hour from 09:00 to 15:00 Thai time. Each run posts the
preview of the next of today's companies that isn't up yet; nothing once all are up.
The run that posts the day's first preview (none of today's was up before it) tells
the workflow (GITHUB_OUTPUT "video=<TICKER>"), whose next step makes that company's
short video (jobs/earnings_video.py: Reel, Story, TikTok).

Today's companies (day_list): S&P 500 stocks (the symbols of data/screener.json)
worth at least EARNINGS_MIN_CAP billion dollars whose report date (Yahoo's live
quote) is today: the US date, the same as the Thai date of the run, as in the 19:00
"tonight" post (jobs/tonight_post.py). Before the US open is about 19:30 to 20:30
Thai time tonight, after the close about 04:00 tomorrow morning. One per company
(GOOGL, not also GOOG), the largest by market value first, at most EARNINGS_MAX
(7: 09:00 to 15:00); the rest of the day's are not posted. Companies reporting on
other days are left to their own day.

The preview (jobs/stock_post.py with its `nxt`): the stock post (price, valuation,
fundamentals, news) with the report first: its day, the analysts' EPS / revenue
averages for the quarter and EPS against the estimate in the last 4 reported
quarters. The company's date is checked again with Yahoo (calendarEvents): one
whose report has moved to another day is skipped. Its date line:
"📅 <EARNINGS_SERIES> <TICKER> | ประกาศงบ <date>": a company whose line is in one of
the last SEEN posts is up.

Usage:
    python -m jobs.earnings_post --dry-run                    # today's next preview, only print it
    python -m jobs.earnings_post --date 2026-12-09 --dry-run  # as the run of that (Thai) day
    python -m jobs.earnings_post --ticker ORCL --dry-run      # this company (it must report that day)
"""
import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from . import config, fb_post, markets
from . import outlook_post as op, stock_post as sp

WHO = "earnings_post"
SEEN = 30   # repeat check: the last 30 posts on each platform (a day's previews and the others)


def _symbols() -> List[str]:
    """The S&P 500 symbols of data/screener.json (its age doesn't matter here)."""
    try:
        data = json.loads(Path(config.SCREENER_JSON).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("[{}] screener.json: {}".format(WHO, exc))
        return []
    return sorted({r["symbol"] for r in data.get("all") or [] if r.get("symbol")})


def _quotes(syms: List[str]) -> Dict[str, Dict]:
    quotes: Dict[str, Dict] = {}
    for _ in range(2):   # Yahoo's crumb fails now and then: once more
        sess, crumb = markets._yahoo_session()
        for i in range(0, len(syms), 250):
            quotes.update(markets.fetch_quotes(sess, crumb, syms[i:i + 250]))
        if quotes:
            break
    return quotes


def day_list(day: date) -> Optional[List[Dict]]:
    """Today's companies to preview, [{"symbol", "name", "cap", "date"}] (the module's
    docstring), or None when Yahoo gives no quotes (then nothing is known)."""
    syms = _symbols()
    quotes = _quotes(syms) if syms else {}
    if not quotes:
        print("[{}] Yahoo gave no quotes".format(WHO))
        return None
    rows = []
    for sym, q in quotes.items():
        cap, ts = q.get("marketCap"), q.get("earningsTimestampStart") or q.get("earningsTimestamp")
        if not isinstance(cap, (int, float)) or not isinstance(ts, (int, float)):
            continue
        if cap >= config.EARNINGS_MIN_CAP * 1e9 and datetime.fromtimestamp(ts, timezone.utc).date() == day:
            rows.append({"symbol": sym, "name": q.get("longName") or q.get("shortName") or sym,
                         "cap": float(cap), "date": day})
    rows.sort(key=lambda r: (-r["cap"], -len(r["symbol"])))   # GOOGL before GOOG
    out, names = [], set()
    for r in rows:
        if r["name"] not in names:
            names.add(r["name"])
            out.append(r)
    keep = out[:config.EARNINGS_MAX]
    print("[{}] {} compan{} worth ${}B+ report on {}: {}{}".format(
        WHO, len(out), "y" if len(out) == 1 else "ies", config.EARNINGS_MIN_CAP, day,
        ", ".join("{} ${:.0f}B".format(r["symbol"], r["cap"] / 1e9) for r in keep) or "none",
        " (and {} more, past EARNINGS_MAX {}: not posted)".format(len(out) - len(keep), config.EARNINGS_MAX)
        if len(out) > len(keep) else ""))
    return keep


def report_of(sym: str, day: date) -> Optional[Dict]:
    """sp.next_report of the company when Yahoo still has its report on `day`, else
    None (logged)."""
    try:
        nxt = sp.next_report(sym)
    except Exception as exc:  # noqa: BLE001 - Yahoo failures: the next company
        print("[{}] {}: Yahoo's report date failed ({}); skipped".format(WHO, sym, type(exc).__name__))
        return None
    if not nxt:
        print("[{}] {}: Yahoo gives no report date; skipped".format(WHO, sym))
        return None
    if nxt["date"] != day:
        print("[{}] {}: its report is on {}, not {}; skipped".format(WHO, sym, nxt["date"], day))
        return None
    print("[{}] {}: reports {}{}".format(WHO, sym, nxt["date"], " (Yahoo's estimate)" if nxt["estimate"] else ""))
    return nxt


# A headline that says the results are out ("earnings beat by $2.27", "Q1 EPS of $37.51
# beats estimates", "sales rise 7.2% ... in first quarter", "rises premarket after Q1
# beat"), and one still waiting for them ("set to report earnings Tuesday", "will it
# beat estimates?", "what to expect"), which doesn't count.
_MOVED = (r"(?:of|rises?|rose|falls?|fell|jumps?|jumped|climbs?|climbed|grows?|grew|surges?|surged|"
          r"soars?|soared|drops?|dropped|slips?|slipped|sinks?|sank|declines?|declined|"
          r"increases?|increased|up|down)\b")
_OUT = re.compile(
    r"\b(?:beats?|tops?|topped|miss(?:es|ed)?|exceed(?:s|ed)?|surpass(?:es|ed)?|falls? short of|in line with)\b"
    r".{0,40}\b(?:estimates?|expectations|forecasts?|consensus|views?)\b|"
    r"\b(?:earnings|eps|profit|revenue|sales|results?)\s+(?:beat|miss|top)|"
    r"\b(?:beats?|tops?|miss(?:es|ed)?)\s+on\b|"
    r"\b(?:reports?|reported|posts?|posted|delivers?|delivered)\b.{0,40}"
    r"\b(?:results|earnings|profit|loss|revenue|sales|eps)\b|"
    r"\bafter\s+(?:q[1-4]|quarterly|earnings|results)\b|"
    # a quarter's figure that moved or has a value ("Q3 revenue falls 20%", "Q1 EPS of $37.51",
    # "sales rise 7.2% ... in first quarter"), not "Q1 earnings this week"
    r"\b(?:q[1-4]|(?:first|second|third|fourth)[ -]quarter)\b.{0,40}\b(?:eps|profit|earnings|revenue|sales)\s+"
    + _MOVED + r"|"
    r"\b(?:eps|profit|earnings|revenue|sales)\s+" + _MOVED
    + r".{0,40}\b(?:q[1-4]|(?:first|second|third|fourth)[ -]quarter)\b",
    re.I)
_WAIT = re.compile(
    r"\b(?:to report|set to|will|expected|expect|expects|preview|previews|ahead of|what to watch|"
    r"what to expect|could|may|might|likely|on deck|scheduled|upcoming|due|before)\b|\?", re.I)
DAYS_TO_REPORT = 75   # a quarter Yahoo lists ending this close to the report day is the reported one


def results_out(sym: str, nxt: Dict, now: Optional[datetime] = None) -> Optional[str]:
    """Why the company's results for this report are already out (a preview would come too
    late), or None: Yahoo's report time has passed; Yahoo lists the quarter being reported;
    or a headline since the day before the report says so (Yahoo updates its own two
    hours or days after the results: AZO's came at 05:00 UTC, Yahoo's time 13:30)."""
    now = now or datetime.now(timezone.utc)
    if nxt.get("at") and now >= nxt["at"]:
        return "Yahoo's report time {:%H:%M} UTC has passed".format(nxt["at"])
    s = sp._summary(sym, "price,earningsHistory")
    for h in (s.get("earningsHistory") or {}).get("history") or []:
        q, actual = sp._raw(h.get("quarter")), sp._raw(h.get("epsActual"))
        if isinstance(q, (int, float)) and actual is not None:
            end = datetime.fromtimestamp(q, timezone.utc).date()
            if (nxt["date"] - end).days <= DAYS_TO_REPORT:
                return "Yahoo lists EPS for the quarter ending {}".format(end)
    price = s.get("price") or {}
    since = datetime.combine(nxt["date"], datetime.min.time(), timezone.utc) - timedelta(hours=12)
    for h in sp._headlines({"symbol": sym, "name": price.get("longName") or price.get("shortName") or sym},
                           most=40, every=True):
        if h["time"] and h["time"] >= since and _OUT.search(h["title"]) and not _WAIT.search(h["title"]):
            return "headline: {} ({})".format(h["title"], h["publisher"])
    return None


def _tell_video(sym: str) -> None:
    """The workflow's video step makes this company's video (GITHUB_OUTPUT)."""
    print("[{}] the day's first preview: {} gets the video".format(WHO, sym))
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("video={}\n".format(sym))


def post_next(syms: List[str], day: date, args) -> int:
    """Post the preview of the first company of `syms` that isn't up yet (a dry run:
    the first one). Its exit code; 0 when all are up or there is none."""
    up, tried = 0, 0
    for sym in syms:
        nxt = report_of(sym, day)
        if not nxt:
            continue
        line = sp.preview_line({"symbol": sym}, nxt)
        todo, failed = [], False
        if not args.dry_run:
            todo, failed = fb_post.platforms(args.force, line, limit=SEEN)
            if not todo:
                if failed:   # can't tell whether it is up: no risk of posting it twice
                    print("[{}] {}: the repeat check failed; nothing posted".format(WHO, sym))
                    return 1
                up += 1
                continue
        why = None if args.force else results_out(sym, nxt)
        if why:   # a "before the report" post after the report: the next company
            print("[{}] {}: its results are out ({}); too late for a preview, skipped".format(WHO, sym, why))
            continue
        tried += 1
        try:
            post = sp.build_post(sym, with_ai=not args.no_ai, nxt=nxt)
        except (RuntimeError, ValueError, KeyError) as exc:
            print("[{}] can't write {}'s preview: {}; the next company".format(WHO, sym, exc))
            continue
        print("[{}] {} written by {} | image: {}".format(WHO, sym, post["model"] or "no AI",
                                                        post["image"] or "none"))
        if args.dry_run:
            fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
            if not up:
                _tell_video(sym)
            return 0
        code = 1 if fb_post.publish(todo, post["facebook"], post["threads"], post["model"],
                                    image=post["image"]) or failed else 0
        if not up and code == 0:
            _tell_video(sym)
        return code
    if up:
        print("[{}] {} of today's previews are up; nothing left to post".format(WHO, up))
        return 0
    print("[{}] no preview to post today".format(WHO))
    return 1 if tried else 0   # 1: the day's companies were there, but no post could be made


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ticker", help="preview this company instead (it must report that day)")
    ap.add_argument("--date", help="the run's day (Thai date, YYYY-MM-DD); default: today")
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true",
                    help="post even if it is already up or its results are out")
    ap.add_argument("--no-ai", action="store_true", help="numbers only (no Gemini)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    day = date.fromisoformat(args.date) if args.date else datetime.now(op.TH_TZ).date()
    print("[{}] {}".format(WHO, day))
    if args.ticker:
        sym = args.ticker.strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-=^]{0,14}", sym):
            print("[{}] not a ticker: {!r}".format(WHO, args.ticker))
            return 1
        if not report_of(sym, day):
            return 1
        return post_next([sym], day, args)
    rows = day_list(day)
    if rows is None:
        return 1
    return post_next([r["symbol"] for r in rows], day, args)


if __name__ == "__main__":
    sys.exit(main())
