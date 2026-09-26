# CDC Action Zone — S&P 500 Backtest Report

Generated 2026-09-26 13:42 UTC · timeframe **1wk** · start date **2016-09-26** (10y) · initial capital **$10,000** per stock · no trend/stop-loss/RSI filters (raw CDC signals).

Each stock is backtested **independently** with the same capital, then compared against two passive benchmarks over the identical window: **Buy & Hold** (all-in on day one) and **Monthly DCA** (capital split evenly across every month, bought at the first close of each month).

## 1. How to read this report

| Term | Meaning |
| --- | --- |
| **Strategy** | Total % return from trading CDC Action Zone buy/sell signals on that stock over the window. |
| **Buy & Hold** | Total % return from buying once on the start date and never selling. |
| **DCA** | Total % return from splitting the same capital evenly across every month and buying at the first close of each month. |
| **Alpha** | `Strategy − Buy & Hold`, in percentage points. Positive = the strategy earned more than doing nothing; negative = it cost you money versus just holding. |
| **Median alpha** | The middle alpha of the group: half the stocks did better, half did worse. Median is used instead of the average because a handful of extreme winners (e.g. CVNA at +8,700 pts) would otherwise drag the average up and hide the typical result. |
| **Beat B&H** | % of stocks in the group where alpha was positive. |
| **CAGR** | Compound annual growth rate of the stock price itself (buy & hold, annualized). |
| **% above EMA200** | Share of bars closing above the 200-period EMA — how *persistent* the trend is. |
| **Ann. vol** | Annualized volatility (standard deviation of returns). |
| **Max DD** | Largest peak-to-trough drop of the strategy's own equity curve. |

## 2. Headline result

| Metric | Value |
| --- | --- |
| Stocks tested | 492 |
| Median strategy return | +28.4% |
| Median buy & hold return | +149.8% |
| Median monthly DCA return | +59.2% |
| Median alpha (strategy − buy & hold) | -106.7% |
| Stocks where strategy beat buy & hold | 11.0% |
| Stocks where strategy was profitable | 63.4% |
| Median max drawdown (strategy) | 46.0% |
| Median win rate | 37.5% |
| Median trades per stock | 17 |

## 3. Performance by trend regime

Regime is classified from price action only (buy & hold CAGR + % of bars above the 200-EMA), never from the strategy's own results:

- **Strong uptrend** — CAGR ≥ 15% and ≥ 70% of bars above EMA200
- **Moderate uptrend** — CAGR 5–15% with ≥ 60% of bars above EMA200
- **Choppy uptrend** — CAGR ≥ 5% but price spends < 60% of the time above EMA200 (trend exists, but keeps breaking)
- **Sideways / choppy** — CAGR between −3% and 5%
- **Downtrend** — CAGR ≤ −3%

| Regime | Stocks | Median strategy | Median buy & hold | Median DCA | Median alpha | Beat B&H | Profitable | Median max DD | Median win rate | Median trades | Avg EMA200 crossings/yr |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Strong uptrend | 121 | +158.9% | +610.2% | +204.1% | -445.6% | 1.7% | 95.0% | 43.2% | 44.4% | 15 | 1.3 |
| Moderate uptrend | 216 | +23.2% | +156.9% | +59.4% | -123.5% | 4.6% | 69.4% | 42.2% | 40.0% | 17 | 2.0 |
| Choppy uptrend | 15 | +84.2% | +155.0% | +211.2% | -48.3% | 20.0% | 86.7% | 50.4% | 30.8% | 17 | 2.0 |
| Sideways / choppy | 104 | -18.3% | +20.2% | +5.8% | -36.2% | 19.2% | 29.8% | 49.4% | 30.0% | 19 | 2.9 |
| Downtrend | 36 | -34.9% | -37.4% | -28.0% | +9.4% | 52.8% | 8.3% | 58.6% | 22.2% | 19 | 2.3 |

## 4. Performance by volatility

Annualized volatility of the stock over the same window. CDC is a crossover system, so how violently a stock swings matters as much as which direction it trends.

| Ann. volatility | Stocks | Median strategy | Median buy & hold | Median alpha | Beat B&H | Median max DD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| < 25% (low) | 91 | +5.3% | +105.0% | -90.4% | 4.4% | 41.1% |
| 25–35% (medium) | 246 | +18.9% | +150.5% | -108.4% | 8.9% | 42.8% |
| 35–50% (high) | 121 | +50.9% | +189.5% | -131.8% | 15.7% | 51.0% |
| ≥ 50% (very high) | 34 | +83.4% | +409.4% | -133.6% | 26.5% | 65.1% |

## 5. What CDC Action Zone is actually good for

Across all 492 stocks the raw strategy beat buy & hold on only **11.0%** of them (median alpha -106.7%), yet it was still profitable on **63.4%**. That combination is the whole story: CDC reliably *makes money*, it just gives up a lot of upside compared with doing nothing. The regime table shows exactly where that trade-off pays off and where it doesn't.

**Worst fit — strong, persistent uptrends.**

In the 121 strong-uptrend names the strategy beat buy & hold only 1.7% of the time (median +158.9% vs +610.2%, alpha -445.6%). With a median of 15 trades and price crossing the EMA200 ~1.3×/yr, every EMA12/26 wobble kicks you out of a compounding winner and you buy back higher. Never run CDC on your best long-term compounders — buy & hold (or DCA) wins there by a wide margin.

**Best fit — downtrends and capital preservation.**

This is the one regime where CDC genuinely wins: 52.8% of the 36 downtrending stocks beat buy & hold (median -34.9% vs -37.4%, alpha +9.4%). The Sell signal gets you out and keeps you in cash while the stock keeps bleeding. Note it is still *negative* on the median — CDC loses less, it does not turn a falling stock into a profit.

**Second-best fit — sideways/choppy and range-bound names with a directional bias.**

Sideways names: 19.2% beat buy & hold (alpha -36.2%); choppy uptrends: 20.0% (alpha -48.3%). Both beat the all-stock average of 11.0%, because there is no big buy-and-hold trend to miss out on — but the hit rate is still well under 50%, so this is a "sometimes" edge, not a reliable one.

### Practical screening rules

Use CDC Action Zone on a stock when it looks like this:

1. **Cyclical / mean-reverting, not a secular compounder.** Energy, materials, semis-on-a-cycle, travel, beaten-down financials — names with big multi-year swings around a flat-ish long-run price.
2. **Price spends roughly 45–65% of its time above the 200-EMA.** Above ~70% means the stock trends too cleanly and you should just hold it; far below ~45% means it is in structural decline and even CDC mostly loses.
3. **Large, slow swings rather than fast noise — and genuinely volatile.** Long directional legs are what the EMA12/26 cross can actually capture; the volatility table shows the edge concentrates in the highest-volatility names.
4. **Deep drawdowns in its history.** That is precisely the damage CDC's Sell signal is designed to sidestep — and the drawdown table above shows CDC's own max drawdown is materially lower than holding in the falling names.

Avoid it when the stock is a **strong persistent uptrend** (hold instead), or when it is **very low volatility and steadily rising** (the trades cost more than they save).

### Settings that help

- **Prefer high-volatility names.** The volatility table above is the single strongest signal in this dataset: the beat-vs-buy&hold rate climbs steadily from low-vol to very-high-vol stocks. Big swings are what a crossover system can capture; quiet grinders just cost you commissions and missed upside.
- **A longer timeframe is NOT automatically better.** Running the same test on Week bars (`node scripts/backtest-report.mjs --tf 1wk`, see `cdc-action-zone-backtest-1wk.md`) cuts trades from ~86 to ~17 per stock but the beat-vs-buy&hold rate *falls* (11.0% vs 16.8%) and the median strategy return drops (+28.4% vs +50.3%). Fewer whipsaws, but the signals also arrive far too late. Test per symbol rather than assuming.
- **Trend filter (EMA200) on.** It stops you buying into structural declines, which is where the worst of the losing trades live.
- **Stop-loss** caps the single worst trade, but it also converts some eventual winners into realized losses — test per symbol.
- **RSI filter at 50 will suppress almost every buy** (CDC fires after momentum has already turned up); if you want it active, try 65–70.
- **Nothing here produces a 100% win rate.** The median win rate is 37.5% — CDC makes money by letting winners run larger than losers, not by being right often.

## 6. Performance by sector

Same numbers grouped by GICS sector, sorted by how often CDC beat buy & hold. This is where to hunt for candidates — sectors at the top are cyclical/commodity-driven, sectors at the bottom are secular compounders.

| Sector | Stocks | Beat B&H | Median strategy | Median buy & hold | Median alpha | Profitable | Median max DD | Avg ann. vol |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Real Estate | 30 | 33.3% | -10.0% | +22.6% | -14.0% | 40.0% | 47.5% | 29.9% |
| Materials | 25 | 24.0% | +29.8% | +119.0% | -99.8% | 64.0% | 51.0% | 32.8% |
| Energy | 21 | 23.8% | +47.7% | +84.0% | -32.3% | 71.4% | 41.8% | 41.4% |
| Communication Services | 22 | 22.7% | +73.6% | +123.3% | -34.9% | 54.5% | 42.0% | 35.3% |
| Consumer Staples | 32 | 18.8% | -8.9% | +44.5% | -37.4% | 34.4% | 47.4% | 26.3% |
| Consumer Discretionary | 47 | 14.9% | +36.5% | +160.1% | -107.9% | 68.1% | 49.6% | 38.2% |
| Financials | 76 | 9.2% | +33.0% | +179.8% | -143.8% | 71.1% | 42.2% | 31.4% |
| Health Care | 58 | 6.9% | +11.1% | +165.2% | -114.3% | 58.6% | 49.2% | 31.8% |
| Information Technology | 72 | 2.8% | +95.2% | +526.6% | -453.4% | 80.6% | 46.4% | 38.5% |
| Industrials | 79 | 2.5% | +24.7% | +190.3% | -157.8% | 70.9% | 43.0% | 31.3% |
| Utilities | 30 | 0.0% | -13.1% | +61.6% | -67.4% | 40.0% | 48.7% | 25.8% |

## 7. Every stock that beat buy & hold (54 of 492)

The complete CDC "target list" from this run, best alpha first. Treat it as a starting universe to re-test, not a buy list: some names won purely because of one huge trade, and past outperformance does not repeat reliably.

Winners' profile — median CAGR -0.1%, median % of time above EMA200 54.7%, average annualized volatility 39.9%, median win rate 42.9%, median max drawdown 46.0%.

Regime mix of the winners: Strong uptrend 2/121 (1.7%) · Moderate uptrend 10/216 (4.6%) · Choppy uptrend 3/15 (20.0%) · Sideways / choppy 20/104 (19.2%) · Downtrend 19/36 (52.8%)

| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MRNA | Moderna | Health Care | Choppy uptrend | 35.4% | 48.7% | 81.0% | +3820.2% | +969.2% | +322.0% | +2851.0% | 9 | 40% | 62.1% |
| CVNA | Carvana | Consumer Discretionary | Strong uptrend | 43.1% | 75.9% | 95.1% | +4070.5% | +2830.6% | +741.1% | +1239.8% | 16 | 38% | 58.7% |
| NFLX | Netflix | Communication Services | Strong uptrend | 21.9% | 84.5% | 40.9% | +1014.2% | +621.9% | +108.8% | +392.3% | 10 | 60% | 42.4% |
| APP | AppLovin | Communication Services | Moderate uptrend | 34.8% | 61.5% | 74.7% | +670.8% | +409.4% | +524.7% | +261.4% | 10 | 20% | 62.7% |
| HOOD | Robinhood Markets | Financials | Choppy uptrend | 26.7% | 50.6% | 69.3% | +473.8% | +239.7% | +556.2% | +234.1% | 5 | 67% | 57.2% |
| OXY | Occidental Petroleum | Energy | Sideways / choppy | -2.5% | 38.4% | 49.2% | +201.8% | -22.0% | +34.8% | +223.8% | 15 | 38% | 38.3% |
| INTC | Intel | Information Technology | Moderate uptrend | 12.5% | 63.7% | 43.6% | +416.5% | +225.8% | +215.3% | +190.6% | 15 | 50% | 40.8% |
| TYL | Tyler Technologies | Information Technology | Moderate uptrend | 6.6% | 83.4% | 28.2% | +225.5% | +90.1% | +8.8% | +135.4% | 12 | 67% | 25.9% |
| EQT | EQT Corporation | Energy | Sideways / choppy | 2.5% | 51.6% | 49.5% | +154.4% | +28.5% | +106.5% | +125.9% | 14 | 43% | 36.9% |
| DVN | Devon Energy | Energy | Sideways / choppy | 0.6% | 36.7% | 49.7% | +108.3% | +6.7% | +51.3% | +101.6% | 13 | 29% | 55.0% |
| ILMN | Illumina, Inc. | Health Care | Sideways / choppy | 4.3% | 54.9% | 42.1% | +150.5% | +52.8% | +45.4% | +97.7% | 19 | 30% | 58.7% |
| BSX | Boston Scientific | Health Care | Moderate uptrend | 6.3% | 91.0% | 27.4% | +163.5% | +84.5% | +4.7% | +78.9% | 12 | 67% | 31.7% |
| GE | GE Aerospace | Industrials | Choppy uptrend | 8.7% | 50.5% | 36.6% | +208.8% | +130.4% | +338.4% | +78.3% | 11 | 50% | 54.7% |
| PNR | Pentair | Industrials | Sideways / choppy | 2.2% | 74.4% | 31.5% | +101.9% | +24.4% | -0.8% | +77.5% | 14 | 57% | 32.5% |
| FISV | Fiserv | Financials | Sideways / choppy | -0.7% | 84.9% | 33.0% | +70.6% | -6.5% | -48.8% | +77.1% | 14 | 57% | 47.0% |
| CSGP | CoStar Group | Real Estate | Sideways / choppy | 2.6% | 80.1% | 33.5% | +106.0% | +29.7% | -43.6% | +76.2% | 18 | 22% | 50.5% |
| PSKY | Paramount Skydance Corporation | Communication Services | Downtrend | -15.7% | 19.7% | 53.0% | -7.5% | -81.8% | -54.1% | +74.3% | 14 | 43% | 70.9% |
| FANG | Diamondback Energy | Energy | Moderate uptrend | 6.8% | 76.5% | 50.4% | +164.3% | +93.4% | +84.8% | +70.9% | 15 | 50% | 45.4% |
| TSN | Tyson Foods | Consumer Staples | Downtrend | -3.8% | 52.2% | 26.6% | +34.3% | -31.8% | -21.5% | +66.1% | 12 | 50% | 29.6% |
| APTV | Aptiv | Consumer Discretionary | Sideways / choppy | -2.8% | 53.5% | 40.5% | +36.5% | -25.1% | -45.5% | +61.6% | 14 | 43% | 46.1% |
| KHC | Kraft Heinz | Consumer Staples | Downtrend | -12.5% | 10.9% | 26.2% | -21.3% | -73.6% | -36.0% | +52.3% | 15 | 13% | 42.7% |
| COIN | Coinbase | Financials | Downtrend | -9.8% | 32.9% | 83.9% | +7.4% | -43.0% | +54.2% | +50.3% | 8 | 50% | 64.0% |
| MOS | Mosaic Company (The) | Materials | Sideways / choppy | -0.6% | 30.2% | 43.4% | +42.4% | -5.9% | -15.8% | +48.4% | 12 | 33% | 66.4% |
| CHTR | Charter Communications | Communication Services | Downtrend | -8.4% | 56.8% | 36.4% | -10.5% | -58.2% | -67.5% | +47.7% | 12 | 17% | 47.9% |
| SLB | Schlumberger | Energy | Downtrend | -4.1% | 32.7% | 41.9% | +10.2% | -34.5% | +28.7% | +44.6% | 13 | 43% | 41.8% |
| SPG | Simon Property Group | Real Estate | Sideways / choppy | -0.1% | 49.5% | 41.4% | +42.4% | -1.1% | +50.7% | +43.5% | 13 | 57% | 42.2% |
| WELL | Welltower | Real Estate | Moderate uptrend | 12.0% | 75.3% | 33.6% | +249.7% | +209.4% | +180.7% | +40.2% | 11 | 50% | 31.4% |
| IVZ | Invesco | Financials | Sideways / choppy | -0.1% | 34.0% | 37.7% | +37.3% | -1.1% | +58.7% | +38.4% | 15 | 38% | 53.3% |
| GIS | General Mills | Consumer Staples | Downtrend | -6.2% | 56.6% | 21.6% | -8.9% | -47.3% | -40.4% | +38.4% | 14 | 43% | 31.8% |
| DASH | DoorDash | Consumer Discretionary | Sideways / choppy | 1.7% | 49.0% | 52.1% | +48.5% | +10.5% | +71.1% | +38.0% | 9 | 40% | 43.9% |
| BAX | Baxter International | Health Care | Downtrend | -6.9% | 54.1% | 29.6% | -14.0% | -50.9% | -49.4% | +36.9% | 15 | 38% | 51.5% |
| FIS | Fidelity National Information Services | Financials | Downtrend | -7.5% | 52.0% | 29.8% | -20.3% | -54.0% | -57.7% | +33.8% | 10 | 20% | 46.0% |
| DG | Dollar General | Consumer Staples | Moderate uptrend | 6.0% | 69.0% | 32.5% | +110.8% | +78.4% | +0.7% | +32.4% | 13 | 57% | 38.7% |
| DOC | Healthpeak Properties | Real Estate | Downtrend | -5.2% | 25.8% | 31.4% | -10.8% | -41.2% | -17.7% | +30.5% | 17 | 44% | 32.6% |
| VMRK | Vivmark Residential | Real Estate | Sideways / choppy | -0.4% | 45.5% | 25.8% | +24.1% | -4.4% | -8.9% | +28.5% | 14 | 43% | 30.7% |
| IP | International Paper | Materials | Sideways / choppy | -2.6% | 49.9% | 32.2% | +3.5% | -22.9% | -18.7% | +26.5% | 12 | 33% | 46.3% |
| NKE | Nike, Inc. | Consumer Discretionary | Downtrend | -3.8% | 60.4% | 31.9% | -6.4% | -32.1% | -55.2% | +25.7% | 16 | 25% | 46.6% |
| LYB | LyondellBasell | Materials | Downtrend | -3.2% | 54.7% | 36.2% | -2.8% | -27.9% | -29.4% | +25.1% | 18 | 33% | 42.1% |
| GPN | Global Payments | Financials | Sideways / choppy | 1.2% | 52.8% | 35.1% | +36.0% | +12.7% | -22.1% | +23.3% | 13 | 57% | 46.1% |
| ERIE | Erie Indemnity | Financials | Moderate uptrend | 8.1% | 85.5% | 26.8% | +139.2% | +118.3% | +16.0% | +20.9% | 10 | 80% | 36.2% |
| CMCSA | Comcast | Communication Services | Downtrend | -3.4% | 59.5% | 24.7% | -8.9% | -29.5% | -39.4% | +20.6% | 16 | 38% | 34.1% |
| TSCO | Tractor Supply | Consumer Discretionary | Moderate uptrend | 9.1% | 80.7% | 29.6% | +159.0% | +139.6% | +25.8% | +19.4% | 12 | 67% | 27.9% |
| ALB | Albemarle Corporation | Materials | Sideways / choppy | 2.5% | 59.5% | 48.3% | +47.2% | +28.4% | -0.8% | +18.8% | 14 | 29% | 62.6% |
| FRT | Federal Realty Investment Trust | Real Estate | Downtrend | -3.3% | 40.0% | 30.6% | -10.0% | -28.2% | +0.4% | +18.2% | 23 | 33% | 35.3% |
| IFF | International Flavors & Fragrances | Materials | Downtrend | -5.0% | 44.6% | 31.5% | -23.8% | -40.1% | -18.3% | +16.3% | 19 | 30% | 53.1% |
| DOW | Dow Inc. | Materials | Downtrend | -7.1% | 42.6% | 37.9% | -26.4% | -42.3% | -36.5% | +15.9% | 14 | 14% | 51.0% |
| ESS | Essex Property Trust | Real Estate | Sideways / choppy | 2.0% | 65.4% | 26.9% | +37.4% | +22.0% | +4.6% | +15.5% | 13 | 57% | 28.5% |
| TPR | Tapestry, Inc. | Consumer Discretionary | Moderate uptrend | 12.0% | 61.8% | 43.5% | +226.7% | +211.5% | +197.1% | +15.2% | 18 | 56% | 42.9% |
| CCL | Carnival Corporation | Consumer Discretionary | Downtrend | -7.6% | 41.1% | 56.3% | -40.9% | -54.4% | -1.3% | +13.5% | 20 | 30% | 62.1% |
| KIM | Kimco Realty | Real Estate | Sideways / choppy | -2.5% | 48.4% | 36.4% | -11.0% | -22.5% | +17.5% | +11.5% | 20 | 30% | 47.5% |
| HRL | Hormel Foods | Consumer Staples | Downtrend | -6.3% | 59.3% | 22.1% | -38.7% | -48.0% | -45.6% | +9.4% | 18 | 22% | 49.0% |
| ARE | Alexandria Real Estate Equities | Real Estate | Downtrend | -7.5% | 57.2% | 30.4% | -49.4% | -54.1% | -55.6% | +4.7% | 18 | 11% | 59.0% |
| MKC | McCormick & Company | Consumer Staples | Sideways / choppy | -0.4% | 68.1% | 24.2% | -0.3% | -4.0% | -30.8% | +3.8% | 18 | 22% | 38.2% |
| MAA | Mid-America Apartment Communities | Real Estate | Sideways / choppy | 2.3% | 71.3% | 26.4% | +26.0% | +25.9% | -7.8% | +0.1% | 12 | 50% | 44.2% |

## 8. Top 30 CDC winners, ranked by strategy profit

Stocks where CDC beat buy & hold (alpha > 0), sorted by the strategy's own return — i.e. the most profitable stocks to have actually traded with CDC.

| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CVNA | Carvana | Consumer Discretionary | Strong uptrend | 43.1% | 75.9% | 95.1% | +4070.5% | +2830.6% | +741.1% | +1239.8% | 16 | 38% | 58.7% |
| MRNA | Moderna | Health Care | Choppy uptrend | 35.4% | 48.7% | 81.0% | +3820.2% | +969.2% | +322.0% | +2851.0% | 9 | 40% | 62.1% |
| NFLX | Netflix | Communication Services | Strong uptrend | 21.9% | 84.5% | 40.9% | +1014.2% | +621.9% | +108.8% | +392.3% | 10 | 60% | 42.4% |
| APP | AppLovin | Communication Services | Moderate uptrend | 34.8% | 61.5% | 74.7% | +670.8% | +409.4% | +524.7% | +261.4% | 10 | 20% | 62.7% |
| HOOD | Robinhood Markets | Financials | Choppy uptrend | 26.7% | 50.6% | 69.3% | +473.8% | +239.7% | +556.2% | +234.1% | 5 | 67% | 57.2% |
| INTC | Intel | Information Technology | Moderate uptrend | 12.5% | 63.7% | 43.6% | +416.5% | +225.8% | +215.3% | +190.6% | 15 | 50% | 40.8% |
| WELL | Welltower | Real Estate | Moderate uptrend | 12.0% | 75.3% | 33.6% | +249.7% | +209.4% | +180.7% | +40.2% | 11 | 50% | 31.4% |
| TPR | Tapestry, Inc. | Consumer Discretionary | Moderate uptrend | 12.0% | 61.8% | 43.5% | +226.7% | +211.5% | +197.1% | +15.2% | 18 | 56% | 42.9% |
| TYL | Tyler Technologies | Information Technology | Moderate uptrend | 6.6% | 83.4% | 28.2% | +225.5% | +90.1% | +8.8% | +135.4% | 12 | 67% | 25.9% |
| GE | GE Aerospace | Industrials | Choppy uptrend | 8.7% | 50.5% | 36.6% | +208.8% | +130.4% | +338.4% | +78.3% | 11 | 50% | 54.7% |
| OXY | Occidental Petroleum | Energy | Sideways / choppy | -2.5% | 38.4% | 49.2% | +201.8% | -22.0% | +34.8% | +223.8% | 15 | 38% | 38.3% |
| FANG | Diamondback Energy | Energy | Moderate uptrend | 6.8% | 76.5% | 50.4% | +164.3% | +93.4% | +84.8% | +70.9% | 15 | 50% | 45.4% |
| BSX | Boston Scientific | Health Care | Moderate uptrend | 6.3% | 91.0% | 27.4% | +163.5% | +84.5% | +4.7% | +78.9% | 12 | 67% | 31.7% |
| TSCO | Tractor Supply | Consumer Discretionary | Moderate uptrend | 9.1% | 80.7% | 29.6% | +159.0% | +139.6% | +25.8% | +19.4% | 12 | 67% | 27.9% |
| EQT | EQT Corporation | Energy | Sideways / choppy | 2.5% | 51.6% | 49.5% | +154.4% | +28.5% | +106.5% | +125.9% | 14 | 43% | 36.9% |
| ILMN | Illumina, Inc. | Health Care | Sideways / choppy | 4.3% | 54.9% | 42.1% | +150.5% | +52.8% | +45.4% | +97.7% | 19 | 30% | 58.7% |
| ERIE | Erie Indemnity | Financials | Moderate uptrend | 8.1% | 85.5% | 26.8% | +139.2% | +118.3% | +16.0% | +20.9% | 10 | 80% | 36.2% |
| DG | Dollar General | Consumer Staples | Moderate uptrend | 6.0% | 69.0% | 32.5% | +110.8% | +78.4% | +0.7% | +32.4% | 13 | 57% | 38.7% |
| DVN | Devon Energy | Energy | Sideways / choppy | 0.6% | 36.7% | 49.7% | +108.3% | +6.7% | +51.3% | +101.6% | 13 | 29% | 55.0% |
| CSGP | CoStar Group | Real Estate | Sideways / choppy | 2.6% | 80.1% | 33.5% | +106.0% | +29.7% | -43.6% | +76.2% | 18 | 22% | 50.5% |
| PNR | Pentair | Industrials | Sideways / choppy | 2.2% | 74.4% | 31.5% | +101.9% | +24.4% | -0.8% | +77.5% | 14 | 57% | 32.5% |
| FISV | Fiserv | Financials | Sideways / choppy | -0.7% | 84.9% | 33.0% | +70.6% | -6.5% | -48.8% | +77.1% | 14 | 57% | 47.0% |
| DASH | DoorDash | Consumer Discretionary | Sideways / choppy | 1.7% | 49.0% | 52.1% | +48.5% | +10.5% | +71.1% | +38.0% | 9 | 40% | 43.9% |
| ALB | Albemarle Corporation | Materials | Sideways / choppy | 2.5% | 59.5% | 48.3% | +47.2% | +28.4% | -0.8% | +18.8% | 14 | 29% | 62.6% |
| SPG | Simon Property Group | Real Estate | Sideways / choppy | -0.1% | 49.5% | 41.4% | +42.4% | -1.1% | +50.7% | +43.5% | 13 | 57% | 42.2% |
| MOS | Mosaic Company (The) | Materials | Sideways / choppy | -0.6% | 30.2% | 43.4% | +42.4% | -5.9% | -15.8% | +48.4% | 12 | 33% | 66.4% |
| ESS | Essex Property Trust | Real Estate | Sideways / choppy | 2.0% | 65.4% | 26.9% | +37.4% | +22.0% | +4.6% | +15.5% | 13 | 57% | 28.5% |
| IVZ | Invesco | Financials | Sideways / choppy | -0.1% | 34.0% | 37.7% | +37.3% | -1.1% | +58.7% | +38.4% | 15 | 38% | 53.3% |
| APTV | Aptiv | Consumer Discretionary | Sideways / choppy | -2.8% | 53.5% | 40.5% | +36.5% | -25.1% | -45.5% | +61.6% | 14 | 43% | 46.1% |
| GPN | Global Payments | Financials | Sideways / choppy | 1.2% | 52.8% | 35.1% | +36.0% | +12.7% | -22.1% | +23.3% | 13 | 57% | 46.1% |

## 9. Top 30 pure buy & hold performers

The best stocks to have simply bought and held over the same window, regardless of what CDC did. Almost all are strong uptrends — exactly the regime where trading signals destroy value.

| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| NVDA | Nvidia | Information Technology | Strong uptrend | 62.9% | 96.7% | 45.1% | +4189.8% | +13038.9% | +2494.2% | -8849.2% | 5 | 100% | 35.6% |
| AMD | Advanced Micro Devices | Information Technology | Strong uptrend | 57.1% | 93.7% | 53.8% | +3483.6% | +9026.3% | +1736.6% | -5542.8% | 11 | 83% | 49.1% |
| MU | Micron Technology | Information Technology | Strong uptrend | 50.8% | 89.3% | 49.4% | +1175.7% | +5987.1% | +1829.0% | -4811.4% | 13 | 43% | 39.2% |
| FIX | Comfort Systems USA | Industrials | Strong uptrend | 49.7% | 95.8% | 39.8% | +896.9% | +5559.9% | +2185.5% | -4663.0% | 17 | 44% | 62.0% |
| DELL | Dell Technologies | Information Technology | Strong uptrend | 45.3% | 94.8% | 44.1% | +1197.6% | +4096.0% | +1442.4% | -2898.5% | 15 | 50% | 42.2% |
| ANET | Arista Networks | Information Technology | Strong uptrend | 44.2% | 97.1% | 43.9% | +319.7% | +3784.3% | +926.7% | -3464.7% | 13 | 43% | 49.0% |
| LRCX | Lam Research | Information Technology | Strong uptrend | 42.0% | 97.1% | 44.9% | +1204.0% | +3228.2% | +904.9% | -2024.2% | 9 | 80% | 44.6% |
| CVNA | Carvana | Consumer Discretionary | Strong uptrend | 43.1% | 75.9% | 95.1% | +4070.5% | +2830.6% | +741.1% | +1239.8% | 16 | 38% | 58.7% |
| TSLA | Tesla, Inc. | Consumer Discretionary | Strong uptrend | 39.2% | 86.4% | 57.8% | +276.8% | +2635.7% | +703.2% | -2358.9% | 24 | 33% | 74.2% |
| KLAC | KLA Corporation | Information Technology | Strong uptrend | 39.0% | 99.2% | 40.0% | +407.0% | +2595.7% | +814.6% | -2188.7% | 13 | 57% | 45.4% |
| VRT | Vertiv | Industrials | Strong uptrend | 48.6% | 77.5% | 53.6% | +1390.1% | +2435.3% | +1175.8% | -1045.2% | 10 | 60% | 43.4% |
| STX | Seagate Technology | Information Technology | Strong uptrend | 37.3% | 75.9% | 42.3% | +1211.7% | +2278.3% | +1309.1% | -1066.6% | 17 | 56% | 41.2% |
| FTNT | Fortinet | Information Technology | Strong uptrend | 37.1% | 99.8% | 39.9% | +643.0% | +2248.5% | +680.2% | -1605.5% | 15 | 63% | 33.4% |
| PWR | Quanta Services | Industrials | Strong uptrend | 37.0% | 96.9% | 32.2% | +534.0% | +2219.1% | +864.6% | -1685.2% | 13 | 57% | 34.2% |
| LITE | Lumentum | Information Technology | Strong uptrend | 36.6% | 76.1% | 53.6% | +545.4% | +2154.4% | +1310.0% | -1609.0% | 17 | 33% | 65.1% |
| PLTR | Palantir Technologies | Information Technology | Strong uptrend | 65.7% | 77.4% | 68.5% | +1131.4% | +1961.6% | +876.0% | -830.2% | 5 | 67% | 39.1% |
| AVGO | Broadcom | Information Technology | Strong uptrend | 35.2% | 99.2% | 37.8% | +415.4% | +1945.0% | +725.9% | -1529.7% | 12 | 67% | 40.2% |
| MRVL | Marvell Technology | Information Technology | Strong uptrend | 34.8% | 89.3% | 47.5% | +485.2% | +1873.9% | +681.9% | -1388.7% | 11 | 67% | 51.4% |
| SMCI | Supermicro | Information Technology | Strong uptrend | 33.9% | 71.1% | 73.3% | +478.8% | +1751.1% | +1017.7% | -1272.3% | 21 | 36% | 71.3% |
| TER | Teradyne | Information Technology | Strong uptrend | 33.9% | 89.9% | 44.8% | +221.1% | +1746.1% | +500.8% | -1525.0% | 19 | 30% | 55.4% |
| HWM | Howmet Aerospace | Industrials | Strong uptrend | 33.2% | 87.3% | 40.8% | +225.3% | +1614.7% | +707.4% | -1389.3% | 20 | 20% | 62.7% |
| MPWR | Monolithic Power Systems | Information Technology | Strong uptrend | 32.8% | 99.2% | 41.9% | +180.2% | +1598.7% | +498.7% | -1418.5% | 13 | 57% | 63.2% |
| CIEN | Ciena | Information Technology | Strong uptrend | 32.3% | 85.7% | 42.4% | +292.0% | +1537.2% | +728.2% | -1245.2% | 24 | 33% | 58.6% |
| AMAT | Applied Materials | Information Technology | Strong uptrend | 32.0% | 93.9% | 41.5% | +739.7% | +1508.6% | +539.8% | -768.9% | 9 | 80% | 43.2% |
| CRWD | CrowdStrike | Information Technology | Strong uptrend | 45.9% | 82.5% | 55.4% | +878.9% | +1471.9% | +522.8% | -593.0% | 7 | 100% | 44.1% |
| AXON | Axon Enterprise | Industrials | Strong uptrend | 31.1% | 95.2% | 51.8% | +644.0% | +1403.4% | +459.3% | -759.4% | 14 | 57% | 52.7% |
| LLY | Lilly (Eli) | Health Care | Strong uptrend | 30.9% | 99.4% | 30.4% | +464.0% | +1374.5% | +557.6% | -910.5% | 15 | 75% | 37.5% |
| JBL | Jabil | Information Technology | Strong uptrend | 30.7% | 95.6% | 38.1% | +402.8% | +1351.6% | +567.9% | -948.8% | 13 | 43% | 46.4% |
| PANW | Palo Alto Networks | Information Technology | Strong uptrend | 30.3% | 95.6% | 39.3% | +168.3% | +1311.2% | +622.3% | -1142.9% | 21 | 36% | 50.1% |
| URI | United Rentals | Industrials | Strong uptrend | 29.6% | 93.5% | 42.1% | +33.0% | +1234.0% | +368.8% | -1201.0% | 19 | 30% | 58.1% |

## 10. Top 20 stocks where CDC beat buy & hold

| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MRNA | Moderna | Health Care | Choppy uptrend | 35.4% | 48.7% | 81.0% | +3820.2% | +969.2% | +322.0% | +2851.0% | 9 | 40% | 62.1% |
| CVNA | Carvana | Consumer Discretionary | Strong uptrend | 43.1% | 75.9% | 95.1% | +4070.5% | +2830.6% | +741.1% | +1239.8% | 16 | 38% | 58.7% |
| NFLX | Netflix | Communication Services | Strong uptrend | 21.9% | 84.5% | 40.9% | +1014.2% | +621.9% | +108.8% | +392.3% | 10 | 60% | 42.4% |
| APP | AppLovin | Communication Services | Moderate uptrend | 34.8% | 61.5% | 74.7% | +670.8% | +409.4% | +524.7% | +261.4% | 10 | 20% | 62.7% |
| HOOD | Robinhood Markets | Financials | Choppy uptrend | 26.7% | 50.6% | 69.3% | +473.8% | +239.7% | +556.2% | +234.1% | 5 | 67% | 57.2% |
| OXY | Occidental Petroleum | Energy | Sideways / choppy | -2.5% | 38.4% | 49.2% | +201.8% | -22.0% | +34.8% | +223.8% | 15 | 38% | 38.3% |
| INTC | Intel | Information Technology | Moderate uptrend | 12.5% | 63.7% | 43.6% | +416.5% | +225.8% | +215.3% | +190.6% | 15 | 50% | 40.8% |
| TYL | Tyler Technologies | Information Technology | Moderate uptrend | 6.6% | 83.4% | 28.2% | +225.5% | +90.1% | +8.8% | +135.4% | 12 | 67% | 25.9% |
| EQT | EQT Corporation | Energy | Sideways / choppy | 2.5% | 51.6% | 49.5% | +154.4% | +28.5% | +106.5% | +125.9% | 14 | 43% | 36.9% |
| DVN | Devon Energy | Energy | Sideways / choppy | 0.6% | 36.7% | 49.7% | +108.3% | +6.7% | +51.3% | +101.6% | 13 | 29% | 55.0% |
| ILMN | Illumina, Inc. | Health Care | Sideways / choppy | 4.3% | 54.9% | 42.1% | +150.5% | +52.8% | +45.4% | +97.7% | 19 | 30% | 58.7% |
| BSX | Boston Scientific | Health Care | Moderate uptrend | 6.3% | 91.0% | 27.4% | +163.5% | +84.5% | +4.7% | +78.9% | 12 | 67% | 31.7% |
| GE | GE Aerospace | Industrials | Choppy uptrend | 8.7% | 50.5% | 36.6% | +208.8% | +130.4% | +338.4% | +78.3% | 11 | 50% | 54.7% |
| PNR | Pentair | Industrials | Sideways / choppy | 2.2% | 74.4% | 31.5% | +101.9% | +24.4% | -0.8% | +77.5% | 14 | 57% | 32.5% |
| FISV | Fiserv | Financials | Sideways / choppy | -0.7% | 84.9% | 33.0% | +70.6% | -6.5% | -48.8% | +77.1% | 14 | 57% | 47.0% |
| CSGP | CoStar Group | Real Estate | Sideways / choppy | 2.6% | 80.1% | 33.5% | +106.0% | +29.7% | -43.6% | +76.2% | 18 | 22% | 50.5% |
| PSKY | Paramount Skydance Corporation | Communication Services | Downtrend | -15.7% | 19.7% | 53.0% | -7.5% | -81.8% | -54.1% | +74.3% | 14 | 43% | 70.9% |
| FANG | Diamondback Energy | Energy | Moderate uptrend | 6.8% | 76.5% | 50.4% | +164.3% | +93.4% | +84.8% | +70.9% | 15 | 50% | 45.4% |
| TSN | Tyson Foods | Consumer Staples | Downtrend | -3.8% | 52.2% | 26.6% | +34.3% | -31.8% | -21.5% | +66.1% | 12 | 50% | 29.6% |
| APTV | Aptiv | Consumer Discretionary | Sideways / choppy | -2.8% | 53.5% | 40.5% | +36.5% | -25.1% | -45.5% | +61.6% | 14 | 43% | 46.1% |

## 11. Bottom 20 stocks (CDC underperformed the most)

| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| URI | United Rentals | Industrials | Strong uptrend | 29.6% | 93.5% | 42.1% | +33.0% | +1234.0% | +368.8% | -1201.0% | 19 | 30% | 58.1% |
| CIEN | Ciena | Information Technology | Strong uptrend | 32.3% | 85.7% | 42.4% | +292.0% | +1537.2% | +728.2% | -1245.2% | 24 | 33% | 58.6% |
| SMCI | Supermicro | Information Technology | Strong uptrend | 33.9% | 71.1% | 73.3% | +478.8% | +1751.1% | +1017.7% | -1272.3% | 21 | 36% | 71.3% |
| MRVL | Marvell Technology | Information Technology | Strong uptrend | 34.8% | 89.3% | 47.5% | +485.2% | +1873.9% | +681.9% | -1388.7% | 11 | 67% | 51.4% |
| HWM | Howmet Aerospace | Industrials | Strong uptrend | 33.2% | 87.3% | 40.8% | +225.3% | +1614.7% | +707.4% | -1389.3% | 20 | 20% | 62.7% |
| MPWR | Monolithic Power Systems | Information Technology | Strong uptrend | 32.8% | 99.2% | 41.9% | +180.2% | +1598.7% | +498.7% | -1418.5% | 13 | 57% | 63.2% |
| TER | Teradyne | Information Technology | Strong uptrend | 33.9% | 89.9% | 44.8% | +221.1% | +1746.1% | +500.8% | -1525.0% | 19 | 30% | 55.4% |
| AVGO | Broadcom | Information Technology | Strong uptrend | 35.2% | 99.2% | 37.8% | +415.4% | +1945.0% | +725.9% | -1529.7% | 12 | 67% | 40.2% |
| FTNT | Fortinet | Information Technology | Strong uptrend | 37.1% | 99.8% | 39.9% | +643.0% | +2248.5% | +680.2% | -1605.5% | 15 | 63% | 33.4% |
| LITE | Lumentum | Information Technology | Strong uptrend | 36.6% | 76.1% | 53.6% | +545.4% | +2154.4% | +1310.0% | -1609.0% | 17 | 33% | 65.1% |
| PWR | Quanta Services | Industrials | Strong uptrend | 37.0% | 96.9% | 32.2% | +534.0% | +2219.1% | +864.6% | -1685.2% | 13 | 57% | 34.2% |
| LRCX | Lam Research | Information Technology | Strong uptrend | 42.0% | 97.1% | 44.9% | +1204.0% | +3228.2% | +904.9% | -2024.2% | 9 | 80% | 44.6% |
| KLAC | KLA Corporation | Information Technology | Strong uptrend | 39.0% | 99.2% | 40.0% | +407.0% | +2595.7% | +814.6% | -2188.7% | 13 | 57% | 45.4% |
| TSLA | Tesla, Inc. | Consumer Discretionary | Strong uptrend | 39.2% | 86.4% | 57.8% | +276.8% | +2635.7% | +703.2% | -2358.9% | 24 | 33% | 74.2% |
| DELL | Dell Technologies | Information Technology | Strong uptrend | 45.3% | 94.8% | 44.1% | +1197.6% | +4096.0% | +1442.4% | -2898.5% | 15 | 50% | 42.2% |
| ANET | Arista Networks | Information Technology | Strong uptrend | 44.2% | 97.1% | 43.9% | +319.7% | +3784.3% | +926.7% | -3464.7% | 13 | 43% | 49.0% |
| FIX | Comfort Systems USA | Industrials | Strong uptrend | 49.7% | 95.8% | 39.8% | +896.9% | +5559.9% | +2185.5% | -4663.0% | 17 | 44% | 62.0% |
| MU | Micron Technology | Information Technology | Strong uptrend | 50.8% | 89.3% | 49.4% | +1175.7% | +5987.1% | +1829.0% | -4811.4% | 13 | 43% | 39.2% |
| AMD | Advanced Micro Devices | Information Technology | Strong uptrend | 57.1% | 93.7% | 53.8% | +3483.6% | +9026.3% | +1736.6% | -5542.8% | 11 | 83% | 49.1% |
| NVDA | Nvidia | Information Technology | Strong uptrend | 62.9% | 96.7% | 45.1% | +4189.8% | +13038.9% | +2494.2% | -8849.2% | 5 | 100% | 35.6% |

## 12. Full results — every stock, one by one

Sorted by alpha (strategy return − buy & hold return), best first.

| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MRNA | Moderna | Health Care | Choppy uptrend | 35.4% | 48.7% | 81.0% | +3820.2% | +969.2% | +322.0% | +2851.0% | 9 | 40% | 62.1% |
| CVNA | Carvana | Consumer Discretionary | Strong uptrend | 43.1% | 75.9% | 95.1% | +4070.5% | +2830.6% | +741.1% | +1239.8% | 16 | 38% | 58.7% |
| NFLX | Netflix | Communication Services | Strong uptrend | 21.9% | 84.5% | 40.9% | +1014.2% | +621.9% | +108.8% | +392.3% | 10 | 60% | 42.4% |
| APP | AppLovin | Communication Services | Moderate uptrend | 34.8% | 61.5% | 74.7% | +670.8% | +409.4% | +524.7% | +261.4% | 10 | 20% | 62.7% |
| HOOD | Robinhood Markets | Financials | Choppy uptrend | 26.7% | 50.6% | 69.3% | +473.8% | +239.7% | +556.2% | +234.1% | 5 | 67% | 57.2% |
| OXY | Occidental Petroleum | Energy | Sideways / choppy | -2.5% | 38.4% | 49.2% | +201.8% | -22.0% | +34.8% | +223.8% | 15 | 38% | 38.3% |
| INTC | Intel | Information Technology | Moderate uptrend | 12.5% | 63.7% | 43.6% | +416.5% | +225.8% | +215.3% | +190.6% | 15 | 50% | 40.8% |
| TYL | Tyler Technologies | Information Technology | Moderate uptrend | 6.6% | 83.4% | 28.2% | +225.5% | +90.1% | +8.8% | +135.4% | 12 | 67% | 25.9% |
| EQT | EQT Corporation | Energy | Sideways / choppy | 2.5% | 51.6% | 49.5% | +154.4% | +28.5% | +106.5% | +125.9% | 14 | 43% | 36.9% |
| DVN | Devon Energy | Energy | Sideways / choppy | 0.6% | 36.7% | 49.7% | +108.3% | +6.7% | +51.3% | +101.6% | 13 | 29% | 55.0% |
| ILMN | Illumina, Inc. | Health Care | Sideways / choppy | 4.3% | 54.9% | 42.1% | +150.5% | +52.8% | +45.4% | +97.7% | 19 | 30% | 58.7% |
| BSX | Boston Scientific | Health Care | Moderate uptrend | 6.3% | 91.0% | 27.4% | +163.5% | +84.5% | +4.7% | +78.9% | 12 | 67% | 31.7% |
| GE | GE Aerospace | Industrials | Choppy uptrend | 8.7% | 50.5% | 36.6% | +208.8% | +130.4% | +338.4% | +78.3% | 11 | 50% | 54.7% |
| PNR | Pentair | Industrials | Sideways / choppy | 2.2% | 74.4% | 31.5% | +101.9% | +24.4% | -0.8% | +77.5% | 14 | 57% | 32.5% |
| FISV | Fiserv | Financials | Sideways / choppy | -0.7% | 84.9% | 33.0% | +70.6% | -6.5% | -48.8% | +77.1% | 14 | 57% | 47.0% |
| CSGP | CoStar Group | Real Estate | Sideways / choppy | 2.6% | 80.1% | 33.5% | +106.0% | +29.7% | -43.6% | +76.2% | 18 | 22% | 50.5% |
| PSKY | Paramount Skydance Corporation | Communication Services | Downtrend | -15.7% | 19.7% | 53.0% | -7.5% | -81.8% | -54.1% | +74.3% | 14 | 43% | 70.9% |
| FANG | Diamondback Energy | Energy | Moderate uptrend | 6.8% | 76.5% | 50.4% | +164.3% | +93.4% | +84.8% | +70.9% | 15 | 50% | 45.4% |
| TSN | Tyson Foods | Consumer Staples | Downtrend | -3.8% | 52.2% | 26.6% | +34.3% | -31.8% | -21.5% | +66.1% | 12 | 50% | 29.6% |
| APTV | Aptiv | Consumer Discretionary | Sideways / choppy | -2.8% | 53.5% | 40.5% | +36.5% | -25.1% | -45.5% | +61.6% | 14 | 43% | 46.1% |
| KHC | Kraft Heinz | Consumer Staples | Downtrend | -12.5% | 10.9% | 26.2% | -21.3% | -73.6% | -36.0% | +52.3% | 15 | 13% | 42.7% |
| COIN | Coinbase | Financials | Downtrend | -9.8% | 32.9% | 83.9% | +7.4% | -43.0% | +54.2% | +50.3% | 8 | 50% | 64.0% |
| MOS | Mosaic Company (The) | Materials | Sideways / choppy | -0.6% | 30.2% | 43.4% | +42.4% | -5.9% | -15.8% | +48.4% | 12 | 33% | 66.4% |
| CHTR | Charter Communications | Communication Services | Downtrend | -8.4% | 56.8% | 36.4% | -10.5% | -58.2% | -67.5% | +47.7% | 12 | 17% | 47.9% |
| SLB | Schlumberger | Energy | Downtrend | -4.1% | 32.7% | 41.9% | +10.2% | -34.5% | +28.7% | +44.6% | 13 | 43% | 41.8% |
| SPG | Simon Property Group | Real Estate | Sideways / choppy | -0.1% | 49.5% | 41.4% | +42.4% | -1.1% | +50.7% | +43.5% | 13 | 57% | 42.2% |
| WELL | Welltower | Real Estate | Moderate uptrend | 12.0% | 75.3% | 33.6% | +249.7% | +209.4% | +180.7% | +40.2% | 11 | 50% | 31.4% |
| IVZ | Invesco | Financials | Sideways / choppy | -0.1% | 34.0% | 37.7% | +37.3% | -1.1% | +58.7% | +38.4% | 15 | 38% | 53.3% |
| GIS | General Mills | Consumer Staples | Downtrend | -6.2% | 56.6% | 21.6% | -8.9% | -47.3% | -40.4% | +38.4% | 14 | 43% | 31.8% |
| DASH | DoorDash | Consumer Discretionary | Sideways / choppy | 1.7% | 49.0% | 52.1% | +48.5% | +10.5% | +71.1% | +38.0% | 9 | 40% | 43.9% |
| BAX | Baxter International | Health Care | Downtrend | -6.9% | 54.1% | 29.6% | -14.0% | -50.9% | -49.4% | +36.9% | 15 | 38% | 51.5% |
| FIS | Fidelity National Information Services | Financials | Downtrend | -7.5% | 52.0% | 29.8% | -20.3% | -54.0% | -57.7% | +33.8% | 10 | 20% | 46.0% |
| DG | Dollar General | Consumer Staples | Moderate uptrend | 6.0% | 69.0% | 32.5% | +110.8% | +78.4% | +0.7% | +32.4% | 13 | 57% | 38.7% |
| DOC | Healthpeak Properties | Real Estate | Downtrend | -5.2% | 25.8% | 31.4% | -10.8% | -41.2% | -17.7% | +30.5% | 17 | 44% | 32.6% |
| VMRK | Vivmark Residential | Real Estate | Sideways / choppy | -0.4% | 45.5% | 25.8% | +24.1% | -4.4% | -8.9% | +28.5% | 14 | 43% | 30.7% |
| IP | International Paper | Materials | Sideways / choppy | -2.6% | 49.9% | 32.2% | +3.5% | -22.9% | -18.7% | +26.5% | 12 | 33% | 46.3% |
| NKE | Nike, Inc. | Consumer Discretionary | Downtrend | -3.8% | 60.4% | 31.9% | -6.4% | -32.1% | -55.2% | +25.7% | 16 | 25% | 46.6% |
| LYB | LyondellBasell | Materials | Downtrend | -3.2% | 54.7% | 36.2% | -2.8% | -27.9% | -29.4% | +25.1% | 18 | 33% | 42.1% |
| GPN | Global Payments | Financials | Sideways / choppy | 1.2% | 52.8% | 35.1% | +36.0% | +12.7% | -22.1% | +23.3% | 13 | 57% | 46.1% |
| ERIE | Erie Indemnity | Financials | Moderate uptrend | 8.1% | 85.5% | 26.8% | +139.2% | +118.3% | +16.0% | +20.9% | 10 | 80% | 36.2% |
| CMCSA | Comcast | Communication Services | Downtrend | -3.4% | 59.5% | 24.7% | -8.9% | -29.5% | -39.4% | +20.6% | 16 | 38% | 34.1% |
| TSCO | Tractor Supply | Consumer Discretionary | Moderate uptrend | 9.1% | 80.7% | 29.6% | +159.0% | +139.6% | +25.8% | +19.4% | 12 | 67% | 27.9% |
| ALB | Albemarle Corporation | Materials | Sideways / choppy | 2.5% | 59.5% | 48.3% | +47.2% | +28.4% | -0.8% | +18.8% | 14 | 29% | 62.6% |
| FRT | Federal Realty Investment Trust | Real Estate | Downtrend | -3.3% | 40.0% | 30.6% | -10.0% | -28.2% | +0.4% | +18.2% | 23 | 33% | 35.3% |
| IFF | International Flavors & Fragrances | Materials | Downtrend | -5.0% | 44.6% | 31.5% | -23.8% | -40.1% | -18.3% | +16.3% | 19 | 30% | 53.1% |
| DOW | Dow Inc. | Materials | Downtrend | -7.1% | 42.6% | 37.9% | -26.4% | -42.3% | -36.5% | +15.9% | 14 | 14% | 51.0% |
| ESS | Essex Property Trust | Real Estate | Sideways / choppy | 2.0% | 65.4% | 26.9% | +37.4% | +22.0% | +4.6% | +15.5% | 13 | 57% | 28.5% |
| TPR | Tapestry, Inc. | Consumer Discretionary | Moderate uptrend | 12.0% | 61.8% | 43.5% | +226.7% | +211.5% | +197.1% | +15.2% | 18 | 56% | 42.9% |
| CCL | Carnival Corporation | Consumer Discretionary | Downtrend | -7.6% | 41.1% | 56.3% | -40.9% | -54.4% | -1.3% | +13.5% | 20 | 30% | 62.1% |
| KIM | Kimco Realty | Real Estate | Sideways / choppy | -2.5% | 48.4% | 36.4% | -11.0% | -22.5% | +17.5% | +11.5% | 20 | 30% | 47.5% |
| HRL | Hormel Foods | Consumer Staples | Downtrend | -6.3% | 59.3% | 22.1% | -38.7% | -48.0% | -45.6% | +9.4% | 18 | 22% | 49.0% |
| ARE | Alexandria Real Estate Equities | Real Estate | Downtrend | -7.5% | 57.2% | 30.4% | -49.4% | -54.1% | -55.6% | +4.7% | 18 | 11% | 59.0% |
| MKC | McCormick & Company | Consumer Staples | Sideways / choppy | -0.4% | 68.1% | 24.2% | -0.3% | -4.0% | -30.8% | +3.8% | 18 | 22% | 38.2% |
| MAA | Mid-America Apartment Communities | Real Estate | Sideways / choppy | 2.3% | 71.3% | 26.4% | +26.0% | +25.9% | -7.8% | +0.1% | 12 | 50% | 44.2% |
| ZTS | Zoetis | Health Care | Sideways / choppy | 3.2% | 79.3% | 28.2% | +35.9% | +36.6% | -37.6% | -0.7% | 12 | 50% | 36.8% |
| BF-B | Brown–Forman | Consumer Staples | Downtrend | -3.7% | 64.1% | 27.4% | -32.0% | -31.1% | -45.2% | -0.9% | 22 | 18% | 56.6% |
| CLX | Clorox | Consumer Staples | Downtrend | -3.9% | 57.2% | 24.3% | -34.9% | -33.1% | -41.6% | -1.9% | 22 | 18% | 55.4% |
| TGT | Target Corporation | Consumer Staples | Choppy uptrend | 8.7% | 55.3% | 33.0% | +126.5% | +129.3% | +47.1% | -2.7% | 15 | 50% | 39.9% |
| WY | Weyerhaeuser | Real Estate | Downtrend | -4.6% | 46.5% | 32.4% | -40.2% | -37.4% | -33.3% | -2.8% | 20 | 20% | 47.5% |
| MMM | 3M | Industrials | Sideways / choppy | 1.4% | 55.8% | 26.2% | +11.9% | +15.1% | +27.3% | -3.2% | 13 | 43% | 33.2% |
| AZO | AutoZone | Consumer Discretionary | Moderate uptrend | 14.1% | 91.2% | 27.7% | +270.1% | +273.8% | +117.4% | -3.7% | 8 | 50% | 25.5% |
| EL | Estée Lauder Companies (The) | Consumer Staples | Sideways / choppy | 0.6% | 62.3% | 36.4% | -0.3% | +6.7% | -28.8% | -6.9% | 17 | 22% | 61.3% |
| PYPL | PayPal | Financials | Sideways / choppy | 3.0% | 53.0% | 38.3% | +26.8% | +34.3% | -28.7% | -7.5% | 13 | 43% | 49.4% |
| PCG | PG&E Corporation | Utilities | Downtrend | -14.8% | 27.9% | 61.0% | -87.6% | -79.8% | -25.3% | -7.7% | 22 | 9% | 89.2% |
| COP | ConocoPhillips | Energy | Moderate uptrend | 11.3% | 65.0% | 36.3% | +184.6% | +192.8% | +86.0% | -8.2% | 15 | 50% | 39.3% |
| ADM | Archer Daniels Midland | Consumer Staples | Moderate uptrend | 6.8% | 65.6% | 27.0% | +83.8% | +92.4% | +51.5% | -8.6% | 13 | 43% | 35.4% |
| EOG | EOG Resources | Energy | Sideways / choppy | 3.8% | 71.3% | 40.1% | +36.2% | +45.1% | +49.5% | -8.9% | 19 | 50% | 47.6% |
| XOM | ExxonMobil | Energy | Choppy uptrend | 6.3% | 53.0% | 28.6% | +74.7% | +84.0% | +99.6% | -9.3% | 17 | 22% | 34.8% |
| LULU | Lululemon Athletica | Consumer Discretionary | Moderate uptrend | 5.2% | 73.0% | 40.4% | +56.7% | +66.1% | -37.7% | -9.4% | 16 | 38% | 56.8% |
| VTRS | Viatris | Health Care | Downtrend | -7.3% | 10.5% | 37.9% | -63.9% | -53.2% | +18.0% | -10.7% | 19 | 10% | 81.6% |
| BXP | BXP, Inc. | Real Estate | Downtrend | -7.4% | 36.1% | 33.5% | -64.6% | -53.5% | -28.0% | -11.1% | 23 | 17% | 65.7% |
| CCI | Crown Castle | Real Estate | Downtrend | -3.2% | 59.5% | 26.8% | -39.3% | -28.0% | -41.9% | -11.3% | 24 | 17% | 63.1% |
| WYNN | Wynn Resorts | Consumer Discretionary | Sideways / choppy | -1.8% | 42.4% | 46.3% | -28.3% | -16.7% | -19.5% | -11.6% | 20 | 40% | 69.1% |
| STZ | Constellation Brands | Consumer Staples | Downtrend | -3.7% | 75.3% | 28.9% | -43.4% | -31.7% | -42.2% | -11.6% | 24 | 17% | 60.9% |
| BIIB | Biogen | Health Care | Downtrend | -3.1% | 40.5% | 38.6% | -39.5% | -27.3% | -4.1% | -12.2% | 15 | 38% | 70.2% |
| VTR | Ventas | Real Estate | Sideways / choppy | 2.1% | 43.2% | 38.2% | +10.2% | +22.6% | +55.7% | -12.4% | 17 | 33% | 51.7% |
| PFE | Pfizer | Health Care | Sideways / choppy | -1.1% | 55.6% | 23.8% | -23.3% | -10.8% | -14.5% | -12.5% | 23 | 33% | 42.0% |
| T | AT&T | Communication Services | Sideways / choppy | -1.9% | 38.6% | 23.7% | -29.9% | -17.3% | +13.1% | -12.6% | 19 | 20% | 46.8% |
| UDR | UDR, Inc. | Real Estate | Sideways / choppy | -0.6% | 56.0% | 27.2% | -20.0% | -6.0% | -16.8% | -14.0% | 14 | 43% | 42.8% |
| BEN | Franklin Resources | Financials | Sideways / choppy | -0.7% | 27.0% | 31.2% | -22.7% | -7.2% | +19.3% | -15.5% | 19 | 40% | 55.1% |
| KDP | Keurig Dr Pepper | Consumer Staples | Downtrend | -10.0% | 21.0% | 55.7% | -80.9% | -65.0% | -10.6% | -15.9% | 21 | 18% | 85.8% |
| UPS | United Parcel Service | Industrials | Sideways / choppy | -1.5% | 58.3% | 28.7% | -31.0% | -14.1% | -26.3% | -16.9% | 20 | 10% | 52.0% |
| REG | Regency Centers | Real Estate | Sideways / choppy | -0.6% | 64.8% | 31.7% | -22.4% | -5.5% | +16.5% | -16.9% | 26 | 15% | 40.1% |
| AMT | American Tower | Real Estate | Sideways / choppy | 4.1% | 67.9% | 25.9% | +31.6% | +49.1% | -8.9% | -17.5% | 14 | 43% | 43.8% |
| F | Ford Motor Company | Consumer Discretionary | Sideways / choppy | 0.5% | 32.9% | 39.0% | -12.2% | +5.3% | +16.0% | -17.5% | 20 | 20% | 60.5% |
| HAL | Halliburton | Energy | Downtrend | -3.1% | 45.7% | 49.1% | -44.6% | -27.0% | +19.0% | -17.6% | 20 | 30% | 58.6% |
| WBD | Warner Bros. Discovery | Communication Services | Sideways / choppy | 1.4% | 30.6% | 50.1% | -3.1% | +14.6% | +76.2% | -17.7% | 23 | 17% | 73.0% |
| BMY | Bristol Myers Squibb | Health Care | Sideways / choppy | 1.5% | 55.3% | 25.0% | -2.8% | +16.6% | +9.8% | -19.3% | 17 | 33% | 40.4% |
| APA | APA Corporation | Energy | Downtrend | -3.9% | 27.2% | 62.5% | -52.5% | -33.1% | +57.3% | -19.4% | 13 | 29% | 81.8% |
| DIS | Walt Disney Company (The) | Communication Services | Sideways / choppy | 1.3% | 61.0% | 27.5% | -5.7% | +14.3% | -5.6% | -20.0% | 19 | 40% | 41.6% |
| WDAY | Workday, Inc. | Information Technology | Moderate uptrend | 7.5% | 77.6% | 39.4% | +85.5% | +106.6% | +14.0% | -21.1% | 17 | 33% | 39.8% |
| ADBE | Adobe Inc. | Information Technology | Moderate uptrend | 8.1% | 71.7% | 33.3% | +95.2% | +116.9% | -18.5% | -21.8% | 10 | 80% | 35.4% |
| NWS | News Corp (Class B) | Communication Services | Moderate uptrend | 8.4% | 66.0% | 29.8% | +100.4% | +123.3% | +75.9% | -22.9% | 15 | 50% | 33.2% |
| CVS | CVS Health | Health Care | Sideways / choppy | 0.0% | 38.8% | 30.9% | -23.2% | +0.2% | +22.3% | -23.4% | 19 | 30% | 49.2% |
| EXC | Exelon | Utilities | Moderate uptrend | 5.4% | 84.3% | 23.5% | +46.1% | +69.9% | +17.9% | -23.8% | 20 | 50% | 26.4% |
| D | Dominion Energy | Utilities | Sideways / choppy | -2.0% | 55.4% | 21.5% | -42.1% | -18.3% | -8.8% | -23.8% | 26 | 23% | 56.2% |
| ACN | Accenture | Information Technology | Sideways / choppy | 3.7% | 83.9% | 27.9% | +20.3% | +44.2% | -16.8% | -23.8% | 10 | 60% | 41.2% |
| SWK | Stanley Black & Decker | Industrials | Sideways / choppy | -2.9% | 50.5% | 35.6% | -50.9% | -25.7% | -17.6% | -25.2% | 17 | 22% | 63.2% |
| PODD | Insulet Corporation | Health Care | Moderate uptrend | 12.8% | 81.8% | 40.8% | +207.2% | +232.5% | +6.9% | -25.3% | 8 | 50% | 43.3% |
| RMD | ResMed/ | Health Care | Moderate uptrend | 13.1% | 88.7% | 31.5% | +216.6% | +242.6% | +52.1% | -26.0% | 13 | 86% | 35.3% |
| NCLH | Norwegian Cruise Line Holdings | Consumer Discretionary | Downtrend | -9.0% | 37.3% | 62.3% | -89.0% | -61.2% | -39.0% | -27.7% | 28 | 14% | 92.0% |
| VRSK | Verisk Analytics | Industrials | Moderate uptrend | 7.6% | 89.3% | 24.3% | +80.4% | +108.2% | +9.3% | -27.8% | 16 | 75% | 30.5% |
| AMCR | Amcor | Materials | Downtrend | -3.2% | 48.2% | 25.2% | -55.3% | -27.4% | -18.4% | -27.9% | 19 | 20% | 61.2% |
| DD | DuPont | Industrials | Sideways / choppy | 3.6% | 64.2% | 31.0% | +14.3% | +42.2% | +39.6% | -28.0% | 16 | 25% | 42.0% |
| USB | U.S. Bancorp | Financials | Sideways / choppy | 3.3% | 64.8% | 29.8% | +10.0% | +38.3% | +24.7% | -28.3% | 15 | 38% | 38.2% |
| LVS | Las Vegas Sands | Consumer Discretionary | Downtrend | -3.8% | 48.6% | 35.8% | -60.8% | -32.2% | -24.2% | -28.5% | 20 | 30% | 74.4% |
| CINF | Cincinnati Financial | Financials | Moderate uptrend | 8.0% | 86.8% | 27.9% | +86.7% | +115.5% | +62.6% | -28.8% | 19 | 40% | 25.5% |
| FDX | FedEx | Industrials | Moderate uptrend | 7.3% | 69.8% | 32.7% | +73.8% | +103.1% | +61.1% | -29.3% | 13 | 43% | 37.8% |
| HAS | Hasbro | Consumer Discretionary | Sideways / choppy | 1.1% | 60.0% | 34.7% | -18.3% | +11.0% | +12.0% | -29.4% | 19 | 40% | 50.1% |
| PSA | Public Storage | Real Estate | Sideways / choppy | 2.6% | 74.0% | 23.8% | -0.6% | +29.1% | +12.8% | -29.6% | 18 | 22% | 39.3% |
| NWSA | News Corp (Class A) | Communication Services | Moderate uptrend | 7.4% | 63.1% | 29.1% | +73.6% | +103.8% | +62.4% | -30.2% | 15 | 50% | 30.5% |
| TXT | Textron | Industrials | Moderate uptrend | 6.8% | 81.8% | 31.9% | +62.4% | +92.7% | +28.4% | -30.3% | 10 | 60% | 24.9% |
| AIG | American International Group | Financials | Sideways / choppy | 2.3% | 53.3% | 33.6% | -5.9% | +25.0% | +33.1% | -30.9% | 20 | 30% | 35.8% |
| O | Realty Income | Real Estate | Sideways / choppy | -1.5% | 60.4% | 27.3% | -45.8% | -14.4% | -7.3% | -31.5% | 24 | 8% | 59.5% |
| TROW | T. Rowe Price | Financials | Sideways / choppy | 4.7% | 50.7% | 28.5% | +27.1% | +58.7% | -3.4% | -31.5% | 17 | 33% | 42.1% |
| BKR | Baker Hughes | Energy | Sideways / choppy | 1.4% | 50.1% | 41.4% | -17.8% | +14.6% | +94.5% | -32.3% | 21 | 45% | 48.9% |
| OKE | Oneok | Energy | Moderate uptrend | 5.6% | 83.6% | 41.7% | +38.4% | +72.5% | +47.2% | -34.1% | 13 | 57% | 36.3% |
| OMC | Omnicom Group | Communication Services | Sideways / choppy | -1.1% | 58.7% | 27.7% | -45.3% | -10.4% | +0.0% | -34.9% | 25 | 23% | 47.6% |
| KMB | Kimberly-Clark | Consumer Staples | Sideways / choppy | -2.5% | 62.7% | 20.8% | -58.2% | -22.0% | -21.3% | -36.2% | 28 | 14% | 59.3% |
| CSCO | Cisco | Information Technology | Moderate uptrend | 12.9% | 84.7% | 24.8% | +200.1% | +236.4% | +122.1% | -36.3% | 11 | 50% | 26.7% |
| SJM | J.M. Smucker Company (The) | Consumer Staples | Sideways / choppy | -1.1% | 50.1% | 23.2% | -47.4% | -10.7% | +1.8% | -36.7% | 23 | 25% | 53.6% |
| CPT | Camden Property Trust | Real Estate | Sideways / choppy | 1.6% | 64.2% | 25.6% | -19.7% | +17.2% | -5.9% | -36.8% | 18 | 33% | 43.6% |
| GEN | Gen Digital | Information Technology | Sideways / choppy | -1.5% | 55.8% | 36.2% | -51.1% | -13.9% | -8.3% | -37.2% | 19 | 20% | 53.6% |
| HSY | Hershey Company (The) | Consumer Staples | Moderate uptrend | 5.7% | 74.6% | 22.0% | +36.6% | +74.0% | +10.7% | -37.4% | 18 | 33% | 30.9% |
| VZ | Verizon | Communication Services | Sideways / choppy | -1.0% | 52.2% | 21.0% | -47.4% | -9.4% | -0.5% | -38.0% | 23 | 25% | 47.5% |
| IT | Gartner | Information Technology | Moderate uptrend | 7.8% | 82.8% | 36.5% | +73.7% | +112.4% | +1.5% | -38.8% | 19 | 40% | 47.9% |
| ZBH | Zimmer Biomet | Health Care | Downtrend | -3.2% | 52.6% | 28.6% | -67.1% | -27.9% | -21.4% | -39.2% | 23 | 8% | 70.6% |
| KMI | Kinder Morgan | Energy | Sideways / choppy | 2.9% | 37.3% | 26.8% | -6.5% | +32.9% | +59.9% | -39.5% | 20 | 40% | 50.1% |
| PPL | PPL Corporation | Utilities | Sideways / choppy | -0.8% | 42.6% | 26.1% | -47.1% | -7.3% | +4.7% | -39.8% | 26 | 8% | 63.4% |
| SBAC | SBA Communications | Real Estate | Sideways / choppy | 4.0% | 62.3% | 28.2% | +8.3% | +48.1% | -19.5% | -39.8% | 20 | 30% | 60.9% |
| DTE | DTE Energy | Utilities | Sideways / choppy | 4.3% | 87.2% | 22.0% | +12.1% | +52.3% | +12.6% | -40.3% | 14 | 43% | 26.9% |
| AES | AES Corporation | Utilities | Sideways / choppy | 1.5% | 48.4% | 35.1% | -24.6% | +15.7% | -5.4% | -40.3% | 19 | 30% | 50.0% |
| NI | NiSource | Utilities | Moderate uptrend | 5.0% | 83.2% | 22.1% | +23.2% | +63.5% | +40.5% | -40.3% | 16 | 50% | 33.4% |
| PPG | PPG Industries | Materials | Sideways / choppy | 0.4% | 60.8% | 27.2% | -36.9% | +4.0% | -10.0% | -40.9% | 24 | 25% | 51.6% |
| EIX | Edison International | Utilities | Downtrend | -3.1% | 55.3% | 28.4% | -68.6% | -27.1% | -19.2% | -41.5% | 24 | 8% | 72.5% |
| CNP | CenterPoint Energy | Utilities | Sideways / choppy | 4.7% | 83.2% | 27.7% | +16.1% | +58.6% | +31.1% | -42.5% | 16 | 38% | 43.2% |
| AOS | A. O. Smith | Industrials | Sideways / choppy | 1.7% | 70.0% | 27.4% | -24.3% | +18.7% | -1.9% | -43.1% | 18 | 33% | 39.7% |
| FE | FirstEnergy | Utilities | Sideways / choppy | 2.7% | 63.7% | 25.0% | -13.1% | +30.9% | +13.8% | -44.0% | 20 | 40% | 42.7% |
| SBUX | Starbucks | Consumer Discretionary | Moderate uptrend | 5.8% | 79.0% | 28.8% | +30.3% | +75.2% | +18.7% | -44.9% | 19 | 30% | 36.1% |
| ECHO | EchoStar | Communication Services | Choppy uptrend | 9.8% | 40.5% | 52.2% | +108.7% | +155.0% | +229.3% | -46.3% | 18 | 33% | 65.5% |
| TRGP | Targa Resources | Energy | Choppy uptrend | 18.9% | 55.6% | 49.5% | +419.3% | +465.8% | +441.6% | -46.5% | 15 | 50% | 32.9% |
| MDT | Medtronic | Health Care | Sideways / choppy | 0.3% | 62.7% | 23.2% | -44.7% | +2.6% | -3.0% | -47.3% | 27 | 14% | 49.1% |
| BG | Bunge Global | Consumer Staples | Choppy uptrend | 6.3% | 57.9% | 29.9% | +35.8% | +84.0% | +45.6% | -48.3% | 22 | 27% | 47.4% |
| GPC | Genuine Parts Company | Consumer Discretionary | Sideways / choppy | 2.6% | 72.3% | 30.1% | -19.6% | +29.0% | +14.4% | -48.6% | 27 | 29% | 37.1% |
| INCY | Incyte | Health Care | Sideways / choppy | 2.8% | 43.2% | 34.6% | -17.9% | +31.4% | +57.0% | -49.3% | 15 | 13% | 61.3% |
| EFX | Equifax | Industrials | Sideways / choppy | 1.0% | 80.5% | 34.9% | -39.3% | +10.1% | -12.3% | -49.3% | 16 | 25% | 62.0% |
| TFC | Truist Financial | Financials | Sideways / choppy | 2.4% | 66.5% | 33.4% | -23.8% | +26.4% | +5.8% | -50.2% | 17 | 44% | 49.4% |
| MO | Altria | Consumer Staples | Sideways / choppy | 0.9% | 48.0% | 24.0% | -41.8% | +8.8% | +33.2% | -50.7% | 25 | 23% | 62.8% |
| PEP | PepsiCo | Consumer Staples | Sideways / choppy | 1.7% | 80.5% | 19.1% | -35.1% | +18.3% | -7.4% | -53.4% | 26 | 15% | 46.4% |
| FOXA | Fox Corporation (Class A) | Communication Services | Choppy uptrend | 5.6% | 47.3% | 31.2% | -3.1% | +51.2% | +69.1% | -54.3% | 13 | 29% | 42.0% |
| LUV | Southwest Airlines | Industrials | Sideways / choppy | 0.7% | 50.3% | 36.8% | -47.2% | +7.4% | +4.9% | -54.6% | 22 | 27% | 72.1% |
| KEY | KeyCorp | Financials | Moderate uptrend | 5.4% | 64.6% | 39.0% | +14.7% | +69.4% | +22.3% | -54.6% | 14 | 57% | 38.9% |
| PRU | Prudential Financial | Financials | Sideways / choppy | 3.9% | 68.5% | 31.5% | -9.0% | +46.3% | +23.0% | -55.3% | 17 | 33% | 42.2% |
| DUK | Duke Energy | Utilities | Sideways / choppy | 3.5% | 82.6% | 20.5% | -13.7% | +41.6% | +18.6% | -55.3% | 12 | 33% | 38.7% |
| FOX | Fox Corporation (Class B) | Communication Services | Sideways / choppy | 4.3% | 42.8% | 30.6% | -17.9% | +37.8% | +60.4% | -55.7% | 15 | 25% | 40.6% |
| EVRG | Evergy | Utilities | Sideways / choppy | 3.2% | 78.8% | 23.0% | -18.3% | +37.5% | +29.7% | -55.9% | 16 | 38% | 54.8% |
| DPZ | Domino's | Consumer Discretionary | Moderate uptrend | 6.8% | 81.6% | 29.1% | +36.5% | +92.4% | -6.1% | -55.9% | 16 | 50% | 35.5% |
| ABNB | Airbnb | Consumer Discretionary | Sideways / choppy | 2.1% | 47.0% | 43.8% | -44.0% | +13.1% | +17.3% | -57.1% | 15 | 25% | 59.9% |
| DLTR | Dollar Tree | Consumer Staples | Sideways / choppy | 3.8% | 73.8% | 35.4% | -13.1% | +44.5% | +13.4% | -57.6% | 21 | 36% | 49.3% |
| CL | Colgate-Palmolive | Consumer Staples | Sideways / choppy | 1.5% | 76.3% | 18.0% | -42.8% | +16.1% | +11.8% | -58.9% | 26 | 23% | 51.1% |
| XEL | Xcel Energy | Utilities | Moderate uptrend | 5.4% | 85.9% | 22.6% | +8.8% | +69.7% | +17.2% | -60.8% | 20 | 40% | 48.8% |
| OTIS | Otis Worldwide | Industrials | Moderate uptrend | 6.0% | 88.3% | 21.5% | -15.6% | +46.5% | -16.3% | -62.2% | 10 | 40% | 30.9% |
| MGM | MGM Resorts | Consumer Discretionary | Sideways / choppy | 2.3% | 71.1% | 45.1% | -37.5% | +25.2% | +0.8% | -62.7% | 14 | 14% | 63.6% |
| PAYX | Paychex | Industrials | Moderate uptrend | 5.8% | 89.1% | 25.0% | +12.4% | +75.2% | +11.7% | -62.8% | 21 | 36% | 36.1% |
| FFIV | F5, Inc. | Information Technology | Moderate uptrend | 13.5% | 74.2% | 27.8% | +192.5% | +255.5% | +159.4% | -62.9% | 11 | 83% | 27.5% |
| BALL | Ball Corporation | Materials | Sideways / choppy | 3.3% | 65.6% | 28.9% | -24.5% | +38.7% | +1.5% | -63.2% | 25 | 23% | 59.1% |
| PNC | PNC Financial Services | Financials | Moderate uptrend | 9.6% | 81.3% | 29.6% | +86.9% | +150.5% | +51.4% | -63.6% | 7 | 75% | 29.0% |
| INVH | Invitation Homes | Real Estate | Sideways / choppy | 2.7% | 71.7% | 27.5% | -34.6% | +29.0% | -7.8% | -63.6% | 18 | 11% | 47.7% |
| BA | Boeing | Industrials | Sideways / choppy | 4.2% | 54.1% | 48.0% | -14.4% | +50.3% | -6.5% | -64.8% | 24 | 17% | 70.7% |
| GD | General Dynamics | Industrials | Moderate uptrend | 8.1% | 86.0% | 24.2% | +52.1% | +117.0% | +58.9% | -64.9% | 13 | 43% | 25.9% |
| PEG | Public Service Enterprise Group | Utilities | Sideways / choppy | 5.0% | 91.4% | 21.9% | -3.3% | +62.3% | +12.0% | -65.6% | 26 | 31% | 39.5% |
| HSIC | Henry Schein | Health Care | Sideways / choppy | 3.1% | 72.8% | 27.5% | -31.8% | +35.1% | +25.4% | -66.9% | 23 | 25% | 49.8% |
| CRH | CRH plc | Materials | Moderate uptrend | 9.8% | 85.9% | 31.5% | +88.4% | +155.6% | +85.8% | -67.2% | 16 | 38% | 32.8% |
| GILD | Gilead Sciences | Health Care | Choppy uptrend | 6.7% | 47.4% | 25.0% | +23.5% | +90.8% | +97.8% | -67.3% | 25 | 31% | 45.0% |
| ES | Eversource Energy | Utilities | Sideways / choppy | 1.6% | 68.1% | 24.0% | -49.9% | +17.5% | -8.4% | -67.4% | 28 | 21% | 69.3% |
| HST | Host Hotels & Resorts | Real Estate | Sideways / choppy | 3.7% | 59.1% | 32.0% | -24.0% | +44.0% | +30.7% | -68.0% | 23 | 25% | 54.1% |
| ED | Consolidated Edison | Utilities | Sideways / choppy | 3.2% | 83.7% | 19.8% | -31.2% | +36.9% | +19.3% | -68.2% | 26 | 31% | 41.7% |
| VICI | Vici Properties | Real Estate | Sideways / choppy | 1.8% | 75.7% | 30.6% | -51.8% | +16.4% | -11.3% | -68.2% | 18 | 22% | 57.0% |
| CMS | CMS Energy | Utilities | Sideways / choppy | 4.1% | 88.9% | 20.8% | -18.6% | +49.8% | +8.7% | -68.4% | 18 | 33% | 47.0% |
| RVTY | Revvity | Health Care | Moderate uptrend | 10.4% | 68.6% | 30.6% | +100.9% | +169.3% | +55.4% | -68.4% | 17 | 44% | 49.0% |
| PNW | Pinnacle West Capital | Utilities | Sideways / choppy | 1.9% | 68.6% | 24.2% | -48.2% | +20.7% | +11.9% | -69.0% | 26 | 31% | 62.8% |
| CTSH | Cognizant | Information Technology | Sideways / choppy | 1.9% | 62.0% | 29.5% | -49.6% | +20.2% | -15.7% | -69.7% | 22 | 27% | 62.6% |
| EXR | Extra Space Storage | Real Estate | Moderate uptrend | 5.3% | 77.8% | 27.2% | -3.1% | +67.9% | +12.2% | -71.0% | 20 | 30% | 55.1% |
| SWKS | Skyworks Solutions | Information Technology | Sideways / choppy | 1.6% | 48.0% | 36.0% | -54.6% | +17.3% | -5.8% | -71.9% | 25 | 23% | 75.2% |
| LNT | Alliant Energy | Utilities | Moderate uptrend | 5.2% | 86.2% | 21.3% | -6.9% | +66.0% | +24.1% | -72.9% | 16 | 38% | 48.9% |
| FTV | Fortive | Industrials | Moderate uptrend | 5.7% | 80.9% | 26.2% | +1.6% | +74.7% | +15.0% | -73.1% | 20 | 50% | 40.1% |
| INTU | Intuit | Information Technology | Moderate uptrend | 9.6% | 91.6% | 33.3% | +77.1% | +150.7% | -5.1% | -73.5% | 12 | 50% | 34.8% |
| UHS | Universal Health Services | Health Care | Sideways / choppy | 3.8% | 78.8% | 34.1% | -28.7% | +45.2% | +30.9% | -73.8% | 24 | 25% | 47.9% |
| FDS | FactSet | Financials | Moderate uptrend | 5.4% | 88.0% | 28.7% | -5.4% | +68.5% | -4.0% | -73.8% | 19 | 40% | 39.9% |
| MRK | Merck & Co. | Health Care | Moderate uptrend | 9.6% | 85.1% | 23.6% | +75.8% | +149.8% | +84.3% | -74.0% | 19 | 30% | 45.9% |
| EBAY | eBay Inc. | Consumer Discretionary | Moderate uptrend | 12.6% | 78.0% | 31.3% | +152.9% | +228.0% | +130.6% | -75.0% | 11 | 33% | 36.7% |
| AEP | American Electric Power | Utilities | Moderate uptrend | 6.3% | 88.7% | 22.0% | +9.2% | +84.3% | +38.1% | -75.1% | 16 | 50% | 48.4% |
| WFC | Wells Fargo | Financials | Moderate uptrend | 6.5% | 65.2% | 33.2% | +11.8% | +87.4% | +69.5% | -75.6% | 21 | 18% | 51.3% |
| BNY | BNY Mellon | Financials | Moderate uptrend | 14.2% | 70.4% | 26.5% | +200.6% | +276.5% | +181.5% | -75.9% | 13 | 29% | 24.8% |
| HIG | Hartford (The) | Financials | Moderate uptrend | 11.2% | 88.9% | 27.9% | +114.1% | +190.1% | +91.2% | -76.1% | 14 | 57% | 23.5% |
| TKO | TKO Group Holdings | Communication Services | Strong uptrend | 24.0% | 88.0% | 35.4% | +681.5% | +757.6% | +230.8% | -76.1% | 14 | 57% | 35.3% |
| HBAN | Huntington Bancshares | Financials | Sideways / choppy | 4.7% | 76.9% | 35.4% | -18.0% | +58.6% | +14.8% | -76.7% | 20 | 40% | 51.5% |
| COO | Cooper Companies (The) | Health Care | Sideways / choppy | 2.1% | 74.6% | 28.8% | -53.3% | +23.6% | -25.5% | -76.9% | 20 | 20% | 65.5% |
| LEN | Lennar | Consumer Discretionary | Moderate uptrend | 7.4% | 78.0% | 37.0% | +26.9% | +103.8% | +13.4% | -77.0% | 14 | 71% | 55.3% |
| PG | Procter & Gamble | Consumer Staples | Moderate uptrend | 5.0% | 83.7% | 17.7% | -14.3% | +62.9% | +19.6% | -77.2% | 24 | 42% | 39.0% |
| WMB | Williams Companies | Energy | Choppy uptrend | 8.5% | 54.7% | 29.0% | +47.7% | +125.4% | +122.9% | -77.7% | 13 | 29% | 48.3% |
| DLR | Digital Realty | Real Estate | Moderate uptrend | 6.3% | 86.0% | 27.2% | +6.2% | +83.9% | +37.4% | -77.7% | 15 | 38% | 33.1% |
| KR | Kroger | Consumer Staples | Moderate uptrend | 7.1% | 77.8% | 29.2% | +18.9% | +97.9% | +57.1% | -79.1% | 20 | 30% | 36.5% |
| ROST | Ross Stores | Consumer Discretionary | Moderate uptrend | 13.9% | 91.2% | 32.7% | +187.1% | +267.2% | +129.6% | -80.1% | 11 | 100% | 25.2% |
| AEE | Ameren | Utilities | Moderate uptrend | 7.6% | 89.5% | 18.5% | +27.6% | +108.3% | +31.5% | -80.7% | 18 | 44% | 38.3% |
| JCI | Johnson Controls | Industrials | Moderate uptrend | 12.4% | 74.0% | 29.1% | +141.5% | +222.8% | +185.9% | -81.3% | 15 | 38% | 36.4% |
| NEE | NextEra Energy | Utilities | Moderate uptrend | 9.5% | 88.9% | 25.2% | +66.3% | +148.8% | +32.2% | -82.5% | 16 | 50% | 48.0% |
| UBER | Uber | Industrials | Moderate uptrend | 7.2% | 62.5% | 47.8% | -16.0% | +67.5% | +54.2% | -83.5% | 14 | 29% | 68.2% |
| BDX | Becton Dickinson | Health Care | Sideways / choppy | 2.9% | 71.7% | 22.7% | -50.3% | +33.3% | +4.7% | -83.6% | 29 | 13% | 70.4% |
| WEC | WEC Energy Group | Utilities | Moderate uptrend | 5.4% | 87.4% | 21.8% | -14.9% | +69.4% | +20.8% | -84.3% | 22 | 27% | 55.7% |
| SYY | Sysco | Consumer Staples | Sideways / choppy | 4.8% | 80.3% | 32.5% | -24.2% | +60.1% | +12.7% | -84.3% | 21 | 18% | 49.7% |
| MLM | Martin Marietta Materials | Materials | Moderate uptrend | 10.5% | 92.4% | 30.4% | +85.9% | +170.4% | +57.9% | -84.5% | 20 | 40% | 29.6% |
| GNRC | Generac | Industrials | Moderate uptrend | 19.1% | 66.7% | 44.3% | +387.9% | +473.4% | +127.1% | -85.5% | 18 | 44% | 51.4% |
| SRE | Sempra | Utilities | Sideways / choppy | 3.8% | 89.1% | 25.7% | -40.2% | +45.4% | +14.8% | -85.6% | 20 | 20% | 53.1% |
| IBM | IBM | Information Technology | Sideways / choppy | 4.0% | 52.2% | 28.6% | -38.4% | +48.5% | +48.8% | -86.9% | 24 | 17% | 56.1% |
| AWK | American Water Works | Utilities | Moderate uptrend | 5.8% | 77.8% | 24.0% | -13.2% | +74.9% | +11.2% | -88.2% | 21 | 27% | 46.7% |
| MDLZ | Mondelez International | Consumer Staples | Sideways / choppy | 3.2% | 80.3% | 20.3% | -52.4% | +37.2% | +8.9% | -89.6% | 33 | 12% | 53.5% |
| TRV | Travelers Companies (The) | Financials | Moderate uptrend | 12.2% | 92.9% | 23.6% | +126.6% | +216.9% | +126.6% | -90.4% | 11 | 50% | 28.9% |
| L | Loews Corporation | Financials | Moderate uptrend | 9.8% | 89.9% | 23.4% | +64.3% | +154.7% | +84.0% | -90.4% | 14 | 43% | 26.6% |
| ALGN | Align Technology | Health Care | Sideways / choppy | 4.6% | 52.6% | 50.0% | -34.2% | +56.6% | -34.5% | -90.8% | 12 | 17% | 57.1% |
| SO | Southern Company | Utilities | Sideways / choppy | 4.9% | 89.5% | 21.7% | -29.6% | +61.6% | +32.1% | -91.1% | 24 | 25% | 44.8% |
| ROP | Roper Technologies | Information Technology | Moderate uptrend | 7.0% | 88.5% | 21.9% | +5.3% | +96.5% | -0.9% | -91.2% | 19 | 40% | 41.9% |
| ATO | Atmos Energy | Utilities | Moderate uptrend | 7.8% | 94.5% | 20.0% | +19.2% | +111.1% | +47.1% | -91.9% | 16 | 25% | 44.0% |
| AFL | Aflac | Financials | Moderate uptrend | 12.2% | 92.7% | 26.1% | +124.4% | +216.5% | +100.6% | -92.0% | 17 | 67% | 24.6% |
| PSX | Phillips 66 | Energy | Moderate uptrend | 12.3% | 79.3% | 35.0% | +125.0% | +217.5% | +162.6% | -92.5% | 15 | 50% | 35.0% |
| JKHY | Jack Henry & Associates | Financials | Moderate uptrend | 5.6% | 85.1% | 24.0% | -20.4% | +72.8% | +1.1% | -93.1% | 25 | 31% | 56.6% |
| HON | Honeywell Technologies | Industrials | Moderate uptrend | 6.8% | 91.6% | 24.7% | +0.3% | +93.5% | +23.0% | -93.2% | 20 | 30% | 34.3% |
| LII | Lennox International | Industrials | Moderate uptrend | 9.1% | 87.2% | 30.9% | +43.4% | +138.0% | +35.0% | -94.6% | 14 | 43% | 53.9% |
| XYL | Xylem Inc. | Industrials | Moderate uptrend | 6.9% | 85.7% | 27.4% | +0.6% | +95.7% | +16.6% | -95.1% | 16 | 50% | 37.4% |
| BR | Broadridge Financial Solutions | Industrials | Moderate uptrend | 9.2% | 90.8% | 23.4% | +46.4% | +141.6% | +24.6% | -95.1% | 10 | 60% | 32.8% |
| SYK | Stryker Corporation | Health Care | Moderate uptrend | 8.9% | 93.1% | 26.0% | +38.7% | +134.0% | +24.0% | -95.3% | 14 | 57% | 20.5% |
| REGN | Regeneron Pharmaceuticals | Health Care | Moderate uptrend | 7.0% | 71.3% | 32.4% | +0.6% | +96.0% | +50.8% | -95.5% | 19 | 40% | 49.0% |
| MCD | McDonald's | Consumer Discretionary | Moderate uptrend | 7.4% | 95.0% | 19.3% | +9.2% | +105.0% | +10.4% | -95.8% | 24 | 33% | 35.0% |
| NEM | Newmont | Materials | Moderate uptrend | 12.0% | 70.4% | 36.7% | +112.6% | +209.1% | +161.8% | -96.5% | 19 | 50% | 33.4% |
| FITB | Fifth Third Bancorp | Financials | Moderate uptrend | 9.8% | 81.3% | 36.8% | +58.2% | +154.6% | +65.3% | -96.5% | 15 | 50% | 41.6% |
| CVX | Chevron Corporation | Energy | Moderate uptrend | 7.1% | 80.3% | 28.9% | -0.5% | +98.6% | +61.2% | -99.1% | 23 | 33% | 53.4% |
| LDOS | Leidos | Industrials | Moderate uptrend | 11.1% | 90.2% | 29.6% | +86.4% | +185.6% | +39.6% | -99.2% | 18 | 44% | 45.8% |
| CAH | Cardinal Health | Health Care | Choppy uptrend | 11.0% | 56.2% | 29.4% | +84.2% | +183.4% | +211.2% | -99.3% | 17 | 22% | 50.4% |
| ECL | Ecolab | Materials | Moderate uptrend | 8.7% | 84.7% | 25.1% | +29.8% | +129.6% | +53.2% | -99.8% | 19 | 60% | 40.1% |
| CHD | Church & Dwight | Consumer Staples | Moderate uptrend | 7.2% | 91.6% | 20.8% | -0.6% | +101.1% | +28.9% | -101.7% | 27 | 29% | 29.9% |
| HPQ | HP Inc. | Information Technology | Moderate uptrend | 7.3% | 74.4% | 34.4% | -1.2% | +101.5% | +30.8% | -102.8% | 15 | 50% | 44.9% |
| CHRW | C.H. Robinson | Industrials | Moderate uptrend | 7.6% | 78.8% | 29.3% | +5.1% | +108.8% | +59.2% | -103.6% | 20 | 50% | 37.5% |
| EQIX | Equinix | Real Estate | Moderate uptrend | 10.8% | 94.3% | 25.8% | +74.8% | +179.8% | +66.0% | -105.0% | 19 | 50% | 28.5% |
| MTB | M&T Bank | Financials | Moderate uptrend | 6.7% | 74.6% | 32.0% | -14.9% | +90.5% | +41.9% | -105.5% | 21 | 45% | 51.1% |
| ABT | Abbott Laboratories | Health Care | Moderate uptrend | 9.1% | 85.7% | 23.6% | +33.3% | +139.5% | +19.3% | -106.2% | 17 | 44% | 40.1% |
| AKAM | Akamai Technologies | Information Technology | Moderate uptrend | 8.0% | 69.4% | 34.8% | +8.3% | +115.0% | +36.1% | -106.7% | 20 | 50% | 53.2% |
| AVY | Avery Dennison | Materials | Moderate uptrend | 8.2% | 84.1% | 25.5% | +11.4% | +119.0% | +23.6% | -107.6% | 21 | 27% | 39.4% |
| ORLY | O'Reilly Automotive | Consumer Discretionary | Strong uptrend | 16.5% | 95.8% | 27.3% | +253.3% | +361.1% | +163.5% | -107.9% | 10 | 80% | 22.3% |
| EW | Edwards Lifesciences | Health Care | Moderate uptrend | 7.9% | 76.3% | 32.9% | +6.4% | +114.7% | +33.9% | -108.4% | 17 | 44% | 56.6% |
| TRMB | Trimble Inc. | Information Technology | Moderate uptrend | 7.3% | 75.7% | 33.9% | -5.9% | +102.6% | +17.6% | -108.5% | 18 | 22% | 46.8% |
| BRO | Brown & Brown | Financials | Moderate uptrend | 12.4% | 90.6% | 24.2% | +114.0% | +222.6% | +40.5% | -108.5% | 10 | 60% | 35.5% |
| KO | Coca-Cola Company (The) | Consumer Staples | Moderate uptrend | 7.6% | 93.9% | 19.4% | -4.3% | +107.5% | +59.9% | -111.8% | 21 | 36% | 40.0% |
| HII | Huntington Ingalls Industries | Industrials | Moderate uptrend | 5.6% | 79.2% | 31.0% | -42.0% | +72.1% | +20.6% | -114.1% | 18 | 33% | 60.2% |
| CI | Cigna | Health Care | Moderate uptrend | 7.6% | 84.9% | 29.2% | -5.6% | +108.7% | +23.5% | -114.3% | 20 | 30% | 47.1% |
| EG | Everest Group | Financials | Moderate uptrend | 6.9% | 87.4% | 26.7% | -20.2% | +95.0% | +35.3% | -115.2% | 21 | 27% | 41.7% |
| YUM | Yum! Brands | Consumer Discretionary | Moderate uptrend | 7.8% | 97.1% | 24.1% | -3.2% | +112.3% | +30.7% | -115.5% | 20 | 40% | 43.2% |
| ULTA | Ulta Beauty | Consumer Discretionary | Moderate uptrend | 8.6% | 82.2% | 39.3% | +13.0% | +129.1% | +66.0% | -116.1% | 15 | 38% | 49.6% |
| CNC | Centene Corporation | Health Care | Moderate uptrend | 6.3% | 75.0% | 39.7% | -31.9% | +84.6% | +11.3% | -116.6% | 21 | 27% | 72.2% |
| SW | Smurfit Westrock | Materials | Moderate uptrend | 5.9% | 67.3% | 38.6% | -40.3% | +76.9% | +25.5% | -117.3% | 19 | 40% | 62.5% |
| EXE | Expand Energy | Energy | Moderate uptrend | 13.5% | 93.9% | 32.9% | -13.3% | +104.3% | +7.3% | -117.6% | 8 | 25% | 31.4% |
| CTVA | Corteva | Materials | Moderate uptrend | 14.5% | 83.9% | 30.8% | +52.1% | +170.8% | +69.3% | -118.6% | 13 | 57% | 37.3% |
| ETR | Entergy | Utilities | Moderate uptrend | 9.9% | 85.7% | 24.3% | +35.8% | +156.9% | +87.1% | -121.1% | 18 | 11% | 57.1% |
| RTX | RTX Corporation | Industrials | Moderate uptrend | 11.5% | 84.3% | 29.1% | +73.1% | +196.2% | +110.6% | -123.2% | 15 | 63% | 39.3% |
| DVA | DaVita | Health Care | Moderate uptrend | 10.5% | 66.3% | 35.9% | +46.6% | +170.1% | +102.7% | -123.5% | 15 | 38% | 48.6% |
| GM | General Motors | Consumer Discretionary | Moderate uptrend | 10.0% | 66.3% | 37.3% | +35.5% | +160.1% | +102.0% | -124.5% | 19 | 40% | 55.1% |
| ROL | Rollins, Inc. | Industrials | Moderate uptrend | 8.7% | 96.2% | 25.2% | +5.5% | +130.8% | -1.0% | -125.3% | 18 | 44% | 42.9% |
| CB | Chubb Limited | Financials | Moderate uptrend | 10.3% | 93.1% | 23.0% | +38.3% | +165.3% | +87.6% | -127.1% | 11 | 50% | 27.7% |
| DHR | Danaher Corporation | Health Care | Moderate uptrend | 12.4% | 85.1% | 26.0% | +93.5% | +223.0% | +55.0% | -129.5% | 13 | 57% | 46.4% |
| CRL | Charles River Laboratories | Health Care | Moderate uptrend | 13.4% | 64.8% | 39.7% | +119.6% | +251.4% | +83.2% | -131.8% | 21 | 36% | 52.9% |
| C | Citigroup | Financials | Moderate uptrend | 11.0% | 67.7% | 33.7% | +52.0% | +184.3% | +113.2% | -132.3% | 13 | 43% | 32.0% |
| UAL | United Airlines Holdings | Industrials | Moderate uptrend | 8.1% | 60.0% | 52.4% | -16.3% | +117.2% | +97.6% | -133.6% | 21 | 36% | 53.9% |
| AIZ | Assurant | Financials | Moderate uptrend | 11.1% | 90.4% | 25.4% | +53.1% | +187.3% | +98.1% | -134.1% | 17 | 56% | 37.6% |
| PFG | Principal Financial Group | Financials | Moderate uptrend | 8.3% | 82.4% | 33.1% | -11.4% | +122.8% | +77.7% | -134.2% | 19 | 20% | 47.4% |
| APD | Air Products | Materials | Moderate uptrend | 7.3% | 88.1% | 24.8% | -32.5% | +102.6% | +25.8% | -135.1% | 23 | 42% | 55.9% |
| PM | Philip Morris International | Consumer Staples | Moderate uptrend | 7.0% | 66.3% | 26.3% | -39.3% | +95.9% | +90.5% | -135.2% | 27 | 29% | 68.8% |
| NOC | Northrop Grumman | Industrials | Moderate uptrend | 9.1% | 97.7% | 25.0% | +1.9% | +138.6% | +38.0% | -136.7% | 16 | 38% | 42.1% |
| WTW | Willis Towers Watson | Financials | Moderate uptrend | 8.3% | 93.5% | 25.2% | -16.3% | +121.4% | +43.3% | -137.8% | 21 | 27% | 45.1% |
| HD | Home Depot (The) | Consumer Discretionary | Moderate uptrend | 8.6% | 93.3% | 26.7% | -10.0% | +127.9% | +17.8% | -137.8% | 20 | 30% | 50.9% |
| SNA | Snap-on | Industrials | Moderate uptrend | 9.3% | 90.6% | 26.9% | +4.9% | +143.0% | +79.9% | -138.1% | 25 | 38% | 40.2% |
| WRB | W. R. Berkley Corporation | Financials | Moderate uptrend | 14.6% | 98.7% | 24.2% | +152.2% | +290.4% | +102.2% | -138.2% | 10 | 80% | 32.5% |
| VMC | Vulcan Materials Company | Materials | Moderate uptrend | 8.0% | 92.0% | 29.2% | -23.2% | +115.4% | +50.3% | -138.7% | 22 | 27% | 42.3% |
| IEX | IDEX Corporation | Industrials | Moderate uptrend | 9.4% | 86.0% | 23.2% | +6.7% | +145.9% | +37.9% | -139.2% | 13 | 43% | 41.1% |
| JNJ | Johnson & Johnson | Health Care | Moderate uptrend | 8.7% | 86.0% | 18.2% | -10.6% | +129.6% | +77.8% | -140.1% | 25 | 23% | 55.0% |
| CPAY | Corpay | Financials | Moderate uptrend | 8.6% | 84.7% | 31.6% | -11.0% | +129.2% | +68.5% | -140.2% | 23 | 42% | 51.2% |
| TMUS | T-Mobile US | Communication Services | Moderate uptrend | 13.5% | 96.6% | 24.5% | +113.6% | +254.1% | +60.5% | -140.4% | 16 | 38% | 30.0% |
| AON | Aon plc | Financials | Moderate uptrend | 9.5% | 96.6% | 24.9% | +3.3% | +147.1% | +28.6% | -143.8% | 18 | 44% | 43.7% |
| SYF | Synchrony Financial | Financials | Moderate uptrend | 10.1% | 71.9% | 41.9% | +16.1% | +160.5% | +96.5% | -144.4% | 21 | 45% | 51.8% |
| ADP | Automatic Data Processing | Industrials | Moderate uptrend | 11.6% | 93.5% | 24.5% | +54.4% | +198.9% | +51.3% | -144.5% | 19 | 40% | 47.0% |
| MAS | Masco | Industrials | Moderate uptrend | 7.2% | 86.0% | 30.2% | -45.6% | +100.7% | +38.3% | -146.2% | 22 | 27% | 64.5% |
| NTRS | Northern Trust | Financials | Moderate uptrend | 10.0% | 68.5% | 28.8% | +12.2% | +158.5% | +80.9% | -146.3% | 15 | 38% | 39.1% |
| BKNG | Booking Holdings | Consumer Discretionary | Moderate uptrend | 10.8% | 89.9% | 32.4% | +32.1% | +178.5% | +75.6% | -146.5% | 16 | 25% | 36.8% |
| COF | Capital One | Financials | Moderate uptrend | 10.8% | 77.8% | 39.2% | +32.0% | +178.7% | +82.7% | -146.7% | 19 | 40% | 43.7% |
| ALLE | Allegion | Industrials | Moderate uptrend | 8.4% | 88.5% | 27.9% | -23.8% | +124.2% | +45.2% | -148.0% | 19 | 40% | 49.1% |
| CME | CME Group | Financials | Moderate uptrend | 9.7% | 89.9% | 22.4% | +4.1% | +153.0% | +40.9% | -149.0% | 12 | 50% | 30.2% |
| ITW | Illinois Tool Works | Industrials | Moderate uptrend | 8.6% | 96.7% | 23.2% | -22.0% | +128.9% | +44.4% | -150.9% | 17 | 22% | 42.0% |
| STT | State Street Corporation | Financials | Moderate uptrend | 10.0% | 64.6% | 31.5% | +9.4% | +160.4% | +122.4% | -151.0% | 13 | 29% | 58.0% |
| LHX | L3Harris | Industrials | Moderate uptrend | 10.0% | 89.7% | 25.8% | +8.1% | +159.5% | +28.4% | -151.4% | 16 | 38% | 42.2% |
| CDW | CDW Corporation | Information Technology | Moderate uptrend | 11.5% | 81.6% | 31.9% | +42.2% | +196.2% | +16.3% | -154.0% | 11 | 50% | 30.9% |
| CFG | Citizens Financial Group | Financials | Moderate uptrend | 10.2% | 73.4% | 36.6% | +11.1% | +165.2% | +74.7% | -154.0% | 13 | 57% | 48.2% |
| EXPE | Expedia Group | Consumer Discretionary | Moderate uptrend | 8.5% | 70.0% | 44.9% | -27.9% | +126.3% | +102.4% | -154.2% | 23 | 42% | 56.9% |
| MET | MetLife | Financials | Moderate uptrend | 9.5% | 82.8% | 31.0% | -8.0% | +146.7% | +73.5% | -154.7% | 21 | 36% | 46.9% |
| CBOE | Cboe Global Markets | Financials | Moderate uptrend | 14.8% | 92.4% | 26.4% | +141.8% | +297.9% | +108.9% | -156.1% | 16 | 50% | 41.2% |
| NXPI | NXP Semiconductors | Information Technology | Moderate uptrend | 8.8% | 86.6% | 36.6% | -23.2% | +133.4% | +63.1% | -156.6% | 16 | 38% | 53.2% |
| EMR | Emerson Electric | Industrials | Moderate uptrend | 11.3% | 89.1% | 27.0% | +33.1% | +190.3% | +92.0% | -157.2% | 19 | 40% | 35.4% |
| PKG | Packaging Corporation of America | Materials | Moderate uptrend | 11.3% | 93.1% | 25.7% | +34.1% | +191.9% | +81.1% | -157.8% | 17 | 33% | 31.1% |
| DAL | Delta Air Lines | Industrials | Moderate uptrend | 8.0% | 67.3% | 44.2% | -42.0% | +115.8% | +87.2% | -157.8% | 27 | 21% | 70.9% |
| NVR | NVR, Inc. | Consumer Discretionary | Moderate uptrend | 14.4% | 92.7% | 30.7% | +125.9% | +284.0% | +58.6% | -158.1% | 16 | 38% | 45.1% |
| RF | Regions Financial Corporation | Financials | Moderate uptrend | 10.8% | 81.8% | 36.3% | +21.0% | +179.8% | +53.8% | -158.8% | 11 | 50% | 47.1% |
| VLO | Valero Energy | Energy | Strong uptrend | 22.0% | 83.4% | 40.2% | +468.0% | +630.5% | +314.8% | -162.6% | 13 | 71% | 36.4% |
| HUM | Humana | Health Care | Moderate uptrend | 8.4% | 75.9% | 37.1% | -38.5% | +125.0% | +25.6% | -163.5% | 25 | 38% | 72.4% |
| STE | Steris | Health Care | Moderate uptrend | 11.1% | 93.7% | 25.7% | +22.3% | +185.8% | +39.9% | -163.5% | 20 | 20% | 49.6% |
| CMG | Chipotle Mexican Grill | Consumer Discretionary | Moderate uptrend | 14.0% | 73.2% | 36.9% | +104.0% | +269.9% | +80.2% | -165.9% | 16 | 50% | 40.2% |
| LMT | Lockheed Martin | Industrials | Moderate uptrend | 8.0% | 95.0% | 24.9% | -49.5% | +116.7% | +35.7% | -166.2% | 24 | 17% | 59.5% |
| MCHP | Microchip Technology | Information Technology | Moderate uptrend | 9.7% | 83.9% | 39.8% | -14.3% | +153.3% | +41.0% | -167.6% | 14 | 43% | 41.9% |
| CASY | Casey's | Consumer Staples | Strong uptrend | 17.4% | 97.9% | 28.2% | +229.1% | +398.1% | +218.6% | -169.0% | 14 | 57% | 33.3% |
| CRM | Salesforce | Information Technology | Moderate uptrend | 12.6% | 82.6% | 35.1% | +58.8% | +228.1% | +42.2% | -169.3% | 17 | 33% | 35.4% |
| JBHT | J.B. Hunt | Industrials | Moderate uptrend | 10.8% | 83.7% | 28.2% | +7.5% | +177.9% | +63.7% | -170.4% | 19 | 30% | 55.8% |
| DGX | Quest Diagnostics | Health Care | Moderate uptrend | 10.8% | 91.8% | 24.3% | +8.7% | +179.2% | +90.9% | -170.5% | 15 | 25% | 42.0% |
| DRI | Darden Restaurants | Consumer Discretionary | Moderate uptrend | 12.5% | 93.3% | 36.9% | +54.9% | +225.8% | +65.2% | -170.8% | 19 | 70% | 33.0% |
| ICE | Intercontinental Exchange | Financials | Moderate uptrend | 11.1% | 93.7% | 21.9% | +15.5% | +186.4% | +56.2% | -170.9% | 13 | 43% | 32.0% |
| LH | Labcorp | Health Care | Moderate uptrend | 10.1% | 93.5% | 28.4% | -9.3% | +162.2% | +74.3% | -171.5% | 19 | 40% | 50.5% |
| WMT | Walmart | Consumer Staples | Strong uptrend | 16.2% | 94.8% | 21.8% | +176.4% | +349.2% | +147.7% | -172.7% | 16 | 50% | 36.4% |
| UNH | UnitedHealth Group | Health Care | Moderate uptrend | 10.4% | 85.7% | 32.6% | -3.7% | +169.0% | +21.1% | -172.7% | 15 | 13% | 39.7% |
| MRSH | Marsh McLennan | Financials | Moderate uptrend | 9.8% | 90.6% | 21.1% | -21.3% | +154.5% | +39.2% | -175.8% | 20 | 20% | 37.6% |
| TJX | TJX Companies | Consumer Discretionary | Moderate uptrend | 13.3% | 98.5% | 27.0% | +70.0% | +247.8% | +103.8% | -177.8% | 16 | 38% | 51.2% |
| COR | Cencora | Health Care | Moderate uptrend | 14.3% | 89.5% | 26.3% | +101.3% | +279.9% | +147.1% | -178.6% | 13 | 29% | 34.6% |
| AMGN | Amgen | Health Care | Moderate uptrend | 9.5% | 94.8% | 25.3% | -30.8% | +148.6% | +81.3% | -179.3% | 29 | 27% | 57.2% |
| TMO | Thermo Fisher Scientific | Health Care | Strong uptrend | 15.6% | 89.7% | 25.6% | +144.1% | +324.4% | +98.7% | -180.3% | 13 | 43% | 41.0% |
| RL | Ralph Lauren Corporation | Consumer Discretionary | Moderate uptrend | 13.5% | 64.6% | 37.6% | +71.3% | +253.1% | +193.3% | -181.8% | 18 | 33% | 56.5% |
| TECH | Bio-Techne | Health Care | Moderate uptrend | 10.3% | 69.4% | 34.2% | -17.7% | +165.2% | +34.8% | -182.9% | 21 | 36% | 70.3% |
| LOW | Lowe's | Consumer Discretionary | Moderate uptrend | 10.1% | 95.0% | 31.0% | -23.3% | +162.1% | +33.7% | -185.4% | 26 | 23% | 47.0% |
| BBY | Best Buy | Consumer Discretionary | Moderate uptrend | 9.0% | 65.8% | 37.4% | -49.1% | +137.1% | +23.2% | -186.1% | 23 | 17% | 63.5% |
| UNP | Union Pacific Corporation | Industrials | Moderate uptrend | 10.9% | 94.1% | 24.8% | -5.1% | +181.2% | +53.4% | -186.3% | 19 | 50% | 45.8% |
| ACGL | Arch Capital Group | Financials | Moderate uptrend | 13.6% | 94.3% | 28.7% | +67.3% | +258.3% | +112.9% | -191.0% | 11 | 33% | 49.6% |
| PLD | Prologis | Real Estate | Moderate uptrend | 9.5% | 86.6% | 27.8% | -43.2% | +148.5% | +45.0% | -191.7% | 22 | 18% | 63.3% |
| FERG | Ferguson Enterprises | Industrials | Moderate uptrend | 13.9% | 92.4% | 30.0% | +73.5% | +265.9% | +106.5% | -192.4% | 16 | 63% | 44.7% |
| SPGI | S&P Global | Financials | Moderate uptrend | 12.9% | 92.9% | 24.8% | +44.2% | +236.8% | +53.8% | -192.6% | 20 | 50% | 46.1% |
| PCAR | Paccar | Industrials | Moderate uptrend | 11.0% | 94.8% | 25.7% | -9.5% | +184.1% | +83.7% | -193.5% | 26 | 23% | 48.6% |
| ADSK | Autodesk | Information Technology | Moderate uptrend | 11.2% | 79.0% | 35.3% | -7.3% | +189.5% | +18.3% | -196.8% | 18 | 33% | 40.2% |
| GL | Globe Life | Financials | Moderate uptrend | 10.1% | 91.4% | 32.2% | -36.2% | +161.4% | +71.9% | -197.7% | 17 | 33% | 65.7% |
| BRK-B | Berkshire Hathaway | Financials | Moderate uptrend | 13.3% | 97.3% | 19.2% | +51.0% | +249.9% | +92.5% | -198.9% | 15 | 25% | 30.9% |
| META | Meta Platforms | Communication Services | Strong uptrend | 19.3% | 87.2% | 37.4% | +286.8% | +486.0% | +220.6% | -199.2% | 13 | 57% | 36.4% |
| ORCL | Oracle Corporation | Information Technology | Moderate uptrend | 13.3% | 94.5% | 33.7% | +49.3% | +249.0% | +91.1% | -199.7% | 18 | 56% | 57.2% |
| WM | Waste Management | Industrials | Moderate uptrend | 12.5% | 99.8% | 19.1% | +24.7% | +224.4% | +65.1% | -199.7% | 20 | 30% | 33.4% |
| WAT | Waters Corporation | Health Care | Moderate uptrend | 10.6% | 87.4% | 30.0% | -27.1% | +173.5% | +72.3% | -200.6% | 29 | 20% | 60.2% |
| AJG | Arthur J. Gallagher & Co. | Financials | Strong uptrend | 16.3% | 94.8% | 23.9% | +152.9% | +354.3% | +101.1% | -201.4% | 5 | 67% | 23.7% |
| RCL | Royal Caribbean Group | Consumer Discretionary | Moderate uptrend | 12.5% | 70.0% | 56.4% | +17.6% | +223.8% | +147.6% | -206.2% | 24 | 33% | 75.7% |
| EXPD | Expeditors International | Industrials | Moderate uptrend | 13.8% | 96.7% | 24.7% | +55.2% | +263.9% | +110.1% | -208.7% | 15 | 25% | 29.9% |
| J | Jacobs Solutions | Industrials | Moderate uptrend | 12.5% | 97.9% | 28.2% | +14.5% | +223.4% | +71.9% | -208.9% | 15 | 50% | 37.6% |
| TEL | TE Connectivity | Information Technology | Moderate uptrend | 13.0% | 92.5% | 28.7% | +28.4% | +239.5% | +95.2% | -211.2% | 17 | 44% | 33.1% |
| GDDY | GoDaddy | Information Technology | Moderate uptrend | 10.9% | 86.2% | 32.6% | -32.1% | +181.3% | +33.0% | -213.4% | 25 | 23% | 66.3% |
| PTC | PTC Inc. | Information Technology | Moderate uptrend | 12.0% | 88.1% | 32.7% | -1.8% | +211.7% | +40.0% | -213.6% | 16 | 25% | 42.1% |
| VRSN | Verisign | Information Technology | Moderate uptrend | 13.9% | 86.2% | 24.3% | +53.1% | +267.1% | +68.4% | -214.0% | 21 | 27% | 55.9% |
| CMI | Cummins | Industrials | Strong uptrend | 15.2% | 92.9% | 26.6% | +94.8% | +309.7% | +148.8% | -214.9% | 14 | 57% | 29.4% |
| ELV | Elevance Health | Health Care | Moderate uptrend | 12.2% | 81.6% | 31.2% | +0.6% | +216.1% | +29.9% | -215.5% | 19 | 30% | 64.1% |
| BLK | BlackRock | Financials | Moderate uptrend | 11.6% | 90.1% | 27.6% | -16.6% | +199.7% | +76.6% | -216.3% | 15 | 25% | 37.4% |
| V | Visa Inc. | Financials | Strong uptrend | 16.1% | 99.0% | 22.2% | +127.9% | +344.2% | +102.9% | -216.3% | 13 | 86% | 35.0% |
| MNST | Monster Beverage | Consumer Staples | Moderate uptrend | 13.4% | 97.5% | 25.9% | +35.0% | +252.4% | +119.7% | -217.4% | 23 | 33% | 49.0% |
| RSG | Republic Services | Industrials | Strong uptrend | 15.4% | 99.8% | 18.9% | +103.0% | +320.4% | +102.6% | -217.4% | 9 | 40% | 17.4% |
| SCHW | Charles Schwab Corporation | Financials | Moderate uptrend | 12.1% | 83.2% | 33.6% | -3.9% | +213.7% | +77.0% | -217.5% | 11 | 33% | 56.5% |
| IRM | Iron Mountain | Real Estate | Moderate uptrend | 11.5% | 76.9% | 30.8% | -28.5% | +196.8% | +145.3% | -225.2% | 25 | 23% | 56.7% |
| MCO | Moody's Corporation | Financials | Strong uptrend | 15.8% | 98.1% | 27.2% | +107.5% | +332.9% | +94.4% | -225.4% | 17 | 56% | 40.5% |
| DOV | Dover Corporation | Industrials | Moderate uptrend | 12.4% | 96.6% | 27.2% | -3.8% | +222.6% | +68.0% | -226.3% | 16 | 38% | 46.2% |
| ALL | Allstate | Financials | Moderate uptrend | 12.7% | 92.2% | 25.3% | +1.3% | +229.0% | +92.8% | -227.7% | 15 | 38% | 50.4% |
| BX | Blackstone Inc. | Financials | Strong uptrend | 16.6% | 89.7% | 36.1% | +136.1% | +363.8% | +97.5% | -227.8% | 18 | 44% | 49.6% |
| SHW | Sherwin-Williams | Materials | Moderate uptrend | 13.6% | 95.4% | 26.4% | +26.7% | +256.9% | +66.0% | -230.2% | 24 | 42% | 44.7% |
| IR | Ingersoll Rand | Industrials | Moderate uptrend | 14.6% | 92.9% | 33.8% | +30.2% | +260.6% | +73.6% | -230.4% | 14 | 43% | 43.0% |
| DXCM | Dexcom | Health Care | Moderate uptrend | 14.7% | 70.9% | 50.6% | +63.8% | +295.3% | +94.4% | -231.5% | 21 | 36% | 68.8% |
| LIN | Linde plc | Materials | Moderate uptrend | 14.6% | 99.6% | 22.0% | +54.7% | +288.9% | +97.2% | -234.2% | 14 | 43% | 27.7% |
| TDG | TransDigm Group | Industrials | Moderate uptrend | 14.5% | 96.7% | 34.1% | +50.1% | +286.1% | +110.5% | -236.0% | 20 | 30% | 62.2% |
| IQV | IQVIA | Health Care | Moderate uptrend | 12.8% | 83.6% | 33.2% | -6.0% | +233.5% | +76.7% | -239.5% | 21 | 27% | 62.2% |
| TXN | Texas Instruments | Information Technology | Moderate uptrend | 14.8% | 94.5% | 27.7% | +52.2% | +296.2% | +104.0% | -244.0% | 19 | 30% | 39.0% |
| NSC | Norfolk Southern | Industrials | Moderate uptrend | 12.4% | 88.5% | 25.5% | -22.4% | +222.5% | +59.4% | -244.8% | 19 | 20% | 48.3% |
| NDAQ | Nasdaq, Inc. | Financials | Strong uptrend | 15.3% | 96.7% | 24.1% | +70.6% | +315.5% | +120.1% | -245.0% | 19 | 40% | 30.9% |
| QCOM | Qualcomm | Information Technology | Moderate uptrend | 11.4% | 74.8% | 38.6% | -51.6% | +194.8% | +106.9% | -246.5% | 21 | 27% | 58.4% |
| FSLR | First Solar | Information Technology | Strong uptrend | 16.2% | 71.1% | 50.6% | +103.0% | +350.0% | +129.6% | -247.0% | 18 | 56% | 51.6% |
| NDSN | Nordson Corporation | Industrials | Moderate uptrend | 12.6% | 92.9% | 27.2% | -25.0% | +227.0% | +82.3% | -252.0% | 21 | 36% | 61.1% |
| WAB | Wabtec | Industrials | Moderate uptrend | 13.4% | 79.3% | 32.9% | +0.6% | +252.7% | +195.4% | -252.1% | 27 | 29% | 57.9% |
| MCK | McKesson Corporation | Health Care | Moderate uptrend | 17.9% | 68.6% | 29.3% | +165.5% | +419.7% | +288.8% | -254.2% | 15 | 38% | 33.9% |
| A | Agilent Technologies | Health Care | Moderate uptrend | 13.9% | 87.4% | 26.9% | +11.1% | +266.9% | +83.1% | -255.9% | 23 | 25% | 48.7% |
| CPRT | Copart | Industrials | Strong uptrend | 15.2% | 89.9% | 28.8% | +56.2% | +312.1% | +37.5% | -255.9% | 12 | 50% | 49.5% |
| JPM | JPMorgan Chase | Financials | Strong uptrend | 17.8% | 90.1% | 26.9% | +157.9% | +415.2% | +155.3% | -257.3% | 9 | 60% | 25.3% |
| HUBB | Hubbell Incorporated | Industrials | Strong uptrend | 15.8% | 93.7% | 28.2% | +75.6% | +333.1% | +156.8% | -257.5% | 16 | 50% | 32.7% |
| MTD | Mettler Toledo | Health Care | Moderate uptrend | 13.7% | 88.5% | 29.1% | +0.6% | +260.1% | +69.3% | -259.5% | 17 | 33% | 40.0% |
| PGR | Progressive Corporation | Financials | Strong uptrend | 20.6% | 99.2% | 23.7% | +291.2% | +552.4% | +130.6% | -261.1% | 13 | 71% | 29.6% |
| ABBV | AbbVie | Health Care | Strong uptrend | 15.4% | 95.4% | 26.5% | +56.6% | +318.1% | +134.9% | -261.4% | 23 | 50% | 43.3% |
| NUE | Nucor | Materials | Strong uptrend | 17.5% | 79.2% | 36.7% | +134.6% | +400.0% | +200.2% | -265.4% | 19 | 40% | 60.0% |
| IDXX | Idexx Laboratories | Health Care | Strong uptrend | 16.5% | 87.8% | 33.0% | +91.1% | +360.6% | +70.0% | -269.5% | 14 | 57% | 38.2% |
| ROK | Rockwell Automation | Industrials | Moderate uptrend | 13.5% | 91.0% | 29.6% | -15.5% | +254.9% | +92.6% | -270.4% | 15 | 38% | 49.1% |
| CF | CF Industries | Materials | Strong uptrend | 16.8% | 76.9% | 39.3% | +92.1% | +370.9% | +120.8% | -278.8% | 21 | 27% | 54.1% |
| GWW | W. W. Grainger | Industrials | Strong uptrend | 18.7% | 91.6% | 28.6% | +173.5% | +452.9% | +204.1% | -279.4% | 17 | 44% | 28.1% |
| BAC | Bank of America | Financials | Moderate uptrend | 13.7% | 82.0% | 31.1% | -23.4% | +262.3% | +75.6% | -285.7% | 23 | 33% | 41.7% |
| WST | West Pharmaceutical Services | Health Care | Strong uptrend | 17.4% | 81.6% | 33.8% | +106.4% | +397.2% | +108.3% | -290.9% | 13 | 43% | 60.9% |
| LYV | Live Nation Entertainment | Communication Services | Strong uptrend | 20.1% | 90.6% | 38.7% | +225.4% | +521.8% | +158.7% | -296.4% | 7 | 100% | 40.5% |
| MAR | Marriott International | Consumer Discretionary | Strong uptrend | 18.0% | 93.1% | 33.0% | +124.9% | +422.8% | +139.3% | -298.0% | 17 | 44% | 33.3% |
| ISRG | Intuitive Surgical | Health Care | Strong uptrend | 17.5% | 91.4% | 32.3% | +104.0% | +403.1% | +95.6% | -299.1% | 20 | 40% | 45.4% |
| AME | Ametek | Industrials | Strong uptrend | 18.0% | 98.5% | 23.2% | +117.1% | +424.8% | +138.5% | -307.6% | 13 | 57% | 26.7% |
| NTAP | NetApp | Information Technology | Strong uptrend | 18.8% | 81.8% | 34.7% | +153.7% | +461.5% | +199.4% | -307.8% | 13 | 43% | 30.2% |
| DHI | D. R. Horton | Consumer Discretionary | Strong uptrend | 16.7% | 96.2% | 34.5% | +57.8% | +368.6% | +116.7% | -310.8% | 20 | 40% | 52.4% |
| RJF | Raymond James Financial | Financials | Strong uptrend | 15.2% | 93.1% | 30.0% | -1.2% | +312.0% | +108.1% | -313.2% | 17 | 33% | 38.0% |
| GRMN | Garmin | Consumer Discretionary | Strong uptrend | 19.9% | 89.1% | 28.0% | +191.1% | +511.4% | +206.0% | -320.3% | 7 | 75% | 33.2% |
| MPC | Marathon Petroleum | Energy | Strong uptrend | 25.5% | 84.9% | 41.0% | +543.7% | +869.5% | +432.3% | -325.8% | 9 | 60% | 31.0% |
| AMP | Ameriprise Financial | Financials | Strong uptrend | 17.3% | 93.5% | 32.7% | +67.4% | +394.1% | +133.4% | -326.7% | 17 | 33% | 47.3% |
| COST | Costco | Consumer Staples | Strong uptrend | 19.7% | 100.0% | 22.3% | +175.0% | +505.1% | +168.1% | -330.0% | 16 | 50% | 37.4% |
| AXP | American Express | Financials | Strong uptrend | 17.0% | 93.7% | 32.0% | +51.9% | +382.3% | +125.5% | -330.4% | 18 | 44% | 38.4% |
| AMZN | Amazon | Consumer Discretionary | Strong uptrend | 19.6% | 90.4% | 30.6% | +158.9% | +496.4% | +140.6% | -337.5% | 9 | 40% | 34.0% |
| HPE | Hewlett Packard Enterprise | Information Technology | Strong uptrend | 16.9% | 82.6% | 36.7% | +37.8% | +376.0% | +301.5% | -338.2% | 25 | 31% | 63.9% |
| TTWO | Take-Two Interactive | Communication Services | Strong uptrend | 16.2% | 88.9% | 30.6% | +3.1% | +346.9% | +61.7% | -343.8% | 20 | 40% | 42.1% |
| CARR | Carrier Global | Industrials | Strong uptrend | 25.6% | 94.2% | 34.9% | -1.9% | +342.1% | +24.8% | -344.0% | 10 | 20% | 42.0% |
| CBRE | CBRE Group | Real Estate | Strong uptrend | 17.0% | 92.9% | 32.4% | +28.8% | +380.9% | +112.8% | -352.1% | 16 | 50% | 50.0% |
| VRTX | Vertex Pharmaceuticals | Health Care | Strong uptrend | 19.7% | 92.4% | 30.8% | +148.8% | +503.4% | +137.6% | -354.6% | 15 | 50% | 35.4% |
| FAST | Fastenal | Industrials | Strong uptrend | 17.1% | 96.2% | 25.6% | +18.3% | +382.8% | +140.6% | -364.5% | 21 | 45% | 43.7% |
| CSX | CSX Corporation | Industrials | Strong uptrend | 16.5% | 95.6% | 25.5% | -7.7% | +360.1% | +81.1% | -367.8% | 19 | 30% | 42.3% |
| GLW | Corning Inc. | Information Technology | Strong uptrend | 20.8% | 80.1% | 34.7% | +193.9% | +562.7% | +341.9% | -368.9% | 19 | 30% | 37.5% |
| GS | Goldman Sachs | Financials | Strong uptrend | 19.2% | 86.2% | 30.3% | +110.4% | +480.1% | +209.8% | -369.6% | 13 | 43% | 42.7% |
| ZBRA | Zebra Technologies | Information Technology | Moderate uptrend | 18.2% | 66.7% | 38.9% | +50.9% | +431.6% | +79.1% | -380.7% | 15 | 38% | 54.9% |
| KKR | KKR & Co. | Financials | Strong uptrend | 21.1% | 90.4% | 36.9% | +191.1% | +577.9% | +158.2% | -386.9% | 16 | 38% | 48.6% |
| MSCI | MSCI | Financials | Strong uptrend | 20.7% | 99.4% | 28.6% | +162.6% | +556.9% | +111.6% | -394.2% | 26 | 23% | 61.9% |
| HCA | HCA Healthcare | Health Care | Strong uptrend | 19.1% | 96.0% | 33.2% | +76.5% | +476.0% | +166.5% | -399.5% | 18 | 56% | 53.2% |
| HLT | Hilton Worldwide | Consumer Discretionary | Strong uptrend | 20.9% | 95.6% | 28.5% | +156.3% | +567.3% | +183.6% | -411.0% | 10 | 60% | 34.8% |
| MA | Mastercard | Financials | Strong uptrend | 18.8% | 99.0% | 25.0% | +33.0% | +457.8% | +110.8% | -424.7% | 11 | 33% | 42.6% |
| ADI | Analog Devices | Information Technology | Strong uptrend | 19.8% | 98.7% | 29.4% | +80.5% | +510.7% | +194.9% | -430.2% | 13 | 57% | 32.4% |
| VEEV | Veeva Systems | Health Care | Strong uptrend | 21.1% | 77.6% | 38.1% | +146.0% | +579.9% | +119.0% | -434.0% | 17 | 44% | 56.4% |
| ETN | Eaton Corporation | Industrials | Strong uptrend | 21.0% | 97.7% | 28.1% | +132.7% | +569.6% | +252.6% | -436.9% | 15 | 38% | 39.6% |
| EME | Emcor | Industrials | Strong uptrend | 29.0% | 94.3% | 31.5% | +738.3% | +1178.4% | +563.7% | -440.2% | 14 | 71% | 29.4% |
| IBKR | Interactive Brokers | Financials | Strong uptrend | 26.1% | 90.4% | 33.1% | +471.6% | +912.1% | +419.3% | -440.5% | 13 | 57% | 40.9% |
| GOOGL | Alphabet Inc. (Class A) | Communication Services | Strong uptrend | 24.0% | 96.6% | 28.3% | +313.4% | +755.5% | +301.8% | -442.0% | 11 | 50% | 29.7% |
| PHM | PulteGroup | Consumer Discretionary | Strong uptrend | 19.6% | 94.8% | 39.1% | +52.5% | +498.1% | +174.4% | -445.6% | 18 | 44% | 60.5% |
| MSI | Motorola Solutions | Information Technology | Strong uptrend | 19.6% | 100.0% | 24.7% | +45.6% | +499.0% | +158.1% | -453.4% | 13 | 43% | 41.7% |
| GOOG | Alphabet Inc. (Class C) | Communication Services | Strong uptrend | 24.3% | 96.6% | 28.3% | +317.1% | +777.6% | +300.5% | -460.5% | 11 | 50% | 29.5% |
| MS | Morgan Stanley | Financials | Strong uptrend | 19.9% | 92.7% | 30.7% | +51.3% | +512.3% | +192.7% | -461.0% | 17 | 33% | 39.2% |
| FICO | Fair Isaac | Information Technology | Strong uptrend | 21.4% | 93.5% | 39.2% | +130.8% | +592.7% | +146.8% | -462.0% | 14 | 43% | 63.0% |
| DECK | Deckers Brands | Consumer Discretionary | Strong uptrend | 23.0% | 82.0% | 41.4% | +222.5% | +692.6% | +155.7% | -470.2% | 16 | 38% | 60.5% |
| ODFL | Old Dominion | Industrials | Strong uptrend | 22.5% | 92.0% | 32.1% | +183.3% | +657.8% | +126.5% | -474.5% | 10 | 40% | 32.4% |
| FCX | Freeport-McMoRan | Materials | Moderate uptrend | 20.9% | 61.6% | 48.3% | +88.9% | +565.8% | +242.0% | -477.0% | 23 | 33% | 56.2% |
| TDY | Teledyne Technologies | Information Technology | Strong uptrend | 19.0% | 98.3% | 27.0% | -8.2% | +469.0% | +108.9% | -477.2% | 19 | 40% | 60.5% |
| MSFT | Microsoft | Information Technology | Strong uptrend | 24.5% | 97.9% | 24.6% | +316.7% | +796.1% | +206.8% | -479.4% | 9 | 80% | 25.9% |
| ON | ON Semiconductor | Information Technology | Strong uptrend | 20.2% | 86.0% | 46.8% | +43.2% | +526.6% | +154.4% | -483.4% | 14 | 43% | 49.0% |
| VST | Vistra Corp. | Utilities | Strong uptrend | 24.2% | 79.7% | 40.4% | +269.6% | +770.8% | +411.6% | -501.2% | 18 | 44% | 48.7% |
| CTAS | Cintas | Industrials | Strong uptrend | 21.7% | 99.2% | 26.7% | +81.1% | +610.2% | +177.3% | -529.1% | 11 | 33% | 44.7% |
| TT | Trane Technologies | Industrials | Strong uptrend | 24.1% | 98.3% | 28.5% | +205.0% | +762.2% | +260.2% | -557.2% | 13 | 57% | 33.4% |
| SNPS | Synopsys | Information Technology | Strong uptrend | 21.8% | 93.7% | 34.2% | +56.1% | +617.4% | +148.3% | -561.3% | 14 | 43% | 48.3% |
| ARES | Ares Management | Financials | Strong uptrend | 21.5% | 93.9% | 37.5% | +36.9% | +600.8% | +195.3% | -563.9% | 22 | 36% | 52.7% |
| DDOG | Datadog | Information Technology | Strong uptrend | 33.0% | 81.3% | 55.7% | +74.0% | +641.7% | +189.4% | -567.7% | 15 | 50% | 57.2% |
| PH | Parker Hannifin | Industrials | Strong uptrend | 22.8% | 96.9% | 31.3% | +97.5% | +679.4% | +278.3% | -581.9% | 15 | 38% | 50.2% |
| NRG | NRG Energy | Utilities | Strong uptrend | 24.5% | 82.8% | 39.2% | +209.7% | +795.4% | +171.2% | -585.6% | 20 | 20% | 69.8% |
| APO | Apollo Global Management | Financials | Strong uptrend | 21.1% | 94.3% | 38.3% | -11.4% | +577.6% | +151.0% | -589.0% | 18 | 22% | 64.7% |
| NOW | ServiceNow | Information Technology | Strong uptrend | 24.0% | 88.9% | 38.4% | +164.9% | +756.7% | +141.3% | -591.9% | 13 | 43% | 41.8% |
| CRWD | CrowdStrike | Information Technology | Strong uptrend | 45.9% | 82.5% | 55.4% | +878.9% | +1471.9% | +522.8% | -593.0% | 7 | 100% | 44.1% |
| XYZ | Block, Inc. | Financials | Choppy uptrend | 20.7% | 55.3% | 57.3% | -63.5% | +555.4% | +42.6% | -618.9% | 19 | 20% | 76.6% |
| DE | Deere & Company | Industrials | Strong uptrend | 23.3% | 98.1% | 31.2% | +46.9% | +709.0% | +204.4% | -662.1% | 21 | 36% | 45.9% |
| WDC | Western Digital | Information Technology | Choppy uptrend | 26.3% | 52.8% | 51.4% | +258.3% | +933.6% | +899.9% | -675.4% | 17 | 33% | 75.4% |
| STLD | Steel Dynamics | Materials | Strong uptrend | 25.1% | 85.3% | 38.7% | +159.3% | +835.0% | +336.3% | -675.7% | 23 | 42% | 57.0% |
| APH | Amphenol | Information Technology | Strong uptrend | 26.4% | 98.9% | 27.7% | +222.1% | +936.2% | +419.2% | -714.2% | 15 | 38% | 33.2% |
| CAT | Caterpillar Inc. | Industrials | Strong uptrend | 24.9% | 96.0% | 30.7% | +86.8% | +825.5% | +346.1% | -738.7% | 19 | 30% | 43.2% |
| AXON | Axon Enterprise | Industrials | Strong uptrend | 31.1% | 95.2% | 51.8% | +644.0% | +1403.4% | +459.3% | -759.4% | 14 | 57% | 52.7% |
| AMAT | Applied Materials | Information Technology | Strong uptrend | 32.0% | 93.9% | 41.5% | +739.7% | +1508.6% | +539.8% | -768.9% | 9 | 80% | 43.2% |
| WSM | Williams-Sonoma, Inc. | Consumer Discretionary | Strong uptrend | 24.7% | 76.1% | 43.5% | +34.3% | +808.0% | +373.6% | -773.7% | 23 | 33% | 50.5% |
| FLEX | Flex Ltd. | Information Technology | Strong uptrend | 27.3% | 79.3% | 45.5% | +197.2% | +1017.3% | +726.5% | -820.1% | 13 | 43% | 65.4% |
| PLTR | Palantir Technologies | Information Technology | Strong uptrend | 65.7% | 77.4% | 68.5% | +1131.4% | +1961.6% | +876.0% | -830.2% | 5 | 67% | 39.1% |
| AAPL | Apple Inc. | Information Technology | Strong uptrend | 28.3% | 100.0% | 27.5% | +273.1% | +1106.8% | +315.5% | -833.7% | 9 | 60% | 38.4% |
| P | Everpure | Information Technology | Strong uptrend | 25.0% | 78.6% | 52.3% | -43.6% | +829.9% | +429.2% | -873.5% | 33 | 29% | 82.5% |
| LLY | Lilly (Eli) | Health Care | Strong uptrend | 30.9% | 99.4% | 30.4% | +464.0% | +1374.5% | +557.6% | -910.5% | 15 | 75% | 37.5% |
| JBL | Jabil | Information Technology | Strong uptrend | 30.7% | 95.6% | 38.1% | +402.8% | +1351.6% | +567.9% | -948.8% | 13 | 43% | 46.4% |
| KEYS | Keysight Technologies | Information Technology | Strong uptrend | 27.6% | 94.1% | 31.3% | +85.6% | +1042.8% | +292.7% | -957.2% | 13 | 29% | 54.2% |
| VRT | Vertiv | Industrials | Strong uptrend | 48.6% | 77.5% | 53.6% | +1390.1% | +2435.3% | +1175.8% | -1045.2% | 10 | 60% | 43.4% |
| STX | Seagate Technology | Information Technology | Strong uptrend | 37.3% | 75.9% | 42.3% | +1211.7% | +2278.3% | +1309.1% | -1066.6% | 17 | 56% | 41.2% |
| COHR | Coherent Corp. | Information Technology | Strong uptrend | 28.4% | 78.8% | 55.2% | +25.7% | +1115.9% | +504.0% | -1090.2% | 27 | 21% | 76.1% |
| BE | Bloom Energy | Industrials | Choppy uptrend | 36.6% | 48.8% | 94.3% | +83.4% | +1177.4% | +1725.9% | -1094.1% | 19 | 20% | 95.5% |
| CDNS | Cadence Design Systems | Information Technology | Strong uptrend | 29.0% | 100.0% | 32.1% | +59.1% | +1177.4% | +287.2% | -1118.3% | 18 | 33% | 51.6% |
| TPL | Texas Pacific Land Corporation | Energy | Strong uptrend | 29.1% | 95.0% | 46.0% | +43.8% | +1182.6% | +267.4% | -1138.8% | 16 | 50% | 58.5% |
| PANW | Palo Alto Networks | Information Technology | Strong uptrend | 30.3% | 95.6% | 39.3% | +168.3% | +1311.2% | +622.3% | -1142.9% | 21 | 36% | 50.1% |
| URI | United Rentals | Industrials | Strong uptrend | 29.6% | 93.5% | 42.1% | +33.0% | +1234.0% | +368.8% | -1201.0% | 19 | 30% | 58.1% |
| CIEN | Ciena | Information Technology | Strong uptrend | 32.3% | 85.7% | 42.4% | +292.0% | +1537.2% | +728.2% | -1245.2% | 24 | 33% | 58.6% |
| SMCI | Supermicro | Information Technology | Strong uptrend | 33.9% | 71.1% | 73.3% | +478.8% | +1751.1% | +1017.7% | -1272.3% | 21 | 36% | 71.3% |
| MRVL | Marvell Technology | Information Technology | Strong uptrend | 34.8% | 89.3% | 47.5% | +485.2% | +1873.9% | +681.9% | -1388.7% | 11 | 67% | 51.4% |
| HWM | Howmet Aerospace | Industrials | Strong uptrend | 33.2% | 87.3% | 40.8% | +225.3% | +1614.7% | +707.4% | -1389.3% | 20 | 20% | 62.7% |
| MPWR | Monolithic Power Systems | Information Technology | Strong uptrend | 32.8% | 99.2% | 41.9% | +180.2% | +1598.7% | +498.7% | -1418.5% | 13 | 57% | 63.2% |
| TER | Teradyne | Information Technology | Strong uptrend | 33.9% | 89.9% | 44.8% | +221.1% | +1746.1% | +500.8% | -1525.0% | 19 | 30% | 55.4% |
| AVGO | Broadcom | Information Technology | Strong uptrend | 35.2% | 99.2% | 37.8% | +415.4% | +1945.0% | +725.9% | -1529.7% | 12 | 67% | 40.2% |
| FTNT | Fortinet | Information Technology | Strong uptrend | 37.1% | 99.8% | 39.9% | +643.0% | +2248.5% | +680.2% | -1605.5% | 15 | 63% | 33.4% |
| LITE | Lumentum | Information Technology | Strong uptrend | 36.6% | 76.1% | 53.6% | +545.4% | +2154.4% | +1310.0% | -1609.0% | 17 | 33% | 65.1% |
| PWR | Quanta Services | Industrials | Strong uptrend | 37.0% | 96.9% | 32.2% | +534.0% | +2219.1% | +864.6% | -1685.2% | 13 | 57% | 34.2% |
| LRCX | Lam Research | Information Technology | Strong uptrend | 42.0% | 97.1% | 44.9% | +1204.0% | +3228.2% | +904.9% | -2024.2% | 9 | 80% | 44.6% |
| KLAC | KLA Corporation | Information Technology | Strong uptrend | 39.0% | 99.2% | 40.0% | +407.0% | +2595.7% | +814.6% | -2188.7% | 13 | 57% | 45.4% |
| TSLA | Tesla, Inc. | Consumer Discretionary | Strong uptrend | 39.2% | 86.4% | 57.8% | +276.8% | +2635.7% | +703.2% | -2358.9% | 24 | 33% | 74.2% |
| DELL | Dell Technologies | Information Technology | Strong uptrend | 45.3% | 94.8% | 44.1% | +1197.6% | +4096.0% | +1442.4% | -2898.5% | 15 | 50% | 42.2% |
| ANET | Arista Networks | Information Technology | Strong uptrend | 44.2% | 97.1% | 43.9% | +319.7% | +3784.3% | +926.7% | -3464.7% | 13 | 43% | 49.0% |
| FIX | Comfort Systems USA | Industrials | Strong uptrend | 49.7% | 95.8% | 39.8% | +896.9% | +5559.9% | +2185.5% | -4663.0% | 17 | 44% | 62.0% |
| MU | Micron Technology | Information Technology | Strong uptrend | 50.8% | 89.3% | 49.4% | +1175.7% | +5987.1% | +1829.0% | -4811.4% | 13 | 43% | 39.2% |
| AMD | Advanced Micro Devices | Information Technology | Strong uptrend | 57.1% | 93.7% | 53.8% | +3483.6% | +9026.3% | +1736.6% | -5542.8% | 11 | 83% | 49.1% |
| NVDA | Nvidia | Information Technology | Strong uptrend | 62.9% | 96.7% | 45.1% | +4189.8% | +13038.9% | +2494.2% | -8849.2% | 5 | 100% | 35.6% |

## 13. Skipped symbols

| Symbol | Reason |
| --- | --- |
| RDDT | insufficient history |
| FDXF | insufficient history |
| HONA | insufficient history |
| KVUE | insufficient history |
| Q | insufficient history |
| GEHC | insufficient history |
| SNDK | insufficient history |
| GEV | insufficient history |
| CEG | insufficient history |
| VLTO | insufficient history |
| SOLV | insufficient history |
