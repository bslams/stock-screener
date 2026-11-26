// Helpers to map sparse fundamentals (EPS / P/E) onto candle times so they
// can be drawn in panes time-synced (by logical index) with the price chart.

// TTM EPS: Yahoo's reported series, extended by rolling 4-quarter sums.
export function buildTtm(v) {
  // Annual EPS at fiscal year-end *is* the TTM EPS for that date, and Yahoo's
  // TTM series often omits the fiscal-year-end quarter -- merge it in so the
  // latest TTM isn't a quarter stale. Reported TTM values take priority.
  const m = new Map((v?.eps_annual || []).map((p) => [p.time, p.value]));
  for (const p of v?.eps_ttm || []) m.set(p.time, p.value);
  const q = v?.eps_quarterly || [];
  for (let i = 3; i < q.length; i++) {
    // Only 4 *consecutive* quarters (~9 months from first to last); Yahoo's
    // quarterly series can skip a quarter, and summing across the gap would
    // count 15+ months of earnings as one year.
    const spanDays = (Date.parse(q[i].time) - Date.parse(q[i - 3].time)) / 86400000;
    if (spanDays > 300) continue;
    if (!m.has(q[i].time)) {
      const s = q[i].value + q[i - 1].value + q[i - 2].value + q[i - 3].value;
      m.set(q[i].time, Math.round(s * 100) / 100);
    }
  }
  return [...m.entries()]
    .sort((a, b) => (a[0] < b[0] ? -1 : 1))
    .map(([time, value]) => ({ time, value }));
}

const MAX_STALE_MS = 400 * 86400000;

// Forward-fill a sparse series onto candle times. Returns one value (or null)
// per candle, so every pane shares the same bars as the price chart.
export function stepOnto(times, series) {
  const out = new Array(times.length).fill(null);
  if (!series?.length) return out;
  let j = -1;
  for (let i = 0; i < times.length; i++) {
    while (j + 1 < series.length && series[j + 1].time <= times[i]) j++;
    if (j < 0) continue;
    if (new Date(times[i]) - new Date(series[j].time) > MAX_STALE_MS) continue;
    out[i] = series[j].value;
  }
  return out;
}

// Like stepOnto, but a point dated inside a weekly/monthly bar (or after the
// last bar, e.g. a snapshot taken on a market holiday) counts for that bar.
export function stepIntoBars(times, series) {
  const out = new Array(times.length).fill(null);
  if (!series?.length) return out;
  let j = 0;
  let cur = null;
  for (let i = 0; i < times.length; i++) {
    const next = times[i + 1];
    while (j < series.length && (next === undefined || series[j].time < next)) cur = series[j++].value;
    out[i] = cur;
  }
  return out;
}

// Places each sparse point on the first candle at/after its date (others null).
export function pointsOnto(times, series) {
  const out = new Array(times.length).fill(null);
  if (!series?.length) return out;
  let i = 0;
  for (const p of series) {
    while (i < times.length && times[i] < p.time) i++;
    if (i < times.length) out[i] = p.value;
  }
  return out;
}

// Trailing P/E = close / latest TTM EPS (null when EPS <= 0 or stale).
export function derivedPE(closes, ttmStepped) {
  return closes.map((c, i) => {
    const e = ttmStepped[i];
    return e != null && e > 0 ? Math.round((c / e) * 100) / 100 : null;
  });
}


// Linearly interpolate a sparse series onto candle times, giving a smooth
// continuous line (like RSI). Null before the first / after the last point.
export function lerpOnto(times, series) {
  const out = new Array(times.length).fill(null);
  if (!series?.length) return out;
  const pts = series.map((p) => ({ t: Date.parse(p.time), v: p.value }));
  const first = pts[0].t;
  const last = pts[pts.length - 1].t;
  let j = 0;
  for (let i = 0; i < times.length; i++) {
    const t = Date.parse(times[i]);
    if (t < first || t > last) continue;
    while (j + 1 < pts.length && pts[j + 1].t < t) j++;
    const a = pts[j];
    const b = pts[Math.min(j + 1, pts.length - 1)];
    const v = b.t === a.t ? a.v : a.v + ((b.v - a.v) * (t - a.t)) / (b.t - a.t);
    out[i] = Math.round(v * 100) / 100;
  }
  return out;
}


// EPS for a fiscal period only becomes public at the earnings release, roughly
// 4-6 weeks after period end. Shift availability so the price-derived P/E
// doesn't use EPS before it was actually reported (Yahoo's reported P/E
// doesn't either).
export const EPS_REPORT_LAG_DAYS = 35;
export function lagSeries(series, days = EPS_REPORT_LAG_DAYS) {
  return (series || []).map((p) => ({
    time: new Date(Date.parse(p.time) + days * 86400000).toISOString().slice(0, 10),
    value: p.value,
  }));
}

// P/B = close / latest reported book value per share (null when BVPS <= 0).
export function derivedPB(closes, bvpsStepped) {
  return closes.map((c, i) => {
    const b = bvpsStepped[i];
    return b != null && b > 0 ? Math.round((c / b) * 100) / 100 : null;
  });
}

// Yahoo's per-share statement figures lag a stock split (prices are adjusted
// at once). The screener records such a split in fundamentals.split
// ({date, ratio}); restate EPS and book value per share dated before it.
export function applySplit(v, split) {
  if (!v || !split?.ratio || !split?.date) return v;
  const fix = (arr) => (arr || []).map((p) => (p.time < split.date
    ? { time: p.time, value: Math.round((p.value / split.ratio) * 10000) / 10000 } : p));
  return {
    ...v,
    eps_quarterly: fix(v.eps_quarterly),
    eps_annual: fix(v.eps_annual),
    eps_ttm: fix(v.eps_ttm),
    bvps: fix(v.bvps),
  };
}
