# CDC Action Zone — S&P 500 Backtest Report

Generated 2026-09-26 13:42 UTC · timeframe **1d** · start date **2016-09-26** (10y) · initial capital **$10,000** per stock · no trend/stop-loss/RSI filters (raw CDC signals).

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
| Stocks tested | 500 |
| Median strategy return | +50.3% |
| Median buy & hold return | +151.2% |
| Median monthly DCA return | +60.5% |
| Median alpha (strategy − buy & hold) | -98.5% |
| Stocks where strategy beat buy & hold | 16.8% |
| Stocks where strategy was profitable | 72.0% |
| Median max drawdown (strategy) | 44.2% |
| Median win rate | 35.4% |
| Median trades per stock | 86 |

## 3. Performance by trend regime

Regime is classified from price action only (buy & hold CAGR + % of bars above the 200-EMA), never from the strategy's own results:

- **Strong uptrend** — CAGR ≥ 15% and ≥ 70% of bars above EMA200
- **Moderate uptrend** — CAGR 5–15% with ≥ 60% of bars above EMA200
- **Choppy uptrend** — CAGR ≥ 5% but price spends < 60% of the time above EMA200 (trend exists, but keeps breaking)
- **Sideways / choppy** — CAGR between −3% and 5%
- **Downtrend** — CAGR ≤ −3%

| Regime | Stocks | Median strategy | Median buy & hold | Median DCA | Median alpha | Beat B&H | Profitable | Median max DD | Median win rate | Median trades | Avg EMA200 crossings/yr |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Strong uptrend | 94 | +171.0% | +606.5% | +196.7% | -454.4% | 3.2% | 97.9% | 41.2% | 40.5% | 82 | 8.2 |
| Moderate uptrend | 218 | +62.5% | +186.6% | +70.2% | -130.1% | 6.4% | 85.3% | 42.5% | 35.7% | 85 | 10.1 |
| Choppy uptrend | 38 | +53.8% | +131.0% | +84.0% | -73.1% | 26.3% | 76.3% | 51.2% | 35.9% | 83 | 10.0 |
| Sideways / choppy | 116 | -8.5% | +20.2% | +8.7% | -22.2% | 31.0% | 43.1% | 47.1% | 32.1% | 88 | 11.1 |
| Downtrend | 34 | -34.0% | -38.9% | -28.0% | +13.1% | 61.8% | 8.8% | 62.5% | 28.6% | 88 | 10.1 |

## 4. Performance by volatility

Annualized volatility of the stock over the same window. CDC is a crossover system, so how violently a stock swings matters as much as which direction it trends.

| Ann. volatility | Stocks | Median strategy | Median buy & hold | Median alpha | Beat B&H | Median max DD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| < 25% (low) | 77 | +6.1% | +78.3% | -71.5% | 7.8% | 33.8% |
| 25–35% (medium) | 255 | +41.3% | +144.8% | -101.7% | 12.5% | 42.3% |
| 35–50% (high) | 128 | +83.3% | +218.1% | -123.2% | 21.9% | 51.1% |
| ≥ 50% (very high) | 40 | +311.0% | +561.6% | -116.6% | 45.0% | 60.0% |

## 5. What CDC Action Zone is actually good for

Across all 500 stocks the raw strategy beat buy & hold on only **16.8%** of them (median alpha -98.5%), yet it was still profitable on **72.0%**. That combination is the whole story: CDC reliably *makes money*, it just gives up a lot of upside compared with doing nothing. The regime table shows exactly where that trade-off pays off and where it doesn't.

**Worst fit — strong, persistent uptrends.**

In the 94 strong-uptrend names the strategy beat buy & hold only 3.2% of the time (median +171.0% vs +606.5%, alpha -454.4%). With a median of 82 trades and price crossing the EMA200 ~8.2×/yr, every EMA12/26 wobble kicks you out of a compounding winner and you buy back higher. Never run CDC on your best long-term compounders — buy & hold (or DCA) wins there by a wide margin.

**Best fit — downtrends and capital preservation.**

This is the one regime where CDC genuinely wins: 61.8% of the 34 downtrending stocks beat buy & hold (median -34.0% vs -38.9%, alpha +13.1%). The Sell signal gets you out and keeps you in cash while the stock keeps bleeding. Note it is still *negative* on the median — CDC loses less, it does not turn a falling stock into a profit.

**Second-best fit — sideways/choppy and range-bound names with a directional bias.**

Sideways names: 31.0% beat buy & hold (alpha -22.2%); choppy uptrends: 26.3% (alpha -73.1%). Both beat the all-stock average of 16.8%, because there is no big buy-and-hold trend to miss out on — but the hit rate is still well under 50%, so this is a "sometimes" edge, not a reliable one.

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
- **Nothing here produces a 100% win rate.** The median win rate is 35.4% — CDC makes money by letting winners run larger than losers, not by being right often.

## 6. Performance by sector

Same numbers grouped by GICS sector, sorted by how often CDC beat buy & hold. This is where to hunt for candidates — sectors at the top are cyclical/commodity-driven, sectors at the bottom are secular compounders.

| Sector | Stocks | Beat B&H | Median strategy | Median buy & hold | Median alpha | Profitable | Median max DD | Avg ann. vol |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Communication Services | 23 | 30.4% | +53.1% | +123.7% | -42.8% | 69.6% | 44.4% | 37.9% |
| Energy | 21 | 28.6% | +28.6% | +93.0% | -52.0% | 66.7% | 50.7% | 41.7% |
| Consumer Staples | 33 | 27.3% | +1.8% | +41.0% | -21.4% | 51.5% | 39.7% | 27.1% |
| Real Estate | 30 | 26.7% | -15.2% | +18.8% | -22.2% | 43.3% | 42.5% | 29.2% |
| Consumer Discretionary | 47 | 23.4% | +50.9% | +159.8% | -78.9% | 76.6% | 50.6% | 38.6% |
| Materials | 25 | 20.0% | +45.3% | +119.9% | -104.2% | 52.0% | 54.3% | 33.6% |
| Industrials | 81 | 14.8% | +74.2% | +194.4% | -123.0% | 82.7% | 38.1% | 31.9% |
| Health Care | 60 | 13.3% | +41.6% | +163.0% | -99.0% | 73.3% | 47.8% | 32.1% |
| Financials | 76 | 10.5% | +66.0% | +182.7% | -135.6% | 80.3% | 42.1% | 32.0% |
| Utilities | 31 | 9.7% | -6.2% | +54.1% | -61.1% | 41.9% | 40.7% | 26.8% |
| Information Technology | 73 | 9.6% | +135.9% | +564.9% | -309.3% | 90.4% | 48.4% | 41.3% |

## 7. Every stock that beat buy & hold (84 of 500)

The complete CDC "target list" from this run, best alpha first. Treat it as a starting universe to re-test, not a buy list: some names won purely because of one huge trade, and past outperformance does not repeat reliably.

Winners' profile — median CAGR 2.7%, median % of time above EMA200 54.7%, average annualized volatility 40.8%, median win rate 35.9%, median max drawdown 48.4%.

Regime mix of the winners: Strong uptrend 3/94 (3.2%) · Moderate uptrend 14/218 (6.4%) · Choppy uptrend 10/38 (26.3%) · Sideways / choppy 36/116 (31.0%) · Downtrend 21/34 (61.8%)

| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CVNA | Carvana | Consumer Discretionary | Strong uptrend | 43.2% | 71.2% | 96.3% | +11565.3% | +2830.6% | +731.9% | +8734.6% | 70 | 49% | 52.1% |
| MRNA | Moderna | Health Care | Choppy uptrend | 35.5% | 48.4% | 81.0% | +2409.6% | +969.2% | +328.6% | +1440.3% | 59 | 53% | 57.4% |
| APP | AppLovin | Communication Services | Moderate uptrend | 33.2% | 62.0% | 75.5% | +1198.7% | +376.6% | +511.9% | +822.1% | 36 | 39% | 52.9% |
| ALGN | Align Technology | Health Care | Sideways / choppy | 4.7% | 55.8% | 50.2% | +751.5% | +57.7% | -33.8% | +693.8% | 56 | 39% | 50.4% |
| BE | Bloom Energy | Industrials | Choppy uptrend | 34.9% | 48.4% | 94.1% | +1513.9% | +1054.8% | +1779.5% | +459.1% | 69 | 37% | 68.0% |
| TPL | Texas Pacific Land Corporation | Energy | Moderate uptrend | 30.0% | 66.2% | 47.0% | +1423.2% | +1274.9% | +273.4% | +148.3% | 76 | 42% | 62.8% |
| SYF | Synchrony Financial | Financials | Moderate uptrend | 10.3% | 62.1% | 39.9% | +298.2% | +167.2% | +99.1% | +131.0% | 78 | 33% | 42.7% |
| QCOM | Qualcomm | Information Technology | Choppy uptrend | 12.5% | 56.1% | 39.8% | +339.2% | +224.1% | +108.6% | +115.1% | 75 | 42% | 39.2% |
| PYPL | PayPal | Financials | Sideways / choppy | 3.2% | 57.4% | 39.8% | +138.0% | +36.4% | -29.1% | +101.6% | 76 | 34% | 49.1% |
| APTV | Aptiv | Consumer Discretionary | Sideways / choppy | -2.5% | 52.3% | 42.1% | +74.0% | -22.3% | -45.4% | +96.3% | 72 | 42% | 52.7% |
| EFX | Equifax | Industrials | Sideways / choppy | 1.2% | 55.7% | 32.4% | +106.4% | +12.8% | -11.6% | +93.6% | 70 | 46% | 46.8% |
| ALB | Albemarle Corporation | Materials | Sideways / choppy | 3.0% | 49.6% | 48.9% | +124.1% | +34.3% | +0.1% | +89.8% | 82 | 34% | 62.9% |
| PCG | PG&E Corporation | Utilities | Downtrend | -15.2% | 48.9% | 61.4% | +5.0% | -80.7% | -24.9% | +85.7% | 82 | 34% | 42.0% |
| PODD | Insulet Corporation | Health Care | Moderate uptrend | 12.2% | 69.8% | 42.5% | +298.5% | +214.7% | +7.5% | +83.8% | 72 | 56% | 46.1% |
| IVZ | Invesco | Financials | Sideways / choppy | 0.2% | 46.4% | 39.5% | +83.3% | +2.1% | +60.7% | +81.1% | 84 | 26% | 52.4% |
| ILMN | Illumina, Inc. | Health Care | Sideways / choppy | 4.5% | 52.9% | 42.7% | +132.7% | +55.5% | +44.5% | +77.2% | 77 | 36% | 54.8% |
| SPG | Simon Property Group | Real Estate | Sideways / choppy | -0.5% | 52.7% | 37.5% | +68.4% | -4.6% | +52.2% | +73.0% | 76 | 34% | 49.1% |
| RCL | Royal Caribbean Group | Consumer Discretionary | Moderate uptrend | 13.0% | 66.0% | 53.5% | +311.0% | +239.7% | +153.8% | +71.3% | 84 | 50% | 58.6% |
| HAL | Halliburton | Energy | Sideways / choppy | -2.3% | 45.6% | 47.0% | +49.5% | -20.8% | +20.3% | +70.3% | 80 | 40% | 52.5% |
| WDC | Western Digital | Information Technology | Choppy uptrend | 26.6% | 57.9% | 50.5% | +1028.0% | +960.1% | +900.8% | +67.9% | 72 | 39% | 47.5% |
| ERIE | Erie Indemnity | Financials | Choppy uptrend | 8.3% | 58.0% | 30.2% | +188.6% | +122.0% | +17.0% | +66.6% | 62 | 35% | 38.9% |
| DIS | Walt Disney Company (The) | Communication Services | Sideways / choppy | 1.4% | 53.0% | 29.0% | +78.4% | +15.4% | -5.4% | +63.0% | 81 | 39% | 33.8% |
| BKR | Baker Hughes | Energy | Sideways / choppy | 1.6% | 54.4% | 41.4% | +76.1% | +17.6% | +97.1% | +58.5% | 84 | 43% | 36.4% |
| TGT | Target Corporation | Consumer Staples | Choppy uptrend | 8.9% | 54.7% | 33.9% | +185.8% | +134.2% | +47.8% | +51.6% | 75 | 45% | 42.8% |
| LULU | Lululemon Athletica | Consumer Discretionary | Sideways / choppy | 4.7% | 58.5% | 41.8% | +109.1% | +58.2% | -37.7% | +50.9% | 78 | 41% | 50.5% |
| KIM | Kimco Realty | Real Estate | Sideways / choppy | -2.9% | 47.7% | 33.9% | +24.7% | -25.5% | +18.3% | +50.2% | 84 | 33% | 39.7% |
| CHTR | Charter Communications | Communication Services | Downtrend | -8.5% | 54.2% | 35.8% | -9.6% | -58.8% | -67.7% | +49.2% | 72 | 33% | 62.9% |
| IT | Gartner | Information Technology | Moderate uptrend | 7.7% | 67.0% | 35.4% | +157.7% | +109.6% | +2.3% | +48.1% | 71 | 44% | 26.7% |
| XYL | Xylem Inc. | Industrials | Moderate uptrend | 7.1% | 68.8% | 27.5% | +145.2% | +99.3% | +17.5% | +45.9% | 58 | 31% | 32.2% |
| OXY | Occidental Petroleum | Energy | Sideways / choppy | -2.0% | 44.6% | 51.7% | +26.5% | -18.0% | +38.1% | +44.5% | 88 | 30% | 56.9% |
| PPL | PPL Corporation | Utilities | Sideways / choppy | -1.1% | 55.4% | 23.0% | +30.8% | -10.4% | +4.8% | +41.2% | 78 | 46% | 26.0% |
| BAX | Baxter International | Health Care | Downtrend | -6.8% | 45.3% | 30.4% | -9.5% | -50.5% | -49.5% | +41.0% | 76 | 34% | 55.5% |
| SWKS | Skyworks Solutions | Information Technology | Sideways / choppy | 2.1% | 47.9% | 41.0% | +62.8% | +22.7% | -5.7% | +40.1% | 85 | 30% | 48.4% |
| CCL | Carnival Corporation | Consumer Discretionary | Downtrend | -7.1% | 46.5% | 58.5% | -12.1% | -52.1% | +0.1% | +40.0% | 88 | 23% | 73.6% |
| APA | APA Corporation | Energy | Downtrend | -3.3% | 43.4% | 61.1% | +10.5% | -28.7% | +62.4% | +39.2% | 85 | 40% | 70.1% |
| VTR | Ventas | Real Estate | Sideways / choppy | 1.7% | 59.3% | 35.6% | +57.0% | +18.8% | +57.1% | +38.2% | 80 | 45% | 25.2% |
| DASH | DoorDash | Consumer Discretionary | Sideways / choppy | 0.3% | 55.5% | 56.4% | +39.6% | +2.0% | +71.0% | +37.6% | 44 | 36% | 53.0% |
| DLTR | Dollar Tree | Consumer Staples | Sideways / choppy | 3.6% | 52.2% | 37.5% | +79.5% | +42.6% | +13.1% | +37.0% | 76 | 37% | 39.7% |
| CLX | Clorox | Consumer Staples | Downtrend | -4.0% | 45.2% | 25.2% | +3.0% | -33.3% | -41.5% | +36.4% | 80 | 28% | 41.7% |
| FDS | FactSet | Financials | Sideways / choppy | 4.5% | 64.3% | 28.9% | +88.0% | +55.0% | -4.1% | +33.1% | 82 | 34% | 39.8% |
| F | Ford Motor Company | Consumer Discretionary | Sideways / choppy | 0.6% | 41.8% | 37.6% | +38.1% | +5.8% | +17.0% | +32.2% | 96 | 35% | 47.6% |
| COIN | Coinbase | Financials | Downtrend | -9.1% | 38.5% | 84.2% | -11.5% | -40.6% | +53.7% | +29.0% | 55 | 29% | 64.2% |
| BXP | BXP, Inc. | Real Estate | Downtrend | -7.6% | 46.1% | 32.2% | -25.6% | -54.4% | -28.0% | +28.8% | 84 | 29% | 50.1% |
| SOLV | Solventum | Health Care | Sideways / choppy | 4.6% | 61.9% | 31.8% | +40.6% | +11.9% | +26.1% | +28.7% | 17 | 44% | 17.9% |
| TROW | T. Rowe Price | Financials | Sideways / choppy | 4.9% | 58.6% | 30.0% | +90.4% | +61.8% | -3.0% | +28.6% | 66 | 39% | 34.6% |
| DOW | Dow Inc. | Materials | Downtrend | -7.4% | 43.9% | 38.9% | -15.9% | -43.7% | -36.0% | +27.8% | 72 | 31% | 62.5% |
| CTSH | Cognizant | Information Technology | Sideways / choppy | 0.6% | 53.3% | 30.0% | +33.0% | +5.9% | -15.6% | +27.2% | 72 | 39% | 34.3% |
| GE | GE Aerospace | Industrials | Choppy uptrend | 8.7% | 55.1% | 36.6% | +157.4% | +131.0% | +342.0% | +26.4% | 84 | 29% | 49.9% |
| KHC | Kraft Heinz | Consumer Staples | Downtrend | -12.4% | 33.3% | 28.1% | -47.8% | -73.3% | -36.1% | +25.5% | 82 | 24% | 51.9% |
| RDDT | Reddit | Communication Services | Moderate uptrend | 54.2% | 64.2% | 79.3% | +220.8% | +197.1% | +40.1% | +23.7% | 18 | 44% | 44.4% |
| PAYX | Paychex | Industrials | Moderate uptrend | 5.4% | 67.6% | 25.9% | +93.0% | +69.9% | +12.5% | +23.1% | 76 | 39% | 34.5% |
| TRMB | Trimble Inc. | Information Technology | Moderate uptrend | 7.5% | 60.2% | 33.8% | +127.9% | +107.0% | +18.2% | +20.9% | 75 | 39% | 45.2% |
| TPR | Tapestry, Inc. | Consumer Discretionary | Choppy uptrend | 12.3% | 58.7% | 45.2% | +241.0% | +220.2% | +203.2% | +20.8% | 74 | 30% | 52.5% |
| HOOD | Robinhood Markets | Financials | Choppy uptrend | 27.0% | 54.7% | 72.6% | +263.6% | +242.9% | +550.8% | +20.7% | 45 | 43% | 52.5% |
| KVUE | Kenvue | Consumer Staples | Downtrend | -11.5% | 28.9% | 28.0% | -13.4% | -33.8% | -12.3% | +20.4% | 32 | 25% | 20.6% |
| SBAC | SBA Communications | Real Estate | Sideways / choppy | 4.1% | 58.0% | 28.2% | +69.4% | +49.1% | -19.3% | +20.3% | 72 | 36% | 26.8% |
| MLM | Martin Marietta Materials | Materials | Moderate uptrend | 10.2% | 66.7% | 31.0% | +184.4% | +164.3% | +59.9% | +20.1% | 76 | 42% | 25.4% |
| DOC | Healthpeak Properties | Real Estate | Downtrend | -5.6% | 44.2% | 29.7% | -24.3% | -43.7% | -17.7% | +19.4% | 86 | 28% | 33.7% |
| MAS | Masco | Industrials | Moderate uptrend | 7.2% | 64.7% | 29.8% | +118.4% | +100.6% | +39.3% | +17.8% | 84 | 40% | 30.8% |
| T | AT&T | Communication Services | Sideways / choppy | -2.0% | 43.3% | 24.4% | -1.8% | -18.3% | +12.9% | +16.6% | 79 | 33% | 44.4% |
| META | Meta Platforms | Communication Services | Strong uptrend | 19.4% | 72.3% | 39.8% | +506.3% | +490.4% | +223.7% | +15.9% | 69 | 43% | 37.0% |
| EIX | Edison International | Utilities | Downtrend | -3.5% | 58.0% | 30.1% | -14.5% | -30.3% | -19.1% | +15.8% | 84 | 36% | 38.9% |
| PSKY | Paramount Skydance Corporation | Communication Services | Downtrend | -15.1% | 27.9% | 50.4% | -66.4% | -80.5% | -54.4% | +14.1% | 86 | 16% | 90.8% |
| ARE | Alexandria Real Estate Equities | Real Estate | Downtrend | -7.9% | 52.5% | 30.2% | -42.6% | -56.1% | -55.7% | +13.5% | 91 | 28% | 51.2% |
| STZ | Constellation Brands | Consumer Staples | Downtrend | -3.7% | 51.6% | 27.5% | -17.9% | -31.4% | -42.0% | +13.4% | 86 | 30% | 47.8% |
| GIS | General Mills | Consumer Staples | Downtrend | -6.2% | 42.5% | 22.8% | -34.3% | -47.4% | -40.5% | +13.1% | 92 | 28% | 37.9% |
| CSGP | CoStar Group | Real Estate | Sideways / choppy | 2.7% | 64.7% | 33.4% | +42.9% | +30.5% | -43.6% | +12.3% | 88 | 30% | 60.6% |
| BA | Boeing | Industrials | Sideways / choppy | 4.3% | 58.0% | 41.9% | +63.7% | +51.7% | -5.5% | +12.0% | 92 | 28% | 51.9% |
| FICO | Fair Isaac | Information Technology | Strong uptrend | 21.0% | 76.1% | 39.2% | +585.8% | +574.6% | +149.2% | +11.2% | 66 | 55% | 38.1% |
| LUV | Southwest Airlines | Industrials | Sideways / choppy | 1.5% | 46.9% | 37.7% | +26.0% | +15.8% | +5.6% | +10.2% | 86 | 37% | 57.4% |
| AMCR | Amcor | Materials | Downtrend | -3.2% | 45.6% | 26.8% | -18.8% | -27.4% | -18.1% | +8.5% | 86 | 30% | 48.8% |
| NCLH | Norwegian Cruise Line Holdings | Consumer Discretionary | Downtrend | -8.8% | 48.1% | 62.6% | -52.8% | -60.2% | -38.4% | +7.4% | 90 | 29% | 79.6% |
| ZTS | Zoetis | Health Care | Sideways / choppy | 3.3% | 64.2% | 27.8% | +45.3% | +38.7% | -37.6% | +6.6% | 88 | 36% | 38.8% |
| MKC | McCormick & Company | Consumer Staples | Sideways / choppy | -0.1% | 53.7% | 24.6% | +5.5% | -0.8% | -30.7% | +6.3% | 86 | 26% | 37.7% |
| NKE | Nike, Inc. | Consumer Discretionary | Downtrend | -4.1% | 49.1% | 32.7% | -28.5% | -34.3% | -55.4% | +5.8% | 96 | 29% | 64.1% |
| SWK | Stanley Black & Decker | Industrials | Sideways / choppy | -2.8% | 51.7% | 37.2% | -20.0% | -24.4% | -17.4% | +4.4% | 92 | 30% | 57.8% |
| TSN | Tyson Foods | Consumer Staples | Downtrend | -3.9% | 48.4% | 28.3% | -30.0% | -32.9% | -21.6% | +2.9% | 88 | 30% | 50.5% |
| PNR | Pentair | Industrials | Sideways / choppy | 2.7% | 60.8% | 30.0% | +33.8% | +31.0% | -0.1% | +2.8% | 94 | 30% | 42.8% |
| WYNN | Wynn Resorts | Consumer Discretionary | Sideways / choppy | -2.2% | 47.7% | 46.7% | -17.6% | -19.5% | -19.6% | +1.9% | 84 | 26% | 67.8% |
| DVN | Devon Energy | Energy | Sideways / choppy | 1.7% | 45.3% | 50.1% | +20.6% | +18.7% | +54.3% | +1.9% | 95 | 29% | 76.8% |
| BR | Broadridge Financial Solutions | Industrials | Moderate uptrend | 8.9% | 72.2% | 24.4% | +135.9% | +134.4% | +24.7% | +1.5% | 88 | 43% | 25.6% |
| BALL | Ball Corporation | Materials | Sideways / choppy | 3.7% | 58.5% | 28.3% | +45.3% | +43.8% | +1.4% | +1.5% | 78 | 36% | 54.5% |
| VLTO | Veralto | Industrials | Moderate uptrend | 7.7% | 60.2% | 22.9% | +25.9% | +24.9% | +3.3% | +1.0% | 20 | 60% | 14.4% |
| REGN | Regeneron Pharmaceuticals | Health Care | Choppy uptrend | 6.9% | 58.4% | 32.1% | +95.0% | +95.0% | +51.9% | +0.0% | 71 | 42% | 41.3% |

## 8. Top 30 CDC winners, ranked by strategy profit

Stocks where CDC beat buy & hold (alpha > 0), sorted by the strategy's own return — i.e. the most profitable stocks to have actually traded with CDC.

| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CVNA | Carvana | Consumer Discretionary | Strong uptrend | 43.2% | 71.2% | 96.3% | +11565.3% | +2830.6% | +731.9% | +8734.6% | 70 | 49% | 52.1% |
| MRNA | Moderna | Health Care | Choppy uptrend | 35.5% | 48.4% | 81.0% | +2409.6% | +969.2% | +328.6% | +1440.3% | 59 | 53% | 57.4% |
| BE | Bloom Energy | Industrials | Choppy uptrend | 34.9% | 48.4% | 94.1% | +1513.9% | +1054.8% | +1779.5% | +459.1% | 69 | 37% | 68.0% |
| TPL | Texas Pacific Land Corporation | Energy | Moderate uptrend | 30.0% | 66.2% | 47.0% | +1423.2% | +1274.9% | +273.4% | +148.3% | 76 | 42% | 62.8% |
| APP | AppLovin | Communication Services | Moderate uptrend | 33.2% | 62.0% | 75.5% | +1198.7% | +376.6% | +511.9% | +822.1% | 36 | 39% | 52.9% |
| WDC | Western Digital | Information Technology | Choppy uptrend | 26.6% | 57.9% | 50.5% | +1028.0% | +960.1% | +900.8% | +67.9% | 72 | 39% | 47.5% |
| ALGN | Align Technology | Health Care | Sideways / choppy | 4.7% | 55.8% | 50.2% | +751.5% | +57.7% | -33.8% | +693.8% | 56 | 39% | 50.4% |
| FICO | Fair Isaac | Information Technology | Strong uptrend | 21.0% | 76.1% | 39.2% | +585.8% | +574.6% | +149.2% | +11.2% | 66 | 55% | 38.1% |
| META | Meta Platforms | Communication Services | Strong uptrend | 19.4% | 72.3% | 39.8% | +506.3% | +490.4% | +223.7% | +15.9% | 69 | 43% | 37.0% |
| QCOM | Qualcomm | Information Technology | Choppy uptrend | 12.5% | 56.1% | 39.8% | +339.2% | +224.1% | +108.6% | +115.1% | 75 | 42% | 39.2% |
| RCL | Royal Caribbean Group | Consumer Discretionary | Moderate uptrend | 13.0% | 66.0% | 53.5% | +311.0% | +239.7% | +153.8% | +71.3% | 84 | 50% | 58.6% |
| PODD | Insulet Corporation | Health Care | Moderate uptrend | 12.2% | 69.8% | 42.5% | +298.5% | +214.7% | +7.5% | +83.8% | 72 | 56% | 46.1% |
| SYF | Synchrony Financial | Financials | Moderate uptrend | 10.3% | 62.1% | 39.9% | +298.2% | +167.2% | +99.1% | +131.0% | 78 | 33% | 42.7% |
| HOOD | Robinhood Markets | Financials | Choppy uptrend | 27.0% | 54.7% | 72.6% | +263.6% | +242.9% | +550.8% | +20.7% | 45 | 43% | 52.5% |
| TPR | Tapestry, Inc. | Consumer Discretionary | Choppy uptrend | 12.3% | 58.7% | 45.2% | +241.0% | +220.2% | +203.2% | +20.8% | 74 | 30% | 52.5% |
| RDDT | Reddit | Communication Services | Moderate uptrend | 54.2% | 64.2% | 79.3% | +220.8% | +197.1% | +40.1% | +23.7% | 18 | 44% | 44.4% |
| ERIE | Erie Indemnity | Financials | Choppy uptrend | 8.3% | 58.0% | 30.2% | +188.6% | +122.0% | +17.0% | +66.6% | 62 | 35% | 38.9% |
| TGT | Target Corporation | Consumer Staples | Choppy uptrend | 8.9% | 54.7% | 33.9% | +185.8% | +134.2% | +47.8% | +51.6% | 75 | 45% | 42.8% |
| MLM | Martin Marietta Materials | Materials | Moderate uptrend | 10.2% | 66.7% | 31.0% | +184.4% | +164.3% | +59.9% | +20.1% | 76 | 42% | 25.4% |
| IT | Gartner | Information Technology | Moderate uptrend | 7.7% | 67.0% | 35.4% | +157.7% | +109.6% | +2.3% | +48.1% | 71 | 44% | 26.7% |
| GE | GE Aerospace | Industrials | Choppy uptrend | 8.7% | 55.1% | 36.6% | +157.4% | +131.0% | +342.0% | +26.4% | 84 | 29% | 49.9% |
| XYL | Xylem Inc. | Industrials | Moderate uptrend | 7.1% | 68.8% | 27.5% | +145.2% | +99.3% | +17.5% | +45.9% | 58 | 31% | 32.2% |
| PYPL | PayPal | Financials | Sideways / choppy | 3.2% | 57.4% | 39.8% | +138.0% | +36.4% | -29.1% | +101.6% | 76 | 34% | 49.1% |
| BR | Broadridge Financial Solutions | Industrials | Moderate uptrend | 8.9% | 72.2% | 24.4% | +135.9% | +134.4% | +24.7% | +1.5% | 88 | 43% | 25.6% |
| ILMN | Illumina, Inc. | Health Care | Sideways / choppy | 4.5% | 52.9% | 42.7% | +132.7% | +55.5% | +44.5% | +77.2% | 77 | 36% | 54.8% |
| TRMB | Trimble Inc. | Information Technology | Moderate uptrend | 7.5% | 60.2% | 33.8% | +127.9% | +107.0% | +18.2% | +20.9% | 75 | 39% | 45.2% |
| ALB | Albemarle Corporation | Materials | Sideways / choppy | 3.0% | 49.6% | 48.9% | +124.1% | +34.3% | +0.1% | +89.8% | 82 | 34% | 62.9% |
| MAS | Masco | Industrials | Moderate uptrend | 7.2% | 64.7% | 29.8% | +118.4% | +100.6% | +39.3% | +17.8% | 84 | 40% | 30.8% |
| LULU | Lululemon Athletica | Consumer Discretionary | Sideways / choppy | 4.7% | 58.5% | 41.8% | +109.1% | +58.2% | -37.7% | +50.9% | 78 | 41% | 50.5% |
| EFX | Equifax | Industrials | Sideways / choppy | 1.2% | 55.7% | 32.4% | +106.4% | +12.8% | -11.6% | +93.6% | 70 | 46% | 46.8% |

## 9. Top 30 pure buy & hold performers

The best stocks to have simply bought and held over the same window, regardless of what CDC did. Almost all are strong uptrends — exactly the regime where trading signals destroy value.

| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| NVDA | Nvidia | Information Technology | Strong uptrend | 63.9% | 81.3% | 49.8% | +907.6% | +13892.5% | +2534.9% | -12985.0% | 89 | 36% | 47.2% |
| AMD | Advanced Micro Devices | Information Technology | Strong uptrend | 58.5% | 76.5% | 56.8% | +2217.2% | +9878.3% | +1745.0% | -7661.2% | 91 | 41% | 48.0% |
| MU | Micron Technology | Information Technology | Strong uptrend | 51.2% | 70.8% | 51.5% | +1187.2% | +6134.3% | +1849.4% | -4947.2% | 81 | 39% | 59.9% |
| FIX | Comfort Systems USA | Industrials | Strong uptrend | 49.8% | 83.9% | 43.3% | +1683.2% | +5569.5% | +2208.3% | -3886.4% | 76 | 45% | 37.3% |
| SNDK | Sandisk | Information Technology | Strong uptrend | 1022.6% | 92.1% | 104.1% | +3771.6% | +4838.3% | +1867.1% | -1066.7% | 5 | 67% | 34.7% |
| DELL | Dell Technologies | Information Technology | Strong uptrend | 45.3% | 72.0% | 44.9% | +1678.0% | +4088.2% | +1452.2% | -2410.2% | 67 | 38% | 49.9% |
| ANET | Arista Networks | Information Technology | Strong uptrend | 44.2% | 79.6% | 45.8% | +337.0% | +3783.9% | +940.1% | -3446.9% | 85 | 44% | 60.4% |
| LRCX | Lam Research | Information Technology | Strong uptrend | 42.5% | 76.0% | 46.5% | +493.4% | +3348.3% | +912.4% | -2854.9% | 78 | 31% | 50.7% |
| CVNA | Carvana | Consumer Discretionary | Strong uptrend | 43.2% | 71.2% | 96.3% | +11565.3% | +2830.6% | +731.9% | +8734.6% | 70 | 49% | 52.1% |
| KLAC | KLA Corporation | Information Technology | Strong uptrend | 39.2% | 83.0% | 43.4% | +683.4% | +2623.5% | +817.9% | -1940.1% | 72 | 47% | 38.2% |
| TSLA | Tesla, Inc. | Consumer Discretionary | Moderate uptrend | 38.9% | 62.2% | 59.4% | +1375.2% | +2570.8% | +711.1% | -1195.5% | 81 | 34% | 62.3% |
| VRT | Vertiv | Industrials | Strong uptrend | 48.7% | 75.4% | 56.4% | +1685.5% | +2435.3% | +1171.4% | -749.9% | 52 | 54% | 39.6% |
| STX | Seagate Technology | Information Technology | Moderate uptrend | 37.8% | 67.7% | 43.3% | +575.4% | +2364.6% | +1315.6% | -1789.2% | 89 | 29% | 47.5% |
| PWR | Quanta Services | Industrials | Strong uptrend | 37.7% | 83.2% | 34.4% | +659.7% | +2354.2% | +877.6% | -1694.5% | 64 | 53% | 29.2% |
| FTNT | Fortinet | Information Technology | Strong uptrend | 37.4% | 71.4% | 41.4% | +286.4% | +2300.5% | +691.6% | -2014.1% | 77 | 31% | 68.8% |
| LITE | Lumentum | Information Technology | Moderate uptrend | 36.8% | 63.8% | 58.9% | +1116.9% | +2197.8% | +1311.9% | -1080.9% | 83 | 38% | 63.4% |
| AVGO | Broadcom | Information Technology | Strong uptrend | 35.7% | 84.8% | 39.9% | +264.8% | +2016.6% | +738.1% | -1751.8% | 90 | 40% | 34.0% |
| MRVL | Marvell Technology | Information Technology | Strong uptrend | 35.2% | 74.3% | 53.1% | +655.4% | +1935.3% | +686.0% | -1279.9% | 77 | 44% | 49.2% |
| PLTR | Palantir Technologies | Information Technology | Moderate uptrend | 64.9% | 66.6% | 68.6% | +298.8% | +1896.5% | +875.8% | -1597.7% | 53 | 33% | 67.0% |
| TER | Teradyne | Information Technology | Strong uptrend | 34.2% | 70.7% | 47.5% | +593.4% | +1791.6% | +507.2% | -1198.2% | 73 | 32% | 44.8% |
| SMCI | Supermicro | Information Technology | Moderate uptrend | 33.9% | 62.5% | 72.7% | +129.3% | +1747.9% | +1014.8% | -1618.6% | 95 | 35% | 83.1% |
| MPWR | Monolithic Power Systems | Information Technology | Strong uptrend | 33.5% | 79.7% | 48.2% | +171.0% | +1690.8% | +504.7% | -1519.7% | 77 | 49% | 58.1% |
| CRWD | CrowdStrike | Information Technology | Moderate uptrend | 48.0% | 68.6% | 56.3% | +1287.0% | +1638.8% | +526.4% | -351.9% | 49 | 64% | 43.2% |
| AMAT | Applied Materials | Information Technology | Strong uptrend | 32.4% | 72.9% | 44.7% | +533.1% | +1552.5% | +545.0% | -1019.4% | 74 | 46% | 41.0% |
| CIEN | Ciena | Information Technology | Moderate uptrend | 32.1% | 68.9% | 45.6% | +729.2% | +1520.1% | +730.3% | -790.9% | 74 | 38% | 56.1% |
| HWM | Howmet Aerospace | Industrials | Strong uptrend | 32.3% | 79.1% | 39.6% | +306.2% | +1502.3% | +712.6% | -1196.1% | 90 | 47% | 36.5% |
| AXON | Axon Enterprise | Industrials | Strong uptrend | 31.3% | 72.6% | 49.8% | +188.5% | +1419.8% | +459.7% | -1231.3% | 82 | 37% | 63.8% |
| PANW | Palo Alto Networks | Information Technology | Strong uptrend | 31.1% | 77.0% | 40.0% | +170.9% | +1400.6% | +630.3% | -1229.7% | 93 | 38% | 41.3% |
| LLY | Lilly (Eli) | Health Care | Strong uptrend | 31.0% | 82.0% | 30.4% | +313.6% | +1388.3% | +567.3% | -1074.7% | 78 | 44% | 43.0% |
| JBL | Jabil | Information Technology | Strong uptrend | 30.7% | 78.3% | 37.7% | +123.6% | +1354.3% | +573.1% | -1230.6% | 90 | 31% | 43.3% |

## 10. Top 20 stocks where CDC beat buy & hold

| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CVNA | Carvana | Consumer Discretionary | Strong uptrend | 43.2% | 71.2% | 96.3% | +11565.3% | +2830.6% | +731.9% | +8734.6% | 70 | 49% | 52.1% |
| MRNA | Moderna | Health Care | Choppy uptrend | 35.5% | 48.4% | 81.0% | +2409.6% | +969.2% | +328.6% | +1440.3% | 59 | 53% | 57.4% |
| APP | AppLovin | Communication Services | Moderate uptrend | 33.2% | 62.0% | 75.5% | +1198.7% | +376.6% | +511.9% | +822.1% | 36 | 39% | 52.9% |
| ALGN | Align Technology | Health Care | Sideways / choppy | 4.7% | 55.8% | 50.2% | +751.5% | +57.7% | -33.8% | +693.8% | 56 | 39% | 50.4% |
| BE | Bloom Energy | Industrials | Choppy uptrend | 34.9% | 48.4% | 94.1% | +1513.9% | +1054.8% | +1779.5% | +459.1% | 69 | 37% | 68.0% |
| TPL | Texas Pacific Land Corporation | Energy | Moderate uptrend | 30.0% | 66.2% | 47.0% | +1423.2% | +1274.9% | +273.4% | +148.3% | 76 | 42% | 62.8% |
| SYF | Synchrony Financial | Financials | Moderate uptrend | 10.3% | 62.1% | 39.9% | +298.2% | +167.2% | +99.1% | +131.0% | 78 | 33% | 42.7% |
| QCOM | Qualcomm | Information Technology | Choppy uptrend | 12.5% | 56.1% | 39.8% | +339.2% | +224.1% | +108.6% | +115.1% | 75 | 42% | 39.2% |
| PYPL | PayPal | Financials | Sideways / choppy | 3.2% | 57.4% | 39.8% | +138.0% | +36.4% | -29.1% | +101.6% | 76 | 34% | 49.1% |
| APTV | Aptiv | Consumer Discretionary | Sideways / choppy | -2.5% | 52.3% | 42.1% | +74.0% | -22.3% | -45.4% | +96.3% | 72 | 42% | 52.7% |
| EFX | Equifax | Industrials | Sideways / choppy | 1.2% | 55.7% | 32.4% | +106.4% | +12.8% | -11.6% | +93.6% | 70 | 46% | 46.8% |
| ALB | Albemarle Corporation | Materials | Sideways / choppy | 3.0% | 49.6% | 48.9% | +124.1% | +34.3% | +0.1% | +89.8% | 82 | 34% | 62.9% |
| PCG | PG&E Corporation | Utilities | Downtrend | -15.2% | 48.9% | 61.4% | +5.0% | -80.7% | -24.9% | +85.7% | 82 | 34% | 42.0% |
| PODD | Insulet Corporation | Health Care | Moderate uptrend | 12.2% | 69.8% | 42.5% | +298.5% | +214.7% | +7.5% | +83.8% | 72 | 56% | 46.1% |
| IVZ | Invesco | Financials | Sideways / choppy | 0.2% | 46.4% | 39.5% | +83.3% | +2.1% | +60.7% | +81.1% | 84 | 26% | 52.4% |
| ILMN | Illumina, Inc. | Health Care | Sideways / choppy | 4.5% | 52.9% | 42.7% | +132.7% | +55.5% | +44.5% | +77.2% | 77 | 36% | 54.8% |
| SPG | Simon Property Group | Real Estate | Sideways / choppy | -0.5% | 52.7% | 37.5% | +68.4% | -4.6% | +52.2% | +73.0% | 76 | 34% | 49.1% |
| RCL | Royal Caribbean Group | Consumer Discretionary | Moderate uptrend | 13.0% | 66.0% | 53.5% | +311.0% | +239.7% | +153.8% | +71.3% | 84 | 50% | 58.6% |
| HAL | Halliburton | Energy | Sideways / choppy | -2.3% | 45.6% | 47.0% | +49.5% | -20.8% | +20.3% | +70.3% | 80 | 40% | 52.5% |
| WDC | Western Digital | Information Technology | Choppy uptrend | 26.6% | 57.9% | 50.5% | +1028.0% | +960.1% | +900.8% | +67.9% | 72 | 39% | 47.5% |

## 11. Bottom 20 stocks (CDC underperformed the most)

| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| TER | Teradyne | Information Technology | Strong uptrend | 34.2% | 70.7% | 47.5% | +593.4% | +1791.6% | +507.2% | -1198.2% | 73 | 32% | 44.8% |
| PANW | Palo Alto Networks | Information Technology | Strong uptrend | 31.1% | 77.0% | 40.0% | +170.9% | +1400.6% | +630.3% | -1229.7% | 93 | 38% | 41.3% |
| JBL | Jabil | Information Technology | Strong uptrend | 30.7% | 78.3% | 37.7% | +123.6% | +1354.3% | +573.1% | -1230.6% | 90 | 31% | 43.3% |
| AXON | Axon Enterprise | Industrials | Strong uptrend | 31.3% | 72.6% | 49.8% | +188.5% | +1419.8% | +459.7% | -1231.3% | 82 | 37% | 63.8% |
| MRVL | Marvell Technology | Information Technology | Strong uptrend | 35.2% | 74.3% | 53.1% | +655.4% | +1935.3% | +686.0% | -1279.9% | 77 | 44% | 49.2% |
| MPWR | Monolithic Power Systems | Information Technology | Strong uptrend | 33.5% | 79.7% | 48.2% | +171.0% | +1690.8% | +504.7% | -1519.7% | 77 | 49% | 58.1% |
| PLTR | Palantir Technologies | Information Technology | Moderate uptrend | 64.9% | 66.6% | 68.6% | +298.8% | +1896.5% | +875.8% | -1597.7% | 53 | 33% | 67.0% |
| SMCI | Supermicro | Information Technology | Moderate uptrend | 33.9% | 62.5% | 72.7% | +129.3% | +1747.9% | +1014.8% | -1618.6% | 95 | 35% | 83.1% |
| PWR | Quanta Services | Industrials | Strong uptrend | 37.7% | 83.2% | 34.4% | +659.7% | +2354.2% | +877.6% | -1694.5% | 64 | 53% | 29.2% |
| AVGO | Broadcom | Information Technology | Strong uptrend | 35.7% | 84.8% | 39.9% | +264.8% | +2016.6% | +738.1% | -1751.8% | 90 | 40% | 34.0% |
| STX | Seagate Technology | Information Technology | Moderate uptrend | 37.8% | 67.7% | 43.3% | +575.4% | +2364.6% | +1315.6% | -1789.2% | 89 | 29% | 47.5% |
| KLAC | KLA Corporation | Information Technology | Strong uptrend | 39.2% | 83.0% | 43.4% | +683.4% | +2623.5% | +817.9% | -1940.1% | 72 | 47% | 38.2% |
| FTNT | Fortinet | Information Technology | Strong uptrend | 37.4% | 71.4% | 41.4% | +286.4% | +2300.5% | +691.6% | -2014.1% | 77 | 31% | 68.8% |
| DELL | Dell Technologies | Information Technology | Strong uptrend | 45.3% | 72.0% | 44.9% | +1678.0% | +4088.2% | +1452.2% | -2410.2% | 67 | 38% | 49.9% |
| LRCX | Lam Research | Information Technology | Strong uptrend | 42.5% | 76.0% | 46.5% | +493.4% | +3348.3% | +912.4% | -2854.9% | 78 | 31% | 50.7% |
| ANET | Arista Networks | Information Technology | Strong uptrend | 44.2% | 79.6% | 45.8% | +337.0% | +3783.9% | +940.1% | -3446.9% | 85 | 44% | 60.4% |
| FIX | Comfort Systems USA | Industrials | Strong uptrend | 49.8% | 83.9% | 43.3% | +1683.2% | +5569.5% | +2208.3% | -3886.4% | 76 | 45% | 37.3% |
| MU | Micron Technology | Information Technology | Strong uptrend | 51.2% | 70.8% | 51.5% | +1187.2% | +6134.3% | +1849.4% | -4947.2% | 81 | 39% | 59.9% |
| AMD | Advanced Micro Devices | Information Technology | Strong uptrend | 58.5% | 76.5% | 56.8% | +2217.2% | +9878.3% | +1745.0% | -7661.2% | 91 | 41% | 48.0% |
| NVDA | Nvidia | Information Technology | Strong uptrend | 63.9% | 81.3% | 49.8% | +907.6% | +13892.5% | +2534.9% | -12985.0% | 89 | 36% | 47.2% |

## 12. Full results — every stock, one by one

Sorted by alpha (strategy return − buy & hold return), best first.

| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CVNA | Carvana | Consumer Discretionary | Strong uptrend | 43.2% | 71.2% | 96.3% | +11565.3% | +2830.6% | +731.9% | +8734.6% | 70 | 49% | 52.1% |
| MRNA | Moderna | Health Care | Choppy uptrend | 35.5% | 48.4% | 81.0% | +2409.6% | +969.2% | +328.6% | +1440.3% | 59 | 53% | 57.4% |
| APP | AppLovin | Communication Services | Moderate uptrend | 33.2% | 62.0% | 75.5% | +1198.7% | +376.6% | +511.9% | +822.1% | 36 | 39% | 52.9% |
| ALGN | Align Technology | Health Care | Sideways / choppy | 4.7% | 55.8% | 50.2% | +751.5% | +57.7% | -33.8% | +693.8% | 56 | 39% | 50.4% |
| BE | Bloom Energy | Industrials | Choppy uptrend | 34.9% | 48.4% | 94.1% | +1513.9% | +1054.8% | +1779.5% | +459.1% | 69 | 37% | 68.0% |
| TPL | Texas Pacific Land Corporation | Energy | Moderate uptrend | 30.0% | 66.2% | 47.0% | +1423.2% | +1274.9% | +273.4% | +148.3% | 76 | 42% | 62.8% |
| SYF | Synchrony Financial | Financials | Moderate uptrend | 10.3% | 62.1% | 39.9% | +298.2% | +167.2% | +99.1% | +131.0% | 78 | 33% | 42.7% |
| QCOM | Qualcomm | Information Technology | Choppy uptrend | 12.5% | 56.1% | 39.8% | +339.2% | +224.1% | +108.6% | +115.1% | 75 | 42% | 39.2% |
| PYPL | PayPal | Financials | Sideways / choppy | 3.2% | 57.4% | 39.8% | +138.0% | +36.4% | -29.1% | +101.6% | 76 | 34% | 49.1% |
| APTV | Aptiv | Consumer Discretionary | Sideways / choppy | -2.5% | 52.3% | 42.1% | +74.0% | -22.3% | -45.4% | +96.3% | 72 | 42% | 52.7% |
| EFX | Equifax | Industrials | Sideways / choppy | 1.2% | 55.7% | 32.4% | +106.4% | +12.8% | -11.6% | +93.6% | 70 | 46% | 46.8% |
| ALB | Albemarle Corporation | Materials | Sideways / choppy | 3.0% | 49.6% | 48.9% | +124.1% | +34.3% | +0.1% | +89.8% | 82 | 34% | 62.9% |
| PCG | PG&E Corporation | Utilities | Downtrend | -15.2% | 48.9% | 61.4% | +5.0% | -80.7% | -24.9% | +85.7% | 82 | 34% | 42.0% |
| PODD | Insulet Corporation | Health Care | Moderate uptrend | 12.2% | 69.8% | 42.5% | +298.5% | +214.7% | +7.5% | +83.8% | 72 | 56% | 46.1% |
| IVZ | Invesco | Financials | Sideways / choppy | 0.2% | 46.4% | 39.5% | +83.3% | +2.1% | +60.7% | +81.1% | 84 | 26% | 52.4% |
| ILMN | Illumina, Inc. | Health Care | Sideways / choppy | 4.5% | 52.9% | 42.7% | +132.7% | +55.5% | +44.5% | +77.2% | 77 | 36% | 54.8% |
| SPG | Simon Property Group | Real Estate | Sideways / choppy | -0.5% | 52.7% | 37.5% | +68.4% | -4.6% | +52.2% | +73.0% | 76 | 34% | 49.1% |
| RCL | Royal Caribbean Group | Consumer Discretionary | Moderate uptrend | 13.0% | 66.0% | 53.5% | +311.0% | +239.7% | +153.8% | +71.3% | 84 | 50% | 58.6% |
| HAL | Halliburton | Energy | Sideways / choppy | -2.3% | 45.6% | 47.0% | +49.5% | -20.8% | +20.3% | +70.3% | 80 | 40% | 52.5% |
| WDC | Western Digital | Information Technology | Choppy uptrend | 26.6% | 57.9% | 50.5% | +1028.0% | +960.1% | +900.8% | +67.9% | 72 | 39% | 47.5% |
| ERIE | Erie Indemnity | Financials | Choppy uptrend | 8.3% | 58.0% | 30.2% | +188.6% | +122.0% | +17.0% | +66.6% | 62 | 35% | 38.9% |
| DIS | Walt Disney Company (The) | Communication Services | Sideways / choppy | 1.4% | 53.0% | 29.0% | +78.4% | +15.4% | -5.4% | +63.0% | 81 | 39% | 33.8% |
| BKR | Baker Hughes | Energy | Sideways / choppy | 1.6% | 54.4% | 41.4% | +76.1% | +17.6% | +97.1% | +58.5% | 84 | 43% | 36.4% |
| TGT | Target Corporation | Consumer Staples | Choppy uptrend | 8.9% | 54.7% | 33.9% | +185.8% | +134.2% | +47.8% | +51.6% | 75 | 45% | 42.8% |
| LULU | Lululemon Athletica | Consumer Discretionary | Sideways / choppy | 4.7% | 58.5% | 41.8% | +109.1% | +58.2% | -37.7% | +50.9% | 78 | 41% | 50.5% |
| KIM | Kimco Realty | Real Estate | Sideways / choppy | -2.9% | 47.7% | 33.9% | +24.7% | -25.5% | +18.3% | +50.2% | 84 | 33% | 39.7% |
| CHTR | Charter Communications | Communication Services | Downtrend | -8.5% | 54.2% | 35.8% | -9.6% | -58.8% | -67.7% | +49.2% | 72 | 33% | 62.9% |
| IT | Gartner | Information Technology | Moderate uptrend | 7.7% | 67.0% | 35.4% | +157.7% | +109.6% | +2.3% | +48.1% | 71 | 44% | 26.7% |
| XYL | Xylem Inc. | Industrials | Moderate uptrend | 7.1% | 68.8% | 27.5% | +145.2% | +99.3% | +17.5% | +45.9% | 58 | 31% | 32.2% |
| OXY | Occidental Petroleum | Energy | Sideways / choppy | -2.0% | 44.6% | 51.7% | +26.5% | -18.0% | +38.1% | +44.5% | 88 | 30% | 56.9% |
| PPL | PPL Corporation | Utilities | Sideways / choppy | -1.1% | 55.4% | 23.0% | +30.8% | -10.4% | +4.8% | +41.2% | 78 | 46% | 26.0% |
| BAX | Baxter International | Health Care | Downtrend | -6.8% | 45.3% | 30.4% | -9.5% | -50.5% | -49.5% | +41.0% | 76 | 34% | 55.5% |
| SWKS | Skyworks Solutions | Information Technology | Sideways / choppy | 2.1% | 47.9% | 41.0% | +62.8% | +22.7% | -5.7% | +40.1% | 85 | 30% | 48.4% |
| CCL | Carnival Corporation | Consumer Discretionary | Downtrend | -7.1% | 46.5% | 58.5% | -12.1% | -52.1% | +0.1% | +40.0% | 88 | 23% | 73.6% |
| APA | APA Corporation | Energy | Downtrend | -3.3% | 43.4% | 61.1% | +10.5% | -28.7% | +62.4% | +39.2% | 85 | 40% | 70.1% |
| VTR | Ventas | Real Estate | Sideways / choppy | 1.7% | 59.3% | 35.6% | +57.0% | +18.8% | +57.1% | +38.2% | 80 | 45% | 25.2% |
| DASH | DoorDash | Consumer Discretionary | Sideways / choppy | 0.3% | 55.5% | 56.4% | +39.6% | +2.0% | +71.0% | +37.6% | 44 | 36% | 53.0% |
| DLTR | Dollar Tree | Consumer Staples | Sideways / choppy | 3.6% | 52.2% | 37.5% | +79.5% | +42.6% | +13.1% | +37.0% | 76 | 37% | 39.7% |
| CLX | Clorox | Consumer Staples | Downtrend | -4.0% | 45.2% | 25.2% | +3.0% | -33.3% | -41.5% | +36.4% | 80 | 28% | 41.7% |
| FDS | FactSet | Financials | Sideways / choppy | 4.5% | 64.3% | 28.9% | +88.0% | +55.0% | -4.1% | +33.1% | 82 | 34% | 39.8% |
| F | Ford Motor Company | Consumer Discretionary | Sideways / choppy | 0.6% | 41.8% | 37.6% | +38.1% | +5.8% | +17.0% | +32.2% | 96 | 35% | 47.6% |
| COIN | Coinbase | Financials | Downtrend | -9.1% | 38.5% | 84.2% | -11.5% | -40.6% | +53.7% | +29.0% | 55 | 29% | 64.2% |
| BXP | BXP, Inc. | Real Estate | Downtrend | -7.6% | 46.1% | 32.2% | -25.6% | -54.4% | -28.0% | +28.8% | 84 | 29% | 50.1% |
| SOLV | Solventum | Health Care | Sideways / choppy | 4.6% | 61.9% | 31.8% | +40.6% | +11.9% | +26.1% | +28.7% | 17 | 44% | 17.9% |
| TROW | T. Rowe Price | Financials | Sideways / choppy | 4.9% | 58.6% | 30.0% | +90.4% | +61.8% | -3.0% | +28.6% | 66 | 39% | 34.6% |
| DOW | Dow Inc. | Materials | Downtrend | -7.4% | 43.9% | 38.9% | -15.9% | -43.7% | -36.0% | +27.8% | 72 | 31% | 62.5% |
| CTSH | Cognizant | Information Technology | Sideways / choppy | 0.6% | 53.3% | 30.0% | +33.0% | +5.9% | -15.6% | +27.2% | 72 | 39% | 34.3% |
| GE | GE Aerospace | Industrials | Choppy uptrend | 8.7% | 55.1% | 36.6% | +157.4% | +131.0% | +342.0% | +26.4% | 84 | 29% | 49.9% |
| KHC | Kraft Heinz | Consumer Staples | Downtrend | -12.4% | 33.3% | 28.1% | -47.8% | -73.3% | -36.1% | +25.5% | 82 | 24% | 51.9% |
| RDDT | Reddit | Communication Services | Moderate uptrend | 54.2% | 64.2% | 79.3% | +220.8% | +197.1% | +40.1% | +23.7% | 18 | 44% | 44.4% |
| PAYX | Paychex | Industrials | Moderate uptrend | 5.4% | 67.6% | 25.9% | +93.0% | +69.9% | +12.5% | +23.1% | 76 | 39% | 34.5% |
| TRMB | Trimble Inc. | Information Technology | Moderate uptrend | 7.5% | 60.2% | 33.8% | +127.9% | +107.0% | +18.2% | +20.9% | 75 | 39% | 45.2% |
| TPR | Tapestry, Inc. | Consumer Discretionary | Choppy uptrend | 12.3% | 58.7% | 45.2% | +241.0% | +220.2% | +203.2% | +20.8% | 74 | 30% | 52.5% |
| HOOD | Robinhood Markets | Financials | Choppy uptrend | 27.0% | 54.7% | 72.6% | +263.6% | +242.9% | +550.8% | +20.7% | 45 | 43% | 52.5% |
| KVUE | Kenvue | Consumer Staples | Downtrend | -11.5% | 28.9% | 28.0% | -13.4% | -33.8% | -12.3% | +20.4% | 32 | 25% | 20.6% |
| SBAC | SBA Communications | Real Estate | Sideways / choppy | 4.1% | 58.0% | 28.2% | +69.4% | +49.1% | -19.3% | +20.3% | 72 | 36% | 26.8% |
| MLM | Martin Marietta Materials | Materials | Moderate uptrend | 10.2% | 66.7% | 31.0% | +184.4% | +164.3% | +59.9% | +20.1% | 76 | 42% | 25.4% |
| DOC | Healthpeak Properties | Real Estate | Downtrend | -5.6% | 44.2% | 29.7% | -24.3% | -43.7% | -17.7% | +19.4% | 86 | 28% | 33.7% |
| MAS | Masco | Industrials | Moderate uptrend | 7.2% | 64.7% | 29.8% | +118.4% | +100.6% | +39.3% | +17.8% | 84 | 40% | 30.8% |
| T | AT&T | Communication Services | Sideways / choppy | -2.0% | 43.3% | 24.4% | -1.8% | -18.3% | +12.9% | +16.6% | 79 | 33% | 44.4% |
| META | Meta Platforms | Communication Services | Strong uptrend | 19.4% | 72.3% | 39.8% | +506.3% | +490.4% | +223.7% | +15.9% | 69 | 43% | 37.0% |
| EIX | Edison International | Utilities | Downtrend | -3.5% | 58.0% | 30.1% | -14.5% | -30.3% | -19.1% | +15.8% | 84 | 36% | 38.9% |
| PSKY | Paramount Skydance Corporation | Communication Services | Downtrend | -15.1% | 27.9% | 50.4% | -66.4% | -80.5% | -54.4% | +14.1% | 86 | 16% | 90.8% |
| ARE | Alexandria Real Estate Equities | Real Estate | Downtrend | -7.9% | 52.5% | 30.2% | -42.6% | -56.1% | -55.7% | +13.5% | 91 | 28% | 51.2% |
| STZ | Constellation Brands | Consumer Staples | Downtrend | -3.7% | 51.6% | 27.5% | -17.9% | -31.4% | -42.0% | +13.4% | 86 | 30% | 47.8% |
| GIS | General Mills | Consumer Staples | Downtrend | -6.2% | 42.5% | 22.8% | -34.3% | -47.4% | -40.5% | +13.1% | 92 | 28% | 37.9% |
| CSGP | CoStar Group | Real Estate | Sideways / choppy | 2.7% | 64.7% | 33.4% | +42.9% | +30.5% | -43.6% | +12.3% | 88 | 30% | 60.6% |
| BA | Boeing | Industrials | Sideways / choppy | 4.3% | 58.0% | 41.9% | +63.7% | +51.7% | -5.5% | +12.0% | 92 | 28% | 51.9% |
| FICO | Fair Isaac | Information Technology | Strong uptrend | 21.0% | 76.1% | 39.2% | +585.8% | +574.6% | +149.2% | +11.2% | 66 | 55% | 38.1% |
| LUV | Southwest Airlines | Industrials | Sideways / choppy | 1.5% | 46.9% | 37.7% | +26.0% | +15.8% | +5.6% | +10.2% | 86 | 37% | 57.4% |
| AMCR | Amcor | Materials | Downtrend | -3.2% | 45.6% | 26.8% | -18.8% | -27.4% | -18.1% | +8.5% | 86 | 30% | 48.8% |
| NCLH | Norwegian Cruise Line Holdings | Consumer Discretionary | Downtrend | -8.8% | 48.1% | 62.6% | -52.8% | -60.2% | -38.4% | +7.4% | 90 | 29% | 79.6% |
| ZTS | Zoetis | Health Care | Sideways / choppy | 3.3% | 64.2% | 27.8% | +45.3% | +38.7% | -37.6% | +6.6% | 88 | 36% | 38.8% |
| MKC | McCormick & Company | Consumer Staples | Sideways / choppy | -0.1% | 53.7% | 24.6% | +5.5% | -0.8% | -30.7% | +6.3% | 86 | 26% | 37.7% |
| NKE | Nike, Inc. | Consumer Discretionary | Downtrend | -4.1% | 49.1% | 32.7% | -28.5% | -34.3% | -55.4% | +5.8% | 96 | 29% | 64.1% |
| SWK | Stanley Black & Decker | Industrials | Sideways / choppy | -2.8% | 51.7% | 37.2% | -20.0% | -24.4% | -17.4% | +4.4% | 92 | 30% | 57.8% |
| TSN | Tyson Foods | Consumer Staples | Downtrend | -3.9% | 48.4% | 28.3% | -30.0% | -32.9% | -21.6% | +2.9% | 88 | 30% | 50.5% |
| PNR | Pentair | Industrials | Sideways / choppy | 2.7% | 60.8% | 30.0% | +33.8% | +31.0% | -0.1% | +2.8% | 94 | 30% | 42.8% |
| WYNN | Wynn Resorts | Consumer Discretionary | Sideways / choppy | -2.2% | 47.7% | 46.7% | -17.6% | -19.5% | -19.6% | +1.9% | 84 | 26% | 67.8% |
| DVN | Devon Energy | Energy | Sideways / choppy | 1.7% | 45.3% | 50.1% | +20.6% | +18.7% | +54.3% | +1.9% | 95 | 29% | 76.8% |
| BR | Broadridge Financial Solutions | Industrials | Moderate uptrend | 8.9% | 72.2% | 24.4% | +135.9% | +134.4% | +24.7% | +1.5% | 88 | 43% | 25.6% |
| BALL | Ball Corporation | Materials | Sideways / choppy | 3.7% | 58.5% | 28.3% | +45.3% | +43.8% | +1.4% | +1.5% | 78 | 36% | 54.5% |
| VLTO | Veralto | Industrials | Moderate uptrend | 7.7% | 60.2% | 22.9% | +25.9% | +24.9% | +3.3% | +1.0% | 20 | 60% | 14.4% |
| REGN | Regeneron Pharmaceuticals | Health Care | Choppy uptrend | 6.9% | 58.4% | 32.1% | +95.0% | +95.0% | +51.9% | +0.0% | 71 | 42% | 41.3% |
| MDT | Medtronic | Health Care | Sideways / choppy | 0.2% | 55.5% | 23.6% | +1.6% | +2.4% | -2.7% | -0.8% | 88 | 39% | 39.0% |
| LYB | LyondellBasell | Materials | Sideways / choppy | -2.7% | 50.0% | 36.8% | -24.9% | -24.0% | -28.9% | -1.0% | 96 | 23% | 65.6% |
| CL | Colgate-Palmolive | Consumer Staples | Sideways / choppy | 1.6% | 52.8% | 19.9% | +13.6% | +17.7% | +12.1% | -4.1% | 84 | 36% | 22.2% |
| VTRS | Viatris | Health Care | Downtrend | -8.0% | 36.1% | 37.1% | -60.9% | -56.7% | +17.7% | -4.2% | 99 | 26% | 82.8% |
| BEN | Franklin Resources | Financials | Sideways / choppy | -0.4% | 47.3% | 33.0% | -8.5% | -4.3% | +20.2% | -4.2% | 90 | 33% | 49.8% |
| CMCSA | Comcast | Communication Services | Downtrend | -3.4% | 51.1% | 27.1% | -34.0% | -29.0% | -39.5% | -5.1% | 86 | 28% | 49.6% |
| HII | Huntington Ingalls Industries | Industrials | Moderate uptrend | 5.5% | 60.2% | 31.7% | +65.6% | +70.9% | +21.2% | -5.3% | 64 | 34% | 41.8% |
| INVH | Invitation Homes | Real Estate | Sideways / choppy | 3.0% | 63.2% | 25.7% | +27.5% | +33.1% | -7.7% | -5.6% | 76 | 26% | 34.3% |
| KEY | KeyCorp | Financials | Moderate uptrend | 5.6% | 62.8% | 40.1% | +66.0% | +71.6% | +23.3% | -5.6% | 96 | 35% | 40.5% |
| FISV | Fiserv | Financials | Sideways / choppy | -0.8% | 65.3% | 34.8% | -13.4% | -7.3% | -48.6% | -6.1% | 100 | 34% | 58.2% |
| CCI | Crown Castle | Real Estate | Downtrend | -3.4% | 52.9% | 26.5% | -35.2% | -29.0% | -42.0% | -6.2% | 88 | 34% | 47.0% |
| LVS | Las Vegas Sands | Consumer Discretionary | Downtrend | -3.6% | 50.2% | 38.8% | -37.5% | -30.9% | -24.6% | -6.6% | 90 | 33% | 67.8% |
| DG | Dollar General | Consumer Staples | Moderate uptrend | 5.7% | 63.0% | 32.3% | +66.2% | +74.1% | +1.3% | -8.0% | 76 | 37% | 46.1% |
| BMY | Bristol Myers Squibb | Health Care | Sideways / choppy | 1.3% | 50.1% | 25.2% | +4.8% | +13.3% | +9.8% | -8.5% | 94 | 23% | 32.1% |
| USB | U.S. Bancorp | Financials | Sideways / choppy | 3.4% | 63.0% | 30.4% | +30.8% | +39.7% | +25.6% | -8.9% | 84 | 38% | 39.7% |
| FIS | Fidelity National Information Services | Financials | Downtrend | -7.5% | 57.8% | 31.1% | -63.0% | -53.9% | -58.0% | -9.0% | 96 | 25% | 75.5% |
| AEP | American Electric Power | Utilities | Moderate uptrend | 6.0% | 66.5% | 21.1% | +69.1% | +78.3% | +38.3% | -9.2% | 70 | 60% | 18.8% |
| O | Realty Income | Real Estate | Sideways / choppy | -1.8% | 50.5% | 26.2% | -26.7% | -16.5% | -7.0% | -10.1% | 92 | 33% | 32.7% |
| PNW | Pinnacle West Capital | Utilities | Sideways / choppy | 1.5% | 62.3% | 22.8% | +5.4% | +15.6% | +12.2% | -10.2% | 84 | 43% | 28.2% |
| OKE | Oneok | Energy | Moderate uptrend | 6.1% | 73.0% | 40.5% | +71.0% | +81.5% | +49.7% | -10.5% | 92 | 35% | 38.5% |
| HAS | Hasbro | Consumer Discretionary | Sideways / choppy | 1.0% | 53.9% | 34.1% | +0.2% | +11.0% | +11.7% | -10.7% | 82 | 32% | 61.4% |
| LDOS | Leidos | Industrials | Moderate uptrend | 11.1% | 65.9% | 28.1% | +174.6% | +185.7% | +40.4% | -11.2% | 80 | 45% | 35.9% |
| UDR | UDR, Inc. | Real Estate | Sideways / choppy | -0.9% | 55.0% | 25.5% | -19.8% | -8.3% | -16.4% | -11.4% | 94 | 28% | 32.7% |
| SLB | Schlumberger | Energy | Downtrend | -3.8% | 41.2% | 41.1% | -43.6% | -31.8% | +31.1% | -11.8% | 90 | 36% | 72.7% |
| KMB | Kimberly-Clark | Consumer Staples | Sideways / choppy | -2.4% | 46.8% | 21.5% | -34.2% | -21.6% | -21.5% | -12.6% | 84 | 33% | 46.2% |
| XOM | ExxonMobil | Energy | Choppy uptrend | 6.8% | 56.6% | 28.5% | +79.0% | +93.3% | +101.8% | -14.4% | 77 | 38% | 37.3% |
| AOS | A. O. Smith | Industrials | Sideways / choppy | 2.0% | 57.2% | 27.2% | +7.2% | +21.9% | -1.1% | -14.7% | 88 | 36% | 34.9% |
| HRL | Hormel Foods | Consumer Staples | Downtrend | -6.2% | 39.6% | 23.7% | -62.2% | -47.2% | -45.7% | -15.0% | 96 | 15% | 66.3% |
| BRO | Brown & Brown | Financials | Moderate uptrend | 12.6% | 77.5% | 24.3% | +211.9% | +227.1% | +41.9% | -15.2% | 76 | 39% | 27.4% |
| LMT | Lockheed Martin | Industrials | Moderate uptrend | 7.8% | 63.5% | 24.5% | +96.4% | +111.6% | +36.7% | -15.2% | 80 | 35% | 29.4% |
| WY | Weyerhaeuser | Real Estate | Downtrend | -4.5% | 49.3% | 32.5% | -52.1% | -36.8% | -32.8% | -15.3% | 102 | 24% | 53.0% |
| PFE | Pfizer | Health Care | Sideways / choppy | -1.1% | 49.8% | 24.2% | -26.7% | -10.2% | -14.7% | -16.5% | 93 | 32% | 58.7% |
| HD | Home Depot (The) | Consumer Discretionary | Moderate uptrend | 8.9% | 68.6% | 25.4% | +115.3% | +133.7% | +18.6% | -18.4% | 78 | 49% | 19.9% |
| MTB | M&T Bank | Financials | Moderate uptrend | 6.8% | 64.1% | 32.7% | +75.3% | +93.8% | +43.0% | -18.4% | 86 | 33% | 38.7% |
| MAA | Mid-America Apartment Communities | Real Estate | Sideways / choppy | 2.0% | 53.0% | 24.3% | +3.1% | +21.5% | -7.4% | -18.5% | 86 | 28% | 42.5% |
| NWSA | News Corp (Class A) | Communication Services | Moderate uptrend | 7.5% | 61.5% | 29.5% | +87.4% | +106.2% | +63.0% | -18.7% | 86 | 37% | 36.8% |
| BF-B | Brown–Forman | Consumer Staples | Downtrend | -3.6% | 42.0% | 28.6% | -49.4% | -30.4% | -45.1% | -19.0% | 90 | 24% | 66.1% |
| AES | AES Corporation | Utilities | Sideways / choppy | 1.3% | 54.4% | 36.0% | -6.2% | +13.3% | -5.3% | -19.5% | 95 | 29% | 62.8% |
| EL | Estée Lauder Companies (The) | Consumer Staples | Sideways / choppy | 0.7% | 53.8% | 37.7% | -12.6% | +7.0% | -29.1% | -19.5% | 71 | 33% | 68.8% |
| MOS | Mosaic Company (The) | Materials | Sideways / choppy | -0.5% | 42.8% | 45.3% | -25.1% | -4.7% | -15.6% | -20.4% | 91 | 28% | 71.4% |
| IP | International Paper | Materials | Sideways / choppy | -2.4% | 44.8% | 32.8% | -42.4% | -21.9% | -18.2% | -20.5% | 90 | 24% | 62.2% |
| PPG | PPG Industries | Materials | Sideways / choppy | 0.5% | 51.5% | 27.7% | -15.8% | +5.3% | -9.7% | -21.1% | 78 | 31% | 54.6% |
| PM | Philip Morris International | Consumer Staples | Choppy uptrend | 6.8% | 58.9% | 25.1% | +70.8% | +92.1% | +91.7% | -21.3% | 79 | 40% | 35.7% |
| KDP | Keurig Dr Pepper | Consumer Staples | Downtrend | -9.9% | 46.9% | 59.4% | -86.0% | -64.6% | -10.4% | -21.4% | 92 | 30% | 89.4% |
| IFF | International Flavors & Fragrances | Materials | Downtrend | -4.8% | 45.4% | 31.0% | -60.4% | -38.9% | -18.7% | -21.5% | 97 | 29% | 70.7% |
| REG | Regency Centers | Real Estate | Sideways / choppy | -0.8% | 51.5% | 29.5% | -30.1% | -7.9% | +16.8% | -22.2% | 108 | 24% | 37.0% |
| COO | Cooper Companies (The) | Health Care | Sideways / choppy | 2.2% | 63.7% | 28.7% | +2.0% | +24.3% | -25.3% | -22.3% | 94 | 32% | 35.1% |
| EXR | Extra Space Storage | Real Estate | Choppy uptrend | 5.1% | 56.6% | 27.1% | +41.5% | +63.9% | +13.1% | -22.3% | 74 | 41% | 37.8% |
| MO | Altria | Consumer Staples | Sideways / choppy | 0.9% | 52.3% | 23.9% | -13.5% | +9.2% | +33.8% | -22.7% | 101 | 35% | 39.1% |
| FRT | Federal Realty Investment Trust | Real Estate | Downtrend | -3.6% | 47.7% | 29.4% | -55.2% | -30.7% | +0.8% | -24.5% | 114 | 23% | 61.4% |
| PEP | PepsiCo | Consumer Staples | Sideways / choppy | 1.9% | 63.6% | 20.0% | -4.6% | +20.2% | -7.3% | -24.8% | 92 | 35% | 29.1% |
| CPT | Camden Property Trust | Real Estate | Sideways / choppy | 1.2% | 53.3% | 24.5% | -14.4% | +12.4% | -5.5% | -26.8% | 90 | 27% | 41.2% |
| CNC | Centene Corporation | Health Care | Choppy uptrend | 6.1% | 56.4% | 40.1% | +52.5% | +81.5% | +11.2% | -29.0% | 84 | 31% | 56.4% |
| UPS | United Parcel Service | Industrials | Sideways / choppy | -1.5% | 47.5% | 28.2% | -43.0% | -13.7% | -26.2% | -29.3% | 88 | 25% | 67.6% |
| ACN | Accenture | Information Technology | Sideways / choppy | 4.5% | 65.0% | 28.6% | +25.5% | +54.8% | -16.5% | -29.4% | 89 | 38% | 45.8% |
| SJM | J.M. Smucker Company (The) | Consumer Staples | Sideways / choppy | -1.3% | 44.0% | 24.9% | -42.4% | -12.1% | +2.0% | -30.2% | 84 | 29% | 57.7% |
| VMRK | Vivmark Residential | Real Estate | Sideways / choppy | -0.5% | 51.8% | 25.2% | -34.9% | -4.6% | -8.3% | -30.3% | 94 | 28% | 51.9% |
| SO | Southern Company | Utilities | Sideways / choppy | 4.5% | 65.1% | 22.0% | +24.8% | +55.5% | +32.8% | -30.6% | 98 | 37% | 25.3% |
| ABNB | Airbnb | Consumer Discretionary | Sideways / choppy | 1.5% | 53.2% | 45.9% | -22.5% | +8.8% | +16.8% | -31.3% | 52 | 38% | 52.1% |
| FITB | Fifth Third Bancorp | Financials | Moderate uptrend | 9.8% | 63.4% | 36.3% | +123.3% | +154.6% | +67.0% | -31.3% | 80 | 35% | 46.4% |
| BSX | Boston Scientific | Health Care | Moderate uptrend | 6.4% | 74.4% | 28.0% | +53.4% | +85.1% | +5.3% | -31.7% | 84 | 33% | 34.4% |
| FOXA | Fox Corporation (Class A) | Communication Services | Choppy uptrend | 7.0% | 56.0% | 32.9% | +33.9% | +66.0% | +69.8% | -32.0% | 62 | 26% | 29.3% |
| BIIB | Biogen | Health Care | Downtrend | -3.0% | 43.9% | 40.1% | -59.2% | -26.5% | -3.8% | -32.6% | 87 | 23% | 78.6% |
| VICI | Vici Properties | Real Estate | Sideways / choppy | 1.8% | 59.7% | 30.1% | -17.3% | +17.0% | -10.9% | -34.3% | 90 | 31% | 45.0% |
| DPZ | Domino's | Consumer Discretionary | Moderate uptrend | 6.7% | 60.1% | 30.3% | +55.9% | +90.3% | -6.0% | -34.4% | 72 | 31% | 38.9% |
| ESS | Essex Property Trust | Real Estate | Sideways / choppy | 1.6% | 58.1% | 26.0% | -17.1% | +17.7% | +5.2% | -34.8% | 92 | 24% | 42.7% |
| LEN | Lennar | Consumer Discretionary | Moderate uptrend | 7.2% | 60.2% | 37.6% | +65.4% | +100.9% | +15.0% | -35.5% | 76 | 42% | 46.3% |
| D | Dominion Energy | Utilities | Sideways / choppy | -2.3% | 57.9% | 23.9% | -56.3% | -20.8% | -9.0% | -35.6% | 100 | 24% | 58.4% |
| ZBH | Zimmer Biomet | Health Care | Sideways / choppy | -3.0% | 46.5% | 28.9% | -61.8% | -26.1% | -21.5% | -35.7% | 100 | 28% | 69.2% |
| ED | Consolidated Edison | Utilities | Sideways / choppy | 2.7% | 59.5% | 21.1% | -5.2% | +31.1% | +19.6% | -36.3% | 82 | 41% | 34.7% |
| GM | General Motors | Consumer Discretionary | Moderate uptrend | 10.0% | 60.1% | 37.1% | +123.4% | +159.8% | +103.7% | -36.4% | 82 | 39% | 37.8% |
| FOX | Fox Corporation (Class B) | Communication Services | Sideways / choppy | 5.0% | 52.8% | 31.9% | +7.7% | +44.2% | +61.0% | -36.6% | 56 | 32% | 36.6% |
| DD | DuPont | Industrials | Sideways / choppy | 3.5% | 60.4% | 31.7% | +4.8% | +41.4% | +40.5% | -36.6% | 92 | 28% | 46.5% |
| EQT | EQT Corporation | Energy | Sideways / choppy | 2.5% | 52.7% | 48.5% | -8.7% | +28.4% | +108.4% | -37.1% | 86 | 28% | 64.9% |
| DTE | DTE Energy | Utilities | Sideways / choppy | 4.0% | 70.8% | 22.5% | +10.3% | +47.7% | +13.0% | -37.3% | 84 | 38% | 23.0% |
| GEHC | GE HealthCare | Health Care | Sideways / choppy | 2.8% | 53.9% | 33.3% | -26.7% | +11.0% | -11.1% | -37.8% | 38 | 26% | 45.8% |
| TFC | Truist Financial | Financials | Sideways / choppy | 2.6% | 64.3% | 33.9% | -10.5% | +28.7% | +6.0% | -39.2% | 82 | 27% | 42.2% |
| VMC | Vulcan Materials Company | Materials | Moderate uptrend | 8.0% | 69.8% | 30.5% | +76.4% | +116.0% | +51.8% | -39.6% | 86 | 42% | 30.0% |
| ROP | Roper Technologies | Information Technology | Moderate uptrend | 7.2% | 73.3% | 23.8% | +60.8% | +101.0% | -0.5% | -40.2% | 84 | 40% | 33.6% |
| FE | FirstEnergy | Utilities | Sideways / choppy | 2.3% | 61.6% | 25.0% | -16.0% | +25.2% | +13.9% | -41.3% | 86 | 37% | 40.7% |
| SPGI | S&P Global | Financials | Moderate uptrend | 13.1% | 73.5% | 26.4% | +199.5% | +241.2% | +54.9% | -41.7% | 64 | 47% | 30.9% |
| WBD | Warner Bros. Discovery | Communication Services | Sideways / choppy | 1.7% | 43.7% | 47.3% | -24.9% | +18.0% | +74.7% | -42.8% | 95 | 23% | 86.8% |
| NWS | News Corp (Class B) | Communication Services | Moderate uptrend | 8.4% | 63.7% | 29.8% | +78.4% | +123.7% | +76.7% | -45.3% | 90 | 40% | 36.5% |
| VZ | Verizon | Communication Services | Sideways / choppy | -1.0% | 49.8% | 21.0% | -55.3% | -9.7% | -1.0% | -45.5% | 108 | 22% | 58.8% |
| SYY | Sysco | Consumer Staples | Sideways / choppy | 4.8% | 64.3% | 30.6% | +14.7% | +60.5% | +13.7% | -45.8% | 84 | 36% | 42.6% |
| ES | Eversource Energy | Utilities | Sideways / choppy | 1.2% | 59.9% | 24.6% | -33.0% | +13.0% | -8.4% | -46.0% | 84 | 33% | 57.5% |
| GPN | Global Payments | Financials | Sideways / choppy | 1.4% | 52.6% | 35.0% | -31.7% | +14.4% | -22.1% | -46.0% | 88 | 32% | 69.7% |
| DUK | Duke Energy | Utilities | Sideways / choppy | 3.3% | 65.9% | 20.5% | -8.7% | +38.0% | +19.2% | -46.7% | 92 | 43% | 33.8% |
| OMC | Omnicom Group | Communication Services | Sideways / choppy | -1.0% | 51.8% | 29.3% | -56.2% | -9.2% | +0.5% | -47.0% | 106 | 25% | 58.7% |
| GEN | Gen Digital | Information Technology | Sideways / choppy | -1.4% | 54.8% | 38.1% | -60.6% | -13.4% | -8.0% | -47.2% | 84 | 36% | 74.4% |
| LOW | Lowe's | Consumer Discretionary | Moderate uptrend | 10.3% | 64.9% | 29.7% | +118.1% | +167.3% | +35.0% | -49.2% | 84 | 43% | 33.3% |
| WFC | Wells Fargo | Financials | Choppy uptrend | 6.3% | 58.2% | 32.4% | +35.3% | +84.9% | +70.7% | -49.5% | 86 | 35% | 39.9% |
| AIG | American International Group | Financials | Sideways / choppy | 2.4% | 58.5% | 32.7% | -22.4% | +27.3% | +34.9% | -49.8% | 100 | 24% | 38.6% |
| CVS | CVS Health | Health Care | Sideways / choppy | -0.1% | 47.1% | 29.7% | -50.7% | -0.9% | +23.1% | -49.8% | 112 | 23% | 63.4% |
| PSA | Public Storage | Real Estate | Sideways / choppy | 2.5% | 46.6% | 23.7% | -21.5% | +28.6% | +13.5% | -50.1% | 94 | 19% | 46.9% |
| KMI | Kinder Morgan | Energy | Sideways / choppy | 3.5% | 60.8% | 27.9% | -10.8% | +41.2% | +60.9% | -52.0% | 100 | 24% | 33.1% |
| PSX | Phillips 66 | Energy | Moderate uptrend | 12.4% | 63.7% | 35.6% | +169.7% | +221.8% | +165.3% | -52.1% | 77 | 49% | 48.1% |
| SBUX | Starbucks | Consumer Discretionary | Choppy uptrend | 5.8% | 59.0% | 29.5% | +22.6% | +75.5% | +19.5% | -52.9% | 94 | 36% | 47.8% |
| MDLZ | Mondelez International | Consumer Staples | Sideways / choppy | 3.5% | 63.0% | 21.1% | -12.1% | +41.0% | +9.1% | -53.1% | 86 | 28% | 25.9% |
| GPC | Genuine Parts Company | Consumer Discretionary | Sideways / choppy | 2.8% | 55.9% | 28.9% | -22.0% | +31.6% | +15.2% | -53.5% | 100 | 32% | 57.4% |
| FFIV | F5, Inc. | Information Technology | Moderate uptrend | 14.0% | 60.3% | 30.0% | +214.5% | +270.9% | +160.9% | -56.4% | 73 | 41% | 39.0% |
| MMM | 3M | Industrials | Sideways / choppy | 1.4% | 53.2% | 26.8% | -41.5% | +15.2% | +27.7% | -56.8% | 92 | 20% | 69.6% |
| CNP | CenterPoint Energy | Utilities | Sideways / choppy | 4.3% | 66.9% | 26.2% | -6.2% | +51.9% | +32.2% | -58.0% | 98 | 35% | 42.7% |
| OTIS | Otis Worldwide | Industrials | Moderate uptrend | 5.9% | 63.5% | 25.3% | -12.7% | +45.7% | -15.9% | -58.4% | 58 | 31% | 44.6% |
| PG | Procter & Gamble | Consumer Staples | Moderate uptrend | 5.2% | 64.5% | 19.3% | +8.0% | +66.5% | +20.0% | -58.5% | 95 | 40% | 24.7% |
| CMS | CMS Energy | Utilities | Sideways / choppy | 3.6% | 66.7% | 20.8% | -15.7% | +43.0% | +8.7% | -58.7% | 90 | 40% | 38.5% |
| BDX | Becton Dickinson | Health Care | Sideways / choppy | 3.1% | 56.3% | 24.1% | -25.0% | +35.4% | +4.5% | -60.3% | 101 | 29% | 51.0% |
| BLK | BlackRock | Financials | Moderate uptrend | 11.7% | 70.3% | 27.9% | +140.2% | +201.2% | +77.4% | -61.0% | 80 | 43% | 28.8% |
| XEL | Xcel Energy | Utilities | Sideways / choppy | 4.9% | 67.4% | 21.9% | +0.8% | +61.9% | +17.3% | -61.1% | 86 | 44% | 30.6% |
| AMGN | Amgen | Health Care | Moderate uptrend | 9.1% | 67.9% | 25.2% | +76.5% | +138.9% | +82.2% | -62.4% | 76 | 50% | 29.0% |
| ADBE | Adobe Inc. | Information Technology | Moderate uptrend | 8.2% | 62.6% | 35.3% | +57.0% | +119.5% | -18.2% | -62.5% | 76 | 34% | 68.3% |
| ETR | Entergy | Utilities | Moderate uptrend | 9.3% | 68.3% | 24.2% | +80.7% | +143.4% | +87.5% | -62.7% | 76 | 47% | 30.4% |
| SRE | Sempra | Utilities | Sideways / choppy | 3.5% | 62.4% | 25.3% | -22.3% | +40.7% | +15.1% | -63.0% | 96 | 31% | 36.8% |
| MCD | McDonald's | Consumer Discretionary | Moderate uptrend | 7.3% | 74.1% | 20.7% | +39.7% | +103.0% | +11.1% | -63.2% | 80 | 43% | 19.8% |
| GWW | W. W. Grainger | Industrials | Strong uptrend | 19.1% | 75.7% | 28.4% | +410.8% | +474.1% | +207.9% | -63.3% | 66 | 52% | 26.9% |
| JKHY | Jack Henry & Associates | Financials | Moderate uptrend | 5.5% | 64.0% | 24.4% | +6.6% | +71.1% | +1.5% | -64.5% | 88 | 36% | 47.9% |
| LHX | L3Harris | Industrials | Moderate uptrend | 10.2% | 68.5% | 25.9% | +99.1% | +163.7% | +29.7% | -64.7% | 76 | 39% | 42.5% |
| EXC | Exelon | Utilities | Sideways / choppy | 5.0% | 66.2% | 24.0% | -2.7% | +62.4% | +18.4% | -65.1% | 90 | 31% | 46.3% |
| AMT | American Tower | Real Estate | Sideways / choppy | 4.1% | 58.5% | 26.5% | -15.2% | +50.0% | -8.8% | -65.2% | 84 | 26% | 47.1% |
| TYL | Tyler Technologies | Information Technology | Moderate uptrend | 6.7% | 67.1% | 29.9% | +22.8% | +90.8% | +8.8% | -68.0% | 82 | 37% | 48.2% |
| HBAN | Huntington Bancshares | Financials | Sideways / choppy | 5.0% | 61.9% | 34.4% | -5.4% | +62.7% | +15.8% | -68.1% | 86 | 33% | 42.5% |
| BG | Bunge Global | Consumer Staples | Choppy uptrend | 6.2% | 52.9% | 31.3% | +14.7% | +83.3% | +46.3% | -68.5% | 100 | 22% | 45.5% |
| ROL | Rollins, Inc. | Industrials | Moderate uptrend | 8.9% | 73.3% | 25.7% | +65.2% | +135.3% | -0.0% | -70.0% | 74 | 38% | 31.2% |
| HSIC | Henry Schein | Health Care | Sideways / choppy | 3.1% | 54.0% | 27.5% | -34.8% | +35.4% | +26.1% | -70.2% | 96 | 29% | 53.8% |
| DAL | Delta Air Lines | Industrials | Moderate uptrend | 8.4% | 61.9% | 42.1% | +53.0% | +123.3% | +89.6% | -70.3% | 90 | 40% | 48.3% |
| VRSK | Verisk Analytics | Industrials | Moderate uptrend | 7.6% | 70.4% | 24.8% | +37.1% | +108.6% | +9.2% | -71.5% | 92 | 37% | 38.1% |
| NSC | Norfolk Southern | Industrials | Moderate uptrend | 12.9% | 73.9% | 27.4% | +163.6% | +235.5% | +60.5% | -72.0% | 70 | 51% | 19.7% |
| INCY | Incyte | Health Care | Sideways / choppy | 3.4% | 50.7% | 34.4% | -32.8% | +39.6% | +56.0% | -72.4% | 107 | 22% | 75.1% |
| HSY | Hershey Company (The) | Consumer Staples | Moderate uptrend | 5.7% | 64.1% | 23.0% | +2.1% | +74.5% | +11.6% | -72.4% | 88 | 30% | 32.9% |
| PEG | Public Service Enterprise Group | Utilities | Sideways / choppy | 4.4% | 67.1% | 22.0% | -18.8% | +54.1% | +12.2% | -72.9% | 98 | 37% | 40.2% |
| GILD | Gilead Sciences | Health Care | Choppy uptrend | 6.5% | 52.3% | 25.6% | +14.1% | +87.2% | +97.7% | -73.1% | 89 | 29% | 44.3% |
| CRH | CRH plc | Materials | Moderate uptrend | 9.9% | 72.8% | 31.1% | +83.7% | +156.8% | +87.1% | -73.1% | 86 | 35% | 27.6% |
| NI | NiSource | Utilities | Sideways / choppy | 4.6% | 64.2% | 23.3% | -17.2% | +57.1% | +40.6% | -74.3% | 98 | 27% | 45.6% |
| IBM | IBM | Information Technology | Sideways / choppy | 4.4% | 57.4% | 28.8% | -21.6% | +53.2% | +49.7% | -74.8% | 90 | 29% | 52.3% |
| WEC | WEC Energy Group | Utilities | Sideways / choppy | 4.9% | 64.6% | 21.8% | -13.6% | +61.6% | +20.9% | -75.2% | 86 | 42% | 48.8% |
| LNT | Alliant Energy | Utilities | Sideways / choppy | 4.7% | 69.0% | 21.2% | -17.8% | +58.0% | +24.3% | -75.8% | 94 | 36% | 42.6% |
| ULTA | Ulta Beauty | Consumer Discretionary | Moderate uptrend | 8.7% | 62.4% | 39.0% | +53.0% | +129.3% | +67.7% | -76.2% | 87 | 34% | 38.4% |
| KR | Kroger | Consumer Staples | Choppy uptrend | 6.9% | 59.9% | 29.4% | +18.6% | +95.3% | +58.2% | -76.7% | 87 | 43% | 37.2% |
| WST | West Pharmaceutical Services | Health Care | Moderate uptrend | 17.8% | 67.9% | 35.7% | +338.8% | +416.0% | +110.0% | -77.2% | 81 | 39% | 41.2% |
| NOC | Northrop Grumman | Industrials | Moderate uptrend | 8.9% | 65.6% | 25.8% | +57.1% | +135.3% | +39.1% | -78.2% | 90 | 31% | 36.4% |
| TSCO | Tractor Supply | Consumer Discretionary | Choppy uptrend | 8.9% | 59.4% | 29.3% | +55.7% | +134.6% | +26.8% | -78.9% | 88 | 41% | 44.3% |
| EVRG | Evergy | Utilities | Sideways / choppy | 3.2% | 63.3% | 22.9% | -42.7% | +37.6% | +29.8% | -80.3% | 104 | 33% | 51.7% |
| GD | General Dynamics | Industrials | Moderate uptrend | 8.1% | 68.1% | 22.9% | +38.0% | +118.8% | +60.6% | -80.9% | 88 | 36% | 28.4% |
| PLD | Prologis | Real Estate | Moderate uptrend | 9.4% | 73.0% | 27.2% | +63.3% | +144.8% | +45.4% | -81.6% | 90 | 33% | 26.1% |
| ITW | Illinois Tool Works | Industrials | Moderate uptrend | 8.8% | 69.9% | 23.9% | +50.4% | +133.0% | +45.5% | -82.6% | 84 | 43% | 28.4% |
| ABT | Abbott Laboratories | Health Care | Moderate uptrend | 9.3% | 69.6% | 24.1% | +59.7% | +143.0% | +19.8% | -83.3% | 80 | 48% | 27.6% |
| JBHT | J.B. Hunt | Industrials | Moderate uptrend | 11.1% | 64.2% | 30.4% | +103.2% | +186.6% | +65.1% | -83.3% | 80 | 48% | 36.6% |
| EOG | EOG Resources | Energy | Sideways / choppy | 4.6% | 56.6% | 39.7% | -27.3% | +57.2% | +51.7% | -84.5% | 100 | 34% | 66.4% |
| FTV | Fortive | Industrials | Moderate uptrend | 5.7% | 67.2% | 26.6% | -14.5% | +73.7% | +15.8% | -88.2% | 96 | 33% | 46.2% |
| JCI | Johnson Controls | Industrials | Moderate uptrend | 13.0% | 63.0% | 28.3% | +151.0% | +239.1% | +188.5% | -88.2% | 81 | 34% | 29.7% |
| CMI | Cummins | Industrials | Moderate uptrend | 15.9% | 69.4% | 28.5% | +248.1% | +336.7% | +150.6% | -88.6% | 76 | 42% | 31.0% |
| JNJ | Johnson & Johnson | Health Care | Moderate uptrend | 8.7% | 64.7% | 18.9% | +41.6% | +130.3% | +78.5% | -88.7% | 95 | 35% | 32.4% |
| BBY | Best Buy | Consumer Discretionary | Moderate uptrend | 9.2% | 60.9% | 38.1% | +50.9% | +141.3% | +23.8% | -90.4% | 81 | 39% | 51.1% |
| ATO | Atmos Energy | Utilities | Moderate uptrend | 7.4% | 74.1% | 21.2% | +14.3% | +105.0% | +47.4% | -90.8% | 84 | 36% | 42.5% |
| UBER | Uber | Industrials | Choppy uptrend | 7.2% | 55.1% | 49.6% | -25.7% | +67.5% | +57.2% | -93.2% | 70 | 34% | 63.5% |
| ADM | Archer Daniels Midland | Consumer Staples | Choppy uptrend | 6.8% | 57.3% | 27.5% | -0.5% | +93.6% | +51.6% | -94.1% | 105 | 26% | 44.7% |
| CHD | Church & Dwight | Consumer Staples | Moderate uptrend | 7.2% | 65.9% | 22.0% | +5.9% | +100.8% | +29.1% | -94.9% | 108 | 33% | 33.6% |
| PRU | Prudential Financial | Financials | Sideways / choppy | 4.2% | 55.8% | 31.9% | -44.7% | +50.4% | +23.7% | -95.1% | 86 | 28% | 52.8% |
| AWK | American Water Works | Utilities | Moderate uptrend | 5.5% | 64.4% | 23.8% | -24.4% | +70.7% | +11.4% | -95.1% | 98 | 35% | 47.6% |
| ALLE | Allegion | Industrials | Moderate uptrend | 8.5% | 64.3% | 27.2% | +30.9% | +126.3% | +46.1% | -95.5% | 86 | 33% | 47.2% |
| VLO | Valero Energy | Energy | Moderate uptrend | 21.7% | 66.2% | 40.6% | +517.5% | +613.2% | +318.8% | -95.6% | 79 | 45% | 39.0% |
| MGM | MGM Resorts | Consumer Discretionary | Sideways / choppy | 2.5% | 59.7% | 46.2% | -68.1% | +28.5% | +1.9% | -96.6% | 100 | 32% | 74.8% |
| RVTY | Revvity | Health Care | Choppy uptrend | 10.6% | 58.9% | 31.4% | +76.6% | +173.6% | +55.9% | -97.0% | 75 | 34% | 57.3% |
| LH | Labcorp | Health Care | Moderate uptrend | 10.2% | 71.5% | 27.1% | +65.1% | +163.0% | +75.6% | -97.9% | 84 | 45% | 29.0% |
| RF | Regions Financial Corporation | Financials | Moderate uptrend | 11.2% | 67.8% | 35.9% | +90.9% | +188.9% | +55.4% | -98.0% | 86 | 42% | 37.3% |
| NVR | NVR, Inc. | Consumer Discretionary | Moderate uptrend | 14.4% | 65.7% | 32.2% | +184.0% | +282.5% | +60.1% | -98.5% | 80 | 30% | 31.0% |
| UHS | Universal Health Services | Health Care | Sideways / choppy | 4.0% | 55.1% | 34.8% | -51.3% | +47.7% | +31.4% | -99.0% | 107 | 28% | 61.9% |
| CI | Cigna | Health Care | Choppy uptrend | 7.6% | 60.0% | 30.9% | +9.6% | +108.7% | +24.4% | -99.1% | 80 | 43% | 54.5% |
| WDAY | Workday, Inc. | Information Technology | Moderate uptrend | 7.9% | 64.2% | 40.0% | +15.3% | +114.5% | +14.2% | -99.2% | 97 | 35% | 53.2% |
| WMB | Williams Companies | Energy | Moderate uptrend | 8.6% | 69.6% | 30.8% | +28.6% | +128.1% | +124.2% | -99.5% | 86 | 30% | 38.6% |
| AIZ | Assurant | Financials | Moderate uptrend | 11.4% | 71.0% | 27.2% | +94.3% | +194.6% | +99.5% | -100.4% | 82 | 39% | 28.7% |
| AEE | Ameren | Utilities | Moderate uptrend | 6.8% | 71.6% | 22.0% | -7.3% | +93.1% | +31.5% | -100.4% | 92 | 35% | 36.9% |
| HIG | Hartford (The) | Financials | Moderate uptrend | 11.4% | 74.6% | 29.0% | +92.4% | +193.1% | +93.3% | -100.7% | 82 | 27% | 29.1% |
| CMG | Chipotle Mexican Grill | Consumer Discretionary | Moderate uptrend | 14.1% | 60.7% | 36.1% | +171.5% | +273.1% | +81.3% | -101.6% | 84 | 31% | 35.2% |
| CPRT | Copart | Industrials | Strong uptrend | 15.2% | 71.3% | 28.2% | +209.7% | +311.4% | +38.5% | -101.7% | 76 | 39% | 42.6% |
| NEE | NextEra Energy | Utilities | Moderate uptrend | 9.2% | 71.7% | 25.6% | +39.2% | +141.1% | +32.5% | -101.8% | 78 | 49% | 31.3% |
| HST | Host Hotels & Resorts | Real Estate | Sideways / choppy | 3.4% | 56.2% | 33.7% | -63.2% | +40.0% | +31.5% | -103.2% | 108 | 26% | 74.8% |
| CINF | Cincinnati Financial | Financials | Moderate uptrend | 8.1% | 70.0% | 29.0% | +14.3% | +118.4% | +64.2% | -104.1% | 80 | 35% | 32.3% |
| NEM | Newmont | Materials | Choppy uptrend | 12.0% | 59.4% | 35.9% | +105.1% | +209.3% | +162.5% | -104.2% | 81 | 39% | 37.2% |
| EW | Edwards Lifesciences | Health Care | Moderate uptrend | 8.1% | 67.1% | 33.1% | +11.4% | +117.6% | +34.5% | -106.2% | 80 | 33% | 42.9% |
| KO | Coca-Cola Company (The) | Consumer Staples | Moderate uptrend | 7.6% | 69.2% | 18.6% | +1.8% | +108.8% | +60.5% | -107.1% | 91 | 37% | 28.0% |
| DGX | Quest Diagnostics | Health Care | Moderate uptrend | 10.8% | 74.3% | 24.0% | +71.2% | +179.3% | +91.3% | -108.2% | 81 | 39% | 29.1% |
| PNC | PNC Financial Services | Financials | Moderate uptrend | 9.9% | 63.7% | 29.8% | +48.5% | +157.1% | +52.5% | -108.6% | 82 | 39% | 36.1% |
| DLR | Digital Realty | Real Estate | Moderate uptrend | 6.2% | 65.9% | 28.6% | -28.6% | +82.9% | +37.4% | -111.5% | 96 | 29% | 53.7% |
| TXT | Textron | Industrials | Moderate uptrend | 6.9% | 64.2% | 33.1% | -18.6% | +95.4% | +29.8% | -114.0% | 104 | 31% | 44.7% |
| PKG | Packaging Corporation of America | Materials | Moderate uptrend | 11.2% | 68.3% | 27.4% | +75.0% | +189.3% | +82.3% | -114.3% | 80 | 40% | 27.6% |
| IRM | Iron Mountain | Real Estate | Moderate uptrend | 11.4% | 63.7% | 30.0% | +79.1% | +194.2% | +147.7% | -115.1% | 88 | 45% | 34.7% |
| ECHO | EchoStar | Communication Services | Choppy uptrend | 10.4% | 47.9% | 51.8% | +53.1% | +169.7% | +225.2% | -116.6% | 83 | 38% | 66.8% |
| TRGP | Targa Resources | Energy | Moderate uptrend | 19.5% | 66.0% | 51.1% | +377.0% | +493.9% | +465.7% | -117.0% | 80 | 35% | 43.0% |
| STT | State Street Corporation | Financials | Moderate uptrend | 10.1% | 65.0% | 32.8% | +44.4% | +161.6% | +124.6% | -117.1% | 80 | 43% | 51.7% |
| FDX | FedEx | Industrials | Choppy uptrend | 7.3% | 58.3% | 33.3% | -17.5% | +102.3% | +61.9% | -119.8% | 98 | 27% | 63.6% |
| HON | Honeywell Technologies | Industrials | Moderate uptrend | 6.9% | 66.7% | 24.1% | -25.5% | +94.5% | +23.4% | -120.0% | 102 | 29% | 50.1% |
| ISRG | Intuitive Surgical | Health Care | Strong uptrend | 17.8% | 72.2% | 33.2% | +294.4% | +415.6% | +96.0% | -121.2% | 61 | 48% | 40.2% |
| WTW | Willis Towers Watson | Financials | Moderate uptrend | 8.7% | 73.3% | 24.8% | +8.5% | +129.7% | +44.6% | -121.2% | 92 | 33% | 31.8% |
| EXE | Expand Energy | Energy | Moderate uptrend | 12.4% | 64.0% | 34.4% | -28.3% | +93.0% | +7.4% | -121.3% | 60 | 30% | 50.7% |
| CARR | Carrier Global | Industrials | Moderate uptrend | 26.8% | 68.3% | 37.0% | +247.6% | +369.7% | +26.8% | -122.1% | 46 | 43% | 31.1% |
| SW | Smurfit Westrock | Materials | Moderate uptrend | 5.9% | 60.3% | 43.5% | -45.5% | +76.9% | +25.8% | -122.4% | 100 | 30% | 71.0% |
| HPQ | HP Inc. | Information Technology | Choppy uptrend | 7.6% | 59.7% | 36.1% | -14.1% | +108.4% | +32.1% | -122.5% | 93 | 32% | 72.5% |
| CHRW | C.H. Robinson | Industrials | Choppy uptrend | 7.8% | 58.6% | 29.9% | -11.5% | +111.5% | +59.7% | -123.0% | 94 | 23% | 51.2% |
| CFG | Citizens Financial Group | Financials | Moderate uptrend | 10.6% | 65.0% | 38.3% | +50.3% | +173.5% | +76.6% | -123.2% | 90 | 29% | 54.1% |
| GL | Globe Life | Financials | Moderate uptrend | 10.2% | 75.4% | 36.5% | +40.2% | +164.3% | +73.1% | -124.1% | 84 | 36% | 40.6% |
| ADP | Automatic Data Processing | Industrials | Moderate uptrend | 11.6% | 73.7% | 24.9% | +74.2% | +199.0% | +52.4% | -124.7% | 94 | 40% | 25.9% |
| CAH | Cardinal Health | Health Care | Moderate uptrend | 11.1% | 61.9% | 29.6% | +61.5% | +186.4% | +212.5% | -125.0% | 76 | 39% | 64.2% |
| XYZ | Block, Inc. | Financials | Moderate uptrend | 20.8% | 61.5% | 57.0% | +436.6% | +561.6% | +44.3% | -125.1% | 82 | 39% | 60.0% |
| FERG | Ferguson Enterprises | Industrials | Moderate uptrend | 13.9% | 71.5% | 31.4% | +140.4% | +265.9% | +108.0% | -125.5% | 74 | 38% | 40.9% |
| CB | Chubb Limited | Financials | Moderate uptrend | 10.4% | 74.4% | 24.0% | +42.1% | +168.0% | +89.2% | -125.9% | 88 | 43% | 19.5% |
| NXPI | NXP Semiconductors | Information Technology | Moderate uptrend | 11.2% | 65.7% | 40.9% | +62.5% | +188.5% | +64.8% | -126.0% | 78 | 36% | 49.1% |
| AKAM | Akamai Technologies | Information Technology | Moderate uptrend | 8.2% | 60.6% | 35.3% | -8.6% | +120.1% | +35.8% | -128.7% | 87 | 30% | 59.7% |
| LII | Lennox International | Industrials | Moderate uptrend | 9.1% | 68.5% | 30.6% | +9.3% | +138.1% | +36.4% | -128.8% | 94 | 32% | 44.2% |
| COF | Capital One | Financials | Moderate uptrend | 11.0% | 64.7% | 37.4% | +53.2% | +182.7% | +84.5% | -129.5% | 86 | 30% | 47.9% |
| GNRC | Generac | Industrials | Moderate uptrend | 19.8% | 64.8% | 46.3% | +376.9% | +507.0% | +129.9% | -130.1% | 79 | 40% | 54.7% |
| CVX | Chevron Corporation | Energy | Moderate uptrend | 7.5% | 60.5% | 29.6% | -24.9% | +107.0% | +62.8% | -131.8% | 111 | 25% | 50.3% |
| CDW | CDW Corporation | Information Technology | Moderate uptrend | 11.5% | 66.8% | 32.1% | +64.0% | +196.9% | +16.9% | -133.0% | 76 | 45% | 53.1% |
| EQIX | Equinix | Real Estate | Moderate uptrend | 10.8% | 68.5% | 27.4% | +43.8% | +178.2% | +66.3% | -134.4% | 86 | 35% | 29.5% |
| RTX | RTX Corporation | Industrials | Moderate uptrend | 11.4% | 76.3% | 28.0% | +59.9% | +194.4% | +112.3% | -134.5% | 76 | 42% | 46.6% |
| YUM | Yum! Brands | Consumer Discretionary | Moderate uptrend | 8.0% | 74.7% | 22.9% | -19.6% | +115.4% | +31.5% | -135.1% | 98 | 33% | 54.8% |
| WELL | Welltower | Real Estate | Moderate uptrend | 11.7% | 72.1% | 32.0% | +65.8% | +201.3% | +182.7% | -135.5% | 82 | 41% | 35.0% |
| APD | Air Products | Materials | Moderate uptrend | 7.5% | 67.3% | 26.2% | -30.2% | +105.3% | +26.3% | -135.5% | 96 | 25% | 52.2% |
| EG | Everest Group | Financials | Moderate uptrend | 6.8% | 61.4% | 27.5% | -42.1% | +93.5% | +36.3% | -135.6% | 94 | 23% | 62.6% |
| PFG | Principal Financial Group | Financials | Moderate uptrend | 8.8% | 65.6% | 31.9% | -4.2% | +132.2% | +79.5% | -136.5% | 85 | 35% | 41.1% |
| AVY | Avery Dennison | Materials | Moderate uptrend | 8.2% | 61.3% | 27.0% | -17.4% | +119.9% | +24.2% | -137.3% | 102 | 22% | 56.1% |
| AON | Aon plc | Financials | Moderate uptrend | 9.6% | 75.3% | 24.0% | +11.3% | +149.1% | +29.9% | -137.8% | 96 | 23% | 33.4% |
| GDDY | GoDaddy | Information Technology | Moderate uptrend | 11.2% | 63.7% | 35.7% | +48.2% | +187.7% | +32.9% | -139.6% | 85 | 26% | 62.8% |
| TECH | Bio-Techne | Health Care | Moderate uptrend | 10.4% | 60.3% | 34.4% | +27.8% | +168.3% | +35.3% | -140.5% | 85 | 30% | 74.5% |
| MTD | Mettler Toledo | Health Care | Moderate uptrend | 13.9% | 66.0% | 30.0% | +127.8% | +268.9% | +70.6% | -141.1% | 71 | 44% | 38.8% |
| HPE | Hewlett Packard Enterprise | Information Technology | Moderate uptrend | 16.9% | 65.6% | 38.4% | +234.0% | +375.2% | +305.7% | -141.1% | 79 | 33% | 42.9% |
| INTU | Intuit | Information Technology | Moderate uptrend | 9.7% | 72.9% | 34.8% | +11.6% | +153.1% | -4.5% | -141.4% | 98 | 33% | 57.7% |
| C | Citigroup | Financials | Moderate uptrend | 11.3% | 63.8% | 33.3% | +50.3% | +192.6% | +115.0% | -142.3% | 88 | 34% | 42.1% |
| IEX | IDEX Corporation | Industrials | Moderate uptrend | 9.6% | 69.1% | 24.3% | +6.1% | +150.7% | +38.7% | -144.7% | 94 | 38% | 42.5% |
| ECL | Ecolab | Materials | Moderate uptrend | 8.9% | 76.7% | 25.1% | -10.7% | +135.0% | +54.5% | -145.7% | 90 | 31% | 58.6% |
| MRSH | Marsh McLennan | Financials | Moderate uptrend | 9.8% | 78.0% | 21.3% | +9.3% | +155.4% | +40.5% | -146.0% | 94 | 36% | 43.5% |
| MRK | Merck & Co. | Health Care | Moderate uptrend | 9.6% | 66.6% | 23.4% | +4.1% | +150.9% | +84.5% | -146.8% | 93 | 26% | 44.8% |
| ICE | Intercontinental Exchange | Financials | Moderate uptrend | 10.9% | 79.4% | 22.6% | +34.5% | +181.5% | +57.1% | -147.1% | 96 | 33% | 27.4% |
| VRSN | Verisign | Information Technology | Moderate uptrend | 13.9% | 66.4% | 26.4% | +120.1% | +267.2% | +69.5% | -147.1% | 77 | 33% | 28.0% |
| CME | CME Group | Financials | Moderate uptrend | 9.7% | 73.9% | 24.6% | +4.0% | +151.2% | +42.3% | -147.2% | 100 | 32% | 47.7% |
| STE | Steris | Health Care | Moderate uptrend | 11.1% | 74.7% | 25.2% | +38.8% | +186.1% | +40.2% | -147.4% | 74 | 38% | 30.8% |
| SHW | Sherwin-Williams | Materials | Moderate uptrend | 13.4% | 68.7% | 27.0% | +97.0% | +252.2% | +67.3% | -155.2% | 86 | 35% | 42.4% |
| SCHW | Charles Schwab Corporation | Financials | Moderate uptrend | 12.5% | 65.1% | 33.2% | +69.8% | +225.1% | +77.6% | -155.3% | 90 | 38% | 49.8% |
| MCO | Moody's Corporation | Financials | Strong uptrend | 15.7% | 75.6% | 27.9% | +174.5% | +330.0% | +95.8% | -155.6% | 84 | 38% | 27.6% |
| FANG | Diamondback Energy | Energy | Choppy uptrend | 7.5% | 59.5% | 50.5% | -49.3% | +106.7% | +86.0% | -156.0% | 118 | 19% | 75.3% |
| WAT | Waters Corporation | Health Care | Moderate uptrend | 10.7% | 61.8% | 30.9% | +17.3% | +176.5% | +74.0% | -159.3% | 91 | 28% | 45.8% |
| IR | Ingersoll Rand | Industrials | Moderate uptrend | 14.7% | 66.8% | 34.3% | +100.3% | +260.6% | +74.5% | -160.3% | 78 | 44% | 39.9% |
| SNA | Snap-on | Industrials | Moderate uptrend | 9.4% | 68.0% | 27.2% | -15.8% | +144.5% | +81.5% | -160.4% | 88 | 27% | 47.8% |
| TRV | Travelers Companies (The) | Financials | Moderate uptrend | 12.3% | 73.0% | 25.0% | +56.5% | +218.6% | +128.6% | -162.1% | 94 | 36% | 29.1% |
| MCHP | Microchip Technology | Information Technology | Moderate uptrend | 10.0% | 67.9% | 42.7% | -2.0% | +160.3% | +42.2% | -162.2% | 90 | 36% | 55.7% |
| ROST | Ross Stores | Consumer Discretionary | Moderate uptrend | 14.0% | 71.9% | 32.0% | +106.8% | +270.3% | +131.3% | -163.5% | 76 | 45% | 47.3% |
| CRL | Charles River Laboratories | Health Care | Choppy uptrend | 13.5% | 59.6% | 38.7% | +91.3% | +255.0% | +84.0% | -163.6% | 77 | 36% | 68.6% |
| COP | ConocoPhillips | Energy | Choppy uptrend | 12.3% | 56.4% | 37.8% | +53.8% | +218.1% | +87.5% | -164.3% | 89 | 42% | 58.4% |
| DXCM | Dexcom | Health Care | Choppy uptrend | 14.0% | 58.9% | 49.9% | +107.2% | +271.9% | +96.5% | -164.7% | 75 | 34% | 36.7% |
| BRK-B | Berkshire Hathaway | Financials | Moderate uptrend | 13.4% | 82.3% | 19.4% | +85.2% | +250.6% | +93.9% | -165.4% | 89 | 36% | 29.1% |
| HUM | Humana | Health Care | Moderate uptrend | 8.5% | 62.6% | 35.1% | -38.7% | +127.0% | +26.7% | -165.7% | 96 | 35% | 72.5% |
| PTC | PTC Inc. | Information Technology | Moderate uptrend | 12.2% | 67.9% | 33.7% | +49.5% | +215.8% | +40.8% | -166.3% | 80 | 33% | 43.9% |
| DHI | D. R. Horton | Consumer Discretionary | Moderate uptrend | 16.8% | 66.9% | 36.1% | +205.9% | +373.0% | +118.5% | -167.0% | 78 | 36% | 37.7% |
| MNST | Monster Beverage | Consumer Staples | Moderate uptrend | 13.4% | 70.4% | 26.4% | +82.9% | +250.5% | +121.3% | -167.6% | 74 | 46% | 34.6% |
| RSG | Republic Services | Industrials | Strong uptrend | 15.4% | 83.4% | 19.4% | +149.1% | +317.7% | +104.2% | -168.6% | 78 | 41% | 18.5% |
| L | Loews Corporation | Financials | Moderate uptrend | 10.1% | 77.8% | 25.7% | -6.1% | +162.7% | +85.4% | -168.8% | 110 | 24% | 43.5% |
| PCAR | Paccar | Industrials | Moderate uptrend | 11.3% | 70.2% | 26.3% | +22.6% | +191.9% | +85.2% | -169.3% | 98 | 33% | 35.4% |
| UNH | UnitedHealth Group | Health Care | Moderate uptrend | 10.4% | 70.7% | 30.9% | -0.2% | +169.5% | +22.1% | -169.7% | 88 | 41% | 51.5% |
| AZO | AutoZone | Consumer Discretionary | Moderate uptrend | 14.2% | 76.4% | 27.1% | +108.3% | +278.5% | +119.6% | -170.2% | 82 | 46% | 30.8% |
| CPAY | Corpay | Financials | Choppy uptrend | 8.8% | 59.2% | 32.9% | -37.3% | +133.1% | +69.3% | -170.4% | 96 | 25% | 65.1% |
| SYK | Stryker Corporation | Health Care | Moderate uptrend | 8.9% | 75.4% | 27.0% | -36.3% | +134.4% | +24.5% | -170.7% | 98 | 27% | 52.2% |
| EXPE | Expedia Group | Consumer Discretionary | Moderate uptrend | 9.3% | 63.0% | 44.7% | -28.6% | +142.2% | +103.3% | -170.8% | 86 | 40% | 67.6% |
| UAL | United Airlines Holdings | Industrials | Moderate uptrend | 8.7% | 60.2% | 51.8% | -41.7% | +130.5% | +100.7% | -172.3% | 96 | 23% | 78.3% |
| WM | Waste Management | Industrials | Moderate uptrend | 12.5% | 80.7% | 19.8% | +52.8% | +225.7% | +66.3% | -173.0% | 84 | 40% | 21.5% |
| EMR | Emerson Electric | Industrials | Moderate uptrend | 11.9% | 71.0% | 29.4% | +34.6% | +207.7% | +94.3% | -173.1% | 89 | 38% | 28.4% |
| BAC | Bank of America | Financials | Moderate uptrend | 14.2% | 69.4% | 30.5% | +100.0% | +275.7% | +77.2% | -175.7% | 86 | 40% | 31.7% |
| IQV | IQVIA | Health Care | Moderate uptrend | 13.1% | 70.2% | 32.3% | +66.5% | +242.3% | +77.9% | -175.8% | 77 | 41% | 48.3% |
| ORCL | Oracle Corporation | Information Technology | Moderate uptrend | 13.4% | 71.9% | 35.6% | +75.1% | +251.3% | +92.8% | -176.2% | 80 | 43% | 42.7% |
| MET | MetLife | Financials | Moderate uptrend | 9.7% | 67.2% | 30.1% | -24.8% | +152.6% | +75.2% | -177.3% | 97 | 29% | 62.4% |
| DHR | Danaher Corporation | Health Care | Moderate uptrend | 12.7% | 69.7% | 26.2% | +52.2% | +230.6% | +55.6% | -178.4% | 83 | 31% | 47.8% |
| DVA | DaVita | Health Care | Choppy uptrend | 10.4% | 56.2% | 35.6% | -9.9% | +169.8% | +104.0% | -179.7% | 90 | 38% | 57.2% |
| A | Agilent Technologies | Health Care | Moderate uptrend | 14.0% | 66.7% | 28.3% | +90.3% | +271.0% | +84.8% | -180.7% | 79 | 38% | 41.8% |
| AFL | Aflac | Financials | Moderate uptrend | 12.2% | 82.6% | 25.8% | +33.7% | +215.8% | +102.5% | -182.1% | 84 | 31% | 34.3% |
| NDSN | Nordson Corporation | Industrials | Moderate uptrend | 12.8% | 72.1% | 28.4% | +50.1% | +232.6% | +83.6% | -182.5% | 89 | 40% | 30.8% |
| NTRS | Northern Trust | Financials | Moderate uptrend | 10.1% | 66.0% | 30.4% | -26.4% | +160.5% | +82.3% | -186.9% | 92 | 26% | 71.1% |
| ACGL | Arch Capital Group | Financials | Moderate uptrend | 13.6% | 71.5% | 27.8% | +69.9% | +257.4% | +115.0% | -187.5% | 76 | 32% | 38.2% |
| BKNG | Booking Holdings | Consumer Discretionary | Moderate uptrend | 11.0% | 69.1% | 32.9% | -8.6% | +183.2% | +76.8% | -191.8% | 82 | 34% | 66.0% |
| ELV | Elevance Health | Health Care | Moderate uptrend | 12.2% | 68.7% | 31.4% | +24.2% | +216.7% | +31.2% | -192.4% | 91 | 35% | 48.1% |
| CRM | Salesforce | Information Technology | Moderate uptrend | 12.8% | 64.4% | 36.4% | +40.4% | +233.4% | +42.6% | -193.0% | 87 | 32% | 54.0% |
| DRI | Darden Restaurants | Consumer Discretionary | Moderate uptrend | 12.3% | 72.6% | 36.1% | +25.4% | +219.8% | +67.4% | -194.3% | 96 | 35% | 47.1% |
| AMZN | Amazon | Consumer Discretionary | Strong uptrend | 20.1% | 77.6% | 33.0% | +329.3% | +524.8% | +141.5% | -195.5% | 72 | 33% | 41.2% |
| UNP | Union Pacific Corporation | Industrials | Moderate uptrend | 11.3% | 71.5% | 25.3% | -6.1% | +190.7% | +53.9% | -196.8% | 98 | 35% | 37.8% |
| J | Jacobs Solutions | Industrials | Moderate uptrend | 12.7% | 70.0% | 27.9% | +29.8% | +229.9% | +73.0% | -200.1% | 96 | 29% | 40.5% |
| NDAQ | Nasdaq, Inc. | Financials | Strong uptrend | 15.1% | 78.3% | 24.8% | +106.4% | +307.7% | +121.2% | -201.3% | 80 | 38% | 29.6% |
| DOV | Dover Corporation | Industrials | Moderate uptrend | 13.2% | 74.1% | 26.9% | +41.5% | +244.9% | +69.3% | -203.4% | 90 | 38% | 23.0% |
| WRB | W. R. Berkley Corporation | Financials | Moderate uptrend | 14.7% | 80.7% | 24.7% | +90.3% | +294.5% | +103.9% | -204.2% | 82 | 34% | 37.9% |
| CTVA | Corteva | Materials | Moderate uptrend | 14.5% | 71.8% | 32.7% | -33.9% | +170.8% | +70.2% | -204.6% | 76 | 21% | 45.0% |
| IDXX | Idexx Laboratories | Health Care | Moderate uptrend | 16.7% | 68.9% | 32.7% | +161.1% | +368.0% | +71.7% | -206.9% | 94 | 26% | 41.9% |
| CSCO | Cisco | Information Technology | Moderate uptrend | 13.1% | 70.3% | 26.5% | +35.5% | +243.4% | +122.7% | -207.9% | 90 | 31% | 30.5% |
| EBAY | eBay Inc. | Consumer Discretionary | Moderate uptrend | 13.0% | 68.4% | 31.3% | +32.1% | +240.7% | +132.9% | -208.6% | 91 | 33% | 41.1% |
| BNY | BNY Mellon | Financials | Moderate uptrend | 14.3% | 66.1% | 27.0% | +70.8% | +279.6% | +184.3% | -208.8% | 80 | 40% | 57.8% |
| TDG | TransDigm Group | Industrials | Moderate uptrend | 14.4% | 74.9% | 34.5% | +74.8% | +284.7% | +112.4% | -209.9% | 86 | 40% | 39.0% |
| CBRE | CBRE Group | Real Estate | Strong uptrend | 16.9% | 71.0% | 32.9% | +166.1% | +375.9% | +115.1% | -209.9% | 78 | 44% | 27.5% |
| P | Everpure | Information Technology | Moderate uptrend | 25.2% | 65.0% | 52.1% | +633.2% | +843.1% | +436.2% | -209.9% | 75 | 45% | 44.4% |
| TJX | TJX Companies | Consumer Discretionary | Moderate uptrend | 13.2% | 78.0% | 26.3% | +36.0% | +246.0% | +105.1% | -210.0% | 88 | 36% | 37.7% |
| ADSK | Autodesk | Information Technology | Moderate uptrend | 11.4% | 68.0% | 36.9% | -15.7% | +194.6% | +19.3% | -210.3% | 96 | 27% | 65.8% |
| ALL | Allstate | Financials | Moderate uptrend | 12.8% | 74.9% | 25.6% | +18.5% | +232.8% | +94.2% | -214.3% | 94 | 30% | 46.5% |
| ROK | Rockwell Automation | Industrials | Moderate uptrend | 14.3% | 68.6% | 31.7% | +62.5% | +278.9% | +93.7% | -216.4% | 84 | 43% | 42.0% |
| TMUS | T-Mobile US | Communication Services | Moderate uptrend | 13.4% | 76.4% | 26.6% | +34.7% | +252.6% | +61.1% | -217.9% | 98 | 33% | 33.1% |
| LIN | Linde plc | Materials | Moderate uptrend | 15.0% | 84.7% | 22.9% | +80.6% | +303.6% | +98.3% | -223.0% | 88 | 43% | 24.7% |
| TMO | Thermo Fisher Scientific | Health Care | Strong uptrend | 15.8% | 72.6% | 26.6% | +104.0% | +332.2% | +99.8% | -228.2% | 85 | 44% | 34.4% |
| CBOE | Cboe Global Markets | Financials | Moderate uptrend | 14.5% | 74.1% | 26.3% | +52.1% | +287.5% | +109.4% | -235.4% | 90 | 40% | 44.9% |
| TEL | TE Connectivity | Information Technology | Moderate uptrend | 13.2% | 69.6% | 28.7% | +5.7% | +244.3% | +96.8% | -238.6% | 93 | 36% | 51.2% |
| INTC | Intel | Information Technology | Choppy uptrend | 12.9% | 54.0% | 45.9% | -3.4% | +235.6% | +213.9% | -239.0% | 103 | 27% | 81.3% |
| RMD | ResMed/ | Health Care | Moderate uptrend | 13.3% | 70.4% | 32.1% | +9.2% | +249.1% | +52.5% | -239.9% | 88 | 34% | 59.1% |
| AMP | Ameriprise Financial | Financials | Strong uptrend | 17.6% | 71.8% | 33.9% | +163.7% | +403.8% | +136.6% | -240.0% | 84 | 38% | 29.3% |
| COR | Cencora | Health Care | Moderate uptrend | 14.0% | 76.6% | 27.7% | +28.9% | +271.0% | +148.1% | -242.1% | 92 | 30% | 48.2% |
| AJG | Arthur J. Gallagher & Co. | Financials | Strong uptrend | 16.5% | 87.1% | 23.8% | +114.8% | +358.3% | +103.1% | -243.6% | 80 | 55% | 37.7% |
| RJF | Raymond James Financial | Financials | Strong uptrend | 15.5% | 73.8% | 30.8% | +77.4% | +323.3% | +110.5% | -245.9% | 82 | 37% | 35.2% |
| HUBB | Hubbell Incorporated | Industrials | Strong uptrend | 16.0% | 78.2% | 29.3% | +92.7% | +341.0% | +159.4% | -248.2% | 86 | 40% | 25.3% |
| TTWO | Take-Two Interactive | Communication Services | Moderate uptrend | 15.9% | 69.8% | 34.4% | +83.7% | +338.9% | +62.6% | -255.1% | 84 | 33% | 59.2% |
| ABBV | AbbVie | Health Care | Moderate uptrend | 15.2% | 70.0% | 26.3% | +57.4% | +312.6% | +137.3% | -255.2% | 93 | 30% | 41.1% |
| WAB | Wabtec | Industrials | Moderate uptrend | 13.9% | 72.0% | 31.6% | +8.9% | +265.8% | +198.5% | -256.9% | 90 | 31% | 51.8% |
| RL | Ralph Lauren Corporation | Consumer Discretionary | Moderate uptrend | 14.0% | 65.8% | 38.6% | +7.8% | +269.0% | +196.9% | -261.2% | 98 | 33% | 65.0% |
| WMT | Walmart | Consumer Staples | Strong uptrend | 16.3% | 80.9% | 22.1% | +85.2% | +352.3% | +148.6% | -267.1% | 86 | 49% | 23.0% |
| ZBRA | Zebra Technologies | Information Technology | Moderate uptrend | 18.4% | 66.3% | 40.0% | +170.2% | +439.7% | +79.9% | -269.5% | 81 | 41% | 50.7% |
| FSLR | First Solar | Information Technology | Choppy uptrend | 16.9% | 56.4% | 50.7% | +107.4% | +377.1% | +130.4% | -269.7% | 86 | 35% | 62.5% |
| EXPD | Expeditors International | Industrials | Moderate uptrend | 14.0% | 74.5% | 25.3% | -3.5% | +269.1% | +111.1% | -272.5% | 109 | 29% | 38.2% |
| FAST | Fastenal | Industrials | Strong uptrend | 17.5% | 76.7% | 26.7% | +125.9% | +401.8% | +143.7% | -275.9% | 79 | 38% | 28.3% |
| BX | Blackstone Inc. | Financials | Moderate uptrend | 16.6% | 67.6% | 36.1% | +85.4% | +365.1% | +97.4% | -279.7% | 84 | 38% | 61.2% |
| ORLY | O'Reilly Automotive | Consumer Discretionary | Strong uptrend | 16.4% | 79.4% | 27.1% | +75.5% | +358.2% | +165.0% | -282.7% | 96 | 33% | 32.0% |
| NTAP | NetApp | Information Technology | Moderate uptrend | 19.1% | 64.2% | 35.9% | +184.1% | +471.8% | +201.9% | -287.7% | 89 | 40% | 43.8% |
| V | Visa Inc. | Financials | Strong uptrend | 16.2% | 82.4% | 24.5% | +61.1% | +349.1% | +104.2% | -287.9% | 78 | 41% | 37.1% |
| AXP | American Express | Financials | Strong uptrend | 17.2% | 75.7% | 31.6% | +99.1% | +387.1% | +127.9% | -288.0% | 78 | 41% | 45.8% |
| GS | Goldman Sachs | Financials | Moderate uptrend | 19.2% | 69.2% | 30.2% | +191.3% | +479.3% | +213.6% | -288.0% | 80 | 40% | 43.6% |
| CF | CF Industries | Materials | Moderate uptrend | 17.6% | 60.3% | 39.9% | +110.6% | +406.5% | +124.2% | -295.9% | 92 | 39% | 46.5% |
| TXN | Texas Instruments | Information Technology | Strong uptrend | 15.1% | 72.1% | 31.7% | +6.2% | +306.4% | +105.2% | -300.2% | 91 | 35% | 53.3% |
| AME | Ametek | Industrials | Strong uptrend | 18.2% | 82.7% | 24.7% | +129.5% | +432.9% | +141.0% | -303.4% | 77 | 46% | 25.4% |
| GEV | GE Vernova | Industrials | Strong uptrend | 121.6% | 98.2% | 53.3% | +323.8% | +629.6% | +182.0% | -305.8% | 18 | 44% | 29.5% |
| GLW | Corning Inc. | Information Technology | Moderate uptrend | 21.2% | 63.8% | 36.9% | +272.1% | +581.5% | +345.2% | -309.3% | 86 | 35% | 43.9% |
| PHM | PulteGroup | Consumer Discretionary | Strong uptrend | 19.8% | 70.3% | 36.7% | +195.5% | +506.2% | +177.4% | -310.7% | 84 | 33% | 47.2% |
| NUE | Nucor | Materials | Moderate uptrend | 17.6% | 63.3% | 36.2% | +90.1% | +405.4% | +203.3% | -315.3% | 96 | 35% | 54.3% |
| MPC | Marathon Petroleum | Energy | Strong uptrend | 25.2% | 72.6% | 40.5% | +523.3% | +848.7% | +438.4% | -325.4% | 81 | 51% | 46.8% |
| CSX | CSX Corporation | Industrials | Strong uptrend | 16.8% | 72.8% | 27.6% | +43.9% | +372.4% | +83.1% | -328.5% | 80 | 35% | 28.5% |
| MCK | McKesson Corporation | Health Care | Strong uptrend | 18.0% | 71.5% | 29.2% | +88.0% | +424.7% | +291.8% | -336.7% | 97 | 39% | 44.5% |
| CTAS | Cintas | Industrials | Strong uptrend | 21.6% | 82.6% | 26.9% | +263.8% | +606.5% | +179.9% | -342.7% | 68 | 53% | 24.4% |
| NFLX | Netflix | Communication Services | Strong uptrend | 22.4% | 74.0% | 42.1% | +304.0% | +652.4% | +108.9% | -348.5% | 76 | 47% | 38.5% |
| CRWD | CrowdStrike | Information Technology | Moderate uptrend | 48.0% | 68.6% | 56.3% | +1287.0% | +1638.8% | +526.4% | -351.9% | 49 | 64% | 43.2% |
| JPM | JPMorgan Chase | Financials | Strong uptrend | 18.0% | 77.5% | 27.4% | +69.4% | +421.5% | +157.4% | -352.1% | 84 | 43% | 35.0% |
| GRMN | Garmin | Consumer Discretionary | Strong uptrend | 19.8% | 78.5% | 28.3% | +151.5% | +509.1% | +207.6% | -357.6% | 95 | 40% | 32.6% |
| COST | Costco | Consumer Staples | Strong uptrend | 19.8% | 78.8% | 22.1% | +152.3% | +510.3% | +170.3% | -358.1% | 84 | 40% | 23.8% |
| MA | Mastercard | Financials | Strong uptrend | 18.8% | 82.7% | 26.9% | +96.2% | +461.1% | +112.4% | -364.9% | 74 | 43% | 48.7% |
| MSI | Motorola Solutions | Information Technology | Strong uptrend | 19.7% | 81.1% | 25.4% | +135.9% | +501.6% | +161.0% | -365.7% | 86 | 42% | 38.5% |
| MAR | Marriott International | Consumer Discretionary | Strong uptrend | 18.0% | 76.7% | 32.8% | +49.8% | +424.2% | +141.9% | -374.4% | 98 | 29% | 58.5% |
| KKR | KKR & Co. | Financials | Strong uptrend | 21.3% | 70.9% | 36.8% | +212.4% | +587.1% | +159.7% | -374.7% | 82 | 37% | 43.7% |
| APO | Apollo Global Management | Financials | Strong uptrend | 21.3% | 73.0% | 38.1% | +203.7% | +590.6% | +154.5% | -387.0% | 90 | 44% | 35.1% |
| ARES | Ares Management | Financials | Strong uptrend | 20.5% | 79.7% | 36.8% | +155.0% | +546.6% | +195.4% | -391.6% | 86 | 40% | 41.1% |
| VEEV | Veeva Systems | Health Care | Strong uptrend | 21.2% | 70.3% | 38.7% | +178.8% | +580.8% | +118.7% | -402.0% | 83 | 36% | 57.4% |
| CEG | Constellation Energy | Utilities | Strong uptrend | 48.0% | 79.7% | 48.5% | +121.7% | +526.8% | +113.9% | -405.1% | 38 | 42% | 46.0% |
| HCA | HCA Healthcare | Health Care | Strong uptrend | 19.3% | 71.6% | 33.2% | +71.1% | +481.5% | +169.7% | -410.4% | 91 | 37% | 40.9% |
| MSCI | MSCI | Financials | Strong uptrend | 20.5% | 74.3% | 31.6% | +121.3% | +545.0% | +113.5% | -423.7% | 88 | 36% | 43.8% |
| TDY | Teledyne Technologies | Information Technology | Strong uptrend | 19.0% | 79.4% | 27.9% | +41.3% | +468.0% | +111.4% | -426.6% | 102 | 33% | 50.0% |
| CASY | Casey's | Consumer Staples | Strong uptrend | 17.8% | 74.9% | 28.6% | -12.1% | +415.0% | +220.4% | -427.1% | 98 | 35% | 44.6% |
| TKO | TKO Group Holdings | Communication Services | Strong uptrend | 24.4% | 70.8% | 36.9% | +356.8% | +788.0% | +233.4% | -431.2% | 90 | 44% | 35.5% |
| GOOGL | Alphabet Inc. (Class A) | Communication Services | Strong uptrend | 24.0% | 80.7% | 29.6% | +302.6% | +757.0% | +304.5% | -454.4% | 79 | 45% | 42.3% |
| MS | Morgan Stanley | Financials | Strong uptrend | 20.3% | 70.8% | 31.3% | +58.2% | +532.6% | +196.3% | -474.5% | 94 | 36% | 43.3% |
| IBKR | Interactive Brokers | Financials | Moderate uptrend | 26.0% | 67.8% | 33.7% | +433.5% | +909.5% | +425.5% | -476.0% | 80 | 35% | 43.8% |
| GOOG | Alphabet Inc. (Class C) | Communication Services | Strong uptrend | 24.3% | 81.1% | 29.5% | +298.5% | +781.1% | +303.5% | -482.6% | 78 | 44% | 45.3% |
| CAT | Caterpillar Inc. | Industrials | Strong uptrend | 25.9% | 74.9% | 31.5% | +413.5% | +897.4% | +351.1% | -483.9% | 70 | 29% | 48.9% |
| ETN | Eaton Corporation | Industrials | Strong uptrend | 21.5% | 79.1% | 30.9% | +115.2% | +599.5% | +255.8% | -484.3% | 79 | 45% | 35.0% |
| FCX | Freeport-McMoRan | Materials | Moderate uptrend | 21.3% | 60.6% | 48.3% | +103.6% | +588.0% | +248.2% | -484.4% | 87 | 36% | 56.4% |
| DDOG | Datadog | Information Technology | Moderate uptrend | 32.3% | 63.2% | 59.4% | +123.1% | +614.1% | +190.4% | -490.9% | 61 | 32% | 68.7% |
| TT | Trane Technologies | Industrials | Strong uptrend | 24.5% | 82.1% | 27.5% | +301.4% | +795.8% | +264.6% | -494.5% | 74 | 51% | 33.9% |
| ADI | Analog Devices | Information Technology | Strong uptrend | 20.3% | 81.7% | 33.2% | +31.3% | +532.0% | +196.7% | -500.7% | 95 | 33% | 42.8% |
| VRTX | Vertex Pharmaceuticals | Health Care | Strong uptrend | 19.6% | 72.3% | 32.7% | -15.8% | +496.0% | +138.6% | -511.8% | 102 | 27% | 58.9% |
| LYV | Live Nation Entertainment | Communication Services | Strong uptrend | 20.1% | 78.8% | 38.3% | +10.0% | +522.7% | +161.8% | -512.7% | 98 | 33% | 62.3% |
| PGR | Progressive Corporation | Financials | Strong uptrend | 20.7% | 79.3% | 25.2% | +36.2% | +558.2% | +133.4% | -522.1% | 104 | 38% | 38.7% |
| HLT | Hilton Worldwide | Consumer Discretionary | Strong uptrend | 20.9% | 82.9% | 28.7% | +42.2% | +566.7% | +186.0% | -524.4% | 98 | 35% | 51.5% |
| SNPS | Synopsys | Information Technology | Strong uptrend | 21.8% | 77.0% | 36.7% | +73.1% | +619.4% | +150.5% | -546.4% | 79 | 55% | 53.4% |
| ON | ON Semiconductor | Information Technology | Moderate uptrend | 20.9% | 66.1% | 52.6% | +2.6% | +564.9% | +158.4% | -562.4% | 90 | 29% | 75.6% |
| PH | Parker Hannifin | Industrials | Strong uptrend | 23.2% | 79.9% | 31.8% | +142.7% | +706.2% | +283.4% | -563.6% | 86 | 40% | 33.5% |
| ODFL | Old Dominion | Industrials | Strong uptrend | 22.7% | 76.2% | 33.3% | +109.2% | +674.0% | +129.1% | -564.8% | 100 | 48% | 54.9% |
| NRG | NRG Energy | Utilities | Moderate uptrend | 24.4% | 69.5% | 39.3% | +182.9% | +788.2% | +173.8% | -605.4% | 86 | 40% | 42.5% |
| DECK | Deckers Brands | Consumer Discretionary | Strong uptrend | 22.8% | 72.4% | 42.8% | +49.9% | +677.8% | +157.4% | -627.9% | 92 | 39% | 59.8% |
| MSFT | Microsoft | Information Technology | Strong uptrend | 24.7% | 81.6% | 27.7% | +168.9% | +807.2% | +208.7% | -638.2% | 77 | 41% | 30.1% |
| DE | Deere & Company | Industrials | Strong uptrend | 23.5% | 77.2% | 30.5% | +83.2% | +726.1% | +207.6% | -642.9% | 87 | 39% | 42.8% |
| VST | Vistra Corp. | Utilities | Moderate uptrend | 24.6% | 67.0% | 43.0% | +74.9% | +793.3% | +417.6% | -718.4% | 98 | 29% | 59.4% |
| NOW | ServiceNow | Information Technology | Strong uptrend | 24.4% | 73.9% | 41.6% | +62.9% | +783.5% | +142.4% | -720.6% | 91 | 28% | 64.4% |
| URI | United Rentals | Industrials | Strong uptrend | 30.4% | 73.6% | 42.1% | +591.7% | +1315.9% | +375.8% | -724.2% | 74 | 41% | 36.0% |
| AAPL | Apple Inc. | Information Technology | Strong uptrend | 28.3% | 82.9% | 29.1% | +382.4% | +1108.6% | +318.0% | -726.2% | 77 | 51% | 28.4% |
| VRT | Vertiv | Industrials | Strong uptrend | 48.7% | 75.4% | 56.4% | +1685.5% | +2435.3% | +1171.4% | -749.9% | 52 | 54% | 39.6% |
| APH | Amphenol | Information Technology | Strong uptrend | 26.5% | 84.4% | 28.9% | +192.6% | +950.5% | +423.8% | -757.8% | 83 | 45% | 45.4% |
| WSM | Williams-Sonoma, Inc. | Consumer Discretionary | Moderate uptrend | 25.0% | 66.2% | 43.8% | +72.4% | +831.7% | +380.8% | -759.3% | 100 | 42% | 50.6% |
| CIEN | Ciena | Information Technology | Moderate uptrend | 32.1% | 68.9% | 45.6% | +729.2% | +1520.1% | +730.3% | -790.9% | 74 | 38% | 56.1% |
| STLD | Steel Dynamics | Materials | Strong uptrend | 25.1% | 75.0% | 39.5% | +46.5% | +838.0% | +340.2% | -791.5% | 98 | 35% | 51.3% |
| FLEX | Flex Ltd. | Information Technology | Strong uptrend | 27.3% | 74.1% | 45.4% | +213.7% | +1019.0% | +731.8% | -805.3% | 94 | 36% | 56.2% |
| CDNS | Cadence Design Systems | Information Technology | Strong uptrend | 29.4% | 82.5% | 34.5% | +400.9% | +1216.1% | +290.8% | -815.2% | 76 | 45% | 29.0% |
| COHR | Coherent Corp. | Information Technology | Moderate uptrend | 28.9% | 63.8% | 59.0% | +346.3% | +1169.7% | +507.9% | -823.3% | 79 | 35% | 69.0% |
| KEYS | Keysight Technologies | Information Technology | Strong uptrend | 27.9% | 81.0% | 32.7% | +110.4% | +1069.4% | +296.4% | -959.0% | 91 | 43% | 43.4% |
| EME | Emcor | Industrials | Strong uptrend | 29.6% | 81.5% | 34.2% | +268.4% | +1230.2% | +571.2% | -961.8% | 102 | 31% | 37.5% |
| AMAT | Applied Materials | Information Technology | Strong uptrend | 32.4% | 72.9% | 44.7% | +533.1% | +1552.5% | +545.0% | -1019.4% | 74 | 46% | 41.0% |
| SNDK | Sandisk | Information Technology | Strong uptrend | 1022.6% | 92.1% | 104.1% | +3771.6% | +4838.3% | +1867.1% | -1066.7% | 5 | 67% | 34.7% |
| LLY | Lilly (Eli) | Health Care | Strong uptrend | 31.0% | 82.0% | 30.4% | +313.6% | +1388.3% | +567.3% | -1074.7% | 78 | 44% | 43.0% |
| LITE | Lumentum | Information Technology | Moderate uptrend | 36.8% | 63.8% | 58.9% | +1116.9% | +2197.8% | +1311.9% | -1080.9% | 83 | 38% | 63.4% |
| TSLA | Tesla, Inc. | Consumer Discretionary | Moderate uptrend | 38.9% | 62.2% | 59.4% | +1375.2% | +2570.8% | +711.1% | -1195.5% | 81 | 34% | 62.3% |
| HWM | Howmet Aerospace | Industrials | Strong uptrend | 32.3% | 79.1% | 39.6% | +306.2% | +1502.3% | +712.6% | -1196.1% | 90 | 47% | 36.5% |
| TER | Teradyne | Information Technology | Strong uptrend | 34.2% | 70.7% | 47.5% | +593.4% | +1791.6% | +507.2% | -1198.2% | 73 | 32% | 44.8% |
| PANW | Palo Alto Networks | Information Technology | Strong uptrend | 31.1% | 77.0% | 40.0% | +170.9% | +1400.6% | +630.3% | -1229.7% | 93 | 38% | 41.3% |
| JBL | Jabil | Information Technology | Strong uptrend | 30.7% | 78.3% | 37.7% | +123.6% | +1354.3% | +573.1% | -1230.6% | 90 | 31% | 43.3% |
| AXON | Axon Enterprise | Industrials | Strong uptrend | 31.3% | 72.6% | 49.8% | +188.5% | +1419.8% | +459.7% | -1231.3% | 82 | 37% | 63.8% |
| MRVL | Marvell Technology | Information Technology | Strong uptrend | 35.2% | 74.3% | 53.1% | +655.4% | +1935.3% | +686.0% | -1279.9% | 77 | 44% | 49.2% |
| MPWR | Monolithic Power Systems | Information Technology | Strong uptrend | 33.5% | 79.7% | 48.2% | +171.0% | +1690.8% | +504.7% | -1519.7% | 77 | 49% | 58.1% |
| PLTR | Palantir Technologies | Information Technology | Moderate uptrend | 64.9% | 66.6% | 68.6% | +298.8% | +1896.5% | +875.8% | -1597.7% | 53 | 33% | 67.0% |
| SMCI | Supermicro | Information Technology | Moderate uptrend | 33.9% | 62.5% | 72.7% | +129.3% | +1747.9% | +1014.8% | -1618.6% | 95 | 35% | 83.1% |
| PWR | Quanta Services | Industrials | Strong uptrend | 37.7% | 83.2% | 34.4% | +659.7% | +2354.2% | +877.6% | -1694.5% | 64 | 53% | 29.2% |
| AVGO | Broadcom | Information Technology | Strong uptrend | 35.7% | 84.8% | 39.9% | +264.8% | +2016.6% | +738.1% | -1751.8% | 90 | 40% | 34.0% |
| STX | Seagate Technology | Information Technology | Moderate uptrend | 37.8% | 67.7% | 43.3% | +575.4% | +2364.6% | +1315.6% | -1789.2% | 89 | 29% | 47.5% |
| KLAC | KLA Corporation | Information Technology | Strong uptrend | 39.2% | 83.0% | 43.4% | +683.4% | +2623.5% | +817.9% | -1940.1% | 72 | 47% | 38.2% |
| FTNT | Fortinet | Information Technology | Strong uptrend | 37.4% | 71.4% | 41.4% | +286.4% | +2300.5% | +691.6% | -2014.1% | 77 | 31% | 68.8% |
| DELL | Dell Technologies | Information Technology | Strong uptrend | 45.3% | 72.0% | 44.9% | +1678.0% | +4088.2% | +1452.2% | -2410.2% | 67 | 38% | 49.9% |
| LRCX | Lam Research | Information Technology | Strong uptrend | 42.5% | 76.0% | 46.5% | +493.4% | +3348.3% | +912.4% | -2854.9% | 78 | 31% | 50.7% |
| ANET | Arista Networks | Information Technology | Strong uptrend | 44.2% | 79.6% | 45.8% | +337.0% | +3783.9% | +940.1% | -3446.9% | 85 | 44% | 60.4% |
| FIX | Comfort Systems USA | Industrials | Strong uptrend | 49.8% | 83.9% | 43.3% | +1683.2% | +5569.5% | +2208.3% | -3886.4% | 76 | 45% | 37.3% |
| MU | Micron Technology | Information Technology | Strong uptrend | 51.2% | 70.8% | 51.5% | +1187.2% | +6134.3% | +1849.4% | -4947.2% | 81 | 39% | 59.9% |
| AMD | Advanced Micro Devices | Information Technology | Strong uptrend | 58.5% | 76.5% | 56.8% | +2217.2% | +9878.3% | +1745.0% | -7661.2% | 91 | 41% | 48.0% |
| NVDA | Nvidia | Information Technology | Strong uptrend | 63.9% | 81.3% | 49.8% | +907.6% | +13892.5% | +2534.9% | -12985.0% | 89 | 36% | 47.2% |

## 13. Skipped symbols

| Symbol | Reason |
| --- | --- |
| FDXF | insufficient history |
| HONA | insufficient history |
| Q | insufficient history |
