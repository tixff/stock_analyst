"use client";

import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import { PageHeader } from "@/components/PageHeader";
import { ReportNav } from "@/components/ReportNav";
import { StatusCard, type StatusTone } from "@/components/StatusCard";
import { getClaim, getThesis, type ClaimView, type ThesisReportPage } from "@/lib/api";
import { confLabel } from "@/lib/format";

const SECTIONS: { key: string; title: string; kicker: string; tone: StatusTone }[] = [
  { key: "bull", title: "上行逻辑", kicker: "为何可能更好", tone: "green" },
  { key: "bear", title: "下行逻辑", kicker: "为何可能更差", tone: "red" },
  { key: "what_must_go_right", title: "兑现条件", kicker: "逻辑要成立需要", tone: "yellow" },
  { key: "what_would_change_my_mind", title: "证伪条件", kicker: "什么情况下改判断", tone: "yellow" },
];

function verdictTone(code?: string | null): StatusTone {
  if (code === "avoid_until_cleared") return "red";
  if (code === "watch_for_entry") return "green";
  if (code === "wait_better_price" || code === "deep_research" || code === "partial_assessment") return "yellow";
  return "muted";
}

function sourceLabel(source?: string | null) {
  if (source === "template") return "规则模板";
  if (source === "llm") return "模型改写";
  return source || "—";
}

function localize(text: string) {
  return text
    .replace(/^上行逻辑：/, "")
    .replace(/^下行风险：/, "")
    .replaceAll("（mid）", "（中位）")
    .replaceAll("（low）", "（偏低）")
    .replaceAll("（high）", "（偏高）")
    .replaceAll("（green）", "（绿灯）")
    .replaceAll("（yellow）", "（黄灯）")
    .replaceAll("（red）", "（红灯）")
    .replaceAll("Base/Bull", "基准/乐观情景")
    .replace(/（code=[^）]+）/g, "")
    .replace(/\(code=[^)]+\)/g, "")
    .trim();
}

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

  async function openClaim(claimId?: string | null, fallback?: ClaimView) {
    if (!claimId && !fallback) return;
    if (claimId) {
      try {
        setActive(await getClaim(claimId));
        return;
      } catch {
        /* use fallback */
      }
    }
    if (fallback) setActive(fallback);
  }

  if (error) return <p className="error">{error}</p>;
  if (!page) return <p className="meta">加载投资逻辑…</p>;

  const tone = verdictTone(page.observation_code);
  const byKey = new Map(page.sections.map((s) => [s.key, s]));

  return (
    <div>
      <PageHeader
        title={page.name}
        subtitle="投资逻辑"
        symbol={page.symbol}
        asOf={page.data_as_of}
        status={page.status}
      />
      <ReportNav symbol={page.symbol} runId={page.run_id} />

      <section className="fin-hero fin-hero--solo">
        <div>
          <div className="label">观察结论</div>
          <div className={`fin-hero__score fin-hero__score--phrase is-${tone}`}>
            {page.observation_verdict || "暂无结论"}
          </div>
          <p className="meta">
            来源 {sourceLabel(page.source)}
            {page.degraded ? " · 叙事已降级（未用模型改写）" : ""}
          </p>
          <p className="meta">这是研究观察，不是买卖建议。</p>
        </div>
      </section>

      <div className="status-grid">
        {SECTIONS.map((spec) => {
          const sec = byKey.get(spec.key);
          const bullets = sec?.bullets || [];
          return (
            <StatusCard
              key={spec.key}
              tone={spec.tone}
              kicker={spec.kicker}
              title={spec.title}
              pill={`${bullets.length} 条`}
            >
              {bullets.length === 0 ? (
                <p className="meta">暂无条目。</p>
              ) : (
                <div className="fin-claims">
                  {bullets.map((b, i) => {
                    const cid = b.claim_ids?.[0];
                    if (!cid) {
                      return (
                        <p key={`${spec.key}-${i}`} className="meta">
                          {localize(b.text)}
                        </p>
                      );
                    }
                    return (
                      <button
                        key={`${spec.key}-${i}`}
                        type="button"
                        className="fin-claim"
                        title="查看依据"
                        onClick={() => openClaim(cid)}
                      >
                        {localize(b.text)}
                      </button>
                    );
                  })}
                </div>
              )}
            </StatusCard>
          );
        })}
      </div>

      {page.claims.length > 0 && (
        <>
          <h2 className="section-title">观察结论依据</h2>
          <div className="fin-claims">
            {page.claims.map((c) => (
              <button
                key={c.claim_id}
                type="button"
                className="fin-claim"
                title="查看依据"
                onClick={() => openClaim(c.claim_id, c)}
              >
                {localize(c.text)}
                <span className="faint"> · {confLabel(c.confidence)}</span>
              </button>
            ))}
          </div>
        </>
      )}

      <p className="faint">{page.disclaimer}</p>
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
