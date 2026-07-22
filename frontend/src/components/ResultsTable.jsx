import React, { useMemo, useState } from "react";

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

// Split each fundamental into two "twin" columns: current and 5-year average.
function pair(key, label, fmtFn = (v) => fmt(v)) {
  return [
    { key: key, label: label, cls: "num",
      cell: (r) => fmtFn(metric(r, key).current),
      sort: (r) => mval(r, key, "current") },
    { key: key + "5", label: label + " (5y)", cls: "num muted-col",
      cell: (r) => fmtFn(metric(r, key).avg5),
      sort: (r) => mval(r, key, "avg5") },
  ];
}

const COLS = [
  { key: "symbol", label: "Symbol", cls: "", cell: (r) => r.symbol, sort: (r) => r.symbol },
  { key: "drawdown_pct", label: "DD %", cls: "dd", cell: (r) => r.drawdown_pct + "%", sort: (r) => r.drawdown_pct },
  { key: "current", label: "Price", cls: "num", cell: (r) => r.current, sort: (r) => r.current },
  ...pair("pe", "P/E"),
  ...pair("de", "D/E"),
  ...pair("roe", "ROE %", (v) => fmt(v, "%")),
  ...pair("roa", "ROA %", (v) => fmt(v, "%")),
  ...pair("net_profit", "Net Profit", fmtMoney),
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
                <td key={c.key} className={c.cls} title={c.key === "symbol" ? r.name : undefined}>
                  {c.cell(r)}
                </td>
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
