"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { AnalysisProgress } from "@/components/AnalysisProgress";
import { IndexTape, type IndexQuote } from "@/components/IndexTape";
import {
  createAnalysis,
  getMarketIndices,
  getWatchlist,
  searchCompanies,
  type AnalysisRunView,
  type CompanySearchHit,
  type WatchlistItemView,
} from "@/lib/api";
import { marketLabel } from "@/lib/format";

const HINTS = [
  { q: "600519", label: "贵州茅台" },
  { q: "腾讯", label: "腾讯" },
  { q: "NTES", label: "网易" },
  { q: "AAPL", label: "苹果" },
];

const RECENT_KEY = "sa.recent.v1";

type RecentHit = { symbol: string; name: string };

function marketOf(symbol: string) {
  if (symbol.endsWith(".US")) return "US";
  if (symbol.endsWith(".HK")) return "HK";
  return "A";
}

function loadRecent(): RecentHit[] {
  try {
    const raw = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]");
    return Array.isArray(raw) ? raw.filter((x) => x && x.symbol).slice(0, 6) : [];
  } catch {
    return [];
  }
}

function pushRecent(hit: RecentHit) {
  const next = [hit, ...loadRecent().filter((x) => x.symbol !== hit.symbol)].slice(0, 6);
  localStorage.setItem(RECENT_KEY, JSON.stringify(next));
  return next;
}

export default function HomePage() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<CompanySearchHit[]>([]);
  const [searching, setSearching] = useState(false);
  const [busySymbol, setBusySymbol] = useState<string | null>(null);
  const [activeRun, setActiveRun] = useState<{ id: string; symbol: string; name: string } | null>(null);
  const [doneRun, setDoneRun] = useState<AnalysisRunView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [searched, setSearched] = useState(false);
  const [indices, setIndices] = useState<IndexQuote[]>([]);
  const [indicesLoading, setIndicesLoading] = useState(true);
  const [watchlist, setWatchlist] = useState<WatchlistItemView[]>([]);
  const [recent, setRecent] = useState<RecentHit[]>([]);

  useEffect(() => {
    setRecent(loadRecent());
    getMarketIndices()
      .then((ov) => setIndices(ov.indices || []))
      .catch(() => {
        /* tape shows placeholders */
      })
      .finally(() => setIndicesLoading(false));
    getWatchlist()
      .then((rows) => setWatchlist(rows.filter((r) => r.enabled)))
      .catch(() => {
        /* optional */
      });
  }, []);

  useEffect(() => {
    const text = q.trim();
    if (!text) {
      setHits([]);
      setSearched(false);
      setError(null);
      return;
    }
    const timer = setTimeout(() => {
      void runSearch(text);
    }, 280);
    return () => clearTimeout(timer);
  }, [q]);

  useEffect(() => {
    if (!activeRun) return;
    document.getElementById("run-panel")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [activeRun]);

  async function runSearch(text: string) {
    setError(null);
    setSearching(true);
    setSearched(true);
    try {
      const res = await searchCompanies(text);
      setHits(res);
      if (res.length === 0) setError("未找到标的，可试 600519、腾讯 或 AAPL");
    } catch (err) {
      setError(err instanceof Error ? err.message : "搜索失败");
    } finally {
      setSearching(false);
    }
  }

  function onSearch(e?: FormEvent) {
    e?.preventDefault();
    const text = q.trim();
    if (text) void runSearch(text);
  }

  function openCompany(hit: { symbol: string; name?: string }) {
    setRecent(pushRecent({ symbol: hit.symbol, name: hit.name || hit.symbol }));
    router.push(`/c/${encodeURIComponent(hit.symbol)}`);
  }

  async function analyze(symbol: string, name?: string) {
    setBusySymbol(symbol);
    setDoneRun(null);
    setError(null);
    try {
      setRecent(pushRecent({ symbol, name: name || symbol }));
      const run = await createAnalysis(symbol, true);
      setActiveRun({ id: run.run_id, symbol, name: name || symbol });
    } catch (err) {
      setError(err instanceof Error ? err.message : "创建分析失败");
      setBusySymbol(null);
    }
  }

  const showResults = searched && (hits.length > 0 || searching);

  return (
    <div className="home">
      <IndexTape items={indices} loading={indicesLoading} />

      <section className="home-hero">
        <p className="home-kicker">研究学习 · 不构成投资建议</p>
        <h1>把财报算清楚，再决定看不看</h1>
        <p className="home-lede">
          覆盖 A 股、港股、美股。程序计算质量、估值与风险；缺数会降级标注，不编造结论。
        </p>

        <form className="search-row" onSubmit={onSearch}>
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="代码或公司名，例如 美的、腾讯、AAPL、600519"
            aria-label="股票代码或公司名"
            autoFocus
          />
          <button type="submit" disabled={searching || !q.trim()}>
            {searching ? "搜索中…" : "搜索"}
          </button>
        </form>

        <div className="search-hints" aria-label="常用标的">
          {HINTS.map((h) => (
            <button key={h.q} type="button" onClick={() => setQ(h.q)}>
              {h.label}
              <span className="search-hints__code">{h.q}</span>
            </button>
          ))}
        </div>

        {error && <p className="error">{error}</p>}

        {showResults && (
          <div className="hits" role="list">
            {hits.map((h) => (
              <div key={h.symbol} className="hit" role="listitem">
                <button type="button" className="hit__main" onClick={() => openCompany(h)}>
                  <span>
                    <strong>{h.name}</strong>
                    <div className="hit-meta">
                      <span className="chip">{marketLabel(marketOf(h.symbol))}</span>
                      <span className="meta">{h.industry || "行业未知"}</span>
                    </div>
                  </span>
                  <span className="sym">{h.symbol}</span>
                </button>
                <button
                  type="button"
                  className="btn btn--ghost hit__run"
                  disabled={busySymbol === h.symbol && !doneRun}
                  onClick={() => analyze(h.symbol, h.name)}
                >
                  {busySymbol === h.symbol && !doneRun ? "分析中…" : "分析"}
                </button>
              </div>
            ))}
          </div>
        )}

        {activeRun && (
          <AnalysisProgress
            runId={activeRun.id}
            title={`${activeRun.name} · ${activeRun.symbol}`}
            onSettled={(run) => {
              setDoneRun(run);
              setBusySymbol(null);
            }}
            action={
              doneRun && doneRun.status !== "failed" ? (
                <button
                  type="button"
                  className="btn"
                  onClick={() => router.push(`/c/${encodeURIComponent(doneRun.symbol)}?run_id=${doneRun.run_id}`)}
                >
                  查看总览
                </button>
              ) : doneRun?.status === "failed" ? (
                <button type="button" className="btn btn--ghost" onClick={() => analyze(activeRun.symbol, activeRun.name)}>
                  重试
                </button>
              ) : null
            }
          />
        )}

        {!q.trim() && (recent.length > 0 || watchlist.length > 0) && (
          <div className="home-shortcuts">
            {recent.length > 0 && (
              <div>
                <div className="home-shortcuts__label">最近看过</div>
                <div className="home-shortcuts__row">
                  {recent.map((r) => (
                    <button key={r.symbol} type="button" className="home-chip" onClick={() => openCompany(r)}>
                      <span>{r.name}</span>
                      <span className="sym">{r.symbol}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
            {watchlist.length > 0 && (
              <div>
                <div className="home-shortcuts__label">跟踪中</div>
                <div className="home-shortcuts__row">
                  {watchlist.map((w) => (
                    <button
                      key={w.id}
                      type="button"
                      className="home-chip"
                      onClick={() => openCompany({ symbol: w.symbol, name: w.symbol })}
                    >
                      {w.symbol}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </section>

      <section className="home-steps" aria-label="怎么用">
        <article>
          <div className="home-steps__n">1</div>
          <h2>搜标的</h2>
          <p>用代码或公司名定位 A / HK / US。点结果先进总览，行情可先看。</p>
        </article>
        <article>
          <div className="home-steps__n">2</div>
          <h2>程序计算</h2>
          <p>三表、估值情景与风险由规则算出。缺字段会标 insufficient，不补假数。</p>
        </article>
        <article>
          <div className="home-steps__n">3</div>
          <h2>带着证据看</h2>
          <p>观察结论、质量与护城河都能点进 claim，回溯到财报或年报摘录。</p>
        </article>
      </section>
    </div>
  );
}
