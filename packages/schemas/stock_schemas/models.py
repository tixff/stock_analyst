from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class ClaimConfidence(str, Enum):
    high = "high"
    medium = "medium"
    low = "low"
    insufficient_data = "insufficient_data"


class AnalysisRunStatus(str, Enum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    degraded = "degraded"


class CalcTrace(BaseModel):
    formula: str
    inputs: dict[str, Any] = Field(default_factory=dict)
    outputs: dict[str, Any] = Field(default_factory=dict)


class MetricPoint(BaseModel):
    fiscal_year: int
    value: float | None
    insufficient_data: bool = False


class MetricSeriesView(BaseModel):
    metric_id: str
    name: str
    unit: str | None = None
    points: list[MetricPoint]
    calc_trace: CalcTrace | None = None


class CompanySearchHit(BaseModel):
    symbol: str
    name: str
    exchange: str | None = None
    industry: str | None = None


class CompanyView(BaseModel):
    symbol: str
    name: str
    exchange: str | None = None
    industry: str | None = None
    list_status: str | None = None
    years_available: int = 0
    missing_fields: list[str] = Field(default_factory=list)
    is_financial: bool = False


class PipelineStep(BaseModel):
    name: str
    status: str
    message: str | None = None


class AnalysisRunCreate(BaseModel):
    symbol: str
    assumption_set_id: str | None = None
    dcf_assumption_set_id: str | None = None
    force: bool = False


class AnalysisRunView(BaseModel):
    run_id: UUID
    symbol: str
    status: AnalysisRunStatus
    data_version_id: UUID | None = None
    assumption_set_id: str | None = None
    engine_version: str
    steps: list[PipelineStep] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class EvidenceView(BaseModel):
    evidence_id: str
    kind: str
    payload: dict[str, Any] = Field(default_factory=dict)
    source_uri: str | None = None
    provider: str | None = None
    page: int | None = None
    data_version_id: UUID | None = None


class ClaimView(BaseModel):
    claim_id: str
    run_id: UUID
    text: str
    confidence: ClaimConfidence
    section: str
    dashboard_slot: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    calc_trace: CalcTrace | None = None
    evidences: list[EvidenceView] = Field(default_factory=list)


class FinancialQualityScores(BaseModel):
    profitability: float | None = None
    growth: float | None = None
    cashflow: float | None = None
    balance_sheet: float | None = None
    overall: float | None = None
    confidence: ClaimConfidence = ClaimConfidence.medium


class FinancialQualityPage(BaseModel):
    symbol: str
    name: str
    run_id: UUID
    data_as_of: date | None = None
    data_version_id: UUID | None = None
    engine_version: str
    status: AnalysisRunStatus
    scores: FinancialQualityScores
    metrics: list[MetricSeriesView] = Field(default_factory=list)
    claims: list[ClaimView] = Field(default_factory=list)
    provider: str | None = None
    sources: list[str] = Field(default_factory=list)
    fixture_fallback: bool = False
    missing_fields: list[str] = Field(default_factory=list)
    disclaimer: str = "内容仅供研究学习，不构成投资建议。"


class ScenarioAssumptionView(BaseModel):
    name: str
    growth: float
    exit_pe_mode: str | None = None
    exit_pe_fixed: float | None = None
    wacc: float | None = None
    terminal_growth: float | None = None
    ebit_margin: float | None = None
    capex_to_sales: float | None = None
    nwc_to_sales: float | None = None
    da_to_sales: float | None = None


class AssumptionSetView(BaseModel):
    assumption_set_id: str
    label: str
    notes: str = ""
    kind: str = "exit_pe"  # exit_pe | dcf
    readonly: bool = False
    method_declaration: str | None = None
    forecast_years: int | None = None
    tax_rate: float | None = None
    scenarios: list[ScenarioAssumptionView] = Field(default_factory=list)


class AssumptionSetCreate(BaseModel):
    label: str
    kind: str = "exit_pe"
    notes: str = ""
    clone_from: str | None = None
    method_declaration: str | None = None
    forecast_years: int | None = None
    tax_rate: float | None = None
    scenarios: list[ScenarioAssumptionView] = Field(default_factory=list)


class AssumptionSetPatch(BaseModel):
    label: str | None = None
    notes: str | None = None
    method_declaration: str | None = None
    forecast_years: int | None = None
    tax_rate: float | None = None
    scenarios: list[ScenarioAssumptionView] | None = None


class ScenarioValueView(BaseModel):
    name: str
    growth: float
    exit_pe: float | None = None
    forward_eps: float | None = None
    value: float | None = None
    upside_vs_price: float | None = None


class ValuationResultView(BaseModel):
    assumption_set_id: str
    price: float | None = None
    current_pe: float | None = None
    current_pb: float | None = None
    pe_percentile: float | None = None
    pb_percentile: float | None = None
    pe_band: str | None = None
    pb_band: str | None = None
    scenarios: list[ScenarioValueView] = Field(default_factory=list)
    safety_margin_base: float | None = None
    valuation_score: float | None = None
    confidence: ClaimConfidence = ClaimConfidence.medium
    calc_trace: dict[str, Any] = Field(default_factory=dict)


class RadarItemView(BaseModel):
    dimension: str
    level: str
    score: float | None = None
    summary: str
    confidence: str


class RiskResultView(BaseModel):
    risk_level: str
    veto: bool = False
    radar: list[RadarItemView] = Field(default_factory=list)
    top3: list[dict[str, Any]] = Field(default_factory=list)


class ValuationReportPage(BaseModel):
    symbol: str
    name: str
    run_id: UUID
    data_as_of: date | None = None
    engine_version: str
    status: AnalysisRunStatus
    valuation: ValuationResultView
    dcf: dict[str, Any] | None = None
    claims: list[ClaimView] = Field(default_factory=list)
    disclaimer: str = "内容仅供研究学习，不构成投资建议。"


class RiskReportPage(BaseModel):
    symbol: str
    name: str
    run_id: UUID
    data_as_of: date | None = None
    engine_version: str
    status: AnalysisRunStatus
    risk: RiskResultView
    claims: list[ClaimView] = Field(default_factory=list)
    disclaimer: str = "内容仅供研究学习，不构成投资建议。"


class PriceBar(BaseModel):
    date: str
    close: float
    open: float | None = None
    high: float | None = None
    low: float | None = None
    volume: float | None = None


class PriceHistoryView(BaseModel):
    symbol: str
    range: str = "2y"
    as_of: str | None = None
    currency: str | None = None
    market: str | None = None
    provider: str | None = None
    live: bool = True
    points: list[PriceBar] = Field(default_factory=list)


class IndexQuoteView(BaseModel):
    id: str
    name: str
    symbol: str
    last: float | None = None
    prev_close: float | None = None
    change: float | None = None
    change_pct: float | None = None
    pe_ttm: float | None = None
    currency: str | None = None
    as_of: str | None = None
    provider: str | None = None
    points: list[PriceBar] = Field(default_factory=list)


class MarketOverviewView(BaseModel):
    as_of: str
    indices: list[IndexQuoteView] = Field(default_factory=list)


class DashboardView(BaseModel):
    symbol: str
    name: str
    run_id: UUID
    data_as_of: date | None = None
    data_version_id: UUID | None = None
    engine_version: str
    status: AnalysisRunStatus
    observation_verdict: str = "—"
    observation_code: str | None = None
    observation_confidence: str | None = None
    advisor_ready: bool = False
    assessment_layer: str = "financial"  # financial | advisor
    readiness_gaps: list[dict[str, str]] = Field(default_factory=list)
    market_context: dict[str, Any] | None = None
    policy_risk: dict[str, Any] | None = None
    history: dict[str, Any] | None = None
    decision: dict[str, Any] | None = None
    quality_score: float | None = None
    quality_subscores: FinancialQualityScores
    valuation_score: float | None = None
    risk_level: str | None = None
    price: float | None = None
    base_value: float | None = None
    bear_value: float | None = None
    bull_value: float | None = None
    safety_margin_base: float | None = None
    upside_bear: float | None = None
    upside_base: float | None = None
    upside_bull: float | None = None
    pe_percentile: float | None = None
    pb_percentile: float | None = None
    pe_ttm: float | None = None
    pb: float | None = None
    eps: float | None = None
    pe_history: list[dict[str, Any]] = Field(default_factory=list)
    assumption_set_id: str | None = None
    why_track: list[dict[str, Any]] = Field(default_factory=list)
    why_wait: list[dict[str, Any]] = Field(default_factory=list)
    path_conclusion: str | None = None
    narrative_source: str | None = None
    business_score: float | None = None
    moat_score: float | None = None
    governance_score: float | None = None
    competition_score: float | None = None
    economic_persistence: float | None = None
    investment_score: float | None = None
    investment_score_raw: float | None = None
    investment_display_suppressed: bool = False
    investment_covered_weight: float | None = None
    investment_uncovered: list[str] = Field(default_factory=list)
    industry: str | None = None
    industry_code: str | None = None
    market: str | None = None
    currency: str | None = None
    watching: bool = False
    open_alert_count: int = 0
    provider: str | None = None
    sources: list[str] = Field(default_factory=list)
    fixture_fallback: bool = False
    missing_fields: list[str] = Field(default_factory=list)
    price_history: list[PriceBar] = Field(default_factory=list)
    price_history_provider: str | None = None
    disclaimer: str = "内容仅供研究学习，不构成投资建议。"


class ThesisSectionView(BaseModel):
    key: str
    title: str
    bullets: list[dict[str, Any]] = Field(default_factory=list)


class ThesisReportPage(BaseModel):
    symbol: str
    name: str
    run_id: UUID
    data_as_of: date | None = None
    engine_version: str
    status: AnalysisRunStatus
    observation_verdict: str | None = None
    observation_code: str | None = None
    sections: list[ThesisSectionView] = Field(default_factory=list)
    source: str | None = None
    degraded: bool = False
    claims: list[ClaimView] = Field(default_factory=list)
    disclaimer: str = "内容仅供研究学习，不构成投资建议。"


class DimScoreView(BaseModel):
    score: float | None = None
    confidence: str | None = None
    subscores: dict[str, Any] = Field(default_factory=dict)


class InvestmentScoreView(BaseModel):
    overall: float | None = None
    overall_raw: float | None = None
    display_suppressed: bool = False
    suppress_reason: str | None = None
    covered_weight: float = 0
    uncovered: list[str] = Field(default_factory=list)
    dimensions: list[dict[str, Any]] = Field(default_factory=list)


class PeerRowView(BaseModel):
    symbol: str
    name: str
    roe: float | None = None
    gross_margin: float | None = None
    net_margin: float | None = None
    debt_ratio: float | None = None
    quality_overall: float | None = None
    pe_percentile: float | None = None
    safety_margin_base: float | None = None
    is_self: bool = False


class PeerComparePage(BaseModel):
    symbol: str
    name: str
    run_id: UUID
    data_as_of: date | None = None
    engine_version: str
    status: AnalysisRunStatus
    industry: str | None = None
    industry_code: str | None = None
    rows: list[PeerRowView] = Field(default_factory=list)
    self_ranks: dict[str, int | None] = Field(default_factory=dict)
    claims: list[ClaimView] = Field(default_factory=list)
    disclaimer: str = "内容仅供研究学习，不构成投资建议。"


class QualityExtraPage(BaseModel):
    symbol: str
    name: str
    run_id: UUID
    data_as_of: date | None = None
    engine_version: str
    status: AnalysisRunStatus
    business: DimScoreView
    moat: DimScoreView
    governance: DimScoreView
    competition: DimScoreView | None = None
    economic_persistence: float | None = None
    investment_score: InvestmentScoreView
    documents: list["DocumentView"] = Field(default_factory=list)
    claims: list[ClaimView] = Field(default_factory=list)
    disclaimer: str = "内容仅供研究学习，不构成投资建议。"


class DocumentView(BaseModel):
    id: str | None = None
    doc_type: str | None = None
    title: str | None = None
    source_uri: str | None = None
    storage_uri: str | None = None
    as_of: str | None = None
    extract_status: str | None = None
    page_count: int | None = None
    provider: str | None = None
    excerpt: str | None = None


class WatchlistItemView(BaseModel):
    id: UUID
    symbol: str
    enabled: bool
    created_at: datetime | None = None


class AlertView(BaseModel):
    id: UUID
    symbol: str
    rule_id: str
    status: str
    message: str
    payload: dict[str, Any] = Field(default_factory=dict)
    claim_ids: list[str] = Field(default_factory=list)
    run_id: UUID | None = None
    fired_at: datetime | None = None
