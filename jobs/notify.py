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
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Dict

from . import config


def _load(path) -> Dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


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
                     "style='border-collapse:collapse;font-family:Arial'>")
        parts.append("<tr style='background:#f0f0f0'><th>Symbol</th><th>Name</th>"
                     "<th>Drawdown %</th><th>Peak</th><th>Current</th></tr>")
        for m in matches:
            parts.append(
                "<tr><td>{symbol}</td><td>{name}</td>"
                "<td style='color:#c00;text-align:right'>{drawdown_pct}%</td>"
                "<td style='text-align:right'>{peak}</td>"
                "<td style='text-align:right'>{current}</td></tr>".format(**m))
        parts.append("</table>")
    else:
        parts.append("<p>No stocks met the drawdown threshold today.</p>")

    def news_block(title, items):
        block = ["<h3>{}</h3>".format(title)]
        if not items:
            block.append("<p>No items.</p>")
        for it in items:
            block.append(
                "<p style='margin:8px 0'><a href='{link}'>{title}</a><br>"
                "<span style='color:#444'>{summary}</span></p>".format(**it))
        return "".join(block)

    parts.append("<hr><h2>Market News Digest</h2>")
    parts.append(news_block("Investing.com — Top Topics",
                            news.get("investing", [])))
    parts.append(news_block("Yahoo Finance — Top Topics",
                            news.get("yahoo", [])))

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

