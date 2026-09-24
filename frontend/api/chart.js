// Vercel Serverless Function: GET /api/chart?symbol=AAPL&tf=1d
import { getChartData } from "./_lib/chartData.js";

// Week/Month requests fetch several thousand rows from Yahoo, which can be
// slow enough to hit the platform's default function timeout (surfaced to
// the browser as an opaque "Failed to fetch" instead of a JSON error).
// Give ourselves real headroom -- well within the Hobby plan's cap.
export const config = { maxDuration: 30 };

export default async function handler(req, res) {
  try {
    const { symbol, tf } = req.query || {};
    const chart = await getChartData(symbol, tf || "1wk");
    if (chart.error) {
      const status = chart.error.startsWith("no data") ? 404 : 400;
      res.status(status).json(chart);
      return;
    }
    // Edge/CDN caching on top of the Redis cache: short browser TTL, longer
    // stale-while-revalidate so Vercel's CDN can serve instantly and
    // refresh in the background.
    res.setHeader(
      "Cache-Control",
      "public, max-age=0, s-maxage=300, stale-while-revalidate=3600"
    );
    res.status(200).json(chart);
  } catch (err) {
    res.status(500).json({ error: String(err?.message || err) });
  }
}
