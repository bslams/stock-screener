import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { readFileSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

// The dev middleware below runs the same serverless code as Vercel, which
// reads UPSTASH_REDIS_REST_* from process.env. Vite only exposes VITE_*
// variables, so load the repo-root .env into process.env explicitly (without
// overriding anything already set in the real environment).
function loadRootEnv() {
  const file = resolve(dirname(fileURLToPath(import.meta.url)), "../.env");
  let raw;
  try {
    raw = readFileSync(file, "utf-8");
  } catch {
    return;
  }
  for (const line of raw.split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$/);
    if (!m || line.trim().startsWith("#")) continue;
    const [, key, value] = m;
    if (process.env[key] === undefined) {
      process.env[key] = value.replace(/^(['"])(.*)\1$/, "$2");
    }
  }
}
loadRootEnv();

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

      server.middlewares.use("/api/valuation", async (req, res) => {
        try {
          const { getValuationData } = await import("./api/_lib/valuationData.js");
          const url = new URL(req.url, "http://localhost");
          const data = await getValuationData(url.searchParams.get("symbol"));
          res.setHeader("Content-Type", "application/json");
          res.statusCode = data.error ? (data.error.startsWith("no data") ? 404 : 400) : 200;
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

