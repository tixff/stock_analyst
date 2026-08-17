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

function moneyPrefix(market?: string | null, currency?: string | null) {
  const cur = (currency || "").toUpperCase();
  const m = (market || "").toUpperCase();
  if (cur === "USD" || m === "US") return "$";
  if (cur === "HKD" || m === "HK") return "HK$";
  return "¥";
}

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
          {dash.symbol} · {dash.market || "A"} · {dash.currency || ""} · 数据截止 {dash.data_as_of || "—"} · {dash.status} · 引擎{" "}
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

      <div
        className={`assessment-status ${dash.advisor_ready ? "assessment-status--ready" : "assessment-status--partial"}`}
      >
        <div className="assessment-status__title">
          {dash.advisor_ready ? "顾问评估就绪" : "财务评估完成 · 顾问评估未就绪"}
        </div>
        <p className="meta" style={{ margin: "0.35rem 0 0" }}>
          当前层级：{dash.assessment_layer === "advisor" ? "顾问评估（L2）" : "财务评估（L1）"}
          {dash.observation_confidence ? ` · 结论置信度 ${dash.observation_confidence}` : ""}
        </p>
        {!dash.advisor_ready && (dash.readiness_gaps ?? []).length > 0 && (
          <ul className="readiness-gaps">
            {(dash.readiness_gaps ?? []).map((g) => (
              <li key={g.code}>{g.message}</li>
            ))}
          </ul>
        )}
      </div>

      {dash.market_context && (
        <div
          className={`market-context-bar market-context-bar--${dash.market_context.light || "insufficient"}`}
        >
          <div className="assessment-status__title">
            市场情景 ·{" "}
            {dash.market_context.light === "green"
              ? "绿灯"
              : dash.market_context.light === "yellow"
                ? "黄灯"
                : dash.market_context.light === "red"
                  ? "红灯"
                  : "数据不足"}
          </div>
          <p className="meta" style={{ margin: "0.35rem 0 0" }}>
            10Y 利率{" "}
            {dash.market_context.bond_yield_10y != null
              ? `${(dash.market_context.bond_yield_10y * 100).toFixed(2)}%`
              : "—"}
            {dash.market_context.rate_trend ? `（${dash.market_context.rate_trend}）` : ""}
            {" · "}
            {dash.market_context.index_name || "宽基"} PE 分位{" "}
            {dash.market_context.index_pe_percentile != null
              ? dash.market_context.index_pe_percentile.toFixed(0)
              : "—"}
            {dash.market_context.safety_margin_threshold != null
              ? ` · 买点安全边际门槛 ${(dash.market_context.safety_margin_threshold * 100).toFixed(1)}%`
              : ""}
            {dash.market_context.stock_vs_index_pe_gap != null
              ? ` · 相对宽基 ${dash.market_context.stock_vs_index_pe_gap >= 0 ? "+" : ""}${dash.market_context.stock_vs_index_pe_gap.toFixed(0)}pct`
              : ""}
          </p>
          <p className="meta" style={{ margin: "0.25rem 0 0", fontSize: "0.75rem" }}>
            来源 {dash.market_context.provider || "—"}
            {dash.market_context.as_of ? ` · as_of ${dash.market_context.as_of}` : ""}
            {" · 仅可降级观察结论，不可升级"}
          </p>
        </div>
      )}

      {dash.policy_risk && (
        <div
          className={`policy-risk-bar policy-risk-bar--${dash.policy_risk.light || "unevaluated"}`}
        >
          <div className="assessment-status__title">
            政策风险 ·{" "}
            {dash.policy_risk.light === "green"
              ? "绿灯"
              : dash.policy_risk.light === "yellow"
                ? "黄灯"
                : dash.policy_risk.light === "red"
                  ? "红灯"
                  : "未评估"}
          </div>
          <p className="meta" style={{ margin: "0.35rem 0 0" }}>
            行业 {dash.policy_risk.industry || dash.policy_risk.industry_code || "—"}
            {dash.policy_risk.assessed ? " · 政策包已评估" : " · 政策包未覆盖"}
            {" · 有效事件 "}
            {dash.policy_risk.active_events?.length ?? 0}
            {" · 传闻/草案 "}
            {dash.policy_risk.rumor_events?.length ?? 0}
          </p>
          {(dash.policy_risk.active_events?.length ?? 0) > 0 && (
            <ul className="readiness-gaps">
              {(dash.policy_risk.active_events ?? []).slice(0, 4).map((e) => (
                <li key={e.id || e.title}>
                  <a href={e.source_uri} target="_blank" rel="noreferrer">
                    [{e.status}/{e.severity}] {e.title}
                  </a>
                </li>
              ))}
            </ul>
          )}
          {(dash.policy_risk.rumor_events?.length ?? 0) > 0 && (
            <ul className="readiness-gaps">
              {(dash.policy_risk.rumor_events ?? []).slice(0, 3).map((e) => (
                <li key={`r-${e.id || e.title}`}>
                  <span className="meta">[传闻·仅观察] </span>
                  <a href={e.source_uri} target="_blank" rel="noreferrer">
                    {e.title}
                  </a>
                </li>
              ))}
            </ul>
          )}
          <p className="meta" style={{ margin: "0.25rem 0 0", fontSize: "0.75rem" }}>
            传闻不点红灯；红灯可强制回避。pack v{dash.policy_risk.pack_version ?? "—"}
          </p>
        </div>
      )}

      {dash.history && (
        <div className="history-bar">
          <div className="assessment-status__title">
            历史与周期 ·{" "}
            {dash.history.cycle_phase === "expansion"
              ? "扩张"
              : dash.history.cycle_phase === "pullback"
                ? "回撤"
                : dash.history.cycle_phase === "recovery"
                  ? "修复"
                  : "不明"}
            {dash.history.earnings_down_unconfirmed ? " · 盈利回撤未确认见底" : ""}
            {dash.history.value_trap_flag ? " · 价值陷阱提示" : ""}
          </div>
          <p className="meta" style={{ margin: "0.35rem 0 0" }}>
            指标 {dash.history.cycle_metric || "—"}
            {dash.history.max_drawdown_profit != null
              ? ` · 基本面最大回撤 ${(dash.history.max_drawdown_profit * 100).toFixed(1)}%`
              : ""}
            {dash.history.pe_percentile != null
              ? ` · PE 分位 ${dash.history.pe_percentile.toFixed(0)}`
              : ""}
            {dash.history.pe_percentile_high_rate != null
              ? ` · 高利率阶段 ${dash.history.pe_percentile_high_rate.toFixed(0)}`
              : ""}
            {dash.history.pe_percentile_low_rate != null
              ? ` · 低利率阶段 ${dash.history.pe_percentile_low_rate.toFixed(0)}`
              : ""}
          </p>
          {(dash.history.analogies?.length ?? 0) > 0 ? (
            <ul className="readiness-gaps">
              {(dash.history.analogies ?? []).slice(0, 3).map((a) => (
                <li key={a.id || a.title}>
                  {a.source_uri ? (
                    <a href={a.source_uri} target="_blank" rel="noreferrer">
                      {a.title}
                    </a>
                  ) : (
                    a.title
                  )}
                  {a.numbers_insufficient
                    ? "（无可靠回撤数字）"
                    : a.median_drawdown != null
                      ? ` · 样本中位回撤 ${(a.median_drawdown * 100).toFixed(0)}%`
                      : ""}
                </li>
              ))}
            </ul>
          ) : (
            <p className="meta" style={{ margin: "0.35rem 0 0" }}>
              无历史类比卡片（不编造）
            </p>
          )}
        </div>
      )}

      {dash.decision && (
        <div className="decision-bar">
          <div className="assessment-status__title">决策包 · {dash.decision.action || "—"}</div>
          <p className="meta" style={{ margin: "0.35rem 0 0" }}>
            Base 隐含回报{" "}
            {dash.decision.expected_return_base != null
              ? `${(dash.decision.expected_return_base * 100).toFixed(1)}%`
              : "—"}
            {dash.decision.expected_return_bear != null
              ? ` · Bear ${(dash.decision.expected_return_bear * 100).toFixed(1)}%`
              : ""}
            {dash.decision.expected_return_bull != null
              ? ` · Bull ${(dash.decision.expected_return_bull * 100).toFixed(1)}%`
              : ""}
            {dash.decision.required_return != null
              ? ` · 门槛 ${(dash.decision.required_return * 100).toFixed(1)}%`
              : ""}
            {dash.decision.meets_base_hurdle === true
              ? " · 达标"
              : dash.decision.meets_base_hurdle === false
                ? " · 未达门槛"
                : ""}
          </p>
          <p className="meta" style={{ margin: "0.25rem 0 0" }}>
            单票仓位上限{" "}
            {dash.decision.position_cap_pct != null
              ? `${(dash.decision.position_cap_pct * 100).toFixed(0)}%`
              : "—"}
            {dash.decision.assumption_set_id
              ? ` · 假设 ${dash.decision.assumption_set_id}`
              : ""}
            {dash.decision.dcf_assumption_set_id
              ? ` / ${dash.decision.dcf_assumption_set_id}`
              : ""}
            {" · 纪律辅助，非投资建议"}
          </p>
          {(dash.decision.falsifiers_fired?.length ?? 0) > 0 && (
            <ul className="readiness-gaps">
              {(dash.decision.falsifiers_fired ?? []).slice(0, 4).map((f) => (
                <li key={f.rule_id || f.message}>
                  {f.message || f.rule_id}
                  {f.verdict_suggestion ? ` → ${f.verdict_suggestion}` : ""}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <div className={`verdict-bar ${dash.advisor_ready ? "" : "verdict-bar--partial"}`.trim()}>
        <span className="meta">{dash.advisor_ready ? "观察结论" : "观察结论（非顾问建议）"}</span>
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
                <span className="meta">
                  {a.rule_id}
                  {typeof a.payload?.verdict_suggestion === "string"
                    ? ` · ${a.payload.verdict_suggestion}`
                    : ""}
                  {typeof a.payload?.severity === "string" ? ` · ${a.payload.severity}` : ""}
                </span>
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
          <div className="meta" style={{ marginTop: "0.25rem", fontSize: "0.75rem" }}>
            经济利润持续性 {score(dash.economic_persistence)}
            {dash.competition_score != null ? ` · 竞争 ${score(dash.competition_score)}` : " · 竞争 —"}
          </div>
        </div>
        <div className={`score-cell ${dash.investment_display_suppressed ? "score-cell--muted" : ""}`}>
          <div className="label">
            Investment Score
            {dash.investment_display_suppressed ? "（未展示）" : ""}
          </div>
          <div className="value">
            {dash.investment_display_suppressed ? "—" : score(dash.investment_score)}
          </div>
          {dash.investment_display_suppressed && dash.investment_score_raw != null && (
            <div className="meta" style={{ marginTop: "0.25rem", fontSize: "0.75rem" }}>
              原始计算 {score(dash.investment_score_raw)}（顾问未就绪或覆盖不足，已隐藏）
            </div>
          )}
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
            <div className="vh-num">{moneyPrefix(dash.market, dash.currency)}{fmt(dash.price)}</div>
          </div>
          <div>
            <div className="label">Base 价值</div>
            <div className="vh-num">{moneyPrefix(dash.market, dash.currency)}{fmt(dash.base_value)}</div>
          </div>
          <div>
            <div className="label">价值区间</div>
            <div className="vh-num" style={{ fontSize: "1.25rem" }}>
              Bear {moneyPrefix(dash.market, dash.currency)}{fmt(dash.bear_value)} · Bull {moneyPrefix(dash.market, dash.currency)}{fmt(dash.bull_value)}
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
