import React, { useState, useMemo } from "react";

const COLS = [
  { key: "symbol", label: "Symbol" },
  { key: "drawdown_pct", label: "DD %", num: true },
  { key: "current", label: "Price", num: true },
  { key: "peak", label: "Peak", num: true },
];

export default function ScreenerTable({ rows, selected, onSelect }) {
  const [sort, setSort] = useState({ key: "drawdown_pct", dir: -1 });

  const sorted = useMemo(() => {
    const r = [...rows];
    r.sort((a, b) => {
      const av = a[sort.key], bv = b[sort.key];
      if (av < bv) return -sort.dir;
      if (av > bv) return sort.dir;
      return 0;
    });
    return r;
  }, [rows, sort]);

  const toggle = (key) =>
    setSort((s) => (s.key === key ? { key, dir: -s.dir } : { key, dir: -1 }));

  return (
    <div className="screener-table">
      <table>
        <thead>
          <tr>
            {COLS.map((c) => (
              <th key={c.key} onClick={() => toggle(c.key)}>
                {c.label}
                {sort.key === c.key ? (sort.dir === -1 ? " ▼" : " ▲") : ""}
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
              <td className="num">{r.current}</td>
              <td className="num">{r.peak}</td>
            </tr>
          ))}
          {sorted.length === 0 && (
            <tr>
              <td colSpan={4} className="meta">No stocks match the current threshold.</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

