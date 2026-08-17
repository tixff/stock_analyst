"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import {
  getFinancials,
  type ClaimView,
  type FinancialQualityPage,
} from "@/lib/api";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import { MetricTile } from "@/components/MetricTile";
import { PageHeader } from "@/components/PageHeader";
import { ReportNav } from "@/components/ReportNav";
import {
  RatioTrendChart,
  seriesColor,
  type RatioSeries,
} from "@/components/RatioTrendChart";
import { StatusCard, type StatusTone } from "@/components/StatusCard";
import { confLabel, formatMetricValue, pct, score, scoreBand } from "@/lib/format";

type Metric = FinancialQualityPage["metrics"][number];

const CHART_TABS: { id: string; label: string; ids: string[]; kind: "pct" | "x" }[] = [
  { id: "margins", label: "利润率", ids: ["gross_margin", "operating_margin", "net_margin", "fcf_margin"], kind: "pct" },
  { id: "returns", label: "回报", ids: ["roe", "roa"], kind: "pct" },
  { id: "cash", label: "现金质量", ids: ["ocf_to_ni"], kind: "x" },
  { id: "leverage", label: "资产负债率", ids: ["debt_ratio"], kind: "pct" },
  { id: "liquidity", label: "流动比率", ids: ["current_ratio"], kind: "x" },
];

const COLOR_ORDER = CHART_TABS.flatMap((t) => t.ids);

const NAME_ZH: Record<string, string> = {
  ocf_to_ni: "经营现金流/净利润",
  fcf: "自由现金流",
  fcf_margin: "自由现金流率",
  capex_to_ocf: "资本开支/经营现金流",
};

function metricName(m: Metric) {
  return NAME_ZH[m.metric_id] || m.name;
}

const TABLE_GROUPS: { title: string; ids: string[] }[] = [
  { title: "盈利能力", ids: ["gross_margin", "operating_margin", "net_margin", "roe", "roa"] },
  { title: "成长", ids: ["revenue_cagr_5y", "net_profit_cagr_5y"] },
  { title: "现金流", ids: ["ocf_to_ni", "fcf", "fcf_margin", "capex_to_ocf"] },
  { title: "资产负债", ids: ["debt_ratio", "current_ratio", "interest_bearing_debt_ratio"] },
];

const DIMS: {
  key: keyof FinancialQualityPage["scores"];
  slot: string;
  label: string;
  hintIds: string[];
}[] = [
  { key: "profitability", slot: "profitability", label: "盈利能力", hintIds: ["gross_margin", "net_margin", "roe"] },
  { key: "growth", slot: "growth", label: "成长", hintIds: ["revenue_cagr_5y", "net_profit_cagr_5y"] },
  { key: "cashflow", slot: "cashflow", label: "现金流", hintIds: ["ocf_to_ni", "fcf", "fcf_margin"] },
  { key: "balance_sheet", slot: "balance_sheet", label: "资产负债", hintIds: ["debt_ratio", "current_ratio"] },
];

function usablePoints(m: Metric) {
  return m.points.filter((p) => p.value != null && !p.insufficient_data);
}

function lastPoint(m: Metric | undefined) {
  if (!m) return null;
  const pts = usablePoints(m);
  return pts[pts.length - 1] || null;
}

function byId(metrics: Metric[]) {
  return new Map(metrics.map((m) => [m.metric_id, m]));
}

function FinancialsInner() {
  const params = useParams<{ symbol: string }>();
  const search = useSearchParams();
  const symbol = decodeURIComponent(params.symbol);
  const runId = search.get("run_id") || undefined;
  const [page, setPage] = useState<FinancialQualityPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<ClaimView | null>(null);
  const [tab, setTab] = useState(CHART_TABS[0].id);
  const [yearSpan, setYearSpan] = useState<"5y" | "all">("5y");
  const [hiddenIds, setHiddenIds] = useState<Set<string>>(new Set());

  useEffect(() => {
    let alive = true;
    getFinancials(symbol, runId)
      .then((data) => {
        if (alive) setPage(data);
      })
      .catch((err) => {
        if (alive) setError(err instanceof Error ? err.message : "加载失败");
      });
    return () => {
      alive = false;
    };
  }, [symbol, runId]);

  const yearCols = useMemo(() => {
    if (!page) return [] as number[];
    const years = new Set<number>();
    for (const m of page.metrics) {
      if (m.metric_id.includes("cagr")) continue;
      for (const p of m.points) years.add(p.fiscal_year);
    }
    return [...years].sort();
  }, [page]);

  const visibleYears = yearSpan === "all" || yearCols.length <= 5 ? yearCols : yearCols.slice(-5);
  const chartTab = CHART_TABS.find((t) => t.id === tab) || CHART_TABS[0];

  if (error) {
    return (
      <div>
        <p className="error">{error}</p>
        <Link href="/">返回搜索</Link>
      </div>
    );
  }

  if (!page) {
    return <p className="meta">加载财务质量报告…</p>;
  }

  const metrics = byId(page.metrics);
  const overall = scoreBand(page.scores.overall);
  const chartSeries: RatioSeries[] = chartTab.ids
    .map((id) => metrics.get(id))
    .filter((m): m is Metric => !!m && usablePoints(m).length >= 2)
    .map((m) => ({ metric_id: m.metric_id, name: metricName(m), points: m.points }));
  const visibleIds = new Set(
    chartSeries.map((s) => s.metric_id).filter((id) => !hiddenIds.has(id))
  );
  const chartYears = visibleYears.filter((y) =>
    chartSeries.some((s) => s.points.some((p) => p.fiscal_year === y && p.value != null && !p.insufficient_data))
  );

  function metricText(id: string) {
    const m = metrics.get(id);
    const p = lastPoint(m);
    if (!m || !p) return "—";
    return formatMetricValue(m.metric_id, p.value, m.unit, page!.symbol);
  }

  return (
    <div>
      <PageHeader
        title={page.name}
        subtitle="财务质量"
        symbol={page.symbol}
        asOf={page.data_as_of}
        status={page.status}
      />
      <ReportNav symbol={page.symbol} runId={page.run_id} />

      <section className="fin-hero">
        <div>
          <div className="label">综合质量</div>
          <div className={`fin-hero__score is-${overall.tone}`}>{score(page.scores.overall)}</div>
          <p className="meta">
            {overall.label} · 置信度 {confLabel(page.scores.confidence)}
            {yearCols.length ? ` · ${yearCols[0]}–${yearCols[yearCols.length - 1]}` : ""}
          </p>
        </div>
        <div className="fin-hero__subs">
          {DIMS.map((d) => {
            const band = scoreBand(page.scores[d.key] as number | null);
            return (
              <MetricTile
                key={d.key}
                label={d.label}
                value={score(page.scores[d.key] as number | null)}
                hint={band.label}
              />
            );
          })}
        </div>
      </section>

      <div className="status-grid">
        {DIMS.map((d) => {
          const dimScore = page.scores[d.key] as number | null;
          const band = scoreBand(dimScore);
          const claims = page.claims.filter((c) => c.dashboard_slot === d.slot);
          return (
            <StatusCard
              key={d.key}
              tone={band.tone as StatusTone}
              kicker={d.label}
              title={dimScore == null ? "未评分" : `${score(dimScore)} · ${band.label}`}
              pill={confLabel(page.scores.confidence)}
              stats={d.hintIds
                .map((id) => {
                  const m = metrics.get(id);
                  if (!m) return null;
                  return { label: metricName(m), value: metricText(id) };
                })
                .filter((x): x is { label: string; value: string } => !!x)}
            >
              {claims.length > 0 && (
                <div className="fin-claims">
                  {claims.map((c) => (
                    <button
                      key={c.claim_id}
                      type="button"
                      className="fin-claim"
                      title="查看依据"
                      onClick={() => setActive(c)}
                    >
                      {c.text}
                    </button>
                  ))}
                </div>
              )}
            </StatusCard>
          );
        })}
      </div>

      <h2 className="section-title">趋势</h2>
      <div className="price-chart__ranges fin-chart-tabs" role="tablist" aria-label="比率分组">
        {CHART_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`price-chart__chip${tab === t.id ? " is-on" : ""}`}
            onClick={() => {
              setTab(t.id);
              setHiddenIds(new Set());
            }}
          >
            {t.label}
          </button>
        ))}
      </div>
      {chartSeries.length >= 1 && chartYears.length >= 2 ? (
        <RatioTrendChart
          years={chartYears}
          series={chartSeries}
          visibleIds={visibleIds}
          onToggle={(id) => {
            setHiddenIds((prev) => {
              const next = new Set(prev);
              if (next.has(id)) next.delete(id);
              else if (visibleIds.size > 1) next.add(id);
              return next;
            });
          }}
          paletteIds={COLOR_ORDER}
          formatValue={chartTab.kind === "x" ? (v) => `${v.toFixed(2)}×` : (v) => pct(v)}
          hint="点图例可隐藏曲线。百分比与倍数分开展示。"
        />
      ) : (
        <p className="meta">该组暂无足够年份可画图。</p>
      )}

      <div className="fin-table-head">
        <h2 className="section-title">年度明细</h2>
        <div className="price-chart__ranges" role="tablist" aria-label="年份跨度">
          <button
            type="button"
            className={`price-chart__chip${yearSpan === "5y" ? " is-on" : ""}`}
            onClick={() => setYearSpan("5y")}
          >
            近五年
          </button>
          <button
            type="button"
            className={`price-chart__chip${yearSpan === "all" ? " is-on" : ""}`}
            onClick={() => setYearSpan("all")}
          >
            全部
          </button>
        </div>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>指标</th>
              {visibleYears.map((y, i) => (
                <th key={y} className={i === visibleYears.length - 1 ? "is-latest" : undefined}>
                  {y}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {TABLE_GROUPS.map((g) => {
              const rows = g.ids
                .map((id) => metrics.get(id))
                .filter((m): m is Metric => !!m && usablePoints(m).length > 0);
              if (!rows.length) return null;
              return (
                <GroupRows
                  key={g.title}
                  title={g.title}
                  rows={rows}
                  years={visibleYears}
                  symbol={page.symbol}
                  allIds={COLOR_ORDER}
                />
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="faint">{page.disclaimer}</p>

      {active && <EvidenceDrawer claim={active} onClose={() => setActive(null)} />}
    </div>
  );
}

function GroupRows({
  title,
  rows,
  years,
  symbol,
  allIds,
}: {
  title: string;
  rows: Metric[];
  years: number[];
  symbol: string;
  allIds: string[];
}) {
  return (
    <>
      <tr className="fin-group-row">
        <td colSpan={years.length + 1}>{title}</td>
      </tr>
      {rows.map((m) => {
        const byYear = new Map(m.points.map((p) => [p.fiscal_year, p]));
        return (
          <tr key={m.metric_id}>
            <td>
              <span className="ratio-name">
                {allIds.includes(m.metric_id) && (
                  <span
                    className="ratio-chart__swatch"
                    style={{ background: seriesColor(m.metric_id, allIds), borderColor: seriesColor(m.metric_id, allIds) }}
                  />
                )}
                {metricName(m)}
              </span>
            </td>
            {years.map((y, i) => {
              const p = byYear.get(y);
              const latest = i === years.length - 1;
              const text =
                !p || p.insufficient_data || p.value == null
                  ? "—"
                  : formatMetricValue(m.metric_id, p.value, m.unit, symbol);
              return (
                <td key={y} className={latest ? "is-latest" : undefined}>
                  {text}
                </td>
              );
            })}
          </tr>
        );
      })}
    </>
  );
}

export default function FinancialsPage() {
  return (
    <Suspense fallback={<p className="meta">加载中…</p>}>
      <FinancialsInner />
    </Suspense>
  );
}
