"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  cloneAssumptionSet,
  createAnalysis,
  getAssumptionSet,
  listAssumptionSets,
  patchAssumptionSet,
  type AssumptionSetView,
} from "@/lib/api";

export default function AssumptionsPage() {
  const params = useParams<{ symbol: string }>();
  const symbol = decodeURIComponent(params.symbol);
  const router = useRouter();
  const [sets, setSets] = useState<AssumptionSetView[]>([]);
  const [activeId, setActiveId] = useState("default_v1");
  const [draft, setDraft] = useState<AssumptionSetView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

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
      router.push(`/runs/${r.run_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "重跑失败");
      setBusy(false);
    }
  }

  function updateScenario(i: number, field: string, value: number | null) {
    if (!draft) return;
    const scenarios = draft.scenarios.map((s, idx) =>
      idx === i ? { ...s, [field]: value } : s
    );
    setDraft({ ...draft, scenarios });
  }

  if (error && !draft) return <p className="error">{error}</p>;
  if (!draft) return <p className="meta">加载假设集…</p>;

  return (
    <div>
      <p className="meta">
        <Link href={`/c/${encodeURIComponent(symbol)}`}>返回仪表盘</Link>
      </p>
      <h1 className="section-title">假设集（V1.1 可编辑）</h1>
      {error && <p className="error">{error}</p>}

      <label className="meta">
        选择假设集{" "}
        <select
          value={activeId}
          onChange={(e) => onSelect(e.target.value)}
          style={{ marginLeft: "0.5rem" }}
        >
          {sets.map((s) => (
            <option key={s.assumption_set_id} value={s.assumption_set_id}>
              {s.label} ({s.kind}){s.readonly ? " · 系统" : ""}
            </option>
          ))}
        </select>
      </label>

      <p className="meta" style={{ marginTop: "0.75rem" }}>
        id: {draft.assumption_set_id} · kind: {draft.kind}
        {draft.readonly ? " · 只读（请先复制）" : " · 可编辑"}
        {draft.method_declaration ? ` · ${draft.method_declaration}` : ""}
      </p>
      <p className="meta">{draft.notes}</p>

      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", margin: "1rem 0" }}>
        <button className="btn" type="button" disabled={busy} onClick={onClone}>
          复制为可编辑副本
        </button>
        <button className="btn" type="button" disabled={busy || draft.readonly} onClick={onSave}>
          保存
        </button>
        <button className="btn" type="button" disabled={busy} onClick={onRerun}>
          用此假设重新分析
        </button>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>情景</th>
              <th>{draft.kind === "dcf" ? "收入增速" : "增速"}</th>
              {draft.kind === "dcf" ? (
                <>
                  <th>EBIT 利润率</th>
                  <th>WACC</th>
                  <th>永续 g</th>
                  <th>CapEx/销售</th>
                  <th>NWC/销售</th>
                  <th>D&A/销售</th>
                </>
              ) : (
                <th>退出 PE 规则</th>
              )}
            </tr>
          </thead>
          <tbody>
            {draft.scenarios.map((s, i) => (
              <tr key={s.name}>
                <td>{s.name}</td>
                <td>
                  {draft.readonly ? (
                    `${(s.growth * 100).toFixed(1)}%`
                  ) : (
                    <input
                      type="number"
                      step="0.01"
                      value={s.growth}
                      onChange={(e) => updateScenario(i, "growth", Number(e.target.value))}
                      style={{ width: "5rem" }}
                    />
                  )}
                </td>
                {draft.kind === "dcf" ? (
                  <>
                    <td>
                      {draft.readonly ? (
                        s.ebit_margin != null ? `${(s.ebit_margin * 100).toFixed(1)}%` : "—"
                      ) : (
                        <input
                          type="number"
                          step="0.01"
                          value={s.ebit_margin ?? 0}
                          onChange={(e) => updateScenario(i, "ebit_margin", Number(e.target.value))}
                          style={{ width: "5rem" }}
                        />
                      )}
                    </td>
                    <td>
                      {draft.readonly ? (
                        s.wacc != null ? `${(s.wacc * 100).toFixed(1)}%` : "—"
                      ) : (
                        <input
                          type="number"
                          step="0.01"
                          value={s.wacc ?? 0}
                          onChange={(e) => updateScenario(i, "wacc", Number(e.target.value))}
                          style={{ width: "5rem" }}
                        />
                      )}
                    </td>
                    <td>
                      {draft.readonly ? (
                        s.terminal_growth != null
                          ? `${(s.terminal_growth * 100).toFixed(1)}%`
                          : "—"
                      ) : (
                        <input
                          type="number"
                          step="0.001"
                          value={s.terminal_growth ?? 0}
                          onChange={(e) =>
                            updateScenario(i, "terminal_growth", Number(e.target.value))
                          }
                          style={{ width: "5rem" }}
                        />
                      )}
                    </td>
                    {(
                      [
                        ["capex_to_sales", s.capex_to_sales],
                        ["nwc_to_sales", s.nwc_to_sales],
                        ["da_to_sales", s.da_to_sales],
                      ] as const
                    ).map(([field, val]) => (
                      <td key={field}>
                        {draft.readonly ? (
                          val != null ? `${(val * 100).toFixed(1)}%` : "自动"
                        ) : (
                          <input
                            type="number"
                            step="0.01"
                            placeholder="自动"
                            value={val ?? ""}
                            onChange={(e) => {
                              const raw = e.target.value;
                              updateScenario(i, field, raw === "" ? null : Number(raw))
                            }}
                            style={{ width: "4.5rem" }}
                          />
                        )}
                      </td>
                    ))}
                  </>
                ) : (
                  <td>{s.exit_pe_mode || "—"}</td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
