// Fetches EPS and Trailing/Forward P/E history from Yahoo's
// fundamentals-timeseries API, cached in Redis (fundamentals change at most
// quarterly, so a long TTL is fine).

const YAHOO_TS_URL =
  "https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/";
const HEADERS = { "User-Agent": "Mozilla/5.0 (compatible; StockScreener/1.0)" };
const CACHE_TTL_SECONDS = 12 * 60 * 60;
const TIMEOUT_MS = 12000;

const TYPES = [
  "quarterlyDilutedEPS",
  "annualDilutedEPS",
  "trailingDilutedEPS",
  "trailingPeRatio",
  "quarterlyPeRatio",
  "trailingForwardPeRatio",
  "quarterlyForwardPeRatio",
  "quarterlyCommonStockEquity",
  "annualCommonStockEquity",
  "quarterlyOrdinarySharesNumber",
  "annualOrdinarySharesNumber",
  "trailingPbRatio",
  "quarterlyPbRatio",
];

let redisPromise;
function getRedis() {
  if (redisPromise !== undefined) return redisPromise;
  const url = process.env.UPSTASH_REDIS_REST_URL;
  const token = process.env.UPSTASH_REDIS_REST_TOKEN;
  if (!url || !token) return (redisPromise = Promise.resolve(null));
  redisPromise = import("@upstash/redis")
    .then(({ Redis }) => new Redis({ url, token }))
    .catch(() => null);
  return redisPromise;
}

async function fetchOnce(symbol) {
  const params = new URLSearchParams({
    type: TYPES.join(","),
    period1: "946684800", // 2000-01-01
    period2: String(Math.floor(Date.now() / 1000)),
  });
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const resp = await fetch(`${YAHOO_TS_URL}${encodeURIComponent(symbol)}?${params}`, {
      headers: HEADERS,
      signal: controller.signal,
    });
    if (!resp.ok) throw new Error(`Yahoo fetch failed (${resp.status})`);
    return await resp.json();
  } finally {
    clearTimeout(timer);
  }
}

function toPoints(arr) {
  const out = [];
  for (const p of arr || []) {
    const v = p?.reportedValue?.raw;
    if (p?.asOfDate && typeof v === "number" && isFinite(v)) {
      out.push({ time: p.asOfDate, value: Math.round(v * 10000) / 10000 });
    }
  }
  return out;
}

// Merge several point series, dedupe by date (later series win), sort.
function merge(...series) {
  const m = new Map();
  for (const s of series) for (const p of s) m.set(p.time, p.value);
  return [...m.entries()]
    .sort((a, b) => (a[0] < b[0] ? -1 : 1))
    .map(([time, value]) => ({ time, value }));
}

export async function getValuationData(symbolRaw) {
  const symbol = String(symbolRaw || "").toUpperCase().trim();
  if (!symbol) return { error: "invalid symbol" };

  const cacheKey = `valuation:v3:${symbol}`;
  const redis = await getRedis();
  if (redis) {
    try {
      const cached = await redis.get(cacheKey);
      if (cached) return cached;
    } catch {}
  }

  let payload;
  try {
    try {
      payload = await fetchOnce(symbol);
    } catch {
      payload = await fetchOnce(symbol);
    }
  } catch (err) {
    return { error: `fetch failed for ${symbol}: ${err.message || err}` };
  }

  const raw = {};
  for (const r of payload?.timeseries?.result || []) {
    const k = r?.meta?.type?.[0];
    if (k) raw[k] = toPoints(r[k]);
  }

  // Book value per share = common stock equity / ordinary shares (excludes preferred), per date.
  const equity = merge(raw.annualCommonStockEquity || [], raw.quarterlyCommonStockEquity || []);
  const shares = new Map(
    merge(raw.annualOrdinarySharesNumber || [], raw.quarterlyOrdinarySharesNumber || [])
      .map((p) => [p.time, p.value])
  );
  const bvps = [];
  for (const e of equity) {
    const sh = shares.get(e.time);
    if (sh > 0) bvps.push({ time: e.time, value: Math.round((e.value / sh) * 10000) / 10000 });
  }

  const data = {
    symbol,
    bvps,
    pb_reported: merge(raw.quarterlyPbRatio || [], raw.trailingPbRatio || []),
    eps_quarterly: raw.quarterlyDilutedEPS || [],
    eps_annual: raw.annualDilutedEPS || [],
    eps_ttm: raw.trailingDilutedEPS || [],
    pe_trailing: merge(raw.quarterlyPeRatio || [], raw.trailingPeRatio || []),
    pe_forward: merge(raw.quarterlyForwardPeRatio || [], raw.trailingForwardPeRatio || []),
  };

  const empty = Object.values(data).every((v) => !Array.isArray(v) || v.length === 0);
  if (empty) return { error: `no data for ${symbol}` };

  if (redis) {
    try {
      await redis.set(cacheKey, data, { ex: CACHE_TTL_SECONDS });
    } catch {}
  }
  return data;
}

