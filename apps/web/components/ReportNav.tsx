"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { id: "overview", suffix: "", label: "总览" },
  { id: "financials", suffix: "/report/financials", label: "财务" },
  { id: "quality", suffix: "/report/quality", label: "质量" },
  { id: "peers", suffix: "/report/peers", label: "同业" },
  { id: "valuation", suffix: "/report/valuation", label: "估值" },
  { id: "risk", suffix: "/report/risk", label: "风险" },
  { id: "thesis", suffix: "/report/thesis", label: "逻辑" },
  { id: "assumptions", suffix: "/assumptions", label: "假设" },
] as const;

export function ReportNav({
  symbol,
  runId,
}: {
  symbol: string;
  runId?: string | null;
}) {
  const pathname = usePathname() || "";
  const base = `/c/${encodeURIComponent(symbol)}`;
  const q = runId ? `?run_id=${runId}` : "";

  return (
    <nav className="report-nav" aria-label="报告章节">
      {TABS.map((tab) => {
        const href = `${base}${tab.suffix}${tab.id === "assumptions" ? "" : q}`;
        const current =
          tab.id === "overview"
            ? pathname === base || pathname === `${base}/`
            : pathname.includes(tab.suffix);
        return (
          <Link key={tab.id} href={href} className={current ? "is-on" : undefined} aria-current={current ? "page" : undefined}>
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
