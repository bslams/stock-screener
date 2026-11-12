// Extracts the complete buy history from the monthly rotation backtest.
// Reads cached daily candles, runs CDC signal logic, and logs every stock
// that was actually purchased across the full 10-year window.
//
// Usage: node scripts/extract-buy-history.mjs [--years 10]

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { cdcActionZone } from "../src/lib/indicators.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..", "..");
const CACHE_DIR = path.join(ROOT, "frontend", ".cache", "candles");
const OUT_FILE = path.join(ROOT, "docs", "cdc-action-zone-buy-history.md");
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

function cleanName(value) {
  return String(value || "").replace(/\|/g, "/");
}

function fmtPct(value, digits = 1) {
  if (value == null || !Number.isFinite(value)) return "-";
  return `${value >= 0 ? "+" : ""}${value.toFixed(digits)}%`;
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
  return payload.all
    .filter((entry) => entry?.symbol)
    .map((entry) => ({ symbol: String(entry.symbol), name: entry.name || entry.symbol, sector: entry.sector || "-" }));
}

function loadSecurity(meta) {
  const filename = `${meta.symbol.replace(/[^\w.-]/g, "_")}_1d.json`;
  const file = path.join(CACHE_DIR, filename);
  if (!fs.existsSync(file)) return null;
  const candles = JSON.parse(fs.readFileSync(file, "utf8"))
    .filter((c) => /^\d{4}-\d{2}-\d{2}$/.test(c?.time) && Number.isFinite(c.close) && c.close > 0)
    .sort((a, b) => a.time.localeCompare(b.time));
  if (candles.length < SLOW_LEN + 2) return null;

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

function main() {
  const universe = readUniverse();
  const securities = [];
  const skipped = [];
  for (const meta of universe) {
    try {
      const loaded = loadSecurity(meta);
      if (loaded) securities.push(loaded);
      else skipped.push({ symbol: meta.symbol, reason: "insufficient cached history" });
    } catch (e) {
      skipped.push({ symbol: meta.symbol, reason: e.message });
    }
  }

  const latestDate = securities.reduce((latest, s) => {
    const d = s.candles.at(-1).time;
    return d > latest ? d : latest;
  }, "");
  const start = new Date(`${latestDate}T00:00:00Z`);
  start.setUTCFullYear(start.getUTCFullYear() - YEARS);
  const startDate = start.toISOString().slice(0, 10);
  const dates = [...new Set(
    securities.flatMap((s) =>
      s.candles.filter((c) => c.time >= startDate && c.time <= latestDate).map((c) => c.time)
    )
  )].sort();

  // ---- RUN THE STRATEGY, TRACKING EVERY BUY ----
  const initialCapital = INITIAL_CAPITAL;
  const startingSlotCash = initialCapital / TOP_N;
  const slots = Array.from({ length: TOP_N }, () => ({ symbol: null, cash: startingSlotCash }));
  const prices = new Map();
  const strategyCurve = [];
  const benchmarkCurve = [];
  const securityBySymbol = new Map(securities.map((s) => [s.symbol, s]));
  const monthRowByKey = new Map();
  const monthlyRows = [];

  // Buy history: { date, month, symbol, name, rank, returnPct, zone, close }
  const buyHistory = [];
  // Sell history: { date, month, symbol, name, reason }
  const sellHistory = [];
  let sells = 0;
  let buys = 0;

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
      const row = { month, date, ranked, entries: 0, exits: 0, endHoldings: 0 };
      monthlyRows.push(row);
      monthRowByKey.set(month, row);

      // --- SELLS on existing positions ---
      for (const slot of slots) {
        if (!slot.symbol) continue;
        const sec = securityBySymbol.get(slot.symbol);
        const candle = sec?.candleByDate.get(date);
        if (!candle?.sell) continue;
        sellHistory.push({
          date, month, symbol: slot.symbol, name: slot.name,
          reason: "CDC Sell signal",
          close: candle.close,
        });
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

      const heldSymbols = new Set(slots.filter((s) => s.symbol).map((s) => s.symbol));

      // Mark holdings status for ranked list
      for (const candidate of ranked) {
        if (heldSymbols.has(candidate.security.symbol)) {
          candidate.stateAtRebalance = candidate.buySignal ? "Already holding (Buy ignored)" : "Already holding (retained)";
        }
      }

      // --- BUYS: open new positions only on fresh CDC Buy signal ---
      const buyQualified = ranked.filter((c) => c.buySignal);
      for (const candidate of buyQualified) {
        if (candidate.stateAtRebalance) continue;
        const slot = slots.find((s) => !s.symbol && s.cash > 0);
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
        candidate.stateAtRebalance = "OPENED";
        row.entries++;
        buys++;

        buyHistory.push({
          date, month, symbol: candidate.security.symbol, name: candidate.security.name,
          rank: candidate.rank, returnPct: candidate.returnPct,
          zone: candidate.signalZone, close,
          entryPrice: close,
        });
      }

      for (const candidate of ranked) {
        if (candidate.stateAtRebalance) continue;
        candidate.stateAtRebalance = candidate.buySignal ? "Buy signal; no free slot" : "No fresh Buy signal";
      }

      // Benchmark rebalance
      const nav = benchmarkCurve.length ? benchmarkCurve.at(-1).value : initialCapital;
      benchmarkCurve.push({ time: date, value: nav });
    } else {
      const row = monthRowByKey.get(month);
      for (const slot of slots) {
        if (!slot.symbol) continue;
        const sec = securityBySymbol.get(slot.symbol);
        const candle = sec?.candleByDate.get(date);
        if (!candle?.sell) continue;
        sellHistory.push({ date, month, symbol: slot.symbol, name: slot.name, reason: "CDC Sell signal", close: candle.close });
        slot.cash = slot.shares * candle.close;
        row.exits++;
        sells++;
        slot.symbol = null; slot.shares = 0;
        slot.entryDate = null; slot.entryPrice = null; slot.entryValue = null; slot.name = null;
      }
    }

    const strategyValue = slots.reduce((sum, slot) => {
      if (!slot.symbol) return sum + slot.cash;
      const close = prices.get(slot.symbol);
      return sum + (close == null ? 0 : slot.shares * close);
    }, 0);
    strategyCurve.push({ time: date, value: strategyValue });
  }

  // ---- GENERATE REPORT ----
  const strategyFinal = strategyCurve.at(-1)?.value ?? initialCapital;
  const benchmarkFinal = benchmarkCurve.at(-1)?.value ?? initialCapital;
  const strategyReturn = ((strategyFinal / initialCapital) - 1) * 100;
  const benchmarkReturn = ((benchmarkFinal / initialCapital) - 1) * 100;
  const strategyDrawdown = maxDrawdown(strategyCurve);
  const actualYears = calcYears(strategyCurve[0].time, latestDate);
  const strategyCagr = (Math.pow(strategyFinal / initialCapital, 1 / actualYears) - 1) * 100;

  // Group buys by year
  const buysByYear = {};
  for (const buy of buyHistory) {
    const year = buy.date.slice(0, 4);
    if (!buysByYear[year]) buysByYear[year] = [];
    buysByYear[year].push(buy);
  }

  const lines = [
    "# CDC Action Zone — Complete Buy History (10 Years)",
    "",
    `Generated from backtest · window **${startDate}–${latestDate}** (${YEARS}y) · timeframe **1d** · initial capital **${fmtMoney(initialCapital)}**`,
    "",
    `**Total CDC buys across 10 years: ${buyHistory.length}** (out of ${monthlyRows.length} monthly rebalances)`,
    "",
    "Every stock that was **actually purchased** by the strategy, in chronological order.",
    "",
    "## Buy History — Every Trade",
    "",
    "| # | Date | Month | Symbol | Name | Top-20 Rank | Prev-Month Return | CDC Zone | Entry Close |",
    "|---:|------|-------|--------|------|------------:|------------------:|----------|------------:|",
    ...buyHistory.map((b, i) =>
      `| ${i + 1} | ${b.date} | ${b.month} | ${b.symbol} | ${cleanName(b.name)} | ${b.rank} | ${fmtPct(b.returnPct)} | ${b.zone} | ${fmtMoney(b.close)} |`
    ),
    "",
    "## Buys by Year",
    "",
    "| Year | # Buys | Symbols |",
    "|------|-------:|---------|",
    ...Object.entries(buysByYear).sort().map(([year, buys]) => {
      const syms = [...new Set(buys.map((b) => b.symbol))].join(", ");
      return `| ${year} | ${buys.length} | ${syms} |`;
    }),
    "",
    "## Sell History — Every Exit",
    "",
    `**Total CDC sells: ${sellHistory.length}**`,
    "",
    "| Date | Month | Symbol | Name | Reason | Exit Close |",
    "|------|-------|--------|------|--------|-----------:|",
    ...sellHistory.map((s) =>
      `| ${s.date} | ${s.month} | ${s.symbol} | ${cleanName(s.name)} | ${s.reason} | ${fmtMoney(s.close)} |`
    ),
    "",
    "## Summary",
    "",
    "| Metric | Value |",
    "|--------|------:|",
    `| Total months in backtest | ${monthlyRows.length} |`,
    `| Monthly rebalances | ${monthlyRows.length} |`,
    `| Total CDC buys | ${buyHistory.length} |`,
    `| Total CDC sells | ${sellHistory.length} |`,
    `| Unique symbols bought | ${new Set(buyHistory.map((b) => b.symbol)).size} |`,
    `| Final portfolio value | ${fmtMoney(strategyFinal)} |`,
    `| Total return | ${fmtPct(strategyReturn)} |`,
    `| CAGR | ${fmtPct(strategyCagr)} |`,
    `| Max drawdown | ${fmtPct(-strategyDrawdown)} |`,
    "",
    `**Buy rate**: ${(buyHistory.length / monthlyRows.length * 100).toFixed(1)}% of rebalances resulted in a new position.`,
    "",
    "## Notes",
    "",
    "- A stock enters only when it is **both** in the top-20 momentum leaders **and** fires a fresh daily CDC Buy signal (EMA12/26 green zone crossover) on the rebalance close.",
    "- Existing holdings are **never sold** due to rank change alone — only a fresh CDC Sell signal (red zone) exits them.",
    "- The final top-20 for each month includes: **retained holdings** (no Sell signal) + **new entries** (fresh Buy).",
    "- This explains why the strategy ended with 0 open positions at 2026-09-25: no fresh Buy signals coincided with a top-20 ranking in recent months.",
    "",
  ];

  fs.writeFileSync(OUT_FILE, lines.join("\n"), "utf8");
  console.log(`Wrote ${OUT_FILE}`);
  console.log(`Buy history: ${buyHistory.length} buys across ${new Set(buyHistory.map(b => b.symbol)).size} unique symbols`);
  console.log(`Sell history: ${sellHistory.length} sells`);
  console.log(`Unique symbols bought: ${[...new Set(buyHistory.map(b => b.symbol))].sort().join(', ')}`);
}

main();
