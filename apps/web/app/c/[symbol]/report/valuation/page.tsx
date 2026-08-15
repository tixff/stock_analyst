"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { getValuation, type ClaimView, type ValuationReportPage } from "@/lib/api";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";

function pct(n: number | null | undefined) {
  if (n == null) return "—";
  return `${(n * 100).toFixed(1)}%`;
}

function ValuationInner() {
  const params = useParams<{ symbol: string }>();
  const search = useSearchParams();
  const symbol = decodeURIComponent(params.symbol);
  const runId = search.get("run_id") || undefined;
  const [page, setPage] = useState<ValuationReportPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<ClaimView | null>(null);

  useEffect(() => {
    getValuation(symbol, runId)
      .then(setPage)
      .catch((e) => setError(e instanceof Error ? e.message : "加载失败"));
  }, [symbol, runId]);

  if (error) return <p className="error">{error}</p>;
  if (!page) return <p className="meta">加载估值报告…</p>;
  const v = page.valuation;

  return (
    <div>
      <p className="meta">
        <Link href={`/c/${encodeURIComponent(page.symbol)}?run_id=${page.run_id}`}>仪表盘</Link>
        {" · "}
        {page.name} · {page.status}
      </p>
      <h1 className="section-title">估值与情景</h1>
      <p className="meta">{page.disclaimer}</p>

      <div className="score-strip">
        <div className="score-cell">
          <div className="label">现价</div>
          <div className="value">¥{v.price?.toFixed(2) ?? "—"}</div>
        </div>
        <div className="score-cell">
          <div className="label">PE / 分位</div>
          <div className="value" style={{ fontSize: "1.3rem" }}>
            {v.current_pe?.toFixed(1) ?? "—"} / {v.pe_percentile?.toFixed(0) ?? "—"}
          </div>
        </div>
        <div className="score-cell">
          <div className="label">PB / 分位</div>
          <div className="value" style={{ fontSize: "1.3rem" }}>
            {v.current_pb?.toFixed(2) ?? "—"} / {v.pb_percentile?.toFixed(0) ?? "—"}
          </div>
        </div>
        <div className="score-cell">
          <div className="label">安全边际</div>
          <div className="value">{pct(v.safety_margin_base)}</div>
        </div>
      </div>

      <h2 className="section-title">退出 PE 三情景</h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>情景</th>
              <th>增速</th>
              <th>退出 PE</th>
              <th>前瞻 EPS</th>
              <th>价值</th>
              <th>相对现价</th>
            </tr>
          </thead>
          <tbody>
            {v.scenarios.map((s) => (
              <tr key={s.name}>
                <td>{s.name}</td>
                <td>{pct(s.growth)}</td>
                <td>{s.exit_pe?.toFixed(1) ?? "—"}</td>
                <td>{s.forward_eps?.toFixed(2) ?? "—"}</td>
                <td>{s.value?.toFixed(2) ?? "—"}</td>
                <td>{pct(s.upside_vs_price)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {page.dcf && (
        <>
          <h2 className="section-title">DCF（{page.dcf.method_declaration}）</h2>
          <p className="meta">
            模式 {page.dcf.cashflow_mode}
            {page.dcf.degraded ? " · 已降级（非标准 FCFF 近似或部分假设）" : ""} · 假设集{" "}
            {page.dcf.assumption_set_id}
          </p>
          {page.dcf.bridge && (
            <p className="meta">
              bridge: ΔNWC={page.dcf.bridge.delta_nwc != null ? Number(page.dcf.bridge.delta_nwc).toFixed(0) : "—"}
              {page.dcf.bridge.nwc_source ? `（${page.dcf.bridge.nwc_source}）` : ""}
              {" · "}D&A={String(page.dcf.bridge.da_source || "—")}
              {" · "}基年 FCFF=
              {page.dcf.bridge.base_fcff != null
                ? Number(page.dcf.bridge.base_fcff).toFixed(0)
                : "—"}
            </p>
          )}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>情景</th>
                  <th>WACC</th>
                  <th>永续 g</th>
                  <th>每股价值</th>
                  <th>相对现价</th>
                  <th>FCFF 路径</th>
                </tr>
              </thead>
              <tbody>
                {page.dcf.scenarios.map((s) => (
                  <tr key={s.name}>
                    <td>{s.name}</td>
                    <td>{pct(s.wacc)}</td>
                    <td>{pct(s.terminal_growth)}</td>
                    <td>{s.value_per_share?.toFixed(2) ?? "—"}</td>
                    <td>{pct(s.upside_vs_price)}</td>
                    <td className="meta">
                      {(s.fcff_path || []).map((x) => x.toFixed(0)).join(" → ") || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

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

export default function ValuationPage() {
  return (
    <Suspense fallback={<p className="meta">加载中…</p>}>
      <ValuationInner />
    </Suspense>
  );
}
