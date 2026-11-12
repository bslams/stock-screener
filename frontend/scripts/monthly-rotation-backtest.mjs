// Backtests a monthly top-20 prior-month-gainers rotation with CDC entries
// and daily CDC exits, then writes a reproducible Markdown report.
//
// Usage: node scripts/monthly-rotation-backtest.mjs [--years 10]
// Candle data is read from .cache/candles/*_1d.json, populated by
// scripts/backtest-report.mjs.

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { cdcActionZone } from "../src/lib/indicators.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..", "..");
const CACHE_DIR = path.join(ROOT, "frontend", ".cache", "candles");
const OUT_FILE = path.join(ROOT, "docs", "cdc-action-zone-monthly-rotation-backtest.md");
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
  return `$${value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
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
    .map((entry) => ({ symbol: String(entry.symbol), name: entry.name || entry.symbol, sector: entry.sector || "-" }));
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
        returnPct: end != null && start != null && start > 0 ? ((end / start) - 1) * 100 : null,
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

function render({
  generatedAt,
  startDate,
  endDate,
  years,
  universeCount,
  securities,
  skipped,
  monthlyRows,
  latestRebalance,
  slots,
  prices,
  strategyCurve,
  benchmarkCurve,
  buys,
  sells,
  peakHoldings,
  avgHoldings,
  avgExposurePct,
  finalCash,
  initialCapital,
}) {
  const strategyFinal = strategyCurve.at(-1)?.value ?? initialCapital;
  const benchmarkFinal = benchmarkCurve.at(-1)?.value ?? initialCapital;
  const strategyReturn = ((strategyFinal / initialCapital) - 1) * 100;
  const benchmarkReturn = ((benchmarkFinal / initialCapital) - 1) * 100;
  const strategyDrawdown = maxDrawdown(strategyCurve);
  const benchmarkDrawdown = maxDrawdown(benchmarkCurve);
  const actualYears = calcYears(strategyCurve[0].time, endDate);
  const strategyCagr = (Math.pow(strategyFinal / initialCapital, 1 / actualYears) - 1) * 100;
  const benchmarkCagr = (Math.pow(benchmarkFinal / initialCapital, 1 / actualYears) - 1) * 100;
  const holdings = slots
    .filter((slot) => slot.symbol)
    .map((slot) => {
      const close = prices.get(slot.symbol);
      const value = slot.shares * close;
      const pnl = value - slot.entryValue;
      return { ...slot, close, value, pnl, pnlPct: (close / slot.entryPrice - 1) * 100 };
    })
    .sort((a, b) => b.value - a.value);
  const topRanks = new Map(latestRebalance.ranked.map((row) => [row.security.symbol, row.rank]));
  const yearsInCurve = [...new Set(strategyCurve.map((point) => point.time.slice(0, 4)))];
  const annualRows = [];
  let previousStrategy = initialCapital;
  let previousBenchmark = initialCapital;
  for (const year of yearsInCurve) {
    const strategyYearEnd = strategyCurve.filter((point) => point.time.startsWith(year)).at(-1).value;
    const benchmarkYearEnd = benchmarkCurve.filter((point) => point.time.startsWith(year)).at(-1).value;
    annualRows.push({
      year,
      strategyReturn: ((strategyYearEnd / previousStrategy) - 1) * 100,
      benchmarkReturn: ((benchmarkYearEnd / previousBenchmark) - 1) * 100,
      strategyEnd: strategyYearEnd,
      benchmarkEnd: benchmarkYearEnd,
    });
    previousStrategy = strategyYearEnd;
    previousBenchmark = benchmarkYearEnd;
  }
  const monthlyTable = monthlyRows.map((row) =>
    `| ${row.month} | ${row.date} | ${row.ranked.length} | ${row.buySignals} | ${row.entries} | ${row.exits} | ${row.endHoldings} |`
  );
  const top20Table = latestRebalance.ranked.map((row) => {
    const symbol = row.security.symbol;
    const state = row.stateAtRebalance;
    return `| ${row.rank} | ${symbol} | ${cleanName(row.security.name)} | ${fmtPct(row.returnPct)} | ${row.signalZone || "-"} | ${row.buySignal ? "Yes" : "No"} | ${state} |`;
  });
  const holdingsTable = holdings.map((slot) =>
    `| ${slot.symbol} | ${cleanName(slot.name)} | ${slot.entryDate} | ${fmtMoney(slot.entryPrice)} | ${fmtMoney(slot.close)} | ${fmtMoney(slot.value)} | ${fmtMoney(slot.pnl)} (${fmtPct(slot.pnlPct)}) | ${topRanks.has(slot.symbol) ? topRanks.get(slot.symbol) : "-"} |`
  );

  const lines = [
    "# CDC Action Zone — Monthly Top-20 Rotation Backtest",
    "",
    `Generated ${generatedAt} UTC · timeframe **1d** · window **${startDate}–${endDate}** (${years}y requested) · universe **${universeCount}** current S&P 500 symbols · ${securities.length} with usable cached history.`,
    "",
    "## Strategy rules",
    "",
    `- At the first available trading close of each month, rank symbols by **positive return over the previous full calendar month** (prior month-end close / preceding month-end close − 1). Keep the top ${TOP_N}; only information available before the rebalance close is used.`,
    `- Open an unheld ranked symbol only when a **fresh daily CDC Buy signal** (EMA${FAST_LEN}/${SLOW_LEN}) occurs on that monthly rebalance date. Fill open slots in rank order; no more than ${TOP_N} positions may be open.`,
    "- Check CDC Sell signals on every daily close and exit an existing position only on a fresh Sell signal. Monthly rank changes alone never sell a holding; a held symbol stays invested even after it falls out of the top 20.",
    "- A Buy that cannot be filled because all slots are occupied is not queued. The stock can enter later only if it is again top-20 and a fresh Buy signal occurs at a later monthly rebalance.",
    `- Start with **${fmtMoney(initialCapital)}** in ${TOP_N} independent slots (${fmtMoney(initialCapital / TOP_N)} each). Reuse a slot's sale proceeds for its next entry; unfilled slots remain in cash without interest.`,
    "- Signals and rankings are evaluated at the daily close and trades are filled at that same close. Fractional shares are allowed. No commissions, spread, slippage, taxes, dividends, or interest are modeled.",
    "",
    "The comparison is a **monthly top-20 momentum-only benchmark**: it uses the same prior-month return ranking, sells/rebalances all positions at each monthly close, and equally weights the selected names, but ignores CDC signals. This isolates the effect of the CDC entry/exit rules from the stock-selection ranking.",
    "",
    "## Headline results",
    "",
    "| Metric | CDC-gated rotation | Monthly top-20 momentum benchmark |",
    "| --- | ---: | ---: |",
    `| Final portfolio value | ${fmtMoney(strategyFinal)} | ${fmtMoney(benchmarkFinal)} |`,
    `| Total return | ${fmtPct(strategyReturn)} | ${fmtPct(benchmarkReturn)} |`,
    `| CAGR | ${fmtPct(strategyCagr)} | ${fmtPct(benchmarkCagr)} |`,
    `| Max drawdown | ${fmtPct(-strategyDrawdown)} | ${fmtPct(-benchmarkDrawdown)} |`,
    `| Excess return vs. benchmark | ${fmtPct(strategyReturn - benchmarkReturn)} | - |`,
    `| CDC buys / sells | ${buys} / ${sells} | - |`,
    "| Rank-only forced sells | 0 | - |",
    `| Ending open positions | ${holdings.length} / ${TOP_N} | ${benchmarkCurve.length ? TOP_N : 0} target slots |`,
    `| Average open positions | ${fmtNum(avgHoldings)} / ${TOP_N} | ${TOP_N} target slots |`,
    `| Peak open positions | ${peakHoldings} / ${TOP_N} | ${TOP_N} target slots |`,
    `| Average capital invested | ${fmtPct(avgExposurePct)} | approximately 100% after initial rebalance |`,
    `| Ending cash | ${fmtMoney(finalCash)} | - |`,
    `| Monthly rebalances | ${monthlyRows.length} | ${monthlyRows.length} |`,
    "",
    "Returns are portfolio-level and include cash held while awaiting a qualifying Buy signal. A negative max-drawdown value is shown as a loss from the prior equity peak.",
    "",
    "## Annual performance",
    "",
    "| Year | CDC rotation return | CDC ending value | Momentum return | Momentum ending value |",
    "| --- | ---: | ---: | ---: | ---: |",
    ...annualRows.map((row) => `| ${row.year} | ${fmtPct(row.strategyReturn)} | ${fmtMoney(row.strategyEnd)} | ${fmtPct(row.benchmarkReturn)} | ${fmtMoney(row.benchmarkEnd)} |`),
    "",
    `## Latest rebalance top ${TOP_N}: ${latestRebalance.month} (executed ${latestRebalance.date})`,
    "",
    `The table shows the leaders by the previous full calendar month's return, the CDC zone and fresh Buy signal on the rebalance close, and what the strategy did. Existing holdings are retained unless that day's CDC Sell signal closes them.`,
    "",
    "| Rank | Symbol | Name | Previous-month return | CDC zone | Fresh Buy? | Rebalance outcome |",
    "| ---: | --- | --- | ---: | --- | --- | --- |",
    ...top20Table,
    "",
    `## Open positions at ${endDate}`,
    "",
    "Unrealized P&L is marked against each position's current entry price. Holdings remain open below even when they are no longer in the latest top-20 ranking; only a CDC Sell signal exits them.",
    "",
    "| Symbol | Name | Entry date | Entry close | Latest close | Market value | Unrealized P&L | Latest top-20 rank |",
    "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ...(holdingsTable.length ? holdingsTable : ["| — | No open positions | — | — | — | — | — | — |"]),
    "",
    `## Monthly rebalance history (${monthlyRows.length} months)`,
    "",
    "| Month | Rebalance date | Top-20 count | Fresh Buy signals in top 20 | New entries | CDC exits during month | Holdings at month-end |",
    "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ...monthlyTable,
    "",
    "## Data and limitations",
    "",
    `- Prices/signals use the cached daily closes in \`frontend/.cache/candles\`; the end date is the latest available cached session (**${endDate}**). Missing or unusable files are excluded and listed below.`,
    "- The universe is the current S&P 500 list in data/screener.json, applied retrospectively. This introduces survivorship bias; historical index membership is not reconstructed.",
    "- Historical Yahoo close data is used (split-adjusted, not dividend-adjusted). The result is a simplified close-to-close simulation, not an estimate of executable returns.",
    "- The top-20 ranking is strictly lagged to the previous completed calendar month. CDC signals are computed over each symbol's full available history so EMA values are warmed up before the test window.",
    "- A high momentum rank is not a buy recommendation. Backtest results do not predict future performance.",
    "",
    "To reproduce this report, run `node frontend/scripts/monthly-rotation-backtest.mjs [--years 10]` from the repository root. If daily candle caches are missing, populate them first with `node frontend/scripts/backtest-report.mjs --years 10 --tf 1d`.",
    "",
    `## Skipped symbols (${skipped.length})`,
    "",
    ...(skipped.length
      ? ["| Symbol | Reason |", "| --- | --- |", ...skipped.map((row) => `| ${row.symbol} | ${row.reason} |`)]
      : ["All universe symbols had usable cached daily candles."]),
    "",
  ];
  return lines.join("\n");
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

  const initialCapital = INITIAL_CAPITAL;
  const startingSlotCash = initialCapital / TOP_N;
  const slots = Array.from({ length: TOP_N }, () => ({ symbol: null, cash: startingSlotCash }));
  const prices = new Map();
  const strategyCurve = [];
  const benchmarkCurve = [];
  const monthlyRows = [];
  const monthRowByKey = new Map();
  const securityBySymbol = new Map(securities.map((security) => [security.symbol, security]));
  const monthSnapshots = new Map();
  let benchmarkCash = initialCapital;
  let benchmarkPositions = new Map();
  let buys = 0;
  let sells = 0;
  let peakHoldings = 0;
  let totalHoldings = 0;
  let totalExposurePct = 0;
  let latestRebalance = null;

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
      monthRowByKey.set(month, row);

      for (const slot of slots) {
        if (!slot.symbol) continue;
        const security = securityBySymbol.get(slot.symbol);
        const candle = security?.candleByDate.get(date);
        if (!candle?.sell) continue;
        slot.cash = slot.shares * candle.close;
        row.exits++;
        sells++;
        slot.symbol = null;
        slot.shares = 0;
        slot.entryDate = null;
        slot.entryPrice = null;
        slot.entryValue = null;
        slot.name = null;
      }

      const heldSymbols = new Set(slots.filter((slot) => slot.symbol).map((slot) => slot.symbol));
      for (const candidate of ranked) {
        if (heldSymbols.has(candidate.security.symbol)) {
          candidate.stateAtRebalance = candidate.buySignal
            ? "Already holding (Buy ignored)"
            : "Already holding (retained)";
        }
      }
      const buyQualified = ranked.filter((candidate) => candidate.buySignal);
      for (const candidate of buyQualified) {
        if (candidate.stateAtRebalance) continue;
        const slot = slots.find((item) => !item.symbol && item.cash > 0);
        if (!slot) {
          candidate.stateAtRebalance = "Buy signal; no free slot";
          continue;
        }
        const close = candidate.security.candleByDate.get(date).close;
        slot.symbol = candidate.security.symbol;
        slot.shares = slot.cash / close;
        slot.entryDate = date;
        slot.entryPrice = close;
        slot.entryValue = slot.cash;
        slot.name = candidate.security.name;
        slot.cash = 0;
        heldSymbols.add(candidate.security.symbol);
        candidate.stateAtRebalance = "Opened on CDC Buy";
        row.entries++;
        buys++;
      }
      for (const candidate of ranked) {
        if (candidate.stateAtRebalance) continue;
        candidate.stateAtRebalance = candidate.buySignal
          ? "Buy signal; no free slot"
          : "No fresh Buy signal";
      }
      latestRebalance = row;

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
      const row = monthRowByKey.get(month);
      for (const slot of slots) {
        if (!slot.symbol) continue;
        const security = securityBySymbol.get(slot.symbol);
        const candle = security?.candleByDate.get(date);
        if (!candle?.sell) continue;
        slot.cash = slot.shares * candle.close;
        row.exits++;
        sells++;
        slot.symbol = null;
        slot.shares = 0;
        slot.entryDate = null;
        slot.entryPrice = null;
        slot.entryValue = null;
        slot.name = null;
      }
    }

    const strategyValue = portfolioValue(slots, prices);
    const momentumValue = benchmarkValue(benchmarkPositions, benchmarkCash, prices);
    strategyCurve.push({ time: date, value: strategyValue });
    benchmarkCurve.push({ time: date, value: momentumValue });

    const openCount = slots.filter((slot) => slot.symbol).length;
    peakHoldings = Math.max(peakHoldings, openCount);
    totalHoldings += openCount;
    totalExposurePct += strategyValue > 0 ? ((strategyValue - slots.reduce((sum, slot) => sum + slot.cash, 0)) / strategyValue) * 100 : 0;
    if (index === dates.length - 1 || dates[index + 1].slice(0, 7) !== month) {
      monthSnapshots.set(month, openCount);
    }
  }

  for (const row of monthlyRows) row.endHoldings = monthSnapshots.get(row.month) ?? 0;
  const endingCash = slots.reduce((sum, slot) => sum + slot.cash, 0);
  const avgHoldings = totalHoldings / strategyCurve.length;
  const avgExposurePct = totalExposurePct / strategyCurve.length;
  const rendered = render({
    generatedAt: new Date().toISOString().slice(0, 16).replace("T", " "),
    startDate: strategyCurve[0].time,
    endDate: strategyCurve.at(-1).time,
    years: YEARS,
    universeCount: universe.length,
    securities,
    skipped,
    monthlyRows,
    latestRebalance,
    slots,
    prices,
    strategyCurve,
    benchmarkCurve,
    buys,
    sells,
    peakHoldings,
    avgHoldings,
    avgExposurePct,
    finalCash: endingCash,
    initialCapital,
  });
  fs.mkdirSync(path.dirname(OUT_FILE), { recursive: true });
  fs.writeFileSync(OUT_FILE, rendered, "utf8");
  console.log(`Wrote ${OUT_FILE} (${securities.length}/${universe.length} symbols, ${dates.length} sessions, ${buys} buys, ${sells} sells).`);
}

main();
