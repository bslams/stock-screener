import React, { useMemo, useState } from "react";
import { CDC_ZONE_COLORS } from "../lib/indicators.js";

// Market overview (data/markets.json, written by jobs/markets.py): stock
// indices, then macro drivers (FX, yields, VIX, commodities, bitcoin,
// yield curve, breadth). Clicking a row opens it in the main chart, except the
// calculated rows (yield curve, breadth), which have no symbol to chart.

const CHANGE_COLUMNS = [
  { key: "d1_pct", label: "1D", pct: true },
  { key: "wow_pct", label: "1W", pct: true },
  { key: "mom_pct", label: "1M", pct: true },
  { key: "ytd_pct", label: "YTD", pct: true },
  { key: "yoy_pct", label: "1Y", pct: true },
];
const TREND_COLUMNS = [
  { key: "rsi", label: "RSI 14", num: true, title: "Daily RSI(14)" },
  { key: "vs_ema200_pct", label: "vs EMA200", pct: true, title: "Close vs daily EMA200" },
  { key: "cdc_zone", label: "CDC", title: "CDC Action Zone (daily EMA12/26)" },
];

const STOCK_COLUMNS = [
  { key: "country", label: "Country" },
  { key: "name", label: "Index" },
  { key: "close", label: "Close", num: true },
  ...CHANGE_COLUMNS,
  { key: "from_ath_pct", label: "From ATH", pct: true, title: "Below the all-time high close" },
  { key: "from_52w_high_pct", label: "From 52w high", pct: true },
  ...TREND_COLUMNS,
  { key: "pe", label: "P/E", num: true, title: "Holdings P/E of an ETF tracking this market" },
  { key: "pb", label: "P/BV", num: true },
  { key: "div_yield", label: "Div yield", num: true, suffix: "%" },
  { key: "valuation_date", label: "Valuation date", title: "Date of the ETF holdings snapshot behind P/E, P/BV and yield" },
  { key: "date", label: "Last bar" },
];

// Macro rows: changes are coloured like the market table (green up, red down);
// "When it rises" says what a rise usually means for stocks.
const MACRO_COLUMNS = [
  { key: "country", label: "Type" },
  { key: "name", label: "Indicator" },
  { key: "close", label: "Level", num: true },
  ...CHANGE_COLUMNS,
  { key: "from_52w_high_pct", label: "From 52w high", pct: true },
  ...TREND_COLUMNS,
  { key: "hint", label: "When it rises", title: "What a rise usually means for stocks", left: true },
  { key: "date", label: "Last bar" },
];

const VALUATION_KEYS = new Set(["pe", "pb", "div_yield"]);
const MUTED_KEYS = new Set(["date", "valuation_date", "hint"]);
const DASH = <span className="muted-col">–</span>;

function Pct({ v, unit }) {
  if (typeof v !== "number") return DASH;
  const sign = v > 0 ? "+" : "";
  const text = unit === "bp" ? `${sign}${v} bp` : unit === "pt" ? `${sign}${v.toFixed(1)} pt` : `${sign}${v.toFixed(2)}%`;
  const color = v > 0 ? "#2ea043" : v < 0 ? "var(--danger)" : "var(--muted)";
  return <span style={{ color, fontWeight: 600 }}>{text}</span>;
}

function fmtNum(v, suffix = "") {
  if (typeof v !== "number") return DASH;
  const d = Math.abs(v) >= 1000 ? 0 : 2;
  return v.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) + suffix;
}

function rsiColor(v) {
  if (typeof v !== "number") return undefined;
  if (v <= 30) return "#2ea043";
  if (v >= 70) return "var(--danger)";
  return undefined;
}

// Yields move in basis points: 4.90% -> 4.95% is +5 bp, not +1.02%; breadth
// (itself a %) moves in percentage points: 50% -> 55% is +5 pt.
const UNITS = new Set(["bp", "pt"]);
const unitKey = (col, row) =>
  UNITS.has(row.change_unit) && CHANGE_COLUMNS.some((c) => c.key === col.key)
    ? col.key.replace(/_pct$/, `_${row.change_unit}`) : null;

function Cell({ col, row }) {
  const v = row[col.key];
  if (col.key === "from_52w_high_pct" && row.derived) {
    // A spread / breadth % has no meaningful "% below the high": show the range.
    return typeof row.low_52w === "number"
      ? <span className="muted-col" title="52-week low – high">{fmtNum(row.low_52w, "%")} – {fmtNum(row.high_52w, "%")}</span>
      : DASH;
  }
  if (col.pct) {
    const uk = unitKey(col, row);
    return uk ? <Pct v={row[uk]} unit={row.change_unit} /> : <Pct v={v} />;
  }
  if (col.key === "rsi") return <span style={{ color: rsiColor(v), fontWeight: rsiColor(v) ? 600 : undefined }}>{fmtNum(v)}</span>;
  if (col.key === "close" && UNITS.has(row.change_unit)) {
    const inverted = row.key === "curve" && typeof v === "number" && v < 0;
    return <span style={inverted ? { color: "var(--danger)", fontWeight: 600 } : undefined}>{fmtNum(v, "%")}</span>;
  }
  if (col.num) return fmtNum(v, col.suffix);
  if (col.key === "cdc_zone") {
    if (!v) return DASH;
    return (
      <span title={`CDC zone: ${v}`} style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
        <span style={{ width: 9, height: 9, borderRadius: 2, background: CDC_ZONE_COLORS[v] || CDC_ZONE_COLORS.neutral }} />
        {v}
      </span>
    );
  }
  if (col.key === "name") return <span title={nameTitle(row)}>{v}</span>;
  return v ?? DASH;
}

// The chart can differ from the index (SET: no daily history on Yahoo).
const chartOf = (r) => r.chart_symbol || r.symbol;

const DERIVED_TITLES = {
  curve: "US 10-year Treasury yield minus the 3-month T-bill yield (^TNX − ^IRX). Below 0 = inverted",
  breadth: "Share of S&P 500 stocks whose close is above their own 200-day average",
};

function nameTitle(r) {
  if (r.derived) return `${DERIVED_TITLES[r.key] || r.name} · calculated, so no chart`;
  if (chartOf(r) !== r.symbol) return `${r.symbol} — chart shows ${chartOf(r)} (Yahoo has no daily ${r.name} history)`;
  if (r.proxy) return `${r.symbol} — ETF used because Yahoo has no daily index history`;
  return r.symbol;
}

function cellTitle(c, r) {
  if (VALUATION_KEYS.has(c.key)) return r.valuation ? `${r.valuation.source}, ${r.valuation.date}` : undefined;
  if (c.key === "vs_ema200_pct" && r.ma_basis) return `vs ${r.ma_basis}`;
  if (unitKey(c, r) === c.key.replace(/_pct$/, "_bp") && typeof r[c.key] === "number") return `${r[c.key] > 0 ? "+" : ""}${r[c.key].toFixed(2)}% of the yield`;
  if (r[c.key] == null && r.saved_days != null) {
    return `Builds up from daily ${r.name} closes saved since ${r.history_start} (${r.saved_days} day${r.saved_days === 1 ? "" : "s"} so far)`;
  }
  return undefined;
}

function cellClass(c) {
  if (c.num || c.pct) return "num";
  return MUTED_KEYS.has(c.key) ? "muted-col" : undefined;
}

function MarketTable({ rows, columns, selected, onSelect }) {
  const [sort, setSort] = useState({ key: null, dir: -1 });

  const sorted = useMemo(() => {
    if (!sort.key) return rows; // default: registry order (Thailand first)
    // bp rows sort by their % change too, so the order stays comparable.
    return [...rows].sort((a, b) => {
      const av = a[sort.key];
      const bv = b[sort.key];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      return av < bv ? -sort.dir : av > bv ? sort.dir : 0;
    });
  }, [rows, sort]);

  const toggleSort = (key) =>
    setSort((s) => (s.key === key ? (s.dir === -1 ? { key, dir: 1 } : { key: null, dir: -1 }) : { key, dir: -1 }));
  const arrow = (key) => (sort.key === key ? (sort.dir === -1 ? " ▼" : " ▲") : "");

  return (
    <table style={{ borderCollapse: "collapse" }}>
      <thead>
        <tr>
          {columns.map((c) => (
            <th key={c.key} title={c.title} onClick={() => toggleSort(c.key)} style={{ cursor: "pointer" }}>
              {c.label}{arrow(c.key)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {sorted.map((r) => (
          <tr
            key={r.key}
            className={chartOf(r) && chartOf(r) === selected ? "active" : ""}
            onClick={() => onSelect && chartOf(r) && onSelect(chartOf(r))}
            style={{ ...(r.error ? { opacity: 0.5 } : {}), ...(chartOf(r) ? {} : { cursor: "default" }) }}
            title={r.error ? `${r.country}: ${r.error}` : r.derived ? "Calculated indicator (no chart)" : undefined}
          >
            {columns.map((c) => (
              <td
                key={c.key}
                className={cellClass(c)}
                title={cellTitle(c, r)}
                style={c.left ? { textAlign: "left", whiteSpace: "nowrap" } : undefined}
              >
                <Cell col={c} row={r} />
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const sectionTitle = {
  padding: "10px 10px 4px",
  fontWeight: 600,
  fontSize: 13,
  borderTop: "1px solid var(--border)",
};

export default function MarketsPanel({ markets, selected, onSelect }) {
  const { stocks, macro } = useMemo(() => {
    const out = (markets?.markets || []).map((m) => ({
      ...m,
      pe: m.valuation?.pe ?? null,
      pb: m.valuation?.pb ?? null,
      div_yield: m.valuation?.div_yield ?? null,
      valuation_date: m.valuation?.date ?? null,
    }));
    return { stocks: out.filter((m) => m.group !== "macro"), macro: out.filter((m) => m.group === "macro") };
  }, [markets]);

  if (!markets) {
    return <div className="meta" style={{ padding: 10 }}>Market data not available yet (run <code>python -m jobs.markets</code>).</div>;
  }

  const sources = stocks
    .filter((r) => r.valuation?.source)
    .map((r) => `${r.country} ${r.valuation.source}`)
    .join(" · ");

  return (
    <div className="performance-panel">
      <div className="meta" style={{ padding: "4px 10px" }} title={`Valuation ETFs: ${sources}`}>
        {stocks.length} markets + {macro.length} macro indicators · updated {markets.generated_at} · click a row to
        chart it · P/E, P/BV and yield are an ETF's holdings (hover a value for the ETF).
      </div>
      <div className="screener-table markets-table" style={{ overflow: "auto", flex: "1 1 auto" }}>
        <MarketTable rows={stocks} columns={STOCK_COLUMNS} selected={selected} onSelect={onSelect} />
        {macro.length > 0 && (
          <>
            <div style={sectionTitle}>
              Macro <span className="muted" style={{ fontWeight: 400 }}>· currency, rates, fear, commodities, crypto
                and market breadth that move Asian stocks; green = up, red = down, see "When it rises" for what that
                means; bp = 0.01%, pt = percentage point</span>
            </div>
            <MarketTable rows={macro} columns={MACRO_COLUMNS} selected={selected} onSelect={onSelect} />
          </>
        )}
      </div>
    </div>
  );
}
