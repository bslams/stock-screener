import React, { useState, useMemo } from "react";

const COLS = [
  { key: "symbol", label: "Symbol", get: (r) => r.symbol },
  { key: "name", label: "Name", get: (r) => r.name || "–" },
  { key: "sector", label: "Sector", get: (r) => r.sector || "–" },
  { key: "drawdown_pct", label: "DD %", get: (r) => r.drawdown_pct },
  { key: "dilution_date", label: "Dilution Date", get: (r) => r.dilution_date || "" },
  { key: "duration_since_high", label: "Duration Since High", get: (r) => calculateDurationSince(r.peak_date) },
  { key: "split_date", label: "Split Date", get: (r) => r.split_date || "" },
  { key: "peak", label: "High", get: (r) => r.peak },
  { key: "peak_date", label: "High Date", get: (r) => r.peak_date },
  { key: "current", label: "Price", get: (r) => r.current },
];

// parse YYYY-MM-DD to Date or null
function parseDateISO(dateStr) {
  if (!dateStr) return null;
  const parts = String(dateStr).split("-");
  if (parts.length !== 3) return null;
  const [y, m, d] = parts.map((p) => parseInt(p, 10));
  if (Number.isNaN(y) || Number.isNaN(m) || Number.isNaN(d)) return null;
  const dt = new Date(y, m - 1, d);
  if (dt.getFullYear() !== y || dt.getMonth() !== m - 1 || dt.getDate() !== d) return null;
  return dt;
}

// Calculate duration from dateStr (YYYY-MM-DD) to today.
// Returns strings like "1yr 2m 3d", skips zero parts, returns "-" for invalid/future
function calculateDurationSince(dateStr) {
  const peak = parseDateISO(dateStr);
  if (!peak) return "-";
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  if (peak.getTime() >= today.getTime()) return "-";

  let years = today.getFullYear() - peak.getFullYear();
  let months = today.getMonth() - peak.getMonth();
  let days = today.getDate() - peak.getDate();

  if (days < 0) {
    months -= 1;
    const prevMonthLastDay = new Date(today.getFullYear(), today.getMonth(), 0).getDate();
    days += prevMonthLastDay;
  }
  if (months < 0) {
    years -= 1;
    months += 12;
  }

  const parts = [];
  if (years > 0) parts.push(`${years}yr`);
  if (months > 0) parts.push(`${months}m`);
  if (days > 0) parts.push(`${days}d`);
  return parts.length ? parts.join(" ") : "0d";
}

export default function ScreenerTable({ rows, selected, onSelect }) {
  const [sort, setSort] = useState({ key: "drawdown_pct", dir: -1 });

  // column width layout (percentages) to keep header and data cells aligned
  const COL_WIDTHS = {
    symbol: "10%",
    name: "24%",
    sector: "12%",
    drawdown_pct: "10%",
    duration_since_high: "10%",
    dilution_date: "12%",
    split_date: "12%",
    peak: "12%",
    peak_date: "12%",
    current: "12%",
  };

  const baseCellStyle = {
    overflow: "hidden",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap",
    verticalAlign: "middle",
    textAlign: "center",
  };
  const sorted = useMemo(() => {
    const col = COLS.find((c) => c.key === sort.key) || COLS[1];
    const r = [...rows];
    r.sort((a, b) => {
      const av = col.get(a);
      const bv = col.get(b);
      // handle null/undefined gracefully
      if (av == null && bv == null) return 0;
      if (av == null) return -sort.dir;
      if (bv == null) return sort.dir;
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
    <div className="screener-table">
      <table style={{ width: "100%", tableLayout: "fixed" }}>
        {/* colgroup ensures header and body columns share the same width/scaling */}
        <colgroup>
          {COLS.map((c) => (
            <col key={c.key} style={{ width: COL_WIDTHS[c.key] || undefined }} />
          ))}
        </colgroup>
        <thead>
          <tr>
            {COLS.map((c) => (
              <th
                key={c.key}
                onClick={() => toggle(c.key)}
                style={baseCellStyle}
              >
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
              <td title={r.name} style={baseCellStyle}>
                {r.symbol}
              </td>
              <td style={baseCellStyle}>
                {r.name || "–"}
              </td>
              <td className="muted-col" style={baseCellStyle}>
                {r.sector || "–"}
              </td>
              <td className="dd" style={baseCellStyle}>
                {r.drawdown_pct}%
              </td>
              <td className="num" style={baseCellStyle} title={r.peak_date}>
                {calculateDurationSince(r.peak_date)}
              </td>
              <td className="muted-col" style={baseCellStyle}>
                {r.dilution_date || "–"}
              </td>
              <td className="muted-col" style={baseCellStyle}>
                {r.split_date || "–"}
              </td>
              <td className="num" style={baseCellStyle}>
                {r.peak}
              </td>
              <td className="num" style={baseCellStyle}>
                {r.peak_date}
              </td>
              <td className="num" style={baseCellStyle}>
                {r.current}
              </td>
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
