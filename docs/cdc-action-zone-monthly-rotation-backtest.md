# CDC Action Zone — Monthly Top-20 Rotation Backtest

Generated 2026-09-28 03:02 UTC · timeframe **1d** · window **2016-09-26–2026-09-25** (10y requested) · universe **503** current S&P 500 symbols · 503 with usable cached history.

## Strategy rules

- At the first available trading close of each month, rank symbols by **positive return over the previous full calendar month** (prior month-end close / preceding month-end close − 1). Keep the top 20; only information available before the rebalance close is used.
- Open an unheld ranked symbol only when a **fresh daily CDC Buy signal** (EMA12/26) occurs on that monthly rebalance date. Fill open slots in rank order; no more than 20 positions may be open.
- Check CDC Sell signals on every daily close and exit an existing position only on a fresh Sell signal. Monthly rank changes alone never sell a holding; a held symbol stays invested even after it falls out of the top 20.
- A Buy that cannot be filled because all slots are occupied is not queued. The stock can enter later only if it is again top-20 and a fresh Buy signal occurs at a later monthly rebalance.
- Start with **$10,000.00** in 20 independent slots ($500.00 each). Reuse a slot's sale proceeds for its next entry; unfilled slots remain in cash without interest.
- Signals and rankings are evaluated at the daily close and trades are filled at that same close. Fractional shares are allowed. No commissions, spread, slippage, taxes, dividends, or interest are modeled.

The comparison is a **monthly top-20 momentum-only benchmark**: it uses the same prior-month return ranking, sells/rebalances all positions at each monthly close, and equally weights the selected names, but ignores CDC signals. This isolates the effect of the CDC entry/exit rules from the stock-selection ranking.

## Headline results

| Metric | CDC-gated rotation | Monthly top-20 momentum benchmark |
| --- | ---: | ---: |
| Final portfolio value | $10,486.06 | $96,518.33 |
| Total return | +4.9% | +865.2% |
| CAGR | +0.5% | +25.5% |
| Max drawdown | -5.0% | -35.5% |
| Excess return vs. benchmark | -860.3% | - |
| CDC buys / sells | 14 / 14 | - |
| Rank-only forced sells | 0 | - |
| Ending open positions | 0 / 20 | 20 target slots |
| Average open positions | 0.3 / 20 | 20 target slots |
| Peak open positions | 2 / 20 | 20 target slots |
| Average capital invested | +1.7% | approximately 100% after initial rebalance |
| Ending cash | $10,486.06 | - |
| Monthly rebalances | 121 | 121 |

Returns are portfolio-level and include cash held while awaiting a qualifying Buy signal. A negative max-drawdown value is shown as a loss from the prior equity peak.

## Annual performance

| Year | CDC rotation return | CDC ending value | Momentum return | Momentum ending value |
| --- | ---: | ---: | ---: | ---: |
| 2016 | +0.0% | $10,000.00 | +8.1% | $10,806.45 |
| 2017 | +0.0% | $10,000.00 | +15.0% | $12,424.16 |
| 2018 | -0.1% | $9,994.80 | -7.5% | $11,487.04 |
| 2019 | +0.3% | $10,020.96 | +16.4% | $13,366.17 |
| 2020 | +1.7% | $10,186.47 | +66.7% | $22,276.13 |
| 2021 | +0.0% | $10,186.47 | +37.1% | $30,548.53 |
| 2022 | +0.2% | $10,207.75 | -17.0% | $25,362.19 |
| 2023 | +1.0% | $10,311.77 | +25.4% | $31,794.93 |
| 2024 | +1.7% | $10,486.06 | +30.9% | $41,606.09 |
| 2025 | +0.0% | $10,486.06 | +88.0% | $78,206.02 |
| 2026 | +0.0% | $10,486.06 | +23.4% | $96,518.33 |

## Latest rebalance top 20: 2026-09 (executed 2026-09-01)

The table shows the leaders by the previous full calendar month's return, the CDC zone and fresh Buy signal on the rebalance close, and what the strategy did. Existing holdings are retained unless that day's CDC Sell signal closes them.

| Rank | Symbol | Name | Previous-month return | CDC zone | Fresh Buy? | Rebalance outcome |
| ---: | --- | --- | ---: | --- | --- | --- |
| 1 | MRNA | Moderna | +156.0% | green | No | No fresh Buy signal |
| 2 | PLTR | Palantir Technologies | +51.5% | green | No | No fresh Buy signal |
| 3 | VEEV | Veeva Systems | +40.2% | green | No | No fresh Buy signal |
| 4 | CRM | Salesforce | +40.0% | green | No | No fresh Buy signal |
| 5 | PSKY | Paramount Skydance Corporation | +37.1% | green | No | No fresh Buy signal |
| 6 | NEM | Newmont | +34.5% | yellow | No | No fresh Buy signal |
| 7 | NOW | ServiceNow | +33.0% | green | No | No fresh Buy signal |
| 8 | SMCI | Supermicro | +31.3% | yellow | No | No fresh Buy signal |
| 9 | IT | Gartner | +31.2% | yellow | No | No fresh Buy signal |
| 10 | SNDK | Sandisk | +29.0% | green | No | No fresh Buy signal |
| 11 | COIN | Coinbase | +28.6% | green | No | No fresh Buy signal |
| 12 | LITE | Lumentum | +28.1% | yellow | No | No fresh Buy signal |
| 13 | CRL | Charles River Laboratories | +24.0% | yellow | No | No fresh Buy signal |
| 14 | WDAY | Workday, Inc. | +23.1% | green | No | No fresh Buy signal |
| 15 | EL | Estée Lauder Companies (The) | +21.9% | green | No | No fresh Buy signal |
| 16 | LDOS | Leidos | +21.3% | green | No | No fresh Buy signal |
| 17 | SLB | Schlumberger | +21.2% | green | No | No fresh Buy signal |
| 18 | HOOD | Robinhood Markets | +21.1% | green | No | No fresh Buy signal |
| 19 | CRWD | CrowdStrike | +21.0% | green | No | No fresh Buy signal |
| 20 | FCX | Freeport-McMoRan | +20.9% | yellow | No | No fresh Buy signal |

## Open positions at 2026-09-25

Unrealized P&L is marked against each position's current entry price. Holdings remain open below even when they are no longer in the latest top-20 ranking; only a CDC Sell signal exits them.

| Symbol | Name | Entry date | Entry close | Latest close | Market value | Unrealized P&L | Latest top-20 rank |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| — | No open positions | — | — | — | — | — | — |

## Monthly rebalance history (121 months)

| Month | Rebalance date | Top-20 count | Fresh Buy signals in top 20 | New entries | CDC exits during month | Holdings at month-end |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2016-09 | 2016-09-26 | 20 | 0 | 0 | 0 | 0 |
| 2016-10 | 2016-10-03 | 20 | 0 | 0 | 0 | 0 |
| 2016-11 | 2016-11-01 | 20 | 0 | 0 | 0 | 0 |
| 2016-12 | 2016-12-01 | 20 | 0 | 0 | 0 | 0 |
| 2017-01 | 2017-01-03 | 20 | 0 | 0 | 0 | 0 |
| 2017-02 | 2017-02-01 | 20 | 0 | 0 | 0 | 0 |
| 2017-03 | 2017-03-01 | 20 | 0 | 0 | 0 | 0 |
| 2017-04 | 2017-04-03 | 20 | 0 | 0 | 0 | 0 |
| 2017-05 | 2017-05-01 | 20 | 0 | 0 | 0 | 0 |
| 2017-06 | 2017-06-01 | 20 | 0 | 0 | 0 | 0 |
| 2017-07 | 2017-07-03 | 20 | 0 | 0 | 0 | 0 |
| 2017-08 | 2017-08-01 | 20 | 0 | 0 | 0 | 0 |
| 2017-09 | 2017-09-01 | 20 | 0 | 0 | 0 | 0 |
| 2017-10 | 2017-10-02 | 20 | 0 | 0 | 0 | 0 |
| 2017-11 | 2017-11-01 | 20 | 0 | 0 | 0 | 0 |
| 2017-12 | 2017-12-01 | 20 | 0 | 0 | 0 | 0 |
| 2018-01 | 2018-01-02 | 20 | 0 | 0 | 0 | 0 |
| 2018-02 | 2018-02-01 | 20 | 0 | 0 | 0 | 0 |
| 2018-03 | 2018-03-01 | 20 | 0 | 0 | 0 | 0 |
| 2018-04 | 2018-04-02 | 20 | 1 | 1 | 0 | 1 |
| 2018-05 | 2018-05-01 | 20 | 0 | 0 | 0 | 1 |
| 2018-06 | 2018-06-01 | 20 | 0 | 0 | 1 | 0 |
| 2018-07 | 2018-07-02 | 20 | 0 | 0 | 0 | 0 |
| 2018-08 | 2018-08-01 | 20 | 0 | 0 | 0 | 0 |
| 2018-09 | 2018-09-04 | 20 | 0 | 0 | 0 | 0 |
| 2018-10 | 2018-10-01 | 20 | 0 | 0 | 0 | 0 |
| 2018-11 | 2018-11-01 | 20 | 1 | 1 | 0 | 1 |
| 2018-12 | 2018-12-03 | 20 | 0 | 0 | 1 | 0 |
| 2019-01 | 2019-01-02 | 20 | 1 | 1 | 0 | 1 |
| 2019-02 | 2019-02-01 | 20 | 0 | 0 | 1 | 0 |
| 2019-03 | 2019-03-01 | 20 | 0 | 0 | 0 | 0 |
| 2019-04 | 2019-04-01 | 20 | 0 | 0 | 0 | 0 |
| 2019-05 | 2019-05-01 | 20 | 0 | 0 | 0 | 0 |
| 2019-06 | 2019-06-03 | 20 | 1 | 1 | 0 | 1 |
| 2019-07 | 2019-07-01 | 20 | 0 | 0 | 0 | 1 |
| 2019-08 | 2019-08-01 | 20 | 0 | 0 | 1 | 0 |
| 2019-09 | 2019-09-03 | 20 | 0 | 0 | 0 | 0 |
| 2019-10 | 2019-10-01 | 20 | 0 | 0 | 0 | 0 |
| 2019-11 | 2019-11-01 | 20 | 0 | 0 | 0 | 0 |
| 2019-12 | 2019-12-02 | 20 | 0 | 0 | 0 | 0 |
| 2020-01 | 2020-01-02 | 20 | 0 | 0 | 0 | 0 |
| 2020-02 | 2020-02-03 | 20 | 0 | 0 | 0 | 0 |
| 2020-03 | 2020-03-02 | 20 | 0 | 0 | 0 | 0 |
| 2020-04 | 2020-04-01 | 20 | 2 | 2 | 0 | 2 |
| 2020-05 | 2020-05-01 | 20 | 0 | 0 | 1 | 1 |
| 2020-06 | 2020-06-01 | 20 | 0 | 0 | 0 | 1 |
| 2020-07 | 2020-07-01 | 20 | 1 | 1 | 1 | 1 |
| 2020-08 | 2020-08-03 | 20 | 0 | 0 | 0 | 1 |
| 2020-09 | 2020-09-01 | 20 | 0 | 0 | 1 | 0 |
| 2020-10 | 2020-10-01 | 20 | 0 | 0 | 0 | 0 |
| 2020-11 | 2020-11-02 | 20 | 0 | 0 | 0 | 0 |
| 2020-12 | 2020-12-01 | 20 | 0 | 0 | 0 | 0 |
| 2021-01 | 2021-01-04 | 20 | 0 | 0 | 0 | 0 |
| 2021-02 | 2021-02-01 | 20 | 0 | 0 | 0 | 0 |
| 2021-03 | 2021-03-01 | 20 | 0 | 0 | 0 | 0 |
| 2021-04 | 2021-04-01 | 20 | 0 | 0 | 0 | 0 |
| 2021-05 | 2021-05-03 | 20 | 0 | 0 | 0 | 0 |
| 2021-06 | 2021-06-01 | 20 | 0 | 0 | 0 | 0 |
| 2021-07 | 2021-07-01 | 20 | 0 | 0 | 0 | 0 |
| 2021-08 | 2021-08-02 | 20 | 0 | 0 | 0 | 0 |
| 2021-09 | 2021-09-01 | 20 | 0 | 0 | 0 | 0 |
| 2021-10 | 2021-10-01 | 20 | 0 | 0 | 0 | 0 |
| 2021-11 | 2021-11-01 | 20 | 0 | 0 | 0 | 0 |
| 2021-12 | 2021-12-01 | 20 | 0 | 0 | 0 | 0 |
| 2022-01 | 2022-01-03 | 20 | 0 | 0 | 0 | 0 |
| 2022-02 | 2022-02-01 | 20 | 0 | 0 | 0 | 0 |
| 2022-03 | 2022-03-01 | 20 | 0 | 0 | 0 | 0 |
| 2022-04 | 2022-04-01 | 20 | 0 | 0 | 0 | 0 |
| 2022-05 | 2022-05-02 | 20 | 0 | 0 | 0 | 0 |
| 2022-06 | 2022-06-01 | 20 | 1 | 1 | 1 | 0 |
| 2022-07 | 2022-07-01 | 20 | 1 | 1 | 1 | 0 |
| 2022-08 | 2022-08-01 | 20 | 1 | 1 | 0 | 1 |
| 2022-09 | 2022-09-01 | 20 | 0 | 0 | 1 | 0 |
| 2022-10 | 2022-10-03 | 20 | 2 | 2 | 0 | 2 |
| 2022-11 | 2022-11-01 | 20 | 0 | 0 | 1 | 1 |
| 2022-12 | 2022-12-01 | 20 | 0 | 0 | 0 | 1 |
| 2023-01 | 2023-01-03 | 20 | 0 | 0 | 0 | 1 |
| 2023-02 | 2023-02-01 | 20 | 0 | 0 | 0 | 1 |
| 2023-03 | 2023-03-01 | 20 | 0 | 0 | 1 | 0 |
| 2023-04 | 2023-04-03 | 20 | 0 | 0 | 0 | 0 |
| 2023-05 | 2023-05-01 | 20 | 0 | 0 | 0 | 0 |
| 2023-06 | 2023-06-01 | 20 | 0 | 0 | 0 | 0 |
| 2023-07 | 2023-07-03 | 20 | 0 | 0 | 0 | 0 |
| 2023-08 | 2023-08-01 | 20 | 0 | 0 | 0 | 0 |
| 2023-09 | 2023-09-01 | 20 | 0 | 0 | 0 | 0 |
| 2023-10 | 2023-10-02 | 20 | 0 | 0 | 0 | 0 |
| 2023-11 | 2023-11-01 | 20 | 2 | 2 | 0 | 2 |
| 2023-12 | 2023-12-01 | 20 | 0 | 0 | 0 | 2 |
| 2024-01 | 2024-01-02 | 20 | 0 | 0 | 0 | 2 |
| 2024-02 | 2024-02-01 | 20 | 0 | 0 | 0 | 2 |
| 2024-03 | 2024-03-01 | 20 | 0 | 0 | 0 | 2 |
| 2024-04 | 2024-04-01 | 20 | 0 | 0 | 2 | 0 |
| 2024-05 | 2024-05-01 | 20 | 0 | 0 | 0 | 0 |
| 2024-06 | 2024-06-03 | 20 | 0 | 0 | 0 | 0 |
| 2024-07 | 2024-07-01 | 20 | 0 | 0 | 0 | 0 |
| 2024-08 | 2024-08-01 | 20 | 0 | 0 | 0 | 0 |
| 2024-09 | 2024-09-03 | 20 | 0 | 0 | 0 | 0 |
| 2024-10 | 2024-10-01 | 20 | 0 | 0 | 0 | 0 |
| 2024-11 | 2024-11-01 | 20 | 0 | 0 | 0 | 0 |
| 2024-12 | 2024-12-02 | 20 | 0 | 0 | 0 | 0 |
| 2025-01 | 2025-01-02 | 20 | 0 | 0 | 0 | 0 |
| 2025-02 | 2025-02-03 | 20 | 0 | 0 | 0 | 0 |
| 2025-03 | 2025-03-03 | 20 | 0 | 0 | 0 | 0 |
| 2025-04 | 2025-04-01 | 20 | 0 | 0 | 0 | 0 |
| 2025-05 | 2025-05-01 | 20 | 0 | 0 | 0 | 0 |
| 2025-06 | 2025-06-02 | 20 | 0 | 0 | 0 | 0 |
| 2025-07 | 2025-07-01 | 20 | 0 | 0 | 0 | 0 |
| 2025-08 | 2025-08-01 | 20 | 0 | 0 | 0 | 0 |
| 2025-09 | 2025-09-02 | 20 | 0 | 0 | 0 | 0 |
| 2025-10 | 2025-10-01 | 20 | 0 | 0 | 0 | 0 |
| 2025-11 | 2025-11-03 | 20 | 0 | 0 | 0 | 0 |
| 2025-12 | 2025-12-01 | 20 | 0 | 0 | 0 | 0 |
| 2026-01 | 2026-01-02 | 20 | 0 | 0 | 0 | 0 |
| 2026-02 | 2026-02-02 | 20 | 0 | 0 | 0 | 0 |
| 2026-03 | 2026-03-02 | 20 | 0 | 0 | 0 | 0 |
| 2026-04 | 2026-04-01 | 20 | 0 | 0 | 0 | 0 |
| 2026-05 | 2026-05-01 | 20 | 0 | 0 | 0 | 0 |
| 2026-06 | 2026-06-01 | 20 | 0 | 0 | 0 | 0 |
| 2026-07 | 2026-07-01 | 20 | 0 | 0 | 0 | 0 |
| 2026-08 | 2026-08-03 | 20 | 0 | 0 | 0 | 0 |
| 2026-09 | 2026-09-01 | 20 | 0 | 0 | 0 | 0 |

## Data and limitations

- Prices/signals use the cached daily closes in `frontend/.cache/candles`; the end date is the latest available cached session (**2026-09-25**). Missing or unusable files are excluded and listed below.
- The universe is the current S&P 500 list in data/screener.json, applied retrospectively. This introduces survivorship bias; historical index membership is not reconstructed.
- Historical Yahoo close data is used (split-adjusted, not dividend-adjusted). The result is a simplified close-to-close simulation, not an estimate of executable returns.
- The top-20 ranking is strictly lagged to the previous completed calendar month. CDC signals are computed over each symbol's full available history so EMA values are warmed up before the test window.
- A high momentum rank is not a buy recommendation. Backtest results do not predict future performance.

To reproduce this report, run `node frontend/scripts/monthly-rotation-backtest.mjs [--years 10]` from the repository root. If daily candle caches are missing, populate them first with `node frontend/scripts/backtest-report.mjs --years 10 --tf 1d`.

## Skipped symbols (0)

All universe symbols had usable cached daily candles.
