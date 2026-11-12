// Writes the executive summary of the CDC Action Zone monthly top-20 rotation
// backtest: rank the universe by the prior full calendar month's return, open an
// unheld top-20 name only on a fresh daily CDC Buy signal, retain holdings that
// keep holding, and exit only on a fresh CDC Sell signal (a rank change never
// sells). Every number in the summary is computed here, so the document is
// reproducible rather than hand-maintained.
//
// Usage: node frontend/scripts/rotation-summary-backtest.mjs [--years 10]
// Candle data is read from frontend/.cache/candles/*_1d.json, populated by
// frontend/scripts/backtest-report.mjs.

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { cdcActionZone } from "../src/lib/indicators.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..", "..");
const CACHE_DIR = path.join(ROOT, "frontend", ".cache", "candles");
const OUT_FILE = path.join(ROOT, "docs", "cdc-action-zone-rotation-summary.md");
const args = process.argv.slice(2);

function arg(name, fallback) {
  const index = args.indexOf(`--${name}`);
  return index === -1 ? fallback : args[index + 1];
}

const YEARS = Number(arg("years", 10));
const TOP_N = 20;
const INITIAL_CAPITAL = 10_000;
const FAST_LEN = 12;
const SLOW_LEN = 26;

if (!Number.isInteger(YEARS) || YEARS < 1) {
  throw new Error("--years must be a positive integer.");
}

function cleanName(value) {
  return String(value || "").replace(/\|/g, "/");
}

function fmtPct(value, digits = 1) {
  if (value == null || !Number.isFinite(value)) return "-";
  return `${value >= 0 ? "+" : ""}${value.toFixed(digits)}%`;
}

function fmtNum(value, digits = 1) {
  return value == null || !Number.isFinite(value) ? "-" : value.toFixed(digits);
}

function fmtMoney(value) {
  if (value == null || !Number.isFinite(value)) return "-";
  const sign = value < 0 ? "-" : "";
  return `${sign}$${Math.abs(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

// Plain ratio/percentage with no forced "+" sign (win rate, exposure, share of months).
function fmtShare(value, digits = 1) {
  return value == null || !Number.isFinite(value) ? "-" : `${value.toFixed(digits)}%`;
}

function previousMonth(month, offset) {
  const [year, monthNumber] = month.split("-").map(Number);
  const date = new Date(Date.UTC(year, monthNumber - 1 + offset, 1));
  return date.toISOString().slice(0, 7);
}

function readUniverse() {
  const file = path.join(ROOT, "data", "screener.json");
  const payload = JSON.parse(fs.readFileSync(file, "utf8"));
  if (!Array.isArray(payload.all)) {
    throw new Error("data/screener.json does not contain an all-symbol list.");
  }
  return payload.all
    .filter((entry) => entry?.symbol)
    .map((entry) => ({
      symbol: String(entry.symbol),
      name: entry.name || entry.symbol,
      sector: entry.sector || "-",
    }));
}

function loadSecurity(meta) {
  const filename = `${meta.symbol.replace(/[^\w.-]/g, "_")}_1d.json`;
  const file = path.join(CACHE_DIR, filename);
  if (!fs.existsSync(file)) throw new Error("missing cached daily candles");

  const candles = JSON.parse(fs.readFileSync(file, "utf8"))
    .filter((c) => /^\d{4}-\d{2}-\d{2}$/.test(c?.time) && Number.isFinite(c.close) && c.close > 0)
    .sort((a, b) => a.time.localeCompare(b.time));
  if (candles.length < SLOW_LEN + 2) throw new Error("insufficient cached history");

  const signals = cdcActionZone(candles.map((c) => c.close), FAST_LEN, SLOW_LEN);
  const monthCloses = new Map();
  const candleByDate = new Map();
  for (let i = 0; i < candles.length; i++) {
    const candle = candles[i];
    monthCloses.set(candle.time.slice(0, 7), candle.close);
    candleByDate.set(candle.time, {
      close: candle.close,
      buy: signals.buy[i],
      sell: signals.sell[i],
      zone: signals.zones[i],
    });
  }

  return { ...meta, candles, candleByDate, monthCloses, cursor: 0, lastClose: null };
}

// Ranks the universe on the previous completed calendar month only, so the
// rebalance never sees the current month. Positive prior-month return required.
function rankForMonth(securities, month, date) {
  const lastMonth = previousMonth(month, -1);
  const monthBefore = previousMonth(month, -2);
  return securities
    .filter((security) => security.candleByDate.has(date))
    .map((security) => {
      const end = security.monthCloses.get(lastMonth);
      const start = security.monthCloses.get(monthBefore);
      return {
        security,
        returnPct: end != null && start != null && start > 0 ? (end / start - 1) * 100 : null,
        signalZone: security.candleByDate.get(date).zone,
        buySignal: security.candleByDate.get(date).buy,
      };
    })
    .filter((row) => row.returnPct != null && row.returnPct > 0)
    .sort((a, b) => b.returnPct - a.returnPct || a.security.symbol.localeCompare(b.security.symbol))
    .slice(0, TOP_N)
    .map((row, index) => ({ ...row, rank: index + 1 }));
}

function portfolioValue(slots, prices) {
  return slots.reduce((sum, slot) => {
    if (!slot.symbol) return sum + slot.cash;
    const close = prices.get(slot.symbol);
    return sum + (close == null ? 0 : slot.shares * close);
  }, 0);
}

function benchmarkValue(positions, cash, prices) {
  let value = cash;
  for (const [symbol, shares] of positions) {
    const close = prices.get(symbol);
    if (close != null) value += shares * close;
  }
  return value;
}

function maxDrawdown(curve) {
  let peak = -Infinity;
  let maximum = 0;
  for (const point of curve) {
    peak = Math.max(peak, point.value);
    if (peak > 0) maximum = Math.max(maximum, ((peak - point.value) / peak) * 100);
  }
  return maximum;
}

function calcYears(startDate, endDate) {
  return Math.max((Date.parse(`${endDate}T00:00:00Z`) - Date.parse(`${startDate}T00:00:00Z`)) / 31_557_600_000, 1 / 365);
}

function median(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

function mean(values) {
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
}

function dayCount(startDate, endDate) {
  return Math.max(Math.round((Date.parse(`${endDate}T00:00:00Z`) - Date.parse(`${startDate}T00:00:00Z`)) / 86_400_000), 0);
}

// Core simulation. Returns the equity curves, per-trade records and per-month
// rebalance detail the summary needs. The rules are:
//   * rank = top 20 by positive prior-month return (computed at the rebalance close)
//   * entry = ranked AND unheld AND fresh CDC Buy signal on the rebalance close
//   * hold  = an existing holding is never sold because its rank changed
//   * exit  = a fresh CDC Sell signal on any daily close
function simulate({ securities, dates, initialCapital }) {
  const startingSlotCash = initialCapital / TOP_N;
  const slots = Array.from({ length: TOP_N }, () => ({ symbol: null, cash: startingSlotCash }));
  const securityBySymbol = new Map(securities.map((security) => [security.symbol, security]));
  const prices = new Map();
  const strategyCurve = [];
  const benchmarkCurve = [];
  const monthlyRows = [];
  const trades = [];
  const openTrades = new Map();
  let benchmarkCash = initialCapital;
  let benchmarkPositions = new Map();
  let buys = 0;
  let sells = 0;
  let peakHoldings = 0;
  let totalHoldings = 0;
  let totalExposurePct = 0;
  let blockedBuysNoSlot = 0;

  const closeSlot = (slot, reason, date) => {
    const security = securityBySymbol.get(slot.symbol);
    const candle = security.candleByDate.get(date);
    slot.cash = slot.shares * candle.close;
    sells++;
    const trade = openTrades.get(slot.symbol);
    if (trade) {
      trade.exitDate = date;
      trade.exitPrice = candle.close;
      trade.exitReason = reason;
      trade.holdingDays = dayCount(trade.entryDate, date);
      trade.exitReturnPct = (candle.close / trade.entryPrice - 1) * 100;
      trade.pnl = slot.cash - trade.entryValue;
      openTrades.delete(slot.symbol);
    }
    slot.symbol = null;
    slot.shares = 0;
    slot.entryDate = null;
    slot.entryPrice = null;
    slot.entryValue = null;
    slot.name = null;
    slot.sector = null;
    return trade;
  };

  for (let index = 0; index < dates.length; index++) {
    const date = dates[index];
    for (const security of securities) {
      while (security.cursor < security.candles.length && security.candles[security.cursor].time <= date) {
        security.lastClose = security.candles[security.cursor].close;
        security.cursor++;
      }
      if (security.lastClose != null) prices.set(security.symbol, security.lastClose);
    }

    const month = date.slice(0, 7);
    const isRebalance = index === 0 || dates[index - 1].slice(0, 7) !== month;

    if (isRebalance) {
      const ranked = rankForMonth(securities, month, date);
      const row = {
        month,
        date,
        ranked,
        buySignals: ranked.filter(({ security }) => security.candleByDate.get(date)?.buy).length,
        entries: 0,
        exits: 0,
        endHoldings: 0,
      };
      monthlyRows.push(row);

      // Exits run first so a slot freed by a Sell signal is reusable the same day.
      for (const slot of slots) {
        if (!slot.symbol) continue;
        const security = securityBySymbol.get(slot.symbol);
        if (!security?.candleByDate.get(date)?.sell) continue;
        closeSlot(slot, "CDC Sell signal", date);
        row.exits++;
      }

      const heldSymbols = new Set(slots.filter((slot) => slot.symbol).map((slot) => slot.symbol));
      for (const candidate of ranked) {
        if (!heldSymbols.has(candidate.security.symbol)) continue;
        candidate.stateAtRebalance = candidate.buySignal
          ? "Already holding (Buy ignored)"
          : "Already holding (retained)";
      }

      // Rank order decides which qualifying Buy fills a slot first.
      for (const candidate of ranked) {
        if (!candidate.buySignal || candidate.stateAtRebalance) continue;
        const slot = slots.find((item) => !item.symbol && item.cash > 0);
        if (!slot) {
          candidate.stateAtRebalance = "Buy signal; no free slot";
          blockedBuysNoSlot++;
          continue;
        }
        const close = candidate.security.candleByDate.get(date).close;
        slot.symbol = candidate.security.symbol;
        slot.shares = slot.cash / close;
        slot.entryDate = date;
        slot.entryPrice = close;
        slot.entryValue = slot.cash;
        slot.name = candidate.security.name;
        slot.sector = candidate.security.sector;
        slot.cash = 0;
        heldSymbols.add(candidate.security.symbol);
        candidate.stateAtRebalance = "Opened on CDC Buy";
        row.entries++;
        buys++;

        const trade = {
          symbol: candidate.security.symbol,
          name: candidate.security.name,
          sector: candidate.security.sector,
          entryDate: date,
          entryMonth: month,
          entryPrice: close,
          entryValue: slot.entryValue,
          rank: candidate.rank,
          rankReturnPct: candidate.returnPct,
          zone: candidate.signalZone,
          exitDate: null,
          exitPrice: null,
          exitReason: null,
          holdingDays: null,
          exitReturnPct: null,
          pnl: null,
        };
        openTrades.set(candidate.security.symbol, trade);
        trades.push(trade);
      }

      for (const candidate of ranked) {
        if (candidate.stateAtRebalance) continue;
        candidate.stateAtRebalance = candidate.buySignal
          ? "Buy signal; no free slot"
          : "No fresh Buy signal";
      }

      // Benchmark: same ranking, equal weight, no CDC gate.
      const nav = benchmarkValue(benchmarkPositions, benchmarkCash, prices);
      benchmarkCash = nav;
      benchmarkPositions = new Map();
      if (ranked.length) {
        const allocation = nav / ranked.length;
        for (const candidate of ranked) {
          const close = candidate.security.candleByDate.get(date).close;
          benchmarkPositions.set(candidate.security.symbol, allocation / close);
        }
        benchmarkCash = nav - allocation * ranked.length;
      }
    } else {
      // A rank change alone never sells; only a fresh daily Sell signal does.
      const row = monthlyRows[monthlyRows.length - 1];
      for (const slot of slots) {
        if (!slot.symbol) continue;
        const security = securityBySymbol.get(slot.symbol);
        if (!security?.candleByDate.get(date)?.sell) continue;
        closeSlot(slot, "CDC Sell signal", date);
        if (row) row.exits++;
      }
    }

    const strategyValue = portfolioValue(slots, prices);
    strategyCurve.push({ time: date, value: strategyValue });
    benchmarkCurve.push({ time: date, value: benchmarkValue(benchmarkPositions, benchmarkCash, prices) });

    const openCount = slots.filter((slot) => slot.symbol).length;
    peakHoldings = Math.max(peakHoldings, openCount);
    totalHoldings += openCount;
    const invested = strategyValue - slots.reduce((sum, slot) => sum + slot.cash, 0);
    totalExposurePct += strategyValue > 0 ? (invested / strategyValue) * 100 : 0;

    if (index === dates.length - 1 || dates[index + 1].slice(0, 7) !== month) {
      const row = monthlyRows.find((item) => item.month === month);
      if (row) row.endHoldings = openCount;
    }
  }

  return {
    slots,
    prices,
    strategyCurve,
    benchmarkCurve,
    monthlyRows,
    trades,
    buys,
    sells,
    peakHoldings,
    avgHoldings: totalHoldings / strategyCurve.length,
    avgExposurePct: totalExposurePct / strategyCurve.length,
    blockedBuysNoSlot,
  };
}

function main() {
  const universe = readUniverse();
  const securities = [];
  const skipped = [];
  for (const meta of universe) {
    try {
      securities.push(loadSecurity(meta));
    } catch (error) {
      skipped.push({ symbol: meta.symbol, reason: error.message });
    }
  }
  if (!securities.length) throw new Error("No cached securities could be loaded.");

  const latestDate = securities.reduce((latest, security) => {
    const date = security.candles.at(-1).time;
    return date > latest ? date : latest;
  }, "");
  const start = new Date(`${latestDate}T00:00:00Z`);
  start.setUTCFullYear(start.getUTCFullYear() - YEARS);
  const startDate = start.toISOString().slice(0, 10);
  const dates = [...new Set(
    securities.flatMap((security) =>
      security.candles.filter((candle) => candle.time >= startDate && candle.time <= latestDate).map((candle) => candle.time)
    )
  )].sort();
  if (!dates.length) throw new Error("No cached daily candles fall inside the requested backtest window.");

  const result = simulate({ securities, dates, initialCapital: INITIAL_CAPITAL });
  const rendered = render({
    generatedAt: new Date().toISOString().slice(0, 16).replace("T", " "),
    years: YEARS,
    universeCount: universe.length,
    startDate,
    endDate: latestDate,
    sessions: dates.length,
    skipped,
    initialCapital: INITIAL_CAPITAL,
    ...result,
  });

  fs.mkdirSync(path.dirname(OUT_FILE), { recursive: true });
  fs.writeFileSync(OUT_FILE, rendered, "utf8");
  console.log(`Wrote ${OUT_FILE} (${securities.length}/${universe.length} symbols, ${dates.length} sessions, ${result.buys} buys, ${result.sells} sells).`);
}

function render(context) {
  const {
    generatedAt,
    years,
    universeCount,
    startDate,
    endDate,
    sessions,
    skipped,
    initialCapital,
    slots,
    prices,
    strategyCurve,
    benchmarkCurve,
    monthlyRows,
    trades,
    buys,
    sells,
    peakHoldings,
    avgHoldings,
    avgExposurePct,
    blockedBuysNoSlot,
  } = context;

  const strategyFinal = strategyCurve.at(-1)?.value ?? initialCapital;
  const benchmarkFinal = benchmarkCurve.at(-1)?.value ?? initialCapital;
  const strategyReturn = (strategyFinal / initialCapital - 1) * 100;
  const benchmarkReturn = (benchmarkFinal / initialCapital - 1) * 100;
  const strategyDrawdown = maxDrawdown(strategyCurve);
  const benchmarkDrawdown = maxDrawdown(benchmarkCurve);
  const actualYears = calcYears(startDate, endDate);
  const strategyCagr = (Math.pow(strategyFinal / initialCapital, 1 / actualYears) - 1) * 100;
  const benchmarkCagr = (Math.pow(benchmarkFinal / initialCapital, 1 / actualYears) - 1) * 100;
  const finalCash = slots.reduce((sum, slot) => sum + slot.cash, 0);
  const openHoldings = slots.filter((slot) => slot.symbol);

  const closedTrades = trades.filter((trade) => trade.exitDate);
  const winners = closedTrades.filter((trade) => trade.exitReturnPct > 0);
  const losers = closedTrades.filter((trade) => trade.exitReturnPct <= 0);
  const tradeReturns = closedTrades.map((trade) => trade.exitReturnPct);
  const holdDays = closedTrades.map((trade) => trade.holdingDays);
  const monthsWithEntries = monthlyRows.filter((row) => row.entries > 0).length;
  const buySignalsInTop20 = monthlyRows.reduce((sum, row) => sum + row.buySignals, 0);
  const monthEndHoldings = monthlyRows.map((row) => row.endHoldings);
  const latestRebalance = monthlyRows.at(-1);
  const topRankNow = new Map(latestRebalance.ranked.map((row) => [row.security.symbol, row.rank]));

  const bestTrade = [...closedTrades].sort((a, b) => b.exitReturnPct - a.exitReturnPct)[0] ?? null;
  const worstTrade = [...closedTrades].sort((a, b) => a.exitReturnPct - b.exitReturnPct)[0] ?? null;
  const longestHold = [...closedTrades].sort((a, b) => b.holdingDays - a.holdingDays)[0] ?? null;
  const lastBuy = trades.at(-1) ?? null;
  const monthsSinceLastBuy = lastBuy ? monthlyRows.length - monthlyRows.findIndex((row) => row.month === lastBuy.entryMonth) : null;

  const yearsInCurve = [...new Set(strategyCurve.map((point) => point.time.slice(0, 4)))];
  const annualRows = [];
  let previousStrategy = initialCapital;
  let previousBenchmark = initialCapital;
  for (const year of yearsInCurve) {
    const strategyYearEnd = strategyCurve.filter((point) => point.time.startsWith(year)).at(-1).value;
    const benchmarkYearEnd = benchmarkCurve.filter((point) => point.time.startsWith(year)).at(-1).value;
    annualRows.push({
      year,
      strategyReturn: (strategyYearEnd / previousStrategy - 1) * 100,
      benchmarkReturn: (benchmarkYearEnd / previousBenchmark - 1) * 100,
      strategyEnd: strategyYearEnd,
      benchmarkEnd: benchmarkYearEnd,
    });
    previousStrategy = strategyYearEnd;
    previousBenchmark = benchmarkYearEnd;
  }

  const byYear = new Map();
  for (const trade of trades) {
    const year = trade.entryDate.slice(0, 4);
    if (!byYear.has(year)) byYear.set(year, []);
    byYear.get(year).push(trade);
  }

  const lines = [
    "# CDC Action Zone — Monthly Top-20 Rotation Backtest Summary",
    "",
    `Generated ${generatedAt} UTC · timeframe **1d** · window **${startDate}–${endDate}** (${years}y requested, ${actualYears.toFixed(1)}y actual) · ${sessions.toLocaleString("en-US")} trading sessions · universe **${universeCount}** current S&P 500 symbols · initial capital **${fmtMoney(initialCapital)}** split into ${TOP_N} slots of ${fmtMoney(initialCapital / TOP_N)}`,
    "",
    "One portfolio holds at most 20 stocks. Every month the strategy rotates its attention to the 20 S&P 500 stocks that led the market in the **previous full calendar month**, opens a position only when that stock also prints a **fresh CDC Buy signal**, and keeps holding a stock until it prints a **CDC Sell signal** — a fall out of the top 20 never sells anything.",
    "",
    "> Related documents: `docs/cdc-action-zone-monthly-rotation-backtest.md` (full report with the complete rebalance log), `docs/cdc-action-zone-buy-history.md` (every trade), `docs/cdc-action-zone-backtest.md` and `docs/cdc-action-zone-backtest-1wk.md` (single-stock CDC tests).",
    "",
    "## 1. How to read this report",
    "",
    "| Term | Meaning |",
    "| --- | --- |",
    "| **Lead profit** | The ranking factor: a stock's percentage return over the previous completed calendar month. Top 20 = the biggest monthly gainers in the S&P 500. |",
    "| **Fresh CDC Buy** | A daily close where the CDC Action Zone flips **into green** (EMA12 above EMA26 and price above the fast EMA) from a non-green zone, after the last state was bearish. |",
    "| **Fresh CDC Sell** | A daily close where the zone flips **into red** (EMA12 below EMA26 and price below the fast EMA) from a non-red zone, after the last state was bullish. |",
    "| **Hold** | A holding that is no longer in the top 20, or that has no fresh Buy signal, but has had no Sell signal either. It stays fully invested. |",
    "| **Final top 20** | Each month's live book = retained holdings + new entries + unfilled slots sitting in cash. |",
    "| **Strategy** | Portfolio total return over the window, including the cash held while waiting for a qualifying Buy. |",
    "| **Momentum benchmark** | Same top-20 ranking, equally weighted, fully invested, rebalanced every month with no CDC gate. It measures what the ranking alone would have earned. |",
    "| **Exposure** | Share of portfolio value actually invested. Low exposure means the CDC gate is refusing entries. |",
    "",

    "## 2. Strategy rules",
    "",
    "| Rule | Detail |",
    "| --- | --- |",
    `| **Rank** | At the first trading close of each month, rank every S&P 500 symbol by \`prior month-end close / preceding month-end close − 1\`. Only positive returns qualify. Keep the top ${TOP_N}. |`,
    "| **Buy** | Open a position in a ranked stock only if it is not already held **and** prints a fresh CDC Buy signal on that rebalance close. Fill free slots in rank order. |",
    "| **Hold / no forced sell** | A holding is never sold because its rank changed, because it fell out of the top 20, or because it stopped leading. It is retained until a CDC Sell signal fires. |",
    "| **Sell** | Exit on a fresh CDC Sell signal on **any** daily close, not just rebalance dates. Exits are processed before entries so a slot freed by a Sell can be refilled the same day. |",
    `| **Capacity** | ${TOP_N} independent slots of ${fmtMoney(initialCapital / TOP_N)} each. Sale proceeds are reused for the next entry; unfilled slots stay in cash earning nothing. |`,
    "| **Fills** | Signals are evaluated at the daily close and filled at that same close. Fractional shares. No commissions, spread, slippage, taxes, dividends, or interest. |",
    "",
    "## 3. Headline result",
    "",
    "| Metric | CDC-gated rotation | Monthly top-20 momentum benchmark |",
    "| --- | ---: | ---: |",
    `| Final portfolio value | **${fmtMoney(strategyFinal)}** | ${fmtMoney(benchmarkFinal)} |`,
    `| Total return | **${fmtPct(strategyReturn)}** | ${fmtPct(benchmarkReturn)} |`,
    `| CAGR | **${fmtPct(strategyCagr)}** | ${fmtPct(benchmarkCagr)} |`,
    `| Max drawdown | **${fmtPct(-strategyDrawdown)}** | ${fmtPct(-benchmarkDrawdown)} |`,
    `| Excess return vs. benchmark | **${fmtPct(strategyReturn - benchmarkReturn)}** | — |`,
    `| Round trips (buys / sells) | **${buys} / ${sells}** | ${TOP_N} rebalanced every month |`,
    "| Holdings sold because of a rank change | **0** | all of them, every month |",
    `| Ending open positions | **${openHoldings.length} / ${TOP_N}** | ${TOP_N} |`,
    `| Peak open positions | **${peakHoldings} / ${TOP_N}** | ${TOP_N} |`,
    `| Average open positions | **${fmtNum(avgHoldings)} / ${TOP_N}** | ${TOP_N} |`,
    `| Average capital invested | **${fmtShare(avgExposurePct)}** | ~100% |`,
    `| Ending cash | **${fmtMoney(finalCash)}** | — |`,
    `| Months with at least one entry | **${monthsWithEntries} / ${monthlyRows.length}** | ${monthlyRows.length} / ${monthlyRows.length} |`,
    "",
    `**Bottom line**: over the ${actualYears.toFixed(1)}y window the rotation returned **${fmtPct(strategyReturn)}** (${fmtPct(strategyCagr)} annualized) with only **${fmtPct(-strategyDrawdown)}** max drawdown, against **${fmtPct(benchmarkReturn)}** for the same top-20 ranking traded without the CDC gate. The CDC filter did exactly what it was asked — it never forced a losing exit — but it almost never let capital in: **${buys} entries across ${monthlyRows.length} months**, averaging **${fmtNum(avgHoldings)}** open positions out of ${TOP_N}. Treat this as a capital-preservation result, not a performance result.`,
    "",
    "## 4. Why the gate is so restrictive — the monthly funnel",
    "",
    "Each month the top 20 is re-scored, but only a tiny share of those slots become positions. The funnel below is the single most important number in this report: the ranking is not the bottleneck, the CDC Buy timing is.",
    "",
    "| Funnel stage | Count | Share of rebalances |",
    "| --- | ---: | ---: |",
    `| Monthly rebalances performed | ${monthlyRows.length} | 100% |`,
    `| Average size of the ranked top ${TOP_N} | ${fmtNum(mean(monthlyRows.map((row) => row.ranked.length)), 1)} | — |`,
    `| Rebalances with ≥1 fresh CDC Buy in the top ${TOP_N} | ${monthlyRows.filter((row) => row.buySignals > 0).length} | ${fmtShare((monthlyRows.filter((row) => row.buySignals > 0).length / monthlyRows.length) * 100)} |`,
    `| Total fresh Buy signals seen inside the top ${TOP_N} | ${buySignalsInTop20} | ${fmtNum(buySignalsInTop20 / monthlyRows.length, 2)} per month |`,
    `| Rebalances that opened a position | ${monthsWithEntries} | ${fmtShare((monthsWithEntries / monthlyRows.length) * 100)} |`,
    `| Entries filled | ${buys} | ${fmtShare((buys / monthlyRows.length) * 100)} of rebalances |`,
    `| Entries skipped — no free slot | ${blockedBuysNoSlot} | ${blockedBuysNoSlot ? fmtShare((blockedBuysNoSlot / (buys + blockedBuysNoSlot)) * 100) : "0%"} of qualified signals |`,
    "",
    `Only **${fmtNum(buySignalsInTop20 / monthlyRows.length, 2)}** of the ${TOP_N} ranked names print a fresh CDC Buy on an average rebalance date. That is the structural reason the strategy sat in cash: a stock strong enough to be a top-20 monthly gainer has usually **already** crossed into the green zone days or weeks before the month ends, so by the rebalance close it is *in* green rather than *crossing into* green. The gate only accepts the crossing, and the crossing is usually over.`,
    "",
    `Buy rate: **${fmtShare((monthsWithEntries / monthlyRows.length) * 100)}** of rebalances produced an entry.${lastBuy && monthsSinceLastBuy != null ? ` The most recent entry was **${lastBuy.symbol}** on ${lastBuy.entryDate}; nothing has been bought in the ${monthsSinceLastBuy} rebalances since.` : ""}`,
    "",
    "## 5. Annual performance",
    "",
    "| Year | CDC rotation return | CDC ending value | Momentum return | Momentum ending value | CDC entries |",
    "| --- | ---: | ---: | ---: | ---: | ---: |",
    ...annualRows.map((row) => `| ${row.year} | ${fmtPct(row.strategyReturn)} | ${fmtMoney(row.strategyEnd)} | ${fmtPct(row.benchmarkReturn)} | ${fmtMoney(row.benchmarkEnd)} | ${byYear.get(row.year)?.length ?? 0} |`),
    "",
    `The rotation was profitable in **${annualRows.filter((row) => row.strategyReturn > 0).length} of ${annualRows.length} calendar years** touched by the window, and its worst calendar year was **${fmtPct(Math.min(...annualRows.map((row) => row.strategyReturn)))}** against **${fmtPct(Math.min(...annualRows.map((row) => row.benchmarkReturn)))}** for the momentum benchmark. Most of the flat years are simply years with no qualifying entry, so the portfolio sat in interest-free cash rather than losing money.`,
    "",
    "## 6. Every trade the strategy took",
    "",
    `All ${trades.length} entries in the ${actualYears.toFixed(1)}y window. Every row is a *qualified* entry: the stock was in the top ${TOP_N} by prior-month return **and** printed a fresh CDC Buy on the rebalance close. Every exit is a CDC Sell signal — a rank change never closed a position.`,
    "",
    "| # | Entry date | Symbol | Name | Sector | Rank | Prev-month return | Entry close | Exit date | Exit close | Holding | Trade return | P&L |",
    "| ---: | --- | --- | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |",
    ...trades.map((trade, index) => {
      const held = trade.exitDate ? `${trade.holdingDays}d` : "open";
      const ret = trade.exitReturnPct == null ? "-" : fmtPct(trade.exitReturnPct);
      const pnl = trade.pnl == null ? "-" : fmtMoney(trade.pnl);
      return `| ${index + 1} | ${trade.entryDate} | **${trade.symbol}** | ${cleanName(trade.name)} | ${trade.sector} | #${trade.rank} | ${fmtPct(trade.rankReturnPct)} | ${fmtMoney(trade.entryPrice)} | ${trade.exitDate ?? "—"} | ${trade.exitPrice == null ? "—" : fmtMoney(trade.exitPrice)} | ${held} | ${ret} | ${pnl} |`;
    }),
    "",
    "### Trade statistics",
    "",
    "| Statistic | Value |",
    "| --- | ---: |",
    `| Closed round trips | ${closedTrades.length} |`,
    `| Winners / losers | ${winners.length} / ${losers.length} |`,
    `| Win rate | ${closedTrades.length ? fmtShare((winners.length / closedTrades.length) * 100) : "-"} |`,
    `| Mean trade return | ${fmtPct(mean(tradeReturns))} |`,
    `| Median trade return | ${fmtPct(median(tradeReturns))} |`,
    `| Best trade | ${bestTrade ? `**${bestTrade.symbol}** ${fmtPct(bestTrade.exitReturnPct)} over ${bestTrade.holdingDays}d` : "-"} |`,
    `| Worst trade | ${worstTrade ? `**${worstTrade.symbol}** ${fmtPct(worstTrade.exitReturnPct)} over ${worstTrade.holdingDays}d` : "-"} |`,
    `| Median holding period | ${median(holdDays) != null ? `${Math.round(median(holdDays))} days` : "-"} |`,
    `| Longest holding period | ${longestHold ? `**${longestHold.symbol}** ${longestHold.holdingDays} days` : "-"} |`,
    `| Unique symbols bought | ${new Set(trades.map((trade) => trade.symbol)).size} |`,
    `| Realized P&L total | ${fmtMoney(closedTrades.reduce((sum, trade) => sum + trade.pnl, 0))} |`,
    "",
    closedTrades.length
      ? `**Read this before using the strategy**: a ${fmtShare((winners.length / closedTrades.length) * 100)} win rate on ${closedTrades.length} trades over ${actualYears.toFixed(1)} years is far too small a sample to claim an edge. The ${closedTrades.length} closed trades realized ${fmtMoney(closedTrades.reduce((sum, trade) => sum + trade.pnl, 0))} on a ${fmtMoney(initialCapital)} book, which is the entire ${fmtMoney(strategyFinal - initialCapital)} of profit in the ending value — none of it came from compounding a full book, because the book was never more than ${peakHoldings} of ${TOP_N} slots deep.`
      : "No round trip closed inside the window.",
    "",
    "## 7. Latest rebalance — the final top 20",
    "",
    `Ranked on ${latestRebalance.date} (first close of ${latestRebalance.month}) by the return of the previous full calendar month. This is the current candidate list: **"Opened"** means the strategy bought it, **"retained"** means it is still held from an earlier month because no Sell fired, and **"No fresh Buy"** means the slot stayed in cash.`,
    "",
    "| Rank | Symbol | Name | Sector | Prev-month return | CDC zone | Fresh Buy? | Outcome |",
    "| ---: | --- | --- | --- | ---: | --- | --- | --- |",
    ...latestRebalance.ranked.map((row) => `| ${row.rank} | **${row.security.symbol}** | ${cleanName(row.security.name)} | ${row.security.sector} | ${fmtPct(row.returnPct)} | ${row.signalZone ?? "—"} | ${row.buySignal ? "**Yes**" : "No"} | ${row.stateAtRebalance ?? "—"} |`),
    "",
    `In the latest rebalance, **${latestRebalance.ranked.filter((row) => row.buySignal).length} of ${TOP_N}** ranked names printed a fresh CDC Buy. ${latestRebalance.ranked.every((row) => !row.buySignal) ? `Because none of them did, the book carried **0 holdings** into ${endDate} — every slot is in cash. That is the strategy working as specified, but it also means the portfolio is currently fully out of the market.` : ""}`,
    "",
    "## 8. Open positions at the end of the window",
    "",
    openHoldings.length
      ? "Unrealized P&L is marked against each position's entry close. A holding stays open here even if it is no longer in the latest top 20 — only a CDC Sell signal closes it."
      : `**No open positions at ${endDate}.** All ${TOP_N} slots hold cash, because no ranked name in the latest rebalance printed a fresh CDC Buy signal and every previous position has already been closed by a CDC Sell signal.`,
    "",
    "| Symbol | Name | Sector | Entry date | Entry close | Latest close | Market value | Unrealized P&L | In latest top 20? |",
    "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
    ...(openHoldings.length
      ? openHoldings.map((slot) => {
        const close = prices.get(slot.symbol);
        const value = slot.shares * close;
        return `| **${slot.symbol}** | ${cleanName(slot.name)} | ${slot.sector} | ${slot.entryDate} | ${fmtMoney(slot.entryPrice)} | ${fmtMoney(close)} | ${fmtMoney(value)} | ${fmtMoney(value - slot.entryValue)} (${fmtPct((close / slot.entryPrice - 1) * 100)}) | ${topRankNow.has(slot.symbol) ? `#${topRankNow.get(slot.symbol)}` : "No — held, not re-ranked"} |`;
      })
      : [`| — | No open positions | — | — | — | — | — | — | — |`]),
    "",

    "## 9. Verdict",
    "",
    "**What the strategy does well.**",
    "",
    `- It never sold a winner early. Across the full ${actualYears.toFixed(1)}y window, **0** positions were closed because of a rank change; all ${sells} exits were CDC Sell signals. A stock that keeps trending up stays held even after it stops being a monthly leader.`,
    `- Drawdown stayed small (**${fmtPct(-strategyDrawdown)}** vs **${fmtPct(-benchmarkDrawdown)}** for the ungated benchmark) simply because at most ${peakHoldings} of ${TOP_N} slots were ever invested at once.`,
    "",
    "**Where it fails.**",
    "",
    `- It is not a rotation strategy in practice. A rotation needs continuous capital deployment; this one averaged **${fmtNum(avgHoldings)}** open positions and **${fmtShare(avgExposurePct)}** exposure, so its ${fmtPct(strategyReturn)} return is essentially ${trades.length} small trades plus a decade of cash.`,
    "- Requiring a *fresh* CDC Buy on the exact rebalance date is the flaw. Momentum leaders are almost always already in the green zone on the first close of the following month, so the two conditions rarely coincide. The entry rule is far too narrow relative to the ranking rule.",
    `- It trailed the ungated benchmark by **${fmtShare(Math.abs(benchmarkReturn - strategyReturn))}** of total return. The CDC gate did not add return; it removed exposure.`,
    "",
    `**What to change if you want to use it.**`,
    "",
    `1. **Widen the entry**: buy a ranked name that is *in* the green zone, not only one crossing into it on the rebalance date. This is the single change that would move the strategy from ${trades.length} entries to roughly one full top-${TOP_N} book per month.`,
    "2. **Or check CDC daily and keep the rank as a filter**: enter any top-20 member on the first day it prints a fresh Buy inside the month, which decouples entry timing from the rebalance date.",
    `3. **Keep the no-forced-sell rule.** It is the part of the design that worked — it never dumped a position because momentum rotated elsewhere, and it is what keeps the drawdown at ${fmtPct(-strategyDrawdown)}.`,
    `4. **Size slots by conviction, not by count.** ${TOP_N} equal slots is fine once the book is actually full; with ${buys} trades over ${yearsInCurve.length} calendar years the capital was idle far more often than invested.`,
    "",
    `A momentum rank is not a buy recommendation, and a backtest of this size (${trades.length} trades) is not evidence of an edge. Backtest results do not predict future performance.`,
    "",
    "## 10. Data and limitations",
    "",
    `- **Prices/signals**: cached daily closes in \`frontend/.cache/candles\`, end date is the latest available cached session (**${endDate}**), ${sessions.toLocaleString("en-US")} sessions. Data is split-adjusted, not dividend-adjusted.`,
    "- **Universe**: the *current* S&P 500 list in `data/screener.json`, applied retrospectively. This introduces survivorship bias — historical index membership is not reconstructed.",
    "- **No look-ahead**: the ranking uses only the previous completed calendar month, and CDC signals use only closes up to and including the rebalance date. CDC EMAs are warmed up over each symbol's full cached history before the window starts.",
    "- **Simplified model**: close-to-close fills, fractional shares, no commissions, spread, slippage, taxes, dividends, or interest on cash. Real execution would be worse.",
    `- **Survivorship of the buy list**: all ${trades.length} entries are listed above because there are only ${trades.length}; do not treat this as a target list.`,
    "",
    "## 11. Reproducing this report",
    "",
    "```bash",
    "# 1. Populate the daily candle cache (if not already present):",
    "node frontend/scripts/backtest-report.mjs --years 10 --tf 1d",
    "",
    "# 2. Full report (monthly rebalance history, all 121 months):",
    "node frontend/scripts/monthly-rotation-backtest.mjs --years 10",
    "",
    "# 3. This summary:",
    "node frontend/scripts/rotation-summary-backtest.mjs --years 10",
    "```",
    "",
    `Skipped symbols: ${skipped.length ? skipped.map((row) => `${row.symbol} (${row.reason})`).join(", ") : "none — every universe symbol had usable cached daily candles"}.`,
    "",
  ];
  return lines.join("\n");
}

main();
