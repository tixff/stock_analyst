"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import { getClaim, getPeers, type ClaimView, type PeerComparePage } from "@/lib/api";

function pct(n: number | null | undefined) {
  if (n == null || Number.isNaN(n)) return "—";
  return `${(n * 100).toFixed(1)}%`;
}

function num(n: number | null | undefined) {
  if (n == null || Number.isNaN(n)) return "—";
  return n.toFixed(1);
}

function PeersInner() {
  const params = useParams<{ symbol: string }>();
  const search = useSearchParams();
  const symbol = decodeURIComponent(params.symbol);
  const runId = search.get("run_id") || undefined;
  const [page, setPage] = useState<PeerComparePage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<ClaimView | null>(null);

  useEffect(() => {
    getPeers(symbol, runId)
      .then(setPage)
      .catch((err) => setError(err instanceof Error ? err.message : "加载失败"));
  }, [symbol, runId]);

  if (error) return <p className="error">{error}</p>;
  if (!page) return <p className="meta">加载同业对比…</p>;

  return (
    <div>
      <p className="meta">
        <Link href={`/c/${encodeURIComponent(page.symbol)}?run_id=${page.run_id}`}>← 仪表盘</Link>
      </p>
      <h1 className="section-title">同业对比</h1>
      <p className="meta">
        {page.name} · {page.industry || "行业未知"} · 引擎 {page.engine_version}
      </p>
      <p className="meta">{page.disclaimer}</p>

      <div className="peer-table-wrap">
        <table className="peer-table">
          <thead>
            <tr>
              <th>公司</th>
              <th>ROE</th>
              <th>毛利率</th>
              <th>净利率</th>
              <th>资产负债率</th>
              <th>质量分</th>
            </tr>
          </thead>
          <tbody>
            {page.rows.map((r) => (
              <tr key={r.symbol} className={r.is_self ? "self-row" : undefined}>
                <td>
                  {r.name}
                  {r.is_self ? " ★" : ""}
                  <div className="meta">{r.symbol}</div>
                </td>
                <td>{pct(r.roe)}</td>
                <td>{pct(r.gross_margin)}</td>
                <td>{pct(r.net_margin)}</td>
                <td>{pct(r.debt_ratio)}</td>
                <td>{num(r.quality_overall)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {Object.keys(page.self_ranks || {}).length > 0 && (
        <p className="meta" style={{ marginTop: "0.75rem" }}>
          本公司位次（1=最优）：{" "}
          {Object.entries(page.self_ranks)
            .filter(([, v]) => v != null)
            .map(([k, v]) => `${k}=${v}`)
            .join(" · ")}
        </p>
      )}

      <h2 className="section-title">结论 claims</h2>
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
            <span>{c.text}</span>
          </button>
        ))}
      </div>
      {active && <EvidenceDrawer claim={active} onClose={() => setActive(null)} />}
    </div>
  );
}

export default function PeersPage() {
  return (
    <Suspense fallback={<p className="meta">加载中…</p>}>
      <PeersInner />
    </Suspense>
  );
}
