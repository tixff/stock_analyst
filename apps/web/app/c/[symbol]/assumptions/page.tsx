"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AnalysisProgress } from "@/components/AnalysisProgress";
import { PageHeader } from "@/components/PageHeader";
import { ReportNav } from "@/components/ReportNav";
import { StatusCard } from "@/components/StatusCard";
import {
  cloneAssumptionSet,
  createAnalysis,
  getAssumptionSet,
  listAssumptionSets,
  patchAssumptionSet,
  type AssumptionSetView,
} from "@/lib/api";
import { pct } from "@/lib/format";

const EXIT_PE_MODES = [
  { id: "percentile_25", label: "历史 25% 分位" },
  { id: "median", label: "历史中位" },
  { id: "percentile_75", label: "历史 75% 分位" },
] as const;

function scenarioName(name: string) {
  if (name === "bear") return "悲观";
  if (name === "base") return "基准";
  if (name === "bull") return "乐观";
  return name;
}

function kindLabel(kind: string) {
  if (kind === "dcf") return "现金流折现";
  if (kind === "exit_pe") return "退出 PE";
  return kind;
}

function exitPeLabel(mode?: string | null) {
  return EXIT_PE_MODES.find((m) => m.id === mode)?.label || mode || "—";
}

function methodLabel(s?: string | null) {
  if (!s) return null;
  if (s === "FCFF↔WACC") return "自由现金流 / WACC";
  return s;
}

function PctField({
  value,
  onChange,
  readonly,
  step = 0.1,
  nullable = false,
}: {
  value: number | null | undefined;
  onChange: (n: number | null) => void;
  readonly: boolean;
  step?: number;
  nullable?: boolean;
}) {
  if (readonly) {
    return <span>{value == null ? (nullable ? "自动" : "—") : pct(value)}</span>;
  }
  return (
    <label className="pct-field">
      <input
        type="number"
        step={step}
        placeholder={nullable ? "自动" : undefined}
        value={value == null ? "" : Number((value * 100).toFixed(2))}
        onChange={(e) => {
          const raw = e.target.value;
          onChange(raw === "" ? null : Number(raw) / 100);
        }}
      />
      <span>%</span>
    </label>
  );
}

export default function AssumptionsPage() {
  const params = useParams<{ symbol: string }>();
  const symbol = decodeURIComponent(params.symbol);
  const router = useRouter();
  const [sets, setSets] = useState<AssumptionSetView[]>([]);
  const [activeId, setActiveId] = useState("default_v1");
  const [draft, setDraft] = useState<AssumptionSetView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [pendingRunId, setPendingRunId] = useState<string | null>(null);
  const [doneRunId, setDoneRunId] = useState<string | null>(null);

  async function reload(selectId?: string) {
    const list = await listAssumptionSets();
    setSets(list);
    const id = selectId || activeId;
    const one = list.find((x) => x.assumption_set_id === id) || list[0];
    if (one) {
      setActiveId(one.assumption_set_id);
      setDraft(structuredClone(one));
    }
  }

  useEffect(() => {
    reload().catch((e) => setError(e instanceof Error ? e.message : "加载失败"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function onSelect(id: string) {
    setActiveId(id);
    const one = await getAssumptionSet(id);
    setDraft(structuredClone(one));
  }

  async function onClone() {
    if (!draft) return;
    setBusy(true);
    setError(null);
    try {
      const created = await cloneAssumptionSet(draft.assumption_set_id, `${draft.label}（副本）`);
      await reload(created.assumption_set_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "复制失败");
    } finally {
      setBusy(false);
    }
  }

  async function onSave() {
    if (!draft || draft.readonly) return;
    setBusy(true);
    setError(null);
    try {
      await patchAssumptionSet(draft.assumption_set_id, {
        label: draft.label,
        notes: draft.notes,
        forecast_years: draft.forecast_years ?? undefined,
        tax_rate: draft.tax_rate ?? undefined,
        method_declaration: draft.method_declaration ?? undefined,
        scenarios: draft.scenarios,
      });
      await reload(draft.assumption_set_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "保存失败");
    } finally {
      setBusy(false);
    }
  }

  async function onRerun() {
    if (!draft) return;
    setBusy(true);
    setError(null);
    try {
      const body =
        draft.kind === "dcf"
          ? { dcf_assumption_set_id: draft.assumption_set_id }
          : { assumption_set_id: draft.assumption_set_id };
      const r = await createAnalysis(symbol, true, body);
      setPendingRunId(r.run_id);
      setDoneRunId(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "重跑失败");
      setBusy(false);
    }
  }

  function updateScenario(i: number, field: string, value: number | string | null) {
    if (!draft) return;
    const scenarios = draft.scenarios.map((s, idx) => (idx === i ? { ...s, [field]: value } : s));
    setDraft({ ...draft, scenarios });
  }

  if (error && !draft) return <p className="error">{error}</p>;
  if (!draft) return <p className="meta">加载假设…</p>;

  const exitSets = sets.filter((s) => s.kind !== "dcf");
  const dcfSets = sets.filter((s) => s.kind === "dcf");
  const valuationHref = `/c/${encodeURIComponent(symbol)}/report/valuation`;

  return (
    <div>
      <PageHeader title={symbol} subtitle="假设" />
      <ReportNav symbol={symbol} />

      <section className="fin-hero fin-hero--solo">
        <div>
          <div className="label">怎么用</div>
          <p className="meta">
            系统自带两套假设（退出 PE、现金流折现）只读。复制一份后可改增速、利润率和折现率，再点「用此假设重新分析」。
          </p>
          <p className="meta">
            <Link href={valuationHref}>回到估值</Link>
            <span className="faint"> · 改完假设不会自动覆盖当前报告，必须重跑</span>
          </p>
        </div>
      </section>

      {pendingRunId && (
        <AnalysisProgress
          runId={pendingRunId}
          title={symbol}
          onSettled={(run) => {
            setBusy(false);
            if (run.status !== "failed") setDoneRunId(run.run_id);
          }}
          action={
            doneRunId ? (
              <button
                type="button"
                className="btn"
                onClick={() => router.push(`/c/${encodeURIComponent(symbol)}?run_id=${doneRunId}`)}
              >
                查看总览
              </button>
            ) : null
          }
        />
      )}
      {error && <p className="error">{error}</p>}

      {exitSets.length > 0 && (
        <>
          <div className="label">退出 PE</div>
          <div className="price-chart__ranges assume-sets" role="tablist" aria-label="退出 PE 假设">
            {exitSets.map((s) => (
              <button
                key={s.assumption_set_id}
                type="button"
                className={`price-chart__chip${s.assumption_set_id === activeId ? " is-on" : ""}`}
                onClick={() => onSelect(s.assumption_set_id)}
              >
                {s.label}
                {s.readonly ? " · 系统" : ""}
              </button>
            ))}
          </div>
        </>
      )}
      {dcfSets.length > 0 && (
        <>
          <div className="label">现金流折现</div>
          <div className="price-chart__ranges assume-sets" role="tablist" aria-label="DCF 假设">
            {dcfSets.map((s) => (
              <button
                key={s.assumption_set_id}
                type="button"
                className={`price-chart__chip${s.assumption_set_id === activeId ? " is-on" : ""}`}
                onClick={() => onSelect(s.assumption_set_id)}
              >
                {s.label}
                {s.readonly ? " · 系统" : ""}
              </button>
            ))}
          </div>
        </>
      )}

      <StatusCard
        tone={draft.readonly ? "muted" : "green"}
        kicker={kindLabel(draft.kind)}
        title={draft.label}
        pill={draft.readonly ? "只读" : "可改"}
      >
        {draft.readonly ? (
          <p className="meta">{draft.notes || "系统默认假设。"}</p>
        ) : (
          <div className="assume-fields">
            <label className="assume-field assume-field--wide">
              <span>名称</span>
              <input value={draft.label} onChange={(e) => setDraft({ ...draft, label: e.target.value })} />
            </label>
            <label className="assume-field assume-field--wide">
              <span>备注</span>
              <textarea value={draft.notes} onChange={(e) => setDraft({ ...draft, notes: e.target.value })} />
            </label>
          </div>
        )}
        {draft.kind === "dcf" && (
          <dl className="status-card__stats">
            <div>
              <dt>方法</dt>
              <dd>{methodLabel(draft.method_declaration) || "自由现金流折现"}</dd>
            </div>
            <div>
              <dt>预测年数</dt>
              <dd>
                {draft.readonly ? (
                  draft.forecast_years ?? "—"
                ) : (
                  <input
                    className="assume-num"
                    type="number"
                    min={1}
                    max={15}
                    value={draft.forecast_years ?? 5}
                    onChange={(e) => setDraft({ ...draft, forecast_years: Number(e.target.value) })}
                  />
                )}
              </dd>
            </div>
            <div>
              <dt>税率</dt>
              <dd>
                <PctField
                  value={draft.tax_rate}
                  readonly={draft.readonly}
                  onChange={(n) => setDraft({ ...draft, tax_rate: n ?? 0 })}
                />
              </dd>
            </div>
          </dl>
        )}
        {draft.kind === "exit_pe" && (
          <p className="meta">价值 = 前瞻 EPS × 退出 PE。前瞻 EPS = 最近 EPS × (1 + 增速)。这不是完整 DCF。</p>
        )}
      </StatusCard>

      <div className="assume-actions">
        <button className="btn btn--ghost" type="button" disabled={busy} onClick={onClone}>
          复制为可编辑副本
        </button>
        <button className="btn btn--ghost" type="button" disabled={busy || draft.readonly} onClick={onSave}>
          保存
        </button>
        <button className="btn" type="button" disabled={busy} onClick={onRerun}>
          用此假设重新分析
        </button>
      </div>
      {draft.readonly && <p className="meta">系统假设不能改数字，请先复制。</p>}

      <h2 className="section-title">三情景</h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>情景</th>
              <th>{draft.kind === "dcf" ? "收入增速" : "增速"}</th>
              {draft.kind === "dcf" ? (
                <>
                  <th>EBIT 利润率</th>
                  <th>折现率</th>
                  <th>永续增速</th>
                  <th>资本开支/收入</th>
                  <th>营运资本/收入</th>
                  <th>折旧/收入</th>
                </>
              ) : (
                <th>退出 PE</th>
              )}
            </tr>
          </thead>
          <tbody>
            {draft.scenarios.map((s, i) => (
              <tr key={s.name} className={s.name === "base" ? "self-row" : undefined}>
                <td>{scenarioName(s.name)}</td>
                <td>
                  <PctField
                    value={s.growth}
                    readonly={draft.readonly}
                    onChange={(n) => updateScenario(i, "growth", n ?? 0)}
                  />
                </td>
                {draft.kind === "dcf" ? (
                  <>
                    <td>
                      <PctField
                        value={s.ebit_margin}
                        readonly={draft.readonly}
                        onChange={(n) => updateScenario(i, "ebit_margin", n ?? 0)}
                      />
                    </td>
                    <td>
                      <PctField
                        value={s.wacc}
                        readonly={draft.readonly}
                        onChange={(n) => updateScenario(i, "wacc", n ?? 0)}
                      />
                    </td>
                    <td>
                      <PctField
                        value={s.terminal_growth}
                        readonly={draft.readonly}
                        step={0.1}
                        onChange={(n) => updateScenario(i, "terminal_growth", n ?? 0)}
                      />
                    </td>
                    {(
                      [
                        ["capex_to_sales", s.capex_to_sales],
                        ["nwc_to_sales", s.nwc_to_sales],
                        ["da_to_sales", s.da_to_sales],
                      ] as const
                    ).map(([field, val]) => (
                      <td key={field}>
                        <PctField
                          value={val}
                          readonly={draft.readonly}
                          nullable
                          onChange={(n) => updateScenario(i, field, n)}
                        />
                      </td>
                    ))}
                  </>
                ) : (
                  <td>
                    {draft.readonly ? (
                      exitPeLabel(s.exit_pe_mode)
                    ) : (
                      <select
                        className="assume-select"
                        value={s.exit_pe_mode || "median"}
                        onChange={(e) => updateScenario(i, "exit_pe_mode", e.target.value)}
                      >
                        {EXIT_PE_MODES.map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.label}
                          </option>
                        ))}
                      </select>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {draft.kind === "dcf" && (
        <p className="meta">资本开支、营运资本、折旧留空时，会按报表自动校准，不必手填。</p>
      )}
    </div>
  );
}
