import React from "react";

export default function CriteriaPanel({ criteria, onChange }) {
  const set = (key) => (e) => {
    const val = e.target.type === "checkbox" ? e.target.checked : e.target.value;
    onChange({ ...criteria, [key]: e.target.type === "number" ? Number(val) : val });
  };

  return (
    <div className="criteria">
      <label>
        Drawdown ≥ %
        <input type="number" min="0" max="100" value={criteria.threshold} onChange={set("threshold")} />
      </label>
      <label>
        EMA Fast
        <input type="number" min="1" value={criteria.emaFast} onChange={set("emaFast")} />
      </label>
      <label>
        EMA Slow
        <input type="number" min="1" value={criteria.emaSlow} onChange={set("emaSlow")} />
      </label>
      <label>
        VPVR Rows
        <input type="number" min="10" max="500" value={criteria.vpvrRows} onChange={set("vpvrRows")} />
      </label>
      <label>
        RSI Period
        <input type="number" min="2" value={criteria.rsiPeriod} onChange={set("rsiPeriod")} />
      </label>
      <span className="meta" style={{ paddingBottom: 4 }}>
        Timeframe: <b>Weekly</b> (from pipeline)
      </span>
    </div>
  );
}

