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
  const [useTrendFilter, setUseTrendFilter] = useState(true);
  const [useStopLoss, setUseStopLoss] = useState(false);
  const [stopLossPct, setStopLossPct] = useState(10);
  const [useRsiFilter, setUseRsiFilter] = useState(false);
  const [rsiMaxBuy, setRsiMaxBuy] = useState(50);

  // Load candles for the chosen backtest timeframe (independent of whatever
  // timeframe the main chart is showing) whenever the symbol changes or the
  // timeframe is switched. Switching timeframe (or symbol) must NOT reset
  // the user's chosen Start Date / Capital -- the default is only applied
  // once, the very first time (before the user has picked anything).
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
        setStartDate((prev) => {
          if (prev) return prev; // Keep whatever the user already chose, unrestricted.
          // First time only: default to 10 years before *today*.
          const today = new Date();
          today.setFullYear(today.getFullYear() - BACKTEST_YEARS_BACK);
          const backDate = today.toISOString().slice(0, 10);
          return backDate < earliest ? earliest : backDate;
        });
      })
      .catch((e) => setFetchError(e.message))
      .finally(() => setLoading(false));
  }, [symbol, tf]);

  // Recompute automatically whenever the loaded data, start date, capital,
  // or risk-management toggles change -- no explicit "run" action needed.
  const result =
    chartData?.candles?.length && startDate
      ? runCdcBacktest(chartData.candles, {
          startDate,
          initialCapital: Number(capital),
          useTrendFilter,
          useStopLoss,
          stopLossPct: Number(stopLossPct),
          useRsiFilter,
          rsiMaxBuy: Number(rsiMaxBuy),
        })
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
              <label style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 11 }} title="Only take a Buy signal when price is above the 200-period EMA -- skips buying into established downtrends, reducing (not eliminating) whipsaw losses.">
                <input
                  type="checkbox"
                  checked={useTrendFilter}
                  onChange={(e) => setUseTrendFilter(e.target.checked)}
                />
                Trend filter (EMA200)
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 11 }}>
                <input
                  type="checkbox"
                  checked={useStopLoss}
                  onChange={(e) => setUseStopLoss(e.target.checked)}
                />
                Stop-loss
              </label>
              {useStopLoss && (
                <label style={{ display: "flex", flexDirection: "column", fontSize: 11, gap: 3 }}>
                  Stop-loss %
                  <input
                    type="number"
                    min="0.5"
                    max="90"
                    step="0.5"
                    style={{ width: 70 }}
                    value={stopLossPct}
                    onChange={(e) => setStopLossPct(e.target.value)}
                  />
                </label>
              )}
              <label style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 11 }} title="Only take a Buy signal when RSI(14) is below this value -- skips buying when the stock is already overbought.">
                <input
                  type="checkbox"
                  checked={useRsiFilter}
                  onChange={(e) => setUseRsiFilter(e.target.checked)}
                />
                RSI14 filter, buy only if under
              </label>
              {useRsiFilter && (
                <label style={{ display: "flex", flexDirection: "column", fontSize: 11, gap: 3 }}>
                  RSI max
                  <input
                    type="number"
                    min="1"
                    max="99"
                    step="1"
                    style={{ width: 60 }}
                    value={rsiMaxBuy}
                    onChange={(e) => setRsiMaxBuy(e.target.value)}
                  />
                </label>
              )}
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

                  <div style={{ display: "flex", gap: 24, flexWrap: "wrap", fontSize: 12 }}>
                    <div>
                      <div className="meta">Win Rate ({result.roundTrips} round-trip{result.roundTrips === 1 ? "" : "s"})</div>
                      <strong>{result.winRatePct == null ? "-" : `${result.winRatePct.toFixed(0)}%`}</strong>
                    </div>
                    <div>
                      <div className="meta">Avg Win / Avg Loss</div>
                      <strong>
                        <span style={{ color: "#26a269" }}>{result.avgWinPct == null ? "-" : fmtPct(result.avgWinPct)}</span>
                        {" / "}
                        <span style={{ color: "#e01b24" }}>{result.avgLossPct == null ? "-" : fmtPct(result.avgLossPct)}</span>
                      </strong>
                    </div>
                    <div>
                      <div className="meta">Max Drawdown</div>
                      <strong style={{ color: "#e01b24" }}>-{result.maxDrawdownPct.toFixed(2)}%</strong>
                    </div>
                  </div>
                  <div className="meta" style={{ fontSize: 11 }}>
                    No strategy or setting combination can guarantee a 100% win rate. These stats describe
                    this symbol/period's historical results only -- not a promise about the future.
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
                              <td style={{ color: t.type === "BUY" ? "#26a269" : "#e01b24" }}>
                                {t.type}{t.reason === "stop-loss" ? " (stop-loss)" : ""}
                              </td>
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
