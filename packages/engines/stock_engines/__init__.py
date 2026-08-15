"""Pure financial calculation engines — no LLM, no web framework."""

from stock_engines.dcf import DCF_DEFAULT_V1, DcfEngine, compute_dcf
from stock_engines.falsifiers import build_falsifiers, evaluate_falsifiers
from stock_engines.financial import FinancialEngine, StatementYear, compute_metrics
from stock_engines.investment_score import InvestmentScoreEngine, compute_investment_score
from stock_engines.narrative_templates import (
    build_narrative_templates,
    narrative_to_payload,
    scrub_banned,
)
from stock_engines.observation import ObservationRulesEngine, map_observation
from stock_engines.peer_compare import PeerCompareEngine, compute_peer_compare
from stock_engines.quality_extra import (
    BusinessEngine,
    GovernanceEngine,
    MoatEngine,
    compute_business,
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
    "build_narrative_templates",
    "narrative_to_payload",
    "scrub_banned",
    "MoatEngine",
    "BusinessEngine",
    "GovernanceEngine",
    "compute_moat",
    "compute_business",
    "compute_governance",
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
