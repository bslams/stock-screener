import { cdcActionZone } from "./indicators.js";

// Simulates buying/selling a single symbol using CDC Action Zone (EMA12/26)
// buy/sell signals: a "buy" signal goes all-in with 100% of available cash
// at that bar's close; a "sell" signal liquidates 100% of the position at
// that bar's close. The *entire* supplied candle history is used to warm up
// the EMAs (so signals right after `startDate` are as accurate as
// TradingView's), but trades are only simulated on candles at/after
// `startDate`.
export function runCdcBacktest(candles, { startDate, initialCapital, fastLen = 12, slowLen = 26 } = {}) {
  if (!candles || candles.length < slowLen + 2) {
    return { error: "Not enough price history to backtest." };
  }
  if (!(initialCapital > 0)) {
    return { error: "Initial capital must be a positive number." };
  }

  const closes = candles.map((c) => c.close);
  const { buy, sell } = cdcActionZone(closes, fastLen, slowLen);

  const startIdx = candles.findIndex((c) => c.time >= startDate);
  if (startIdx === -1) {
    return { error: "Start date is after the last available candle." };
  }

  let cash = initialCapital;
  let shares = 0;
  let holding = false;
  const trades = [];

  for (let i = startIdx; i < candles.length; i++) {
    const c = candles[i];
    if (!holding && buy[i]) {
      shares = cash / c.close;
      cash = 0;
      holding = true;
      trades.push({ date: c.time, type: "BUY", price: c.close, shares, value: shares * c.close });
    } else if (holding && sell[i]) {
      cash = shares * c.close;
      trades.push({ date: c.time, type: "SELL", price: c.close, shares, value: cash });
      shares = 0;
      holding = false;
    }
  }

  const lastCandle = candles[candles.length - 1];
  const lastClose = lastCandle.close;
  const finalValue = holding ? shares * lastClose : cash;

  // Buy & hold benchmark: buy at the first bar >= startDate, hold to the end.
  const startClose = candles[startIdx].close;
  const buyHoldShares = initialCapital / startClose;
  const buyHoldFinalValue = buyHoldShares * lastClose;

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
  };
}
