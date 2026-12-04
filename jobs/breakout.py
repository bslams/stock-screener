"""Range-breakout signals: a weekly close above a long sideways ceiling.

The pattern (e.g. DIS, Nov 2026): price chops inside a box for a year or
more, gets turned back near the same ceiling again and again, then finally
closes above it.

On weekly bars, a breakout at bar i means:

  Ceiling     R = the highest weekly CLOSE of the prior `lookback_weeks`
              (closes, not wicks: one spike high shouldn't set the level).
  Breakout    close[i] >= R * (1 + breakout_buffer), the first such close.
  Tested      >= `min_touches` separate tests of the ceiling: a week whose
              high reaches within `touch_tol` of R. Tests only count as
              separate when price pulled back >= `pullback_pct` below R
              in between.
  Long base   >= `min_base_weeks` from the first test to the breakout.
  Sideways    the box low is no more than `max_depth` below R, so a crash
              followed by a dead-cat bounce doesn't count.

Breakouts from the last `recent_weeks` are listed, unless price has since run
more than `max_extension` past R (too late to chase) or closed back below R
(failed breakout). The latest weekly bar may still be forming: `provisional`
is true until that week's Friday close.

Usage:
    python -m jobs.breakout                 # scan the S&P 500 -> data/breakout.json
    python -m jobs.breakout DIS AAPL        # scan a few symbols (no file written)
    python -m jobs.breakout --history DIS   # every past breakout for one symbol
"""
import json
import sys
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from . import config
from . import fetch_data

BREAKOUT_JSON = config.DATA_DIR / "breakout.json"


@dataclass
class Params:
    lookback_weeks: int = 156      # 3 years to find the ceiling
    min_base_weeks: int = 52       # first test -> breakout
    min_touches: int = 3
    touch_tol: float = 0.05        # high within 5% of R counts as a test
    pullback_pct: float = 0.08     # tests separated by a dip >= 8% below R
    breakout_buffer: float = 0.01  # close >= R * 1.01
    max_depth: float = 0.50        # box low >= R * 0.50
    recent_weeks: int = 4          # list breakouts this fresh
    max_extension: float = 0.15    # ...unless already > 15% past R
    vol_avg_weeks: int = 20


def weekly_bars(df: pd.DataFrame) -> pd.DataFrame:
    """One row per week. Yahoo sometimes appends today's partial bar as an
    extra row in the same week; keep the latest row of each week."""
    df = df.dropna(subset=["High", "Low", "Close"])
    week = df.index.to_period("W-SUN")
    return df[~week.duplicated(keep="last")]


def _base_at(h: np.ndarray, l: np.ndarray, c: np.ndarray, i: int,
             p: Params, floor: int = 0) -> Optional[Dict]:
    """The base behind bar i if bar i's close breaks out of it, else None.
    Ceiling tests before bar `floor` don't count."""
    start = i - p.lookback_weeks
    if start < 0:
        return None
    R = float(c[start:i].max())
    if R <= 0 or c[i] < R * (1 + p.breakout_buffer):
        return None

    touch_lvl = R * (1 - p.touch_tol)
    reset_lvl = R * (1 - p.pullback_pct)
    touches: List[int] = []
    armed = True
    for j in range(max(start, floor), i):
        if armed and h[j] >= touch_lvl:
            touches.append(j)
            armed = False
        elif not armed and l[j] <= reset_lvl:
            armed = True
    if len(touches) < p.min_touches:
        return None
    first = touches[0]
    if i - first < p.min_base_weeks:
        return None
    support = float(l[first:i].min())
    depth = 1 - support / R
    if depth > p.max_depth:
        return None
    return {"resistance": R, "support": support, "depth": depth,
            "touches": touches, "first_touch": first}


def find_breakouts(df: pd.DataFrame, p: Params = Params(),
                   since: int = 0) -> List[Dict]:
    """Every breakout bar from index `since` on (first close above each base)."""
    w = weekly_bars(df)
    h, l, c = (w[k].to_numpy(float) for k in ("High", "Low", "Close"))
    v = w["Volume"].to_numpy(float) if "Volume" in w else np.full(len(w), np.nan)
    out: List[Dict] = []
    # After a breakout every new weekly high is again "the highest close of
    # the last 3 years", and the old tests sit within reach of it -- that's
    # the same move, not a new base. So a new base may only count tests after
    # the breakout bar (floor), until price closes back below the broken
    # ceiling (a failed breakout: the old base and its tests count again).
    broken, floor = None, 0
    for i in range(p.lookback_weeks, len(w)):
        if broken is not None and c[i] < broken:
            broken, floor = None, 0
        base = _base_at(h, l, c, i, p, floor)
        if base is None:
            continue
        broken, floor = base["resistance"], i + 1
        if i < since:
            continue
        vol_avg = np.nanmean(v[max(0, i - p.vol_avg_weeks):i]) if i else np.nan
        idx = w.index
        out.append({
            "i": i,
            "date": idx[i].strftime("%Y-%m-%d"),
            "close": float(c[i]),
            "resistance": base["resistance"],
            "support": base["support"],
            "depth_pct": base["depth"] * 100,
            "touches": len(base["touches"]),
            "touch_dates": [idx[j].strftime("%Y-%m-%d") for j in base["touches"]],
            "base_weeks": i - base["first_touch"],
            "vol_ratio": float(v[i] / vol_avg) if vol_avg and vol_avg > 0 else None,
        })
    return out


def _provisional(last_bar: pd.Timestamp) -> bool:
    """True while the week holding `last_bar` hasn't had its Friday close."""
    monday = last_bar.normalize() - pd.Timedelta(days=last_bar.weekday())
    now_ny = pd.Timestamp.now(tz="America/New_York").tz_localize(None)
    return now_ny < monday + pd.Timedelta(days=4, hours=16)


def current_signal(df: pd.DataFrame, p: Params = Params()) -> Optional[Dict]:
    """The most recent breakout if it's fresh and still holding, else None."""
    w = weekly_bars(df)
    n = len(w)
    if n < p.lookback_weeks + 1:
        return None
    hits = find_breakouts(w, p, since=n - p.recent_weeks)
    if not hits:
        return None
    b = hits[-1]
    last_close = float(w["Close"].iloc[-1])
    ext = last_close / b["resistance"] - 1
    if last_close < b["resistance"] or ext > p.max_extension:
        return None
    return {
        **{k: v for k, v in b.items() if k != "i"},
        "weeks_ago": n - 1 - b["i"],
        "last_close": last_close,
        "extension_pct": ext * 100,
        "provisional": b["i"] == n - 1 and _provisional(w.index[-1]),
    }


def _round(d: Dict) -> Dict:
    return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in d.items()}


def scan(tickers: List[Dict], p: Params = Params()) -> List[Dict]:
    out = []
    for n, t in enumerate(tickers, 1):
        df = fetch_data.fetch_history(t["symbol"], "1wk", "10y")
        if df is not None and not df.empty:
            sig = current_signal(df, p)
            if sig:
                out.append(_round({"symbol": t["symbol"], "name": t.get("name", ""),
                                   "sector": t.get("sector", ""), **sig}))
                print("  [{}/{}] {} BREAKOUT above {:.2f} ({} tests, {} wk base)".format(
                    n, len(tickers), t["symbol"], sig["resistance"], sig["touches"],
                    sig["base_weeks"]))
        time.sleep(0.15)
    out.sort(key=lambda s: (s["weeks_ago"], -s["base_weeks"]))
    return out


def main(argv: List[str]) -> None:
    p = Params()
    if argv[:1] == ["--history"]:
        for sym in argv[1:]:
            # range=max silently returns quarterly bars; 50y stays weekly.
            df = fetch_data.fetch_history(sym.upper(), "1wk", fetch_data.FULL_RANGE)
            print("{}:".format(sym.upper()))
            for b in find_breakouts(df, p):
                print("  {date}  close {close:8.2f}  above {resistance:8.2f}  "
                      "{touches} tests  {base_weeks:3d} wk base  depth {depth_pct:4.1f}%".format(**b))
        return

    if argv:
        tickers = [{"symbol": s.upper(), "name": s.upper(), "sector": ""} for s in argv]
    else:
        tickers = fetch_data.get_sp500_tickers()
    signals = scan(tickers, p)
    print("[breakout] {} of {} stocks broke out of a long range in the last {} weeks.".format(
        len(signals), len(tickers), p.recent_weeks))
    if not argv:
        config.ensure_dirs()
        BREAKOUT_JSON.write_text(json.dumps({
            "generated_at": pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
            "params": p.__dict__,
            "count": len(signals),
            "signals": signals,
        }, indent=2), encoding="utf-8")
        print("[breakout] -> {}".format(BREAKOUT_JSON))
    else:
        for s in signals:
            print(json.dumps(s, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
