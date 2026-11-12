import React from "react";

// Screen filters only (what to include). Chart display settings live in the
// chart's ⚙ popover; search lives in the top bar.
const FIELDS = [
  { section: "Price action" },
  { key: "threshold", label: "Drawdown from peak ≥ %", min: 0, max: 100 },
  { section: "Valuation" },
  { key: "peMax", label: "P/E ≤", min: 0 },
  { key: "deMax", label: "D/E ≤", min: 0 },
  { section: "Profitability" },
  { key: "roeMin", label: "ROE % ≥" },
  { key: "roaMin", label: "ROA % ≥" },
  { key: "netProfitMin", label: "Net profit ≥ ($B)" },
];

export const FILTER_KEYS = FIELDS.filter((f) => f.key).map((f) => f.key);

export default function CriteriaPanel({ criteria, defaults, onChange, matchCount, onClose }) {
  const set = (key) => (e) => {
    const v = e.target.value;
    // Numeric only, limited to 2 decimal places.
    onChange({ ...criteria, [key]: v === "" ? "" : Math.round(Number(v) * 100) / 100 });
  };

  const changed = FILTER_KEYS.filter((k) => String(criteria[k]) !== String(defaults[k])).length;

  const reset = () => {
    const next = { ...criteria };
    for (const k of FILTER_KEYS) next[k] = defaults[k];
    onChange(next);
  };

  return (
    <div className="filters-panel">
      <div className="filters-head">
        <span>Filters</span>
        {onClose && (
          <button type="button" className="icon-btn" title="Hide filters" aria-label="Hide filters" onClick={onClose}>
            ×
          </button>
        )}
      </div>

      <div className="filters-body">
        {FIELDS.map((f, i) =>
          f.section ? (
            <div key={`s${i}`} className="filters-section">{f.section}</div>
          ) : (
            <label key={f.key} className={String(criteria[f.key]) !== String(defaults[f.key]) ? "changed" : ""}>
              {f.label}
              <input
                type="number"
                step="0.01"
                min={f.min}
                max={f.max}
                inputMode="decimal"
                placeholder="any"
                value={criteria[f.key]}
                onChange={set(f.key)}
              />
            </label>
          )
        )}
      </div>

      <div className="filters-foot">
        <span className="badge">{matchCount} matches</span>
        <button type="button" className="link-btn" disabled={!changed} onClick={reset}>
          Reset{changed ? ` (${changed})` : ""}
        </button>
      </div>
    </div>
  );
}

