"""Compose and send the daily email: falling-stock list + daily movers + rebound signals
+ news digest.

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

    current_html = fmt(current)
    if color:
        current_html = "<span style='color:{}'>{}</span>".format(color, current_html)

    return "{} <span style='color:#888'>({})</span>".format(
        current_html, fmt(avg5))


def _table_header() -> str:
    """Return the HTML header row for the screener table."""
    return (
        "<tr style='background:#f0f0f0'><th>Symbol</th><th>Name</th><th>Sector</th>"
        "<th>Score</th>"
        "<th>Drawdown %</th><th>Price</th><th>High</th><th>High Date</th><th>Duration Since High</th>"
        "<th>P/E (5y)</th><th>P/BV (5y)</th><th>D/E (5y)</th><th>ROE% (5y)</th>"
        "<th>ROA% (5y)</th><th>Revenue (5y)</th><th>Net Profit (5y)</th></tr>"
    )


def _render_row(m: Dict, f: Dict) -> str:
    """Render a single table row for match `m` using fundamentals `f`.

    This extracts row formatting out of build_html to reduce its complexity.
    """
    # compute an internal heuristic score and short rationale
    score_val, rationale = score_stock(m, f)
    score_html = format_score_html(score_val, rationale)

    return (
        "<tr><td>{symbol}</td><td>{name}</td><td>{sector}</td>"
        "<td style='text-align:right'>{score}</td>"
        "<td style='color:#c00;text-align:right'>{dd}%</td>"
        "<td style='text-align:right'>{price}</td>"
        "<td style='text-align:right'>{peak}</td>"
        "<td style='text-align:right'>{peak_date}</td>"
        "<td style='text-align:right'>{duration}</td>"
        "<td style='text-align:right'>{pe}</td>"
        "<td style='text-align:right'>{pbv}</td>"
        "<td style='text-align:right'>{de}</td>"
        "<td style='text-align:right'>{roe}</td>"
        "<td style='text-align:right'>{roa}</td>"
        "<td style='text-align:right'>{rev}</td>"
        "<td style='text-align:right'>{np}</td></tr>"
    ).format(
        symbol=m.get("symbol", ""),
        name=m.get("name", ""),
        sector=m.get("sector", ""),
        score=score_html,
        dd=m.get("drawdown_pct", ""),
        price=m.get("current", ""),
        peak=m.get("peak", ""),
        peak_date=m.get("peak_date", ""),
        duration=_calculate_duration(m.get("peak_date")),
        pe=_cell(f.get("pe"), higher_is_better=False),
        pbv=_cell(f.get("pbv"), higher_is_better=False),
        de=_cell(f.get("de"), higher_is_better=False),
        roe=_cell(f.get("roe"), "%", higher_is_better=True),
        roa=_cell(f.get("roa"), "%", higher_is_better=True),
        rev=_cell(f.get("revenue"), money=True, higher_is_better=True),
        np=_cell(f.get("net_profit"), money=True, higher_is_better=True),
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
      - valuation & balance (PE low is better, D/E low is better): weight 0.25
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
    # Combine PE, P/BV, and D/E with weights (PE heavier)
    valuation = max(0.0, min(1.0, 0.6 * pe_score + 0.3 * pbv_score + 0.1 * de_score))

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


# Extra context columns on the movers tables: (row key, header, reference-date key).
_MOVERS_PERIODS = [
    ("wow_pct", "% WoW", "wow"),
    ("mom_pct", "% MoM", "mom"),
    ("yoy_pct", "% YoY", "yoy"),
    ("ytd_pct", "% YTD", "ytd"),
]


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
    return "".join("<th>{}</th>".format(label) for label, _, _ in _FUNDAMENTAL_COLS)


def fundamentals_cells(f: Optional[Dict]) -> str:
    """'current (5y avg)' cells for one stock's fundamentals dict."""
    f = f or {}
    return "".join("<td style='text-align:right'>{}</td>".format(_cell(f.get(key), **kw))
                   for _, key, kw in _FUNDAMENTAL_COLS)


def _pct_cell(v, bold=False) -> str:
    """Right-aligned signed % cell, green when up and red when down."""
    if not isinstance(v, (int, float)):
        return "<td style='text-align:right;color:#888'>-</td>"
    color = "#080" if v > 0 else "#c00" if v < 0 else "#444"
    weight = ";font-weight:600" if bold else ""
    return "<td style='text-align:right;color:{}{}'>{:+.2f}%</td>".format(color, weight, v)


def _movers_block(title: str, rows, info: Dict, prev_date: str, ref_dates: Dict) -> str:
    """Render one 'most / worst change %' table."""
    block = ["<h3>{}</h3>".format(title)]
    if not rows:
        block.append("<p>No stocks in this group today.</p>")
        return "".join(block)
    block.append("<table border='1' cellpadding='6' cellspacing='0' "
                 "style='border-collapse:collapse;font-family:Arial;font-size:13px'>")
    period_heads = "".join(
        "<th title='vs close of {}'>{}</th>".format(html.escape(str(ref_dates.get(ref) or "-")), label)
        for _, label, ref in _MOVERS_PERIODS)
    block.append(
        "<tr style='background:#f0f0f0'><th>#</th><th>Symbol</th><th>Name</th>"
        "<th>Sector</th><th>% Change</th>{}<th>Prev Close{}</th><th>Price</th>{}</tr>".format(
            period_heads, " ({})".format(html.escape(prev_date)) if prev_date else "",
            fundamentals_heads()))
    for i, r in enumerate(rows, 1):
        meta = info.get(r.get("symbol")) or {}
        block.append(
            "<tr><td style='text-align:right'>{i}</td><td>{symbol}</td><td>{name}</td>"
            "<td>{sector}</td>{change}{periods}"
            "<td style='text-align:right'>{prev}</td>"
            "<td style='text-align:right'>{price}</td>{fund}</tr>".format(
                i=i,
                symbol=html.escape(str(r.get("symbol", ""))),
                name=html.escape(str(meta.get("name") or "")),
                sector=html.escape(str(meta.get("sector") or "")),
                change=_pct_cell(r.get("change_pct"), bold=True),
                periods="".join(_pct_cell(r.get(key)) for key, _, _ in _MOVERS_PERIODS),
                prev=_fmt(r.get("prev_close")),
                price=_fmt(r.get("price")),
                fund=fundamentals_cells(meta.get("fundamentals")),
            ))
    block.append("</table>")
    return "".join(block)


def build_movers_html(movers: Dict, screener: Dict) -> str:
    """Two sections: most change % (top gainers) and worst change % (top losers)."""
    if not movers:
        return ("<hr><h2>Daily Movers</h2><p style='color:#888'>Movers data unavailable "
                "(data/movers.json not found &mdash; it is written by "
                "<code>python -m jobs.performance</code>).</p>")
    info ={r.get("symbol"): r for r in screener.get("all", [])}
    prev_date = movers.get("prev_date") or ""
    parts = ["<hr><h2>Daily Movers</h2>"]
    parts.append("<p style='color:#666;font-size:12px'>1-day change: close {} vs {} "
                 "&middot; {} stocks compared</p>".format(
                     html.escape(str(movers.get("as_of") or "-")),
                     html.escape(prev_date or "-"),
                     movers.get("count_total", 0)))
    ref_dates = movers.get("reference_dates") or {}
    refs_text = " &middot; ".join(
        "{} vs {}".format(label.replace("% ", ""), html.escape(str(ref_dates[ref])))
        for _, label, ref in _MOVERS_PERIODS if ref_dates.get(ref))
    if refs_text:
        parts.append("<p style='color:#666;font-size:12px'>{}</p>".format(refs_text))
    parts.append(_movers_block("Most Change % (Top Gainers)",
                               movers.get("gainers", []), info, prev_date, ref_dates))
    parts.append(_movers_block("Worst Change % (Top Losers)",
                               movers.get("losers", []), info, prev_date, ref_dates))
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
        "<td style='text-align:right'>{score}</td>{fund}</tr>").format(
            date=html.escape(str(s.get("date", ""))),
            sym=html.escape(str(s.get("symbol", ""))),
            name=html.escape(str(s.get("name", ""))),
            tier=tier_html, close=_fmt(s.get("close")),
            dd=s.get("drawdown_pct") or 0, rsi=s.get("rsi") or 0,
            points=html.escape(", ".join(s.get("point_labels") or [])),
            score=fund_score,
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
    parts = [head, (
        "<p style='color:#666;font-size:12px'>New signals at the {as_of} close: down "
        "&ge; 40% from 52-week high, RSI &lt; 30 (last 10 days), below EMA200, with a "
        "reversal trigger. <b>Strong</b>: 3+ points. <b>Good</b>: 2+ points and 3+ of 7 "
        "fundamentals above their 5-year average. Plan: take profit +{tp}%, stop-loss "
        "&minus;{sl}%, or sell after {hold} trading days.</p>").format(as_of=as_of, tp=plan.get("take_profit_pct", 30),
                                  sl=plan.get("stop_loss_pct", 35),
                                  hold=plan.get("max_hold_days", 250))]
    signals = rebound.get("signals") or []
    if not signals:
        parts.append("<p>No new rebound signals at the close of {}.</p>".format(as_of))
    else:
        cols = {key: (label, kw) for label, key, kw in _FUNDAMENTAL_COLS}
        lead = ["roe", "net_profit"]          # shown right after the score
        rest = [k for k in cols if k not in lead]
        parts.append("<table border='1' cellpadding='6' cellspacing='0' "
                     "style='border-collapse:collapse;font-family:Arial;font-size:13px'>")
        parts.append(
            "<tr style='background:#f0f0f0'><th>Date</th><th>Symbol</th><th>Tier</th>"
            "<th>Close</th><th>Below 52w high</th><th>RSI</th><th>Points</th>"
            "<th>Fundamentals</th>{}</tr>".format(
                "".join("<th>{}</th>".format(cols[k][0]) for k in lead + rest)))
        parts += [_rebound_row(s, cols, lead + rest) for s in signals]
        parts.append("</table>")
        if rebound.get("count_alerts", 0) > len(signals):
            parts.append("<p style='color:#888;font-size:11px'>Showing the top {} of {} "
                         "alerts.</p>".format(len(signals), rebound["count_alerts"]))
    skipped = rebound.get("count_bottoming", 0) - rebound.get("count_alerts", 0)
    parts.append(
        "<p style='color:#888;font-size:11px'>Points: Market selloff = at least 10% of "
        "S&amp;P 500 stocks oversold today &middot; Drop &ge; 50% from the 52-week high "
        "&middot; Above 3y-ago price &middot; bullish RSI Divergence &middot; Selling "
        "climax = a down day on &ge; 3&times; average volume in the last 10 days.{} "
        "Fundamental cells show current (5-year average). Backtest: "
        "docs/rebound-signal-backtest.md.</p>".format(
            " {} other stock(s) gave a basic signal today but scored too low to alert."
            .format(skipped) if skipped > 0 else ""))
    return "".join(parts)


_CDC_COLORS = {"green": "#00c853", "blue": "#2962ff", "aqua": "#00b8d4", "red": "#ff1744",
               "orange": "#ff9100", "yellow": "#ffd600", "neutral": "#787b86"}
_MARKET_PCTS = [("d1_pct", "1D"), ("wow_pct", "1W"), ("mom_pct", "1M"),
                ("ytd_pct", "YTD"), ("yoy_pct", "1Y"), ("from_ath_pct", "From ATH")]


def _market_row(m: Dict) -> str:
    v = m.get("valuation") or {}
    rsi = m.get("rsi")
    rsi_style = ("color:#080;font-weight:600" if isinstance(rsi, (int, float)) and rsi <= 30
                 else "color:#c00;font-weight:600" if isinstance(rsi, (int, float)) and rsi >= 70
                 else "")
    zone = m.get("cdc_zone")
    cdc = ("<span style='display:inline-block;width:9px;height:9px;background:{}'></span> {}"
           .format(_CDC_COLORS.get(zone, "#787b86"), zone) if zone else "-")
    name = html.escape(str(m.get("name", "")))
    if (m.get("chart_symbol") or m.get("symbol")) != m.get("symbol") or m.get("proxy"):
        name += "<br><span style='color:#888;font-size:11px'>{}</span>".format(
            html.escape(str(m.get("symbol", ""))))
    return (
        "<tr><td>{country}</td><td>{name}</td><td style='text-align:right'>{close}</td>"
        "{pcts}<td style='text-align:right;{rsi_style}'>{rsi}</td>{ema}"
        "<td>{cdc}</td><td style='text-align:right'>{pe}</td>"
        "<td style='text-align:right'>{pb}</td><td style='text-align:right'>{dy}</td>"
        "<td style='color:#888'>{date}</td></tr>").format(
            country=html.escape(str(m.get("country", ""))), name=name,
            close=_fmt(m.get("close")),
            pcts="".join(_pct_cell(m.get(k), bold=(k == "d1_pct")) for k, _ in _MARKET_PCTS),
            rsi_style=rsi_style, rsi=_fmt(rsi) if rsi is not None else "-",
            ema=_pct_cell(m.get("vs_ema200_pct")), cdc=cdc,
            pe=_fmt(v.get("pe")), pb=_fmt(v.get("pb")),
            dy=_fmt(v.get("div_yield"), "%") if v.get("div_yield") is not None else "-",
            date=html.escape(str(m.get("date") or "-")))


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


def build_markets_html(markets: Dict) -> str:
    """'World Markets': one row per index (data/markets.json, jobs/markets.py)."""
    head = "<hr><h2>World Markets</h2>"
    rows = [m for m in (markets or {}).get("markets", []) if not m.get("error")]
    if not rows:
        return head + ("<p style='color:#888'>Market data unavailable (data/markets.json "
                       "is written by <code>python -m jobs.markets</code>).</p>")
    parts = [head, _market_callouts(rows)]
    parts.append("<table border='1' cellpadding='6' cellspacing='0' "
                 "style='border-collapse:collapse;font-family:Arial;font-size:13px'>")
    parts.append(
        "<tr style='background:#f0f0f0'><th>Country</th><th>Index</th><th>Close</th>{}"
        "<th>RSI</th><th>vs EMA200</th><th>CDC</th><th>P/E</th><th>P/BV</th>"
        "<th>Div yield</th><th>Last bar</th></tr>".format(
            "".join("<th>{}</th>".format(label) for _, label in _MARKET_PCTS)))
    parts += [_market_row(m) for m in rows]
    parts.append("</table>")
    notes = ["Daily RSI(14), EMA200 and CDC zone. P/E, P/BV and dividend yield are the "
             "holdings of an ETF tracking each market"]
    srcs = ", ".join("{} {}".format(html.escape(m["name"]), html.escape(m["valuation"]["source"]))
                     for m in rows if (m.get("valuation") or {}).get("source"))
    if srcs:
        notes[0] += " ({})".format(srcs)
    for m in rows:
        if m.get("saved_days") is not None:
            notes.append("{}: Yahoo has no daily history, so 1W / 1M / YTD / RSI / CDC "
                         "fill in from closes saved daily since {}{}".format(
                             html.escape(m["name"]), html.escape(str(m.get("history_start"))),
                             "; vs EMA200 uses the 200-day simple average for now"
                             if m.get("ma_basis") else ""))
        elif m.get("proxy"):
            notes.append("{} uses the ETF {} (no index history on Yahoo)".format(
                html.escape(m["country"]), html.escape(m["symbol"])))
    parts.append("<p style='color:#888;font-size:11px'>{}.</p>".format(". ".join(notes)))
    return "".join(parts)


def build_html(screener: Dict, news: Dict, movers: Optional[Dict] = None,
               rebound: Optional[Dict] = None, markets: Optional[Dict] = None) -> str:
    matches = screener.get("matches", [])
    threshold = screener.get("threshold", config.DRAWDOWN_THRESHOLD)
    parts = []
    parts.append("<h2>S&amp;P 500 Drawdown Screener</h2>")
    parts.append("<p>Generated: {} &middot; Threshold: &ge; {}% from peak "
                 "&middot; {} matches</p>".format(
                     screener.get("generated_at", ""), threshold, len(matches)))

    if matches:
        parts.append("<table border='1' cellpadding='6' cellspacing='0' "
                     "style='border-collapse:collapse;font-family:Arial;font-size:13px'>")
        parts.append(_table_header())
        for m in matches:
            f = m.get("fundamentals") or {}
            parts.append(_render_row(m, f))
        parts.append("</table>")
        parts.append("<p style='color:#888;font-size:11px'>Fundamental cells show "
                     "current (5-year average).</p>")
    else:
        parts.append("<p>No stocks met the drawdown threshold today.</p>")

    parts.append(build_movers_html(movers or {}, screener))
    parts.append(build_rebound_html(rebound or {}))
    parts.append(build_markets_html(markets or {}))

    def news_block(title, items):
        def normalize_text(text):
            """Normalize text for comparison: decode HTML entities, remove punctuation, collapse whitespace."""
            # Decode HTML entities like &nbsp;
            text = html.unescape(text)
            # Remove all punctuation and collapse whitespace
            text = re.sub(r'[^\w\s]', ' ', text)
            text = re.sub(r'\s+', ' ', text)
            return text.strip()

        block = ["<h3>{}</h3>".format(title)]
        if not items:
            block.append("<p>No items.</p>")
        for it in items:
            link_html = "<a href='{link}'>{title}</a>".format(**it)
            # Only show summary if it's different from the title
            summary_text = it.get("summary", "").strip()
            title_text = it.get("title", "").strip()
            summary_html = ""
            # Use normalized comparison to detect duplicate content (ignoring punctuation and HTML entities)
            if summary_text and normalize_text(summary_text) != normalize_text(title_text):
                summary_html = "<br><span style='color:#444'>{}</span>".format(summary_text)
            block.append(
                "<p style='margin:8px 0'>{}{}</p>".format(link_html, summary_html))
        return "".join(block)

    parts.append("<hr><h2>Market News Digest</h2>")
    parts.append("<p style='color:#666;font-size:12px'>Ranked by {}</p>".format(
        news.get("ranking", "recency")))

    # Prefer the per-source sections; fall back to the investing/yahoo aliases.
    sections = news.get("sections")
    if not sections:
        sections = [
            {"source": "Investing.com", "items": news.get("investing", [])},
            {"source": "Yahoo Finance", "items": news.get("yahoo", [])},
        ]
    for i, sec in enumerate(sections):
        # add a subtle divider between sources for readability
        if i > 0:
            parts.append("<hr style='border:none;border-top:1px solid #ddd;margin:10px 0' />")
        parts.append(news_block("{} — Top Topics".format(sec["source"]),
                                sec.get("items", [])))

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
