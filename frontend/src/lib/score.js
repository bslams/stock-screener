// Summary score (0-10) of a beaten-down stock. Mirrors score_stock() in
// jobs/notify.py (the daily email): change both together.

const WEIGHTS = { quality: 0.3, value: 0.25, trend: 0.2, safety: 0.15, drop: 0.1 };
const LABELS = { quality: "Quality", value: "Value", trend: "Trend", safety: "Safety", drop: "Drop" };
// Metric -> true when higher is better. Trend = share better than the 5y average.
const TREND_RULES = {
  pe: false, pbv: false, de: false, roe: true, roa: true,
  revenue: true, net_profit: true, fcf_yield: true,
};
const TREND_MIN_METRICS = 5;

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);

// null stays null (unknown); otherwise clamp to 0..1 between lo and hi.
function scale(v, lo, hi) {
  return v === null ? null : Math.max(0, Math.min(1, (v - lo) / (hi - lo)));
}
function inverse(v, lo, hi) {
  return v === null ? null : 1 - scale(v, lo, hi);
}

// Weighted mean of the known [weight, value] pairs; null when none is known.
function weighted(pairs) {
  let total = 0;
  let weight = 0;
  for (const [w, v] of pairs) {
    if (v === null) continue;
    total += w * v;
    weight += w;
  }
  return weight ? total / weight : null;
}

export function scoreFactors(row) {
  const f = row.fundamentals || {};
  const get = (k, field = "current") => num((f[k] || {})[field]);
  const pe = get("pe");
  const profit = get("net_profit");
  const fcf = get("fcf_yield");
  // P/E is blank for loss-makers: that counts as expensive, not as unknown.
  const loss = profit !== null ? profit <= 0 : pe === null;

  const better = [];
  for (const [k, higher] of Object.entries(TREND_RULES)) {
    const cur = get(k);
    const avg = get(k, "avg5");
    if (loss && (k === "pe" || k === "net_profit")) better.push(0);
    else if (cur !== null && avg !== null) better.push((higher ? cur > avg : cur < avg) ? 1 : 0);
  }

  const dd = num(row.drawdown_pct);
  let drop = null;
  if (dd !== null) {
    if (dd <= 10) drop = Math.max(0, dd) / 50;
    else if (dd <= 50) drop = 0.2 + ((dd - 10) / 40) * 0.8;
    else drop = Math.max(0, 1 - (dd - 50) / 50);
  }

  return {
    quality: weighted([[0.5, scale(get("roe"), 0, 30)], [0.5, scale(get("roa"), 0, 10)]]),
    value: weighted([
      [0.4, loss ? 0 : inverse(pe, 5, 50)],
      [0.2, inverse(get("pbv"), 0, 5)],
      [0.4, scale(fcf, 0, 10)],
    ]),
    trend: better.length >= TREND_MIN_METRICS
      ? better.reduce((a, b) => a + b, 0) / better.length : null,
    safety: weighted([
      [0.5, f.negative_equity ? 0 : inverse(get("de"), 0, 3)],
      [0.5, fcf === null ? null : fcf > 0 ? 1 : 0],
    ]),
    drop,
  };
}

export function scoreStock(row) {
  const p = scoreFactors(row);
  // Trend and safety are skipped when unknown; a stock without any quality or
  // value figures must not score high on its drop alone.
  const known = { ...p, quality: p.quality ?? 0, value: p.value ?? 0 };
  const keys = Object.keys(WEIGHTS);
  const total = weighted(keys.map((k) => [WEIGHTS[k], known[k]]));
  const score = Math.floor(total * 100 + 0.5) / 10;
  const rationale = keys
    .map((k) => `${LABELS[k]} ${p[k] === null ? "n/a" : (Math.floor(p[k] * 100 + 0.5) / 10).toFixed(1)}`)
    .join(", ");
  return { score, rationale };
}
