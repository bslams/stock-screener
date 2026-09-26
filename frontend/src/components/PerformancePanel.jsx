import React, { useEffect, useMemo, useState } from "react";
import { fetchPerformance } from "../api.js";

const DIRECTIONS = [
  { key: "gainers", label: "Top Gainers" },
  { key: "losers", label: "Top Losers" },
  { key: "all", label: "All" },
];

const LIMITS = [20, 50, 100, 0]; // 0 = no limit

function fmtPrice(v) {
  return typeof v === "number" ? v.toFixed(2) : "–";
}

function ChangeCell({ v }) {
  if (typeof v !== "number") return <span className="muted-col">–</span>;
  const color = v > 0 ? "#2ea043" : v < 0 ? "var(--danger)" : "var(--muted)";
  return (
    <span style={{ color, fontWeight: 600 }}>
      {v > 0 ? "+" : ""}
      {v.toFixed(2)}%
    </span>
  );
}

export default function PerformancePanel({ universe, matchSymbols, selected, onSelect }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const [appliedFrom, setAppliedFrom] = useState("");
  const [customDate, setCustomDate] = useState("");
  const [period, setPeriod] = useState("d1");
  const [direction, setDirection] = useState("gainers");
  const [limit, setLimit] = useState(20);
  const [matchesOnly, setMatchesOnly] = useState(false);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState({ key: "change", dir: -1 });
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchPerformance(appliedFrom)
      .then((d) => {
        if (cancelled) return;
        setData(d);
        // Jump straight to the custom comparison once a date is applied.
        if (appliedFrom && d.periods.some((p) => p.key === "custom")) setPeriod("custom");
      })
      .catch((e) => {
        if (!cancelled) {
          setError(e.message);
          setData(null);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [appliedFrom, reloadKey]);

  // symbol -> { name, sector } from screener.json (perf rows only carry prices)
  const info = useMemo(() => {
    const m = new Map();
    for (const r of universe || []) m.set(r.symbol, r);
    return m;
  }, [universe]);

  const periods = data?.periods || [];
  const activePeriod = useMemo(
    () => periods.find((p) => p.key === period) || periods[0] || null,
    [periods, period]
  );

  const rows = useMemo(() => {
    if (!data || !activePeriod) return [];
    const key = activePeriod.key;
    const term = search.trim().toLowerCase();
    let out = data.rows
      .filter((r) => typeof r.changes[key] === "number")
      .filter((r) => !matchesOnly || !matchSymbols || matchSymbols.has(r.symbol))
      .map((r) => {
        const meta = info.get(r.symbol) || {};
        return {
          symbol: r.symbol,
          name: meta.name || r.symbol,
          sector: meta.sector || "",
          price: r.price,
          base: r.bases[key],
          change: r.changes[key],
        };
      });
    if (term) {
      out = out.filter(
        (r) =>
          r.symbol.toLowerCase().includes(term) ||
          r.name.toLowerCase().includes(term) ||
          r.sector.toLowerCase().includes(term)
      );
    }
    if (direction === "gainers") out = out.filter((r) => r.change > 0);
    if (direction === "losers") out = out.filter((r) => r.change < 0);

    // Direction presets imply their natural ranking unless the user has
    // explicitly sorted by another column.
    const sortKey = sort.key;
    let dir = sort.dir;
    if (sortKey === "change" && direction === "losers") dir = sort.dir === -1 ? 1 : -1;
    out.sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      if (av < bv) return -dir;
      if (av > bv) return dir;
      return 0;
    });
    return limit > 0 ? out.slice(0, limit) : out;
  }, [data, activePeriod, info, matchesOnly, matchSymbols, search, direction, sort, limit]);

  const toggleSort = (key) =>
    setSort((s) => (s.key === key ? { key, dir: -s.dir } : { key, dir: -1 }));
  const arrow = (key) => (sort.key === key ? (sort.dir === -1 ? " ▼" : " ▲") : "");

  const applyCustom = () => setAppliedFrom(customDate);
  const clearCustom = () => {
    setCustomDate("");
    setAppliedFrom("");
    setPeriod("d1");
  };

  return (
    <div className="performance-panel">
      <div className="criteria" style={{ flexWrap: "wrap" }}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
          {periods.map((p) => (
            <button
              key={p.key}
              className={`period${p.key === activePeriod?.key ? " active" : ""}`}
              onClick={() => setPeriod(p.key)}
              title={`Compared with close of ${p.date}`}
            >
              {p.label}
            </button>
          ))}
        </div>

        <label>
          Compare date
          <input
            type="date"
            value={customDate}
            max={data?.as_of || undefined}
            min={data?.history_start || undefined}
            onChange={(e) => setCustomDate(e.target.value)}
          />
        </label>
        <button onClick={applyCustom} disabled={!customDate || loading}>
          Apply
        </button>
        {appliedFrom && <button onClick={clearCustom}>Clear</button>}
        <button onClick={() => setReloadKey((k) => k + 1)} disabled={loading}>
          {loading ? "Loading…" : "Reload"}
        </button>

        <label>
          Show
          <select value={direction} onChange={(e) => setDirection(e.target.value)}>
            {DIRECTIONS.map((d) => (
              <option key={d.key} value={d.key}>
                {d.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Limit
          <select value={limit} onChange={(e) => setLimit(Number(e.target.value))}>
            {LIMITS.map((n) => (
              <option key={n} value={n}>
                {n === 0 ? "All" : `Top ${n}`}
              </option>
            ))}
          </select>
        </label>
        <label>
          Search
          <input
            type="text"
            placeholder="Symbol / name / sector"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        <label style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
          <input
            type="checkbox"
            checked={matchesOnly}
            onChange={(e) => setMatchesOnly(e.target.checked)}
          />
          Screener matches only
        </label>
      </div>

      <div className="meta" style={{ padding: "4px 10px" }}>
        {error ? (
          <span className="error" style={{ padding: 0 }}>
            {error}
          </span>
        ) : loading ? (
          "Loading performance data…"
        ) : data && activePeriod ? (
          `${rows.length} shown · latest close ${data.as_of} vs ${activePeriod.date}` +
          (activePeriod.requested && activePeriod.requested !== activePeriod.date
            ? ` (nearest trading day on/before ${activePeriod.requested})`
            : "") +
          ` · ${data.count} symbols · updated ${data.generated_at || "–"}`
        ) : (
          "No performance data."
        )}
      </div>

      <div className="screener-table" style={{ overflow: "auto", flex: "1 1 auto" }}>
        <table style={{ borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th onClick={() => toggleSort("symbol")} style={{ cursor: "pointer" }}>
                Symbol{arrow("symbol")}
              </th>
              <th onClick={() => toggleSort("name")} style={{ cursor: "pointer" }}>
                Name{arrow("name")}
              </th>
              <th onClick={() => toggleSort("sector")} style={{ cursor: "pointer" }}>
                Sector{arrow("sector")}
              </th>
              <th onClick={() => toggleSort("change")} style={{ cursor: "pointer" }}>
                Change %{arrow("change")}
              </th>
              <th onClick={() => toggleSort("base")} style={{ cursor: "pointer" }}>
                {activePeriod ? `Close ${activePeriod.date}` : "Base"}
                {arrow("base")}
              </th>
              <th onClick={() => toggleSort("price")} style={{ cursor: "pointer" }}>
                Price{arrow("price")}
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr
                key={r.symbol}
                className={r.symbol === selected ? "active" : ""}
                onClick={() => onSelect && onSelect(r.symbol)}
              >
                <td title={r.name}>{r.symbol}</td>
                <td>{r.name}</td>
                <td className="muted-col">{r.sector || "–"}</td>
                <td className="num">
                  <ChangeCell v={r.change} />
                </td>
                <td className="num">{fmtPrice(r.base)}</td>
                <td className="num">{fmtPrice(r.price)}</td>
              </tr>
            ))}
            {!rows.length && !loading && (
              <tr>
                <td colSpan={6} className="meta">
                  {error ? "Performance data unavailable." : "No stocks match this view."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
