"use client";

import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { AnalysisProgress } from "@/components/AnalysisProgress";
import {
  addWatchlist,
  createAnalysis,
  getAlerts,
  getClaim,
  getDashboard,
  getQuotes,
  getMarketIndices,
  removeWatchlist,
  type AlertView,
  type ClaimView,
  type DashboardView,
  type IndexQuote,
  type PriceBar,
} from "@/lib/api";
import { useRouter } from "next/navigation";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import { IndexTape } from "@/components/IndexTape";
import { MetricTile } from "@/components/MetricTile";
import { PageHeader } from "@/components/PageHeader";
import { PriceChart } from "@/components/PriceChart";
import { ReportNav } from "@/components/ReportNav";
import { StatusCard, type StatusTone } from "@/components/StatusCard";
import { fmt, moneyPrefix, pct, score } from "@/lib/format";

function lightTone(light?: string | null): StatusTone {
  if (light === "green") return "green";
  if (light === "yellow") return "yellow";
  if (light === "red") return "red";
  return "muted";
}

function lightLabel(light?: string | null) {
  if (light === "green") return "绿灯";
  if (light === "yellow") return "黄灯";
  if (light === "red") return "红灯";
  return "未评估";
}

function preferLongerSeries(prev: PriceBar[], next: PriceBar[]): PriceBar[] {
  if (next.length < 2) return prev;
  if (prev.length < 2) return next;
  const span = (pts: PriceBar[]) => Date.parse(pts[pts.length - 1].date) - Date.parse(pts[0].date);
  return span(next) >= span(prev) ? next : prev;
}

function cycleLabel(phase?: string | null) {
  if (phase === "expansion") return "扩张";
  if (phase === "pullback") return "回撤";
  if (phase === "recovery") return "修复";
  return "不明";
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
  const [pendingRunId, setPendingRunId] = useState<string | null>(null);
  const [active, setActive] = useState<ClaimView | null>(null);
  const [alerts, setAlerts] = useState<AlertView[]>([]);
  const [watchBusy, setWatchBusy] = useState(false);
  const [pricePoints, setPricePoints] = useState<PriceBar[]>([]);
  const [priceLoading, setPriceLoading] = useState(true);
  const [priceSnapshot, setPriceSnapshot] = useState(false);
  const [priceProvider, setPriceProvider] = useState<string | null>(null);
  const [indices, setIndices] = useState<IndexQuote[]>([]);
  const [indicesLoading, setIndicesLoading] = useState(true);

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
    getMarketIndices()
      .then((ov) => {
        if (alive) {
          setIndices(ov.indices || []);
          setIndicesLoading(false);
        }
      })
      .catch(() => {
        if (alive) setIndicesLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [symbol, runId]);

  useEffect(() => {
    let alive = true;
    setPriceLoading(true);
    getQuotes(symbol, "5y")
      .then((q) => {
        if (!alive) return;
        if ((q.points || []).length >= 2) {
          setPricePoints((prev) => preferLongerSeries(prev, q.points));
          setPriceSnapshot(false);
          setPriceProvider(q.provider || null);
          setPriceLoading(false);
          return;
        }
        const snap = dash?.price_history || [];
        setPricePoints(snap);
        setPriceSnapshot(snap.length >= 2);
        setPriceProvider(dash?.price_history_provider || q.provider || null);
        setPriceLoading(false);
      })
      .catch(() => {
        if (!alive) return;
        const snap = dash?.price_history || [];
        setPricePoints(snap);
        setPriceSnapshot(snap.length >= 2);
        setPriceProvider(dash?.price_history_provider || null);
        setPriceLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [symbol, dash?.price_history, dash?.price_history_provider]);

  function requestPriceRange(range: string) {
    const needDays: Record<string, number> = { "5y": 1400, "10y": 2800, max: 5000 };
    const need = needDays[range];
    if (!need) return;
    const spanDays =
      pricePoints.length >= 2
        ? (Date.parse(pricePoints[pricePoints.length - 1].date) - Date.parse(pricePoints[0].date)) / 86400000
        : 0;
    if (spanDays >= need * 0.85) return;
    getQuotes(symbol, range)
      .then((q) => {
        if ((q.points || []).length >= 2) {
          setPricePoints((prev) => preferLongerSeries(prev, q.points));
          setPriceSnapshot(false);
          setPriceProvider(q.provider || priceProvider);
        }
      })
      .catch(() => {
        /* keep current series */
      });
  }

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
      setPendingRunId(r.run_id);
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

  const inferredMarket = symbol.toUpperCase().includes(".US")
    ? "US"
    : symbol.toUpperCase().includes(".HK")
      ? "HK"
      : "A";

  const chart = (
    <PriceChart
      points={pricePoints}
      prefix={moneyPrefix(dash?.market || inferredMarket, dash?.currency)}
      market={dash?.market || inferredMarket}
      provider={priceProvider || dash?.price_history_provider}
      snapshot={priceSnapshot}
      loading={priceLoading}
      eps={dash?.eps}
      peTtm={dash?.pe_ttm}
      peHistory={dash?.pe_history}
      onRangeRequest={requestPriceRange}
    />
  );

  const runPanel = pendingRunId ? (
    <AnalysisProgress
      runId={pendingRunId}
      title={dash?.name ? `${dash.name} · ${symbol}` : symbol}
      onSettled={(run) => {
        setLoading(false);
        if (run.status === "failed") return;
        setPendingRunId(null);
        router.replace(`/c/${encodeURIComponent(symbol)}?run_id=${run.run_id}`);
      }}
    />
  ) : null;

  if (error && !dash) {
    return (
      <div>
        <PageHeader title={symbol} symbol={symbol} market={inferredMarket} onRerun={rerun} rerunBusy={loading} />
        {runPanel}
        <p className="error">{error}</p>
        <p className="meta">若尚未分析，请先发起分析任务。行情图可先看。</p>
        <IndexTape items={indices} loading={indicesLoading} />
        {chart}
      </div>
    );
  }

  if (!dash) {
    return (
      <div>
        <PageHeader title={symbol} symbol={symbol} market={inferredMarket} />
        {runPanel}
        <p className="meta">加载仪表盘…</p>
        <IndexTape items={indices} loading={indicesLoading} />
        {chart}
      </div>
    );
  }

  const prefix = moneyPrefix(dash.market, dash.currency);
  const mkt = dash.market_context;
  const pol = dash.policy_risk;
  const hist = dash.history;
  const dec = dash.decision;
  const benchId = dash.market === "HK" ? "hsi" : dash.market === "A" || dash.market === "CN" ? "csi300" : "spx";
  const bench = indices.find((i) => i.id === benchId);
  const indexPe = mkt?.index_pe_ttm ?? bench?.pe_ttm ?? null;
  const vsIndex =
    mkt?.stock_vs_index_pe_gap != null
      ? `${mkt.stock_vs_index_pe_gap >= 0 ? "+" : ""}${mkt.stock_vs_index_pe_gap.toFixed(0)}pct`
      : dash.pe_ttm != null && indexPe != null
        ? `个股 ${dash.pe_ttm.toFixed(1)} vs ${indexPe.toFixed(1)}`
        : "—";

  return (
    <div>
      <PageHeader
        title={dash.name}
        symbol={dash.symbol}
        market={dash.market}
        currency={dash.currency}
        asOf={dash.data_as_of}
        status={dash.status}
        watching={dash.watching}
        onWatch={toggleWatch}
        onRerun={rerun}
        watchBusy={watchBusy}
        rerunBusy={loading}
        meta={[
          dash.industry ? `行业 ${dash.industry}` : null,
          dash.provider ? `来源 ${dash.provider}` : null,
          dash.fixture_fallback ? "已回退 fixture" : null,
          dash.open_alert_count > 0 ? `告警 ${dash.open_alert_count}` : null,
        ]
          .filter(Boolean)
          .join(" · ")}
      />
      {runPanel}
      <ReportNav symbol={dash.symbol} runId={dash.run_id} />
      <IndexTape items={indices} loading={indicesLoading} />
      {chart}
      <section className="verdict-panel verdict-panel--row">
        <div className="verdict-panel__kicker">
          {dash.advisor_ready ? "观察结论" : "观察结论 · 非顾问建议"}
        </div>
        <h2 className="verdict-panel__title">{dash.observation_verdict}</h2>
        <p className="meta">
          {dash.observation_code || "—"}
          {dash.observation_confidence ? ` · 置信度 ${dash.observation_confidence}` : ""}
        </p>
        {dec && (
          <p className="verdict-panel__action">
            动作 {dec.action || "—"}
            {dec.position_cap_pct != null ? ` · 仓位上限 ${(dec.position_cap_pct * 100).toFixed(0)}%` : ""}
            {dec.meets_base_hurdle === true
              ? " · 达标"
              : dec.meets_base_hurdle === false
                ? " · 未达门槛"
                : ""}
          </p>
        )}
        {dec && (
          <p className="faint">
            Base 隐含回报 {pct(dec.expected_return_base)}
            {dec.required_return != null ? ` · 门槛 ${pct(dec.required_return)}` : ""}
          </p>
        )}
      </section>

      <div className="status-grid">
        <StatusCard
          tone={dash.advisor_ready ? "green" : "warn"}
          kicker="顾问门槛"
          title={dash.advisor_ready ? "顾问评估就绪" : "财务评估完成"}
          pill={dash.advisor_ready ? "L2" : "L1"}
          stats={[
            {
              label: "层级",
              value: dash.assessment_layer === "advisor" ? "顾问评估" : "财务评估",
            },
            { label: "置信度", value: dash.observation_confidence || "—" },
          ]}
        >
          {!dash.advisor_ready && (dash.readiness_gaps ?? []).length > 0 && (
            <ul className="readiness-gaps">
              {(dash.readiness_gaps ?? []).slice(0, 3).map((g) => (
                <li key={g.code}>{g.message}</li>
              ))}
            </ul>
          )}
        </StatusCard>

        {mkt && (
          <StatusCard
            tone={lightTone(mkt.light)}
            kicker="市场情景"
            title={mkt.index_name || "宽基"}
            pill={lightLabel(mkt.light)}
            stats={[
              {
                label: "10Y 利率",
                value:
                  mkt.bond_yield_10y != null
                    ? `${(mkt.bond_yield_10y * 100).toFixed(2)}%${mkt.rate_trend ? ` ${mkt.rate_trend}` : ""}`
                    : "—",
              },
              {
                label: "指数 PE 分位",
                value:
                  mkt.index_pe_percentile != null
                    ? mkt.index_pe_percentile.toFixed(0)
                    : indexPe != null
                      ? `PE ${indexPe.toFixed(1)}`
                      : "—",
              },
              {
                label: "买点门槛",
                value: mkt.safety_margin_threshold != null ? pct(mkt.safety_margin_threshold) : "—",
              },
              {
                label: "相对宽基",
                value: vsIndex,
              },
            ]}
          >
            <p className="faint">仅可降级观察结论，不可升级</p>
          </StatusCard>
        )}

        {pol && (
          <StatusCard
            tone={lightTone(pol.light)}
            kicker="政策风险"
            title={pol.industry || pol.industry_code || "行业"}
            pill={lightLabel(pol.light)}
            stats={[
              { label: "政策包", value: pol.assessed ? "已评估" : "未覆盖" },
              { label: "有效事件", value: String(pol.active_events?.length ?? 0) },
              { label: "传闻/草案", value: String(pol.rumor_events?.length ?? 0) },
              { label: "pack", value: `v${pol.pack_version ?? "—"}` },
            ]}
          >
            {(pol.active_events?.length ?? 0) > 0 && (
              <ul className="readiness-gaps">
                {(pol.active_events ?? []).slice(0, 2).map((e) => (
                  <li key={e.id || e.title}>
                    <a href={e.source_uri} target="_blank" rel="noreferrer">
                      {e.title}
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </StatusCard>
        )}

        {hist && (
          <StatusCard
            tone={
              hist.value_trap_flag || hist.earnings_down_unconfirmed
                ? "warn"
                : hist.cycle_phase === "expansion"
                  ? "green"
                  : "muted"
            }
            kicker="历史与周期"
            title={cycleLabel(hist.cycle_phase)}
            pill={hist.cycle_metric || "周期"}
            stats={[
              {
                label: "基本面回撤",
                value: hist.max_drawdown_profit != null ? pct(hist.max_drawdown_profit) : "—",
              },
              {
                label: "PE 分位",
                value: hist.pe_percentile != null ? hist.pe_percentile.toFixed(0) : "—",
              },
              {
                label: "高利率分位",
                value: hist.pe_percentile_high_rate != null ? hist.pe_percentile_high_rate.toFixed(0) : "—",
              },
              {
                label: "低利率分位",
                value: hist.pe_percentile_low_rate != null ? hist.pe_percentile_low_rate.toFixed(0) : "—",
              },
            ]}
          >
            {hist.earnings_down_unconfirmed && <p className="faint">盈利回撤未确认见底</p>}
            {hist.value_trap_flag && <p className="faint">价值陷阱提示</p>}
          </StatusCard>
        )}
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

      <div className="metric-strip">
        <MetricTile label="财务质量" value={score(dash.quality_score)} hint={`盈利 ${score(dash.quality_subscores.profitability)}`} />
        <MetricTile label="成长" value={score(dash.quality_subscores.growth)} hint={`现金流 ${score(dash.quality_subscores.cashflow)}`} />
        <MetricTile label="资产负债" value={score(dash.quality_subscores.balance_sheet)} hint={`护城河 ${score(dash.moat_score)}`} />
        <MetricTile
          label="Investment"
          value={dash.investment_display_suppressed ? "—" : score(dash.investment_score)}
          hint={dash.investment_display_suppressed ? "顾问未就绪，已隐藏" : `治理 ${score(dash.governance_score)}`}
          muted={dash.investment_display_suppressed}
        />
        <MetricTile label="估值子分" value={score(dash.valuation_score)} hint={dash.pe_percentile != null ? `PE 分位 ${dash.pe_percentile.toFixed(0)}` : undefined} />
        <MetricTile label="风险" value={(dash.risk_level || "—").toUpperCase()} hint={`商业 ${score(dash.business_score)}`} />
      </div>

      <section className="valuation-hero">
        <div className="vh-grid">
          <div>
            <div className="label">现价</div>
            <div className="vh-num">
              {prefix}
              {fmt(dash.price)}
            </div>
          </div>
          <div>
            <div className="label">PE (TTM)</div>
            <div className="vh-num">{dash.pe_ttm != null ? dash.pe_ttm.toFixed(1) : "—"}</div>
          </div>
          <div>
            <div className="label">PB</div>
            <div className="vh-num">{dash.pb != null ? dash.pb.toFixed(2) : "—"}</div>
          </div>
          <div>
            <div className="label">EPS</div>
            <div className="vh-num">{dash.eps != null ? dash.eps.toFixed(2) : "—"}</div>
          </div>
          <div>
            <div className="label">Base 价值</div>
            <div className="vh-num">
              {prefix}
              {fmt(dash.base_value)}
            </div>
          </div>
          <div>
            <div className="label">价值区间</div>
            <div className="vh-num" style={{ fontSize: "1.2rem" }}>
              Bear {prefix}
              {fmt(dash.bear_value)} · Bull {prefix}
              {fmt(dash.bull_value)}
            </div>
          </div>
          <div>
            <div className="label">安全边际</div>
            <div className="vh-num">{pct(dash.safety_margin_base)}</div>
          </div>
        </div>
        <p className="meta" style={{ marginTop: "0.85rem" }}>
          相对现价：Bear {pct(dash.upside_bear)} · Base {pct(dash.upside_base)} · Bull {pct(dash.upside_bull)}
          {dash.pb_percentile != null ? ` · PB 分位 ${dash.pb_percentile.toFixed(0)}` : ""}
        </p>
      </section>

      <section className="narrative-grid">
        <div className="narrative-col">
          <h2 className="section-title">为什么值得跟踪</h2>
          <div className="claims">
            {(dash.why_track || []).map((b, i) => (
              <button key={`t-${i}`} type="button" className="claim" onClick={() => openClaim(b.claim_ids?.[0])}>
                <span>{b.text}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="narrative-col">
          <h2 className="section-title">为什么现在先等等</h2>
          <div className="claims">
            {(dash.why_wait || []).map((b, i) => (
              <button key={`w-${i}`} type="button" className="claim" onClick={() => openClaim(b.claim_ids?.[0])}>
                <span>{b.text}</span>
              </button>
            ))}
          </div>
        </div>
      </section>

      {dash.path_conclusion && (
        <section>
          <h2 className="section-title">系统路径结论</h2>
          <p className="path-line">{dash.path_conclusion}</p>
          <p className="faint">叙事来源：{dash.narrative_source || "—"} · {dash.disclaimer}</p>
        </section>
      )}

      {dash.missing_fields.length > 0 && (
        <p className="faint" style={{ marginTop: "1rem" }}>
          缺数字段：{dash.missing_fields.join(", ")}
        </p>
      )}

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
