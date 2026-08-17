"use client";

import { useMemo, useState } from "react";

export type RatioSeries = {
  metric_id: string;
  name: string;
  points: { fiscal_year: number; value: number | null; insufficient_data: boolean }[];
};

const PALETTE = [
  "#3d9a7a",
  "#6b9bd1",
  "#c4a35a",
  "#c45c5c",
  "#9b7ed9",
  "#4db8a8",
  "#d4894a",
  "#d47aa8",
  "#7a92a8",
  "#8bb86a",
];

const DEFAULT_ON = [
  "gross_margin",
  "operating_margin",
  "net_margin",
  "roe",
  "roa",
  "debt_ratio",
];

function formatPct(v: number) {
  return `${(v * 100).toFixed(1)}%`;
}

export function seriesColor(metricId: string, allIds: string[]) {
  const i = Math.max(0, allIds.indexOf(metricId));
  return PALETTE[i % PALETTE.length];
}

export function RatioTrendChart({
  years,
  series,
  visibleIds,
  onToggle,
  formatValue = formatPct,
  hint,
  paletteIds,
}: {
  years: number[];
  series: RatioSeries[];
  visibleIds: Set<string>;
  onToggle: (metricId: string) => void;
  formatValue?: (v: number) => string;
  hint?: string;
  paletteIds?: string[];
}) {
  const [hoverYear, setHoverYear] = useState<number | null>(null);

  const ids = series.map((s) => s.metric_id);
  const colorIds = paletteIds ?? ids;
  const visible = series.filter((s) => visibleIds.has(s.metric_id));

  const layout = useMemo(() => {
    const W = 800;
    const H = 280;
    const pad = { l: 52, r: 18, t: 16, b: 36 };
    const innerW = W - pad.l - pad.r;
    const innerH = H - pad.t - pad.b;
    const vals: number[] = [];
    for (const s of visible) {
      for (const p of s.points) {
        if (p.value != null && !p.insufficient_data) vals.push(p.value);
      }
    }
    let yMin = 0;
    let yMax = 0.2;
    if (vals.length) {
      const rawMin = Math.min(...vals);
      const rawMax = Math.max(...vals);
      const span = rawMax - rawMin || 0.08;
      yMin = rawMin - span * 0.12;
      yMax = rawMax + span * 0.12;
      const pinZero = vals.every((v) => v >= 0 && v <= 1.5);
      if (pinZero && rawMin >= 0 && yMin > -0.02) yMin = Math.min(0, rawMin);
    }
    if (yMax <= yMin) yMax = yMin + 0.1;

    const xAt = (year: number) => {
      if (years.length <= 1) return pad.l + innerW / 2;
      const i = years.indexOf(year);
      const t = i < 0 ? 0 : i / (years.length - 1);
      return pad.l + t * innerW;
    };
    const yAt = (v: number) => pad.t + ((yMax - v) / (yMax - yMin)) * innerH;

    const ticks = 4;
    const yTicks = Array.from({ length: ticks + 1 }, (_, i) => yMin + ((yMax - yMin) * i) / ticks);

    return { W, H, pad, innerW, innerH, yMin, yMax, xAt, yAt, yTicks };
  }, [visible, years]);

  const hoverValues = useMemo(() => {
    if (hoverYear == null) return [];
    return visible.map((s) => {
      const p = s.points.find((pt) => pt.fiscal_year === hoverYear);
      const ok = p && p.value != null && !p.insufficient_data;
      return { id: s.metric_id, name: s.name, value: ok ? p.value : null };
    });
  }, [hoverYear, visible]);

  if (!years.length || !series.length) return null;

  const { W, H, pad, xAt, yAt, yTicks } = layout;

  return (
    <div className="ratio-chart">
      <div className="ratio-chart__legend">
        {series.map((s) => {
          const on = visibleIds.has(s.metric_id);
          const color = seriesColor(s.metric_id, colorIds);
          return (
            <button
              key={s.metric_id}
              type="button"
              className={`ratio-chart__chip${on ? " is-on" : ""}`}
              aria-pressed={on}
              onClick={() => onToggle(s.metric_id)}
            >
              <span className="ratio-chart__swatch" style={{ background: on ? color : "transparent", borderColor: color }} />
              {s.name}
            </button>
          );
        })}
      </div>
      {hint !== "" && (
        <p className="meta ratio-chart__hint">{hint ?? "点图例开关指标。同组比率共用坐标轴。"}</p>
      )}
      <div
        className="ratio-chart__plot"
        onMouseLeave={() => setHoverYear(null)}
      >
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="关键比率折线图">
          {yTicks.map((t, i) => (
            <g key={i}>
              <line
                x1={pad.l}
                x2={W - pad.r}
                y1={yAt(t)}
                y2={yAt(t)}
                className="ratio-chart__grid"
              />
              <text x={pad.l - 8} y={yAt(t) + 4} className="ratio-chart__axis" textAnchor="end">
                {formatValue(t)}
              </text>
            </g>
          ))}
          {years.map((y) => (
            <text key={y} x={xAt(y)} y={H - 12} className="ratio-chart__axis" textAnchor="middle">
              {y}
            </text>
          ))}
          {visible.map((s) => {
            const color = seriesColor(s.metric_id, colorIds);
            const pts = years
              .map((y) => {
                const p = s.points.find((pt) => pt.fiscal_year === y);
                if (!p || p.value == null || p.insufficient_data) return null;
                return { y, v: p.value };
              })
              .filter((x): x is { y: number; v: number } => x != null);
            if (pts.length === 0) return null;
            const d = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${xAt(p.y)} ${yAt(p.v)}`).join(" ");
            return (
              <g key={s.metric_id}>
                <path d={d} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
                {pts.map((p) => (
                  <circle key={p.y} cx={xAt(p.y)} cy={yAt(p.v)} r={hoverYear === p.y ? 4.5 : 3.2} fill={color} />
                ))}
              </g>
            );
          })}
          {hoverYear != null && (
            <line
              x1={xAt(hoverYear)}
              x2={xAt(hoverYear)}
              y1={pad.t}
              y2={H - pad.b}
              className="ratio-chart__hover"
            />
          )}
          {years.map((y) => (
            <rect
              key={y}
              x={xAt(y) - (years.length > 1 ? layout.innerW / (years.length - 1) / 2 : 40)}
              y={pad.t}
              width={years.length > 1 ? layout.innerW / (years.length - 1) : 80}
              height={layout.innerH}
              fill="transparent"
              onMouseEnter={() => setHoverYear(y)}
            />
          ))}
        </svg>
        {hoverYear != null && hoverValues.length > 0 && (
          <div
            className="ratio-chart__tooltip"
            style={{
              left: `${((xAt(hoverYear) / W) * 100).toFixed(1)}%`,
            }}
          >
            <div className="ratio-chart__tooltip-year">{hoverYear}</div>
            {hoverValues.map((row) => (
              <div key={row.id} className="ratio-chart__tooltip-row">
                <span className="ratio-chart__swatch" style={{ background: seriesColor(row.id, colorIds) }} />
                <span>{row.name}</span>
                <strong>{row.value == null ? "—" : formatValue(row.value)}</strong>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function defaultVisibleIds(series: RatioSeries[]): Set<string> {
  const ids = new Set(series.map((s) => s.metric_id));
  const picked = DEFAULT_ON.filter((id) => ids.has(id));
  if (picked.length) return new Set(picked);
  return new Set(series.slice(0, 5).map((s) => s.metric_id));
}
