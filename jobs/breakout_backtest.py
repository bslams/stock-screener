"""Backtest the range-breakout signal (jobs/breakout.py) on S&P 500 weekly bars.

Every breakout is bought at the NEXT week's open (the signal needs the weekly
close, so the earliest realistic fill is Monday's open) and scored by its
forward return after 4 / 13 / 26 / 52 weeks. Each return is also compared
with the equal-weight average return of all stocks bought the same week
("excess"), so breakouts that cluster in bull markets aren't credited for
simply riding the market.

Two baselines:
  Any week          buying every stock every week.
  New 3-year high   the naive version of the signal: the first weekly close
                    >= 1% above the highest close of the prior 3 years, with
                    none of the tests / base / depth rules.

Data: ~30 years of weekly OHLCV per current S&P 500 stock from Yahoo, cached
in jobs/.cache/weekly/ (refreshed when older than REFRESH_DAYS). Current
constituents only, so stocks that dropped out of the index are missing
(survivorship bias: flatters every row, the baselines included).

Usage:
    python -m jobs.breakout_backtest        # writes docs/breakout-signal-backtest.md
"""
import re
import sys
import time
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from . import breakout
from . import config
from . import fetch_data

WEEKLY_CACHE = config.CACHE_DIR / "weekly"
REFRESH_DAYS = 3
OUT_FILE = config.REPO_ROOT / "docs" / "breakout-signal-backtest.md"
EVAL_START = pd.Timestamp("2000-01-01")
SPLIT_YEAR = 2012
HORIZONS = (4, 13, 26, 52)
FIELDS = ("Open", "High", "Low", "Close", "Volume")


# ---------------------------------------------------------------- data

def _load_symbol(sym: str) -> Optional[pd.DataFrame]:
    f = WEEKLY_CACHE / "{}.csv.gz".format(re.sub(r"[^\w.-]", "_", sym))
    if f.exists() and time.time() - f.stat().st_mtime < REFRESH_DAYS * 86400:
        return pd.read_csv(f, index_col=0, parse_dates=True)
    df = fetch_data.fetch_history(sym, "1wk", "30y")   # "max" returns quarterly bars
    time.sleep(0.15)
    if df is None or df.empty:
        return None
    df = breakout.weekly_bars(df)[list(FIELDS)]
    WEEKLY_CACHE.mkdir(parents=True, exist_ok=True)
    df.to_csv(f, compression="gzip")
    return df


def _week_start(idx: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return idx.to_period("W-SUN").start_time


def load_universe():
    """Wide weekly frames {field: DataFrame[week x symbol]} + sectors."""
    tickers = fetch_data.get_sp500_tickers()
    frames, sectors = {}, {}
    for n, t in enumerate(tickers, 1):
        df = _load_symbol(t["symbol"])
        if df is None or len(df) < breakout.Params().lookback_weeks + 10:
            continue
        df = df.copy()
        df.index = _week_start(df.index)
        df = df[~df.index.duplicated(keep="last")]
        frames[t["symbol"]] = df
        sectors[t["symbol"]] = t.get("sector", "")
        if n % 100 == 0:
            print("[breakout_bt] loaded {}/{}".format(n, len(tickers)))
    wide = {f: pd.DataFrame({s: d[f] for s, d in frames.items()}).sort_index() for f in FIELDS}
    return wide, sectors


def _drop_unfinished_week(wide: Dict[str, pd.DataFrame]) -> Dict[str, pd.DataFrame]:
    last = wide["Close"].index[-1]
    if breakout._provisional(last):
        return {f: d.iloc[:-1] for f, d in wide.items()}
    return wide


def market_regime(index: pd.DatetimeIndex) -> pd.Series:
    """True where the S&P 500 index closed above its 40-week average."""
    spx = fetch_data.fetch_history("^GSPC", "1wk", "30y")
    spx = breakout.weekly_bars(spx)
    spx.index = _week_start(spx.index)
    spx = spx[~spx.index.duplicated(keep="last")]["Close"]
    up = spx > spx.rolling(40).mean()
    return up.reindex(index).ffill().fillna(False).astype(bool)


# ---------------------------------------------------------------- events

def detector_events(wide, p: breakout.Params) -> pd.DataFrame:
    rows = []
    pos = {d: k for k, d in enumerate(wide["Close"].index)}
    for sym in wide["Close"].columns:
        df = pd.DataFrame({f: wide[f][sym] for f in FIELDS}).dropna(subset=["High", "Low", "Close"])
        if len(df) <= p.lookback_weeks:
            continue
        for b in breakout.find_breakouts(df, p):
            d = df.index[b["i"]]
            if d < EVAL_START:
                continue
            rows.append({"symbol": sym, "pos": pos[d], "date": d, "R": b["resistance"],
                         "touches": b["touches"], "base_weeks": b["base_weeks"],
                         "depth_pct": b["depth_pct"], "vol_ratio": b["vol_ratio"],
                         "close": b["close"]})
    return pd.DataFrame(rows)


def naive_events(wide, p: breakout.Params) -> pd.DataFrame:
    """First weekly close >= 1% above the prior 3-year highest close."""
    C = wide["Close"]
    prior_max = C.shift(1).rolling(p.lookback_weeks, min_periods=p.lookback_weeks).max()
    above = C >= prior_max * (1 + p.breakout_buffer)
    first = above & ~above.shift(1, fill_value=False)
    first &= (C.index >= EVAL_START)[:, None]
    rows = []
    cols = list(C.columns)
    for k, j in zip(*np.nonzero(first.to_numpy())):
        rows.append({"symbol": cols[j], "pos": int(k), "date": C.index[k],
                     "R": float(prior_max.iat[k, j]), "close": float(C.iat[k, j])})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- forward stats

class Forward:
    """Forward returns from entry at the next week's open, for every stock-week."""

    def __init__(self, wide):
        O, L, C = wide["Open"], wide["Low"], wide["Close"]
        O = O.where(O > 0)
        entry = O.shift(-1)   # signal week k -> buy at open of week k+1
        self.C, self.L, self.entry = C.to_numpy(), L.to_numpy(), entry.to_numpy()
        self.ret, self.excess, self.dip = {}, {}, {}
        for h in HORIZONS:
            r = C.shift(-h) / entry - 1                       # close of week k+h
            self.ret[h] = r.to_numpy()
            self.excess[h] = (r.sub(r.mean(axis=1), axis=0)).to_numpy()
            lo = L[::-1].rolling(h, min_periods=1).min()[::-1].shift(-1)  # min low weeks k+1..k+h
            self.dip[h] = (lo / entry - 1).to_numpy()
        self.cols = {s: j for j, s in enumerate(C.columns)}
        self.index = C.index

    def attach(self, ev: pd.DataFrame) -> pd.DataFrame:
        if ev.empty:
            return ev
        k = ev["pos"].to_numpy()
        j = ev["symbol"].map(self.cols).to_numpy()
        ev = ev.copy()
        for h in HORIZONS:
            ev["ret%d" % h] = self.ret[h][k, j]
            ev["exc%d" % h] = self.excess[h][k, j]
            ev["dip%d" % h] = self.dip[h][k, j]
        ev["entry"] = self.entry[k, j]
        ev["ext_pct"] = (ev["close"] / ev["R"] - 1) * 100
        # Failed breakout: a weekly close back below the ceiling within 13 weeks.
        n = len(self.index)
        failed = np.full(len(ev), np.nan)
        for t, (kk, jj, R) in enumerate(zip(k, j, ev["R"].to_numpy())):
            if kk + 13 < n:
                failed[t] = float(np.nanmin(self.C[kk + 1:kk + 14, jj]) < R)
        ev["failed13"] = failed
        return ev


def summarize(ev: pd.DataFrame, years: float) -> Dict[str, float]:
    def med(c):
        return float(np.nanmedian(ev[c])) * 100 if c in ev and ev[c].notna().any() else np.nan

    def pct(mask_col, cond):
        s = ev[mask_col].dropna()
        return float(cond(s).mean()) * 100 if len(s) else np.nan
    out = {"n": len(ev), "per_year": len(ev) / years}
    for h in HORIZONS:
        out["med%d" % h] = med("ret%d" % h)
    out["mean26"] = float(np.nanmean(ev["ret26"])) * 100 if ev["ret26"].notna().any() else np.nan
    out["win26"] = pct("ret26", lambda s: s > 0)
    out["exc13"] = med("exc13")
    out["exc26"] = med("exc26")
    out["mexc26"] = float(np.nanmean(ev["exc26"])) * 100 if ev["exc26"].notna().any() else np.nan
    out["beat26"] = pct("exc26", lambda s: s > 0)
    out["dip13"] = med("dip13")
    out["failed13"] = float(np.nanmean(ev["failed13"])) * 100 if "failed13" in ev and ev["failed13"].notna().any() else np.nan
    return out


def any_week_summary(fw: Forward, years: float) -> Dict[str, float]:
    k0 = int(np.searchsorted(fw.index, EVAL_START))
    def flat(a):
        v = a[k0:].ravel()
        return v[~np.isnan(v)]
    r26, e26 = flat(fw.ret[26]), flat(fw.excess[26])
    out = {"n": len(r26), "per_year": len(r26) / years}
    for h in HORIZONS:
        out["med%d" % h] = float(np.median(flat(fw.ret[h]))) * 100
    out.update({
        "mean26": float(r26.mean()) * 100, "win26": float((r26 > 0).mean()) * 100,
        "exc13": float(np.median(flat(fw.excess[13]))) * 100,
        "exc26": float(np.median(e26)) * 100, "mexc26": float(e26.mean()) * 100,
        "beat26": float((e26 > 0).mean()) * 100,
        "dip13": float(np.median(flat(fw.dip[13]))) * 100, "failed13": np.nan,
    })
    return out


# ---------------------------------------------------------------- trade exits

def simulate(ev: pd.DataFrame, wide, rule: str, max_weeks: int = 52) -> Dict[str, float]:
    """Per-trade result of an exit rule. Excess = trade return minus the
    equal-weight universe's return over the same weeks."""
    C = wide["Close"].to_numpy()
    cols = {s: j for j, s in enumerate(wide["Close"].columns)}
    wk_ret = wide["Close"].pct_change().mean(axis=1).fillna(0).to_numpy()
    idx = np.cumprod(1 + wk_ret)
    n = len(C)
    rets, excs, holds = [], [], []
    for _, e in ev.iterrows():
        k, j, R, entry = int(e["pos"]), cols[e["symbol"]], e["R"], e["entry"]
        if not np.isfinite(entry) or k + max_weeks >= n:
            continue
        exit_k = k + max_weeks
        if rule != "hold":
            stop = {"close_below": R, "close_below_5": R * 0.95,
                    "close_below_10": R * 0.90}[rule]
            for t in range(k + 1, k + max_weeks + 1):
                if C[t, j] < stop:
                    exit_k = t
                    break
        r = C[exit_k, j] / entry - 1
        m = idx[exit_k] / idx[k] - 1
        rets.append(r)
        excs.append(r - m)
        holds.append(exit_k - k)
    rets, excs = np.array(rets), np.array(excs)
    return {"n": len(rets), "mean": rets.mean() * 100, "median": np.median(rets) * 100,
            "win": (rets > 0).mean() * 100, "mexc": excs.mean() * 100,
            "medexc": np.median(excs) * 100, "beat": (excs > 0).mean() * 100,
            "hold": float(np.mean(holds)),
            "worst10": np.percentile(rets, 10) * 100}


# ---------------------------------------------------------------- formatting

def _p(v, sign=True, d=1):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "–"
    return ("{:+.%df}%%" % d if sign else "{:.%df}%%" % d).format(v)


HEAD = ("| {} | Signals | Per year | Median 4w | Median 13w | Median 26w | Median 52w | "
        "Win 26w | Median excess 13w | Median excess 26w | Mean excess 26w | Beat market 26w | "
        "Median worst dip 13w | Failed ≤ 13w |\n"
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")


def _row(label: str, s: Dict[str, float]) -> str:
    return "| {} | {:,} | {:.1f} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
        label, s["n"], s["per_year"], _p(s["med4"]), _p(s["med13"]), _p(s["med26"]),
        _p(s["med52"]), _p(s["win26"], False, 0), _p(s["exc13"]), _p(s["exc26"]),
        _p(s["mexc26"]), _p(s["beat26"], False, 0), _p(s["dip13"]), _p(s["failed13"], False, 0))


def _bucket_table(title: str, ev: pd.DataFrame, labels: pd.Series, order: List[str],
                  years: float) -> List[str]:
    lines = ["### " + title, "", HEAD.format("Group")]
    for lab in order:
        sub = ev[labels == lab]
        if len(sub) >= 20:
            lines.append(_row(lab, summarize(sub, years)))
        elif len(sub):
            lines.append("| {} | {:,} | too few signals |  |  |  |  |  |  |  |  |  |  |  |".format(lab, len(sub)))
    return lines + [""]


def _cut(s: pd.Series, edges, labels) -> pd.Series:
    return pd.cut(s, edges, labels=labels, right=False).astype(str)


# ---------------------------------------------------------------- main

def main(argv: List[str]) -> None:
    p = breakout.Params()
    wide, sectors = load_universe()
    wide = _drop_unfinished_week(wide)
    idx = wide["Close"].index
    years = (idx[-1] - EVAL_START).days / 365.25
    print("[breakout_bt] {} stocks, {} weeks ({} -> {})".format(
        wide["Close"].shape[1], len(idx), idx[0].date(), idx[-1].date()))

    fw = Forward(wide)
    ev = fw.attach(detector_events(wide, p))
    naive = fw.attach(naive_events(wide, p))
    up = market_regime(idx)
    ev["regime"] = np.where(up.to_numpy()[ev["pos"].to_numpy()], "S&P 500 above 40w avg",
                            "S&P 500 below 40w avg")
    ev["sector"] = ev["symbol"].map(sectors)
    print("[breakout_bt] {:,} detector breakouts, {:,} naive new-highs".format(len(ev), len(naive)))

    base = any_week_summary(fw, years)
    s_ev, s_naive = summarize(ev, years), summarize(naive, years)

    vol_ok = ev["vol_ratio"].fillna(0) >= 1.5
    early = ev["date"].dt.year <= SPLIT_YEAR
    n_early = naive["date"].dt.year <= SPLIT_YEAR
    y1 = (pd.Timestamp("%d-12-31" % SPLIT_YEAR) - EVAL_START).days / 365.25
    y2 = years - y1

    L: List[str] = []
    L += ["# Range Breakout Signal — S&P 500 Backtest Report", "",
          "Generated {} · weekly bars {} → {} ({:.1f} years scored) · {} current S&P 500 stocks · "
          "signal logic: `jobs/breakout.py` · runner: `python -m jobs.breakout_backtest`".format(
              pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"), EVAL_START.date(),
              idx[-1].date(), years, wide["Close"].shape[1]), "",
          "## 1. What is being tested", "",
          "A **breakout** is the first weekly close ≥ {:.0f}% above the ceiling R, where R is the highest "
          "weekly close of the prior {} weeks, and the ceiling was tested ≥ {} times (weekly high within "
          "{:.0f}% of R, separated by pullbacks ≥ {:.0f}% below R), with ≥ {} weeks from the first test to "
          "the breakout and the box low no more than {:.0f}% below R.".format(
              p.breakout_buffer * 100, p.lookback_weeks, p.min_touches, p.touch_tol * 100,
              p.pullback_pct * 100, p.min_base_weeks, p.max_depth * 100), "",
          "Every signal is bought at the **next week's open** (the weekly close is needed to know the "
          "signal fired).", "",
          "| Term | Meaning |", "| --- | --- |",
          "| **Median Nw** | Median return N weeks after entry (4w ≈ 1 month, 13w ≈ 3 months, 26w ≈ 6 months, 52w ≈ 1 year). |",
          "| **Win 26w** | % of signals in profit after 26 weeks. |",
          "| **Median excess** | Signal's return minus the average return of all stocks bought the same week. Positive = it beat the market at that moment. **The number that matters most.** |",
          "| **Mean excess** | Same, averaged: captures the big winners a median ignores. |",
          "| **Beat market 26w** | % of signals with positive 26-week excess. |",
          "| **Median worst dip 13w** | Typical deepest drop below entry (weekly lows) within 13 weeks. |",
          "| **Failed ≤ 13w** | % of breakouts with a weekly close back below the ceiling within 13 weeks. |", "",
          "Compare rows with the **Any week** baseline, not with zero: single-stock returns are skewed, "
          "so even a random week has a negative median excess and beats the market less than half the time.", "",
          "## 2. Main result", "", HEAD.format("Signal"),
          _row("Any week, same stocks (baseline)", base),
          _row("New 3-year closing high (naive breakout)", s_naive),
          _row("**Range breakout** (tested ceiling, long base)", s_ev),
          _row("Range breakout + volume ≥ 1.5× 20w avg", summarize(ev[vol_ok], years)),
          _row("Range breakout + S&P 500 above 40w avg", summarize(ev[ev["regime"].str.contains("above")], years)),
          "",
          "## 3. Out-of-sample check", "",
          "Thresholds were chosen by judgment, not fitted, but a real edge should still show up in both halves.", "",
          HEAD.format("Signal / period"),
          _row("Naive new high, 2000–{}".format(SPLIT_YEAR), summarize(naive[n_early], y1)),
          _row("Naive new high, {}–{}".format(SPLIT_YEAR + 1, idx[-1].year), summarize(naive[~n_early], y2)),
          _row("Range breakout, 2000–{}".format(SPLIT_YEAR), summarize(ev[early], y1)),
          _row("Range breakout, {}–{}".format(SPLIT_YEAR + 1, idx[-1].year), summarize(ev[~early], y2)),
          "",
          "## 4. What makes a breakout better or worse", ""]

    L += _bucket_table("4a. Breakout-week volume vs its 20-week average", ev,
                       _cut(ev["vol_ratio"].fillna(0), [0, 0.8, 1.2, 1.5, 2, np.inf],
                            ["< 0.8×", "0.8–1.2×", "1.2–1.5×", "1.5–2×", "≥ 2×"]),
                       ["< 0.8×", "0.8–1.2×", "1.2–1.5×", "1.5–2×", "≥ 2×"], years)
    L += _bucket_table("4b. Number of ceiling tests", ev,
                       _cut(ev["touches"], [3, 4, 6, 10, np.inf], ["3", "4–5", "6–9", "10+"]),
                       ["3", "4–5", "6–9", "10+"], years)
    L += _bucket_table("4c. Base length (first test → breakout)", ev,
                       _cut(ev["base_weeks"], [52, 78, 104, 130, np.inf],
                            ["52–77 wk", "78–103 wk", "104–129 wk", "130+ wk"]),
                       ["52–77 wk", "78–103 wk", "104–129 wk", "130+ wk"], years)
    L += _bucket_table("4d. Box depth (box low below the ceiling)", ev,
                       _cut(ev["depth_pct"], [0, 20, 30, 40, 51], ["< 20%", "20–30%", "30–40%", "40–50%"]),
                       ["< 20%", "20–30%", "30–40%", "40–50%"], years)
    L += _bucket_table("4e. How far the breakout week closed above the ceiling", ev,
                       _cut(ev["ext_pct"], [0, 3, 6, 10, np.inf], ["1–3%", "3–6%", "6–10%", "≥ 10%"]),
                       ["1–3%", "3–6%", "6–10%", "≥ 10%"], years)
    L += _bucket_table("4f. Market trend at the breakout", ev, ev["regime"],
                       ["S&P 500 above 40w avg", "S&P 500 below 40w avg"], years)
    sect = ev["sector"].fillna("").replace("", "Unknown")
    L += _bucket_table("4g. Sector", ev, sect, sorted(sect.unique()), years)

    L += ["## 5. Exit rules", "",
          "Buy at the next week's open, sell at a weekly close that breaks the rule, otherwise sell after "
          "52 weeks. Excess = trade return minus the equal-weight universe over the same weeks.", "",
          "| Exit rule | Trades | Mean return | Median return | Win | Mean excess | Median excess | "
          "Beat market | Avg weeks held | Worst 10% of trades |",
          "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    rules = [("hold", "Hold 52 weeks, no stop"),
             ("close_below", "Weekly close below the ceiling"),
             ("close_below_5", "Weekly close 5% below the ceiling"),
             ("close_below_10", "Weekly close 10% below the ceiling")]
    for key, label in rules:
        s = simulate(ev, wide, key)
        L.append("| {} | {:,} | {} | {} | {} | {} | {} | {} | {:.1f} | {} |".format(
            label, s["n"], _p(s["mean"]), _p(s["median"]), _p(s["win"], False, 0), _p(s["mexc"]),
            _p(s["medexc"]), _p(s["beat"], False, 0), s["hold"], _p(s["worst10"])))
    s = simulate(ev[vol_ok], wide, "close_below_5")
    L.append("| Volume ≥ 1.5× only, close 5% below the ceiling | {:,} | {} | {} | {} | {} | {} | {} | {:.1f} | {} |".format(
        s["n"], _p(s["mean"]), _p(s["median"]), _p(s["win"], False, 0), _p(s["mexc"]),
        _p(s["medexc"]), _p(s["beat"], False, 0), s["hold"], _p(s["worst10"])))

    L += ["", "## 6. Caveats", "",
          "- **Survivorship bias:** only today's S&P 500 members are tested. Companies that broke out "
          "and later collapsed out of the index are missing, which flatters every row (baselines too).",
          "- **No costs or slippage**; gaps beyond a stop level are taken at the weekly close.",
          "- **Overlapping signals:** breakouts cluster in strong markets, so the signals aren't independent "
          "and the effective sample is smaller than the count suggests.",
          "- Thresholds were set by judgment from one example chart (DIS, Nov 2026), not fitted to this data.", ""]

    OUT_FILE.write_text("\n".join(L), encoding="utf-8")
    ev.to_csv(config.CACHE_DIR / "breakout_events.csv", index=False)
    print("[breakout_bt] -> {}".format(OUT_FILE))


if __name__ == "__main__":
    main(sys.argv[1:])
