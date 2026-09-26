import React, { useEffect, useMemo, useState } from "react";
import { fetchScreener, fetchChart, fetchNews } from "./api.js";
import { useResizer, useVerticalResizer } from "./hooks/useResizer.js";
import CriteriaPanel from "./components/CriteriaPanel.jsx";
import ScreenerTable from "./components/ScreenerTable.jsx";
import ResultsTable from "./components/ResultsTable.jsx";
import ChartView from "./components/ChartView.jsx";
import BacktestPanel from "./components/BacktestPanel.jsx";
import NewsPanel from "./components/NewsPanel.jsx";
import PerformancePanel from "./components/PerformancePanel.jsx";

const DEFAULT_CRITERIA = {
  threshold: 70,
  timeframe: "1wk", // "1d" | "1wk" | "1mo"
  emaFast: 50,
  emaSlow: 200,
  vpvrRows: 100,
  rsiPeriod: 14,
  cdcActionZone: false, // colors candles by CDC Action Zone (EMA12/26) zone
  // Fundamental filters (empty string = no filter)
  peMax: "",
  deMax: "",
  roeMin: "",
  roaMin: "",
  netProfitMin: "", // in $ billions
  // Search filter
  search: "",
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
function matchesSearch(row, searchTerm) {
  if (!searchTerm) return true;
  const term = searchTerm.toLowerCase();
  const symbol = (row.symbol || "").toLowerCase();
  const name = (row.name || "").toLowerCase();
  const sector = (row.sector || "").toLowerCase();
  return symbol.includes(term) || name.includes(term) || sector.includes(term);
}

export default function App() {
  const [screener, setScreener] = useState(null);
  const [news, setNews] = useState(null);
  const [error, setError] = useState(null);
  const [criteria, setCriteria] = useState(DEFAULT_CRITERIA);
  const [selected, setSelected] = useState(null);
  const [chart, setChart] = useState(null);
  const [chartError, setChartError] = useState(null);
  const [bottomTab, setBottomTab] = useState("results"); // "results" | "performance"

  // Horizontal resizer (sidebar width)
  const sidebarResizer = useResizer(770, 250, null);

  // Detect small screens so inline px width doesn't break CSS media queries
  const [isMobile, setIsMobile] = useState(
    typeof window !== "undefined" && window.matchMedia("(max-width: 768px)").matches
  );

  useEffect(() => {
    if (typeof window === "undefined") return;
    const m = window.matchMedia("(max-width: 768px)");
    const onChange = (e) => setIsMobile(e.matches);

    if (m.addEventListener) {
      m.addEventListener("change", onChange);
      return () => m.removeEventListener("change", onChange);
    } else {
      m.addListener(onChange);
      return () => m.removeListener(onChange);
    }
  }, []);

  // Vertical resizer (chart height)
  const chartResizer = useVerticalResizer("60%", 150);

  // Vertical resizer (screener table vs news panel in sidebar)
  const sidebarTableResizer = useVerticalResizer("20%", 100);

  useEffect(() => {
    fetchScreener().then(setScreener).catch((e) => setError(e.message));
    fetchNews().then(setNews).catch(() => {});
  }, []);

  // Full S&P 500 ticker list (unfiltered) for the basket backtest.
  const universeSymbols = useMemo(
    () => (screener?.all || []).map((r) => r.symbol).filter(Boolean),
    [screener]
  );

  const rows = useMemo(() => {
    if (!screener) return [];
    return screener.all.filter((r) => {
      if (!matchesSearch(r, criteria.search)) return false;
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

  const matchSymbols = useMemo(() => new Set(rows.map((r) => r.symbol)), [rows]);

  useEffect(() => {
    if (!selected && rows.length) setSelected(rows[0].symbol);
  }, [rows, selected]);

  useEffect(() => {
    if (!selected) return;
    setChart(null);
    setChartError(null);
    fetchChart(selected, criteria.timeframe)
      .then((c) => {
        // The on-demand chart API only returns price candles; stock name,
        // drawdown stats, and fundamentals already live in screener.json
        // (loaded once for the whole table), so merge them in here.
        const row = screener?.all?.find((r) => r.symbol === selected);
        setChart({
          ...c,
          name: row?.name || c.symbol,
          stats: {
            peak: row?.peak,
            peak_date: row?.peak_date,
            current: row?.current,
            drawdown_pct: row?.drawdown_pct,
            dilution_date: row?.dilution_date,
          },
          fundamentals: row?.fundamentals || {},
        });
      })
      .catch((e) => setChartError(e.message));
  }, [selected, criteria.timeframe, screener]);

  const pick = (sym) => {
    setSelected(sym);
  };

  if (error) return <div className="error">Error: {error}</div>;

  // Use full-width sidebar on small screens so media queries can take effect
  const sidebarFlexBasis = isMobile ? "100%" : `${sidebarResizer.size}px`;

  return (
    <div className="app">
      <aside
        className="sidebar"
        style={{
          flex: `0 0 ${sidebarFlexBasis}`,
          borderRightColor: sidebarResizer.isDragging ? "var(--accent)" : "var(--border)",
          cursor: isMobile ? "default" : undefined,
        }}
        ref={sidebarResizer.elementRef}
      >
        <h1>
          S&amp;P 500 Screener{" "}
          {screener && <span className="badge">{rows.length} matches</span>}
        </h1>
        <div className="meta">
          {screener
            ? `Generated ${screener.generated_at} · ${screener.interval} · scanned ${screener.count_total}`
            : "Loading screener..."}
        </div>

        {/* ScreenerTable with vertical resize */}
        <div
          style={{
            flex: `0 0 ${sidebarTableResizer.size}`,
            overflow: "hidden",
            display: "flex",
            flexDirection: "column",
          }}
          ref={sidebarTableResizer.elementRef}
        >
          <ScreenerTable rows={rows} selected={selected} onSelect={setSelected} />
        </div>

        {/* Vertical divider for screener/news resize */}
        <div
          style={{
            flex: "0 0 3px",
            background: "var(--border)",
            cursor: "row-resize",
            transition: sidebarTableResizer.isDragging ? "none" : "background 0.2s",
            backgroundColor: sidebarTableResizer.isDragging ? "var(--accent)" : "var(--border)",
          }}
          onMouseDown={sidebarTableResizer.onMouseDown}
        />

        {/* NewsPanel fills remaining space */}
        <div style={{ flex: "1 1 auto", overflow: "hidden" }}>
          <NewsPanel news={news} />
        </div>
      </aside>

      {/* Horizontal divider for sidebar resize */}
      <div
        style={{
          flex: "0 0 4px",
          background: "var(--border)",
          cursor: isMobile ? "default" : "col-resize",
          transition: sidebarResizer.isDragging ? "none" : "background 0.2s",
          backgroundColor: sidebarResizer.isDragging ? "var(--accent)" : "var(--border)",
        }}
        onMouseDown={isMobile ? undefined : sidebarResizer.onMouseDown}
      />

      <main className="main">
        <CriteriaPanel criteria={criteria} onChange={setCriteria} />
        <div className="content">
          {chartError && <div className="error">Chart: {chartError}</div>}
          <div
            className="charts"
            style={{ flex: `0 0 ${chartResizer.size}`, overflow: "hidden" }}
            ref={chartResizer.elementRef}
          >
            {chart ? (
              <ChartView data={chart} criteria={criteria} />
            ) : (
              !chartError && (
                <div className="meta">Select a stock to view chart…</div>
              )
            )}
          </div>

          {/* Vertical divider for chart/results resize */}
          <div
            style={{
              flex: "0 0 4px",
              background: "var(--border)",
              cursor: "row-resize",
              transition: chartResizer.isDragging ? "none" : "background 0.2s",
              backgroundColor: chartResizer.isDragging ? "var(--accent)" : "var(--border)",
            }}
            onMouseDown={chartResizer.onMouseDown}
          />

          <BacktestPanel symbol={selected} universe={universeSymbols} />

          <div className="results-section" style={{ flex: "1 1 auto", overflow: "hidden" }}>
            <div className="tabs">
              <button
                className={`tabbtn${bottomTab === "results" ? " active" : ""}`}
                onClick={() => setBottomTab("results")}
              >
                Screener Results ({rows.length})
              </button>
              <button
                className={`tabbtn${bottomTab === "performance" ? " active" : ""}`}
                onClick={() => setBottomTab("performance")}
              >
                Performance / Movers
              </button>
            </div>
            {bottomTab === "results" ? (
              <>
                <div className="section-title">
                  Screener Results ({rows.length}) — current &amp; 5-year average
                </div>
                <ResultsTable rows={rows} selected={selected} onSelect={pick} />
              </>
            ) : (
              <PerformancePanel
                universe={screener?.all || []}
                matchSymbols={matchSymbols}
                selected={selected}
                onSelect={pick}
              />
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
