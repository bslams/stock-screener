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
// we use a bounded "50y" range everywhere instead of "max" (Yahoo only
// returns dense bars for certain bounded ranges -- "25y", for example, also
// degrades to the sparse series, so do not "optimize" this value). Cache
// size is instead controlled by the compact storage format below.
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
  // Yahoo sometimes sends a 0/null open, high or low for an in-progress bar
  // (seen on index weeklies such as ^KS11), which draws a candle from zero.
  const valid = (v) => (typeof v === "number" && v > 0 ? v : null);
  let prevClose = null;
  for (let i = 0; i < result.timestamp.length; i++) {
    const close = quote.close?.[i];
    if (close == null) continue;
    const open = valid(quote.open?.[i]) ?? prevClose ?? close;
    candles.push({
      time: new Date(result.timestamp[i] * 1000).toISOString().slice(0, 10),
      open: round(open),
      high: round(Math.max(valid(quote.high?.[i]) ?? 0, open, close)),
      low: round(Math.min(valid(quote.low?.[i]) ?? Infinity, open, close)),
      close: round(close),
      volume: round(quote.volume?.[i] ?? 0, 2),
    });
    prevClose = close;
  }
  return candles;
}

// Returns { symbol, timeframe, timeframe_label, default_visible_days, candles }
// or { error } on failure. Never throws.

// The Upstash free tier caps the whole DB at 256 MB, and one verbose 50y
// daily chart is ~700 KB-1 MB of JSON, so a few hundred cached symbols blow
// the quota and *every* Redis write starts failing. We therefore store each
// candle as a positional array [time, open, high, low, close, volume]
// instead of an object with six repeated keys -- same data, roughly half the
// bytes -- and expand it back into the object shape on read so the API
// response (and the frontend) is unchanged.
function compactForCache(chart) {
  return {
    ...chart,
    format: "c1",
    candles: chart.candles.map((c) => [c.time, c.open, c.high, c.low, c.close, c.volume]),
  };
}

function expandCached(cached) {
  if (cached?.format !== "c1") return cached;
  const { format, ...rest } = cached;
  return {
    ...rest,
    candles: cached.candles.map(([time, open, high, low, close, volume]) => ({
      time,
      open,
      high,
      low,
      close,
      volume,
    })),
  };
}

export async function getChartData(symbolRaw, tfKey) {
  const symbol = String(symbolRaw || "").toUpperCase().trim();
  const tf = TIMEFRAMES[tfKey];
  if (!symbol || !tf) {
    return { error: "invalid symbol or timeframe" };
  }

  const cacheKey = `chart:v2:${symbol}:${tfKey}`;
  const redis = await getRedis();
  if (redis) {
    try {
      const cached = await redis.get(cacheKey);
      if (cached) return expandCached(cached);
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
      await redis.set(cacheKey, compactForCache(chart), { ex: CACHE_TTL_SECONDS });
    } catch (err) {
      console.warn("[chartData] redis set failed:", err);
    }
  }

  return chart;
}
