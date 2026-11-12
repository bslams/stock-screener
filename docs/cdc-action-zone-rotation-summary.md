# CDC Action Zone — Monthly Top-20 Rotation Backtest Summary

Generated 2026-09-28 03:21 UTC · timeframe **1d** · window **2016-09-25–2026-09-25** (10y requested, 10.0y actual) · 2,514 trading sessions · universe **503** current S&P 500 symbols · initial capital **$10,000.00** split into 20 slots of $500.00

One portfolio holds at most 20 stocks. Every month the strategy rotates its attention to the 20 S&P 500 stocks that led the market in the **previous full calendar month**, opens a position only when that stock also prints a **fresh CDC Buy signal**, and keeps holding a stock until it prints a **CDC Sell signal** — a fall out of the top 20 never sells anything.

> Related documents: `docs/cdc-action-zone-monthly-rotation-backtest.md` (full report with the complete rebalance log), `docs/cdc-action-zone-buy-history.md` (every trade), `docs/cdc-action-zone-backtest.md` and `docs/cdc-action-zone-backtest-1wk.md` (single-stock CDC tests).

## 1. How to read this report

| Term | Meaning |
| --- | --- |
| **Lead profit** | The ranking factor: a stock's percentage return over the previous completed calendar month. Top 20 = the biggest monthly gainers in the S&P 500. |
| **Fresh CDC Buy** | A daily close where the CDC Action Zone flips **into green** (EMA12 above EMA26 and price above the fast EMA) from a non-green zone, after the last state was bearish. |
| **Fresh CDC Sell** | A daily close where the zone flips **into red** (EMA12 below EMA26 and price below the fast EMA) from a non-red zone, after the last state was bullish. |
| **Hold** | A holding that is no longer in the top 20, or that has no fresh Buy signal, but has had no Sell signal either. It stays fully invested. |
| **Final top 20** | Each month's live book = retained holdings + new entries + unfilled slots sitting in cash. |
| **Strategy** | Portfolio total return over the window, including the cash held while waiting for a qualifying Buy. |
| **Momentum benchmark** | Same top-20 ranking, equally weighted, fully invested, rebalanced every month with no CDC gate. It measures what the ranking alone would have earned. |
| **Exposure** | Share of portfolio value actually invested. Low exposure means the CDC gate is refusing entries. |

## 2. Strategy rules

| Rule | Detail |
| --- | --- |
| **Rank** | At the first trading close of each month, rank every S&P 500 symbol by `prior month-end close / preceding month-end close − 1`. Only positive returns qualify. Keep the top 20. |
| **Buy** | Open a position in a ranked stock only if it is not already held **and** prints a fresh CDC Buy signal on that rebalance close. Fill free slots in rank order. |
| **Hold / no forced sell** | A holding is never sold because its rank changed, because it fell out of the top 20, or because it stopped leading. It is retained until a CDC Sell signal fires. |
| **Sell** | Exit on a fresh CDC Sell signal on **any** daily close, not just rebalance dates. Exits are processed before entries so a slot freed by a Sell can be refilled the same day. |
| **Capacity** | 20 independent slots of $500.00 each. Sale proceeds are reused for the next entry; unfilled slots stay in cash earning nothing. |
| **Fills** | Signals are evaluated at the daily close and filled at that same close. Fractional shares. No commissions, spread, slippage, taxes, dividends, or interest. |

## 3. Headline result

| Metric | CDC-gated rotation | Monthly top-20 momentum benchmark |
| --- | ---: | ---: |
| Final portfolio value | **$10,486.06** | $96,518.33 |
| Total return | **+4.9%** | +865.2% |
| CAGR | **+0.5%** | +25.5% |
| Max drawdown | **-5.0%** | -35.5% |
| Excess return vs. benchmark | **-860.3%** | — |
| Round trips (buys / sells) | **14 / 14** | 20 rebalanced every month |
| Holdings sold because of a rank change | **0** | all of them, every month |
| Ending open positions | **0 / 20** | 20 |
| Peak open positions | **2 / 20** | 20 |
| Average open positions | **0.3 / 20** | 20 |
| Average capital invested | **1.7%** | ~100% |
| Ending cash | **$10,486.06** | — |
| Months with at least one entry | **11 / 121** | 121 / 121 |

**Bottom line**: over the 10.0y window the rotation returned **+4.9%** (+0.5% annualized) with only **-5.0%** max drawdown, against **+865.2%** for the same top-20 ranking traded without the CDC gate. The CDC filter did exactly what it was asked — it never forced a losing exit — but it almost never let capital in: **14 entries across 121 months**, averaging **0.3** open positions out of 20. Treat this as a capital-preservation result, not a performance result.

## 4. Why the gate is so restrictive — the monthly funnel

Each month the top 20 is re-scored, but only a tiny share of those slots become positions. The funnel below is the single most important number in this report: the ranking is not the bottleneck, the CDC Buy timing is.

| Funnel stage | Count | Share of rebalances |
| --- | ---: | ---: |
| Monthly rebalances performed | 121 | 100% |
| Average size of the ranked top 20 | 20.0 | — |
| Rebalances with ≥1 fresh CDC Buy in the top 20 | 11 | 9.1% |
| Total fresh Buy signals seen inside the top 20 | 14 | 0.12 per month |
| Rebalances that opened a position | 11 | 9.1% |
| Entries filled | 14 | 11.6% of rebalances |
| Entries skipped — no free slot | 0 | 0% of qualified signals |

Only **0.12** of the 20 ranked names print a fresh CDC Buy on an average rebalance date. That is the structural reason the strategy sat in cash: a stock strong enough to be a top-20 monthly gainer has usually **already** crossed into the green zone days or weeks before the month ends, so by the rebalance close it is *in* green rather than *crossing into* green. The gate only accepts the crossing, and the crossing is usually over.

Buy rate: **9.1%** of rebalances produced an entry. The most recent entry was **LDOS** on 2023-11-01; nothing has been bought in the 35 rebalances since.

## 5. Annual performance

| Year | CDC rotation return | CDC ending value | Momentum return | Momentum ending value | CDC entries |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2016 | +0.0% | $10,000.00 | +8.1% | $10,806.45 | 0 |
| 2017 | +0.0% | $10,000.00 | +15.0% | $12,424.16 | 0 |
| 2018 | -0.1% | $9,994.80 | -7.5% | $11,487.04 | 2 |
| 2019 | +0.3% | $10,020.96 | +16.4% | $13,366.17 | 2 |
| 2020 | +1.7% | $10,186.47 | +66.7% | $22,276.13 | 3 |
| 2021 | +0.0% | $10,186.47 | +37.1% | $30,548.53 | 0 |
| 2022 | +0.2% | $10,207.75 | -17.0% | $25,362.19 | 5 |
| 2023 | +1.0% | $10,311.77 | +25.4% | $31,794.93 | 2 |
| 2024 | +1.7% | $10,486.06 | +30.9% | $41,606.09 | 0 |
| 2025 | +0.0% | $10,486.06 | +88.0% | $78,206.02 | 0 |
| 2026 | +0.0% | $10,486.06 | +23.4% | $96,518.33 | 0 |

The rotation was profitable in **5 of 11 calendar years** touched by the window, and its worst calendar year was **-0.1%** against **-17.0%** for the momentum benchmark. Most of the flat years are simply years with no qualifying entry, so the portfolio sat in interest-free cash rather than losing money.

## 6. Every trade the strategy took

All 14 entries in the 10.0y window. Every row is a *qualified* entry: the stock was in the top 20 by prior-month return **and** printed a fresh CDC Buy on the rebalance close. Every exit is a CDC Sell signal — a rank change never closed a position.

| # | Entry date | Symbol | Name | Sector | Rank | Prev-month return | Entry close | Exit date | Exit close | Holding | Trade return | P&L |
| ---: | --- | --- | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 1 | 2018-04-02 | **APA** | APA Corporation | Energy | #9 | +12.7% | $37.90 | 2018-06-01 | $38.97 | 60d | +2.8% | $14.12 |
| 2 | 2018-11-01 | **GM** | General Motors | Consumer Discretionary | #7 | +8.7% | $36.47 | 2018-12-14 | $35.10 | 43d | -3.8% | -$19.31 |
| 3 | 2019-01-02 | **EQT** | EQT Corporation | Energy | #13 | +1.0% | $19.90 | 2019-02-05 | $19.09 | 34d | -4.1% | -$20.14 |
| 4 | 2019-06-03 | **NEM** | Newmont | Materials | #17 | +6.5% | $33.63 | 2019-08-02 | $36.91 | 60d | +9.8% | $46.29 |
| 5 | 2020-04-01 | **TTWO** | Take-Two Interactive | Communication Services | #6 | +10.4% | $116.33 | 2020-09-09 | $158.59 | 161d | +36.3% | $189.25 |
| 6 | 2020-04-01 | **SJM** | J.M. Smucker Company (The) | Consumer Staples | #13 | +7.8% | $109.60 | 2020-05-19 | $110.54 | 48d | +0.9% | $4.29 |
| 7 | 2020-07-01 | **SPG** | Simon Property Group | Real Estate | #18 | +18.5% | $69.81 | 2020-07-07 | $65.93 | 6d | -5.6% | -$28.03 |
| 8 | 2022-06-01 | **CHTR** | Charter Communications | Communication Services | #11 | +18.3% | $495.38 | 2022-06-07 | $482.55 | 6d | -2.6% | -$18.39 |
| 9 | 2022-07-01 | **TSCO** | Tractor Supply | Consumer Discretionary | #18 | +3.5% | $39.26 | 2022-07-26 | $36.73 | 25d | -6.5% | -$44.65 |
| 10 | 2022-08-01 | **CVNA** | Carvana | Consumer Discretionary | #11 | +29.1% | $6.03 | 2022-09-01 | $6.56 | 31d | +8.7% | $55.99 |
| 11 | 2022-10-03 | **HOOD** | Robinhood Markets | Financials | #5 | +5.8% | $10.10 | 2022-11-10 | $9.27 | 38d | -8.2% | -$57.78 |
| 12 | 2022-10-03 | **GL** | Globe Life | Financials | #17 | +2.6% | $102.09 | 2023-03-08 | $118.40 | 156d | +16.0% | $76.09 |
| 13 | 2023-11-01 | **ANET** | Arista Networks | Information Technology | #11 | +8.9% | $52.71 | 2024-04-15 | $65.80 | 166d | +24.8% | $160.27 |
| 14 | 2023-11-01 | **LDOS** | Leidos | Industrials | #19 | +7.6% | $101.18 | 2024-04-16 | $124.64 | 167d | +23.2% | $128.07 |

### Trade statistics

| Statistic | Value |
| --- | ---: |
| Closed round trips | 14 |
| Winners / losers | 8 / 6 |
| Win rate | 57.1% |
| Mean trade return | +6.6% |
| Median trade return | +1.8% |
| Best trade | **TTWO** +36.3% over 161d |
| Worst trade | **HOOD** -8.2% over 38d |
| Median holding period | 46 days |
| Longest holding period | **LDOS** 167 days |
| Unique symbols bought | 14 |
| Realized P&L total | $486.06 |

**Read this before using the strategy**: a 57.1% win rate on 14 trades over 10.0 years is far too small a sample to claim an edge. The 14 closed trades realized $486.06 on a $10,000.00 book, which is the entire $486.06 of profit in the ending value — none of it came from compounding a full book, because the book was never more than 2 of 20 slots deep.

## 7. Latest rebalance — the final top 20

Ranked on 2026-09-01 (first close of 2026-09) by the return of the previous full calendar month. This is the current candidate list: **"Opened"** means the strategy bought it, **"retained"** means it is still held from an earlier month because no Sell fired, and **"No fresh Buy"** means the slot stayed in cash.

| Rank | Symbol | Name | Sector | Prev-month return | CDC zone | Fresh Buy? | Outcome |
| ---: | --- | --- | --- | ---: | --- | --- | --- |
| 1 | **MRNA** | Moderna | Health Care | +156.0% | green | No | No fresh Buy signal |
| 2 | **PLTR** | Palantir Technologies | Information Technology | +51.5% | green | No | No fresh Buy signal |
| 3 | **VEEV** | Veeva Systems | Health Care | +40.2% | green | No | No fresh Buy signal |
| 4 | **CRM** | Salesforce | Information Technology | +40.0% | green | No | No fresh Buy signal |
| 5 | **PSKY** | Paramount Skydance Corporation | Communication Services | +37.1% | green | No | No fresh Buy signal |
| 6 | **NEM** | Newmont | Materials | +34.5% | yellow | No | No fresh Buy signal |
| 7 | **NOW** | ServiceNow | Information Technology | +33.0% | green | No | No fresh Buy signal |
| 8 | **SMCI** | Supermicro | Information Technology | +31.3% | yellow | No | No fresh Buy signal |
| 9 | **IT** | Gartner | Information Technology | +31.2% | yellow | No | No fresh Buy signal |
| 10 | **SNDK** | Sandisk | Information Technology | +29.0% | green | No | No fresh Buy signal |
| 11 | **COIN** | Coinbase | Financials | +28.6% | green | No | No fresh Buy signal |
| 12 | **LITE** | Lumentum | Information Technology | +28.1% | yellow | No | No fresh Buy signal |
| 13 | **CRL** | Charles River Laboratories | Health Care | +24.0% | yellow | No | No fresh Buy signal |
| 14 | **WDAY** | Workday, Inc. | Information Technology | +23.1% | green | No | No fresh Buy signal |
| 15 | **EL** | Estée Lauder Companies (The) | Consumer Staples | +21.9% | green | No | No fresh Buy signal |
| 16 | **LDOS** | Leidos | Industrials | +21.3% | green | No | No fresh Buy signal |
| 17 | **SLB** | Schlumberger | Energy | +21.2% | green | No | No fresh Buy signal |
| 18 | **HOOD** | Robinhood Markets | Financials | +21.1% | green | No | No fresh Buy signal |
| 19 | **CRWD** | CrowdStrike | Information Technology | +21.0% | green | No | No fresh Buy signal |
| 20 | **FCX** | Freeport-McMoRan | Materials | +20.9% | yellow | No | No fresh Buy signal |

In the latest rebalance, **0 of 20** ranked names printed a fresh CDC Buy. Because none of them did, the book carried **0 holdings** into 2026-09-25 — every slot is in cash. That is the strategy working as specified, but it also means the portfolio is currently fully out of the market.

## 8. Open positions at the end of the window

**No open positions at 2026-09-25.** All 20 slots hold cash, because no ranked name in the latest rebalance printed a fresh CDC Buy signal and every previous position has already been closed by a CDC Sell signal.

| Symbol | Name | Sector | Entry date | Entry close | Latest close | Market value | Unrealized P&L | In latest top 20? |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| — | No open positions | — | — | — | — | — | — | — |

## 9. Verdict

**What the strategy does well.**

- It never sold a winner early. Across the full 10.0y window, **0** positions were closed because of a rank change; all 14 exits were CDC Sell signals. A stock that keeps trending up stays held even after it stops being a monthly leader.
- Drawdown stayed small (**-5.0%** vs **-35.5%** for the ungated benchmark) simply because at most 2 of 20 slots were ever invested at once.

**Where it fails.**

- It is not a rotation strategy in practice. A rotation needs continuous capital deployment; this one averaged **0.3** open positions and **1.7%** exposure, so its +4.9% return is essentially 14 small trades plus a decade of cash.
- Requiring a *fresh* CDC Buy on the exact rebalance date is the flaw. Momentum leaders are almost always already in the green zone on the first close of the following month, so the two conditions rarely coincide. The entry rule is far too narrow relative to the ranking rule.
- It trailed the ungated benchmark by **860.3%** of total return. The CDC gate did not add return; it removed exposure.

**What to change if you want to use it.**

1. **Widen the entry**: buy a ranked name that is *in* the green zone, not only one crossing into it on the rebalance date. This is the single change that would move the strategy from 14 entries to roughly one full top-20 book per month.
2. **Or check CDC daily and keep the rank as a filter**: enter any top-20 member on the first day it prints a fresh Buy inside the month, which decouples entry timing from the rebalance date.
3. **Keep the no-forced-sell rule.** It is the part of the design that worked — it never dumped a position because momentum rotated elsewhere, and it is what keeps the drawdown at -5.0%.
4. **Size slots by conviction, not by count.** 20 equal slots is fine once the book is actually full; with 14 trades over 11 calendar years the capital was idle far more often than invested.

A momentum rank is not a buy recommendation, and a backtest of this size (14 trades) is not evidence of an edge. Backtest results do not predict future performance.

## 10. Data and limitations

- **Prices/signals**: cached daily closes in `frontend/.cache/candles`, end date is the latest available cached session (**2026-09-25**), 2,514 sessions. Data is split-adjusted, not dividend-adjusted.
- **Universe**: the *current* S&P 500 list in `data/screener.json`, applied retrospectively. This introduces survivorship bias — historical index membership is not reconstructed.
- **No look-ahead**: the ranking uses only the previous completed calendar month, and CDC signals use only closes up to and including the rebalance date. CDC EMAs are warmed up over each symbol's full cached history before the window starts.
- **Simplified model**: close-to-close fills, fractional shares, no commissions, spread, slippage, taxes, dividends, or interest on cash. Real execution would be worse.
- **Survivorship of the buy list**: all 14 entries are listed above because there are only 14; do not treat this as a target list.

## 11. Reproducing this report

```bash
# 1. Populate the daily candle cache (if not already present):
node frontend/scripts/backtest-report.mjs --years 10 --tf 1d

# 2. Full report (monthly rebalance history, all 121 months):
node frontend/scripts/monthly-rotation-backtest.mjs --years 10

# 3. This summary:
node frontend/scripts/rotation-summary-backtest.mjs --years 10
```

Skipped symbols: none — every universe symbol had usable cached daily candles.
