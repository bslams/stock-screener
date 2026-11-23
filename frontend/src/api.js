// Data access helpers. JSON is served from BASE_URL/data (synced from repo /data).
const BASE = `${import.meta.env.BASE_URL}data`;

export async function fetchScreener() {
  const res = await fetch(`${BASE}/screener.json`, { cache: "no-store" });
  if (!res.ok) throw new Error("screener.json not found. Run the jobs pipeline.");
  return res.json();
}

export async function fetchChart(symbol, tf = "1wk") {
  const res = await fetch(
    `/api/chart?symbol=${encodeURIComponent(symbol)}&tf=${encodeURIComponent(tf)}`,
    { cache: "no-store" }
  );
  const body = await res.json().catch(() => null);
  if (!res.ok || !body || body.error) {
    throw new Error((body && body.error) || `chart for ${symbol} (${tf}) not found`);
  }
  return body;
}

// EPS (quarterly/annual/TTM) and Trailing/Forward P/E history for a symbol.
export async function fetchValuation(symbol) {
  const res = await fetch(`/api/valuation?symbol=${encodeURIComponent(symbol)}`, {
    cache: "no-store",
  });
  const body = await res.json().catch(() => null);
  if (!res.ok || !body || body.error) {
    throw new Error((body && body.error) || `valuation for ${symbol} not found`);
  }
  return body;
}

// Universe-wide % change vs previous day/week/month/year (or `from`, an
// optional YYYY-MM-DD custom comparison date).
export async function fetchPerformance(from = "") {
  const qs = from ? `?from=${encodeURIComponent(from)}` : "";
  const res = await fetch(`/api/performance${qs}`, { cache: "no-store" });
  const body = await res.json().catch(() => null);
  if (!res.ok || !body || body.error) {
    throw new Error((body && body.error) || "performance data not available");
  }
  return body;
}

// Asian market index overview (jobs/markets.py) + its daily valuation history.
async function fetchOptionalJson(name) {
  try {
    const res = await fetch(`${BASE}/${name}`, { cache: "no-store" });
    if (!res.ok) return null;
    return res.json();
  } catch {
    return null;
  }
}
export const fetchMarkets = () => fetchOptionalJson("markets.json");
export const fetchMarketValuation = () => fetchOptionalJson("markets_valuation.json");

export async function fetchNews() {
  try {
    const res = await fetch(`${BASE}/news.json`, { cache: "no-store" });
    if (!res.ok) return null;
    return res.json();
  } catch {
    return null;
  }
}
