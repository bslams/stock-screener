# Rebound / Turnaround Signal — S&P 500 Backtest Report

Generated 2026-11-22 09:45 UTC · daily closes 2000-01-03 → 2026-11-20 (26.9 years) · 499 current S&P 500 stocks · signal logic: `jobs/rebound.py` · runner: `python -m jobs.rebound_backtest`

## 1. What is being tested

**Bottoming** fires on the first day (no repeat within 10 trading days) that both layers agree:

- **Layer 1 — washed out:** ≥ 40% below the 52-week closing high, RSI(14) was below 30 within the last 10 days, close below EMA200.
- **Layer 2 — turn starting:** at least 1 of these fired within the last 3 days:
  - `rsi_cross` — RSI crosses back above the oversold level
  - `divergence` — Bullish RSI divergence (lower low in price, higher low in RSI)
  - `macd_cross` — MACD crosses above its signal line below zero
  - `ema20_reclaim` — First close above EMA20 after 15+ bars below it
  - `cdc_turn` — CDC zone turns from red to aqua/blue

**Turnaround confirmed** fires within 30 days after a Bottoming signal, on the first close above EMA50 while CDC is green — but only if price never closed below the bottom (lowest close of the 20 days up to the signal) in between.

Layer 3 (fundamentals quality filter) is **not** in this backtest: only today's fundamentals are available, and filtering 2008 signals with 2026 fundamentals would be look-ahead bias.

### How to read the tables

| Term | Meaning |
| --- | --- |
| **Median Nd** | Median return N trading days after buying at the *next* day's close (20d ≈ 1 month, 60d ≈ 3 months, 120d ≈ 6 months). |
| **Win 60d** | % of signals that were in profit 60 days later. |
| **Median excess 60d** | Signal's 60-day return minus the average 60-day return of all stocks bought on the same date. Positive = the signal picked better than the market did at that moment. This is the number that matters most. |
| **Beat market 60d** | % of signals with positive excess. |
| **Median worst dip 60d** | Typical deepest drop below the entry price during the 60 days after entry — how much pain you sit through. |
| **Dip ≥ 20%** | % of signals that fell 20%+ below entry at some point within 60 days (where a tight stop-loss would have been hit). |

Compare every row with the **Any day** baseline, not with zero: single-stock returns are skewed (a few big winners, many small losers), so even a random day has a slightly negative *median* excess and beats the market less than half the time.

## 2. Main result

| Signal | Signals | Per year | Median 20d | Median 60d | Median 120d | Win 60d | Median excess 60d | Beat market 60d | Median worst dip 60d | Dip ≥ 20% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Any day, same stocks (baseline) | 2,922,796 | 108734.1 | +1.2% | +3.2% | +5.8% | 60% | -0.8% | 47% | -6.0% | 11% |
| RSI < 30 only (naive "buy oversold") | 18,976 | 705.9 | +1.7% | +4.5% | +6.7% | 63% | -0.4% | 49% | -6.5% | 15% |
| Layer 1 only: washed out | 3,455 | 128.5 | +3.8% | +10.6% | +13.8% | 66% | +1.9% | 54% | -11.2% | 31% |
| Layer 1 + rsi_cross only | 3,393 | 126.2 | +3.9% | +10.3% | +13.7% | 65% | +2.7% | 55% | -11.5% | 32% |
| Layer 1 + divergence only | 1,427 | 53.1 | +4.1% | +10.0% | +15.7% | 65% | +3.0% | 56% | -11.7% | 31% |
| Layer 1 + macd_cross only | 2,710 | 100.8 | +3.4% | +8.2% | +12.8% | 62% | +2.2% | 54% | -11.8% | 33% |
| Layer 1 + ema20_reclaim only | 1,312 | 48.8 | +4.5% | +8.0% | +12.1% | 61% | +2.0% | 54% | -11.3% | 31% |
| Layer 1 + cdc_turn only | 2,497 | 92.9 | +2.7% | +7.8% | +13.5% | 61% | +1.6% | 54% | -12.0% | 33% |
| First proposal (≥ 25% drop + ≥ 2 triggers) | 6,551 | 243.7 | +2.5% | +6.4% | +9.4% | 63% | +0.3% | 51% | -9.1% | 23% |
| **Bottoming** (≥ 40% drop + ≥ 1 trigger) | 3,322 | 123.6 | +3.9% | +10.3% | +14.0% | 65% | +2.4% | 55% | -11.3% | 31% |
| **Bottoming during a market downtrend** | 1,934 | 71.9 | +5.9% | +13.8% | +18.1% | 69% | +3.0% | 56% | -11.1% | 31% |
| **Turnaround confirmed** | 857 | 31.9 | +3.4% | +4.7% | +12.4% | 60% | -0.3% | 49% | -9.5% | 23% |

## 2b. Out-of-sample check

The thresholds were picked by looking at the whole period, which can flatter them. Here each signal is scored separately on 2000–2012 and on 2013–2026: a real edge should show up in both halves.

| Signal | Signals ≤ 2012 | Median 60d | Median excess 60d | Beat market 60d | Signals > 2012 | Median 60d | Median excess 60d | Beat market 60d | Median worst dip 60d |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Any day, same stocks (baseline) | 1,263,204 | +3.2% | -0.8% | 47% | 1,659,592 | +3.2% | -0.7% | 47% | -5.7% |
| First proposal (≥ 25% drop + ≥ 2 triggers) | 3,210 | +5.2% | +1.0% | 52% | 3,341 | +7.1% | -0.5% | 49% | -7.9% |
| **Bottoming** (≥ 40% drop + ≥ 1 trigger) | 1,945 | +7.7% | +2.6% | 55% | 1,377 | +12.9% | +2.1% | 55% | -9.3% |
| **Bottoming during a market downtrend** | 1,208 | +9.9% | +3.0% | 56% | 726 | +18.7% | +2.8% | 56% | -8.4% |
| **Turnaround confirmed** | 499 | +4.6% | +0.7% | 51% | 358 | +5.2% | -0.9% | 47% | -7.8% |
| ≥ 50% drop + ≥ 1 trigger | 1,162 | +10.6% | +4.2% | 57% | 533 | +15.6% | +4.2% | 58% | -10.7% |
| ≥ 40% drop + divergence | 811 | +4.4% | +3.2% | 56% | 616 | +14.7% | +2.8% | 56% | -8.1% |

## 3. Your criteria

| Your criterion | How it is tested |
| --- | --- |
| Turnaround signal | *Early:* RSI back above 30, MACD cross below zero, CDC red → aqua/blue, or first close above EMA20 — within the last 3 days. *Late:* "Turnaround confirmed" (close above EMA50 with CDC green, see §1). |
| Bullish divergence | The `divergence` trigger (§1), within the last 3 days. |
| RSI near 30 | RSI(14) below 30 at some point in the last 10 days. |
| High volume buying / selling | Daily volume vs. its own 50-day average. Selling: a down day on ≥ 2× (or ≥ 3×) average volume in the last 10 days. Buying: an up day on ≥ 1.5× (or ≥ 2×) average volume in the last 3 days. |
| Fundamentals better than their 5-year average | The screener's 7 metrics (P/E, P/BV, D/E, ROE, ROA, revenue, net profit) rebuilt *as they were known on each date* from SEC EDGAR annual filings (`jobs/edgar_fundamentals.py`); score = how many of the 7 beat the stock's own 5-year average. P/E and P/BV count only when positive; net profit must also be positive. |

Volume is tested from 2000; fundamentals only from 2012, because SEC filings in machine-readable form start in 2009 and a 5-year average needs at least 3 reported years.

### 3a. High volume (on top of Bottoming)

| Signal | 2000–12 signals | 2000–12 median 60d | 2000–12 win | 2000–12 excess | 2000–12 beat mkt | 2013–26 signals | 2013–26 median 60d | 2013–26 win | 2013–26 excess | 2013–26 beat mkt | Worst dip 60d | Dip ≥ 20% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bottoming | 1,945 | +7.7% | 60% | +2.6% | 55% | 1,377 | +12.9% | 72% | +2.1% | 55% | -11.3% | 31% |
| + high-volume selling (down day ≥ 2× avg volume, last 10 days) | 1,001 | +7.6% | 60% | +2.6% | 56% | 759 | +13.8% | 74% | +1.8% | 54% | -11.8% | 31% |
| + selling climax (down day ≥ 3× avg volume, last 10 days) | 508 | +8.3% | 61% | +2.9% | 56% | 330 | +14.2% | 76% | +4.4% | 61% | -11.2% | 31% |
| + high-volume buying (up day ≥ 1.5× avg volume, last 3 days) | 711 | +6.3% | 59% | +2.0% | 54% | 515 | +15.8% | 77% | +1.7% | 53% | -12.7% | 33% |
| + heavy buying (up day ≥ 2× avg volume, last 3 days) | 321 | +3.8% | 56% | +0.8% | 52% | 236 | +16.6% | 80% | +3.0% | 58% | -13.5% | 37% |
| + either high-volume selling or buying | 1,231 | +7.6% | 59% | +2.4% | 55% | 885 | +13.6% | 74% | +1.5% | 53% | -11.9% | 31% |
| + neither (quiet volume) | 714 | +8.6% | 61% | +2.7% | 53% | 492 | +11.2% | 69% | +3.7% | 58% | -10.3% | 30% |

### 3b. Fundamentals vs. their own 5-year average (on top of Bottoming)

Fundamentals data was available for 71% of Bottoming signals in 2012–2018, 83% of Bottoming signals in 2019–2026 (the rest are newer listings or filers whose tags couldn't be matched).

| Signal | 2012–18 signals | 2012–18 median 60d | 2012–18 win | 2012–18 excess | 2012–18 beat mkt | 2019–26 signals | 2019–26 median 60d | 2019–26 win | 2019–26 excess | 2019–26 beat mkt | Worst dip 60d | Dip ≥ 20% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bottoming (all) | 326 | +8.3% | 68% | +2.4% | 56% | 1,102 | +13.8% | 73% | +2.0% | 54% | -9.4% | 22% |
| Bottoming with fundamentals data | 232 | +10.7% | 71% | +3.7% | 58% | 914 | +13.5% | 72% | +2.0% | 54% | -9.5% | 21% |
| + ≥ 3 of 7 metrics better than their 5y avg | 179 | +10.8% | 74% | +4.3% | 60% | 775 | +13.5% | 72% | +2.1% | 54% | -9.6% | 21% |
| + ≥ 4 of 7 metrics better than their 5y avg | 144 | +11.7% | 76% | +5.0% | 64% | 650 | +13.2% | 72% | +2.1% | 54% | -9.4% | 20% |
| + ≥ 5 of 7 metrics better than their 5y avg | 107 | +10.2% | 75% | +3.4% | 62% | 518 | +13.2% | 72% | +1.9% | 54% | -9.1% | 18% |
| + ≥ 6 of 7 metrics better than their 5y avg | 61 | +10.7% | 74% | +4.8% | 64% | 326 | +12.8% | 72% | +1.9% | 54% | -8.2% | 17% |
| + only ≤ 2 of 7 better (weak) | 53 | +5.2% | 62% | +2.0% | 51% | 139 | +13.7% | 69% | +0.2% | 51% | -9.2% | 23% |
| + P/E better than 5y avg | 153 | +8.3% | 72% | +3.1% | 58% | 618 | +13.3% | 73% | +0.9% | 52% | -9.0% | 18% |
| + P/E not better | 40 | +11.0% | 70% | +4.1% | 57% | 151 | +14.1% | 67% | +3.0% | 54% | -10.4% | 26% |
| + P/BV better than 5y avg | 168 | +8.5% | 71% | +2.9% | 56% | 728 | +13.7% | 73% | +1.3% | 53% | -9.5% | 20% |
| + P/BV not better | 56 | +9.2% | 68% | +3.0% | 59% | 151 | +9.6% | 63% | +2.4% | 50% | -10.4% | 29% |
| + D/E (liabilities / equity) better than 5y avg | 82 | +11.0% | 76% | +6.1% | 63% | 470 | +13.5% | 72% | +2.2% | 54% | -8.5% | 19% |
| + D/E (liabilities / equity) not better | 150 | +8.3% | 69% | +2.0% | 55% | 444 | +13.4% | 72% | +1.3% | 53% | -10.0% | 23% |
| + ROE better than 5y avg | 122 | +11.6% | 73% | +3.3% | 60% | 495 | +13.3% | 72% | +2.2% | 54% | -9.9% | 21% |
| + ROE not better | 110 | +9.5% | 69% | +4.1% | 55% | 419 | +14.1% | 72% | +1.6% | 53% | -9.0% | 21% |
| + ROA better than 5y avg | 114 | +11.8% | 74% | +4.2% | 62% | 500 | +13.2% | 71% | +2.5% | 55% | -9.6% | 21% |
| + ROA not better | 118 | +7.9% | 69% | +2.9% | 53% | 414 | +14.2% | 73% | +0.6% | 51% | -9.3% | 21% |
| + Revenue better than 5y avg | 169 | +12.4% | 74% | +5.1% | 62% | 761 | +13.4% | 71% | +2.2% | 54% | -9.7% | 22% |
| + Revenue not better | 43 | +4.9% | 65% | -2.8% | 47% | 133 | +14.1% | 73% | +0.2% | 51% | -8.4% | 18% |
| + Net profit better than 5y avg | 140 | +10.7% | 75% | +4.3% | 62% | 601 | +13.2% | 72% | +2.2% | 54% | -9.1% | 20% |
| + Net profit not better | 92 | +9.5% | 65% | +2.3% | 51% | 313 | +14.4% | 72% | +1.0% | 52% | -9.8% | 24% |

### 3c. Your recipe: all criteria together

All five must be true on the same day: RSI near 30, bullish divergence, a turnaround trigger, high volume (selling ≥ 2× or buying ≥ 1.5×) and ≥ 4 of 7 fundamentals better than their 5-year average. There is no drawdown requirement unless stated. The "without …" rows drop one criterion at a time, to show what each one adds.

| Signal | 2012–18 signals | 2012–18 median 60d | 2012–18 win | 2012–18 excess | 2012–18 beat mkt | 2019–26 signals | 2019–26 median 60d | 2019–26 win | 2019–26 excess | 2019–26 beat mkt | Worst dip 60d | Dip ≥ 20% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Your recipe** (all five) | 288 | +6.6% | 77% | +1.2% | 55% | 574 | +8.2% | 71% | -2.0% | 44% | -6.5% | 10% |
| Your recipe + ≥ 40% drop & below EMA200 | 29 | +13.5% | 86% | +5.5% | 66% | 169 | +17.9% | 77% | -0.1% | 50% | -8.2% | 17% |
| Your recipe without RSI near 30 | 682 | +5.0% | 69% | +0.4% | 51% | 1,196 | +6.1% | 65% | -1.4% | 45% | -6.4% | 10% |
| Your recipe without bullish divergence | 1,826 | +4.9% | 66% | -0.2% | 49% | 2,928 | +4.6% | 63% | -0.9% | 47% | -5.9% | 12% |
| Your recipe without turnaround trigger | 356 | +6.1% | 74% | +0.6% | 53% | 735 | +8.3% | 69% | -1.9% | 46% | -6.2% | 11% |
| Your recipe without high volume | 498 | +6.3% | 74% | +1.3% | 55% | 911 | +6.5% | 67% | -1.6% | 45% | -6.2% | 9% |
| Your recipe without fundamentals ≥ 4/7 | 602 | +5.7% | 71% | +0.4% | 51% | 956 | +8.6% | 70% | -1.4% | 45% | -6.6% | 11% |
| Your recipe, buying at Turnaround confirmed instead | 114 | +4.4% | 66% | -0.6% | 48% | 210 | +5.6% | 66% | -0.8% | 47% | -6.3% | 10% |
| Bottoming (reference) | 326 | +8.3% | 68% | +2.4% | 56% | 1,102 | +13.8% | 73% | +2.0% | 54% | -9.4% | 22% |

Without the fundamentals criterion the recipe can be tested back to 2000:

| Signal | 2000–12 signals | 2000–12 median 60d | 2000–12 win | 2000–12 excess | 2000–12 beat mkt | 2013–26 signals | 2013–26 median 60d | 2013–26 win | 2013–26 excess | 2013–26 beat mkt | Worst dip 60d | Dip ≥ 20% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| RSI near 30 + divergence + turnaround + high volume | 1,117 | +3.9% | 60% | +0.3% | 51% | 1,492 | +7.1% | 70% | -0.8% | 47% | -7.5% | 17% |
| … + ≥ 40% drop & below EMA200 | 363 | +3.4% | 55% | +2.1% | 55% | 325 | +15.7% | 77% | +1.9% | 53% | -12.0% | 31% |
| Bottoming (reference) | 1,945 | +7.7% | 60% | +2.6% | 55% | 1,377 | +12.9% | 72% | +2.1% | 55% | -11.3% | 31% |

## 4. Putting it together: rank the Bottoming signals

Each Bottoming signal gets one point for each of these:

- `market_washout` — At least 10% of all stocks have RSI < 30 that day (market-wide selloff)
- `very_deep` — At least 50% below the 52-week high
- `long_term_winner` — Still above its price of 3 years ago
- `divergence` — Bullish RSI divergence in the last 3 days
- `selling_climax` — A down day on >= 3x average volume in the last 10 days

Each point on its own:

| Signal | 2000–12 signals | 2000–12 median 60d | 2000–12 win | 2000–12 excess | 2000–12 beat mkt | 2013–26 signals | 2013–26 median 60d | 2013–26 win | 2013–26 excess | 2013–26 beat mkt | Worst dip 60d | Dip ≥ 20% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bottoming | 1,945 | +7.7% | 60% | +2.6% | 55% | 1,377 | +12.9% | 72% | +2.1% | 55% | -11.3% | 31% |
| + At least 10% of all stocks have RSI < 30 that day (market-wide selloff) | 586 | +13.5% | 68% | +3.7% | 56% | 461 | +21.2% | 85% | +3.4% | 57% | -8.5% | 24% |
| + At least 50% below the 52-week high | 891 | +12.2% | 61% | +5.2% | 58% | 357 | +15.3% | 71% | +4.3% | 58% | -14.2% | 40% |
| + Still above its price of 3 years ago | 551 | +7.1% | 61% | +2.9% | 57% | 470 | +11.0% | 70% | +3.9% | 59% | -10.7% | 30% |
| + Bullish RSI divergence in the last 3 days | 299 | +4.4% | 58% | +2.9% | 57% | 305 | +17.0% | 76% | +2.3% | 55% | -10.3% | 29% |
| + A down day on >= 3x average volume in the last 10 days | 508 | +8.3% | 61% | +2.9% | 56% | 330 | +14.2% | 76% | +4.4% | 61% | -11.2% | 31% |

Points combined with the fundamentals filter (*not weak* = at least 3 of the 7 metrics better than their 5-year average):

| Signal | 2012–18 signals | 2012–18 median 60d | 2012–18 win | 2012–18 excess | 2012–18 beat mkt | 2019–26 signals | 2019–26 median 60d | 2019–26 win | 2019–26 excess | 2019–26 beat mkt | Worst dip 60d | Dip ≥ 20% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Any day (baseline) | 796,982 | +3.5% | 64% | -0.3% | 48% | 970,640 | +2.9% | 59% | -1.0% | 47% | -5.6% | 9% |
| Bottoming | 326 | +8.3% | 68% | +2.4% | 56% | 1,102 | +13.8% | 73% | +2.0% | 54% | -9.4% | 22% |
| Bottoming + fundamentals not weak (≥ 3/7) | 179 | +10.8% | 74% | +4.3% | 60% | 775 | +13.5% | 72% | +2.1% | 54% | -9.6% | 21% |
| Bottoming + ≥ 2 points | 150 | +12.9% | 75% | +4.2% | 62% | 480 | +19.9% | 76% | +3.9% | 56% | -9.6% | 21% |
| **Good:** Bottoming + ≥ 2 points + fundamentals not weak | 84 | +14.2% | 81% | +5.8% | 65% | 352 | +18.7% | 76% | +3.8% | 57% | -9.9% | 20% |
| **Strong:** Bottoming + ≥ 3 points | 44 | +17.9% | 82% | +6.1% | 66% | 130 | +33.0% | 85% | +10.8% | 67% | -7.4% | 18% |
| Bottoming + ≥ 3 points + fundamentals not weak | 25 | +18.1% | 84% | +6.4% | 64% | 89 | +33.4% | 86% | +10.4% | 67% | -8.2% | 16% |
| Your recipe (for comparison) | 288 | +6.6% | 77% | +1.2% | 55% | 574 | +8.2% | 71% | -2.0% | 44% | -6.5% | 10% |

### Trading it: take profit +30%, stop-loss −35%, or sell after 250 trading days (signals from 2012)

| Signal | Trades | Win rate | Average | Median | Worst 10% | Avg days held |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bottoming | 1,245 | 75% | +15.4% | +30.7% | -36.2% | 110 |
| Bottoming + fundamentals not weak (≥ 3/7) | 813 | 76% | +16.0% | +30.7% | -36.0% | 113 |
| Bottoming + ≥ 2 points | 556 | 82% | +20.0% | +31.0% | -35.7% | 95 |
| **Good:** Bottoming + ≥ 2 points + fundamentals not weak | 378 | 83% | +21.0% | +31.1% | -35.2% | 98 |
| **Strong:** Bottoming + ≥ 3 points | 154 | 86% | +22.1% | +31.1% | -23.0% | 78 |
| Bottoming + ≥ 3 points + fundamentals not weak | 100 | 85% | +21.6% | +31.1% | -25.3% | 77 |
| Your recipe (for comparison) | 774 | 74% | +14.2% | +30.1% | -22.0% | 164 |

## 5. Sensitivity — Bottoming thresholds

Each row changes the drawdown threshold, RSI oversold level and the number of triggers required; everything else stays at the defaults.

| Drawdown ≥ | RSI < | Triggers ≥ | Signals | Per year | Median 60d | Win 60d | Median excess 60d | Beat market 60d | Median excess 120d | Median worst dip 60d |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 20% | 25 | 1 | 5,531 | 205.8 | +7.1% | 66% | +0.6% | 51% | -1.1% | -8.0% |
| 20% | 25 | 2 | 3,758 | 139.8 | +6.6% | 64% | +0.0% | 50% | -2.2% | -8.5% |
| 20% | 25 | 3 | 1,824 | 67.9 | +5.9% | 63% | +0.0% | 50% | -2.3% | -9.3% |
| 20% | 30 | 1 | 10,595 | 394.2 | +5.9% | 63% | +0.0% | 50% | -1.5% | -8.3% |
| 20% | 30 | 2 | 8,528 | 317.3 | +5.9% | 63% | -0.1% | 50% | -1.6% | -8.4% |
| 20% | 30 | 3 | 5,115 | 190.3 | +5.9% | 62% | +0.2% | 51% | -1.4% | -8.7% |
| 20% | 35 | 1 | 15,157 | 563.9 | +5.4% | 63% | -0.3% | 49% | -1.5% | -8.4% |
| 20% | 35 | 2 | 13,896 | 517.0 | +5.4% | 62% | -0.2% | 49% | -1.4% | -8.3% |
| 20% | 35 | 3 | 9,921 | 369.1 | +5.4% | 62% | +0.0% | 50% | -1.3% | -8.6% |
| 25% | 25 | 1 | 4,339 | 161.4 | +7.9% | 66% | +1.0% | 53% | -0.6% | -9.0% |
| 25% | 25 | 2 | 2,970 | 110.5 | +7.4% | 65% | +0.4% | 51% | -1.8% | -9.2% |
| 25% | 25 | 3 | 1,445 | 53.8 | +7.5% | 64% | +1.0% | 52% | -2.2% | -9.7% |
| 25% | 30 | 1 | 8,140 | 302.8 | +7.0% | 64% | +0.5% | 51% | -1.0% | -9.2% |
| 25% | 30 | 2 | 6,551 | 243.7 | +6.4% | 63% | +0.3% | 51% | -1.2% | -9.1% |
| 25% | 30 | 3 | 3,941 | 146.6 | +6.7% | 62% | +0.4% | 51% | -1.3% | -9.3% |
| 25% | 35 | 1 | 11,528 | 428.9 | +6.4% | 63% | -0.1% | 50% | -1.3% | -9.1% |
| 25% | 35 | 2 | 10,519 | 391.3 | +6.0% | 62% | -0.0% | 50% | -1.2% | -9.0% |
| 25% | 35 | 3 | 7,491 | 278.7 | +6.2% | 62% | +0.3% | 51% | -1.1% | -9.3% |
| 30% | 25 | 1 | 3,389 | 126.1 | +8.7% | 66% | +1.5% | 53% | +0.0% | -9.9% |
| 30% | 25 | 2 | 2,311 | 86.0 | +8.4% | 65% | +0.8% | 52% | -1.2% | -9.9% |
| 30% | 25 | 3 | 1,119 | 41.6 | +7.9% | 64% | +1.1% | 53% | -2.2% | -10.7% |
| 30% | 30 | 1 | 6,147 | 228.7 | +7.9% | 65% | +0.9% | 52% | -0.4% | -10.0% |
| 30% | 30 | 2 | 4,937 | 183.7 | +7.0% | 64% | +0.7% | 52% | -0.9% | -9.9% |
| 30% | 30 | 3 | 2,974 | 110.6 | +7.6% | 63% | +1.1% | 53% | -1.2% | -10.2% |
| 30% | 35 | 1 | 8,515 | 316.8 | +7.4% | 64% | +0.3% | 51% | -1.0% | -9.8% |
| 30% | 35 | 2 | 7,761 | 288.7 | +6.9% | 63% | +0.3% | 51% | -0.7% | -9.8% |
| 30% | 35 | 3 | 5,544 | 206.2 | +6.8% | 62% | +0.8% | 52% | -0.5% | -9.9% |
| 40% | 25 | 1 | 1,928 | 71.7 | +11.0% | 67% | +2.7% | 55% | +1.4% | -11.5% |
| 40% | 25 | 2 | 1,308 | 48.7 | +11.1% | 65% | +2.5% | 55% | +1.3% | -11.3% |
| 40% | 25 | 3 | 599 | 22.3 | +10.0% | 65% | +2.8% | 56% | +1.3% | -12.8% |
| 40% | 30 | 1 ◀ default | 3,322 | 123.6 | +10.3% | 65% | +2.4% | 55% | +1.1% | -11.3% |
| 40% | 30 | 2 | 2,661 | 99.0 | +8.6% | 63% | +2.1% | 54% | +1.0% | -11.8% |
| 40% | 30 | 3 | 1,611 | 59.9 | +8.9% | 63% | +2.5% | 54% | +1.4% | -11.5% |
| 40% | 35 | 1 | 4,471 | 166.3 | +8.9% | 63% | +1.2% | 53% | +0.1% | -11.4% |
| 40% | 35 | 2 | 4,107 | 152.8 | +8.3% | 62% | +1.3% | 53% | +0.9% | -11.6% |
| 40% | 35 | 3 | 2,957 | 110.0 | +8.3% | 62% | +2.1% | 54% | +1.6% | -11.5% |
| 50% | 25 | 1 | 986 | 36.7 | +14.5% | 67% | +5.6% | 60% | +3.2% | -13.7% |
| 50% | 25 | 2 | 666 | 24.8 | +14.3% | 66% | +5.7% | 60% | +1.9% | -12.8% |
| 50% | 25 | 3 | 302 | 11.2 | +13.2% | 67% | +6.4% | 61% | +0.3% | -14.1% |
| 50% | 30 | 1 | 1,695 | 63.1 | +12.2% | 64% | +4.2% | 57% | +3.3% | -13.7% |
| 50% | 30 | 2 | 1,335 | 49.7 | +10.5% | 63% | +4.9% | 58% | +3.2% | -14.2% |
| 50% | 30 | 3 | 788 | 29.3 | +11.3% | 65% | +5.8% | 60% | +4.3% | -13.0% |
| 50% | 35 | 1 | 2,287 | 85.1 | +10.8% | 63% | +2.9% | 55% | +2.6% | -14.3% |
| 50% | 35 | 2 | 2,060 | 76.6 | +9.7% | 62% | +3.5% | 56% | +3.7% | -13.8% |
| 50% | 35 | 3 | 1,486 | 55.3 | +10.1% | 62% | +3.6% | 57% | +4.1% | -13.2% |

## 6. Turnaround confirmation window

| Signal | Signals | Per year | Median 20d | Median 60d | Median 120d | Win 60d | Median excess 60d | Beat market 60d | Median worst dip 60d | Dip ≥ 20% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Confirm within 20 days | 583 | 21.7 | +4.1% | +6.1% | +13.2% | 62% | -0.2% | 50% | -8.3% | 23% |
| Confirm within 30 days (default) | 857 | 31.9 | +3.4% | +4.7% | +12.4% | 60% | -0.3% | 49% | -9.5% | 23% |
| Confirm within 60 days | 1,009 | 37.5 | +2.7% | +5.2% | +12.7% | 60% | -0.1% | 50% | -9.4% | 23% |

## 7. When does it work?

### By market regime

Market = equal-weight index of the same stocks, above or below its 200-day average on the signal date.

| Bottoming | Signals | Median 60d | Win 60d | Median excess 60d | Beat market 60d | Median worst dip 60d |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Market uptrend | 1,388 | +5.5% | 59% | +1.5% | 52% | -11.7% |
| Market downtrend | 1,934 | +13.8% | 69% | +3.0% | 56% | -11.1% |

| Turnaround confirmed | Signals | Median 60d | Win 60d | Median excess 60d | Beat market 60d | Median worst dip 60d |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Market uptrend | 444 | +4.1% | 59% | -0.8% | 48% | -9.3% |
| Market downtrend | 413 | +6.1% | 60% | +0.6% | 51% | -9.6% |

### By how far the stock had fallen (Bottoming)

| Drawdown from 52w high | Signals | Median 60d | Win 60d | Median excess 60d | Beat market 60d | Median worst dip 60d |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 40–50% | 2,074 | +9.3% | 65% | +1.3% | 53% | -10.1% |
| 50–70% | 930 | +12.5% | 64% | +4.1% | 57% | -13.2% |
| 70%+ | 318 | +17.5% | 62% | +9.0% | 60% | -21.7% |

### By sector (Bottoming)

| Sector | Signals | Median 60d | Win 60d | Median excess 60d | Beat market 60d | Median worst dip 60d |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Communication Services | 162 | +5.3% | 58% | +2.5% | 53% | -9.9% |
| Consumer Discretionary | 411 | +9.1% | 63% | +2.6% | 55% | -11.9% |
| Consumer Staples | 107 | +7.6% | 69% | +1.4% | 53% | -7.3% |
| Energy | 194 | +13.8% | 69% | +4.4% | 59% | -11.9% |
| Financials | 423 | +13.8% | 72% | +2.1% | 55% | -11.3% |
| Health Care | 390 | +9.5% | 64% | +4.1% | 55% | -9.5% |
| Industrials | 430 | +13.3% | 71% | +3.2% | 57% | -9.9% |
| Information Technology | 766 | +8.7% | 60% | +2.6% | 55% | -14.1% |
| Materials | 165 | +9.6% | 64% | +0.4% | 51% | -9.0% |
| Real Estate | 149 | +8.2% | 58% | -2.6% | 47% | -13.9% |
| Utilities | 125 | +8.6% | 65% | +1.2% | 51% | -10.2% |

### By year

| Year | Bottoming signals | Median 60d | Median excess 60d | Beat market 60d | Confirmed signals | Median 60d | Median excess 60d | Beat market 60d |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2000 | 266 | +11.6% | +3.6% | 58% | 69 | +3.2% | -2.2% | 46% |
| 2001 | 203 | +16.2% | +5.8% | 60% | 69 | +8.8% | -1.1% | 49% |
| 2002 | 287 | -0.3% | -0.6% | 49% | 65 | +0.9% | +2.4% | 57% |
| 2003 | 88 | +20.6% | +3.7% | 59% | 29 | +19.2% | +3.5% | 52% |
| 2004 | 42 | +7.3% | +0.7% | 50% | 13 | +0.2% | -6.6% | 23% |
| 2005 | 45 | +8.6% | -1.5% | 47% | 11 | -3.0% | -10.2% | 36% |
| 2006 | 36 | +11.7% | +4.4% | 67% | 10 | +16.9% | +7.9% | 70% |
| 2007 | 53 | -7.1% | -3.7% | 38% | 7 | -3.8% | -1.4% | 14% |
| 2008 | 540 | -5.8% | +2.3% | 55% | 91 | -12.2% | +0.7% | 51% |
| 2009 | 220 | +31.2% | +3.0% | 56% | 101 | +13.0% | +1.6% | 56% |
| 2010 | 26 | +14.9% | +4.1% | 65% | 7 | +14.4% | +9.3% | 57% |
| 2011 | 88 | +10.3% | +2.8% | 55% | 16 | +9.7% | +4.7% | 56% |
| 2012 | 51 | +3.9% | -1.3% | 47% | 11 | +4.2% | +1.8% | 55% |
| 2013 | 8 | +6.2% | -1.5% | 38% | 4 | +15.8% | +10.5% | 100% |
| 2014 | 17 | +4.9% | +1.0% | 53% | 3 | +26.5% | +22.0% | 100% |
| 2015 | 75 | -1.5% | -2.0% | 48% | 20 | -6.3% | -1.1% | 45% |
| 2016 | 77 | +15.0% | +3.1% | 58% | 24 | +10.5% | +4.9% | 67% |
| 2017 | 12 | +7.9% | +5.9% | 58% | 3 | +37.6% | +31.3% | 67% |
| 2018 | 86 | +12.4% | +6.4% | 66% | 11 | +3.0% | +1.3% | 64% |
| 2019 | 62 | +3.8% | -2.1% | 45% | 39 | +3.0% | -6.6% | 33% |
| 2020 | 288 | +32.0% | +2.3% | 57% | 80 | +14.0% | -0.2% | 49% |
| 2021 | 21 | -12.6% | -8.0% | 29% | 5 | -8.1% | -7.5% | 0% |
| 2022 | 248 | +6.9% | +1.8% | 56% | 53 | -3.8% | -0.8% | 47% |
| 2023 | 104 | +11.8% | +3.2% | 56% | 23 | +4.1% | -4.7% | 26% |
| 2024 | 54 | -0.3% | -5.0% | 46% | 11 | -5.8% | -4.1% | 36% |
| 2025 | 148 | +16.7% | +5.9% | 57% | 44 | +4.8% | -0.2% | 50% |
| 2026 | 177 | +6.4% | +1.2% | 51% | 38 | +2.7% | +0.1% | 50% |

## 8. Latest Bottoming signals in the data

| Date | Symbol | Below 52w high | Triggers | Points | Fundamentals | Tier | 20d after | 60d after |
| --- | --- | ---: | --- | --- | ---: | --- | ---: | ---: |
| 2026-11-20 | NFLX | 48% | divergence | market_washout, long_term_winner, divergence | 6/7 | Strong | - | - |
| 2026-11-19 | TWLO | 41% | divergence | long_term_winner, divergence | 4/7 | Good | - | - |
| 2026-11-19 | FSLR | 52% | rsi_cross | very_deep, long_term_winner | 7/7 | Good | - | - |
| 2026-11-17 | APTV | 57% | rsi_cross | very_deep | 2/7 | - | - | - |
| 2026-11-11 | TPL | 48% | rsi_cross | long_term_winner, selling_climax | 3/7 | Good | - | - |
| 2026-11-11 | FIS | 55% | rsi_cross, divergence | very_deep, divergence, selling_climax | 6/7 | Strong | - | - |
| 2026-11-09 | CAT | 44% | rsi_cross | long_term_winner, selling_climax | 3/7 | Good | - | - |
| 2026-11-09 | MRVL | 51% | rsi_cross | very_deep, long_term_winner | 4/7 | Good | - | - |
| 2026-11-09 | LITE | 47% | rsi_cross | long_term_winner, selling_climax | 2/7 | - | - | - |
| 2026-11-09 | RDDT | 61% | rsi_cross | very_deep, selling_climax | n/a | - | - | - |
| 2026-11-09 | DELL | 41% | rsi_cross | long_term_winner | n/a | - | - | - |
| 2026-11-09 | GLW | 55% | rsi_cross | very_deep, long_term_winner | 4/7 | Good | - | - |
| 2026-11-09 | MCHP | 40% | rsi_cross | selling_climax | 2/7 | - | - | - |
| 2026-11-06 | FIX | 51% | rsi_cross, divergence | very_deep, long_term_winner, divergence, selling_climax | 4/7 | Strong | - | - |
| 2026-11-06 | AXON | 52% | cdc_turn | very_deep, long_term_winner, selling_climax | 2/7 | Strong | - | - |

## 9. Example alerts

### What an alert looks like (latest Strong / Good signals)

This is the information the daily alert would carry for each stock. *Since signal* is from the next day's close (the assumed entry) to 2026-11-20. Fundamentals are shown as current (5-year average), formatted like the movers table; *Fundamentals* is how many of the 7 beat their 5-year average. The plan for each alert: take profit at +30%, stop-loss at −35%, otherwise sell after 250 trading days (~1 year).

| Date | Symbol | Tier | Close | Below 52w high | RSI | Points | Fundamentals | ROE% (5y) | Net Profit (5y) | Since signal | P/E (5y) | P/BV (5y) | D/E (5y) | ROA% (5y) | Revenue (5y) |
| --- | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026-11-20 | NFLX | **Strong** | 56.73 | 48% | 27 | market_washout, long_term_winner, divergence | 6/7 | 41.26% (31.33%) | 10.98B (6.94B) | - | 22.42 (26.19) | 9.26 (8.83) | 1.09 (1.36) | 19.75% (13.56%) | 45.18B (35.84B) |
| 2026-11-19 | FSLR | Good | 151.95 | 52% | 31 | very_deep, long_term_winner | 7/7 | 16.02% (10.35%) | 1.53B (815.1M) | - | 10.69 (18.80) | 1.71 (2.48) | 0.40 (0.42) | 11.47% (7.19%) | 5.22B (3.66B) |
| 2026-11-19 | TWLO | Good | 178.78 | 41% | 29 | long_term_winner, divergence | 4/7 | 0.43% (-6.37%) | 34.0M (-659.2M) | - | 851.33 (-) | 3.65 (2.32) | 0.25 (0.21) | 0.35% (-5.36%) | 5.07B (4.07B) |
| 2026-11-11 | TPL | Good | 281.42 | 48% | 31 | long_term_winner, selling_climax | 3/7 | 33.00% (42.23%) | 481.4M (411.5M) | -4.9% | 40.38 (28.93) | 13.32 (11.42) | 0.11 (0.13) | 29.65% (37.46%) | 798.2M (650.8M) |
| 2026-11-11 | FIS | **Strong** | 30.21 | 55% | 37 | very_deep, divergence, selling_climax | 6/7 | 2.75% (-16.72%) | 382.0M (-4.23B) | -8.9% | 41.38 (94.97) | 1.14 (2.03) | 1.41 (1.30) | 1.14% (-6.53%) | 10.68B (9.94B) |
| 2026-11-09 | GLW | Good | 115.95 | 55% | 39 | very_deep, long_term_winner | 4/7 | 13.52% (9.94%) | 1.60B (1.18B) | -15.8% | 63.36 (44.88) | 8.55 (3.48) | 1.62 (1.52) | 5.15% (3.96%) | 15.63B (13.92B) |
| 2026-11-09 | CAT | Good | 598.88 | 44% | 33 | long_term_winner, selling_climax | 3/7 | 41.67% (46.30%) | 8.88B (8.64B) | -12.7% | 31.84 (19.61) | 13.27 (8.89) | 3.62 (3.76) | 9.01% (9.83%) | 67.59B (61.97B) |
| 2026-11-09 | MRVL | Good | 154.60 | 51% | 32 | very_deep, long_term_winner | 4/7 | 18.66% (0.41%) | 2.67B (53.4M) | -20.8% | 50.36 (-) | 9.40 (4.35) | 0.56 (0.47) | 11.98% (0.11%) | 8.19B (5.97B) |
| 2026-11-06 | FIX | **Strong** | 1017.50 | 51% | 31 | very_deep, long_term_winner, divergence, selling_climax | 4/7 | 41.76% (28.02%) | 1.02B (451.5M) | -6.4% | 35.23 (25.25) | 14.71 (7.36) | 1.63 (1.66) | 15.88% (10.54%) | - (4.86B) |
| 2026-11-06 | AXON | **Strong** | 313.00 | 52% | 24 | very_deep, long_term_winner, selling_climax | 2/7 | 3.84% (7.42%) | 124.7M (153.6M) | -4.0% | 207.28 (173.13) | 7.95 (13.18) | 1.16 (1.01) | 1.78% (3.44%) | 2.78B (1.70B) |
| 2026-11-05 | STX | **Strong** | 466.53 | 57% | 25 | very_deep, long_term_winner, divergence | 6/7 | 146.93% (622.67%) | 3.18B (1.59B) | -0.9% | 33.56 (34.18) | 49.30 (87.48) | 3.60 (32.47) | 31.93% (17.63%) | 12.20B (10.20B) |
| 2026-11-05 | MU | Good | 656.39 | 46% | 27 | long_term_winner, divergence | 4/7 | 15.76% (7.00%) | 8.54B (3.61B) | -13.8% | 86.48 (43.60) | 13.63 (1.97) | 0.53 (0.44) | 10.31% (5.08%) | 37.38B (27.30B) |

### How past alerts played out (the 20 most recent with a full year of results)

Not hand-picked: these are simply the latest Strong / Good alerts old enough for the +30% / −35% / 250-day plan to have finished.

| Signal date | Symbol | Tier | Bought at | Sold on | Sold at | Result | How it ended | Days held |
| --- | --- | --- | ---: | --- | ---: | ---: | --- | ---: |
| 2025-04-04 | MGM | Good | 26.30 | 2025-05-12 | 34.66 | +31.8% | take profit | 24 |
| 2025-04-04 | STX | **Strong** | 68.66 | 2025-04-30 | 91.03 | +32.6% | take profit | 16 |
| 2025-04-04 | ARES | **Strong** | 124.73 | 2025-05-08 | 165.85 | +33.0% | take profit | 22 |
| 2025-04-04 | HPQ | **Strong** | 23.38 | 2026-04-07 | 18.61 | -20.4% | time limit | 250 |
| 2025-04-04 | NTAP | Good | 77.07 | 2025-05-16 | 100.53 | +30.4% | take profit | 28 |
| 2025-04-04 | CEG | **Strong** | 179.79 | 2025-05-01 | 240.62 | +33.8% | take profit | 17 |
| 2025-04-04 | BBY | Good | 61.23 | 2025-10-17 | 79.71 | +30.2% | take profit | 134 |
| 2025-04-07 | VRT | **Strong** | 62.90 | 2025-04-24 | 83.88 | +33.4% | take profit | 11 |
| 2025-04-07 | KKR | **Strong** | 94.51 | 2025-05-12 | 125.22 | +32.5% | take profit | 23 |
| 2025-04-07 | DDOG | Good | 87.00 | 2025-05-12 | 113.42 | +30.4% | take profit | 23 |
| 2025-04-07 | MPWR | Good | 455.19 | 2025-04-30 | 593.10 | +30.3% | take profit | 15 |
| 2025-04-08 | XYZ | **Strong** | 55.99 | 2025-07-18 | 72.82 | +30.1% | take profit | 68 |
| 2025-04-08 | CCL | Good | 19.61 | 2025-06-24 | 25.70 | +31.1% | take profit | 51 |
| 2025-07-02 | CNC | Good | 33.31 | 2026-01-05 | 44.68 | +34.1% | take profit | 127 |
| 2025-07-24 | CNC | Good | 28.39 | 2025-10-03 | 38.70 | +36.3% | take profit | 49 |
| 2025-07-29 | UNH | Good | 266.04 | 2025-09-09 | 347.92 | +30.8% | take profit | 28 |
| 2025-10-02 | DECK | Good | 103.05 | 2026-10-02 | 79.12 | -23.2% | time limit | 250 |
| 2025-11-14 | ARE | Good | 50.84 | 2026-11-16 | 43.53 | -14.4% | time limit | 250 |
| 2025-11-14 | CMG | Good | 30.53 | 2026-01-09 | 40.11 | +31.4% | take profit | 36 |
| 2025-11-19 | SNPS | Good | 385.60 | 2026-01-06 | 508.77 | +31.9% | take profit | 30 |

17 of 20 were profitable (average +24.3%); 17 take profit, 3 time limit.

## 10. Caveats

- **Survivorship bias.** Only *today's* S&P 500 members are tested. Stocks that crashed and never came back (and so left the index) are missing, which flatters any buy-the-dip signal. The *excess* columns compare against the same biased universe, so they are fairer than the raw returns, but still optimistic.
- **Closes and volume only, no dividends.** Split-adjusted daily closes and volume; no intraday high/low, no dividends. Entry is the next day's close; no commissions or slippage.
- **Fundamentals are rebuilt, not the screener's own numbers.** Annual SEC filings, treated as public 90 days after the fiscal year ends (no look-ahead). The screener uses Yahoo's trailing-12-month figures, so live values differ somewhat; D/E here is total liabilities / equity. The 5-year average uses the last 5 reported years (at least 3).
- **Fixed holding periods.** Returns are measured at fixed horizons, not with a stop-loss / take-profit exit — the 'worst dip' columns show what a stop would have faced.
- **Overlapping signals.** Many signals fire in the same crashes (2008, 2020, 2022); the by-year table shows how concentrated they are.

