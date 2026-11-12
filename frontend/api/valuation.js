// Vercel Serverless Function: GET /api/valuation?symbol=AAPL
import { getValuationData } from "./_lib/valuationData.js";

export const config = { maxDuration: 30 };

export default async function handler(req, res) {
  try {
    const { symbol } = req.query || {};
    const data = await getValuationData(symbol);
    if (data.error) {
      res.status(data.error.startsWith("no data") ? 404 : 400).json(data);
      return;
    }
    res.setHeader("Cache-Control", "public, max-age=0, s-maxage=3600, stale-while-revalidate=86400");
    res.status(200).json(data);
  } catch (err) {
    res.status(500).json({ error: String(err?.message || err) });
  }
}

