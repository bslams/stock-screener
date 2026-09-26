"""Email a summary of the eToro bot's BUY/SELL activity.

Reads the run log the bot wrote to Redis (`etoro:bot:log`, see
`etoro_config.REDIS_LOG_KEY`) and emails ONLY the symbols that actually
resulted in a BUY or SELL action. HOLD/none/SKIPPED/ERROR rows are omitted,
so a quiet day sends nothing at all (unless `--always`).

Usage:
    python -m jobs.etoro_notify          # send only if there was activity
    python -m jobs.etoro_notify --dry    # print the HTML instead of sending
    python -m jobs.etoro_notify --always # send even when there is no activity
"""
import html as _html
import sys
from typing import Dict, List

from . import etoro_config as ecfg
from . import redis_store
from .notify import send_email

ACTIVITY = ("BUY", "SELL")


def _log(msg: str) -> None:
    print(f"[etoro_notify] {msg}", flush=True)


def _rows(results: List[Dict]) -> List[Dict]:
    return [r for r in results if str(r.get("action", "")).upper() in ACTIVITY]


def build_html(log: Dict, activity: List[Dict]) -> str:
    mode = log.get("account_mode", "?")
    dry = log.get("dry_run")
    banner = (
        "<p style='color:#c00;font-weight:600'>LIVE REAL-MONEY TRADING</p>"
        if mode == "real" and dry is False
        else "<p style='color:#888'>{}</p>".format(
            "Dry run — no orders were actually placed." if dry else "Orders were placed."
        )
    )

    parts = [
        "<h2>eToro CDC Action Zone — Trade Activity</h2>",
        "<p>Run: {} &middot; account: <b>{}</b> &middot; dry_run: <b>{}</b></p>".format(
            _html.escape(str(log.get("generated_at", ""))),
            _html.escape(str(mode)),
            dry,
        ),
        banner,
    ]

    if not activity:
        parts.append("<p>No Buy/Sell signals today — nothing was traded.</p>")
        return "<html><body style='font-family:Arial,sans-serif'>" + "".join(parts) + "</body></html>"

    parts.append(
        "<table border='1' cellpadding='6' cellspacing='0' "
        "style='border-collapse:collapse;font-family:Arial;font-size:13px'>"
        "<tr style='background:#f0f0f0'><th>Symbol</th><th>Action</th><th>Date</th>"
        "<th>Close</th><th>Zone</th><th>Detail</th></tr>"
    )
    for r in activity:
        action = str(r.get("action", "")).upper()
        color = "#080" if action == "BUY" else "#c00"
        close = r.get("close")
        parts.append(
            "<tr><td><b>{sym}</b></td>"
            "<td style='color:{color};font-weight:600'>{action}</td>"
            "<td>{date}</td>"
            "<td style='text-align:right'>{close}</td>"
            "<td>{zone}</td>"
            "<td style='color:#444'>{detail}</td></tr>".format(
                sym=_html.escape(str(r.get("symbol", ""))),
                color=color,
                action=action,
                date=_html.escape(str(r.get("date", ""))),
                close="{:.2f}".format(close) if isinstance(close, (int, float)) else "-",
                zone=_html.escape(str(r.get("zone", ""))),
                detail=_html.escape(str(r.get("detail", ""))),
            )
        )
    parts.append("</table>")
    parts.append(
        "<p style='color:#888;font-size:11px'>Only BUY/SELL actions are listed; "
        "HOLD / no-signal / skipped symbols are omitted.</p>"
    )
    return "<html><body style='font-family:Arial,sans-serif'>" + "".join(parts) + "</body></html>"


def main(argv) -> None:
    if not redis_store.is_configured():
        _log("Redis not configured -- cannot read the bot run log. Skipping email.")
        return

    log = redis_store.get_json(ecfg.REDIS_LOG_KEY) or {}
    results = log.get("results") or []
    activity = _rows(results)
    _log(f"{len(activity)} buy/sell action(s) out of {len(results)} symbol(s).")

    if not activity and "--always" not in argv:
        _log("No buy/sell activity -- no email sent.")
        return

    body = build_html(log, activity)
    if "--dry" in argv:
        print(body)
        return

    actions = ", ".join(f"{r.get('action')} {r.get('symbol')}" for r in activity) or "no activity"
    subject = "eToro bot [{}]: {}".format(log.get("account_mode", "?"), actions)
    send_email(body, subject=subject)


if __name__ == "__main__":
    main(sys.argv[1:])
