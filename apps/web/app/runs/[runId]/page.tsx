"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { getAnalysis, type AnalysisRunView } from "@/lib/api";
import { statusLabel } from "@/lib/format";

function stepTone(status?: string) {
  if (status === "succeeded") return "ok";
  if (status === "degraded") return "degraded";
  if (status === "running") return "running";
  if (status === "failed") return "failed";
  return "queued";
}

export default function RunPage() {
  const params = useParams<{ runId: string }>();
  const runId = params.runId;
  const [run, setRun] = useState<AnalysisRunView | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function poll() {
      try {
        const data = await getAnalysis(runId);
        if (!alive) return;
        setError(null);
        setRun(data);
        if (data.status === "queued" || data.status === "running") {
          timer = setTimeout(poll, 800);
        }
      } catch (err) {
        if (!alive) return;
        setError(err instanceof Error ? err.message : "加载失败");
        timer = setTimeout(poll, 1500);
      }
    }

    poll();
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
  }, [runId]);

  const done = run && (run.status === "succeeded" || run.status === "degraded");
  const failed = run?.status === "failed";
  const pillClass =
    run?.status === "succeeded"
      ? "pill--ok"
      : run?.status === "degraded"
        ? "pill--degraded"
        : run?.status === "failed"
          ? "pill--failed"
          : "pill--muted";

  return (
    <div>
      <header className="page-header">
        <div>
          <h1 className="page-header__title">分析任务</h1>
          <div className="page-header__row">
            {run && <span className="chip">{run.symbol}</span>}
            {run && <span className={`pill ${pillClass}`}>{statusLabel(run.status)}</span>}
            {run && <span className="meta">引擎 {run.engine_version}</span>}
          </div>
          <p className="faint" style={{ margin: "0.45rem 0 0" }}>
            {runId}
          </p>
        </div>
      </header>
      {error && <p className="error">{error}</p>}
      {run && (
        <>
          <ul className="timeline">
            {run.steps.map((s) => (
              <li key={s.name} className={`timeline--${stepTone(s.status)}`}>
                <div>
                  <div className="timeline__name">{s.name}</div>
                  {s.message && <div className="meta">{s.message}</div>}
                </div>
                <span className={`pill pill--${stepTone(s.status) === "ok" ? "ok" : stepTone(s.status) === "degraded" ? "warn" : stepTone(s.status) === "failed" ? "danger" : "muted"}`}>
                  {s.status}
                </span>
              </li>
            ))}
          </ul>
          {run.error_message && <p className="error">{run.error_message}</p>}
          {done && (
            <Link className="btn run-cta" href={`/c/${encodeURIComponent(run.symbol)}?run_id=${run.run_id}`}>
              查看仪表盘
            </Link>
          )}
          {failed && (
            <Link className="btn run-cta" href="/">
              返回搜索
            </Link>
          )}
        </>
      )}
    </div>
  );
}
