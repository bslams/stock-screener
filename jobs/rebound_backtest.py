"""Backtest the rebound / turnaround signals (jobs/rebound.py) on S&P 500 daily closes.

Every signal is scored by the stock's forward return measured from the NEXT
day's close (the email arrives after the close, so same-day entry would be
optimistic). Forward returns are also compared with the equal-weight average
forward return of the whole universe from the same date ("excess"), so
signals that cluster at market-wide bottoms (2009, March 2020) aren't
credited for simply catching the whole market's rebound.

Data: ~30 years of daily close + volume per stock from Yahoo, cached in
jobs/.cache/daily/ (refreshed when older than REFRESH_DAYS), and point-in-time
annual fundamentals from SEC EDGAR (jobs/edgar_fundamentals.py, cached in
jobs/.cache/edgar/). Nothing is written to Redis.

Usage:
    python -m jobs.rebound_backtest                 # writes docs/rebound-signal-backtest.md
    python -m jobs.rebound_backtest --start 2010-01-01
"""
import itertools
import json
import re
import sys
import time
import warnings
from dataclasses import replace
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from . import config
from . import edgar_fundamentals
from . import fetch_data
from . import notify
from . import rebound
from .rebound import Params

DAILY_CACHE = config.CACHE_DIR / "daily"
REFRESH_DAYS = 3
OUT_FILE = config.REPO_ROOT / "docs" / "rebound-signal-backtest.md"
HORIZONS = (20, 60, 120)
WARMUP_YEARS = 3    # history loaded before the evaluation start, for EMA200 / 52w high


def _symbols() -> List[str]:
    data = json.loads(config.SCREENER_JSON.read_text(encoding="utf-8"))
    return [r["symbol"] for r in data.get("all", [])]


def _sectors() -> Dict[str, str]:
    data = json.loads(config.SCREENER_JSON.read_text(encoding="utf-8"))
    return {r["symbol"]: r.get("sector") or "" for r in data.get("all", [])}


def _load_symbol(sym: str) -> Optional[pd.DataFrame]:
    """Daily Close + Volume (~30 years), cached in jobs/.cache/daily/."""
    f = DAILY_CACHE / "{}.csv.gz".format(re.sub(r"[^\w.-]", "_", sym))
    if f.exists() and time.time() - f.stat().st_mtime < REFRESH_DAYS * 86400:
        return pd.read_csv(f, index_col=0, parse_dates=True)
    df = fetch_data.fetch_history(sym, "1d", "30y")   # "max" silently returns monthly bars
    if df is None or df.empty:
        return pd.read_csv(f, index_col=0, parse_dates=True) if f.exists() else None
    df = df[["Close", "Volume"]].copy()
    df.index = pd.to_datetime(df.index).normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    DAILY_CACHE.mkdir(parents=True, exist_ok=True)
    df.to_csv(f, compression="gzip")
    time.sleep(0.2)
    return df


def load_prices(since: pd.Timestamp):
    """(close, volume) wide DataFrames: dates x symbols."""
    closes, vols = {}, {}
    syms = _symbols()
    for i, sym in enumerate(syms, 1):
        df = _load_symbol(sym)
        if i % 100 == 0:
            print("[rebound-bt] prices {}/{}".format(i, len(syms)))
        if df is None or len(df) <= 300:
            continue
        df = df[df.index >= since]
        closes[sym] = df["Close"].astype(float)
        vols[sym] = df["Volume"].astype(float)
    close = pd.DataFrame(closes).sort_index().ffill()  # holiday gaps only; pre-IPO NaNs stay
    volume = pd.DataFrame(vols).reindex(close.index)   # no fill: a missing day has no volume
    return close, volume


class Lab:
    """Pre-computes forward returns once, then scores any signal mask."""

    def __init__(self, close: pd.DataFrame, eval_start: pd.Timestamp):
        self.close = close
        self.dates = close.index
        self.in_window = np.asarray(close.index >= eval_start)
        self.base = rebound.base_frame(close)
        self.trig_cache: Dict[float, Dict[str, pd.DataFrame]] = {}

        entry = close.shift(-1)
        self.fwd, self.excess = {}, {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for h in HORIZONS:
                f = ((close.shift(-(1 + h)) / entry - 1.0) * 100.0).to_numpy()
                self.fwd[h] = f
                self.excess[h] = f - np.nanmean(f, axis=1)[:, None]
        future_min = close.rolling(60).min().shift(-61)   # min close of bars t+2..t+61
        self.mae = (np.minimum(future_min / entry - 1.0, 0.0) * 100.0).to_numpy()
        self.drawdown = self.base["drawdown"].to_numpy()

        # Market regime: equal-weight universe index vs its 200-day average.
        ret = close.pct_change(fill_method=None).clip(-0.5, 0.5).mean(axis=1).fillna(0.0)
        idx = (1.0 + ret).cumprod()
        self.market_up = np.asarray(idx > idx.rolling(200).mean())

    def triggers(self, rsi_low: float) -> Dict[str, pd.DataFrame]:
        if rsi_low not in self.trig_cache:
            self.trig_cache[rsi_low] = rebound.triggers(self.base, rsi_low)
        return self.trig_cache[rsi_low]

    def events(self, mask: pd.DataFrame) -> Dict[str, np.ndarray]:
        r, c = np.nonzero(mask.to_numpy() & self.in_window[:, None])
        ev = {"r": r, "c": c, "mae": self.mae[r, c], "drawdown": self.drawdown[r, c],
              "market_up": self.market_up[r]}
        for h in HORIZONS:
            ev["fwd{}".format(h)] = self.fwd[h][r, c]
            ev["ex{}".format(h)] = self.excess[h][r, c]
        return ev

    def years(self) -> float:
        d = self.dates[self.in_window]
        return max((d[-1] - d[0]).days / 365.25, 1e-9)


def summarize(ev: Dict[str, np.ndarray], years: float) -> Dict[str, float]:
    out = {"n": len(ev["r"]), "per_year": len(ev["r"]) / years,
           "stocks": len(np.unique(ev["c"])) if len(ev["c"]) else 0}
    for h in HORIZONS:
        f = ev["fwd{}".format(h)]
        f = f[~np.isnan(f)]
        e = ev["ex{}".format(h)]
        e = e[~np.isnan(e)]
        out["med{}".format(h)] = float(np.median(f)) if len(f) else np.nan
        out["win{}".format(h)] = float((f > 0).mean() * 100) if len(f) else np.nan
        out["ex{}".format(h)] = float(np.median(e)) if len(e) else np.nan
        out["beat{}".format(h)] = float((e > 0).mean() * 100) if len(e) else np.nan
    m = ev["mae"][~np.isnan(ev["mae"])]
    out["mae"] = float(np.median(m)) if len(m) else np.nan
    out["mae20"] = float((m <= -20).mean() * 100) if len(m) else np.nan
    return out


def subset(ev: Dict[str, np.ndarray], keep: np.ndarray) -> Dict[str, np.ndarray]:
    return {k: v[keep] for k, v in ev.items()}


# ---------------------------------------------------------------- formatting

def _p(v, sign=True, d=1):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "-"
    return ("{:+.%df}%%" % d if sign else "{:.%df}%%" % d).format(v)


def _row(label: str, s: Dict[str, float]) -> str:
    return "| {} | {:,} | {:.1f} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
        label, s["n"], s["per_year"], _p(s["med20"]), _p(s["med60"]), _p(s["med120"]),
        _p(s["win60"], sign=False, d=0), _p(s["ex60"]), _p(s["beat60"], sign=False, d=0),
        _p(s["mae"]), _p(s["mae20"], sign=False, d=0))


MAIN_HEAD = ("| Signal | Signals | Per year | Median 20d | Median 60d | Median 120d "
             "| Win 60d | Median excess 60d | Beat market 60d | Median worst dip 60d "
             "| Dip ≥ 20% |\n| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: "
             "| ---: | ---: |")


def _group_table(title: str, ev: Dict[str, np.ndarray], keys: np.ndarray, order: List,
                 years: float) -> List[str]:
    lines = ["| {} | Signals | Median 60d | Win 60d | Median excess 60d | Beat market 60d "
             "| Median worst dip 60d |".format(title),
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for k in order:
        s = summarize(subset(ev, keys == k), years)
        if s["n"] == 0:
            continue
        lines.append("| {} | {:,} | {} | {} | {} | {} | {} |".format(
            k, s["n"], _p(s["med60"]), _p(s["win60"], sign=False, d=0), _p(s["ex60"]),
            _p(s["beat60"], sign=False, d=0), _p(s["mae"])))
    return lines


DEPTH_BUCKETS = ["40–50%", "50–70%", "70%+"]


def _depth_bucket(dd: np.ndarray) -> np.ndarray:
    return np.select([dd < 50, dd < 70], DEPTH_BUCKETS[:2], DEPTH_BUCKETS[2])


FUND_LABELS = {"pe": "P/E", "pbv": "P/BV", "de": "D/E (liabilities / equity)", "roe": "ROE",
               "roa": "ROA", "revenue": "Revenue", "net_profit": "Net profit"}


def _split_table(lab: "Lab", rows, splits) -> List[str]:
    """Markdown table: each row's stats in every (from_year, to_year) window."""
    year_of = lab.dates.year.to_numpy()
    tags = ["{}–{}".format(a, str(b)[2:]) for a, b in splits]
    head = "| Signal | " + " | ".join(
        "{0} signals | {0} median 60d | {0} win | {0} excess | {0} beat mkt".format(t)
        for t in tags) + " | Worst dip 60d | Dip ≥ 20% |"
    lines = [head, "| --- |" + " ---: |" * (5 * len(splits) + 2)]
    for label, mask in rows:
        ev = lab.events(mask)
        y = year_of[ev["r"]]
        cells = []
        for lo, hi in splits:
            st = summarize(subset(ev, (y >= lo) & (y <= hi)), hi - lo + 1)
            cells += ["{:,}".format(st["n"]), _p(st["med60"]), _p(st["win60"], sign=False, d=0),
                      _p(st["ex60"]), _p(st["beat60"], sign=False, d=0)]
        tot = summarize(subset(ev, (y >= splits[0][0]) & (y <= splits[-1][1])), 1)
        cells += [_p(tot["mae"]), _p(tot["mae20"], sign=False, d=0)]
        lines.append("| {} | {} |".format(label, " | ".join(cells)))
    return lines


TAKE_PROFIT, STOP_LOSS, MAX_HOLD = 0.30, 0.35, 250


def trade_log(lab: "Lab", mask: pd.DataFrame, tp: float = TAKE_PROFIT, sl: float = STOP_LOSS,
              max_hold: int = MAX_HOLD, full_window_only: bool = True) -> List[Dict]:
    """Buy at the next day's close; sell at +tp, at -sl, or after max_hold bars.

    With full_window_only, signals too recent to have a full max_hold window are
    skipped (keeping only quick winners from that period would bias the stats);
    otherwise they are reported as "open" at the latest close.
    """
    c_arr = lab.close.to_numpy(dtype=float)
    n = c_arr.shape[0]
    out = []
    for r, c in zip(*np.nonzero(mask.to_numpy() & lab.in_window[:, None])):
        e = r + 1
        full = e + max_hold < n
        if e >= n - 1 or np.isnan(c_arr[e, c]) or (full_window_only and not full):
            continue
        path = c_arr[e + 1:min(n, e + max_hold + 1), c] / c_arr[e, c] - 1.0
        hit = np.nonzero((path >= tp) | (path <= -sl))[0]
        if len(hit):
            k = hit[0]
            reason = "take profit" if path[k] >= tp else "stop-loss"
        elif full:
            k, reason = max_hold - 1, "time limit"
        else:
            k, reason = len(path) - 1, "open"
        out.append({"r": r, "c": c, "entry": c_arr[e, c], "exit_i": e + 1 + k,
                    "exit": c_arr[e + 1 + k, c], "ret": path[k] * 100.0, "reason": reason,
                    "days": k + 1})
    return out


def simulate_exit(lab: "Lab", mask: pd.DataFrame, since_year: int) -> Dict[str, float]:
    year_of = lab.dates.year.to_numpy()
    trades = [t for t in trade_log(lab, mask) if year_of[t["r"]] >= since_year]
    if not trades:
        return {"n": 0}
    rets = np.array([t["ret"] for t in trades])
    return {"n": len(rets), "win": (rets > 0).mean() * 100, "avg": np.clip(rets, -100, 300).mean(),
            "median": np.median(rets), "p10": np.percentile(rets, 10),
            "days": np.mean([t["days"] for t in trades])}


def _example_alerts(lab, strong, good, pts, pit, fscore, has_f) -> List[str]:
    """Section 9: what alerts look like, and how the latest completed ones played out."""
    close, dates = lab.close, lab.dates
    c_arr = close.to_numpy(dtype=float)
    n = len(dates)
    rsi = lab.base["rsi"].to_numpy()
    dd = lab.base["drawdown"].to_numpy()
    strong_np = strong.to_numpy()
    alert = strong | good
    pts_np = {k: v.to_numpy() for k, v in pts.items()}
    fund_cols = {key: (label, opts) for label, key, opts in notify._FUNDAMENTAL_COLS}
    cur = {m: pit["cur"][m].to_numpy() for m in fund_cols}
    avg = {m: pit["avg"][m].to_numpy() for m in fund_cols}
    fscore_np, has_f_np = fscore.to_numpy(), has_f.to_numpy()
    tier = lambda r, c: "**Strong**" if strong_np[r, c] else "Good"

    def fund(m, r, c):
        """'current (5y avg)' exactly as the movers table formats it."""
        opts = fund_cols[m][1]
        fmt = notify._fmt_money if opts.get("money") else (
            lambda v: notify._fmt(v, opts.get("suffix", "")))
        val = lambda v: None if not np.isfinite(v) else float(v)
        return "{} ({})".format(fmt(val(cur[m][r, c])), fmt(val(avg[m][r, c])))

    # The columns asked for first (ROE, Net profit), then the movers table's other
    # fundamentals in its own order -- each metric shown once.
    lead = ["roe", "net_profit"]
    rest = [m for m in fund_cols if m not in lead]
    L = ["## 9. Example alerts", "",
         "### What an alert looks like (latest Strong / Good signals)", "",
         "This is the information the daily alert would carry for each stock. *Since signal* "
         "is from the next day's close (the assumed entry) to {}. Fundamentals are shown as "
         "current (5-year average), formatted like the movers table; *Fundamentals* is how "
         "many of the 7 beat their 5-year average. The plan for each alert: take profit at "
         "+{:.0f}%, stop-loss at −{:.0f}%, otherwise sell after {} trading days (~1 year)."
         .format(dates[-1].date(), TAKE_PROFIT * 100, STOP_LOSS * 100, MAX_HOLD), "",
         "| Date | Symbol | Tier | Close | Below 52w high | RSI | Points | Fundamentals | "
         + " | ".join(fund_cols[m][0] for m in lead) + " | Since signal | "
         + " | ".join(fund_cols[m][0] for m in rest) + " |",
         "| --- | --- | --- | ---: | ---: | ---: | --- | ---: |"
         + " ---: |" * (len(lead) + 1 + len(rest))]
    ev = lab.events(alert)
    for i in np.argsort(ev["r"])[::-1][:12]:
        r, c = ev["r"][i], ev["c"][i]
        so_far = _p((c_arr[-1, c] / c_arr[r + 1, c] - 1) * 100) if r + 1 < n - 1 else "-"
        L.append("| {} | {} | {} | {:.2f} | {:.0f}% | {:.0f} | {} | {} | {} | {} | {} |".format(
            dates[r].date(), close.columns[c], tier(r, c), c_arr[r, c], dd[r, c], rsi[r, c],
            ", ".join(k for k in pts_np if pts_np[k][r, c]),
            "{}/7".format(fscore_np[r, c]) if has_f_np[r, c] else "n/a",
            " | ".join(fund(m, r, c) for m in lead), so_far,
            " | ".join(fund(m, r, c) for m in rest)))
    L.append("")

    trades = sorted(trade_log(lab, alert), key=lambda t: t["r"])[-20:]
    L += ["### How past alerts played out (the 20 most recent with a full year of results)", "",
          "Not hand-picked: these are simply the latest Strong / Good alerts old enough for the "
          "+{:.0f}% / −{:.0f}% / {}-day plan to have finished.".format(
              TAKE_PROFIT * 100, STOP_LOSS * 100, MAX_HOLD), "",
          "| Signal date | Symbol | Tier | Bought at | Sold on | Sold at | Result "
          "| How it ended | Days held |",
          "| --- | --- | --- | ---: | --- | ---: | ---: | --- | ---: |"]
    for t in trades:
        r, c = t["r"], t["c"]
        L.append("| {} | {} | {} | {:.2f} | {} | {:.2f} | {} | {} | {} |".format(
            dates[r].date(), close.columns[c], tier(r, c), t["entry"],
            dates[t["exit_i"]].date(), t["exit"], _p(t["ret"]), t["reason"], t["days"]))
    if trades:
        rets = np.array([t["ret"] for t in trades])
        ends = pd.Series([t["reason"] for t in trades]).value_counts()
        L += ["", "{} of {} were profitable (average {}); {}.".format(
            int((rets > 0).sum()), len(rets), _p(rets.mean()),
            ", ".join("{} {}".format(v, k) for k, v in ends.items()))]
    L.append("")
    return L


# ---------------------------------------------------------------- main

def main(argv: List[str]) -> None:
    start = pd.Timestamp(argv[argv.index("--start") + 1]) if "--start" in argv \
        else pd.Timestamp("2000-01-01")
    t0 = time.time()
    close, volume = load_prices(start - pd.DateOffset(years=WARMUP_YEARS))
    print("[rebound-bt] {} symbols x {} bars ({} .. {})".format(
        close.shape[1], close.shape[0], close.index[0].date(), close.index[-1].date()))

    lab = Lab(close, start)
    years = lab.years()
    default = Params()
    base = lab.base
    trig = lab.triggers(default.rsi_low)
    print("[rebound-bt] indicators ready in {:.0f}s".format(time.time() - t0))

    # --- main comparison --------------------------------------------------
    any_day = base["history_ok"] & close.notna()
    rsi = base["rsi"]
    naive = rebound.first_in((rsi < 30) & base["history_ok"], default.cooldown)
    washed = rebound.washed_out(base, default)
    washed_first = rebound.first_in(washed, default.cooldown)
    bottom = rebound.bottoming(base, trig, default)
    confirm = rebound.confirmed(base, bottom, default)

    rows = [
        ("Any day, same stocks (baseline)", any_day),
        ("RSI < 30 only (naive \"buy oversold\")", naive),
        ("Layer 1 only: washed out", washed_first),
    ]
    for key in rebound.TRIGGERS:
        one = rebound.first_in(washed & rebound.any_recent(trig[key], default.trigger_window),
                               default.cooldown)
        rows.append(("Layer 1 + {} only".format(key), one))
    original = replace(default, drawdown_pct=25.0, min_triggers=2)
    market_down = pd.DataFrame(np.repeat(~lab.market_up[:, None], close.shape[1], axis=1),
                               index=close.index, columns=close.columns)
    bottom_label = "**Bottoming** (≥ {:.0f}% drop + ≥ {} trigger)".format(
        default.drawdown_pct, default.min_triggers)
    rows += [
        ("First proposal (≥ 25% drop + ≥ 2 triggers)",
         rebound.bottoming(base, trig, original)),
        (bottom_label, bottom),
        ("**Bottoming during a market downtrend**", bottom & market_down),
        ("**Turnaround confirmed**", confirm),
    ]
    main_stats = []
    for label, mask in rows:
        main_stats.append((label, summarize(lab.events(mask), years)))
        print("  {:<45} n={:>7,}".format(label.replace("*", ""), main_stats[-1][1]["n"]))

    # --- out of sample: tune on the first half, check on the second -------
    split_year = 2012
    year_of = lab.dates.year.to_numpy()
    oos = []
    for label, mask in [rows[0]] + rows[-4:] + [
            ("≥ 50% drop + ≥ 1 trigger",
             rebound.bottoming(base, trig, replace(default, drawdown_pct=50.0))),
            ("≥ 40% drop + divergence",
             rebound.first_in(washed & rebound.any_recent(trig["divergence"], 3),
                              default.cooldown))]:
        ev = lab.events(mask)
        y = year_of[ev["r"]]
        oos.append((label, summarize(subset(ev, y <= split_year), years),
                    summarize(subset(ev, y > split_year), years)))

    # --- your criteria: volume, fundamentals vs 5y average, the full recipe --
    print("[rebound-bt] volume + fundamentals ...")
    ok = base["history_ok"]
    recent = {k: rebound.any_recent(v, default.trigger_window) for k, v in trig.items()}
    vol2 = rebound.volume_flags(close, volume)                       # 2x selling / 1.5x buying
    vol3 = rebound.volume_flags(close, volume, sell_mult=3.0, buy_mult=2.0)
    sell2, buy15 = vol2["sell_climax"], vol2["buy_volume"]
    pit = edgar_fundamentals.point_in_time(close)
    fchecks = rebound.fundamental_checks(pit["cur"], pit["avg"])
    fscore = sum(v.astype(int) for v in fchecks.values())
    has_f = sum((pit["cur"][m].notna() & pit["avg"][m].notna()).astype(int)
                for m in rebound.FUNDAMENTAL_RULES) >= 5
    not_weak = has_f & (fscore >= 3)
    last_year = lab.dates[-1].year
    vol_splits = [(start.year, split_year), (split_year + 1, last_year)]
    fund_splits = [(2012, 2018), (2019, last_year)]

    vol_rows = [
        ("Bottoming", bottom),
        ("+ high-volume selling (down day ≥ 2× avg volume, last 10 days)", bottom & sell2),
        ("+ selling climax (down day ≥ 3× avg volume, last 10 days)",
         bottom & vol3["sell_climax"]),
        ("+ high-volume buying (up day ≥ 1.5× avg volume, last 3 days)", bottom & buy15),
        ("+ heavy buying (up day ≥ 2× avg volume, last 3 days)", bottom & vol3["buy_volume"]),
        ("+ either high-volume selling or buying", bottom & (sell2 | buy15)),
        ("+ neither (quiet volume)", bottom & ~sell2 & ~buy15),
    ]
    ev_b_all = lab.events(bottom)
    y_b_all = year_of[ev_b_all["r"]]
    f_cov = has_f.to_numpy()[ev_b_all["r"], ev_b_all["c"]]
    coverage = [(lo, hi, f_cov[(y_b_all >= lo) & (y_b_all <= hi)].mean() * 100)
                for lo, hi in fund_splits]
    fund_rows = [("Bottoming (all)", bottom), ("Bottoming with fundamentals data", bottom & has_f)]
    for k in (3, 4, 5, 6):
        fund_rows.append(("+ ≥ {} of 7 metrics better than their 5y avg".format(k),
                          bottom & has_f & (fscore >= k)))
    fund_rows.append(("+ only ≤ 2 of 7 better (weak)", bottom & has_f & (fscore <= 2)))
    for m in rebound.FUNDAMENTAL_RULES:
        fund_rows.append(("+ {} better than 5y avg".format(FUND_LABELS[m]),
                          bottom & has_f & fchecks[m]))
        fund_rows.append(("+ {} not better".format(FUND_LABELS[m]),
                          bottom & has_f & ~fchecks[m] & pit["cur"][m].notna()))

    near30 = (rsi.rolling(default.oversold_lookback, min_periods=1).min()
              < default.rsi_low) & ok
    turn = recent["rsi_cross"] | recent["macd_cross"] | recent["cdc_turn"] | recent["ema20_reclaim"]
    parts = {
        "RSI near 30": near30,
        "bullish divergence": recent["divergence"],
        "turnaround trigger": turn,
        "high volume": sell2 | buy15,
        "fundamentals ≥ 4/7": has_f & (fscore >= 4),
    }

    def combo(names, extra=None):
        m = ok.copy()
        for name in names:
            m = m & parts[name]
        if extra is not None:
            m = m & extra
        return rebound.first_in(m, default.cooldown)

    recipe = combo(parts)
    recipe_rows = [("**Your recipe** (all five)", recipe),
                   ("Your recipe + ≥ 40% drop & below EMA200", combo(parts, washed))]
    for name in parts:
        recipe_rows.append(("Your recipe without {}".format(name),
                            combo([q for q in parts if q != name])))
    recipe_rows += [("Your recipe, buying at Turnaround confirmed instead",
                     rebound.confirmed(base, recipe, default)),
                    ("Bottoming (reference)", bottom)]
    no_fund = [q for q in parts if not q.startswith("fundamentals")]
    recipe_nf_rows = [("RSI near 30 + divergence + turnaround + high volume", combo(no_fund)),
                      ("… + ≥ 40% drop & below EMA200", combo(no_fund, washed)),
                      ("Bottoming (reference)", bottom)]

    # --- putting it together: rank points + fundamentals filter -----------
    pts = rebound.rank_points(base, trig, volume)
    total = sum(v.astype(int) for v in pts.values())
    point_rows = [("Bottoming", bottom)] + [
        ("+ {}".format(rebound.RANK_POINTS[k]), bottom & v) for k, v in pts.items()]
    good = bottom & (total >= 2) & not_weak
    strong = bottom & (total >= 3)
    combo_rows = [
        ("Any day (baseline)", any_day),
        ("Bottoming", bottom),
        ("Bottoming + fundamentals not weak (≥ 3/7)", bottom & not_weak),
        ("Bottoming + ≥ 2 points", bottom & (total >= 2)),
        ("**Good:** Bottoming + ≥ 2 points + fundamentals not weak", good),
        ("**Strong:** Bottoming + ≥ 3 points", strong),
        ("Bottoming + ≥ 3 points + fundamentals not weak", strong & not_weak),
        ("Your recipe (for comparison)", recipe),
    ]
    exit_rows = [(label, simulate_exit(lab, m, 2012)) for label, m in combo_rows[1:]]
    print("[rebound-bt] criteria done in {:.0f}s".format(time.time() - t0))

    # --- sensitivity grid -------------------------------------------------
    grid = []
    for dd, rl, mt in itertools.product((20, 25, 30, 40, 50), (25, 30, 35), (1, 2, 3)):
        p = replace(default, drawdown_pct=dd, rsi_low=rl, min_triggers=mt)
        s = summarize(lab.events(rebound.bottoming(base, lab.triggers(rl), p)), years)
        grid.append((p, s))
    print("[rebound-bt] grid done in {:.0f}s".format(time.time() - t0))

    # --- turnaround window variants --------------------------------------
    confirm_variants = []
    for w in (20, 30, 60):
        p = replace(default, confirm_window=w)
        confirm_variants.append((w, summarize(lab.events(rebound.confirmed(base, bottom, p)), years)))

    # --- breakdowns -------------------------------------------------------
    ev_b, ev_c = lab.events(bottom), lab.events(confirm)
    year_b = lab.dates[ev_b["r"]].year.to_numpy()
    year_c = lab.dates[ev_c["r"]].year.to_numpy()
    all_years = sorted(set(year_b) | set(year_c))

    sectors = _sectors()
    sec_b = np.array([sectors.get(close.columns[c], "") or "Unknown" for c in ev_b["c"]])

    # Most recent Bottoming signals with the triggers that fired.
    recent_flags = {k: rebound.any_recent(v, default.trigger_window).to_numpy()
                    for k, v in trig.items()}
    order = np.argsort(ev_b["r"])[::-1][:15]

    # ---------------------------------------------------------------- report
    L: List[str] = []
    L.append("# Rebound / Turnaround Signal — S&P 500 Backtest Report")
    L.append("")
    L.append("Generated {} · daily closes {} → {} ({:.1f} years) · {} current S&P 500 "
             "stocks · signal logic: `jobs/rebound.py` · runner: "
             "`python -m jobs.rebound_backtest`".format(
                 pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
                 lab.dates[lab.in_window][0].date(), lab.dates[-1].date(), years,
                 close.shape[1]))
    L.append("")
    L.append("## 1. What is being tested")
    L.append("")
    L.append("**Bottoming** fires on the first day (no repeat within {} trading days) that "
             "both layers agree:".format(default.cooldown))
    L.append("")
    L.append("- **Layer 1 — washed out:** ≥ {:.0f}% below the 52-week closing high, RSI(14) "
             "was below {:.0f} within the last {} days, close below EMA200.".format(
                 default.drawdown_pct, default.rsi_low, default.oversold_lookback))
    L.append("- **Layer 2 — turn starting:** at least {} of these fired within the last {} "
             "days:".format(default.min_triggers, default.trigger_window))
    for key, desc in rebound.TRIGGERS.items():
        L.append("  - `{}` — {}".format(key, desc))
    L.append("")
    L.append("**Turnaround confirmed** fires within {} days after a Bottoming signal, on the "
             "first close above EMA50 while CDC is green — but only if price never closed "
             "below the bottom (lowest close of the {} days up to the signal) in between."
             .format(default.confirm_window, default.base_lookback))
    L.append("")
    L.append("Layer 3 (fundamentals quality filter) is **not** in this backtest: only today's "
             "fundamentals are available, and filtering 2008 signals with 2026 fundamentals "
             "would be look-ahead bias.")
    L.append("")
    L.append("### How to read the tables")
    L.append("")
    L.append("| Term | Meaning |")
    L.append("| --- | --- |")
    L.append("| **Median Nd** | Median return N trading days after buying at the *next* "
             "day's close (20d ≈ 1 month, 60d ≈ 3 months, 120d ≈ 6 months). |")
    L.append("| **Win 60d** | % of signals that were in profit 60 days later. |")
    L.append("| **Median excess 60d** | Signal's 60-day return minus the average 60-day return "
             "of all stocks bought on the same date. Positive = the signal picked better than "
             "the market did at that moment. This is the number that matters most. |")
    L.append("| **Beat market 60d** | % of signals with positive excess. |")
    L.append("| **Median worst dip 60d** | Typical deepest drop below the entry price during "
             "the 60 days after entry — how much pain you sit through. |")
    L.append("| **Dip ≥ 20%** | % of signals that fell 20%+ below entry at some point within "
             "60 days (where a tight stop-loss would have been hit). |")
    L.append("")
    L.append("Compare every row with the **Any day** baseline, not with zero: single-stock "
             "returns are skewed (a few big winners, many small losers), so even a random day "
             "has a slightly negative *median* excess and beats the market less than half the "
             "time.")
    L.append("")
    L.append("## 2. Main result")
    L.append("")
    L.append(MAIN_HEAD)
    for label, s in main_stats:
        L.append(_row(label, s))
    L.append("")
    L.append("## 2b. Out-of-sample check")
    L.append("")
    L.append("The thresholds were picked by looking at the whole period, which can flatter "
             "them. Here each signal is scored separately on {}–{} and on {}–{}: a real edge "
             "should show up in both halves.".format(
                 lab.dates[lab.in_window][0].year, split_year, split_year + 1,
                 lab.dates[-1].year))
    L.append("")
    L.append("| Signal | Signals ≤ {0} | Median 60d | Median excess 60d | Beat market 60d "
             "| Signals > {0} | Median 60d | Median excess 60d | Beat market 60d "
             "| Median worst dip 60d |".format(split_year))
    L.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for label, a, b in oos:
        L.append("| {} | {:,} | {} | {} | {} | {:,} | {} | {} | {} | {} |".format(
            label, a["n"], _p(a["med60"]), _p(a["ex60"]), _p(a["beat60"], sign=False, d=0),
            b["n"], _p(b["med60"]), _p(b["ex60"]), _p(b["beat60"], sign=False, d=0),
            _p(b["mae"])))
    L.append("")
    L.append("## 3. Your criteria")
    L.append("")
    L.append("| Your criterion | How it is tested |")
    L.append("| --- | --- |")
    L.append("| Turnaround signal | *Early:* RSI back above 30, MACD cross below zero, CDC red → "
             "aqua/blue, or first close above EMA20 — within the last 3 days. *Late:* "
             "\"Turnaround confirmed\" (close above EMA50 with CDC green, see §1). |")
    L.append("| Bullish divergence | The `divergence` trigger (§1), within the last 3 days. |")
    L.append("| RSI near 30 | RSI(14) below 30 at some point in the last 10 days. |")
    L.append("| High volume buying / selling | Daily volume vs. its own 50-day average. "
             "Selling: a down day on ≥ 2× (or ≥ 3×) average volume in the last 10 days. "
             "Buying: an up day on ≥ 1.5× (or ≥ 2×) average volume in the last 3 days. |")
    L.append("| Fundamentals better than their 5-year average | The screener's 7 metrics "
             "(P/E, P/BV, D/E, ROE, ROA, revenue, net profit) rebuilt *as they were known on "
             "each date* from SEC EDGAR annual filings (`jobs/edgar_fundamentals.py`); score = "
             "how many of the 7 beat the stock's own 5-year average. P/E and P/BV count only "
             "when positive; net profit must also be positive. |")
    L.append("")
    L.append("Volume is tested from {}; fundamentals only from 2012, because SEC filings in "
             "machine-readable form start in 2009 and a 5-year average needs at least 3 "
             "reported years.".format(start.year))
    L.append("")
    L.append("### 3a. High volume (on top of Bottoming)")
    L.append("")
    L += _split_table(lab, vol_rows, vol_splits)
    L.append("")
    L.append("### 3b. Fundamentals vs. their own 5-year average (on top of Bottoming)")
    L.append("")
    L.append("Fundamentals data was available for " + ", ".join(
        "{:.0f}% of Bottoming signals in {}–{}".format(pct, lo, hi) for lo, hi, pct in coverage)
        + " (the rest are newer listings or filers whose tags couldn't be matched).")
    L.append("")
    L += _split_table(lab, fund_rows, fund_splits)
    L.append("")
    L.append("### 3c. Your recipe: all criteria together")
    L.append("")
    L.append("All five must be true on the same day: RSI near 30, bullish divergence, a "
             "turnaround trigger, high volume (selling ≥ 2× or buying ≥ 1.5×) and ≥ 4 of 7 "
             "fundamentals better than their 5-year average. There is no drawdown "
             "requirement unless stated. The \"without …\" rows drop one criterion at a "
             "time, to show what each one adds.")
    L.append("")
    L += _split_table(lab, recipe_rows, fund_splits)
    L.append("")
    L.append("Without the fundamentals criterion the recipe can be tested back to {}:".format(
        start.year))
    L.append("")
    L += _split_table(lab, recipe_nf_rows, vol_splits)
    L.append("")
    L.append("## 4. Putting it together: rank the Bottoming signals")
    L.append("")
    L.append("Each Bottoming signal gets one point for each of these:")
    L.append("")
    for key, desc in rebound.RANK_POINTS.items():
        L.append("- `{}` — {}".format(key, desc))
    L.append("")
    L.append("Each point on its own:")
    L.append("")
    L += _split_table(lab, point_rows, vol_splits)
    L.append("")
    L.append("Points combined with the fundamentals filter (*not weak* = at least 3 of the 7 "
             "metrics better than their 5-year average):")
    L.append("")
    L += _split_table(lab, combo_rows, fund_splits)
    L.append("")
    L.append("### Trading it: take profit +{:.0f}%, stop-loss −{:.0f}%, or sell after {} "
             "trading days (signals from 2012)".format(TAKE_PROFIT * 100, STOP_LOSS * 100,
                                                      MAX_HOLD))
    L.append("")
    L.append("| Signal | Trades | Win rate | Average | Median | Worst 10% | Avg days held |")
    L.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for label, st in exit_rows:
        if not st.get("n"):
            continue
        L.append("| {} | {:,} | {} | {} | {} | {} | {:.0f} |".format(
            label, st["n"], _p(st["win"], sign=False, d=0), _p(st["avg"]), _p(st["median"]),
            _p(st["p10"]), st["days"]))
    L.append("")
    L.append("## 5. Sensitivity — Bottoming thresholds")
    L.append("")
    L.append("Each row changes the drawdown threshold, RSI oversold level and the number of "
             "triggers required; everything else stays at the defaults.")
    L.append("")
    L.append("| Drawdown ≥ | RSI < | Triggers ≥ | Signals | Per year | Median 60d | Win 60d "
             "| Median excess 60d | Beat market 60d | Median excess 120d | Median worst dip 60d |")
    L.append("| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for p, s in grid:
        mark = " ◀ default" if p == default else ""
        L.append("| {:.0f}% | {:.0f} | {}{} | {:,} | {:.1f} | {} | {} | {} | {} | {} | {} |".format(
            p.drawdown_pct, p.rsi_low, p.min_triggers, mark, s["n"], s["per_year"],
            _p(s["med60"]), _p(s["win60"], sign=False, d=0), _p(s["ex60"]),
            _p(s["beat60"], sign=False, d=0), _p(s["ex120"]), _p(s["mae"])))
    L.append("")
    L.append("## 6. Turnaround confirmation window")
    L.append("")
    L.append(MAIN_HEAD)
    for w, s in confirm_variants:
        L.append(_row("Confirm within {} days{}".format(
            w, " (default)" if w == default.confirm_window else ""), s))
    L.append("")
    L.append("## 7. When does it work?")
    L.append("")
    L.append("### By market regime")
    L.append("")
    L.append("Market = equal-weight index of the same stocks, above or below its 200-day "
             "average on the signal date.")
    L.append("")
    reg_b = np.where(ev_b["market_up"], "Market uptrend", "Market downtrend")
    reg_c = np.where(ev_c["market_up"], "Market uptrend", "Market downtrend")
    L += _group_table("Bottoming", ev_b, reg_b, ["Market uptrend", "Market downtrend"], years)
    L.append("")
    L += _group_table("Turnaround confirmed", ev_c, reg_c,
                      ["Market uptrend", "Market downtrend"], years)
    L.append("")
    L.append("### By how far the stock had fallen (Bottoming)")
    L.append("")
    L += _group_table("Drawdown from 52w high", ev_b, _depth_bucket(ev_b["drawdown"]),
                      DEPTH_BUCKETS, years)
    L.append("")
    L.append("### By sector (Bottoming)")
    L.append("")
    L += _group_table("Sector", ev_b, sec_b, sorted(set(sec_b)), years)
    L.append("")
    L.append("### By year")
    L.append("")
    L.append("| Year | Bottoming signals | Median 60d | Median excess 60d | Beat market 60d "
             "| Confirmed signals | Median 60d | Median excess 60d | Beat market 60d |")
    L.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for y in all_years:
        sb = summarize(subset(ev_b, year_b == y), years)
        sc = summarize(subset(ev_c, year_c == y), years)
        L.append("| {} | {:,} | {} | {} | {} | {:,} | {} | {} | {} |".format(
            y, sb["n"], _p(sb["med60"]), _p(sb["ex60"]), _p(sb["beat60"], sign=False, d=0),
            sc["n"], _p(sc["med60"]), _p(sc["ex60"]), _p(sc["beat60"], sign=False, d=0)))
    L.append("")
    L.append("## 8. Latest Bottoming signals in the data")
    L.append("")
    L.append("| Date | Symbol | Below 52w high | Triggers | Points | Fundamentals | Tier "
             "| 20d after | 60d after |")
    L.append("| --- | --- | ---: | --- | --- | ---: | --- | ---: | ---: |")
    pts_np = {k: v.to_numpy() for k, v in pts.items()}
    fscore_np, has_f_np = fscore.to_numpy(), has_f.to_numpy()
    good_np, strong_np = good.to_numpy(), strong.to_numpy()
    for i in order:
        r, c = ev_b["r"][i], ev_b["c"][i]
        fired = ", ".join(k for k in rebound.TRIGGERS if recent_flags[k][r, c])
        got = ", ".join(k for k in pts_np if pts_np[k][r, c]) or "-"
        tier = "Strong" if strong_np[r, c] else ("Good" if good_np[r, c] else "-")
        fs = "{}/7".format(fscore_np[r, c]) if has_f_np[r, c] else "n/a"
        L.append("| {} | {} | {:.0f}% | {} | {} | {} | {} | {} | {} |".format(
            lab.dates[r].date(), close.columns[c], ev_b["drawdown"][i], fired, got, fs, tier,
            _p(ev_b["fwd20"][i]), _p(ev_b["fwd60"][i])))
    L.append("")
    L += _example_alerts(lab, strong, good, pts, pit, fscore, has_f)
    L.append("## 10. Caveats")
    L.append("")
    L.append("- **Survivorship bias.** Only *today's* S&P 500 members are tested. Stocks that "
             "crashed and never came back (and so left the index) are missing, which flatters "
             "any buy-the-dip signal. The *excess* columns compare against the same biased "
             "universe, so they are fairer than the raw returns, but still optimistic.")
    L.append("- **Closes and volume only, no dividends.** Split-adjusted daily closes and "
             "volume; no intraday high/low, no dividends. Entry is the next day's close; no "
             "commissions or slippage.")
    L.append("- **Fundamentals are rebuilt, not the screener's own numbers.** Annual SEC "
             "filings, treated as public 90 days after the fiscal year ends (no look-ahead). "
             "The screener uses Yahoo's trailing-12-month figures, so live values differ "
             "somewhat; D/E here is total liabilities / equity. The 5-year average uses the "
             "last 5 reported years (at least 3).")
    L.append("- **Fixed holding periods.** Returns are measured at fixed horizons, not with "
             "a stop-loss / take-profit exit — the 'worst dip' columns show what a stop would "
             "have faced.")
    L.append("- **Overlapping signals.** Many signals fire in the same crashes (2008, 2020, "
             "2022); the by-year table shows how concentrated they are.")
    L.append("")
    OUT_FILE.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("[rebound-bt] wrote {} in {:.0f}s".format(OUT_FILE, time.time() - t0))


if __name__ == "__main__":
    main(sys.argv[1:])
