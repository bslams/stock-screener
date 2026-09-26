// Fetches OHLCV history from Yahoo's chart API, caches it in Redis, and
// returns a JSON payload for the frontend. This replaces the previous
// approach of pre-generating a candle+indicator JSON file per symbol per
// timeframe and committing it to git (which had ballooned the repo to
// 1GB+): chart data is now computed on-demand, at request time, and cached
// with a TTL so repeat requests for the same symbol don't re-hit Yahoo.

const YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/";
const HEADERS = { "User-Agent": "Mozilla/5.0 (compatible; StockScreener/1.0)" };

// `calcRange` is how much history to fetch so client-side EMA/RSI/MACD (see
// src/lib/indicators.js) have enough warm-up bars to match TradingView, and
// so the Backtest panel can honor any Start Date the user types in (see
// BacktestPanel.jsx) instead of silently clamping to a too-recent earliest
// candle. `defaultVisibleDays` is just a UI hint for the initial zoom level
// -- the full `calcRange` history is still sent/loaded so indicators (and
// backtests) stay correct even far back from the default view.
//
// NOTE: Yahoo's chart API silently degrades range="max" (for *any*
// interval, confirmed directly against the live endpoint) to a sparse
// ~169-point quarterly-spaced series instead of real bars. Any sufficiently
// large *bounded* range (tested up to 50y) returns correct dense data, so
// we use "50y" everywhere -- long enough to cover the full trading history
// of virtually every listed stock -- instead of "max".
export const TIMEFRAMES = {
  "1d": { interval: "1d", calcRange: "50y", defaultVisibleDays: 1825, label: "Day" },
  "1wk": { interval: "1wk", calcRange: "50y", defaultVisibleDays: 1825, label: "Week" },
  "1mo": { interval: "1mo", calcRange: "50y", defaultVisibleDays: 1825, label: "Month" },
};

// Daily data changes at most once/day (market close), so a several-hour TTL
// keeps things fresh while avoiding redundant Yahoo requests.
const CACHE_TTL_SECONDS = 6 * 60 * 60;

let redisPromise;
function getRedis() {
  if (redisPromise !== undefined) return redisPromise;
  const url = process.env.UPSTASH_REDIS_REST_URL;
  const token = process.env.UPSTASH_REDIS_REST_TOKEN;
  if (!url || !token) {
    redisPromise = Promise.resolve(null);
    return redisPromise;
  }
  redisPromise = import("@upstash/redis")
    .then(({ Redis }) => new Redis({ url, token }))
    .catch((err) => {
      console.warn("[chartData] failed to init Redis client:", err);
      return null;
    });
  return redisPromise;
}

function round(v, d = 4) {
  if (v == null || Number.isNaN(v)) return null;
  const m = 10 ** d;
  return Math.round(v * m) / m;
}

const YAHOO_TIMEOUT_MS = 12000;

async function fetchYahooOnce(symbol, interval, range) {
  const params = new URLSearchParams({
    range,
    interval,
    includeAdjustedClose: "true",
    events: "div,splits",
  });
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), YAHOO_TIMEOUT_MS);
  try {
    const resp = await fetch(`${YAHOO_CHART_URL}${encodeURIComponent(symbol)}?${params}`, {
      headers: HEADERS,
      signal: controller.signal,
    });
    if (!resp.ok) {
      throw new Error(`Yahoo fetch failed (${resp.status})`);
    }
    return await resp.json();
  } finally {
    clearTimeout(timer);
  }
}

// Wraps the Yahoo request with a hard timeout (larger Week/Month ranges can
// otherwise hang long enough to hit the platform's own function timeout,
// which surfaces to the browser as an opaque "Failed to fetch" instead of a
// clean JSON error) and retries once on transient failure.
async function fetchYahoo(symbol, interval, range) {
  let payload;
  try {
    payload = await fetchYahooOnce(symbol, interval, range);
  } catch (err) {
    payload = await fetchYahooOnce(symbol, interval, range);
  }
  const result = payload?.chart?.result?.[0];
  if (!result || !result.timestamp) return [];
  const quote = result.indicators?.quote?.[0] || {};
  const candles = [];
  for (let i = 0; i < result.timestamp.length; i++) {
    const close = quote.close?.[i];
    if (close == null) continue;
    candles.push({
      time: new Date(result.timestamp[i] * 1000).toISOString().slice(0, 10),
      open: round(quote.open?.[i]),
      high: round(quote.high?.[i]),
      low: round(quote.low?.[i]),
      close: round(close),
      volume: round(quote.volume?.[i] ?? 0, 2),
    });
  }
  return candles;
}

// Returns { symbol, timeframe, timeframe_label, default_visible_days, candles }
// or { error } on failure. Never throws.
export async function getChartData(symbolRaw, tfKey) {
  const symbol = String(symbolRaw || "").toUpperCase().trim();
  const tf = TIMEFRAMES[tfKey];
  if (!symbol || !tf) {
    return { error: "invalid symbol or timeframe" };
  }

  const cacheKey = `chart:v1:${symbol}:${tfKey}`;
  const redis = await getRedis();
  if (redis) {
    try {
      const cached = await redis.get(cacheKey);
      if (cached) return cached;
    } catch (err) {
      console.warn("[chartData] redis get failed:", err);
    }
  }

  let candles;
  try {
    candles = await fetchYahoo(symbol, tf.interval, tf.calcRange);
  } catch (err) {
    return { error: `fetch failed for ${symbol}: ${err.message || err}` };
  }
  if (!candles.length) {
    return { error: `no data for ${symbol}` };
  }

  const chart = {
    symbol,
    timeframe: tfKey,
    timeframe_label: tf.label,
    default_visible_days: tf.defaultVisibleDays,
    candles,
  };

  if (redis) {
    try {
      await redis.set(cacheKey, chart, { ex: CACHE_TTL_SECONDS });
    } catch (err) {
      console.warn("[chartData] redis set failed:", err);
    }
  }

  return chart;
}
