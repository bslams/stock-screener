// Computes universe-wide price performance (% change vs a reference date)
// from the daily-close series that `jobs/performance.py` stores in Redis.
//
// Redis layout (written by the Python job):
//   perf:v1:meta  -> { generated_at, as_of, dates: [...], symbols: [...], chunks }
//   perf:v1:c:{i} -> { SYMBOL: [close, ...] }  (aligned to meta.dates)
//
// The dataset is a few MB, so it is loaded once per serverless instance and
// memoized in module scope; only the (small) computed result is sent to the
// browser.

const KEY_PREFIX = "perf:v1";
const META_KEY = `${KEY_PREFIX}:meta`;

// How long an in-process copy of the dataset stays usable before we re-read
// Redis. The underlying data only changes once a day.
const MEM_TTL_MS = 30 * 60 * 1000;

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
      console.warn("[performanceData] failed to init Redis client:", err);
      return null;
    });
  return redisPromise;
}

function parseMaybeJson(v) {
  if (typeof v !== "string") return v;
  try {
    return JSON.parse(v);
  } catch {
    return null;
  }
}

async function loadFromRedis() {
  const redis = await getRedis();
  if (!redis) return null;
  const meta = parseMaybeJson(await redis.get(META_KEY));
  if (!meta || !Array.isArray(meta.dates) || !meta.dates.length) return null;
  const keys = [];
  for (let i = 0; i < (meta.chunks || 0); i++) keys.push(`${KEY_PREFIX}:c:${i}`);
  if (!keys.length) return null;
  // Read in small batches: a single MGET of every chunk would pull ~10 MB
  // through one Upstash REST response, which can exceed its size limit.
  const BATCH = 4;
  const closes = {};
  for (let i = 0; i < keys.length; i += BATCH) {
    const batch = keys.slice(i, i + BATCH);
    const parts = batch.length === 1 ? [await redis.get(batch[0])] : await redis.mget(...batch);
    for (const part of parts) {
      const obj = parseMaybeJson(part);
      if (obj && typeof obj === "object") Object.assign(closes, obj);
    }
  }
  if (!Object.keys(closes).length) return null;
  return {
    generated_at: meta.generated_at,
    as_of: meta.as_of || meta.dates[meta.dates.length - 1],
    dates: meta.dates,
    closes,
    source: "redis",
  };
}

// Local development fallback: `jobs/performance.py` also writes the dataset
// to jobs/.cache/performance.json, so `npm run dev` works without Redis
// credentials. Not used on Vercel (the file isn't deployed).
async function loadFromLocalCache() {
  try {
    const [{ readFile }, { fileURLToPath }, path] = await Promise.all([
      import("node:fs/promises"),
      import("node:url"),
      import("node:path"),
    ]);
    const here = path.dirname(fileURLToPath(import.meta.url));
    const file = path.resolve(here, "../../../jobs/.cache/performance.json");
    const raw = await readFile(file, "utf-8");
    const data = JSON.parse(raw);
    if (!data || !Array.isArray(data.dates) || !data.dates.length) return null;
    return {
      generated_at: data.generated_at,
      as_of: data.as_of || data.dates[data.dates.length - 1],
      dates: data.dates,
      closes: data.closes,
      source: "local-cache",
    };
  } catch {
    return null;
  }
}

let datasetCache = null; // { at: epochMs, data }
let datasetInflight = null;

async function getDataset() {
  if (datasetCache && Date.now() - datasetCache.at < MEM_TTL_MS) {
    return datasetCache.data;
  }
  if (datasetInflight) return datasetInflight;
  datasetInflight = (async () => {
    const data = (await loadFromRedis()) || (await loadFromLocalCache());
    if (data) datasetCache = { at: Date.now(), data };
    return data;
  })().finally(() => {
    datasetInflight = null;
  });
  return datasetInflight;
}

// Largest index whose date is <= target. -1 when target predates all data.
function indexOnOrBefore(dates, target) {
  let lo = 0;
  let hi = dates.length - 1;
  let ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (dates[mid] <= target) {
      ans = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return ans;
}

function shiftISO(iso, { days = 0, months = 0, years = 0 }) {
  const [y, m, d] = iso.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1 + months, d + days));
  dt.setUTCFullYear(dt.getUTCFullYear() + years);
  return dt.toISOString().slice(0, 10);
}

// Reference points the UI offers. `resolve` returns the ISO date we look for;
// the actual base is the last trading day on or before it.
export const PERIODS = [
  { key: "d1", label: "Prev Day", resolve: (last) => shiftISO(last, { days: -1 }) },
  { key: "w1", label: "Prev Week", resolve: (last) => shiftISO(last, { days: -7 }) },
  { key: "m1", label: "Prev Month", resolve: (last) => shiftISO(last, { months: -1 }) },
  { key: "m3", label: "3 Months", resolve: (last) => shiftISO(last, { months: -3 }) },
  { key: "m6", label: "6 Months", resolve: (last) => shiftISO(last, { months: -6 }) },
  { key: "ytd", label: "YTD", resolve: (last) => `${Number(last.slice(0, 4)) - 1}-12-31` },
  { key: "y1", label: "Prev Year", resolve: (last) => shiftISO(last, { years: -1 }) },
  { key: "y3", label: "3 Years", resolve: (last) => shiftISO(last, { years: -3 }) },
  { key: "y5", label: "5 Years", resolve: (last) => shiftISO(last, { years: -5 }) },
];

const ISO_RE = /^\d{4}-\d{2}-\d{2}$/;

function pct(last, base) {
  if (typeof last !== "number" || typeof base !== "number" || base <= 0) return null;
  return Math.round(((last / base - 1) * 100) * 100) / 100;
}

// Returns { generated_at, as_of, periods: [{key,label,date}], rows: [...] }
// or { error }. Never throws.
export async function getPerformanceData(fromRaw) {
  let dataset;
  try {
    dataset = await getDataset();
  } catch (err) {
    return { error: `performance data unavailable: ${err?.message || err}` };
  }
  if (!dataset) {
    return {
      error:
        "performance dataset not found. Run `python -m jobs.performance` to build it.",
    };
  }

  const { dates, closes } = dataset;
  const lastIdx = dates.length - 1;
  const asOf = dates[lastIdx];

  const from = String(fromRaw || "").trim();
  let custom = null;
  if (from) {
    if (!ISO_RE.test(from)) return { error: "invalid `from` date; use YYYY-MM-DD" };
    if (from > asOf) return { error: `\`from\` date is after the latest close (${asOf})` };
    const idx = indexOnOrBefore(dates, from);
    if (idx < 0) {
      return { error: `no data on or before ${from} (history starts ${dates[0]})` };
    }
    custom = { key: "custom", label: `Since ${from}`, requested: from, index: idx };
  }

  // Resolve every period to a concrete index once, then reuse across symbols.
  const resolved = [];
  for (const p of PERIODS) {
    const target = p.resolve(asOf);
    let idx = indexOnOrBefore(dates, target);
    // "Prev Day" on the latest date must never resolve to the latest bar.
    if (idx >= lastIdx) idx = lastIdx - 1;
    if (idx < 0) continue;
    resolved.push({ key: p.key, label: p.label, index: idx, date: dates[idx] });
  }
  if (custom) {
    resolved.push({
      key: custom.key,
      label: custom.label,
      index: Math.min(custom.index, lastIdx),
      date: dates[Math.min(custom.index, lastIdx)],
      requested: custom.requested,
    });
  }

  const rows = [];
  for (const symbol of Object.keys(closes)) {
    const series = closes[symbol];
    if (!Array.isArray(series) || series.length !== dates.length) continue;
    const price = series[lastIdx];
    if (typeof price !== "number") continue;
    const changes = {};
    const bases = {};
    for (const r of resolved) {
      const base = series[r.index];
      changes[r.key] = pct(price, base);
      bases[r.key] = typeof base === "number" ? base : null;
    }
    rows.push({ symbol, price, changes, bases });
  }

  return {
    generated_at: dataset.generated_at,
    as_of: asOf,
    history_start: dates[0],
    source: dataset.source,
    periods: resolved.map(({ key, label, date, requested }) => ({
      key,
      label,
      date,
      ...(requested ? { requested } : {}),
    })),
    count: rows.length,
    rows,
  };
}
