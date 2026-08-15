"""U0 advisor readiness and observation gating."""

from stock_engines.advisor_readiness import (
    evaluate_advisor_readiness,
    gate_investment_score_display,
)
from stock_engines.investment_score import compute_investment_score
from stock_engines.observation import map_observation


def _ready_kwargs(**overrides):
    base = dict(
        fiscal_year_count=5,
        quality_overall=85.0,
        valuation_confidence="high",
        business_six_q_hits=4,
        business_has_doc_evidence=True,
        moat_doc_evidence_count=2,
        veto=False,
    )
    base.update(overrides)
    return base


def test_readiness_passes_when_all_met():
    r = evaluate_advisor_readiness(**_ready_kwargs())
    assert r.ready is True
    assert r.layer == "advisor"
    assert r.gaps == []


def test_readiness_fails_without_moat_docs():
    r = evaluate_advisor_readiness(**_ready_kwargs(moat_doc_evidence_count=0))
    assert r.ready is False
    assert any(g.code == "moat_doc" for g in r.gaps)
    assert r.layer == "financial"


def test_readiness_fails_on_short_history():
    r = evaluate_advisor_readiness(**_ready_kwargs(fiscal_year_count=3))
    assert r.ready is False
    assert any(g.code == "fiscal_years" for g in r.gaps)


def test_observation_gates_directional_when_not_ready():
    v = map_observation(
        quality_overall=90,
        safety_margin_base=0.05,
        pe_percentile=80,
        risk_level="medium",
        advisor_ready=False,
        readiness_gaps=[{"code": "moat_doc", "message": "护城河缺文档"}],
    )
    assert v.verdict_code == "partial_assessment"
    assert "财务评估" in v.text
    assert v.confidence == "insufficient_data"
    assert v.reason_trace.get("gated_by_readiness") is True


def test_observation_allows_wait_when_ready():
    v = map_observation(
        quality_overall=90,
        safety_margin_base=0.05,
        pe_percentile=80,
        risk_level="medium",
        advisor_ready=True,
    )
    assert v.verdict_code == "wait_better_price"
    assert v.confidence == "medium"


def test_observation_veto_overrides_not_ready():
    v = map_observation(
        quality_overall=90,
        safety_margin_base=0.3,
        pe_percentile=10,
        risk_level="high",
        veto=True,
        advisor_ready=False,
    )
    assert v.verdict_code == "avoid_until_cleared"


def test_investment_score_suppressed_when_not_ready():
    inv = compute_investment_score(
        profitability=80,
        growth=70,
        cashflow=75,
        balance_sheet=70,
        valuation=60,
        business=50,
        moat=55,
        governance=60,
    )
    d = inv.to_dict(advisor_ready=False)
    assert d["overall"] is None
    assert d["overall_raw"] is not None
    assert d["display_suppressed"] is True
    assert d["suppress_reason"] == "advisor_not_ready"


def test_investment_score_suppressed_on_low_coverage():
    gated = gate_investment_score_display(
        overall=72.0,
        covered_weight=40.0,
        advisor_ready=True,
        min_covered_weight=70.0,
    )
    assert gated["overall"] is None
    assert gated["suppress_reason"] == "covered_weight_below_min"
