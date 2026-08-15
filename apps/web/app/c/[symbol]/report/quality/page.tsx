"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import { getClaim, getQualityExtra, type ClaimView, type QualityExtraPage } from "@/lib/api";

function score(n: number | null | undefined) {
  if (n == null || Number.isNaN(n)) return "—";
  return n.toFixed(0);
}

function QualityInner() {
  const params = useParams<{ symbol: string }>();
  const search = useSearchParams();
  const symbol = decodeURIComponent(params.symbol);
  const runId = search.get("run_id") || undefined;
  const [page, setPage] = useState<QualityExtraPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<ClaimView | null>(null);

  useEffect(() => {
    getQualityExtra(symbol, runId)
      .then(setPage)
      .catch((err) => setError(err instanceof Error ? err.message : "加载失败"));
  }, [symbol, runId]);

  if (error) return <p className="error">{error}</p>;
  if (!page) return <p className="meta">加载质量扩展…</p>;

  const blocks = [
    { key: "business", title: "商业模式", dim: page.business },
    {
      key: "persistence",
      title: "经济利润持续性",
      dim: {
        score: page.economic_persistence ?? (page.moat.subscores?.economic_persistence as number | null) ?? null,
        confidence: "medium",
        subscores: {},
      },
    },
    { key: "moat", title: "护城河（文档证据）", dim: page.moat },
    { key: "governance", title: "治理", dim: page.governance },
    ...(page.competition
      ? [{ key: "competition" as const, title: "竞争格局", dim: page.competition }]
      : []),
  ];

  return (
    <div>
      <p className="meta">
        <Link href={`/c/${encodeURIComponent(page.symbol)}?run_id=${page.run_id}`}>← 仪表盘</Link>
      </p>
      <h1 className="section-title">质量扩展</h1>
      <p className="meta">
        {page.name} · Investment Score{" "}
        {page.investment_score.display_suppressed ? "—" : score(page.investment_score.overall)}
        （覆盖权重 {page.investment_score.covered_weight.toFixed(0)}%）· 引擎 {page.engine_version}
      </p>
      <p className="meta">
        护城河仅计文档证据；毛利/ROE 持续性单独展示，不计入护城河维。
      </p>
      <p className="meta">{page.disclaimer}</p>

      <div className="score-strip">
        {blocks.map((b) => (
          <div className="score-cell" key={b.key}>
            <div className="label">{b.title}</div>
            <div className="value">{score(b.dim.score)}</div>
            <div className="meta">{b.dim.confidence || "—"}</div>
          </div>
        ))}
      </div>

      <h2 className="section-title">十一维明细</h2>
      <div className="peer-table-wrap">
        <table className="peer-table">
          <thead>
            <tr>
              <th>维度</th>
              <th>权重</th>
              <th>得分</th>
              <th>计入</th>
            </tr>
          </thead>
          <tbody>
            {page.investment_score.dimensions.map((d) => (
              <tr key={d.key}>
                <td>{d.label}</td>
                <td>{d.weight}%</td>
                <td>{score(d.score)}</td>
                <td>{d.included ? "是" : "否"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {page.investment_score.uncovered.length > 0 && (
        <p className="meta">未覆盖：{page.investment_score.uncovered.join(", ")}</p>
      )}

      <h2 className="section-title">年报文档</h2>
      {(page.documents || []).length === 0 ? (
        <p className="meta">暂无年报抽取结果（缺正文时商业六问保持数据不足）</p>
      ) : (
        <ul className="meta">
          {(page.documents || []).map((d, i) => (
            <li key={d.id || i}>
              {d.title || "文档"} · {d.extract_status || "—"}
              {d.page_count != null ? ` · ${d.page_count} 页` : ""}
              {d.provider ? ` · ${d.provider}` : ""}
              {d.source_uri ? (
                <>
                  {" "}
                  ·{" "}
                  <a href={d.source_uri} target="_blank" rel="noreferrer">
                    来源
                  </a>
                </>
              ) : null}
            </li>
          ))}
        </ul>
      )}

      <h2 className="section-title">证据 claims</h2>
      <div className="claims">
        {page.claims.map((c) => (
          <button
            key={c.claim_id}
            type="button"
            className="claim"
            onClick={async () => {
              try {
                setActive(await getClaim(c.claim_id));
              } catch {
                setActive(c);
              }
            }}
          >
            <span className="meta">{c.section}</span>
            <span>{c.text}</span>
          </button>
        ))}
      </div>
      {active && <EvidenceDrawer claim={active} onClose={() => setActive(null)} />}
    </div>
  );
}

export default function QualityPage() {
  return (
    <Suspense fallback={<p className="meta">加载中…</p>}>
      <QualityInner />
    </Suspense>
  );
}
