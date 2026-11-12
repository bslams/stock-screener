# CDC Action Zone — Complete Buy History (10 Years)

Generated from backtest · window **2016-09-25–2026-09-25** (10y) · timeframe **1d** · initial capital **$10,000.00**

**Total CDC buys across 10 years: 14** (out of 121 monthly rebalances)

Every stock that was **actually purchased** by the strategy, in chronological order.

## Buy History — Every Trade

| # | Date | Month | Symbol | Name | Top-20 Rank | Prev-Month Return | CDC Zone | Entry Close |
|---:|------|-------|--------|------|------------:|------------------:|----------|------------:|
| 1 | 2018-04-02 | 2018-04 | APA | APA Corporation | 9 | +12.7% | green | $37.90 |
| 2 | 2018-11-01 | 2018-11 | GM | General Motors | 7 | +8.7% | green | $36.47 |
| 3 | 2019-01-02 | 2019-01 | EQT | EQT Corporation | 13 | +1.0% | green | $19.90 |
| 4 | 2019-06-03 | 2019-06 | NEM | Newmont | 17 | +6.5% | green | $33.63 |
| 5 | 2020-04-01 | 2020-04 | TTWO | Take-Two Interactive | 6 | +10.4% | green | $116.33 |
| 6 | 2020-04-01 | 2020-04 | SJM | J.M. Smucker Company (The) | 13 | +7.8% | green | $109.60 |
| 7 | 2020-07-01 | 2020-07 | SPG | Simon Property Group | 18 | +18.5% | green | $69.81 |
| 8 | 2022-06-01 | 2022-06 | CHTR | Charter Communications | 11 | +18.3% | green | $495.38 |
| 9 | 2022-07-01 | 2022-07 | TSCO | Tractor Supply | 18 | +3.5% | green | $39.26 |
| 10 | 2022-08-01 | 2022-08 | CVNA | Carvana | 11 | +29.1% | green | $6.03 |
| 11 | 2022-10-03 | 2022-10 | HOOD | Robinhood Markets | 5 | +5.8% | green | $10.10 |
| 12 | 2022-10-03 | 2022-10 | GL | Globe Life | 17 | +2.6% | green | $102.09 |
| 13 | 2023-11-01 | 2023-11 | ANET | Arista Networks | 11 | +8.9% | green | $52.71 |
| 14 | 2023-11-01 | 2023-11 | LDOS | Leidos | 19 | +7.6% | green | $101.18 |

## Buys by Year

| Year | # Buys | Symbols |
|------|-------:|---------|
| 2018 | 2 | APA, GM |
| 2019 | 2 | EQT, NEM |
| 2020 | 3 | TTWO, SJM, SPG |
| 2022 | 5 | CHTR, TSCO, CVNA, HOOD, GL |
| 2023 | 2 | ANET, LDOS |

## Sell History — Every Exit

**Total CDC sells: 14**

| Date | Month | Symbol | Name | Reason | Exit Close |
|------|-------|--------|------|--------|-----------:|
| 2018-06-01 | 2018-06 | APA | APA Corporation | CDC Sell signal | $38.97 |
| 2018-12-14 | 2018-12 | GM | General Motors | CDC Sell signal | $35.10 |
| 2019-02-05 | 2019-02 | EQT | EQT Corporation | CDC Sell signal | $19.09 |
| 2019-08-02 | 2019-08 | NEM | Newmont | CDC Sell signal | $36.91 |
| 2020-05-19 | 2020-05 | SJM | J.M. Smucker Company (The) | CDC Sell signal | $110.54 |
| 2020-07-07 | 2020-07 | SPG | Simon Property Group | CDC Sell signal | $65.93 |
| 2020-09-09 | 2020-09 | TTWO | Take-Two Interactive | CDC Sell signal | $158.59 |
| 2022-06-07 | 2022-06 | CHTR | Charter Communications | CDC Sell signal | $482.55 |
| 2022-07-26 | 2022-07 | TSCO | Tractor Supply | CDC Sell signal | $36.73 |
| 2022-09-01 | 2022-09 | CVNA | Carvana | CDC Sell signal | $6.56 |
| 2022-11-10 | 2022-11 | HOOD | Robinhood Markets | CDC Sell signal | $9.27 |
| 2023-03-08 | 2023-03 | GL | Globe Life | CDC Sell signal | $118.40 |
| 2024-04-15 | 2024-04 | ANET | Arista Networks | CDC Sell signal | $65.80 |
| 2024-04-16 | 2024-04 | LDOS | Leidos | CDC Sell signal | $124.64 |

## Summary

| Metric | Value |
|--------|------:|
| Total months in backtest | 121 |
| Monthly rebalances | 121 |
| Total CDC buys | 14 |
| Total CDC sells | 14 |
| Unique symbols bought | 14 |
| Final portfolio value | $10,486.06 |
| Total return | +4.9% |
| CAGR | +0.5% |
| Max drawdown | -5.0% |

**Buy rate**: 11.6% of rebalances resulted in a new position.

## Notes

- A stock enters only when it is **both** in the top-20 momentum leaders **and** fires a fresh daily CDC Buy signal (EMA12/26 green zone crossover) on the rebalance close.
- Existing holdings are **never sold** due to rank change alone — only a fresh CDC Sell signal (red zone) exits them.
- The final top-20 for each month includes: **retained holdings** (no Sell signal) + **new entries** (fresh Buy).
- This explains why the strategy ended with 0 open positions at 2026-09-25: no fresh Buy signals coincided with a top-20 ranking in recent months.
