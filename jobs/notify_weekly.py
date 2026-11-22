"""Weekly movers email: S&P 500 top gainers / losers over the past week.

Ranks every constituent by its 1-week % change (latest close vs the close on
or before 7 days earlier -- the same "WoW" rule as the daily email and the
website's Movers tab) and emails the top / bottom MOVERS_COUNT. Each row also
shows MoM, YoY and YTD % for context.

Price data comes from the performance dataset the daily pipeline stores in
Redis (read-only here -- nothing is written back). If Redis is unavailable or
the dataset is stale, closes are re-fetched from Yahoo instead.

Usage:
    python -m jobs.notify_weekly          # send email
    python -m jobs.notify_weekly --dry    # render data/email_weekly_preview.html only
    python -m jobs.notify_weekly --fetch  # ignore Redis, fetch closes from Yahoo
"""
import html
import sys
from typing import Dict, List, Optional

import pandas as pd

from . import config
from . import fetch_data
from . import performance
from . import redis_store
from .notify import (_fmt, _load, _pct_cell, fundamentals_cells, fundamentals_heads,
                     send_email)

# Treat the Redis dataset as stale if its last date is older than this.
MAX_AGE_DAYS = 5

PREVIEW_HTML = config.DATA_DIR / "email_weekly_preview.html"

_CONTEXT_PERIODS = [
    ("mom_pct", "% MoM", "mom"),
    ("yoy_pct", "% YoY", "yoy"),
    ("ytd_pct", "% YTD", "ytd"),
]


def _load_from_redis() -> Optional[Dict]:
    """Read the performance dataset (meta + chunks) from Redis, read-only."""
    if not redis_store.is_configured():
        print("[weekly] Redis not configured.")
        return None
    try:
        meta = redis_store.get_json(performance.META_KEY)
        if not meta or not meta.get("dates"):
            print("[weekly] Redis performance dataset missing.")
            return None
        age = (pd.Timestamp.utcnow().tz_localize(None).normalize()
               - pd.Timestamp(meta["as_of"])).days
        if age > MAX_AGE_DAYS:
            print("[weekly] Redis dataset is stale (as_of {}, {} days old).".format(
                meta["as_of"], age))
            return None
        closes: Dict[str, List] = {}
        for i in range(int(meta.get("chunks", 0))):
            closes.update(redis_store.get_json(performance.CHUNK_KEY.format(i)) or {})
    except Exception as exc:  # noqa: BLE001
        print("[weekly] Redis read failed: {}".format(exc))
        return None
    if not closes:
        return None
    print("[weekly] Loaded {} symbols from Redis (as_of {}).".format(len(closes), meta["as_of"]))
    return {"generated_at": meta.get("generated_at"), "dates": meta["dates"], "closes": closes}


def _load_from_yahoo() -> Optional[Dict]:
    tickers = fetch_data.get_sp500_tickers()
    print("[weekly] Fetching daily closes for {} symbols from Yahoo...".format(len(tickers)))
    return performance.build_payload(tickers)


def build_weekly(payload: Dict, count: int) -> Dict:
    """Top / bottom `count` stocks by 1-week % change."""
    dates = payload["dates"]
    refs = performance._reference_indexes(dates)
    week_idx = refs.get("wow")
    rows = []
    if week_idx is not None and week_idx < len(dates) - 1:
        for sym, closes in payload["closes"].items():
            last, base = closes[-1], closes[week_idx]
            change = performance._pct(last, base)
            if change is None:
                continue
            row = {"symbol": sym, "price": round(last, 2),
                   "week_ago_close": round(base, 2), "week_pct": change}
            for key, _label, ref in _CONTEXT_PERIODS:
                idx = refs.get(ref)
                row[key] = performance._pct(last, closes[idx]) if idx is not None else None
            rows.append(row)
    rows.sort(key=lambda r: r["week_pct"], reverse=True)
    return {
        "as_of": dates[-1],
        "week_start": dates[week_idx] if week_idx is not None else None,
        "reference_dates": {k: (dates[i] if i is not None else None) for k, i in refs.items()},
        "count_total": len(rows),
        "gainers": [r for r in rows if r["week_pct"] > 0][:count],
        "losers": [r for r in reversed(rows) if r["week_pct"] < 0][:count],
    }


def _table(title: str, rows: List[Dict], info: Dict, week_start: str, ref_dates: Dict) -> str:
    block = ["<h3>{}</h3>".format(title)]
    if not rows:
        block.append("<p>No stocks in this group this week.</p>")
        return "".join(block)
    block.append("<table border='1' cellpadding='6' cellspacing='0' "
                 "style='border-collapse:collapse;font-family:Arial;font-size:13px'>")
    heads = "".join("<th title='vs close of {}'>{}</th>".format(
        html.escape(str(ref_dates.get(ref) or "-")), label) for _, label, ref in _CONTEXT_PERIODS)
    block.append(
        "<tr style='background:#f0f0f0'><th>#</th><th>Symbol</th><th>Name</th><th>Sector</th>"
        "<th>% Week</th>{}<th>Close ({})</th><th>Price</th>{}</tr>".format(
            heads, html.escape(week_start or "-"), fundamentals_heads()))
    for i, r in enumerate(rows, 1):
        meta = info.get(r["symbol"]) or {}
        block.append(
            "<tr><td style='text-align:right'>{}</td><td>{}</td><td>{}</td><td>{}</td>"
            "{}{}<td style='text-align:right'>{}</td><td style='text-align:right'>{}</td>{}</tr>".format(
                i,
                html.escape(r["symbol"]),
                html.escape(str(meta.get("name") or "")),
                html.escape(str(meta.get("sector") or "")),
                _pct_cell(r["week_pct"], bold=True),
                "".join(_pct_cell(r.get(key)) for key, _, _ in _CONTEXT_PERIODS),
                _fmt(r["week_ago_close"]),
                _fmt(r["price"]),
                fundamentals_cells(meta.get("fundamentals")),
            ))
    block.append("</table>")
    return "".join(block)


def build_html(weekly: Dict, screener: Dict) -> str:
    info = {r.get("symbol"): r for r in screener.get("all", [])}
    ref_dates = weekly.get("reference_dates") or {}
    refs_text = " &middot; ".join(
        "{} vs {}".format(label.replace("% ", ""), html.escape(str(ref_dates[ref])))
        for _, label, ref in _CONTEXT_PERIODS if ref_dates.get(ref))
    week_start = weekly.get("week_start") or ""
    parts = [
        "<h2>S&amp;P 500 Weekly Movers</h2>",
        "<p style='color:#666;font-size:12px'>1-week change: close {} vs {} "
        "&middot; {} stocks compared</p>".format(
            html.escape(str(weekly.get("as_of") or "-")), html.escape(week_start or "-"),
            weekly.get("count_total", 0)),
    ]
    if refs_text:
        parts.append("<p style='color:#666;font-size:12px'>{}</p>".format(refs_text))
    parts.append(_table("Most Change % This Week (Top Gainers)",
                        weekly.get("gainers", []), info, week_start, ref_dates))
    parts.append(_table("Worst Change % This Week (Top Losers)",
                        weekly.get("losers", []), info, week_start, ref_dates))
    return ("<html><body style='font-family:Arial,sans-serif'>"
            + "".join(parts) + "</body></html>")


def main(argv: List[str]) -> None:
    config.ensure_dirs()
    payload = None if "--fetch" in argv else _load_from_redis()
    if payload is None:
        payload = _load_from_yahoo()
    if payload is None or len(payload.get("dates", [])) < 2:
        raise SystemExit("[weekly] no price data available; aborting.")

    weekly = build_weekly(payload, config.MOVERS_COUNT)
    print("[weekly] {} vs {}: {} gainers, {} losers ({} compared)".format(
        weekly["as_of"], weekly["week_start"], len(weekly["gainers"]),
        len(weekly["losers"]), weekly["count_total"]))
    body = build_html(weekly, _load(config.SCREENER_JSON))

    if "--dry" in argv:
        PREVIEW_HTML.write_text(body, encoding="utf-8")
        print("[weekly] Dry run -> {}".format(PREVIEW_HTML))
        return
    send_email(body, subject="S&P 500 Weekly Movers ({} to {})".format(
        weekly["week_start"], weekly["as_of"]))


if __name__ == "__main__":
    main(sys.argv[1:])
