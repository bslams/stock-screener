import React, { useEffect, useMemo, useState } from "react";
import { fetchChart } from "../api.js";
import { runCdcBacktest, runPortfolioBacktest } from "../lib/backtest.js";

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

// Universe modes: what set of stocks the capital is spread across.
const MODE_SINGLE = "single";
const MODE_LIST = "list";
const MODE_SP500 = "sp500";

// Charts are fetched per symbol; a few in parallel keeps the whole S&P 500
// sweep reasonably fast without hammering the API (and its Redis cache).
const FETCH_CONCURRENCY = 6;

function parseSymbolList(text) {
  return [...new Set(
    String(text || "")
      .split(/[\s,;]+/)
      .map((s) => s.trim().toUpperCase())
      .filter(Boolean)
  )];
}

// Fetches candles for many symbols with bounded concurrency, reporting
// progress as it goes. Failures are collected, never thrown, so one bad
// ticker can't abort the whole basket.
async function fetchBasket(symbols, tf, onProgress) {
  const entries = [];
  const failed = [];
  let next = 0;
  let done = 0;
  async function worker() {
    while (next < symbols.length) {
      const sym = symbols[next++];
      try {
        const c = await fetchChart(sym, tf);
        if (c?.candles?.length) entries.push({ symbol: sym, candles: c.candles });
        else failed.push({ symbol: sym, error: "no candles" });
      } catch (e) {
        failed.push({ symbol: sym, error: e.message });
      }
      onProgress(++done, symbols.length);
    }
  }
  await Promise.all(
    Array.from({ length: Math.min(FETCH_CONCURRENCY, symbols.length) }, worker)
  );
  entries.sort((a, b) => a.symbol.localeCompare(b.symbol));
  return { entries, failed };
}

export default function BacktestPanel({ symbol, universe = [] }) {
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
  const [mode, setMode] = useState(MODE_SINGLE);
  const [listText, setListText] = useState("");
  // Basket candles are cached here so tweaking criteria re-computes
  // instantly without re-downloading hundreds of charts.
  const [basket, setBasket] = useState(null); // { tf, key, entries, failed }
  const [basketLoading, setBasketLoading] = useState(false);
  const [basketProgress, setBasketProgress] = useState({ done: 0, total: 0 });
  const [basketError, setBasketError] = useState(null);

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
  const opts = {
    startDate,
    initialCapital: Number(capital),
    useTrendFilter,
    useStopLoss,
    stopLossPct: Number(stopLossPct),
    useRsiFilter,
    rsiMaxBuy: Number(rsiMaxBuy),
  };

  const basketSymbols = useMemo(
    () => (mode === MODE_SP500 ? universe : mode === MODE_LIST ? parseSymbolList(listText) : []),
    [mode, listText, universe]
  );
  const basketKey = basketSymbols.join(",");
  const basketReady = basket && basket.tf === tf && basket.key === basketKey;

  const result = useMemo(() => {
    if (!startDate) return null;
    if (mode === MODE_SINGLE) {
      return chartData?.candles?.length ? runCdcBacktest(chartData.candles, opts) : null;
    }
    return basketReady ? runPortfolioBacktest(basket.entries, opts) : null;
  }, [
    mode, chartData, basket, basketReady, startDate, capital,
    useTrendFilter, useStopLoss, stopLossPct, useRsiFilter, rsiMaxBuy,
  ]);

  async function runBasket() {
    if (!basketSymbols.length) {
      setBasketError("Enter at least one symbol.");
      return;
    }
    setBasketError(null);
    setBasketLoading(true);
    setBasketProgress({ done: 0, total: basketSymbols.length });
    try {
      const { entries, failed } = await fetchBasket(basketSymbols, tf, (done, total) =>
        setBasketProgress({ done, total })
      );
      if (!entries.length) {
        setBasket(null);
        setBasketError("No price history could be loaded for any of those symbols.");
      } else {
        setBasket({ tf, key: basketKey, entries, failed });
      }
    } catch (e) {
      setBasketError(e.message);
    } finally {
      setBasketLoading(false);
    }
  }

  if (!symbol) return null;

  const tfLabel = TF_OPTIONS.find((o) => o.value === tf)?.label || tf;

  return (
    <div className="backtest-panel">
      <div className="section-title">
        Backtest — CDC Action Zone ({tfLabel}) —{" "}
        {mode === MODE_SINGLE
          ? symbol
          : mode === MODE_SP500
          ? `All S&P 500 (${universe.length})`
          : `Custom list (${basketSymbols.length})`}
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
          <label style={{ display: "flex", flexDirection: "column", fontSize: 11, gap: 3 }} title="Spread the capital equally across one stock, your own list, or the whole S&P 500, then compare the strategy's profit against buying the same basket once and holding.">
            Universe
            <select value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value={MODE_SINGLE}>Selected stock ({symbol})</option>
              <option value={MODE_LIST}>Target stock list</option>
              <option value={MODE_SP500}>All S&P 500 ({universe.length})</option>
            </select>
          </label>
          {mode === MODE_LIST && (
            <label style={{ display: "flex", flexDirection: "column", fontSize: 11, gap: 3, flex: "1 1 240px" }}>
              Symbols (comma or space separated)
              <input
                type="text"
                placeholder="AAPL, MSFT, NVDA"
                value={listText}
                onChange={(e) => setListText(e.target.value)}
              />
            </label>
          )}
          {mode !== MODE_SINGLE && (
            <button type="button" onClick={runBasket} disabled={basketLoading}>
              {basketLoading
                ? `Loading ${basketProgress.done}/${basketProgress.total}…`
                : basketReady
                ? "Reload data"
                : `Load ${basketSymbols.length || 0} symbol${basketSymbols.length === 1 ? "" : "s"}`}
            </button>
          )}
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

              {mode !== MODE_SINGLE && basketError && <div className="error">{basketError}</div>}
              {mode !== MODE_SINGLE && !basketReady && !basketLoading && !basketError && (
                <div className="meta">
                  {basketSymbols.length
                    ? `Click "Load ${basketSymbols.length} symbols" to download ${tfLabel.toLowerCase()} history and compare the strategy against buy & hold. Criteria changes after that recompute instantly.`
                    : "Enter one or more symbols to backtest as a basket."}
                </div>
              )}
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
                      <div className="meta">Monthly DCA Return ({result.dcaMonths} mo × {fmtMoney(result.dcaPerMonth)})</div>
                      <strong style={{ color: result.dcaReturnPct >= 0 ? "#26a269" : "#e01b24" }}>
                        {fmtPct(result.dcaReturnPct)} ({fmtMoney(result.dcaFinalValue)})
                      </strong>
                    </div>
                    <div>
                      <div className="meta">Trades</div>
                      <strong>{result.numTrades}</strong>
                    </div>
                    <div>
                      <div className="meta">Strategy vs Buy &amp; Hold</div>
                      <strong style={{ color: result.finalValue >= result.buyHoldFinalValue ? "#26a269" : "#e01b24" }}>
                        {result.finalValue >= result.buyHoldFinalValue ? "+" : ""}
                        {fmtMoney(result.finalValue - result.buyHoldFinalValue)}
                      </strong>
                    </div>
                    <div>
                      <div className="meta">Strategy vs Monthly DCA</div>
                      <strong style={{ color: result.finalValue >= result.dcaFinalValue ? "#26a269" : "#e01b24" }}>
                        {result.finalValue >= result.dcaFinalValue ? "+" : ""}
                        {fmtMoney(result.finalValue - result.dcaFinalValue)}
                      </strong>
                    </div>
                    {result.mode === "portfolio" && (
                      <div>
                        <div className="meta">Stocks funded (equal weight)</div>
                        <strong>
                          {result.symbolCount} × {fmtMoney(result.perSymbolCapital)}
                          {result.failed?.length ? ` (${result.failed.length} skipped)` : ""}
                        </strong>
                      </div>
                    )}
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

                  {result.mode === "portfolio" && (
                    <div style={{ maxHeight: 220, overflowY: "auto" }}>
                      <table style={{ width: "100%", fontSize: 11 }}>
                        <thead>
                          <tr>
                            <th>Symbol</th>
                            <th>Strategy</th>
                            <th>Buy &amp; Hold</th>
                            <th>DCA</th>
                            <th>Diff vs B&amp;H</th>
                            <th>Final</th>
                            <th>Trades</th>
                          </tr>
                        </thead>
                        <tbody>
                          {[...result.perSymbol]
                            .sort((a, b) => (b.returnPct - b.buyHoldReturnPct) - (a.returnPct - a.buyHoldReturnPct))
                            .map((r) => {
                              const diff = r.returnPct - r.buyHoldReturnPct;
                              return (
                                <tr key={r.symbol}>
                                  <td>{r.symbol}</td>
                                  <td style={{ color: r.returnPct >= 0 ? "#26a269" : "#e01b24" }}>{fmtPct(r.returnPct)}</td>
                                  <td style={{ color: r.buyHoldReturnPct >= 0 ? "#26a269" : "#e01b24" }}>{fmtPct(r.buyHoldReturnPct)}</td>
                                  <td style={{ color: r.dcaReturnPct >= 0 ? "#26a269" : "#e01b24" }}>{fmtPct(r.dcaReturnPct)}</td>
                                  <td style={{ color: diff >= 0 ? "#26a269" : "#e01b24" }}>{fmtPct(diff)}</td>
                                  <td>{fmtMoney(r.finalValue)}</td>
                                  <td>{r.numTrades}</td>
                                </tr>
                              );
                            })}
                        </tbody>
                      </table>
                      {result.failed?.length > 0 && (
                        <div className="meta" style={{ fontSize: 11 }}>
                          Skipped (no usable history): {result.failed.map((f) => f.symbol).join(", ")}
                        </div>
                      )}
                    </div>
                  )}

                  {result.trades?.length > 0 && (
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
