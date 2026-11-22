"""Today's rebound signals for the daily email -> data/rebound.json.

Called by jobs.performance, which already holds ~10 years of daily closes and
volume for every S&P 500 stock. The signal logic is jobs/rebound.py -- the
same code docs/rebound-signal-backtest.md tested:

  Bottoming  >= 40% below the 52-week high, RSI(14) < 30 within 10 days, close
             below EMA200, plus one reversal trigger. Only the first day counts
             (no repeat for the same stock within 10 trading days).
  Points     market-wide selloff, drop >= 50%, above its price 3 years ago,
             bullish divergence, selling climax (rebound.RANK_POINTS).
  Strong     3+ points.
  Good       2+ points and fundamentals not weak: at least 3 of the screener's
             7 metrics better than their own 5-year average.

Bottoming signals that are neither Strong nor Good are counted but not listed:
in the backtest they did no better than the market.

Local preview (never writes to Redis):
    python -m jobs.performance --no-store && python -m jobs.notify --dry
"""
import json
from typing import Dict, Optional

import numpy as np
import pandas as pd

from . import config
from . import rebound

TAKE_PROFIT_PCT = 30
STOP_LOSS_PCT = 35
MAX_HOLD_DAYS = 250
MIN_FUNDAMENTALS = 5      # metrics with both current and 5y avg needed to judge
NOT_WEAK_SCORE = 3        # of 7 better than their 5y average


def _fundamentals_score(f: Optional[Dict]):
    """(score 0-7, metrics available) from a screener.json fundamentals dict."""
    f = f or {}
    cur = {m: (f.get(m) or {}).get("current") for m in rebound.FUNDAMENTAL_RULES}
    avg = {m: (f.get(m) or {}).get("avg5") for m in rebound.FUNDAMENTAL_RULES}
    available = sum(1 for m in rebound.FUNDAMENTAL_RULES
                    if isinstance(cur[m], (int, float)) and isinstance(avg[m], (int, float)))
    return int(rebound.fundamental_score(cur, avg)), available


def build_signals(close: pd.DataFrame, volume: pd.DataFrame, screener: Dict,
                  max_alerts: int = config.REBOUND_MAX_ALERTS) -> Dict:
    """Strong / Good rebound alerts on the last bar of `close` (all symbols)."""
    p = rebound.Params()
    base = rebound.base_frame(close)
    trig = rebound.triggers(base, p.rsi_low)
    bottom = rebound.bottoming(base, trig, p)
    pts = rebound.rank_points(base, trig, volume)
    last = close.index[-1]
    info = {r.get("symbol"): r for r in screener.get("all", [])}

    alerts, bottoming = [], 0
    today = bottom.iloc[-1]
    for sym in today.index[today.to_numpy()]:
        bottoming += 1
        got = [k for k, v in pts.items() if bool(v.at[last, sym])]
        meta = info.get(sym) or {}
        score, available = _fundamentals_score(meta.get("fundamentals"))
        not_weak = available >= MIN_FUNDAMENTALS and score >= NOT_WEAK_SCORE
        if len(got) >= 3:
            tier = "Strong"
        elif len(got) >= 2 and not_weak:
            tier = "Good"
        else:
            continue
        px = float(close.at[last, sym])
        alerts.append({
            "symbol": sym,
            "name": meta.get("name") or "",
            "sector": meta.get("sector") or "",
            "tier": tier,
            "date": last.strftime("%Y-%m-%d"),
            "close": round(px, 2),
            "drawdown_pct": round(float(base["drawdown"].at[last, sym]), 1),
            "rsi": round(float(base["rsi"].at[last, sym]), 1),
            "triggers": [k for k, v in trig.items()
                         if bool(v[sym].iloc[-p.trigger_window:].any())],
            "points": got,
            "point_labels": [rebound.RANK_POINT_LABELS[k] for k in got],
            "fund_score": score,
            "fund_available": available,
            "take_profit": round(px * (1 + TAKE_PROFIT_PCT / 100.0), 2),
            "stop_loss": round(px * (1 - STOP_LOSS_PCT / 100.0), 2),
            "fundamentals": meta.get("fundamentals") or {},
        })
    alerts.sort(key=lambda a: (a["tier"] != "Strong", -len(a["points"]), -a["drawdown_pct"]))
    return {
        "generated_at": pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "as_of": last.strftime("%Y-%m-%d"),
        "stocks_scanned": int(close.iloc[-1].notna().sum()),
        "count_bottoming": bottoming,
        "count_alerts": len(alerts),
        "plan": {"take_profit_pct": TAKE_PROFIT_PCT, "stop_loss_pct": STOP_LOSS_PCT,
                 "max_hold_days": MAX_HOLD_DAYS},
        "signals": alerts[:max_alerts],
    }


def write(close: pd.DataFrame, volume: pd.DataFrame) -> Dict:
    screener = {}
    if config.SCREENER_JSON.exists():
        screener = json.loads(config.SCREENER_JSON.read_text(encoding="utf-8"))
    out = build_signals(close, volume, screener)
    config.REBOUND_JSON.write_text(json.dumps(out, indent=2, default=_jsonable),
                                   encoding="utf-8")
    print("[rebound] {}: {} Bottoming signal(s), {} Strong/Good alert(s) -> {}".format(
        out["as_of"], out["count_bottoming"], out["count_alerts"], config.REBOUND_JSON))
    return out


def _jsonable(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, np.bool_):
        return bool(v)
    raise TypeError(type(v))
