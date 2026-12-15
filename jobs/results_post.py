"""Results posts to the Facebook Page and Threads: each large US company that has just
reported its quarterly results, one a run (the follow-up of its earnings preview).

Run by .github/workflows/results_post.yml, started by an Upstash QStash schedule. Each
run posts the next company that isn't up yet; nothing once all are up.

The companies (day_list): S&P 500 stocks (the symbols of data/screener.json) worth at
least EARNINGS_MIN_CAP billion dollars whose report time (Yahoo's live quote
"earningsTimestamp", which keeps the last report's time for days after it) is in the
last RESULTS_HOURS hours, the largest by market value first, at most RESULTS_MAX for
one report day. A company is posted once Yahoo's EPS record has the reported quarter
(the one that ended at most DAYS_TO_REPORT days before the report); until then it is
left for a later run.

The post (jobs/stock_post.py with its `rep`): the stock post (price, valuation,
fundamentals, news) with the results first: EPS against the analysts' estimate, the
quarter's revenue and profit, the share price since the report (a pre / after-market
price when that is the latest) and the EPS record. Its date line:
"📢 <RESULTS_SERIES> <TICKER> | ไตรมาสสิ้นสุด <date>": a company whose line is in one of
the last SEEN posts is up.

Usage:
    python -m jobs.results_post --dry-run                 # the next results post, only print it
    python -m jobs.results_post --ticker CRM --dry-run    # this company (it reported in the last 7 days)
"""
import argparse
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from . import config, fb_post
from . import earnings_post as ep, stock_post as sp

WHO = "results_post"
SEEN = 30            # repeat check: the last 30 posts on each platform
TICKER_DAYS = 7      # --ticker: a report this many days back still counts


def _us_day(at: datetime):
    """The report's US (New York) date."""
    import pandas as pd
    return pd.Timestamp(at).tz_convert("America/New_York").date()


def day_list(now: datetime, hours: int) -> Optional[List[Dict]]:
    """The companies that reported in the last `hours` hours: [{"symbol", "name", "cap",
    "at" (Yahoo's report time), "date" (its US date), "quote"}], the largest first, at
    most RESULTS_MAX per report day; None when Yahoo gives no quotes."""
    syms = ep._symbols()
    quotes = ep._quotes(syms) if syms else {}
    if not quotes:
        print("[{}] Yahoo gave no quotes".format(WHO))
        return None
    rows = []
    for sym, q in quotes.items():
        cap, ts = q.get("marketCap"), q.get("earningsTimestamp")
        if not isinstance(cap, (int, float)) or not isinstance(ts, (int, float)):
            continue
        at = datetime.fromtimestamp(ts, timezone.utc)
        if cap >= config.EARNINGS_MIN_CAP * 1e9 and now - timedelta(hours=hours) <= at <= now:
            rows.append({"symbol": sym, "name": q.get("longName") or q.get("shortName") or sym,
                         "cap": float(cap), "at": at, "date": _us_day(at), "quote": q})
    rows.sort(key=lambda r: (-r["cap"], -len(r["symbol"])))   # GOOGL before GOOG
    out, names, per_day = [], set(), {}
    for r in rows:
        if r["name"] in names or per_day.get(r["date"], 0) >= config.RESULTS_MAX:
            continue
        names.add(r["name"])
        per_day[r["date"]] = per_day.get(r["date"], 0) + 1
        out.append(r)
    print("[{}] {} compan{} worth ${}B+ reported in the last {} hours: {}".format(
        WHO, len(out), "y" if len(out) == 1 else "ies", config.EARNINGS_MIN_CAP, hours,
        ", ".join("{} ({})".format(r["symbol"], r["date"]) for r in out) or "none"))
    return out


def ticker_row(ticker: str, now: datetime) -> Optional[Dict]:
    """A day_list row of this company when it reported in the last TICKER_DAYS days, else None."""
    sym = ticker.strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-=^]{0,14}", sym):
        print("[{}] not a ticker: {!r}".format(WHO, ticker))
        return None
    q = ep._quotes([sym]).get(sym) or {}
    ts = q.get("earningsTimestamp")
    at = datetime.fromtimestamp(ts, timezone.utc) if isinstance(ts, (int, float)) else None
    if not at or not now - timedelta(days=TICKER_DAYS) <= at <= now:
        print("[{}] {}: no report in the last {} days (Yahoo: {})".format(WHO, sym, TICKER_DAYS, at))
        return None
    return {"symbol": sym, "name": q.get("longName") or sym, "cap": q.get("marketCap") or 0,
            "at": at, "date": _us_day(at), "quote": q}


def _tell_video(sym: str) -> None:
    """The workflow's video step makes this company's video (GITHUB_OUTPUT)."""
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("video={}\n".format(sym))


def reported_quarter(sym: str, day) -> Optional[object]:
    """The end of the quarter the report on `day` covers when Yahoo's EPS record has it
    (it updates hours, sometimes a day, after the results), else None."""
    s = sp._summary(sym, "earningsHistory")
    ends = []
    for h in (s.get("earningsHistory") or {}).get("history") or []:
        q = sp._raw(h.get("quarter"))
        if isinstance(q, (int, float)) and sp._raw(h.get("epsActual")) is not None \
                and sp._raw(h.get("epsEstimate")) is not None:
            ends.append(datetime.fromtimestamp(q, timezone.utc).date())
    end = max(ends) if ends else None
    if end and 0 <= (day - end).days <= ep.DAYS_TO_REPORT:
        return end
    return None


def post_next(rows: List[Dict], args) -> int:
    """Post the results of the first company of `rows` that isn't up yet and is in
    Yahoo's EPS record (a dry run: the first one). Its exit code; 0 when there is none."""
    up, tried, waiting = 0, 0, 0
    for r in rows:
        sym = r["symbol"]
        end = reported_quarter(sym, r["date"])
        if not end:
            print("[{}] {}: Yahoo's EPS record doesn't have the {} report yet; a later run".format(
                WHO, sym, r["date"]))
            waiting += 1
            continue
        line = sp.results_line(sym, end)
        todo, failed = [], False
        if not args.dry_run:
            todo, failed = fb_post.platforms(args.force, line, limit=SEEN)
            if not todo:
                if failed:   # can't tell whether it is up: no risk of posting it twice
                    print("[{}] {}: the repeat check failed; nothing posted".format(WHO, sym))
                    return 1
                up += 1
                continue
        tried += 1
        try:
            post = sp.build_post(sym, with_ai=not args.no_ai, rep={"date": r["date"], "at": r["at"],
                                                                   "quote": r["quote"]})
        except (RuntimeError, ValueError, KeyError, IndexError) as exc:
            print("[{}] can't write {}'s results: {}; the next company".format(WHO, sym, exc))
            continue
        if post["line"] != line:   # Yahoo's record changed in between: the repeat check was on another line
            print("[{}] {}: its quarter changed while writing; the next run".format(WHO, sym))
            continue
        print("[{}] {} written by {} | image: {}".format(WHO, sym, post["model"] or "no AI", post["image"] or "none"))
        if args.dry_run:
            fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
            _tell_video(sym)
            return 0
        bad = fb_post.publish(todo, post["facebook"], post["threads"], post["model"], image=post["image"])
        _tell_video(sym)
        return 1 if bad or failed else 0
    print("[{}] nothing to post ({} up, {} not in Yahoo's record yet)".format(WHO, up, waiting))
    return 1 if tried else 0   # 1: a company was ready, but no post could be made


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ticker", help="this company instead (it reported in the last {} days)".format(TICKER_DAYS))
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true", help="post even if it is already up")
    ap.add_argument("--no-ai", action="store_true", help="numbers only (no Gemini)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    now = datetime.now(timezone.utc)
    if args.ticker:
        row = ticker_row(args.ticker, now)
        if not row:
            return 1
        rows = [row]
    else:
        rows = day_list(now, config.RESULTS_HOURS)
        if rows is None:
            return 1
    return post_next(rows, args)


if __name__ == "__main__":
    sys.exit(main())
