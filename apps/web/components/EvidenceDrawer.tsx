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
          claim_id: {claim.claim_id}
          <br />
          confidence: {claim.confidence}
        </p>

        {claim.calc_trace && (
          <>
            <h3 className="section-title">计算公式</h3>
            <p>{claim.calc_trace.formula}</p>
            <h3 className="section-title">calc_trace</h3>
            <pre>{JSON.stringify(claim.calc_trace, null, 2)}</pre>
          </>
        )}

        <h3 className="section-title">Evidence</h3>
        {claim.evidences.length === 0 && <p className="meta">无附加证据对象</p>}
        {claim.evidences.map((e) => (
          <div key={e.evidence_id} style={{ marginBottom: "1rem" }}>
            <p className="meta">
              {e.evidence_id} · {e.kind}
              {e.provider ? ` · ${e.provider}` : ""}
              {e.page != null ? ` · p.${e.page}` : ""}
            </p>
            {e.source_uri && (
              <p className="meta">
                source: <a href={e.source_uri}>{e.source_uri}</a>
              </p>
            )}
            {typeof e.payload?.quote === "string" && (
              <blockquote style={{ borderLeft: "3px solid #ccc", paddingLeft: "0.75rem" }}>
                {e.payload.quote}
              </blockquote>
            )}
            <pre>{JSON.stringify(e.payload, null, 2)}</pre>
          </div>
        ))}
      </aside>
    </div>
  );
}
