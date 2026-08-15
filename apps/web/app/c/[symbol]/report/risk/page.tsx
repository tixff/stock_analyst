"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { getRisk, type ClaimView, type RiskReportPage } from "@/lib/api";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";

function RiskInner() {
  const params = useParams<{ symbol: string }>();
  const search = useSearchParams();
  const symbol = decodeURIComponent(params.symbol);
  const runId = search.get("run_id") || undefined;
  const [page, setPage] = useState<RiskReportPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<ClaimView | null>(null);

  useEffect(() => {
    getRisk(symbol, runId)
      .then(setPage)
      .catch((e) => setError(e instanceof Error ? e.message : "加载失败"));
  }, [symbol, runId]);

  if (error) return <p className="error">{error}</p>;
  if (!page) return <p className="meta">加载风险报告…</p>;

  return (
    <div>
      <p className="meta">
        <Link href={`/c/${encodeURIComponent(page.symbol)}?run_id=${page.run_id}`}>仪表盘</Link>
        {" · "}
        {page.name} · 等级 <strong>{page.risk.risk_level}</strong>
        {page.risk.veto ? " · 一票否决标记" : ""}
      </p>
      <h1 className="section-title">风险雷达</h1>
      <p className="meta">{page.disclaimer}</p>

      <h2 className="section-title">Top 3</h2>
      <ul className="steps">
        {page.risk.top3.map((t) => (
          <li key={t.dimension}>
            <span>
              {t.dimension} · {t.summary}
            </span>
            <span className={`badge ${t.level === "red" ? "insufficient_data" : t.level === "yellow" ? "medium" : "high"}`}>
              {t.level}
            </span>
          </li>
        ))}
      </ul>

      <h2 className="section-title">全维度</h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>维度</th>
              <th>等级</th>
              <th>说明</th>
              <th>置信度</th>
            </tr>
          </thead>
          <tbody>
            {page.risk.radar.map((r) => (
              <tr key={r.dimension}>
                <td>{r.dimension}</td>
                <td>{r.level}</td>
                <td style={{ textAlign: "left" }}>{r.summary}</td>
                <td>{r.confidence}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2 className="section-title">结论（可下钻）</h2>
      <div className="claims">
        {page.claims.map((c) => (
          <button key={c.claim_id} type="button" className="claim" onClick={() => setActive(c)}>
            <span>{c.text}</span>
            <span className={`badge ${c.confidence}`}>{c.confidence}</span>
          </button>
        ))}
      </div>
      {active && <EvidenceDrawer claim={active} onClose={() => setActive(null)} />}
    </div>
  );
}

export default function RiskPage() {
  return (
    <Suspense fallback={<p className="meta">加载中…</p>}>
      <RiskInner />
    </Suspense>
  );
}
