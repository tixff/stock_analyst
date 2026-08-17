"use client";

import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import { MetricTile } from "@/components/MetricTile";
import { PageHeader } from "@/components/PageHeader";
import { ReportNav } from "@/components/ReportNav";
import { StatusCard, type StatusTone } from "@/components/StatusCard";
import {
  getClaim,
  getQualityExtra,
  type ClaimView,
  type DocumentView,
  type QualityExtraPage,
} from "@/lib/api";
import { confLabel, score, scoreBand } from "@/lib/format";

const SIX_Q: { id: string; label: string }[] = [
  { id: "sells_what", label: "卖什么" },
  { id: "customers", label: "客户是谁" },
  { id: "how_earns", label: "如何赚钱" },
  { id: "cost_drivers", label: "成本驱动" },
  { id: "growth_drivers", label: "增长驱动" },
  { id: "risks", label: "主要风险" },
];

const MOAT_SOFT: { id: string; label: string }[] = [
  { id: "brand", label: "品牌" },
  { id: "network_effects", label: "网络效应" },
  { id: "switching_costs", label: "转换成本" },
  { id: "scarce_assets", label: "稀缺资产" },
];

const DIM_GROUPS: { title: string; keys: string[] }[] = [
  { title: "质量与年报", keys: ["business_model", "industry_space", "competition", "moat", "governance"] },
  { title: "财务", keys: ["profitability", "roe_capital", "cashflow", "balance_sheet", "growth"] },
  { title: "估值", keys: ["valuation"] },
];

const DIM_LABEL: Record<string, string> = {
  business_model: "商业模式",
  industry_space: "行业空间",
  competition: "竞争格局",
  moat: "护城河",
  profitability: "盈利能力",
  roe_capital: "ROE / 资本回报",
  cashflow: "现金流",
  balance_sheet: "资产负债表",
  governance: "管理层与治理",
  growth: "成长性",
  valuation: "估值与安全边际",
};

function claimBase(id: string) {
  return id.split(":")[0];
}

function num(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

function extractLabel(status?: string | null) {
  if (status === "ok") return "已抽取";
  if (status === "failed") return "抽取失败";
  if (status === "queued") return "排队中";
  return status || "—";
}

function extractTone(status?: string | null): StatusTone {
  if (status === "ok") return "green";
  if (status === "failed") return "red";
  if (status === "queued") return "yellow";
  return "muted";
}

function providerLabel(p?: string | null) {
  if (p === "sec_edgar") return "SEC";
  if (p === "cninfo" || p === "sse" || p === "szse") return "巨潮/交易所";
  if (p === "hkex") return "港交所";
  return p || "来源";
}

function suppressReason(r?: string | null) {
  if (r === "advisor_not_ready") return "顾问层未就绪，综合分暂不展示";
  if (r === "covered_weight_below_min") return "覆盖权重不足，综合分暂不展示";
  return "综合分暂不展示";
}

function dimTitle(d: { score: number | null; confidence: string | null }) {
  if (d.score == null) {
    return d.confidence === "insufficient_data" ? "未计入" : "未评分";
  }
  const band = scoreBand(d.score);
  return `${score(d.score)} · ${band.label}`;
}

function dimTone(d: { score: number | null }): StatusTone {
  return scoreBand(d.score).tone;
}

function findClaim(claims: ClaimView[], base: string) {
  return claims.find((c) => claimBase(c.claim_id) === base) || null;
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

  async function openClaim(c: ClaimView | null) {
    if (!c) return;
    try {
      setActive(await getClaim(c.claim_id));
    } catch {
      setActive(c);
    }
  }

  if (error) return <p className="error">{error}</p>;
  if (!page) return <p className="meta">加载质量报告…</p>;

  const inv = page.investment_score;
  const suppressed = Boolean(inv.display_suppressed);
  const displayScore = suppressed ? null : inv.overall;
  const overall = scoreBand(displayScore);
  const covered = inv.covered_weight;
  const uncoveredLabels = (inv.dimensions || [])
    .filter((d) => !d.included)
    .map((d) => d.label || DIM_LABEL[d.key] || d.key);
  const bizSubs = page.business.subscores || {};
  const moatSubs = page.moat.subscores || {};
  const govSubs = page.governance.subscores || {};
  const persist = page.economic_persistence ?? num(moatSubs.economic_persistence);
  const sixHits = num(bizSubs.six_q_hits);
  const sixTotal = num(bizSubs.six_q_total) || SIX_Q.length;
  const docs = page.documents || [];
  const bySection = (section: string) => page.claims.filter((c) => c.section === section);

  const heroTiles = [
    { key: "business", label: "商业模式", value: page.business.score, hint: confLabel(page.business.confidence) },
    { key: "moat", label: "护城河", value: page.moat.score, hint: "仅年报摘录" },
    { key: "persist", label: "利润持续性", value: persist, hint: "非护城河" },
    { key: "gov", label: "治理", value: page.governance.score, hint: page.governance.score == null ? "缺 L3 不计入" : confLabel(page.governance.confidence) },
    ...(page.competition
      ? [{ key: "comp", label: "竞争格局", value: page.competition.score, hint: confLabel(page.competition.confidence) }]
      : []),
  ];

  return (
    <div>
      <PageHeader
        title={page.name}
        subtitle="质量"
        symbol={page.symbol}
        asOf={page.data_as_of}
        status={page.status}
      />
      <ReportNav symbol={page.symbol} runId={page.run_id} />

      <section className="fin-hero">
        <div>
          <div className="label">综合质量</div>
          <div className={`fin-hero__score is-${overall.tone}`}>
            {suppressed ? "—" : score(displayScore)}
          </div>
          <p className="meta">
            {suppressed
              ? suppressReason(inv.suppress_reason)
              : `${overall.label} · 覆盖权重 ${covered.toFixed(0)}%`}
            {suppressed && inv.overall_raw != null ? ` · 原始分 ${score(inv.overall_raw)}` : ""}
          </p>
          <div className="coverage" aria-label={`覆盖权重 ${covered.toFixed(0)}%`}>
            <div className="coverage__track">
              <div
                className={`coverage__fill is-${covered >= 80 ? "green" : covered >= 60 ? "yellow" : "red"}`}
                style={{ width: `${Math.max(0, Math.min(100, covered))}%` }}
              />
            </div>
            <span className="coverage__label">{covered.toFixed(0)}%</span>
          </div>
          {uncoveredLabels.length > 0 && (
            <p className="meta">
              未覆盖 {uncoveredLabels.join("、")}
              <span className="faint"> · 缺项不计入，已覆盖维度重新加权</span>
            </p>
          )}
        </div>
        <div className="fin-hero__subs">
          {heroTiles.map((t) => {
            const band = scoreBand(t.value);
            return (
              <MetricTile
                key={t.key}
                label={t.label}
                value={score(t.value)}
                hint={`${band.label} · ${t.hint}`}
                muted={t.value == null}
              />
            );
          })}
        </div>
      </section>
      <p className="meta">护城河只用来自年报的摘录；毛利/ROE 稳定性记在「利润持续性」，不计入护城河。</p>

      <div className="status-grid">
        <StatusCard
          tone={dimTone(page.business)}
          kicker="商业模式"
          title={dimTitle(page.business)}
          pill={confLabel(page.business.confidence)}
          stats={[
            { label: "六问完整度", value: sixHits == null ? "—" : `${sixHits.toFixed(0)}/${sixTotal}` },
            { label: "关键项", value: num(bizSubs.critical_ok) === 1 ? "通过" : "未通过" },
          ]}
        >
          <CheckList
            items={SIX_Q.map((q) => {
              const hit = findClaim(page.claims, `biz.${q.id}`);
              const miss = findClaim(page.claims, `biz.${q.id}.missing`);
              return {
                id: q.id,
                label: q.label,
                on: Boolean(hit),
                claim: hit || miss,
              };
            })}
            onOpen={openClaim}
          />
          <ClaimList claims={bySection("business").filter((c) => claimBase(c.claim_id).startsWith("biz.checklist") || claimBase(c.claim_id).startsWith("biz.critical") || claimBase(c.claim_id).startsWith("biz.annual"))} onOpen={openClaim} />
        </StatusCard>

        <StatusCard
          tone={dimTone(page.moat)}
          kicker="护城河"
          title={dimTitle(page.moat)}
          pill="仅年报"
          stats={[
            { label: "文档证据", value: `${num(moatSubs.doc_evidence_count)?.toFixed(0) ?? "0"} 条` },
            { label: "可引用份额", value: findClaim(page.claims, "moat.market_share.quoted") ? "有摘录" : "未找到" },
          ]}
        >
          <CheckList
            items={MOAT_SOFT.map((m) => {
              const hit = findClaim(page.claims, `moat.${m.id}.doc`);
              const miss = findClaim(page.claims, `moat.${m.id}.insufficient`);
              return {
                id: m.id,
                label: m.label,
                on: Boolean(hit) || num(moatSubs[m.id]) != null,
                claim: hit || miss,
              };
            })}
            onOpen={openClaim}
          />
          <ClaimList
            claims={bySection("moat").filter((c) => {
              const id = claimBase(c.claim_id);
              return id.startsWith("moat.score") || id.startsWith("moat.market_share");
            })}
            onOpen={openClaim}
          />
        </StatusCard>

        <StatusCard
          tone={scoreBand(persist).tone}
          kicker="利润持续性"
          title={persist == null ? "未评分" : `${score(persist)} · ${scoreBand(persist).label}`}
          pill="非护城河"
          stats={[
            { label: "毛利率稳定", value: score(num(moatSubs.margin_stability)) },
            { label: "ROE 持续性", value: score(num(moatSubs.roe_persistence)) },
            { label: "相对同业毛利", value: score(num(moatSubs.peer_relative_margin)) },
            { label: "毛利趋势", value: score(num(moatSubs.margin_trend)) },
          ]}
        >
          <ClaimList claims={bySection("persistence")} onOpen={openClaim} />
        </StatusCard>

        <StatusCard
          tone={page.governance.score == null ? "muted" : dimTone(page.governance)}
          kicker="治理"
          title={dimTitle(page.governance)}
          pill={num(govSubs.has_l3) === 1 ? "有 L3" : "缺 L3"}
          stats={[
            { label: "计入综合分", value: page.governance.score == null ? "否" : "是" },
            { label: "财务代理", value: score(num(govSubs.financial_proxy_avg)) },
          ]}
        >
          {page.governance.score == null && (
            <p className="meta">没有质押、立案等结构化字段时，治理维留空，不把杠杆当成治理。</p>
          )}
          <ClaimList claims={bySection("governance")} onOpen={openClaim} />
        </StatusCard>

        {page.competition && (
          <StatusCard
            tone={dimTone(page.competition)}
            kicker="竞争格局"
            title={dimTitle(page.competition)}
            pill={confLabel(page.competition.confidence)}
            stats={[
              { label: "同业样本", value: num(page.competition.subscores?.peer_count)?.toFixed(0) ?? "—" },
              { label: "可比指标", value: num(page.competition.subscores?.ranked_metric_n)?.toFixed(0) ?? "—" },
            ]}
          >
            <ClaimList claims={bySection("competition")} onOpen={openClaim} />
          </StatusCard>
        )}
      </div>

      <h2 className="section-title">年报</h2>
      {docs.length === 0 ? (
        <p className="meta">暂无年报抽取结果。缺正文时，商业六问和护城河会保持数据不足。</p>
      ) : (
        <div className="doc-list">
          {docs.map((d, i) => (
            <DocCard key={d.id || i} doc={d} />
          ))}
        </div>
      )}

      <h2 className="section-title">加权构成</h2>
      <p className="meta">
        「方法权重」是这项在综合分里预定占多少（十一项合计 100%），不是得分进度。缺数据的不计入，综合分按已覆盖项重新加权。
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>维度</th>
              <th>方法权重</th>
              <th>得分</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            {DIM_GROUPS.map((g) => {
              const rows = g.keys
                .map((key) => (inv.dimensions || []).find((d) => d.key === key))
                .filter((d): d is NonNullable<typeof d> => !!d);
              if (!rows.length) return null;
              return (
                <DimGroup key={g.title} title={g.title} rows={rows} />
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="faint">{page.disclaimer}</p>

      {active && <EvidenceDrawer claim={active} onClose={() => setActive(null)} />}
    </div>
  );
}

function CheckList({
  items,
  onOpen,
}: {
  items: { id: string; label: string; on: boolean; claim: ClaimView | null }[];
  onOpen: (c: ClaimView | null) => void;
}) {
  return (
    <ul className="q-check">
      {items.map((it) => (
        <li key={it.id} className={it.on ? "is-on" : "is-off"}>
          <button type="button" className="q-check__btn" onClick={() => onOpen(it.claim)} disabled={!it.claim}>
            <span className="q-check__dot" />
            {it.label}
            <span className="q-check__state">{it.on ? "命中" : "未命中"}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

function ClaimList({
  claims,
  onOpen,
}: {
  claims: ClaimView[];
  onOpen: (c: ClaimView) => void;
}) {
  if (!claims.length) return null;
  const main = claims.filter((c) => c.confidence !== "insufficient_data");
  const rest = claims.filter((c) => c.confidence === "insufficient_data");
  return (
    <div className="fin-claims">
      {main.map((c) => (
        <button key={c.claim_id} type="button" className="fin-claim" title="查看依据" onClick={() => onOpen(c)}>
          {c.text}
        </button>
      ))}
      {rest.length > 0 && (
        <details className="q-miss">
          <summary>数据不足 {rest.length} 条</summary>
          {rest.map((c) => (
            <button key={c.claim_id} type="button" className="fin-claim" title="查看依据" onClick={() => onOpen(c)}>
              {c.text}
            </button>
          ))}
        </details>
      )}
    </div>
  );
}

function DocCard({ doc }: { doc: DocumentView }) {
  const tone = extractTone(doc.extract_status);
  const pillClass =
    tone === "green" ? "pill--green" : tone === "red" ? "pill--red" : tone === "yellow" ? "pill--yellow" : "pill--muted";
  return (
    <article className="doc-card">
      <div>
        <div className="doc-card__title">{doc.title || "年报"}</div>
        <p className="meta">
          {doc.as_of || "日期未知"}
          {doc.page_count != null ? ` · ${doc.page_count} 段` : ""}
          {doc.provider ? ` · ${providerLabel(doc.provider)}` : ""}
        </p>
        {doc.extract_status === "failed" && (
          <p className="meta">源文件在，正文抽取失败；重新分析可重试。</p>
        )}
      </div>
      <div className="doc-card__side">
        <span className={`pill ${pillClass}`}>{extractLabel(doc.extract_status)}</span>
        {doc.source_uri && (
          <a href={doc.source_uri} target="_blank" rel="noreferrer">
            原文
          </a>
        )}
      </div>
    </article>
  );
}

function DimGroup({
  title,
  rows,
}: {
  title: string;
  rows: { key: string; label: string; weight: number; score: number | null; included: boolean }[];
}) {
  return (
    <>
      <tr className="fin-group-row">
        <td colSpan={4}>{title}</td>
      </tr>
      {rows.map((d) => {
        const band = scoreBand(d.score);
        return (
          <tr key={d.key} className={d.included ? undefined : "is-dim"}>
            <td>{d.label}</td>
            <td>{d.weight}%</td>
            <td>{score(d.score)}</td>
            <td>
              <span className={`pill ${d.included ? `pill--${band.tone}` : "pill--muted"}`}>
                {d.included ? band.label : "未覆盖"}
              </span>
            </td>
          </tr>
        );
      })}
    </>
  );
}

export default function QualityPage() {
  return (
    <Suspense fallback={<p className="meta">加载中…</p>}>
      <QualityInner />
    </Suspense>
  );
}
