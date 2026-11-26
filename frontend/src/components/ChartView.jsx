import React, { useEffect, useMemo, useRef, useState } from "react";
import { createChart, CrosshairMode } from "lightweight-charts";
import { ema, macd, rsi, vpvr, cdcActionZone, CDC_ZONE_COLORS } from "../lib/indicators.js";
import { fetchValuation } from "../api.js";
import { buildTtm, stepOnto, stepIntoBars, lerpOnto, derivedPE, derivedPB, lagSeries, applySplit } from "../lib/valuation.js";

const CHART_BG = "#0e1117";
const GRID = "#1c2230";
const TEXT = "#8b949e";

// Same price-scale width on every pane keeps all time axes pixel-aligned.
const IS_TOUCH = typeof window !== "undefined" && window.matchMedia?.("(pointer: coarse)").matches;
const PRICE_SCALE_MIN_WIDTH = IS_TOUCH ? 56 : 80;

// Default zoom: 5 years back (clamped to the symbol's available history).
const DEFAULT_VISIBLE_DAYS = 5 * 365;

const TIMEFRAME_OPTIONS = [
  { value: "1d", label: "D", title: "Day" },
  { value: "1wk", label: "W", title: "Week" },
  { value: "1mo", label: "M", title: "Month" },
];

// Optional indicator panes shown under the price chart (user-selectable).
const PANES = [
  { key: "macd", label: "MACD" },
  { key: "rsi", label: "RSI" },
  { key: "eps", label: "EPS" },
  { key: "pe", label: "P/E" },
  { key: "pb", label: "P/BV" },
];
const ALL_KEYS = ["price", ...PANES.map((p) => p.key)];
const PANES_KEY = "chart_panes_v1";
const PRICE_WEIGHT_KEY = "chart_price_weight_v1";
const DEFAULT_PANES = ["macd", "rsi"];
const DEFAULT_PRICE_WEIGHT = 3;

const COLORS = {
  up: "#26a269",
  down: "#e01b24",
  emaFast: "#f5c518",
  emaSlow: "#58a6ff",
  macd: "#58a6ff",
  signal: "#f5c518",
  rsi: "#c678dd",
  epsQ: "#26a269",
  epsTtm: "#f5c518",
  pe: "#58a6ff",
  peFwd: "#c678dd",
  pb: "#2ec4b6",
};

function baseOptions(height) {
  return {
    height,
    layout: { background: { color: CHART_BG }, textColor: TEXT },
    grid: { vertLines: { color: GRID }, horzLines: { color: GRID } },
    timeScale: { borderColor: GRID, timeVisible: false },
    rightPriceScale: { borderColor: GRID, minimumWidth: PRICE_SCALE_MIN_WIDTH },
    crosshair: { mode: CrosshairMode.Normal },
    // On touch screens let vertical swipes scroll the page instead of the chart.
    handleScroll: { vertTouchDrag: !IS_TOUCH },
  };
}

function loadJSON(key, fallback, validate) {
  try {
    const v = JSON.parse(localStorage.getItem(key));
    if (validate(v)) return v;
  } catch {}
  return fallback;
}

// lightweight-charts reports string dates back as {year, month, day}.
function timeKey(t) {
  if (t == null) return null;
  if (typeof t === "string") return t;
  if (typeof t === "object" && t.year) {
    return `${t.year}-${String(t.month).padStart(2, "0")}-${String(t.day).padStart(2, "0")}`;
  }
  return null;
}

// Value at the hovered bar, or the latest non-null value when not hovering.
function valAt(arr, idx) {
  if (!arr) return null;
  if (idx != null) return arr[idx] ?? null;
  for (let i = arr.length - 1; i >= 0; i--) if (arr[i] != null) return arr[i];
  return null;
}

// Value at the hovered bar, or at the *latest* bar when not hovering. Used
// for price-derived ratios (P/E, P/BV): they are deliberately null while
// EPS / book value is negative or stale, and valAt's "last non-null"
// fallback would show a years-old ratio (e.g. a 2024 P/E for a company that
// is now loss-making).
function barAt(arr, idx) {
  if (!arr || !arr.length) return null;
  return (idx != null ? arr[idx] : arr[arr.length - 1]) ?? null;
}

const f2 = (v) => (v == null || Number.isNaN(v) ? "–" : Number(v).toFixed(2));

function Legend({ items }) {
  return (
    <span className="pane-legend">
      {items.map(([label, value, color]) => (
        <span key={label} style={{ color }}>
          {label} <b>{value}</b>
        </span>
      ))}
    </span>
  );
}

export default function ChartView({ data, criteria, onTimeframeChange, onCriteriaChange, loading }) {
  const containerRef = useRef(null);
  const vpvrCanvasRef = useRef(null);
  const objs = useRef({});

  // One wrapper (sized by flex) + one chart host per pane.
  const wrap = {
    price: useRef(null), macd: useRef(null), rsi: useRef(null),
    eps: useRef(null), pe: useRef(null), pb: useRef(null),
  };
  const host = {
    price: useRef(null), macd: useRef(null), rsi: useRef(null),
    eps: useRef(null), pe: useRef(null), pb: useRef(null),
  };

  const [panes, setPanes] = useState(() =>
    loadJSON(PANES_KEY, DEFAULT_PANES, (v) => Array.isArray(v) && v.every((k) => PANES.some((p) => p.key === k)))
  );
  const [priceWeight, setPriceWeight] = useState(() =>
    loadJSON(PRICE_WEIGHT_KEY, DEFAULT_PRICE_WEIGHT, (v) => typeof v === "number" && v > 0)
  );
  const [expanded, setExpanded] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [valuation, setValuation] = useState(null);
  const [valuationError, setValuationError] = useState(null);
  const [hoverTime, setHoverTime] = useState(null);

  // Latest data/criteria for async callbacks (VPVR redraw).
  const dataRef = useRef(data);
  const criteriaRef = useRef(criteria);
  dataRef.current = data;
  criteriaRef.current = criteria;

  useEffect(() => {
    try { localStorage.setItem(PANES_KEY, JSON.stringify(panes)); } catch {}
  }, [panes]);
  useEffect(() => {
    try { localStorage.setItem(PRICE_WEIGHT_KEY, JSON.stringify(priceWeight)); } catch {}
  }, [priceWeight]);

  // Esc exits full-window mode / closes settings.
  useEffect(() => {
    if (!expanded && !settingsOpen) return;
    const onKey = (e) => {
      if (e.key !== "Escape") return;
      if (settingsOpen) setSettingsOpen(false);
      else setExpanded(false);
    };
    document.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    if (expanded) document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [expanded, settingsOpen]);

  // ---- derived series (computed in render so legends/chips stay in sync) ----
  const times = useMemo(() => data.candles.map((c) => c.time), [data]);
  const closes = useMemo(() => data.candles.map((c) => c.close), [data]);
  const idxByTime = useMemo(() => new Map(times.map((t, i) => [t, i])), [times]);

  const ind = useMemo(() => {
    const m = macd(closes);
    return {
      emaFast: ema(closes, criteria.emaFast),
      emaSlow: ema(closes, criteria.emaSlow),
      macdLine: m.macdLine,
      signal: m.signalLine,
      hist: m.hist,
      rsi: rsi(closes, criteria.rsiPeriod),
    };
  }, [closes, criteria.emaFast, criteria.emaSlow, criteria.rsiPeriod]);

  // Market indices (Markets tab) have no EPS; their P/E and P/BV come from the
  // daily ETF snapshots saved by jobs/markets.py.
  const market = data.market || null;
  const fund = useMemo(() => {
    if (market) {
      const series = (k) => (market.history || []).filter((p) => p[k] != null).map((p) => ({ time: p.date, value: p[k] }));
      const none = times.map(() => null);
      return { epsQ: none, epsTtm: none, pe: stepIntoBars(times, series("pe")), peFwd: none, pb: stepIntoBars(times, series("pb")) };
    }
    if (!valuation || valuation.symbol !== data.symbol) return null;
    const v = applySplit(valuation, data.fundamentals?.split);
    const ttm = buildTtm(v);
    return {
      epsQ: lerpOnto(times, v.eps_quarterly),
      epsTtm: lerpOnto(times, ttm),
      // Price-derived ratios use the last *reported* figures (no look-ahead).
      pe: derivedPE(closes, stepOnto(times, lagSeries(ttm))),
      peFwd: lerpOnto(times, v.pe_forward),
      pb: derivedPB(closes, stepOnto(times, lagSeries(v.bvps || []))),
    };
  }, [market, valuation, data.symbol, data.fundamentals, times, closes]);

  // ---- statement dates (quarter / fiscal-year ends) ----
  // From the EPS history: each reported quarter is a statement; dates that are
  // also an annual EPS date are fiscal year ends ("FY"). Plus the screener's
  // latest statement in case Yahoo's EPS series hasn't caught up.
  const statements = useMemo(() => {
    if (market || !times.length) return [];
    const ok = valuation && valuation.symbol === data.symbol;
    const annual = new Set(ok ? (valuation.eps_annual || []).map((p) => p.time) : []);
    const dates = new Set([...(ok ? valuation.eps_quarterly || [] : []).map((p) => p.time), ...annual]);
    // The screener's date is the exact fiscal quarter end (e.g. 2026-10-02);
    // Yahoo's EPS series uses the month end (2026-09-30): same statement.
    const latest = data.fundamentals?.statement_date;
    if (latest) {
      for (const d of [...dates]) {
        if (Math.abs(Date.parse(d) - Date.parse(latest)) <= 10 * 86400000) {
          dates.delete(d);
          if (annual.has(d)) annual.add(latest);
        }
      }
      dates.add(latest);
    }
    const lastDate = [...dates].sort().pop();
    const stale = lastDate && (Date.now() - Date.parse(lastDate)) / 86400000 > 200;
    const out = [];
    for (const date of [...dates].sort()) {
      // The bar that contains the date: the last bar starting on or before it.
      let lo = 0, hi = times.length - 1, idx = -1;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (times[mid] <= date) { idx = mid; lo = mid + 1; } else hi = mid - 1;
      }
      if (idx < 0) continue;
      out.push({ date, idx, time: times[idx], kind: annual.has(date) ? "FY" : "Q", latest: date === lastDate, stale: date === lastDate && stale });
    }
    return out;
  }, [market, valuation, data.symbol, data.fundamentals, times]);

  // ---- build charts once per symbol ----
  useEffect(() => {
    const charts = {};
    for (const k of ALL_KEYS) charts[k] = createChart(host[k].current, baseOptions(k === "price" ? 240 : 100));

    const s = {};
    s.candle = charts.price.addCandlestickSeries({
      upColor: COLORS.up, downColor: COLORS.down,
      wickUpColor: COLORS.up, wickDownColor: COLORS.down, borderVisible: false,
    });
    s.emaFast = charts.price.addLineSeries({ color: COLORS.emaFast, lineWidth: 2, priceLineVisible: false });
    s.emaSlow = charts.price.addLineSeries({ color: COLORS.emaSlow, lineWidth: 2, priceLineVisible: false });

    s.macdHist = charts.macd.addHistogramSeries({ priceLineVisible: false });
    s.macdLine = charts.macd.addLineSeries({ color: COLORS.macd, lineWidth: 1, priceLineVisible: false });
    s.signal = charts.macd.addLineSeries({ color: COLORS.signal, lineWidth: 1, priceLineVisible: false });

    s.rsi = charts.rsi.addLineSeries({ color: COLORS.rsi, lineWidth: 1, priceLineVisible: false });
    s.rsi.createPriceLine({ price: 70, color: COLORS.down, lineStyle: 2, lineWidth: 1 });
    s.rsi.createPriceLine({ price: 30, color: COLORS.up, lineStyle: 2, lineWidth: 1 });

    s.epsQ = charts.eps.addLineSeries({ color: COLORS.epsQ, lineWidth: 1, priceLineVisible: false });
    s.epsTtm = charts.eps.addLineSeries({ color: COLORS.epsTtm, lineWidth: 1, priceLineVisible: false });

    s.pe = charts.pe.addLineSeries({ color: COLORS.pe, lineWidth: 1, priceLineVisible: false });
    s.peFwd = charts.pe.addLineSeries({ color: COLORS.peFwd, lineWidth: 1, priceLineVisible: false });

    s.pb = charts.pb.addLineSeries({ color: COLORS.pb, lineWidth: 1, priceLineVisible: false });

    objs.current = { charts, s };
    const list = Object.values(charts);

    // Sync visible range across panes.
    let syncing = false;
    const sync = (src) => (range) => {
      if (syncing || !range) return;
      syncing = true;
      list.forEach((c) => { if (c !== src) c.timeScale().setVisibleLogicalRange(range); });
      syncing = false;
    };
    list.forEach((c) => c.timeScale().subscribeVisibleLogicalRangeChange(sync(c)));

    // Sync crosshair across panes + drive the hover legends.
    const anchor = { price: s.candle, macd: s.macdLine, rsi: s.rsi, eps: s.epsTtm, pe: s.pe, pb: s.pb };
    let xsync = false;
    for (const [k, c] of Object.entries(charts)) {
      c.subscribeCrosshairMove((param) => {
        if (xsync) return;
        xsync = true;
        const t = param?.time;
        for (const [k2, c2] of Object.entries(charts)) {
          if (k2 === k) continue;
          try {
            if (t == null) c2.clearCrosshairPosition();
            else c2.setCrosshairPosition(NaN, t, anchor[k2]);
          } catch {}
        }
        xsync = false;
        setHoverTime(timeKey(t));
      });
    }

    const redrawVPVR = () =>
      drawVPVR(objs.current, vpvrCanvasRef.current, host.price.current, criteriaRef.current, dataRef.current);
    charts.price.timeScale().subscribeVisibleLogicalRangeChange(redrawVPVR);

    // lightweight-charts has no "price scale changed" event: dragging / zooming
    // the price axis or auto-scale moving it would leave the bars behind. Each
    // frame, check where two fixed prices land on screen and redraw when the
    // mapping (or the pane size) changed. Cheap: two coordinate lookups a frame.
    let vpvrKey = "";
    let vpvrFrame = 0;
    const watchPriceScale = () => {
      vpvrFrame = requestAnimationFrame(watchPriceScale);
      const o = objs.current;
      const el = host.price.current;
      if (!o.s?.candle || !el) return;
      const key = `${o.s.candle.priceToCoordinate(100)}|${o.s.candle.priceToCoordinate(1000)}|${el.clientWidth}|${el.clientHeight}`;
      if (key !== vpvrKey) {
        vpvrKey = key;
        redrawVPVR();
      }
    };
    vpvrFrame = requestAnimationFrame(watchPriceScale);

    // Size every visible pane from its flex wrapper; re-align ranges when a
    // pane becomes visible again (hidden panes keep their chart instance).
    const applySizes = () => {
      for (const k of ALL_KEYS) {
        const el = wrap[k].current;
        if (!el || el.offsetParent === null) continue;
        const w = el.clientWidth;
        const h = Math.max(40, Math.floor(el.clientHeight));
        if (w > 0) charts[k].applyOptions({ width: w, height: h });
      }
      const range = charts.price.timeScale().getVisibleLogicalRange();
      if (range) list.forEach((c) => { if (c !== charts.price) c.timeScale().setVisibleLogicalRange(range); });
    };
    objs.current.applySizes = applySizes;
    objs.current.redrawVPVR = redrawVPVR;

    const ro = new ResizeObserver(() => {
      applySizes();
      redrawVPVR();
    });
    ro.observe(containerRef.current);
    ALL_KEYS.forEach((k) => wrap[k].current && ro.observe(wrap[k].current));
    applySizes();

    return () => {
      cancelAnimationFrame(vpvrFrame);
      ro.disconnect();
      list.forEach((c) => c.remove());
      objs.current = {};
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data.symbol]);

  // ---- fetch fundamentals for EPS / P/E / P/BV ----
  const isMarket = !!market;
  useEffect(() => {
    let cancelled = false;
    setValuation(null);
    setValuationError(null);
    if (isMarket) return undefined;
    fetchValuation(data.symbol)
      .then((v) => !cancelled && setValuation(v))
      .catch((e) => !cancelled && setValuationError(e.message));
    return () => { cancelled = true; };
  }, [data.symbol, isMarket]);

  // Whitespace for null values keeps every pane on the same bars as price.
  const toLine = (arr) => arr.map((v, i) => (v == null ? { time: times[i] } : { time: times[i], value: v }));

  // ---- push price + technical indicators ----
  useEffect(() => {
    const o = objs.current;
    if (!o.s) return;
    const { s } = o;
    const candles = data.candles;
    const markers = criteria.statementMarkers ? statements.map((st) => ({
      time: st.time, position: "belowBar", shape: "square", text: st.kind,
      color: st.stale ? "#d97706" : st.kind === "FY" ? "#a371f7" : "#58a6ff",
    })) : [];
    const byTime = (a, b) => (a.time < b.time ? -1 : a.time > b.time ? 1 : 0);
    if (criteria.cdcActionZone) {
      const { zones, buy, sell } = cdcActionZone(closes);
      s.candle.setData(candles.map((c, i) => {
        const color = CDC_ZONE_COLORS[zones[i]] || CDC_ZONE_COLORS.neutral;
        return { time: c.time, open: c.open, high: c.high, low: c.low, close: c.close, color, wickColor: color, borderColor: color };
      }));
      s.candle.setMarkers(candles.reduce((acc, c, i) => {
        if (buy[i]) acc.push({ time: c.time, position: "belowBar", color: CDC_ZONE_COLORS.green, shape: "arrowUp", text: "BUY" });
        if (sell[i]) acc.push({ time: c.time, position: "aboveBar", color: CDC_ZONE_COLORS.red, shape: "arrowDown", text: "SELL" });
        return acc;
      }, markers).sort(byTime));
    } else {
      s.candle.setData(candles.map((c) => ({ time: c.time, open: c.open, high: c.high, low: c.low, close: c.close })));
      s.candle.setMarkers(markers.sort(byTime));
    }
    s.emaFast.setData(toLine(ind.emaFast));
    s.emaSlow.setData(toLine(ind.emaSlow));
    s.macdLine.setData(toLine(ind.macdLine));
    s.signal.setData(toLine(ind.signal));
    s.macdHist.setData(ind.hist.map((v, i) =>
      v == null ? { time: times[i] } : { time: times[i], value: v, color: v >= 0 ? COLORS.up : COLORS.down }
    ));
    s.rsi.setData(toLine(ind.rsi));
    if (o.redrawVPVR) requestAnimationFrame(o.redrawVPVR);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, ind, criteria.cdcActionZone, criteria.statementMarkers, statements]);

  // ---- default zoom when a new dataset loads ----
  useEffect(() => {
    const o = objs.current;
    if (!o.charts) return;
    const ts = o.charts.price.timeScale();
    if (!times.length) return ts.fitContent();
    const first = times[0];
    const last = times[times.length - 1];
    const from = new Date(Date.parse(last) - DEFAULT_VISIBLE_DAYS * 86400000).toISOString().slice(0, 10);
    if (from <= first) ts.fitContent();
    else {
      try { ts.setVisibleRange({ from, to: last }); } catch { ts.fitContent(); }
    }
  }, [data, times]);

  // ---- push fundamentals ----
  useEffect(() => {
    const o = objs.current;
    if (!o.s) return;
    const { s, charts } = o;
    const blank = times.map((time) => ({ time }));
    s.epsQ.setData(fund ? toLine(fund.epsQ) : blank);
    s.epsTtm.setData(fund ? toLine(fund.epsTtm) : blank);
    s.pe.setData(fund ? toLine(fund.pe) : blank);
    s.peFwd.setData(fund ? toLine(fund.peFwd) : blank);
    s.pb.setData(fund ? toLine(fund.pb) : blank);
    // A market's valuation history starts with a single snapshot; dots keep
    // it visible until there are enough points to draw a line.
    const dots = !!market && (market.history || []).length < 30;
    s.pe.applyOptions({ pointMarkersVisible: dots });
    s.pb.applyOptions({ pointMarkersVisible: dots });
    const range = charts.price.timeScale().getVisibleLogicalRange();
    if (range) ["eps", "pe", "pb"].forEach((k) => charts[k].timeScale().setVisibleLogicalRange(range));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fund, times, market]);

  // Re-measure when panes are toggled / resized, and redraw VPVR on row change.
  useEffect(() => {
    const o = objs.current;
    requestAnimationFrame(() => {
      o.applySizes && o.applySizes();
      o.redrawVPVR && o.redrawVPVR();
    });
  }, [panes, isMarket, priceWeight, expanded, criteria.vpvrRows, criteria.vpvr]);

  // ---- drag the divider under the price pane to resize it ----
  const startPriceDrag = (e) => {
    e.preventDefault();
    const priceEl = wrap.price.current;
    const others = shownPanes.map((k) => wrap[k].current).filter(Boolean);
    if (!priceEl || !others.length) return;
    const h0 = priceEl.clientHeight;
    const s0 = others.reduce((sum, el) => sum + el.clientHeight, 0);
    const n = others.length;
    const y0 = e.clientY;
    const move = (ev) => {
      const dy = ev.clientY - y0;
      const ph = Math.max(140, h0 + dy);
      const oh = Math.max(n * 60, s0 - (ph - h0));
      setPriceWeight(Math.min(20, Math.max(0.5, (ph * n) / oh)));
    };
    const up = () => {
      document.removeEventListener("mousemove", move);
      document.removeEventListener("mouseup", up);
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
    };
    document.body.style.cursor = "row-resize";
    document.body.style.userSelect = "none";
    document.addEventListener("mousemove", move);
    document.addEventListener("mouseup", up);
  };

  const togglePane = (k) =>
    setPanes((cur) => (cur.includes(k) ? cur.filter((x) => x !== k) : PANES.map((p) => p.key).filter((x) => x === k || cur.includes(x))));

  const setNum = (key) => (e) => {
    const v = e.target.value;
    onCriteriaChange && onCriteriaChange({ [key]: v === "" ? "" : Math.round(Number(v) * 100) / 100 });
  };

  // ---- legends ----
  const hIdx = hoverTime != null ? idxByTime.get(hoverTime) ?? null : null;
  const bar = data.candles[hIdx ?? data.candles.length - 1];
  const barStatements = hIdx != null && criteria.statementMarkers ? statements.filter((st) => st.idx === hIdx) : [];
  const legends = {
    price: bar && (
      <Legend items={[
        ["O", f2(bar.open), TEXT], ["H", f2(bar.high), TEXT], ["L", f2(bar.low), TEXT], ["C", f2(bar.close), "#e6edf3"],
        [`EMA ${criteria.emaFast}`, f2(valAt(ind.emaFast, hIdx)), COLORS.emaFast],
        [`EMA ${criteria.emaSlow}`, f2(valAt(ind.emaSlow, hIdx)), COLORS.emaSlow],
        ...barStatements.map((st) => [
          st.kind === "FY" ? "Annual statement" : "Quarterly statement",
          st.date, st.stale ? "#d97706" : st.kind === "FY" ? "#a371f7" : "#58a6ff"]),
      ]} />
    ),
    macd: <Legend items={[["MACD", f2(valAt(ind.macdLine, hIdx)), COLORS.macd], ["Signal", f2(valAt(ind.signal, hIdx)), COLORS.signal], ["Hist", f2(valAt(ind.hist, hIdx)), TEXT]]} />,
    rsi: <Legend items={[[`RSI ${criteria.rsiPeriod}`, f2(valAt(ind.rsi, hIdx)), COLORS.rsi]]} />,
    eps: <Legend items={[["Quarterly", f2(valAt(fund?.epsQ, hIdx)), COLORS.epsQ], ["TTM", f2(valAt(fund?.epsTtm, hIdx)), COLORS.epsTtm]]} />,
    pe: <Legend items={[["Trailing", f2(barAt(fund?.pe, hIdx)), COLORS.pe], ["Forward", f2(valAt(fund?.peFwd, hIdx)), COLORS.peFwd]]} />,
    pb: <Legend items={[["P/BV", f2(barAt(fund?.pb, hIdx)), COLORS.pb]]} />,
  };

  // Header chips: latest valuation snapshot.
  const mv = market?.valuation;
  const mvTitle = mv ? `Holdings of ${mv.source}, ${mv.date}` : "No valuation snapshot";
  const chips = market?.macro
    ? [] // FX, yields, VIX, commodities: no valuation
    : market
    ? [
        ["P/E", f2(mv?.pe), mvTitle],
        ["P/BV", f2(mv?.pb), mvTitle],
        ["Div yield", mv?.div_yield == null ? "–" : `${f2(mv.div_yield)}%`, mvTitle],
      ]
    : [
        ["P/E", f2(barAt(fund?.pe, null)), "Trailing P/E at the latest close (blank when TTM EPS is negative)"],
        ["Fwd P/E", f2(valAt(fund?.peFwd, null)), "Latest Fwd P/E"],
        ["P/BV", f2(barAt(fund?.pb, null)), "P/BV at the latest close (blank when book value is negative)"],
        ["EPS TTM", f2(valAt(fund?.epsTtm, null)), "Latest EPS TTM"],
      ];
  // EPS doesn't exist for an index; macro rows have no P/E or P/BV either.
  const hiddenPanes = market?.macro ? ["eps", "pe", "pb"] : market ? ["eps"] : [];
  const paneOptions = PANES.filter((p) => !hiddenPanes.includes(p.key));
  const shownPanes = panes.filter((k) => !hiddenPanes.includes(k));

  const tf = criteria.timeframe || "1wk";

  return (
    <div
      className={`chart-view${expanded ? " expanded" : ""}`}
      ref={containerRef}
    >
      {/* ---------- header ---------- */}
      <div className="chart-header">
        <div className="chart-title">
          <b>{data.symbol}</b>
          <span className="muted">{data.name}</span>
          {data.fundamentals?.statement_date && (() => {
            const d = data.fundamentals.statement_date;
            const days = Math.floor((Date.now() - Date.parse(d)) / 86400000);
            const months = Math.round(days / 30.4);
            const age = days < 45 ? `${days}d ago` : `${months}m ago`;
            // Same rule as the table's Statement column: over ~6 months = late filing.
            const stale = days > 200;
            return (
              <span
                className={`chip${stale ? " warn" : ""}`}
                title={`Latest quarterly statement: quarter ended ${d} (${age}).`
                  + (stale ? " Over 6 months old: the next filing is late or missing on Yahoo." : "")
                  + " The screener's current P/E, P/BV, ROE... use this statement."
                  + (data.fundamentals.avg_period
                    ? ` 5y averages: fiscal years ${data.fundamentals.avg_period.replace("..", " to ")}.` : "")}
              >
                Statement <b>{d}</b> · {age}
              </span>
            );
          })()}
          {data.fundamentals?.next_earnings && (() => {
            const d = data.fundamentals.next_earnings;
            const now = new Date();
            const days = Math.round((Date.parse(d) - Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())) / 86400000);
            const est = data.fundamentals.earnings_estimate;
            const soon = days <= 14;
            return (
              <span
                className={`chip${soon ? " warn" : ""}`}
                title={`Next earnings report ${d} (in ${days} day${days === 1 ? "" : "s"}); `
                  + (est ? "estimated by Yahoo, not yet confirmed by the company." : "date confirmed.")
                  + (soon ? " Within 2 weeks: the price can gap on the report." : "")}
              >
                Earnings <b>{est ? "~" : ""}{d}</b> · {days === 0 ? "today" : `in ${days}d`}
              </span>
            );
          })()}
          {typeof data.stats?.drawdown_pct === "number" && (
            data.stats.drawdown_pct > 0 ? (
              <span className="chip danger" title={`Peak ${data.stats.peak} on ${data.stats.peak_date}`}>
                −{data.stats.drawdown_pct}% from peak
              </span>
            ) : (
              <span className="chip" title={`Peak ${data.stats.peak} on ${data.stats.peak_date}`}>At all-time high</span>
            )
          )}
          {data.stats?.dilution_date && (
            <span className="chip warn">post-dilution since {data.stats.dilution_date}</span>
          )}
          {chips.map(([label, v, title]) => (
            <span key={label} className="chip" title={title}>
              {label} <b>{v}</b>
            </span>
          ))}
          {market && mv?.source && <span className="muted" title={mvTitle}>via {mv.source}</span>}
          {market?.hint && <span className="chip" title="What a rise usually means for stocks">Rising: {market.hint}</span>}
          {valuationError && <span className="chip danger" title={valuationError}>fundamentals unavailable</span>}
        </div>

        <div className="chart-tools">
          <div className="seg" role="group" aria-label="Indicator panes">
            {paneOptions.map((p) => (
              <button
                key={p.key}
                type="button"
                className={shownPanes.includes(p.key) ? "on" : ""}
                aria-pressed={shownPanes.includes(p.key)}
                title={`${shownPanes.includes(p.key) ? "Hide" : "Show"} ${p.label}`}
                onClick={() => togglePane(p.key)}
              >
                {p.label}
              </button>
            ))}
          </div>

          {/* CDC Action Zone: candle colours + BUY / SELL arrows on the price chart.
              Also in the settings menu; here so it is one click away. */}
          <div className="seg" role="group" aria-label="Price overlays">
            <button
              type="button"
              className={criteria.cdcActionZone ? "on" : ""}
              aria-pressed={!!criteria.cdcActionZone}
              title={`${criteria.cdcActionZone ? "Hide" : "Show"} CDC Action Zone (EMA 12/26): colours candles by zone and marks BUY / SELL crossovers`}
              onClick={() => onCriteriaChange && onCriteriaChange({ cdcActionZone: !criteria.cdcActionZone })}
            >
              CDC
            </button>
            <button
              type="button"
              className={criteria.vpvr !== false ? "on" : ""}
              aria-pressed={criteria.vpvr !== false}
              title={`${criteria.vpvr !== false ? "Hide" : "Show"} volume profile (VPVR): volume traded at each price in the visible range, green = up bars, red = down bars`}
              onClick={() => onCriteriaChange && onCriteriaChange({ vpvr: criteria.vpvr === false })}
            >
              VPVR
            </button>
          </div>

          <div className="seg" role="group" aria-label="Timeframe">
            {TIMEFRAME_OPTIONS.map((o) => (
              <button
                key={o.value}
                type="button"
                className={tf === o.value ? "on" : ""}
                aria-pressed={tf === o.value}
                title={o.title}
                onClick={() => tf !== o.value && onTimeframeChange && onTimeframeChange(o.value)}
              >
                {o.label}
              </button>
            ))}
          </div>

          <div style={{ position: "relative" }}>
            <button
              type="button"
              className={`icon-btn${settingsOpen ? " on" : ""}`}
              title="Chart settings"
              aria-label="Chart settings"
              aria-expanded={settingsOpen}
              onClick={() => setSettingsOpen((v) => !v)}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="3" />
                <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
              </svg>
            </button>
            {settingsOpen && (
              <>
                <div className="popover-backdrop" onClick={() => setSettingsOpen(false)} />
                <div className="popover" role="dialog" aria-label="Chart settings">
                  <div className="popover-title">Chart settings</div>
                  <label>EMA Fast<input type="number" min="1" step="1" value={criteria.emaFast} onChange={setNum("emaFast")} /></label>
                  <label>EMA Slow<input type="number" min="1" step="1" value={criteria.emaSlow} onChange={setNum("emaSlow")} /></label>
                  <label>RSI Period<input type="number" min="2" step="1" value={criteria.rsiPeriod} onChange={setNum("rsiPeriod")} /></label>
                  <label>VPVR Rows<input type="number" min="10" max="500" step="1" value={criteria.vpvrRows} onChange={setNum("vpvrRows")} /></label>
                  <label className="row">
                    <input
                      type="checkbox"
                      checked={!!criteria.cdcActionZone}
                      onChange={(e) => onCriteriaChange && onCriteriaChange({ cdcActionZone: e.target.checked })}
                    />
                    CDC Action Zone candles
                  </label>
                  <label className="row">
                    <input
                      type="checkbox"
                      checked={criteria.statementMarkers !== false}
                      onChange={(e) => onCriteriaChange && onCriteriaChange({ statementMarkers: e.target.checked })}
                    />
                    Statement dates (Q / FY icons)
                  </label>
                  <button type="button" className="link-btn" onClick={() => { setPanes(DEFAULT_PANES); setPriceWeight(DEFAULT_PRICE_WEIGHT); }}>
                    Reset pane layout
                  </button>
                </div>
              </>
            )}
          </div>

          <button
            type="button"
            className="icon-btn"
            onClick={() => setExpanded((v) => !v)}
            title={expanded ? "Exit full screen (Esc)" : "Expand chart to full screen"}
            aria-label={expanded ? "Exit full screen" : "Expand chart to full screen"}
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
        </div>
      </div>

      {/* ---------- panes ---------- */}
      <div className="pane-stack">
        <div className="pane-label">{legends.price}</div>
        <div ref={wrap.price} className="pane" style={{ flex: `${priceWeight} 1 0`, minHeight: 160, position: "relative" }}>
          <div ref={host.price} />
          {/* Above lightweight-charts' own canvases (z-index 1-2, opaque background),
              or the volume profile is drawn but hidden behind the chart. */}
          <canvas ref={vpvrCanvasRef} style={{ position: "absolute", top: 0, left: 0, pointerEvents: "none", zIndex: 3 }} />
        </div>

        {shownPanes.length > 0 && (
          <div
            className="pane-divider"
            role="separator"
            aria-orientation="horizontal"
            title="Drag to resize · double-click to reset"
            onMouseDown={startPriceDrag}
            onDoubleClick={() => setPriceWeight(DEFAULT_PRICE_WEIGHT)}
          >
            <span />
          </div>
        )}

        {PANES.map((p) => {
          const visible = shownPanes.includes(p.key);
          return (
            <React.Fragment key={p.key}>
              <div className="pane-label" style={{ display: visible ? undefined : "none" }}>
                <span className="pane-name">{p.label}</span>
                {legends[p.key]}
                <button type="button" className="pane-close" title={`Hide ${p.label}`} onClick={() => togglePane(p.key)}>×</button>
              </div>
              <div
                ref={wrap[p.key]}
                className="pane"
                style={{ flex: "1 1 0", minHeight: 90, display: visible ? undefined : "none" }}
              >
                <div ref={host[p.key]} />
              </div>
            </React.Fragment>
          );
        })}
      </div>

      {loading && (
        <div className="chart-loading" aria-live="polite">
          <span className="spinner" /> Loading…
        </div>
      )}
    </div>
  );
}

// Horizontal VPVR bars on an overlay canvas aligned to the price scale.
// Green = bullish volume, red = bearish volume, stacked horizontally.
function drawVPVR(o, canvas, container, criteria, data) {
  if (!o.s || !o.charts || !canvas || !container) return;
  const w = container.clientWidth;
  const h = container.clientHeight;
  if (!w || !h) return;
  const dpr = window.devicePixelRatio || 1;
  // Whole device pixels: a fractional backing size makes the browser rescale
  // the canvas, which blurs every bar.
  const cw = Math.round(w * dpr);
  const ch = Math.round(h * dpr);
  if (canvas.width !== cw) canvas.width = cw;
  if (canvas.height !== ch) canvas.height = ch;
  canvas.style.width = cw / dpr + "px";
  canvas.style.height = ch / dpr + "px";
  const ctx = canvas.getContext("2d");
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, cw, ch);
  if (criteria.vpvr === false) return;

  // Scope VPVR to the visible range only.
  let visible = data.candles;
  try {
    const range = o.charts.price.timeScale().getVisibleLogicalRange();
    if (range && data.candles.length) {
      const from = Math.max(0, Math.floor(range.from));
      const to = Math.min(data.candles.length - 1, Math.ceil(range.to));
      if (to > from) visible = data.candles.slice(from, to + 1);
    }
  } catch {}

  const { bins, max } = vpvr(visible, criteria.vpvrRows);
  if (!bins.length || !max) return;

  // Plot area only (not over the price axis or the time axis).
  let axisW = 0;
  let timeH = 0;
  try {
    axisW = o.charts.price.priceScale("right").width() || 0;
    timeH = o.charts.price.timeScale().height() || 0;
  } catch {}
  const plotW = Math.max(0, w - axisW);
  const plotH = Math.max(0, h - timeH);

  // Draw in device pixels with whole-pixel edges so bars stay sharp.
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, 0, Math.round(plotW * dpr), Math.round(plotH * dpr));
  ctx.clip();

  const maxBarW = plotW * 0.22 * dpr;
  // Bars grow leftwards from the right edge of the plot (next to the price axis).
  const rightX = Math.round(plotW * dpr);
  // Each bar spans exactly its price bucket, so it follows the price scale
  // when the axis is stretched, squeezed or scrolled.
  const half = bins.length > 1 ? (bins[1].price - bins[0].price) / 2 : 0;
  const UP = "rgba(38, 162, 105, 0.55)";
  const DOWN = "rgba(224, 27, 36, 0.55)";

  for (const b of bins) {
    if (!b.volume) continue;
    const yA = o.s.candle.priceToCoordinate(b.price + half);
    const yB = o.s.candle.priceToCoordinate(b.price - half);
    if (yA == null || yB == null) continue;
    let top = Math.round(Math.min(yA, yB) * dpr);
    let bottom = Math.round(Math.max(yA, yB) * dpr);
    if (bottom - top >= 3 * dpr) bottom -= Math.round(dpr); // 1px gap between rows
    if (bottom <= top) bottom = top + 1;
    if (bottom < 0 || top > plotH * dpr) continue;
    const barH = bottom - top;
    const upW = Math.round((b.upVol / max) * maxBarW);
    const downW = Math.round((b.downVol / max) * maxBarW);
    if (upW > 0) {
      ctx.fillStyle = UP;
      ctx.fillRect(rightX - upW, top, upW, barH);
    }
    if (downW > 0) {
      ctx.fillStyle = DOWN;
      ctx.fillRect(rightX - upW - downW, top, downW, barH);
    }
  }
  ctx.restore();
}

