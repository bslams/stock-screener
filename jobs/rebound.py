"""Rebound / turnaround signals on daily closes.

Everything works on a *wide* DataFrame: index = trading dates, columns =
symbols, values = daily closes (NaN before a stock's first trade). That is
the same shape as the performance dataset in Redis, so the backtest
(jobs/rebound_backtest.py) and a live alert run the exact same code.

A "Bottoming" signal needs two layers to agree on the same bar:

  1. Washed out -- at least `drawdown_pct` below the 52-week high, RSI(14)
     dipped below `rsi_low` within the last `oversold_lookback` bars, and the
     close is under the 200-day EMA.
  2. Turn       -- at least `min_triggers` of the five reversal triggers below
     fired within the last `trigger_window` bars.

A third, fundamentals-based "quality" layer is applied by the caller: there
are no point-in-time fundamentals to backtest it with.

"Turnaround confirmed" follows a Bottoming signal: within `confirm_window`
bars the stock closes above its 50-day EMA in the CDC green zone without
ever undercutting the low it bottomed at.
"""
from dataclasses import dataclass
from typing import Dict

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from . import indicators

TRIGGERS = {
    "rsi_cross": "RSI crosses back above the oversold level",
    "divergence": "Bullish RSI divergence (lower low in price, higher low in RSI)",
    "macd_cross": "MACD crosses above its signal line below zero",
    "ema20_reclaim": "First close above EMA20 after 15+ bars below it",
    "cdc_turn": "CDC zone turns from red to aqua/blue",
}


@dataclass(frozen=True)
class Params:
    # Defaults chosen by docs/rebound-signal-backtest.md: only deep drawdowns
    # (>= 40%) kept an edge out of sample; requiring 2+ triggers added nothing.
    drawdown_pct: float = 40.0     # min % below the 52-week (252-bar) closing high
    rsi_low: float = 30.0          # oversold level
    oversold_lookback: int = 10    # RSI must have been < rsi_low within this many bars
    min_triggers: int = 1          # how many of TRIGGERS must agree
    trigger_window: int = 3        # a trigger counts if it fired in the last N bars
    cooldown: int = 10             # no repeat signal for the same stock within N bars
    confirm_window: int = 30       # bars after Bottoming to look for confirmation
    base_lookback: int = 20        # bars before Bottoming that define "the low"


def any_recent(flags: pd.DataFrame, window: int) -> pd.DataFrame:
    """True where `flags` was True on any of the last `window` bars (incl. today)."""
    return flags.astype(float).rolling(window, min_periods=1).max() > 0


def first_in(raw: pd.DataFrame, cooldown: int) -> pd.DataFrame:
    """Keep only the first bar of each run: True today, False the previous `cooldown` bars."""
    seen = raw.astype(float).shift(1).rolling(cooldown, min_periods=1).max() > 0
    return raw & ~seen


def base_frame(close: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Indicators that don't depend on the tunable Params."""
    ema12 = indicators.ema(close, 12)
    ema26 = indicators.ema(close, 26)
    macd = ema12 - ema26
    signal = macd.ewm(span=9, adjust=False).mean()
    bull, bear = ema12 > ema26, ema12 < ema26
    above_fast = close > ema12
    ema20 = indicators.ema(close, 20)
    below20 = close < ema20
    high252 = close.rolling(252, min_periods=126).max()
    return {
        "close": close,
        "rsi": indicators.rsi(close, 14).where(close.notna()),
        "ema50": indicators.ema(close, 50),
        "ema200": indicators.ema(close, 200),
        "drawdown": (1.0 - close / high252) * 100.0,
        "history_ok": close.notna().cumsum() >= 252,
        # CDC ActionZone zones (same rules as indicators.cdc_action_zone).
        "cdc_red": bear & (close < ema12),
        "cdc_up": bear & above_fast,  # aqua or blue
        "cdc_green": bull & above_fast,
        "macd_cross": (macd > signal) & (macd.shift(1) <= signal.shift(1)) & (macd < 0),
        "ema20_reclaim": ~below20 & close.notna() & (
            below20.astype(float).shift(1).rolling(15).sum() == 15),
    }


def _rolling_argmin(a: np.ndarray, window: int) -> np.ndarray:
    """Index of the minimum of the trailing `window` values ending at each bar (-1 if n/a)."""
    out = np.full(len(a), -1, dtype=np.int64)
    if len(a) < window:
        return out
    v = sliding_window_view(np.where(np.isnan(a), np.inf, a), window)
    out[window - 1:] = np.arange(len(v)) + np.argmin(v, axis=1)
    return out


def divergence(close: pd.DataFrame, rsi: pd.DataFrame, rsi_low: float) -> pd.DataFrame:
    """Bullish divergence using closes only.

    On bar t: the recent low (lowest close of t-5..t-1) is the lowest close of
    the last 35 bars and below the earlier low (lowest close of t-35..t-10),
    yet RSI at the recent low is >= 2 points above RSI at the earlier low, the
    earlier low was near oversold (RSI < rsi_low + 5), and today closes above
    the recent low (the bounce has started).
    """
    out = np.zeros(close.shape, dtype=bool)
    for j, sym in enumerate(close.columns):
        c = close[sym].to_numpy(dtype=float)
        r = rsi[sym].to_numpy(dtype=float)
        n = len(c)
        if n < 40:
            continue
        rec = _rolling_argmin(c, 5)      # window ending at t-1 -> read at t-1
        pri = _rolling_argmin(c, 26)     # window ending at t-10 -> read at t-10
        t = np.arange(36, n)
        i1, i0 = rec[t - 1], pri[t - 10]
        valid = (i1 >= 0) & (i0 >= 0)
        i1, i0 = np.where(valid, i1, 0), np.where(valid, i0, 0)
        low35 = pd.Series(c).rolling(35).min().to_numpy()[t - 1]
        ok = (valid
              & (c[i1] <= low35)
              & (c[i1] < c[i0])
              & (r[i1] >= r[i0] + 2.0)
              & (r[i0] < rsi_low + 5.0)
              & (c[t] > c[i1]))
        out[t, j] = ok
    return pd.DataFrame(out, index=close.index, columns=close.columns)


def triggers(base: Dict[str, pd.DataFrame], rsi_low: float) -> Dict[str, pd.DataFrame]:
    rsi = base["rsi"]
    return {
        "rsi_cross": (rsi >= rsi_low) & (rsi.shift(1) < rsi_low),
        "divergence": divergence(base["close"], rsi, rsi_low),
        "macd_cross": base["macd_cross"],
        "ema20_reclaim": base["ema20_reclaim"],
        "cdc_turn": base["cdc_up"] & base["cdc_red"].shift(1, fill_value=False),
    }


def washed_out(base: Dict[str, pd.DataFrame], p: Params) -> pd.DataFrame:
    oversold = base["rsi"].rolling(p.oversold_lookback, min_periods=1).min() < p.rsi_low
    return (base["history_ok"]
            & (base["drawdown"] >= p.drawdown_pct)
            & oversold
            & (base["close"] < base["ema200"]))


def trigger_count(trig: Dict[str, pd.DataFrame], window: int) -> pd.DataFrame:
    return sum(any_recent(df, window).astype(int) for df in trig.values())


def bottoming(base: Dict[str, pd.DataFrame], trig: Dict[str, pd.DataFrame],
              p: Params) -> pd.DataFrame:
    raw = washed_out(base, p) & (trigger_count(trig, p.trigger_window) >= p.min_triggers)
    return first_in(raw, p.cooldown)


def confirmed(base: Dict[str, pd.DataFrame], bottom: pd.DataFrame, p: Params) -> pd.DataFrame:
    """First bar after each Bottoming signal where the turn is confirmed."""
    close = base["close"].to_numpy(dtype=float)
    ok_bar = ((base["close"] > base["ema50"]) & base["cdc_green"]).to_numpy()
    out = np.zeros(close.shape, dtype=bool)
    rows, cols = np.nonzero(bottom.to_numpy())
    n = close.shape[0]
    for s, j in zip(rows, cols):
        low = np.nanmin(close[max(0, s - p.base_lookback):s + 1, j])
        for t in range(s + 1, min(n, s + 1 + p.confirm_window)):
            if close[t, j] < low:   # undercut the bottom -> the signal failed
                break
            if ok_bar[t, j]:
                out[t, j] = True
                break
    return pd.DataFrame(out, index=bottom.index, columns=bottom.columns)


# ---------------------------------------------------------------- volume

VOLUME_AVG_LEN = 50


def volume_flags(close: pd.DataFrame, volume: pd.DataFrame, sell_mult: float = 2.0,
                 buy_mult: float = 1.5, sell_lookback: int = 10, buy_lookback: int = 3
                 ) -> Dict[str, pd.DataFrame]:
    """High-volume selling / buying versus the prior 50-day average volume.

    - sell_climax: a down day on >= `sell_mult` x average volume within the last
      `sell_lookback` bars (capitulation -- forced sellers flushing out).
    - buy_volume:  an up day on >= `buy_mult` x average volume within the last
      `buy_lookback` bars (demand stepping in as the turn starts).
    """
    avg = volume.rolling(VOLUME_AVG_LEN, min_periods=VOLUME_AVG_LEN // 2).mean().shift(1)
    ratio = volume / avg.where(avg > 0)
    chg = close.diff()
    return {
        "ratio": ratio,
        "sell_climax": any_recent((chg < 0) & (ratio >= sell_mult), sell_lookback),
        "buy_volume": any_recent((chg > 0) & (ratio >= buy_mult), buy_lookback),
    }


# ---------------------------------------------------------------- fundamentals

# Same seven metrics (and keys) as the screener's fundamentals dict; True means
# higher is better.
FUNDAMENTAL_RULES = {
    "pe": False, "pbv": False, "de": False,
    "roe": True, "roa": True, "revenue": True, "net_profit": True,
}


def _nan(v):
    return np.nan if v is None else v


def fundamental_checks(cur: Dict, avg: Dict) -> Dict:
    """Per metric: is the current value better than the stock's own 5-year average?

    Works element-wise on floats/None (one stock, e.g. a screener.json row) or
    on aligned DataFrames (the backtest). P/E and P/BV only count when positive
    (a loss-making P/E is not "cheap"); net profit must also be positive.
    Missing values count as "not better".
    """
    out = {}
    for m, higher in FUNDAMENTAL_RULES.items():
        c, a = _nan(cur.get(m)), _nan(avg.get(m))
        if m in ("pe", "pbv"):
            ok = (c > 0) & (a > 0) & (c <= a)
        elif m == "net_profit":
            ok = (c > 0) & (c >= a)
        else:
            ok = (c >= a) if higher else (c <= a)
        out[m] = ok
    return out


def fundamental_score(cur: Dict, avg: Dict):
    """How many of the seven metrics beat their 5-year average (0-7)."""
    return sum(v.astype(int) if hasattr(v, "astype") else int(bool(v))
               for v in fundamental_checks(cur, avg).values())


# ---------------------------------------------------------------- ranking

RANK_POINTS = {
    "market_washout": "At least 10% of all stocks have RSI < 30 that day (market-wide selloff)",
    "very_deep": "At least 50% below the 52-week high",
    "long_term_winner": "Still above its price of 3 years ago",
    "divergence": "Bullish RSI divergence in the last 3 days",
    "selling_climax": "A down day on >= 3x average volume in the last 10 days",
}
# Short names for the email table.
RANK_POINT_LABELS = {
    "market_washout": "Market selloff",
    "very_deep": "Drop ≥ 50%",
    "long_term_winner": "Above 3y-ago price",
    "divergence": "Divergence",
    "selling_climax": "Selling climax",
}


def rank_points(base: Dict[str, pd.DataFrame], trig: Dict[str, pd.DataFrame],
                volume: pd.DataFrame = None, breadth_min: float = 0.10
                ) -> Dict[str, pd.DataFrame]:
    """One boolean frame per RANK_POINTS entry (selling_climax needs `volume`).

    Bottoming signals with more points did better in the backtest; see
    docs/rebound-signal-backtest.md. `market_washout` is measured across all
    columns of `base`, so pass the whole universe, not a single stock.
    """
    close, rsi, ok = base["close"], base["rsi"], base["history_ok"]
    breadth = ((rsi < 30) & ok).sum(axis=1) / ok.sum(axis=1).replace(0, np.nan)
    washout = pd.DataFrame(np.repeat((breadth >= breadth_min).to_numpy()[:, None],
                                     close.shape[1], axis=1),
                           index=close.index, columns=close.columns)
    pts = {
        "market_washout": washout,
        "very_deep": base["drawdown"] >= 50,
        "long_term_winner": close > close.shift(756),
        "divergence": any_recent(trig["divergence"], 3),
    }
    if volume is not None:
        pts["selling_climax"] = volume_flags(close, volume, sell_mult=3.0)["sell_climax"]
    return pts
