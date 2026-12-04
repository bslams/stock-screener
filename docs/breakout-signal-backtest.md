# Range Breakout Signal — S&P 500 Backtest Report

Generated 2026-12-03 13:43 UTC · weekly bars 2000-01-01 → 2026-11-23 (26.9 years scored) · 494 current S&P 500 stocks · signal logic: `jobs/breakout.py` · runner: `python -m jobs.breakout_backtest`

## 1. What is being tested

A **breakout** is the first weekly close ≥ 1% above the ceiling R, where R is the highest weekly close of the prior 156 weeks, and the ceiling was tested ≥ 3 times (weekly high within 5% of R, separated by pullbacks ≥ 8% below R), with ≥ 52 weeks from the first test to the breakout and the box low no more than 50% below R.

Every signal is bought at the **next week's open** (the weekly close is needed to know the signal fired).

| Term | Meaning |
| --- | --- |
| **Median Nw** | Median return N weeks after entry (4w ≈ 1 month, 13w ≈ 3 months, 26w ≈ 6 months, 52w ≈ 1 year). |
| **Win 26w** | % of signals in profit after 26 weeks. |
| **Median excess** | Signal's return minus the average return of all stocks bought the same week. Positive = it beat the market at that moment. **The number that matters most.** |
| **Mean excess** | Same, averaged: captures the big winners a median ignores. |
| **Beat market 26w** | % of signals with positive 26-week excess. |
| **Median worst dip 13w** | Typical deepest drop below entry (weekly lows) within 13 weeks. |
| **Failed ≤ 13w** | % of breakouts with a weekly close back below the ceiling within 13 weeks. |

Compare rows with the **Any week** baseline, not with zero: single-stock returns are skewed, so even a random week has a negative median excess and beats the market less than half the time.

## 2. Main result

| Signal | Signals | Per year | Median 4w | Median 13w | Median 26w | Median 52w | Win 26w | Median excess 13w | Median excess 26w | Mean excess 26w | Beat market 26w | Median worst dip 13w | Failed ≤ 13w |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Any week, same stocks (baseline) | 600,783 | 22339.0 | +1.1% | +3.3% | +6.1% | +11.3% | 64% | -0.8% | -1.8% | +0.0% | 46% | -7.4% | – |
| New 3-year closing high (naive breakout) | 24,386 | 906.7 | +0.6% | +2.4% | +4.8% | +9.7% | 63% | -0.7% | -1.5% | -0.0% | 46% | -6.8% | 63% |
| **Range breakout** (tested ceiling, long base) | 3,174 | 118.0 | +0.9% | +3.0% | +4.7% | +10.2% | 63% | -0.7% | -2.6% | -1.6% | 43% | -5.8% | 60% |
| Range breakout + volume ≥ 1.5× 20w avg | 691 | 25.7 | +1.3% | +3.9% | +5.5% | +10.4% | 64% | +0.7% | -1.2% | +0.3% | 47% | -5.9% | 51% |
| Range breakout + S&P 500 above 40w avg | 2,764 | 102.8 | +1.0% | +3.1% | +5.2% | +10.8% | 64% | -0.6% | -2.5% | -1.4% | 43% | -5.5% | 58% |

## 3. Out-of-sample check

Thresholds were chosen by judgment, not fitted, but a real edge should still show up in both halves.

| Signal / period | Signals | Per year | Median 4w | Median 13w | Median 26w | Median 52w | Win 26w | Median excess 13w | Median excess 26w | Mean excess 26w | Beat market 26w | Median worst dip 13w | Failed ≤ 13w |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Naive new high, 2000–2012 | 8,362 | 643.3 | +0.6% | +2.3% | +4.2% | +9.4% | 61% | -0.6% | -1.5% | +0.1% | 46% | -7.1% | 64% |
| Naive new high, 2013–2026 | 16,024 | 1153.3 | +0.6% | +2.5% | +5.2% | +9.9% | 64% | -0.7% | -1.5% | -0.1% | 46% | -6.7% | 62% |
| Range breakout, 2000–2012 | 1,123 | 86.4 | +0.9% | +2.8% | +4.3% | +9.7% | 61% | -0.8% | -2.6% | -1.7% | 43% | -5.7% | 60% |
| Range breakout, 2013–2026 | 2,051 | 147.6 | +0.9% | +3.2% | +5.0% | +10.7% | 64% | -0.6% | -2.6% | -1.5% | 43% | -5.9% | 59% |

## 4. What makes a breakout better or worse

### 4a. Breakout-week volume vs its 20-week average

| Group | Signals | Per year | Median 4w | Median 13w | Median 26w | Median 52w | Win 26w | Median excess 13w | Median excess 26w | Mean excess 26w | Beat market 26w | Median worst dip 13w | Failed ≤ 13w |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| < 0.8× | 567 | 21.1 | +0.7% | +3.1% | +5.4% | +11.4% | 65% | -1.2% | -2.5% | -1.8% | 44% | -5.6% | 64% |
| 0.8–1.2× | 1,325 | 49.3 | +1.0% | +3.0% | +4.2% | +9.2% | 62% | -0.9% | -3.2% | -2.1% | 40% | -5.4% | 61% |
| 1.2–1.5× | 591 | 22.0 | +0.6% | +1.9% | +4.6% | +10.5% | 61% | -1.7% | -2.9% | -2.3% | 42% | -6.6% | 62% |
| 1.5–2× | 438 | 16.3 | +1.5% | +3.9% | +5.5% | +10.0% | 65% | +0.2% | -1.5% | +0.1% | 46% | -5.6% | 52% |
| ≥ 2× | 253 | 9.4 | +1.1% | +3.7% | +5.5% | +10.5% | 64% | +1.1% | -0.2% | +0.5% | 50% | -6.5% | 49% |

### 4b. Number of ceiling tests

| Group | Signals | Per year | Median 4w | Median 13w | Median 26w | Median 52w | Win 26w | Median excess 13w | Median excess 26w | Mean excess 26w | Beat market 26w | Median worst dip 13w | Failed ≤ 13w |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 347 | 12.9 | +0.9% | +2.9% | +4.6% | +11.0% | 66% | -0.6% | -1.3% | -1.1% | 45% | -5.8% | 61% |
| 4–5 | 964 | 35.8 | +1.0% | +2.9% | +4.6% | +10.5% | 64% | -0.8% | -3.0% | -1.4% | 42% | -5.5% | 59% |
| 6–9 | 1,426 | 53.0 | +0.7% | +3.1% | +4.8% | +9.6% | 62% | -0.7% | -2.7% | -1.9% | 43% | -6.0% | 60% |
| 10+ | 437 | 16.2 | +1.5% | +3.1% | +5.1% | +10.6% | 61% | -0.5% | -2.6% | -1.4% | 42% | -5.8% | 58% |

### 4c. Base length (first test → breakout)

| Group | Signals | Per year | Median 4w | Median 13w | Median 26w | Median 52w | Win 26w | Median excess 13w | Median excess 26w | Mean excess 26w | Beat market 26w | Median worst dip 13w | Failed ≤ 13w |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 52–77 wk | 1,154 | 42.9 | +0.9% | +2.9% | +4.2% | +9.2% | 63% | -0.7% | -3.0% | -1.6% | 43% | -5.8% | 61% |
| 78–103 wk | 713 | 26.5 | +1.3% | +3.2% | +5.2% | +13.3% | 63% | -0.7% | -2.1% | -0.8% | 44% | -5.6% | 58% |
| 104–129 wk | 542 | 20.2 | +0.5% | +3.5% | +6.7% | +10.9% | 67% | +0.2% | -1.2% | -1.4% | 46% | -6.4% | 60% |
| 130+ wk | 765 | 28.4 | +0.9% | +2.3% | +3.6% | +7.6% | 61% | -1.3% | -3.5% | -2.4% | 39% | -5.8% | 59% |

### 4d. Box depth (box low below the ceiling)

| Group | Signals | Per year | Median 4w | Median 13w | Median 26w | Median 52w | Win 26w | Median excess 13w | Median excess 26w | Mean excess 26w | Beat market 26w | Median worst dip 13w | Failed ≤ 13w |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| < 20% | 497 | 18.5 | +0.6% | +2.8% | +3.7% | +6.8% | 63% | -0.9% | -2.5% | -2.1% | 41% | -4.5% | 59% |
| 20–30% | 1,008 | 37.5 | +0.9% | +2.2% | +3.3% | +9.0% | 60% | -1.2% | -3.9% | -3.2% | 39% | -5.4% | 60% |
| 30–40% | 992 | 36.9 | +1.2% | +3.9% | +6.3% | +12.7% | 66% | +0.1% | -1.6% | +0.1% | 47% | -6.0% | 59% |
| 40–50% | 677 | 25.2 | +0.9% | +3.2% | +6.4% | +12.8% | 64% | -1.3% | -2.4% | -1.1% | 44% | -7.2% | 62% |

### 4e. How far the breakout week closed above the ceiling

| Group | Signals | Per year | Median 4w | Median 13w | Median 26w | Median 52w | Win 26w | Median excess 13w | Median excess 26w | Mean excess 26w | Beat market 26w | Median worst dip 13w | Failed ≤ 13w |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1–3% | 2,106 | 78.3 | +0.7% | +2.7% | +4.3% | +10.2% | 63% | -1.1% | -3.0% | -2.2% | 41% | -5.7% | 66% |
| 3–6% | 832 | 30.9 | +1.4% | +3.5% | +5.6% | +9.7% | 65% | -0.3% | -1.7% | -0.4% | 47% | -5.9% | 51% |
| 6–10% | 175 | 6.5 | +1.3% | +3.6% | +5.3% | +13.3% | 58% | +0.2% | -1.4% | -0.6% | 48% | -6.0% | 38% |
| ≥ 10% | 61 | 2.3 | -0.3% | +4.1% | +4.5% | +10.1% | 62% | +3.7% | -2.4% | +0.1% | 47% | -9.0% | 27% |

### 4f. Market trend at the breakout

| Group | Signals | Per year | Median 4w | Median 13w | Median 26w | Median 52w | Win 26w | Median excess 13w | Median excess 26w | Mean excess 26w | Beat market 26w | Median worst dip 13w | Failed ≤ 13w |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| S&P 500 above 40w avg | 2,764 | 102.8 | +1.0% | +3.1% | +5.2% | +10.8% | 64% | -0.6% | -2.5% | -1.4% | 43% | -5.5% | 58% |
| S&P 500 below 40w avg | 410 | 15.2 | +0.3% | +1.8% | +1.5% | +4.9% | 54% | -2.0% | -3.3% | -2.4% | 41% | -8.1% | 69% |

### 4g. Sector

| Group | Signals | Per year | Median 4w | Median 13w | Median 26w | Median 52w | Win 26w | Median excess 13w | Median excess 26w | Mean excess 26w | Beat market 26w | Median worst dip 13w | Failed ≤ 13w |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Communication Services | 96 | 3.6 | +0.7% | +3.7% | +6.6% | +16.0% | 69% | +2.1% | -1.0% | +0.9% | 48% | -6.5% | 58% |
| Consumer Discretionary | 269 | 10.0 | +1.1% | +3.8% | +7.6% | +12.4% | 66% | -0.0% | +0.2% | -0.1% | 53% | -6.3% | 56% |
| Consumer Staples | 294 | 10.9 | +0.3% | +0.8% | +1.0% | +6.8% | 54% | -2.0% | -5.9% | -4.3% | 34% | -5.6% | 63% |
| Energy | 111 | 4.1 | +1.2% | +3.6% | +8.6% | +15.7% | 77% | -0.1% | -2.7% | +0.7% | 45% | -7.3% | 64% |
| Financials | 517 | 19.2 | +1.3% | +3.4% | +5.0% | +10.8% | 65% | -0.4% | -3.1% | -2.5% | 38% | -5.1% | 58% |
| Health Care | 385 | 14.3 | +1.2% | +4.1% | +6.3% | +15.2% | 67% | +0.5% | -0.2% | -0.5% | 50% | -5.4% | 57% |
| Industrials | 548 | 20.4 | +0.6% | +2.1% | +4.6% | +11.1% | 63% | -1.1% | -2.8% | -1.0% | 44% | -6.5% | 62% |
| Information Technology | 332 | 12.3 | +1.6% | +4.4% | +7.0% | +13.6% | 62% | +0.7% | -0.7% | +0.2% | 48% | -6.9% | 57% |
| Materials | 160 | 5.9 | +0.7% | +2.7% | +4.1% | +7.1% | 57% | -1.3% | -3.5% | -1.9% | 40% | -6.1% | 61% |
| Real Estate | 212 | 7.9 | +0.6% | +2.7% | +3.4% | +7.1% | 61% | -1.4% | -3.3% | -2.9% | 40% | -5.4% | 59% |
| Utilities | 250 | 9.3 | +0.6% | +1.8% | +2.1% | +5.3% | 58% | -1.9% | -3.7% | -3.7% | 33% | -4.9% | 65% |

## 5. Exit rules

Buy at the next week's open, sell at a weekly close that breaks the rule, otherwise sell after 52 weeks. Excess = trade return minus the equal-weight universe over the same weeks.

| Exit rule | Trades | Mean return | Median return | Win | Mean excess | Median excess | Beat market | Avg weeks held | Worst 10% of trades |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Hold 52 weeks, no stop | 3,009 | +11.8% | +10.2% | 68% | -3.2% | -5.3% | 39% | 52.0 | -18.8% |
| Weekly close below the ceiling | 3,009 | +4.6% | -3.0% | 25% | -0.5% | -3.0% | 29% | 19.9 | -8.0% |
| Weekly close 5% below the ceiling | 3,009 | +7.4% | -6.3% | 46% | -1.4% | -5.4% | 34% | 33.2 | -12.2% |
| Weekly close 10% below the ceiling | 3,009 | +9.0% | +6.2% | 58% | -1.9% | -5.7% | 37% | 40.8 | -16.3% |
| Volume ≥ 1.5× only, close 5% below the ceiling | 661 | +9.9% | -0.5% | 50% | +0.8% | -4.6% | 38% | 35.7 | -13.5% |

## 6. Caveats

- **Survivorship bias:** only today's S&P 500 members are tested. Companies that broke out and later collapsed out of the index are missing, which flatters every row (baselines too).
- **No costs or slippage**; gaps beyond a stop level are taken at the weekly close.
- **Overlapping signals:** breakouts cluster in strong markets, so the signals aren't independent and the effective sample is smaller than the count suggests.
- Thresholds were set by judgment from one example chart (DIS, Nov 2026), not fitted to this data.
