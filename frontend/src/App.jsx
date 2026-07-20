import React, { useEffect, useMemo, useState } from "react";
import { fetchScreener, fetchChart, fetchNews } from "./api.js";
import CriteriaPanel from "./components/CriteriaPanel.jsx";
import ScreenerTable from "./components/ScreenerTable.jsx";
import ChartView from "./components/ChartView.jsx";
import NewsPanel from "./components/NewsPanel.jsx";

const DEFAULT_CRITERIA = {
  threshold: 70,
  emaFast: 50,
  emaSlow: 200,
  vpvrRows: 100,
  rsiPeriod: 14,
};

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
    return screener.all.filter((r) => r.drawdown_pct >= criteria.threshold);
  }, [screener, criteria.threshold]);

  useEffect(() => {
    if (!selected && rows.length) setSelected(rows[0].symbol);
  }, [rows, selected]);

  useEffect(() => {
    if (!selected) return;
    setChart(null);
    setChartError(null);
    fetchChart(selected)
      .then(setChart)
      .catch((e) => setChartError(e.message));
  }, [selected]);

  if (error) return <div className="error">Error: {error}</div>;

  return (
    <div className="app">
      <aside className="sidebar">
        <h1>
          S&amp;P 500 Drawdown Screener{" "}
          {screener && (
            <span className="badge">{rows.length} matches</span>
          )}
        </h1>
        <div className="meta">
          {screener
            ? `Generated ${screener.generated_at} · ${screener.interval} · scanned ${screener.count_total}`
            : "Loading screener..."}
        </div>
        <ScreenerTable
          rows={rows}
          selected={selected}
          onSelect={setSelected}
        />
        <NewsPanel news={news} />
      </aside>

      <main className="main">
        <CriteriaPanel criteria={criteria} onChange={setCriteria} />
        {chartError && <div className="error">Chart: {chartError}</div>}
        {chart ? (
          <ChartView data={chart} criteria={criteria} />
        ) : (
          !chartError && <div className="meta">Select a stock to view chart…</div>
        )}
      </main>
    </div>
  );
}

