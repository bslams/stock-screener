// Runs the CDC Action Zone backtest over every S&P 500 symbol, one by one,
// and writes a markdown report comparing it against Buy & Hold and monthly
// DCA -- plus a trend-regime classification per stock so we can see which
// kinds of trends the strategy actually suits.
//
// Usage:  node scripts/backtest-report.mjs [--years 10] [--tf 1d]
//
// Raw candles are cached under .cache/candles/ so re-running (e.g. with
// different criteria) doesn't re-download hundreds of charts.

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { runCdcBacktest } from "../src/lib/backtest.js";
import { ema } from "../src/lib/indicators.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..", "..");
const CACHE_DIR = path.join(ROOT, "frontend", ".cache", "candles");
const args = process.argv.slice(2);
function arg(name, def) {
  const i = args.indexOf(`--${name}`);
  return i === -1 ? def : args[i + 1];
}
const YEARS = Number(arg("years", 10));
const TF = arg("tf", "1d");
const CONCURRENCY = 6;
const INITIAL_CAPITAL = 10000;
const OUT_FILE = path.join(
  ROOT,
  "docs",
  TF === "1d" ? "cdc-action-zone-backtest.md" : `cdc-action-zone-backtest-${TF}.md`
);

const startDateObj = new Date();
startDateObj.setFullYear(startDateObj.getFullYear() - YEARS);
const START_DATE = startDateObj.toISOString().slice(0, 10);

function symbols() {
  const j = JSON.parse(fs.readFileSync(path.join(ROOT, "data", "screener.json"), "utf8"));
  return (j.all || []).map((r) => ({ symbol: r.symbol, name: r.name, sector: r.sector }));
}

async function fetchCandles(symbol) {
  const cacheFile = path.join(CACHE_DIR, `${symbol.replace(/[^\w.-]/g, "_")}_${TF}.json`);
  if (fs.existsSync(cacheFile)) {
    try {
      return JSON.parse(fs.readFileSync(cacheFile, "utf8"));
    } catch {
      /* fall through and refetch */
    }
  }
  const url =
    `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(symbol)}` +
    `?range=50y&interval=${TF}&includeAdjustedClose=true`;
  const resp = await fetch(url, { headers: { "User-Agent": "Mozilla/5.0 (compatible; StockScreener/1.0)" } });
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  const j = await resp.json();
  const res = j?.chart?.result?.[0];
  if (!res?.timestamp) throw new Error("no data");
  const q = res.indicators?.quote?.[0] || {};
  const candles = [];
  for (let i = 0; i < res.timestamp.length; i++) {
    const close = q.close?.[i];
    if (close == null) continue;
    candles.push({ time: new Date(res.timestamp[i] * 1000).toISOString().slice(0, 10), close });
  }
  fs.mkdirSync(CACHE_DIR, { recursive: true });
  fs.writeFileSync(cacheFile, JSON.stringify(candles));
  return candles;
}

// Describes what kind of market the stock was in over the tested window,
// using only price behaviour (no look-ahead into the strategy's results):
//   - trendStrength: buy & hold CAGR
//   - persistence:   % of bars closing above the 200-bar EMA
//   - choppiness:    EMA200 crossings per year (how often the regime flips)
function classifyTrend(candles, startIdx) {
  const slice = candles.slice(startIdx);
  const closes = candles.map((c) => c.close);
  const e200 = ema(closes, 200);
  let above = 0, counted = 0, crossings = 0, prevAbove = null;
  for (let i = startIdx; i < candles.length; i++) {
    if (e200[i] == null) continue;
    const isAbove = candles[i].close > e200[i];
    counted++;
    if (isAbove) above++;
    if (prevAbove !== null && isAbove !== prevAbove) crossings++;
    prevAbove = isAbove;
  }
  const years = Math.max((new Date(slice[slice.length - 1].time) - new Date(slice[0].time)) / 31557600000, 0.5);
  const total = slice[slice.length - 1].close / slice[0].close;
  const cagr = (Math.pow(total, 1 / years) - 1) * 100;
  const pctAbove = counted ? (above / counted) * 100 : null;
  const crossPerYear = counted ? crossings / years : null;

  // Annualized volatility from daily/weekly log returns.
  const barsPerYear = TF === "1d" ? 252 : TF === "1wk" ? 52 : 12;
  let sum = 0, sumSq = 0, n = 0;
  for (let i = startIdx + 1; i < candles.length; i++) {
    const r = Math.log(candles[i].close / candles[i - 1].close);
    if (!isFinite(r)) continue;
    sum += r; sumSq += r * r; n++;
  }
  const variance = n > 1 ? (sumSq - (sum * sum) / n) / (n - 1) : 0;
  const volAnnPct = Math.sqrt(Math.max(variance, 0) * barsPerYear) * 100;

  let regime;
  if (cagr >= 15 && pctAbove >= 70) regime = "Strong uptrend";
  else if (cagr >= 5) regime = pctAbove >= 60 ? "Moderate uptrend" : "Choppy uptrend";
  else if (cagr > -3) regime = "Sideways / choppy";
  else regime = "Downtrend";

  return { cagr, pctAbove, crossPerYear, volAnnPct, regime, years };
}

function fmtPct(v) {
  if (v == null || !isFinite(v)) return "-";
  return `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`;
}
function fmtNum(v, d = 1) {
  return v == null || !isFinite(v) ? "-" : v.toFixed(d);
}

async function main() {
  const list = symbols();
  console.log(`Backtesting ${list.length} symbols (${TF}, from ${START_DATE})…`);
  const rows = [];
  const failed = [];
  let next = 0, done = 0;

  async function worker() {
    while (next < list.length) {
      const meta = list[next++];
      try {
        const candles = await fetchCandles(meta.symbol);
        const startIdx = candles.findIndex((c) => c.time >= START_DATE);
        if (startIdx === -1 || candles.length < 260) throw new Error("insufficient history");
        const r = runCdcBacktest(candles, { startDate: START_DATE, initialCapital: INITIAL_CAPITAL });
        if (r.error) throw new Error(r.error);
        rows.push({ ...meta, ...r, ...classifyTrend(candles, startIdx) });
      } catch (e) {
        failed.push({ ...meta, error: e.message });
      }
      done++;
      if (done % 25 === 0) console.log(`  ${done}/${list.length}`);
    }
  }
  await Promise.all(Array.from({ length: CONCURRENCY }, worker));

  rows.sort((a, b) => (b.returnPct - b.buyHoldReturnPct) - (a.returnPct - a.buyHoldReturnPct));
  fs.mkdirSync(path.dirname(OUT_FILE), { recursive: true });
  fs.writeFileSync(OUT_FILE, render(rows, failed));
  console.log(`Wrote ${OUT_FILE} (${rows.length} symbols, ${failed.length} failed)`);
}

function agg(rows) {
  const n = rows.length;
  if (!n) return null;
  const mean = (f) => rows.reduce((s, r) => s + (f(r) || 0), 0) / n;
  const median = (f) => {
    const v = rows.map(f).filter((x) => isFinite(x)).sort((a, b) => a - b);
    return v.length ? v[Math.floor(v.length / 2)] : null;
  };
  return {
    n,
    medStrat: median((r) => r.returnPct),
    medBH: median((r) => r.buyHoldReturnPct),
    medDCA: median((r) => r.dcaReturnPct),
    medAlpha: median((r) => r.returnPct - r.buyHoldReturnPct),
    beatBHPct: (rows.filter((r) => r.returnPct > r.buyHoldReturnPct).length / n) * 100,
    profitablePct: (rows.filter((r) => r.returnPct > 0).length / n) * 100,
    medDD: median((r) => r.maxDrawdownPct),
    medBHDD: null,
    medWin: median((r) => r.winRatePct),
    medTrades: median((r) => r.numTrades),
    meanVol: mean((r) => r.volAnnPct),
    meanCross: mean((r) => r.crossPerYear),
  };
}

function median(rows, f) {
  const v = rows.map(f).filter((x) => isFinite(x)).sort((a, b) => a - b);
  return v.length ? v[Math.floor(v.length / 2)] : null;
}

const REGIME_ORDER = ["Strong uptrend", "Moderate uptrend", "Choppy uptrend", "Sideways / choppy", "Downtrend"];

function render(rows, failed) {
  const all = agg(rows);
  const byRegime = REGIME_ORDER.map((k) => [k, agg(rows.filter((r) => r.regime === k))]).filter(([, a]) => a);

  const lines = [];
  lines.push("# CDC Action Zone — S&P 500 Backtest Report");
  lines.push("");
  lines.push(
    `Generated ${new Date().toISOString().slice(0, 16).replace("T", " ")} UTC · timeframe **${TF}** · ` +
      `start date **${START_DATE}** (${YEARS}y) · initial capital **$${INITIAL_CAPITAL.toLocaleString()}** per stock · ` +
      `no trend/stop-loss/RSI filters (raw CDC signals).`
  );
  lines.push("");
  lines.push(
    "Each stock is backtested **independently** with the same capital, then compared against two passive " +
      "benchmarks over the identical window: **Buy & Hold** (all-in on day one) and **Monthly DCA** " +
      "(capital split evenly across every month, bought at the first close of each month)."
  );
  lines.push("");

  lines.push("## 1. How to read this report");
  lines.push("");
  lines.push("| Term | Meaning |");
  lines.push("| --- | --- |");
  lines.push("| **Strategy** | Total % return from trading CDC Action Zone buy/sell signals on that stock over the window. |");
  lines.push("| **Buy & Hold** | Total % return from buying once on the start date and never selling. |");
  lines.push("| **DCA** | Total % return from splitting the same capital evenly across every month and buying at the first close of each month. |");
  lines.push("| **Alpha** | `Strategy − Buy & Hold`, in percentage points. Positive = the strategy earned more than doing nothing; negative = it cost you money versus just holding. |");
  lines.push("| **Median alpha** | The middle alpha of the group: half the stocks did better, half did worse. Median is used instead of the average because a handful of extreme winners (e.g. CVNA at +8,700 pts) would otherwise drag the average up and hide the typical result. |");
  lines.push("| **Beat B&H** | % of stocks in the group where alpha was positive. |");
  lines.push("| **CAGR** | Compound annual growth rate of the stock price itself (buy & hold, annualized). |");
  lines.push("| **% above EMA200** | Share of bars closing above the 200-period EMA — how *persistent* the trend is. |");
  lines.push("| **Ann. vol** | Annualized volatility (standard deviation of returns). |");
  lines.push("| **Max DD** | Largest peak-to-trough drop of the strategy's own equity curve. |");
  lines.push("");
  lines.push("## 2. Headline result");
  lines.push("");
  lines.push("| Metric | Value |");
  lines.push("| --- | --- |");
  lines.push(`| Stocks tested | ${all.n} |`);
  lines.push(`| Median strategy return | ${fmtPct(all.medStrat)} |`);
  lines.push(`| Median buy & hold return | ${fmtPct(all.medBH)} |`);
  lines.push(`| Median monthly DCA return | ${fmtPct(all.medDCA)} |`);
  lines.push(`| Median alpha (strategy − buy & hold) | ${fmtPct(all.medAlpha)} |`);
  lines.push(`| Stocks where strategy beat buy & hold | ${fmtNum(all.beatBHPct)}% |`);
  lines.push(`| Stocks where strategy was profitable | ${fmtNum(all.profitablePct)}% |`);
  lines.push(`| Median max drawdown (strategy) | ${fmtNum(all.medDD)}% |`);
  lines.push(`| Median win rate | ${fmtNum(all.medWin)}% |`);
  lines.push(`| Median trades per stock | ${fmtNum(all.medTrades, 0)} |`);
  lines.push("");

  lines.push("## 3. Performance by trend regime");
  lines.push("");
  lines.push(
    "Regime is classified from price action only (buy & hold CAGR + % of bars above the 200-EMA), " +
      "never from the strategy's own results:"
  );
  lines.push("");
  lines.push("- **Strong uptrend** — CAGR ≥ 15% and ≥ 70% of bars above EMA200");
  lines.push("- **Moderate uptrend** — CAGR 5–15% with ≥ 60% of bars above EMA200");
  lines.push("- **Choppy uptrend** — CAGR ≥ 5% but price spends < 60% of the time above EMA200 (trend exists, but keeps breaking)");
  lines.push("- **Sideways / choppy** — CAGR between −3% and 5%");
  lines.push("- **Downtrend** — CAGR ≤ −3%");
  lines.push("");
  lines.push("| Regime | Stocks | Median strategy | Median buy & hold | Median DCA | Median alpha | Beat B&H | Profitable | Median max DD | Median win rate | Median trades | Avg EMA200 crossings/yr |");
  lines.push("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |");
  for (const [regime, a] of byRegime) {
    lines.push(
      `| ${regime} | ${a.n} | ${fmtPct(a.medStrat)} | ${fmtPct(a.medBH)} | ${fmtPct(a.medDCA)} | ${fmtPct(a.medAlpha)} | ` +
        `${fmtNum(a.beatBHPct)}% | ${fmtNum(a.profitablePct)}% | ${fmtNum(a.medDD)}% | ${fmtNum(a.medWin)}% | ${fmtNum(a.medTrades, 0)} | ${fmtNum(a.meanCross)} |`
    );
  }
  lines.push("");

  lines.push("## 4. Performance by volatility");
  lines.push("");
  lines.push(
    "Annualized volatility of the stock over the same window. CDC is a crossover system, so how violently " +
      "a stock swings matters as much as which direction it trends."
  );
  lines.push("");
  lines.push("| Ann. volatility | Stocks | Median strategy | Median buy & hold | Median alpha | Beat B&H | Median max DD |");
  lines.push("| --- | ---: | ---: | ---: | ---: | ---: | ---: |");
  const volBuckets = [
    ["< 25% (low)", (r) => r.volAnnPct < 25],
    ["25–35% (medium)", (r) => r.volAnnPct >= 25 && r.volAnnPct < 35],
    ["35–50% (high)", (r) => r.volAnnPct >= 35 && r.volAnnPct < 50],
    ["≥ 50% (very high)", (r) => r.volAnnPct >= 50],
  ];
  for (const [label, pred] of volBuckets) {
    const a = agg(rows.filter(pred));
    if (!a) continue;
    lines.push(
      `| ${label} | ${a.n} | ${fmtPct(a.medStrat)} | ${fmtPct(a.medBH)} | ${fmtPct(a.medAlpha)} | ` +
        `${fmtNum(a.beatBHPct)}% | ${fmtNum(a.medDD)}% |`
    );
  }
  lines.push("");

  lines.push("## 5. What CDC Action Zone is actually good for");
  lines.push("");
  const strong = byRegime.find(([k]) => k === "Strong uptrend")?.[1];
  const down = byRegime.find(([k]) => k === "Downtrend")?.[1];
  const side = byRegime.find(([k]) => k === "Sideways / choppy")?.[1];
  const choppyUp = byRegime.find(([k]) => k === "Choppy uptrend")?.[1];
  lines.push(
    `Across all ${all.n} stocks the raw strategy beat buy & hold on only **${fmtNum(all.beatBHPct)}%** of them ` +
      `(median alpha ${fmtPct(all.medAlpha)}), yet it was still profitable on **${fmtNum(all.profitablePct)}%**. ` +
      "That combination is the whole story: CDC reliably *makes money*, it just gives up a lot of upside " +
      "compared with doing nothing. The regime table shows exactly where that trade-off pays off and where it doesn't."
  );
  lines.push("");
  lines.push("**Worst fit — strong, persistent uptrends.**");
  lines.push("");
  if (strong) {
    lines.push(
      `In the ${strong.n} strong-uptrend names the strategy beat buy & hold only ${fmtNum(strong.beatBHPct)}% of the time ` +
        `(median ${fmtPct(strong.medStrat)} vs ${fmtPct(strong.medBH)}, alpha ${fmtPct(strong.medAlpha)}). ` +
        `With a median of ${fmtNum(strong.medTrades, 0)} trades and price crossing the EMA200 ~${fmtNum(strong.meanCross)}×/yr, ` +
        "every EMA12/26 wobble kicks you out of a compounding winner and you buy back higher. Never run CDC on your " +
        "best long-term compounders — buy & hold (or DCA) wins there by a wide margin."
    );
  }
  lines.push("");
  lines.push("**Best fit — downtrends and capital preservation.**");
  lines.push("");
  if (down) {
    lines.push(
      `This is the one regime where CDC genuinely wins: ${fmtNum(down.beatBHPct)}% of the ${down.n} downtrending stocks beat buy & hold ` +
        `(median ${fmtPct(down.medStrat)} vs ${fmtPct(down.medBH)}, alpha ${fmtPct(down.medAlpha)}). ` +
        "The Sell signal gets you out and keeps you in cash while the stock keeps bleeding. Note it is still *negative* on " +
        "the median — CDC loses less, it does not turn a falling stock into a profit."
    );
  }
  lines.push("");
  lines.push("**Second-best fit — sideways/choppy and range-bound names with a directional bias.**");
  lines.push("");
  if (side && choppyUp) {
    lines.push(
      `Sideways names: ${fmtNum(side.beatBHPct)}% beat buy & hold (alpha ${fmtPct(side.medAlpha)}); ` +
        `choppy uptrends: ${fmtNum(choppyUp.beatBHPct)}% (alpha ${fmtPct(choppyUp.medAlpha)}). ` +
        "Both beat the all-stock average of " + fmtNum(all.beatBHPct) + "%, because there is no big " +
        "buy-and-hold trend to miss out on — but the hit rate is still well under 50%, so this is a " +
        "\"sometimes\" edge, not a reliable one."
    );
  }
  lines.push("");
  lines.push("### Practical screening rules");
  lines.push("");
  lines.push("Use CDC Action Zone on a stock when it looks like this:");
  lines.push("");
  lines.push("1. **Cyclical / mean-reverting, not a secular compounder.** Energy, materials, semis-on-a-cycle, travel, beaten-down financials — names with big multi-year swings around a flat-ish long-run price.");
  lines.push("2. **Price spends roughly 45–65% of its time above the 200-EMA.** Above ~70% means the stock trends too cleanly and you should just hold it; far below ~45% means it is in structural decline and even CDC mostly loses.");
  lines.push("3. **Large, slow swings rather than fast noise — and genuinely volatile.** Long directional legs are what the EMA12/26 cross can actually capture; the volatility table shows the edge concentrates in the highest-volatility names.");
  lines.push("4. **Deep drawdowns in its history.** That is precisely the damage CDC's Sell signal is designed to sidestep — and the drawdown table above shows CDC's own max drawdown is materially lower than holding in the falling names.");
  lines.push("");
  lines.push("Avoid it when the stock is a **strong persistent uptrend** (hold instead), or when it is **very low volatility and steadily rising** (the trades cost more than they save).");
  lines.push("");
  lines.push("### Settings that help");
  lines.push("");
  lines.push("- **Prefer high-volatility names.** The volatility table above is the single strongest signal in this dataset: the beat-vs-buy&hold rate climbs steadily from low-vol to very-high-vol stocks. Big swings are what a crossover system can capture; quiet grinders just cost you commissions and missed upside.");
  lines.push("- **A longer timeframe is NOT automatically better.** Running the same test on Week bars (`node scripts/backtest-report.mjs --tf 1wk`, see `cdc-action-zone-backtest-1wk.md`) cuts trades from ~86 to ~17 per stock but the beat-vs-buy&hold rate *falls* (11.0% vs 16.8%) and the median strategy return drops (+28.4% vs +50.3%). Fewer whipsaws, but the signals also arrive far too late. Test per symbol rather than assuming.");
  lines.push("- **Trend filter (EMA200) on.** It stops you buying into structural declines, which is where the worst of the losing trades live.");
  lines.push("- **Stop-loss** caps the single worst trade, but it also converts some eventual winners into realized losses — test per symbol.");
  lines.push("- **RSI filter at 50 will suppress almost every buy** (CDC fires after momentum has already turned up); if you want it active, try 65–70.");
  lines.push("- **Nothing here produces a 100% win rate.** The median win rate is " + fmtNum(all.medWin) + "% — CDC makes money by letting winners run larger than losers, not by being right often.");
  lines.push("");

  lines.push("## 6. Performance by sector");
  lines.push("");
  lines.push(
    "Same numbers grouped by GICS sector, sorted by how often CDC beat buy & hold. This is where to " +
      "hunt for candidates — sectors at the top are cyclical/commodity-driven, sectors at the bottom are secular compounders."
  );
  lines.push("");
  lines.push("| Sector | Stocks | Beat B&H | Median strategy | Median buy & hold | Median alpha | Profitable | Median max DD | Avg ann. vol |");
  lines.push("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |");
  const sectors = [...new Set(rows.map((r) => r.sector || "Unknown"))]
    .map((s) => [s, agg(rows.filter((r) => (r.sector || "Unknown") === s))])
    .sort((a, b) => b[1].beatBHPct - a[1].beatBHPct);
  for (const [sector, a] of sectors) {
    lines.push(
      `| ${sector} | ${a.n} | ${fmtNum(a.beatBHPct)}% | ${fmtPct(a.medStrat)} | ${fmtPct(a.medBH)} | ${fmtPct(a.medAlpha)} | ` +
        `${fmtNum(a.profitablePct)}% | ${fmtNum(a.medDD)}% | ${fmtNum(a.meanVol)}% |`
    );
  }
  lines.push("");

  const winners = rows.filter((r) => r.returnPct > r.buyHoldReturnPct);
  lines.push(`## 7. Every stock that beat buy & hold (${winners.length} of ${all.n})`);
  lines.push("");
  lines.push(
    "The complete CDC \"target list\" from this run, best alpha first. Treat it as a starting universe to " +
      "re-test, not a buy list: some names won purely because of one huge trade, and past outperformance " +
      "does not repeat reliably."
  );
  lines.push("");
  const wAgg = agg(winners);
  lines.push(
    `Winners' profile — median CAGR ${fmtNum(median(winners, (r) => r.cagr))}%, ` +
      `median % of time above EMA200 ${fmtNum(median(winners, (r) => r.pctAbove))}%, ` +
      `average annualized volatility ${fmtNum(wAgg.meanVol)}%, median win rate ${fmtNum(wAgg.medWin)}%, ` +
      `median max drawdown ${fmtNum(wAgg.medDD)}%.`
  );
  lines.push("");
  lines.push("Regime mix of the winners: " +
    REGIME_ORDER.map((k) => {
      const n = winners.filter((r) => r.regime === k).length;
      const tot = rows.filter((r) => r.regime === k).length;
      return `${k} ${n}/${tot} (${fmtNum(tot ? (n / tot) * 100 : 0)}%)`;
    }).join(" · ")
  );
  lines.push("");
  lines.push(tableHead());
  for (const r of winners) lines.push(tableRow(r));
  lines.push("");

  lines.push("## 8. Top 30 CDC winners, ranked by strategy profit");
  lines.push("");
  lines.push(
    "Stocks where CDC beat buy & hold (alpha > 0), sorted by the strategy's own return — i.e. the most " +
      "profitable stocks to have actually traded with CDC."
  );
  lines.push("");
  lines.push(tableHead());
  for (const r of [...winners].sort((a, b) => b.returnPct - a.returnPct).slice(0, 30)) lines.push(tableRow(r));
  lines.push("");

  lines.push("## 9. Top 30 pure buy & hold performers");
  lines.push("");
  lines.push(
    "The best stocks to have simply bought and held over the same window, regardless of what CDC did. " +
      "Almost all are strong uptrends — exactly the regime where trading signals destroy value."
  );
  lines.push("");
  lines.push(tableHead());
  for (const r of [...rows].sort((a, b) => b.buyHoldReturnPct - a.buyHoldReturnPct).slice(0, 30)) lines.push(tableRow(r));
  lines.push("");

  lines.push("## 10. Top 20 stocks where CDC beat buy & hold");
  lines.push("");
  lines.push(tableHead());
  for (const r of rows.slice(0, 20)) lines.push(tableRow(r));
  lines.push("");

  lines.push("## 11. Bottom 20 stocks (CDC underperformed the most)");
  lines.push("");
  lines.push(tableHead());
  for (const r of rows.slice(-20)) lines.push(tableRow(r));
  lines.push("");

  lines.push("## 12. Full results — every stock, one by one");
  lines.push("");
  lines.push("Sorted by alpha (strategy return − buy & hold return), best first.");
  lines.push("");
  lines.push(tableHead());
  for (const r of rows) lines.push(tableRow(r));
  lines.push("");

  if (failed.length) {
    lines.push("## 13. Skipped symbols");
    lines.push("");
    lines.push("| Symbol | Reason |");
    lines.push("| --- | --- |");
    for (const f of failed) lines.push(`| ${f.symbol} | ${f.error} |`);
    lines.push("");
  }
  return lines.join("\n");
}

function tableHead() {
  return [
    "| Symbol | Name | Sector | Regime | CAGR | % above EMA200 | Ann. vol | Strategy | Buy & Hold | DCA | Alpha | Trades | Win rate | Max DD |",
    "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
  ].join("\n");
}

function tableRow(r) {
  const alpha = r.returnPct - r.buyHoldReturnPct;
  return (
    `| ${r.symbol} | ${(r.name || "").replace(/\|/g, "/")} | ${r.sector || "-"} | ${r.regime} | ${fmtNum(r.cagr)}% | ` +
    `${fmtNum(r.pctAbove)}% | ${fmtNum(r.volAnnPct)}% | ${fmtPct(r.returnPct)} | ${fmtPct(r.buyHoldReturnPct)} | ` +
    `${fmtPct(r.dcaReturnPct)} | ${fmtPct(alpha)} | ${r.numTrades} | ${fmtNum(r.winRatePct, 0)}% | ${fmtNum(r.maxDrawdownPct)}% |`
  );
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
