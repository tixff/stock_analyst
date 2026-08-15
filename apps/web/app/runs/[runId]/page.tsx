"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { getAnalysis, type AnalysisRunView } from "@/lib/api";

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
        // Transient API/DB contention: keep polling instead of sticky "Failed to fetch"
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

  return (
    <div>
      <h1 className="section-title" style={{ marginTop: 0 }}>
        分析任务
      </h1>
      <p className="meta">run_id: {runId}</p>
      {error && <p className="error">{error}</p>}
      {run && (
        <>
          <p>
            标的 <strong>{run.symbol}</strong> · 状态 <strong>{run.status}</strong> · 引擎{" "}
            {run.engine_version}
          </p>
          {run.error_message && <p className="error">{run.error_message}</p>}
          <ul className="steps">
            {run.steps.map((s) => (
              <li key={s.name}>
                <span>{s.name}</span>
                <span className="meta">
                  {s.status}
                  {s.message ? ` · ${s.message}` : ""}
                </span>
              </li>
            ))}
          </ul>
          {done && (
            <Link className="btn" href={`/c/${encodeURIComponent(run.symbol)}?run_id=${run.run_id}`}>
              查看仪表盘
            </Link>
          )}
          {failed && (
            <Link className="btn" href="/">
              返回搜索
            </Link>
          )}
        </>
      )}
    </div>
  );
}
