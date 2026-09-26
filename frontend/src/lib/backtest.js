import { cdcActionZone, ema, rsi } from "./indicators.js";

// Simulates buying/selling a single symbol using CDC Action Zone (EMA12/26)
// buy/sell signals: a "buy" signal goes all-in with 100% of available cash
// at that bar's close; a "sell" signal liquidates 100% of the position at
// that bar's close. The *entire* supplied candle history is used to warm up
// the EMAs (so signals right after `startDate` are as accurate as
// TradingView's), but trades are only simulated on candles at/after
// `startDate`.
//
// Optional risk-management add-ons (both off by default so existing
// behavior/results are unchanged unless explicitly enabled):
//   - useTrendFilter: only take a Buy signal when price is above a
//     long-term EMA (default length 200). This is a simple regime filter --
//     it skips buying into established downtrends, which is where
//     crossover systems like CDC tend to whipsaw the most. It does NOT
//     guarantee profits; it just avoids one common category of loss.
//   - useStopLoss: force-exit a position if price closes at/below
//     `stopLossPct`% under the entry price, capping the loss on any single
//     trade instead of waiting for the (lagging) CDC Sell signal.
//   - useRsiFilter: only take a Buy signal when RSI(rsiPeriod) is below
//     `rsiMaxBuy` (default 50). Skips buying into already-overbought
//     conditions; does NOT affect Sell logic.
//
// No combination of these settings can guarantee a 100% win rate -- that
// isn't possible for any real trading strategy. They only change the
// risk/return shape of the results (see winRatePct/avgWinPct/avgLossPct/
// maxDrawdownPct in the returned object).
export function runCdcBacktest(
  candles,
  {
    startDate,
    initialCapital,
    fastLen = 12,
    slowLen = 26,
    useTrendFilter = false,
    trendFilterLen = 200,
    useStopLoss = false,
    stopLossPct = 10,
    useRsiFilter = false,
    rsiPeriod = 14,
    rsiMaxBuy = 50,
  } = {}
) {
  if (!candles || candles.length < slowLen + 2) {
    return { error: "Not enough price history to backtest." };
  }
  if (!(initialCapital > 0)) {
    return { error: "Initial capital must be a positive number." };
  }
  if (useStopLoss && !(stopLossPct > 0 && stopLossPct < 100)) {
    return { error: "Stop-loss % must be between 0 and 100." };
  }
  if (useRsiFilter && !(rsiMaxBuy > 0 && rsiMaxBuy < 100)) {
    return { error: "RSI max-buy threshold must be between 0 and 100." };
  }

  const closes = candles.map((c) => c.close);
  const { buy, sell } = cdcActionZone(closes, fastLen, slowLen);
  const trendEma = useTrendFilter ? ema(closes, trendFilterLen) : null;
  const rsiVals = useRsiFilter ? rsi(closes, rsiPeriod) : null;

  const startIdx = candles.findIndex((c) => c.time >= startDate);
  if (startIdx === -1) {
    return { error: "Start date is after the last available candle." };
  }

  let cash = initialCapital;
  let shares = 0;
  let holding = false;
  const equityDates = [];
  let entryPrice = null;
  let stopPrice = null;
  const trades = [];
  const equityCurve = [];

  for (let i = startIdx; i < candles.length; i++) {
    const c = candles[i];

    if (holding && useStopLoss && c.close <= stopPrice) {
      cash = shares * c.close;
      trades.push({ date: c.time, type: "SELL", reason: "stop-loss", price: c.close, shares, value: cash });
      shares = 0;
      holding = false;
      entryPrice = null;
      stopPrice = null;
    } else if (
      !holding &&
      buy[i] &&
      (!useTrendFilter || trendEma[i] == null || c.close > trendEma[i]) &&
      (!useRsiFilter || rsiVals[i] == null || rsiVals[i] < rsiMaxBuy)
    ) {
      shares = cash / c.close;
      cash = 0;
      holding = true;
      entryPrice = c.close;
      stopPrice = useStopLoss ? entryPrice * (1 - stopLossPct / 100) : null;
      trades.push({ date: c.time, type: "BUY", price: c.close, shares, value: shares * c.close });
    } else if (holding && sell[i]) {
      cash = shares * c.close;
      trades.push({ date: c.time, type: "SELL", reason: "signal", price: c.close, shares, value: cash });
      shares = 0;
      holding = false;
      entryPrice = null;
      stopPrice = null;
    }

    equityCurve.push(holding ? shares * c.close : cash);
    equityDates.push(c.time);
  }

  const lastCandle = candles[candles.length - 1];
  const lastClose = lastCandle.close;
  const finalValue = holding ? shares * lastClose : cash;

  // Buy & hold benchmark: buy at the first bar >= startDate, hold to the end.
  const startClose = candles[startIdx].close;
  const buyHoldShares = initialCapital / startClose;
  const buyHoldFinalValue = buyHoldShares * lastClose;

  // Monthly DCA benchmark: instead of deploying everything on day one,
  // split the same capital evenly across every calendar month between the
  // start date and the last candle, and buy that slice at the first
  // available close of each month. Total invested equals `initialCapital`,
  // so the return % is directly comparable to the other two benchmarks --
  // but note DCA's money is only fully deployed at the very end, which is
  // why it usually trails buy & hold in a rising market while suffering a
  // much smaller drawdown.
  const monthKeys = [];
  const seenMonths = new Set();
  for (let i = startIdx; i < candles.length; i++) {
    const mk = candles[i].time.slice(0, 7);
    if (!seenMonths.has(mk)) {
      seenMonths.add(mk);
      monthKeys.push({ month: mk, close: candles[i].close });
    }
  }
  const dcaMonths = monthKeys.length;
  const dcaPerMonth = dcaMonths ? initialCapital / dcaMonths : 0;
  let dcaShares = 0;
  for (const m of monthKeys) {
    if (m.close > 0) dcaShares += dcaPerMonth / m.close;
  }
  const dcaFinalValue = dcaShares * lastClose;

  // Per-trade win/loss stats: pair each BUY with the SELL that closed it.
  // If still holding at the end, count the open position mark-to-market as
  // one more (unrealized) "trade" so the stats reflect current exposure.
  let wins = 0, losses = 0, winSum = 0, lossSum = 0;
  for (let i = 0; i < trades.length - 1; i++) {
    if (trades[i].type === "BUY" && trades[i + 1].type === "SELL") {
      const pnlPct = ((trades[i + 1].price - trades[i].price) / trades[i].price) * 100;
      if (pnlPct >= 0) { wins++; winSum += pnlPct; } else { losses++; lossSum += pnlPct; }
    }
  }
  if (holding && entryPrice != null) {
    const pnlPct = ((lastClose - entryPrice) / entryPrice) * 100;
    if (pnlPct >= 0) { wins++; winSum += pnlPct; } else { losses++; lossSum += pnlPct; }
  }
  const roundTrips = wins + losses;

  // Max drawdown of the strategy's own equity curve (peak-to-trough %).
  let peak = -Infinity, maxDrawdownPct = 0;
  for (const v of equityCurve) {
    if (v > peak) peak = v;
    if (peak > 0) {
      const dd = ((peak - v) / peak) * 100;
      if (dd > maxDrawdownPct) maxDrawdownPct = dd;
    }
  }

  return {
    startDate: candles[startIdx].time,
    endDate: lastCandle.time,
    initialCapital,
    finalValue,
    returnPct: ((finalValue - initialCapital) / initialCapital) * 100,
    stillHolding: holding,
    heldShares: holding ? shares : 0,
    trades,
    numTrades: trades.length,
    buyHoldFinalValue,
    buyHoldReturnPct: ((buyHoldFinalValue - initialCapital) / initialCapital) * 100,
    dcaMonths,
    dcaPerMonth,
    dcaFinalValue,
    dcaReturnPct: ((dcaFinalValue - initialCapital) / initialCapital) * 100,
    roundTrips,
    winRatePct: roundTrips ? (wins / roundTrips) * 100 : null,
    avgWinPct: wins ? winSum / wins : null,
    avgLossPct: losses ? lossSum / losses : null,
    maxDrawdownPct,
    equityCurve: equityDates.map((time, i) => ({ time, value: equityCurve[i] })),
    buyHoldCurve: equityDates.map((time, i) => ({
      time,
      value: buyHoldShares * candles[startIdx + i].close,
    })),
  };
}

// Runs `runCdcBacktest` over a *basket* of symbols with the capital split
// equally between them (each symbol gets `initialCapital / N` and is traded
// independently), then aggregates the results so the strategy's total
// profit can be compared against simply buying every symbol once on the
// start date and holding to the end.
//
// `entries` is [{ symbol, candles }]. Symbols whose data is unusable (too
// short, start date out of range, ...) are reported in `failed` and their
// allocation is excluded from the totals so the comparison stays apples to
// apples (both strategy and buy & hold use the same funded symbols).
export function runPortfolioBacktest(entries, options = {}) {
  const list = (entries || []).filter((e) => e && e.symbol && e.candles?.length);
  if (!list.length) {
    return { error: "No symbols with price history to backtest." };
  }
  const initialCapital = Number(options.initialCapital);
  if (!(initialCapital > 0)) {
    return { error: "Initial capital must be a positive number." };
  }

  const perSymbolCapital = initialCapital / list.length;
  const perSymbol = [];
  const failed = [];
  for (const { symbol, candles } of list) {
    const res = runCdcBacktest(candles, { ...options, initialCapital: perSymbolCapital });
    if (res.error) failed.push({ symbol, error: res.error });
    else perSymbol.push({ symbol, ...res });
  }
  if (!perSymbol.length) {
    return { error: `No symbol could be backtested. First issue: ${failed[0]?.error}`, failed };
  }

  const fundedCapital = perSymbolCapital * perSymbol.length;
  let finalValue = 0;
  let buyHoldFinalValue = 0;
  let dcaFinalValue = 0;
  let dcaMonths = 0;
  let numTrades = 0;
  let wins = 0, losses = 0, winSum = 0, lossSum = 0;
  let holdingCount = 0;
  for (const r of perSymbol) {
    finalValue += r.finalValue;
    buyHoldFinalValue += r.buyHoldFinalValue;
    dcaFinalValue += r.dcaFinalValue;
    if (r.dcaMonths > dcaMonths) dcaMonths = r.dcaMonths;
    numTrades += r.numTrades;
    if (r.stillHolding) holdingCount++;
    const rtWins = r.winRatePct == null ? 0 : Math.round((r.winRatePct / 100) * r.roundTrips);
    wins += rtWins;
    losses += r.roundTrips - rtWins;
    if (r.avgWinPct != null) winSum += r.avgWinPct * rtWins;
    if (r.avgLossPct != null) lossSum += r.avgLossPct * (r.roundTrips - rtWins);
  }
  const roundTrips = wins + losses;

  // Combined portfolio equity curve: union of all dates, each symbol's
  // sleeve carried forward (and held at its initial allocation before its
  // own first candle) so the total is always fully accounted for.
  const merged = mergeCurves(perSymbol, perSymbolCapital);
  let peak = -Infinity, maxDrawdownPct = 0;
  for (const v of merged.strategy) {
    if (v > peak) peak = v;
    if (peak > 0) {
      const dd = ((peak - v) / peak) * 100;
      if (dd > maxDrawdownPct) maxDrawdownPct = dd;
    }
  }

  const startDates = perSymbol.map((r) => r.startDate).sort();
  const endDates = perSymbol.map((r) => r.endDate).sort();

  return {
    mode: "portfolio",
    symbolCount: perSymbol.length,
    perSymbolCapital,
    initialCapital: fundedCapital,
    requestedCapital: initialCapital,
    startDate: startDates[0],
    endDate: endDates[endDates.length - 1],
    finalValue,
    returnPct: ((finalValue - fundedCapital) / fundedCapital) * 100,
    buyHoldFinalValue,
    buyHoldReturnPct: ((buyHoldFinalValue - fundedCapital) / fundedCapital) * 100,
    profitVsBuyHold: finalValue - buyHoldFinalValue,
    dcaMonths,
    dcaPerMonth: dcaMonths ? fundedCapital / dcaMonths : 0,
    dcaFinalValue,
    dcaReturnPct: ((dcaFinalValue - fundedCapital) / fundedCapital) * 100,
    profitVsDca: finalValue - dcaFinalValue,
    stillHolding: holdingCount > 0,
    holdingCount,
    numTrades,
    roundTrips,
    winRatePct: roundTrips ? (wins / roundTrips) * 100 : null,
    avgWinPct: wins ? winSum / wins : null,
    avgLossPct: losses ? lossSum / losses : null,
    maxDrawdownPct,
    perSymbol,
    failed,
  };
}

function mergeCurves(results, perSymbolCapital) {
  const dateSet = new Set();
  for (const r of results) for (const p of r.equityCurve) dateSet.add(p.time);
  const dates = [...dateSet].sort();
  const idx = results.map(() => 0);
  const lastStrat = results.map(() => perSymbolCapital);
  const strategy = [];
  for (const d of dates) {
    let total = 0;
    results.forEach((r, k) => {
      while (idx[k] < r.equityCurve.length && r.equityCurve[idx[k]].time <= d) {
        lastStrat[k] = r.equityCurve[idx[k]].value;
        idx[k]++;
      }
      total += lastStrat[k];
    });
    strategy.push(total);
  }
  return { dates, strategy };
}
