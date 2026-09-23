import React, { useEffect, useRef, useState } from "react";
import { createChart, CrosshairMode } from "lightweight-charts";
import { ema, macd, rsi, vpvr, cdcActionZone, CDC_ZONE_COLORS } from "../lib/indicators.js";

const CHART_BG = "#0e1117";
const GRID = "#1c2230";
const TEXT = "#8b949e";

function baseOptions(height) {
  return {
    height,
    layout: { background: { color: CHART_BG }, textColor: TEXT },
    grid: { vertLines: { color: GRID }, horzLines: { color: GRID } },
    timeScale: { borderColor: GRID, timeVisible: false },
    rightPriceScale: { borderColor: GRID },
    crosshair: { mode: CrosshairMode.Normal },
  };
}

export default function ChartView({ data, criteria }) {
  const priceRef = useRef(null);
  const macdRef = useRef(null);
  const rsiRef = useRef(null);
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

    objs.current = {
      priceChart, macdChart, rsiChart,
      candleSeries, emaFastSeries, emaSlowSeries,
      macdHist, macdLineS, macdSignalS, rsiSeries,
    };

    // Sync time scales across the three panes.
    const charts = [priceChart, macdChart, rsiChart];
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

    const ro = new ResizeObserver(() => {
      const w = priceRef.current?.clientWidth || 600;
      const h = containerRef.current?.clientHeight || 0;

      // compute space used by metadata (titles) and dividers so we know
      // how much vertical space is available for the three chart panes
      let metaTotal = 0;
      try {
        const metas = containerRef.current.querySelectorAll(".meta");
        metas.forEach((m) => (metaTotal += m.clientHeight || 0));
      } catch (e) {
        metaTotal = 0;
      }
      const dividerTotal = 4 * 2; // two dividers at 4px each
      const available = Math.max(0, h - metaTotal - dividerTotal);

      // compute desired pixels from proportions
      const desiredPx = {
        price: Math.floor(available * (proportionsRef.current.price || 0)),
        macd: Math.floor(available * (proportionsRef.current.macd || 0)),
        rsi: Math.floor(available * (proportionsRef.current.rsi || 0)),
      };

      // Minimum heights for each pane (px)
      const MIN = { price: 120, macd: 80, rsi: 80 };

      let applied = { ...desiredPx };
      let sumApplied = applied.price + applied.macd + applied.rsi;

      if (sumApplied > available) {
        // scale down proportionally while respecting minimums
        const scale = available / sumApplied;
        applied.price = Math.max(MIN.price, Math.floor(applied.price * scale));
        applied.macd = Math.max(MIN.macd, Math.floor(applied.macd * scale));
        applied.rsi = Math.max(MIN.rsi, Math.floor(applied.rsi * scale));
        sumApplied = applied.price + applied.macd + applied.rsi;
        if (sumApplied > available) {
          // try to reduce from those above min
          let over = sumApplied - available;
          const adjustable = [
            { k: "price", v: applied.price, min: MIN.price },
            { k: "macd", v: applied.macd, min: MIN.macd },
            { k: "rsi", v: applied.rsi, min: MIN.rsi },
          ];
          let totalAdjustable = adjustable.reduce((s, a) => s + Math.max(0, a.v - a.min), 0);
          if (totalAdjustable > 0) {
            for (const a of adjustable) {
              const canReduce = Math.max(0, a.v - a.min);
              const take = Math.min(canReduce, Math.floor((canReduce / totalAdjustable) * over));
              applied[a.k] = a.v - take;
            }
            sumApplied = applied.price + applied.macd + applied.rsi;
            if (sumApplied > available) {
              applied.price = Math.max(MIN.price, applied.price - (sumApplied - available));
            }
          } else {
            applied = { ...MIN };
          }
        }
      }

      // apply sizes to charts
      priceChart.applyOptions({ width: w, height: applied.price });
      macdChart.applyOptions({ width: w, height: applied.macd });
      rsiChart.applyOptions({ width: w, height: applied.rsi });
      // update proportions state so DOM flex grows match
      const newProportions = {
        price: applied.price / Math.max(1, available),
        macd: applied.macd / Math.max(1, available),
        rsi: applied.rsi / Math.max(1, available),
      };
      // normalize to sum 1 (avoid rounding drift)
      const s = newProportions.price + newProportions.macd + newProportions.rsi || 1;
      const normalized = { price: newProportions.price / s, macd: newProportions.macd / s, rsi: newProportions.rsi / s };
      proportionsRef.current = normalized;
      setProportions(normalized);

      redrawVPVR();
    });
    ro.observe(containerRef.current);

    return () => {
      ro.disconnect();
      priceChart.remove();
      macdChart.remove();
      rsiChart.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data.symbol]);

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
      const dividerTotal = 14 * 2; // using larger divider height
      const available = Math.max(1, h - metaTotal - dividerTotal);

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

    // compute available pixels
    const h = containerRef.current?.clientHeight || 0;
    let metaTotal = 0;
    try {
      const metas = containerRef.current.querySelectorAll(".meta");
      metas.forEach((m) => (metaTotal += m.clientHeight || 0));
    } catch (e) {}
    const dividerTotal = 14 * 2;
    const available = Math.max(1, h - metaTotal - dividerTotal);

    const applied = {
      price: Math.max(120, Math.floor(available * (proportions.price || 0))),
      macd: Math.max(80, Math.floor(available * (proportions.macd || 0))),
      rsi: Math.max(80, Math.floor(available * (proportions.rsi || 0))),
    };
    const w = priceRef.current?.clientWidth || 600;
    o.priceChart.applyOptions({ width: w, height: applied.price });
    o.macdChart.applyOptions({ width: w, height: applied.macd });
    o.rsiChart.applyOptions({ width: w, height: applied.rsi });
    if (o.redrawVPVR) requestAnimationFrame(o.redrawVPVR);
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

    const toLine = (arr) =>
      arr.map((v, i) => (v == null ? null : { time: times[i], value: v })).filter(Boolean);

    o.emaFastSeries.setData(toLine(ema(closes, criteria.emaFast)));
    o.emaSlowSeries.setData(toLine(ema(closes, criteria.emaSlow)));

    const m = macd(closes);
    o.macdLineS.setData(toLine(m.macdLine));
    o.macdSignalS.setData(toLine(m.signalLine));
    o.macdHist.setData(
      m.hist.map((v, i) => (v == null ? null : {
        time: times[i], value: v, color: v >= 0 ? "#26a269" : "#e01b24",
      })).filter(Boolean)
    );

    o.rsiSeries.setData(toLine(rsi(closes, criteria.rsiPeriod)));

    // Default-zoom to the recent window the API suggests (e.g. ~2y for Day
    // candles) even though the full warm-up history is loaded -- this keeps
    // EMA/RSI/MACD correctly converged (like TradingView) while the user can
    // still scroll back to see more history.
    if (data.default_visible_days && times.length) {
      const lastTime = times[times.length - 1];
      const fromDate = new Date(
        new Date(lastTime).getTime() - data.default_visible_days * 86400000
      );
      o.priceChart.timeScale().setVisibleRange({
        from: fromDate.toISOString().slice(0, 10),
        to: lastTime,
      });
    } else {
      o.priceChart.timeScale().fitContent();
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
        overflow: "hidden",
      }}
    >
      <div className="meta" style={{ flex: "0 0 auto", padding: "6px 16px" }}>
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
      <div style={{ position: "relative", flex: `${proportions.price} 1 0`, minHeight: 120, overflow: "hidden" }}>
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
      <div style={{ flex: `${proportions.macd} 1 0`, minHeight: 80, overflow: "hidden" }}>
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
      <div style={{ flex: `${proportions.rsi} 1 0`, minHeight: 80, overflow: "hidden" }}>
        <div ref={rsiRef} />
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
