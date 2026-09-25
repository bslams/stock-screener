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
  }

  const lastCandle = candles[candles.length - 1];
  const lastClose = lastCandle.close;
  const finalValue = holding ? shares * lastClose : cash;

  // Buy & hold benchmark: buy at the first bar >= startDate, hold to the end.
  const startClose = candles[startIdx].close;
  const buyHoldShares = initialCapital / startClose;
  const buyHoldFinalValue = buyHoldShares * lastClose;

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
    roundTrips,
    winRatePct: roundTrips ? (wins / roundTrips) * 100 : null,
    avgWinPct: wins ? winSum / wins : null,
    avgLossPct: losses ? lossSum / losses : null,
    maxDrawdownPct,
  };
}
