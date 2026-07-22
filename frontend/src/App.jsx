import React, { useEffect, useMemo, useState } from "react";
import { fetchScreener, fetchChart, fetchNews } from "./api.js";
import CriteriaPanel from "./components/CriteriaPanel.jsx";
import ScreenerTable from "./components/ScreenerTable.jsx";
import ResultsTable from "./components/ResultsTable.jsx";
import ChartView from "./components/ChartView.jsx";
import NewsPanel from "./components/NewsPanel.jsx";

const DEFAULT_CRITERIA = {
  threshold: 70,
  timeframe: "1wk", // "1d" | "1wk" | "1mo"
  emaFast: 50,
  emaSlow: 200,
  vpvrRows: 100,
  rsiPeriod: 14,
  // Fundamental filters (empty string = no filter)
  peMax: "",
  deMax: "",
  roeMin: "",
  roaMin: "",
  netProfitMin: "", // in $ billions
};

function fnum(v) {
  return typeof v === "number" && isFinite(v);
}
function passMax(val, bound) {
  if (bound === "" || bound == null) return true;
  if (!fnum(val)) return false;
  return val <= Number(bound);
}
function passMin(val, bound) {
  if (bound === "" || bound == null) return true;
  if (!fnum(val)) return false;
  return val >= Number(bound);
}

export default function App() {
  const [screener, setScreener] = useState(null);
  const [news, setNews] = useState(null);
  const [error, setError] = useState(null);
  const [criteria, setCriteria] = useState(DEFAULT_CRITERIA);
  const [selected, setSelected] = useState(null);
  const [chart, setChart] = useState(null);
  const [chartError, setChartError] = useState(null);

  useEffect(() => {
    fetchScreener().then(setScreener).catch((e) => setError(e.message));
    fetchNews().then(setNews).catch(() => {});
  }, []);

  const rows = useMemo(() => {
    if (!screener) return [];
    return screener.all.filter((r) => {
      if (r.drawdown_pct < criteria.threshold) return false;
      const f = r.fundamentals || {};
      const pe = f.pe && f.pe.current;
      const de = f.de && f.de.current;
      const roe = f.roe && f.roe.current;
      const roa = f.roa && f.roa.current;
      const np = f.net_profit && f.net_profit.current;
      if (!passMax(pe, criteria.peMax)) return false;
      if (!passMax(de, criteria.deMax)) return false;
      if (!passMin(roe, criteria.roeMin)) return false;
      if (!passMin(roa, criteria.roaMin)) return false;
      const npBound =
        criteria.netProfitMin === "" ? "" : Number(criteria.netProfitMin) * 1e9;
      if (!passMin(np, npBound)) return false;
      return true;
    });
  }, [screener, criteria]);

  useEffect(() => {
    if (!selected && rows.length) setSelected(rows[0].symbol);
  }, [rows, selected]);

  useEffect(() => {
    if (!selected) return;
    setChart(null);
    setChartError(null);
    fetchChart(selected, criteria.timeframe)
      .then(setChart)
      .catch((e) => setChartError(e.message));
  }, [selected, criteria.timeframe]);

  const pick = (sym) => {
    setSelected(sym);
  };

  if (error) return <div className="error">Error: {error}</div>;

  return (
    <div className="app">
      <aside className="sidebar">
        <h1>
          S&amp;P 500 Screener{" "}
          {screener && <span className="badge">{rows.length} matches</span>}
        </h1>
        <div className="meta">
          {screener
            ? `Generated ${screener.generated_at} · ${screener.interval} · scanned ${screener.count_total}`
            : "Loading screener..."}
        </div>
        <ScreenerTable rows={rows} selected={selected} onSelect={setSelected} />
        <NewsPanel news={news} />
      </aside>

      <main className="main">
        <CriteriaPanel criteria={criteria} onChange={setCriteria} />
        <div className="content">
          {chartError && <div className="error">Chart: {chartError}</div>}
          {chart ? (
            <ChartView data={chart} criteria={criteria} />
          ) : (
            !chartError && (
              <div className="meta">Select a stock to view chart…</div>
            )
          )}

          <div className="results-section">
            <div className="section-title">
              Screener Results ({rows.length}) — current &amp; 5-year average
            </div>
            <ResultsTable rows={rows} selected={selected} onSelect={pick} />
          </div>
        </div>
      </main>
    </div>
  );
}
