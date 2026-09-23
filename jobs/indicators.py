"""Technical indicator calculations: EMA, MACD, RSI and VPVR.

All functions operate on a pandas DataFrame with the standard yfinance
columns (Open, High, Low, Close, Volume) indexed by date.
"""
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from . import config


def ema(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(span=length, adjust=False).mean()


def macd(close: pd.Series,
         fast: int = config.MACD_FAST,
         slow: int = config.MACD_SLOW,
         signal: int = config.MACD_SIGNAL) -> pd.DataFrame:
    macd_line = ema(close, fast) - ema(close, slow)
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    hist = macd_line - signal_line
    return pd.DataFrame({
        "macd": macd_line,
        "signal": signal_line,
        "hist": hist,
    })


def rsi(close: pd.Series, period: int = config.RSI_PERIOD) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    # Wilder's smoothing
    avg_gain = gain.ewm(alpha=1.0 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out = 100.0 - (100.0 / (1.0 + rs))
    return out.fillna(50.0)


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

