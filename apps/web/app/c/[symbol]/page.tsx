"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import {
  addWatchlist,
  createAnalysis,
  getAlerts,
  getClaim,
  getDashboard,
  removeWatchlist,
  type AlertView,
  type ClaimView,
  type DashboardView,
} from "@/lib/api";
import { useRouter } from "next/navigation";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";

function fmt(n: number | null | undefined, digits = 2) {
  if (n == null || Number.isNaN(n)) return "—";
  return n.toLocaleString("zh-CN", { maximumFractionDigits: digits });
}

function pct(n: number | null | undefined) {
  if (n == null || Number.isNaN(n)) return "—";
  return `${(n * 100).toFixed(1)}%`;
}

function score(n: number | null | undefined) {
  if (n == null || Number.isNaN(n)) return "—";
  return n.toFixed(0);
}

function DashboardInner() {
  const params = useParams<{ symbol: string }>();
  const search = useSearchParams();
  const symbol = decodeURIComponent(params.symbol);
  const runId = search.get("run_id") || undefined;
  const router = useRouter();
  const [dash, setDash] = useState<DashboardView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState<ClaimView | null>(null);
  const [alerts, setAlerts] = useState<AlertView[]>([]);
  const [watchBusy, setWatchBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    getDashboard(symbol, runId)
      .then((d) => {
        if (alive) setDash(d);
      })
      .catch((err) => {
        if (alive) setError(err instanceof Error ? err.message : "加载失败");
      });
    getAlerts(symbol)
      .then((a) => {
        if (alive) setAlerts(a);
      })
      .catch(() => {
        /* ignore */
      });
    return () => {
      alive = false;
    };
  }, [symbol, runId]);

  async function toggleWatch() {
    if (!dash) return;
    setWatchBusy(true);
    try {
      if (dash.watching) {
        await removeWatchlist(dash.symbol);
        setDash({ ...dash, watching: false });
      } else {
        await addWatchlist(dash.symbol);
        setDash({ ...dash, watching: true });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "跟踪操作失败");
    } finally {
      setWatchBusy(false);
    }
  }

  async function rerun() {
    setLoading(true);
    setError(null);
    try {
      const r = await createAnalysis(symbol, true);
      router.push(`/runs/${r.run_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "分析失败");
      setLoading(false);
    }
  }

  async function openClaim(claimId?: string) {
    if (!claimId) return;
    try {
      const c = await getClaim(claimId);
      setActive(c);
    } catch {
      /* ignore missing */
    }
  }

  if (error && !dash) {
    return (
      <div>
        <p className="error">{error}</p>
        <p className="meta">若尚未分析，请先发起分析任务。</p>
        <button className="btn" type="button" onClick={rerun} disabled={loading}>
          {loading ? "分析中…" : "开始分析"}
        </button>
      </div>
    );
  }

  if (!dash) {
    return <p className="meta">加载仪表盘…</p>;
  }

  return (
    <div>
      <header style={{ marginBottom: "1.25rem" }}>
        <h1 className="section-title" style={{ marginTop: 0, marginBottom: "0.35rem" }}>
          {dash.name}
        </h1>
        <p className="meta">
          {dash.symbol} · {dash.market || "A"} · 数据截止 {dash.data_as_of || "—"} · {dash.status} · 引擎{" "}
          {dash.engine_version}
          {dash.open_alert_count > 0 ? ` · 告警 ${dash.open_alert_count}` : ""}
        </p>
        <p className="meta">
          数据来源：{dash.provider || "—"}
          {dash.sources?.length ? `（${dash.sources.join(", ")}）` : ""}
          {dash.fixture_fallback ? " · 已回退 fixture（非纯真数）" : ""}
        </p>
        <p className="meta">{dash.disclaimer}</p>
        <div style={{ marginTop: "0.5rem", display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <button className="btn" type="button" onClick={toggleWatch} disabled={watchBusy}>
            {dash.watching ? "取消跟踪" : "加入跟踪"}
          </button>
        </div>
      </header>

      <div className="verdict-bar">
        <span className="meta">观察结论</span>
        <strong>{dash.observation_verdict}</strong>
        {dash.observation_code && <span className="meta">({dash.observation_code})</span>}
      </div>

      {alerts.length > 0 && (
        <section className="narrative-blocks">
          <h2 className="section-title">跟踪告警</h2>
          <div className="claims">
            {alerts.map((a) => (
              <div key={a.id} className="claim" style={{ cursor: "default" }}>
                <span>{a.message}</span>
                <span className="meta">{a.rule_id}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="score-strip">
        <div className="score-cell">
          <div className="label">质量综合</div>
          <div className="value">{score(dash.quality_score)}</div>
        </div>
        <div className="score-cell">
          <div className="label">盈利 / 成长 / 现金流 / 资产负债</div>
          <div className="value" style={{ fontSize: "1.1rem" }}>
            {score(dash.quality_subscores.profitability)} · {score(dash.quality_subscores.growth)} ·{" "}
            {score(dash.quality_subscores.cashflow)} · {score(dash.quality_subscores.balance_sheet)}
          </div>
        </div>
        <div className="score-cell">
          <div className="label">商业 / 护城河 / 治理</div>
          <div className="value" style={{ fontSize: "1.1rem" }}>
            {score(dash.business_score)} · {score(dash.moat_score)} · {score(dash.governance_score)}
          </div>
        </div>
        <div className="score-cell">
          <div className="label">Investment Score</div>
          <div className="value">{score(dash.investment_score)}</div>
        </div>
        <div className="score-cell">
          <div className="label">估值子分</div>
          <div className="value">{score(dash.valuation_score)}</div>
        </div>
        <div className="score-cell">
          <div className="label">风险等级</div>
          <div className="value" style={{ fontSize: "1.35rem", textTransform: "uppercase" }}>
            {dash.risk_level || "—"}
          </div>
        </div>
      </div>
      {(dash.industry || (dash.investment_uncovered && dash.investment_uncovered.length > 0)) && (
        <p className="meta" style={{ marginTop: "0.5rem" }}>
          {dash.industry ? `行业 ${dash.industry}` : ""}
          {dash.industry && dash.investment_uncovered?.length ? " · " : ""}
          {dash.investment_uncovered?.length
            ? `未覆盖维度：${dash.investment_uncovered.join(", ")}（权重已归一）`
            : ""}
        </p>
      )}

      <section className="valuation-hero">
        <div className="vh-grid">
          <div>
            <div className="label">现价</div>
            <div className="vh-num">¥{fmt(dash.price)}</div>
          </div>
          <div>
            <div className="label">Base 价值</div>
            <div className="vh-num">¥{fmt(dash.base_value)}</div>
          </div>
          <div>
            <div className="label">价值区间</div>
            <div className="vh-num" style={{ fontSize: "1.25rem" }}>
              Bear ¥{fmt(dash.bear_value)} · Bull ¥{fmt(dash.bull_value)}
            </div>
          </div>
          <div>
            <div className="label">安全边际（相对 Base）</div>
            <div className="vh-num">{pct(dash.safety_margin_base)}</div>
          </div>
        </div>
        <p className="meta" style={{ marginTop: "0.85rem" }}>
          相对现价空间：Bear {pct(dash.upside_bear)} · Base {pct(dash.upside_base)} · Bull{" "}
          {pct(dash.upside_bull)}
          {dash.pe_percentile != null ? ` · PE 分位 ${dash.pe_percentile.toFixed(0)}` : ""}
          {dash.pb_percentile != null ? ` · PB 分位 ${dash.pb_percentile.toFixed(0)}` : ""}
        </p>
      </section>

      <section className="narrative-blocks">
        <h2 className="section-title">为什么值得跟踪？</h2>
        <div className="claims">
          {(dash.why_track || []).map((b, i) => (
            <button
              key={`t-${i}`}
              type="button"
              className="claim"
              onClick={() => openClaim(b.claim_ids?.[0])}
            >
              <span>{b.text}</span>
            </button>
          ))}
        </div>
        <h2 className="section-title">为什么现在不一定下手？</h2>
        <div className="claims">
          {(dash.why_wait || []).map((b, i) => (
            <button
              key={`w-${i}`}
              type="button"
              className="claim"
              onClick={() => openClaim(b.claim_ids?.[0])}
            >
              <span>{b.text}</span>
            </button>
          ))}
        </div>
        {dash.path_conclusion && (
          <>
            <h2 className="section-title">系统路径结论</h2>
            <p className="path-line">{dash.path_conclusion}</p>
            <p className="meta">叙事来源：{dash.narrative_source || "—"}</p>
          </>
        )}
      </section>

      {dash.missing_fields.length > 0 && (
        <p className="meta">缺数字段：{dash.missing_fields.join(", ")}</p>
      )}

      <nav className="section-nav">
        <Link href={`/c/${encodeURIComponent(dash.symbol)}/report/financials?run_id=${dash.run_id}`}>
          财务质量
        </Link>
        <Link href={`/c/${encodeURIComponent(dash.symbol)}/report/quality?run_id=${dash.run_id}`}>
          质量扩展
        </Link>
        <Link href={`/c/${encodeURIComponent(dash.symbol)}/report/peers?run_id=${dash.run_id}`}>
          同业对比
        </Link>
        <Link href={`/c/${encodeURIComponent(dash.symbol)}/report/valuation?run_id=${dash.run_id}`}>
          估值与情景
        </Link>
        <Link href={`/c/${encodeURIComponent(dash.symbol)}/report/risk?run_id=${dash.run_id}`}>
          风险雷达
        </Link>
        <Link href={`/c/${encodeURIComponent(dash.symbol)}/report/thesis?run_id=${dash.run_id}`}>
          Investment Thesis
        </Link>
        <Link href={`/c/${encodeURIComponent(dash.symbol)}/assumptions`}>假设集</Link>
        <button className="btn" type="button" onClick={rerun} disabled={loading}>
          {loading ? "分析中…" : "重新分析"}
        </button>
      </nav>
      {active && <EvidenceDrawer claim={active} onClose={() => setActive(null)} />}
    </div>
  );
}

export default function DashboardPage() {
  return (
    <Suspense fallback={<p className="meta">加载中…</p>}>
      <DashboardInner />
    </Suspense>
  );
}
