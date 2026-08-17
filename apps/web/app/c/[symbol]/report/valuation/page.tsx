"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import { MetricTile } from "@/components/MetricTile";
import { PageHeader } from "@/components/PageHeader";
import { ReportNav } from "@/components/ReportNav";
import { StatusCard, type StatusTone } from "@/components/StatusCard";
import {
  getClaim,
  getValuation,
  type ClaimView,
  type ValuationReportPage,
} from "@/lib/api";
import { compactMoney, confLabel, moneyPrefix, pct, score, scoreBand } from "@/lib/format";

function prefixFor(symbol: string) {
  const m = symbol.includes(".") ? symbol.split(".").pop() : "A";
  return moneyPrefix(m);
}

function priceFmt(n: number | null | undefined, symbol: string) {
  if (n == null || Number.isNaN(n)) return "—";
  const sign = n < 0 ? "-" : "";
  return `${sign}${prefixFor(symbol)}${Math.abs(n).toFixed(2)}`;
}

function scenarioName(name: string) {
  if (name === "bear") return "悲观";
  if (name === "base") return "基准";
  if (name === "bull") return "乐观";
  return name;
}

function bandLabel(b?: string | null) {
  if (b === "low") return "偏低";
  if (b === "mid") return "中位";
  if (b === "high") return "偏高";
  return b || "—";
}

function dcfModeLabel(mode?: string | null) {
  if (mode === "standard_fcff") return "标准自由现金流";
  if (mode === "proxy" || mode === "ocf_minus_capex") return "经营现金流近似";
  return mode || "—";
}

function sourceLabel(s?: string | null) {
  if (s === "operating_nwc") return "经营营运资本";
  if (s === "assumed") return "假设";
  if (s === "reported") return "报表";
  if (s === "calibrated") return "校准";
  return s || "—";
}

function safetyStance(n: number | null | undefined): { label: string; tone: StatusTone } {
  if (n == null || Number.isNaN(n)) return { label: "未评估", tone: "muted" };
  if (n >= 0.15) return { label: "有保护", tone: "green" };
  if (n >= 0) return { label: "保护不足", tone: "yellow" };
  return { label: "贵于基准", tone: "red" };
}

function localizeClaim(text: string) {
  return text
    .replaceAll("（mid）", "（中位）")
    .replaceAll("（low）", "（偏低）")
    .replaceAll("（high）", "（偏高）")
    .replaceAll("FCFF↔WACC", "自由现金流折现")
    .replaceAll("Base ", "基准 ");
}

function claimBase(id: string) {
  return id.split(":")[0];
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

  async function openClaim(c: ClaimView) {
    try {
      setActive(await getClaim(c.claim_id));
    } catch {
      setActive(c);
    }
  }

  if (error) return <p className="error">{error}</p>;
  if (!page) return <p className="meta">加载估值报告…</p>;

  const v = page.valuation;
  const dcf = page.dcf;
  const safety = safetyStance(v.safety_margin_base);
  const valBand = scoreBand(v.valuation_score);
  const base = v.scenarios.find((s) => s.name === "base");
  const assumeHref = `/c/${encodeURIComponent(page.symbol)}/assumptions`;
  const valClaims = page.claims.filter((c) => claimBase(c.claim_id).startsWith("val."));
  const dcfClaims = page.claims.filter((c) => claimBase(c.claim_id).startsWith("dcf."));
  const dcfBroken =
    Boolean(dcf?.degraded) ||
    (dcf?.bridge?.base_fcff != null && Number(dcf.bridge.base_fcff) < 0) ||
    (dcf?.scenarios || []).some((s) => s.value_per_share != null && s.value_per_share <= 0);

  return (
    <div>
      <PageHeader
        title={page.name}
        subtitle="估值"
        symbol={page.symbol}
        asOf={page.data_as_of}
        status={page.status}
      />
      <ReportNav symbol={page.symbol} runId={page.run_id} />

      <section className="fin-hero">
        <div>
          <div className="label">相对基准的安全边际</div>
          <div className={`fin-hero__score is-${safety.tone}`}>{pct(v.safety_margin_base)}</div>
          <p className="meta">
            {safety.label} · {valBand.label}
            {v.confidence ? ` · 置信度 ${confLabel(v.confidence)}` : ""}
          </p>
          <p className="meta">
            现价 {priceFmt(v.price, page.symbol)}
            {base?.value != null ? ` · 基准价值 ${priceFmt(base.value, page.symbol)}` : ""}
          </p>
          <p className="meta">
            <Link href={assumeHref}>调整假设</Link>
            <span className="faint"> · 安全边际 = (基准价值 − 现价) / 基准价值</span>
          </p>
        </div>
        <div className="fin-hero__subs">
          <MetricTile label="现价" value={priceFmt(v.price, page.symbol)} />
          <MetricTile
            label="PE"
            value={v.current_pe?.toFixed(1) ?? "—"}
            hint={
              v.pe_percentile != null
                ? `历史 ${v.pe_percentile.toFixed(0)} 分位 · ${bandLabel(v.pe_band)}`
                : undefined
            }
          />
          <MetricTile
            label="PB"
            value={v.current_pb?.toFixed(2) ?? "—"}
            hint={
              v.pb_percentile != null
                ? `历史 ${v.pb_percentile.toFixed(0)} 分位 · ${bandLabel(v.pb_band)}`
                : undefined
            }
          />
          <MetricTile
            label="估值分"
            value={score(v.valuation_score)}
            hint={`${valBand.label} · 分位越高分越低`}
          />
        </div>
      </section>

      <h2 className="section-title">退出 PE 三情景</h2>
      <p className="meta">
        价值 = 前瞻 EPS × 退出 PE。退出 PE 取自身历史分位：悲观 25%、基准中位、乐观 75%。这不是完整 DCF。
      </p>
      <div className="scenario-grid">
        {v.scenarios.map((s) => {
          const up = s.upside_vs_price;
          const tone: StatusTone =
            s.name === "base" ? safety.tone : up != null && up < -0.15 ? "red" : up != null && up > 0.15 ? "green" : "muted";
          return (
            <StatusCard
              key={s.name}
              tone={tone}
              kicker={scenarioName(s.name)}
              title={priceFmt(s.value, page.symbol)}
              pill={s.name === "base" ? "主情景" : undefined}
              stats={[
                { label: "相对现价", value: pct(up) },
                { label: "增速", value: pct(s.growth) },
                { label: "退出 PE", value: s.exit_pe?.toFixed(1) ?? "—" },
                { label: "前瞻 EPS", value: s.forward_eps?.toFixed(2) ?? "—" },
              ]}
            >
              {up != null && (
                <p className={`val-upside ${up >= 0 ? "num-up" : "num-down"}`}>
                  {up >= 0 ? "高于现价" : "低于现价"} {pct(Math.abs(up))}
                </p>
              )}
            </StatusCard>
          );
        })}
      </div>
      <div className="fin-claims">
        {valClaims.map((c) => (
          <button key={c.claim_id} type="button" className="fin-claim" title="查看依据" onClick={() => openClaim(c)}>
            {localizeClaim(c.text)}
          </button>
        ))}
      </div>

      {dcf && (
        <>
          <h2 className="section-title">现金流折现</h2>
          <p className="meta">
            {dcfModeLabel(dcf.cashflow_mode)} · {dcf.method_declaration === "FCFF↔WACC" ? "自由现金流 / WACC" : dcf.method_declaration}
            {dcf.degraded ? " · 已降级" : ""}
          </p>
          {dcfBroken && (
            <StatusCard
              tone="warn"
              kicker="DCF 仅作对照"
              title="基年现金流或结果异常，不要把它当成主结论"
              pill="需谨慎"
            >
              <p className="meta">
                {dcf.bridge?.base_fcff != null && Number(dcf.bridge.base_fcff) < 0
                  ? `基年自由现金流为负（${compactMoney(Number(dcf.bridge.base_fcff), page.symbol)}）。`
                  : ""}
                乐观情景出现负每股价值时，通常是营运资本或再投资假设和报表对不上。请以退出 PE 情景为主。
              </p>
            </StatusCard>
          )}
          {dcf.bridge && (
            <div className="metric-strip">
              <MetricTile
                label="基年自由现金流"
                value={dcf.bridge.base_fcff != null ? compactMoney(Number(dcf.bridge.base_fcff), page.symbol) : "—"}
                muted={dcf.bridge.base_fcff != null && Number(dcf.bridge.base_fcff) < 0}
              />
              <MetricTile
                label="营运资本变动"
                value={dcf.bridge.delta_nwc != null ? compactMoney(Number(dcf.bridge.delta_nwc), page.symbol) : "—"}
                hint={sourceLabel(dcf.bridge.nwc_source)}
              />
              <MetricTile label="折旧摊销" value={sourceLabel(String(dcf.bridge.da_source || "—"))} />
              <MetricTile label="资本开支" value={sourceLabel(dcf.bridge.capex_source)} />
            </div>
          )}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>情景</th>
                  <th>折现率</th>
                  <th>永续增速</th>
                  <th>每股价值</th>
                  <th>相对现价</th>
                  <th>现金流路径</th>
                </tr>
              </thead>
              <tbody>
                {dcf.scenarios.map((s) => {
                  const up = s.upside_vs_price;
                  return (
                    <tr key={s.name} className={s.name === "base" ? "self-row" : undefined}>
                      <td>{scenarioName(s.name)}</td>
                      <td>{pct(s.wacc)}</td>
                      <td>{pct(s.terminal_growth)}</td>
                      <td>{priceFmt(s.value_per_share, page.symbol)}</td>
                      <td className={up == null ? undefined : up >= 0 ? "num-up" : "num-down"}>{pct(up)}</td>
                      <td className="meta">
                        {(s.fcff_path || []).map((x) => compactMoney(x, page.symbol)).join(" → ") || "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="fin-claims">
            {dcfClaims.map((c) => (
              <button key={c.claim_id} type="button" className="fin-claim" title="查看依据" onClick={() => openClaim(c)}>
                {localizeClaim(c.text)}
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

export default function ValuationPage() {
  return (
    <Suspense fallback={<p className="meta">加载中…</p>}>
      <ValuationInner />
    </Suspense>
  );
}
