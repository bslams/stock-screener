// Vercel Serverless Function: GET /api/performance?from=YYYY-MM-DD
// `from` is optional and adds a "custom" comparison period alongside the
// fixed ones (prev day/week/month/year, YTD, 3y, 5y...).
import { getPerformanceData } from "./_lib/performanceData.js";

// Loading the full universe dataset out of Redis on a cold instance takes a
// few seconds; give it the same headroom as /api/chart.
export const config = { maxDuration: 30 };

export default async function handler(req, res) {
  try {
    const { from } = req.query || {};
    const data = await getPerformanceData(from);
    if (data.error) {
      const status = data.error.startsWith("performance dataset not found") ? 404 : 400;
      res.status(status).json(data);
      return;
    }
    res.setHeader(
      "Cache-Control",
      "public, max-age=0, s-maxage=300, stale-while-revalidate=3600"
    );
    res.status(200).json(data);
  } catch (err) {
    res.status(500).json({ error: String(err?.message || err) });
  }
}
