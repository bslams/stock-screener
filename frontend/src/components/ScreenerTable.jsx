import React, { useState, useMemo } from "react";

const COLS = [
  { key: "symbol", label: "Symbol", get: (r) => r.symbol },
  { key: "name", label: "Name", get: (r) => r.name || "–" },
  { key: "sector", label: "Sector", get: (r) => r.sector || "–" },
  { key: "drawdown_pct", label: "DD %", get: (r) => r.drawdown_pct },
  { key: "dilution_date", label: "Dilution", get: (r) => r.dilution_date || "" },
  { key: "split_date", label: "Split", get: (r) => r.split_date || "" },
  { key: "peak", label: "High", get: (r) => r.peak },
  { key: "peak_date", label: "High Date", get: (r) => r.peak_date },
  { key: "current", label: "Price", get: (r) => r.current },
];

export default function ScreenerTable({ rows, selected, onSelect }) {
  const [sort, setSort] = useState({ key: "drawdown_pct", dir: -1 });

  // column width layout (percentages) to keep header and data cells aligned
  const COL_WIDTHS = {
    symbol: "10%",
    name: "24%",
    sector: "12%",
    drawdown_pct: "10%",
    dilution_date: "12%",
    split_date: "12%",
    peak: "12%",
    peak_date: "15%",
    current: "15%",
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
