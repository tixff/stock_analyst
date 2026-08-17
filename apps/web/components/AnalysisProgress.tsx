"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { getAnalysis, type AnalysisRunView } from "@/lib/api";
import { statusLabel } from "@/lib/format";

const STEP_LABELS: Record<string, string> = {
  ResolveSymbol: "定位标的",
  EnsureData: "拉取数据",
  FinancialEngine: "财务计算",
  FinancialQualityScore: "财务质量",
  ValuationEngine: "估值",
  DcfEngine: "DCF",
  RiskEngine: "风险",
  PeerResolve: "同业对照",
  QualityExtra: "质量与年报",
  InvestmentScore: "综合评分",
  MarketContext: "市场情景",
  PolicyRisk: "政策风险",
  HistoryEngine: "历史对照",
  ObservationRules: "观察结论",
  DecisionEngine: "决策规则",
  Narrative: "叙述",
  EvidenceCommit: "证据落库",
  MarkRun: "收尾",
};

function stepLabel(name: string) {
  return STEP_LABELS[name] || name;
}

function pillClass(status?: string | null) {
  if (status === "succeeded") return "pill--ok";
  if (status === "degraded") return "pill--degraded";
  if (status === "failed") return "pill--failed";
  if (status === "running") return "pill--warn";
  return "pill--muted";
}

export function AnalysisProgress({
  runId,
  title,
  onSettled,
  action,
}: {
  runId: string;
  title?: string;
  onSettled?: (run: AnalysisRunView) => void;
  action?: ReactNode;
}) {
  const [run, setRun] = useState<AnalysisRunView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const onSettledRef = useRef(onSettled);
  onSettledRef.current = onSettled;

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let settled = false;

    async function poll() {
      try {
        const data = await getAnalysis(runId);
        if (!alive) return;
        setError(null);
        setRun(data);
        const done = data.status === "succeeded" || data.status === "degraded" || data.status === "failed";
        if (done) {
          if (!settled) {
            settled = true;
            onSettledRef.current?.(data);
          }
          return;
        }
        timer = setTimeout(poll, 800);
      } catch (err) {
        if (!alive) return;
        setError(err instanceof Error ? err.message : "加载失败");
        timer = setTimeout(poll, 1500);
      }
    }

    setRun(null);
    setError(null);
    poll();
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
  }, [runId]);

  const steps = run?.steps || [];
  const finished = steps.filter((s) => s.status === "succeeded" || s.status === "degraded" || s.status === "failed").length;
  const current = steps.find((s) => s.status === "running") || steps.find((s) => s.status === "queued");
  const pct = steps.length ? Math.round((finished / steps.length) * 100) : 0;
  const terminal = run && (run.status === "succeeded" || run.status === "degraded" || run.status === "failed");

  return (
    <aside className="run-panel" id="run-panel" aria-live="polite">
      <div className="run-panel__head">
        <div>
          <div className="run-panel__kicker">{title || run?.symbol || "分析任务"}</div>
          <p className="meta">
            {terminal
              ? run.status === "failed"
                ? "分析未完成"
                : "分析已完成，可查看总览"
              : current
                ? stepLabel(current.name)
                : "排队启动…"}
            {steps.length > 0 ? ` · ${finished}/${steps.length}` : ""}
          </p>
        </div>
        <span className={`pill ${pillClass(run?.status)}`}>{statusLabel(run?.status) || "…"}</span>
      </div>
      <div className="run-panel__bar" aria-hidden>
        <i style={{ width: `${terminal ? 100 : pct}%` }} />
      </div>
      {error && <p className="error">{error}</p>}
      {run?.error_message && <p className="error">{run.error_message}</p>}
      {action && terminal && <div className="run-panel__action">{action}</div>}
      {steps.length > 0 && (
        <details className="run-panel__details">
          <summary>步骤明细</summary>
          <ul className="timeline run-panel__steps">
            {steps.map((s) => (
              <li
                key={s.name}
                className={`timeline--${s.status === "succeeded" ? "ok" : s.status === "degraded" ? "degraded" : s.status === "running" ? "running" : s.status === "failed" ? "failed" : "queued"}`}
              >
                <div>
                  <div className="timeline__name">{stepLabel(s.name)}</div>
                  {s.message && <div className="meta">{s.message}</div>}
                </div>
                <span className={`pill ${pillClass(s.status === "succeeded" ? "succeeded" : s.status)}`}>
                  {statusLabel(s.status)}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </aside>
  );
}
