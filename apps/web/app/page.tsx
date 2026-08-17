"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { createAnalysis, searchCompanies, type CompanySearchHit } from "@/lib/api";

export default function HomePage() {
  const router = useRouter();
  const [q, setQ] = useState("600519");
  const [hits, setHits] = useState<CompanySearchHit[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSearch(e?: FormEvent) {
    e?.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await searchCompanies(q.trim());
      setHits(res);
      if (res.length === 0) {
        setError("未找到标的，可尝试 600519、00700 或 AAPL");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "搜索失败");
    } finally {
      setLoading(false);
    }
  }

  async function analyze(symbol: string) {
    setLoading(true);
    setError(null);
    try {
      const run = await createAnalysis(symbol, true);
      router.push(`/runs/${run.run_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "创建分析失败");
      setLoading(false);
    }
  }

  return (
    <div>
      <section className="hero">
        <h1>Stock Analyst</h1>
        <p>
          输入 A 股 / 港股 / 美股代码或公司名（如 600519、00700、AAPL），拉取财务数据并计算指标。
          内容仅供研究学习，不构成投资建议。
        </p>
        <form className="search-row" onSubmit={onSearch}>
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="例如 美的、腾讯、AAPL、600519"
            aria-label="股票代码或公司名"
          />
          <button type="submit" disabled={loading || !q.trim()}>
            {loading ? "处理中…" : "搜索"}
          </button>
        </form>
        {error && <p className="error">{error}</p>}
        <div className="hits">
          {hits.map((h) => (
            <button key={h.symbol} type="button" className="hit" onClick={() => analyze(h.symbol)}>
              <span>
                <strong>{h.name}</strong>
                <div className="meta">{h.industry || "—"}</div>
              </span>
              <span className="sym">{h.symbol}</span>
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}
