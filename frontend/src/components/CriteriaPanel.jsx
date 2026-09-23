import React from "react";

export default function CriteriaPanel({ criteria, onChange }) {
  const set = (key) => (e) => {
    const t = e.target;
    let val;
    if (t.type === "checkbox") {
      val = t.checked;
    } else if (t.type === "number") {
      // Numeric only, limited to 2 decimal places.
      val = t.value === "" ? "" : Math.round(Number(t.value) * 100) / 100;
    } else {
      val = t.value;
    }
    onChange({ ...criteria, [key]: val });
  };

  return (
    <div className="criteria">
      <label>
        Search
        <input type="text" placeholder="symbol, name, or sector" value={criteria.search} onChange={set("search")} />
      </label>

      <span style={{ borderLeft: "1px solid var(--border)", height: 32, margin: "0 2px" }} />

      <label>
        Drawdown ≥ %
        <input type="number" step="0.01" min="0" max="100" inputMode="decimal" value={criteria.threshold} onChange={set("threshold")} />
      </label>
      <label>
        EMA Fast
        <input type="number" step="0.01" min="1" inputMode="decimal" value={criteria.emaFast} onChange={set("emaFast")} />
      </label>
      <label>
        EMA Slow
        <input type="number" step="0.01" min="1" inputMode="decimal" value={criteria.emaSlow} onChange={set("emaSlow")} />
      </label>
      <label>
        VPVR Rows
        <input type="number" step="0.01" min="10" max="500" inputMode="decimal" value={criteria.vpvrRows} onChange={set("vpvrRows")} />
      </label>
      <label>
        RSI Period
        <input type="number" step="0.01" min="2" inputMode="decimal" value={criteria.rsiPeriod} onChange={set("rsiPeriod")} />
      </label>
      <label style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
        <input type="checkbox" checked={!!criteria.cdcActionZone} onChange={set("cdcActionZone")} />
        CDC Action Zone
      </label>

      <span style={{ borderLeft: "1px solid var(--border)", height: 32, margin: "0 2px" }} />

      <label>
        P/E ≤
        <input type="number" step="0.01" min="0" inputMode="decimal" placeholder="any" value={criteria.peMax} onChange={set("peMax")} />
      </label>
      <label>
        D/E ≤
        <input type="number" step="0.01" min="0" inputMode="decimal" placeholder="any" value={criteria.deMax} onChange={set("deMax")} />
      </label>
      <label>
        ROE % ≥
        <input type="number" step="0.01" inputMode="decimal" placeholder="any" value={criteria.roeMin} onChange={set("roeMin")} />
      </label>
      <label>
        ROA % ≥
        <input type="number" step="0.01" inputMode="decimal" placeholder="any" value={criteria.roaMin} onChange={set("roaMin")} />
      </label>
      <label>
        Net Profit ≥ ($B)
        <input type="number" step="0.01" inputMode="decimal" placeholder="any" value={criteria.netProfitMin} onChange={set("netProfitMin")} />
      </label>

      <label>
        Timeframe
        <select value={criteria.timeframe} onChange={set("timeframe")}>
          <option value="1d">Day</option>
          <option value="1wk">Week</option>
          <option value="1mo">Month</option>
        </select>
      </label>
    </div>
  );
}
