export function moneyPrefix(market?: string | null, currency?: string | null) {
  const cur = (currency || "").toUpperCase();
  const m = (market || "").toUpperCase();
  if (cur === "USD" || m === "US") return "$";
  if (cur === "HKD" || m === "HK") return "HK$";
  return "¥";
}

export function marketLabel(market?: string | null) {
  const m = (market || "").toUpperCase();
  if (m === "US") return "US";
  if (m === "HK") return "HK";
  if (m === "A" || m === "CN") return "A";
  return m || "A";
}

export function fmt(n: number | null | undefined, digits = 2) {
  if (n == null || Number.isNaN(n)) return "—";
  return n.toLocaleString("zh-CN", { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}

export function pct(n: number | null | undefined) {
  if (n == null || Number.isNaN(n)) return "—";
  return `${(n * 100).toFixed(1)}%`;
}

export function score(n: number | null | undefined) {
  if (n == null || Number.isNaN(n)) return "—";
  return n.toFixed(0);
}

export function confLabel(c?: string | null) {
  if (c === "high") return "高";
  if (c === "medium") return "中";
  if (c === "low") return "低";
  if (c === "insufficient_data") return "数据不足";
  return c || "—";
}

export function scoreBand(n: number | null | undefined) {
  if (n == null || Number.isNaN(n)) return { label: "未评", tone: "muted" as const };
  if (n >= 80) return { label: "稳健", tone: "green" as const };
  if (n >= 60) return { label: "中等", tone: "yellow" as const };
  return { label: "偏弱", tone: "red" as const };
}

export function compactMoney(n: number, symbol?: string | null) {
  const us = (symbol || "").toUpperCase().endsWith(".US");
  const hk = (symbol || "").toUpperCase().endsWith(".HK");
  const sign = n < 0 ? "-" : "";
  const abs = Math.abs(n);
  if (us) {
    if (abs >= 1e9) return `${sign}$${(abs / 1e9).toFixed(2)}B`;
    if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(1)}M`;
    return `${sign}$${abs.toFixed(0)}`;
  }
  const prefix = hk ? "HK$" : "¥";
  if (abs >= 1e8) return `${sign}${prefix}${(abs / 1e8).toFixed(2)}亿`;
  if (abs >= 1e4) return `${sign}${prefix}${(abs / 1e4).toFixed(1)}万`;
  return `${sign}${prefix}${abs.toFixed(0)}`;
}

const MULTIPLE_METRICS = new Set(["current_ratio", "ocf_to_ni"]);

export function formatMetricValue(
  metricId: string,
  value: number | null | undefined,
  unit?: string | null,
  symbol?: string | null
) {
  if (value == null || Number.isNaN(value)) return "—";
  if (MULTIPLE_METRICS.has(metricId)) return `${value.toFixed(2)}×`;
  if (unit === "currency") return compactMoney(value, symbol);
  return pct(value);
}

export function statusLabel(status?: string | null) {
  if (status === "succeeded") return "完成";
  if (status === "degraded") return "降级";
  if (status === "failed") return "失败";
  if (status === "running") return "分析中";
  if (status === "queued") return "排队";
  return status || "—";
}
