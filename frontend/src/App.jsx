import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchScreener, fetchChart, fetchNews, fetchMarkets, fetchMarketValuation } from "./api.js";
import CriteriaPanel, { FILTER_KEYS } from "./components/CriteriaPanel.jsx";
import ResultsTable from "./components/ResultsTable.jsx";
import ChartView from "./components/ChartView.jsx";
import BacktestPanel from "./components/BacktestPanel.jsx";
import NewsPanel from "./components/NewsPanel.jsx";
import PerformancePanel from "./components/PerformancePanel.jsx";
import MarketsPanel from "./components/MarketsPanel.jsx";

const DEFAULT_CRITERIA = {
  threshold: 70,
  timeframe: "1wk", // "1d" | "1wk" | "1mo"
  emaFast: 50,
  emaSlow: 200,
  vpvrRows: 100,
  vpvr: true, // volume profile bars on the right of the price chart
  rsiPeriod: 14,
  cdcActionZone: false, // colors candles by CDC Action Zone (EMA12/26) zone
  statementMarkers: true, // Q / FY icons on the price chart at statement dates
  // Fundamental filters (empty string = no filter)
  peMax: "",
  deMax: "",
  roeMin: "",
  roaMin: "",
  netProfitMin: "", // in $ billions
  search: "",
};

const CRITERIA_KEY = "criteria_v1";
const LAST_SYMBOL_KEY = "last_symbol_v1";

const TABS = [
  { key: "backtest", label: "Backtest" },
  { key: "movers", label: "Movers" },
  { key: "markets", label: "Markets" },
  { key: "news", label: "News" },
  { key: "table", label: "Full table" },
];

// Bottom nav on phones: jump to the chart / stock list, or open a panel tab.
const MOBILE_NAV = [
  { key: "chart", label: "Chart" },
  { key: "stocks", label: "Stocks" },
  { key: "backtest", label: "Backtest" },
  { key: "movers", label: "Movers" },
  { key: "markets", label: "Markets" },
  { key: "news", label: "News" },
  { key: "table", label: "Table" },
];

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
  return (
    (row.symbol || "").toLowerCase().includes(term) ||
    (row.name || "").toLowerCase().includes(term) ||
    (row.sector || "").toLowerCase().includes(term)
  );
}

function load(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw == null ? fallback : JSON.parse(raw);
  } catch {
    return fallback;
  }
}
function save(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch {}
}

// Drag-to-resize a panel dimension (persisted). `invert` makes dragging
// left/up grow the panel (for panels anchored right/bottom).
function useDragSize(storageKey, initial, { min, max, axis = "x", invert = false }) {
  const [size, setSize] = useState(() => {
    const v = load(storageKey, initial);
    return typeof v === "number" ? v : initial;
  });
  const [dragging, setDragging] = useState(false);
  useEffect(() => save(storageKey, size), [storageKey, size]);

  const onMouseDown = useCallback((e) => {
    e.preventDefault();
    const start = axis === "x" ? e.clientX : e.clientY;
    const s0 = size;
    setDragging(true);
    const move = (ev) => {
      const d = (axis === "x" ? ev.clientX : ev.clientY) - start;
      const lim = typeof max === "function" ? max() : max;
      setSize(Math.min(lim, Math.max(min, s0 + (invert ? -d : d))));
    };
    const up = () => {
      setDragging(false);
      document.removeEventListener("mousemove", move);
      document.removeEventListener("mouseup", up);
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
    };
    document.body.style.cursor = axis === "x" ? "col-resize" : "row-resize";
    document.body.style.userSelect = "none";
    document.addEventListener("mousemove", move);
    document.addEventListener("mouseup", up);
  }, [axis, invert, max, min, size]);

  return [size, onMouseDown, dragging, setSize];
}

function useMediaQuery(q) {
  const [m, setM] = useState(() => typeof window !== "undefined" && window.matchMedia(q).matches);
  useEffect(() => {
    const mq = window.matchMedia(q);
    const on = (e) => setM(e.matches);
    mq.addEventListener ? mq.addEventListener("change", on) : mq.addListener(on);
    return () => (mq.removeEventListener ? mq.removeEventListener("change", on) : mq.removeListener(on));
  }, [q]);
  return m;
}

export default function App() {
  const [screener, setScreener] = useState(null);
  const [news, setNews] = useState(null);
  const [error, setError] = useState(null);
  const [criteria, setCriteria] = useState(() => ({ ...DEFAULT_CRITERIA, ...load(CRITERIA_KEY, {}), search: "" }));
  const [selected, setSelected] = useState(() => load(LAST_SYMBOL_KEY, null));
  // undefined = still loading, null = not available.
  const [markets, setMarkets] = useState(undefined);
  const [marketValuation, setMarketValuation] = useState(null);
  const [rawChart, setRawChart] = useState(null);
  const [chartLoading, setChartLoading] = useState(false);
  const [chartError, setChartError] = useState(null);

  // Phones in landscape are wider than 900px but very short — treat them as narrow too.
  const narrow = useMediaQuery("(max-width: 900px), (max-height: 500px) and (pointer: coarse)");
  // Filters open as a drop-down over the chart (closed on every visit) so the
  // chart keeps the full width; Esc closes them.
  const [filtersOpen, setFiltersOpen] = useState(false);
  useEffect(() => {
    if (!filtersOpen) return;
    const onKey = (e) => e.key === "Escape" && setFiltersOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [filtersOpen]);

  const [tab, setTab] = useState(() => load("bottom_tab_v1", "backtest"));
  // Desktop: the tabs start collapsed to their tab bar so the chart gets the height.
  const [bottomCollapsed, setBottomCollapsed] = useState(() => load("bottom_collapsed_v2", true));
  useEffect(() => save("bottom_tab_v1", tab), [tab]);
  useEffect(() => save("bottom_collapsed_v2", bottomCollapsed), [bottomCollapsed]);

  const centerRef = useRef(null);
  // Mobile: sections the always-visible bottom nav scrolls to.
  const chartRef = useRef(null);
  const resultsRef = useRef(null);
  const panelRef = useRef(null);
  const panelOpen = narrow || !bottomCollapsed;
  const goTo = useCallback((key) => {
    const target = key === "chart" ? chartRef : key === "stocks" ? resultsRef : panelRef;
    if (key !== "chart" && key !== "stocks") { setTab(key); setBottomCollapsed(false); }
    // Wait a frame so a newly shown tab body is laid out before scrolling.
    requestAnimationFrame(() => target.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
  }, []);
  const [resultsW, onResultsDrag, resultsDragging] = useDragSize("results_width_v1", 380, {
    min: 260, max: () => Math.max(320, window.innerWidth * 0.5), axis: "x", invert: true,
  });
  const [bottomH, onBottomDrag, bottomDragging] = useDragSize("bottom_height_v1", 280, {
    min: 120, max: () => Math.max(200, (centerRef.current?.clientHeight || 800) - 220), axis: "y", invert: true,
  });

  // Persist criteria (minus the transient search) and the last symbol.
  useEffect(() => {
    const { search, ...rest } = criteria;
    save(CRITERIA_KEY, rest);
  }, [criteria]);
  useEffect(() => { if (selected) save(LAST_SYMBOL_KEY, selected); }, [selected]);

  useEffect(() => {
    fetchScreener().then(setScreener).catch((e) => setError(e.message));
    fetchNews().then(setNews).catch(() => {});
    fetchMarkets().then(setMarkets);
    fetchMarketValuation().then(setMarketValuation);
  }, []);

  const marketBySymbol = useMemo(
    () => new Map((markets?.markets || []).map((m) => [m.chart_symbol || m.symbol, m])),
    [markets]
  );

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
      if (!passMax(f.pe?.current, criteria.peMax)) return false;
      if (!passMax(f.de?.current, criteria.deMax)) return false;
      if (!passMin(f.roe?.current, criteria.roeMin)) return false;
      if (!passMin(f.roa?.current, criteria.roaMin)) return false;
      const npBound = criteria.netProfitMin === "" ? "" : Number(criteria.netProfitMin) * 1e9;
      if (!passMin(f.net_profit?.current, npBound)) return false;
      return true;
    });
  }, [screener, criteria]);

  const matchSymbols = useMemo(() => new Set(rows.map((r) => r.symbol)), [rows]);
  const activeFilters = FILTER_KEYS.filter((k) => String(criteria[k]) !== String(DEFAULT_CRITERIA[k])).length;

  // Default to the first match if nothing (valid) is selected.
  // (An index from the Markets tab is a valid selection too.)
  useEffect(() => {
    if (!screener || markets === undefined) return;
    const exists = selected && (screener.all.some((r) => r.symbol === selected) || marketBySymbol.has(selected));
    if (!exists && rows.length) setSelected(rows[0].symbol);
  }, [rows, selected, screener, markets, marketBySymbol]);

  // Load chart; keep the previous chart visible (dimmed) while loading.
  useEffect(() => {
    if (!selected) return;
    let cancelled = false;
    setChartLoading(true);
    setChartError(null);
    fetchChart(selected, criteria.timeframe)
      .then((c) => !cancelled && setRawChart(c))
      .catch((e) => !cancelled && setChartError(e.message))
      .finally(() => !cancelled && setChartLoading(false));
    return () => { cancelled = true; };
  }, [selected, criteria.timeframe]);

  // Name, drawdown stats and fundamentals come from screener.json (stocks)
  // or markets.json (indices, which carry a valuation history instead).
  const chart = useMemo(() => {
    if (!rawChart) return null;
    const m = marketBySymbol.get(rawChart.symbol);
    if (m) {
      return {
        ...rawChart,
        // When the chart is a stand-in (e.g. SET -> SET50 ETF) the index's own
        // drawdown would not match the candles, so it is left out.
        name: rawChart.symbol === m.symbol
          ? `${m.country} · ${m.name}`
          : `${m.country} · ${m.name} — chart: ${rawChart.symbol}${m.chart_note ? ` (${m.chart_note})` : ""}`,
        // "x% from peak" means nothing for VIX, a yield or a currency.
        stats: rawChart.symbol === m.symbol && m.group !== "macro" ? {
          peak: m.ath,
          peak_date: m.ath_date,
          drawdown_pct: typeof m.from_ath_pct === "number" ? Math.round(-m.from_ath_pct * 10) / 10 : undefined,
        } : {},
        fundamentals: {},
        market: {
          valuation: m.valuation || null,
          history: marketValuation?.[m.key] || [],
          macro: m.group === "macro",
          hint: m.hint || null,
        },
      };
    }
    const row = screener?.all?.find((r) => r.symbol === rawChart.symbol);
    return {
      ...rawChart,
      name: row?.name || rawChart.symbol,
      stats: {
        peak: row?.peak,
        peak_date: row?.peak_date,
        current: row?.current,
        drawdown_pct: row?.drawdown_pct,
        dilution_date: row?.dilution_date,
      },
      fundamentals: row?.fundamentals || {},
    };
  }, [rawChart, screener, marketBySymbol, marketValuation]);

  const patchCriteria = useCallback((patch) => setCriteria((c) => ({ ...c, ...patch })), []);

  if (error) return <div className="error">Error: {error}</div>;

  const filters = (
    <CriteriaPanel
      criteria={criteria}
      defaults={DEFAULT_CRITERIA}
      onChange={setCriteria}
      matchCount={rows.length}
      onClose={() => setFiltersOpen(false)}
    />
  );

  return (
    <div className="layout">
      {/* ---------------- top bar ---------------- */}
      <header className="topbar">
        <button
          type="button"
          className={`btn-ghost${filtersOpen ? " on" : ""}`}
          onClick={() => setFiltersOpen((v) => !v)}
          aria-expanded={filtersOpen}
          title="Show / hide filters"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M3 5h18l-7 8v6l-4 2v-8z" />
          </svg>
          Filters{activeFilters ? <span className="dot-count">{activeFilters}</span> : null}
        </button>

        <h1>S&amp;P 500 Screener</h1>
        {screener && <span className="badge">{rows.length} matches</span>}

        <div className="topbar-search">
          <input
            type="search"
            placeholder="Search symbol, name or sector…"
            value={criteria.search}
            onChange={(e) => patchCriteria({ search: e.target.value })}
            aria-label="Search"
          />
        </div>

        <span className="topbar-meta" title="Screener data timestamp">
          {screener
            ? `Data as of ${screener.generated_at} · ${screener.interval} · ${screener.count_total} scanned`
            : "Loading screener…"}
        </span>
      </header>

      {/* ---------------- workspace ---------------- */}
      <div className={`workspace${narrow ? " narrow" : ""}`}>
        {filtersOpen && (
          <>
            <div className="drawer-backdrop" onClick={() => setFiltersOpen(false)} />
            <aside className="filters-drawer" aria-label="Filters">{filters}</aside>
          </>
        )}

        <main className="center" ref={centerRef}>
          <section className="chart-area" ref={chartRef}>
            {chartError && <div className="error">Chart: {chartError}</div>}
            {chart ? (
              <ChartView
                data={chart}
                criteria={criteria}
                loading={chartLoading}
                onTimeframeChange={(tf) => patchCriteria({ timeframe: tf })}
                onCriteriaChange={patchCriteria}
              />
            ) : (
              !chartError && <div className="empty">{chartLoading ? "Loading chart…" : "Select a stock to view its chart"}</div>
            )}
          </section>

          {!bottomCollapsed && !narrow && (
            <div
              className={`h-divider${bottomDragging ? " active" : ""}`}
              role="separator"
              aria-orientation="horizontal"
              onMouseDown={onBottomDrag}
            />
          )}

          <section
            ref={panelRef}
            className={`bottom-panel${panelOpen ? "" : " collapsed"}`}
            style={{ "--bottom-h": `${bottomH}px` }}
          >
            {narrow && (
              <div className="section-title">{TABS.find((t) => t.key === tab)?.label}</div>
            )}
            {!narrow && <div className="tabs">
              {TABS.map((t) => (
                <button
                  key={t.key}
                  type="button"
                  className={`tabbtn${tab === t.key && !bottomCollapsed ? " active" : ""}`}
                  onClick={() => {
                    if (tab === t.key) setBottomCollapsed((v) => !v);
                    else { setTab(t.key); setBottomCollapsed(false); }
                  }}
                >
                  {t.label}
                </button>
              ))}
              <span style={{ flex: 1 }} />
              <button
                type="button"
                className="icon-btn"
                title={bottomCollapsed ? "Expand panel" : "Collapse panel"}
                aria-label={bottomCollapsed ? "Expand panel" : "Collapse panel"}
                onClick={() => setBottomCollapsed((v) => !v)}
                style={{ margin: "0 8px" }}
              >
                {bottomCollapsed ? "▴" : "▾"}
              </button>
            </div>}
            {panelOpen && (
              <div className="tab-body">
                {tab === "backtest" && <BacktestPanel symbol={selected} universe={universeSymbols} />}
                {tab === "movers" && (
                  <PerformancePanel
                    universe={screener?.all || []}
                    matchSymbols={matchSymbols}
                    selected={selected}
                    onSelect={setSelected}
                  />
                )}
                {tab === "markets" && (
                  <MarketsPanel markets={markets} selected={selected} onSelect={setSelected} />
                )}
                {tab === "news" && <NewsPanel news={news} />}
                {tab === "table" && <ResultsTable rows={rows} selected={selected} onSelect={setSelected} />}
              </div>
            )}
          </section>
        </main>

        {!narrow && (
          <div
            className={`v-divider${resultsDragging ? " active" : ""}`}
            role="separator"
            aria-orientation="vertical"
            onMouseDown={onResultsDrag}
          />
        )}

        <aside className="results-col" ref={resultsRef} style={{ "--results-w": `${resultsW}px` }}>
          <div className="section-title">
            Results <span className="badge">{rows.length}</span>
            <span className="hint">↑ ↓ to browse</span>
          </div>
          <ResultsTable rows={rows} selected={selected} onSelect={setSelected} compact keyboardNav />
        </aside>
      </div>

      {/* Mobile: always-visible section nav (the tabs are otherwise far below the fold). */}
      {narrow && (
        <nav className="mobile-nav" aria-label="Sections">
          {MOBILE_NAV.map((t) => (
            <button
              key={t.key}
              type="button"
              className={`mobile-nav-btn${t.key === tab ? " active" : ""}`}
              onClick={() => goTo(t.key)}
            >
              {t.label}
            </button>
          ))}
        </nav>
      )}
    </div>
  );
}

