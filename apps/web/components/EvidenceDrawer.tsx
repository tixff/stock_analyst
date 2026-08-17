"use client";

import type { ClaimView } from "@/lib/api";

export function EvidenceDrawer({
  claim,
  onClose,
}: {
  claim: ClaimView;
  onClose: () => void;
}) {
  return (
    <div className="drawer-backdrop" onClick={onClose} role="presentation">
      <aside
        className="drawer"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-label="证据详情"
      >
        <button type="button" className="close" onClick={onClose}>
          关闭
        </button>
        <h2>证据链</h2>
        <p>{claim.text}</p>
        <p className="meta">
          置信度 <span className={`badge ${claim.confidence}`}>{claim.confidence}</span>
        </p>
        <p className="faint">{claim.claim_id}</p>

        {claim.calc_trace && (
          <>
            <h3 className="section-title">计算公式</h3>
            <p>{claim.calc_trace.formula}</p>
            <details>
              <summary>calc_trace JSON</summary>
              <pre>{JSON.stringify(claim.calc_trace, null, 2)}</pre>
            </details>
          </>
        )}

        <h3 className="section-title">Evidence</h3>
        {claim.evidences.length === 0 && <p className="meta">无附加证据对象</p>}
        {claim.evidences.map((e) => (
          <div key={e.evidence_id} className="status-card" style={{ marginBottom: "0.75rem" }}>
            <p className="meta">
              {e.kind}
              {e.provider ? ` · ${e.provider}` : ""}
              {e.page != null ? ` · p.${e.page}` : ""}
            </p>
            {e.source_uri && (
              <p className="meta">
                <a href={e.source_uri} target="_blank" rel="noreferrer">
                  {e.source_uri}
                </a>
              </p>
            )}
            {typeof e.payload?.quote === "string" && <blockquote>{e.payload.quote}</blockquote>}
            <details>
              <summary>payload JSON</summary>
              <pre>{JSON.stringify(e.payload, null, 2)}</pre>
            </details>
          </div>
        ))}
      </aside>
    </div>
  );
}
