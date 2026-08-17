"use client";

import { useState } from "react";
import { CHART_RANGES, sliceRange, type PriceBar } from "@/components/PriceChart";

export type IndexQuote = {
  id: string;
  name: string;
  symbol: string;
  last: number | null;
  prev_close?: number | null;
  change: number | null;
  change_pct: number | null;
  pe_ttm?: number | null;
  currency?: string | null;
  as_of?: string | null;
  provider?: string | null;
  points?: PriceBar[];
};

const INDEX_RANGES = CHART_RANGES.filter((r) => ["1y", "5y", "10y", "max"].includes(r.id));

function fmtLast(n: number) {
  return n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function MiniLine({ points, up }: { points: PriceBar[]; up: boolean }) {
  const W = 280;
  const H = 72;
  const pad = { l: 2, r: 2, t: 8, b: 4 };
  const innerW = W - pad.l - pad.r;
  const innerH = H - pad.t - pad.b;
  const closes = points.map((p) => p.close);
  let yMin = Math.min(...closes);
  let yMax = Math.max(...closes);
  const span = yMax - yMin || Math.abs(yMax) * 0.04 || 1;
  yMin -= span * 0.06;
  yMax += span * 0.06;
  const xAt = (i: number) => pad.l + (points.length <= 1 ? innerW / 2 : (i / (points.length - 1)) * innerW);
  const yAt = (v: number) => pad.t + ((yMax - v) / (yMax - yMin)) * innerH;
  const stroke = up ? "#c45c5c" : "#3d9a7a";
  const fill = up ? "rgba(196, 92, 92, 0.16)" : "rgba(61, 154, 122, 0.16)";
  const line = points.map((p, i) => `${i === 0 ? "M" : "L"} ${xAt(i)} ${yAt(p.close)}`).join(" ");
  const area = `${line} L ${xAt(points.length - 1)} ${pad.t + innerH} L ${xAt(0)} ${pad.t + innerH} Z`;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="index-chip__spark" aria-hidden>
      <path d={area} fill={fill} />
      <path d={line} fill="none" stroke={stroke} strokeWidth={1.6} strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}

export function IndexTape({
  items,
  loading,
}: {
  items: IndexQuote[];
  loading?: boolean;
}) {
  const [range, setRange] = useState("5y");
  const rows = items.length ? items : placeholder();

  return (
    <section className="index-tape" aria-label="主要指数走势">
      <div className="index-tape__head">
        <div className="index-tape__kicker">市场纵览</div>
        <div className="price-chart__ranges" role="tablist" aria-label="指数区间">
          {INDEX_RANGES.map((r) => (
            <button
              key={r.id}
              type="button"
              className={`price-chart__chip${range === r.id ? " is-on" : ""}`}
              onClick={() => setRange(r.id)}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>
      <div className="index-tape__grid">
        {rows.map((row) => {
          const series = sliceRange(row.points || [], range);
          const first = series[0];
          const lastPt = series[series.length - 1];
          const last = lastPt?.close ?? row.last;
          const rangeChg = first && last != null ? last - first.close : row.change;
          const rangePct = first && last != null && first.close ? (last - first.close) / first.close : row.change_pct;
          const up = (rangeChg ?? 0) > 0;
          const down = (rangeChg ?? 0) < 0;
          const tone = up ? "up" : down ? "down" : "flat";
          return (
            <article key={row.id} className={`index-chip index-chip--${tone}`}>
              <div className="index-chip__top">
                <div className="index-chip__name">{row.name}</div>
                {row.pe_ttm != null && <div className="index-chip__pe">PE {row.pe_ttm.toFixed(1)}</div>}
              </div>
              <div className="index-chip__last">
                {loading && last == null ? "…" : last != null ? fmtLast(last) : "—"}
              </div>
              <div className="index-chip__chg">
                {rangeChg != null ? `${rangeChg > 0 ? "+" : ""}${rangeChg.toFixed(2)}` : "—"}
                {rangePct != null ? ` (${rangePct > 0 ? "+" : ""}${(rangePct * 100).toFixed(2)}%)` : ""}
              </div>
              {series.length >= 2 ? (
                <MiniLine points={series} up={up} />
              ) : (
                <div className="index-chip__spark index-chip__spark--empty">{loading ? "拉取走势…" : "暂无历史"}</div>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}

function placeholder(): IndexQuote[] {
  return [
    { id: "spx", name: "标普500", symbol: "^GSPC", last: null, change: null, change_pct: null, points: [] },
    { id: "ndx", name: "纳斯达克100", symbol: "^NDX", last: null, change: null, change_pct: null, points: [] },
    { id: "csi300", name: "沪深300", symbol: "000300.SS", last: null, change: null, change_pct: null, points: [] },
    { id: "hsi", name: "恒生指数", symbol: "^HSI", last: null, change: null, change_pct: null, points: [] },
  ];
}
