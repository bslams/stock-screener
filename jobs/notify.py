"""Compose and send the daily email, a short briefing in this order:
summary box -> rebound signals -> world markets + macro -> drawdown screener
(top by score + new today) -> daily movers -> top news headlines.
Row counts: EMAIL_SCREENER_TOP / EMAIL_MOVERS_TOP / EMAIL_NEWS_TOP (config).

Reads `data/screener.json`, `data/movers.json`, `data/rebound.json` and `data/news.json` and
sends an HTML email via SMTP. Credentials come from environment variables / GitHub secrets.

Usage:
    python -m jobs.notify          # send email
    python -m jobs.notify --dry    # render HTML to data/email_preview.html only
"""
import sys
import json
import smtplib
import html
import re
import math
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Dict, Optional, Tuple

from . import config

def _load(path) -> Dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _fmt(v, suffix=""):
    return ("{:.2f}".format(v) + suffix) if isinstance(v, (int, float)) else "-"


def _fmt_money(v):
    if not isinstance(v, (int, float)):
        return "-"
    a = abs(v)
    if a >= 1e12:
        return "{:.2f}T".format(v / 1e12)
    if a >= 1e9:
        return "{:.2f}B".format(v / 1e9)
    if a >= 1e6:
        return "{:.1f}M".format(v / 1e6)
    return "{:.0f}".format(v)


def _parse_date(date_str):
    """Parse date string (YYYY-MM-DD format) to datetime object."""
    if not date_str:
        return None
    try:
        return datetime.strptime(str(date_str), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def _calculate_duration(date_str):
    """Calculate duration from a date string (YYYY-MM-DD) to today.

    Returns:
        Formatted string like "1yr 2m 25d", skipping zero values.
        Returns "-" if date_str is invalid.
    """
    peak_date = _parse_date(date_str)
    if not peak_date:
        return "-"

    today = datetime.now().date()

    # Calculate year, month, day differences
    years = 0
    months = 0
    days = 0

    if peak_date >= today:
        return "-"

    # Calculate years
    years = today.year - peak_date.year

    # Calculate months (accounting for year boundary)
    months = today.month - peak_date.month
    if months < 0:
        years -= 1
        months += 12

    # Calculate days
    days = today.day - peak_date.day
    if days < 0:
        months -= 1
        if months < 0:
            years -= 1
            months += 12
        # Get last day of previous month
        if today.month == 1:
            prev_month_days = 31
        else:
            prev_month_last = (today.replace(day=1) - timedelta(days=1))
            prev_month_days = prev_month_last.day
        days += prev_month_days

    # Build result string, skipping zero values
    parts = []
    if years > 0:
        parts.append(f"{years}yr")
    if months > 0:
        parts.append(f"{months}m")
    if days > 0:
        parts.append(f"{days}d")

    return " ".join(parts) if parts else "0d"


STALE_STATEMENT_DAYS = 200   # older than ~2 quarters -> highlighted
EARNINGS_SOON_DAYS = 14      # next report within 2 weeks -> highlighted


def _earnings_cell(f: Optional[Dict]) -> str:
    """<td> with the next earnings date ("~" = Yahoo's estimate); orange when
    it is within EARNINGS_SOON_DAYS (beaten-down stocks often gap on the day)."""
    f = f or {}
    d = f.get("next_earnings")
    parsed = _parse_date(d)
    if not parsed:
        return "<td style='color:#888'>-</td>"
    days = (parsed - datetime.now().date()).days
    title = "Next earnings report in {} day(s); {}".format(
        days, "estimated by Yahoo" if f.get("earnings_estimate") else "confirmed")
    style = "color:#d97706;font-weight:600" if days <= EARNINGS_SOON_DAYS else ""
    return "<td style='{}' title='{}'>{}{}</td>".format(
        style, html.escape(title), "~" if f.get("earnings_estimate") else "", html.escape(d))


def _stmt_cell(f: Optional[Dict]) -> str:
    """<td> with the quarter-end date the current fundamentals come from;
    orange when the latest statement is more than ~6 months old."""
    f = f or {}
    d = f.get("statement_date")
    if not d:
        return "<td style='color:#888'>-</td>"
    age = None
    parsed = _parse_date(d)
    if parsed:
        age = (datetime.now().date() - parsed).days
    title = "Current values: quarter ended {}".format(d)
    if f.get("avg_period"):
        title += "; average: fiscal years {}".format(f["avg_period"].replace("..", " to "))
    style = "color:#d97706;font-weight:600" if age is not None and age > STALE_STATEMENT_DAYS else ""
    return "<td style='{}' title='{}'>{}</td>".format(style, html.escape(title), html.escape(d))


def _cell(m, suffix="", money=False, higher_is_better=None):
    """Render 'current (5y-avg)' for a fundamentals metric dict.

    Args:
        m: metric dict with 'current' and 'avg5' keys
        suffix: suffix to append to formatted values
        money: whether to use money formatting
        higher_is_better: None (no coloring), True (green if current > avg5),
                         False (green if current < avg5)

    Returns:
        HTML string with colored current value and gray avg5 in parentheses.
    """
    m = m or {}
    fmt = _fmt_money if money else (lambda x: _fmt(x, suffix))
    current = m.get("current")
    avg5 = m.get("avg5")

    # Determine color based on comparison
    color = None
    if higher_is_better is not None and isinstance(current, (int, float)) and isinstance(avg5, (int, float)):
        if higher_is_better:
            # For metrics where higher is better (ROE, ROA, profit)
            color = "#080" if current > avg5 else "#c00"
        else:
            # For metrics where lower is better (P/E, D/E)
            color = "#080" if current < avg5 else "#c00"

    if current is None and m.get("note"):
        # e.g. "neg. equity": ROE / D/E are not meaningful for this company.
        return "<span style='color:#888'>{}</span>".format(html.escape(str(m["note"])))
    current_html = fmt(current)
    if color:
        current_html = "<span style='color:{}'>{}</span>".format(color, current_html)

    return "{} <span style='color:#888'>({})</span>".format(
        current_html, fmt(avg5))


# Shared compact table style. Cells don't wrap (dates and "current (5y avg)"
# stay on one line); name / sector cells opt back in with WRAP.
TABLE_OPEN = ("<table border='1' cellpadding='4' cellspacing='0' style='border-collapse:"
              "collapse;font-family:Arial;font-size:12px;white-space:nowrap'>")
WRAP = " style='white-space:normal;min-width:110px'"


def _table_header() -> str:
    """Return the HTML header row for the screener table."""
    return (
        "<tr style='background:#f0f0f0'><th>Symbol</th><th>Name</th><th>Score</th>"
        "<th>Drawdown</th><th>Price</th><th>P/E (5y)</th><th>P/BV (5y)</th>"
        "<th>D/E (5y)</th><th>ROE% (5y)</th><th>FCF yield (5y)</th>"
        "<th>Revenue (5y)</th><th>Net profit (5y)</th><th>Statement</th><th>Earnings</th></tr>"
    )


NEW_BADGE = ("<span style='background:#2962ff;color:#fff;font-size:10px;padding:0 4px;"
             "border-radius:3px;margin-left:4px'>NEW</span>")


def _render_row(m: Dict, f: Dict, new: bool = False) -> str:
    """One screener row; `new` = joined the list since the previous run.
    Hover the score for its rationale, the drawdown for the high and its date."""
    score_val, rationale = score_stock(m, f)
    peak_title = "High {} on {} ({} ago)".format(
        m.get("peak", "-"), m.get("peak_date", "-"), _calculate_duration(m.get("peak_date")))
    return (
        "<tr><td><b>{symbol}</b>{badge}</td><td" + WRAP + ">{name}</td>"
        "<td style='text-align:right'>{score}</td>"
        "<td style='color:#c00;text-align:right' title='{peak_title}'>{dd}%</td>"
        "<td style='text-align:right'>{price}</td>"
        "<td style='text-align:right'>{pe}</td>"
        "<td style='text-align:right'>{pbv}</td>"
        "<td style='text-align:right'>{de}</td>"
        "<td style='text-align:right'>{roe}</td>"
        "<td style='text-align:right'>{fcf}</td>"
        "<td style='text-align:right'>{rev}</td>"
        "<td style='text-align:right'>{np}</td>{stmt}{earn}</tr>"
    ).format(
        symbol=html.escape(str(m.get("symbol", ""))),
        badge=NEW_BADGE if new else "",
        name=html.escape(str(m.get("name", ""))),
        score=format_score_html(score_val, rationale),
        peak_title=html.escape(peak_title),
        dd=m.get("drawdown_pct", ""),
        price=m.get("current", ""),
        pe=_cell(f.get("pe"), higher_is_better=False),
        pbv=_cell(f.get("pbv"), higher_is_better=False),
        de=_cell(f.get("de"), higher_is_better=False),
        roe=_cell(f.get("roe"), "%", higher_is_better=True),
        fcf=_cell(f.get("fcf_yield"), "%", higher_is_better=True),
        rev=_cell(f.get("revenue"), money=True, higher_is_better=True),
        np=_cell(f.get("net_profit"), money=True, higher_is_better=True),
        stmt=_stmt_cell(f),
        earn=_earnings_cell(f),
    )


def _normalize(value, min_v, max_v):
    """Clamp then normalize value to 0..1"""
    try:
        v = float(value)
    except Exception:
        return 0.0
    if math.isnan(v) or math.isinf(v):
        return 0.0
    if v <= min_v:
        return 0.0
    if v >= max_v:
        return 1.0
    return (v - min_v) / (max_v - min_v)


def score_stock(m: Dict, f: Dict) -> Tuple[float, str]:
    """
    Internal heuristic scoring returning (score_0_10, short_rationale).

    We combine several components:
      - fundamentals (ROE, ROA, revenue, net profit): weight 0.5
      - valuation & balance (P/E, P/BV, D/E low is better; free-cash-flow
        yield high is better): weight 0.25
      - drawdown opportunity (bigger drawdown up to a point is more attractive): weight 0.25

    Returns:
        (score, rationale) where score is float 0..10 and rationale is a short text.
    """
    # Safely extract numbers from fundamentals dicts
    def cur(k):
        try:
            v = (f.get(k) or {}).get("current")
            return float(v) if v is not None else None
        except Exception:
            return None

    roe = cur("roe")  # percent
    roa = cur("roa")  # percent
    rev = cur("revenue")  # absolute (money)
    npf = cur("net_profit")  # absolute (money)
    pe = cur("pe")  # absolute
    de = cur("de")  # ratio

    # Fundamentals sub-score (0..1)
    roe_score = _normalize(roe if roe is not None else 0.0, 0.0, 30.0)
    roa_score = _normalize(roa if roa is not None else 0.0, 0.0, 10.0)
    rev_score = 1.0 if (isinstance(rev, (int, float)) and rev > 0) else 0.0
    np_score = 1.0 if (isinstance(npf, (int, float)) and npf > 0) else 0.0
    fundamentals = (0.5 * roe_score + 0.3 * roa_score + 0.1 * rev_score + 0.1 * np_score)

    # Valuation sub-score (0..1): lower PE and lower P/BV better up to some max; D/E lower better
    pe_score = 1.0 - _normalize(pe if pe is not None else 100.0, 5.0, 50.0)
    # P/BV: lower is better; normalize against 0..5 (values >5 considered poor)
    pbv = cur("pbv")
    pbv_score = 1.0 - _normalize(pbv if pbv is not None else 5.0, 0.0, 5.0)
    de_for_norm = de if (isinstance(de, (int, float)) and not math.isnan(de)) else 5.0
    de_score = 1.0 - _normalize(de_for_norm, 0.0, 3.0)
    # FCF yield: 0% (or cash burn / unknown) -> 0, 10%+ -> 1. Cash backs up
    # the profit behind a low P/E (a cheap P/E with no cash is a value trap).
    fcfy = cur("fcf_yield")
    fcf_score = _normalize(fcfy if fcfy is not None else 0.0, 0.0, 10.0)
    # Combine PE, P/BV, D/E and FCF yield with weights (PE heavier)
    valuation = max(0.0, min(1.0, 0.45 * pe_score + 0.25 * pbv_score + 0.1 * de_score
                             + 0.2 * fcf_score))

    # Drawdown: prefer some drawdown as opportunity but penalize extremely large drawdowns
    try:
        dd = float(m.get("drawdown_pct", 0.0))
    except Exception:
        dd = 0.0
    dd_clamped = max(0.0, min(100.0, dd))
    if dd_clamped <= 10:
        dd_score = dd_clamped / 50.0
    elif dd_clamped <= 50:
        dd_score = 0.2 + (dd_clamped - 10) / 40.0 * 0.6
    elif dd_clamped <= 80:
        dd_score = 0.8 + (80 - dd_clamped) / 30.0 * 0.2
    else:
        dd_score = 0.2 * max(0.0, (100.0 - dd_clamped) / 20.0)
    dd_score = max(0.0, min(1.0, dd_score))

    # Combine with weights
    total = 0.50 * fundamentals + 0.25 * valuation + 0.25 * dd_score
    score_0_10 = round(total * 10.0, 1)

    # Short rationale
    rationale_parts = []
    if roe is not None:
        try:
            rationale_parts.append(f"ROE {roe:.0f}%")
        except Exception:
            rationale_parts.append(f"ROE {roe}")
    if pe is not None:
        try:
            rationale_parts.append(f"PE {pe:.0f}")
        except Exception:
            rationale_parts.append(f"PE {pe}")
    rationale_parts.append(f"DD {dd:.0f}%")
    rationale = ", ".join(rationale_parts[:3])

    return float(score_0_10), rationale


def format_score_html(score: float, rationale: str) -> str:
    """Return an HTML fragment for the score with color and tooltip."""
    try:
        s = float(score)
    except Exception:
        s = 0.0
    if s >= 8.0:
        color = "#006400"
    elif s >= 6.0:
        color = "#228B22"
    elif s >= 4.0:
        color = "#DAA520"
    else:
        color = "#c00"
    return "<span title='{}' style='color:{};font-weight:600'>{:.1f}</span>".format(
        html.escape(rationale), color, s)


# Fundamentals columns shared by the screener and movers tables:
# (header, fundamentals key, _cell kwargs).
_FUNDAMENTAL_COLS = [
    ("P/E (5y)", "pe", {"higher_is_better": False}),
    ("P/BV (5y)", "pbv", {"higher_is_better": False}),
    ("D/E (5y)", "de", {"higher_is_better": False}),
    ("ROE% (5y)", "roe", {"suffix": "%", "higher_is_better": True}),
    ("ROA% (5y)", "roa", {"suffix": "%", "higher_is_better": True}),
    ("Revenue (5y)", "revenue", {"money": True, "higher_is_better": True}),
    ("Net Profit (5y)", "net_profit", {"money": True, "higher_is_better": True}),
]


def fundamentals_heads() -> str:
    return "<th>Statement</th>" + "".join(
        "<th>{}</th>".format(label) for label, _, _ in _FUNDAMENTAL_COLS)


def fundamentals_cells(f: Optional[Dict]) -> str:
    """Statement date + 'current (5y avg)' cells for one stock's fundamentals dict."""
    f = f or {}
    return _stmt_cell(f) + "".join(
        "<td style='text-align:right'>{}</td>".format(_cell(f.get(key), **kw))
        for _, key, kw in _FUNDAMENTAL_COLS)


def _desc(text: str) -> str:
    """Short 'what is this table' line under a section heading."""
    return "<p style='color:#555;font-size:12px;margin:2px 0 8px'>{}</p>".format(text)


def _note(text: str) -> str:
    """Small footnote under a table."""
    return "<p style='color:#888;font-size:11px;margin:4px 0 0'>{}</p>".format(text)


def _pct_cell(v, bold=False) -> str:
    """Right-aligned signed % cell, green when up and red when down."""
    if not isinstance(v, (int, float)):
        return "<td style='text-align:right;color:#888'>-</td>"
    color = "#080" if v > 0 else "#c00" if v < 0 else "#444"
    weight = ";font-weight:600" if bold else ""
    return "<td style='text-align:right;color:{}{}'>{:+.2f}%</td>".format(color, weight, v)


# Movers keep valuation, debt and size; ROE / ROA are left to the screener.
_MOVERS_FUND_COLS = [c for c in _FUNDAMENTAL_COLS if c[1] not in ("roe", "roa")]


def _movers_block(title: str, rows, info: Dict) -> str:
    """One 'top gainers / losers' table."""
    block = ["<h3 style='margin:10px 0 4px'>{}</h3>".format(title)]
    if not rows:
        block.append("<p>No stocks in this group today.</p>")
        return "".join(block)
    block.append(TABLE_OPEN)
    block.append(
        "<tr style='background:#f0f0f0'><th>Symbol</th><th>Name</th><th>Sector</th>"
        "<th>1D</th><th>1W</th><th>1M</th><th>YTD</th><th>1Y</th><th>Price</th>"
        "<th>Drawdown</th><th>Statement</th>{}</tr>".format(
            "".join("<th>{}</th>".format(label) for label, _, _ in _MOVERS_FUND_COLS)))
    for r in rows:
        meta = info.get(r.get("symbol")) or {}
        f = meta.get("fundamentals") or {}
        dd = meta.get("drawdown_pct")
        block.append(
            ("<tr><td><b>{symbol}</b></td><td" + WRAP + ">{name}</td><td" + WRAP + ">{sector}</td>"
             "{changes}<td style='text-align:right'>{price}</td>"
             "<td style='text-align:right;color:#888'>{dd}</td>{stmt}{fund}</tr>").format(
                symbol=html.escape(str(r.get("symbol", ""))),
                name=html.escape(str(meta.get("name") or "")),
                sector=html.escape(str(meta.get("sector") or "")),
                changes=_pct_cell(r.get("change_pct"), bold=True) + "".join(
                    _pct_cell(r.get(k)) for k in ("wow_pct", "mom_pct", "ytd_pct", "yoy_pct")),
                price=_fmt(r.get("price")),
                dd="&minus;{:.0f}%".format(dd) if isinstance(dd, (int, float)) and dd > 0 else "-",
                stmt=_stmt_cell(f),
                fund="".join("<td style='text-align:right'>{}</td>".format(_cell(f.get(key), **kw))
                             for _, key, kw in _MOVERS_FUND_COLS),
            ))
    block.append("</table>")
    return "".join(block)


def build_movers_html(movers: Dict, screener: Dict, top: Optional[int] = None) -> str:
    """Top gainers and top losers of the day (`top` rows each)."""
    if not movers:
        return ("<hr><h2>Daily Movers</h2><p style='color:#888'>Movers data unavailable "
                "(data/movers.json not found &mdash; it is written by "
                "<code>python -m jobs.performance</code>).</p>")
    top = top or config.EMAIL_MOVERS_TOP
    info = {r.get("symbol"): r for r in screener.get("all", [])}
    parts = ["<hr><h2>Daily Movers</h2>", _desc(
        "Biggest 1-day moves among {} S&amp;P 500 stocks (close {} vs {}). Drawdown = "
        "below the all-time high.".format(
            movers.get("count_total", 0), html.escape(str(movers.get("as_of") or "-")),
            html.escape(str(movers.get("prev_date") or "-"))))]
    parts.append(_movers_block("Top Gainers", (movers.get("gainers") or [])[:top], info))
    parts.append(_movers_block("Top Losers", (movers.get("losers") or [])[:top], info))
    return "".join(parts)


def _rebound_row(s: Dict, cols: Dict, fund_keys) -> str:
    """One alert row: Date | Symbol | Tier | Close | Below 52w high | RSI | Points |
    Fundamentals score | the fundamentals cells in `fund_keys` order."""
    f = s.get("fundamentals") or {}
    if s.get("tier") == "Strong":
        tier_html = "<b style='color:#080'>Strong</b>"
    else:
        tier_html = html.escape(str(s.get("tier", "")))
    fund_score = "{}/7".format(s.get("fund_score")) if s.get("fund_available", 0) >= 5 else "n/a"
    return (
        "<tr><td>{date}</td><td><b>{sym}</b><br><span style='color:#888;font-size:11px'>"
        "{name}</span></td><td>{tier}</td><td style='text-align:right'>{close}</td>"
        "<td style='text-align:right'>{dd:.0f}%</td>"
        "<td style='text-align:right'>{rsi:.0f}</td><td>{points}</td>"
        "{stmt}<td style='text-align:right'>{score}</td>{fund}</tr>").format(
            date=html.escape(str(s.get("date", ""))),
            sym=html.escape(str(s.get("symbol", ""))),
            name=html.escape(str(s.get("name", ""))),
            tier=tier_html, close=_fmt(s.get("close")),
            dd=s.get("drawdown_pct") or 0, rsi=s.get("rsi") or 0,
            points=html.escape(", ".join(s.get("point_labels") or [])),
            score=fund_score, stmt=_stmt_cell(f),
            fund="".join("<td style='text-align:right'>{}</td>".format(
                _cell(f.get(k), **cols[k][1])) for k in fund_keys))


def build_rebound_html(rebound: Dict) -> str:
    """'Rebound Signals': today's Strong / Good alerts (see jobs/rebound_signals.py)."""
    head = "<hr><h2>Rebound Signals</h2>"
    if not rebound:
        return head + ("<p style='color:#888'>Rebound data unavailable (data/rebound.json "
                       "is written by <code>python -m jobs.performance</code>).</p>")
    plan = rebound.get("plan") or {}
    as_of = html.escape(str(rebound.get("as_of") or "-"))
    parts = [head, _desc(
        "Beaten-down stocks showing a first sign of turning up (&ge; 40% below the "
        "52-week high, RSI &lt; 30, a reversal trigger). <b>Strong</b> = 3+ points; "
        "<b>Good</b> = 2+ points with solid fundamentals. Plan: +{tp}% take profit, "
        "&minus;{sl}% stop-loss, or sell after {hold} days.".format(
            tp=plan.get("take_profit_pct", 30), sl=plan.get("stop_loss_pct", 35),
            hold=plan.get("max_hold_days", 250)))]
    signals = rebound.get("signals") or []
    if not signals:
        parts.append("<p style='font-size:13px'>No new signals at the {} close.</p>".format(as_of))
    else:
        cols = {key: (label, kw) for label, key, kw in _FUNDAMENTAL_COLS}
        lead = ["roe", "net_profit"]          # shown right after the score
        rest = [k for k in cols if k not in lead]
        parts.append(TABLE_OPEN)
        parts.append(
            "<tr style='background:#f0f0f0'><th>Date</th><th>Symbol</th><th>Tier</th>"
            "<th>Close</th><th>Below 52w high</th><th>RSI</th><th>Points</th>"
            "<th>Statement</th><th>Fundamentals</th>{}</tr>".format(
                "".join("<th>{}</th>".format(cols[k][0]) for k in lead + rest)))
        parts += [_rebound_row(s, cols, lead + rest) for s in signals]
        parts.append("</table>")
        if rebound.get("count_alerts", 0) > len(signals):
            parts.append(_note("Showing the top {} of {} alerts.".format(
                len(signals), rebound["count_alerts"])))
    skipped = rebound.get("count_bottoming", 0) - rebound.get("count_alerts", 0)
    parts.append(_note(
        "Points: market selloff &middot; drop &ge; 50% &middot; above its 3-year-ago "
        "price &middot; RSI divergence &middot; selling climax (down day on 3&times; "
        "volume).{} Fundamentals: current (average of the last 4&ndash;5 annual reports).".format(
            " {} more stock(s) signalled but scored too low.".format(skipped)
            if skipped > 0 else "")))
    return "".join(parts)


_CDC_COLORS = {"green": "#00c853", "blue": "#2962ff", "aqua": "#00b8d4", "red": "#ff1744",
               "orange": "#ff9100", "yellow": "#ffd600", "neutral": "#787b86"}
_MARKET_PCTS = [("d1_pct", "1D"), ("wow_pct", "1W"), ("mom_pct", "1M"),
                ("ytd_pct", "YTD"), ("yoy_pct", "1Y"), ("from_ath_pct", "From ATH")]


VIX_FEAR_LEVEL = 25


def _rsi_style(rsi) -> str:
    if not isinstance(rsi, (int, float)):
        return ""
    return ("color:#080;font-weight:600" if rsi <= 30
            else "color:#c00;font-weight:600" if rsi >= 70 else "")


def _cdc_html(zone) -> str:
    return ("<span style='display:inline-block;width:9px;height:9px;background:{}'></span> {}"
            .format(_CDC_COLORS.get(zone, "#787b86"), zone) if zone else "-")


def _market_row(m: Dict) -> str:
    v = m.get("valuation") or {}
    rsi = m.get("rsi")
    rsi_style = _rsi_style(rsi)
    cdc = _cdc_html(m.get("cdc_zone"))
    name = html.escape(str(m.get("name", "")))
    if (m.get("chart_symbol") or m.get("symbol")) != m.get("symbol") or m.get("proxy"):
        name += "<br><span style='color:#888;font-size:11px'>{}</span>".format(
            html.escape(str(m.get("symbol", ""))))
    return (
        "<tr><td>{country}</td><td>{name}</td><td style='text-align:right'>{close}</td>"
        "{pcts}<td style='text-align:right;{rsi_style}'>{rsi}</td>{ema}"
        "<td>{cdc}</td><td style='text-align:right'>{pe}</td>"
        "<td style='text-align:right'>{pb}</td><td style='text-align:right'>{dy}</td></tr>").format(
            country=html.escape(str(m.get("country", ""))), name=name,
            close=_fmt(m.get("close")),
            pcts="".join(_pct_cell(m.get(k), bold=(k == "d1_pct")) for k, _ in _MARKET_PCTS),
            rsi_style=rsi_style, rsi=_fmt(rsi) if rsi is not None else "-",
            ema=_pct_cell(m.get("vs_ema200_pct")), cdc=cdc,
            pe=_fmt(v.get("pe")), pb=_fmt(v.get("pb")),
            dy=_fmt(v.get("div_yield"), "%") if v.get("div_yield") is not None else "-")


def _market_callouts(rows) -> str:
    """One line naming oversold / overbought indices and big daily moves."""
    def num(m, k):
        return m.get(k) if isinstance(m.get(k), (int, float)) else None
    oversold = [m for m in rows if (num(m, "rsi") or 50) <= 30]
    overbought = [m for m in rows if (num(m, "rsi") or 50) >= 70]
    big = [m for m in rows if abs(num(m, "d1_pct") or 0) >= 2]
    bits = []
    if oversold:
        bits.append("<b style='color:#080'>Oversold (RSI &le; 30)</b>: " + ", ".join(
            "{} ({:.0f})".format(html.escape(m["name"]), m["rsi"]) for m in oversold))
    if overbought:
        bits.append("<b style='color:#c00'>Overbought (RSI &ge; 70)</b>: " + ", ".join(
            "{} ({:.0f})".format(html.escape(m["name"]), m["rsi"]) for m in overbought))
    if big:
        bits.append("<b>Moved &ge; 2% today</b>: " + ", ".join(
            "{} ({:+.1f}%)".format(html.escape(m["name"]), m["d1_pct"]) for m in big))
    return "<p style='font-size:13px'>{}</p>".format(" &middot; ".join(bits)) if bits else ""


_BP_KEYS = {"d1_pct", "wow_pct", "mom_pct", "ytd_pct", "yoy_pct"}


def _change_cell(m: Dict, key: str, bold: bool = False) -> str:
    """Macro change, coloured like the market table (green up, red down);
    a yield / the yield curve (change_unit "bp") shows basis points, breadth
    (change_unit "pt") percentage points."""
    unit = m.get("change_unit")
    if unit in ("bp", "pt") and key in _BP_KEYS:
        v = m.get(key.replace("_pct", "_" + unit))
        text = "{:+d} bp" if unit == "bp" else "{:+.1f} pt"
    else:
        v, text = m.get(key), "{:+.2f}%"
    if not isinstance(v, (int, float)):
        return "<td style='text-align:right;color:#888'>-</td>"
    color = "#080" if v > 0 else "#c00" if v < 0 else "#444"
    weight = ";font-weight:600" if bold else ""
    return "<td style='text-align:right;color:{}{}'>{}</td>".format(
        color, weight, text.format(int(v) if "bp" in text else v))


def _range_cell(m: Dict) -> str:
    """52-week low - high, for calculated rows where "% from the high" means nothing."""
    lo, hi = m.get("low_52w"), m.get("high_52w")
    if not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)):
        return "<td style='text-align:right;color:#888'>-</td>"
    return "<td style='text-align:right;color:#888' title='52-week low - high'>{:.2f}% &ndash; {:.2f}%</td>".format(lo, hi)


def _macro_row(m: Dict) -> str:
    rsi = m.get("rsi")
    level = _fmt(m.get("close"), "%" if m.get("change_unit") in ("bp", "pt") else "")
    if m.get("key") == "curve" and isinstance(m.get("close"), (int, float)) and m["close"] < 0:
        level = "<b style='color:#c00'>{}</b> (inverted)".format(level)
    return (
        "<tr><td>{kind}</td><td>{name}</td><td style='text-align:right'>{level}</td>{chg}"
        "<td style='text-align:right;{rsi_style}'>{rsi}</td>{ema}<td>{cdc}</td></tr>").format(
            kind=html.escape(str(m.get("country", ""))),
            name=html.escape(str(m.get("name", ""))), level=level,
            chg="".join(_change_cell(m, k, bold=(k == "d1_pct"))
                        for k in ("d1_pct", "wow_pct", "mom_pct", "ytd_pct", "yoy_pct"))
            + (_range_cell(m) if m.get("derived") else _change_cell(m, "from_52w_high_pct")),
            rsi_style=_rsi_style(rsi), rsi=_fmt(rsi) if rsi is not None else "-",
            ema=_change_cell(m, "vs_ema200_pct"), cdc=_cdc_html(m.get("cdc_zone")))


def build_macro_html(rows) -> str:
    """'Macro' sub-table of World Markets: FX, yields, VIX, commodities,
    bitcoin, the US yield curve and S&P 500 breadth."""
    if not rows:
        return ""
    parts = ["<h3 style='margin:14px 0 2px'>Macro</h3>",
             _desc("Currency, rates, fear, commodities, crypto and market breadth that move Asian "
                   "stocks. Green = up, red = down.")]
    vix = next((m for m in rows if m.get("key") == "vix"), None)
    if vix and isinstance(vix.get("close"), (int, float)) and vix["close"] >= VIX_FEAR_LEVEL:
        parts.append("<p style='font-size:13px'><b style='color:#c00'>VIX {:.1f}</b>: fear is "
                     "high (&ge; {}), a level typical of market selloffs.</p>".format(vix["close"], VIX_FEAR_LEVEL))
    parts.append(TABLE_OPEN)
    parts.append(
        "<tr style='background:#f0f0f0'><th>Type</th><th>Indicator</th><th>Level</th>"
        "<th>1D</th><th>1W</th><th>1M</th><th>YTD</th><th>1Y</th><th>From 52w high</th>"
        "<th>RSI</th><th>vs EMA200</th><th>CDC</th></tr>")
    parts += [_macro_row(m) for m in rows]
    parts.append("</table>")
    notes = []
    if any(m.get("change_unit") == "bp" for m in rows):
        notes.append("Yield and yield-curve changes are in basis points (1 bp = 0.01%).")
    if any(m.get("change_unit") == "pt" for m in rows):
        notes.append("Breadth = % of S&amp;P 500 stocks above their 200-day average; changes in "
                     "percentage points (pt).")
    if any(m.get("derived") for m in rows):
        notes.append("Calculated rows show the 52-week range instead of the distance from the high.")
    if notes:
        parts.append(_note(" ".join(notes)))
    return "".join(parts)


def build_markets_html(markets: Dict) -> str:
    """'World Markets': one row per index (data/markets.json, jobs/markets.py),
    then the Macro table."""
    head = "<hr><h2>World Markets</h2>"
    ok = [m for m in (markets or {}).get("markets", []) if not m.get("error")]
    rows = [m for m in ok if m.get("group") != "macro"]
    macro = [m for m in ok if m.get("group") == "macro"]
    if not rows and not macro:
        return head + ("<p style='color:#888'>Market data unavailable (data/markets.json "
                       "is written by <code>python -m jobs.markets</code>).</p>")
    parts = [head, _desc("Main stock index of each market: price trend, momentum (RSI, "
                         "EMA200, CDC zone) and valuation (P/E, P/BV, dividend yield)."),
             _market_callouts(rows)]
    parts.append(TABLE_OPEN)
    parts.append(
        "<tr style='background:#f0f0f0'><th>Country</th><th>Index</th><th>Close</th>{}"
        "<th>RSI</th><th>vs EMA200</th><th>CDC</th><th>P/E</th><th>P/BV</th>"
        "<th>Div yield</th></tr>".format(
            "".join("<th>{}</th>".format(label) for _, label in _MARKET_PCTS)))
    parts += [_market_row(m) for m in rows]
    parts.append("</table>")
    notes = []
    srcs = ", ".join(html.escape(m["valuation"]["source"])
                     for m in rows if (m.get("valuation") or {}).get("source"))
    if srcs:
        notes.append("Valuation from ETF holdings: " + srcs)
    for m in rows:
        if m.get("saved_days") is not None:
            notes.append("{}: blank cells fill in as daily closes are saved (since {})".format(
                html.escape(m["name"]), html.escape(str(m.get("history_start")))))
        elif m.get("proxy"):
            notes.append("{}: ETF {} (no index history)".format(
                html.escape(m["country"]), html.escape(m["symbol"])))
    if notes:
        parts.append(_note(" &middot; ".join(notes) + "."))
    parts.append(build_macro_html(macro))
    return "".join(parts)


def _site_link(text: str) -> str:
    if not config.SITE_URL:
        return ""
    return " <a href='{}'>{}</a>".format(html.escape(config.SITE_URL, quote=True), text)


def screener_changes(screener: Dict) -> Tuple[Optional[set], list]:
    """(symbols new to the list since the previous run, rows that left it).
    (None, []) when the previous run isn't known."""
    prev = screener.get("previous_matches")
    if prev is None:
        return None, []
    prev = set(prev)
    now = {m.get("symbol") for m in screener.get("matches", [])}
    by_symbol = {r.get("symbol"): r for r in screener.get("all", [])}
    left = [by_symbol.get(sym) or {"symbol": sym} for sym in sorted(prev - now)]
    return now - prev, left


def build_screener_html(screener: Dict, top: Optional[int] = None) -> str:
    """Top `top` stocks by score plus any stock new to the list today."""
    matches = screener.get("matches", [])
    threshold = screener.get("threshold", config.DRAWDOWN_THRESHOLD)
    top = top or config.EMAIL_SCREENER_TOP
    parts = ["<hr><h2>S&amp;P 500 Drawdown Screener</h2>", _desc(
        "{} S&amp;P 500 stocks trading &ge; {:g}% below their all-time high. Score "
        "(0&ndash;10) rates fundamentals, valuation and the size of the drop. "
        "Data as of {}.".format(len(matches), float(threshold),
                                html.escape(str(screener.get("generated_at", "")))))]
    if not matches:
        parts.append("<p style='font-size:13px'>No stocks met the drawdown threshold today.</p>")
        return "".join(parts)

    new, left = screener_changes(screener)
    new = new or set()
    scored = sorted(matches, key=lambda m: score_stock(m, m.get("fundamentals") or {})[0],
                    reverse=True)
    shown = [m for i, m in enumerate(scored) if i < top or m.get("symbol") in new]
    parts.append(TABLE_OPEN)
    parts.append(_table_header())
    parts += [_render_row(m, m.get("fundamentals") or {}, new=m.get("symbol") in new)
              for m in shown]
    parts.append("</table>")
    notes = []
    if len(shown) < len(matches):
        extra = len(shown) - min(top, len(matches))
        notes.append("Top {} by score{} of {}.{}".format(
            top, " + {} new".format(extra) if extra > 0 else "", len(matches),
            _site_link("See the full list")))
    if left:
        notes.append("Left the list: " + ", ".join(
            "{} (now &minus;{:.0f}%)".format(html.escape(str(r["symbol"])), r["drawdown_pct"])
            if isinstance(r.get("drawdown_pct"), (int, float)) else html.escape(str(r["symbol"]))
            for r in left) + ".")
    notes.append("Current = latest quarterly statement (Statement = quarter end; orange = "
                 "over 6 months old) at today's price; (5y) = average of the last 4&ndash;5 "
                 "annual reports. Revenue and net profit = last 12 months. D/E = debt / equity. "
                 "FCF yield = free cash flow / market cap. Earnings = next "
                 "report (~ = estimated; orange = within 2 weeks). "
                 "Green = better than the average, red = worse. P/E is blank "
                 "for loss-makers.")
    parts.append(_note(" ".join(notes)))
    return "".join(parts)


# ---- news: top stories across all sources ---------------------------------

_NEWS_STOP = {"the", "and", "for", "with", "from", "that", "this", "after", "over", "into",
              "stock", "stocks", "shares", "says", "said", "will", "amid", "more", "than",
              "what", "why", "how", "are", "its", "about", "market", "markets",
              "ahead", "wall", "street", "million", "billion", "week", "today", "new",
              "share", "set", "could", "may", "might", "can", "look", "watch", "here", "now",
              "just", "still", "make"}
_NEWS_SHORT = {"ai", "eu", "uk", "ev", "oil", "fed"}  # short words that still name a topic

# Headline words that mean the same thing, so "China warns of retaliation" and
# "Beijing threatens a response" count as the same story.
_NEWS_SYNONYMS = {w: canon for canon, words in {
    "tariff": "tariffs duty duties levy levies",
    "warn": "warns warned warning threat threats threaten threatens threatened",
    "retaliate": "retaliates retaliation retaliatory response respond responds "
                 "countermeasure countermeasures",
    "slam": "slams condemn condemns criticize criticizes criticise criticises blast blasts",
    "pledge": "pledges pledged vow vows vowed promise promises promised",
    "rise": "rises rising rose rally rallies gain gains climb climbs jump jumps surge "
            "surges soar soars rebound rebounds recover recovers recovered recovery comeback "
            "higher advance advances advanced",
    "fall": "falls falling fell drop drops slide slides slump slumps sink sinks tumble "
            "tumbles plunge plunges decline declines lower",
    "undermine": "undermines undermined undermining",
    "cut": "cuts slash slashes",
    "deal": "deals agreement agreements pact",
    "probe": "investigation investigate investigates",
    "china": "chinese beijing",
    "spain": "spanish",
    "japan": "japanese tokyo",
    "bitcoin": "btc",
}.items() for w in words.split()}


def _news_word(w: str) -> str:
    """One headline word in a common form: synonyms -> one word, plurals -> singular."""
    if w.endswith("'s"):
        w = w[:-2]
    if w in _NEWS_SYNONYMS:
        return _NEWS_SYNONYMS[w]
    if len(w) > 4 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    return _NEWS_SYNONYMS.get(w, w)


def _story_title(item: Dict) -> Tuple[str, Optional[str]]:
    """(title, publisher): Google News titles end with ' - Publisher'."""
    title = html.unescape(str(item.get("title") or "")).strip()
    if str(item.get("source", "")).startswith("Google"):
        m = re.match(r"^(.*\S)\s+-\s+([^-]{2,40})$", title)
        if m:
            return m.group(1), m.group(2).strip()
    return title, None


_NEWS_PHRASES = [(re.compile(r"\b" + a + r"\b"), b) for a, b in (
    ("european central bank", "ecb"), ("federal reserve", "fed"), ("bank of japan", "boj"),
    ("bank of england", "boe"), ("artificial intelligence", "ai"))]


def _story_words(title: str) -> set:
    t = title.lower()
    for rx, short in _NEWS_PHRASES:
        t = rx.sub(short, t)
    words = (_news_word(w) for w in re.findall(r"[a-z0-9][a-z0-9'&.-]+", t))
    return {w for w in words if (len(w) > 2 or w in _NEWS_SHORT) and w not in _NEWS_STOP}


def _same_story(a: set, b: set) -> bool:
    """Most of the shorter headline's words appear in the other one (half is
    enough when 4+ words match)."""
    common = len(a & b)
    if not (a and b) or common < 3:
        return False
    return common / min(len(a), len(b)) >= (0.5 if common >= 4 else 0.6)


NEWS_PER_FEED = 3  # safety net so one feed can't fill the whole list
NEWS_PER_THEME = 2  # stories per theme (e.g. "tariff", "nvidia", "ecb")
NEWS_THEME_MIN = 3  # a word in this many stories today is a theme word
# Broad words in many unrelated headlines get a looser limit (None = no limit
# on their own: "trump" = tariffs, Iran, GDP, NATO...). Any two stories sharing
# two theme words ("trump" + "iran") still count as one theme.
_BROAD_THEME = {"trump": None, "ai": 3, "china": 3, "japan": 3, "india": 3, "tech": 3,
                "fed": 3}
# too general to make a theme
_THEME_SKIP = {"rise", "fall", "u.s.", "trade", "global", "world", "investor", "price",
               "report", "data", "year", "day", "economy", "rate", "trading", "trader",
               "asian", "asia", "europe", "european", "week", "month", "investing"}
# promotional press releases, not news ("X Celebrates 8 Years ... 50% Deposit Bonus")
_PROMO_RE = re.compile(r"\b(celebrates|deposit bonus|giveaway|sponsored|press release|"
                       r"publishes (a )?review)\b", re.I)

_CRYPTO_RE = re.compile(r"\b(bitcoin|btc|crypto\w*|ethereum|ether|stablecoins?|solana|xrp|"
                        r"dogecoin|blockchain|tokeni[sz]\w*|defi|binance|coinbase)\b", re.I)
CATEGORY_TAG = {"world": "\U0001f30d World", "crypto": "\u20bf Crypto"}  # stocks: no tag


def story_category(title: str, feed_category: str) -> str:
    """crypto when the headline is about crypto (from any feed: crypto sites
    also run general market stories), world when a world feed carried it,
    else stocks."""
    if _CRYPTO_RE.search(title or ""):
        return "crypto"
    return "world" if feed_category == "world" else "stocks"


def _outlet(feed: str) -> str:
    """'CNBC World' / 'Investing.com Crypto' / 'CNBC Asia' -> the outlet, so one
    newsroom's feeds count as one source when ranking by coverage."""
    return re.sub(r"\s+(World|Crypto|Asia|Europe)$", "", feed or "")


def top_news(news: Dict, n: int, reserve_within: Optional[int] = None,
             per_feed_max: int = NEWS_PER_FEED, by_impact: bool = False,
             mins: Optional[Dict[str, int]] = None) -> list:
    """The `n` biggest stories across every source. Near-duplicate headlines
    are merged into one story; stories are ranked by how many different outlets
    carried them, then by keyword popularity (news.json). At most
    per_feed_max stories from the same feed and NEWS_PER_THEME per theme
    (a word in NEWS_THEME_MIN+ headlines today, e.g. "tariff", or for broad
    words like "trump" a pair of such words); a story left out for its theme
    is listed under the kept story's "related" instead.
    Promotional press releases are skipped.
    At least NEWS_MIN_WORLD world and NEWS_MIN_CRYPTO crypto stories (when
    there are any) are placed within the first `reserve_within` (default n);
    `mins` ({"world": 0, "crypto": 1}) overrides those numbers.
    With by_impact, stories rank by outlets + market impact of the headline
    (jobs/news_rank.rank_key) instead of outlets, then keyword popularity.
    Each: {title, link, links (every outlet's link), sources, popularity, category,
    related [{title, link}]}."""
    sections = news.get("sections") or [
        {"source": "Investing.com", "items": news.get("investing", [])},
        {"source": "Yahoo Finance", "items": news.get("yahoo", [])}]
    items = [it for sec in sections for it in sec.get("items", [])]
    stories = []
    for it in sorted(items, key=lambda x: -(x.get("popularity") or 0)):
        title, publisher = _story_title(it)
        if _PROMO_RE.search(title):
            continue
        source = publisher or _outlet(it.get("source"))
        words = _story_words(title)
        same = next((st for st in stories if _same_story(words, st["words"])), None)
        cat = story_category(title, it.get("category") or "")
        if same:
            if cat != "stocks" and same["category"] == "stocks":
                same["category"] = cat
            # one outlet in other letter case ("kaohoon international" from Google News)
            if source and source.lower() not in [s.lower() for s in same["sources"]]:
                same["sources"].append(source)
            if it.get("link") and it["link"] not in same["links"]:
                same["links"].append(it["link"])
            continue
        stories.append({"title": title, "link": it.get("link") or "", "words": words,
                        "links": [it["link"]] if it.get("link") else [],
                        "feed": it.get("source") or "",
                        "sources": [source] if source else [],
                        "category": cat, "related": [],
                        "popularity": it.get("popularity") or 0})
    if by_impact:
        from .news_rank import rank_key
        stories.sort(key=lambda st: (rank_key(len(st["sources"]), st["title"]), st["popularity"]),
                     reverse=True)
    else:
        stories.sort(key=lambda st: (len(st["sources"]), st["popularity"]), reverse=True)
    freq = {}
    for st in stories:
        for w in st["words"]:
            freq[w] = freq.get(w, 0) + 1
    picked, per_feed, per_theme = [], {}, {}
    for st in stories:
        st["hot"] = {w for w in st["words"] if freq[w] >= NEWS_THEME_MIN and w not in _THEME_SKIP}
        if per_feed.get(st["feed"], 0) >= per_feed_max:
            continue
        # its theme already has its places: fold it into the closest kept story
        full = {w for w in st["hot"]
                if _BROAD_THEME.get(w, NEWS_PER_THEME) is not None and
                per_theme.get(w, 0) >= _BROAD_THEME.get(w, NEWS_PER_THEME)}
        pairs = [p for p in picked if len(st["hot"] & p["hot"]) >= 2]
        if full or len(pairs) >= NEWS_PER_THEME:
            host = max((p for p in picked if p["hot"] & full) if full else pairs,
                       key=lambda p: (len(st["hot"] & p["hot"]), len(st["words"] & p["words"])))
            host["related"].append({"title": st["title"], "link": st["link"]})
            continue
        per_feed[st["feed"]] = per_feed.get(st["feed"], 0) + 1
        for w in st["hot"]:
            per_theme[w] = per_theme.get(w, 0) + 1
        picked.append(st)
    return _reserve(picked, n, n if reserve_within is None else min(reserve_within, n), mins)


def _reserve(ranked: list, n: int, k: int, mins: Optional[Dict[str, int]] = None) -> list:
    """First n of `ranked`, but with the reserved world / crypto stories moved
    up into the first k places (bumping the lowest-ranked others down)."""
    mins = mins or {"world": config.NEWS_MIN_WORLD, "crypto": config.NEWS_MIN_CRYPTO}
    must = []
    for cat, m in mins.items():
        must += [st for st in ranked if st["category"] == cat][:max(m, 0)]
    head = [st for st in ranked if st in must][:k]
    for st in ranked:
        if len(head) >= k:
            break
        if st not in head:
            head.append(st)
    head.sort(key=ranked.index)
    tail = [st for st in ranked if st not in head]
    return head + tail[:max(n - len(head), 0)]


def _tag_html(st: Dict) -> str:
    tag = CATEGORY_TAG.get(st.get("category"))
    return ("<span style='font-size:11px;color:#555;background:#eef2f7;border-radius:3px;"
            "padding:0 4px;margin-right:4px'>{}</span>".format(tag) if tag else "")


def _related_html(st: Dict) -> str:
    """' +2 related' after a story that had same-theme stories folded into it."""
    rel = st.get("related") or []
    if not rel:
        return ""
    return (" <span style='color:#888;font-size:11px' title='{}'>+{} related</span>".format(
        html.escape(" | ".join(r["title"] for r in rel), quote=True), len(rel)))


def build_ai_news_html(ai: Dict) -> str:
    """Top News with AI summaries: (1) a brief across all ranked stories,
    (2) a short summary under each of the top AI_NEWS_DETAILED stories."""
    stories = ai.get("stories") or []
    parts = ["<hr><h2>Top News</h2>", _desc(
        "The most-covered market stories of the last day across Investing.com, Yahoo "
        "Finance, MarketWatch, CNBC, Google News and CoinDesk, summarised by AI. "
        "World and crypto stories are tagged; a few places are kept for them.")]
    if ai.get("brief"):
        parts.append("<div style='background:#f3f6fb;border-left:3px solid #2563eb;"
                     "padding:8px 12px;margin:6px 0 10px;font-size:13px'>"
                     "<b>Today in brief</b> <span style='color:#888;font-size:11px'>"
                     "(AI, from the top {} stories; numbers = story ranks below)</span>"
                     "<ul style='margin:4px 0;padding-left:18px'>".format(len(stories)))
        for b in ai["brief"]:
            parts.append("<li style='margin:3px 0'>{}</li>".format(html.escape(b)))
        parts.append("</ul>")
        if ai.get("takeaway"):
            parts.append("<div style='margin-top:4px'><b>Takeaway:</b> {}</div>".format(
                html.escape(ai["takeaway"])))
        parts.append("</div>")
    detailed = [st for st in stories if st.get("summary")]
    rest = [st for st in stories if not st.get("summary")]
    parts.append("<h3 style='margin:10px 0 4px;font-size:14px'>Top {} stories</h3>"
                 "<ol style='margin:4px 0;padding-left:22px;font-size:13px'>".format(len(detailed)))
    for st in detailed:
        basis = ("" if st.get("basis") == "article" else
                 " <span style='color:#d97706;font-size:11px' title='The article could not be "
                 "read (blocked or paywalled); summary is from the headline and RSS text'>"
                 "[headline only]</span>")
        parts.append("<li style='margin:6px 0'>{}<a href='{}'><b>{}</b></a> <span style='color:#888;"
                     "font-size:11px'>({})</span>{}{}<br><span style='color:#333'>{}</span></li>".format(
                         _tag_html(st), html.escape(st["link"], quote=True), html.escape(st["title"]),
                         html.escape(", ".join(st["sources"][:3])), _related_html(st), basis,
                         html.escape(st["summary"])))
    parts.append("</ol>")
    if rest:
        parts.append("<div style='font-size:12px;color:#555;margin-top:6px'>Also in the brief: ")
        parts.append(" &middot; ".join(
            "{}. {}<a href='{}'>{}</a>".format(st["rank"], _tag_html(st),
                                               html.escape(st["link"], quote=True),
                                               html.escape(st["title"])) for st in rest))
        parts.append("</div>")
    parts.append(_note("AI summaries (Google Gemini) can contain mistakes; open the story to check. "
                       "[headline only] = the site blocked reading the article."))
    if ai.get("social"):
        parts.append(build_social_html(ai["social"]))
    return "".join(parts)


def build_social_html(social: Dict) -> str:
    """Facebook / TikTok post drafts (jobs/ai_news.py) to copy and post by hand."""
    box = ("<div style='border:1px solid #ddd;border-radius:6px;padding:8px 12px;margin:6px 0 10px;"
           "font-size:13px;line-height:1.5;background:#fafafa'>{}</div>")

    def lines(text):
        return "<br>".join(html.escape(l) for l in str(text).split("\n"))

    script = social.get("tiktok_script") or {}
    tiktok = ["<b>On-screen hook (0-3 s):</b> " + html.escape(script.get("hook", ""))]
    tiktok += ["<b>Point {}:</b> {}".format(n + 1, html.escape(p))
               for n, p in enumerate(script.get("points") or [])]
    tiktok += ["<b>Ending:</b> " + html.escape(script.get("outro", "")),
               "<br><b>Caption:</b><br>" + lines(social.get("tiktok_caption", ""))]
    return "".join([
        "<h3 style='margin:14px 0 4px;font-size:14px'>Social post drafts (Thai)</h3>",
        _desc("Written by AI from the stories above, to copy and post yourself. (The "
              "Facebook Page and Threads get their own post at 07:30 Thai time, written from the news "
              "at that moment.)"),
        "<div style='font-size:12px;color:#555'><b>Facebook</b></div>",
        box.format(lines(social.get("facebook", ""))),
        "<div style='font-size:12px;color:#555'><b>TikTok</b></div>",
        box.format("<br>".join(tiktok)),
    ])


def build_news_html(stories: list, ai: Optional[Dict] = None) -> str:
    if ai and ai.get("stories"):
        return build_ai_news_html(ai)
    parts = ["<hr><h2>Top News</h2>", _desc(
        "The most-covered market stories of the last day across Investing.com, Yahoo "
        "Finance, MarketWatch, CNBC and Google News. Sources in brackets.")]
    if not stories:
        parts.append("<p style='color:#888'>No news today.</p>")
        return "".join(parts)
    parts.append("<ol style='margin:4px 0;padding-left:22px;font-size:13px'>")
    for st in stories:
        parts.append("<li style='margin:4px 0'>{}<a href='{}'>{}</a> <span style='color:#888;"
                     "font-size:11px'>({})</span>{}</li>".format(
                         _tag_html(st), html.escape(st["link"], quote=True), html.escape(st["title"]),
                         html.escape(", ".join(st["sources"][:3])), _related_html(st)))
    parts.append("</ol>")
    return "".join(parts)


# ---- "Today in 30 seconds" -------------------------------------------------

_ASIA_KEYS = ("th", "jp", "kr", "tw", "in", "vn", "id", "my", "sg", "cn", "sz", "hk")
# Two rows share "China": the best / worst line names the exchange instead.
_ASIA_LABEL = {"cn": "Shanghai", "sz": "Shenzhen"}


def _signed(v, suffix="%") -> str:
    """Coloured signed number: +1.23% / -4 bp."""
    if not isinstance(v, (int, float)):
        return "-"
    color = "#080" if v > 0 else "#c00" if v < 0 else "#444"
    text = "{:+.0f} bp".format(v) if suffix == " bp" else "{:+.2f}{}".format(v, suffix)
    return "<span style='color:{}'>{}</span>".format(color, text)


def _summary_markets(markets: Dict) -> list:
    rows = {m.get("key"): m for m in (markets or {}).get("markets", []) if not m.get("error")}
    lines = []
    lead = [("us", "S&amp;P 500"), ("ndx", "Nasdaq 100"), ("th", "SET")]
    bits = ["{} {}".format(label, _signed(rows[k].get("d1_pct"))) for k, label in lead if k in rows]
    asia = [rows[k] for k in _ASIA_KEYS
            if k in rows and isinstance(rows[k].get("d1_pct"), (int, float))]
    if len(asia) >= 2:
        best = max(asia, key=lambda m: m["d1_pct"])
        worst = min(asia, key=lambda m: m["d1_pct"])
        bits.append("Asia: best {} {}, worst {} {}".format(
            html.escape(_ASIA_LABEL.get(best["key"], best["country"])), _signed(best["d1_pct"]),
            html.escape(_ASIA_LABEL.get(worst["key"], worst["country"])), _signed(worst["d1_pct"])))
    if bits:
        lines.append("<b>Markets</b>: " + " &middot; ".join(bits))

    macro = []
    vix = rows.get("vix")
    if vix and isinstance(vix.get("close"), (int, float)):
        if vix["close"] >= VIX_FEAR_LEVEL:
            macro.append("<b style='color:#c00'>VIX {:.1f}</b> (fear high)".format(vix["close"]))
        else:
            macro.append("VIX {:.1f}".format(vix["close"]))
    thb = rows.get("usdthb")
    if thb and isinstance(thb.get("close"), (int, float)):
        macro.append("USD/THB {:.2f} ({})".format(thb["close"], _signed(thb.get("d1_pct"))))
    tnx = rows.get("us10y")
    if tnx and isinstance(tnx.get("close"), (int, float)):
        macro.append("US 10Y {:.2f}% ({})".format(tnx["close"], _signed(tnx.get("d1_bp"), " bp")))
    btc = rows.get("btc")
    if btc and isinstance(btc.get("close"), (int, float)):
        macro.append("Bitcoin {:,.0f} ({})".format(btc["close"], _signed(btc.get("d1_pct"))))
    curve = rows.get("curve")
    if curve and isinstance(curve.get("close"), (int, float)) and curve["close"] < 0:
        macro.append("<b style='color:#c00'>Yield curve inverted ({:.2f}%)</b>".format(curve["close"]))
    if macro:
        lines.append("<b>Macro</b>: " + " &middot; ".join(macro))
    breadth = rows.get("breadth")
    if breadth and isinstance(breadth.get("close"), (int, float)):
        b = breadth["close"]
        tag = (" <b style='color:#080'>(washed out)</b>" if b <= 20
               else " <b style='color:#c00'>(stretched)</b>" if b >= 80 else "")
        wk = breadth.get("wow_pt")
        lines.append("<b>Breadth</b>: {:.0f}% of S&amp;P 500 above their 200-day average{}{}".format(
            b, " ({:+.0f} pt this week)".format(wk) if isinstance(wk, (int, float)) else "", tag))
    return lines


def _summary_rebound(rebound: Dict) -> Optional[str]:
    if not rebound:
        return None
    signals = rebound.get("signals") or []
    if not signals:
        return "<b>Rebound signals</b>: none today"
    shown = ", ".join(
        "{} ({})".format(
            "<b>{}</b>".format(html.escape(s["symbol"])) if s.get("tier") == "Strong"
            else html.escape(s["symbol"]), html.escape(str(s.get("tier", ""))))
        for s in signals[:6])
    more = " + {} more".format(len(signals) - 6) if len(signals) > 6 else ""
    return "<b>Rebound signals</b>: " + shown + more


def _summary_screener(screener: Dict) -> Optional[str]:
    if not screener:
        return None
    line = "<b>Drawdown list</b>: {} stocks".format(len(screener.get("matches", [])))
    new, left = screener_changes(screener)
    if new is not None:
        line += " &middot; new: {}".format(
            ", ".join(html.escape(str(x)) for x in sorted(new)) if new else "none")
        if left:
            line += " &middot; left: {}".format(
                ", ".join(html.escape(str(r["symbol"])) for r in left))
    return line


def _summary_movers(movers: Dict) -> Optional[str]:
    if not movers:
        return None

    def few(rows):
        return ", ".join("{} {}".format(html.escape(str(r.get("symbol"))), _signed(r.get("change_pct")))
                         for r in (rows or [])[:3]) or "-"
    return "<b>Movers</b>: up {} &middot; down {}".format(
        few(movers.get("gainers")), few(movers.get("losers")))


def build_summary_html(screener: Dict, movers: Dict, rebound: Dict, markets: Dict,
                       stories: list) -> str:
    """'Today in 30 seconds': one line per section."""
    lines = _summary_markets(markets)
    lines += [x for x in (_summary_rebound(rebound), _summary_screener(screener),
                          _summary_movers(movers)) if x]
    if stories:
        lines.append("<b>Top story</b>: <a href='{}'>{}</a>".format(
            html.escape(stories[0]["link"], quote=True), html.escape(stories[0]["title"])))
    if not lines:
        return ""
    return ("<div style='background:#f5f7fb;border:1px solid #dde3ee;border-radius:6px;"
            "padding:8px 12px;margin:0 0 6px;font-size:13px;line-height:1.6'>"
            "<div style='font-weight:700;font-size:15px;margin-bottom:2px'>Today in 30 seconds</div>"
            + "<br>".join(lines) + "</div>")


def build_html(screener: Dict, news: Dict, movers: Optional[Dict] = None,
               rebound: Optional[Dict] = None, markets: Optional[Dict] = None) -> str:
    """Summary first, then the sections from most to least actionable."""
    stories = top_news(news or {}, config.EMAIL_NEWS_TOP)
    parts = [
        build_summary_html(screener, movers or {}, rebound or {}, markets or {}, stories),
        build_rebound_html(rebound or {}),
        build_markets_html(markets or {}),
        build_screener_html(screener),
        build_movers_html(movers or {}, screener),
        build_news_html(stories, (news or {}).get("ai")),
    ]
    if config.SITE_URL:
        parts.append(_note("Charts, full tables and every news source:"
                           + _site_link("open the website") + "."))
    return ("<html><body style='font-family:Arial,sans-serif'>"
            + "".join(parts) + "</body></html>")


def send_email(html: str, subject: str = "S&P 500 Drawdown & News Digest") -> None:
    if not (config.SMTP_USER and config.SMTP_APP_PASSWORD and config.EMAIL_TO):
        raise RuntimeError(
            "Missing SMTP_USER / SMTP_APP_PASSWORD / EMAIL_TO env vars.")
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = config.SMTP_USER
    msg["To"] = config.EMAIL_TO
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT) as server:
        server.starttls()
        server.login(config.SMTP_USER, config.SMTP_APP_PASSWORD)
        recipients = [e.strip() for e in config.EMAIL_TO.split(",") if e.strip()]
        server.sendmail(config.SMTP_USER, recipients, msg.as_string())
    print("[notify] Email sent to {}".format(config.EMAIL_TO))


def main(argv) -> None:
    config.ensure_dirs()
    screener = _load(config.SCREENER_JSON)
    news = _load(config.NEWS_JSON)
    movers = _load(config.MOVERS_JSON)
    rebound = _load(config.REBOUND_JSON)
    markets = _load(config.MARKETS_JSON)
    html = build_html(screener, news, movers, rebound, markets)

    if "--dry" in argv:
        preview = config.DATA_DIR / "email_preview.html"
        preview.write_text(html, encoding="utf-8")
        print("[notify] Dry run -> {}".format(preview))
        return
    send_email(html)


if __name__ == "__main__":
    main(sys.argv[1:])
