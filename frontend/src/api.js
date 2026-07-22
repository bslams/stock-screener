// Data access helpers. JSON is served from BASE_URL/data (synced from repo /data).
const BASE = `${import.meta.env.BASE_URL}data`;

export async function fetchScreener() {
  const res = await fetch(`${BASE}/screener.json`, { cache: "no-store" });
  if (!res.ok) throw new Error("screener.json not found. Run the jobs pipeline.");
  return res.json();
}

export async function fetchChart(symbol, tf = "1wk") {
  const res = await fetch(`${BASE}/charts/${symbol}_${tf}.json`, { cache: "no-store" });
  if (!res.ok) throw new Error(`chart for ${symbol} (${tf}) not found`);
  return res.json();
}

export async function fetchNews() {
  try {
    const res = await fetch(`${BASE}/news.json`, { cache: "no-store" });
    if (!res.ok) return null;
    return res.json();
  } catch {
    return null;
  }
}
