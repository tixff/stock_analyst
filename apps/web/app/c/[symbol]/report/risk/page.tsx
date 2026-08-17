"use client";

import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import { MetricTile } from "@/components/MetricTile";
import { PageHeader } from "@/components/PageHeader";
import { ReportNav } from "@/components/ReportNav";
import { StatusCard, type StatusTone } from "@/components/StatusCard";
import { getClaim, getRisk, type ClaimView, type RiskReportPage } from "@/lib/api";
import { confLabel } from "@/lib/format";

type RadarItem = RiskReportPage["risk"]["radar"][number];

const CLAIM_PREFIX: Record<string, string> = {
  财务: "risk.financial",
  现金流: "risk.cashflow",
  资产负债: "risk.leverage",
  估值: "risk.valuation",
  成长: "risk.growth",
};

function claimBase(id: string) {
  return id.split(":")[0];
}

function levelTone(level?: string | null): StatusTone {
  if (level === "green") return "green";
  if (level === "yellow") return "yellow";
  if (level === "red") return "red";
  return "muted";
}

function levelLabel(level?: string | null) {
  if (level === "green") return "绿灯";
  if (level === "yellow") return "黄灯";
  if (level === "red") return "红灯";
  if (level === "unknown") return "未评估";
  return level || "—";
}

function riskLabel(level?: string | null): { label: string; tone: StatusTone } {
  if (level === "low") return { label: "较低", tone: "green" };
  if (level === "medium") return { label: "中等", tone: "yellow" };
  if (level === "high") return { label: "偏高", tone: "red" };
  return { label: "未评", tone: "muted" };
}

function localizeClaim(text: string) {
  return text
    .replaceAll("（green）", "（绿灯）")
    .replaceAll("（yellow）", "（黄灯）")
    .replaceAll("（red）", "（红灯）")
    .replaceAll("（unknown）", "（未评估）");
}

function levelRank(level?: string | null) {
  if (level === "red") return 0;
  if (level === "yellow") return 1;
  if (level === "green") return 2;
  return 3;
}

function findClaim(claims: ClaimView[], dim: string) {
  const prefix = CLAIM_PREFIX[dim];
  if (!prefix) return null;
  return claims.find((c) => claimBase(c.claim_id).startsWith(prefix)) || null;
}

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

  async function openClaim(c: ClaimView) {
    try {
      setActive(await getClaim(c.claim_id));
    } catch {
      setActive(c);
    }
  }

  if (error) return <p className="error">{error}</p>;
  if (!page) return <p className="meta">加载风险报告…</p>;

  const radar = page.risk.radar || [];
  const covered = radar.filter((r) => r.level !== "unknown");
  const unknown = radar.filter((r) => r.level === "unknown");
  const alerts = covered.filter((r) => r.level === "red" || r.level === "yellow");
  const greens = covered.filter((r) => r.level === "green").length;
  const yellows = covered.filter((r) => r.level === "yellow").length;
  const reds = covered.filter((r) => r.level === "red").length;
  const overall = riskLabel(page.risk.risk_level);
  const ordered = [...covered].sort((a, b) => levelRank(a.level) - levelRank(b.level));
  const withClaims = ordered.map((item) => ({ item, claim: findClaim(page.claims, item.dimension) }));
  const usedIds = new Set(withClaims.map((x) => x.claim?.claim_id).filter((id): id is string => !!id));
  const leftover = page.claims.filter((c) => !usedIds.has(c.claim_id));

  return (
    <div>
      <PageHeader
        title={page.name}
        subtitle="风险"
        symbol={page.symbol}
        asOf={page.data_as_of}
        status={page.status}
      />
      <ReportNav symbol={page.symbol} runId={page.run_id} />

      <section className="fin-hero">
        <div>
          <div className="label">综合风险</div>
          <div className={`fin-hero__score is-${overall.tone}`}>{overall.label}</div>
          {page.risk.veto && <p className="error">存在一票否决，顾问结论会停用。</p>}
          <p className="meta">
            已评估 {covered.length} 项
            {unknown.length ? ` · 未覆盖 ${unknown.length} 项` : ""}
          </p>
          <p className="meta">绿灯表示该项未触发规则阈值，不是「没有风险」。</p>
        </div>
        <div className="fin-hero__subs">
          <MetricTile label="绿灯" value={String(greens)} hint="未触发阈值" />
          <MetricTile label="黄灯" value={String(yellows)} hint="需留意" />
          <MetricTile label="红灯" value={String(reds)} hint="需重视" />
          <MetricTile label="未覆盖" value={String(unknown.length)} hint="暂无结构化数据" muted={unknown.length > 0} />
        </div>
      </section>

      {alerts.length === 0 && covered.length > 0 && (
        <div className="peer-stance">
          <StatusCard tone="green" kicker="已评估维度" title="当前没有黄灯或红灯" pill={`${covered.length} 项`}>
            <p className="meta">{covered.map((r) => r.dimension).join("、")}均未触发规则阈值。未覆盖项不表示安全。</p>
          </StatusCard>
        </div>
      )}

      <h2 className="section-title">分项</h2>
      <div className="status-grid">
        {withClaims.map(({ item, claim }) => (
          <DimCard key={item.dimension} item={item} claim={claim} onOpen={openClaim} />
        ))}
        {unknown.length > 0 && (
          <StatusCard
            tone="muted"
            kicker="未覆盖"
            title={`${unknown.map((r) => r.dimension).join("、")}`}
            pill="数据不足"
          >
            <p className="meta">这几项没有结构化输入，所以不评分，也不表示安全。</p>
          </StatusCard>
        )}
      </div>

      {leftover.length > 0 && (
        <div className="fin-claims">
          {leftover.map((c) => (
            <button key={c.claim_id} type="button" className="fin-claim" title="查看依据" onClick={() => openClaim(c)}>
              {localizeClaim(c.text)}
            </button>
          ))}
        </div>
      )}

      <p className="faint">{page.disclaimer}</p>
      {active && <EvidenceDrawer claim={active} onClose={() => setActive(null)} />}
    </div>
  );
}

function DimCard({
  item,
  claim,
  onOpen,
}: {
  item: RadarItem;
  claim: ClaimView | null;
  onOpen: (c: ClaimView) => void;
}) {
  return (
    <StatusCard
      tone={levelTone(item.level)}
      kicker={item.dimension}
      title={levelLabel(item.level)}
      pill={confLabel(item.confidence)}
    >
      <p className="meta">{item.summary}</p>
      {claim && (
        <div className="fin-claims">
          <button type="button" className="fin-claim" title="查看依据" onClick={() => onOpen(claim)}>
            {localizeClaim(claim.text)}
          </button>
        </div>
      )}
    </StatusCard>
  );
}

export default function RiskPage() {
  return (
    <Suspense fallback={<p className="meta">加载中…</p>}>
      <RiskInner />
    </Suspense>
  );
}
