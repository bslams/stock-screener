import React, { useEffect, useRef, useState } from "react";
import { createChart, CrosshairMode } from "lightweight-charts";
import { ema, macd, rsi, vpvr, cdcActionZone, CDC_ZONE_COLORS } from "../lib/indicators.js";
import { fetchValuation } from "../api.js";
import { buildTtm, stepOnto, lerpOnto, derivedPE, derivedPB, lagSeries } from "../lib/valuation.js";

// Fixed flex weights for the fundamentals panes appended below RSI.
const EPS_FLEX = 0.15;
const PE_FLEX = 0.15;
const PB_FLEX = 0.15;

const CHART_BG = "#0e1117";
const GRID = "#1c2230";
const TEXT = "#8b949e";

// Height of each draggable divider (must match the inline flex basis below,
// otherwise the panes are sized against a wrong "available" height and the
// bottom of each chart -- including its time axis -- gets clipped).
const DIVIDER_PX = 14;
const DIVIDER_TOTAL = DIVIDER_PX * 2;

// Reserving the same price-scale width on every pane keeps the three time
// axes pixel-aligned even though price/MACD/RSI values have very different
// label widths.
const PRICE_SCALE_MIN_WIDTH = 80;

// Default zoom: 5 years back for every timeframe (clamped to the symbol's
// available history -- recent listings like VLTO have less than that).
const DEFAULT_VISIBLE_DAYS = 5 * 365;

function baseOptions(height) {
  return {
    height,
    layout: { background: { color: CHART_BG }, textColor: TEXT },
    grid: { vertLines: { color: GRID }, horzLines: { color: GRID } },
    timeScale: { borderColor: GRID, timeVisible: false },
    rightPriceScale: { borderColor: GRID, minimumWidth: PRICE_SCALE_MIN_WIDTH },
    crosshair: { mode: CrosshairMode.Normal },
  };
}

const TIMEFRAME_OPTIONS = [
  { value: "1d", label: "D", title: "Day" },
  { value: "1wk", label: "W", title: "Week" },
  { value: "1mo", label: "M", title: "Month" },
];

export default function ChartView({ data, criteria, onTimeframeChange }) {
  const priceRef = useRef(null);
  const macdRef = useRef(null);
  const rsiRef = useRef(null);
  const pricePaneRef = useRef(null);
  const macdPaneRef = useRef(null);
  const rsiPaneRef = useRef(null);
  const epsRef = useRef(null);
  const peRef = useRef(null);
  const epsPaneRef = useRef(null);
  const pePaneRef = useRef(null);
  const pbRef = useRef(null);
  const pbPaneRef = useRef(null);
  const [valuation, setValuation] = useState(null);
  const [valuationError, setValuationError] = useState(null);
  const vpvrCanvasRef = useRef(null);
  const containerRef = useRef(null);
  const objs = useRef({});

  // use proportions so layout remains responsive. Proportions sum to 1.
  const DEFAULT_PROPORTIONS = { price: 0.6, macd: 0.2, rsi: 0.2 };
  const STORAGE_KEY = "chart_heights_v1"; // still reuse key (stores proportions)

  // load persisted proportions (fractions) if available
  const [proportions, setProportions] = useState(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed.price === "number") return parsed;
      }
    } catch (e) {
      // ignore
    }
    return DEFAULT_PROPORTIONS;
  });

  const proportionsRef = useRef(proportions);

  // Expand the chart stack to fill the whole browser window (Esc to exit).
  const [expanded, setExpanded] = useState(false);
  useEffect(() => {
    if (!expanded) return;
    const onKey = (e) => { if (e.key === "Escape") setExpanded(false); };
    document.addEventListener("keydown", onKey);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prevOverflow;
    };
  }, [expanded]);

  const [draggingDivider, setDraggingDivider] = useState(null);
  const [lastY, setLastY] = useState(0);

  // Build / rebuild charts when the selected symbol changes.
  useEffect(() => {
    // create charts with a safe default height; ResizeObserver will apply real sizes
    const priceChart = createChart(priceRef.current, baseOptions(200));
    const macdChart = createChart(macdRef.current, baseOptions(120));
    const rsiChart = createChart(rsiRef.current, baseOptions(120));

    const candleSeries = priceChart.addCandlestickSeries({
      upColor: "#26a269", downColor: "#e01b24",
      wickUpColor: "#26a269", wickDownColor: "#e01b24", borderVisible: false,
    });
    const emaFastSeries = priceChart.addLineSeries({ color: "#f5c518", lineWidth: 2, priceLineVisible: false });
    const emaSlowSeries = priceChart.addLineSeries({ color: "#58a6ff", lineWidth: 2, priceLineVisible: false });

    const macdHist = macdChart.addHistogramSeries({ priceLineVisible: false });
    const macdLineS = macdChart.addLineSeries({ color: "#58a6ff", lineWidth: 1, priceLineVisible: false });
    const macdSignalS = macdChart.addLineSeries({ color: "#f5c518", lineWidth: 1, priceLineVisible: false });

    const rsiSeries = rsiChart.addLineSeries({ color: "#c678dd", lineWidth: 1, priceLineVisible: false });
    rsiSeries.createPriceLine({ price: 70, color: "#e01b24", lineStyle: 2, lineWidth: 1 });
    rsiSeries.createPriceLine({ price: 30, color: "#26a269", lineStyle: 2, lineWidth: 1 });

    const epsChart = createChart(epsRef.current, baseOptions(100));
    const epsQSeries = epsChart.addLineSeries({ color: "#26a269", lineWidth: 1, priceLineVisible: false });
    const epsTtmSeries = epsChart.addLineSeries({ color: "#f5c518", lineWidth: 1, priceLineVisible: false });

    const peChart = createChart(peRef.current, baseOptions(100));
    const peDerivedSeries = peChart.addLineSeries({ color: "#58a6ff", lineWidth: 1, priceLineVisible: false });
    const peForwardSeries = peChart.addLineSeries({ color: "#c678dd", lineWidth: 1, priceLineVisible: false });

    const pbChart = createChart(pbRef.current, baseOptions(100));
    const pbSeries = pbChart.addLineSeries({ color: "#2ec4b6", lineWidth: 1, priceLineVisible: false });

    objs.current = {
      priceChart, macdChart, rsiChart, epsChart, peChart, pbChart,
      candleSeries, emaFastSeries, emaSlowSeries,
      macdHist, macdLineS, macdSignalS, rsiSeries,
      epsQSeries, epsTtmSeries, peDerivedSeries, peForwardSeries, pbSeries,
    };

    // Sync time scales across all panes.
    const charts = [priceChart, macdChart, rsiChart, epsChart, peChart, pbChart];
    let syncing = false;
    const sync = (src) => (range) => {
      if (syncing || !range) return;
      syncing = true;
      charts.forEach((c) => { if (c !== src) c.timeScale().setVisibleLogicalRange(range); });
      syncing = false;
    };
    charts.forEach((c) => c.timeScale().subscribeVisibleLogicalRangeChange(sync(c)));

    // VPVR overlay redraw hook.
    const redrawVPVR = () => drawVPVR(objs.current, vpvrCanvasRef.current, priceRef.current, criteriaRef.current, dataRef.current);
    priceChart.timeScale().subscribeVisibleLogicalRangeChange(redrawVPVR);
    objs.current.redrawVPVR = redrawVPVR;

    // Size each chart from the *measured* height of its pane wrapper. The
    // panes are laid out by flex (proportions below), so deriving heights
    // from arithmetic instead drifted out of sync with the real layout and
    // clipped the bottom of each chart -- which is where the time axis of
    // the price pane lives, making it invisible until the user resized.
    const applySizes = () => {
      const w = pricePaneRef.current?.clientWidth || priceRef.current?.clientWidth || 600;
      const panes = [
        [priceChart, pricePaneRef.current],
        [macdChart, macdPaneRef.current],
        [rsiChart, rsiPaneRef.current],
        [epsChart, epsPaneRef.current],
        [peChart, pePaneRef.current],
        [pbChart, pbPaneRef.current],
      ];
      for (const [chart, pane] of panes) {
        if (!pane) continue;
        const height = Math.max(40, Math.floor(pane.clientHeight));
        chart.applyOptions({ width: w, height });
      }
    };
    objs.current.applySizes = applySizes;

    const ro = new ResizeObserver(() => {
      applySizes();
      redrawVPVR();
    });
    ro.observe(containerRef.current);
    [pricePaneRef, macdPaneRef, rsiPaneRef, epsPaneRef, pePaneRef, pbPaneRef].forEach((r) => {
      if (r.current) ro.observe(r.current);
    });
    applySizes();

    return () => {
      ro.disconnect();
      charts.forEach((c) => c.remove());
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data.symbol]);

  // Fetch EPS / P/E history for the selected symbol.
  useEffect(() => {
    let cancelled = false;
    setValuation(null);
    setValuationError(null);
    fetchValuation(data.symbol)
      .then((v) => !cancelled && setValuation(v))
      .catch((e) => !cancelled && setValuationError(e.message));
    return () => { cancelled = true; };
  }, [data.symbol]);

  // Push EPS / P/E series, mapped onto candle times so the panes stay
  // aligned (by logical index) with the price chart.
  useEffect(() => {
    const o = objs.current;
    if (!o.epsChart) return;
    const times = data.candles.map((c) => c.time);
    const closes = data.candles.map((c) => c.close);
    const toLine = (arr) =>
      arr.map((v, i) => (v == null ? { time: times[i] } : { time: times[i], value: v }));

    if (!valuation) {
      [o.epsQSeries, o.epsTtmSeries, o.peDerivedSeries, o.peForwardSeries, o.pbSeries]
        .forEach((sr) => sr.setData(times.map((time) => ({ time }))));
    } else {
      const ttmSeries = buildTtm(valuation);
      o.epsQSeries.setData(toLine(lerpOnto(times, valuation.eps_quarterly)));
      o.epsTtmSeries.setData(toLine(lerpOnto(times, ttmSeries)));
      // Price-derived P/E uses the last *reported* TTM EPS (no look-ahead).
      o.peDerivedSeries.setData(toLine(derivedPE(closes, stepOnto(times, lagSeries(ttmSeries)))));
      o.peForwardSeries.setData(toLine(lerpOnto(times, valuation.pe_forward)));
      o.pbSeries.setData(toLine(derivedPB(closes, stepOnto(times, lagSeries(valuation.bvps)))));
    }
    const range = o.priceChart.timeScale().getVisibleLogicalRange();
    if (range) {
      o.epsChart.timeScale().setVisibleLogicalRange(range);
      o.peChart.timeScale().setVisibleLogicalRange(range);
      o.pbChart.timeScale().setVisibleLogicalRange(range);
    }
  }, [data, valuation]);

  // Keep latest data/criteria available to async redraw callbacks.
  const dataRef = useRef(data);
  const criteriaRef = useRef(criteria);
  dataRef.current = data;
  criteriaRef.current = criteria;

  // Handle divider dragging for independent chart resizing
  useEffect(() => {
    if (!draggingDivider) return;

    const handleMouseMove = (e) => {
      const deltaY = e.clientY - lastY;
      setLastY(e.clientY);

      // compute available vertical space (exclude metas & dividers)
      const h = containerRef.current?.clientHeight || 0;
      let metaTotal = 0;
      try {
        const metas = containerRef.current.querySelectorAll(".meta");
        metas.forEach((m) => (metaTotal += m.clientHeight || 0));
      } catch (err) {}
      const dividerTotal = DIVIDER_TOTAL; // using larger divider height
      const fundamentalsPx =
        (epsPaneRef.current?.clientHeight || 0) + (pePaneRef.current?.clientHeight || 0) + (pbPaneRef.current?.clientHeight || 0);
      const available = Math.max(1, h - metaTotal - dividerTotal - fundamentalsPx);

      // current pixels for panes
      const cur = {
        price: Math.floor(available * proportionsRef.current.price),
        macd: Math.floor(available * proportionsRef.current.macd),
        rsi: Math.floor(available * proportionsRef.current.rsi),
      };

      const MIN = { price: 120, macd: 80, rsi: 80 };

      let newPx = { ...cur };
      if (draggingDivider === "price-macd") {
        newPx.price = Math.max(MIN.price, cur.price + deltaY);
        newPx.macd = Math.max(MIN.macd, cur.macd - deltaY);
      } else if (draggingDivider === "macd-rsi") {
        newPx.macd = Math.max(MIN.macd, cur.macd + deltaY);
        newPx.rsi = Math.max(MIN.rsi, cur.rsi - deltaY);
      }

      // ensure total doesn't exceed available; if so, clamp
      let sum = newPx.price + newPx.macd + newPx.rsi;
      if (sum > available) {
        // reduce proportionally from those above min
        let over = sum - available;
        const adjustable = [
          { k: "price", v: newPx.price, min: MIN.price },
          { k: "macd", v: newPx.macd, min: MIN.macd },
          { k: "rsi", v: newPx.rsi, min: MIN.rsi },
        ];
        let totalAdjustable = adjustable.reduce((s, a) => s + Math.max(0, a.v - a.min), 0);
        if (totalAdjustable > 0) {
          for (const a of adjustable) {
            const canReduce = Math.max(0, a.v - a.min);
            const take = Math.min(canReduce, Math.floor((canReduce / totalAdjustable) * over));
            newPx[a.k] = a.v - take;
            over -= take;
          }
        }
      }

      // convert back to proportions and save
      const newProportions = {
        price: newPx.price / available,
        macd: newPx.macd / available,
        rsi: newPx.rsi / available,
      };
      const s = newProportions.price + newProportions.macd + newProportions.rsi || 1;
      const normalized = { price: newProportions.price / s, macd: newProportions.macd / s, rsi: newProportions.rsi / s };
      proportionsRef.current = normalized;
      setProportions(normalized);
    };

    const handleMouseUp = () => {
      setDraggingDivider(null);
      document.body.style.cursor = "auto";
      document.body.style.userSelect = "auto";
    };

    document.addEventListener("mousemove", handleMouseMove);
    document.addEventListener("mouseup", handleMouseUp);

    return () => {
      document.removeEventListener("mousemove", handleMouseMove);
      document.removeEventListener("mouseup", handleMouseUp);
    };
  }, [draggingDivider, lastY]);

  // When heights change (e.g. from dragging), update chart sizes immediately
  useEffect(() => {
    const o = objs.current;
    if (!o || !o.priceChart) return;
    // keep ref in sync
    proportionsRef.current = proportions;

    // Re-measure after the browser has applied the new flex sizes.
    requestAnimationFrame(() => {
      if (o.applySizes) o.applySizes();
      if (o.redrawVPVR) o.redrawVPVR();
    });
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(proportions));
    } catch (e) {}
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [proportions.price, proportions.macd, proportions.rsi]);

  // Recompute + push series whenever data or criteria change.
  useEffect(() => {
    const o = objs.current;
    if (!o.candleSeries) return;
    const candles = data.candles;
    const closes = candles.map((c) => c.close);
    const times = candles.map((c) => c.time);

    if (criteria.cdcActionZone) {
      const { zones, buy, sell } = cdcActionZone(closes);
      o.candleSeries.setData(candles.map((c, i) => {
        const color = CDC_ZONE_COLORS[zones[i]] || CDC_ZONE_COLORS.neutral;
        return {
          time: c.time, open: c.open, high: c.high, low: c.low, close: c.close,
          color, wickColor: color, borderColor: color,
        };
      }));
      o.candleSeries.setMarkers(
        candles.reduce((acc, c, i) => {
          if (buy[i]) acc.push({ time: c.time, position: "belowBar", color: CDC_ZONE_COLORS.green, shape: "arrowUp", text: "BUY" });
          if (sell[i]) acc.push({ time: c.time, position: "aboveBar", color: CDC_ZONE_COLORS.red, shape: "arrowDown", text: "SELL" });
          return acc;
        }, [])
      );
    } else {
      o.candleSeries.setData(candles.map((c) => ({
        time: c.time, open: c.open, high: c.high, low: c.low, close: c.close,
      })));
      o.candleSeries.setMarkers([]);
    }

    // Warm-up bars (EMA/MACD/RSI have none for the first N candles) are
    // emitted as *whitespace* points rather than dropped: every pane must
    // share the same first bar, otherwise a synced logical range maps to
    // different dates per pane and the RSI/MACD time axes drift out of
    // alignment with the price chart.
    const toLine = (arr) =>
      arr.map((v, i) => (v == null ? { time: times[i] } : { time: times[i], value: v }));

    o.emaFastSeries.setData(toLine(ema(closes, criteria.emaFast)));
    o.emaSlowSeries.setData(toLine(ema(closes, criteria.emaSlow)));

    const m = macd(closes);
    o.macdLineS.setData(toLine(m.macdLine));
    o.macdSignalS.setData(toLine(m.signalLine));
    o.macdHist.setData(
      m.hist.map((v, i) =>
        v == null
          ? { time: times[i] }
          : { time: times[i], value: v, color: v >= 0 ? "#26a269" : "#e01b24" }
      )
    );

    o.rsiSeries.setData(toLine(rsi(closes, criteria.rsiPeriod)));

    // Default-zoom to the last 5 years for every timeframe even though the
    // full warm-up history is loaded -- this keeps EMA/RSI/MACD correctly
    // converged (like TradingView) while the user can still scroll back.
    // The window is clamped to the symbol's own history: recent listings
    // (e.g. VLTO, first traded 2023) have less than 5 years of candles and a
    // `from` before their first bar renders an empty chart.
    const ts = o.priceChart.timeScale();
    if (times.length) {
      const firstTime = times[0];
      const lastTime = times[times.length - 1];
      const fromDate = new Date(
        new Date(lastTime).getTime() - DEFAULT_VISIBLE_DAYS * 86400000
      )
        .toISOString()
        .slice(0, 10);
      if (fromDate <= firstTime) {
        ts.fitContent();
      } else {
        try {
          ts.setVisibleRange({ from: fromDate, to: lastTime });
        } catch (e) {
          ts.fitContent();
        }
      }
    } else {
      ts.fitContent();
    }
    if (o.redrawVPVR) requestAnimationFrame(o.redrawVPVR);
  }, [data, criteria.emaFast, criteria.emaSlow, criteria.rsiPeriod, criteria.vpvrRows, criteria.cdcActionZone]);

  return (
    <div
      className="charts"
      ref={containerRef}
      style={{
        display: "flex",
        flexDirection: "column",
        width: "100%",
        height: "100%",
        overflowX: "hidden",
        overflowY: "auto",
        ...(expanded
          ? { position: "fixed", inset: 0, width: "100vw", height: "100vh", zIndex: 1000, background: CHART_BG }
          : null),
      }}
    >
      <div className="meta" style={{ flex: "0 0 auto", padding: "6px 16px", position: "relative", paddingRight: 150 }}>
        {/* Timeframe selector (D / W / M), on the chart next to the expand icon */}
        <div
          role="group"
          aria-label="Timeframe"
          style={{ position: "absolute", top: 4, right: 46, display: "flex", border: "1px solid var(--border)", borderRadius: 4, overflow: "hidden" }}
        >
          {TIMEFRAME_OPTIONS.map((o) => {
            const active = (criteria.timeframe || "1wk") === o.value;
            return (
              <button
                key={o.value}
                type="button"
                title={o.title}
                aria-pressed={active}
                onClick={() => !active && onTimeframeChange && onTimeframeChange(o.value)}
                style={{
                  height: 20, minWidth: 28, padding: "0 8px", border: "none",
                  borderLeft: o.value === "1d" ? "none" : "1px solid var(--border)",
                  background: active ? "var(--accent)" : "transparent",
                  color: active ? "#041225" : "var(--text)",
                  fontWeight: active ? 700 : 400, fontSize: 11, cursor: active ? "default" : "pointer",
                }}
              >
                {o.label}
              </button>
            );
          })}
        </div>
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          title={expanded ? "Exit full screen (Esc)" : "Expand chart to full screen"}
          aria-label={expanded ? "Exit full screen" : "Expand chart to full screen"}
          style={{
            position: "absolute", top: 4, right: 12, width: 26, height: 22,
            display: "flex", alignItems: "center", justifyContent: "center",
            background: "transparent", border: "1px solid var(--border)", borderRadius: 4,
            color: "var(--text)", cursor: "pointer", padding: 0,
          }}
        >
          {expanded ? (
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M9 3v6H3M15 3v6h6M9 21v-6H3M15 21v-6h6" />
            </svg>
          ) : (
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 9V3h6M21 9V3h-6M3 15v6h6M21 15v6h-6" />
            </svg>
          )}
        </button>
        <b>{data.symbol}</b> — {data.name} · {data.timeframe_label || "Week"} ·
        Drawdown{" "}
        <span style={{ color: "#ff6b6b" }}>{data.stats?.drawdown_pct}%</span>{" "}
        (peak {data.stats?.peak} on {data.stats?.peak_date})
        {data.stats?.dilution_date && (
          <span style={{ color: "#f5c518" }}>
            {" "}
            · post-dilution since {data.stats.dilution_date}
          </span>
        )}
      </div>
      <div ref={pricePaneRef} style={{ position: "relative", flex: `${proportions.price} 1 0`, minHeight: 140, overflow: "hidden" }}>
        <div ref={priceRef} />
        <canvas
          ref={vpvrCanvasRef}
          style={{ position: "absolute", top: 0, left: 0, pointerEvents: "none" }}
        />
      </div>
      {/* Divider between Price and MACD */}
      <div
        role="separator"
        aria-orientation="horizontal"
        tabIndex={0}
        aria-label="Resize price and MACD"
        style={{
          flex: "0 0 14px",
          background: "transparent",
          cursor: "row-resize",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          transition: draggingDivider === "price-macd" ? "none" : "background 0.2s",
        }}
        onMouseDown={(e) => {
          setDraggingDivider("price-macd");
          setLastY(e.clientY);
          document.body.style.cursor = "row-resize";
          document.body.style.userSelect = "none";
        }}
        onDoubleClick={() => {
          setProportions(DEFAULT_PROPORTIONS);
          try { localStorage.setItem(STORAGE_KEY, JSON.stringify(DEFAULT_PROPORTIONS)); } catch (e) {}
        }}
      >
        <div style={{ width: 36, height: 6, borderRadius: 3, background: draggingDivider === "price-macd" ? "var(--accent)" : "var(--border)" }} />
      </div>
      <div className="meta" style={{ flex: "0 0 auto", padding: "2px 16px" }}>MACD (12, 26, 9)</div>
      <div ref={macdPaneRef} style={{ flex: `${proportions.macd} 1 0`, minHeight: 80, overflow: "hidden" }}>
        <div ref={macdRef} />
      </div>
      {/* Divider between MACD and RSI */}
      <div
        role="separator"
        aria-orientation="horizontal"
        tabIndex={0}
        aria-label="Resize MACD and RSI"
        style={{
          flex: "0 0 14px",
          background: "transparent",
          cursor: "row-resize",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          transition: draggingDivider === "macd-rsi" ? "none" : "background 0.2s",
        }}
        onMouseDown={(e) => {
          setDraggingDivider("macd-rsi");
          setLastY(e.clientY);
          document.body.style.cursor = "row-resize";
          document.body.style.userSelect = "none";
        }}
        onDoubleClick={() => {
          setProportions(DEFAULT_PROPORTIONS);
          try { localStorage.setItem(STORAGE_KEY, JSON.stringify(DEFAULT_PROPORTIONS)); } catch (e) {}
        }}
      >
        <div style={{ width: 36, height: 6, borderRadius: 3, background: draggingDivider === "macd-rsi" ? "var(--accent)" : "var(--border)" }} />
      </div>
      <div className="meta" style={{ flex: "0 0 auto", padding: "2px 16px" }}>RSI ({criteria.rsiPeriod})</div>
      <div ref={rsiPaneRef} style={{ flex: `${proportions.rsi} 1 0`, minHeight: 80, overflow: "hidden" }}>
        <div ref={rsiRef} />
      </div>
      <div className="meta" style={{ flex: "0 0 auto", padding: "2px 16px" }}>
        EPS — <span style={{ color: "#26a269" }}>Quarterly</span> ·{" "}
        <span style={{ color: "#f5c518" }}>TTM</span>
        {valuationError && <span style={{ color: "#ff6b6b" }}> · {valuationError}</span>}
      </div>
      <div ref={epsPaneRef} style={{ flex: `${EPS_FLEX} 1 0`, minHeight: 90, flexShrink: 0, overflow: "hidden" }}>
        <div ref={epsRef} />
      </div>
      <div className="meta" style={{ flex: "0 0 auto", padding: "2px 16px" }}>
        P/E — <span style={{ color: "#58a6ff" }}>Trailing</span> ·{" "}
        <span style={{ color: "#c678dd" }}>Forward (reported)</span>
      </div>
      <div ref={pePaneRef} style={{ flex: `${PE_FLEX} 1 0`, minHeight: 90, flexShrink: 0, overflow: "hidden" }}>
        <div ref={peRef} />
      </div>
      <div className="meta" style={{ flex: "0 0 auto", padding: "2px 16px" }}>
        P/BV — <span style={{ color: "#2ec4b6" }}>Price ÷ Book Value per Share</span>
      </div>
      <div ref={pbPaneRef} style={{ flex: `${PB_FLEX} 1 0`, minHeight: 90, flexShrink: 0, overflow: "hidden" }}>
        <div ref={pbRef} />
      </div>
    </div>
  );
}

// Draws horizontal VPVR bars on an overlay canvas aligned to the price scale.
// Green bars = bullish volume, Red bars = bearish volume, stacked horizontally
function drawVPVR(o, canvas, container, criteria, data) {
  if (!o.candleSeries || !canvas || !container) return;
  const w = container.clientWidth;
  const h = container.clientHeight;
  if (!w || !h) return;
  const dpr = window.devicePixelRatio || 1;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  canvas.style.width = w + "px";
  canvas.style.height = h + "px";
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  // "Visible Range" means visible: scope VPVR to whatever's actually on
  // screen, not the full loaded history (now that Day candles include a
  // decade of warm-up data for correct EMA/RSI/MACD, not just ~2y).
  let visibleCandles = data.candles;
  try {
    const range = o.priceChart.timeScale().getVisibleLogicalRange();
    if (range && data.candles.length) {
      const from = Math.max(0, Math.floor(range.from));
      const to = Math.min(data.candles.length - 1, Math.ceil(range.to));
      if (to > from) visibleCandles = data.candles.slice(from, to + 1);
    }
  } catch (e) {
    // ignore -- fall back to the full candle set
  }

  const { bins, max } = vpvr(visibleCandles, criteria.vpvrRows);
  if (!bins.length || !max) return;

  const maxBarW = w * 0.22; // occupy left ~22% of the chart width

  for (const b of bins) {
    const y = o.candleSeries.priceToCoordinate(b.price);
    if (y == null) continue;

    const barH = Math.max(1, (h / bins.length) * 0.9);
    if (!b.volume) continue;

    let xPos = 0; // current x position for stacking

    // Draw bullish (up) volume in green
    if (b.upVol > 0) {
      const barW = (b.upVol / max) * maxBarW;
      ctx.fillStyle = "#26a269"; // bullish green, solid
      ctx.fillRect(xPos, y - barH / 2, barW, barH);
      xPos += barW;
    }

    // Draw bearish (down) volume in red, stacked right after green
    if (b.downVol > 0) {
      const barW = (b.downVol / max) * maxBarW;
      ctx.fillStyle = "#e01b24"; // bearish red, solid
      ctx.fillRect(xPos, y - barH / 2, barW, barH);
    }
  }
}
