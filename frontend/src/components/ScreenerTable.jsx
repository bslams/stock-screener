import React, { useState, useMemo } from "react";

const COLS = [
  { key: "symbol", label: "Symbol", get: (r) => r.symbol },
  { key: "name", label: "Name", get: (r) => r.name || "–" },
  { key: "sector", label: "Sector", get: (r) => r.sector || "–" },
  { key: "drawdown_pct", label: "DD %", get: (r) => r.drawdown_pct },
  { key: "duration_since_high", label: "Duration Since High", get: (r) => calculateDurationSince(r.peak_date) },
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
  const [colWidths, setColWidths] = useState({
    symbol: 80,
    name: 200,
    sector: 100,
    drawdown_pct: 80,
    duration_since_high: 80,
    peak: 100,
    peak_date: 100,
    current: 100,
  });
  const [resizing, setResizing] = useState(null);
  const [resizeStart, setResizeStart] = useState(0);

  // Handle column resize start
  const handleMouseDown = (key, e) => {
    e.preventDefault();
    setResizing(key);
    setResizeStart(e.clientX);
  };

  // Handle column resize during drag
  React.useEffect(() => {
    const handleMouseMove = (e) => {
      if (!resizing) return;
      const diff = e.clientX - resizeStart;
      setColWidths((prev) => ({
        ...prev,
        [resizing]: Math.max(50, prev[resizing] + diff),
      }));
      setResizeStart(e.clientX);
    };

    const handleMouseUp = () => {
      setResizing(null);
    };

    if (resizing) {
      document.addEventListener("mousemove", handleMouseMove);
      document.addEventListener("mouseup", handleMouseUp);
      return () => {
        document.removeEventListener("mousemove", handleMouseMove);
        document.removeEventListener("mouseup", handleMouseUp);
      };
    }
  }, [resizing, resizeStart]);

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
    <div className="screener-table" style={{ overflow: "auto" }}>
      <table style={{ borderCollapse: "collapse" }}>
        <colgroup>
          {COLS.map((c) => (
            <col key={c.key} style={{ width: colWidths[c.key] }} />
          ))}
        </colgroup>
        <thead>
          <tr>
            {COLS.map((c) => (
              <th
                key={c.key}
                onClick={() => toggle(c.key)}
                style={{
                  ...baseCellStyle,
                  position: "relative",
                  userSelect: "none",
                  cursor: "pointer",
                }}
              >
                {c.label}
                {arrow(c.key)}
                {/* Resize handle */}
                <div
                  style={{
                    position: "absolute",
                    right: 0,
                    top: 0,
                    height: "100%",
                    width: "8px",
                    cursor: "col-resize",
                    userSelect: "none",
                  }}
                  onMouseDown={(e) => handleMouseDown(c.key, e)}
                />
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
