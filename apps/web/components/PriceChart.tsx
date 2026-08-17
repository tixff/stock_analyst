"use client";

import { useMemo, useState, type MouseEvent } from "react";

export type PriceBar = {
  date: string;
  close: number;
  open?: number | null;
  high?: number | null;
  low?: number | null;
  volume?: number | null;
  pe?: number | null;
};

export type PePoint = { date: string; value: number };

export const CHART_RANGES: { id: string; label: string; days: number }[] = [
  { id: "1mo", label: "1月", days: 32 },
  { id: "3mo", label: "3月", days: 95 },
  { id: "6mo", label: "6月", days: 190 },
  { id: "1y", label: "1年", days: 370 },
  { id: "2y", label: "2年", days: 740 },
  { id: "5y", label: "5年", days: 365 * 5 + 20 },
  { id: "10y", label: "10年", days: 365 * 10 + 40 },
  { id: "max", label: "全部", days: 365 * 50 },
];

export function sliceRange<T extends { date: string }>(points: T[], rangeId: string): T[] {
  if (!points.length) return [];
  if (rangeId === "max") return points;
  const spec = CHART_RANGES.find((r) => r.id === rangeId) || CHART_RANGES[3];
  const last = points[points.length - 1].date;
  const start = addDays(last, -spec.days);
  const cut = points.filter((p) => p.date >= start);
  return cut.length >= 2 ? cut : points;
}

function addDays(iso: string, days: number) {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

function formatPrice(n: number, digits = 2) {
  return n.toLocaleString("zh-CN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function formatVol(v: number, market?: string | null) {
  const m = (market || "").toUpperCase();
  if (m === "US") {
    if (v >= 1e9) return `${(v / 1e9).toFixed(2)}B`;
    if (v >= 1e6) return `${(v / 1e6).toFixed(2)}M`;
    if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`;
    return v.toFixed(0);
  }
  if (v >= 1e8) return `${(v / 1e8).toFixed(2)}亿`;
  if (v >= 1e4) return `${(v / 1e4).toFixed(1)}万`;
  return v.toFixed(0);
}

function xLabels(points: { date: string }[]): { i: number; t: string }[] {
  if (points.length <= 1) {
    return points.map((p, i) => ({ i, t: p.date.slice(0, 7) }));
  }
  const first = points[0].date;
  const last = points[points.length - 1].date;
  const mid = points[Math.floor(points.length / 2)].date;
  const q1 = points[Math.floor(points.length / 4)].date;
  const q3 = points[Math.floor((points.length * 3) / 4)].date;
  const span = (new Date(last).getTime() - new Date(first).getTime()) / 86400000;
  const slice = span > 400 ? 7 : 10;
  return [
    { i: 0, t: first.slice(0, slice) },
    { i: Math.floor(points.length / 4), t: q1.slice(0, slice) },
    { i: Math.floor(points.length / 2), t: mid.slice(0, slice) },
    { i: Math.floor((points.length * 3) / 4), t: q3.slice(0, slice) },
    { i: points.length - 1, t: last.slice(0, slice) },
  ];
}

function peForBar(date: string, history: PePoint[], close: number, eps?: number | null): number | null {
  if (history.length) {
    let last: number | null = null;
    for (const p of history) {
      if (p.date <= date) last = p.value;
      else break;
    }
    if (last != null) return last;
    const first = history[0];
    if (Math.abs(Date.parse(first.date) - Date.parse(date)) < 180 * 86400000) return first.value;
  }
  if (eps != null && eps > 0) {
    const cand = close / eps;
    if (cand >= 1 && cand <= 80) return cand;
  }
  return null;
}

export function PriceChart({
  points,
  prefix = "¥",
  market,
  provider,
  snapshot,
  loading,
  eps,
  peTtm,
  peHistory,
  onRangeRequest,
}: {
  points: PriceBar[];
  prefix?: string;
  market?: string | null;
  provider?: string | null;
  snapshot?: boolean;
  loading?: boolean;
  eps?: number | null;
  peTtm?: number | null;
  peHistory?: PePoint[] | null;
  onRangeRequest?: (range: string) => void;
}) {
  const [range, setRange] = useState("1y");
  const [hover, setHover] = useState<number | null>(null);

  const visible = useMemo(() => sliceRange(points, range), [points, range]);

  const withPe = useMemo(() => {
    const hist = (peHistory || [])
      .filter((p) => p.value > 0 && p.date)
      .slice()
      .sort((a, b) => a.date.localeCompare(b.date));
    return visible.map((p) => ({
      ...p,
      pe: p.pe ?? peForBar(p.date, hist, p.close, eps),
    }));
  }, [visible, eps, peHistory]);

  const peSeries = useMemo(() => withPe.map((p) => p.pe).filter((v): v is number => v != null && v > 0), [withPe]);
  const showPe = peSeries.length >= 2;

  const layout = useMemo(() => {
    const W = 960;
    const H = 340;
    const hasVol = withPe.some((p) => p.volume != null && p.volume > 0);
    const pad = { l: 58, r: showPe ? 52 : 16, t: 18, b: hasVol ? 56 : 36 };
    const volH = hasVol ? 40 : 0;
    const innerW = W - pad.l - pad.r;
    const innerH = H - pad.t - pad.b - volH;
    const closes = withPe.map((p) => p.close);
    const highs = withPe.map((p) => p.high ?? p.close);
    const lows = withPe.map((p) => p.low ?? p.close);
    let yMin = Math.min(...lows, ...closes);
    let yMax = Math.max(...highs, ...closes);
    const span = yMax - yMin || Math.abs(yMax) * 0.08 || 1;
    yMin -= span * 0.08;
    yMax += span * 0.08;
    let peMin = showPe ? Math.min(...peSeries) : 0;
    let peMax = showPe ? Math.max(...peSeries) : 1;
    const peSpan = peMax - peMin || Math.abs(peMax) * 0.08 || 1;
    peMin -= peSpan * 0.08;
    peMax += peSpan * 0.08;
    const vols = withPe.map((p) => p.volume || 0);
    const vMax = Math.max(...vols, 1);
    const xAt = (i: number) => {
      if (withPe.length <= 1) return pad.l + innerW / 2;
      return pad.l + (i / (withPe.length - 1)) * innerW;
    };
    const yAt = (v: number) => pad.t + ((yMax - v) / (yMax - yMin)) * innerH;
    const peAt = (v: number) => pad.t + ((peMax - v) / (peMax - peMin)) * innerH;
    const ticks = 4;
    const yTicks = Array.from({ length: ticks + 1 }, (_, i) => yMin + ((yMax - yMin) * i) / ticks);
    const peTicks = Array.from({ length: ticks + 1 }, (_, i) => peMin + ((peMax - peMin) * i) / ticks);
    const candles =
      withPe.length <= 90 && withPe.filter((p) => p.open != null && p.high != null && p.low != null).length > withPe.length * 0.7;
    return { W, H, pad, innerW, innerH, volH, hasVol, yMin, yMax, peMin, peMax, vMax, xAt, yAt, peAt, yTicks, peTicks, candles };
  }, [withPe, showPe, peSeries]);

  if (!points.length) {
    return (
      <section className="price-chart">
        <div className="price-chart__head">
          <div>
            <div className="label">股价走势</div>
            <div className="meta">{loading ? "正在拉取行情…" : "暂无行情序列"}</div>
          </div>
        </div>
      </section>
    );
  }

  const first = withPe[0];
  const last = withPe[withPe.length - 1];
  const change = last.close - first.close;
  const changePct = first.close ? change / first.close : 0;
  const up = change >= 0;
  const stroke = up ? "#c45c5c" : "#3d9a7a";
  const fill = up ? "rgba(196, 92, 92, 0.16)" : "rgba(61, 154, 122, 0.16)";
  const peStroke = "#7aa2d4";
  const { W, H, pad, xAt, yAt, peAt, yTicks, peTicks, candles, hasVol, volH, innerH, vMax } = layout;
  const hi = hover != null ? withPe[hover] : last;
  const labels = xLabels(withPe);
  const lineD = withPe.map((p, i) => `${i === 0 ? "M" : "L"} ${xAt(i)} ${yAt(p.close)}`).join(" ");
  const areaD = `${lineD} L ${xAt(withPe.length - 1)} ${pad.t + innerH} L ${xAt(0)} ${pad.t + innerH} Z`;
  const peLine = withPe
    .map((p, i) => (p.pe != null ? `${i === 0 || withPe[i - 1].pe == null ? "M" : "L"} ${xAt(i)} ${peAt(p.pe)}` : null))
    .filter(Boolean)
    .join(" ");
  const candleW = Math.max(2, Math.min(8, (layout.innerW / Math.max(withPe.length, 1)) * 0.62));

  function onMove(ev: MouseEvent<SVGSVGElement>) {
    const svg = ev.currentTarget;
    const rect = svg.getBoundingClientRect();
    const x = ((ev.clientX - rect.left) / rect.width) * W;
    let best = 0;
    let bestDist = Infinity;
    for (let i = 0; i < withPe.length; i++) {
      const d = Math.abs(xAt(i) - x);
      if (d < bestDist) {
        bestDist = d;
        best = i;
      }
    }
    setHover(best);
  }

  return (
    <section className={`price-chart ${up ? "is-up" : "is-down"}`}>
      <div className="price-chart__head">
        <div>
          <div className="label">股价走势</div>
          <div className="price-chart__last">
            <span className="price-chart__px">
              {prefix}
              {formatPrice(hi.close)}
            </span>
            <span className={`price-chart__chg ${up ? "is-up" : "is-down"}`}>
              {up ? "+" : ""}
              {formatPrice(change)} ({up ? "+" : ""}
              {(changePct * 100).toFixed(2)}%)
            </span>
            {showPe && hi.pe != null && (
              <span className="price-chart__pe">PE {hi.pe.toFixed(1)}</span>
            )}
          </div>
          <p className="meta price-chart__meta">
            {snapshot ? "分析快照" : "实时行情"}
            {provider ? ` · ${provider}` : ""}
            {hi.date ? ` · ${hi.date}` : ""}
            {showPe
              ? (peHistory || []).length >= 2
                ? " · 虚线为历史 PE（右轴）"
                : " · 虚线为现价 / 当前 TTM EPS（右轴）"
              : ""}
            {hover != null && hi.open != null
              ? ` · O ${formatPrice(hi.open)} H ${formatPrice(hi.high ?? hi.close)} L ${formatPrice(hi.low ?? hi.close)}`
              : ""}
            {hover != null && hi.volume != null ? ` · 量 ${formatVol(hi.volume, market)}` : ""}
            {peTtm != null && hover == null ? ` · 当前 PE ${peTtm.toFixed(1)}` : ""}
          </p>
          {showPe && (
            <div className="price-chart__legend" aria-hidden>
              <span className="price-chart__legend-item">
                <i className="price-chart__swatch" style={{ borderColor: stroke }} />
                股价
              </span>
              <span className="price-chart__legend-item">
                <i className="price-chart__swatch price-chart__swatch--pe" />
                PE
              </span>
            </div>
          )}
        </div>
        <div className="price-chart__ranges" role="tablist" aria-label="行情区间">
          {CHART_RANGES.map((r) => (
            <button
              key={r.id}
              type="button"
              className={`price-chart__chip${range === r.id ? " is-on" : ""}`}
              onClick={() => {
                setRange(r.id);
                setHover(null);
                onRangeRequest?.(r.id);
              }}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>
      <div className="price-chart__plot" onMouseLeave={() => setHover(null)}>
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="股价与 PE 走势图" onMouseMove={onMove}>
          {yTicks.map((t, i) => (
            <g key={i}>
              <line x1={pad.l} x2={W - pad.r} y1={yAt(t)} y2={yAt(t)} className="ratio-chart__grid" />
              <text x={pad.l - 8} y={yAt(t) + 4} className="ratio-chart__axis" textAnchor="end">
                {formatPrice(t, t >= 100 ? 1 : 2)}
              </text>
              {showPe && (
                <text x={W - pad.r + 8} y={peAt(peTicks[i]) + 4} className="ratio-chart__axis ratio-chart__axis--pe" textAnchor="start">
                  {peTicks[i].toFixed(peTicks[i] >= 20 ? 0 : 1)}
                </text>
              )}
            </g>
          ))}
          {labels.map((lb) => (
            <text key={lb.i} x={xAt(lb.i)} y={H - 10} className="ratio-chart__axis" textAnchor="middle">
              {lb.t}
            </text>
          ))}
          {candles ? (
            withPe.map((p, i) => {
              const o = p.open ?? p.close;
              const h = p.high ?? Math.max(o, p.close);
              const l = p.low ?? Math.min(o, p.close);
              const bull = p.close >= o;
              const color = bull ? "#c45c5c" : "#3d9a7a";
              const top = Math.max(o, p.close);
              const bot = Math.min(o, p.close);
              const bodyH = Math.max(1.2, yAt(bot) - yAt(top));
              return (
                <g key={p.date}>
                  <line x1={xAt(i)} x2={xAt(i)} y1={yAt(h)} y2={yAt(l)} stroke={color} strokeWidth={1} />
                  <rect
                    x={xAt(i) - candleW / 2}
                    y={yAt(top)}
                    width={candleW}
                    height={bodyH}
                    fill={bull ? color : "transparent"}
                    stroke={color}
                    strokeWidth={1}
                  />
                </g>
              );
            })
          ) : (
            <g>
              <path d={areaD} fill={fill} />
              <path d={lineD} fill="none" stroke={stroke} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
            </g>
          )}
          {showPe && peLine && (
            <path d={peLine} fill="none" stroke={peStroke} strokeWidth={1.6} strokeDasharray="5 4" strokeLinejoin="round" />
          )}
          {hasVol &&
            withPe.map((p, i) => {
              const vh = ((p.volume || 0) / vMax) * volH * 0.9;
              const bull = i === 0 ? true : p.close >= withPe[i - 1].close;
              return (
                <rect
                  key={`v-${p.date}`}
                  x={xAt(i) - Math.max(1, candleW * 0.45)}
                  y={pad.t + innerH + volH - vh}
                  width={Math.max(1.4, candleW * 0.9)}
                  height={vh}
                  fill={bull ? "rgba(196, 92, 92, 0.45)" : "rgba(61, 154, 122, 0.45)"}
                />
              );
            })}
          {hover != null && (
            <>
              <line
                x1={xAt(hover)}
                x2={xAt(hover)}
                y1={pad.t}
                y2={pad.t + innerH + (hasVol ? volH : 0)}
                className="ratio-chart__hover"
              />
              <circle cx={xAt(hover)} cy={yAt(withPe[hover].close)} r={4} fill={stroke} />
              {showPe && withPe[hover].pe != null && (
                <circle cx={xAt(hover)} cy={peAt(withPe[hover].pe as number)} r={3.5} fill={peStroke} />
              )}
            </>
          )}
        </svg>
      </div>
    </section>
  );
}
