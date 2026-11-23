import React, { useMemo, useState } from "react";
import { CDC_ZONE_COLORS } from "../lib/indicators.js";

// Asian market index overview (data/markets.json, written by jobs/markets.py).
// Clicking a row opens that index in the main chart.

const COLUMNS = [
  { key: "country", label: "Country" },
  { key: "name", label: "Index" },
  { key: "close", label: "Close", num: true },
  { key: "d1_pct", label: "1D", pct: true },
  { key: "wow_pct", label: "1W", pct: true },
  { key: "mom_pct", label: "1M", pct: true },
  { key: "ytd_pct", label: "YTD", pct: true },
  { key: "yoy_pct", label: "1Y", pct: true },
  { key: "from_ath_pct", label: "From ATH", pct: true, title: "Below the all-time high close" },
  { key: "from_52w_high_pct", label: "From 52w high", pct: true },
  { key: "rsi", label: "RSI 14", num: true, title: "Daily RSI(14)" },
  { key: "vs_ema200_pct", label: "vs EMA200", pct: true, title: "Close vs daily EMA200" },
  { key: "cdc_zone", label: "CDC", title: "CDC Action Zone (daily EMA12/26)" },
  { key: "pe", label: "P/E", num: true, title: "Holdings P/E of an ETF tracking this market" },
  { key: "pb", label: "P/BV", num: true },
  { key: "div_yield", label: "Div yield", num: true, suffix: "%" },
  { key: "date", label: "Last bar" },
];

const VALUATION_KEYS = new Set(["pe", "pb", "div_yield"]);

function Pct({ v }) {
  if (typeof v !== "number") return <span className="muted-col">–</span>;
  const color = v > 0 ? "#2ea043" : v < 0 ? "var(--danger)" : "var(--muted)";
  return <span style={{ color, fontWeight: 600 }}>{v > 0 ? "+" : ""}{v.toFixed(2)}%</span>;
}

function fmtNum(v, suffix = "") {
  if (typeof v !== "number") return <span className="muted-col">–</span>;
  const d = Math.abs(v) >= 1000 ? 0 : 2;
  return v.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) + suffix;
}

function rsiColor(v) {
  if (typeof v !== "number") return undefined;
  if (v <= 30) return "#2ea043";
  if (v >= 70) return "var(--danger)";
  return undefined;
}

function Cell({ col, row }) {
  const v = row[col.key];
  if (col.pct) return <Pct v={v} />;
  if (col.key === "rsi") return <span style={{ color: rsiColor(v), fontWeight: rsiColor(v) ? 600 : undefined }}>{fmtNum(v)}</span>;
  if (col.num) return fmtNum(v, col.suffix);
  if (col.key === "cdc_zone") {
    if (!v) return <span className="muted-col">–</span>;
    return (
      <span title={`CDC zone: ${v}`} style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
        <span style={{ width: 9, height: 9, borderRadius: 2, background: CDC_ZONE_COLORS[v] || CDC_ZONE_COLORS.neutral }} />
        {v}
      </span>
    );
  }
  if (col.key === "name") {
    return (
      <span title={nameTitle(row)}>
        {v}
      </span>
    );
  }
  return v ?? <span className="muted-col">–</span>;
}

// The chart can differ from the index (SET: no daily history on Yahoo).
const chartOf = (r) => r.chart_symbol || r.symbol;

function nameTitle(r) {
  if (chartOf(r) !== r.symbol) return `${r.symbol} — chart shows ${chartOf(r)} (Yahoo has no daily ${r.name} history)`;
  if (r.proxy) return `${r.symbol} — ETF used because Yahoo has no daily index history`;
  return r.symbol;
}

function cellTitle(c, r) {
  if (VALUATION_KEYS.has(c.key)) return r.valuation ? `${r.valuation.source}, ${r.valuation.date}` : undefined;
  if (c.key === "vs_ema200_pct" && r.ma_basis) return `vs ${r.ma_basis}`;
  if (r[c.key] == null && r.saved_days != null) {
    return `Builds up from daily ${r.name} closes saved since ${r.history_start} (${r.saved_days} day${r.saved_days === 1 ? "" : "s"} so far)`;
  }
  return undefined;
}

export default function MarketsPanel({ markets, selected, onSelect }) {
  const [sort, setSort] = useState({ key: null, dir: -1 });

  const rows = useMemo(() => {
    const out = (markets?.markets || []).map((m) => ({
      ...m,
      pe: m.valuation?.pe ?? null,
      pb: m.valuation?.pb ?? null,
      div_yield: m.valuation?.div_yield ?? null,
    }));
    if (!sort.key) return out; // default: registry order (Thailand first)
    return [...out].sort((a, b) => {
      const av = a[sort.key];
      const bv = b[sort.key];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      return av < bv ? -sort.dir : av > bv ? sort.dir : 0;
    });
  }, [markets, sort]);

  const toggleSort = (key) =>
    setSort((s) => (s.key === key ? (s.dir === -1 ? { key, dir: 1 } : { key: null, dir: -1 }) : { key, dir: -1 }));
  const arrow = (key) => (sort.key === key ? (sort.dir === -1 ? " ▼" : " ▲") : "");

  if (!markets) {
    return <div className="meta" style={{ padding: 10 }}>Market data not available yet (run <code>python -m jobs.markets</code>).</div>;
  }

  const sources = rows
    .filter((r) => r.valuation?.source)
    .map((r) => `${r.country} ${r.valuation.source}`)
    .join(" · ");

  return (
    <div className="performance-panel">
      <div className="meta" style={{ padding: "4px 10px" }} title={`Valuation ETFs: ${sources}`}>
        {rows.length} markets · updated {markets.generated_at} · click a row to chart it · P/E, P/BV and
        yield are an ETF's holdings (hover a value for the ETF); history builds up daily.
      </div>
      <div className="screener-table markets-table" style={{ overflow: "auto", flex: "1 1 auto" }}>
        <table style={{ borderCollapse: "collapse" }}>
          <thead>
            <tr>
              {COLUMNS.map((c) => (
                <th key={c.key} title={c.title} onClick={() => toggleSort(c.key)} style={{ cursor: "pointer" }}>
                  {c.label}{arrow(c.key)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr
                key={r.key}
                className={chartOf(r) === selected ? "active" : ""}
                onClick={() => onSelect && onSelect(chartOf(r))}
                style={r.error ? { opacity: 0.5 } : undefined}
                title={r.error ? `${r.country}: ${r.error}` : undefined}
              >
                {COLUMNS.map((c) => (
                  <td
                    key={c.key}
                    className={c.num || c.pct ? "num" : c.key === "date" ? "muted-col" : undefined}
                    title={cellTitle(c, r)}
                  >
                    <Cell col={c} row={r} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
