"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";
import { useEffect } from "react";
import {
  getFinancials,
  type ClaimView,
  type FinancialQualityPage,
} from "@/lib/api";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import {
  RatioTrendChart,
  defaultVisibleIds,
  seriesColor,
} from "@/components/RatioTrendChart";

function formatScore(v: number | null | undefined) {
  if (v == null || Number.isNaN(v)) return "—";
  return v.toFixed(0);
}

function formatRatio(v: number | null | undefined) {
  if (v == null) return "—";
  return `${(v * 100).toFixed(1)}%`;
}

function FinancialsInner() {
  const params = useParams<{ symbol: string }>();
  const search = useSearchParams();
  const symbol = decodeURIComponent(params.symbol);
  const runId = search.get("run_id") || undefined;
  const [page, setPage] = useState<FinancialQualityPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<ClaimView | null>(null);
  const [visibleIds, setVisibleIds] = useState<Set<string>>(new Set());

  useEffect(() => {
    let alive = true;
    getFinancials(symbol, runId)
      .then((data) => {
        if (!alive) return;
        setPage(data);
        const ratios = data.metrics.filter((m) => m.unit === "ratio" && !m.metric_id.includes("cagr"));
        setVisibleIds(defaultVisibleIds(ratios));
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
      for (const p of m.points) years.add(p.fiscal_year);
    }
    return [...years].sort();
  }, [page]);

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

  const ratioMetrics = page.metrics.filter((m) => m.unit === "ratio" && !m.metric_id.includes("cagr"));
  const allIds = ratioMetrics.map((m) => m.metric_id);
  const toggleMetric = (metricId: string) => {
    setVisibleIds((prev) => {
      const next = new Set(prev);
      if (next.has(metricId)) {
        if (next.size > 1) next.delete(metricId);
      } else {
        next.add(metricId);
      }
      return next;
    });
  };

  return (
    <div>
      <p className="meta">
        <Link href={`/c/${encodeURIComponent(page.symbol)}`}>仪表盘</Link>
        {" · "}
        数据截止 {page.data_as_of || "—"} · run {page.run_id.slice(0, 8)} · {page.status}
      </p>
      <h1 className="section-title" style={{ marginTop: "0.5rem" }}>
        {page.name} · 财务质量
      </h1>
      <p className="meta">{page.disclaimer}</p>

      <div className="score-strip">
        <div className="score-cell">
          <div className="label">综合（财务）</div>
          <div className="value">{formatScore(page.scores.overall)}</div>
        </div>
        <div className="score-cell">
          <div className="label">盈利</div>
          <div className="value">{formatScore(page.scores.profitability)}</div>
        </div>
        <div className="score-cell">
          <div className="label">成长</div>
          <div className="value">{formatScore(page.scores.growth)}</div>
        </div>
        <div className="score-cell">
          <div className="label">现金流</div>
          <div className="value">{formatScore(page.scores.cashflow)}</div>
        </div>
        <div className="score-cell">
          <div className="label">资产负债</div>
          <div className="value">{formatScore(page.scores.balance_sheet)}</div>
        </div>
      </div>

      {page.missing_fields.length > 0 && (
        <p className="meta">缺数字段：{page.missing_fields.join(", ")}</p>
      )}

      <h2 className="section-title">结论（可点开证据）</h2>
      <div className="claims">
        {page.claims.map((c) => (
          <button key={c.claim_id} type="button" className="claim" onClick={() => setActive(c)}>
            <span>{c.text}</span>
            <span className={`badge ${c.confidence}`}>{c.confidence}</span>
          </button>
        ))}
      </div>

      <h2 className="section-title">关键比率时间序列</h2>
      <RatioTrendChart
        years={yearCols}
        series={ratioMetrics}
        visibleIds={visibleIds}
        onToggle={toggleMetric}
      />
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>指标</th>
              {yearCols.map((y) => (
                <th key={y}>{y}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ratioMetrics.map((m) => {
              const byYear = new Map(m.points.map((p) => [p.fiscal_year, p]));
              const on = visibleIds.has(m.metric_id);
              return (
                <tr
                  key={m.metric_id}
                  className={on ? undefined : "is-dim"}
                  onClick={() => toggleMetric(m.metric_id)}
                >
                  <td>
                    <span className="ratio-name">
                      <span
                        className="ratio-chart__swatch"
                        style={{
                          background: on ? seriesColor(m.metric_id, allIds) : "transparent",
                          borderColor: seriesColor(m.metric_id, allIds),
                        }}
                      />
                      {m.name}
                    </span>
                  </td>
                  {yearCols.map((y) => {
                    const p = byYear.get(y);
                    return (
                      <td key={y}>
                        {p?.insufficient_data || p?.value == null ? "—" : formatRatio(p.value)}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {active && <EvidenceDrawer claim={active} onClose={() => setActive(null)} />}
    </div>
  );
}

export default function FinancialsPage() {
  return (
    <Suspense fallback={<p className="meta">加载中…</p>}>
      <FinancialsInner />
    </Suspense>
  );
}
