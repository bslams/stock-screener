import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Lets `npm run dev` serve /api/chart and /api/performance locally
// (mirroring the Vercel serverless functions in api/) without needing the
// `vercel dev` CLI.
function apiDevMiddleware() {
  return {
    name: "api-dev-middleware",
    configureServer(server) {
      server.middlewares.use("/api/performance", async (req, res) => {
        try {
          const { getPerformanceData } = await import("./api/_lib/performanceData.js");
          const url = new URL(req.url, "http://localhost");
          const data = await getPerformanceData(url.searchParams.get("from"));
          res.setHeader("Content-Type", "application/json");
          res.statusCode = data.error
            ? data.error.startsWith("performance dataset not found")
              ? 404
              : 400
            : 200;
          res.end(JSON.stringify(data));
        } catch (err) {
          res.statusCode = 500;
          res.setHeader("Content-Type", "application/json");
          res.end(JSON.stringify({ error: String(err?.message || err) }));
        }
      });

      server.middlewares.use("/api/chart", async (req, res) => {
        try {
          const { getChartData } = await import("./api/_lib/chartData.js");
          const url = new URL(req.url, "http://localhost");
          const symbol = url.searchParams.get("symbol");
          const tf = url.searchParams.get("tf") || "1wk";
          const chart = await getChartData(symbol, tf);
          res.setHeader("Content-Type", "application/json");
          res.statusCode = chart.error ? (chart.error.startsWith("no data") ? 404 : 400) : 200;
          res.end(JSON.stringify(chart));
        } catch (err) {
          res.statusCode = 500;
          res.setHeader("Content-Type", "application/json");
          res.end(JSON.stringify({ error: String(err?.message || err) }));
        }
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), apiDevMiddleware()],
  base: "./",
  server: { port: 5173, open: true },
});

