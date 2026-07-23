"""Compose and send the daily email: falling-stock list + news digest.

Reads `data/screener.json` and `data/news.json` and sends an HTML email via
SMTP. Credentials come from environment variables / GitHub secrets.

Usage:
    python -m jobs.notify          # send email
    python -m jobs.notify --dry    # render HTML to data/email_preview.html only
"""
import sys
import json
import smtplib
import html
import re
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Dict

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
        "<th>Drawdown %</th><th>Price</th><th>High</th><th>High Date</th><th>Duration Since High</th>"
        "<th>P/E (5y)</th><th>D/E (5y)</th><th>ROE% (5y)</th>"
        "<th>ROA% (5y)</th><th>Revenue (5y)</th><th>Net Profit (5y)</th></tr>"
    )


def _render_row(m: Dict, f: Dict) -> str:
    """Render a single table row for match `m` using fundamentals `f`.

    This extracts row formatting out of build_html to reduce its complexity.
    """
    return (
        "<tr><td>{symbol}</td><td>{name}</td><td>{sector}</td>"
        "<td style='color:#c00;text-align:right'>{dd}%</td>"
        "<td style='text-align:right'>{price}</td>"
        "<td style='text-align:right'>{peak}</td>"
        "<td style='text-align:right'>{peak_date}</td>"
        "<td style='text-align:right'>{duration}</td>"
        "<td style='text-align:right'>{pe}</td>"
        "<td style='text-align:right'>{de}</td>"
        "<td style='text-align:right'>{roe}</td>"
        "<td style='text-align:right'>{roa}</td>"
        "<td style='text-align:right'>{rev}</td>"
        "<td style='text-align:right'>{np}</td></tr>"
    ).format(
        symbol=m.get("symbol", ""),
        name=m.get("name", ""),
        sector=m.get("sector", ""),
        dd=m.get("drawdown_pct", ""),
        price=m.get("current", ""),
        peak=m.get("peak", ""),
        peak_date=m.get("peak_date", ""),
        duration=_calculate_duration(m.get("peak_date")),
        pe=_cell(f.get("pe"), higher_is_better=False),
        de=_cell(f.get("de"), higher_is_better=False),
        roe=_cell(f.get("roe"), "%", higher_is_better=True),
        roa=_cell(f.get("roa"), "%", higher_is_better=True),
        rev=_cell(f.get("revenue"), money=True, higher_is_better=True),
        np=_cell(f.get("net_profit"), money=True, higher_is_better=True),
    )


def build_html(screener: Dict, news: Dict) -> str:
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


def send_email(html: str) -> None:
    if not (config.SMTP_USER and config.SMTP_APP_PASSWORD and config.EMAIL_TO):
        raise RuntimeError(
            "Missing SMTP_USER / SMTP_APP_PASSWORD / EMAIL_TO env vars.")
    msg = MIMEMultipart("alternative")
    msg["Subject"] = "S&P 500 Drawdown & News Digest"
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
    html = build_html(screener, news)

    if "--dry" in argv:
        preview = config.DATA_DIR / "email_preview.html"
        preview.write_text(html, encoding="utf-8")
        print("[notify] Dry run -> {}".format(preview))
        return
    send_email(html)


if __name__ == "__main__":
    main(sys.argv[1:])
