// Client-side indicator math so on-screen criteria changes recompute live.

// EMA seeded like TradingView's ta.ema: null until `length` valid values,
// then the SMA of those values, then the usual recursion. (Seeding with the
// first price instead skews long EMAs -- e.g. EMA200 on a monthly chart --
// for hundreds of bars.) Null/NaN inputs are skipped, so this also works on
// series with leading gaps such as the MACD line.
export function ema(values, length) {
  const k = 2 / (length + 1);
  const out = new Array(values.length).fill(null);
  let prev = null;
  let count = 0;
  let sum = 0;
  for (let i = 0; i < values.length; i++) {
    const v = values[i];
    if (v == null || Number.isNaN(v)) continue;
    if (prev == null) {
      sum += v;
      count++;
      if (count === length) prev = sum / length;
      else continue;
    } else {
      prev = v * k + prev * (1 - k);
    }
    out[i] = prev;
  }
  return out;
}

// Wilder RSI (TradingView ta.rsi): SMA seed over the first `period` changes,
// then RMA smoothing. All gains / no losses = 100, no gains = 0.
function rsiFrom(avgGain, avgLoss) {
  if (avgLoss === 0) return 100;
  if (avgGain === 0) return 0;
  return 100 - 100 / (1 + avgGain / avgLoss);
}

export function rsi(values, period = 14) {
  const out = new Array(values.length).fill(null);
  let avgGain = 0, avgLoss = 0;
  for (let i = 1; i < values.length; i++) {
    const ch = values[i] - values[i - 1];
    const gain = Math.max(ch, 0);
    const loss = Math.max(-ch, 0);
    if (i <= period) {
      avgGain += gain / period;
      avgLoss += loss / period;
      if (i === period) out[i] = rsiFrom(avgGain, avgLoss);
    } else {
      avgGain = (avgGain * (period - 1) + gain) / period;
      avgLoss = (avgLoss * (period - 1) + loss) / period;
      out[i] = rsiFrom(avgGain, avgLoss);
    }
  }
  return out;
}

export function macd(values, fast = 12, slow = 26, signal = 9) {
  const emaFast = ema(values, fast);
  const emaSlow = ema(values, slow);
  const macdLine = values.map((_, i) =>
    emaFast[i] != null && emaSlow[i] != null ? emaFast[i] - emaSlow[i] : null
  );
  // Signal = EMA of the MACD line where it exists (was previously averaged
  // over zeros for the warm-up bars, dragging the early signal line to 0).
  const signalLine = ema(macdLine, signal);
  const hist = macdLine.map((v, i) =>
    v != null && signalLine[i] != null ? v - signalLine[i] : null
  );
  return { macdLine, signalLine, hist };
}

// CDC Action Zone: classic EMA(12)/EMA(26) crossover zone indicator
// (cd0311 / piriya33 "CDC ActionZone V3"). Colors each bar into one of six
// zones based on price vs. the two EMAs, plus filtered buy/sell signals on
// the first bar that flips into the Green/Red zone from the opposite regime.
export const CDC_ZONE_COLORS = {
  green: "#00c853", // Buy: fast>slow and price>fast
  blue: "#2962ff", // Pre-buy 2: fast<slow but price above both
  aqua: "#00e5ff", // Pre-buy 1: fast<slow, price>fast but <slow
  red: "#ff1744", // Sell: fast<slow and price<fast
  orange: "#ff9100", // Pre-sell 2: fast>slow but price below both
  yellow: "#ffea00", // Pre-sell 1: fast>slow, price<fast but >slow
  neutral: "#787b86",
};

export function cdcActionZone(values, fastLen = 12, slowLen = 26) {
  const fastMA = ema(values, fastLen);
  const slowMA = ema(values, slowLen);
  const zones = new Array(values.length).fill(null);

  for (let i = 0; i < values.length; i++) {
    const price = values[i];
    const f = fastMA[i];
    const s = slowMA[i];
    if (f == null || s == null) continue;
    const bull = f > s;
    const bear = f < s;
    if (bull && price > f) zones[i] = "green";
    else if (bear && price > f && price > s) zones[i] = "blue";
    else if (bear && price > f && price < s) zones[i] = "aqua";
    else if (bear && price < f) zones[i] = "red";
    else if (bull && price < f && price < s) zones[i] = "orange";
    else if (bull && price < f && price > s) zones[i] = "yellow";
    else zones[i] = "neutral";
  }

  const buy = new Array(values.length).fill(false);
  const sell = new Array(values.length).fill(false);
  let lastBuyCondIdx = -Infinity;
  let lastSellCondIdx = -Infinity;
  let prevBullish = false;
  let prevBearish = false;
  for (let i = 0; i < values.length; i++) {
    const buycond = zones[i] === "green" && zones[i - 1] !== "green";
    const sellcond = zones[i] === "red" && zones[i - 1] !== "red";
    if (buycond) lastBuyCondIdx = i;
    if (sellcond) lastSellCondIdx = i;
    if (prevBearish && buycond) buy[i] = true;
    if (prevBullish && sellcond) sell[i] = true;
    prevBullish = lastBuyCondIdx > lastSellCondIdx;
    prevBearish = lastSellCondIdx > lastBuyCondIdx;
  }

  return { zones, fastMA, slowMA, buy, sell };
}

// Volume-by-price: returns { bins:[{price, volume, upVol, downVol}], poc } across `rows` levels.
// Tracks both bullish (up) and bearish (down) volume to show trend direction.
export function vpvr(candles, rows = 100) {
  if (!candles.length) return { bins: [], poc: null };
  let low = Infinity, high = -Infinity;
  for (const c of candles) {
    if (c.low < low) low = c.low;
    if (c.high > high) high = c.high;
  }
  if (high <= low) return { bins: [], poc: null };
  const step = (high - low) / rows;
  const bins = new Array(rows).fill(0);
  const upBins = new Array(rows).fill(0);
  const downBins = new Array(rows).fill(0);

  for (const c of candles) {
    const v = c.volume || 0;
    // Determine if candle is bullish (close >= open) or bearish (close < open)
    const isBullish = c.close >= c.open;

    let loIdx = Math.floor((c.low - low) / step);
    let hiIdx = Math.floor((c.high - low) / step);
    loIdx = Math.min(Math.max(loIdx, 0), rows - 1);
    hiIdx = Math.min(Math.max(hiIdx, 0), rows - 1);
    const span = hiIdx - loIdx + 1;

    const vShare = v / span;
    for (let i = loIdx; i <= hiIdx; i++) {
      bins[i] += vShare;
      if (isBullish) {
        upBins[i] += vShare;
      } else {
        downBins[i] += vShare;
      }
    }
  }

  let pocIdx = 0;
  for (let i = 1; i < rows; i++) if (bins[i] > bins[pocIdx]) pocIdx = i;

  const result = bins.map((vol, i) => ({
    price: low + step * (i + 0.5),
    volume: vol,
    upVol: upBins[i],
    downVol: downBins[i],
  }));
  return { bins: result, poc: result[pocIdx] ? result[pocIdx].price : null, max: bins[pocIdx] };
}

