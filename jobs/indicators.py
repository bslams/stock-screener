"""Technical indicator calculations: EMA, MACD, RSI and VPVR.

All functions operate on a pandas DataFrame with the standard yfinance
columns (Open, High, Low, Close, Volume) indexed by date.
"""
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from . import config


def _seeded_recursion(s: pd.Series, length: int, alpha: float, seed_from: int = 0) -> pd.Series:
    """TradingView-style smoothing of one series: NaN until `length` valid
    values (counting from `seed_from`), then their SMA, then
    x_t = alpha * v_t + (1 - alpha) * x_{t-1}. Leading / interior NaNs are
    skipped (same as frontend/src/lib/indicators.js)."""
    s = pd.to_numeric(s, errors="coerce")
    valid = s.dropna().iloc[seed_from:]
    out = pd.Series(np.nan, index=s.index, dtype=float)
    if len(valid) < length:
        return out
    tail = valid.iloc[length - 1:].astype(float).copy()
    tail.iloc[0] = valid.iloc[:length].mean()
    out.loc[tail.index] = tail.ewm(alpha=alpha, adjust=False).mean().to_numpy()
    return out


def ema(series, length: int):
    """EMA seeded with the SMA of the first `length` values (TradingView
    ta.ema). Works on a Series or column-wise on a DataFrame."""
    if isinstance(series, pd.DataFrame):
        return series.apply(lambda col: _seeded_recursion(col, length, 2.0 / (length + 1)))
    return _seeded_recursion(series, length, 2.0 / (length + 1))


def macd(close: pd.Series,
         fast: int = config.MACD_FAST,
         slow: int = config.MACD_SLOW,
         signal: int = config.MACD_SIGNAL) -> pd.DataFrame:
    macd_line = ema(close, fast) - ema(close, slow)
    signal_line = ema(macd_line, signal)
    hist = macd_line - signal_line
    return pd.DataFrame({
        "macd": macd_line,
        "signal": signal_line,
        "hist": hist,
    })


def _rsi_series(close: pd.Series, period: int) -> pd.Series:
    c = pd.to_numeric(close, errors="coerce")
    delta = c.dropna().diff()
    out = pd.Series(np.nan, index=c.index, dtype=float)
    if len(delta) <= period:
        return out
    # Wilder: SMA of the first `period` changes, then RMA (alpha = 1/period).
    avg_gain = _seeded_recursion(delta.clip(lower=0.0), period, 1.0 / period, seed_from=0)
    avg_loss = _seeded_recursion((-delta).clip(lower=0.0), period, 1.0 / period, seed_from=0)
    g, l = avg_gain.to_numpy(), avg_loss.to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        vals = 100.0 - 100.0 / (1.0 + g / l)
    # All gains / no losses -> 100, no gains -> 0 (TradingView ta.rsi).
    vals = np.where(l == 0, 100.0, np.where(g == 0, 0.0, vals))
    vals[np.isnan(g)] = np.nan
    out.loc[avg_gain.index] = vals
    return out


def rsi(close, period: int = config.RSI_PERIOD):
    """Wilder RSI matching TradingView / the chart (NaN during warm-up).
    Works on a Series or column-wise on a DataFrame."""
    if isinstance(close, pd.DataFrame):
        return close.apply(lambda col: _rsi_series(col, period))
    return _rsi_series(close, period)


def cdc_action_zone(close: pd.Series, fast_len: int = 12, slow_len: int = 26):
    """Classic "CDC ActionZone V3" EMA(12)/EMA(26) zone + filtered buy/sell
    signals. This is a direct port of frontend/src/lib/indicators.js's
    cdcActionZone() (kept in lock-step so the eToro bot and the on-screen
    chart/backtest always agree on the exact same signal for a given day).

    Returns (zones, buy, sell): three same-length lists aligned to `close`'s
    index. `buy`/`sell` are True only on the bar a fresh flip happens (first
    bar entering Green from a non-bullish regime / Red from a non-bearish
    regime), matching TradingView's barssince()-style filtering.
    """
    fast_ma = ema(close, fast_len).to_numpy()
    slow_ma = ema(close, slow_len).to_numpy()
    values = close.to_numpy()
    n = len(values)
    zones = [None] * n

    for i in range(n):
        price = values[i]
        f = fast_ma[i]
        s = slow_ma[i]
        if pd.isna(f) or pd.isna(s):
            continue
        bull = f > s
        bear = f < s
        if bull and price > f:
            zones[i] = "green"
        elif bear and price > f and price > s:
            zones[i] = "blue"
        elif bear and price > f and price < s:
            zones[i] = "aqua"
        elif bear and price < f:
            zones[i] = "red"
        elif bull and price < f and price < s:
            zones[i] = "orange"
        elif bull and price < f and price > s:
            zones[i] = "yellow"
        else:
            zones[i] = "neutral"

    buy = [False] * n
    sell = [False] * n
    last_buy_idx = float("-inf")
    last_sell_idx = float("-inf")
    prev_bullish = False
    prev_bearish = False
    for i in range(n):
        prev_zone = zones[i - 1] if i > 0 else None
        buycond = zones[i] == "green" and prev_zone != "green"
        sellcond = zones[i] == "red" and prev_zone != "red"
        if buycond:
            last_buy_idx = i
        if sellcond:
            last_sell_idx = i
        if prev_bearish and buycond:
            buy[i] = True
        if prev_bullish and sellcond:
            sell[i] = True
        prev_bullish = last_buy_idx > last_sell_idx
        prev_bearish = last_sell_idx > last_buy_idx

    return zones, buy, sell


def vpvr(df: pd.DataFrame, rows: int = config.VPVR_ROWS) -> List[Dict[str, float]]:
    """Volume Profile Visible Range.

    Splits the price range into `rows` horizontal bins and accumulates the
    traded volume in each. Volume is spread across the High-Low span of each
    candle. Returns a list of {price, volume} buckets (low -> high).
    """
    if df.empty:
        return []
    low = float(df["Low"].min())
    high = float(df["High"].max())
    if high <= low:
        return []
    edges = np.linspace(low, high, rows + 1)
    centers = (edges[:-1] + edges[1:]) / 2.0
    bins = np.zeros(rows)

    highs = df["High"].to_numpy(dtype=float)
    lows = df["Low"].to_numpy(dtype=float)
    vols = df["Volume"].fillna(0).to_numpy(dtype=float)

    for h, l, v in zip(highs, lows, vols):
        if h <= l:
            idx = np.searchsorted(edges, l, side="right") - 1
            idx = min(max(idx, 0), rows - 1)
            bins[idx] += v
            continue
        lo_idx = np.searchsorted(edges, l, side="right") - 1
        hi_idx = np.searchsorted(edges, h, side="right") - 1
        lo_idx = min(max(lo_idx, 0), rows - 1)
        hi_idx = min(max(hi_idx, 0), rows - 1)
        span = hi_idx - lo_idx + 1
        bins[lo_idx:hi_idx + 1] += v / span

    return [
        {"price": round(float(c), 4), "volume": round(float(b), 2)}
        for c, b in zip(centers, bins)
    ]


def compute_all(df: pd.DataFrame, display_days: Optional[int] = None) -> Dict:
    """Compute all indicators and return a JSON-serialisable chart payload.

    Indicators are always computed on the *full* `df` passed in so EMA/RSI/
    MACD have enough warm-up bars to match TradingView (which calculates over
    a symbol's whole available history, not just whatever window happens to
    be visible). `display_days`, when given, trims only the *output* to the
    most recent N calendar days so payload size stays small -- it never
    affects the indicator math itself.
    """
    close = df["Close"]
    macd_df = macd(close)
    rsi_series = rsi(close)
    ema_fast = ema(close, config.EMA_FAST)
    ema_slow = ema(close, config.EMA_SLOW)

    cutoff = None
    if display_days is not None and not df.empty:
        cutoff = df.index.max() - pd.Timedelta(days=display_days)

    def trim(obj):
        if cutoff is None:
            return obj
        return obj[obj.index >= cutoff]

    df_disp = trim(df)
    macd_disp = trim(macd_df)
    rsi_disp = trim(rsi_series)
    ema_fast_disp = trim(ema_fast)
    ema_slow_disp = trim(ema_slow)

    def ts(idx) -> str:
        return pd.Timestamp(idx).strftime("%Y-%m-%d")

    candles = []
    for idx, row in df_disp.iterrows():
        candles.append({
            "time": ts(idx),
            "open": round(float(row["Open"]), 4),
            "high": round(float(row["High"]), 4),
            "low": round(float(row["Low"]), 4),
            "close": round(float(row["Close"]), 4),
            "volume": round(float(row.get("Volume", 0) or 0), 2),
        })

    def line(series: pd.Series):
        out = []
        for idx, val in series.items():
            if pd.isna(val):
                continue
            out.append({"time": ts(idx), "value": round(float(val), 4)})
        return out

    return {
        "candles": candles,
        "ema_fast": {"length": config.EMA_FAST, "data": line(ema_fast_disp)},
        "ema_slow": {"length": config.EMA_SLOW, "data": line(ema_slow_disp)},
        "macd": {
            "macd": line(macd_disp["macd"]),
            "signal": line(macd_disp["signal"]),
            "hist": line(macd_disp["hist"]),
        },
        "rsi": {"period": config.RSI_PERIOD, "data": line(rsi_disp)},
        "vpvr": {"rows": config.VPVR_ROWS, "data": vpvr(df_disp)},
    }

