/**
 * Browser calls should stay on the page origin (`/v1/...`).
 * Nginx (prod) and Next rewrites (dev) proxy that to FastAPI.
 * Hitting `localhost:8000` from an iPhone is the phone itself → Safari "Load failed".
 */
function apiBase(): string {
  const raw = (process.env.NEXT_PUBLIC_API_BASE_URL || "").trim().replace(/\/$/, "");
  if (!raw) return "";
  if (typeof window === "undefined") return raw;
  let api: URL;
  try {
    api = new URL(raw, window.location.origin);
  } catch {
    return "";
  }
  const pageHost = window.location.hostname;
  const pageIsLoopback = pageHost === "localhost" || pageHost === "127.0.0.1";
  const apiIsLoopback = api.hostname === "localhost" || api.hostname === "127.0.0.1";
  if (apiIsLoopback && !pageIsLoopback) return "";
  if (api.hostname === pageHost) return "";
  return raw;
}

function isNetworkFailure(err: unknown): boolean {
  if (!(err instanceof TypeError)) return false;
  return /load failed|failed to fetch|networkerror|aborted/i.test(err.message || "");
}

export type ClaimConfidence = "high" | "medium" | "low" | "insufficient_data";

export type CalcTrace = {
  formula: string;
  inputs: Record<string, unknown>;
  outputs: Record<string, unknown>;
};

export type EvidenceView = {
  evidence_id: string;
  kind: string;
  payload: Record<string, unknown>;
  source_uri?: string | null;
  provider?: string | null;
  page?: number | null;
  data_version_id?: string | null;
};

export type ClaimView = {
  claim_id: string;
  run_id: string;
  text: string;
  confidence: ClaimConfidence;
  section: string;
  dashboard_slot?: string | null;
  evidence_ids: string[];
  calc_trace?: CalcTrace | null;
  evidences: EvidenceView[];
};

export type CompanySearchHit = {
  symbol: string;
  name: string;
  exchange?: string | null;
  industry?: string | null;
};

export type AnalysisRunView = {
  run_id: string;
  symbol: string;
  status: string;
  data_version_id?: string | null;
  engine_version: string;
  steps: { name: string; status: string; message?: string | null }[];
  error_code?: string | null;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
};

export type FinancialQualityPage = {
  symbol: string;
  name: string;
  run_id: string;
  data_as_of?: string | null;
  data_version_id?: string | null;
  engine_version: string;
  status: string;
  scores: {
    profitability: number | null;
    growth: number | null;
    cashflow: number | null;
    balance_sheet: number | null;
    overall: number | null;
    confidence: ClaimConfidence;
  };
  metrics: {
    metric_id: string;
    name: string;
    unit?: string | null;
    points: { fiscal_year: number; value: number | null; insufficient_data: boolean }[];
    calc_trace?: CalcTrace | null;
  }[];
  claims: ClaimView[];
  missing_fields: string[];
  disclaimer: string;
};

export type ReadinessGap = {
  code: string;
  message: string;
};

export type DashboardView = {
  symbol: string;
  name: string;
  run_id: string;
  data_as_of?: string | null;
  engine_version: string;
  status: string;
  observation_verdict: string;
  observation_code?: string | null;
  observation_confidence?: string | null;
  advisor_ready: boolean;
  assessment_layer: string;
  readiness_gaps: ReadinessGap[];
  market_context?: {
    light?: string;
    confidence?: string;
    bond_yield_10y?: number | null;
    rate_trend?: string | null;
    index_code?: string | null;
    index_name?: string | null;
    index_pe_ttm?: number | null;
    index_pe_percentile?: number | null;
    industry_pe_percentile?: number | null;
    stock_vs_index_pe_gap?: number | null;
    safety_margin_threshold?: number | null;
    provider?: string | null;
    as_of?: string | null;
  } | null;
  policy_risk?: {
    light?: string;
    confidence?: string;
    industry_code?: string | null;
    industry?: string | null;
    assessed?: boolean;
    active_events?: {
      id?: string;
      title?: string;
      source_uri?: string;
      severity?: string;
      direction?: string;
      status?: string;
      summary?: string;
    }[];
    rumor_events?: {
      id?: string;
      title?: string;
      source_uri?: string;
      status?: string;
    }[];
    pack_version?: number;
  } | null;
  history?: {
    cycle_phase?: string;
    cycle_metric?: string | null;
    earnings_down_unconfirmed?: boolean;
    max_drawdown_profit?: number | null;
    max_drawdown_roe?: number | null;
    pe_percentile?: number | null;
    pe_percentile_high_rate?: number | null;
    pe_percentile_low_rate?: number | null;
    value_trap_flag?: boolean;
    analogies?: {
      id?: string;
      title?: string;
      similarities?: string[];
      differences?: string[];
      do_not_extrapolate?: string[];
      median_drawdown?: number | null;
      median_recovery_years?: number | null;
      source_uri?: string;
      numbers_insufficient?: boolean;
    }[];
  } | null;
  decision?: {
    action?: string;
    verdict_code?: string;
    expected_return_base?: number | null;
    expected_return_bear?: number | null;
    expected_return_bull?: number | null;
    risk_free?: number | null;
    required_return?: number | null;
    meets_base_hurdle?: boolean | null;
    position_cap_pct?: number;
    horizon_years?: number;
    equity_risk_premium?: number;
    assumption_set_id?: string | null;
    dcf_assumption_set_id?: string | null;
    falsifiers_fired?: {
      rule_id?: string;
      message?: string;
      verdict_suggestion?: string;
    }[];
    confidence?: string;
  } | null;
  quality_score: number | null;
  quality_subscores: FinancialQualityPage["scores"];
  valuation_score: number | null;
  risk_level: string | null;
  price: number | null;
  base_value: number | null;
  bear_value: number | null;
  bull_value: number | null;
  safety_margin_base: number | null;
  upside_bear: number | null;
  upside_base: number | null;
  upside_bull: number | null;
  pe_percentile: number | null;
  pb_percentile: number | null;
  pe_ttm?: number | null;
  pb?: number | null;
  eps?: number | null;
  pe_history?: { date: string; value: number }[];
  assumption_set_id: string | null;
  why_track: { text: string; claim_ids: string[] }[];
  why_wait: { text: string; claim_ids: string[] }[];
  path_conclusion: string | null;
  narrative_source: string | null;
  business_score: number | null;
  moat_score: number | null;
  governance_score: number | null;
  competition_score?: number | null;
  economic_persistence?: number | null;
  investment_score: number | null;
  investment_score_raw?: number | null;
  investment_display_suppressed?: boolean;
  investment_covered_weight: number | null;
  investment_uncovered: string[];
  industry: string | null;
  industry_code: string | null;
  market: string | null;
  currency?: string | null;
  watching: boolean;
  open_alert_count: number;
  provider: string | null;
  sources: string[];
  fixture_fallback: boolean;
  missing_fields: string[];
  price_history?: PriceBar[];
  price_history_provider?: string | null;
  disclaimer: string;
};

export type PriceBar = {
  date: string;
  close: number;
  open?: number | null;
  high?: number | null;
  low?: number | null;
  volume?: number | null;
};

export type PriceHistoryView = {
  symbol: string;
  range: string;
  as_of?: string | null;
  currency?: string | null;
  market?: string | null;
  provider?: string | null;
  live?: boolean;
  points: PriceBar[];
};

export type PeerComparePage = {
  symbol: string;
  name: string;
  run_id: string;
  data_as_of?: string | null;
  engine_version: string;
  status: string;
  industry: string | null;
  industry_code: string | null;
  rows: {
    symbol: string;
    name: string;
    roe: number | null;
    gross_margin: number | null;
    net_margin: number | null;
    debt_ratio: number | null;
    quality_overall: number | null;
    pe_percentile: number | null;
    safety_margin_base: number | null;
    is_self: boolean;
  }[];
  self_ranks: Record<string, number | null>;
  claims: ClaimView[];
  disclaimer: string;
};

export type DocumentView = {
  id?: string | null;
  doc_type?: string | null;
  title?: string | null;
  source_uri?: string | null;
  storage_uri?: string | null;
  as_of?: string | null;
  extract_status?: string | null;
  page_count?: number | null;
  provider?: string | null;
  excerpt?: string | null;
};

export type QualityExtraPage = {
  symbol: string;
  name: string;
  run_id: string;
  data_as_of?: string | null;
  engine_version: string;
  status: string;
  business: { score: number | null; confidence: string | null; subscores: Record<string, unknown> };
  moat: { score: number | null; confidence: string | null; subscores: Record<string, unknown> };
  governance: { score: number | null; confidence: string | null; subscores: Record<string, unknown> };
  competition?: { score: number | null; confidence: string | null; subscores: Record<string, unknown> } | null;
  economic_persistence?: number | null;
  investment_score: {
    overall: number | null;
    overall_raw?: number | null;
    display_suppressed?: boolean;
    suppress_reason?: string | null;
    covered_weight: number;
    uncovered: string[];
    dimensions: {
      key: string;
      label: string;
      weight: number;
      score: number | null;
      included: boolean;
    }[];
  };
  documents?: DocumentView[];
  claims: ClaimView[];
  disclaimer: string;
};

export type ThesisReportPage = {
  symbol: string;
  name: string;
  run_id: string;
  data_as_of?: string | null;
  engine_version: string;
  status: string;
  observation_verdict: string | null;
  observation_code: string | null;
  sections: { key: string; title: string; bullets: { text: string; claim_ids: string[] }[] }[];
  source: string | null;
  degraded: boolean;
  claims: ClaimView[];
  disclaimer: string;
};

export type ValuationReportPage = {
  symbol: string;
  name: string;
  run_id: string;
  data_as_of?: string | null;
  engine_version: string;
  status: string;
  valuation: {
    assumption_set_id: string;
    price: number | null;
    current_pe: number | null;
    current_pb: number | null;
    pe_percentile: number | null;
    pb_percentile: number | null;
    pe_band: string | null;
    pb_band: string | null;
    scenarios: {
      name: string;
      growth: number;
      exit_pe: number | null;
      forward_eps: number | null;
      value: number | null;
      upside_vs_price: number | null;
    }[];
    safety_margin_base: number | null;
    valuation_score: number | null;
    confidence: ClaimConfidence;
  };
  dcf: {
    assumption_set_id: string;
    method_declaration: string;
    cashflow_mode: string;
    degraded: boolean;
    price: number | null;
    bridge?: {
      delta_nwc?: number | null;
      nwc_source?: string | null;
      da_source?: string | null;
      capex_source?: string | null;
      base_fcff?: number | null;
      [key: string]: unknown;
    };
    scenarios: {
      name: string;
      enterprise_value: number | null;
      equity_value: number | null;
      value_per_share: number | null;
      upside_vs_price: number | null;
      wacc: number;
      terminal_growth: number;
      fcff_path: number[];
    }[];
    confidence: string;
  } | null;
  claims: ClaimView[];
  disclaimer: string;
};

export type RiskReportPage = {
  symbol: string;
  name: string;
  run_id: string;
  data_as_of?: string | null;
  engine_version: string;
  status: string;
  risk: {
    risk_level: string;
    veto: boolean;
    radar: { dimension: string; level: string; score: number | null; summary: string; confidence: string }[];
    top3: { dimension: string; level: string; summary: string }[];
  };
  claims: ClaimView[];
  disclaimer: string;
};

export type AssumptionSetView = {
  assumption_set_id: string;
  label: string;
  notes: string;
  kind: string;
  readonly: boolean;
  method_declaration?: string | null;
  forecast_years?: number | null;
  tax_rate?: number | null;
  scenarios: {
    name: string;
    growth: number;
    exit_pe_mode?: string | null;
    exit_pe_fixed?: number | null;
    wacc?: number | null;
    terminal_growth?: number | null;
    ebit_margin?: number | null;
    capex_to_sales?: number | null;
    nwc_to_sales?: number | null;
    da_to_sales?: number | null;
  }[];
};

export type WatchlistItemView = {
  id: string;
  symbol: string;
  enabled: boolean;
  created_at?: string | null;
};

export type AlertView = {
  id: string;
  symbol: string;
  rule_id: string;
  status: string;
  message: string;
  payload: Record<string, unknown>;
  claim_ids: string[];
  run_id?: string | null;
  fired_at?: string | null;
};

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let res: Response;
  try {
    res = await fetch(`${apiBase()}${path}`, {
      ...init,
      headers,
      cache: "no-store",
    });
  } catch (err) {
    if (isNetworkFailure(err)) {
      throw new Error(
        "接口连不上。手机请用与电脑相同的网址打开（不要用 localhost）；HTTPS 时请确认证书有效。"
      );
    }
    throw err;
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export function searchCompanies(q: string) {
  return api<CompanySearchHit[]>(`/v1/companies/search?q=${encodeURIComponent(q)}`);
}

export function createAnalysis(
  symbol: string,
  force = false,
  opts?: { assumption_set_id?: string; dcf_assumption_set_id?: string }
) {
  return api<AnalysisRunView>("/v1/analyses", {
    method: "POST",
    body: JSON.stringify({
      symbol,
      force,
      assumption_set_id: opts?.assumption_set_id,
      dcf_assumption_set_id: opts?.dcf_assumption_set_id,
    }),
  });
}

export function getAnalysis(runId: string) {
  return api<AnalysisRunView>(`/v1/analyses/${runId}`);
}

export function getFinancials(symbol: string, runId?: string) {
  const q = runId ? `?run_id=${runId}` : "";
  return api<FinancialQualityPage>(`/v1/companies/${encodeURIComponent(symbol)}/report/financials${q}`);
}

export function getDashboard(symbol: string, runId?: string) {
  const q = runId ? `?run_id=${runId}` : "";
  return api<DashboardView>(`/v1/companies/${encodeURIComponent(symbol)}/dashboard${q}`);
}

export function getQuotes(symbol: string, range = "2y") {
  return api<PriceHistoryView>(
    `/v1/companies/${encodeURIComponent(symbol)}/quotes?range=${encodeURIComponent(range)}`
  );
}

export type IndexQuote = {
  id: string;
  name: string;
  symbol: string;
  last: number | null;
  prev_close?: number | null;
  change: number | null;
  change_pct: number | null;
  pe_ttm?: number | null;
  currency?: string | null;
  as_of?: string | null;
  provider?: string | null;
  points?: { date: string; close: number }[];
};

export function getMarketIndices() {
  return api<{ as_of: string; indices: IndexQuote[] }>("/v1/market/indices");
}

export function getValuation(symbol: string, runId?: string) {
  const q = runId ? `?run_id=${runId}` : "";
  return api<ValuationReportPage>(`/v1/companies/${encodeURIComponent(symbol)}/report/valuation${q}`);
}

export function getRisk(symbol: string, runId?: string) {
  const q = runId ? `?run_id=${runId}` : "";
  return api<RiskReportPage>(`/v1/companies/${encodeURIComponent(symbol)}/report/risk${q}`);
}

export function getThesis(symbol: string, runId?: string) {
  const q = runId ? `?run_id=${runId}` : "";
  return api<ThesisReportPage>(`/v1/companies/${encodeURIComponent(symbol)}/report/thesis${q}`);
}

export function getPeers(symbol: string, runId?: string) {
  const q = runId ? `?run_id=${runId}` : "";
  return api<PeerComparePage>(`/v1/companies/${encodeURIComponent(symbol)}/report/peers${q}`);
}

export function getQualityExtra(symbol: string, runId?: string) {
  const q = runId ? `?run_id=${runId}` : "";
  return api<QualityExtraPage>(`/v1/companies/${encodeURIComponent(symbol)}/report/quality${q}`);
}

export function listDocuments(symbol: string) {
  return api<DocumentView[]>(`/v1/companies/${encodeURIComponent(symbol)}/documents`);
}

export function getAssumptions(id = "default_v1") {
  return api<AssumptionSetView>(`/v1/assumption-sets/${encodeURIComponent(id)}`);
}

export function getAssumptionSet(id: string) {
  return getAssumptions(id);
}

export function listAssumptionSets() {
  return api<AssumptionSetView[]>("/v1/assumption-sets");
}

export function cloneAssumptionSet(cloneFrom: string, label: string) {
  return api<AssumptionSetView>("/v1/assumption-sets", {
    method: "POST",
    body: JSON.stringify({ label, clone_from: cloneFrom, kind: "exit_pe" }),
  });
}

export function patchAssumptionSet(
  id: string,
  body: {
    label?: string;
    notes?: string;
    forecast_years?: number;
    tax_rate?: number;
    method_declaration?: string;
    scenarios?: AssumptionSetView["scenarios"];
  }
) {
  return api<AssumptionSetView>(`/v1/assumption-sets/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function getClaim(claimId: string) {
  return api<ClaimView>(`/v1/claims/${encodeURIComponent(claimId)}`);
}

export function getWatchlist() {
  return api<WatchlistItemView[]>("/v1/watchlist");
}

export function addWatchlist(symbol: string) {
  return api<WatchlistItemView>(`/v1/watchlist/${encodeURIComponent(symbol)}`, { method: "POST" });
}

export function removeWatchlist(symbol: string) {
  return api<{ symbol: string; enabled: boolean }>(`/v1/watchlist/${encodeURIComponent(symbol)}`, {
    method: "DELETE",
  });
}

export function getAlerts(symbol?: string, status = "open") {
  const params = new URLSearchParams();
  if (symbol) params.set("symbol", symbol);
  if (status) params.set("status", status);
  const q = params.toString() ? `?${params}` : "";
  return api<AlertView[]>(`/v1/alerts${q}`);
}

export function runTracking(forceRerun = true) {
  return api<Record<string, unknown>>(`/v1/admin/run-tracking?force_rerun=${forceRerun}`, {
    method: "POST",
  });
}

export function getCompany(symbol: string) {
  return api<{
    symbol: string;
    name: string;
    exchange?: string | null;
    industry?: string | null;
    years_available: number;
    missing_fields: string[];
  }>(`/v1/companies/${encodeURIComponent(symbol)}`);
}
