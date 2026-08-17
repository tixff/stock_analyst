"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import { MetricTile } from "@/components/MetricTile";
import { PageHeader } from "@/components/PageHeader";
import { ReportNav } from "@/components/ReportNav";
import { StatusCard, type StatusTone } from "@/components/StatusCard";
import { getClaim, getPeers, type ClaimView, type PeerComparePage } from "@/lib/api";
import { pct, score } from "@/lib/format";

const METRICS = [
  { key: "roe", label: "ROE", kind: "pct", higherBetter: true },
  { key: "gross_margin", label: "毛利率", kind: "pct", higherBetter: true },
  { key: "net_margin", label: "净利率", kind: "pct", higherBetter: true },
  { key: "debt_ratio", label: "资产负债率", kind: "pct", higherBetter: false },
  { key: "quality_overall", label: "质量分", kind: "score", higherBetter: true },
  { key: "pe_percentile", label: "PE 分位", kind: "int", higherBetter: false },
  { key: "safety_margin_base", label: "安全边际", kind: "pct", higherBetter: true },
] as const;

type PeerRow = PeerComparePage["rows"][number];
type MetricKey = (typeof METRICS)[number]["key"];

function val(row: PeerRow, key: MetricKey): number | null {
  const v = row[key];
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

function median(nums: number[]) {
  if (!nums.length) return null;
  const s = [...nums].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

function formatMetric(kind: (typeof METRICS)[number]["kind"], n: number | null) {
  if (n == null) return "—";
  if (kind === "pct") return pct(n);
  if (kind === "score") return score(n);
  return n.toFixed(0);
}

function localizeClaim(text: string) {
  const labels = [...METRICS].sort((a, b) => b.key.length - a.key.length);
  let t = text;
  for (const m of labels) t = t.replaceAll(m.key, m.label);
  return t;
}

function PeersInner() {
  const params = useParams<{ symbol: string }>();
  const search = useSearchParams();
  const symbol = decodeURIComponent(params.symbol);
  const runId = search.get("run_id") || undefined;
  const [page, setPage] = useState<PeerComparePage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<ClaimView | null>(null);
  const [sortKey, setSortKey] = useState<MetricKey | "name">("quality_overall");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  useEffect(() => {
    getPeers(symbol, runId)
      .then(setPage)
      .catch((err) => setError(err instanceof Error ? err.message : "加载失败"));
  }, [symbol, runId]);

  async function openClaim(c: ClaimView) {
    try {
      setActive(await getClaim(c.claim_id));
    } catch {
      setActive(c);
    }
  }

  const stats = useMemo(() => {
    if (!page) return [];
    return METRICS.map((m) => {
      const nums = page.rows.map((r) => val(r, m.key)).filter((n): n is number => n != null);
      const self = page.rows.find((r) => r.is_self);
      const selfVal = self ? val(self, m.key) : null;
      const rank = page.self_ranks?.[m.key] ?? null;
      const n = nums.length;
      const mid = median(nums);
      const best = n
        ? m.higherBetter
          ? Math.max(...nums)
          : Math.min(...nums)
        : null;
      return { ...m, nums, n, mid, rank, selfVal, best };
    }).filter((m) => m.n > 0);
  }, [page]);

  if (error) return <p className="error">{error}</p>;
  if (!page) return <p className="meta">加载同业对比…</p>;

  const ranked = stats.filter((m) => m.rank != null && m.n >= 2);
  const leads = ranked.filter((m) => m.rank === 1);
  const lags = ranked.filter((m) => m.rank === m.n);
  const stance =
    ranked.length === 0
      ? { label: "样本不足", tone: "muted" as StatusTone }
      : leads.length && !lags.length
        ? { label: "局部领先", tone: "green" as StatusTone }
        : lags.length && !leads.length
          ? { label: "局部落后", tone: "red" as StatusTone }
          : leads.length && lags.length
            ? { label: "互有优劣", tone: "yellow" as StatusTone }
            : { label: "中游", tone: "yellow" as StatusTone };

  const self = page.rows.find((r) => r.is_self);
  const others = page.rows.filter((r) => !r.is_self);
  const sortedOthers = [...others].sort((a, b) => {
    if (sortKey === "name") {
      const cmp = (a.name || a.symbol).localeCompare(b.name || b.symbol, "zh");
      return sortDir === "asc" ? cmp : -cmp;
    }
    const av = val(a, sortKey);
    const bv = val(b, sortKey);
    if (av == null && bv == null) return 0;
    if (av == null) return 1;
    if (bv == null) return -1;
    return sortDir === "asc" ? av - bv : bv - av;
  });
  const ordered = self ? [self, ...sortedOthers] : sortedOthers;

  function toggleSort(key: MetricKey | "name") {
    if (sortKey === key) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setSortKey(key);
      const meta = METRICS.find((m) => m.key === key);
      setSortDir(meta && !meta.higherBetter ? "asc" : "desc");
    }
  }

  return (
    <div>
      <PageHeader
        title={page.name}
        subtitle="同业"
        symbol={page.symbol}
        asOf={page.data_as_of}
        status={page.status}
      />
      <ReportNav symbol={page.symbol} runId={page.run_id} />

      <section className="fin-hero fin-hero--solo">
        <div>
          <div className="label">相对位置</div>
          <div className={`fin-hero__score is-${stance.tone}`}>{stance.label}</div>
          <p className="meta">
            {page.industry || "行业未知"}
            {` · ${page.rows.length} 家可比`}
            {ranked.length ? ` · ${ranked.length} 项可排名` : ""}
          </p>
          <p className="meta">第 1 为该列最优。资产负债率、PE 分位越低越好。</p>
        </div>
      </section>
      {ranked.length > 0 && (
        <div className="metric-strip">
          {ranked.map((m) => (
            <MetricTile
              key={m.key}
              label={m.label}
              value={formatMetric(m.kind, m.selfVal)}
              hint={`第 ${m.rank}/${m.n} · 中位 ${formatMetric(m.kind, m.mid)}`}
            />
          ))}
        </div>
      )}

      <div className="peer-stance">
      <StatusCard
        tone={stance.tone}
        kicker="和同业比"
        title={
          leads.length || lags.length
            ? `${leads.length ? `领先 ${leads.map((m) => m.label).join("、")}` : "无领先项"}${lags.length ? ` · 落后 ${lags.map((m) => m.label).join("、")}` : ""}`
            : "没有极端领先或落后项"
        }
        pill={`${page.rows.length} 家`}
      >
        <div className="fin-claims">
          {page.claims.map((c) => (
            <button key={c.claim_id} type="button" className="fin-claim" title="查看依据" onClick={() => openClaim(c)}>
              {localizeClaim(c.text)}
            </button>
          ))}
        </div>
      </StatusCard>
      </div>

      {page.rows.length === 0 ? (
        <p className="meta">暂无同业样本。</p>
      ) : (
        <>
          <div className="fin-table-head">
            <h2 className="section-title">对比表</h2>
            <p className="meta">本公司固定首行。点表头可排序其余公司。最优值标绿。</p>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th className={sortKey === "name" ? "is-sorted" : undefined}>
                    <button type="button" onClick={() => toggleSort("name")}>
                      公司
                    </button>
                  </th>
                  {stats.map((m) => (
                    <th key={m.key} className={sortKey === m.key ? "is-sorted" : undefined}>
                      <button type="button" onClick={() => toggleSort(m.key)}>
                        {m.label}
                        {!m.higherBetter ? <span className="peer-dir">低更好</span> : null}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {ordered.map((r) => (
                  <tr key={r.symbol} className={r.is_self ? "self-row" : undefined}>
                    <td>
                      <div className="peer-name">
                        {r.is_self ? (
                          <span>{r.name}</span>
                        ) : (
                          <Link href={`/c/${encodeURIComponent(r.symbol)}`}>{r.name}</Link>
                        )}
                        {r.is_self && <span className="pill pill--green">本公司</span>}
                      </div>
                      <div className="meta">{r.symbol}</div>
                    </td>
                    {stats.map((m) => {
                      const v = val(r, m.key);
                      const best = v != null && m.best != null && v === m.best;
                      return (
                        <td key={m.key} className={best ? "is-best" : undefined}>
                          {formatMetric(m.kind, v)}
                          {r.is_self && m.rank != null && m.n >= 2 && (
                            <span className="peer-rank">第 {m.rank}/{m.n}</span>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
                <tr className="peer-median">
                  <td>样本中位</td>
                  {stats.map((m) => (
                    <td key={m.key}>{formatMetric(m.kind, m.mid)}</td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </>
      )}
      <p className="faint">{page.disclaimer}</p>

      {active && <EvidenceDrawer claim={active} onClose={() => setActive(null)} />}
    </div>
  );
}

export default function PeersPage() {
  return (
    <Suspense fallback={<p className="meta">加载中…</p>}>
      <PeersInner />
    </Suspense>
  );
}
