import React, { useEffect, useRef } from "react";
import { createChart, CrosshairMode } from "lightweight-charts";
import { ema, macd, rsi, vpvr } from "../lib/indicators.js";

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
  const objs = useRef({});

  // Build / rebuild charts when the selected symbol changes.
  useEffect(() => {
    const priceChart = createChart(priceRef.current, baseOptions(360));
    const macdChart = createChart(macdRef.current, baseOptions(140));
    const rsiChart = createChart(rsiRef.current, baseOptions(140));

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
      priceChart.applyOptions({ width: w });
      macdChart.applyOptions({ width: w });
      rsiChart.applyOptions({ width: w });
      redrawVPVR();
    });
    ro.observe(priceRef.current);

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

  // Recompute + push series whenever data or criteria change.
  useEffect(() => {
    const o = objs.current;
    if (!o.candleSeries) return;
    const candles = data.candles;
    const closes = candles.map((c) => c.close);
    const times = candles.map((c) => c.time);

    o.candleSeries.setData(candles.map((c) => ({
      time: c.time, open: c.open, high: c.high, low: c.low, close: c.close,
    })));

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

    o.priceChart.timeScale().fitContent();
    if (o.redrawVPVR) requestAnimationFrame(o.redrawVPVR);
  }, [data, criteria.emaFast, criteria.emaSlow, criteria.rsiPeriod, criteria.vpvrRows]);

  return (
    <div className="charts">
      <div className="meta" style={{ padding: "6px 16px" }}>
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
      <div style={{ position: "relative" }}>
        <div ref={priceRef} />
        <canvas
          ref={vpvrCanvasRef}
          style={{ position: "absolute", top: 0, left: 0, pointerEvents: "none" }}
        />
      </div>
      <div className="meta" style={{ padding: "2px 16px" }}>MACD (12, 26, 9)</div>
      <div ref={macdRef} />
      <div className="meta" style={{ padding: "2px 16px" }}>RSI ({criteria.rsiPeriod})</div>
      <div ref={rsiRef} />
    </div>
  );
}

// Draws horizontal VPVR bars on an overlay canvas aligned to the price scale.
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

  const { bins, max } = vpvr(data.candles, criteria.vpvrRows);
  if (!bins.length || !max) return;

  const maxBarW = w * 0.22; // occupy left ~22% of the chart width
  ctx.fillStyle = "rgba(88,166,255,0.28)";
  for (const b of bins) {
    const y = o.candleSeries.priceToCoordinate(b.price);
    if (y == null) continue;
    const barW = (b.volume / max) * maxBarW;
    const barH = Math.max(1, (h / bins.length) * 0.9);
    ctx.fillRect(0, y - barH / 2, barW, barH);
  }
}
