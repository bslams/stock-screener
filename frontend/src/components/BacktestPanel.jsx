import React, { useEffect, useState } from "react";
import { fetchChart } from "../api.js";
import { runCdcBacktest } from "../lib/backtest.js";

function fmtMoney(v) {
  if (v == null || Number.isNaN(v)) return "-";
  return v.toLocaleString(undefined, { style: "currency", currency: "USD", maximumFractionDigits: 2 });
}

function fmtPct(v) {
  if (v == null || Number.isNaN(v)) return "-";
  return `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`;
}

const TF_OPTIONS = [
  { value: "1d", label: "Day" },
  { value: "1wk", label: "Week" },
  { value: "1mo", label: "Month" },
];

const BACKTEST_YEARS_BACK = 10;

export default function BacktestPanel({ symbol }) {
  const [tf, setTf] = useState("1d");
  const [chartData, setChartData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [fetchError, setFetchError] = useState(null);
  const [startDate, setStartDate] = useState("");
  const [capital, setCapital] = useState(10000);

  // Load candles for the chosen backtest timeframe (independent of whatever
  // timeframe the main chart is showing) whenever the symbol changes or the
  // timeframe is switched. Switching timeframe (or symbol) must NOT reset
  // the user's chosen Start Date / Capital -- only default the Start Date
  // the very first time, then just clamp it into range if the newly loaded
  // history is shorter than the current value.
  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    setFetchError(null);
    setChartData(null);
    fetchChart(symbol, tf)
      .then((c) => {
        setChartData(c);
        const candles = c.candles || [];
        if (!candles.length) return;
        const earliest = candles[0].time;
        const latest = candles[candles.length - 1].time;
        setStartDate((prev) => {
          if (!prev) {
            // First time: default to 10 years before *today*.
            const today = new Date();
            today.setFullYear(today.getFullYear() - BACKTEST_YEARS_BACK);
            const backDate = today.toISOString().slice(0, 10);
            return backDate < earliest ? earliest : backDate;
          }
          // Keep the user's chosen date, just clamp it into the newly
          // loaded (possibly shorter/longer) history's range.
          if (prev < earliest) return earliest;
          if (prev > latest) return latest;
          return prev;
        });
      })
      .catch((e) => setFetchError(e.message))
      .finally(() => setLoading(false));
  }, [symbol, tf]);

  const minDate = chartData?.candles?.[0]?.time || "";
  const maxDate = chartData?.candles?.[chartData.candles.length - 1]?.time || "";

  // Recompute automatically whenever the loaded data, start date, or
  // capital changes -- no explicit "run" action needed.
  const result =
    chartData?.candles?.length && startDate
      ? runCdcBacktest(chartData.candles, { startDate, initialCapital: Number(capital) })
      : null;

  if (!symbol) return null;

  const tfLabel = TF_OPTIONS.find((o) => o.value === tf)?.label || tf;

  return (
    <div className="backtest-panel">
      <div className="section-title">
        Backtest — CDC Action Zone ({tfLabel}) — {symbol}
      </div>
      <div style={{ padding: "8px 12px", display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
          <label style={{ display: "flex", flexDirection: "column", fontSize: 11, gap: 3 }}>
            Timeframe
            <select value={tf} onChange={(e) => setTf(e.target.value)}>
              {TF_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
          </label>
        </div>
        {loading && <div className="meta">Loading {tfLabel.toLowerCase()} history for {symbol}…</div>}
        {fetchError && <div className="error">{fetchError}</div>}
        {!loading && !fetchError && chartData && (
          <>
            <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
              <label style={{ display: "flex", flexDirection: "column", fontSize: 11, gap: 3 }}>
                Start Date
                <input
                  type="date"
                  value={startDate}
                  min={minDate}
                  max={maxDate}
                  onChange={(e) => setStartDate(e.target.value)}
                />
              </label>
              <label style={{ display: "flex", flexDirection: "column", fontSize: 11, gap: 3 }}>
                Initial Capital ($)
                <input
                  type="number"
                  min="1"
                  step="100"
                  value={capital}
                  onChange={(e) => setCapital(e.target.value)}
                />
              </label>
            </div>

              {result && result.error && <div className="error">{result.error}</div>}
              {result && !result.error && (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <div style={{ display: "flex", gap: 24, flexWrap: "wrap", fontSize: 12 }}>
                    <div>
                      <div className="meta">Period</div>
                      <strong>{result.startDate} → {result.endDate}</strong>
                    </div>
                    <div>
                      <div className="meta">Final Value {result.stillHolding ? "(mark-to-market, still holding)" : ""}</div>
                      <strong>{fmtMoney(result.finalValue)}</strong>
                    </div>
                    <div>
                      <div className="meta">Strategy Return</div>
                      <strong style={{ color: result.returnPct >= 0 ? "#26a269" : "#e01b24" }}>
                        {fmtPct(result.returnPct)}
                      </strong>
                    </div>
                    <div>
                      <div className="meta">Buy &amp; Hold Return</div>
                      <strong style={{ color: result.buyHoldReturnPct >= 0 ? "#26a269" : "#e01b24" }}>
                        {fmtPct(result.buyHoldReturnPct)} ({fmtMoney(result.buyHoldFinalValue)})
                      </strong>
                    </div>
                    <div>
                      <div className="meta">Trades</div>
                      <strong>{result.numTrades}</strong>
                    </div>
                  </div>

                  {result.trades.length > 0 && (
                    <div style={{ maxHeight: 180, overflowY: "auto" }}>
                      <table style={{ width: "100%", fontSize: 11 }}>
                        <thead>
                          <tr>
                            <th>Date</th>
                            <th>Action</th>
                            <th>Price</th>
                            <th>Shares</th>
                            <th>Value</th>
                          </tr>
                        </thead>
                        <tbody>
                          {result.trades.map((t, i) => (
                            <tr key={i}>
                              <td>{t.date}</td>
                              <td style={{ color: t.type === "BUY" ? "#26a269" : "#e01b24" }}>{t.type}</td>
                              <td>{fmtMoney(t.price)}</td>
                              <td>{t.shares.toFixed(4)}</td>
                              <td>{fmtMoney(t.value)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
    </div>
  );
}
