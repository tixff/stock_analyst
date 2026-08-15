"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { getClaim, getThesis, type ClaimView, type ThesisReportPage } from "@/lib/api";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";

function ThesisInner() {
  const params = useParams<{ symbol: string }>();
  const search = useSearchParams();
  const symbol = decodeURIComponent(params.symbol);
  const runId = search.get("run_id") || undefined;
  const [page, setPage] = useState<ThesisReportPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<ClaimView | null>(null);

  useEffect(() => {
    getThesis(symbol, runId)
      .then(setPage)
      .catch((e) => setError(e instanceof Error ? e.message : "加载失败"));
  }, [symbol, runId]);

  async function openClaim(claimId?: string) {
    if (!claimId) return;
    try {
      setActive(await getClaim(claimId));
    } catch {
      /* ignore */
    }
  }

  if (error) return <p className="error">{error}</p>;
  if (!page) return <p className="meta">加载 Thesis…</p>;

  return (
    <div>
      <p className="meta">
        <Link href={`/c/${encodeURIComponent(page.symbol)}?run_id=${page.run_id}`}>仪表盘</Link>
        {" · "}
        {page.name}
        {page.degraded ? " · 叙事降级（模板）" : ""}
        {page.source ? ` · source=${page.source}` : ""}
      </p>
      <h1 className="section-title">Investment Thesis</h1>
      <p className="meta">{page.disclaimer}</p>
      {page.observation_verdict && (
        <div className="verdict-bar">
          <span className="meta">观察结论</span>
          <strong>{page.observation_verdict}</strong>
        </div>
      )}

      {page.sections.map((sec) => (
        <section key={sec.key}>
          <h2 className="section-title">{sec.title}</h2>
          <div className="claims">
            {sec.bullets.map((b, i) => (
              <button
                key={`${sec.key}-${i}`}
                type="button"
                className="claim"
                onClick={() => openClaim(b.claim_ids?.[0])}
              >
                <span>{b.text}</span>
              </button>
            ))}
          </div>
        </section>
      ))}

      {page.claims.length > 0 && (
        <>
          <h2 className="section-title">观察结论依据</h2>
          <div className="claims">
            {page.claims.map((c) => (
              <button key={c.claim_id} type="button" className="claim" onClick={() => setActive(c)}>
                <span>{c.text}</span>
                <span className={`badge ${c.confidence}`}>{c.confidence}</span>
              </button>
            ))}
          </div>
        </>
      )}

      {active && <EvidenceDrawer claim={active} onClose={() => setActive(null)} />}
    </div>
  );
}

export default function ThesisPage() {
  return (
    <Suspense fallback={<p className="meta">加载中…</p>}>
      <ThesisInner />
    </Suspense>
  );
}
