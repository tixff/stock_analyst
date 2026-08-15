"""M4: moat / peer / investment score golden tests."""

from __future__ import annotations

from stock_engines.financial import MetricPoint, MetricSeries, CalcTrace
from stock_engines.investment_score import compute_investment_score
from stock_engines.peer_compare import PeerRow, compute_peer_compare
from stock_engines.quality_extra import compute_business, compute_governance, compute_moat


def _series(metric_id: str, values: list[float]) -> MetricSeries:
    return MetricSeries(
        metric_id=metric_id,
        name=metric_id,
        unit="ratio",
        points=[MetricPoint(fiscal_year=2020 + i, value=v) for i, v in enumerate(values)],
        calc_trace=CalcTrace(formula=metric_id, inputs={}, outputs={}),
    )


def test_moat_without_peers_skips_relative():
    metrics = [
        _series("gross_margin", [0.90, 0.91, 0.915, 0.92, 0.91]),
        _series("roe", [0.30, 0.31, 0.32, 0.33, 0.32]),
        _series("net_margin", [0.48, 0.49, 0.50, 0.50, 0.49]),
    ]
    m = compute_moat(metrics, peer_gross_margins=None)
    assert m.score is not None
    assert m.subscores.get("peer_relative_margin") is None
    assert any(c.claim_id == "moat.peer_relative.skipped" for c in m.claims)


def test_moat_peer_relative_raises_for_premium():
    metrics = [
        _series("gross_margin", [0.90, 0.91, 0.92, 0.91, 0.915]),
        _series("roe", [0.30, 0.31, 0.32, 0.31, 0.30]),
        _series("net_margin", [0.48, 0.49, 0.50, 0.49, 0.48]),
    ]
    m = compute_moat(metrics, peer_gross_margins=[0.70, 0.72, 0.68])
    assert m.subscores.get("peer_relative_margin") is not None
    assert m.subscores["peer_relative_margin"] > 50


def test_business_insufficient_without_docs():
    b = compute_business(has_document_excerpt=False, document_count=0, revenue_avg=1e11)
    assert b.confidence == "insufficient_data"
    assert any("缺年报" in c.text for c in b.claims)
    assert not any("领先市场份额" in c.text for c in b.claims)


def test_governance_veto_depresses():
    metrics = [
        _series("debt_ratio", [0.2, 0.2, 0.21, 0.2, 0.19]),
        _series("ocf_to_ni", [1.1, 1.0, 1.05, 1.02, 1.0]),
    ]
    g0 = compute_governance(metrics, veto=False, risk_level="medium")
    g1 = compute_governance(metrics, veto=True, risk_level="high")
    assert g0.score is not None and g1.score is not None
    assert g1.score < g0.score


def test_peer_ranks():
    rows = [
        PeerRow("A", "甲", roe=0.3, gross_margin=0.9, quality_overall=90, is_self=True),
        PeerRow("B", "乙", roe=0.2, gross_margin=0.7, quality_overall=70),
        PeerRow("C", "丙", roe=0.25, gross_margin=0.8, quality_overall=80),
    ]
    r = compute_peer_compare(rows, industry="白酒", industry_code="baijiu")
    assert r.self_ranks["roe"] == 1
    assert r.self_ranks["gross_margin"] == 1
    assert any(c.claim_id == "peer.advantage" for c in r.claims)


def test_investment_score_renormalize():
    # only financial + valuation present
    s = compute_investment_score(
        profitability=90,
        growth=70,
        cashflow=80,
        balance_sheet=85,
        valuation=40,
        business=None,
        moat=None,
        governance=None,
        industry_space=None,
        competition=None,
    )
    assert s.overall is not None
    # profitability+roe_capital+cashflow+balance+growth+valuation = 10+10+10+8+5+7
    assert s.covered_weight == 50.0
    assert "moat" in s.uncovered
    assert "business_model" in s.uncovered
    s2 = compute_investment_score(
        profitability=90,
        growth=70,
        cashflow=80,
        balance_sheet=85,
        valuation=40,
    )
    assert s.overall == s2.overall
