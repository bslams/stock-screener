import React, { useEffect, useMemo, useRef, useState } from "react";

// parse YYYY-MM-DD to Date or null
function parseDateISO(dateStr) {
  if (!dateStr) return null;
  const parts = String(dateStr).split("-");
  if (parts.length !== 3) return null;
  const [y, m, d] = parts.map((p) => Number.parseInt(p, 10));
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

// Return numeric days since dateStr for sorting; invalid -> -Infinity
function daysSince(dateStr) {
  const peak = parseDateISO(dateStr);
  if (!peak) return -Infinity;
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  if (peak.getTime() >= today.getTime()) return -Infinity;
  const diff = today.getTime() - peak.getTime();
  return Math.floor(diff / (1000 * 60 * 60 * 24));
}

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

  // e.g. "neg. equity": ROE / D/E are not meaningful for this company.
  if (current == null && m.note) return `<span style="color:#888">${m.note}</span>`;

  const currentDisplay = formatFn(current);
  const avg5Display = formatFn(avg5);
  const currentHTML = color ? `<span style="color:${color}">${currentDisplay}</span>` : currentDisplay;

  return `${currentHTML} <span style="color:#888">(${avg5Display})</span>`;
}

// Normalize value to 0..1 range
function _normalize(value, minV, maxV) {
  try {
    const v = Number(value);
    if (!Number.isFinite(v)) return 0.0;
    if (v <= minV) return 0.0;
    if (v >= maxV) return 1.0;
    return (v - minV) / (maxV - minV);
  } catch {
    return 0.0;
  }
}

// Compute 0-10 score for a stock based on fundamentals and valuation
function scoreStock(row) {
  // Safely extract metrics
  function cur(k) {
    try {
      const v = row.fundamentals && row.fundamentals[k] && row.fundamentals[k].current;
      return typeof v === "number" ? v : null;
    } catch {
      return null;
    }
  }

  const roe = cur("roe");
  const roa = cur("roa");
  const rev = cur("revenue");
  const npf = cur("net_profit");
  const pe = cur("pe");
  const pbv = cur("pbv");
  const de = cur("de");
  const dd = typeof row.drawdown_pct === "number" ? row.drawdown_pct : 0.0;

  // Fundamentals sub-score (0..1)
  const roeScore = _normalize(roe !== null ? roe : 0.0, 0.0, 30.0);
  const roaScore = _normalize(roa !== null ? roa : 0.0, 0.0, 10.0);
  const revScore = typeof rev === "number" && rev > 0 ? 1.0 : 0.0;
  const npScore = typeof npf === "number" && npf > 0 ? 1.0 : 0.0;
  const fundamentals = 0.5 * roeScore + 0.3 * roaScore + 0.1 * revScore + 0.1 * npScore;

  // Valuation sub-score (0..1)
  const peScore = 1.0 - _normalize(pe !== null ? pe : 100.0, 5.0, 50.0);
  const pbvScore = 1.0 - _normalize(pbv !== null ? pbv : 5.0, 0.0, 5.0);
  const deForNorm = typeof de === "number" && Number.isFinite(de) ? de : 5.0;
  const deScore = 1.0 - _normalize(deForNorm, 0.0, 3.0);
  // FCF yield: 0% (or cash burn / unknown) -> 0, 10%+ -> 1 (same as jobs/notify.py).
  const fcfy = cur("fcf_yield");
  const fcfScore = _normalize(fcfy !== null ? fcfy : 0.0, 0.0, 10.0);
  const valuation = Math.max(0.0, Math.min(1.0, 0.45 * peScore + 0.25 * pbvScore + 0.1 * deScore + 0.2 * fcfScore));

  // Drawdown sub-score (0..1)
  const ddClamped = Math.max(0.0, Math.min(100.0, dd));
  let ddScore;
  if (ddClamped <= 10) {
    ddScore = ddClamped / 50.0;
  } else if (ddClamped <= 50) {
    ddScore = 0.2 + ((ddClamped - 10) / 40.0) * 0.6;
  } else if (ddClamped <= 80) {
    ddScore = 0.8 + ((80 - ddClamped) / 30.0) * 0.2;
  } else {
    ddScore = 0.2 * Math.max(0.0, (100.0 - ddClamped) / 20.0);
  }
  ddScore = Math.max(0.0, Math.min(1.0, ddScore));

  // Combine with weights
  const total = 0.5 * fundamentals + 0.25 * valuation + 0.25 * ddScore;
  const score010 = Math.round(total * 10.0 * 10) / 10;

  // Short rationale
  const rationaleParts = [];
  if (roe !== null) {
    rationaleParts.push(`ROE ${roe.toFixed(0)}%`);
  }
  if (pe !== null) {
    rationaleParts.push(`PE ${pe.toFixed(0)}`);
  }
  rationaleParts.push(`DD ${dd.toFixed(0)}%`);
  const rationale = rationaleParts.slice(0, 3).join(", ");

  return { score: score010, rationale };
}

// Format score with color and tooltip
function formatScoreCell(row) {
  const { score, rationale } = scoreStock(row);
  let color;
  if (score >= 8.0) {
    color = "#006400";
  } else if (score >= 6.0) {
    color = "#228B22";
  } else if (score >= 4.0) {
    color = "#DAA520";
  } else {
    color = "#c00";
  }
  return `<span title="${rationale.replace(/"/g, "&quot;")}" style="color:${color};font-weight:600">${score.toFixed(1)}</span>`;
}

// Quarter end of the statement the "current" fundamentals come from; orange
// when it is more than ~6 months old (a late or missing filing on Yahoo).
const STALE_STATEMENT_DAYS = 200;
function statementCell(r) {
  const f = r.fundamentals || {};
  const d = f.statement_date;
  if (!d) return "–";
  const age = (Date.now() - Date.parse(d)) / 86400000;
  let title = `Current values: quarter ended ${d}`;
  if (f.avg_period) title += `; average: fiscal years ${f.avg_period.replace("..", " to ")}`;
  const style = age > STALE_STATEMENT_DAYS ? ' style="color:#d97706;font-weight:600"' : "";
  return `<span title="${title}"${style}>${d}</span>`;
}

// Next quarterly report. Orange when it is within EARNINGS_SOON_DAYS (prices of
// beaten-down stocks often gap on the day); "~" = Yahoo's estimate.
const EARNINGS_SOON_DAYS = 14;
export function daysUntil(dateStr) {
  const t = Date.parse(dateStr);
  if (!Number.isFinite(t)) return null;
  const now = new Date();
  return Math.round((t - Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())) / 86400000);
}
function earningsCell(r) {
  const f = r.fundamentals || {};
  const d = f.next_earnings;
  if (!d) return "–";
  const n = daysUntil(d);
  const est = f.earnings_estimate ? "~" : "";
  let title = `Next earnings report ${d}` + (n != null ? ` (in ${n} day${n === 1 ? "" : "s"})` : "");
  title += f.earnings_estimate ? "; estimated by Yahoo, not yet confirmed" : "; confirmed date";
  const style = n != null && n <= EARNINGS_SOON_DAYS ? ' style="color:#d97706;font-weight:600"' : "";
  return `<span title="${title}"${style}>${est}${d}</span>`;
}

const COLS = [
  { key: "symbol", label: "Symbol", cls: "", cell: (r) => r.symbol, sort: (r) => r.symbol },
  { key: "name", label: "Name", cls: "", cell: (r) => r.name || "–", sort: (r) => (r.name || "").toLowerCase() },
  { key: "sector", label: "Sector", cls: "muted-col", cell: (r) => r.sector || "–", sort: (r) => (r.sector || "").toLowerCase() },
  { key: "score", label: "Score", cls: "num", html: true, cell: (r) => formatScoreCell(r), sort: (r) => scoreStock(r).score },
  { key: "drawdown_pct", label: "DD %", cls: "dd", cell: (r) => (typeof r.drawdown_pct === "number" ? r.drawdown_pct + "%" : "–"), sort: (r) => r.drawdown_pct },
  { key: "current", label: "Price", cls: "num", cell: (r) => r.current, sort: (r) => r.current },
  { key: "peak", label: "High", cls: "num", cell: (r) => r.peak, sort: (r) => r.peak },
  { key: "peak_date", label: "High Date", cls: "num", cell: (r) => r.peak_date, sort: (r) => r.peak_date },
  { key: "duration_since_high", label: "Duration Since High", cls: "num", cell: (r) => calculateDurationSince(r.peak_date), sort: (r) => daysSince(r.peak_date) },
  { key: "dilution_date", label: "Dilution", cls: "", cell: (r) => r.dilution_date || "–", sort: (r) => r.dilution_date || "" },
  { key: "statement_date", label: "Statement", cls: "", html: true, cell: (r) => statementCell(r),
    sort: (r) => r.fundamentals?.statement_date || "" },
  { key: "next_earnings", label: "Earnings", cls: "", html: true, cell: (r) => earningsCell(r),
    sort: (r) => r.fundamentals?.next_earnings || "9999" },
  { key: "pe5", label: "P/E (5y)", cls: "num muted-col", html: true,
    cell: (r) => cellWithHighlight(metric(r, "pe"), "", false, false),
    sort: (r) => mval(r, "pe", "current") },
  { key: "pbv5", label: "P/BV (5y)", cls: "num muted-col", html: true,
    cell: (r) => cellWithHighlight(metric(r, "pbv"), "", false, false),
    sort: (r) => mval(r, "pbv", "current") },
  { key: "fcf5", label: "FCF yield% (5y)", cls: "num muted-col", html: true,
    title: "Free cash flow (last 12 months) / market cap. Higher = more cash per $ of price; negative = burning cash",
    cell: (r) => cellWithHighlight(metric(r, "fcf_yield"), "%", false, true),
    sort: (r) => mval(r, "fcf_yield", "current") },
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

// Narrow column set for the side "watchlist" view.
const COMPACT_KEYS = ["symbol", "score", "drawdown_pct", "current", "pe5", "pbv5", "fcf5", "statement_date", "next_earnings"];
const COMPACT_WIDTHS = { symbol: 70, score: 56, drawdown_pct: 64, current: 70, pe5: 110, pbv5: 110, fcf5: 110, statement_date: 92, next_earnings: 92 };

export default function ResultsTable({ rows, selected, onSelect, compact = false, keyboardNav = false }) {
  const cols = compact ? COLS.filter((c) => COMPACT_KEYS.includes(c.key)) : COLS;
  const wrapRef = useRef(null);
  const [sort, setSort] = useState({ key: "drawdown_pct", dir: -1 });
  const [colWidths, setColWidths] = useState({
    symbol: 80,
    name: 150,
    sector: 100,
    score: 80,
    drawdown_pct: 80,
    current: 80,
    peak: 80,
    peak_date: 100,
    duration_since_high: 130,
    dilution_date: 100,
    statement_date: 100,
    next_earnings: 100,
    pe5: 120,
    pbv5: 120,
    fcf5: 130,
    de5: 120,
    roe5: 120,
    roa5: 120,
    revenue5: 140,
    net_profit5: 140,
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

  // ↑/↓ moves the selection (ignored while typing in a form field).
  useEffect(() => {
    if (!keyboardNav) return;
    const onKey = (e) => {
      if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
      const t = e.target;
      if (t && (t.tagName === "INPUT" || t.tagName === "SELECT" || t.tagName === "TEXTAREA" || t.isContentEditable)) return;
      if (!sorted.length) return;
      e.preventDefault();
      const i = sorted.findIndex((r) => r.symbol === selected);
      const n = e.key === "ArrowDown" ? Math.min(sorted.length - 1, i + 1) : Math.max(0, i < 0 ? 0 : i - 1);
      if (sorted[n] && sorted[n].symbol !== selected) onSelect(sorted[n].symbol);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [keyboardNav, sorted, selected, onSelect]);

  // Keep the selected row in view.
  useEffect(() => {
    if (!selected || !wrapRef.current) return;
    const row = [...wrapRef.current.querySelectorAll("tr[data-sym]")].find((tr) => tr.dataset.sym === selected);
    if (row) row.scrollIntoView({ block: "nearest" });
  }, [selected, sorted]);

  const toggle = (key) =>
    setSort((s) => (s.key === key ? { key, dir: -s.dir } : { key, dir: -1 }));

  const arrow = (key) => (sort.key === key ? (sort.dir === -1 ? " ▼" : " ▲") : "");

  return (
    <div className={`screener-table${compact ? " compact" : ""}`} style={{ overflow: "auto" }} ref={wrapRef}>
      <table style={{ borderCollapse: "collapse" }}>
        <colgroup>
          {cols.map((c) => (
            <col key={c.key} style={{ width: compact ? COMPACT_WIDTHS[c.key] : colWidths[c.key] }} />
          ))}
        </colgroup>
        <thead>
          <tr>
            {cols.map((c) => (
              <th
                key={c.key}
                title={c.title}
                onClick={() => toggle(c.key)}
                style={{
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
              data-sym={r.symbol}
              className={r.symbol === selected ? "active" : ""}
              onClick={() => onSelect(r.symbol)}
            >
              {cols.map((c) => (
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
              <td colSpan={cols.length} className="meta">
                No stocks match the current criteria.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
