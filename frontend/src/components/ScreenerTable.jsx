import React, { useState, useMemo } from "react";

const COLS = [
  { key: "symbol", label: "Symbol", get: (r) => r.symbol },
  { key: "drawdown_pct", label: "DD %", get: (r) => r.drawdown_pct },
  { key: "dilution_date", label: "Dilution", get: (r) => r.dilution_date || "" },
  { key: "peak", label: "High", get: (r) => r.peak },
  { key: "peak_date", label: "High Date", get: (r) => r.peak_date },
  { key: "current", label: "Price", get: (r) => r.current },
];

export default function ScreenerTable({ rows, selected, onSelect }) {
  const [sort, setSort] = useState({ key: "drawdown_pct", dir: -1 });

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
              <td title={r.name}>{r.symbol}</td>
              <td className="dd">{r.drawdown_pct}%</td>
              <td className="muted-col">{r.dilution_date || "–"}</td>
              <td className="num">{r.peak}</td>
              <td className="num">{r.peak_date}</td>
              <td className="num">{r.current}</td>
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
