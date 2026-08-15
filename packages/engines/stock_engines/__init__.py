"""Pure financial calculation engines — no LLM, no web framework."""

from stock_engines.advisor_readiness import (
    evaluate_advisor_readiness,
    gate_investment_score_display,
)
from stock_engines.dcf import DCF_DEFAULT_V1, DcfEngine, compute_dcf
from stock_engines.decision import (
    DecisionEngine,
    compute_decision,
    compute_position_cap_pct,
    falsifier_verdict_suggestion,
    revise_observation_for_expected_return,
    revise_observation_for_falsifiers,
)
from stock_engines.falsifiers import build_falsifiers, evaluate_falsifiers
from stock_engines.financial import FinancialEngine, StatementYear, compute_metrics
from stock_engines.history import HistoryEngine, compute_history, revise_observation_for_history
from stock_engines.investment_score import InvestmentScoreEngine, compute_investment_score
from stock_engines.market_context import (
    MarketContextEngine,
    compute_market_context,
    revise_observation_for_market,
    safety_margin_threshold_for_rates,
)
from stock_engines.narrative_templates import (
    build_narrative_templates,
    narrative_to_payload,
    scrub_banned,
)
from stock_engines.observation import (
    ObservationRulesEngine,
    apply_expected_return_revision,
    apply_falsifier_revision,
    apply_history_revision,
    apply_market_context_revision,
    apply_policy_risk_revision,
    map_observation,
)
from stock_engines.peer_compare import PeerCompareEngine, compute_peer_compare
from stock_engines.policy_risk import (
    PolicyRiskEngine,
    compute_policy_risk,
    revise_observation_for_policy,
)
from stock_engines.quality_extra import (
    BusinessEngine,
    CompetitionEngine,
    GovernanceEngine,
    MoatEngine,
    compute_business,
    compute_competition,
    compute_governance,
    compute_moat,
)
from stock_engines.risk import RiskEngine, compute_risk
from stock_engines.score import FinancialQualityScoreEngine, score_financial_quality
from stock_engines.valuation import (
    DEFAULT_ASSUMPTION_SET,
    ValuationEngine,
    compute_valuation,
)

__all__ = [
    "FinancialEngine",
    "StatementYear",
    "compute_metrics",
    "FinancialQualityScoreEngine",
    "score_financial_quality",
    "ValuationEngine",
    "compute_valuation",
    "DEFAULT_ASSUMPTION_SET",
    "RiskEngine",
    "compute_risk",
    "ObservationRulesEngine",
    "map_observation",
    "apply_market_context_revision",
    "apply_policy_risk_revision",
    "apply_history_revision",
    "apply_expected_return_revision",
    "apply_falsifier_revision",
    "evaluate_advisor_readiness",
    "gate_investment_score_display",
    "MarketContextEngine",
    "compute_market_context",
    "revise_observation_for_market",
    "safety_margin_threshold_for_rates",
    "PolicyRiskEngine",
    "compute_policy_risk",
    "revise_observation_for_policy",
    "HistoryEngine",
    "compute_history",
    "revise_observation_for_history",
    "DecisionEngine",
    "compute_decision",
    "compute_position_cap_pct",
    "falsifier_verdict_suggestion",
    "revise_observation_for_expected_return",
    "revise_observation_for_falsifiers",
    "build_narrative_templates",
    "narrative_to_payload",
    "scrub_banned",
    "MoatEngine",
    "BusinessEngine",
    "GovernanceEngine",
    "CompetitionEngine",
    "compute_moat",
    "compute_business",
    "compute_governance",
    "compute_competition",
    "PeerCompareEngine",
    "compute_peer_compare",
    "InvestmentScoreEngine",
    "compute_investment_score",
    "DcfEngine",
    "compute_dcf",
    "DCF_DEFAULT_V1",
    "build_falsifiers",
    "evaluate_falsifiers",
]
