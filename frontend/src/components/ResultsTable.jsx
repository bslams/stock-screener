import React, { useMemo, useState } from "react";

// Helper functions for fundamental data access and formatting
function metric(r, k) {
  return (r.fundamentals && r.fundamentals[k]) || {};
}
function mval(r, k, field) {
  const v = metric(r, k)[field];
  return typeof v === "number" ? v : -Infinity;
}
function fmt(v, suffix = "") {
  return typeof v === "number" ? v.toFixed(2) + suffix : "–";
}
function fmtMoney(v) {
  if (typeof v !== "number") return "–";
  const a = Math.abs(v);
  if (a >= 1e12) return (v / 1e12).toFixed(2) + "T";
  if (a >= 1e9) return (v / 1e9).toFixed(2) + "B";
  if (a >= 1e6) return (v / 1e6).toFixed(1) + "M";
  return v.toFixed(0);
}

// Render current (5y-avg) with color highlighting
// higher_is_better: true=green if current>avg5, false=green if current<avg5
function cellWithHighlight(m, suffix = "", money = false, higher_is_better = null) {
  m = m || {};
  const formatFn = money ? fmtMoney : (v) => fmt(v, suffix);
  const current = m.current;
  const avg5 = m.avg5;

  let color = null;
  if (higher_is_better !== null && typeof current === "number" && typeof avg5 === "number") {
    if (higher_is_better) {
      // Green if current > avg5 (higher is better)
      color = current > avg5 ? "#080" : "#c00";
    } else {
      // Green if current < avg5 (lower is better)
      color = current < avg5 ? "#080" : "#c00";
    }
  }

  const currentDisplay = formatFn(current);
  const avg5Display = formatFn(avg5);
  const currentHTML = color ? `<span style="color:${color}">${currentDisplay}</span>` : currentDisplay;

  return `${currentHTML} <span style="color:#888">(${avg5Display})</span>`;
}

const COLS = [
  { key: "symbol", label: "Symbol", cls: "", cell: (r) => r.symbol, sort: (r) => r.symbol },
  { key: "name", label: "Name", cls: "", cell: (r) => r.name || "–", sort: (r) => (r.name || "").toLowerCase() },
  { key: "sector", label: "Sector", cls: "muted-col", cell: (r) => r.sector || "–", sort: (r) => (r.sector || "").toLowerCase() },
  { key: "drawdown_pct", label: "DD %", cls: "dd", cell: (r) => (typeof r.drawdown_pct === "number" ? r.drawdown_pct + "%" : "–"), sort: (r) => r.drawdown_pct },
  { key: "current", label: "Price", cls: "num", cell: (r) => r.current, sort: (r) => r.current },
  { key: "peak", label: "High", cls: "num", cell: (r) => r.peak, sort: (r) => r.peak },
  { key: "peak_date", label: "High Date", cls: "num", cell: (r) => r.peak_date, sort: (r) => r.peak_date },
  { key: "dilution_date", label: "Dilution", cls: "", cell: (r) => r.dilution_date || "–", sort: (r) => r.dilution_date || "" },
  { key: "split_date", label: "Split", cls: "", cell: (r) => r.split_date || "–", sort: (r) => r.split_date || "" },
  { key: "pe5", label: "P/E (5y)", cls: "num muted-col", html: true,
    cell: (r) => cellWithHighlight(metric(r, "pe"), "", false, false),
    sort: (r) => mval(r, "pe", "current") },
  { key: "de5", label: "D/E (5y)", cls: "num muted-col", html: true,
    cell: (r) => cellWithHighlight(metric(r, "de"), "", false, false),
    sort: (r) => mval(r, "de", "current") },
  { key: "roe5", label: "ROE% (5y)", cls: "num muted-col", html: true,
    cell: (r) => cellWithHighlight(metric(r, "roe"), "%", false, true),
    sort: (r) => mval(r, "roe", "current") },
  { key: "roa5", label: "ROA% (5y)", cls: "num muted-col", html: true,
    cell: (r) => cellWithHighlight(metric(r, "roa"), "%", false, true),
    sort: (r) => mval(r, "roa", "current") },
  { key: "revenue5", label: "Revenue (5y)", cls: "num muted-col", html: true,
    cell: (r) => cellWithHighlight(metric(r, "revenue"), "", true, true),
    sort: (r) => mval(r, "revenue", "current") },
  { key: "net_profit5", label: "Net Profit (5y)", cls: "num muted-col", html: true,
    cell: (r) => cellWithHighlight(metric(r, "net_profit"), "", true, true),
    sort: (r) => mval(r, "net_profit", "current") },
];

export default function ResultsTable({ rows, selected, onSelect }) {
  const [sort, setSort] = useState({ key: "drawdown_pct", dir: -1 });

  const sorted = useMemo(() => {
    const col = COLS.find((c) => c.key === sort.key) || COLS[1];
    const r = [...rows];
    r.sort((a, b) => {
      const av = col.sort(a);
      const bv = col.sort(b);
      if (av < bv) return -sort.dir;
      if (av > bv) return sort.dir;
      return 0;
    });
    return r;
  }, [rows, sort]);

  const toggle = (key) =>
    setSort((s) => (s.key === key ? { key, dir: -s.dir } : { key, dir: -1 }));

  const arrow = (key) => (sort.key === key ? (sort.dir === -1 ? " ▼" : " ▲") : "");

  return (
    <div className="screener-table" style={{ overflow: "auto" }}>
      <table>
        <thead>
          <tr>
            {COLS.map((c) => (
              <th key={c.key} onClick={() => toggle(c.key)}>
                {c.label}
                {arrow(c.key)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr
              key={r.symbol}
              className={r.symbol === selected ? "active" : ""}
              onClick={() => onSelect(r.symbol)}
            >
              {COLS.map((c) => (
                <td
                  key={c.key}
                  className={c.cls}
                  title={c.key === "symbol" ? r.name : undefined}
                  {...(c.html ? { dangerouslySetInnerHTML: { __html: c.cell(r) } } : { children: c.cell(r) })}
                />
              ))}
            </tr>
          ))}
          {sorted.length === 0 && (
            <tr>
              <td colSpan={COLS.length} className="meta">
                No stocks match the current criteria.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
